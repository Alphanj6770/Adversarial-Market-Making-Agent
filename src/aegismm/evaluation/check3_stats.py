"""CHECK 3 statistics and decision contract, from stored rows only (no simulator, no policy).

Unit: the seed. Every draw resamples whole seeds once for all policies, panels and metrics. Linear metrics are averaged inside a
seed first; expected shortfall is recomputed for each policy inside each draw, then subtracted. Points compare integer subticks.

`measure` turns complete rows into numbers, `gate` turns numbers into named clauses. A missing or non-finite number fails."""
from __future__ import annotations

import math
import random
from collections import defaultdict

from ..quant.tail import fractional_es
from .check3_rows import check_rows, episodes_of, unsafe
from .metrics import percentile, worst_tail_mean

WEAK = ("thin", "queue_pressure")
CORE_RIVALS = ("tight", "improver", "val_s1")
CORE, NOMINAL, STRESS, LATENCY, TRANSFER = "core", "nominal", "stress", "latency", "transfer"
PANELS = {CORE: "c3_core", NOMINAL: "c3_nominal", STRESS: "c3_stress", LATENCY: "c3_latency", TRANSFER: "c3_transfer"}
MAIN = (CORE, NOMINAL, STRESS)                     # panels with tail, exposure and activity clauses
ALPHA = 0.05
DRAWS = 10_000

LIMITS = {"weak_points": 0.05, "own": -2.0, "margin": -5.0, "points": -0.05, "slice_points": -0.05, "slice_own": -5.0, "es_floor": -200.0, "es": -5.0,
          "rms": 3.0, "rms_rise": 0.25, "uptime": 0.5, "lots": 0.9, "p99_us": 1000.0, "sample_s": 180.0}
GAPS = {"weak_points": 0.05, "own": 2.0, "margin": 5.0, "es": 5.0, "points": 0.05, "rms": 0.25}       # planning differences


class Incomplete(ValueError):
    """The rows cannot support a decision. Never replaced by a default value."""


def points(x: int, y: int) -> float:
    return 1.0 if x > y else 0.5 if x == y else 0.0


# ====================================================================== rows -> aligned cells
def cells(rows: list[dict], policy: str) -> dict[str, dict[int, dict[tuple, dict]]]:
    """panel -> seed -> cell -> record of `policy` in the focal role. A cell names the situation by role, never by lineup, so
    two focal policies can be compared: (regime, shock, latency of the focal role, rival, focal seat)."""
    sub = 100.0
    episodes = defaultdict(list)
    for r in rows:
        episodes[r["panel"], r["regime"], r["seed"], r["perturb"], r["lineup"], r["lat"]].append(r)
    out: dict = {k: defaultdict(dict) for k in PANELS}
    name = {v: k for k, v in PANELS.items()}
    for (panel, regime, seed, perturb, lineup, lat), rs in episodes.items():
        names = lineup.split("|")
        if policy not in names:
            continue
        if sorted((r["seat"], r["bot"]) for r in rs) != list(enumerate(names)):
            raise Incomplete(f"seats of {lineup} in {panel}/{regime}/{seed} are incomplete")
        if names.count(policy) != 1 or len(names) > 2:
            raise Incomplete(f"{lineup} has no single focal policy")
        me = next(r for r in rs if r["bot"] == policy)
        other = next((r for r in rs if r["bot"] != policy), None)
        rival = other["bot"] if other else ""
        if other is not None and panel == PANELS[CORE] and rival not in CORE_RIVALS:
            continue                                                         # here `policy` is somebody else's rival
        role = ""
        for x in filter(None, lat.split(";")):
            who, _, what = x.partition(":")
            role += f"{'focal' if who == policy else 'rival'}:{what};"
        if role.startswith("rival"):
            continue
        k = (regime, perturb, role, rival, me["seat"])
        d = out[name[panel]][seed]
        if k in d:
            raise Incomplete(f"duplicate cell {k} at seed {seed}")
        x, y = me["pnl_sub"], other["pnl_sub"] if other else None
        d[k] = {"own": x / sub, "x": x, "y": y, "rms": me["rms"], "uptime": me["uptime"], "lots": me["lots"], "fills": me["fills"],
                "margin": None if y is None else (x - y) / sub, "points": None if y is None else points(x, y), "row": me}
    return {k: dict(v) for k, v in out.items()}


def aligned(a: dict, b: dict, seeds: list[int], panel: str) -> None:
    """Both policies, every seed, the same cells. No inner join."""
    if set(a) != set(seeds) or set(b) != set(seeds):
        raise Incomplete(f"{panel}: the two policies do not cover the declared seeds")
    shape = set(a[seeds[0]])
    if not shape:
        raise Incomplete(f"{panel}: empty")
    for s in seeds:
        if set(a[s]) != shape or set(b[s]) != shape:
            raise Incomplete(f"{panel}: seed {s} has other cells")
    if panel in (CORE, LATENCY, TRANSFER):
        for k in shape:
            if (*k[:4], 1 - k[4]) not in shape:
                raise Incomplete(f"{panel}: {k} has no seat-swapped twin")


def seed_diff(a: dict, b: dict, seeds, metric: str, keep=lambda k: True) -> list[float]:
    """D_s, in seed order: the mean over the kept cells of candidate minus incumbent."""
    out = []
    for s in seeds:
        d = [a[s][k][metric] - b[s][k][metric] for k in a[s] if keep(k)]
        if not d:
            raise Incomplete("no cell in this slice")
        out.append(math.fsum(d) / len(d))
    return out


def average(a: dict, seeds, metric: str, keep=lambda k: True) -> float:
    xs = [r[metric] for s in seeds for k, r in a[s].items() if keep(k)]
    return math.fsum(xs) / len(xs)


# ====================================================================== bootstrap
class Draws:
    """Common seed draws of one stage. `seed` is the registered statistical stream."""

    def __init__(self, n: int, seed: int, draws: int = DRAWS) -> None:
        if n < 2:
            raise Incomplete("an interval needs at least two seeds")
        r = random.Random(seed)
        idx = range(n)
        self.n, self.seed, self.picks = n, seed, [r.choices(idx, k=n) for _ in range(draws)]

    def linear(self, d: list[float]) -> list[float]:
        g, n = d.__getitem__, self.n
        return [math.fsum(map(g, p)) / n for p in self.picks]

    def es(self, per_seed: list[list[float]]) -> list[float]:
        """Fractional lower ES of the pooled multiset in each draw: walk the sorted values with the seed multiplicities."""
        m = len(per_seed[0])
        order = sorted((x, i) for i, xs in enumerate(per_seed) for x in xs)
        h = ALPHA * m * self.n
        out = []
        for p in self.picks:
            w = [0] * self.n
            for i in p:
                w[i] += 1
            left, acc = h, 0.0
            for x, i in order:
                k = w[i]
                if k:
                    if k >= left:
                        acc += left * x
                        break
                    acc += k * x
                    left -= k
            out.append(acc / h if h >= 1 else _worst(order, w))
        return out


def _worst(order, w) -> float:
    return next(x for x, i in order if w[i])


def es_exact(xs: list[float]) -> float:
    """fractional_es, and the worst observation when fewer than one tail unit exists."""
    return fractional_es(xs, ALPHA) if ALPHA * len(xs) >= 1 else min(xs)


def interval(est: float, sims: list[float] | None) -> dict:
    if sims is None:
        return {"est": est, "lo": est, "hi": est, "interval": False}
    s = sorted(sims)
    return {"est": est, "lo": percentile(s, 0.025), "hi": percentile(s, 0.975), "interval": True}


# ====================================================================== all numbers of a comparison
def measure(rows: list[dict], cand: str, inc: str, seeds: list[int], draws: Draws | None, transfer: bool = False) -> dict:
    """Candidate minus incumbent on every panel. draws=None gives point values in place of both bounds (development only)."""
    A, B = cells(rows, cand), cells(rows, inc)
    lin = lambda d: interval(math.fsum(d) / len(d), draws and draws.linear(d))
    out: dict = {"candidate": cand, "incumbent": inc, "seeds": len(seeds)}
    for p in (*MAIN, LATENCY, *((TRANSFER,) if transfer else ())):
        aligned(A[p], B[p], seeds, p)
    for p in MAIN:
        a, b = A[p], B[p]
        xa, xb = ([[r["own"] for r in z[s].values()] for s in seeds] for z in (a, b))
        fa, fb = ([x for xs in z for x in xs] for z in (xa, xb))
        ea, eb = es_exact(fa), es_exact(fb)
        sims = [u - v for u, v in zip(draws.es(xa), draws.es(xb))] if draws else None
        out[p] = {"episodes": len(fa), "own": average(a, seeds, "own"), "own_inc": average(b, seeds, "own"), "d_own": lin(seed_diff(a, b, seeds, "own")),
                  "es": ea, "es_inc": eb, "d_es": interval(ea - eb, sims), "es_ceiling_count": worst_tail_mean(fa)[0], "es_ceiling_count_inc": worst_tail_mean(fb)[0],
                  "rms": average(a, seeds, "rms"), "rms_inc": average(b, seeds, "rms"), "d_rms": lin(seed_diff(a, b, seeds, "rms")),
                  "uptime": average(a, seeds, "uptime"), "uptime_inc": average(b, seeds, "uptime"), "lots": average(a, seeds, "lots"), "lots_inc": average(b, seeds, "lots")}
        out[p]["J"], out[p]["J_inc"] = _old_j(a, seeds), _old_j(b, seeds)
    a, b = A[CORE], B[CORE]
    weak = lambda k: k[0] in WEAK
    out[CORE].update(d_margin=lin(seed_diff(a, b, seeds, "margin")), d_points=lin(seed_diff(a, b, seeds, "points")), **_versus(a, b, seeds, lambda k: True))
    out["weak"] = {"d_points": lin(seed_diff(a, b, seeds, "points", weak)), "d_own": lin(seed_diff(a, b, seeds, "own", weak)), **_versus(a, b, seeds, weak)}
    part = lambda keep, x=a, y=b: {"d_points": math.fsum(seed_diff(x, y, seeds, "points", keep)) / len(seeds), "d_own": math.fsum(seed_diff(x, y, seeds, "own", keep)) / len(seeds),
                                   **_versus(x, y, seeds, keep)}
    out["rivals"] = {r: part(lambda k, r=r: k[3] == r) for r in CORE_RIVALS}
    out["regimes"] = {g: part(lambda k, g=g: k[0] == g) for g in sorted({k[0] for k in a[seeds[0]]})}
    out["cells"] = {f"{r}/{g}": part(lambda k, r=r, g=g: k[3] == r and k[0] == g) for r in CORE_RIVALS for g in out["regimes"]}
    out["without_rival"] = {r: part(lambda k, r=r: k[3] != r) for r in CORE_RIVALS}
    out["seats"] = {str(i): part(lambda k, i=i: k[4] == i) for i in (0, 1)}
    out[LATENCY] = {**part(lambda k: True, A[LATENCY], B[LATENCY]),
                    "conditions": {g: part(lambda k, g=g: k[0] == g, A[LATENCY], B[LATENCY]) for g in sorted({k[0] for k in A[LATENCY][seeds[0]]})}}
    if transfer:
        out[TRANSFER] = {**part(lambda k: True, A[TRANSFER], B[TRANSFER]), "regimes": {g: part(lambda k, g=g: k[0] == g, A[TRANSFER], B[TRANSFER]) for g in out["regimes"]}}
    return out


def _versus(a, b, seeds, keep) -> dict:
    n = lambda z, f: sum(f(r["x"], r["y"]) for s in seeds for k, r in z[s].items() if keep(k))
    return {"matches": n(a, lambda x, y: 1), **{f"{m}{t}": average(z, seeds, m, keep) for t, z in (("", a), ("_inc", b)) for m in ("own", "margin", "points")},
            **{f"{k}{t}": n(z, test) for t, z in (("", a), ("_inc", b)) for k, test in (("win", lambda x, y: x > y), ("tie", lambda x, y: x == y), ("loss", lambda x, y: x < y))}}


def _old_j(a, seeds) -> float:
    """The Phase 2 objective, reported for continuity and never optimized."""
    xs = [r["own"] for s in seeds for r in a[s].values()]
    return math.fsum(xs) / len(xs) - 0.5 * max(0.0, -worst_tail_mean(xs)[0]) - 2 * average(a, seeds, "rms") ** 2 - 0.01 * average(a, seeds, "fills")


# ====================================================================== decision
def gate(m: dict, *, problems: list[str], unsafe: dict, runtime: dict | None, transfer: bool, limits: dict = LIMITS) -> dict:
    """Named clauses; all must hold. `runtime` None leaves those clauses out (only allowed in development, see check3.py)."""
    L, cl = limits, {}

    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

    def need(name: str, value, ok, rule: str) -> None:
        good = number(value)
        cl[name] = {"value": value if good or value is None else repr(value), "rule": rule, "pass": good and bool(ok(value))}
    at_least = lambda name, value, x: need(name, value, lambda v: v >= x, f">= {x}")
    at_most = lambda name, value, x: need(name, value, lambda v: v <= x, f"<= {x}")
    above = lambda name, value, x: need(name, value, lambda v: v > x, f"> {x}")
    g = lambda *ks: _dig(m, ks)

    cl["evidence_complete"] = {"value": len(problems), "rule": "no problem", "pass": not problems, "problems": problems[:20]}
    cl["safety"] = {"value": sum(unsafe.values()) if unsafe else None, "rule": "every counter is zero", "pass": bool(unsafe) and not any(unsafe.values()), "counters": unsafe}
    at_least("primary_weak_points", g("weak", "d_points", "est"), L["weak_points"])
    above("primary_weak_points_interval", g("weak", "d_points", "lo"), 0.0)
    above("core_own_profit", g(CORE, "own"), 0.0)
    at_least("core_own_change", g(CORE, "d_own", "lo"), L["own"])
    at_least("core_margin_change", g(CORE, "d_margin", "lo"), L["margin"])
    at_least("core_points_change", g(CORE, "d_points", "lo"), L["points"])
    for kind, names in (("rivals", CORE_RIVALS), ("regimes", WEAK)):
        for n in names:
            at_least(f"{kind[:-1]}_{n}_points", g(kind, n, "d_points"), L["slice_points"])
            at_least(f"{kind[:-1]}_{n}_own", g(kind, n, "d_own"), L["slice_own"])
    for p in (NOMINAL, STRESS):
        above(f"{p}_own_profit", g(p, "own"), 0.0)
        at_least(f"{p}_own_change", g(p, "d_own", "lo"), L["own"])
    for p in MAIN:
        at_least(f"{p}_tail", g(p, "es"), L["es_floor"])
        at_least(f"{p}_tail_change", g(p, "d_es", "lo"), L["es"])
        at_most(f"{p}_rms", g(p, "rms"), L["rms"])
        at_most(f"{p}_rms_change", g(p, "d_rms", "hi"), L["rms_rise"])
        at_least(f"{p}_uptime", g(p, "uptime"), L["uptime"])
        lots, inc = g(p, "lots"), g(p, "lots_inc")
        at_least(f"{p}_activity", lots / inc if number(lots) and number(inc) and inc > 0 else None, L["lots"])
    for p in (LATENCY, *((TRANSFER,) if transfer else ())):
        at_least(f"{p}_own_change", g(p, "d_own"), L["slice_own"])
        at_least(f"{p}_points_change", g(p, "d_points"), L["slice_points"])
    if runtime is not None:
        at_most("decision_p99_us", runtime.get("p99_us"), L["p99_us"])
        need("sample_seconds", runtime.get("sample_s"), lambda v: 0 < v < L["sample_s"], f"< {L['sample_s']}")
        cl["offline_replay"] = {"value": runtime.get("replay"), "rule": "identical digest", "pass": runtime.get("replay") is True}
    failed = [k for k, v in cl.items() if not v["pass"]]
    return {"pass": not failed, "failed": failed, "clauses": cl}


def _dig(m, ks):
    for k in ks:
        if not isinstance(m, dict) or k not in m:
            return None
        m = m[k]
    return m


# ====================================================================== selection
SCALES = (("own", 2.0), ("margin", 5.0), ("points", 0.05))


def regret(scaled: dict[str, tuple]) -> dict[str, float]:
    """Worst regret over all non-negative weights that sum to one. Linear, so the maximum is at a single coordinate."""
    best = [max(z[k] for z in scaled.values()) for k in range(len(next(iter(scaled.values()))))]
    return {n: max(b - v for b, v in zip(best, z)) for n, z in scaled.items()}


def dominated(scaled: dict[str, tuple]) -> set[str]:
    return {i for i, a in scaled.items() for j, b in scaled.items() if i != j and all(y >= x for x, y in zip(a, b)) and any(y > x for x, y in zip(a, b))}


def rank(arms: dict[str, dict]) -> list[str]:
    """arms: feasible only, {name: {own, margin, points, weak_points, messages}} on the common core cells. Best first."""
    if not arms:
        return []
    z = {n: tuple(a[k] / s for k, s in SCALES) for n, a in arms.items()}
    out = dominated(z)
    r = regret({n: v for n, v in z.items() if n not in out})
    return sorted(r, key=lambda n: (r[n], -arms[n]["weak_points"], arms[n]["messages"], n))


# ====================================================================== precision
def sample_size(sd: float, gap: float) -> int:
    if not math.isfinite(sd) or sd < 0 or gap <= 0:
        raise Incomplete("the paired dispersion is undefined")
    return math.ceil(((1.96 + 0.842) * sd / gap) ** 2)


def sd(d: list[float]) -> float:
    if len(d) < 2:
        raise Incomplete("the paired dispersion needs two seeds")
    m = math.fsum(d) / len(d)
    return math.sqrt(math.fsum((x - m) ** 2 for x in d) / (len(d) - 1))


def plan_n(rows: list[dict], cand: str, inc: str, seeds: list[int], draws: Draws) -> dict:
    """Seeds per confidence requirement, one contrast at a time: no joint power is claimed."""
    A, B = cells(rows, cand), cells(rows, inc)
    weak = lambda k: k[0] in WEAK
    need = {}

    def add(name, spread, gap):
        need[name] = {"sd": spread, "gap": gap, "n": sample_size(spread, gap)}
    for p in MAIN:
        aligned(A[p], B[p], seeds, p)
    add("weak_points", sd(seed_diff(A[CORE], B[CORE], seeds, "points", weak)), GAPS["weak_points"])
    add("core_margin", sd(seed_diff(A[CORE], B[CORE], seeds, "margin")), GAPS["margin"])
    add("core_points", sd(seed_diff(A[CORE], B[CORE], seeds, "points")), GAPS["points"])
    for p in MAIN:
        add(f"{p}_own", sd(seed_diff(A[p], B[p], seeds, "own")), GAPS["own"])
        add(f"{p}_rms", sd(seed_diff(A[p], B[p], seeds, "rms")), GAPS["rms"])
        xa, xb = ([[r["own"] for r in z[p][s].values()] for s in seeds] for z in (A, B))
        add(f"{p}_es", sd([u - v for u, v in zip(draws.es(xa), draws.es(xb))]) * math.sqrt(len(seeds)), GAPS["es"])
    return {"contrasts": need, "required": max(v["n"] for v in need.values()), "driver": max(need, key=lambda k: need[k]["n"])}


# ====================================================================== decisions of the stages
ARMS = ("retain_v1", "step_v1")
PARENT, INCUMBENT = "s4_tuned", "s5h"
NEED_CHANGES, NEED_SEEDS = 100, 10
MIN_N, MAX_N = 120, 240


def pointwise(m):
    """Estimates in place of both bounds: the development screen makes no confidence claim."""
    if not isinstance(m, dict):
        return m
    if "interval" in m:
        return {**m, "lo": m["est"], "hi": m["est"], "interval": False}
    return {k: pointwise(v) for k, v in m.items()}


def coverage(rows: list[dict], arm: str) -> dict:
    """Realized changes of an arm over its complete panel."""
    rs = [r for r in rows if r["policy"] == arm]
    per = defaultdict(int)
    for r in rs:
        per[r["seed"]] += r["c3_real_buy"] + r["c3_real_sell"]
    return {"changes": sum(per.values()), "seeds": sum(v > 0 for v in per.values()), "buy": sum(r["c3_real_buy"] for r in rs), "sell": sum(r["c3_real_sell"] for r in rs),
            "denied": sum(r["c3_denied"] for r in rs), "episodes": len(rs), "episodes_changed": sum(r["c3_real_buy"] + r["c3_real_sell"] > 0 for r in rs),
            "decisions": sum(r["decisions"] for r in rs)}


def screen(rows, tasks, arm: str, seeds, draws, runtime) -> dict:
    """One arm on development: coverage, safety, the parent comparison, and the section 5 floors against S5H on point values."""
    mine = episodes_of(rows, {arm, INCUMBENT})
    problems = check_rows(rows, tasks)
    if problems:
        return {"feasible": False, "failed": ["evidence_complete"], "problems": problems[:20]}
    cov, bad = coverage(rows, arm), unsafe(episodes_of(rows, {arm}))
    up, inc = measure(rows, arm, PARENT, seeds, draws), measure(rows, arm, INCUMBENT, seeds, draws)
    g = gate(pointwise(inc), problems=[], unsafe=unsafe(mine), runtime=runtime, transfer=False)
    own = {"realized_changes": cov["changes"] >= NEED_CHANGES, "seeds_with_a_change": cov["seeds"] >= NEED_SEEDS, "both_sides": cov["buy"] >= 1 and cov["sell"] >= 1,
           "no_safety_failure": bool(bad) and not any(bad.values()), "weak_points_above_parent": up["weak"]["d_points"]["est"] > 0,
           "weak_own_not_below_parent": up["weak"]["d_own"]["est"] >= 0}
    failed = [k for k, v in own.items() if not v] + [f"floor:{k}" for k in g["failed"]]
    return {"feasible": not failed, "failed": failed, "coverage": cov, "requirements": own, "floors": g, "vs_parent": up, "vs_incumbent": inc}


def decide_develop(rows: list[dict], tasks: list, inputs: dict) -> dict:
    seeds, others = inputs["seeds"], [f for f in inputs["focals"] if f not in ARMS]
    draws = Draws(len(seeds), inputs["stat_seed"], inputs["draws"])
    arms = {a: screen(rows, tasks, a, seeds, draws, inputs["runtime"][a]) for a in ARMS}
    problems = check_rows(rows, tasks)
    base = {} if problems else {f: measure(rows, f, INCUMBENT, seeds, draws) for f in others if f not in (INCUMBENT, "improver")}
    solo = {} if problems else {f: summary(rows, f, seeds) for f in inputs["focals"]}
    good = {a: {**{k: d["vs_incumbent"][CORE][k] for k in ("own", "margin", "points")}, "weak_points": d["vs_incumbent"]["weak"]["points"],
                "messages": messages(rows, a)} for a, d in arms.items() if d["feasible"]}
    order = rank(good)
    return {"stage": "develop", "arms": arms, "baselines": base, "focals": solo, "eligible": good, "ranking": order, "selected": order[0] if order else None,
            "problems": problems[:20], "safety_all": unsafe(rows), "pass": bool(order)}


def messages(rows: list[dict], policy: str) -> float:
    xs = [r["orders"] + r["cancels"] for r in rows if r["policy"] == policy and r["panel"] == PANELS[CORE]]
    return math.fsum(xs) / len(xs)


def summary(rows: list[dict], policy: str, seeds: list[int]) -> dict:
    """Plain averages of one focal. For the improver the self-match does not exist, so its core average is over two rivals."""
    out = {}
    for p, by in cells(rows, policy).items():
        if not by or set(by) != set(seeds):
            continue
        for tag, keep in ((p, lambda k: True), *((("weak", lambda k: k[0] in WEAK),) if p == CORE else ())):
            xs = [r["own"] for s in seeds for k, r in by[s].items() if keep(k)]
            out[tag] = {"episodes": len(xs), "own": math.fsum(xs) / len(xs), "es": es_exact(xs), **{m: average(by, seeds, m, keep) for m in ("rms", "uptime", "lots", "fills")},
                        **({m: average(by, seeds, m, keep) for m in ("margin", "points")} if p not in (NOMINAL, STRESS) else {}),
                        "messages": math.fsum(r["row"]["orders"] + r["row"]["cancels"] for s in seeds for k, r in by[s].items() if keep(k)) / len(xs)}
    return out


def decide_pilot(rows: list[dict], tasks: list, inputs: dict) -> dict:
    """Dispersion and cost only. The estimated effects are deliberately absent from the output."""
    seeds, cand = inputs["seeds"], inputs["candidate"]
    out = {"stage": "pilot", "candidate": cand, "problems": check_rows(rows, tasks)[:20]}
    if out["problems"]:
        return {**out, "pass": False, "reason": "incomplete evidence"}
    bad = unsafe(rows)
    out["safety"] = bad
    if not bad or any(bad.values()):
        return {**out, "pass": False, "reason": "safety failure"}
    try:
        plan = plan_n(rows, cand, INCUMBENT, seeds, Draws(len(seeds), inputs["stat_seed"], inputs["draws"]))
    except Incomplete as e:
        return {**out, "pass": False, "reason": f"insufficient precision/budget: {e}"}
    n = max(MIN_N, plan["required"])
    need = (84 + 100) * n * inputs["seconds_per_episode"]
    out |= {"plan": plan, "n": n, "forecast_s": need, "remaining_s": inputs["remaining_s"]}
    if n > MAX_N:
        return {**out, "pass": False, "reason": f"insufficient precision/budget: {plan['driver']} needs {plan['required']} seeds, the limit is {MAX_N}"}
    if need > inputs["remaining_s"]:
        return {**out, "pass": False, "reason": f"insufficient precision/budget: {need:.0f} s needed, {inputs['remaining_s']:.0f} s left"}
    return {**out, "pass": True, "reason": ""}


def decide_judge(rows: list[dict], tasks: list, inputs: dict) -> dict:
    """Validation and final. Incomplete evidence produces a failed clause and no interval."""
    seeds, cand, transfer = inputs["seeds"], inputs["candidate"], inputs["stage"] == "final"
    problems, bad = check_rows(rows, tasks), {}
    m: dict = {}
    if not problems:
        bad = unsafe(rows)
        if any(r["pnl_sub"] is None for r in rows):
            problems = ["an episode has no score"]
    if not problems:
        try:
            m = measure(rows, cand, INCUMBENT, seeds, Draws(len(seeds), inputs["stat_seed"], inputs["draws"]), transfer)
        except Incomplete as e:
            problems = [str(e)]
    g = gate(m, problems=problems, unsafe=bad, runtime=inputs["runtime"] or {}, transfer=transfer)
    return {"stage": inputs["stage"], "candidate": cand, "incumbent": INCUMBENT, "gate": g, "measure": m, "pass": g["pass"]}


DECIDE = {"develop": decide_develop, "pilot": decide_pilot, "validate": decide_judge, "final": decide_judge}


def decide(rows: list[dict], tasks: list, inputs: dict) -> dict:
    return DECIDE[inputs["stage"]](rows, tasks, inputs)
