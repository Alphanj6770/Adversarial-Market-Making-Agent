"""The agent's delayed ledger: exact cash, inventory and unique executions.

This is *not* venue truth. It is built only from delivered private reports, deduplicated by
execution id with the full payload remembered (so a changed payload is detected, not ignored), and
reconciled against authoritative snapshots after gaps.
"""
from __future__ import annotations

from ..domain import BUY, FillReport, Instrument


class Ledger:
    def __init__(self, inst: Instrument) -> None:
        self.inst = inst
        self.cash_sub = 0
        self.inventory = 0
        self.fees_sub = 0
        self._exec: dict[int, tuple] = {}
        self.duplicates = 0
        self.fills = 0

    @staticmethod
    def payload(f: FillReport) -> tuple:
        return (f.cid, f.side, f.price, f.qty, f.fee_sub)

    def check(self, f: FillReport) -> str:
        """'new', 'dup' (identical replay, harmless) or 'conflict' (same id, different payload)."""
        seen = self._exec.get(f.fill_id)
        if seen is None:
            return "new"
        return "dup" if seen == self.payload(f) else "conflict"

    def apply_fill(self, f: FillReport) -> bool:
        """Returns False for an identical duplicate (idempotent). Raises on a conflicting payload;
        the engine validates before calling so this is a last line of defence."""
        state = self.check(f)
        if state == "dup":
            self.duplicates += 1
            return False
        if state == "conflict":
            raise ValueError(f"conflicting execution payload for fill {f.fill_id}")
        self._exec[f.fill_id] = self.payload(f)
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
