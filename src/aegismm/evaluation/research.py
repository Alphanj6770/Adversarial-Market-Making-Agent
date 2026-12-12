"""Phase 2 research pipeline.

Two entry points with a hard wall between them:

  fit_stage       reads TRAIN and VALIDATION seeds only. Fits the forecast and fill model, selects
                  parameters by a predeclared objective under predeclared feasibility limits, and writes
                  a frozen bundle plus every candidate it tried (including the failures).
  evaluate_locked loads the frozen artifacts, verifies the test seeds were never used by the fit,
                  and evaluates the fixed candidates and controls once.

Seeds, limits, penalty coefficients and the one primary contrast are declared in the configuration
and recorded in the manifest BEFORE anything is fitted. The Phase 1 test seeds (1001-1012) were
used to select the Phase 1 strategy and are retired as `phase1_regression`; they are never reused as
a holdout. Selection that finds nothing feasible FAILS (NoFeasibleConfig); there is no silent fallback.
"""
from __future__ import annotations

import csv
import dataclasses
import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from ..agent.bundle import build_bundle, save_bundle, sha
from ..agent.fillmodel import FillModel
from ..config import Config, config_hash, to_jsonable, with_latency
from ..domain import US
from ..sim.scenarios import PHASE2_TEST, STRESS_REGIMES, TUNE_REGIMES
from . import metrics
from .runner import BotSpec, aggregate, run_episode, run_suite, single


class NoFeasibleConfig(RuntimeError):
    """No candidate satisfied the predeclared feasibility limits. Nothing is deployed."""


@dataclass(frozen=True)
class ResearchCfg:
    """Declared before fitting; recorded in the manifest. Numeric limits are proposals, not rules."""
    min_uptime: float = 0.5
    max_rms_inv: float = 3.0
    max_tail_loss: float = -200.0      # worst-5% mean episode P&L may not be below this (ticks)
    lam_es: float = 0.5                # ticks of J per tick of tail loss below zero
    lam_q: float = 2.0                 # ticks of J per lot^2 of mean RMS inventory squared
    lam_turn: float = 0.01             # ticks of J per fill
    boot: int = 2000
    workers: int = 0                   # 0 = auto

    def __post_init__(self) -> None:
        for n in ("min_uptime", "max_rms_inv", "max_tail_loss", "lam_es", "lam_q", "lam_turn"):
            v = getattr(self, n)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or (v < 0 and n != "max_tail_loss"):
                raise ValueError(f"research.{n} is out of range: {v!r}")
        if type(self.boot) is not int or self.boot < 1 or type(self.workers) is not int or self.workers < 0 or self.min_uptime > 1:
            raise ValueError("research: boot must be a positive integer, workers an integer >= 0 and min_uptime at most 1")

    @staticmethod
    def from_cfg(cfg: Config) -> "ResearchCfg":
        raw = cfg.extra.get("research", {})
        names = {f.name for f in dataclasses.fields(ResearchCfg)}
        bad = set(raw) - names
        if bad:
            raise ValueError(f"unknown research keys {sorted(bad)}")
        return ResearchCfg(**raw)


def n_workers(rc: ResearchCfg) -> int:
    return rc.workers or max(1, min(8, (os.cpu_count() or 2) - 1))


# ====================================================================== estimators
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


def fit_alpha(samples: list[tuple], use: tuple = (True, False, False), ridge: float = 1e-3, cap: float = 5.0) -> tuple:
    """Ridge on standardized features: solves (X'X + n*lam*I) b = X'y, then maps back to raw units.
    No intercept (the forecast is a *relative* move). Coefficients are capped at +-cap ticks per unit.
    samples: (x0, x1, x2, y), all finite."""
    idx = [i for i, u in enumerate(use) if u]
    rows = [s for s in samples if all(math.isfinite(v) for v in s)]
    if not idx or len(rows) < 50:
        return (0.0, 0.0, 0.0)
    n = len(rows)
    scale = {i: (math.sqrt(sum(s[i] ** 2 for s in rows) / n) or 1.0) for i in idx}
    a = [[sum((s[i] / scale[i]) * (s[j] / scale[j]) for s in rows) + (ridge * n if i == j else 0.0) for j in idx] for i in idx]
    b = [sum((s[i] / scale[i]) * s[3] for s in rows) for i in idx]
    sol = _solve(a, b)
    out = [0.0, 0.0, 0.0]
    for k, i in enumerate(idx):
        out[i] = max(-cap, min(cap, sol[k] / scale[i]))
    return tuple(out)


def forecast_metrics(samples: list[tuple], beta: tuple, alpha_max: float) -> dict:
    """Holdout forecast quality against the zero forecast. Overlapping labels are not independent,
    so these describe accuracy, they are not significance tests."""
    xs = []
    for s in samples:
        pred = max(-alpha_max, min(alpha_max, beta[0] * s[0] + beta[1] * s[1] + beta[2] * s[2]))
        xs.append((pred, s[3]))
    n = len(xs)
    if n < 2:
        return {"n": n}
    mae0 = sum(abs(y) for _, y in xs) / n
    rmse0 = math.sqrt(sum(y * y for _, y in xs) / n)
    mae = sum(abs(y - p) for p, y in xs) / n
    rmse = math.sqrt(sum((y - p) ** 2 for p, y in xs) / n)
    mp, my = sum(p for p, _ in xs) / n, sum(y for _, y in xs) / n
    cov = sum((p - mp) * (y - my) for p, y in xs)
    vp, vy = sum((p - mp) ** 2 for p, _ in xs), sum((y - my) ** 2 for _, y in xs)
    nz = [(p, y) for p, y in xs if abs(p) > 1e-9 and abs(y) > 1e-9]
    return {"n": n, "mae": mae, "mae_zero": mae0, "rmse": rmse, "rmse_zero": rmse0,
            "rmse_gain_pct": 100 * (1 - rmse / rmse0) if rmse0 > 0 else None,
            "corr": cov / math.sqrt(vp * vy) if vp > 0 and vy > 0 else None,
            "directional_accuracy": sum(1 for p, y in nz if p * y > 0) / len(nz) if nz else None}


# ====================================================================== parallel helpers
def _label_task(args):
    cfg, regime, seed, spec = args
    r = run_episode(cfg, regime, seed, [spec], keep_engines=True)
    return r.bots[0].engine.feat.labels, r.bots[0].engine.exposure_log


def _pmap(fn, tasks: list, workers: int) -> list:
    if workers > 1 and len(tasks) > 4:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(fn, tasks, chunksize=max(1, len(tasks) // (workers * 8))))
    return [fn(t) for t in tasks]


def collect_alpha_samples(cfg: Config, regimes, seeds, policy: str, workers: int = 1) -> list[tuple]:
    """Decision-level labels (x0, y = m_H - m0) under the SAME clock and finalization rule the online
    estimator uses, from an observer ('idle') or an on-policy quoting bot."""
    spec = single(cfg, "obs", policy=policy, log_labels=True, beta=(0.0, 0.0, 0.0))
    tasks = [(cfg, r, s, spec) for r in regimes for s in seeds]
    out = []
    for labels, _ in _pmap(_label_task, tasks, workers):
        out += [(*x0, y) for x0, m0, a0, y in labels]
    return out


def train_fill_model(cfg: Config, regimes, seeds, workers: int = 1) -> FillModel:
    spec = single(cfg, "probe", policy="probe")
    m = FillModel()
    m.meta = {"window_ms": cfg.agent.decision_ms, "target": "P(fill within window | action sent at window start)"}
    for _, expo in _pmap(_label_task, [(cfg, r, s, spec) for r in regimes for s in seeds], workers):
        for key, outcome in expo:
            if outcome == "censored":
                m.add(key, False, True)
            else:
                m.add(key, outcome == "filled", False, outcome)
    return m


def calibration(model: FillModel, cfg: Config, regimes, seeds, workers: int = 1, bins: int = 5) -> dict:
    """Predicted vs observed fill probability on held-out probe windows, with Brier / log loss against
    a pooled-probability baseline and per side/distance reliability counts."""
    spec = single(cfg, "probe", policy="probe")
    pairs, cells = [], {}
    for _, expo in _pmap(_label_task, [(cfg, r, s, spec) for r in regimes for s in seeds], workers):
        for key, outcome in expo:
            if outcome == "censored":
                continue
            y = int(outcome == "filled")
            p = model.p(key)[0]
            pairs.append((p, y))
            c = cells.setdefault((key[0], key[1]), [0, 0, 0.0])
            c[0] += 1
            c[1] += y
            c[2] += p
    pairs.sort()
    n = len(pairs)
    rel = []
    for b in range(bins):
        ch = pairs[b * n // bins:(b + 1) * n // bins]
        if ch:
            rel.append({"predicted": sum(x[0] for x in ch) / len(ch), "observed": sum(x[1] for x in ch) / len(ch), "n": len(ch)})
    base = sum(y for _, y in pairs) / n if n else 0.0
    return {"windows": n, "bins": rel, "brier": metrics.brier(pairs), "log_loss": metrics.log_loss(pairs),
            "brier_pooled_baseline": metrics.brier([(base, y) for _, y in pairs]),
            "log_loss_pooled_baseline": metrics.log_loss([(base, y) for _, y in pairs]),
            "by_side_distance": [{"side": k[0], "dist": k[1], "n": v[0], "observed": v[1] / v[0], "predicted": v[2] / v[0]}
                                 for k, v in sorted(cells.items())]}


# ====================================================================== feasibility and objective
def objective(a: dict, rc: ResearchCfg) -> float:
    """J = mean(P) - lam_es max(0, -ES5) - lam_q RMS^2 - lam_turn fills   (all in ticks)."""
    return (a["pnl_mean"] - rc.lam_es * max(0.0, -a["worst5_mean"]) - rc.lam_q * a["rms_inv"] ** 2
            - rc.lam_turn * a["fills"])


def feasibility(a: dict, rc: ResearchCfg) -> list[str]:
    """Reasons a candidate is infeasible (empty = feasible). Hard safety first."""
    why = []
    if a["hard_violations"] > 0:
        why.append("hard_violations")
    if a["gate_violations"] > 0 or a["violation_events"] > 0:
        why.append("invariant_violations")
    if a["invariant_checks_min"] <= 0:
        why.append("invariant_checks_not_run")
    if a["integrity_incidents"] > 0:
        why.append("integrity_incidents")
    if a["unscorable"] > 0:
        why.append("unscorable_episodes")
    if a["unclean_shutdowns"] > 0:
        why.append("unclean_shutdown")
    if a["uptime"] < rc.min_uptime:
        why.append("uptime")
    if a["rms_inv"] > rc.max_rms_inv:
        why.append("rms_inventory")
    if a["worst5_mean"] < rc.max_tail_loss:
        why.append("tail_loss")
    return why


def grid_eval(cfg: Config, rc: ResearchCfg, regimes, seeds, base: dict, grid: list[dict], tag: str,
              fm: FillModel | None = None) -> list[dict]:
    specs = []
    for i, g in enumerate(grid):
        over = {**base, **g}
        a = dataclasses.replace(cfg.agent, **over)
        specs.append(BotSpec(f"{tag}#{i}", a, fm))
    res = run_suite(cfg, list(regimes), list(seeds), specs, workers=n_workers(rc))
    rows = []
    for i, g in enumerate(grid):
        agg = aggregate(res, f"{tag}#{i}")
        why = feasibility(agg, rc)
        rows.append({"tag": tag, "params": {**base, **g}, "grid": g, "J": objective(agg, rc), "feasible": not why,
                     "infeasible_reasons": why, **{k: agg[k] for k in
                     ("pnl_mean", "worst5_mean", "rms_inv", "uptime", "fills", "hard_violations", "gate_violations")}})
    return rows


def pick(rows: list[dict], name: str, required: bool = True) -> dict:
    """Best feasible row by J. required=True (a deployment candidate) raises when none is feasible;
    required=False (a baseline) falls back to the best-J row but flags it non-qualifying."""
    ok = [r for r in rows if r["feasible"]]
    if ok:
        best = max(ok, key=lambda r: r["J"])
        return {**best, "status": "FEASIBLE"}
    if required:
        raise NoFeasibleConfig(f"{name}: none of {len(rows)} candidates satisfied the predeclared limits "
                               f"({sorted({w for r in rows for w in r['infeasible_reasons']})})")
    best = max(rows, key=lambda r: r["J"])
    return {**best, "status": "INFEASIBLE_BASELINE_NONQUALIFYING"}


# ====================================================================== fit stage
def _write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("")
        return
    keys = list(rows[0])
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (json.dumps(v) if isinstance(v, (dict, list, tuple)) else v) for k, v in r.items()})


DEPLOYABLE = ("s3_guarded", "s3_alpha", "s3", "s4_joint", "s4")   # simplest first: breaks ties


def fit_stage(cfg: Config, rc: ResearchCfg, out: Path, quick: bool = False, code_hash: str = "") -> dict:
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    W = n_workers(rc)
    tr, va = list(cfg.seeds.train), list(cfg.seeds.val)
    if quick:
        tr, va = tr[:3], va[:3]
    split = {"train": tr, "val": va, "regimes": list(TUNE_REGIMES), "episode_s": cfg.sim.episode_s}
    ev: dict = {"stage": "fit", "limits": to_jsonable(rc), "split": split, "config_hash": config_hash(cfg),
                "test_seeds_touched": [], "quick": quick}

    # ---- 1. forecast: fit on train, compare idle-observer vs on-policy samples, score on validation
    s_idle = collect_alpha_samples(cfg, TUNE_REGIMES, tr, "idle", W)
    s_pol = collect_alpha_samples(cfg, TUNE_REGIMES, tr, "s2_fee", W)
    v_pol = collect_alpha_samples(cfg, TUNE_REGIMES, va, "s2_fee", W)
    fits = {"idle_wmid": fit_alpha(s_idle, (True, False, False)), "idle_all": fit_alpha(s_idle, (True, True, True)),
            "policy_wmid": fit_alpha(s_pol, (True, False, False)), "policy_all": fit_alpha(s_pol, (True, True, True))}
    am = cfg.agent.alpha_max
    ev["alpha"] = {"n_train_idle": len(s_idle), "n_train_policy": len(s_pol), "n_val_policy": len(v_pol),
                   "fits": {k: list(v) for k, v in fits.items()},
                   "validation": {k: forecast_metrics(v_pol, v, am) for k, v in fits.items()}}
    best_fit = min(("policy_all", "policy_wmid"), key=lambda k: ev["alpha"]["validation"][k].get("rmse", 1e9))
    beta = fits[best_fit]
    ev["alpha"]["chosen"] = best_fit

    # ---- 2. fill model on train probes; calibration on validation probes
    fm = train_fill_model(cfg, TUNE_REGIMES, tr, W)
    fm_va = calibration(fm, cfg, TUNE_REGIMES, va, W)
    ev["fill_model"] = {"windows": fm.total, "censored": fm.censored, "outcomes": dict(fm.outcomes)}
    ev["calibration_val"] = fm_va

    # ---- 3. selection on validation (every baseline gets the same tuning effort)
    all_rows: list[dict] = []
    sel: dict[str, dict] = {}

    def run(tag, base, grid, req=False, model=None):
        # no single policy is required to be feasible; the pipeline fails only if NO deployable policy is
        rows = grid_eval(cfg, rc, TUNE_REGIMES, va, base, grid, tag, model)
        all_rows.extend(rows)
        sel[tag] = pick(rows, tag, required=req)
        return sel[tag]["params"]

    s0 = run("s0", {"policy": "s0"}, [{"h0": x} for x in (1.5, 2.0, 3.0)])
    run("s1", {"policy": "s1", "h0": s0["h0"]}, [{"eta": x} for x in (0.3, 0.6, 1.0)])
    # width is the dominant P&L driver (A-S half-width ~ 1/k), so k is a tuned scenario parameter, not a constant
    ak_grid = [{"gamma": g, "k": k} for g in (0.002, 0.008) for k in (0.5, 0.7, 1.0, 1.4)]
    s2 = run("s2", {"policy": "s2"}, ak_grid)
    # matched baseline: A-S + fee + the same width rule and legalization as S3, tuned with the same
    # budget as S2. The ablation family (s3_alpha, s3_loss, s3, guarded, s4*) inherits ITS gamma, so
    # the only differences inside the family are the explicitly ablated terms.
    s2f = run("s2_fee", {"policy": "s2_fee", "beta": (0.0, 0.0, 0.0), "w": 0.0}, ak_grid)
    common = {"gamma": s2f["gamma"], "k": s2f["k"]}
    alpha_base = {"policy": "s3_alpha", **common, "w": 0.0}
    a_params = run("s3_alpha", alpha_base, [{"beta": tuple(fits["policy_wmid"])}, {"beta": tuple(fits["policy_all"])}], req=False)
    loss_p = run("s3_loss", {"policy": "s3_loss", **common, "beta": (0.0, 0.0, 0.0)}, [{"w": x} for x in (0.5, 1.0, 2.0)])
    beta_frozen = tuple(a_params["beta"])
    s3_p = run("s3", {"policy": "s3", **common, "beta": beta_frozen}, [{"w": x} for x in (0.5, 1.0, 2.0)], req=False)
    g_grid = [{"c_vol": c, "z0": z, "k_soft": k, "w": w} for c in (0.0, 0.5, 1.0) for z in (0.3, 0.5)
              for k in (1.0, 3.0) for w in (0.0, 1.0)]
    g_p = run("s3_guarded", {"policy": "s3_guarded", **common, "beta": beta_frozen}, g_grid, req=False)
    s4_base = {**{k: v for k, v in s3_p.items() if k != "policy"}}
    # S4 gets its own risk-aversion axis: with the family gamma its inventory penalty can be too small to bind
    s4_grid = [{"min_gain": m, "gamma": g} for m in (0.02, 0.1) for g in (common["gamma"], 0.008, 0.02)]
    s4_p = run("s4", {**s4_base, "policy": "s4"}, s4_grid, req=False, model=fm)
    s4j_p = run("s4_joint", {**s4_base, "policy": "s4_joint"}, s4_grid, req=False, model=fm)

    # ---- 4. deployment candidate: best validation J among feasible deployable policies
    feas = [(n, sel[n]) for n in DEPLOYABLE if sel[n]["status"] == "FEASIBLE"]
    if not feas:
        raise NoFeasibleConfig("no deployable policy satisfied the predeclared limits on validation")
    cand_name = max(feas, key=lambda kv: (kv[1]["J"], -DEPLOYABLE.index(kv[0])))[0]
    ev["selected"] = {n: {"params": to_jsonable(r["params"]), "J": r["J"], "status": r["status"],
                          "pnl_mean": r["pnl_mean"], "rms_inv": r["rms_inv"], "uptime": r["uptime"],
                          "worst5_mean": r["worst5_mean"]} for n, r in sel.items()}
    ev["deployment_candidate"] = cand_name
    ev["wall_s"] = time.time() - t0

    _write_csv(out / "validation_grid.csv", [{"tag": r["tag"], "params": r["params"], "J": r["J"],
                                              "feasible": r["feasible"], "reasons": r["infeasible_reasons"],
                                              "pnl_mean": r["pnl_mean"], "worst5_mean": r["worst5_mean"],
                                              "rms_inv": r["rms_inv"], "uptime": r["uptime"], "fills": r["fills"]}
                                             for r in all_rows])
    (out / "fill_model.json").write_text(fm.to_json())
    cand = sel[cand_name]
    agent_cfg = dataclasses.replace(cfg.agent, **{k: v for k, v in cand["params"].items() if k != "policy"}, policy=cand_name)
    bundle = build_bundle(cand_name, agent_cfg, cfg.instrument, fm if cand_name.startswith("s4") else None,
                          {"beta": list(beta_frozen), "chosen_fit": best_fit, "n_samples": len(s_pol)},
                          split, {"limits": to_jsonable(rc), "objective": "J = mean - lam_es*tail - lam_q*rms^2 - lam_turn*fills",
                                  "selected_J": cand["J"], "feasible_candidates": [n for n, _ in feas]},
                          {"config": config_hash(cfg), "code": code_hash})
    save_bundle(bundle, out / "model_manifest.json")
    (out / "fit.json").write_text(json.dumps(to_jsonable(ev), indent=2, default=str))
    return ev


# ====================================================================== locked evaluation
CONTROLS = ("idle", "s0", "s1", "s2", "s2_fee", "s3_alpha", "s3_loss", "s3", "s3_guarded", "s4", "s4_joint")
PRIMARY = ("s3", "s3_alpha")          # incremental toxicity effect with the forecast frozen
SECONDARY = (("s3_alpha", "s2_fee"), ("s3_loss", "s2_fee"), ("s3_guarded", "s2_fee"), ("s2_fee", "s2"),
             ("s3_alpha", "s2"), ("s3_guarded", "s2"), ("s4_joint", "s2"),
             ("s3_guarded", "s3_alpha"), ("s4", "s3_guarded"), ("s4_joint", "s4"))


def build_specs(fit: dict, fm: FillModel) -> list[BotSpec]:
    """Specs for every control, from the frozen validation selections."""
    cfg_agent = fit["_agent_default"]
    specs = []
    for n in CONTROLS:
        if n == "idle":
            specs.append(BotSpec("idle", dataclasses.replace(cfg_agent, policy="idle")))
            continue
        params = {k: (tuple(v) if k == "beta" else v) for k, v in fit["selected"][n]["params"].items()}
        a = dataclasses.replace(cfg_agent, **params)
        specs.append(BotSpec(n, a, fm if n.startswith("s4") else None))
    return specs


def evaluate_locked(cfg: Config, rc: ResearchCfg, fit_dir: Path, out: Path, quick: bool = False,
                    code_hash: str = "") -> dict:
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    fit = json.loads((fit_dir / "fit.json").read_text())
    used = set(fit["split"]["train"]) | set(fit["split"]["val"])
    te = list(cfg.seeds.test)[:3] if quick else list(cfg.seeds.test)
    if used & set(te):
        raise RuntimeError(f"locked evaluation refused: seeds {sorted(used & set(te))} were used by the fit")
    fm = FillModel.from_json((fit_dir / "fill_model.json").read_text())
    fit["_agent_default"] = cfg.agent
    specs = build_specs(fit, fm)
    W = n_workers(rc)
    res = run_suite(cfg, list(PHASE2_TEST), te, specs, workers=W)
    summary = {n: aggregate(res, n) for n in res}

    # ---- contrasts. Primary: one predeclared contrast; the rest are secondary with Holm adjustment.
    def diffs(a, b, cluster="seed"):
        d: dict = {}
        for key, br in res[a].items():
            d.setdefault(key[1] if cluster == "seed" else key[0], []).append(br.pnl - res[b][key].pnl)
        return d

    def contrast(a, b):
        ds, dr = diffs(a, b, "seed"), diffs(a, b, "regime")
        m, lo, hi = metrics.cluster_bootstrap(ds, rc.boot)
        m2, lo2, hi2 = metrics.paired_bootstrap(dr, rc.boot)
        wins = sum(1 for v in ds.values() for x in v if x > 0)
        tot = sum(len(v) for v in ds.values())
        return {"a": a, "b": b, "mean": m, "ci_seed_cluster": [lo, hi], "ci_regime_stratified": [lo2, hi2],
                "p_seed_cluster": metrics.bootstrap_p(ds), "win_frac": wins / tot, "n": tot, "clusters": len(ds)}

    primary = contrast(*PRIMARY)
    secondary = [contrast(a, b) for a, b in SECONDARY]
    adj = metrics.holm({f"{c['a']}-{c['b']}": c["p_seed_cluster"] for c in secondary})
    for c in secondary:
        c["p_holm"] = adj[f"{c['a']}-{c['b']}"]
    risk = {}
    for n in summary:
        risk[n] = {k: summary[n][k] for k in ("hard_violations", "gate_violations", "violation_events",
                                              "invariant_checks_total", "invariant_checks_min", "integrity_incidents",
                                              "unclean_shutdowns", "unscorable", "unliquidated", "rms_inv",
                                              "max_abs_inv", "near_limit_frac", "uptime", "one_sided_frac")}
        risk[n]["feasible_on_test_diagnostic"] = not feasibility(summary[n], rc)
        risk[n]["infeasible_reasons"] = feasibility(summary[n], rc)

    # ---- arms: fee stress and operational faults (same frozen specs)
    arms = {}
    arm_specs = [s for s in specs if s.name in ("s2_fee", "s3_alpha", "s3_guarded", fit["deployment_candidate"])]
    seen = set()
    arm_specs = [s for s in arm_specs if not (s.name in seen or seen.add(s.name))]
    fee_cfgs = {"fee_zero": dict(maker_fee_sub=0, taker_fee_sub=0), "fee_high": dict(maker_fee_sub=40, taker_fee_sub=80),
                "fee_rebate": dict(maker_fee_sub=-5, taker_fee_sub=20)}
    for label, over in fee_cfgs.items():
        c = dataclasses.replace(cfg, instrument=dataclasses.replace(cfg.instrument, **over))
        r = run_suite(c, ["balanced", "trend"], te[:max(3, len(te) // 3)], arm_specs, workers=W)
        arms[label] = {n: aggregate(r, n) for n in r}
    q4 = [BotSpec(sp.name, dataclasses.replace(sp.cfg, Q=4), sp.fill_model) for sp in arm_specs]   # the limit binds
    r = run_suite(cfg, ["balanced", "trend", "burst"], te[:max(3, len(te) // 3)], q4, workers=W)
    arms["limit_Q4"] = {n: aggregate(r, n) for n in r}
    c = with_latency(cfg, drop_private_from_s=cfg.sim.episode_s * 0.3, drop_private_to_s=cfg.sim.episode_s * 0.3 + 4.0,
                     fill_dup_prob=0.2)
    r = run_suite(c, ["balanced", "burst"], te[:max(3, len(te) // 3)], arm_specs, workers=W)
    arms["ops_faults"] = {n: aggregate(r, n) for n in r}

    markouts = []
    for n in res:
        for side in ("bid", "ask"):
            vals = [br.markout[side] for br in res[n].values()]
            def avg(k):
                xs = [v[k] for v in vals if v[k] is not None]
                return sum(xs) / len(xs) if xs else None
            markouts.append({"policy": n, "side": side, "signed_move": avg("signed_move"), "markout": avg("markout"),
                             "net_markout_lot_weighted": avg("net_markout_lot_weighted"),
                             "covered_lots": sum(v["covered_lots"] for v in vals), "lots": sum(v["lots"] for v in vals)})
    by_regime = [{"policy": n, "regime": reg, "pnl_mean": sum(br.pnl for k, br in res[n].items() if k[0] == reg) /
                  max(1, sum(1 for k in res[n] if k[0] == reg)),
                  "stress_family": reg in STRESS_REGIMES} for n in res for reg in PHASE2_TEST]
    perf = {"wall_s": time.time() - t0, "episodes": sum(len(v) for v in res.values()),
            "decision_p50_us": {n: sum(br.decision_p50_us for br in res[n].values()) / max(1, len(res[n])) for n in res},
            "decision_p99_us_max": {n: max((br.decision_p99_us for br in res[n].values()), default=0) for n in res},
            "workers": W}
    result = {"stage": "evaluate", "quick": quick, "test_seeds": te, "regimes": list(PHASE2_TEST),
              "stress_regimes": list(STRESS_REGIMES), "primary_contrast": primary, "secondary_contrasts": secondary,
              "summary": summary, "risk_audit": risk, "arms": arms, "deployment_candidate": fit["deployment_candidate"],
              "fit_config_hash": fit["config_hash"], "fit_split": fit["split"],
              "contrast_note": "seed-cluster bootstrap resamples whole seeds (a seed is shared across regimes); "
                               "regime-stratified resamples episodes within regime. The wider interval governs."}
    _write_csv(out / "episodes.csv", [{"policy": n, "regime": k[0], "seed": k[1], "pnl": br.pnl, "fills": br.fills,
                                       "fees": br.fees, "rms_inv": br.rms_inv, "max_abs_inv": br.max_abs_inv,
                                       "max_dd": br.max_dd, "uptime": br.uptime, "final_inv": br.final_inv,
                                       "unliquidated": br.unliquidated, "hard_violations": br.hard_violations,
                                       "invariant_checks": br.invariant_checks, "orders": br.orders_sent,
                                       "cancels": br.cancels_sent, "rejects": br.rejects}
                                      for n, d in res.items() for k, br in sorted(d.items())])
    _write_csv(out / "by_regime.csv", by_regime)
    _write_csv(out / "markouts.csv", markouts)
    _write_csv(out / "calibration.csv", [{"predicted": b["predicted"], "observed": b["observed"], "n": b["n"]}
                                         for b in fit["calibration_val"]["bins"]])
    (out / "summary.json").write_text(json.dumps(to_jsonable(result), indent=2, default=str))
    (out / "risk_audit.json").write_text(json.dumps(to_jsonable({"risk": risk, "arms_ops_faults": arms["ops_faults"]}), indent=2, default=str))
    (out / "performance.json").write_text(json.dumps(perf, indent=2))
    return result


# ====================================================================== Phase 1 regression
PHASE1_SELECTED = {   # frozen from runs/research-1840501d/summary.json (Phase 1, reviewed commit e37447c)
    "S0": dict(policy="s0", h0=3.0), "S1": dict(policy="s1", h0=3.0, eta=0.8),
    "S2": dict(policy="s2", gamma=0.002),
    "S3": dict(policy="s3", gamma=0.002, w=0.5, beta=(0.4576877733733118, 0.5510926240600349, 0.6342199367589688)),
}
PHASE1_REPORTED = {"S0": -10.8, "S1": 13.8, "S2": 133.4, "S3": 238.6}     # README, 60 episodes
PHASE1_SEEDS = tuple(range(1001, 1013))                                     # retired as a holdout: regression only
PHASE1_REGIMES = ("balanced", "trend", "burst", "thin", "mixed")


def phase1_regression(cfg: Config, workers: int = 1) -> dict:
    """Run the Phase 1 selected parameters on the retired Phase 1 test seeds with the Phase 2 code.
    Differences from the reported numbers are expected (fees now reserved, forecast clipped and flow
    shrunk, scoring convention local_v2) and are reported, not hidden. NOT a holdout."""
    cfg = dataclasses.replace(cfg, sim=dataclasses.replace(cfg.sim, episode_s=300.0))
    specs = [single(cfg, n, **p) for n, p in PHASE1_SELECTED.items()]
    res = run_suite(cfg, list(PHASE1_REGIMES), list(PHASE1_SEEDS), specs, workers=workers)
    out = {}
    for n in res:
        a = aggregate(res, n)
        out[n] = {"pnl_mean_phase2_code": a["pnl_mean"], "pnl_mean_phase1_reported": PHASE1_REPORTED[n],
                  "delta": a["pnl_mean"] - PHASE1_REPORTED[n], "hard_violations": a["hard_violations"],
                  "violation_events": a["violation_events"], "invariant_checks_min": a["invariant_checks_min"]}
    return {"label": "phase1_regression (seeds already seen; not a holdout)", "seeds": list(PHASE1_SEEDS), "results": out}
