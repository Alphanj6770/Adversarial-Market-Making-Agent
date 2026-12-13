"""Read-only CHECK 4 diagnostics. Fabricated transcripts only, no market simulations or seed claims.

Run from the repository root with PYTHONPATH=src .venv/bin/python scripts/check4_probe.py
Use --archive to inspect stored CHECK 3 rows. This reports observations, not a promotion decision.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

from aegismm.agent.engine import AgentEngine
from aegismm.agent.policies import S0
from aegismm.config import AgentCfg
from aegismm.domain import BUY, SELL, CancelAck, FillReport, Instrument, OrderAck, OrderReject, Snapshot
from aegismm.evaluation import check3_rows as rows

ROOT = Path(__file__).resolve().parents[1]


def private_case(case: str, side: int) -> dict:
    engine = AgentEngine(AgentCfg(), Instrument(), S0())
    order = engine.orders.new_order(side, 100, 1, 0, 0)
    cid = order.cid
    engine.on_event(OrderAck(1, 1, cid), 1)
    if case in ("cancel_zero_then_fill", "valid_late_fill"):
        engine.orders.on_cancel_requested(order, 2)
        filled = int(case == "valid_late_fill")
        engine.on_event(CancelAck(4, 2, cid, not filled, filled), 5)
    if case == "snapshot_price":
        event = Snapshot(4, 1, 0, 0, 0, ((cid, side, 110, 1, 0, "live"),), cid, 1)
    elif case == "reject_after_ack":
        event = OrderReject(4, 2, cid, "would_cross")
    elif case == "unsolicited_cancel":
        event = CancelAck(4, 2, cid, False, 0)
    else:
        price = 100 + side if case == "worse_than_limit" else 100
        event = FillReport(3, 1, 1, cid, side, price, 1, 55 if case == "wrong_fee" else 10)
    engine.on_event(event, 7)
    if case == "valid_late_fill":
        engine.on_event(event, 8)
    return {"cash_sub": engine.ledger.cash_sub, "inventory": engine.ledger.inventory,
            "exposure": engine.orders.exposure(), "incidents": engine.incidents,
            "invariants": engine.check_invariants(), "counters": engine.counters}


def row_cases() -> dict:
    cell = rows.Cell("probe", "balanced", 1, ("focal",))
    base = dict.fromkeys(rows.NEEDED, 0)
    base.update(panel=cell.panel, regime=cell.regime, seed=cell.seed, perturb="none", seat=0, policy="focal",
                bot="focal", lineup="focal", lat="", digest="0" * 16, scorable=True, clean=True,
                conserved=True, checks=1, pnl=0.0)
    cases = {"hard": 0.9, "clean": "False", "checks": True, "lots": -12, "uptime": 1.5, "pnl": 9999}
    out = {}
    for key, value in cases.items():
        fixture = [{**base, key: value}]
        problems = rows.check_rows(fixture, [cell])
        out[key] = {"input": value, "passes_legacy_checks": not problems and not any(rows.unsafe(fixture).values())}
    return out


def require(ok: bool, what: str) -> None:
    if not ok:
        raise ValueError(what)


def archive() -> dict:
    root = ROOT / "runs/check3/v1"
    pins = json.loads((ROOT / "docs/CHECK4_DIAGNOSTICS.json").read_text())["inputs"]
    manifest = root / "MANIFEST.json"
    require(hashlib.sha256(manifest.read_bytes()).hexdigest() == pins["check3_manifest_sha256"], "manifest hash")
    files = json.loads(manifest.read_text())["files"]
    for name, expected in files.items():
        require(hashlib.sha256((root / name).read_bytes()).hexdigest() == expected, name)
    stage = root / "develop"
    inputs = json.loads((stage / "inputs.json").read_text())
    tasks = rows.cells_of(rows.unpack(stage / "tasks.json.gz"))
    require(rows.digest(inputs) == pins["stamp"] and rows.part_digest(tasks) == pins["tasks"], "stage identity")
    data = rows.read_rows(stage / "shards", pins["stamp"], tasks, inputs["chunk"])
    require(len(data) == pins["bot_rows"] and len(tasks) == pins["episodes"], "coverage")
    require(not rows.check_rows(data, tasks) and not any(rows.unsafe(data).values()), "legacy checks")
    for i, r in enumerate(data):
        label = f"row {i}"
        require(all(type(r[k]) is bool and r[k] for k in ("clean", "scorable", "conserved")), label)
        require(all(type(r[k]) is int and r[k] >= 0 for k in (*rows.COUNTERS, "checks", "lots", "fills")), label)
        require(r["checks"] > 0 and all(r[k] == 0 for k in rows.COUNTERS), label)
        require(0 <= r["uptime"] <= 1 and 0 <= r["rms"] <= 10 and r["max_q_event"] <= 10, label)
        require(r["pnl"] == r["pnl_sub"] / 100 and r["fees"] == r["lots"] / 10, label)
        require(r["taker_fills"] == 0 and r["lots"] == r["fills"], label)
        require(abs(r["pnl"] - math.fsum(r[k] for k in ("f_edge", "f_reval", "f_liq"))) <= 1e-7, label)
    report = {"manifest_files": len(files), "episodes": len(tasks), "bot_rows": len(data)}
    for name in ("s5h", "c4_quantile"):
        core = [r for r in data if r["policy"] == name and r["panel"] == "c3_core"]
        report[name] = {"core": len(core), "higher_event_peak": sum(r["max_q_event"] > r["max_q"] for r in core),
                        "mean_path_rms": mean(math.sqrt(r["int_q2"] / 150) for r in core),
                        "sampled_rms": mean(r["rms"] for r in core),
                        "orders_plus_cancels": mean(r["orders"] + r["cancels"] for r in core)}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", action="store_true", help="also verify local CHECK 3 evidence")
    args = parser.parse_args()
    cases = ("valid_late_fill", "cancel_zero_then_fill", "worse_than_limit", "wrong_fee",
             "snapshot_price", "reject_after_ack", "unsolicited_cancel")
    report = {"legacy_row_probes": row_cases(),
              "transcripts": {label: {case: private_case(case, side) for case in cases}
                              for label, side in (("buy", BUY), ("sell", SELL))}}
    if args.archive:
        report["archive"] = archive()
    print(json.dumps(report, indent=2, allow_nan=False))
