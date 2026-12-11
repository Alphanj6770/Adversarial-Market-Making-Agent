"""Research pipeline: fit on train, select on validation, report once on untouched test seeds."""
from __future__ import annotations

import csv
import dataclasses
import json
import time
from pathlib import Path

from ..agent.fillmodel import FillModel
from ..config import Config, config_hash, to_jsonable
from ..domain import US
from . import metrics
from .runner import BotSpec, aggregate, paired_report, run_episode, run_suite, single

LIMITS = {"hard_violations": 0, "min_uptime": 0.5, "max_tail_loss": -300.0}   # predeclared, recorded in manifest


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for i in range(n):
        piv = max(range(i, n), key=lambda r: abs(m[r][i]))
        m[i], m[piv] = m[piv], m[i]
        d = m[i][i] or 1e-12
        for j in range(i, n + 1):
            m[i][j] /= d
        for r in range(n):
            if r != i:
                f = m[r][i]
                for j in range(i, n + 1):
                    m[r][j] -= f * m[i][j]
    return [m[i][n] for i in range(n)]


def fit_alpha(samples: list[tuple], use: tuple = (True, False, False), ridge: float = 1e-3) -> tuple:
    """Least squares of the future midpoint change on selected features. samples: (x0, x1, x2, y)."""
    idx = [i for i, u in enumerate(use) if u]
    if not idx or len(samples) < 50:
        return (0.0, 0.0, 0.0)
    a = [[sum(s[i] * s[j] for s in samples) + (ridge * len(samples) if i == j else 0.0) for j in idx] for i in idx]
    b = [sum(s[i] * s[3] for s in samples) for i in idx]
    sol = _solve(a, b)
    out = [0.0, 0.0, 0.0]
    for k, i in enumerate(idx):
        out[i] = sol[k]
    return tuple(out)


def collect_alpha_samples(cfg: Config, regimes, seeds) -> list[tuple]:
    """Observe only (idle bot): features at decision times vs the midpoint change h later."""
    out = []
    spec = single(cfg, "obs", policy="idle", log_decisions=True)
    h = int(cfg.agent.horizon_s * US)
    for reg in regimes:
        for sd in seeds:
            r = run_episode(cfg, reg, sd, [spec], keep_engines=True)
            log = [d for d in r.bots[0].engine.decision_log if "fv" in d]
            ts = [d["t"] for d in log]
            j = 0
            for i, d in enumerate(log):
                while j < len(log) and ts[j] < d["t"] + h:
                    j += 1
                if j >= len(log):
                    break
                out.append((*d["fv"], log[j]["mid"] - d["mid"]))
    return out


def train_fill_model(cfg: Config, regimes, seeds) -> FillModel:
    m = FillModel()
    spec = single(cfg, "probe", policy="probe", Q=cfg.agent.Q)
    for reg in regimes:
        for sd in seeds:
            r = run_episode(cfg, reg, sd, [spec], keep_engines=True)
            r.bots[0].engine.fill_model(m)
    return m


def calibration(model: FillModel, cfg: Config, regimes, seeds, bins: int = 5) -> dict:
    """Predicted vs observed fill probability on held-out probe episodes (reliability table)."""
    spec = single(cfg, "probe", policy="probe")
    rows = []
    for reg in regimes:
        for sd in seeds:
            r = run_episode(cfg, reg, sd, [spec], keep_engines=True)
            for key, filled, interrupted in r.bots[0].engine.exposure_log:
                if not interrupted:
                    rows.append((model.p(key)[0], int(filled)))
    rows.sort()
    out = []
    n = len(rows)
    for b in range(bins):
        chunk = rows[b * n // bins:(b + 1) * n // bins]
        if chunk:
            out.append({"predicted": sum(x[0] for x in chunk) / len(chunk),
                        "observed": sum(x[1] for x in chunk) / len(chunk), "n": len(chunk)})
    return {"windows": n, "bins": out}


def feasible(a: dict) -> bool:
    return (a["hard_violations"] <= LIMITS["hard_violations"] and a["gate_violations"] == 0
            and a["uptime"] >= LIMITS["min_uptime"] and a["worst5_mean"] >= LIMITS["max_tail_loss"])


def select(cfg: Config, regimes, seeds, base: dict, grid: list[dict], tag: str) -> tuple[dict, list]:
    """Pick the feasible grid point with the best mean validation terminal P&L."""
    specs = [single(cfg, f"{tag}{i}", **{**base, **g}) for i, g in enumerate(grid)]
    res = run_suite(cfg, list(regimes), list(seeds), specs)
    table = []
    for i, g in enumerate(grid):
        a = aggregate(res, f"{tag}{i}")
        table.append({"params": g, "pnl_mean": a["pnl_mean"], "feasible": feasible(a), "uptime": a["uptime"],
                      "worst5": a["worst5_mean"]})
    ok = [t for t in table if t["feasible"]] or table
    best = max(ok, key=lambda t: t["pnl_mean"])
    return best["params"], table


def run_research(cfg: Config, out_dir: str | Path, quick: bool = False) -> dict:
    t0 = time.time()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    from ..sim.scenarios import SINGLE, TEST_REGIMES
    seeds = cfg.seeds
    tr, va, te = list(seeds.train), list(seeds.val), list(seeds.test)
    if quick:
        tr, va, te = tr[:3], va[:3], te[:3]
    log: dict = {"limits": LIMITS, "seeds": {"train": tr, "val": va, "test": te}, "config_hash": config_hash(cfg)}

    # ---- fit on train
    samples = collect_alpha_samples(cfg, SINGLE, tr)
    beta1 = fit_alpha(samples, (True, False, False))
    beta3 = fit_alpha(samples, (True, True, True))
    fm = train_fill_model(cfg, SINGLE, tr)
    (out / "fill_model.json").write_text(fm.to_json())
    log["alpha"] = {"n": len(samples), "beta_wmid": beta1, "beta_all": beta3}
    log["fill_model"] = {"windows": fm.total, "censored": fm.censored}
    log["calibration_val"] = calibration(fm, cfg, SINGLE, va[:max(2, len(va) // 2)])

    # ---- validation selection (baselines get the same tuning effort)
    h0, _ = select(cfg, SINGLE, va, {"policy": "s0"}, [{"h0": x} for x in (1.0, 1.5, 2.0, 3.0)], "s0_")
    s1, _ = select(cfg, SINGLE, va, {"policy": "s1", **h0}, [{"eta": x} for x in (0.2, 0.4, 0.8)], "s1_")
    s2, _ = select(cfg, SINGLE, va, {"policy": "s2"}, [{"gamma": x} for x in (0.002, 0.004, 0.008)], "s2_")
    s3_grid = [{"w": w, "beta": b} for w in (0.0, 0.5, 1.0, 2.0) for b in ((0.0, 0.0, 0.0), beta1, beta3)]
    s3, s3_table = select(cfg, SINGLE, va, {"policy": "s3", **s2}, s3_grid, "s3_")
    log["selected"] = {"s0": h0, "s1": s1, "s2": s2, "s3": s3}
    log["s3_validation_table"] = s3_table

    # ---- test (untouched seeds, held-out mixed regime)
    specs = [
        single(cfg, "idle", policy="idle"),
        single(cfg, "S0", policy="s0", **h0),
        single(cfg, "S1", policy="s1", **{**h0, **s1}),
        single(cfg, "S2", policy="s2", **s2),
        single(cfg, "S3_alpha_only", policy="s3", **{**s2, "w": 0.0, "beta": s3["beta"]}),
        single(cfg, "S3_resid_only", policy="s3", **{**s2, "w": s3["w"] or 1.0, "beta": (0.0, 0.0, 0.0)}),
        single(cfg, "S3", policy="s3", **{**s2, **s3}),
    ]
    fm_agent = dataclasses.replace(cfg.agent, **{**s2, **s3, "policy": "s4"})
    specs.append(BotSpec("S4", fm_agent, fm))
    res = run_suite(cfg, list(TEST_REGIMES), te, specs)
    summary = {name: aggregate(res, name) for name in res}
    log["test"] = summary
    log["paired_vs_S2"] = {n: paired_report(res, "S2", n) for n in res if n not in ("S2",)}
    log["paired_vs_S1"] = {n: paired_report(res, "S1", n) for n in res if n not in ("S1",)}
    log["s4"] = {"fallbacks_note": "S4 falls back to S3 where the fill model has < min_obs comparable windows"}
    log["by_regime"] = {n: {reg: sum(r.pnl for k, r in res[n].items() if k[0] == reg) /
                            max(1, sum(1 for k in res[n] if k[0] == reg)) for reg in TEST_REGIMES} for n in res}
    log["wall_s"] = time.time() - t0

    with open(out / "episodes.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["policy", "regime", "seed", "pnl", "fills", "fees", "rms_inv", "max_dd", "uptime",
                    "final_inv", "unliquidated", "hard_violations", "bid_move", "ask_move", "markout_cov"])
        for n, d in res.items():
            for (reg, sd), r in sorted(d.items()):
                w.writerow([n, reg, sd, f"{r.pnl:.3f}", r.fills, f"{r.fees:.3f}", f"{r.rms_inv:.3f}",
                            f"{r.max_dd:.3f}", f"{r.uptime:.3f}", r.final_inv, r.unliquidated, r.hard_violations,
                            r.markout["bid"]["signed_move"], r.markout["ask"]["signed_move"], r.markout["coverage"]])
    (out / "summary.json").write_text(json.dumps(to_jsonable(log), indent=2, default=str))
    return log
