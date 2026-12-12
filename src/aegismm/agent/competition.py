"""Public competition signals from delivered book updates, delivered trades and the agent's own orders (M2.2, M3).

Nothing here identifies a rival. Displayed size is anonymous, so "external" means displayed size minus the agent's own
confirmed remaining size, and every update that could contain an unconfirmed own action is skipped, not guessed.

    R, D   positive / negative external size changes at an unchanged best price, decayed with a 1 s half-life. The book
           that shows a trade arrives before the report that the trade was ours, and at that moment our own fill looks like
           external depletion. When the report arrives, the comparison of that book is corrected
    z      (R - D) / (1 + R + D) in (-1, 1): replenishment minus depletion
    ahead  estimated lots queued before our order: trades at our price remove from the front; other removals are
           allocated by the mean of the uniform-cancellation law, c K / D (exact queue position is not observable)"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..domain import BUY, SELL, BookUpdate, PublicTrade
from .orders import CANCEL_PENDING, SENT

HALF_LIFE_S = 1.0
GRACE_US = 100_000               # venue time for which a comparison stays open to correction by a late fill report
FEATURES = ("refill_bid", "refill_ask", "refill_ok_bid", "refill_ok_ask", "moves_bid/4", "moves_ask/4", "best_age_bid/5",
            "best_age_ask/5", "ahead_bid", "ahead_ask", "ahead_ok_bid", "ahead_ok_ask")       # appended by ObservationV2


@dataclass
class _Side:
    price: int | None = None
    ext: int = 0
    sig: tuple = ()
    R: float = 0.0
    D: float = 0.0
    moves: float = 0.0              # decayed count of best-price changes
    t: int = 0
    since: int = 0                  # venue time at which this best price was first seen
    ok: bool = False                # at least two comparable updates at this price
    trade: int | None = None        # last trade at this price while we had confirmed lots there
    books: list = field(default_factory=list)       # (venue time, external change) of the recent comparisons

    def decay(self, ts: int) -> None:
        d = 2.0 ** (-max(0, ts - self.t) / 1e6 / HALF_LIFE_S)
        self.R, self.D, self.moves, self.t = self.R * d, self.D * d, self.moves * d, max(ts, self.t)


@dataclass
class _Queue:
    cid: int
    side: int
    price: int
    ahead: float
    shown: int                      # displayed size at our price in the last book used, including our confirmed size
    ours: int                       # our confirmed remaining size inside `shown`
    traded: int = 0                 # trades at our price not yet explained by a book update
    known: bool = True              # False once our price has been outside the delivered depth
    ts: int = -1                    # venue time of the last book used


def _only_filled(old: tuple, new: tuple) -> bool:
    """The own orders at a price changed through fills alone: nothing new, nothing larger, no state change, and no order
    that was already being cancelled (it could have disappeared for that reason)."""
    was = {cid: (rem, state) for cid, rem, state in old}
    return (old != new and all(st != CANCEL_PENDING for _, st in was.values())
            and all(c in was and st == was[c][1] and rem <= was[c][0] for c, rem, st in new))


class CompetitionTracker:
    def __init__(self) -> None:
        self.orders = None
        self.reset()

    def reset(self) -> None:
        self.side = {BUY: _Side(), SELL: _Side()}
        self.queue: dict[int, _Queue] = {}
        self.epoch: int | None = None
        self.levels = {BUY: {}, SELL: {}}

    # ------------------------------------------------------------ ingestion (hooked into the engine's public stream)
    def on_public(self, ev, now: int, orders, epoch: int) -> None:
        if self.epoch is not None and epoch != self.epoch:
            self.reset()                        # a feed gap breaks every comparison between consecutive books
        self.epoch, self.orders = epoch, orders
        self._track(orders)
        self._own_fills()
        if isinstance(ev, PublicTrade):
            s = self.side[-ev.aggressor]
            if ev.price == s.price and self._own(orders, -ev.aggressor, ev.price)[0] > 0:
                s.trade = ev.ts
            for q in self.queue.values():
                if q.price == ev.price and ev.aggressor == -q.side and ev.ts > q.ts:        # else the last book already shows it
                    q.ahead = max(0.0, q.ahead - ev.qty)
                    q.traded += ev.qty
            return
        if isinstance(ev, BookUpdate):
            self._on_book(ev, orders)

    def _own_fills(self) -> None:
        """Our fill of f lots was reported. If the book that shows it has already been compared, f lots of its external
        change were ours: redo that comparison and lift the reference. If not, the next comparison is right by itself."""
        for side, s in self.side.items():
            if s.price is None or s.trade is None or self.orders is None:
                continue
            _, sig, _ = self._own(self.orders, side, s.price)
            if not _only_filled(s.sig, sig):
                continue
            f = sum(r for _, r, _ in s.sig) - sum(r for _, r, _ in sig)
            hit = next(((t, c) for t, c in s.books if t >= s.trade), None)
            if hit is not None:
                t, c = hit
                d = 2.0 ** (-(s.t - t) / 1e6 / HALF_LIFE_S)
                s.R += d * (max(0, c + f) - max(0, c))
                s.D = max(0.0, s.D + d * (max(0, -c - f) - max(0, -c)))
                s.ext += f
            s.sig, s.trade, s.books = sig, None, []

    def _own(self, orders, side: int, price: int) -> tuple[int, tuple, bool]:
        """(confirmed own lots at the price, signature, ambiguous). An unacknowledged order or cancel is ambiguous:
        the venue may or may not have processed it when it printed this book."""
        rows = [(o.cid, o.remaining, o.state) for o in orders.active() if o.side == side and o.price == price]
        return (sum(r for _, r, s in rows if s != SENT), tuple(rows), any(s in (SENT, CANCEL_PENDING) for _, _, s in rows))

    def _on_book(self, ev: BookUpdate, orders) -> None:
        valid = bool(ev.bids and ev.asks and ev.bids[0][0] < ev.asks[0][0])
        for side, lv in ((BUY, ev.bids), (SELL, ev.asks)):
            s = self.side[side]
            self.levels[side] = dict(lv)
            if not valid:
                self.side[side] = _Side(t=ev.ts)
                continue
            price, size = lv[0]
            own, sig, amb = self._own(orders, side, price)
            ext = max(0, size - own)
            s.decay(ev.ts)
            if price != s.price:
                s.moves += 0.0 if s.price is None else 1.0
                s.price, s.R, s.D, s.since, s.ok, s.trade, s.books = price, 0.0, 0.0, ev.ts, False, None, []
            elif not amb and sig == s.sig:
                s.R += max(0, ext - s.ext)
                s.D += max(0, s.ext - ext)
                s.ok = True
                s.books = [b for b in s.books if b[0] >= ev.ts - GRACE_US] + [(ev.ts, ext - s.ext)]
            else:
                s.trade, s.books = None, []
            s.ext, s.sig = ext, sig
        self._queues(orders, ev.ts)

    def _queues(self, orders, ts: int) -> None:
        live = {o.cid: o for o in orders.active()}
        for cid in [c for c in self.queue if c not in live]:
            del self.queue[cid]
        for cid, q in self.queue.items():
            o = live[cid]
            if not self._visible(q.side, q.price):
                q.known = False
                continue
            size, ours, q.ts = self.levels[q.side].get(q.price, 0), o.remaining, ts
            if o.state == SENT:
                q.traded = 0                    # not resting yet as far as we know: re-anchor, do not deplete
                q.ahead, q.shown, q.ours, q.known = float(size), size, 0, True
                continue
            drop = (q.shown - q.ours) - (size - ours)                     # external lots that left (or joined, if < 0)
            cancelled = max(0, drop - q.traded)
            ext = max(1, q.shown - q.ours)
            q.ahead = max(0.0, min(q.ahead - cancelled * q.ahead / ext, float(max(0, size - ours))))
            q.shown, q.ours, q.traded = size, ours, 0

    def _track(self, orders) -> None:
        """Register orders created since the last event, so `ahead` starts from the book they were sent against."""
        for o in orders.active():
            if o.cid not in self.queue:
                size = self.levels[o.side].get(o.price, 0)
                self.queue[o.cid] = _Queue(o.cid, o.side, o.price, float(size), size, 0, self._visible(o.side, o.price))

    def _visible(self, side: int, price: int) -> bool:
        """The price is at or inside the worst delivered level, so an absent level is an empty one."""
        lv = self.levels[side]
        return bool(lv) and (price >= min(lv) if side == BUY else price <= max(lv))

    # ------------------------------------------------------------ decision-time view
    def z(self, side: int, now: int) -> tuple[float, float]:
        """(replenishment proxy, 1.0 when available). Unavailable reads as 0."""
        self._own_fills()
        s = self.side[side]
        if not s.ok:
            return 0.0, 0.0
        d = 2.0 ** (-max(0, now - s.t) / 1e6 / HALF_LIFE_S)
        r, dd = s.R * d, s.D * d
        return (r - dd) / (1 + r + dd), 1.0

    def moves(self, side: int, now: int) -> float:
        s = self.side[side]
        return s.moves * 2.0 ** (-max(0, now - s.t) / 1e6 / HALF_LIFE_S)

    def best_age_s(self, side: int, now: int) -> float:
        s = self.side[side]
        return max(0.0, (now - s.since) / 1e6) if s.price is not None else 0.0

    def ahead(self, cid: int) -> float | None:
        q = self.queue.get(cid)
        return q.ahead if q is not None and q.known else None

    def features(self, now: int) -> tuple[float, ...]:
        """In the order of FEATURES. Ages saturate at one, a missing queue estimate reads 0 with its bit down."""
        z = [self.z(s, now) for s in (BUY, SELL)]
        w = [self.orders.working(s) if self.orders is not None else None for s in (BUY, SELL)]
        a = [None if o is None else self.ahead(o.cid) for o in w]
        return (z[0][0], z[1][0], z[0][1], z[1][1], self.moves(BUY, now) / 4, self.moves(SELL, now) / 4,
                min(1.0, self.best_age_s(BUY, now) / 5), min(1.0, self.best_age_s(SELL, now) / 5),
                *(0.0 if v is None else math.log1p(v) / 2 for v in a), *(float(v is not None) for v in a))
