"""Digests of reference episodes. Generated on commit 0b4094e, BEFORE the Phase 3 refactor; tests/test_rl_env.py
asserts the current code still reproduces them. Usage: PYTHONPATH=src python scripts/golden_digests.py [--write]"""
from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

from aegismm.agent.bundle import load_bundle
from aegismm.config import load_config, with_latency, with_sim
from aegismm.evaluation.runner import BotSpec, run_episode

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "data" / "golden_digests.json"


def cases():
    cfg = with_sim(load_config(ROOT / "configs" / "research-phase2.toml"), episode_s=60.0)
    faults = with_latency(cfg, drop_private_from_s=18.0, drop_private_to_s=22.0, fill_dup_prob=0.2, jitter_ms=10.0)
    specs = {}
    for n in ("s2_fee", "s3_alpha", "s4_joint"):
        b = load_bundle(ROOT / "results" / "phase2" / "bundles" / f"{n}.json")
        specs[n] = BotSpec(n, b.agent, b.fill_model)
    specs["s3_guarded"] = BotSpec("s3_guarded", dataclasses.replace(specs["s3_alpha"].cfg, policy="s3_guarded"))
    specs["probe"] = BotSpec("probe", dataclasses.replace(cfg.agent, policy="probe"))
    for n, s in specs.items():
        for reg in ("balanced", "thin", "shift"):
            yield f"{n}/{reg}/nominal", cfg, reg, [s]
        yield f"{n}/burst/faults", faults, "burst", [s]
    yield "pair/trend/nominal", cfg, "trend", [specs["s4_joint"], specs["s2_fee"]]


def compute() -> dict:
    out = {}
    for key, cfg, reg, bots in cases():
        r = run_episode(cfg, reg, 90001, bots)
        out[key] = {"digest": r.digest, "events": r.events, "pnl_sub": [b.pnl_sub for b in r.bots],
                    "fills": [b.fills for b in r.bots], "counters": [b.counters for b in r.bots]}
    return out


if __name__ == "__main__":
    d = compute()
    if "--write" in sys.argv:
        OUT.write_text(json.dumps(d, indent=1, sort_keys=True))
        print(f"wrote {len(d)} cases")
    else:
        ref = json.loads(OUT.read_text())
        bad = [k for k in ref if ref[k] != d.get(k)]
        print("identical" if not bad else f"DIFFERENT: {bad}")
        sys.exit(bool(bad))
