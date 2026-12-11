"""The local venue: matching, exact ledger, event log and delayed delivery to subscribers."""
from __future__ import annotations

from ..config import LatencyCfg
from ..domain import (BUY, SELL, US, BookUpdate, CancelAck, FillReport, Instrument, OrderAck,
                      OrderReject, PublicTrade, Snapshot)
from .book import Book, Fill, VenueLedger
from .kernel import Kernel, Recorder, RngStreams


class Subscriber:
    """Transport from the venue to one agent. Four streams (book, trade, ack, fill) each keep a
    monotone delivery clock, so order is preserved within a stream but streams may overtake
    each other, e.g. a cancel ack can arrive before an earlier fill report."""

    def __init__(self, owner: int, deliver, lat: LatencyCfg, rng, prio: int) -> None:
        self.owner = owner
        self.deliver = deliver          # callable(event, now_us)
        self.lat = lat
        self.rng = rng
        self.prio = prio
        self.seq = {"book": 0, "trade": 0, "ack": 0, "fill": 0}
        self.last = {"book": 0, "trade": 0, "ack": 0, "fill": 0, "snap": 0}
        self.dropped = 0

    def _delay(self, stream: str) -> int:
        base = {"book": self.lat.book_ms, "trade": self.lat.trade_ms, "ack": self.lat.ack_ms,
                "fill": self.lat.fill_ms, "snap": max(self.lat.ack_ms, self.lat.fill_ms) + self.lat.jitter_ms + 1.0}[stream]
        j = self.rng.uniform(0.0, self.lat.jitter_ms) if self.lat.jitter_ms > 0 else 0.0
        return int((base + j) * 1000)

    def _snap_floor(self) -> int:
        # local protocol guarantee: a snapshot is delivered after every private event created before it
        return max(self.last["ack"], self.last["fill"], self.last["snap"])

    def send(self, k: Kernel, stream: str, now: int, factory) -> None:
        seq = 0
        if stream != "snap":
            self.seq[stream] += 1
            seq = self.seq[stream]
        ev = factory(now, seq)
        if stream in ("ack", "fill") and self._dropped(now):
            self.dropped += 1
            return
        t = max(self.last[stream], now + self._delay(stream))
        if stream == "snap":
            t = max(t, self._snap_floor() + 1000)
        self.last[stream] = t
        k.at(t, self.deliver, ev, t, prio=self.prio)
        if stream == "fill" and self.lat.fill_dup_prob > 0 and self.rng.random() < self.lat.fill_dup_prob:
            t2 = t + 1000
            self.last[stream] = max(self.last[stream], t2)
            k.at(t2, self.deliver, ev, t2, prio=self.prio)

    def _dropped(self, now: int) -> bool:
        a, b = self.lat.drop_private_from_s, self.lat.drop_private_to_s
        return a >= 0 and a * US <= now < b * US


class Exchange:
    def __init__(self, kernel: Kernel, inst: Instrument, rng: RngStreams, lat: LatencyCfg,
                 recorder: Recorder, hard_limits: dict[int, int] | None = None, meta: dict | None = None) -> None:
        self.k = kernel
        self.inst = inst
        self.rng = rng
        self.lat = lat
        self.rec = recorder
        self.book = Book(inst)
        self.ledger = VenueLedger(inst)
        self.subs: dict[int, Subscriber] = {}
        self._sub_orders: dict[int, list] = {}
        self.hard_limits = hard_limits or {}
        self.violations: dict[int, int] = {}
        self.mid_ts: list[int] = []
        self.mid_val: list[float] = []
        self.fills_by_owner: dict[int, list[tuple]] = {}
        self._last_top: tuple | None = None
        self._last_mid = "unset"
        self.trade_count = 0
        self.frozen = False
        self.post_cutoff_rejects = 0
        self._rejected: dict[int, list] = {}
        self._max_cid: dict[int, int] = {}
        self._snap_gen = 0
        # versioned header so replay can validate the instrument and fee schedule it is replaying
        self.rec.emit("hdr", 2, {"subticks": inst.subticks, "price_min": inst.price_min, "price_max": inst.price_max,
                                 "maker_fee_sub": inst.maker_fee_sub, "taker_fee_sub": inst.taker_fee_sub,
                                 **(meta or {})})

    # ------------------------------------------------------------ wiring
    def subscribe(self, owner: int, deliver, prio: int = 5, lat: LatencyCfg | None = None) -> Subscriber:
        s = Subscriber(owner, deliver, lat or self.lat, self.rng.get(f"transport/{owner}"), prio)
        self.subs[owner] = s
        self._sub_orders[owner] = []
        self._rejected[owner] = []
        self.fills_by_owner[owner] = []
        return s

    def start_heartbeat(self, until: int) -> None:
        step = int(self.lat.heartbeat_ms * 1000)

        def beat(t: int) -> None:
            self._publish_book(t, force=True)
            if t + step <= until:
                self.k.at(t + step, beat, t + step, prio=9)

        self.k.at(0, beat, 0, prio=9)

    # ------------------------------------------------------------ commands
    def submit(self, owner: int, cid: int, side: int, price: int, qty: int, post_only: bool, now: int) -> None:
        if self.frozen:
            self.post_cutoff_rejects += 1
            return
        self.rec.emit("cmd", now, "limit", owner, cid, side, price, qty, int(post_only))
        ok, reason, fills = self.book.limit(owner, cid, side, price, qty, post_only)
        sub = self.subs.get(owner)
        if sub:
            if isinstance(cid, int):
                self._max_cid[owner] = max(self._max_cid.get(owner, 0), cid)
            if ok:
                self._sub_orders[owner].append(self.book.orders[(owner, cid)])
                sub.send(self.k, "ack", now, lambda ts, seq: OrderAck(ts, seq, cid))
            else:
                if reason != "duplicate_id":
                    self._rejected[owner].append((cid, side, price, qty, 0, "rejected"))
                sub.send(self.k, "ack", now, lambda ts, seq: OrderReject(ts, seq, cid, reason))
        self._after(fills, now)

    def ioc(self, owner: int, cid: int, side: int, qty: int, limit: int | None, now: int) -> None:
        if self.frozen:
            self.post_cutoff_rejects += 1
            return
        self.rec.emit("cmd", now, "ioc", owner, cid, side, -1 if limit is None else limit, qty, 0)
        ok, _, fills = self.book.ioc(owner, cid, side, qty, limit)
        self._after(fills, now)

    def cancel(self, owner: int, cid: int, now: int) -> None:
        if self.frozen:
            self.post_cutoff_rejects += 1
            return
        self.rec.emit("cmd", now, "cancel", owner, cid, 0, 0, 0, 0)
        ok, cum = self.book.cancel(owner, cid)
        sub = self.subs.get(owner)
        if sub:
            sub.send(self.k, "ack", now, lambda ts, seq: CancelAck(ts, seq, cid, ok, cum))
        self._after([], now)

    def cancel_owner(self, owner: int, now: int) -> None:
        """Venue-side sweep at episode end (no acknowledgements)."""
        for o in [o for o in self.book.orders.values() if o.owner == owner and o.live]:
            self.rec.emit("cmd", now, "cancel", owner, o.cid, 0, 0, 0, 0)
            self.book.cancel(owner, o.cid)

    def request_snapshot(self, owner: int, now: int) -> None:
        if self.frozen:
            return
        sub = self.subs[owner]
        orders = tuple((o.cid, o.side, o.price, o.qty, o.qty - o.rem, "live" if o.live else "done")
                       for o in self._sub_orders[owner]) + tuple(self._rejected[owner])
        cash, inv = self.ledger.cash[owner], self.ledger.inv[owner]
        a, f = sub.seq["ack"], sub.seq["fill"]
        wm = self._max_cid.get(owner, 0)
        self._snap_gen += 1
        gen = self._snap_gen
        sub.send(self.k, "snap", now, lambda ts, seq: Snapshot(ts, a, f, cash, inv, orders, wm, gen))

    # ------------------------------------------------------------ internals
    def _after(self, fills: list[Fill], now: int) -> None:
        mid_idx = len(self.mid_ts)   # mid changes already applied before these fills
        for f in fills:
            self.trade_count += 1
            self.ledger.apply(f)
            m = f.maker
            self.rec.emit("fill", now, f.fill_id, f.price, f.qty, m.owner, m.cid, f.taker_owner, f.taker_cid, f.taker_side)
            for owner, cid, side, fee, maker in ((m.owner, m.cid, m.side, f.maker_fee_sub, 1),
                                                 (f.taker_owner, f.taker_cid, f.taker_side, f.taker_fee_sub, 0)):
                lim = self.hard_limits.get(owner)
                if lim is not None and abs(self.ledger.inv[owner]) > lim:
                    self.violations[owner] = self.violations.get(owner, 0) + 1
                log = self.fills_by_owner.get(owner)
                if log is not None:
                    log.append((now, side, f.price, f.qty, fee, maker, cid, f.fill_id, mid_idx))
                sub = self.subs.get(owner)
                if sub:
                    sub.send(self.k, "fill", now, lambda ts, seq, f=f, cid=cid, side=side, fee=fee:
                             FillReport(ts, seq, f.fill_id, cid, side, f.price, f.qty, fee))
            for sub in self.subs.values():
                sub.send(self.k, "trade", now, lambda ts, seq, f=f: PublicTrade(ts, seq, f.price, f.qty, f.taker_side))
        self._publish_book(now, force=False)

    def _publish_book(self, now: int, force: bool) -> None:
        bids, asks = self.book.depth(3)
        top = (bids, asks)
        changed = top != self._last_top
        if changed:
            self._last_top = top
            mid = (bids[0][0] + asks[0][0]) / 2 if (bids and asks) else None   # None = no valid two-sided mark
            if mid != self._last_mid:
                self._last_mid = mid
                self.mid_ts.append(now)
                self.mid_val.append(mid)
        if changed or force:
            for sub in self.subs.values():
                sub.send(self.k, "book", now, lambda ts, seq: BookUpdate(ts, seq, bids, asks))

    # ------------------------------------------------------------ truth helpers
    def mid_at(self, t: int) -> float | None:
        """Venue midpoint in force at time t; None while the book has no valid two-sided mark."""
        from bisect import bisect_right
        i = bisect_right(self.mid_ts, t)
        return self.mid_val[i - 1] if i else None
