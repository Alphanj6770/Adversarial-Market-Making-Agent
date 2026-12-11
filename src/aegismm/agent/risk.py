"""Independent pre-trade gate. Reserves exposure BEFORE submission.

With hard limit Q, position q and executable exposure U_b, U_a (sent + live + cancel-pending,
already reconciled with filled position), any fill order keeps position inside
[q - U_a, q + U_b]. New sizes are bounded so both endpoints stay within [-Q, Q]:
    n_b <= max(0, Q - q - U_b),   n_a <= max(0, Q + q - U_a).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Approval:
    n_b: int
    n_a: int
    reasons: tuple


class RiskGate:
    def __init__(self, Q: int, msgs_per_s: float, burst: float, credit_sub: int, subticks: int) -> None:
        self.Q = Q
        self.rate = msgs_per_s
        self.burst = burst
        self.credit_sub = credit_sub
        self.subticks = subticks
        self._tokens = burst
        self._last = 0
        self.rejected = 0

    def capacity(self, q: int, ub: int, ua: int) -> tuple[int, int]:
        return max(0, self.Q - q - ub), max(0, self.Q + q - ua)

    def reachable(self, q: int, ub: int, ua: int) -> tuple[int, int]:
        return q - ua, q + ub

    def within_limits(self, q: int, ub: int, ua: int) -> bool:
        lo, hi = self.reachable(q, ub, ua)
        return -self.Q <= lo and hi <= self.Q

    def approve(self, want_b: int, want_a: int, q: int, ub: int, ua: int, cash_sub: int,
                bid_px: int | None) -> Approval:
        cb, ca = self.capacity(q, ub, ua)
        reasons = []
        nb, na = min(want_b, cb), min(want_a, ca)
        if want_b > nb:
            reasons.append("bid_capacity")
        if want_a > na:
            reasons.append("ask_capacity")
        if nb > 0 and bid_px is not None:
            # worst case all executable buys fill: cash must cover them (credit allows negative cash)
            need = (ub + nb) * bid_px * self.subticks
            if cash_sub + self.credit_sub < need:
                nb = 0
                reasons.append("credit")
        return Approval(nb, na, tuple(reasons))

    def take_message(self, now: int, n: int = 1, priority: bool = False) -> bool:
        """Token bucket for aggregate message limits. Cancels (priority) may borrow one token."""
        self._tokens = min(self.burst, self._tokens + (now - self._last) / 1e6 * self.rate)
        self._last = now
        if self._tokens >= n or (priority and self._tokens > -self.burst):
            self._tokens -= n
            return True
        self.rejected += 1
        return False
