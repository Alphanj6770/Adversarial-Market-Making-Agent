"""Runtime evidence: events/sec, p50/p99 decision time and a 10x event-load profile."""
from __future__ import annotations

import platform
import sys
import time

from ..config import Config, with_sim
from .runner import run_episode, single


def bench(cfg: Config, policy: str = "s3", seeds=(1, 2, 3), regime: str = "mixed") -> dict:
    out = {"python": sys.version.split()[0], "platform": platform.platform(), "machine": platform.machine()}
    for label, load in (("1x", 1.0), ("10x", 10.0)):
        c = with_sim(cfg, load_factor=load)
        events = 0
        wall = 0.0
        p50, p99 = [], []
        for sd in seeds:
            t = time.perf_counter()
            r = run_episode(c, regime, sd, [single(c, "bench", policy=policy)])
            wall += time.perf_counter() - t
            events += r.events
            p50.append(r.bots[0].decision_p50_us)
            p99.append(r.bots[0].decision_p99_us)
        out[label] = {"events": events, "wall_s": wall, "events_per_s": events / wall,
                      "decision_p50_us": sum(p50) / len(p50), "decision_p99_us": max(p99),
                      "sim_s_per_wall_s": len(seeds) * c.sim.episode_s / wall}
    return out
