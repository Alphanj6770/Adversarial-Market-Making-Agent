"""CHECK 4 decision rules (docs/CHECK4_PROTOCOL.md section 3), from stored rows only: no simulator, no policy.

Own terminal profit X and rival profit Y are integer subticks; D = X - Y; W = 1, 1/2 or 0 by the sign of D. Every delta is the challenger
minus H over the same cells, each with its own matches. Seeds are the clusters: a draw takes whole seeds, once for all panels, policies and
metrics. ES5 is the mean of the worst ceil(5 %) episodes, the convention of the Phase 4 gate, recomputed in every draw for each policy before
subtracting. The fractional version is reported next to it and decides nothing."""
from __future__ import annotations

import hashlib
import math
import random
from collections import defaultdict

from ..quant.tail import fractional_es
from .check3_stats import Incomplete, dominated, points
from .check4_rows import COPY, check_rows, safety_counts
from .metrics import percentile

INCUMBENT, SELECTABLE, CONTROLS = "H", ("C", "M", "MP"), ("A", "B")
RIVALS = ("tight", "improver", "val_s1", COPY)
WEAK = ("thin", "queue_pressure")
CORE, NOMINAL, STRESS, COMP, FLOW = "core", "nominal", "stress", "comp_stress", "flow"
PANELS = {CORE: "c4_core", NOMINAL: "c4_nominal", STRESS: "c4_stress", COMP: "c4_comp_stress", FLOW: "c4_flow"}
MAIN, MATCHES = (CORE, NOMINAL, STRESS), (CORE, COMP)
DRAWS, ALPHA = 10_000, 0.05
LIMITS = {"es_floor": -200.0, "es": -5.0, "rms": 3.0, "rms_rise": 0.25, "uptime": 0.5, "uptime_ratio": 0.9, "lots_ratio": 0.9, "solo_own": -2.0,
          "core_own": 2.0, "core_margin": -2.0, "core_points": -0.02, "weak_points": -0.02, "gain_margin": 2.0, "gain_points": 0.02, "ex_trend_own": 0.0,
          "comp_own": -5.0, "comp_points": -0.05, "flow_own": -5.0, "flow_interaction": -5.0, "lo_own": 0.0, "lo_margin": -2.0, "lo_points": -0.02,
          "lo_weak_points": -0.02, "regret_gain": 0.20, "vs_c": 100.0, "vs_c_seeds": 10.0, "vs_m": 50.0, "vs_m_seeds": 5.0, "p99_us": 1000.0, "sample_s": 180.0}
SCALES = (("own", 10.0), ("margin", 10.0), ("points", 0.05), ("es", 5.0), ("weak_points", 0.05))


# ====================================================================== cells
def table(rows: list[dict], focal: str) -> dict[str, dict[int, dict[tuple, dict]]]:
    """panel -> seed -> cell -> {x, y, row, rival_row} of `focal`. A cell names the situation by role: (regime, flow, rival, focal seat)."""
    eps, name = defaultdict(list), {v: k for k, v in PANELS.items()}
    for r in rows:
        eps[r["task"]].append(r)
    out: dict = defaultdict(lambda: defaultdict(dict))
    for rs in eps.values():
        me = [r for r in rs if r["policy"] == focal]
        if not me or rs[0]["panel"] not in name:
            continue
        others = [r for r in rs if r["policy"] != focal]
        if len(me) != 1 or len(others) > 1:
            raise Incomplete(f"no single focal {focal} in {rs[0]['lineup']}")
        r, o = me[0], others[0] if others else None
        if o is not None and o["policy"] not in RIVALS:
            raise Incomplete(f"{o['policy']} is no declared rival")
        k = (r["regime"], r["flow"], o["policy"] if o else "", r["seat"])
        d = out[name[r["panel"]]][r["seed"]]
        if k in d:
            raise Incomplete(f"duplicate cell {k}")
        d[k] = {"x": r["pnl_sub"], "y": o["pnl_sub"] if o else None, "row": r, "other": o}
    return {p: {s: dict(v) for s, v in d.items()} for p, d in out.items()}


def own(c):
    return c["x"] / 100


def margin(c):
    return (c["x"] - c["y"]) / 100


def score(c):
    return points(c["x"], c["y"])


def field(k):
    return lambda c: c["row"][k]


def per_seed(t: dict, seeds, f, keep=lambda k: True) -> list[float]:
    """Mean over the kept cells, one number per seed, in seed order."""
    out = []
    for s in seeds:
        xs = [f(c) for k, c in t[s].items() if keep(k)]
        if not xs:
            raise Incomplete("no cell in this slice")
        out.append(math.fsum(xs) / len(xs))
    return out


def mean(xs) -> float:
    return math.fsum(xs) / len(xs)


def diff(a: dict, b: dict, seeds, f, keep=lambda k: True) -> list[float]:
    return [x - y for x, y in zip(per_seed(a, seeds, f, keep), per_seed(b, seeds, f, keep))]


def aligned(a: dict, b: dict, seeds, panel: str) -> None:
    if set(a) != set(seeds) or set(b) != set(seeds):
        raise Incomplete(f"{panel}: the declared seeds are not covered")
    shape = set(a[seeds[0]])
    if not shape or any(set(t[s]) != shape for t in (a, b) for s in seeds):
        raise Incomplete(f"{panel}: the cells differ between seeds or policies")
    if panel in MATCHES and any((*k[:3], 1 - k[3]) not in shape for k in shape):
        raise Incomplete(f"{panel}: a seat-swapped twin is missing")


# ====================================================================== bootstrap
def tail_count(n: int) -> int:
    return max(1, math.ceil(round(ALPHA * n, 9)))


def es_count(xs: list[float]) -> float:
    """Mean of the worst ceil(5 %) episodes."""
    k = tail_count(len(xs))
    return math.fsum(sorted(xs)[:k]) / k


class Draws:
    """One set of whole-seed resamples, used for every statistic of a stage."""

    def __init__(self, n: int, seed: int, draws: int = DRAWS) -> None:
        if n < 2:
            raise Incomplete("an interval needs at least two seeds")
        r = random.Random(seed)
        self.n, self.seed, self.picks = n, seed, [r.choices(range(n), k=n) for _ in range(draws)]
        self._w = None

    def linear(self, d: list[float]) -> list[float]:
        if len(d) != self.n:
            raise Incomplete("one number per seed is needed")
        g = d.__getitem__
        return [math.fsum(map(g, p)) / self.n for p in self.picks]

    def weights(self) -> list[list[int]]:
        if self._w is None:
            self._w = []
            for p in self.picks:
                w = [0] * self.n
                for i in p:
                    w[i] += 1
                self._w.append(w)
        return self._w

    def es(self, groups: list[list[float]], fractional: bool = False) -> list[float]:
        """ES of the pooled episodes in each draw; a seed drawn k times brings each of its episodes k times."""
        m = {len(g) for g in groups}
        if len(m) != 1 or len(groups) != self.n:
            raise Incomplete("seeds have different numbers of episodes")
        total = m.pop() * self.n
        size = ALPHA * total if fractional and ALPHA * total >= 1 else tail_count(total)
        order = sorted((x, i) for i, g in enumerate(groups) for x in g)
        out = []
        for w in self.weights():
            left, acc = size, 0.0
            for x, i in order:
                k = w[i]
                if k >= left:
                    acc += left * x
                    break
                if k:
                    acc += k * x
                    left -= k
            out.append(acc / size)
        return out


def interval(est: float, sims: list[float]) -> dict:
    s = sorted(sims)
    return {"est": est, "lo": percentile(s, 0.025), "hi": percentile(s, 0.975), "lo_one_sided": percentile(s, 0.05)}


def stream(seed: int, panel: str) -> int:
    """The separate statistical stream of a diagnostic panel."""
    return int.from_bytes(hashlib.sha256(f"{seed}/{panel}".encode()).digest()[:6], "big")


# ====================================================================== one challenger against H
def compare(a: dict, b: dict, seeds: list[int], draws: Draws, flow: bool) -> dict:
    """a, b: tables of the challenger and of H."""
    lin = lambda d: interval(mean(d), draws.linear(d))
    out: dict = {"seeds": len(seeds)}
    for p in (*MAIN, COMP, *((FLOW,) if flow else ())):
        if p not in a or p not in b:
            raise Incomplete(f"panel {p} is missing")
        aligned(a[p], b[p], seeds, p)
        if p == FLOW:
            continue
        ga, gb = ([[own(c) for c in t[p][s].values()] for s in seeds] for t in (a, b))
        fa, fb = ([x for g in z for x in g] for z in (ga, gb))
        sims = [[u - v for u, v in zip(draws.es(ga, frac), draws.es(gb, frac))] for frac in (False, True)]
        out[p] = {"episodes": len(fa), "tail": tail_count(len(fa)), "d_own": lin(diff(a[p], b[p], seeds, own)), "es": es_count(fa), "es_inc": es_count(fb),
                  "d_es": interval(es_count(fa) - es_count(fb), sims[0]), "es_fractional": fractional_es(fa, ALPHA), "es_fractional_inc": fractional_es(fb, ALPHA),
                  "d_es_fractional": interval(fractional_es(fa, ALPHA) - fractional_es(fb, ALPHA), sims[1]), "d_rms": lin(diff(a[p], b[p], seeds, field("rms"))),
                  "own": mean(per_seed(a[p], seeds, own)), "own_inc": mean(per_seed(b[p], seeds, own)),
                  **{f"{k}{t}": mean(per_seed(z[p], seeds, field(k))) for k in ("rms", "uptime", "lots", "max_dd", "orders", "cancels") for t, z in (("", a), ("_inc", b))}}
        if p in MATCHES:
            out[p].update(d_margin=lin(diff(a[p], b[p], seeds, margin)), d_points=lin(diff(a[p], b[p], seeds, score)),
                          **{f"{n}{t}": mean(per_seed(z[p], seeds, f)) for n, f in (("margin", margin), ("points", score)) for t, z in (("", a), ("_inc", b))})
    x, y = a[CORE], b[CORE]
    weak, calm = lambda k: k[0] in WEAK, lambda k: k[0] != "trend"
    out["weak"] = {"d_points": lin(diff(x, y, seeds, score, weak)), "d_own": lin(diff(x, y, seeds, own, weak)), "points": mean(per_seed(x, seeds, score, weak)),
                   "points_inc": mean(per_seed(y, seeds, score, weak))}
    out["ex_trend"] = {"d_own": lin(diff(x, y, seeds, own, calm)), "d_points": lin(diff(x, y, seeds, score, calm))}
    if flow:
        cell = {f: diff(a[FLOW], b[FLOW], seeds, own, lambda k, f=f: k[1] == f) for f in ("pi20", "pi50")}
        out[FLOW] = {**{f: lin(d) for f, d in cell.items()}, "interaction": lin([u - v for u, v in zip(cell["pi50"], cell["pi20"])])}
    return out


def incumbent_problems(m: dict) -> list[str]:
    """H against the absolute requirements. A failure is a reason to stop and look, not a win for the challenger."""
    L, bad = LIMITS, []
    for p in MAIN:
        x = m[p]
        if not (x["own_inc"] > 0 and x["es_inc"] >= L["es_floor"] and x["rms_inc"] <= L["rms"] and x["uptime_inc"] >= L["uptime"] and x["lots_inc"] > 0):
            bad.append(f"H misses an absolute requirement in {p}")
    return bad


def _num(v) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


def clauses(m: dict, runtime: dict | None, activation: dict | None = None, confirm: bool = False) -> dict:
    """Every rule by name. A missing or meaningless number fails its rule."""
    L, out = LIMITS, {}

    def rule(name, value, ok, text):
        good = _num(value)
        out[name] = {"value": value if good else None, "rule": text, "pass": good and bool(ok(value))}
    ge = lambda n, v, x: rule(n, v, lambda z: z >= x, f">= {x:g}")
    le = lambda n, v, x: rule(n, v, lambda z: z <= x, f"<= {x:g}")
    gt = lambda n, v, x: rule(n, v, lambda z: z > x, f"> {x:g}")

    def get(*ks):
        v = m
        for k in ks:
            v = v.get(k) if isinstance(v, dict) else None
        return v
    for p in MAIN:
        gt(f"{p}: own profit", get(p, "own"), 0)
        ge(f"{p}: ES5", get(p, "es"), L["es_floor"])
        ge(f"{p}: ES5 change", get(p, "d_es", "est"), L["es"])
        le(f"{p}: RMS inventory", get(p, "rms"), L["rms"])
        le(f"{p}: RMS inventory change", get(p, "d_rms", "est"), L["rms_rise"])
        u = get(p, "uptime_inc")
        ge(f"{p}: uptime", get(p, "uptime"), max(L["uptime"], L["uptime_ratio"] * u) if _num(u) else math.inf)
        lots, inc = get(p, "lots"), get(p, "lots_inc")
        ge(f"{p}: lots relative to H", lots / inc if _num(lots) and _num(inc) and inc > 0 else None, L["lots_ratio"])
    for p in (NOMINAL, STRESS):
        ge(f"{p}: profit change", get(p, "d_own", "est"), L["solo_own"])
    ge("core: profit change", get(CORE, "d_own", "est"), L["core_own"])
    ge("core: margin change", get(CORE, "d_margin", "est"), L["core_margin"])
    ge("core: points change", get(CORE, "d_points", "est"), L["core_points"])
    ge("weak markets: points change", get("weak", "d_points", "est"), L["weak_points"])
    dm, dw = get(CORE, "d_margin", "est"), get(CORE, "d_points", "est")
    out["core: margin or points improve"] = {"value": [dm, dw], "rule": f">= {L['gain_margin']:g} ticks or >= {L['gain_points']:g}",
                                             "pass": _num(dm) and _num(dw) and (dm >= L["gain_margin"] or dw >= L["gain_points"])}
    ge("core without trend: profit change", get("ex_trend", "d_own", "est"), L["ex_trend_own"])
    ge("competition stress: profit change", get(COMP, "d_own", "est"), L["comp_own"])
    ge("competition stress: points change", get(COMP, "d_points", "est"), L["comp_points"])
    run = runtime or {}
    le("decision p99, us", run.get("p99_us"), L["p99_us"])
    rule("cold sample, s", run.get("sample_s"), lambda z: 0 < z < L["sample_s"], f"< {L['sample_s']:g}")
    out["replay"] = {"value": None, "rule": "identical digests", "pass": run.get("replay") is True}
    if activation is not None:
        for k in ("vs_c", "vs_c_seeds", *(("vs_m", "vs_m_seeds") if "vs_m" in activation else ())):
            ge(f"activation: {k}", activation[k], L[k])
    if confirm:
        ge("flow pi50: profit change", get(FLOW, "pi50", "est"), L["flow_own"])
        ge("flow pi50 minus pi20: profit change", get(FLOW, "interaction", "est"), L["flow_interaction"])
        gt("core: profit change, lower 95 %", get(CORE, "d_own", "lo"), L["lo_own"])
        ge("core: margin change, one-sided 95 %", get(CORE, "d_margin", "lo_one_sided"), L["lo_margin"])
        ge("core: points change, one-sided 95 %", get(CORE, "d_points", "lo_one_sided"), L["lo_points"])
        ge("weak markets: points change, one-sided 95 %", get("weak", "d_points", "lo_one_sided"), L["lo_weak_points"])
    return out


def failed(cl: dict) -> list[str]:
    return [k for k, v in cl.items() if v["pass"] is not True]


def activation_of(rows: list[dict], name: str) -> dict | None:
    """How often a wrapper's effective quote differed. None for a policy without a handoff."""
    if name not in ("M", "MP"):
        return None
    out = {}
    for k in ("vs_c", *(("vs_m",) if name == "MP" else ())):
        hit = [r for r in rows if r["policy"] == name and r[k]]
        out[k], out[f"{k}_seeds"] = sum(r[k] for r in hit), len({r["seed"] for r in hit})
    return out


# ====================================================================== selection
def utility(m: dict) -> tuple:
    v = {"own": m[CORE]["d_own"], "margin": m[CORE]["d_margin"], "points": m[CORE]["d_points"], "es": m[CORE]["d_es"], "weak_points": m["weak"]["d_points"]}
    return tuple(v[k]["est"] / s for k, s in SCALES)


def choose(ms: dict[str, dict]) -> dict:
    """ms: feasible challengers only. H stands at zero. Maximum regret over the simplex of linear weights, which a vertex attains."""
    u = {INCUMBENT: (0.0,) * len(SCALES), **{n: utility(m) for n, m in ms.items()}}
    out = dominated(u) - {INCUMBENT}
    left = {n: v for n, v in u.items() if n not in out}
    top = [max(v[k] for v in left.values()) for k in range(len(SCALES))]
    regret = {n: max(t - x for t, x in zip(top, v)) for n, v in left.items()}
    worst = {n: min(m[p]["d_es"]["est"] for p in MAIN) for n, m in ms.items()}
    good = [n for n in regret if n != INCUMBENT and regret[INCUMBENT] - regret[n] >= LIMITS["regret_gain"]]
    best = None
    if good:
        low = min(regret[n] for n in good)
        best = min((n for n in good if regret[n] <= low + 1e-12), key=lambda n: (-worst[n], SELECTABLE.index(n)))
    return {"utility": u, "dominated": sorted(out), "regret": regret, "worst_d_es": worst, "qualified": sorted(good, key=SELECTABLE.index), "selected": best}


# ====================================================================== stages
def decide(rows: list[dict], cells: list, inputs: dict) -> dict:
    """The decision of a stage from its rows and its frozen inputs. Pure, so the report can repeat it."""
    stage, seeds, focals = inputs["stage"], inputs["seeds"], inputs["focals"]
    problems = check_rows(rows, cells, focals)
    safety = {}
    if not problems:
        safety = safety_counts(rows)
    head = {"stage": stage, "episodes": len(cells), "rows": len(rows), "seeds": [seeds[0], seeds[-1]], "problems": problems[:50], "problem_count": len(problems), "safety": safety}
    if problems:
        return {**head, "pass": False, "selected": None, "reason": "the evidence is incomplete or unsafe; nothing was compared"}
    draws = Draws(len(seeds), inputs["stat_seed"], inputs["draws"])
    tables = {n: table(rows, n) for n in focals}
    confirm = stage == "confirm"
    ms = {n: compare(tables[n], tables[INCUMBENT], seeds, draws, confirm) for n in focals if n != INCUMBENT}
    broken = incumbent_problems(next(iter(ms.values())))
    arms = {}
    for n, m in ms.items():
        act = None if confirm else activation_of(rows, n)
        cl = clauses(m, inputs["runtime"].get(n), act, confirm)
        arms[n] = {"measure": m, "clauses": cl, "failed": failed(cl), "activation": act, "role": "control" if n in CONTROLS else "challenger"}
    out = {**head, "arms": arms, "incumbent_problems": broken}
    if broken:
        return {**out, "pass": False, "selected": None, "reason": "; ".join(broken) + ": stop for diagnosis"}
    if confirm:
        (n, arm), = arms.items()
        good = n == inputs["candidate"] and not arm["failed"]
        return {**out, "pass": good, "selected": n if good else None, "reason": "every rule holds" if good else f"{n} missed: {', '.join(arm['failed'])}"}
    feasible = {n: ms[n] for n in SELECTABLE if n in ms and not arms[n]["failed"]}
    pick = choose(feasible)
    n = pick["selected"]
    why = (f"{n} has the smallest worst regret" if n else "no challenger is feasible" if not feasible else "no feasible challenger beats H by the required regret")
    return {**out, "feasible": sorted(feasible, key=SELECTABLE.index), "choice": pick, "pass": n is not None, "selected": n, "reason": why}
