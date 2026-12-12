"""How often does the promoted policy actually depart from S4_joint? Descriptive only, on debug seeds.

Behaviour names alone cannot answer this: when two behaviours give the same effective quote, the lower id is recorded, so an
"s2_fee" decision may be exactly what S4 would have quoted. Usage: PYTHONPATH=src python scripts/behaviour_vs_incumbent.py"""
from __future__ import annotations

import dataclasses
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from aegismm.agent.bundle import load_bundle
from aegismm.agent.catalog import HYBRID_IDS
from aegismm.config import load_config
from aegismm.evaluation.runner import BotSpec, run_episode

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "results" / "phase3"
SEEDS = range(90001, 90021)


def one(args) -> dict:
    regime, seed = args
    b = load_bundle(EV / "selected_bundle.json")
    spec = BotSpec("s5h", dataclasses.replace(b.agent, log_decisions=True), b.fill_model, rl=b.rl)
    log = run_episode(load_config(ROOT / "configs" / "research-phase3.toml"), regime, seed, [spec], keep_engines=True).bots[0].engine.decision_log
    d = [r["edges"] for r in log if "mask" in (r.get("edges") or {})]
    over = [e for e in d if e["id"] != e["incumbent"]]
    return {"regime": regime, "decisions": len(d), "overrides": len(over),
            "incumbent_recorded_as": [sum(e["incumbent"] == i for e in d) for i in range(len(HYBRID_IDS))],
            "override_to": [sum(e["id"] == i for e in over) for i in range(len(HYBRID_IDS))]}


def total(rows: list[dict]) -> dict:
    n, k = sum(r["decisions"] for r in rows), sum(r["overrides"] for r in rows)
    return {"decisions": n, "override_fraction": k / n,
            "override_to": {a: sum(r["override_to"][i] for r in rows) / k for i, a in enumerate(HYBRID_IDS)},
            "incumbent_recorded_as": {a: sum(r["incumbent_recorded_as"][i] for r in rows) / n for i, a in enumerate(HYBRID_IDS)}}


if __name__ == "__main__":
    regimes = json.loads((EV / "lock.json").read_text())["test_regimes"]
    with ProcessPoolExecutor(8) as ex:
        rows = list(ex.map(one, [(g, s) for g in regimes for s in SEEDS]))
    out = {"policy": "s5h", "incumbent": "s4_joint", "seeds": [SEEDS[0], SEEDS[-1]], "episodes": len(rows), **total(rows),
           "by_regime": {g: total([r for r in rows if r["regime"] == g])["override_fraction"] for g in regimes}}
    (EV / "behaviour_vs_incumbent.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
