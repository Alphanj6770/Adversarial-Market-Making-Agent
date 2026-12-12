"""Write validated StrategyBundles for several selected policies from a finished fit.

usage: PYTHONPATH=src uv run python scripts/make_bundles.py <fit_dir> <out_dir> [policy ...]
Uses only the frozen validation selections in <fit_dir>/fit.json and the fitted fill model; nothing is re-tuned.
"""
import dataclasses
import json
import sys
from pathlib import Path

from aegismm.agent.bundle import build_bundle, load_bundle, save_bundle
from aegismm.agent.fillmodel import FillModel
from aegismm.config import config_hash, load_config

root = Path(__file__).resolve().parents[1]
cfg = load_config(root / "configs" / "research-phase2.toml")
fit_dir, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
want = sys.argv[3:] or ["s3_guarded", "s3_alpha", "s4_joint"]
out_dir.mkdir(parents=True, exist_ok=True)
fit = json.loads((fit_dir / "fit.json").read_text())
fm = FillModel.from_json((fit_dir / "fill_model.json").read_text())
for name in want:
    sel = fit["selected"][name]
    params = {k: (tuple(v) if k == "beta" else v) for k, v in sel["params"].items() if k != "policy"}
    agent = dataclasses.replace(cfg.agent, **params, policy=name)
    raw = build_bundle(name, agent, cfg.instrument, fm if name.startswith("s4") else None,
                       {"beta": list(params.get("beta", (0, 0, 0)))}, fit["split"],
                       {"limits": fit["limits"], "selected_J": sel["J"], "status": sel["status"]},
                       {"config": config_hash(cfg)})
    path = out_dir / f"{name}.json"
    save_bundle(raw, path)
    load_bundle(path, cfg.instrument)               # round-trip validation
    print(name, raw["bundle_sha256"][:16], path)
