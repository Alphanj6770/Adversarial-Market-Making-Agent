"""Budgeted, causal market adversary for robust training and stress tests.

Every 5 s a controller picks one bounded change for the NEXT block: more fundamental volatility, more informed flow,
less noise flow, slower background liquidity, or slower cancels for the maker. Guarantees:

  causal     the base innovations are drawn up front and never shown to the controller. A change only transforms
             innovations of the coming block: diffusion is scaled, extra informed arrivals are superposed from their own
             stream, noise arrivals and maker refreshes are thinned with independent marks. `ControlledPlan.f_at` raises
             if anything reads the fundamental beyond the current block.
  bounded    at most `budget` non-neutral blocks, at most `max_run` in a row, one change at a time.
  honest     fills, prices, the ledger, messages in flight and past innovations cannot be touched; thinning keeps 60 %
             of the activity, so the market cannot be switched off; zero informed flow stays zero.
  neutral    an all-neutral controller reproduces the nominal episode digest bit for bit (tested).
"""
from __future__ import annotations

import dataclasses
import math

from .kernel import RngStreams
from .participants import BackgroundMaker, InformedTaker, NoiseTaker
from .scenarios import EpisodePlan, _poisson

BLOCK_US = 5_000_000
ACTIONS = ("neutral", "volatility_x1.5", "informed_x1.5", "noise_x0.6", "refresh_x0.6", "cancel_+50ms")
VOL_MULT, INFORMED_EXTRA, NOISE_KEEP, REFRESH_KEEP, CANCEL_MS = 1.5, 0.5, 0.6, 0.6, 50.0
OBS_FIELDS = ("clock", "budget", "run", "spread", "move_1", "abs_move_1", "move_4", "abs_move_4", "range", "depth", "trades",
              "bias")


@dataclasses.dataclass
class ControlledPlan(EpisodePlan):
    ctl: "Controller | None" = None

    def f_at(self, t_us: int, lag_steps: int = 0) -> float:
        i = min(max(t_us // self.step_us - lag_steps, 0), len(self.F) - 1)
        return self.ctl.f[i]                       # IndexError beyond the frontier = a causality bug

    def params_at(self, t_us: int) -> dict:
        p = super().params_at(t_us)
        return {**p, "extra_cancel_ms": p["extra_cancel_ms"] + CANCEL_MS} if self.ctl.current == 5 else p


class _GatedNoise(NoiseTaker):
    def fire(self, now: int, side: int, qty: int = 1) -> None:
        if self.ctl.keep_noise():
            super().fire(now, side, qty)


class _GatedMaker(BackgroundMaker):
    def refresh(self, now: int, noise: float) -> None:
        if self.ctl.keep_refresh():
            super().refresh(now, noise)


class _ExtraInformed(InformedTaker):
    def fire(self, now: int, qty: int, cost: float, eps: float = 0.0) -> None:
        if self.ctl.current == 2:
            super().fire(now, qty, cost, eps)


class Controller:
    """Base controller: always neutral. Subclasses override `choose(obs, mask)`; `on_block(reward)` lets a learner see
    the maker's reward of the finished block. One instance per episode."""

    def __init__(self, seed: int = 0, budget: int = 8, max_run: int = 2, load: float = 1.0) -> None:
        self.budget0 = self.budget = budget
        self.max_run = max_run
        self.seed = seed
        self.load = load
        self.current = 0
        self.run = 0
        self.history: list[int] = []
        self.f: list[float] = []
        self.offset = 0.0
        self.observer = None                       # callable(now) at each boundary, before choosing

    # ------------------------------------------------------------ policy
    def choose(self, obs: tuple, mask: list[bool]) -> int:
        return 0

    def mask(self) -> list[bool]:
        ok = self.budget > 0 and self.run < self.max_run
        return [True] + [ok] * (len(ACTIONS) - 1)

    # ------------------------------------------------------------ wiring (called by EpisodeSession)
    def wrap(self, plan: EpisodePlan) -> ControlledPlan:
        self.streams = RngStreams(plan.seed)
        self.plan = ControlledPlan(**{f.name: getattr(plan, f.name) for f in dataclasses.fields(EpisodePlan)}, ctl=self)
        self.f = [plan.F[0]]
        return self.plan

    def participants(self):
        """Gated replacements with the same construction order and priorities as the nominal participants."""
        def bind(cls):
            return type(cls.__name__, (cls,), {"ctl": self})
        return bind(_GatedMaker), bind(_GatedNoise), InformedTaker

    def install(self, ex, k) -> None:
        self.ex, self.k = ex, k
        extra_rng, eps_rng = self.streams.get("adversary/informed"), self.streams.get("adversary/informed_noise")
        plan, dt = self.plan, self.plan.step_us / 1e6
        extra = []
        for i in range(len(plan.diffusion)):
            p = plan.segments[plan.seg_of_step[i]]
            base = p.get("burst_rate", 2.0) if (p["burst"] and plan.burst_steps[i]) else p["informed_rate"]
            for _ in range(_poisson(extra_rng, INFORMED_EXTRA * base * self.load * dt)):
                t, q = i * plan.step_us + int(extra_rng.random() * plan.step_us), extra_rng.choice((1, 1, 2, 3))
                e = eps_rng.gauss(0.0, p["informed_sd"]) if p["informed_sd"] > 0 else 0.0
                if t < plan.T_us:
                    extra.append((t, q, 0.5, e))
        taker = type("_Extra", (_ExtraInformed,), {"ctl": self})(dataclasses.replace(plan, informed=extra), ex, k)
        taker.plan = plan
        taker.cid = 10**6                          # separate id range on the informed owner
        self._noise_marks, self._refresh_marks = self.streams.get("adversary/noise"), self.streams.get("adversary/refresh")
        self._last = (0, None)
        k.at(0, self.boundary, 0, prio=0)

    def keep_noise(self) -> bool:
        return self._noise_marks.random() < NOISE_KEEP or self.current != 3

    def keep_refresh(self) -> bool:
        return self._refresh_marks.random() < REFRESH_KEEP or self.current != 4

    # ------------------------------------------------------------ block boundary
    def observe(self, now: int) -> tuple:
        """Public venue data only: touch, depth, past midpoints, trade count, plus own clock and budget."""
        ex, T = self.ex, self.plan.T_us
        mid = ex.mid_at(now)
        back = [ex.mid_at(now - j * BLOCK_US) if now >= j * BLOCK_US else None for j in (1, 4)]
        mv = [(mid - b) if (mid is not None and b is not None) else 0.0 for b in back]
        from bisect import bisect_left
        recent = [m for m in ex.mid_val[bisect_left(ex.mid_ts, now - BLOCK_US):] if m is not None]
        bids, asks = ex.book.depth(1)
        spread = asks[0][0] - bids[0][0] if bids and asks else 0
        depth = sum(s for _, s in bids) + sum(s for _, s in asks)
        trades, self._seen_trades = ex.trade_count - getattr(self, "_seen_trades", 0), ex.trade_count
        x = (now / T, self.budget / max(1, self.budget0), self.run / self.max_run, spread / 4, mv[0] / 4, abs(mv[0]) / 4,
             mv[1] / 8, abs(mv[1]) / 8, (max(recent) - min(recent)) / 4 if recent else 0.0, math.log1p(depth) / 3,
             trades / 10, 1.0)
        return tuple(max(-5.0, min(5.0, v)) for v in x)

    def boundary(self, now: int) -> None:
        if self.observer is not None:
            self.observer(now)
        mask = self.mask()
        a = self.choose(self.observe(now), mask)
        if not (0 <= a < len(ACTIONS) and mask[a]):
            raise ValueError(f"adversary action {a} violates its budget")
        self.current = a
        self.budget -= a != 0
        self.run = self.run + 1 if a else 0
        self.history.append(a)
        # reveal the fundamental of this block only
        P = self.plan
        end = min(len(P.F) - 1, (now + BLOCK_US) // P.step_us)
        for i in range(len(self.f) - 1, end):
            if a == 1:
                self.offset += (VOL_MULT - 1.0) * P.diffusion[i]
            self.f.append(P.F[i + 1] + self.offset)
        if now + BLOCK_US < P.T_us:
            self.k.at(now + BLOCK_US, self.boundary, now + BLOCK_US, prio=0)


class RandomController(Controller):
    """Spends the budget at random times on random changes (the control for a learned adversary)."""

    def __init__(self, seed: int = 0, **kw) -> None:
        super().__init__(seed, **kw)
        self.rng = RngStreams(seed).get("adversary/policy")

    def choose(self, obs, mask):
        left = max(1.0, (1.0 - obs[0]) * 30.0)
        if not mask[1] or self.rng.random() > 1.4 * self.budget / left:
            return 0
        return self.rng.randrange(1, len(ACTIONS))


class RuleController(Controller):
    """Attacks right after large moves: slow cancels, then volatility."""

    def choose(self, obs, mask):
        if not mask[1] or obs[5] < 0.4:
            return 0
        return 5 if self.run == 0 else 1


class ScoreController(Controller):
    """Frozen learned controller: a small MLP over the public observation, masked argmax."""

    def __init__(self, net, seed: int = 0, **kw) -> None:
        super().__init__(seed, **kw)
        self.net = net

    def choose(self, obs, mask):
        from ..agent.selector import forward
        q = forward(self.net, obs)
        return max((a for a in range(len(mask)) if mask[a]), key=lambda a: (q[a], -a))


def make_controller(spec: tuple | None, seed: int) -> Controller | None:
    """spec: None | ("neutral",) | ("random",) | ("rule",) | ("learned", net). Picklable description -> fresh instance."""
    if spec is None:
        return None
    name = spec[0]
    if name == "neutral":
        return Controller(seed)
    if name == "random":
        return RandomController(seed)
    if name == "rule":
        return RuleController(seed)
    if name == "learned":
        return ScoreController(spec[1], seed)
    raise ValueError(f"unknown adversary {name}")
