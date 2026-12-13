"""Where training time goes (docs/design-history/PHASE_4_PLAN.md, acceleration gate). Debug seeds only; nothing learned here is kept.

Three separate measurements, because one profiler would distort the others:
1. a short real training run with a stopwatch around its coarse phases (they add up to the wall time),
2. cProfile over environment steps alone, with self time grouped by source module,
3. the same episodes spread over 1, 2, 4 and all workers."""
from __future__ import annotations

import cProfile
import json
import pstats
import resource
import sys
import time
from pathlib import Path

from ..evaluation.p4_config import P4, read, write
from .environment import Scenario, TradingEnv
from .p4_train import make_job, rivals
from .pipeline import pool

GROUPS = (("agent/observation.py", "observation"), ("agent/rl_policy.py", "observation"), ("agent/features.py", "features"), ("agent/competition.py", "features"),
          ("sim/kernel.py", "event scheduling and log"), ("sim/exchange.py", "venue and transport"), ("sim/book.py", "venue and transport"),
          ("adapters/", "venue and transport"), ("sim/", "market participants"), ("agent/policies.py", "quote catalogue"), ("agent/selector.py", "quote catalogue"),
          ("agent/fillmodel.py", "quote catalogue"), ("agent/catalog.py", "quote catalogue"), ("agent/", "engine, risk and order state"), ("rl/", "environment wrapper"))


class Watch:
    """Accumulates wall time of wrapped callables; nested wrapped calls are charged once, to the outer one."""

    def __init__(self) -> None:
        self.t, self.n, self.depth = {}, {}, 0

    def wrap(self, owner, name: str, label: str):
        f = getattr(owner, name)

        def g(*a, **k):
            if self.depth:
                return f(*a, **k)
            self.depth, t0 = 1, time.perf_counter()
            try:
                return f(*a, **k)
            finally:
                self.depth = 0
                self.t[label] = self.t.get(label, 0.0) + time.perf_counter() - t0
                self.n[label] = self.n.get(label, 0) + 1
        setattr(owner, name, g)
        return lambda: setattr(owner, name, f)


def phases(p: P4, norm: dict, episodes: int) -> dict:
    """A real Double DQN run, shortened. Warm-up is reduced so that gradient steps run at their steady share."""
    from . import dqn
    job, w = make_job(p, "c2_child", 0, norm), Watch()
    undo = [w.wrap(TradingEnv, "reset", "environment"), w.wrap(TradingEnv, "step", "environment"), w.wrap(dqn.Agent, "greedy", "action inference"),
            w.wrap(dqn.Replay, "add_episode", "replay write"), w.wrap(dqn.Agent, "export", "weight export"), w.wrap(dqn, "normalized", "observation scaling")]
    sample, inner = dqn.Replay.sample, {"t": 0.0}

    def timed(self, b):
        t0 = time.perf_counter()
        r = sample(self, b)
        inner["t"] += time.perf_counter() - t0
        return r
    dqn.Replay.sample = timed
    undo += [lambda: setattr(dqn.Replay, "sample", sample), w.wrap(dqn.Agent, "update", "gradient steps")]
    lo = p.raw["seeds"]["debug"][0]
    try:
        t0 = time.perf_counter()
        r = dqn.train_maker(job["cfg"], job["maker"], job["reward"], dqn.DQNCfg(gamma=job["gamma"], warmup=600), dqn.Mix(**job["mix"]), (lo, lo + 19),
                            episodes, 1, (1.0,))
        wall = time.perf_counter() - t0
    finally:
        for u in undo:
            u()
    t = {**w.t, "replay sampling": inner["t"]}
    t["gradient steps"] -= inner["t"]
    t["other"] = wall - sum(t.values())
    return {"episodes": episodes, "decisions": r["steps"], "updates": r["updates"], "wall_s": wall, "decisions_per_s": r["steps"] / wall,
            "seconds": t, "share": {k: v / wall for k, v in t.items()}, "calls": w.n}


def _episodes(args) -> tuple[int, float]:
    cfg, maker, reward, scs = args
    env, n, t0 = TradingEnv(cfg, maker, reward), 0, time.perf_counter()
    for sc in scs:
        x, mask = env.reset(sc)
        done, i = x is None, 0
        while not done:
            legal = [j for j, ok in enumerate(mask) if ok]
            x, mask, _, done, _ = env.step(legal[i // 8 % len(legal)])
            i += 1
        n += i
    return n, time.perf_counter() - t0


def scenarios(p: P4, n: int) -> list[Scenario]:
    from ..sim.scenarios import TUNE_REGIMES
    s, opp = p.seeds("debug"), rivals(p)
    return [Scenario(TUNE_REGIMES[i % 7], s[i % len(s)], None, None, (opp[i % len(opp)],) if i % 2 else (), i % 2) for i in range(n)]


def by_module(p: P4, norm: dict) -> dict:
    job, pr = make_job(p, "c2_child", 0, norm), cProfile.Profile()
    pr.enable()
    n, _ = _episodes((job["cfg"], job["maker"], job["reward"], scenarios(p, 6)))
    pr.disable()
    tot, out, top = 0.0, {}, []
    for (f, line, fn), (_, calls, tt, _, _) in pstats.Stats(pr).stats.items():
        g = next((g for k, g in GROUPS if f"aegismm/{k}" in f), "Python built-ins and standard library")
        out[g] = out.get(g, 0.0) + tt
        tot += tt
        top.append((tt, f"{Path(f).name}:{fn}", calls))
    return {"decisions": n, "share": {k: v / tot for k, v in sorted(out.items(), key=lambda t: -t[1])},
            "hottest": [{"function": f, "share": t / tot, "calls": c} for t, f, c in sorted(top, reverse=True)[:12]],
            "note": "cProfile inflates small Python calls; read the shares as a ranking, not as exact times"}


def scaling(p: P4, norm: dict, per_worker: int = 6) -> list[dict]:
    job, out = make_job(p, "c2_child", 0, norm), []
    for w in sorted({1, 2, 4, p.workers}):
        args = [(job["cfg"], job["maker"], job["reward"], scenarios(p, per_worker))] * w
        with pool(w) as ex:
            list(ex.map(_episodes, [(*a[:3], a[3][:1]) for a in args]))          # start-up and imports are not timed
            t0 = time.perf_counter()
            n = sum(r[0] for r in ex.map(_episodes, args))
            dt = time.perf_counter() - t0
        out.append({"workers": w, "decisions_per_s": n / dt, "episodes_per_s": w * per_worker / dt})
    for r in out:
        r["efficiency"] = r["decisions_per_s"] / out[0]["decisions_per_s"] / r["workers"]
    return out


def stage_profile(p: P4, out: Path, ctx: dict, episodes: int = 40) -> dict:
    norm = read(out / "normalizer.json")
    ph, mod, sc = phases(p, norm, episodes), by_module(p, norm), scaling(p, norm)
    f = next(iter(sorted((out / "train").glob("*/*.json"))), None)              # a real training record, read and written back
    t0 = time.perf_counter()
    size = len(json.dumps(json.loads(f.read_text()))) if f else 0
    ser = time.perf_counter() - t0
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1e6 if sys.platform == "darwin" else 1e3)
    env = ph["share"]["environment"]
    res = {"host": ctx["manifest"]["platform"], "python": ctx["manifest"]["python"], "split": "debug", "training": ph, "environment_by_module": mod, "worker_scaling": sc,
           "serialization": {"training_record_bytes": size, "read_and_write_s": ser}, "peak_rss_mb": rss,
           "acceleration_gate": {"environment_share": env, "speedup_if_environment_were_free": 1 / (1 - env),
                                 "largest_single_function_share": mod["hottest"][0]["share"],
                                 "hot_loop_over_half": mod["hottest"][0]["share"] > 0.5}}
    write(out / "profile.json", res)
    print(json.dumps({"share": ph["share"], "scaling": sc, "gate": res["acceleration_gate"]}, indent=1))
    return res

