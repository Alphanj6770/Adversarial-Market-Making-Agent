"""Training reward from venue truth, in exact integer subticks. Never an input to a policy.

    r_i = (P_{i+1} - P_i) - lam_I * int (q_u / Q)^2 du - lam_M * messages_i

P is marked equity minus initial cash at the venue; the last transition uses the local_v2 liquidation score, so the raw
rewards of an episode sum to its terminal P&L exactly. While the book has no two-sided mark the last valid mark is
carried (a bookkeeping device, flagged, reconciled when a mark returns). Before any mark, P stays 0.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RewardCfg:
    lam_inventory: float = 2.0      # ticks per second of (q/Q)^2
    lam_message: float = 0.01       # ticks per submit or cancel

    def __post_init__(self) -> None:
        if self.lam_inventory < 0 or self.lam_message < 0:
            raise ValueError("penalties must be non-negative")


class RewardAccumulator:
    def __init__(self, cfg: RewardCfg, ex, owner: int, Q: int, counters: dict, initial_cash_sub: int = 0) -> None:
        self.cfg, self.ex, self.owner, self.Q, self.counters = cfg, ex, owner, Q, counters
        self.w0 = initial_cash_sub
        self.p_sub = 0                  # P at the last boundary
        self.mark2: int | None = None   # last valid mark in half-ticks
        self.stale_marks = 0
        self._i = 0                     # fills already integrated
        self._q = 0
        self._t = 0
        self._m = 0
        self.total_sub = 0
        self.total_inventory = 0.0
        self.total_messages = 0
        self.closed = False

    def _inventory(self, now: int) -> float:
        """Exact integral of q^2 over (last boundary, now], in lot^2 seconds; q is piecewise constant between fills."""
        acc = 0
        fills = self.ex.fills_by_owner[self.owner]
        while self._i < len(fills) and fills[self._i][0] <= now:
            ts, side, _, qty = fills[self._i][:4]
            acc += self._q * self._q * (ts - self._t)
            self._q += side * qty
            self._t = ts
            self._i += 1
        acc += self._q * self._q * (now - self._t)
        self._t = now
        return acc / 1e6

    def _messages(self) -> int:
        m = self.counters.get("orders_sent", 0) + self.counters.get("cancels_sent", 0)
        d, self._m = m - self._m, m
        return d

    def _step(self, p_sub: int, now: int) -> tuple[int, float]:
        raw = p_sub - self.p_sub
        self.p_sub = p_sub
        inv, msg = self._inventory(now) / self.Q ** 2, self._messages()
        self.total_sub += raw
        self.total_inventory += inv
        self.total_messages += msg
        return raw, raw / self.ex.inst.subticks - self.cfg.lam_inventory * inv - self.cfg.lam_message * msg

    def advance(self, now: int) -> tuple[int, float]:
        """(raw subticks, shaped ticks) since the previous boundary."""
        mid = self.ex.mid_at(now)
        if mid is not None:
            self.mark2 = int(round(mid * 2))
        else:
            self.stale_marks += 1
        cash, inv = self.ex.ledger.cash[self.owner], self.ex.ledger.inv[self.owner]
        if self.mark2 is None and inv != 0:
            p = self.p_sub
        else:
            p = cash - self.w0 + inv * (self.mark2 or 0) * self.ex.inst.subticks // 2
        return self._step(p, now)

    def close(self, terminal_pnl_sub: int, T: int) -> tuple[int, float]:
        if self.closed:
            raise RuntimeError("terminal reward already paid")
        self.closed = True
        return self._step(terminal_pnl_sub, T)
