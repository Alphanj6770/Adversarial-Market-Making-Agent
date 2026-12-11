"""Local terminal scoring: forced liquidation against the final book with taker fees.

Official scoring is unknown. `LOCAL_V1` is the declared local rule; replace it by a versioned
official implementation once the organizer supplies the rule and a scored example.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..domain import BUY, SELL, Instrument
from ..sim.book import Book

SCORE_VERSION = "local_v1"


@dataclass(frozen=True)
class Liquidation:
    pnl_liquidated: float      # ticks, after walking depth with taker fees
    unliquidated: int          # lots the book could not absorb
    stress_adj: float          # ticks, predeclared stress valuation of the unliquidated lots
    terminal_pnl: float        # pnl_liquidated + stress_adj  (primary metric)
    liquidation_cost: float    # ticks lost versus marking at mid_ref, incl. taker fees


def liquidate(book: Book, owner: int, cash_sub: int, inventory: int, inst: Instrument,
              mid_ref: float, stress_ticks: float) -> Liquidation:
    b = book.clone()
    sub = inst.subticks
    cash = cash_sub
    rem = 0
    if inventory != 0:
        side = SELL if inventory > 0 else BUY
        _, _, fills = b.ioc(owner, 10**9, side, abs(inventory), None)
        got = 0
        for f in fills:
            notional = f.price * f.qty * sub
            cash += (notional if side == SELL else -notional) - f.taker_fee_sub
            got += f.qty
        rem = abs(inventory) - got
    mark_cash = cash_sub + inventory * mid_ref * sub
    pnl_liq = cash / sub
    stress = 0.0
    if rem:
        # remaining lots valued at mid_ref -/+ stress per lot (conservative)
        if inventory > 0:
            stress = rem * (mid_ref - stress_ticks)
        else:
            stress = -rem * (mid_ref + stress_ticks)
    total = pnl_liq + stress
    return Liquidation(pnl_liq, rem, stress, total, mark_cash / sub - total)
