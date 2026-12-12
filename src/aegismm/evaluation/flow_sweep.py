"""Controlled toxicity experiment: the attempted arrival clock is fixed and only the informed share or one property of
the flow changes. A cell transforms a fresh EpisodePlan; pricing rules, matching and priorities are untouched.

Every attempt pre-draws its time, a uniform type mark U, a side, a standard normal Z and is informed iff U < pi, so the
informed sets are nested across cells and the same attempt keeps all its other draws. Abstention stays endogenous:
configured share, submitted share, executed share and share of OUR fills are four different numbers."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from functools import partial

from ..sim.kernel import RngStreams
from ..sim.participants import INFORMED_OWNER, NOISE_OWNER, BackgroundMaker, InformedTaker, NoiseTaker
from ..sim.scenarios import EpisodePlan

COST = 0.5                                   # the InformedTaker's cost threshold in ticks, unchanged


@dataclass(frozen=True)
class FlowCell:
    name: str
    pi: float = 0.2                          # informed OPPORTUNITY share, not the toxicity of executed trades
    rate: float = 2.1                        # attempts per second, both types together
    sd: float = 0.0                          # signal noise, ticks
    qty: int = 1
    lag_ms: float = 0.0                      # signal age
    cancel_ms: float = 0.0                   # extra cancel latency for the bots
    regime: str = "balanced"
    vol: float = 1.0                         # multipliers of the background (applied by build_plan's Perturbation)
    size: float = 1.0

    def __post_init__(self) -> None:
        if not 0 <= self.pi <= 1 or self.rate <= 0 or self.sd < 0 or type(self.qty) is not int or self.qty < 1 \
                or self.lag_ms < 0 or self.cancel_ms < 0:
            raise ValueError(f"bad flow cell {self.name}")


CORE = (FlowCell("pi0", 0.0), FlowCell("pi05", 0.05), FlowCell("pi20", 0.2), FlowCell("pi50", 0.5),
        FlowCell("noisy_signal", sd=1.5), FlowCell("size3", qty=3), FlowCell("slow_signal", lag_ms=300.0),
        FlowCell("slow_cancel", cancel_ms=300.0), FlowCell("pi50_slow_cancel", 0.5, cancel_ms=300.0))
# beyond the plan's nine cells: the background conditions the brief also asks for, one at a time at pi = 0.2
BACKGROUND = (FlowCell("volatile", vol=2.0), FlowCell("thin_book", size=0.4), FlowCell("queue_pressure", regime="queue_pressure"),
              FlowCell("trending", regime="trend"))
# structural stress: two regime families outside training, the combined shock and each factor alone
STRUCTURAL = (FlowCell("qp_pi50", 0.5, regime="queue_pressure"), FlowCell("qp_size3", qty=3, regime="queue_pressure"),
              FlowCell("qp_cancel500", cancel_ms=500.0, regime="queue_pressure"),
              FlowCell("qp_all", 0.5, qty=3, cancel_ms=500.0, regime="queue_pressure"),
              FlowCell("jr_base", regime="jump_reversal"), FlowCell("jr_lag300", lag_ms=300.0, regime="jump_reversal"))
CELLS = {c.name: c for c in CORE + BACKGROUND + STRUCTURAL}


def attempts(cell: FlowCell, seed: int, T_us: int) -> list[tuple]:
    """(t_us, informed, side, z) with unique times. The draws do not depend on the cell, except through `rate`."""
    s = RngStreams(seed)
    clock, kind, side, sig = (s.get(f"p4flow/{n}") for n in ("clock", "type", "side", "signal"))
    out, t, last = [], 0.0, -1
    while True:
        t += clock.expovariate(cell.rate)
        u, d, z = kind.random(), side.choice((-1, 1)), sig.gauss(0.0, 1.0)
        ti = max(int(t * 1e6), last + 1)
        if ti >= T_us:
            return out
        out.append((ti, u < cell.pi, d, z))
        last = ti


def transform(cell: FlowCell, seed: int, plan: EpisodePlan) -> EpisodePlan:
    noise, informed = [], []
    for t, inf, d, z in attempts(cell, seed, plan.T_us):
        if inf:
            signal = plan.f_at(max(0, t - int(cell.lag_ms * 1000))) + cell.sd * z
            informed.append((t, cell.qty, COST, signal - plan.f_at(t)))
        else:
            noise.append((t, d, cell.qty))
    seg = [dict(p, extra_cancel_ms=p["extra_cancel_ms"] + cell.cancel_ms) for p in plan.segments]
    return dataclasses.replace(plan, noise=noise, informed=informed, segments=seg)


def plan_transform(cell: FlowCell, seed: int):
    return partial(transform, cell, seed)


# ---------------------------------------------------------------- attempt ledger (evaluation only)
class TracedNoise(NoiseTaker):
    def __init__(self, plan, ex, k, log: list) -> None:
        self.log = log
        super().__init__(plan, ex, k)

    def fire(self, now: int, side: int, qty: int = 1) -> None:
        super().fire(now, side, qty)
        self.log.append((NOISE_OWNER, now, self.cid, qty))


class TracedInformed(InformedTaker):
    """An unchanged client id after `fire` means the trader looked at the touch and abstained."""

    def __init__(self, plan, ex, k, log: list) -> None:
        self.log = log
        super().__init__(plan, ex, k)

    def fire(self, now: int, qty: int, cost: float, eps: float = 0.0) -> None:
        before = self.cid
        super().fire(now, qty, cost, eps)
        self.log.append((INFORMED_OWNER, now, self.cid if self.cid != before else None, qty))


def traced(log: list) -> tuple:
    return BackgroundMaker, partial(TracedNoise, log=log), partial(TracedInformed, log=log)
