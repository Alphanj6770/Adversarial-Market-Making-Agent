"""Local terminal scoring: forced liquidation against the final book with taker fees.

Official scoring is unknown. `local_v2` is the declared local rule; replace it by a versioned
official implementation once the organizer supplies the rule and a scored example.

    P = W_liq - W_0,   W_liq = cash after the depth-executable unwind + stress value of what the
    book could not absorb. All arithmetic is in integer subticks; the reference mark M is a
    half-tick integer so M*S/2 is integral for even S. `local_v1` (the Phase 1 convention) is kept
    only as regression evidence: it omitted W_0 and substituted hidden F for a missing mark.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import BUY, SELL, Instrument
from ..sim.book import Book

SCORE_VERSION = "local_v2"


@dataclass(frozen=True)
class Liquidation:
    terminal_pnl_sub: int       # exact, integer subticks (P = W_liq - W_0)
    pnl_liquidated: float       # ticks: cash after depth-executable unwind, minus W_0
    unliquidated: int           # lots the book could not absorb
    stress_adj: float           # ticks: stress valuation of the unliquidated lots
    liquidation_cost: float     # ticks lost versus marking at the reference (incl. taker fees)
    sub: int = 100

    @property
    def terminal_pnl(self) -> float:
        return self.terminal_pnl_sub / self.sub


def liquidate(book: Book, owner: int, cash_sub: int, inventory: int, inst: Instrument,
              mid_ref: float | None, stress_ticks: float, initial_cash_sub: int = 0) -> Liquidation:
    sub = inst.subticks
    if inventory != 0 and mid_ref is None:
        raise ValueError("residual inventory with no valid reference mark: episode is unscorable")
    cash = cash_sub
    rem = 0
    if inventory != 0:
        b = book.clone()
        side = SELL if inventory > 0 else BUY
        _, _, fills = b.ioc(owner, 10**9, side, abs(inventory), None)
        got = 0
        for f in fills:
            notional = f.price * f.qty * sub
            cash += (notional if side == SELL else -notional) - f.taker_fee_sub
            got += f.qty
        rem = abs(inventory) - got
    stress_sub = 0
    if rem:
        mid2 = int(round(mid_ref * 2))                     # reference in half-ticks
        stress_unit = int(round(stress_ticks * sub))
        ref_sub = mid2 * sub // 2
        stress_sub = rem * (ref_sub - stress_unit) if inventory > 0 else -rem * (ref_sub + stress_unit)
    w_liq = cash + stress_sub
    mark_sub = (cash_sub + (inventory * int(round(mid_ref * 2)) * sub // 2)) if inventory else cash_sub
    return Liquidation(w_liq - initial_cash_sub, (cash - initial_cash_sub) / sub, rem, stress_sub / sub,
                       (mark_sub - w_liq) / sub, sub)
