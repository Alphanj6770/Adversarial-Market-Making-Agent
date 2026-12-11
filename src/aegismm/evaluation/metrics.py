"""Attribution, markouts, drawdown and paired uncertainty."""
from __future__ import annotations

import math
import random
from bisect import bisect_right
from collections import defaultdict


def fill_attribution(q_before: int, d: int, v: int, p: float, m0: float, m1: float, fee: float) -> dict:
    """Exact one-fill wealth change from pre-fill midpoint m0 to next mark m1:
    dW = d v (m0 - p) - f + (q + d v)(m1 - m0)."""
    execution = d * v * (m0 - p)
    reval = (q_before + d * v) * (m1 - m0)
    return {"execution": execution, "fee": -fee, "revaluation": reval, "dW": execution - fee + reval}


def decompose(fills: list[tuple], mid_ts: list[int], mid_val: list[float], sub: int, end_mid: float) -> dict:
    """Walk fills and midpoint changes in venue order. fills rows are the exchange fill log:
    (ts, side, price, qty, fee_sub, maker, cid, fill_id, mid_idx). Returns spread/execution edge,
    fees and inventory revaluation whose sum equals final marked wealth exactly."""
    execution = fees = reval = 0.0
    q = 0
    cash = 0.0
    idx = 0                       # number of mid changes applied
    cur_mid = None
    for ts, d, p, v, fee, _, _, _, mid_idx in fills:
        while idx < mid_idx:
            if cur_mid is not None:
                reval += q * (mid_val[idx] - cur_mid)
            cur_mid = mid_val[idx]
            idx += 1
        m0 = cur_mid if cur_mid is not None else p
        execution += d * v * (m0 - p)
        fees += fee / sub
        cash += (-d * v * p) - fee / sub
        q += d * v
    while idx < len(mid_val):
        if cur_mid is not None:
            reval += q * (mid_val[idx] - cur_mid)
        cur_mid = mid_val[idx]
        idx += 1
    final_mid = end_mid if cur_mid is None else cur_mid
    wealth = cash + q * final_mid
    return {"execution": execution, "fees": -fees, "revaluation": reval,
            "wealth": wealth, "residual": wealth - (execution - fees + reval)}


def markouts(fills: list[tuple], mid_ts: list[int], mid_val: list[float], h_us: int, t_end: int) -> dict:
    """Signed move A_h = d (m_{t+h} - m_{t-}) and markout M_h = d (m_{t+h} - p), per side."""
    acc = {1: [0.0, 0.0, 0, 0.0], -1: [0.0, 0.0, 0, 0.0]}   # sumA, sumM, n_covered, n_total_lots
    total = covered = 0
    for ts, d, p, v, fee, _, _, _, mid_idx in fills:
        total += 1
        a = acc[d]
        a[3] += 1
        if ts + h_us > t_end or mid_idx == 0:
            continue
        i = bisect_right(mid_ts, ts + h_us)
        if i == 0:
            continue
        m1, m0 = mid_val[i - 1], mid_val[mid_idx - 1]
        a[0] += d * (m1 - m0)
        a[1] += d * (m1 - p)
        a[2] += 1
        covered += 1
    out = {}
    for d, name in ((1, "bid"), (-1, "ask")):
        s, m, n, tot = acc[d]
        out[name] = {"signed_move": s / n if n else None, "markout": m / n if n else None,
                     "covered": n, "fills": int(tot)}
    out["coverage"] = covered / total if total else None
    return out


def max_drawdown(path: list[float]) -> float:
    peak, dd = -math.inf, 0.0
    for x in path:
        peak = max(peak, x)
        dd = max(dd, peak - x)
    return dd


def percentile(xs: list[float], p: float) -> float:
    s = sorted(xs)
    if not s:
        return float("nan")
    k = (len(s) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def worst_tail_mean(xs: list[float], frac: float = 0.05) -> tuple[float, int]:
    """Mean of the worst `frac` of episodes (at least one) and the number of episodes used."""
    if not xs:
        return float("nan"), 0
    n = max(1, math.ceil(len(xs) * frac))
    s = sorted(xs)[:n]
    return sum(s) / n, n


def paired_bootstrap(diffs: dict[str, list[float]], b: int = 2000, seed: int = 7) -> tuple[float, float, float]:
    """Regime-stratified bootstrap of the mean paired difference. diffs: regime -> list of
    per-episode (strategy - baseline). Returns (mean, lo95, hi95)."""
    rng = random.Random(seed)
    flat = [x for v in diffs.values() for x in v]
    if not flat:
        return float("nan"), float("nan"), float("nan")
    mean = sum(flat) / len(flat)
    means = []
    for _ in range(b):
        tot, n = 0.0, 0
        for v in diffs.values():
            if not v:
                continue
            for _ in v:
                tot += v[rng.randrange(len(v))]
            n += len(v)
        means.append(tot / n)
    return mean, percentile(means, 0.025), percentile(means, 0.975)


def summarize(xs: list[float]) -> dict:
    if not xs:
        return {"n": 0}
    n = len(xs)
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "mean": m, "sd": sd, "min": min(xs), "max": max(xs)}
