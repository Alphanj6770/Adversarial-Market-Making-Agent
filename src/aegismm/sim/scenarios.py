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
            bg_size=5, extra_cancel_ms=0.0, burst=False,
            # Phase 2 extensions (all inert for the Phase 1 regimes, which therefore replay bit-identically)
            informed_sd=0.0, noise_qty=1, revert_s=0.0, refresh_mult=1.0)

REGIMES: dict[str, dict] = {
    "balanced": dict(BASE),
    "trend": dict(BASE, mu=0.35, informed_rate=0.4),
    "burst": dict(BASE, burst=True, informed_rate=0.1),
    "thin": dict(BASE, bg_size=1, jump_rate=0.03, jump_sd=5.0, informed_rate=0.6, extra_cancel_ms=800.0),
}
# ---- Phase 2 families. Parameter ranges are hypotheses, not a calibration to any real market.
REGIMES.update({
    # low liquidity: thin tape, small depth, quiet price
    "quiet": dict(BASE, sigma=0.5, noise_rate=0.4, bg_size=2, informed_rate=0.05),
    # control: no private information at all; any "alpha" is noise, so skew and widening are pure cost
    "no_alpha": dict(BASE, informed_rate=0.0),
    # the informed trader sees F + eps (variable accuracy) and trades only when its noisy edge is positive
    "noisy_informed": dict(BASE, informed_rate=0.5, informed_sd=1.5, jump_rate=0.02, jump_sd=3.0),
    # symmetric jumps that revert after a few seconds, with informed flow chasing the spike (STRESS family)
    "jump_reversal": dict(BASE, jump_rate=0.05, jump_sd=5.0, revert_s=3.0, informed_rate=0.5),
    # many depth changes, larger takers (partial fills), deep refreshing book (STRESS family)
    "queue_pressure": dict(BASE, bg_size=8, noise_qty=3, refresh_mult=3.0, noise_rate=3.0),
})
# ---- Stress families (session-guard study, docs/STRESS.md). Never used for fit, selection or training of any policy.
REGIMES.update({
    # rare, large, non-reverting gaps while the background book is one lot deep and slow to re-quote
    "flash_crash": dict(BASE, sigma=1.0, jump_rate=0.015, jump_sd=12.0, bg_size=1, extra_cancel_ms=1500.0, informed_rate=0.8),
    # informed traders dominate the tape: most fills are adverse
    "toxic_surge": dict(BASE, informed_rate=1.5, informed_sd=0.3, noise_rate=1.0),
    # volatile, thin and slow: little noise flow to earn spread from, makers refresh rarely
    "liquidity_drought": dict(BASE, sigma=1.2, noise_rate=0.5, bg_size=1, refresh_mult=0.3, extra_cancel_ms=500.0),
    # persistent one-way drift with informed flow chasing it: inventory runs against the maker
    "one_way": dict(BASE, mu=1.0, informed_rate=0.8),
})
GUARD_STRESS_REGIMES = ("flash_crash", "toxic_surge", "liquidity_drought", "one_way", "jump_reversal", "thin")
SINGLE = ("balanced", "trend", "burst", "thin")
TRAIN_REGIMES = SINGLE
TEST_REGIMES = SINGLE + ("mixed",)   # Phase 1 test set ("mixed" = regime switching inside an episode)
TUNE_REGIMES = SINGLE + ("quiet", "no_alpha", "noisy_informed")        # Phase 2 fit/selection families
STRESS_REGIMES = ("jump_reversal", "queue_pressure", "shift")         # never used for fit or selection
SHIFT_POOL = ("quiet", "jump_reversal", "queue_pressure", "trend", "noisy_informed")
PHASE2_TEST = TUNE_REGIMES + STRESS_REGIMES


@dataclass(frozen=True)
class Perturbation:
    """Bounded episode-level change of the local simulator (Phase 3 domain randomization). Multiplies non-zero base
    values, so a control with no informed trader stays a control. Every draw count per stream is unchanged except the
    arrivals whose rate is changed. The default is exactly the nominal simulator."""
    vol: float = 1.0
    drift: float = 1.0
    noise: float = 1.0
    informed: float = 1.0
    refresh: float = 1.0
    size: float = 1.0
    jitter_ms: float = 0.0
    cancel_ms: float = 0.0

    def __post_init__(self) -> None:
        for n in ("vol", "drift", "noise", "informed", "refresh", "size"):
            if not 0.1 <= getattr(self, n) <= 5.0:
                raise ValueError(f"perturbation {n} outside [0.1, 5]")
        if not (0.0 <= self.jitter_ms <= 1000.0 and 0.0 <= self.cancel_ms <= 5000.0):
            raise ValueError("perturbation delay out of range")

    def apply(self, p: dict) -> dict:
        q = dict(p)
        q["sigma"] *= self.vol
        q["mu"] *= self.drift
        q["noise_rate"] *= self.noise
        q["informed_rate"] *= self.informed
        q["burst_rate"] = 2.0 * self.informed
        q["refresh_mult"] *= self.refresh
        q["bg_size"] = max(1, round(q["bg_size"] * self.size))
        q["extra_cancel_ms"] += self.cancel_ms
        return q


@dataclass
class EpisodePlan:
    regime: str
    seed: int
    T_us: int
    step_us: int
    F: list[float]
    seg_of_step: list[int]
    segments: list[dict]
    noise: list[tuple[int, int, int]]            # (t_us, side, qty)
    informed: list[tuple[int, int, float, float]]  # (t_us, qty, cost ticks, signal noise eps)
    makers: list[list[tuple[int, float]]]        # per maker: (t_us, noise)
    maker_widths: list[float]
    maker_lag_steps: list[int]
    burst_steps: list[bool] = field(default_factory=list)
    diffusion: list[float] = field(default_factory=list)   # sigma sqrt(D) eps of each step (adversary transforms)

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


def build_plan(regime: str, seed: int, sim: SimCfg, perturb: Perturbation | None = None) -> EpisodePlan:
    if regime not in REGIMES and regime not in ("mixed", "shift"):
        raise ValueError(f"unknown regime {regime}")
    streams = RngStreams(seed)
    T_us = int(sim.episode_s * 1_000_000)
    step_us = sim.step_ms * 1000
    n = T_us // step_us + 2
    dt = step_us / 1e6
    load = sim.load_factor

    rr = streams.get("regime")
    if regime in ("mixed", "shift"):
        cuts = sorted(rr.sample(range(int(n * 0.2), int(n * 0.8)), 2))
        names = [rr.choice(SINGLE if regime == "mixed" else SHIFT_POOL) for _ in range(3)]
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
        if perturb is not None:
            p = perturb.apply(p)
        segments.append(p)

    fr = streams.get("fundamental")
    F = [sim.f0]
    burst_steps = [False]
    diffusion = []
    in_burst, direction = False, 1
    reverts: dict[int, float] = {}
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
                if p["revert_s"] > 0:
                    reverts[i + max(1, int(round(p["revert_s"] / dt)))] = reverts.get(i + 1, 0.0) - jump
        jump += reverts.pop(i, 0.0)
        F.append(F[-1] + p["mu"] * dt + p["sigma"] * math.sqrt(dt) * eps + jump)
        diffusion.append(p["sigma"] * math.sqrt(dt) * eps)
        burst_steps.append(in_burst)

    nr = streams.get("noise")
    noise = []
    ir = streams.get("informed")
    informed = []
    nq = streams.get("noise_qty")          # separate streams: Phase 1 draws are never shifted
    ie = streams.get("informed_noise")
    for i in range(n - 1):
        p = segments[seg_of_step[i]]
        t0 = i * step_us
        for _ in range(_poisson(nr, p["noise_rate"] * load * dt)):
            tt, sd_ = t0 + int(nr.random() * step_us), nr.choice((-1, 1))
            noise.append((tt, sd_, nq.randint(1, p["noise_qty"]) if p["noise_qty"] > 1 else 1))
        rate = p.get("burst_rate", 2.0) if (p["burst"] and burst_steps[i]) else p["informed_rate"]
        for _ in range(_poisson(ir, rate * load * dt)):
            tt, qq = t0 + int(ir.random() * step_us), ir.choice((1, 1, 2, 3))
            informed.append((tt, qq, 0.5, ie.gauss(0.0, p["informed_sd"]) if p["informed_sd"] > 0 else 0.0))
    noise = [x for x in noise if x[0] < T_us]
    informed = [x for x in informed if x[0] < T_us]

    makers, widths, lags = [], [1.0, 1.5, 2.5][:sim.n_makers], []
    while len(widths) < sim.n_makers:
        widths.append(widths[-1] + 1.0)
    for m in range(sim.n_makers):
        mr = streams.get(f"maker/{m}")
        lags.append(mr.randint(3, 8))
        t, sched = 0.0, []
        mean = sim.maker_refresh_s / load / segments[0]["refresh_mult"]
        while True:
            t += mr.expovariate(1.0 / mean)
            if t * 1e6 >= T_us:
                break
            sched.append((int(t * 1e6), mr.gauss(0.0, sim.maker_noise)))
        makers.append(sched)
    return EpisodePlan(regime, seed, T_us, step_us, F, seg_of_step, segments, noise, informed,
                       makers, widths, lags, burst_steps, diffusion)
