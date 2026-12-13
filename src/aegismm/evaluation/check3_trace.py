"""CHECK 3: what happened to the changed decisions. EVALUATION ONLY: observers outside the policy, read-only on the engine.

    proposed   the rule changed the parent's quote
    realized   the engine acted on the change: a kept order that the parent would have cancelled stays working under its
               client id, or the stepped price was sent
    denied     anything else (risk gate, message budget)

`paired_replay` forces one change in one episode, gives the rest back to the parent and compares terminal wealth."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from functools import partial

from ..agent.check3 import Check3Policy
from ..agent.orders import CANCEL_PENDING
from ..domain import BUY, SELL, CancelAck, FillReport, SubmitOrder
from .p4_run import Task, run_task
from .runner import BOT_OWNER0, EpisodeSession

BENIGN_REJECTS = {"would_cross"}             # a post-only quote that the market reached first
SIDE = {BUY: "buy", SELL: "sell"}


class _Watch:
    """One engine. Wraps `finish` and `on_event`; returns what they return."""

    def __init__(self, engine) -> None:
        self.e, self.changes, self.lag, self.raced = engine, [], [], 0
        finish, on_event = engine.finish, engine.on_event

        def wrapped(p, quote):
            d = getattr(engine.policy, "last", None) if p.view is not None else None
            d = d if d is not None and getattr(d, "changed", False) else None
            before = engine.orders.working(d.side) if d else None
            acts = finish(p, quote)
            if d:
                self._note(d, before, acts, p.now)
            return acts

        def event(ev, now):
            o = engine.orders.orders.get(getattr(ev, "cid", None))
            if o is not None and o.state == CANCEL_PENDING:
                if isinstance(ev, CancelAck) and o.cancel_ts is not None:
                    self.lag.append((now - o.cancel_ts) / 1e6)
                elif isinstance(ev, FillReport):
                    self.raced += 1
            on_event(ev, now)

        engine.finish, engine.on_event = wrapped, event

    def _note(self, d, before, acts, now) -> None:
        kind = self.e.policy.rule.rule
        after = self.e.orders.working(d.side)
        if kind == "retain":
            real = before is not None and after is not None and after.cid == before.cid and after.price == d.price
        else:
            real = any(isinstance(a, SubmitOrder) and a.side == d.side and a.price == d.price for a in acts)
        self.changes.append({"t": now, "side": d.side, "price": d.price, "parent_price": d.parent_price, "real": real, "cid": after.cid if real else None,
                             "age_s": d.age_s, "depth": d.depth, "g_parent": d.g_parent, "g_raw": d.g_raw, "gain": d.gain, "p_parent": d.p_parent,
                             "p_raw": d.p_raw, "p_effective": d.p_effective})


def observe(session, trace, keep: list | None = None):
    """For `run_task`. Adds c3_* fields to each row; with `keep`, appends (seat, changes) for the decision trace."""
    watch = [_Watch(b.engine) for b, _ in session.live]
    born, gone = {}, {}

    def sink(row) -> None:
        trace(row)
        if row[0] == "cmd" and row[3] >= BOT_OWNER0:
            (born if row[2] == "limit" else gone).setdefault((row[3], row[4]), row[1])
        elif row[0] == "fill" and row[5] >= BOT_OWNER0:
            gone.setdefault((row[5], row[6]), row[1])                        # one-lot orders: the first fill removes them
    session.rec._sink = sink

    def extra(i: int, fills: list) -> dict:
        w, owner, e = watch[i], BOT_OWNER0 + i, session.live[i][0].engine
        if keep is not None:
            keep.append((i, w.changes))
        real = [c for c in w.changes if c["real"]]
        ids = {c["cid"] for c in real}
        mine = [f for f in fills if f["cid"] in ids]
        m5 = [f for f in mine if f["pm5"] is not None]
        refused = {o.cid for o in e.orders.orders.values() if o.reject_reason is not None}
        life = [(gone.get(k, session.T) - t) / 1e6 for k, t in born.items() if k[0] == owner and k[1] not in refused]
        bad = sum(n for k, n in e.counters.items() if k.startswith("reject_") and k[7:] not in BENIGN_REJECTS)
        why = {k: n for k, n in e.policy_stats().items() if k.startswith("overlay:")}
        return {"bad_rejects": bad,
                **{f"c3_prop_{SIDE[s]}": sum(c["side"] == s for c in w.changes) for s in SIDE},
                **{f"c3_real_{SIDE[s]}": sum(c["side"] == s for c in real) for s in SIDE}, "c3_denied": len(w.changes) - len(real),
                "c3_orders": len(ids), "c3_filled": len({f["cid"] for f in mine}), "c3_edge": math.fsum(f["edge"] for f in mine),
                "c3_pm5": math.fsum(f["pm5"] for f in m5), "c3_pm5_lots": sum(f["qty"] for f in m5),
                "c3_expected": math.fsum(c["p_raw"] for c in real), "c3_gain": math.fsum(c["gain"] for c in real),
                "c3_raw_gap": math.fsum(c["g_raw"] - c["g_parent"] for c in real), "c3_age": math.fsum(c["age_s"] for c in real),
                "c3_depth": sum(c["depth"] for c in real), "c3_why": json.dumps(why, sort_keys=True),
                "live_s": math.fsum(life), "live_n": len(life), "cancel_lag_s": math.fsum(w.lag), "cancel_lag_n": len(w.lag), "raced_fills": w.raced}
    return extra


def play(cfg, specs, t: Task) -> list[dict]:
    return run_task(cfg, specs, t, observe)


# ====================================================================== one forced change
def paired_replay(cfg, parent, rule, rival, regime: str, seed: int, seat: int) -> dict:
    """The parent against the same parent with its first change of `rule`. Both play under one bot name, hence one random stream.
    The venue logs must be identical up to the changed decision."""
    def run(limit):
        me = dataclasses.replace(parent, name="focal", factory=partial(Check3Policy, parent.cfg, parent.fill_model, rule, limit))
        bots = [me, rival] if seat == 0 else [rival, me]
        log = []
        s = EpisodeSession(cfg, regime, seed, bots, sink=log.append)
        w = _Watch(s.live[seat][0].engine)
        s.k.run(s.T)
        return s.finalize(), log, w.changes
    base, log0, none = run(0)
    alt, log1, changes = run(1)
    if none:
        raise AssertionError("the parent run contains a change")
    out = {"regime": regime, "seed": seed, "seat": seat, "rule": rule.rule, "changed": bool(changes), "digest_parent": base.digest, "digest_changed": alt.digest}
    if not changes:
        if base.digest != alt.digest:
            raise AssertionError("episodes differ without a change")
        return out
    t = changes[0]["t"]
    prefix = [_digest(r for r in log if r[0] == "hdr" or (r[0] in ("cmd", "fill") and r[1] < t)) for log in (log0, log1)]     # not the closing "end" row
    if prefix[0] != prefix[1]:
        raise AssertionError("the episodes differ before the changed decision")
    a, b = base.bots, alt.bots
    return {**out, "decision": changes[0], "prefix": prefix[0], "own": (b[seat].pnl_sub - a[seat].pnl_sub) / 100,
            "rival": (b[1 - seat].pnl_sub - a[1 - seat].pnl_sub) / 100, "lots": b[seat].volume - a[seat].volume,
            "points": _points(b, seat) - _points(a, seat)}


def _digest(rows) -> str:
    h = hashlib.sha256()
    for r in rows:
        h.update(json.dumps(r).encode())
    return h.hexdigest()[:16]


def _points(bots, seat: int) -> float:
    x, y = bots[seat].pnl_sub, bots[1 - seat].pnl_sub
    return 1.0 if x > y else 0.5 if x == y else 0.0
