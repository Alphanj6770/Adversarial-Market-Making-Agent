"""CHECK 4 observers: what a row needs beyond p4_run. EVALUATION ONLY and passive: they read the engine and the finished session, draw no random
number and hand every quote, action and event through unchanged (tested by comparing actions and recorder digests with tracing off)."""
from __future__ import annotations

import dataclasses
import hashlib

from ..agent.catalog import _effective
from ..agent.handoff import C, H, Handoff, HandoffPolicy, HandoffRule, overlapping, reach
from ..agent.orders import CANCEL_PENDING
from ..domain import BUY, SELL
from .check3_trace import BENIGN_REJECTS
from .check4_rows import as_cell
from .p4_run import Task, run_task

LARGE = 5                                              # lots; half of Q, the same number as the handoff trigger


def plan_digest(plan) -> str:
    """Every exogenous draw of the episode: prices, regimes, arrivals and background refreshes, as the participants received them."""
    return hashlib.sha256(repr(dataclasses.astuple(plan)).encode()).hexdigest()[:32]


def exposure(engine) -> tuple[int, int, int, int]:
    ub, ua = engine.orders.exposure()
    pend = [o for o in engine.orders.active() if o.state == CANCEL_PENDING]
    return ub, ua, sum(o.remaining for o in pend if o.side == BUY), sum(o.remaining for o in pend if o.side == SELL)


def effective(choice, quote: tuple) -> tuple:
    """The part of a desired quote that the engine can act on, after caps, capacity and aliases."""
    return _effective(choice.view, *quote)


def shadow(policy: HandoffPolicy, name: str, choice) -> tuple:
    """What child `name` would have quoted, from the menu and the features it already built. Deterministic network, no random number."""
    s = policy.children[name].selector
    kept = s.last_q
    a = s.choose(choice.x, choice.menu, None)
    s.last_q = kept
    return effective(choice, choice.menu.quotes[a])


class Watch:
    """Counts of one engine at its decisions. Wraps `finish` only."""

    def __init__(self, engine) -> None:
        self.n = dict.fromkeys(("clocks", "overlap_clocks", "new_overlap", "enlarging", "h_clocks", "to_h", "to_c", "h_enlarging", "c_new_overlap", "vs_c",
                                "vs_m", "m_mode_differs"), 0)
        self.peak = 0
        n, p = self.n, engine.policy
        hand = isinstance(p, HandoffPolicy)
        m_rule, mode0 = Handoff(HandoffRule(False)) if hand else None, C
        finish = engine.finish

        def wrapped(prep, quote):
            nonlocal mode0
            v = prep.view
            if v is None:
                return finish(prep, quote)
            q = engine.ledger.inventory
            ub, ua, pb, pa = exposure(engine)
            r0, over0 = reach(q, ub, ua), overlapping(ub, ua, pb, pa)
            d = p.last if hand else None
            if d is not None:
                want = effective(d.choices[d.mode], d.choices[d.mode].menu.quotes[d.action])
            acts = finish(prep, quote)
            ub, ua, pb, pa = exposure(engine)
            r1, over1 = reach(q, ub, ua), overlapping(ub, ua, pb, pa)
            n["clocks"] += 1
            n["overlap_clocks"] += over0
            n["new_overlap"] += over1 and not over0
            n["enlarging"] += r1 > r0
            self.peak = max(self.peak, r0, r1)
            if hand:
                c = v.ctx
                m = m_rule.step(v.q, c.ub, c.ua, c.pend_b, c.pend_a, c.epoch)
                mode = p.state.mode
                n["h_clocks"] += mode == H
                n["to_h"] += mode == H != mode0
                n["to_c"] += mode == C != mode0
                mode0 = mode
                n["m_mode_differs"] += m != mode
                n["h_enlarging"] += mode == H and r1 > r0
                n["c_new_overlap"] += mode == C and over1 and not over0
                if d is not None and (mode != C or m != mode):
                    other = C if mode == H else H
                    differs = shadow(p, other, d.choices[other]) != want
                    n["vs_c"] += mode == H and differs
                    n["vs_m"] += m != mode and differs
            return acts

        engine.finish = wrapped


def raced(orders: dict, fills: list) -> tuple[int, int, int]:
    """Executions of orders whose cancel had been requested, by VENUE time before, at or after the request. Each execution counts once."""
    out = [0, 0, 0]
    for f in fills:
        o = orders.get(f["cid"])
        if o is not None and o.cancel_ts is not None:
            out[(f["t"] > o.cancel_ts) - (f["t"] < o.cancel_ts) + 1] += 1
    return tuple(out)


def time_at(fills: list, T: int, at_least: int) -> float:
    """Seconds with |q| >= at_least, from execution times."""
    q, t, acc = 0, 0, 0
    for f in fills:
        acc += (f["t"] - t) * (abs(q) >= at_least)
        q, t = q + f["side"] * f["qty"], f["t"]
    return (acc + (T - t) * (abs(q) >= at_least)) / 1e6


def observe(task: Task):
    """For run_task(observe=...)."""
    cell = as_cell(task)

    def attach(session, trace):
        plan = plan_digest(session.plan)                                      # before any participant has acted
        watch = [Watch(b.engine) for b, _ in session.live]
        done, finalize = {}, session.finalize

        def keep(*a, **k):
            done["r"] = finalize(*a, **k)
            return done["r"]
        session.finalize = keep
        F, seg = session.plan.F, session.plan.seg_of_step
        market = {"f_move": (F[-1] > F[0]) - (F[-1] < F[0]), "regime_changes": sum(session.plan.segments[a] != session.plan.segments[b] for a, b in zip(seg, seg[1:]) if a != b)}

        def extra(i: int, fills: list) -> dict:
            r, e, w = done["r"], session.live[i][0].engine, watch[i]
            b = r.bots[i]
            no = {k[7:]: n for k, n in e.counters.items() if k.startswith("reject_")}
            before, at, after = raced(e.orders.orders, fills)
            return {"flow": task.flow, "task": cell.id, "rec_digest": r.digest, "plan": plan, **market,
                    "would_cross": sum(n for k, n in no.items() if k in BENIGN_REJECTS), "bad_rejects": sum(n for k, n in no.items() if k not in BENIGN_REJECTS),
                    "resting_at_cutoff": b.live_at_cutoff, "active_at_cutoff": b.agent_active_at_cutoff, "active_after_drain": len(e.orders.active()),
                    "late_commands": r.post_cutoff_rejects, "raced_before": before, "raced_at": at, "raced_after": after,
                    "t_ge5": time_at(fills, session.T, LARGE), "t_gt5": time_at(fills, session.T, LARGE + 1), "peak_reach": w.peak, **w.n}
        return extra
    return attach


def play(cfg, specs, t: Task) -> list[dict]:
    return run_task(cfg, specs, t, observe(t))
