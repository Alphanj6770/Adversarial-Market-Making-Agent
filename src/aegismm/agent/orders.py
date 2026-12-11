"""Order lifecycle and exposure accounting.

States: SENT (reserved, not yet acknowledged), LIVE, CANCEL_PENDING, DONE.
An order keeps contributing to executable exposure U until DONE. DONE is reached only when the
venue has said no further fills are possible AND every fill it implies has been accounted for:
  * fully filled (known fills == quantity), or
  * rejected, or
  * cancel acknowledged with venue cumulative fill c and known fills >= c.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..domain import BUY, SELL

SENT, LIVE, CANCEL_PENDING, DONE = "sent", "live", "cancel_pending", "done"


@dataclass
class ManagedOrder:
    cid: int
    side: int
    price: int
    qty: int
    state: str = SENT
    filled: int = 0
    final_cum: int | None = None        # venue-confirmed final cumulative fill (cancel/reject)
    sent_ts: int = 0
    dist: int = 0                       # ticks behind same-side best when placed (for bucketing)
    window: dict | None = field(default=None, repr=False)

    @property
    def remaining(self) -> int:
        return max(0, self.qty - self.filled)


class OrderManager:
    def __init__(self) -> None:
        self.orders: dict[int, ManagedOrder] = {}
        self._active: dict[int, ManagedOrder] = {}
        self.next_cid = 0

    # ------------------------------------------------------------ creation
    def new_order(self, side: int, price: int, qty: int, now: int, dist: int) -> ManagedOrder:
        self.next_cid += 1
        o = ManagedOrder(self.next_cid, side, price, qty, SENT, sent_ts=now, dist=dist)
        self.orders[o.cid] = o
        self._active[o.cid] = o
        return o

    # ------------------------------------------------------------ views
    def active(self) -> list[ManagedOrder]:
        return list(self._active.values())

    def working(self, side: int) -> ManagedOrder | None:
        """The order we intend to keep (SENT or LIVE) on a side, if any."""
        for o in self._active.values():
            if o.side == side and o.state in (SENT, LIVE):
                return o
        return None

    def exposure(self) -> tuple[int, int]:
        """(U_b, U_a): lots still executable including sent, live and cancel-pending orders."""
        ub = ua = 0
        for o in self._active.values():
            if o.side == BUY:
                ub += o.remaining
            else:
                ua += o.remaining
        return ub, ua

    # ------------------------------------------------------------ venue reports
    def _maybe_done(self, o: ManagedOrder) -> None:
        if o.filled >= o.qty or (o.final_cum is not None and o.filled >= o.final_cum):
            o.state = DONE
            self._active.pop(o.cid, None)

    def on_ack(self, cid: int) -> None:
        o = self.orders.get(cid)
        if o and o.state == SENT:
            o.state = LIVE

    def on_reject(self, cid: int) -> None:
        o = self.orders.get(cid)
        if o:
            o.final_cum = 0
            self._maybe_done(o)

    def on_cancel_requested(self, o: ManagedOrder) -> None:
        if o.state == LIVE:
            o.state = CANCEL_PENDING

    def on_cancel_ack(self, cid: int, cum_filled: int) -> None:
        o = self.orders.get(cid)
        if o:
            o.final_cum = cum_filled
            self._maybe_done(o)

    def on_fill(self, cid: int, qty: int) -> None:
        o = self.orders.get(cid)
        if o:
            o.filled += qty
            if o.state == SENT:
                o.state = LIVE  # a fill proves the venue accepted it
            self._maybe_done(o)

    def apply_snapshot(self, rows: tuple) -> None:
        """Authoritative order state. Venue-known orders adopt its cumulative fills; orders the
        venue has not seen yet stay SENT (their reports carry later sequence numbers)."""
        for cid, side, price, qty, cum, status in rows:
            o = self.orders.get(cid)
            if o is None:
                continue
            o.filled = max(o.filled, cum)
            if status == "done":
                o.final_cum = cum
                self._maybe_done(o)
            elif o.state == SENT:
                o.state = LIVE
