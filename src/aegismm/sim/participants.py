"""Background liquidity: noisy-estimate makers, noise takers and the informed taker."""
from __future__ import annotations

import math

from ..domain import BUY, SELL
from .exchange import Exchange
from .kernel import Kernel
from .scenarios import EpisodePlan

MAKER_OWNER0 = 1
NOISE_OWNER = 20
INFORMED_OWNER = 21


class BackgroundMaker:
    """Quotes two levels per side around a lagged, noisy estimate of F with a mild inventory skew.
    Lag is why jumps leave stale quotes that the informed taker can pick off."""

    def __init__(self, idx: int, plan: EpisodePlan, ex: Exchange, k: Kernel) -> None:
        self.idx = idx
        self.owner = MAKER_OWNER0 + idx
        self.plan, self.ex, self.k = plan, ex, k
        self.w = plan.maker_widths[idx]
        self.lag = plan.maker_lag_steps[idx]
        self.cid = 0
        self.live: list[int] = []
        for t, noise in plan.makers[idx]:
            k.at(t, self.refresh, t, noise, prio=4)

    def refresh(self, now: int, noise: float) -> None:
        ex = self.ex
        for cid in self.live:
            ex.cancel(self.owner, cid, now)
        self.live = []
        size = int(self.plan.params_at(now)["bg_size"])
        est = self.plan.f_at(now, self.lag) + noise - 0.05 * ex.ledger.inv[self.owner]
        bid0, ask0 = math.floor(est - self.w), math.ceil(est + self.w)
        bb, ba = ex.book.best_bid(), ex.book.best_ask()
        if ba is not None:
            bid0 = min(bid0, ba - 1)
        if bb is not None:
            ask0 = max(ask0, bb + 1)
        if bid0 >= ask0:
            return
        for lvl, mult in ((0, 1), (2, 2)):
            for side, px in ((BUY, bid0 - lvl), (SELL, ask0 + lvl)):
                self.cid += 1
                ex.submit(self.owner, self.cid, side, px, size * mult, True, now)
                self.live.append(self.cid)


class NoiseTaker:
    def __init__(self, plan: EpisodePlan, ex: Exchange, k: Kernel) -> None:
        self.ex = ex
        self.cid = 0
        for t, side, qty in plan.noise:
            k.at(t, self.fire, t, side, qty, prio=4)

    def fire(self, now: int, side: int, qty: int = 1) -> None:
        self.cid += 1
        self.ex.ioc(NOISE_OWNER, self.cid, side, qty, None, now)


class InformedTaker:
    """Knows F. Buys while the ask is below F - cost, sells while the bid is above F + cost."""

    def __init__(self, plan: EpisodePlan, ex: Exchange, k: Kernel) -> None:
        self.plan, self.ex = plan, ex
        self.cid = 0
        for t, qty, cost, eps in plan.informed:
            k.at(t, self.fire, t, qty, cost, eps, prio=4)

    def fire(self, now: int, qty: int, cost: float, eps: float = 0.0) -> None:
        f = self.plan.f_at(now) + eps          # eps = 0 for the Phase 1 families (exact knowledge of F)
        ba, bb = self.ex.book.best_ask(), self.ex.book.best_bid()
        if ba is not None and f - ba > cost:
            self.cid += 1
            self.ex.ioc(INFORMED_OWNER, self.cid, BUY, qty, math.floor(f - cost), now)
        elif bb is not None and bb - f > cost:
            self.cid += 1
            self.ex.ioc(INFORMED_OWNER, self.cid, SELL, qty, math.ceil(f + cost), now)
