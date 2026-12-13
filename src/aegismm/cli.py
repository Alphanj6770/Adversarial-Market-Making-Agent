"""Command line: demo (the submitted agent), baseline-demo, replay, research (fit + locked evaluation), match, bench, regression."""
from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

from . import __version__
from .agent.bundle import NEEDS_MODEL, POLICY_IDS, RL_POLICY_IDS, BundleError, load_bundle
from .config import Config, config_hash, from_dict, load_config, to_jsonable
from .evaluation import bench as bench_mod
from .evaluation.exporter import export_episode
from .evaluation.match import OPPONENTS, TIE_RULE, check_panel, run_match, run_tournament_mock, scenarios
from .evaluation.replay import replay_log
from .evaluation.research import (NoFeasibleConfig, ResearchCfg, evaluate_locked, fit_stage, n_workers,
                                  phase1_regression)
from .evaluation.runner import BotSpec, aggregate, paired_report, run_episode, run_suite, single
from .evaluation.safety import SAFETY_VERSION, failed, problems
from .evaluation.scoring import SCORE_VERSION

ROOT = Path(__file__).resolve().parents[2]


class UsageError(Exception):
    """A wrong request or input file: one line on stderr and exit code 2. Anything else keeps its traceback."""


def code_hash() -> str:
    h = hashlib.sha256()
    for p in sorted((Path(__file__).parent).rglob("*.py")):
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def git_state() -> dict:
    """Commit SHA and dirty flag of the working tree (None outside a git checkout)."""
    import subprocess
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10)
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", "tests", "configs", "pyproject.toml", "uv.lock"],
                               cwd=ROOT, capture_output=True, text=True, timeout=10)
        if sha.returncode != 0:
            return {"git_sha": None, "git_dirty": None}
        return {"git_sha": sha.stdout.strip(), "git_dirty": bool(dirty.stdout.strip())}
    except (OSError, subprocess.SubprocessError):
        return {"git_sha": None, "git_dirty": None}


def _sha_file(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.is_file() else None


def _cfg(path: str | None, default: str = "demo.toml") -> Config:
    if path:
        try:
            return load_config(path)
        except (OSError, ValueError, TypeError) as e:
            raise UsageError(f"configuration {path}: {e}") from e
    p = ROOT / "configs" / default
    if not p.exists():   # never fall back silently to built-in defaults: that changes every result (see docs/ai-audit.md)
        raise SystemExit(f"config not found: {p}. Pass --config PATH or run from a source checkout.")
    return load_config(p)


def _manifest(cfg: Config, kind: str, seeds: dict, extra: dict | None = None) -> dict:
    m = {"kind": kind, "version": __version__, "code_hash": code_hash(), "config_hash": config_hash(cfg),
         "lockfile_sha": _sha_file(ROOT / "uv.lock"), **git_state(), "seeds": seeds, "python": sys.version.split()[0],
         "platform": platform.platform(), "machine": platform.machine(), "config": to_jsonable(cfg)}
    m.update(extra or {})
    return m


def _fmt_table(rows: list[list], header: list[str]) -> str:
    w = [max(len(str(x)) for x in col) for col in zip(header, *rows)]
    line = lambda r: "  ".join(str(x).rjust(n) for x, n in zip(r, w))
    return "\n".join([line(header), line(["-" * n for n in w]), *map(line, rows)])


def _fmt(x, nd=1):
    return "n/a" if x is None or x != x else f"{x:.{nd}f}"


def _fresh_dir(base: Path) -> Path:
    """`base`, or `base-2`, `base-3`, ...: a demo can be repeated and never replaces an earlier output."""
    for i in range(1, 10_000):
        d = base if i == 1 else base.with_name(f"{base.name}-{i}")
        try:
            d.mkdir(parents=True)
            return d
        except FileExistsError:
            continue
    raise UsageError(f"too many runs named {base}")


# ------------------------------------------------------------------ demo
def cmd_demo(a) -> int:
    """The submitted agent on sample inputs (evaluation/submission.py). Exit code 0 only if every check passed."""
    from .evaluation import submission
    t0 = time.time()
    cfg = _cfg(a.config, "submission-demo.toml")
    try:
        submission.load_bots(cfg, ROOT)                   # nothing is written if a bundle is missing or different
    except ValueError as e:
        raise UsageError(f"demo refused: {e}") from e
    out = _fresh_dir(Path(a.out) / f"demo-{config_hash(cfg)[:8]}")
    s = submission.run(cfg, ROOT, out)
    m = _manifest(cfg, "submission-demo", {"debug": cfg.extra["demo"]["seeds"]},
                  {"log_digest": s["recorded"]["digest"], "bundles": s["bundles"], "safety_version": SAFETY_VERSION, "pass": s["pass"],
                   "wall_s": time.time() - t0})
    (out / "manifest.json").write_text(json.dumps(m, indent=2, allow_nan=False))
    print(f"\n{'DEMO PASSED' if s['pass'] else 'DEMO FAILED'} in {time.time() - t0:.1f}s  "
          f"(code {m['code_hash']}, config {m['config_hash']}, no training, no network)\nWrote {out}")
    return 0 if s["pass"] else 1


def cmd_stress(a) -> int:
    """S5H with and without the session guard in six stress regimes (evaluation/stress.py). Exit 0 only if safe."""
    from .agent.guardrails import GuardCfg
    from .evaluation import stress
    t0 = time.time()
    cfg = _cfg(a.config, "submission-demo.toml")
    try:
        guard = GuardCfg.from_dict(cfg.extra.get("guard"))
    except (TypeError, ValueError) as e:
        raise UsageError(f"[guard] section: {e}") from e
    out = _fresh_dir(Path(a.out) / f"stress-{config_hash(cfg)[:8]}")
    s = stress.run(cfg, ROOT, out, n_seeds=a.seeds, workers=a.workers, guard=guard)
    m = _manifest(cfg, "stress", {"stress": s["seeds"]}, {"pass": s["pass"], "wall_s": time.time() - t0})
    (out / "manifest.json").write_text(json.dumps(m, indent=2, allow_nan=False))
    print(f"Wrote {out}")
    return 0 if s["pass"] else 1


def cmd_baseline_demo(a) -> int:
    """The Phase 1 demo with untuned rules, kept as a regression check: its replay digest must never change."""
    t0 = time.time()
    cfg = _cfg(a.config)
    out = _fresh_dir(Path(a.out) / f"baseline-demo-{config_hash(cfg)[:8]}")
    regimes = ["balanced", "trend", "burst", "thin"]
    seeds = list(cfg.seeds.val[:3])
    names = ["idle", "s0", "s1", "s2", "s3"]
    specs = [single(cfg, n.upper() if n != "idle" else "idle", policy=n) for n in names]
    res = run_suite(cfg, regimes, seeds, specs)
    rows = []
    for s in specs:
        ag = aggregate(res, s.name)
        rows.append([s.name, _fmt(ag["pnl_mean"]), _fmt(ag["worst5_mean"]), f"{ag['fills']:.0f}", f"{ag['rms_inv']:.2f}",
                     f"{ag['uptime']:.2f}", ag["hard_violations"], ag["violation_events"], ag["invariant_checks_min"]])
    print(f"Terminal liquidation P&L in ticks (score local_v2), {len(regimes)} regimes x {len(seeds)} seeds, "
          f"{cfg.sim.episode_s:.0f}s episodes. UNTUNED rules; the submitted agent runs in `demo`.")
    print(_fmt_table(rows, ["policy", "pnl_mean", "worst5%", "fills", "rms_inv", "uptime", "hard_viol", "viol_events", "checks_min"]))
    log = out / "events.jsonl"
    spec = single(cfg, "S3", policy="s3", log_decisions=True)
    r = run_episode(cfg, "trend", seeds[0], [spec], record_path=str(log), keep_engines=True)
    rep = replay_log(log, cfg, r.digest, require_digest=True)
    with open(out / "decisions.jsonl", "w") as f:
        for d in r.bots[0].engine.decision_log:
            f.write(json.dumps(d, default=str) + "\n")
    print(f"\nRecorded episode trend/{seeds[0]}: {rep['commands']} venue commands, {rep['fills']} fills, "
          f"replay {'OK' if rep['ok'] else 'FAILED ' + str(rep['errors'][:2])} (digest verified: {rep['digest_verified']}), "
          f"digest {r.digest[:12]}")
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
        {"log_digest": r.digest, "wall_s": time.time() - t0,
         "invariant_checks": {n: summary["aggregate"][n]["invariant_checks_total"] for n in res}}), indent=2, default=str))
    print(f"Wrote {out}  ({time.time() - t0:.1f}s)")
    bad = [n for n in res if any(failed(problems(b, b.conserved)) for b in res[n].values())]
    return 0 if rep["ok"] and rep["digest_verified"] and not bad else 1


# ------------------------------------------------------------------ replay
def cmd_replay(a) -> int:
    run = Path(a.run)
    try:
        man = json.loads((run / "manifest.json").read_text())
        c = dict(man["config"])                           # the run's own configuration, checked against its hash below
        cfg = _cfg(a.config) if a.config else from_dict({**c.pop("extra", {}), **c})
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise UsageError(f"{run} is not a recorded run: {type(e).__name__} {e}") from e
    if not (run / "events.jsonl").is_file():
        raise UsageError(f"{run} has no events.jsonl")
    if man.get("config_hash") and man["config_hash"] != config_hash(cfg):
        print(f"refusing: manifest config hash {man['config_hash']} != supplied config {config_hash(cfg)}", file=sys.stderr)
        return 2
    rep = replay_log(run / "events.jsonl", cfg, man.get("log_digest"), require_digest=True)
    print(json.dumps(rep, indent=2))
    return 0 if rep["ok"] else 1


# ------------------------------------------------------------------ research (fit + locked evaluation)
def _run_id(cfg: Config, quick: bool) -> str:
    return f"p2-{code_hash()[:8]}-{config_hash(cfg)[:8]}-{'quick' if quick else 'full'}"


def cmd_research(a) -> int:
    cfg = _cfg(a.config, "research-phase2.toml")
    rc = ResearchCfg.from_cfg(cfg)
    out = Path(a.out) / _run_id(cfg, a.quick)
    if out.exists():
        print(f"refusing to overwrite existing evidence: {out}", file=sys.stderr)
        return 2
    out.mkdir(parents=True)
    ch = code_hash()
    (out / "manifest.json").write_text(json.dumps(_manifest(cfg, "research-phase2", {
        "train": list(cfg.seeds.train), "val": list(cfg.seeds.val), "test": list(cfg.seeds.test)},
        {"limits": to_jsonable(rc), "quick": a.quick, "declared_before_fit": True}), indent=2, default=str))
    try:
        fit = fit_stage(cfg, rc, out / "fit", a.quick, ch)
    except NoFeasibleConfig as e:
        print(f"FIT FAILED CLOSED: {e}", file=sys.stderr)
        (out / "FAILED.txt").write_text(str(e))
        return 3
    print(f"fit done in {fit['wall_s']:.0f}s; deployment candidate: {fit['deployment_candidate']}")
    res = evaluate_locked(cfg, rc, out / "fit", out / "evaluate", a.quick, ch)
    rows = [[n, _fmt(x["pnl_mean"]), _fmt(x["pnl_median"]), _fmt(x["worst5_mean"]), f"n={x['worst5_n']}",
             f"{x['fills']:.0f}", f"{x['rms_inv']:.2f}", f"{x['uptime']:.2f}", x["hard_violations"],
             x["violation_events"], x["invariant_checks_min"]] for n, x in res["summary"].items()]
    print(_fmt_table(rows, ["policy", "mean", "median", "worst5%", "tail_n", "fills", "rms_inv", "uptime", "hard", "viol", "checks_min"]))
    p = res["primary_contrast"]
    print(f"\nPRIMARY {p['a']} - {p['b']}: {p['mean']:+.1f} ticks, 95% CI seed-cluster [{p['ci_seed_cluster'][0]:.1f}, "
          f"{p['ci_seed_cluster'][1]:.1f}], regime-stratified [{p['ci_regime_stratified'][0]:.1f}, {p['ci_regime_stratified'][1]:.1f}]")
    for c in res["secondary_contrasts"]:
        print(f"  {c['a']:>11} - {c['b']:<11} {c['mean']:+8.1f}  seed-CI [{c['ci_seed_cluster'][0]:.1f},{c['ci_seed_cluster'][1]:.1f}]  p_holm={c['p_holm']:.3f}")
    ra = res["risk_audit"]
    code_changed = code_hash() != ch
    if code_changed:
        print("CODE CHANGED DURING THE RUN: evidence is invalid", file=sys.stderr)
    fail = (["code_changed_during_run"] if code_changed else []) + [n for n, r in ra.items() if r["hard_violations"] or r["violation_events"] or r["integrity_incidents"]
            or (n != "idle" and r["invariant_checks_min"] <= 0) or r["unscorable"]]
    (out / "manifest.json").write_text(json.dumps({**json.loads((out / "manifest.json").read_text()),
                                                   "risk_failures": fail, "wall_s": fit["wall_s"]}, indent=2, default=str))
    print(f"Wrote {out}")
    if fail:
        print(f"RISK GATE FAILED for: {fail}", file=sys.stderr)
        return 4
    return 0


# ------------------------------------------------------------------ match
def _untuned(cfg: Config, policy: str) -> BotSpec:
    if policy in NEEDS_MODEL or policy in RL_POLICY_IDS:
        raise UsageError(f"{policy} cannot run untuned: it needs a fitted model, pass --bundle")
    if policy not in POLICY_IDS | {"idle"}:
        raise UsageError(f"unknown policy {policy}; built-in policies: {', '.join(sorted(POLICY_IDS - NEEDS_MODEL))}, idle")
    return BotSpec(f"untuned_{policy}", dataclasses.replace(cfg.agent, policy=policy))


def _bundle_bot(cfg: Config, path: str) -> tuple[BotSpec, dict]:
    """The label carries the hash, because different weights can share a policy id. The engine settings, including the
    decision interval, are the bundle's own: the policy was fitted for them."""
    b = load_bundle(path, cfg.instrument)
    return (BotSpec(f"bundle_{b.policy_id}_{b.sha256[:8]}", b.agent, b.fill_model, rl=b.rl),
            {"policy_id": b.policy_id, "bundle_sha256": b.sha256, "file": Path(path).name, "agent": to_jsonable(b.agent)})


def cmd_match(a) -> int:
    cfg = _cfg(a.config, "tournament-mock.toml")
    bots, about = [], {}
    for b, info in [_bundle_bot(cfg, x) for x in a.bundle or []] + [(_untuned(cfg, x), None) for x in a.untuned or []]:
        if b.name in about:
            raise UsageError(f"{b.name} was given twice")
        bots.append(b)
        about[b.name] = info or {"policy_id": b.cfg.policy, "bundle_sha256": None, "agent": to_jsonable(b.cfg)}
    if not bots:
        raise UsageError("no bot given: pass --bundle PATH (tuned) or --untuned POLICY (explicitly untuned)")
    rival = None
    if a.versus:
        rival, info = _bundle_bot(cfg, a.versus)
        if rival.name in about:
            raise UsageError(f"{rival.name} cannot play itself")
        rival = dataclasses.replace(rival, name=f"opp_{rival.name}")
        about[rival.name] = info
    if not 1 <= a.seeds <= len(cfg.seeds.test):
        raise UsageError(f"--seeds must be between 1 and {len(cfg.seeds.test)}, the number of match seeds in the configuration")
    seeds = list(cfg.seeds.test[: a.seeds])
    regimes = [x.strip() for x in a.regimes.split(",")]
    try:
        check_panel(regimes, seeds)
    except ValueError as e:
        raise UsageError(str(e)) from e
    # everything that determines the result, so equal identifiers mean equal evidence
    setup = {"kind": "match", "code_hash": code_hash(), "config": to_jsonable(cfg), "bots": about, "seeds": seeds, "regimes": regimes,
             "opponents": rival.name if rival else OPPONENTS, "scenarios": "equal_latency" if rival else to_jsonable(scenarios(cfg)),
             "score_version": SCORE_VERSION, "tie_rule": TIE_RULE, "safety_version": SAFETY_VERSION}
    run_id = hashlib.sha256(json.dumps(setup, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    out = Path(a.out) / f"match-{run_id[:12]}"
    try:
        out.mkdir(parents=True)                          # claimed before the first episode
    except FileExistsError:
        raise UsageError(f"refusing to overwrite existing evidence: {out}") from None
    res = ([run_match(cfg, b, rival, regimes, seeds, "equal_latency") for b in bots] if rival
           else run_tournament_mock(cfg, bots, regimes, seeds))
    ci = lambda r: "n/a" if r["lo"] is None else f"[{r['lo']:.1f},{r['hi']:.1f}]"
    rows = [[r["bot"], r["opponent"], r["scenario"], "n/a" if r["mean_diff"] is None else f"{r['mean_diff']:+.1f}", ci(r),
             f"{r['win']}/{r['tie']}/{r['loss']}", f"{r['paired_win']}/{r['paired_tie']}/{r['paired_loss']}",
             f"{r['matches']}/{r['attempted']}", sum(r["ours_safety"].values()), sum(r["opp_safety"].values())] for r in res]
    print(f"matches per row = {len(regimes)} regimes x {len(seeds)} seeds x 2 seats = {len(regimes) * len(seeds) * 2}; "
          f"tie rule {res[0]['tie_rule']}; CI clustered by (regime, seed)")
    print(_fmt_table(rows, ["bot", "opponent", "scenario", "mean_diff", "95% CI", "W/T/L", "paired W/T/L", "valid", "own_fail", "opp_fail"]))
    flat = [{"bot": r["bot"], **row} for r in res for row in r["rows"]]
    with open(out / "head_to_head.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[k for k in flat[0] if k != "ours_policy_stats"], extrasaction="ignore")
        w.writeheader()
        w.writerows(flat)
    (out / "summary.json").write_text(json.dumps([{k: v for k, v in r.items() if k != "rows"} for r in res], indent=2, allow_nan=False))
    (out / "manifest.json").write_text(json.dumps(_manifest(cfg, "match", {"test": seeds, "regimes": regimes},
                                                            {"run_id": run_id, "setup": setup, "bots": [b.name for b in bots]}), indent=2, default=str))
    print(f"Wrote {out}")
    bad = [x for r in res for x in r["rows"] if not x["valid"]]
    for x in bad[:10]:
        print(f"INVALID {x['scenario']} vs {x['opponent']}, {x['regime']}/{x['seed']}, seat {'2' if x['swap'] else '1'}: {x['reason']}", file=sys.stderr)
    if bad:
        print(f"{len(bad)} matches have no valid score", file=sys.stderr)
    return 1 if bad else 0


# ------------------------------------------------------------------ Phase 4
def cmd_p4(a) -> int:
    from .evaluation.phase4 import STAGES, run_stage
    if a.stage not in STAGES:
        print(f"unknown stage {a.stage}; choose from {', '.join(STAGES)}", file=sys.stderr)
        return 2
    cfg = _cfg(a.config, "research-phase4.toml")
    return run_stage(cfg, a.stage, Path(a.run), code_hash, git_state(), _manifest(cfg, "phase4", {}), a.arms.split(",") if a.arms else None)


# ------------------------------------------------------------------ bench / regression
def cmd_bench(a) -> int:
    cfg = _cfg(a.config)
    if a.bundle and a.policy:
        raise UsageError("give --policy or --bundle, not both")
    bot = _bundle_bot(cfg, a.bundle)[0] if a.bundle else _untuned(cfg, a.policy or "s3")
    res = {"bundle": bot.name if a.bundle else None, **bench_mod.bench(cfg, bot=bot)}
    print(json.dumps(res, indent=2))
    if a.out_file:
        Path(a.out_file).write_text(json.dumps(res, indent=2))
    return 0


def cmd_regression(a) -> int:
    cfg = _cfg(a.config, "research-phase2.toml")
    res = phase1_regression(cfg, n_workers(ResearchCfg.from_cfg(cfg)))
    print(res["label"])
    for n, r in res["results"].items():
        print(f"  {n}: phase1 reported {r['pnl_mean_phase1_reported']:+.1f}  phase2 code {r['pnl_mean_phase2_code']:+.1f}  "
              f"delta {r['delta']:+.1f}  hard={r['hard_violations']} viol={r['violation_events']} checks_min={r['invariant_checks_min']}")
    if a.out_file:
        Path(a.out_file).write_text(json.dumps(res, indent=2))
    return 0


def cmd_export(a) -> int:
    cfg = _cfg(a.config)
    try:
        info = export_episode(cfg=cfg, regime=a.regime, seed=a.seed, policy=a.policy, out_dir=a.out,
                              bundle_path=a.bundle, episode_s=a.episode_s, force=a.force)
    except (BundleError, ValueError, FileExistsError) as e:
        print(f"export refused: {e}", file=sys.stderr)
        return 2
    print(json.dumps(info, indent=2))
    ok = info["replayOk"] and info["hardViolations"] == 0 and info["invariantViolations"] == 0 and info["invariantChecks"] > 0
    return 0 if ok else 1


def cmd_frontend_data(a) -> int:
    from .frontend_data import build
    cfg = _cfg(a.config, "research-phase2.toml")
    info = build(Path(a.dir), cfg, Path(a.evidence or ROOT / "results" / "phase2"))
    print(f"frontend data written to {info['out']} ({info['files']} files, {info['episodes']} episodes); "
          f"field reference: docs/FRONTEND_DATA.md")
    if a.evidence is None:
        from .frontend_phase3 import build as build3
        info = build3(Path(a.dir) / "phase3", _cfg(None, "research-phase3.toml"), ROOT / "results" / "phase3",
                      ROOT / "results" / "phase2" / "bundles")
        print(f"Phase 3 data written to {info['out']} ({info['files']} files, {info['episodes']} episodes); "
              f"field reference: docs/FRONTEND_DATA_PHASE3.md")
        p4 = ROOT / "results" / "phase4"
        if (p4 / "main" / "report.json").is_file():
            from .evaluation.p4_config import load as load4
            from .frontend_phase4 import build as build4
            info = build4(Path(a.dir) / "phase4", load4(_cfg(None, "research-phase4.toml")), p4 / "main", p4 / "spent_seeds.jsonl")
            print(f"Phase 4 data written to {info['out']} ({info['files']} files, {info['episodes']} episodes); "
                  f"field reference: docs/FRONTEND_DATA_PHASE4.md")
    return 0


# ------------------------------------------------------------------ Phase 3 (optional `rl` dependency group for training)
P3_STAGES = ("prepare", "controls", "pilot", "train", "select", "lock", "evaluate", "match")


def cmd_rl(a) -> int:
    from .rl import pipeline as pl
    cfg = _cfg(a.config, "research-phase3.toml")
    p = pl.load(cfg)
    out = Path(a.run)
    stages = P3_STAGES if a.stage == "all" else (a.stage,)
    for st in stages:
        t0 = time.time()
        print(f"[{st}]", flush=True)
        try:
            if st == "prepare":
                pl.stage_prepare(p, out, _manifest(cfg, "research-phase3", p.raw["seeds"], {"split_sha256": pl.split_hash(p)}))
            elif st == "lock":
                pl.stage_lock(p, out, code_hash(), git_state())
            elif st in ("evaluate", "match"):
                getattr(pl, f"stage_{st}")(p, out, code_hash())
                if code_hash() != pl.read(out / "lock.json")["code_hash"]:
                    print("CODE CHANGED DURING THE RUN: evidence is invalid", file=sys.stderr)
                    return 4
            else:
                getattr(pl, f"stage_{st}")(p, out)
        except (pl.StageError, BundleError) as e:
            print(f"{st} refused: {e}", file=sys.stderr)
            return 3
        print(f"[{st}] {time.time() - t0:.0f}s", flush=True)
    return 0


def cmd_objectives(a) -> int:
    from .evaluation import objectives as ob
    try:
        prices = {k: float(x) for k, _, x in (p.partition("=") for p in a.price or [])}
        if len(prices) != len(a.price or []):
            raise UsageError("a risk was given twice")
        rep = ob.report(ob.evidence(ROOT), prices, a.draws)
    except (OSError, ValueError) as e:
        raise UsageError(str(e)) from e
    ob.describe(rep)
    if a.out_file:
        Path(a.out_file).write_text(json.dumps(rep, indent=1, allow_nan=False) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aegismm", description=__doc__)
    ap.add_argument("--config", default=None)
    ap.add_argument("--out", default=str(ROOT / "runs"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="the submitted agent S5H on sample inputs: trades, replays, plays opponents").set_defaults(fn=cmd_demo)
    sub.add_parser("baseline-demo", help="untuned rules; regression digest").set_defaults(fn=cmd_baseline_demo)
    p = sub.add_parser("stress", help="S5H with and without the session guard in six stress regimes")
    p.add_argument("--seeds", type=int, default=30); p.add_argument("--workers", type=int, default=4)
    p.set_defaults(fn=cmd_stress)
    p = sub.add_parser("replay"); p.add_argument("run"); p.set_defaults(fn=cmd_replay)
    p = sub.add_parser("research"); p.add_argument("--quick", action="store_true"); p.set_defaults(fn=cmd_research)
    p = sub.add_parser("match")
    p.add_argument("--bundle", action="append", help="validated strategy bundle (repeatable); each plays the built-in rules")
    p.add_argument("--versus", help="play every given bot against this bundle instead of the built-in rules")
    p.add_argument("--untuned", action="append", help="explicitly untuned built-in policy (repeatable)")
    p.add_argument("--seeds", type=int, default=6)
    p.add_argument("--regimes", default="balanced,trend,burst")
    p.set_defaults(fn=cmd_match)
    p = sub.add_parser("bench"); p.add_argument("--policy", help="built-in rule (default s3)")
    p.add_argument("--bundle"); p.add_argument("--out-file", default=None)
    p.set_defaults(fn=cmd_bench)
    p = sub.add_parser("objectives", help="which frozen policy each score would prefer, from stored episodes (retrospective)")
    p.add_argument("--price", action="append", metavar="RISK=TICKS", help="score = profit - ticks * risk; risks: volatility, inventory, drawdown, tail")
    p.add_argument("--draws", type=int, default=10_000); p.add_argument("--out-file"); p.set_defaults(fn=cmd_objectives)
    p = sub.add_parser("p4"); p.add_argument("stage"); p.add_argument("--run", default="runs/p4/main")
    p.add_argument("--config", default=argparse.SUPPRESS)      # also accepted before the subcommand
    p.add_argument("--arms"); p.set_defaults(fn=cmd_p4)
    p = sub.add_parser("regression"); p.add_argument("--out-file", default=None); p.set_defaults(fn=cmd_regression)
    p = sub.add_parser("export")
    p.add_argument("regime")
    p.add_argument("seed", type=int)
    p.add_argument("--policy", default=None, help="built-in policy (default s3); taken from the bundle if --bundle is given")
    p.add_argument("--out", required=True)
    p.add_argument("--bundle", default=None)
    p.add_argument("--episode-s", type=float, default=None)
    p.add_argument("--force", action="store_true", help="overwrite a non-empty export directory")
    p.set_defaults(fn=cmd_export)
    p = sub.add_parser("frontend-data", help="write the precomputed JSON data contract for a frontend")
    p.add_argument("--dir", default=str(ROOT / "frontend" / "public" / "data"))
    p.add_argument("--evidence", default=None)
    p.set_defaults(fn=cmd_frontend_data)
    p = sub.add_parser("rl", help="Phase 3 reinforcement-learning pipeline (docs/PHASE_3_PLAN.md)")
    p.add_argument("stage", choices=(*P3_STAGES, "all"))
    p.add_argument("--run", required=True, help="run directory; stages refuse to overwrite their own output")
    p.set_defaults(fn=cmd_rl)
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except (UsageError, BundleError) as e:
        print(f"{a.cmd}: {e}", file=sys.stderr)
        return 2
