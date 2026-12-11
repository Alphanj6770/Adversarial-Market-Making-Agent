"""The agent's delayed ledger: exact cash, inventory and unique executions.

This is *not* venue truth. It is built only from delivered private reports, deduplicated by
fill id, and reconciled against authoritative snapshots after gaps.
"""
from __future__ import annotations

from ..domain import BUY, FillReport, Instrument


class Ledger:
    def __init__(self, inst: Instrument) -> None:
        self.inst = inst
        self.cash_sub = 0
        self.inventory = 0
        self.fees_sub = 0
        self._seen: set[int] = set()
        self.duplicates = 0
        self.fills = 0

    def apply_fill(self, f: FillReport) -> bool:
        """Returns False for a duplicate (idempotent)."""
        if f.fill_id in self._seen:
            self.duplicates += 1
            return False
        self._seen.add(f.fill_id)
        notional = f.price * f.qty * self.inst.subticks
        if f.side == BUY:
            self.cash_sub -= notional + f.fee_sub
            self.inventory += f.qty
        else:
            self.cash_sub += notional - f.fee_sub
            self.inventory -= f.qty
        self.fees_sub += f.fee_sub
        self.fills += 1
        return True

    def reset_to(self, cash_sub: int, inventory: int) -> None:
        self.cash_sub = cash_sub
        self.inventory = inventory

    def mark_ticks(self, mid: float) -> float:
        """Marked wealth W = C + q m, in ticks."""
        return self.cash_sub / self.inst.subticks + self.inventory * mid
