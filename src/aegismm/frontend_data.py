"""Frontend data contract: plain JSON files a UI can display without computing anything.

`python -m aegismm frontend-data` reads the committed Phase 2 evidence (results/phase2/) and writes, by default into
frontend/public/data/:

    index.json       schema version, provenance, list of files and episodes
    verdict.json     headline (decided here, not in the UI), primary + secondary contrasts with both intervals
    policies.json    one row per policy (P&L, risk, uptime, violations) + per-side markouts
    regimes.json     mean P&L per regime and policy, and the difference to the matched baseline
    safety.json      risk audit per policy, stress arms, totals
    h2h.json         head-to-head summary rows and every individual match
    models.json      forecast accuracy, fill-model calibration, parameters selected on validation, declared limits
    provenance.json  manifests, Phase 1 regression, performance profile
    episodes/<id>/   episode.json, series.json, fills.json, quotes.json, decisions.json (one exported episode each)

Phase 3 lives beside these files in phase3/ (frontend_phase3.py, docs/FRONTEND_DATA_PHASE3.md).

Rule: every number is copied from an evidence file or produced by the Python pipeline (including per-fill execution
edges, fee-net markouts and step-by-step quote explanations). The field reference is docs/FRONTEND_DATA.md.
"""
from __future__ import annotations

import csv
import json
import tempfile
from pathlib import Path

from .evaluation.exporter import export_episode

SCHEMA_VERSION = 1
ORDER = ["idle", "s0", "s1", "s2", "s2_fee", "s3_alpha", "s3_loss", "s3", "s3_guarded", "s4", "s4_joint"]
BASELINE = "s2_fee"
DESCRIPTIONS = {
    "idle": "Quotes nothing (control).",
    "s0": "Fixed width around the midpoint.",
    "s1": "Fixed width, shifted against inventory.",
    "s2": "Avellaneda-Stoikov: inventory-aware reservation price and half-width.",
    "s2_fee": "A-S plus maker fee and the same width rule as S3 (the matched baseline).",
    "s3_alpha": "Matched baseline plus the public price forecast.",
    "s3_loss": "Matched baseline plus the side-specific fill-conditioned loss (toxicity).",
    "s3": "Forecast plus toxicity term.",
    "s3_guarded": "S3-alpha plus inventory guard and volatility widening.",
    "s4": "Per-side candidate scorer using a calibrated fill-probability model.",
    "s4_joint": "S4 with the joint (both-sides) inventory penalty.",
}
EPISODES = (("s4_joint", "S4-joint (deployment candidate)"), ("s3_alpha", "S3-alpha (forecast only)"),
            ("s2_fee", "S2-fee (matched baseline)"))


def _read(p: Path):
    return json.loads(p.read_text())


def _csv(p: Path) -> list[dict]:
    with open(p) as f:
        return list(csv.DictReader(f))


def _num(x: str):
    if x in ("", "None"):
        return None
    if x in ("True", "False"):
        return x == "True"
    try:
        v = float(x)
        return int(v) if v.is_integer() and "." not in x and "e" not in x.lower() else v
    except ValueError:
        return x


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":"), default=str))


def headline(primary: dict) -> dict:
    """The verdict sentence is decided here, so the UI never applies its own statistical rule."""
    lo = min(primary["ci_seed_cluster"][0], primary["ci_regime_stratified"][0])
    hi = max(primary["ci_seed_cluster"][1], primary["ci_regime_stratified"][1])
    if lo <= 0 <= hi:
        return {"severity": "warn", "title": "Central hypothesis not supported",
                "text": (f"With the forecast held fixed, the side-specific fill-conditioned loss changes P&L by "
                         f"{primary['mean']:+.1f} ticks (95% interval {lo:+.1f} to {hi:+.1f}, n={primary['n']}); "
                         f"the interval includes zero.")}
    good = lo > 0
    return {"severity": "ok" if good else "bad",
            "title": "Central hypothesis supported" if good else "Toxicity term hurts",
            "text": f"{primary['a']} - {primary['b']} = {primary['mean']:+.1f} ticks (95% interval {lo:+.1f} to {hi:+.1f})."}


def _episode(tmp: Path, cfg, regime: str, seed: int, bundle: Path, ep_id: str, label: str, out: Path) -> dict:
    d = tmp / ep_id
    info = export_episode(cfg, regime, seed, None, d, bundle_path=bundle, force=True)
    if not info["replayOk"] or info["hardViolations"] or info["invariantViolations"]:
        raise RuntimeError(f"episode {ep_id} failed its checks: {info}")
    target = out / "episodes" / ep_id
    for name in ("episode", "series", "fills", "quotes"):
        _write(target / f"{name}.json", _read(d / f"{name}.json"))
    decisions = [json.loads(line) for line in (d / "decisions.jsonl").read_text().splitlines() if line.strip()]
    for rec in decisions:
        rec["t_s"] = rec["t"] / 1e6
    _write(target / "decisions.json", decisions)
    return {"id": ep_id, "label": label, "regime": regime, "seed": seed, "policy": info["policy"],
            "fills": info["fills"], "decisions": info["decisions"], "digest": info["digest"],
            "terminalPnl": _read(d / "fills.json")["liquidation"]["terminalPnl"]}


def _matches(summary: list[dict], rows: list[dict]) -> list[dict]:
    """The CSV has no bot column. It is written in summary order, one block per row; each block is checked against that
    row's opponent, scenario, mean and win / loss counts before its bot name is attached."""
    out, i = [], 0
    for s in summary:
        block = [{k: _num(v) for k, v in r.items()} for r in rows[i:i + s["matches"]]]
        i += s["matches"]
        d = [r["diff"] for r in block]
        if (len(d) != s["matches"] or any((r["opponent"], r["scenario"]) != (s["opponent"], s["scenario"]) for r in block)
                or abs(sum(d) / len(d) - s["mean_diff"]) > 1e-9
                or (sum(x > 0 for x in d), sum(x < 0 for x in d)) != (s["win"], s["loss"])):
            raise ValueError("head_to_head.csv does not line up with summary.json")
        out += [{"bot": s["bot"].replace("bundle_", ""), **r} for r in block]
    if i != len(rows):
        raise ValueError("head_to_head.csv has unassigned matches")
    return out


def build(out: Path, cfg, evidence: Path, regime: str = "trend", seed: int = 5001) -> dict:
    research, match = evidence / "run2-design-v2", evidence / "match-design-v2"
    summary, fit = _read(research / "summary.json"), _read(research / "fit.json")
    out.mkdir(parents=True, exist_ok=True)
    pols = [p for p in ORDER if p in summary["summary"]]

    primary = {**summary["primary_contrast"], "label": "s3 - s3_alpha (toxicity term, forecast held fixed)"}
    secondary = [{**c, "label": f"{c['a']} - {c['b']}"} for c in summary["secondary_contrasts"]]
    _write(out / "verdict.json", {
        "headline": headline(primary), "primary": primary, "secondary": secondary, "note": summary["contrast_note"],
        "deployment_candidate": summary["deployment_candidate"], "test_seeds": summary["test_seeds"],
        "regimes": summary["regimes"], "stress_regimes": summary["stress_regimes"],
        "units": "ticks of terminal liquidation P&L per episode (1 tick = 0.01 currency per lot)"})

    _write(out / "policies.json", {
        "baseline": BASELINE, "candidate": summary["deployment_candidate"],
        "rows": [{"name": p, "description": DESCRIPTIONS.get(p, ""), "is_candidate": p == summary["deployment_candidate"],
                  **summary["summary"][p]} for p in pols],
        "markouts": [{k: _num(v) for k, v in r.items()} for r in _csv(research / "markouts.csv")],
        "markout_horizon_s": 5})

    by = {}
    for r in _csv(research / "by_regime.csv"):
        g = by.setdefault(r["regime"], {"name": r["regime"], "stress": r["stress_family"] == "True", "values": {}})
        g["values"][r["policy"]] = float(r["pnl_mean"])
    for g in by.values():
        g["vs_baseline"] = {p: g["values"][p] - g["values"][BASELINE] for p in g["values"]}
    _write(out / "regimes.json", {"baseline": BASELINE, "policies": pols, "rows": list(by.values())})

    risk = summary["risk_audit"]
    keys = ("hard_violations", "violation_events", "integrity_incidents", "unclean_shutdowns", "unscorable")
    _write(out / "safety.json", {
        "rows": [{"name": p, **risk[p]} for p in pols],
        "totals": {k: sum(risk[p][k] for p in pols) for k in keys + ("invariant_checks_total",)},
        "all_clear": all(risk[p][k] == 0 for p in pols for k in keys),
        "arms": [{"arm": a, "policies": [{"name": n, **v} for n, v in d.items()]} for a, d in summary["arms"].items()],
        "arm_descriptions": {"fee_zero": "maker and taker fee 0", "fee_high": "maker 0.40, taker 0.80 ticks per lot",
                             "fee_rebate": "maker rebate 0.05 tick per lot", "limit_Q4": "position limit 4 lots",
                             "ops_faults": "4 s of lost private messages and 20% duplicate fills"}})

    h2h = _read(match / "summary.json")
    _write(out / "h2h.json", {"rows": [{**r, "bot": r["bot"].replace("bundle_", "")} for r in h2h],
                              "matches": _matches(h2h, _csv(match / "head_to_head.csv")),
                              "tie_rule": h2h[0]["tie_rule"] if h2h else None})

    cal = fit["calibration_val"]
    _write(out / "models.json", {
        "alpha": {"chosen": fit["alpha"]["chosen"], "coefficients": fit["alpha"]["fits"],
                  "feature_names": ["weighted mid - mid", "signed trade-flow imbalance", "order-flow imbalance"],
                  "validation": fit["alpha"]["validation"], "n_train": fit["alpha"]["n_train_policy"]},
        "calibration": cal, "fill_model": fit["fill_model"], "limits": fit["limits"],
        "selected": [{"name": n, **fit["selected"][n]} for n in ORDER if n in fit["selected"]]})

    _write(out / "provenance.json", {
        "research_manifest": _read(research / "manifest.json"), "match_manifest": _read(match / "manifest.json"),
        "phase1_regression": _read(evidence / "phase1_regression.json"), "performance": _read(evidence / "performance.json"),
        "evidence_dir": str(evidence)})

    with tempfile.TemporaryDirectory() as tmp:
        episodes = [_episode(Path(tmp), cfg, regime, seed, evidence / "bundles" / f"{ep_id}.json", ep_id, label, out)
                    for ep_id, label in EPISODES]
    files = ["verdict.json", "policies.json", "regimes.json", "safety.json", "h2h.json", "models.json", "provenance.json"]
    m = _read(research / "manifest.json")
    _write(out / "index.json", {"schema_version": SCHEMA_VERSION, "files": files, "episodes": episodes,
                                "source": {"git_sha": m.get("git_sha"), "git_dirty": m.get("git_dirty"),
                                           "code_hash": m.get("code_hash"), "config_hash": m.get("config_hash")},
                                "synthetic": True})
    return {"out": str(out), "files": len(files) + 1, "episodes": len(episodes)}
