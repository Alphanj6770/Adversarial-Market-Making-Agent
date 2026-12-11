"""Command line: demo, replay/verify, research, match, bench."""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

from . import __version__
from .config import Config, config_hash, load_config, to_jsonable
from .evaluation import bench as bench_mod
from .evaluation.match import run_tournament_mock
from .evaluation.replay import replay_log
from .evaluation.research import run_research
from .evaluation.runner import BotSpec, aggregate, paired_report, run_episode, run_suite, single

ROOT = Path(__file__).resolve().parents[2]


def code_hash() -> str:
    h = hashlib.sha256()
    for p in sorted((Path(__file__).parent).rglob("*.py")):
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def _cfg(path: str | None) -> Config:
    if path:
        return load_config(path)
    p = ROOT / "configs" / "demo.toml"
    return load_config(p) if p.exists() else Config()


def _manifest(cfg: Config, kind: str, seeds: dict, extra: dict | None = None) -> dict:
    m = {"kind": kind, "version": __version__, "code_hash": code_hash(), "config_hash": config_hash(cfg),
         "seeds": seeds, "python": sys.version.split()[0], "platform": platform.platform(),
         "config": to_jsonable(cfg)}
    m.update(extra or {})
    return m


def _fmt_table(rows: list[list], header: list[str]) -> str:
    w = [max(len(str(x)) for x in col) for col in zip(header, *rows)]
    line = lambda r: "  ".join(str(x).rjust(n) for x, n in zip(r, w))
    return "\n".join([line(header), line(["-" * n for n in w]), *map(line, rows)])


def cmd_demo(a) -> int:
    t0 = time.time()
    cfg = _cfg(a.config)
    out = Path(a.out) / f"demo-{config_hash(cfg)[:8]}"
    out.mkdir(parents=True, exist_ok=True)
    regimes = ["balanced", "trend", "burst", "thin"]
    seeds = list(cfg.seeds.val[:3])
    names = ["idle", "s0", "s1", "s2", "s3"]
    specs = [single(cfg, n.upper() if n != "idle" else "idle", policy=n, check_invariants=True) for n in names]
    res = run_suite(cfg, regimes, seeds, specs)
    rows = []
    for s in specs:
        ag = aggregate(res, s.name)
        rows.append([s.name, f"{ag['pnl_mean']:.1f}", f"{ag['worst5_mean']:.1f}", f"{ag['fills']:.0f}",
                     f"{ag['rms_inv']:.2f}", f"{ag['uptime']:.2f}", ag["hard_violations"], ag["gate_violations"]])
    print(f"Terminal liquidation P&L in ticks, {len(regimes)} regimes x {len(seeds)} seeds, {cfg.sim.episode_s:.0f}s episodes")
    print(_fmt_table(rows, ["policy", "pnl_mean", "worst5%", "fills", "rms_inv", "uptime", "hard_viol", "gate_viol"]))
    # one fully recorded episode, then replay verification of the venue log
    log = out / "events.jsonl"
    spec = single(cfg, "S3", policy="s3", log_decisions=True, check_invariants=True)
    r = run_episode(cfg, "trend", seeds[0], [spec], record_path=str(log), keep_engines=True)
    rep = replay_log(log, cfg, r.digest)
    with open(out / "decisions.jsonl", "w") as f:
        for d in r.bots[0].engine.decision_log:
            f.write(json.dumps(d, default=str) + "\n")
    print(f"\nRecorded episode trend/{seeds[0]}: {rep['commands']} venue commands, {rep['fills']} fills, "
          f"replay {'OK' if rep['ok'] else 'FAILED ' + str(rep['errors'][:2])}, digest {r.digest[:12]}")
    summary = {"aggregate": {n: aggregate(res, n) for n in res},
               "paired_vs_S1": {n: paired_report(res, "S1", n) for n in res if n != "S1"},
               "replay": rep, "wall_s": time.time() - t0}
    with open(out / "episodes.csv", "w") as f:
        f.write("policy,regime,seed,pnl,fills,fees,rms_inv,uptime,final_inv\n")
        for n, d in res.items():
            for (reg, sd), b in sorted(d.items()):
                f.write(f"{n},{reg},{sd},{b.pnl:.3f},{b.fills},{b.fees:.3f},{b.rms_inv:.3f},{b.uptime:.3f},{b.final_inv}\n")
    (out / "summary.json").write_text(json.dumps(to_jsonable(summary), indent=2, default=str))
    (out / "manifest.json").write_text(json.dumps(_manifest(
        cfg, "demo", {"regimes": regimes, "seeds": seeds},
        {"log_digest": r.digest, "wall_s": time.time() - t0}), indent=2, default=str))
    print(f"Wrote {out}  ({time.time() - t0:.1f}s)")
    return 0 if rep["ok"] and all(a_["hard_violations"] == 0 and a_["gate_violations"] == 0
                                  for a_ in summary["aggregate"].values()) else 1


def cmd_replay(a) -> int:
    cfg = _cfg(a.config)
    run = Path(a.run)
    man = json.loads((run / "manifest.json").read_text())
    rep = replay_log(run / "events.jsonl", cfg, man.get("log_digest"))
    print(json.dumps(rep, indent=2))
    return 0 if rep["ok"] else 1


def cmd_research(a) -> int:
    cfg = _cfg(a.config or str(ROOT / "configs" / "research.toml"))
    out = Path(a.out) / f"research-{config_hash(cfg)[:8]}"
    log = run_research(cfg, out, quick=a.quick)
    (out / "manifest.json").write_text(json.dumps(_manifest(cfg, "research", log["seeds"], {"limits": log["limits"]}),
                                                  indent=2, default=str))
    rows = [[n, f"{x['pnl_mean']:.1f}", f"{x['worst5_mean']:.1f}", f"{x['fills']:.0f}", f"{x['rms_inv']:.2f}",
             f"{x['uptime']:.2f}", x["hard_violations"]] for n, x in log["test"].items()]
    print(_fmt_table(rows, ["policy", "pnl_mean", "worst5%", "fills", "rms_inv", "uptime", "hard_viol"]))
    print("\nPaired difference vs S2 (mean, 95% regime-stratified bootstrap):")
    for n, d in log["paired_vs_S2"].items():
        print(f"  {n:15s} {d['mean']:8.1f}  [{d['lo']:.1f}, {d['hi']:.1f}]  n={d['n']}")
    print(f"Wrote {out}  ({log['wall_s']:.0f}s)")
    return 0


def cmd_match(a) -> int:
    cfg = _cfg(a.config or str(ROOT / "configs" / "tournament-mock.toml"))
    over = {}
    if a.tuned and Path(a.tuned).exists():
        sel = json.loads(Path(a.tuned).read_text())["selected"]
        over = {**sel["s2"], **sel["s3"]}
        over["beta"] = tuple(over.get("beta", (0, 0, 0)))
    ours = BotSpec("ours", dataclasses.replace(cfg.agent, policy=a.policy, **over))
    seeds = list(cfg.seeds.test[: a.seeds])
    res = run_tournament_mock(cfg, ours, ["balanced", "trend", "burst"], seeds)
    rows = [[r["opponent"], r["scenario"], f"{r['mean_diff']:.1f}", f"[{r['lo']:.1f},{r['hi']:.1f}]",
             f"{r['win']}/{r['tie']}/{r['loss']}"] for r in res]
    print(_fmt_table(rows, ["opponent", "scenario", "mean_diff", "95% CI", "W/T/L"]))
    out = Path(a.out) / "tournament-mock"
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(res, indent=2, default=str))
    return 0


def cmd_bench(a) -> int:
    cfg = _cfg(a.config)
    res = bench_mod.bench(cfg, a.policy)
    print(json.dumps(res, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aegismm", description=__doc__)
    ap.add_argument("--config", default=None)
    ap.add_argument("--out", default=str(ROOT / "runs"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo").set_defaults(fn=cmd_demo)
    p = sub.add_parser("replay"); p.add_argument("run"); p.set_defaults(fn=cmd_replay)
    p = sub.add_parser("research"); p.add_argument("--quick", action="store_true"); p.set_defaults(fn=cmd_research)
    p = sub.add_parser("match"); p.add_argument("--policy", default="s3"); p.add_argument("--seeds", type=int, default=4)
    p.add_argument("--tuned", default=None); p.set_defaults(fn=cmd_match)
    p = sub.add_parser("bench"); p.add_argument("--policy", default="s3"); p.set_defaults(fn=cmd_bench)
    a = ap.parse_args(argv)
    return a.fn(a)
