"""Hidden-fundamental regimes and the exogenous episode plan.

Everything that does not depend on strategy actions (fundamental path, noise-taker arrivals,
informed arrival times, maker refresh times and noise draws) is generated up front from named
RNG streams. Strategies then only change the book, not the shocks, which keeps comparisons paired.

F_{t+D} = F_t + mu_z D + sigma_z sqrt(D) eps + J_z on a fixed grid D.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..config import SimCfg
from .kernel import RngStreams

BASE = dict(sigma=0.8, mu=0.0, jump_rate=0.0, jump_sd=0.0, informed_rate=0.1, noise_rate=2.0,
            bg_size=5, extra_cancel_ms=0.0, burst=False)

REGIMES: dict[str, dict] = {
    "balanced": dict(BASE),
    "trend": dict(BASE, mu=0.35, informed_rate=0.4),
    "burst": dict(BASE, burst=True, informed_rate=0.1),
    "thin": dict(BASE, bg_size=1, jump_rate=0.03, jump_sd=5.0, informed_rate=0.6, extra_cancel_ms=800.0),
}
SINGLE = ("balanced", "trend", "burst", "thin")
TRAIN_REGIMES = SINGLE
TEST_REGIMES = SINGLE + ("mixed",)   # "mixed" (regime switching inside an episode) is held out of tuning


@dataclass
class EpisodePlan:
    regime: str
    seed: int
    T_us: int
    step_us: int
    F: list[float]
    seg_of_step: list[int]
    segments: list[dict]
    noise: list[tuple[int, int]]                 # (t_us, side)
    informed: list[tuple[int, int, float]]       # (t_us, qty, cost ticks)
    makers: list[list[tuple[int, float]]]        # per maker: (t_us, noise)
    maker_widths: list[float]
    maker_lag_steps: list[int]
    burst_steps: list[bool] = field(default_factory=list)

    def f_at(self, t_us: int, lag_steps: int = 0) -> float:
        i = min(max(t_us // self.step_us - lag_steps, 0), len(self.F) - 1)
        return self.F[i]

    def params_at(self, t_us: int) -> dict:
        i = min(t_us // self.step_us, len(self.seg_of_step) - 1)
        return self.segments[self.seg_of_step[i]]

    def burst_at(self, t_us: int) -> bool:
        i = min(t_us // self.step_us, len(self.burst_steps) - 1)
        return self.burst_steps[i]


def _poisson(rng, lam: float) -> int:
    if lam <= 0:
        return 0
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def build_plan(regime: str, seed: int, sim: SimCfg) -> EpisodePlan:
    if regime not in REGIMES and regime != "mixed":
        raise ValueError(f"unknown regime {regime}")
    streams = RngStreams(seed)
    T_us = int(sim.episode_s * 1_000_000)
    step_us = sim.step_ms * 1000
    n = T_us // step_us + 2
    dt = step_us / 1e6
    load = sim.load_factor

    rr = streams.get("regime")
    if regime == "mixed":
        cuts = sorted(rr.sample(range(int(n * 0.2), int(n * 0.8)), 2))
        names = [rr.choice(SINGLE) for _ in range(3)]
        bounds = [0, cuts[0], cuts[1], n]
        seg_of_step = [0] * n
        for s in range(3):
            for i in range(bounds[s], bounds[s + 1]):
                seg_of_step[i] = s
    else:
        names = [regime]
        seg_of_step = [0] * n
    segments = []
    for nm in names:
        p = dict(REGIMES[nm])
        p["name"] = nm
        if p["mu"]:
            p["mu"] *= rr.choice((-1, 1))
        segments.append(p)

    fr = streams.get("fundamental")
    F = [sim.f0]
    burst_steps = [False]
    in_burst, direction = False, 1
    for i in range(n - 1):
        p = segments[seg_of_step[i]]
        eps = fr.gauss(0.0, 1.0)
        u_state, u_dir, u_jump, u_size = fr.random(), fr.choice((-1, 1)), fr.random(), fr.gauss(0.0, 1.0)
        jump = 0.0
        if p["burst"]:
            if not in_burst and u_state < 0.02 * dt:
                in_burst, direction = True, u_dir
            elif in_burst and u_state < dt / 15.0:
                in_burst = False
            if in_burst and u_jump < 0.5 * dt:
                jump = direction * abs(u_size) * 3.0
        else:
            in_burst = False
            if p["jump_rate"] > 0 and u_jump < p["jump_rate"] * dt:
                jump = u_size * p["jump_sd"]
        F.append(F[-1] + p["mu"] * dt + p["sigma"] * math.sqrt(dt) * eps + jump)
        burst_steps.append(in_burst)

    nr = streams.get("noise")
    noise = []
    ir = streams.get("informed")
    informed = []
    for i in range(n - 1):
        p = segments[seg_of_step[i]]
        t0 = i * step_us
        for _ in range(_poisson(nr, p["noise_rate"] * load * dt)):
            noise.append((t0 + int(nr.random() * step_us), nr.choice((-1, 1))))
        rate = 2.0 if (p["burst"] and burst_steps[i]) else p["informed_rate"]
        for _ in range(_poisson(ir, rate * load * dt)):
            informed.append((t0 + int(ir.random() * step_us), ir.choice((1, 1, 2, 3)), 0.5))
    noise = [x for x in noise if x[0] < T_us]
    informed = [x for x in informed if x[0] < T_us]

    makers, widths, lags = [], [1.0, 1.5, 2.5][:sim.n_makers], []
    while len(widths) < sim.n_makers:
        widths.append(widths[-1] + 1.0)
    for m in range(sim.n_makers):
        mr = streams.get(f"maker/{m}")
        lags.append(mr.randint(3, 8))
        t, sched = 0.0, []
        mean = sim.maker_refresh_s / load
        while True:
            t += mr.expovariate(1.0 / mean)
            if t * 1e6 >= T_us:
                break
            sched.append((int(t * 1e6), mr.gauss(0.0, sim.maker_noise)))
        makers.append(sched)
    return EpisodePlan(regime, seed, T_us, step_us, F, seg_of_step, segments, noise, informed,
                       makers, widths, lags, burst_steps)
