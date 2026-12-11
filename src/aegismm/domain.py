"""Typed events, intents, reports and the instrument.

Conventions: prices are integer ticks, quantities are integer lots, time is integer
microseconds, cash is an integer count of *subticks* (``Instrument.subticks`` per tick) so that
fees and transfers are exact. ``BUY = +1`` and ``SELL = -1`` double as the sign ``d`` in the math.
"""
from __future__ import annotations

from dataclasses import dataclass

BUY = 1
SELL = -1
US = 1_000_000


@dataclass(frozen=True, slots=True)
class Instrument:
    symbol: str = "SYN"
    tick_value: float = 0.01      # currency per tick per lot (lot conversion done at ingress)
    subticks: int = 100           # cash resolution; must be even so half-tick midpoints are exact
    price_min: int = 1
    price_max: int = 1_000_000
    maker_fee_sub: int = 10       # per lot, subticks (negative = rebate)
    taker_fee_sub: int = 20

    def __post_init__(self) -> None:
        if self.subticks <= 0 or self.subticks % 2:
            raise ValueError("subticks must be a positive even integer")
        if self.price_min < 1 or self.price_max <= self.price_min:
            raise ValueError("bad price band")

    @property
    def maker_fee_ticks(self) -> float:
        return self.maker_fee_sub / self.subticks


# ---------------------------------------------------------------- venue -> agent events
@dataclass(frozen=True, slots=True)
class BookUpdate:
    """Public depth: best-first (price, size) levels. Doubles as heartbeat when unchanged."""
    ts: int
    seq: int
    bids: tuple
    asks: tuple


@dataclass(frozen=True, slots=True)
class PublicTrade:
    ts: int
    seq: int
    price: int
    qty: int
    aggressor: int  # +1 buyer initiated


@dataclass(frozen=True, slots=True)
class OrderAck:
    ts: int
    seq: int
    cid: int


@dataclass(frozen=True, slots=True)
class OrderReject:
    ts: int
    seq: int
    cid: int
    reason: str


@dataclass(frozen=True, slots=True)
class CancelAck:
    """ok=False means the order was not live (already filled/unknown). cum_filled is the
    venue's cumulative fill for the order at the moment the cancel was processed."""
    ts: int
    seq: int
    cid: int
    ok: bool
    cum_filled: int


@dataclass(frozen=True, slots=True)
class FillReport:
    ts: int
    seq: int
    fill_id: int
    cid: int
    side: int
    price: int
    qty: int
    fee_sub: int


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Authoritative account snapshot with sequence watermarks of the two private streams."""
    ts: int
    ack_seq: int
    fill_seq: int
    cash_sub: int
    inventory: int
    orders: tuple  # (cid, side, price, qty, cum_filled, status) status in {"live","done"}


# ---------------------------------------------------------------- agent -> venue actions
@dataclass(frozen=True, slots=True)
class SubmitOrder:
    cid: int
    side: int
    price: int
    qty: int
    post_only: bool = True


@dataclass(frozen=True, slots=True)
class CancelOrder:
    cid: int


@dataclass(frozen=True, slots=True)
class RequestSnapshot:
    pass


Action = SubmitOrder | CancelOrder | RequestSnapshot
