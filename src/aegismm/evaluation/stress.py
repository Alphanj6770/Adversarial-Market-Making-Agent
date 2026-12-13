"""Stress study of the session guard (`make stress`, docs/STRESS.md).

The submitted agent S5H plays alone in six stress regimes, three ways on identical exogenous episodes:
  S5H          the frozen bundle, unchanged (the submission);
  S5H+guard    the full SessionGuard with the GuardCfg defaults;
  S5H+noshock  the same without the shock breaker (ablation of its newest, most active control).
History (docs/STRESS.md): guard v1 was evaluated once on seeds 610001-610030 and did not help (-0.6 [-2.4, 1.0] ticks, worse
worst-5 %); v2 defaults were then chosen on pilot seeds 600001-600020 only, and are evaluated on fresh seeds from 620001. Differences are paired by episode, with
95 % intervals from resampling whole seeds (a seed is shared across regimes).

PASS means safety only: no hard-limit, gate, invariant or integrity incident, every episode scorable, conserved and
cleanly shut down, and the kill switch's own invariant (no |q| beyond the reach at the trip) never breached. P&L is
reported, never gated: a guard that costs money in calm markets is a finding, not a failure.
"""
from __future__ import annotations

import csv
import dataclasses
import functools
import json
import time
from pathlib import Path

from ..agent.bundle import load_bundle
from ..agent.guardrails import GuardCfg, guarded_policy
from ..config import Config, to_jsonable
from ..sim.scenarios import GUARD_STRESS_REGIMES
from . import metrics, safety
from .runner import BotSpec, aggregate, paired_report, run_suite

BUNDLE = "results/phase3/selected_bundle.json"
PILOT_SEEDS = tuple(range(600001, 600021))
EVAL_FIRST_SEED = 620001
SPENT_SEEDS = (610001, 610030)                # guard v1 evaluation; never reuse
NO_SHOCK = {"jump_ticks": 0.0, "spread_ticks": 0}


def arms(b, guard: GuardCfg) -> list[BotSpec]:
    def wrap(name: str, g: GuardCfg) -> BotSpec:
        return BotSpec(name, b.agent, b.fill_model, rl=b.rl,
                       factory=functools.partial(guarded_policy, b.agent.policy, b.fill_model, False, b.rl, g))
    return [BotSpec("S5H", b.agent, b.fill_model, rl=b.rl),
            wrap("S5H+guard", guard),
            wrap("S5H+noshock", dataclasses.replace(guard, **NO_SHOCK))]


def _table(say, head: list, rows: list[list]) -> None:
    w = [max(len(str(x)) for x in col) for col in zip(head, *rows)]
    for r in (head, ["-" * n for n in w], *rows):
        say("  " + "  ".join(str(x).rjust(n) for x, n in zip(r, w)))


def _fmt(x: float) -> str:
    return f"{x:+.1f}" if x == x else "n/a"


def run(cfg: Config, root: Path, out: Path, n_seeds: int = 30, workers: int = 4, guard: GuardCfg | None = None,
        regimes: tuple = GUARD_STRESS_REGIMES, say=print) -> dict:
    t0 = time.perf_counter()
    guard = guard or GuardCfg()
    b = load_bundle(root / BUNDLE, cfg.instrument)
    specs = arms(b, guard)
    names = [s.name for s in specs]
    seeds = list(range(EVAL_FIRST_SEED, EVAL_FIRST_SEED + n_seeds))
    say(f"Stress study: {len(regimes)} regimes x {n_seeds} seeds x {len(specs)} arms, {cfg.sim.episode_s:.0f} s episodes, "
        f"bundle {b.sha256[:12]}")
    res = run_suite(cfg, list(regimes), seeds, specs, workers=workers)

    rows, safe, by_regime = [], {n: {} for n in names}, []
    for n in names:
        for (reg, sd), r in sorted(res[n].items()):
            p = safety.problems(r, r.conserved)
            p["kill_breach"] = r.policy_stats.get("guard_kill_breach", 0)
            safe[n] = safety.add(safe[n], p)
            rows.append({"arm": n, "regime": reg, "seed": sd, "pnl_ticks": r.pnl, "max_dd": r.max_dd, "rms_inv": r.rms_inv,
                         "fills": r.fills, "killed": r.policy_stats.get("guard_killed", 0),
                         "tox_trips": sum(v for k, v in r.policy_stats.items() if k.startswith("guard_tox_trip")),
                         "collar": r.policy_stats.get("guard_collar", 0), **p})
    for reg in regimes:
        for n in names:
            a = aggregate({n: {k: v for k, v in res[n].items() if k[0] == reg}}, n)
            by_regime.append({"regime": reg, "arm": n, **{k: a[k] for k in ("pnl_mean", "worst5_mean", "max_dd", "rms_inv",
                                                                               "fills", "uptime")}})
    say("\nPer regime (ticks): mean P&L / worst-5 % mean / mean max drawdown")
    head = ["regime"] + [f"{n} {m}" for n in names for m in ("mean", "w5", "dd")]
    _table(say, head, [[r] + [x for n in names for x in _cells(by_regime, r, n)] for r in regimes])

    overall, contrasts = {}, {}
    for n in names:
        a = aggregate(res, n)
        pn = sorted(r.pnl for r in res[n].values() if r.scorable)
        overall[n] = {k: a[k] for k in ("episodes", "pnl_mean", "pnl_sd", "worst5_mean", "max_dd", "rms_inv", "uptime",
                                         "fills", "hard_violations", "gate_violations", "integrity_incidents")}
        overall[n]["worst1_mean"] = metrics.worst_tail_mean(pn, 0.01)[0]
        overall[n]["kills"] = sum(r.policy_stats.get("guard_killed", 0) for r in res[n].values())
    for n in names[1:]:
        contrasts[f"{n} - S5H"] = {f: paired_report(res, "S5H", n, f, cluster="seed") for f in ("pnl", "max_dd")}
    say("\nAll stress episodes")
    _table(say, ["arm", "mean P&L", "worst 5 %", "worst 1 %", "mean max DD", "RMS inv", "kills", "safety failures"],
           [[n, f"{o['pnl_mean']:.1f}", f"{o['worst5_mean']:.1f}", f"{o['worst1_mean']:.1f}", f"{o['max_dd']:.1f}",
             f"{o['rms_inv']:.2f}", o["kills"], safety.describe({k: v for k, v in safe[n].items() if k in safety.MEANING})
             + (f"; kill breach={safe[n]['kill_breach']}" if safe[n].get("kill_breach") else "")]
            for n, o in overall.items()])
    say("\nPaired against S5H, 95 % interval over seeds (ticks)")
    _table(say, ["contrast", "P&L", "max drawdown"],
           [[c, f"{_fmt(v['pnl']['mean'])} [{_fmt(v['pnl']['lo'])}, {_fmt(v['pnl']['hi'])}]",
             f"{_fmt(v['max_dd']['mean'])} [{_fmt(v['max_dd']['lo'])}, {_fmt(v['max_dd']['hi'])}]"] for c, v in contrasts.items()])

    ok = all(not safety.failed(s) for s in safe.values())
    summary = to_jsonable({"pass": ok, "agent_bundle_sha256": b.sha256, "guard": dataclasses.asdict(guard), "regimes": list(regimes),
                           "seeds": seeds, "pilot_seeds": list(PILOT_SEEDS), "overall": overall, "contrasts": contrasts,
                           "by_regime": by_regime, "safety": safe, "wall_s": time.perf_counter() - t0})
    (out / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False))
    with open(out / "episodes.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    say(f"\n{'STRESS PASSED' if ok else 'STRESS FAILED'} (safety only) in {time.perf_counter() - t0:.1f}s")
    return summary


def _cells(by_regime: list, reg: str, n: str) -> list[str]:
    r = next(x for x in by_regime if x["regime"] == reg and x["arm"] == n)
    return [f"{r['pnl_mean']:.1f}", f"{r['worst5_mean']:.1f}", f"{r['max_dd']:.1f}"]
