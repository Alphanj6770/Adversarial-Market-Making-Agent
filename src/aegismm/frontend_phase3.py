"""Phase 3 section of the frontend data contract, written to data/phase3/ next to the unchanged Phase 2 files.

Every number is copied from results/phase3/ or computed here (headline, promotion table, histograms, behaviour
timelines), so a UI only displays. Field reference: docs/FRONTEND_DATA_PHASE3.md.
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import re
import tempfile
from pathlib import Path

from .agent.catalog import HYBRID_IDS
from .evaluation.exporter import export_episode

SCHEMA_VERSION = 1
ORDER = ["s5h", "s6r", "s7", "s5d", "s6a", "s5m", "s4_joint", "s4_tuned", "s2_fee", "s3_alpha", "heuristic", "bandit", "random"]
ARMS = ["s5h", "s6r", "s7", "s5d", "s6a", "s5m"]
DESCRIPTIONS = {
    "s5h": "Learned switching among 12 quoting behaviours (hybrid Double DQN).",
    "s6r": "S5H trained in randomized markets.",
    "s7": "S5H trained against a pool of rival market makers.",
    "s5d": "The same learner choosing among 25 direct quote pairs.",
    "s6a": "S6R trained further against a learned adversary with a limited budget.",
    "s5m": "S5H trained without lookahead (discount 0).",
    "s4_joint": "Frozen Phase 2 candidate scorer: the incumbent.",
    "s4_tuned": "S4 re-tuned on the Phase 3 validation seeds.",
    "s2_fee": "Frozen Avellaneda-Stoikov baseline with fees.",
    "s3_alpha": "Frozen baseline plus the public price forecast.",
    "heuristic": "Switches behaviour by a tuned rule on inventory and variance.",
    "bandit": "Switches behaviour by a linear model of immediate reward.",
    "random": "Picks a legal behaviour at random (sanity floor).",
}
BEHAVIOURS = {
    "withdraw": "Quote nothing", "s2_fee": "Cautious (S2)", "s2_fee_wide": "Cautious, one tick wider",
    "s2_fee_tight": "Cautious, one tick tighter", "s3_alpha": "Forecast (S3-alpha)", "s3_full": "Forecast + toxicity (S3)",
    "s4_joint": "Aggressive (S4)", "s4_bid_only": "S4, bid only", "s4_ask_only": "S4, ask only",
    "s2_fee_bid_only": "Cautious, bid only", "s2_fee_ask_only": "Cautious, ask only", "keep": "Keep current quotes",
}
QUESTIONS = {
    ("s5h", "heuristic"): "Is learning needed to switch?", ("s5h", "s5m"): "Does lookahead matter?",
    ("s5h", "s4_tuned"): "Does it beat a re-tuned S4?", ("s5h", "s2_fee"): "Does it beat the matched baseline?",
    ("s5d", "s5h"): "Are direct quotes better than the catalogue?", ("s6r", "s5h"): "Does randomized training help?",
    ("s6a", "s6r"): "Does the adversary add to randomization?", ("s7", "s5h"): "Does training against rivals help?",
    ("s4_tuned", "s4_joint"): "Was S4 under-tuned?", ("static_best", "s4_joint"): "Is the best fixed behaviour better than S4? (it is S4)",
}
ARM_TEXT = {
    "perturbed": "Randomized market parameters, wider than in training", "adversary_neutral": "No adversary (same seeds)",
    "adversary_random": "Adversary picks changes at random", "adversary_rule": "Rule-based adversary",
    "adversary_learned": "Learned adversary", "ops_faults": "4 s of lost private messages and 20% duplicate fills",
    "fee_high": "Maker fee 0.40 and taker fee 0.80 ticks per lot",
}
SAFETY = ("hard_violations", "gate_violations", "violation_events", "integrity_incidents", "unscorable", "unclean_shutdowns",
          "halted", "nonfinite")
HIST_POLICIES = ("s5h", "s4_joint", "s4_tuned", "s6r", "s2_fee")
# Episodes are fixed by rule, not picked for their result: the first test seed, in the calmest mixed regime and in the
# one regime where the champion did worse than the incumbent on average.
EPISODE_SEED, EPISODE_REGIMES = 13001, ("balanced", "trend")


def _read(p: Path):
    return json.loads(p.read_text())


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), allow_nan=False))


def contrast(c: dict, label: str | None = None) -> dict:
    """Same keys as a Phase 2 contrast, plus `ci`: the wider interval, which is the one that governs."""
    out = {"a": c["a"], "b": c["b"], "label": label or QUESTIONS.get((c["a"], c["b"]), f"{c['a']} - {c['b']}"),
           **{k: c[k] for k in ("mean", "ci_seed_cluster", "ci_regime_stratified", "ci", "win_frac", "n", "clusters")},
           "p_seed_cluster": c["p"]}
    if "p_holm" in c:
        out["p_holm"] = c["p_holm"]
        out["survives_adjustment"] = c["p_holm"] < 0.05
    lo, hi = c["ci"]
    out["reading"] = "higher" if lo > 0 else "lower" if hi < 0 else "inconclusive"
    return out


def plot_domain(cs: list[dict]) -> list[float]:
    """A readable axis for the forest plot. The bandit is far off scale; it stays in the table and is clipped in the plot."""
    xs = [x for c in cs if "bandit" not in (c["a"], c["b"]) for ci in ("ci_seed_cluster", "ci_regime_stratified") for x in c[ci]]
    return [5.0 * math.floor(min(xs) / 5), 5.0 * math.ceil(max(xs) / 5)]


def form_label(name: str) -> str:
    """'gate-m0.15-c1.0' -> words."""
    if m := re.fullmatch(r"gate-m([\d.]+)-c([\d.]+)", name):
        return f"5 networks gated around S4 (margin {float(m[1]):g}, disagreement penalty {float(m[2]):g})"
    if m := re.fullmatch(r"ensemble@([\d.]+)", name):
        return f"Average of 5 networks ({float(m[1]):.0%} of training)"
    if m := re.fullmatch(r"single(\d+)@([\d.]+)", name):
        return f"Network {int(m[1]) + 1} alone ({float(m[2]):.0%} of training)"
    return name


def _headline(lk: dict, prim: dict, promo: dict) -> dict:
    lo, hi = prim["ci"]
    nums = f"{prim['mean']:+.1f} ticks per episode (95% interval {lo:+.1f} to {hi:+.1f}, n={prim['n']})"
    if promo["promote"]:
        return {"severity": "ok", "title": "Learned switching beats the frozen S4, modestly",
                "text": f"{prim['a']} minus {prim['b']}: {nums}. It passed all {len(promo['clauses'])} promotion clauses fixed "
                        f"before the test. The limits below matter."}
    return {"severity": "warn", "title": "Learned policy not promoted",
            "text": f"{prim['a']} minus {prim['b']}: {nums}. {lk['promotion']['baseline']} stays."}


def _limits(S: dict, E: dict, sec: dict, reps: list, champ: str, base: str, matches: list) -> list[dict]:
    p = next(c for c in E["arms"]["perturbed"]["vs_baseline"] if c["a"] == champ)
    t = sec[(champ, "s4_tuned")]
    tight = next(r for r in matches if r["bot"] == champ and r["opponent"] == "tight" and r["scenario"] == "equal_latency")
    return [
        {"title": "Not higher raw P&L than a re-tuned S4",
         "text": f"{champ} minus s4_tuned is {t['mean']:+.1f} [{t['ci'][0]:+.1f}, {t['ci'][1]:+.1f}] ticks. The re-tuned S4 holds more "
                 f"inventory (RMS {S['s4_tuned']['rms_inv']:.2f} against {S[champ]['rms_inv']:.2f} lots) and has a worse tail."},
        {"title": "No gain shown in randomized markets",
         "text": f"There the difference to {base} is {p['mean']:+.1f} [{p['ci'][0]:+.1f}, {p['ci'][1]:+.1f}] ticks: inconclusive."},
        {"title": "The gain comes from combining five networks",
         "text": f"Each network alone earned {min(reps):.1f} to {max(reps):.1f} ticks, about the same as {base} "
                 f"({S[base]['pnl_mean']:.1f})."},
        {"title": "It loses more matches than it wins against the tight quoter",
         "text": f"{tight['win']} wins and {tight['loss']} losses, although its average P&L is higher."},
    ]


def _clauses(E: dict, champ: str, base: str) -> list[dict]:
    S, ok, r = E["summary"], E["promotion"]["clauses"], E["lock"]["promotion"]
    c, b, pt = S[champ], S[base], E["arms"]["perturbed"]["summary"][champ]
    fails = sum(x[k] for x in (c, pt) for k in SAFETY)
    rows = [
        ("primary_ci_above_zero", "Lower end of the 95% interval", f"{E['primary']['ci'][0]:+.1f}", "above 0", "ticks"),
        ("J_not_below_baseline", "Risk-adjusted score J", f"{c['J']:.1f}", f"at least {b['J']:.1f}", "ticks"),
        ("es5_within_margin", "Mean of the worst 5% of episodes", f"{c['worst5_mean']:+.1f}",
         f"at least {b['worst5_mean'] - r['es5_margin']:+.1f}", "ticks"),
        ("rms_within_margin", "RMS inventory", f"{c['rms_inv']:.2f}", f"at most {b['rms_inv'] + r['rms_margin']:.2f}", "lots"),
        ("positive_nominal_and_perturbed", "Mean P&L, nominal / randomized markets", f"{c['pnl_mean']:+.1f} / {pt['pnl_mean']:+.1f}",
         "both positive", "ticks"),
        ("feasible_on_both", "Phase 2 feasibility limits", "met" if ok["feasible_on_both"] else "not met", "met on both", ""),
        ("zero_safety_failures", "Safety failures", str(fails), "0", ""),
        ("p99_within_budget", "Decision time, p99", f"{E['latency'][champ]['p99_us'] / 1000:.2f}", f"at most {r['p99_ms']:.2f}", "ms"),
    ]
    if {x[0] for x in rows} != set(ok):
        raise ValueError("promotion clauses changed; update the display table")
    return [{"id": i, "label": lab, "observed": o, "required": q, "unit": u, "pass": ok[i]} for i, lab, o, q, u in rows]


def _histogram(xs: list[float], lo: float, width: float, n: int) -> list[int]:
    out = [0] * n
    for x in xs:
        out[min(n - 1, max(0, int((x - lo) // width)))] += 1
    return out


def _quantiles(xs: list[float]) -> dict:
    s = sorted(xs)

    def q(p: float) -> float:
        i = p * (len(s) - 1)
        k = math.floor(i)
        return s[k] + (s[min(k + 1, len(s) - 1)] - s[k]) * (i - k)
    return {f"p{int(p * 100):02d}": q(p) for p in (0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99)}


def _distribution(pnl: dict, champ: str, base: str) -> dict:
    def block(series: dict, width: float) -> dict:
        allx = [x for v in series.values() for x in v]
        lo = math.floor(min(allx) / width) * width
        n = int((math.ceil(max(allx) / width) * width - lo) / width) or 1
        return {"bin_width": width, "bin_start": [lo + i * width for i in range(n)],
                "counts": {k: _histogram(v, lo, width, n) for k, v in series.items()},
                "quantiles": {k: _quantiles(v) for k, v in series.items()}}
    keys = sorted(pnl[champ])
    return {"unit": "ticks per episode", "pnl": block({p: [pnl[p][k] for k in keys] for p in HIST_POLICIES}, 25.0),
            "paired_difference": {"a": champ, "b": base, **block({"difference": [pnl[champ][k] - pnl[base][k] for k in keys]}, 10.0)}}


def _behaviour_segments(decisions: list[dict], end_s: float) -> dict:
    """Runs of the same recorded behaviour. action is null while the policy was not asked (paused, stale, final seconds).
    overridesIncumbent is true where the posted quote differs from what S4 wanted."""
    segs: list[dict] = []
    for d in decisions:
        c = d.get("rlChoice")
        a, over = (c["action"], c["overridesIncumbent"]) if c else (None, None)
        if not segs or (segs[-1]["action"], segs[-1]["overridesIncumbent"]) != (a, over):
            if segs:
                segs[-1]["t1"] = d["t_s"]
            segs.append({"t0": d["t_s"], "t1": end_s, "action": a, "overridesIncumbent": over})
    chosen = [d["rlChoice"] for d in decisions if d.get("rlChoice")]
    n = len(chosen)
    share = {a: sum(c["action"] == a for c in chosen) / n for a in HYBRID_IDS if any(c["action"] == a for c in chosen)} if n else {}
    return {"segments": segs, "share": share, "learned_decisions": n,
            "override_fraction": sum(c["overridesIncumbent"] for c in chosen) / n if n else None}


def _episode(tmp: Path, cfg, regime: str, name: str, bundle: Path, out: Path, pnl: dict) -> dict:
    ep_id = f"{regime}-{name}"
    d = tmp / ep_id
    info = export_episode(cfg, regime, EPISODE_SEED, None, d, bundle_path=bundle, force=True)
    if not info["replayOk"] or info["hardViolations"] or info["invariantViolations"]:
        raise RuntimeError(f"episode {ep_id} failed its checks: {info}")
    terminal = _read(d / "fills.json")["liquidation"]["terminalPnl"]
    if abs(terminal - pnl[name][(regime, EPISODE_SEED)]) > 1e-9:
        raise RuntimeError(f"episode {ep_id} does not reproduce the locked evaluation")
    target = out / "episodes" / ep_id
    for f in ("series", "fills", "quotes"):
        _write(target / f"{f}.json", _read(d / f"{f}.json"))
    episode = {**_read(d / "episode.json"), "policy": name}
    _write(target / "episode.json", episode)
    decisions = [json.loads(x) for x in (d / "decisions.jsonl").read_text().splitlines() if x.strip()]
    for rec in decisions:
        rec["t_s"] = rec["t"] / 1e6
        rec.setdefault("rlChoice", None)
    _write(target / "decisions.json", decisions)
    _write(target / "behaviour.json", _behaviour_segments(decisions, episode["durationSec"]))
    return {"id": ep_id, "label": f"{name} in {regime}", "regime": regime, "seed": EPISODE_SEED, "policy": name,
            "fills": info["fills"], "decisions": info["decisions"], "digest": info["digest"], "terminalPnl": terminal}


def build(out: Path, cfg, evidence: Path, phase2_bundles: Path) -> dict:
    E, sel, lk = _read(evidence / "evaluate" / "summary.json"), _read(evidence / "select.json"), _read(evidence / "lock.json")
    man, tr, pilot = _read(evidence / "manifest.json"), _read(evidence / "training.json"), _read(evidence / "pilot.json")
    controls, matches = _read(evidence / "controls.json"), _read(evidence / "match" / "summary.json")
    S, champ, base = E["summary"], lk["champion"], lk["promotion"]["baseline"]
    if set(ORDER) | {"static_best"} != {n for n in S if "#" not in n}:
        raise ValueError("the evidence holds a policy without a display entry")
    pnl: dict = {}
    with gzip.open(evidence / "evaluate" / "episodes.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            pnl.setdefault(r["policy"], {})[(r["regime"], int(r["seed"]))] = float(r["pnl"])
    reps = E["replicas"]
    stress = {r["regime"] for r in E["by_regime"] if r["stress_family"]}
    regimes = list(dict.fromkeys(r["regime"] for r in E["by_regime"]))
    lo, hi = lk["seeds"]["test"]

    sec = {(c["a"], c["b"]): c for c in E["secondary"]}
    _write(out / "verdict.json", {
        "headline": _headline(lk, E["primary"], E["promotion"]),
        "primary": contrast(E["primary"], f"{champ} - {base} (learned switching against the incumbent)"),
        "secondary": [contrast(c) for c in E["secondary"] if (c["a"], c["b"]) != (champ, base)],
        "plot_domain": plot_domain([E["primary"], *E["secondary"]]),
        "note": "The wider of the two intervals governs. Secondary p-values are Holm-adjusted over all 22 declared contrasts.",
        "deployment_candidate": E["promotion"]["deploy"], "test_seeds": list(range(lo, hi + 1)), "regimes": regimes,
        "stress_regimes": [g for g in regimes if g in stress],
        "units": "ticks of terminal liquidation P&L per episode (1 tick = 0.01 currency per lot)",
        "promotion": {"promoted": E["promotion"]["promote"], "clauses": _clauses(E, champ, base)},
        "limits": _limits(S, E, sec, reps[champ], champ, base, matches)})

    note = {"s6r": "Scored higher than the champion on the test. Not promoted: the champion was fixed on validation, where the "
                   "two were almost tied."}
    _write(out / "policies.json", {
        "baseline": base, "candidate": champ, "markout_horizon_s": 5,
        "score_formula": "J = mean P&L - 0.5 x max(0, -worst 5% mean) - 2 x RMS inventory^2 - 0.01 x fills",
        "rows": [{"name": n, "description": DESCRIPTIONS[n], "is_candidate": n == champ, "is_learned": n in ARMS,
                  "note": note.get(n), **{k: v for k, v in S[n].items() if k != "actions"}} for n in ORDER]})

    by: dict = {g: {"name": g, "stress": g in stress, "values": {}} for g in regimes}
    for r in E["by_regime"]:
        if r["policy"] in ORDER:
            by[r["regime"]]["values"][r["policy"]] = r["pnl_mean"]
    for g in by.values():
        g["vs_baseline"] = {p: x - g["values"][base] for p, x in g["values"].items()}
    _write(out / "regimes.json", {"baseline": base, "policies": ORDER, "rows": list(by.values())})

    _write(out / "distribution.json", _distribution(pnl, champ, base))

    _write(out / "robustness.json", {
        "baseline": base, "champion": champ, "stress_seeds": lk["seeds"]["stress"],
        "note": "Exploratory intervals on separate stress seeds. An interval that crosses zero is inconclusive, not equal.",
        "arms": [{"arm": a, "description": ARM_TEXT[a], "episodes": v["vs_baseline"][0]["n"],
                  "rows": [{"name": n, **{k: v["summary"][n][k] for k in ("pnl_mean", "worst5_mean", "rms_inv", "uptime", "J")}}
                           for n in ORDER if n in v["summary"]],
                  "contrasts": [contrast(c, f"{c['a']} - {c['b']}") for n in ORDER for c in v["vs_baseline"] if c["a"] == n]}
                 for a, v in E["arms"].items()]})

    _write(out / "behaviour.json", {
        "labels": BEHAVIOURS, "order": list(HYBRID_IDS), "vs_incumbent": _read(evidence / "behaviour_vs_incumbent.json"),
        "vs_incumbent_note": "How often the champion's quote differs from S4's. Descriptive, 200 episodes on debug seeds.",
        "note": "Share of eligible test decisions by recorded name. When two behaviours give the same quote, only the first name is "
                "recorded, so these shares do not show how often a policy departs from S4. s5d picks quote pairs and is absent.",
        "rows": [{"policy": n, "switch_rate": S[n]["actions"].get("switches", 0.0),
                  "share": {a: S[n]["actions"].get(f"a_{a}", 0.0) for a in HYBRID_IDS}}
                 for n in ("s5h", "s6r", "s7", "s6a", "s5m", "heuristic", "bandit", "random")]})

    def scored(r: dict) -> dict:
        return {"name": r["name"], "J": r["J"], "feasible": not r["infeasible"], "infeasible_reasons": r["infeasible"],
                **{f"{s}_{k}": r[s][k] for s in ("nominal", "perturbed") for k in ("pnl_mean", "rms_inv", "uptime", "worst5_mean")}}
    _write(out / "training.json", {
        "curve_note": "Mean P&L of the last 50 training episodes, with exploration switched on and different markets per arm. "
                      "It shows learning progress and must not be used to rank arms. s6a shows only its last 500 episodes.",
        "arms": [{"arm": a, "description": DESCRIPTIONS[a], "chosen_form": sel["arm_winners"][a],
                  "chosen_form_label": form_label(sel["arm_winners"][a]),
                  "test_combined": {"pnl_mean": S[a]["pnl_mean"], "J": S[a]["J"]},
                  "networks": [{"network": i + 1, "episodes": tr[f"{a}/{i}"]["episodes"],
                                "invalid_episodes": tr[f"{a}/{i}"]["invalid_episodes"],
                                "test_pnl_mean": reps[a][i], "test_J": S[f"{a}#{i}"]["J"],
                                "curve": [{"episode": c["episode"], "pnl_mean_50": c["pnl_mean_50"], "exploration": c["eps"]}
                                          for c in tr[f"{a}/{i}"]["curve"]]} for i in range(len(reps[a]))]} for a in ARMS]})
    _write(out / "selection.json", {
        "steps": [{"step": "Pilot", "seeds": lk["seeds"]["val_a"], "decides": "discount and inventory penalty"},
                  {"step": "Form", "seeds": lk["seeds"]["val_a"], "decides": "single network, average or gate for each arm"},
                  {"step": "Champion", "seeds": lk["seeds"]["val_b"], "decides": "one policy for the test"},
                  {"step": "Lock", "seeds": None, "decides": "nothing may change afterwards"},
                  {"step": "Test", "seeds": lk["seeds"]["test"], "decides": "promotion, evaluated once"}],
        "pilot": {"rows": pilot["table"], "chosen": pilot["chosen"], "chosen_no_lookahead": pilot["chosen_myopic"]},
        "forms": [{"arm": a, "rows": [{**scored(r), "label": form_label(r["name"]), "chosen": r["name"] == sel["arm_winners"][a]}
                                      for r in sorted(sel["val_a"][a], key=lambda r: -r["J"])]} for a in ARMS],
        "champion": {"name": champ, "rows": [{**scored(r), "chosen": r["name"] == champ}
                                             for r in sorted(sel["val_b"], key=lambda r: -r["J"]) if r["name"] != "static_best"]},
        "s4_tuning": [scored(r) for r in sorted(controls["rows"], key=lambda r: -r["J"]) if r["name"].startswith("s4_tuned:")]})

    _write(out / "safety.json", {
        "rows": [{"name": n, **{k: S[n][k] for k in (*SAFETY, "episodes", "invariant_checks_min", "invariant_checks_total",
                                                     "rms_inv", "max_abs_inv", "near_limit_frac", "uptime")},
                  "feasible": not S[n]["infeasible"], "infeasible_reasons": S[n]["infeasible"]} for n in ORDER],
        "totals": {k: sum(S[n][k] for n in ORDER) for k in (*SAFETY, "episodes", "invariant_checks_total")},
        "stress_rows": [{"arm": a, "name": n, "episodes": v["summary"][n]["episodes"], **{k: v["summary"][n][k] for k in SAFETY}}
                        for a, v in E["arms"].items() for n in ORDER if n in v["summary"]],
        "all_clear": all(S[n][k] == 0 for n in S for k in SAFETY)
        and all(x[k] == 0 for v in E["arms"].values() for x in v["summary"].values() for k in SAFETY),
        "latency": [{"name": n, **E["latency"][n]} for n in ORDER], "latency_budget_us": lk["promotion"]["p99_ms"] * 1000,
        "latency_machine": man["platform"]})

    _write(out / "h2h.json", {"tie_rule": matches[0]["tie_rule"], "bots": list(dict.fromkeys(r["bot"] for r in matches)),
                              "opponents": list(dict.fromkeys(r["opponent"] for r in matches)), "rows": matches})

    _write(out / "provenance.json", {
        "manifest": {k: v for k, v in man.items() if k != "config"}, "lock": lk,
        "notes": ["The evidence was produced from a working tree with uncommitted changes. results/phase3/locked_source.tar.gz "
                  "holds that exact source; its hash equals lock.code_hash.",
                  "manifest.code_hash differs from lock.code_hash because two files changed after `prepare` and before training.",
                  "A first controls run was discarded: its S4 grid varied a setting S4 ignores. It is kept in results/phase3/controls_v1/.",
                  "The count of invalid training episodes was not recorded for s6a."]})

    bundles = {"s5h": evidence / "selected_bundle.json", "s4_joint": phase2_bundles / "s4_joint.json"}
    with tempfile.TemporaryDirectory() as tmp:
        episodes = [_episode(Path(tmp), cfg, g, n, b, out, pnl) for g in EPISODE_REGIMES for n, b in bundles.items()]
    files = ["verdict.json", "policies.json", "regimes.json", "distribution.json", "robustness.json", "behaviour.json",
             "training.json", "selection.json", "safety.json", "h2h.json", "provenance.json"]
    _write(out / "index.json", {
        "schema_version": SCHEMA_VERSION, "phase": 3, "files": files, "episodes": episodes,
        "episode_note": f"First test seed ({EPISODE_SEED}) in two fixed regimes; not chosen for the result. Same market for both policies.",
        "source": {"git_sha": lk["git_sha"], "git_dirty": lk["git_dirty"], "code_hash": lk["code_hash"], "config_hash": lk["config_hash"]},
        "synthetic": True})
    return {"out": str(out), "files": len(files) + 1, "episodes": len(episodes)}
