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


def decompose(fills: list[tuple], mid_ts: list[int], mid_val: list, sub: int, end_mid: float | None = None,
              w0_ticks: float = 0.0) -> dict:
    """Walk fills and mark changes in venue order. fills rows are the exchange fill log:
    (ts, side, price, qty, fee_sub, maker, cid, fill_id, mid_idx) where mid_idx = number of mark
    changes applied before the fill. Entries of mid_val may be None (no valid two-sided mark).

    wealth - W0 = execution - fees + revaluation + first_mark, exactly. Fills made before the first
    valid mark have no execution reference; their whole effect (net of the fee already counted in
    `fees`) is reported as `first_mark` = C + q M - W0 + fees_before_first_mark at the first mark.
    `complete` is False when inventory exists but no valid mark ever did."""
    execution = fees = reval = first_mark = premark_fees = 0.0
    q, cash_sub, idx, cur = 0, 0, 0, None
    seen_mark = False

    def advance(target: int) -> None:
        nonlocal idx, cur, reval, first_mark, seen_mark
        while idx < target:
            m = mid_val[idx]
            idx += 1
            if m is None:
                continue
            if not seen_mark:
                first_mark = cash_sub / sub + q * m - w0_ticks + premark_fees
                seen_mark = True
            else:
                reval += q * (m - cur)
            cur = m

    for ts, d, p, v, fee, _, _, _, mid_idx in fills:
        advance(mid_idx)
        if cur is not None:
            execution += d * v * (cur - p)
        else:
            premark_fees += fee / sub
        fees += fee / sub
        cash_sub += -d * v * p * sub - fee
        q += d * v
    advance(len(mid_val))
    complete = seen_mark or q == 0
    if not seen_mark and q == 0:
        first_mark = cash_sub / sub - w0_ticks + premark_fees   # flat and unmarked: cash only
    final_mid = cur if cur is not None else end_mid
    wealth = cash_sub / sub + (q * final_mid if (q and final_mid is not None) else 0.0)
    return {"execution": execution, "fees": -fees, "revaluation": reval, "first_mark": first_mark,
            "wealth": wealth, "complete": complete,
            "residual": (wealth - w0_ticks) - (execution - fees + reval + first_mark) if complete else None}


def _mark_at(mid_ts: list[int], mid_val: list, t: int):
    i = bisect_right(mid_ts, t)
    return mid_val[i - 1] if i else None


def markouts(fills: list[tuple], mid_ts: list[int], mid_val: list, h_us: int, t_end: int, sub: int = 100) -> dict:
    """Signed move A_h = d (m_{t+h} - m_{t-}) and markout M_h = d (m_{t+h} - p), per side, per fill
    and lot-weighted net of fees: sum[v d (m_h - p) - f/S] / sum v over covered fills. A fill is
    covered only if the horizon is inside the session and both marks are valid."""
    acc = {1: [0.0, 0.0, 0, 0, 0.0, 0, 0], -1: [0.0, 0.0, 0, 0, 0.0, 0, 0]}
    # sumA, sumM, covered fills, total fills, net-of-fee lot-weighted numerator, covered lots, total lots
    for ts, d, p, v, fee, _, _, _, mid_idx in fills:
        a = acc[d]
        a[3] += 1
        a[6] += v
        if ts + h_us > t_end or mid_idx == 0:
            continue
        m1 = _mark_at(mid_ts, mid_val, ts + h_us)
        m0 = mid_val[mid_idx - 1]
        if m1 is None or m0 is None:
            continue
        a[0] += d * (m1 - m0)
        a[1] += d * (m1 - p)
        a[2] += 1
        a[4] += v * d * (m1 - p) - fee / sub
        a[5] += v
    out = {}
    for d, name in ((1, "bid"), (-1, "ask")):
        s, m, n, tot, num, cl, tl = acc[d]
        out[name] = {"signed_move": s / n if n else None, "markout": m / n if n else None, "covered": n,
                     "fills": tot, "net_markout_lot_weighted": num / cl if cl else None,
                     "covered_lots": cl, "lots": tl}
    tf = acc[1][3] + acc[-1][3]
    cf = acc[1][2] + acc[-1][2]
    tl_, cl_ = acc[1][6] + acc[-1][6], acc[1][5] + acc[-1][5]
    out["coverage"] = cf / tf if tf else None
    out["lot_coverage"] = cl_ / tl_ if tl_ else None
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


def cluster_bootstrap(diffs: dict, b: int = 2000, seed: int = 11) -> tuple[float, float, float]:
    """Mean paired difference with a percentile interval from resampling whole clusters (e.g. a seed
    shared across regimes, or both seat assignments of one match). diffs: cluster -> list of diffs."""
    rng = random.Random(seed)
    keys = list(diffs)
    flat = [x for k in keys for x in diffs[k]]
    if not flat:
        return float("nan"), float("nan"), float("nan")
    mean = sum(flat) / len(flat)
    means = []
    for _ in range(b):
        tot, n = 0.0, 0
        for _ in keys:
            c = diffs[keys[rng.randrange(len(keys))]]
            tot += sum(c)
            n += len(c)
        means.append(tot / n)
    return mean, percentile(means, 0.025), percentile(means, 0.975)


def bootstrap_p(diffs: dict, b: int = 4000, seed: int = 13) -> float:
    """Two-sided bootstrap p-value for 'mean difference = 0' by cluster resampling (shifted null)."""
    rng = random.Random(seed)
    keys = list(diffs)
    flat = [x for k in keys for x in diffs[k]]
    if not flat:
        return float("nan")
    mean = sum(flat) / len(flat)
    cnt = 0
    for _ in range(b):
        tot, n = 0.0, 0
        for _ in keys:
            c = diffs[keys[rng.randrange(len(keys))]]
            tot += sum(c)
            n += len(c)
        if abs(tot / n - mean) >= abs(mean) - 1e-12:
            cnt += 1
    return (cnt + 1) / (b + 1)


def holm(pvals: dict) -> dict:
    """Holm-Bonferroni adjusted p-values (monotone step-down)."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out, running = {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def brier(pairs: list[tuple[float, int]]) -> float:
    return sum((p - y) ** 2 for p, y in pairs) / len(pairs) if pairs else float("nan")


def log_loss(pairs: list[tuple[float, int]], eps: float = 1e-6) -> float:
    if not pairs:
        return float("nan")
    tot = 0.0
    for p, y in pairs:
        p = min(1 - eps, max(eps, p))
        tot -= y * math.log(p) + (1 - y) * math.log(1 - p)
    return tot / len(pairs)


def sharpe_like(pnls: list[float]) -> float | None:
    """mean/sd of independent episode P&Ls. Not annualized; undefined below two episodes or at zero sd."""
    if len(pnls) < 2:
        return None
    m = sum(pnls) / len(pnls)
    sd = math.sqrt(sum((x - m) ** 2 for x in pnls) / (len(pnls) - 1))
    return m / sd if sd > 0 else None


def n_eff(weights: list[float]) -> float:
    s, s2 = sum(weights), sum(w * w for w in weights)
    return s * s / s2 if s2 > 0 else 0.0
