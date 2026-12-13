"""Statistics of Phase 4, computed from stored rows only. The independent unit is the SEED: every bootstrap draw
resamples whole seeds once and reuses them for all policies, regimes, seats and panels nested in that seed.
Fixed RNG, no engine or policy imports, so a frozen row file always reproduces the published numbers."""
from __future__ import annotations

import math
import random
from collections import defaultdict

from ..quant.tail import fractional_es
from .metrics import holm, max_drawdown, percentile, worst_tail_mean  # noqa: F401  (max_drawdown re-exported for tests)

BOOT_SEED = 495001
B_MEAN, B_TAIL = 10_000, 2_000
SAFETY = ("hard", "gate", "viol", "integrity", "halted", "nonfinite")


def select(rows: list[dict], **kw) -> list[dict]:
    return [r for r in rows if all(r[k] == v for k, v in kw.items())]


def scored(r: dict) -> bool:
    return bool(r["scorable"]) and r["pnl"] is not None and math.isfinite(r["pnl"])


def unsafe(rows: list[dict]) -> dict:
    """Counts of everything that must be zero."""
    out = {k: sum(r[k] for r in rows) for k in SAFETY}
    out.update(unscorable=sum(not scored(r) for r in rows), unclean=sum(not r["clean"] for r in rows),
               unconserved=sum(not r["conserved"] for r in rows), unchecked=sum(r["checks"] <= 0 for r in rows))
    return out


def objective(mean: float, es5: float, rms: float, fills: float) -> float:
    """J, unchanged since Phase 2."""
    return mean - 0.5 * max(0.0, -es5) - 2.0 * rms * rms - 0.01 * fills


def ratio(num: float, den: float) -> float | None:
    return num / den if den else None


def summary(rows: list[dict]) -> dict:
    """Per-policy block. Ratios are ratios of totals; an empty denominator is None, never zero. An episode that cannot be
    scored has no P&L: it is left out of the averages and counted in `unsafe`, which fails every gate."""
    bad, rows = unsafe(rows), [r for r in rows if scored(r)]
    n = len(rows)
    if not n:
        raise ValueError("no scorable rows")
    x = [r["pnl"] for r in rows]
    S = lambda k: math.fsum(r[k] for r in rows)
    m = S("pnl") / n
    sd = math.sqrt(math.fsum((v - m) ** 2 for v in x) / (n - 1)) if n > 1 else 0.0
    es, es_n = worst_tail_mean(x)
    rms, fills = S("rms") / n, S("fills") / n
    out = {"episodes": n, "seeds": len({r["seed"] for r in rows}), "mean": m, "median": percentile(x, 0.5), "sd": sd,
           "mean_over_sd": m / sd if sd > 0 else None, "es5": es, "es5_n": es_n, "es5_fractional": fractional_es(x, 0.05),
           "loss_frac": sum(v <= 0 for v in x) / n, "rms": rms, "max_q": max(r["max_q_event"] for r in rows),
           "int_q2": S("int_q2") / n, "max_dd": S("max_dd") / n, "uptime": S("uptime") / n, "one_sided": S("one_sided") / n,
           "fills": fills, "lots": S("lots") / n, "fees": S("fees") / n, "width": ratio(S("width_sum"), S("two_sided")),
           "messages": (S("orders") + S("cancels") + S("snapshots")) / n,
           "messages_per_fill": ratio(S("orders") + S("cancels") + S("snapshots"), S("fills")),
           "fill_per_order": ratio(S("fills"), S("orders")), "rejects": S("rejects") / n, "unliquidated": S("unliquidated"),
           "stress_adj": S("stress_adj") / n, "f_edge": S("f_edge") / n, "f_reval": S("f_reval") / n, "f_liq": S("f_liq") / n,
           "pub_edge_lot": ratio(S("pub_edge"), S("pub_edge_lots")), "J": objective(m, es, rms, fills), "unsafe": bad}
    for h in ("0.25", "1", "5"):
        out[f"pm{h}_lot"] = ratio(S(f"pm{h}"), S(f"pm{h}_lots"))
        out[f"pm{h}_coverage"] = ratio(S(f"pm{h}_lots"), S("lots"))
    out["by_class"] = {c: class_block(rows, c) for c in ("informed", "noise", "background", "rival")}
    return out


def class_block(rows: list[dict], c: str) -> dict:
    S = lambda k: math.fsum(r[k] for r in rows)
    n, lots = len(rows), S(f"lots_{c}")
    b = {"fills": S(f"fills_{c}") / n, "lots": lots / n, "share": ratio(lots, S("lots")), "edge": S(f"edge_{c}") / n,
         "edge_lot": ratio(S(f"edge_{c}"), lots)}
    for h in ("0.25", "1", "5"):
        b[f"m{h}_lot"], b[f"m{h}_coverage"] = ratio(S(f"m{h}_{c}"), S(f"m{h}_lots_{c}")), ratio(S(f"m{h}_lots_{c}"), lots)
    if c in ("informed", "noise") and f"att_{c}" in rows[0]:
        a, s = S(f"att_{c}"), S(f"sub_{c}")
        b.update(attempts=a / n, submitted_share=ratio(s, a), hits_per_attempt=ratio(S(f"hits_{c}"), a),
                 hits_per_submission=ratio(S(f"hits_{c}"), s), our_share_of_market=ratio(lots, S(f"market_lots_{c}")))
    return b


# ====================================================================== paired inference
def seed_means(rows: list[dict], key: str = "pnl") -> dict[int, dict[tuple, float]]:
    out: dict = defaultdict(dict)
    for r in rows:
        k = (r["panel"], r["cell"], r["lineup"] if r["panel"].startswith("match") else "", r["seat"], r["lat"])
        if k in out[r["seed"]]:
            raise ValueError("duplicate cell in a paired comparison")
        out[r["seed"]][k] = r[key]
    return out


def _paired(a: list[dict], b: list[dict], key: str = "pnl") -> tuple[dict[int, float], int]:
    """(D_s, cells without a finite difference). D_s = mean over the cells of seed s of a - b. Every cell must exist on
    both sides; a cell that one side could not score is dropped for both and counted."""
    A, B = seed_means(a, key), seed_means(b, key)
    if set(A) != set(B) or any(set(A[s]) != set(B[s]) for s in A):
        raise ValueError("the two arms do not cover the same cells")
    if len({len(v) for v in A.values()}) != 1:
        raise ValueError("seeds have different numbers of cells")
    out, lost = {}, 0
    for s in sorted(A):
        d = [v for v in (A[s][k] - B[s][k] for k in A[s]) if math.isfinite(v)]
        lost += len(A[s]) - len(d)
        if d:
            out[s] = math.fsum(d) / len(d)
    return out, lost


def paired(a: list[dict], b: list[dict], key: str = "pnl") -> dict[int, float]:
    """The seed differences of two complete arms."""
    d, lost = _paired(a, b, key)
    if lost:
        raise ValueError(f"{lost} paired cells have no finite score")
    return d


def boot_ci(d: dict | list, b: int = B_MEAN, level: float = 0.95, seed: int = BOOT_SEED) -> dict:
    """Percentile interval and centred two-sided p-value for the mean of one value per seed."""
    x = list(d.values()) if isinstance(d, dict) else list(d)
    n = len(x)
    if n < 2:
        raise ValueError("need at least two seeds")
    if not all(map(math.isfinite, x)):
        raise ValueError("a seed has no finite score")
    rng, m = random.Random(seed), math.fsum(x) / n
    sims = sorted(sum(rng.choices(x, k=n)) / n for _ in range(b))
    sd = math.sqrt(math.fsum((v - m) ** 2 for v in x) / (n - 1))
    q = (1 - level) / 2
    extreme = sum(abs(s - m) >= abs(m) - 1e-12 for s in sims)
    return {"mean": m, "lo": percentile(sims, q), "hi": percentile(sims, 1 - q), "level": level, "sd_paired": sd,
            "effect": m / sd if sd > 0 else None, "p": (1 + extreme) / (b + 1), "n_seeds": n,
            "seeds_ahead": sum(v > 0 for v in x) / n}


def contrast(rows: list[dict], a: str, b: str, level: float = 0.95) -> dict:
    """Paired difference with its interval. Episodes are not lost at random, so if any cell has no score the complete cells
    give a mean for diagnosis only: `dropped_cells` is set, and there is no interval and no p-value."""
    d, lost = _paired(select(rows, policy=a), select(rows, policy=b))
    if not lost:
        return {"a": a, "b": b, **boot_ci(d, level=level)}
    n = len(d)
    return {"a": a, "b": b, "mean": math.fsum(d.values()) / n if n else None, "lo": None, "hi": None, "level": level, "sd_paired": None,
            "effect": None, "p": None, "n_seeds": n, "seeds_ahead": None, "dropped_cells": lost}


def boot_metric_diff(a: list[dict], b: list[dict], fn, draws: int = B_TAIL, seed: int = BOOT_SEED) -> dict:
    """Interval for fn(a) - fn(b) where fn is a pooled statistic (J, ES5, a ratio): recomputed on every seed draw.
    Both arms must hold the same cells; a lost score leaves the difference undefined."""
    A, B = seed_means(a), seed_means(b)
    if set(A) != set(B) or any(set(A[s]) != set(B[s]) for s in A):
        raise ValueError("the two arms do not cover the same cells")
    if not all(scored(r) for r in (*a, *b)):
        return {"diff": None, "lo": None, "hi": None, "undefined_draws": draws}
    ga, gb = defaultdict(list), defaultdict(list)
    for r in a:
        ga[r["seed"]].append(r)
    for r in b:
        gb[r["seed"]].append(r)
    seeds, rng, sims, missing = sorted(ga), random.Random(seed), [], 0
    for _ in range(draws):
        pick = rng.choices(seeds, k=len(seeds))
        x, y = fn([r for s in pick for r in ga[s]]), fn([r for s in pick for r in gb[s]])
        if x is None or y is None:
            missing += 1
        else:
            sims.append(x - y)
    x, y = fn(a), fn(b)
    if missing or x is None or y is None:                 # any undefined resample: report availability, no interval
        return {"diff": None if x is None or y is None else x - y, "lo": None, "hi": None, "undefined_draws": missing}
    return {"diff": x - y, "lo": percentile(sims, 0.025), "hi": percentile(sims, 0.975), "undefined_draws": 0}


def j_of(rows: list[dict]) -> float:
    n, x = len(rows), [r["pnl"] for r in rows]
    return objective(sum(x) / n, worst_tail_mean(x)[0], sum(r["rms"] for r in rows) / n, sum(r["fills"] for r in rows) / n)


def es5_of(rows: list[dict]) -> float:
    return worst_tail_mean([r["pnl"] for r in rows])[0]


def with_holm(cs: list[dict]) -> list[dict]:
    """A contrast without a p-value still counts as one of the claims."""
    adj = holm({i: 1.0 if c["p"] is None else c["p"] for i, c in enumerate(cs)})
    return [{**c, "p_holm": None if c["p"] is None else adj[i]} for i, c in enumerate(cs)]


def sample_size(sd: float, effect: float = 2.0, floor: int = 100) -> int:
    """Seeds for 80 % power at two-sided 5 % against zero. Not the power of the stricter 'estimate >= 2' gate, which is
    about one half when the true effect is exactly 2."""
    if not math.isfinite(sd) or sd < 0 or effect <= 0:
        raise ValueError("need a finite non-negative SD and a positive effect")
    return max(floor, math.ceil((2.80 * sd / effect) ** 2))


# ====================================================================== matches
def match_pairs(rows: list[dict]) -> list[dict]:
    """One record per two-bot match with exact-subtick outcome. A match that cannot be scored, or in which either
    side has a safety failure, is dropped together with the same match with the seats swapped, so that seats stay balanced.
    Callers report the failures through `unsafe`."""
    g = defaultdict(list)
    for r in rows:
        g[(r["panel"], r["regime"], r["seed"], r["lineup"], r["lat"])].append(r)
    out = []
    for k, v in g.items():
        if len(v) != 2 or {r["seat"] for r in v} != {0, 1}:
            raise ValueError(f"match {k} does not have both seats")
        a, b = sorted(v, key=lambda r: r["seat"])
        out.append({"regime": a["regime"], "seed": a["seed"], "lat": a["lat"], "bots": (a["bot"], b["bot"]),
                    "policies": (a["policy"], b["policy"]), "pnl": (a["pnl"], b["pnl"]), "sub": (a["pnl_sub"], b["pnl_sub"]), "bad": any(unsafe(v).values())})
    cell = lambda m: (m["regime"], m["seed"], m["lat"], frozenset(m["bots"]))
    lost = {cell(m) for m in out if m.pop("bad")}
    return [m for m in out if cell(m) not in lost]


def match_evidence(rows: list[dict], names) -> dict:
    """Safety counters of everybody, opponents included, in the matches in which one of `names` plays."""
    key = lambda r: (r["panel"], r["regime"], r["seed"], r["lineup"], r["lat"])
    played = {key(r) for r in rows if r["policy"] in names}
    return unsafe([r for r in rows if key(r) in played])


def head_to_head(matches: list[dict], me: str, opp: str) -> dict:
    """Seat-balanced pairing of two different policies. Wins are counted per match, uncertainty per seed."""
    per, wins, ties, losses, mine, theirs, seat = defaultdict(list), 0, 0, 0, [], [], {0: [], 1: []}
    for m in matches:
        if set(m["policies"]) != {me, opp} or me == opp:
            continue
        i = m["policies"].index(me)
        d = m["sub"][i] - m["sub"][1 - i]
        wins, ties, losses = wins + (d > 0), ties + (d == 0), losses + (d < 0)
        mine.append(m["pnl"][i])
        theirs.append(m["pnl"][1 - i])
        per[m["seed"]].append(m["pnl"][i] - m["pnl"][1 - i])
        seat[i].append(m["pnl"][i] - m["pnl"][1 - i])
    n = wins + ties + losses
    if not n or len(seat[0]) != len(seat[1]):
        raise ValueError(f"{me} vs {opp}: seats are not balanced")
    es, _ = worst_tail_mean(mine)
    ci = boot_ci({s: math.fsum(v) / len(v) for s, v in sorted(per.items())}, B_TAIL)
    own = math.fsum(mine) / n
    return {"a": me, "b": opp, "matches": n, "win": wins, "tie": ties, "loss": losses, "win_frac": wins / n,
            "score": (wins + ties / 2) / n, "own": own, "theirs": math.fsum(theirs) / n, "own_es5": es, **ci,
            "seat_gap": math.fsum(seat[0]) / len(seat[0]) - math.fsum(seat[1]) / len(seat[1])}


def payoff(matches: list[dict], names: list[str]) -> dict:
    """U[i][j] = mean own P&L of i against j over both seats, including self-play."""
    acc = defaultdict(list)
    for m in matches:
        for s in (0, 1):
            acc[m["policies"][s], m["policies"][1 - s]].append(m["pnl"][s])
    return {i: {j: (math.fsum(acc[i, j]) / len(acc[i, j]) if acc[i, j] else None) for j in names} for i in names}


def ranking(h2h: dict, names: list[str], U: dict) -> list[dict]:
    """Three plausible scoring rules side by side. No composite, and no rule is claimed to be the official one."""
    rows = []
    for i in names:
        opp = [j for j in names if j != i]
        rows.append({"policy": i, "mean_wealth": sum(U[i][j] for j in opp) / len(opp),
                     "worst_rival_wealth": min(U[i][j] for j in opp),
                     "mean_margin": sum(h2h[i, j]["mean"] for j in opp) / len(opp),
                     "points": sum(h2h[i, j]["score"] for j in opp) / len(opp)})
    for k in ("mean_wealth", "mean_margin", "points"):
        for pos, r in enumerate(sorted(rows, key=lambda r: -r[k]), 1):
            r[f"rank_{k}"] = pos
    return rows


# ====================================================================== promotion gate (docs/design-history/PHASE_4_PLAN.md section 6.5)
GATES = {"min_gain": 2.0, "min_nominal": -2.0, "es5_floor": -200.0, "es5_margin": 5.0, "rms_cap": 3.0, "rms_margin": 0.25,
         "uptime_floor": 0.5, "activity": 0.9, "p99_us": 1000.0, "win_margin": 0.05}


def gate(rnd: list[dict], nom: list[dict], cand: str, inc: str, h2h: dict, p99_us: float, g: dict = GATES,
         level: float = 0.95, *, match_unsafe: dict) -> dict:
    """Every clause of the predeclared rule. h2h: {policy: {'own', 'win_frac'}} from the common matchup. match_unsafe: the
    safety counters of the matches behind h2h. A comparison is worth as much as its weaker side, so a failure of the
    incumbent or of an opponent blocks the promotion like one of the candidate; `reference_unsafe` then names the incumbent."""
    R = {n: summary(select(rnd, policy=n)) for n in (cand, inc)}
    N = {n: summary(select(nom, policy=n)) for n in (cand, inc)}
    pr, pn = contrast(rnd, cand, inc, level), contrast(nom, cand, inc)
    safe = not any(v for u in (*(P[n]["unsafe"] for P in (R, N) for n in (cand, inc)), match_unsafe) for v in u.values())
    ref = {k: P[inc]["unsafe"] for k, P in (("randomized", R), ("nominal", N))}
    ref = {"reference_unsafe": ref} if any(v for u in ref.values() for v in u.values()) else {}
    least = lambda v, m: v is not None and v >= m
    cl = {"zero_safety_failures": safe, "randomized_gain": least(pr["mean"], g["min_gain"]),
          "interval_above_zero": pr["lo"] is not None and pr["lo"] > 0,
          "nominal_not_worse": least(pn["mean"], g["min_nominal"]),
          "positive_means": R[cand]["mean"] > 0 and N[cand]["mean"] > 0}
    for tag, P in (("randomized", R), ("nominal", N)):
        c, i = P[cand], P[inc]
        cl[f"J_{tag}"] = c["J"] >= i["J"]
        cl[f"tail_{tag}"] = c["es5"] >= max(g["es5_floor"], i["es5"] - g["es5_margin"])
        cl[f"inventory_{tag}"] = c["rms"] <= min(g["rms_cap"], i["rms"] + g["rms_margin"])
        cl[f"uptime_{tag}"] = c["uptime"] >= max(g["uptime_floor"], g["activity"] * i["uptime"])
        cl[f"volume_{tag}"] = c["lots"] >= g["activity"] * i["lots"]
    cl["decision_p99"] = p99_us <= g["p99_us"]
    cl["common_rival_wealth"] = h2h[cand]["own"] > 0
    cl["common_rival_wins"] = h2h[cand]["win_frac"] >= h2h[inc]["win_frac"] - g["win_margin"]
    return {"candidate": cand, "incumbent": inc, "clauses": cl, "pass": all(cl.values()),
            "failed": [k for k, v in cl.items() if not v], "randomized": pr, "nominal": pn, "p99_us": p99_us,
            "common_rival": {n: h2h[n] for n in (cand, inc)},
            "unsafe": {"randomized": R[cand]["unsafe"], "nominal": N[cand]["unsafe"], "matches": match_unsafe}, **ref,
            "values": {"randomized": {n: _brief(R[n]) for n in R}, "nominal": {n: _brief(N[n]) for n in N}}}


def _brief(s: dict) -> dict:
    return {k: s[k] for k in ("mean", "J", "es5", "rms", "uptime", "lots")}
