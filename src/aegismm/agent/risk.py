"""Independent pre-trade gate. Reserves exposure BEFORE submission.

Position. With hard limit Q, position q and executable exposure U_b, U_a (sent + live +
cancel-pending, already reconciled with the filled position), any fill order keeps the position
inside [q - U_a, q + U_b]. New sizes are bounded so both endpoints stay within [-Q, Q]:
    n_b <= max(0, Q - q - U_b),   n_a <= max(0, Q + q - U_a).

Credit. Every executable buy i reserves w_i = limit_i * S + fee per lot (S = subticks, fee = worst
applicable per-lot fee, floored at 0). Headroom H = cash + K - sum_i rem_i w_i; a new bid at price p
is capped at floor(H / (p S + fee)). A fill of v lots at p_i <= limit_i debits D <= v w_i while
releasing v w_i, so headroom cannot shrink on a fill. Sells never debit cash because the Instrument
requires fees <= the minimum notional of one lot.

Messages. A hard token bucket (capacity `burst`, refill `rate`/s) that never goes negative.
Cancels and snapshot requests may use the whole bucket; new submissions must leave
`cancel_reserve_frac * burst` tokens so risk reduction is always possible.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Approval:
    n_b: int
    n_a: int
    reasons: tuple


class RiskGate:
    def __init__(self, Q: int, msgs_per_s: float, burst: float, credit_sub: int, subticks: int,
                 cancel_reserve_frac: float = 0.25) -> None:
        self.Q = Q
        self.rate = msgs_per_s
        self.burst = burst
        self.credit_sub = credit_sub
        self.subticks = subticks
        self.reserve = cancel_reserve_frac * burst
        self._tokens = float(burst)
        self._last = 0
        self.rejected = 0
        self.consumed = 0

    def capacity(self, q: int, ub: int, ua: int) -> tuple[int, int]:
        return max(0, self.Q - q - ub), max(0, self.Q + q - ua)

    def reachable(self, q: int, ub: int, ua: int) -> tuple[int, int]:
        return q - ua, q + ub

    def within_limits(self, q: int, ub: int, ua: int) -> bool:
        lo, hi = self.reachable(q, ub, ua)
        return -self.Q <= lo and hi <= self.Q

    def credit_headroom(self, cash_sub: int, reserved_buy_sub: int) -> int:
        return cash_sub + self.credit_sub - reserved_buy_sub

    def approve(self, want_b: int, want_a: int, q: int, ub: int, ua: int, cash_sub: int,
                reserved_buy_sub: int = 0, bid_px: int | None = None, fee_sub: int = 0) -> Approval:
        cb, ca = self.capacity(q, ub, ua)
        reasons = []
        nb, na = min(want_b, cb), min(want_a, ca)
        if want_b > nb:
            reasons.append("bid_capacity")
        if want_a > na:
            reasons.append("ask_capacity")
        if nb > 0 and bid_px is not None:
            per_lot = bid_px * self.subticks + max(0, fee_sub)
            room = self.credit_headroom(cash_sub, reserved_buy_sub)
            affordable = max(0, room // per_lot) if per_lot > 0 else nb
            if affordable < nb:
                nb = affordable
                reasons.append("credit")
        return Approval(nb, na, tuple(reasons))

    def _refill(self, now: int) -> None:
        if now > self._last:
            self._tokens = min(float(self.burst), self._tokens + (now - self._last) / 1e6 * self.rate)
            self._last = now

    def take_message(self, now: int, n: int = 1, priority: bool = False) -> bool:
        """priority=True is for cancels and snapshot requests (may drain the bucket); ordinary
        submissions must leave the cancel reserve. The balance never goes below zero."""
        self._refill(now)
        floor = 0.0 if priority else self.reserve
        if self._tokens - n >= floor - 1e-9:
            self._tokens -= n
            self.consumed += n
            return True
        self.rejected += 1
        return False

    def available(self, now: int) -> float:
        """Balance at `now` without spending or refilling (read-only, for observations)."""
        return min(float(self.burst), self._tokens + max(0, now - self._last) / 1e6 * self.rate)

    @property
    def tokens(self) -> float:
        return self._tokens
