"""The submission demo: load the frozen agent S5H, trade, replay, play opponents, and say PASS or FAIL.

It shows that the submitted agent runs, infers and stays safe. It is not evidence about performance: the seeds are debug
seeds and the episodes are few. Bundles are pinned by hash in the configuration; a missing or different file stops the
demo, nothing is trained, downloaded or replaced by another policy."""
from __future__ import annotations

import csv
import dataclasses
import json
import time
from pathlib import Path

from ..agent.bundle import Bundle, BundleError, load_bundle
from ..agent.catalog import ACTION_IDS
from ..config import Config, to_jsonable
from . import safety
from .match import check_panel, run_match
from .replay import replay_log
from .runner import BotSpec, aggregate, run_episode, run_suite

KEYS = {"regimes", "seeds", "record", "match_regimes", "bundles", "sha256"}


def load_bots(cfg: Config, root: Path) -> tuple[str, dict[str, Bundle]]:
    """(name of the submitted agent, every bundle). Raises ValueError (BundleError) before anything runs."""
    d = cfg.extra.get("demo")
    if not isinstance(d, dict) or set(d) != KEYS or list(d["bundles"]) != list(d["sha256"]) or len(d["bundles"]) < 2:
        raise ValueError(f"the configuration needs a [demo] section with {sorted(KEYS)} and one hash per bundle")
    check_panel(d["regimes"], d["seeds"])
    check_panel(d["match_regimes"], d["seeds"])
    check_panel([d["record"][0]], [d["record"][1]])
    out = {}
    for n, path in d["bundles"].items():
        b = load_bundle(root / path, cfg.instrument)
        if b.sha256 != d["sha256"][n]:
            raise BundleError(f"{n} ({path}) is {b.sha256[:12]}, not the pinned {d['sha256'][n][:12]}")
        out[n] = b
    agent = next(iter(out))
    if out[agent].rl is None:
        raise BundleError(f"{agent} has no learned selector; the submitted agent must be a catalogue policy")
    return agent, out


def bot(name: str, b: Bundle, **agent) -> BotSpec:
    return BotSpec(name, dataclasses.replace(b.agent, **agent), b.fill_model, rl=b.rl)


def run(cfg: Config, root: Path, out: Path, say=print) -> dict:
    """Writes episodes.csv, matches.csv, events.jsonl, decisions.jsonl and summary.json into the existing directory `out`."""
    t0, d = time.perf_counter(), cfg.extra["demo"]
    me, bundles = load_bots(cfg, root)
    say(f"Submitted agent: {me} = {bundles[me].policy_id}, bundle sha256 {bundles[me].sha256}")
    for n, b in list(bundles.items())[1:]:
        say(f"  compared with: {n} = {b.policy_id}, bundle sha256 {b.sha256[:16]}...")

    # ---- alone in the same markets
    specs = [bot(n, b) for n, b in bundles.items()]
    res = run_suite(cfg, d["regimes"], d["seeds"], specs)
    safe = {n: {} for n in bundles}
    rows = []
    for n in bundles:
        for (reg, sd), b in sorted(res[n].items()):
            p = safety.problems(b, b.conserved)
            safe[n] = safety.add(safe[n], p)
            rows.append({"policy": n, "regime": reg, "seed": sd, "pnl_ticks": b.pnl if b.scorable else None, "fills": b.fills,
                         "fees_ticks": b.fees, "rms_inventory": b.rms_inv, "max_inventory": b.max_abs_inv, "quoted_both_sides": b.uptime,
                         "final_inventory": b.final_inv, "unliquidated": b.unliquidated, "invariant_checks": b.invariant_checks,
                         "decisions": b.policy_stats.get("decisions"), **p})
    say(f"\n1. Alone in the market: {len(d['regimes'])} regimes ({', '.join(d['regimes'])}) x {len(d['seeds'])} debug seeds, "
        f"{cfg.sim.episode_s:.0f} s each. P&L in ticks after final liquidation.")
    table = []
    for n in bundles:
        a = aggregate(res, n)
        table.append([n, f"{a['pnl_mean']:.1f}", f"{a['fills']:.0f}", f"{a['rms_inv']:.2f}", a["max_abs_inv"], f"{a['uptime']:.2f}",
                      a["invariant_checks_total"], safety.describe(safe[n])])
    _table(say, ["policy", "mean P&L", "fills", "RMS inv", "max inv", "two-sided", "checks", "safety failures"], table)

    # ---- one recorded episode
    reg, sd = d["record"]
    rec_bot = bot(me, bundles[me], log_decisions=True)
    r = run_episode(cfg, reg, sd, [rec_bot], record_path=str(out / "events.jsonl"), keep_engines=True)
    rep = replay_log(out / "events.jsonl", cfg, r.digest, require_digest=True)
    b, ids = r.bots[0], ACTION_IDS[bundles[me].rl.kind]
    safe[me] = safety.add(safe[me], safety.problems(b, r.book_conserved))
    log = b.engine.decision_log
    with open(out / "decisions.jsonl", "w") as f:
        f.writelines(json.dumps(x, default=str) + "\n" for x in log)
    chosen = [e for e in (x.get("edges") or {} for x in log) if "id" in e]
    inferred = [e for e in chosen if e.get("scores") is not None]
    moved = [e for e in inferred if e["incumbent"] >= 0 and e["id"] != e["incumbent"]]
    say(f"\n2. Recorded episode {reg}/{sd}: {b.pnl:+.1f} ticks, {b.fills} fills, {len(chosen)} decisions, {len(inferred)} network inferences, "
        f"{len(moved)} of them changed S4's quote.\n   Replay of {rep['commands']} venue commands: {'OK' if rep['ok'] else 'FAILED ' + str(rep['errors'][:2])}, "
        f"digest {r.digest}")

    # ---- against opponents
    ms = [run_match(cfg, specs[0], o, d["match_regimes"], d["seeds"], "equal_latency")
          for o in (*(dataclasses.replace(s, name=f"opp_{s.name}") for s in specs[1:]), "tight")]
    say(f"\n3. Head to head on one book, seats swapped: {', '.join(d['match_regimes'])} x {len(d['seeds'])} seeds x 2. "
        f"Difference in ticks; too few matches to rank anything.")
    _table(say, ["opponent", "mean diff", "W/T/L", "valid", "our failures", "their failures"],
           [[m["opponent"], "n/a" if m["mean_diff"] is None else f"{m['mean_diff']:+.1f}", f"{m['win']}/{m['tie']}/{m['loss']}",
             f"{m['matches']}/{m['attempted']}", safety.describe(m["ours_safety"]), safety.describe(m["opp_safety"])] for m in ms])

    checks = {
        "bundles match their pinned hashes": True,                                           # load_bots raised otherwise
        "the agent's network made decisions": len(inferred) > 0 and min(x["decisions"] or 0 for x in rows if x["policy"] == me) > 0,
        "recorded episode replays to the same digest": rep["ok"] and rep["digest_verified"],
        "no safety failure alone in the market": not any(safety.failed(x) for x in safe.values()),
        "every match is valid": all(m["invalid"] == 0 for m in ms),
    }
    _csv(out / "episodes.csv", rows)
    _csv(out / "matches.csv", [{k: v for k, v in x.items() if k != "ours_policy_stats"} for m in ms for x in m["rows"]])
    summary = {"purpose": "functional check on debug seeds; not evidence about performance", "agent": me, "pass": all(checks.values()),
               "checks": checks, "safety_version": safety.SAFETY_VERSION, "safety": safe,
               "bundles": {n: {"policy_id": b.policy_id, "path": d["bundles"][n], "sha256": b.sha256} for n, b in bundles.items()},
               "recorded": {"regime": reg, "seed": sd, "digest": r.digest, "replay": rep, "decisions": len(chosen), "inferences": len(inferred),
                            "changed_s4_quote": len(moved), "actions": {i: sum(e["id"] == k for e in chosen) for k, i in enumerate(ids)}},
               "alone": {n: aggregate(res, n) for n in bundles}, "matches": [{k: v for k, v in m.items() if k != "rows"} for m in ms],
               "wall_s": time.perf_counter() - t0}
    (out / "summary.json").write_text(json.dumps(strict(to_jsonable(summary)), indent=2, allow_nan=False))
    say("\nChecks")
    for k, v in checks.items():
        say(f"  {'PASS' if v else 'FAIL'}  {k}")
    return summary


def strict(x):
    """JSON has no NaN: an undefined number becomes null."""
    if isinstance(x, dict):
        return {k: strict(v) for k, v in x.items()}
    if isinstance(x, list):
        return [strict(v) for v in x]
    return None if isinstance(x, float) and (x != x or x in (float("inf"), float("-inf"))) else x


def _csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def _table(say, head: list, rows: list[list]) -> None:
    w = [max(len(str(x)) for x in col) for col in zip(head, *rows)]
    for r in (head, ["-" * n for n in w], *rows):
        say("  " + "  ".join(str(x).rjust(n) for x, n in zip(r, w)))
