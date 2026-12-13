"""Order lifecycle and exposure accounting.

States: SENT (reserved, not yet acknowledged), LIVE, CANCEL_PENDING, DONE.
An order keeps contributing to executable exposure U until DONE. DONE is reached only when the
venue has said no further fills are possible AND every fill it implies has been accounted for:
  * fully filled (known fills == quantity), or
  * rejected, or
  * cancel acknowledged with venue cumulative fill c and known fills >= c.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import BUY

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
    base_filled: int = 0                # fills already inside the ledger baseline (set at reconcile)
    cancel_ts: int | None = None        # when a cancel was requested (timeout detection)
    adopted: bool = False               # discovered from a snapshot, not created by this engine
    reject_reason: str | None = None
    rejected: bool = False

    @property
    def remaining(self) -> int:
        return max(0, self.qty - self.filled)


def price_keeps(side: int, live: int, want: int, hysteresis: int) -> bool:
    """Whether a working order stays where it is when the policy asks for `want`. Shared by the engine and the session guard."""
    return (0 <= want - live <= hysteresis) if side == BUY else (0 <= live - want <= hysteresis)


class OrderManager:
    def __init__(self) -> None:
        self.orders: dict[int, ManagedOrder] = {}
        self._active: dict[int, ManagedOrder] = {}
        self._done_net = 0          # sum of side*(filled-base_filled) over retired orders (keeps checks O(active))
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
        if o.state != DONE and (o.filled >= o.qty or (o.final_cum is not None and o.filled >= o.final_cum)):
            o.state = DONE
            self._active.pop(o.cid, None)
            self._done_net += o.side * (o.filled - o.base_filled)

    def on_ack(self, cid: int) -> None:
        o = self.orders.get(cid)
        if o and o.state == SENT:
            o.state = LIVE

    def on_reject(self, cid: int, reason: str | None = None) -> None:
        o = self.orders.get(cid)
        if o:
            o.reject_reason, o.rejected = reason, True
            o.final_cum = o.filled if o.filled else 0
            self._maybe_done(o)

    def on_cancel_requested(self, o: ManagedOrder, now: int = 0) -> None:
        if o.state == LIVE:
            o.state = CANCEL_PENDING
            o.cancel_ts = now

    def on_cancel_ack(self, cid: int, cum_filled: int) -> None:
        o = self.orders.get(cid)
        if o:
            o.final_cum = cum_filled
            self._maybe_done(o)

    def on_fill(self, cid: int, qty: int) -> None:
        o = self.orders.get(cid)
        if o:
            o.filled += qty
            if o.state == DONE:
                self._done_net += o.side * qty      # late but validated fill on a retired order
            if o.state == SENT:
                o.state = LIVE  # a fill proves the venue accepted it
            self._maybe_done(o)

    def reserved_buy_sub(self, subticks: int, fee_sub: int) -> int:
        """Credit reserved by every executable buy at its own limit price plus the worst fee."""
        tot = 0
        for o in self._active.values():
            if o.side == BUY:
                tot += o.remaining * (o.price * subticks + max(0, fee_sub))
        return tot

    def apply_snapshot(self, rows: tuple, submit_wm: int) -> list[int]:
        """Adopt authoritative order state (rows already validated by the engine). Orders with a
        client id above the venue's submit watermark are still in flight and stay SENT. Returns the
        ids at or below the watermark that the venue does not know: an integrity problem."""
        known = set()
        for cid, side, price, qty, cum, status in rows:
            known.add(cid)
            o = self.orders.get(cid)
            if o is None:
                if status != "live":
                    continue
                o = ManagedOrder(cid, side, price, qty, LIVE, filled=cum, adopted=True)
                self.orders[cid] = o
                self._active[cid] = o
                self.next_cid = max(self.next_cid, cid)
                continue
            o.filled = cum                      # the snapshot covers every report applied so far, see AgentEngine._on_snapshot
            if status in ("done", "rejected"):
                o.final_cum = cum
                self._maybe_done(o)
            elif o.state == DONE:               # an earlier report was wrong: the order still rests, so its exposure comes back
                o.state, o.final_cum, o.reject_reason, o.rejected, o.cancel_ts = LIVE, None, None, False, None
                self._active[cid] = o
            elif o.state == SENT:
                o.state = LIVE
        return [cid for cid, o in self._active.items() if cid <= submit_wm and cid not in known]

    def net_fill(self) -> int:
        """sum side*(filled - base_filled) over every order, in O(active orders)."""
        return self._done_net + sum(o.side * (o.filled - o.base_filled) for o in self._active.values())

    def rebase(self) -> None:
        for o in self.orders.values():
            o.base_filled = o.filled
        self._done_net = 0
