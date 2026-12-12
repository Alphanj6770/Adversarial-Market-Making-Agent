"""Runtime evidence: events/sec, decision latency percentiles, peak memory and a 10x load profile.

Decision latency is the core engine call (`decide`) measured in wall-clock; it excludes transport,
which the simulator models separately. Invariant checking is on by default, so the profile is also
reported with it off to expose its overhead. Memory is the tracemalloc peak and itself slows the run,
so it is measured in a separate pass from throughput.
"""
from __future__ import annotations

import dataclasses
import platform
import sys
import time
import tracemalloc

from ..config import Config, with_sim
from .runner import BotSpec, run_episode


def _pct(xs: list[float], p: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, int(len(s) * p))] if s else 0.0


def _run(cfg: Config, regime: str, seeds, bot: BotSpec, checks: bool) -> dict:
    events = 0
    wall = 0.0
    decision_us: list[float] = []
    for sd in seeds:
        spec = dataclasses.replace(bot, name="bench", cfg=dataclasses.replace(bot.cfg, check_invariants=checks))
        t = time.perf_counter()
        r = run_episode(cfg, regime, sd, [spec], keep_engines=True)
        wall += time.perf_counter() - t
        events += r.events
        decision_us += [x / 1000 for x in r.bots[0].engine.decision_ns]
    return {"events": events, "wall_s": wall, "events_per_s": events / wall,
            "decision_us": {"p50": _pct(decision_us, 0.50), "p95": _pct(decision_us, 0.95),
                            "p99": _pct(decision_us, 0.99), "max": max(decision_us) if decision_us else 0.0,
                            "n": len(decision_us)},
            "sim_s_per_wall_s": len(list(seeds)) * cfg.sim.episode_s / wall}


def bench(cfg: Config, policy: str = "s3", seeds=(1, 2, 3), regime: str = "mixed", bot: BotSpec | None = None) -> dict:
    """`bot` is a loaded bundle; without it a built-in rule is measured. The report names which one it was."""
    bot = bot or BotSpec("bench", dataclasses.replace(cfg.agent, policy=policy))
    policy = bot.cfg.policy
    _run(cfg, regime, seeds[:1], bot, True)                  # warm-up, not reported
    out = {"python": sys.version.split()[0], "platform": platform.platform(), "machine": platform.machine(),
           "policy": policy, "regime": regime, "episode_s": cfg.sim.episode_s, "seeds": list(seeds)}
    for label, load in (("1x", 1.0), ("10x", 10.0)):
        c = with_sim(cfg, load_factor=load)
        out[label] = {"checks_on": _run(c, regime, seeds, bot, True),
                      "checks_off": _run(c, regime, seeds, bot, False)}
        on, off = out[label]["checks_on"], out[label]["checks_off"]
        out[label]["invariant_check_overhead_pct"] = 100 * (on["wall_s"] / off["wall_s"] - 1)
        tracemalloc.start()
        _run(c, regime, seeds[:1], bot, True)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        out[label]["peak_memory_mb_one_episode"] = peak / 1e6
    return out
