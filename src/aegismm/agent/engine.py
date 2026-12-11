"""Single-writer agent engine. Consumes delivered events, emits actions, owns all agent state.

The engine sees only what the venue delivers (public book/trades, its own acknowledgements and
fills). It never touches the simulator, so identical delivered history gives identical decisions.
"""
from __future__ import annotations

import random

from ..config import AgentCfg
from ..domain import (BUY, SELL, Action, BookUpdate, CancelAck, CancelOrder, FillReport, Instrument,
                      OrderAck, OrderReject, PublicTrade, RequestSnapshot, Snapshot, SubmitOrder)
from .features import Features, dist_bucket
from .fillmodel import FillModel, key_of
from .ledger import Ledger
from .orders import CANCEL_PENDING, LIVE, SENT, OrderManager
from .policies import Policy, Quote, View
from .risk import RiskGate


class AgentEngine:
    def __init__(self, cfg: AgentCfg, inst: Instrument, policy: Policy, seed: int = 0,
                 t_end_us: int = 10**15, name: str = "agent") -> None:
        self.cfg = cfg
        self.inst = inst
        self.policy = policy
        self.name = name
        self.t_end = t_end_us
        self.rng = random.Random(seed)
        self.ledger = Ledger(inst)
        self.orders = OrderManager()
        self.risk = RiskGate(cfg.Q, cfg.msgs_per_s, cfg.msg_burst, cfg.credit_sub, inst.subticks)
        self.feat = Features(cfg)
        self.wm = {"ack": 0, "fill": 0}
        self.paused = False
        self._need_snapshot = False
        self._snapshot_pending = False
        self._buffer: list = []
        self.counters: dict[str, int] = {}
        self.decision_log: list[dict] = []
        self.exposure_log: list[tuple] = []
        self._windows: dict[int, dict] = {}
        self._closed: list[dict] = []
        self._fill_ts: dict[int, list[int]] = {}
        self.violations: list[str] = []
        self.decision_ns: list[int] = []
        self.dt_us = cfg.decision_ms * 1000
        self.last_event_seq = {"book": 0, "fill": 0, "ack": 0}

    # ------------------------------------------------------------ helpers
    def _count(self, key: str, n: int = 1) -> None:
        self.counters[key] = self.counters.get(key, 0) + n

    # ------------------------------------------------------------ event reducer
    def on_event(self, ev, now: int) -> None:
        if isinstance(ev, BookUpdate):
            self.feat.on_book(ev, now)
            self.last_event_seq["book"] = ev.seq
        elif isinstance(ev, PublicTrade):
            self.feat.on_trade(ev)
        elif isinstance(ev, Snapshot):
            self._on_snapshot(ev, now)
        else:
            self._on_private(ev, now)
        if self.cfg.check_invariants:
            self.violations.extend(self.check_invariants())

    def _on_private(self, ev, now: int) -> None:
        stream = "fill" if isinstance(ev, FillReport) else "ack"
        if self.paused:
            self._buffer.append((ev, now))
            return
        last = self.wm[stream]
        if ev.seq <= last:
            self._count("duplicate_private")
            return
        if ev.seq > last + 1:
            self._count("gap")
            self.paused = True
            self._need_snapshot = True
            self._buffer.append((ev, now))
            return
        self.wm[stream] = ev.seq
        self.last_event_seq[stream] = ev.seq
        self._apply_private(ev, now)

    def _apply_private(self, ev, now: int) -> None:
        if isinstance(ev, OrderAck):
            self.orders.on_ack(ev.cid)
        elif isinstance(ev, OrderReject):
            self._count(f"reject_{ev.reason}")
            self.orders.on_reject(ev.cid)
        elif isinstance(ev, CancelAck):
            self.orders.on_cancel_ack(ev.cid, ev.cum_filled)
        elif isinstance(ev, FillReport):
            if self.ledger.apply_fill(ev):
                o = self.orders.orders.get(ev.cid)
                self.orders.on_fill(ev.cid, ev.qty)
                bucket = dist_bucket(o.dist) if o else 1
                self.feat.register_fill(ev.ts, ev.side, bucket)
                self._fill_ts.setdefault(ev.cid, []).append(ev.ts)
            else:
                self._count("duplicate_fill")

    def _on_snapshot(self, ev: Snapshot, now: int) -> None:
        self._snapshot_pending = False
        self.ledger.reset_to(ev.cash_sub, ev.inventory)
        self.orders.apply_snapshot(ev.orders)
        self.wm = {"ack": ev.ack_seq, "fill": ev.fill_seq}
        self.paused = False
        self._need_snapshot = False
        self._count("reconciled")
        buf, self._buffer = self._buffer, []
        for e, n in buf:
            self._on_private(e, n)

    # ------------------------------------------------------------ decision
    def decide(self, now: int) -> list[Action]:
        acts: list[Action] = []
        self._close_windows(now)
        if self.paused:
            if self._need_snapshot and not self._snapshot_pending:
                acts.append(RequestSnapshot())
                self._snapshot_pending = True
            return acts
        f = self.feat
        f.observe_vol(now)
        remaining = (self.t_end - now) / 1e6
        fresh = f.fresh(now)
        reasons: list[str] = []
        quote: Quote | None = None
        view: View | None = None
        if not fresh:
            reasons.append("stale_or_crossed_book")
        elif remaining <= self.cfg.final_cancel_s:
            reasons.append("final_cancel")
        else:
            view = self._view(now, remaining)
            quote = self.policy.quote(view)
            quote = self._terminal_adjust(quote, remaining)
        self._reconcile(quote, view, now, acts, reasons)
        self._open_windows(view, now)
        if self.cfg.log_decisions:
            self._log(now, view, quote, acts, reasons)
        if self.cfg.check_invariants:
            self.violations.extend(self.check_invariants())
        return acts

    def _view(self, now: int, remaining: float) -> View:
        f, cfg = self.feat, self.cfg
        ub, ua = self.orders.exposure()
        nb, na = self.risk.capacity(self.ledger.inventory, ub, ua)
        wb, wa = self.orders.working(BUY), self.orders.working(SELL)
        return View(
            now=now, remaining_s=remaining, mid=f.mid, bid=f.bids[0][0], ask=f.asks[0][0],
            bsz=f.bids[0][1], asz=f.asks[0][1], bids=f.bids, asks=f.asks, q=self.ledger.inventory,
            V=f.V, alpha=f.alpha(), n_b=nb, n_a=na, fee=self.inst.maker_fee_ticks, cfg=cfg,
            live_bid=wb.price if wb else None, live_ask=wa.price if wa else None,
            loss=lambda side, dist: f.adverse_loss(side, dist, now), rng=self.rng,
            price_min=self.inst.price_min, price_max=self.inst.price_max)

    def _terminal_adjust(self, q: Quote, remaining: float) -> Quote:
        if remaining > self.cfg.drain_s:
            return q
        inv = self.ledger.inventory
        if inv > 0:
            q.bid_sz = 0
            q.ask_sz = min(q.ask_sz, inv)
        elif inv < 0:
            q.ask_sz = 0
            q.bid_sz = min(q.bid_sz, -inv)
        else:
            q.bid_sz = q.ask_sz = 0
        return q

    def _keep_ok(self, side: int, live: int, want: int) -> bool:
        h = self.cfg.hysteresis
        return (0 <= want - live <= h) if side == BUY else (0 <= live - want <= h)

    def _reconcile(self, quote: Quote | None, view: View | None, now: int, acts: list[Action],
                   reasons: list[str]) -> None:
        want = {BUY: (None, 0), SELL: (None, 0)}
        if quote is not None:
            want = {BUY: (quote.bid_px, quote.bid_sz), SELL: (quote.ask_px, quote.ask_sz)}
        keep = {BUY: False, SELL: False}
        # phase 1: cancels. A cancel keeps its exposure reserved until the venue confirms.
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
                    self.orders.on_cancel_requested(w)
                    win = self._windows.get(w.cid)
                    if win and now < win["t1"]:
                        win["interrupted"] = True
                else:
                    reasons.append("rate_limit_cancel")
                    keep[side] = True
            else:
                keep[side] = True   # SENT: wait for the acknowledgement before touching it
        # phase 2: submissions, after reserving exposure through the gate
        ub, ua = self.orders.exposure()
        q = self.ledger.inventory
        for side in (BUY, SELL):
            px, sz = want[side]
            if keep[side] or px is None or sz <= 0 or self.orders.working(side) is not None:
                continue
            if self.paused:
                break
            ap = self.risk.approve(sz if side == BUY else 0, sz if side == SELL else 0, q, ub, ua,
                                   self.ledger.cash_sub, px)
            n = ap.n_b if side == BUY else ap.n_a
            reasons.extend(f"gate:{r}" for r in ap.reasons if (r.startswith("bid") == (side == BUY)) or r == "credit")
            if n <= 0:
                continue
            if not self.risk.take_message(now):
                reasons.append("rate_limit_submit")
                continue
            dist = (view.dist(side, px) if view else 0)
            o = self.orders.new_order(side, px, n, now, dist)
            acts.append(SubmitOrder(o.cid, side, px, n, True))
            if side == BUY:
                ub += n
            else:
                ua += n

    # ------------------------------------------------------------ exposure windows (fill model)
    def _open_windows(self, view: View | None, now: int) -> None:
        if view is None:
            return
        for side in (BUY, SELL):
            w = self.orders.working(side)
            if w is None:
                continue
            win = self._windows.get(w.cid)
            if win is not None and win["t1"] > now:
                continue
            kept = w.sent_ts < now
            depth = view.level(side, w.price) - (w.remaining if kept else 0)
            win = {"cid": w.cid, "t0": now, "t1": now + self.dt_us, "interrupted": False,
                   "key": key_of(side, view.dist(side, w.price), max(0, depth), kept)}
            self._windows[w.cid] = win

    def _close_windows(self, now: int) -> None:
        for cid, win in list(self._windows.items()):
            if win["t1"] <= now:
                self._closed.append(win)
                del self._windows[cid]
        lag = 2 * self.dt_us
        still = []
        for win in self._closed:
            if now >= win["t1"] + lag:
                ts = self._fill_ts.get(win["cid"], ())
                filled = any(win["t0"] < t <= win["t1"] for t in ts)
                self.exposure_log.append((win["key"], filled, win["interrupted"]))
            else:
                still.append(win)
        self._closed = still

    def finalize(self) -> None:
        """End of episode: open windows are censored."""
        for win in list(self._windows.values()) + self._closed:
            self.exposure_log.append((win["key"], False, True))
        self._windows.clear()
        self._closed = []

    def fill_model(self, model: FillModel | None = None) -> FillModel:
        m = model or FillModel()
        for key, filled, interrupted in self.exposure_log:
            m.add(key, filled, interrupted)
        return m

    # ------------------------------------------------------------ audit
    def check_invariants(self) -> list[str]:
        out = []
        ub, ua = self.orders.exposure()
        q = self.ledger.inventory
        if not self.risk.within_limits(q, ub, ua):
            out.append(f"reachable position [{q - ua},{q + ub}] outside +/-{self.cfg.Q}")
        if self.counters.get("reconciled", 0) == 0:
            net = sum(o.side * o.filled for o in self.orders.orders.values())
            if net != q:
                out.append(f"inventory {q} != sum of order fills {net}")
        return out

    def _log(self, now: int, view: View | None, quote: Quote | None, acts: list[Action], reasons: list[str]) -> None:
        rec = {"t": now, "book_seq": self.last_event_seq["book"], "fill_seq": self.wm["fill"],
               "ack_seq": self.wm["ack"], "q": self.ledger.inventory, "paused": self.paused,
               "gate": list(reasons), "acts": [type(a).__name__ for a in acts]}
        if view is not None and quote is not None:
            rec.update(mid=view.mid, bid=view.bid, ask=view.ask, alpha=view.alpha, V=view.V,
                       fv=self.feat.feature_vector(),
                       desired_bid=quote.bid_px, desired_ask=quote.ask_px, edges=quote.info,
                       U=self.orders.exposure())
        self.decision_log.append(rec)

    def unrealized_equity_ticks(self) -> float | None:
        return self.ledger.mark_ticks(self.feat.mid) if self.feat.bids and self.feat.asks else None
