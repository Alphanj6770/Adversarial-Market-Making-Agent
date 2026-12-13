"""Single-writer agent engine. Consumes delivered events, emits actions, owns all agent state.

The engine sees only what the venue delivers (public book/trades, its own acknowledgements, fills
and snapshots). It never touches the simulator, so identical delivered history gives identical
decisions.

Fail-closed behaviour (Phase 2):
  * every execution report is validated BEFORE any state changes; an invalid, conflicting or
    over-filling report is an integrity incident: nothing is mutated, new risk pauses, and an
    authoritative snapshot is requested;
  * a sequence gap, an unanswered submit/cancel (timeout), or a conflicting report pause new risk
    until an authoritative snapshot is applied; unanswered snapshot requests retry with a bound and
    then halt (cancel everything, never guess inventory);
  * routine snapshots are also audits against the ledger as of the snapshot watermark, which is
    what catches a lost *final* private event.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from ..config import AgentCfg
from ..domain import (BUY, SELL, Action, BookUpdate, CancelAck, CancelOrder, FillReport, Instrument,
                      OrderAck, OrderReject, PublicTrade, RequestSnapshot, Snapshot, SubmitOrder)
from .features import DecisionRec, Features
from .fillmodel import FillModel, key_of
from .ledger import Ledger
from .orders import CANCEL_PENDING, DONE, LIVE, SENT, OrderManager, price_keeps
from .policies import Context, Policy, Quote, View
from .risk import RiskGate

LEDGER_HISTORY = 4096


@dataclass
class Prepared:
    """A decision after housekeeping and before the policy is asked. `view` is None when no quote may be chosen
    (halted, paused, stale book, final cancel); `closed` means `acts` is already complete."""
    now: int
    remaining_s: float = 0.0
    acts: list = field(default_factory=list)
    reasons: list = field(default_factory=list)
    view: View | None = None
    rec: DecisionRec | None = None
    closed: bool = False
    finished: bool = False


class AgentEngine:
    def __init__(self, cfg: AgentCfg, inst: Instrument, policy: Policy, seed: int = 0,
                 t_end_us: int = 10**15, name: str = "agent", exact_maker: bool = True) -> None:
        """exact_maker: the venue contract of this repository. A resting post-only order executes at its own price and pays the
        declared maker fee (or rebate) per lot. An adapter for a venue with price improvement or another fee schedule normalizes
        its reports or passes False; a fill beyond the order's limit is refused either way."""
        policy.check(cfg)
        self.cfg = cfg
        self.inst = inst
        self.policy = policy
        self.name = name
        self.exact_maker = exact_maker
        self.t_end = t_end_us
        self.rng = random.Random(seed)
        self.ledger = Ledger(inst)
        self._observe = getattr(policy, "on_public", None)   # policies that follow every delivered public event
        self._own_fill = getattr(policy, "on_own_fill", None)  # overlays (e.g. the session guard) that follow own fills
        # overlays only, absent for every ordinary policy: a limit on new lots per side, and a look at the exposure a decision leaves behind
        self._submit_cap = getattr(policy, "submit_cap", None)
        self._reconciled = getattr(policy, "on_reconciled", None)
        self.orders = OrderManager()
        self.risk = RiskGate(cfg.Q, cfg.msgs_per_s, cfg.msg_burst, cfg.credit_sub, inst.subticks,
                             cfg.cancel_reserve_frac)
        self.feat = Features(cfg)
        self.wm = {"ack": 0, "fill": 0}
        self._seen: dict[str, dict[int, object]] = {"ack": {}, "fill": {}}
        self._ledger_at: dict[int, tuple[int, int]] = {0: (0, 0)}
        self._inv_base = 0
        self._last_gen = 0
        self.paused = False
        self.halted = False
        self._need_snapshot = False
        self._snapshot_pending = False
        self._snap_sent_at = 0
        self._snap_retries = 0
        self._last_audit_req = 0
        self._dirty = False
        self._buffer: list = []
        self.counters: dict[str, int] = {}
        self.incidents: list[tuple] = []
        self.decision_log: list[dict] = []
        self.exposure_log: list[tuple] = []
        self._wins: list[dict] = []
        self._cid_recs: dict[int, list] = {}
        self.violations: list[str] = []
        self.violation_events = 0
        self.checks_run = 0
        self.decision_ns: list[int] = []
        self.dt_us = cfg.decision_ms * 1000
        self.last_event_seq = {"book": 0, "fill": 0, "ack": 0}
        self.pending_risk_at_final = 0
        attach = getattr(policy, "attach_engine", None)   # read-only access to the ledger for overlays; absent = unchanged
        if attach is not None:
            attach(self)

    # ------------------------------------------------------------ helpers
    def _count(self, key: str, n: int = 1) -> None:
        self.counters[key] = self.counters.get(key, 0) + n

    def _incident(self, kind: str, now: int, detail=None) -> None:
        self._count("integrity_incident")
        self._count(f"incident_{kind}")
        if len(self.incidents) < 100:
            self.incidents.append((now, kind, detail))
        if self.cfg.snapshots_available:
            self.paused = True
            self._need_snapshot = True
        else:
            self._halt(f"{kind}_without_snapshot_capability")

    def _halt(self, reason: str) -> None:
        if not self.halted:
            self.halted = True
            self._count("halted")
            self.incidents.append((0, "halt", reason))

    # ------------------------------------------------------------ event reducer
    def on_event(self, ev, now: int) -> None:
        if isinstance(ev, BookUpdate):
            if self.feat.on_book(ev, now):
                self.last_event_seq["book"] = ev.seq
                if self._observe is not None:
                    self._observe(ev, now, self.orders, self.feat.epoch)
        elif isinstance(ev, PublicTrade):
            if self.feat.on_trade(ev) and self._observe is not None:
                self._observe(ev, now, self.orders, self.feat.epoch)
        elif isinstance(ev, Snapshot):
            self._on_snapshot(ev, now)
        else:
            self._on_private(ev, now)
        if self.cfg.check_invariants:
            self._check()

    def _on_private(self, ev, now: int) -> None:
        stream = "fill" if isinstance(ev, FillReport) else "ack"
        if self.halted:
            self._count("ignored_while_halted")
            return
        if self.paused:
            if len(self._buffer) >= self.cfg.max_buffer:
                self._halt("buffer_overflow")
                return
            self._buffer.append((ev, now))
            return
        last = self.wm[stream]
        if ev.seq <= last:
            prev = self._seen[stream].get(ev.seq)
            if prev is not None and prev != ev:
                self._incident("conflicting_sequence", now, (stream, ev.seq))
            else:
                self._count("duplicate_private")
            return
        if ev.seq > last + 1:
            self._count("gap")
            self.paused = True
            self._need_snapshot = True
            self._buffer.append((ev, now))
            self._censor_windows()
            return
        if isinstance(ev, FillReport):
            err = self._validate_fill(ev)
            if err:                     # reject before touching any state; the stream seq is consumed
                self.wm[stream] = ev.seq
                self._incident(err, now, (ev.fill_id, ev.cid))
                return
        else:
            err = self._validate_lifecycle(ev)
            if err:                     # same rule: no state changes, reservations stay
                self.wm[stream] = ev.seq
                self._incident(err, now, (ev.cid, getattr(ev, "cum_filled", None)))
                return
        self.wm[stream] = ev.seq
        self._seen[stream][ev.seq] = ev
        if len(self._seen[stream]) > LEDGER_HISTORY:
            self._seen[stream].pop(min(self._seen[stream]))
        self.last_event_seq[stream] = ev.seq
        self._apply_private(ev, now)

    def _validate_fill(self, f: FillReport) -> str | None:
        o = self.orders.orders.get(f.cid)
        if o is None:
            return "unknown_order"
        if f.side != o.side:
            return "wrong_side"
        if type(f.qty) is not int or f.qty <= 0 or type(f.price) is not int or type(f.fee_sub) is not int:
            return "malformed_fill"
        if not (self.inst.price_min <= f.price <= self.inst.price_max):
            return "price_out_of_band"
        state = self.ledger.check(f)
        if state == "conflict":
            return "conflicting_execution"
        if state == "new":
            if o.filled + f.qty > o.qty:
                return "overfill"
            if o.final_cum is not None and o.filled + f.qty > o.final_cum:
                return "fill_after_final"               # the venue already confirmed how much this order filled
            if o.side * (f.price - o.price) > 0:
                return "price_worse_than_limit"
            if self.exact_maker:
                if f.price != o.price:
                    return "price_not_order_price"
                if f.fee_sub != f.qty * self.inst.maker_fee_sub:
                    return "wrong_fee"
        return None

    def _validate_lifecycle(self, ev) -> str | None:
        """Order reports that contradict what the venue already said. A report that overtakes a fill is not one of them."""
        o = self.orders.orders.get(ev.cid)
        if o is None:
            return None
        if isinstance(ev, CancelAck):
            if not (type(ev.cum_filled) is int and 0 <= ev.cum_filled <= o.qty):
                return "bad_cancel_ack"
            if o.cancel_ts is None:
                return "unsolicited_cancel"
            if ev.cum_filled < o.filled:
                return "cancel_below_fills"
            if not ev.ok and ev.cum_filled < o.qty:
                return "cancel_refused_unfilled"        # neither live, nor filled, nor cancelled by us
        elif isinstance(ev, OrderReject):
            if o.state != SENT:
                return "reject_after_accept"
        elif isinstance(ev, OrderAck) and o.rejected:
            return "ack_after_reject"
        return None

    def _apply_private(self, ev, now: int) -> None:
        if isinstance(ev, OrderAck):
            if ev.cid in self.orders.orders:
                self.orders.on_ack(ev.cid)
            else:
                self._count("ack_unknown_order")
        elif isinstance(ev, OrderReject):
            self._count(f"reject_{ev.reason}")
            self.orders.on_reject(ev.cid, ev.reason)
            self._resolve_windows(ev.cid, "rejected")
        elif isinstance(ev, CancelAck):
            self.orders.on_cancel_ack(ev.cid, ev.cum_filled)
        elif isinstance(ev, FillReport):
            if self.ledger.apply_fill(ev):
                self.orders.on_fill(ev.cid, ev.qty)
                self._dirty = True
                self._ledger_at[self.wm["fill"]] = (self.ledger.cash_sub, self.ledger.inventory)
                if len(self._ledger_at) > LEDGER_HISTORY:
                    self._ledger_at.pop(min(self._ledger_at))
                recs = self._cid_recs.get(ev.cid)
                rec = None
                if recs:
                    for t0, r in reversed(recs):
                        if t0 < ev.ts:                 # boundary rule: window is (t0, next t0]
                            rec = r
                            break
                if rec is None:
                    self._count("fill_outside_window")
                else:
                    self.feat.register_fill(rec, ev.side, ev.ts)
                self._mark_window_filled(ev.cid, ev.ts)
                if self._own_fill is not None:
                    self._own_fill(ev, now)
            else:
                self._ledger_at[self.wm["fill"]] = (self.ledger.cash_sub, self.ledger.inventory)
                self._count("duplicate_fill")

    # ------------------------------------------------------------ snapshots
    def _validate_snapshot(self, ev: Snapshot) -> str | None:
        ints = (ev.ack_seq, ev.fill_seq, ev.cash_sub, ev.inventory, ev.submit_wm, ev.gen)
        if any(type(x) is not int for x in ints) or ev.ack_seq < 0 or ev.fill_seq < 0:
            return "malformed_snapshot"
        seen = set()
        for row in ev.orders:
            if len(row) != 6:
                return "malformed_snapshot_row"
            cid, side, price, qty, cum, status = row
            if cid in seen or status not in ("live", "done", "rejected") or side not in (BUY, SELL):
                return "malformed_snapshot_row"
            seen.add(cid)
            if type(cum) is not int or type(qty) is not int or not (0 <= cum <= qty):
                return "snapshot_bad_quantity"
            o = self.orders.orders.get(cid)
            if type(price) is not int or (o is None and status == "live" and not self.inst.price_min <= price <= self.inst.price_max):
                return "snapshot_bad_price"
            if o is not None and (o.side != side or o.qty != qty or o.price != price):
                return "snapshot_order_mismatch"
        return None

    def _audit_orders(self, ev: Snapshot) -> tuple | None:
        """First order whose fills or state differ. An older snapshot is held against its own watermark: it may know less."""
        same = (ev.ack_seq, ev.fill_seq) == (self.wm["ack"], self.wm["fill"])
        for cid, _, _, _, cum, status in ev.orders:
            o = self.orders.orders.get(cid)
            if o is not None and (cum > o.filled or (same and (cum != o.filled or (status == "live") != (o.state != DONE)))):
                return cid, cum, status, o.filled, o.state
        return None

    def _on_snapshot(self, ev: Snapshot, now: int) -> None:
        self._snapshot_pending = False
        self._snap_retries = 0
        if self.halted:
            return
        err = self._validate_snapshot(ev)
        if err:                                   # staged validation: nothing replaced
            self._incident(err, now, ev.gen)
            return
        if ev.gen <= self._last_gen:
            self._count("stale_snapshot")
            return
        ahead = ev.ack_seq > self.wm["ack"] or ev.fill_seq > self.wm["fill"]
        behind = ev.ack_seq < self.wm["ack"] or ev.fill_seq < self.wm["fill"]
        if self.paused:
            if behind:                            # cannot recover from a snapshot older than applied state
                self._count("stale_snapshot")
                self._need_snapshot = True
                return
            self._apply_snapshot(ev, now)
            return
        if ahead and behind:                      # mixed: events lost AND later events delivered
            self._last_gen = ev.gen
            self._incident("mixed_watermarks", now, (ev.ack_seq, ev.fill_seq))
            return
        if ahead:                                 # private events were lost (e.g. the final report)
            self._count("lost_tail")
            self._apply_snapshot(ev, now)
            return
        # audit: ledger as of the snapshot's fill watermark must equal the snapshot
        self._last_gen = ev.gen
        hist = self._ledger_at.get(ev.fill_seq)
        if hist is None:
            self._count("audit_skipped")
            return
        if hist != (ev.cash_sub, ev.inventory):
            self._incident("audit_mismatch", now, (hist, (ev.cash_sub, ev.inventory)))
            return
        if ev.ack_seq <= self.wm["ack"]:
            for o in self.orders.active():
                if o.state == SENT and o.cid <= ev.submit_wm and not o.adopted:
                    self._incident("sent_order_known_to_venue", now, o.cid)
                    return
        wrong = self._audit_orders(ev)
        if wrong:
            self._incident("snapshot_state_mismatch", now, wrong)
            return
        self._count("audit_ok")
        self._dirty = False
        self._close_windows_through(ev.ts)

    def _apply_snapshot(self, ev: Snapshot, now: int) -> None:
        missing = self.orders.apply_snapshot(ev.orders, ev.submit_wm)
        self.ledger.reset_to(ev.cash_sub, ev.inventory)
        self.orders.rebase()
        self._inv_base = ev.inventory
        self.wm = {"ack": ev.ack_seq, "fill": ev.fill_seq}
        self._ledger_at = {ev.fill_seq: (ev.cash_sub, ev.inventory)}
        self._last_gen = ev.gen
        self._censor_windows()
        self.paused = False
        self._need_snapshot = False
        self._dirty = False
        self._count("reconciled")
        buf, self._buffer = self._buffer, []
        for e, n in buf:                          # contiguous replay of anything newer than the watermark
            self._on_private(e, n)
        if missing and not self.halted:
            self._incident("unknown_submitted_orders", now, tuple(missing))

    # ------------------------------------------------------------ decision
    def decide(self, now: int) -> list[Action]:
        p = self.prepare(now)
        if p.closed:
            return p.acts
        return self.finish(p, self.policy.quote(p.view) if p.view is not None else None)

    def prepare(self, now: int) -> Prepared:
        """Recovery, freshness, estimators and the observable View: everything that precedes the policy."""
        p = Prepared(now)
        acts = p.acts
        self._manage_recovery(now, acts)
        if self.halted:
            self._cancel_all(now, acts)
            self._log(now, None, None, acts, ["halted"])
            p.closed = True
            return p
        if self.paused:
            self._log(now, None, None, acts, ["paused"]) if self.cfg.log_decisions else None
            p.closed = True
            return p
        f = self.feat
        f.observe_vol(now)
        p.remaining_s = remaining = (self.t_end - now) / 1e6
        if not f.fresh(now):
            p.reasons.append("stale_or_crossed_book")
        elif remaining <= self.cfg.final_cancel_s:
            p.reasons.append("final_cancel")
            self.pending_risk_at_final = max(self.pending_risk_at_final, sum(o.remaining for o in self.orders.active()))
        else:
            p.rec = f.begin_decision(now, {})
            p.view = self._view(now, remaining, p.rec)
        return p

    def finish(self, p: Prepared, quote: Quote | None) -> list[Action]:
        """Terminal rule, reconciliation through the risk gate, records and audit. Exactly once per decision."""
        if p.closed or p.finished:
            raise RuntimeError("decision already finished")
        if (quote is None) != (p.view is None):
            raise RuntimeError("a quote is required exactly when the policy may choose")
        p.finished = True
        now, acts, reasons, view, rec = p.now, p.acts, p.reasons, p.view, p.rec
        if quote is not None:
            quote = self._terminal_adjust(quote, p.remaining_s)
        self._reconcile(quote, view, now, acts, reasons)
        if rec is not None and view is not None:
            self._open_records(rec, view, now)
        if self.cfg.log_decisions:
            self._log(now, view, quote, acts, reasons)
        if self.cfg.check_invariants:
            self._check()
        return acts

    def _view(self, now: int, remaining: float, rec: DecisionRec) -> View:
        f, cfg = self.feat, self.cfg
        ub, ua = self.orders.exposure()
        nb, na = self.risk.capacity(self.ledger.inventory, ub, ua)
        wb, wa = self.orders.working(BUY), self.orders.working(SELL)
        V = f.V if math.isfinite(f.V) and f.V >= 0 else cfg.v0        # sanitize estimator outputs
        alpha = rec.alpha0 if math.isfinite(rec.alpha0) else 0.0
        return View(
            now=now, remaining_s=remaining, mid=rec.m0, bid=f.bids[0][0], ask=f.asks[0][0],
            bsz=f.bids[0][1], asz=f.asks[0][1], bids=f.bids, asks=f.asks, q=self.ledger.inventory,
            V=V, alpha=alpha, n_b=nb, n_a=na, fee=self.inst.maker_fee_ticks, cfg=cfg,
            live_bid=wb.price if wb else None, live_ask=wa.price if wa else None,
            loss=lambda side, dist: f.adverse_loss(side, dist, now), rng=self.rng,
            price_min=self.inst.price_min, price_max=self.inst.price_max,
            ctx=self._context(now, remaining, rec, wb, wa, ub, ua) if self.policy.needs_context else None)

    def _context(self, now: int, remaining: float, rec: DecisionRec, wb, wa, ub: int, ua: int) -> Context:
        """Extra observable state for learned policies: delivered data and the agent's own books only."""
        f, o = self.feat, self.orders
        reserved = o.reserved_buy_sub(self.inst.subticks, self.inst.maker_fee_sub)
        per_lot = rec.m0 * self.inst.subticks + max(0, self.inst.maker_fee_sub)
        pend = [x for x in o.active() if x.state == CANCEL_PENDING]

        def order(w):
            return (0, 0.0) if w is None else (1 if w.state == SENT else 2, (now - w.sent_ts) / 1e6)

        return Context(
            x0=rec.x0, ub=ub, ua=ua, pend_b=sum(x.remaining for x in pend if x.side == BUY),
            pend_a=sum(x.remaining for x in pend if x.side == SELL), bid_order=order(wb), ask_order=order(wa),
            tokens_frac=self.risk.available(now) / self.risk.burst,
            credit_lots=max(0.0, self.risk.credit_headroom(self.ledger.cash_sub, reserved) / per_lot),
            recv_age_s=(now - f.book_recv) / 1e6, source_age_s=(now - f.book_ts) / 1e6,
            trade_age_s=(now - f._tv[2]) / 1e6 if f.trade_seq else None, epoch=f.epoch,
            elapsed_s=now / 1e6, fills=self.ledger.fills, caps=self._terminal_caps(remaining),
            loss_weight=tuple(f.adverse_stats(s, None, now)["weight"] for s in (BUY, SELL)))

    def _terminal_caps(self, remaining: float) -> tuple[int, int] | None:
        """(max bid lots, max ask lots) under the reduce-only rule, or None outside the drain window."""
        if remaining > self.cfg.drain_s:
            return None
        inv = self.ledger.inventory
        ub_other = sum(o.remaining for o in self.orders.active()
                       if o.side == BUY and o.state == CANCEL_PENDING)
        ua_other = sum(o.remaining for o in self.orders.active()
                       if o.side == SELL and o.state == CANCEL_PENDING)
        if inv > 0:
            return 0, max(0, inv - ua_other)
        if inv < 0:
            return max(0, -inv - ub_other), 0
        return 0, 0

    def _terminal_adjust(self, q: Quote, remaining: float) -> Quote:
        """Reduce-only inside drain_s: a quote may not exceed a long position less the sells whose cancel is pending,
        symmetric for shorts. The working order counts only through `working`: when this decision reprices it, the old
        and the new order overlap until the cancel is confirmed, so the position can pass zero (docs/MATH.md section 7).
        The RiskGate still holds [q-U_a, q+U_b] inside [-Q, Q]. Kept as it is: the submitted agent was selected with it."""
        caps = self._terminal_caps(remaining)
        if caps is not None:
            q.bid_sz = max(0, min(q.bid_sz, caps[0]))
            q.ask_sz = max(0, min(q.ask_sz, caps[1]))
        return q

    def _keep_ok(self, side: int, live: int, want: int) -> bool:
        return price_keeps(side, live, want, self.cfg.hysteresis)

    def _cancel_all(self, now: int, acts: list[Action]) -> None:
        for o in self.orders.active():
            if o.state == LIVE and self.risk.take_message(now, priority=True):
                acts.append(CancelOrder(o.cid))
                self.orders.on_cancel_requested(o, now)
                self._count("cancels_sent")

    def _reconcile(self, quote: Quote | None, view: View | None, now: int, acts: list[Action],
                   reasons: list[str]) -> None:
        want = {BUY: (None, 0), SELL: (None, 0)}
        if quote is not None:
            want = {BUY: (quote.bid_px, quote.bid_sz), SELL: (quote.ask_px, quote.ask_sz)}
        keep = {BUY: False, SELL: False}
        # phase 1: cancels. A cancel keeps its exposure and credit reserved until the venue confirms.
        for side in (BUY, SELL):
            px, sz = want[side]
            w = self.orders.working(side)
            if w is None:
                continue
            if px is not None and sz == w.qty and sz > 0 and self._keep_ok(side, w.price, px):
                keep[side] = True
                continue
            if w.state == LIVE:
                if self.risk.take_message(now, priority=True):
                    acts.append(CancelOrder(w.cid))
                    self.orders.on_cancel_requested(w, now)
                    self._count("cancels_sent")
                    self._interrupt_windows(w.cid, now)
                else:
                    reasons.append("rate_limit_cancel")
                    keep[side] = True
            else:
                keep[side] = True   # SENT: wait for the acknowledgement before touching it
        # phase 2: submissions after reserving exposure and credit through the gate
        ub, ua = self.orders.exposure()
        q = self.ledger.inventory
        reserved = self.orders.reserved_buy_sub(self.inst.subticks, self.inst.maker_fee_sub)
        for side in (BUY, SELL):
            px, sz = want[side]
            if keep[side] or px is None or sz <= 0 or self.orders.working(side) is not None:
                continue
            if self._submit_cap is not None:            # after the cancels, with everything that can still execute in ub and ua
                cap = self._submit_cap(side, q, ub, ua)
                if cap is not None and cap < sz:
                    reasons.append("reduce_only")
                    sz = cap
                    if sz <= 0:
                        continue
            ap = self.risk.approve(sz if side == BUY else 0, sz if side == SELL else 0, q, ub, ua,
                                   self.ledger.cash_sub, reserved, px, self.inst.maker_fee_sub)
            n = ap.n_b if side == BUY else ap.n_a
            reasons.extend(f"gate:{r}" for r in ap.reasons
                           if (r.startswith("bid") == (side == BUY)) or r == "credit")
            if n <= 0:
                continue
            if not self.risk.take_message(now):
                reasons.append("rate_limit_submit")
                continue
            dist = (view.dist(side, px) if view else 0)
            o = self.orders.new_order(side, px, n, now, dist)
            acts.append(SubmitOrder(o.cid, side, px, n, True))
            self._count("orders_sent")
            if side == BUY:
                ub += n
                reserved += n * (px * self.inst.subticks + max(0, self.inst.maker_fee_sub))
            else:
                ua += n
        if self._reconciled is not None:
            self._reconciled(q, ub, ua)

    # ------------------------------------------------------------ recovery management
    def _request_snapshot(self, now: int, acts: list[Action]) -> bool:
        if not self.risk.take_message(now, priority=True):
            return False
        acts.append(RequestSnapshot())
        self._snapshot_pending = True
        self._snap_sent_at = now
        self._last_audit_req = now
        self._count("snapshots_requested")
        return True

    def _manage_recovery(self, now: int, acts: list[Action]) -> None:
        cfg = self.cfg
        if self.halted:
            return
        to_us = cfg.ack_timeout_ms * 1000
        if not self.paused:
            for o in self.orders.active():
                late_sent = o.state == SENT and now - o.sent_ts > to_us
                late_cancel = o.state == CANCEL_PENDING and o.cancel_ts is not None and now - o.cancel_ts > to_us
                if late_sent or late_cancel:
                    self._count("ack_timeout")
                    if cfg.snapshots_available:
                        self.paused = True
                        self._need_snapshot = True
                        self._censor_windows()
                    else:
                        self._halt("ack_timeout_without_snapshot_capability")
                    break
        if self.halted or not cfg.snapshots_available:
            return
        if self._snapshot_pending:
            if now - self._snap_sent_at > cfg.snapshot_timeout_ms * 1000:
                self._snap_retries += 1
                if self._snap_retries > cfg.max_snapshot_retries:
                    self._halt("snapshot_unavailable")
                    return
                self._snapshot_pending = False
                self._count("snapshot_retry")
                if self.paused:
                    self._need_snapshot = True
            else:
                return
        routine = (not self.paused and (self._dirty or self.orders.active())
                   and now - self._last_audit_req >= cfg.reconcile_every_ms * 1000)
        if (self.paused and self._need_snapshot) or routine:
            self._request_snapshot(now, acts)

    # ------------------------------------------------------------ decision records and windows
    def _open_records(self, rec: DecisionRec, view: View, now: int) -> None:
        for side in (BUY, SELL):
            w = self.orders.working(side)
            if w is None:
                continue
            rec.dist[side] = view.dist(side, w.price)
            lst = self._cid_recs.setdefault(w.cid, [])
            lst.append((now, rec))
            if len(lst) > 64:
                del lst[0]
            if any(x["cid"] == w.cid and x["t1"] > now and x["state"] is None for x in self._wins):
                continue
            kept = w.sent_ts < now
            depth = view.level(side, w.price) - (w.remaining if kept else 0)
            self._wins.append({"cid": w.cid, "side": side, "t0": now, "t1": now + self.dt_us, "state": None,
                               "key": key_of(side, view.dist(side, w.price), max(0, depth), kept)})

    def _resolve_one(self, win: dict, outcome: str) -> None:
        win["state"] = outcome
        self.exposure_log.append((win["key"], outcome))

    def _mark_window_filled(self, cid: int, ts: int) -> None:
        for win in self._wins:
            if win["cid"] == cid and win["state"] is None and win["t0"] < ts <= win["t1"]:
                self._resolve_one(win, "filled")
        self._prune_windows()

    def _resolve_windows(self, cid: int, outcome: str) -> None:
        for win in self._wins:
            if win["cid"] == cid and win["state"] is None:
                self._resolve_one(win, outcome)
        self._prune_windows()

    def _interrupt_windows(self, cid: int, now: int) -> None:
        for win in self._wins:
            if win["cid"] == cid and win["state"] is None and now < win["t1"]:
                self._resolve_one(win, "censored")
        self._prune_windows()

    def _censor_windows(self) -> None:
        for win in self._wins:
            if win["state"] is None:
                self._resolve_one(win, "censored")
        self._prune_windows()

    def _close_windows_through(self, snap_ts: int) -> None:
        """An audited snapshot proves every fill up to its watermark is accounted for, so windows
        that ended before it with no fill are genuine no-fills."""
        for win in self._wins:
            if win["state"] is None and win["t1"] <= snap_ts:
                self._resolve_one(win, "no_fill")
        self._prune_windows()

    def _prune_windows(self) -> None:
        self._wins = [w for w in self._wins if w["state"] is None]

    def finalize(self) -> None:
        """End of episode: unresolved windows are censored."""
        self._censor_windows()

    def fill_model(self, model: FillModel | None = None) -> FillModel:
        m = model or FillModel()
        for key, outcome in self.exposure_log:
            if outcome == "censored":
                m.add(key, False, True)
            else:
                m.add(key, outcome == "filled", False, outcome)
        return m

    # ------------------------------------------------------------ audit
    def _check(self) -> None:
        self.checks_run += 1
        msgs = self.check_invariants()
        if msgs:
            self.violation_events += len(msgs)
            for m in msgs:
                if m not in self.violations and len(self.violations) < 50:
                    self.violations.append(m)

    def check_invariants(self) -> list[str]:
        out = []
        ub, ua = self.orders.exposure()
        q = self.ledger.inventory
        if not self.risk.within_limits(q, ub, ua):
            out.append(f"reachable position [{q - ua},{q + ub}] outside +/-{self.cfg.Q}")
        net = self._inv_base + self.orders.net_fill()
        if net != q:
            out.append(f"inventory {q} != baseline + order fills {net}")
        reserved = self.orders.reserved_buy_sub(self.inst.subticks, self.inst.maker_fee_sub)
        if self.risk.credit_headroom(self.ledger.cash_sub, reserved) < 0 and reserved > 0:
            out.append("credit reservation exceeds cash plus credit")
        if self.risk.tokens < -1e-9:
            out.append("message budget went negative")
        for o in self.orders.active():             # retired orders were validated when they were last filled
            if o.filled > o.qty:
                out.append(f"order {o.cid} overfilled")
        return out

    def _log(self, now: int, view: View | None, quote: Quote | None, acts: list[Action], reasons: list[str]) -> None:
        rec = {"t": now, "book_seq": self.last_event_seq["book"], "fill_seq": self.wm["fill"],
               "ack_seq": self.wm["ack"], "q": self.ledger.inventory, "paused": self.paused,
               "gate": list(reasons), "acts": [type(a).__name__ for a in acts]}
        if view is not None and quote is not None:
            rec.update(mid=view.mid, bid=view.bid, ask=view.ask, alpha=view.alpha, V=view.V,
                       book={"bids": [list(x) for x in self.feat.bids], "asks": [list(x) for x in self.feat.asks]},
                       fv=self.feat.feature_vector(now),
                       desired_bid=quote.bid_px, desired_ask=quote.ask_px, edges=quote.info,
                       U=self.orders.exposure())
        self.decision_log.append(rec)

    def policy_stats(self) -> dict:
        s = getattr(self.policy, "stats", None)
        return s() if callable(s) else {}

    def unrealized_equity_ticks(self) -> float | None:
        return self.ledger.mark_ticks(self.feat.mid) if self.feat.bids and self.feat.asks else None
