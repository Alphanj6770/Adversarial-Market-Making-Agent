"""CHECK 4 tables, row-only robustness analyses and reproduction from stored files. Never imports the simulator and decides nothing, so it is left out of
the source hash. All analyses were listed in docs/CHECK4_FINAL_AUDIT.md section 3 before any evaluation seed was opened."""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from . import check4_stats as st
from .check3_rows import EvidenceError, canonical, digest, unpack
from .check4_rows import cells_of, check_rows, read_rows

STAGES, DIAGNOSTICS = ("develop", "confirm"), ("d1", "d2")
DERIVED = ("report", "MANIFEST.json", ".lock", "status.jsonl")
FEES, MESSAGES = (0, 5, 10), (0, 1, 5)                                  # subticks per lot and per order or cancel: 0, .05, .10 and 0, .01, .05 ticks
REGIMES = ("balanced", "trend", "thin", "queue_pressure")


def _json(path: Path) -> dict:
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError) as e:
        raise EvidenceError(f"cannot read {path}: {e}") from e


def load(out: Path, stage: str) -> tuple[list[dict], list, dict]:
    d = out / stage
    inputs = _json(d / "inputs.json")
    ids = unpack(d / "tasks.json.gz")
    if digest(ids) != inputs["tasks"]:
        raise EvidenceError(f"the task list of {stage} is not the declared one")
    cells = cells_of(ids)
    return read_rows(d / "shards", digest(inputs), cells, inputs["chunk"]), cells, inputs


def decided(out: Path, names) -> list[str]:
    return [s for s in names if (out / s / "decision.json").is_file()]


def evidence_files(out: Path) -> dict[str, str]:
    return {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob("*")) if p.is_file() and p.relative_to(out).parts[0] not in DERIVED}


def reproduce(out: Path) -> int:
    """Every decision again from stored rows, byte for byte, then every file against the manifest of the last report."""
    out = Path(out)
    if not decided(out, STAGES):
        raise EvidenceError(f"no decided stage in {out}")
    for s in decided(out, STAGES):
        rows, cells, inputs = load(out, s)
        if canonical(st.decide(rows, cells, inputs)) != (out / s / "decision.json").read_bytes():
            raise EvidenceError(f"the stored decision of {s} does not follow from its rows")
        print(f"{s}: {len(cells)} episodes, {len(rows)} player rows, decision reproduced exactly")
    for s in decided(out, DIAGNOSTICS):
        rows, cells, inputs = load(out, s)
        if check_rows(rows, cells, inputs["focals"]):
            raise EvidenceError(f"the rows of {s} are incomplete")
        print(f"{s}: {len(cells)} episodes complete")
    if (out / "MANIFEST.json").is_file():
        old, now = _json(out / "MANIFEST.json")["files"], evidence_files(out)
        bad = sorted(k for k in old if now.get(k) != old[k])
        if bad:
            raise EvidenceError(f"changed or missing since the report: {bad[:5]}")
        print(f"{len(old)} files match the manifest")
    return 0


# ====================================================================== analyses of finished rows
def split(v0, e0, v1, e1) -> dict:
    """attribution.volume_edge_split, repeated here because that module imports the simulator (equality is tested)."""
    if v0 <= 0 or v1 <= 0:
        return {"total": e1 - e0, "volume": None, "unit_edge": None}
    g0, g1 = e0 / v0, e1 / v1
    return {"total": e1 - e0, "volume": (v1 - v0) * (g1 + g0) / 2, "unit_edge": (g1 - g0) * (v1 + v0) / 2}


def averages(t: dict, seeds, keep=lambda k: True) -> dict:
    f = lambda g: st.mean(st.per_seed(t, seeds, g, keep))
    r = {k: f(st.field(k)) for k in ("rms", "uptime", "lots", "orders", "cancels", "f_edge", "f_reval", "f_liq", "edge_informed", "edge_noise", "max_dd", "t_ge5", "t_gt5", "int_q2",
                                     "raced_before", "raced_at", "raced_after", "overlap_clocks", "new_overlap", "enlarging", "clocks", "would_cross", "stress_adj")}
    xs = [st.own(c) for s in seeds for k, c in t[s].items() if keep(k)]
    r |= {"own": f(st.own), "es": st.es_count(xs), "path_rms": f(lambda c: math.sqrt(c["row"]["int_q2"] / 150)), "event_peak": f(st.field("max_q_event")), "episodes": len(xs)}
    r["edge_per_lot"] = r["f_edge"] / r["lots"] if r["lots"] else None
    r["fills_per_order"] = r["lots"] / r["orders"] if r["orders"] else None
    if all(c["y"] is not None for s in seeds for k, c in t[s].items() if keep(k)):
        r |= {"margin": f(st.margin), "points": f(st.score)}
    return r


def deltas(a, b, seeds, keep=lambda k: True) -> dict:
    return {"own": st.mean(st.diff(a, b, seeds, st.own, keep)), "margin": st.mean(st.diff(a, b, seeds, st.margin, keep)), "points": st.mean(st.diff(a, b, seeds, st.score, keep))}


def leave_out(a, b, seeds) -> dict:
    """Core differences without one rival, one regime or one seed."""
    weak = lambda k: k[0] in st.WEAK
    out = {"without_rival": {r: {"core": deltas(a, b, seeds, lambda k, r=r: k[2] != r), "weak": deltas(a, b, seeds, lambda k, r=r: k[2] != r and weak(k))} for r in st.RIVALS},
           "without_regime": {g: {"core": deltas(a, b, seeds, lambda k, g=g: k[0] != g)} for g in REGIMES},
           "only_rival": {r: deltas(a, b, seeds, lambda k, r=r: k[2] == r) for r in st.RIVALS}, "only_regime": {g: deltas(a, b, seeds, lambda k, g=g: k[0] == g) for g in REGIMES},
           "seat": {str(i): deltas(a, b, seeds, lambda k, i=i: k[3] == i) for i in (0, 1)}}
    up = {s: next(c["row"]["f_move"] for k, c in a[s].items() if k[0] == "trend") for s in seeds}
    for name, sign in (("up", 1), ("down", -1)):
        ss = [s for s in seeds if up[s] == sign]
        out[f"trend_{name}"] = {"seeds": len(ss), **(deltas(a, b, ss, lambda k: k[0] == "trend") if ss else {})}
    d_own, d_es = {}, {}
    for s in seeds:
        rest = [x for x in seeds if x != s]
        d_own[s] = st.mean(st.diff(a, b, rest, st.own))
        d_es[s] = st.es_count([st.own(c) for x in rest for c in a[x].values()]) - st.es_count([st.own(c) for x in rest for c in b[x].values()])
    for n, d in (("own", d_own), ("es", d_es)):
        lo, hi = min(d, key=d.get), max(d, key=d.get)
        out[f"without_seed_{n}"] = {"min": d[lo], "min_without": lo, "max": d[hi], "max_without": hi}
    return out


def tail(t, seeds) -> dict:
    """Where the worst five percent come from."""
    xs = sorted((st.own(c), s, k) for s in seeds for k, c in t[s].items())[:st.tail_count(sum(len(t[s]) for s in seeds))]
    worst = [t[s][k]["row"] for _, s, k in xs]
    rest = [c["row"] for s in seeds for k, c in t[s].items() if (st.own(c), s, k) > xs[-1]]
    look = lambda rs: {k: st.mean([r[k] for r in rs]) for k in ("f_edge", "f_reval", "f_liq", "edge_informed", "lots", "rms", "max_dd", "t_ge5")} if rs else None
    top = Counter(s for _, s, _ in xs).most_common(1)[0]
    return {"episodes": len(xs), "seeds": len({s for _, s, _ in xs}), "largest_seed_share": top[1] / len(xs), "regimes": dict(Counter(k[0] for _, _, k in xs)),
            "rivals": dict(Counter(k[2] for _, _, k in xs)), "worst": look(worst), "rest": look(rest)}


def costs(tables: dict, seeds) -> dict:
    """The same trades with extra charges for both players: X' = X - f lots - m (orders + cancels). An accounting sensitivity, not a rerun."""
    out = {}
    for f in FEES:
        for m in MESSAGES:
            def charged(c, who):
                r = c["row"] if who == "x" else c["other"]
                return c[who] - f * r["lots"] - m * (r["orders"] + r["cancels"])
            res = {}
            for n, t in tables.items():
                core = t[st.CORE]
                res[n] = {"own": st.mean(st.per_seed(core, seeds, lambda c: charged(c, "x") / 100)), "margin": st.mean(st.per_seed(core, seeds, lambda c: (charged(c, "x") - charged(c, "y")) / 100)),
                          "points": st.mean(st.per_seed(core, seeds, lambda c: st.points(charged(c, "x"), charged(c, "y"))))}
            out[f"fee +{f / 100:.2f}, message {m / 100:.2f}"] = {"values": res, **{f"rank_{k}": sorted(res, key=lambda n: -res[n][k]) for k in ("own", "margin", "points")}}
    return out


def supervisor(rows: list[dict], name: str) -> dict | None:
    mine = [r for r in rows if r["policy"] == name]
    if name not in ("M", "MP") or not mine:
        return None
    out = {}
    for label, rs in (("all", mine), *((g, [r for r in mine if r["regime"] == g]) for g in sorted({r["regime"] for r in mine}))):
        n = {k: sum(r[k] for r in rs) for k in ("clocks", "h_clocks", "to_h", "to_c", "vs_c", "vs_m", "m_mode_differs", "h_enlarging", "c_new_overlap", "new_overlap")}
        out[label] = {"episodes": len(rs), **n, "h_share": n["h_clocks"] / n["clocks"], "episodes_with_h": sum(r["h_clocks"] > 0 for r in rs), "changed_seeds": len({r["seed"] for r in rs if r["vs_c"]})}
    return out


def analyse(rows, inputs) -> dict:
    seeds, focals = inputs["seeds"], inputs["focals"]
    tables = {n: st.table(rows, n) for n in focals}
    h = tables[st.INCUMBENT]
    out = {"policies": {}, "versus_H": {}, "costs": costs(tables, seeds)}
    for n, t in tables.items():
        out["policies"][n] = {"panels": {p: averages(t[p], seeds) for p in t}, "core_regimes": {g: averages(t[st.CORE], seeds, lambda k, g=g: k[0] == g) for g in REGIMES},
                              "solo": {p: {g: averages(t[p], seeds, lambda k, g=g: k[0] == g) for g in sorted({k[0] for k in t[p][seeds[0]]})} for p in (st.NOMINAL, st.STRESS)},
                              "comp_stress_regimes": {g: averages(t[st.COMP], seeds, lambda k, g=g: k[0] == g) for g in st.WEAK},
                              "core_rivals": {r: averages(t[st.CORE], seeds, lambda k, r=r: k[2] == r) for r in st.RIVALS},
                              "tails": {p: tail(t[p], seeds) for p in st.MAIN}, "supervisor": supervisor(rows, n)}
    pairs = [(n, st.INCUMBENT) for n in focals if n != st.INCUMBENT] + [(a, b) for a, b in (("M", "C"), ("MP", "M"), ("C", "A")) if a in focals and b in focals]
    draws = st.Draws(len(seeds), inputs["stat_seed"], inputs["draws"])
    for a, b in pairs:
        x, y = tables[a], tables[b]
        ma, mb = (out["policies"][n]["panels"][st.CORE] for n in (a, b))
        d = {"leave_out": leave_out(x[st.CORE], y[st.CORE], seeds), "edge_split": split(mb["lots"], mb["f_edge"], ma["lots"], ma["f_edge"]),
             "attribution": {k: ma[k] - mb[k] for k in ("f_edge", "f_reval", "f_liq", "edge_informed", "edge_noise", "lots", "orders", "cancels", "t_ge5", "t_gt5", "max_dd", "rms", "path_rms", "raced_after")},
             "attribution_regimes": {g: {k: out["policies"][a]["core_regimes"][g][k] - out["policies"][b]["core_regimes"][g][k] for k in ("own", "f_edge", "f_reval", "f_liq", "lots", "rms", "t_ge5", "max_dd")}
                                     for g in REGIMES}}
        if b != st.INCUMBENT:
            d["measure"] = st.compare(x, y, seeds, draws, st.FLOW in x)
        d["core_regimes"] = {g: {m: st.interval(st.mean(v), draws.linear(v)) for m, v in ((m, st.diff(x[st.CORE], y[st.CORE], seeds, f, lambda k, g=g: k[0] == g))
                                                                                         for m, f in (("own", st.own), ("points", st.score), ("rms", st.field("rms"))))} for g in REGIMES}
        d["path_rms"] = st.interval(*(lambda v: (st.mean(v), draws.linear(v)))(st.diff(x[st.CORE], y[st.CORE], seeds, lambda c: math.sqrt(c["row"]["int_q2"] / 150))))
        d["max_dd"] = st.interval(*(lambda v: (st.mean(v), draws.linear(v)))(st.diff(x[st.CORE], y[st.CORE], seeds, st.field("max_dd"))))
        d["solo_regimes"] = {p: {g: st.interval(*(lambda v: (st.mean(v), draws.linear(v)))(st.diff(x[p], y[p], seeds, st.own, lambda k, g=g: k[0] == g))) for g in sorted({k[0] for k in x[p][seeds[0]]})}
                             for p in (st.NOMINAL, st.STRESS)}
        out["versus_H" if b == st.INCUMBENT else "between"] = {**out.get("versus_H" if b == st.INCUMBENT else "between", {}), f"{a}-{b}": d}
    return out


# ---------------------------------------------------------------------- diagnostics
def d1(rows, inputs) -> dict:
    """I = (Y small,slow - Y small,normal) - (Y normal,slow - Y normal,normal), per policy and context, seeds as clusters."""
    seeds, focals = inputs["seeds"], inputs["focals"]
    draws = st.Draws(len(seeds), inputs["stat_seed"], inputs["draws"])
    get = defaultdict(list)
    for r in rows:
        if r["policy"] in focals:
            get[r["policy"], "match" if "|" in r["lineup"] else "solo", r["flow"], bool(r["lat"]), r["seed"]].append(r)
    val = lambda n, c, flow, slow, s, k: st.mean([r[k] for r in get[n, c, flow, slow, s]])
    iv = lambda v: st.interval(st.mean(v), draws.linear(v))
    inter = lambda n, c, k: [val(n, c, "thin_book", True, s, k) - val(n, c, "thin_book", False, s, k) - val(n, c, "pi20", True, s, k) + val(n, c, "pi20", False, s, k) for s in seeds]
    out = {}
    for c in ("solo", "match"):
        cells = {f"{flow}{', slow cancel' if slow else ''}": (flow, slow) for flow in ("pi20", "thin_book") for slow in (False, True)}
        o = out[c] = {"levels": {n: {name: {k: st.mean([val(n, c, *x, s, k) for s in seeds]) for k in ("pnl", "rms", "raced_after", "overlap_clocks", "lots", "cancels")} for name, x in cells.items()} for n in focals},
                      "interaction": {n: iv(inter(n, c, "pnl")) for n in focals}}
        if {"M", "MP"} <= set(focals):
            o["interaction_MP_minus_M"] = iv([x - y for x, y in zip(inter("MP", c, "pnl"), inter("M", c, "pnl"))])
            o["MP_minus_M"] = {name: {k: iv([val("MP", c, *x, s, k) - val("M", c, *x, s, k) for s in seeds]) for k in ("pnl", "rms", "raced_after", "overlap_clocks")} for name, x in cells.items()}
    return out


def d2(rows, inputs) -> dict:
    seeds, focals = inputs["seeds"], inputs["focals"]
    draws = st.Draws(len(seeds), inputs["stat_seed"], inputs["draws"])
    get, rival = defaultdict(list), {}
    for r in rows:
        (get[r["policy"], r["regime"], r["seed"]].append(r) if r["policy"] in focals else rival.__setitem__(r["task"], r))
    out = {}
    for g in ("jump_reversal", "shift"):
        per = lambda n, f: [st.mean([f(r) for r in get[n, g, s]]) for s in seeds]
        fs = {"pnl": lambda r: r["pnl"], "points": lambda r: st.points(r["pnl_sub"], rival[r["task"]]["pnl_sub"]), "max_dd": lambda r: r["max_dd"], "max_q_event": lambda r: r["max_q_event"],
              "h_share": lambda r: r["h_clocks"] / r["clocks"], "to_c": lambda r: r["to_c"], "rms": lambda r: r["rms"]}
        out[g] = {"levels": {n: {k: st.mean(per(n, f)) for k, f in fs.items()} for n in focals},
                  "minus_H": {n: {k: (lambda v: st.interval(st.mean(v), draws.linear(v)))([x - y for x, y in zip(per(n, fs[k]), per("H", fs[k]))]) for k in ("pnl", "points", "max_dd")} for n in focals if n != "H"},
                  "seeds_with_a_change": sum(get["H", g, s][0]["regime_changes"] > 0 for s in seeds), "mean_changes": st.mean([get["H", g, s][0]["regime_changes"] for s in seeds])}
    return out


# ====================================================================== tables
def f(x, n=2) -> str:
    return "–" if x is None else f"{x:.{n}f}"


def iv(d, n=2) -> str:
    return f"{d['est']:+.{n}f} [{d['lo']:+.{n}f}, {d['hi']:+.{n}f}]"


def grid(head, rows) -> str:
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(str, r)) + " |" for r in rows)])


def comparison(m: dict) -> list[list]:
    c = m["core"]
    r = [["core own profit", f(c["own"]), f(c["own_inc"]), iv(c["d_own"])], ["core margin", f(c["margin"]), f(c["margin_inc"]), iv(c["d_margin"])],
         ["core points", f(c["points"], 3), f(c["points_inc"], 3), iv(c["d_points"], 3)], ["weak points", f(m["weak"]["points"], 3), f(m["weak"]["points_inc"], 3), iv(m["weak"]["d_points"], 3)],
         ["core profit without trend", "", "", iv(m["ex_trend"]["d_own"])]]
    for p, name in ((st.CORE, "core"), (st.NOMINAL, "solo nominal"), (st.STRESS, "solo stress"), (st.COMP, "competition stress")):
        x = m[p]
        if p != st.CORE:
            r.append([f"{name} own profit", f(x["own"]), f(x["own_inc"]), iv(x["d_own"])])
        if p == st.COMP:
            r.append([f"{name} points", f(x["points"], 3), f(x["points_inc"], 3), iv(x["d_points"], 3)])
        r += [[f"{name} ES5", f(x["es"]), f(x["es_inc"]), iv(x["d_es"])], [f"{name} ES5, fractional", f(x["es_fractional"]), f(x["es_fractional_inc"]), iv(x["d_es_fractional"])],
              [f"{name} RMS inventory", f(x["rms"]), f(x["rms_inc"]), iv(x["d_rms"], 3)], [f"{name} uptime", f(x["uptime"], 3), f(x["uptime_inc"], 3), ""], [f"{name} lots", f(x["lots"], 1), f(x["lots_inc"], 1), ""],
              [f"{name} drawdown", f(x["max_dd"]), f(x["max_dd_inc"]), ""]]
    if st.FLOW in m:
        r += [["flow pi20 profit", "", "", iv(m["flow"]["pi20"])], ["flow pi50 profit", "", "", iv(m["flow"]["pi50"])], ["flow pi50 minus pi20", "", "", iv(m["flow"]["interaction"])]]
    return r


def stage_text(s: str, d: dict, an: dict) -> list[str]:
    o = [f"## {s}", f"{d['episodes']} episodes, {d['rows']} player rows, seeds {d['seeds'][0]}–{d['seeds'][1]}. Pass: **{d['pass']}**. {d['reason']}.", f"Safety counters: {json.dumps(d['safety'])}"]
    P = an["policies"]
    head = ["policy", "own", "margin", "points", "ES5", "RMS", "path RMS", "s at ≥5 lots", "drawdown", "lots", "orders+cancels", "edge", "revaluation", "liquidation"]
    for p in (st.CORE, st.COMP):
        o += [f"### {p}", grid(head, [[n, *(f(x[k], 3 if k == "points" else 2) for k in ("own", "margin", "points", "es", "rms", "path_rms", "t_ge5", "max_dd", "lots")), f(x["orders"] + x["cancels"], 1),
                                       *(f(x[k]) for k in ("f_edge", "f_reval", "f_liq"))] for n in P for x in [P[n]["panels"][p]]])]
    for p in (st.NOMINAL, st.STRESS):
        o += [f"### solo {p}", grid(["policy", "own", "ES5", "RMS", "uptime", "drawdown", "lots", "s at ≥5 lots"],
                                    [[n, *(f(x[k], 3 if k == "uptime" else 2) for k in ("own", "es", "rms", "uptime", "max_dd", "lots", "t_ge5"))] for n in P for x in [P[n]["panels"][p]]])]
    o += ["### core by regime", grid(["policy", "regime", "own", "margin", "points", "ES5", "RMS", "lots", "edge", "edge per lot", "informed edge", "revaluation", "raced after request", "new overlaps"],
                                     [[n, g, f(x["own"]), f(x["margin"]), f(x["points"], 3), f(x["es"]), f(x["rms"]), f(x["lots"], 1), f(x["f_edge"]), f(x["edge_per_lot"], 3), f(x["edge_informed"]), f(x["f_reval"]), f(x["raced_after"], 1),
                                       f(x["new_overlap"], 1)] for n in P for g, x in P[n]["core_regimes"].items()])]
    o += ["### solo by regime", grid(["panel", "regime", *P], [[p, g, *(f(P[n]["solo"][p][g]["own"]) for n in P)] for p in (st.NOMINAL, st.STRESS) for g in P["H"]["solo"][p]])]
    for n, a in d["arms"].items():
        o += [f"### {n} against H ({a['role']}): {'feasible' if not a['failed'] else 'not feasible'}", "Missed: " + (", ".join(a["failed"]) or "nothing"),
              grid(["", n, "H", "difference [95 %]"], comparison(a["measure"])),
              grid(["rule", "value", "limit", "result"], [[k, json.dumps(v["value"]) if type(v["value"]) is list else f(v["value"], 4), v["rule"], "pass" if v["pass"] else "**miss**"] for k, v in a["clauses"].items()])]
        if a["activation"]:
            o.append(f"Activation: {json.dumps(a['activation'])}")
    if d.get("choice"):
        o += ["### choice", f"Feasible: {d['feasible'] or 'none'}. Regret: {json.dumps(d['choice']['regret'])}. Utility (own, margin, points, ES5, weak points in scaled units): {json.dumps(d['choice']['utility'])}."]
    for group in ("versus_H", "between"):
        for n, x in an.get(group, {}).items():
            L = x["leave_out"]
            o += [f"### robustness of {n}, core", grid(["slice", "own", "margin", "points"], [[k, f(v["own"]), f(v["margin"]), f(v["points"], 3)] for k, v in (
                *((f"without {r}", z["core"]) for r, z in L["without_rival"].items()), *((f"weak markets without {r}", z["weak"]) for r, z in L["without_rival"].items()),
                *((f"without {g}", z["core"]) for g, z in L["without_regime"].items()), *((f"only {r}", z) for r, z in L["only_rival"].items()), *((f"only {g}", z) for g, z in L["only_regime"].items()),
                *((f"seat {i}", z) for i, z in L["seat"].items()), *((f"trend {w} ({L[f'trend_{w}']['seeds']} seeds)", L[f"trend_{w}"]) for w in ("up", "down") if L[f"trend_{w}"]["seeds"]))]),
                f"Without one seed: own profit {f(L['without_seed_own']['min'])} to {f(L['without_seed_own']['max'])}; ES5 change {f(L['without_seed_es']['min'])} to {f(L['without_seed_es']['max'])}.",
                f"Attribution of the difference: {json.dumps({k: round(v, 3) for k, v in x['attribution'].items()})}. Edge split: {json.dumps({k: v and round(v, 3) for k, v in x['edge_split'].items()})}. "
                f"Event-time RMS {iv(x['path_rms'], 3)}; drawdown {iv(x['max_dd'])}.",
                grid(["regime", "own", "points", "RMS"], [[g, iv(z["own"]), iv(z["points"], 3), iv(z["rms"], 3)] for g, z in x["core_regimes"].items()]),
                grid(["solo", "regime", "own"], [[p, g, iv(z)] for p in x["solo_regimes"] for g, z in x["solo_regimes"][p].items()])]
            if "measure" in x:
                o.append(grid(["", n.split("-")[0], n.split("-")[1], "difference [95 %]"], comparison(x["measure"])))
    o += ["### tails", grid(["policy", "panel", "episodes", "seeds", "largest seed share", "regimes", "edge", "revaluation", "lots", "RMS"],
                            [[n, p, z["episodes"], z["seeds"], f(z["largest_seed_share"]), json.dumps(z["regimes"]), *(f(z["worst"][k]) for k in ("f_edge", "f_reval", "lots", "rms"))] for n in P for p, z in P[n]["tails"].items()])]
    o += ["### extra costs on the same trades", grid(["charge", "own, best first", "margin, best first", "points, best first"],
                                                     [[k, *(", ".join(f"{n} {v['values'][n][m]:.{3 if m == 'points' else 1}f}" for n in v[f"rank_{m}"]) for m in ("own", "margin", "points"))] for k, v in an["costs"].items()])]
    for n in P:
        if P[n]["supervisor"]:
            o += [f"### handoff of {n}", grid(["regime", "episodes", "with H", "H share", "to H", "to C", "quotes unlike C", "quotes unlike M", "H choices that enlarge", "new overlaps in C"],
                                              [[g, z["episodes"], z["episodes_with_h"], f(z["h_share"], 3), z["to_h"], z["to_c"], z["vs_c"], z["vs_m"], z["h_enlarging"], z["c_new_overlap"]] for g, z in P[n]["supervisor"].items()])]
    return o


def diagnostic_text(s: str, x: dict) -> list[str]:
    if s == "d1":
        o = ["## d1: background size against cancel delay (explains, decides nothing)"]
        for c, d in x.items():
            o += [f"### {c}", grid(["policy", "cell", "own", "RMS", "raced after request", "overlap clocks", "lots"], [[n, k, *(f(v[m]) for m in ("pnl", "rms", "raced_after", "overlap_clocks", "lots"))] for n, z in d["levels"].items() for k, v in z.items()]),
                  "Interaction in profit: " + "; ".join(f"{n} {iv(v)}" for n, v in d["interaction"].items()) + (f"; MP minus M {iv(d['interaction_MP_minus_M'])}" if "interaction_MP_minus_M" in d else "")]
            if "MP_minus_M" in d:
                o.append(grid(["MP minus M", "own", "RMS", "raced after request", "overlap clocks"], [[k, *(iv(v[m], 3) for m in ("pnl", "rms", "raced_after", "overlap_clocks"))] for k, v in d["MP_minus_M"].items()]))
        return o
    o = ["## d2: reversals and changing regimes against the improver (explains, decides nothing)"]
    for g, d in x.items():
        o += [f"### {g}: {d['seeds_with_a_change']} seeds with a regime change, {d['mean_changes']:.1f} changes on average",
              grid(["policy", "own", "points", "drawdown", "largest position", "RMS", "H share", "returns to C"], [[n, f(v["pnl"]), f(v["points"], 3), f(v["max_dd"]), f(v["max_q_event"]), f(v["rms"]), f(v["h_share"], 3), f(v["to_c"], 1)] for n, v in d["levels"].items()]),
              grid(["minus H", "own", "points", "drawdown"], [[n, iv(v["pnl"]), iv(v["points"], 3), iv(v["max_dd"])] for n, v in d["minus_H"].items()])]
    return o


def report(out: Path) -> int:
    out = Path(out)
    text, data = ["# CHECK 4 tables", "Made from stored rows by `python -m aegismm.evaluation.check4 report`. Ticks per episode unless stated. Intervals resample whole seeds."], {}
    if not decided(out, STAGES):
        raise EvidenceError(f"no decided stage in {out}")
    for s in decided(out, STAGES):
        rows, _, inputs = load(out, s)
        d = _json(out / s / "decision.json")
        if d["problem_count"]:
            text += [f"## {s}", f"Not usable: {d['problem_count']} problems, e.g. {d['problems'][:5]}"]
            continue
        data[s] = analyse(rows, inputs)
        text += stage_text(s, d, data[s])
    for s in decided(out, DIAGNOSTICS):
        rows, cells, inputs = load(out, s)
        if _json(out / s / "decision.json")["complete"]:
            data[s] = {"d1": d1, "d2": d2}[s](rows, inputs)
            text += diagnostic_text(s, data[s])
    (out / "report").mkdir(exist_ok=True)
    (out / "report" / "tables.md").write_text("\n\n".join(text) + "\n")
    (out / "report" / "analysis.json").write_text(json.dumps(data, indent=1, sort_keys=True, allow_nan=False))
    (out / "MANIFEST.json").write_text(json.dumps({"schema": "aegismm.check4.files/1", "files": evidence_files(out)}, indent=1, sort_keys=True))
    print(f"wrote {out / 'report'}")
    return 0
