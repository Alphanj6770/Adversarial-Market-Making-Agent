"""Phase 2 runtime profile: S3, S3-guarded and S4 (with the frozen fill model) at 1x and 10x event load.

usage: PYTHONPATH=src uv run python scripts/bench_phase2.py <fit_dir> <out.json>
Run it on an otherwise idle machine; it is a wall-clock measurement.
"""
import json
import sys
from pathlib import Path

from aegismm.agent.fillmodel import FillModel
from aegismm.config import load_config
from aegismm.evaluation import bench

root = Path(__file__).resolve().parents[1]
cfg = load_config(root / "configs" / "research-phase2.toml")
fit_dir, out = Path(sys.argv[1]), Path(sys.argv[2])
fm = FillModel.from_json((fit_dir / "fill_model.json").read_text())
res = {}
for pol in ("s3", "s3_guarded", "s4"):
    res[pol] = bench.bench(cfg, pol, fill_model=fm if pol == "s4" else None)
out.write_text(json.dumps(res, indent=2))
for pol, r in res.items():
    for load in ("1x", "10x"):
        on = r[load]["checks_on"]
        print(f"{pol:11s} {load:>3s} {on['events_per_s']:9.0f} ev/s  decision us p50 {on['decision_us']['p50']:.1f} "
              f"p95 {on['decision_us']['p95']:.1f} p99 {on['decision_us']['p99']:.1f} max {on['decision_us']['max']:.1f}  "
              f"checks overhead {r[load]['invariant_check_overhead_pct']:+.0f}%  peak {r[load]['peak_memory_mb_one_episode']:.1f} MB")
