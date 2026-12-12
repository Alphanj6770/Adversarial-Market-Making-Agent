"""Build the static AegisMM Inspector: index.html + app.js + style.css + data.js, openable from file:// offline.

Design rule: the page computes NO statistics. Every number it shows is copied from an evidence file written by the
Python pipeline (summary.json, fit.json, by_regime.csv, match summary, ...) or from an episode exported with
`export_episode`. One source of truth, so the page cannot drift from the report.
"""
from __future__ import annotations

import csv
import json
import shutil
import tempfile
from pathlib import Path

from .evaluation.exporter import export_episode

ASSETS = Path(__file__).parent / "site_assets"
DECISION_KEYS = ("t", "q", "mid", "bid", "ask", "alpha", "V", "desired_bid", "desired_ask", "edges", "gate", "acts",
                 "paused", "U")
EPISODES = (  # (bundle file inside the match evidence dir, label)
    ("s4_joint.json", "S4-joint (deployment candidate)"),
    ("s3_alpha.json", "S3-alpha (forecast only)"),
)


def _read_json(p: Path):
    return json.loads(p.read_text())


def _episode(tmp: Path, cfg, regime: str, seed: int, bundle: Path, label: str) -> dict:
    d = tmp / bundle.stem
    info = export_episode(cfg, regime, seed, None, d, bundle_path=bundle, force=True)
    if not info["replayOk"] or info["hardViolations"] or info["invariantViolations"]:
        raise RuntimeError(f"episode export for {bundle.name} failed its checks: {info}")
    decisions = []
    for line in (d / "decisions.jsonl").read_text().splitlines():
        rec = json.loads(line)
        decisions.append({k: rec.get(k) for k in DECISION_KEYS})
    return {"name": bundle.stem, "label": label, "regime": regime, "seed": seed,
            "episode": _read_json(d / "episode.json"), "series": _read_json(d / "series.json"),
            "fills": _read_json(d / "fills.json"), "quotes": _read_json(d / "quotes.json")["quotes"],
            "decisions": decisions, "manifest": _read_json(d / "manifest.json")}


def build_site(out: Path, cfg, research: Path, match: Path, regression: Path, performance: Path,
               regime: str = "trend", seed: int = 5001) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    summary, fit = _read_json(research / "summary.json"), _read_json(research / "fit.json")
    with open(research / "by_regime.csv") as f:
        by_regime = list(csv.DictReader(f))
    with open(research / "markouts.csv") as f:
        markouts = list(csv.DictReader(f))
    data = {
        "provenance": {"research_manifest": _read_json(research / "manifest.json"),
                       "match_manifest": _read_json(match / "manifest.json"),
                       "source_dirs": [str(research), str(match)]},
        "verdict": {"primary": summary["primary_contrast"], "secondary": summary["secondary_contrasts"],
                    "note": summary["contrast_note"], "deployment_candidate": summary["deployment_candidate"],
                    "test_seeds": summary["test_seeds"], "regimes": summary["regimes"],
                    "stress_regimes": summary["stress_regimes"]},
        "policies": summary["summary"],
        "by_regime": by_regime,
        "markouts": markouts,
        "risk": summary["risk_audit"],
        "arms": summary["arms"],
        "models": {"alpha": fit["alpha"], "calibration": fit["calibration_val"], "fill_model": fit["fill_model"],
                   "selected": fit["selected"], "limits": fit["limits"]},
        "h2h": _read_json(match / "summary.json"),
        "regression": _read_json(regression),
        "performance": _read_json(performance),
    }
    with tempfile.TemporaryDirectory() as tmp:   # raw export files are not needed by the page
        data["episodes"] = [_episode(Path(tmp), cfg, regime, seed, match / b, label) for b, label in EPISODES]
    (out / "data.js").write_text("window.AEGIS = " + json.dumps(data, separators=(",", ":"), default=str) + ";\n")
    for name in ("index.html", "app.js", "style.css"):
        shutil.copyfile(ASSETS / name, out / name)
    return {"out": str(out), "bytes": (out / "data.js").stat().st_size, "episodes": len(data["episodes"])}
