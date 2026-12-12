"""Phase 4 results: one pure function from stored rows to report.json, the publication step and the reproduction check.
No episode is run here except the replay sample of `reproduce`."""
from __future__ import annotations

import hashlib
import json
import math
import random
import shutil
from collections import defaultdict
from pathlib import Path

from ..config import config_hash, to_jsonable
from ..quant.games import best_response_cycle, fictitious_play, regret
from ..quant.tail import kl_worst_mean
from ..sim.scenarios import TUNE_REGIMES
from . import flow_sweep as fs
from . import p4_stats as st
from .p4_config import P4, StageError, read, write

FIELD = ("s5h", "s6r", "s4_tuned", "s7", "s2_fee", "p4", "tight", "improver", "refill")
SOLO = {"locked": (("s5h", "s6r", "s4_tuned", "s4_joint"), "s6r", (("s6r", "s4_tuned"), ("s5h", "s4_tuned"), ("s5h", "s4_joint"))),
        "locked_b": (("p4", "s5h", "s6r", "s4_tuned"), "p4", (("p4", "s6r"), ("p4", "s4_tuned"), ("s5h", "s4_tuned")))}


def panel_block(rows: list[dict], tag: str, names, level: float, cand: str, pairs) -> dict:
    """Primary and secondary contrasts plus every descriptive slice of one solo study."""
    rnd, nom = st.select(rows, panel=f"{tag}_rand"), st.select(rows, panel=f"{tag}_nom")
    S = {k: {n: st.summary(st.select(x, policy=n)) for n in names} for k, x in (("rand", rnd), ("nom", nom))}
    sup = {}
    for k, ok in (("inside", True), ("outside", False)):
        sel = [r for r in rnd if r["in_support"] is ok]
        sup[k] = {"episodes_per_policy": len(sel) // len(names),
                  "mean": {n: _mean([r["pnl"] for r in sel if r["policy"] == n and st.scored(r)]) for n in names},
                  "seed_mean_difference": _slice_diff(sel, cand, "s5h")}
    regimes = [{"regime": g, "panel": k, "policy": n, **{f: s[f] for f in ("mean", "es5", "rms", "uptime", "lots")}}
               for k, x in (("rand", rnd), ("nom", nom)) for g in TUNE_REGIMES for n in names
               for s in [st.summary(st.select(x, regime=g, policy=n))]]
    tail = {k: {f: st.boot_metric_diff(st.select(x, policy=cand), st.select(x, policy="s5h"), fn) for f, fn in (("J", st.j_of), ("es5", st.es5_of))}
            for k, x in (("rand", rnd), ("nom", nom))}
    return {"primary": st.contrast(rnd, cand, "s5h", level), "nominal_difference": st.contrast(nom, cand, "s5h"),
            "secondary": st.with_holm([st.contrast(rnd, a, b) for a, b in pairs]), "tail_and_objective_difference": tail,
            "summary": S, "by_regime": regimes, "training_support": sup,
            "kl_worst_mean": kl_table(rnd, names), "kl_worst_difference": kl_difference(rnd, cand, "s5h")}


def _mean(x) -> float | None:
    x = list(x)
    return math.fsum(x) / len(x) if x else None


def _slice_diff(rows, a, b) -> dict | None:
    """Post-hoc slice: mean over seeds of the paired difference on whatever cells the slice holds for that seed."""
    g = defaultdict(dict)
    for r in rows:
        if r["policy"] in (a, b):
            g[r["seed"], r["regime"]][r["policy"]] = r["pnl"]
    per = defaultdict(list)
    for (s, _), v in g.items():
        per[s].append(v[a] - v[b])
    if len(per) < 2 or not all(math.isfinite(x) for v in per.values() for x in v):
        return None
    return st.boot_ci({s: _mean(v) for s, v in per.items()}, st.B_TAIL)


KL_RADII = (0.05, 0.2)               # radius 0 is the plain mean


def kl_table(rows, names, eps=KL_RADII) -> dict:
    """Worst mean over reweightings of the seven regimes within a KL ball. Reported, never optimized."""
    out = {}
    for n in names:
        m = [_mean([r["pnl"] for r in rows if r["policy"] == n and r["regime"] == g and st.scored(r)]) for g in TUNE_REGIMES]
        out[n] = {"nominal": _mean(m)}
        for e in eps:
            v, w = kl_worst_mean([1 / len(m)] * len(m), m, e)
            out[n][str(e)] = {"worst_mean": v, "weights": dict(zip(TUNE_REGIMES, w))}
    return out


def kl_difference(rows, a: str, b: str, eps=KL_RADII) -> dict:
    """The same worst case for the paired difference a - b, recomputed on every seed draw."""
    cell = {(r["policy"], r["regime"], r["seed"]): r["pnl"] for r in rows if r["policy"] in (a, b)}
    seeds = sorted({s for *_, s in cell})
    if not all(map(math.isfinite, cell.values())):
        return {str(e): {"worst_difference": None, "lo": None, "hi": None} for e in (0.0, *eps)}
    d = {s: [cell[a, g, s] - cell[b, g, s] for g in TUNE_REGIMES] for s in seeds}
    K = len(TUNE_REGIMES)

    def worst(pick, e):
        return kl_worst_mean([1 / K] * K, [math.fsum(d[s][k] for s in pick) / len(pick) for k in range(K)], e)[0]
    rng, out = random.Random(st.BOOT_SEED), {}
    draws = [rng.choices(seeds, k=len(seeds)) for _ in range(st.B_TAIL)]
    for e in (0.0, *eps):
        sims = sorted(worst(p, e) for p in draws)
        out[str(e)] = {"worst_difference": worst(seeds, e), "lo": st.percentile(sims, 0.025), "hi": st.percentile(sims, 0.975)}
    return out


# ====================================================================== controlled flow
def flow_block(rows: list[dict], ref: str = "s5h") -> dict:
    names = sorted({r["policy"] for r in rows}, key=lambda n: FIELD.index(n) if n in FIELD else 99)
    by = {(c, n): st.select(rows, cell=c, policy=n) for c in {r["cell"] for r in rows} for n in names}
    cells = [c.name for c in fs.CORE + fs.BACKGROUND + fs.STRUCTURAL if (c.name, names[0]) in by]
    table = []
    for c in cells:
        for n in names:
            s = st.summary(by[c, n])
            att = sum(r["att_informed"] + r["att_noise"] for r in by[c, n])
            table.append({"cell": c, "policy": n, "wealth_per_100_attempts": 100 * math.fsum(r["pnl"] for r in by[c, n]) / att,
                          **{k: s[k] for k in ("mean", "es5", "J", "rms", "uptime", "width", "lots", "f_edge", "f_reval", "f_liq", "by_class", "unsafe")}})
    d = lambda a, b, n: {s: v for s, v in _by_seed_diff(by[a, n], by[b, n]).items()}
    effects = {}
    ref_cell = {"pi50": "pi0", "pi05": "pi0", "pi20": "pi0", "pi50_slow_cancel": "pi50", "qp_pi50": "queue_pressure", "qp_size3": "queue_pressure",
                "qp_cancel500": "queue_pressure", "qp_all": "queue_pressure", "jr_lag300": "jr_base"}
    for c in cells:
        if c in ("pi0", "jr_base"):
            continue
        base = ref_cell.get(c, "pi20")
        if base not in cells or base == c:
            continue
        ch = {n: d(c, base, n) for n in names}
        effects[c] = {"reference_cell": base, "change": {n: st.boot_ci(ch[n], st.B_TAIL) for n in names},
                      f"change_minus_{ref}": {n: st.boot_ci({s: ch[n][s] - ch[ref][s] for s in ch[n]}, st.B_TAIL) for n in names if n != ref}}
    from .attribution import volume_edge_split
    split = {}
    if "pi50" in cells:
        for n in names:
            a, b = st.summary(by["pi0", n]), st.summary(by["pi50", n])
            split[n] = {k: volume_edge_split(a["lots"], a["f_edge"], b["lots"], b["f_edge"])[k] for k in ("total", "volume", "unit_edge")}
    return {"cells": table, "effects": effects, "edge_change_pi0_to_pi50": split}


def _by_seed_diff(a, b) -> dict:
    A, B = {r["seed"]: r["pnl"] for r in a}, {r["seed"]: r["pnl"] for r in b}
    if set(A) != set(B):
        raise ValueError("cells cover different seeds")
    return {s: A[s] - B[s] for s in sorted(A)}


# ====================================================================== competition
def match_block(rows: list[dict]) -> dict:
    main = st.match_pairs(st.select(rows, panel="match"))
    names = [n for n in FIELD if any(n in m["policies"] for m in main)]
    h = {(a, b): st.head_to_head(main, a, b) for a in names for b in names if a != b}
    U = st.payoff(main, names)
    mix, gap = fictitious_play(U, names)
    cyc = best_response_cycle(U, names)
    cand = [n for n in names if n not in ("tight", "improver", "refill")]
    lat = defaultdict(dict)
    lm = st.match_pairs(st.select(rows, panel="match_latency"))
    for tag in sorted({m["lat"] for m in lm}):
        who, kind = tag.split(":")
        for pair in sorted({tuple(sorted(m["policies"])) for m in lm if m["lat"] == tag}):
            f = next(n for n in pair if n in cand)
            o = next(n for n in pair if n != f)
            e = st.head_to_head([m for m in lm if m["lat"] == tag], f, o)
            lat[f"{f} vs {o}"][f"{kind} on {'self' if who == f else 'rival'}"] = {
                **e, "baseline": {k: h[f, o][k] for k in ("own", "theirs", "win_frac", "mean")}}
    three = {}
    t3 = st.select(rows, panel="match_three")
    for f in sorted({r["policy"] for r in t3} - {"tight", "improver"}):
        mine = [r for r in t3 if f in r["lineup"].split("|")]
        three[f] = {n: {"mean": _mean(r["pnl"] for r in mine if r["policy"] == n), "es5": st.es5_of([r for r in mine if r["policy"] == n]),
                        "by_seat": [_mean(r["pnl"] for r in mine if r["policy"] == n and r["seat"] == s) for s in range(3)]}
                    for n in (f, "tight", "improver")}
    rk = st.ranking(h, names, U)
    flips = [r["policy"] for r in rk if len({r["rank_mean_wealth"], r["rank_mean_margin"], r["rank_points"]}) > 1]
    dominated = [i for i in names if any(j != i and all(U[j][k] >= U[i][k] for k in names) and any(U[j][k] > U[i][k] for k in names) for j in names)]
    return {"names": names, "payoff": U, "head_to_head": [h[a, b] for a, b in h], "ranking": rk, "rank_changes_with_rule": flips, "dominated": dominated,
            "game": {"restricted_equilibrium": mix, "its_regret": gap, "longest_best_response_cycle": cyc,
                     "regret_of_pure": {n: regret(U, names, {m: float(m == n) for m in names}) for n in names},
                     "note": "empirical game over these frozen policies only; deviations outside the list are not priced"},
            "latency": lat, "three_way": three, "unsafe": {n: st.summary([r for r in rows if r["policy"] == n])["unsafe"] for n in names}}


def common_rival(rows: list[dict], names) -> dict:
    ms = st.match_pairs(st.select(rows, panel="match"))
    return {n: st.head_to_head(ms, n, "tight") for n in names}


# ====================================================================== whole report
def compute(p: P4, d: Path) -> dict:
    """Pure function of the files in `d`."""
    from .phase4 import load_rows
    lk = read(d / "lock.json")
    ev = {f.name.split(".")[0]: load_rows(f) for f in sorted((d / "evaluate").glob("*.csv.gz"))}
    for k, n in ((k, v["episodes"]) for k, v in lk["tasks"].items()):
        if k not in ev:
            raise StageError(f"locked panel {k} has not been run")
        eps = {(r["panel"], r["cell"], r["perturb"], r["seed"], r["lineup"], r["lat"]) for r in ev[k]}
        if len(eps) != n:
            raise StageError(f"{k} holds {len(eps)} episodes, the lock declared {n}")
    val = {"a": read(d / "validate_a.json"), "b": read(d / "validate_b.json")}
    timing = read(d / "timing.json")["decision"]
    studies = {}
    for s, tag, cand, lv in (("a", "locked", "s6r", "level_a"), ("b", "locked_b", "p4", "level_b")):
        level = p.raw["inference"][lv]
        block = {"candidate": cand, "level": level, "validation": {k: val[s]["gate"][k] for k in ("pass", "failed", "clauses", "randomized", "nominal")}}
        if tag in ev:
            names, _, pairs = SOLO[tag]
            block.update(opened=True, **panel_block(ev[tag], tag, names, level, cand, pairs))
            block["gate"] = st.gate(st.select(ev[tag], panel=f"{tag}_rand"), st.select(ev[tag], panel=f"{tag}_nom"), cand, "s5h",
                                    common_rival(ev["match"], (cand, "s5h")), timing[cand]["p99_us"], p.gates, level,
                                    match_unsafe=st.match_evidence(ev["match"], (cand, "s5h")))
        else:
            block.update(opened=False, reason="the validation gate failed, so these seeds stay unopened" if not val[s]["gate"]["pass"]
                         else "the required sample size exceeded the declared maximum")
        studies[s] = block
    passed = [s for s in studies if studies[s].get("gate", {}).get("pass")]
    if passed:
        j = {s: sum(val["b"]["summary"][k][studies[s]["candidate"]]["J"] for k in ("rand", "nom")) / 2 for s in passed}      # as in selection
        win = studies[max(passed, key=lambda s: j[s])]["candidate"]
    else:
        win = "s5h"
    return to_jsonable({"schema": lk["schema"], "lock": {k: lk[k] for k in ("locked_at", "git_sha", "config_hash", "code_hash", "N", "opens", "stays_closed")},
                        "studies": studies, "decision": {"deploy": win, "retained_incumbent": win == "s5h", "passed": passed},
                        "flow": flow_block(ev["flow"]), "competition": match_block(ev["match"]), "timing": timing,
                        "episodes": {k: v["episodes"] for k, v in lk["tasks"].items()}})


PUBLISH = ("manifest.json", "normalizer.json", "select.json", "estimators.json", "economic.json", "pilot.json", "validate_a.json",
           "validate_b.json", "lock.json", "locked_source.tar.gz", "timing.json")


def stage_report(p: P4, out: Path) -> None:
    """Compute report.json, then publish the compact evidence (no weights except the candidate's bundle)."""
    from .p4_select import training_report
    dst = p.results / "main"
    if dst.exists():
        raise StageError(f"refusing to overwrite {dst}")
    rep = compute(p, out)
    write(out / "report.json", rep)
    write(out / "training.json", training_report(out))
    dst.mkdir(parents=True)
    for n in (*PUBLISH, "report.json", "training.json", *(x for x in ("select_first.json",) if (out / x).is_file())):
        shutil.copy(out / n, dst / n)
    for sub in ("pilot", "validate_a", "validate_b", "evaluate"):
        shutil.copytree(out / sub, dst / sub)
    champ = read(out / "select.json")["champion"]
    (dst / "bundles").mkdir()
    shutil.copy(out / "bundles" / f"{champ}.json", dst / "bundles" / f"{champ}.json")
    seal(dst)
    print(f"decision: deploy {rep['decision']['deploy']}; published {sum(f.stat().st_size for f in dst.rglob('*') if f.is_file()) / 1e6:.1f} MB")


def seal(d: Path) -> None:
    lines = [f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(d)}" for f in sorted(d.rglob("*")) if f.is_file() and f.name != "SHA256SUMS"]
    (d / "SHA256SUMS").write_text("\n".join(lines) + "\n")


def check_seal(d: Path) -> int:
    want = dict(reversed(x.split("  ", 1)) for x in (d / "SHA256SUMS").read_text().splitlines())
    have = {str(f.relative_to(d)) for f in d.rglob("*") if f.is_file() and f.name != "SHA256SUMS"}
    if set(want) != have:
        raise StageError(f"published files differ from SHA256SUMS: {sorted(set(want) ^ have)[:5]}")
    for n, h in want.items():
        if hashlib.sha256((d / n).read_bytes()).hexdigest() != h:
            raise StageError(f"{n} was modified after publication")
    return len(want)


def differences(a, b, path: str = "", rel: float = 1e-9) -> list[str]:
    """Paths where two JSON values disagree. Floats may differ by `rel`, because libm rounds the last digit differently on
    other platforms; everything else, including structure and integers, must be equal."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = [f"{path}.{k}" for k in set(a) ^ set(b)]
        return out + [x for k in a if k in b for x in differences(a[k], b[k], f"{path}.{k}", rel)]
    if isinstance(a, list) and isinstance(b, list):
        return [path] if len(a) != len(b) else [x for i, (u, v) in enumerate(zip(a, b)) for x in differences(u, v, f"{path}[{i}]", rel)]
    if type(a) is float and type(b) is float:
        return [] if math.isclose(a, b, rel_tol=rel, abs_tol=1e-12) else [path]
    return [] if type(a) is type(b) and a == b else [path]


def reproduce(p: P4, d: Path, sample: int = 24) -> None:
    """From a clean checkout: file hashes, every statistic from the stored rows, and a replay of stored episodes."""
    from .phase4 import all_bots, load_rows
    from .p4_run import Task, run_task
    print(f"hashes: {check_seal(d)} files match")
    if read(d / "manifest.json")["config_hash"] != config_hash(p.cfg):
        raise StageError("the configuration differs from the published run")
    got, want = json.loads(json.dumps(compute(p, d))), read(d / "report.json")
    diff = differences(got, want)
    if diff:
        raise StageError(f"recomputed statistics differ from report.json in {len(diff)} places: {sorted(diff)[:3]}")
    print(f"statistics: report.json recomputed from the stored rows ({'exactly' if got == want else 'within 1e-9, last-digit platform rounding'})")
    bots, bad, n = all_bots(p, d), [], 0
    for f in sorted(d.glob("*/*.csv.gz")):
        rows = load_rows(f)
        for r in rows[:: max(1, len(rows) // (sample // 4))][:sample // 4]:
            lat = tuple(tuple(x.rsplit(":", 1)) for x in r["lat"].split(";")) if r["lat"] else ()
            flow = r["cell"] if r["cell"] != r["regime"] or "flow" in r["panel"] else ""
            t = Task(r["panel"], r["regime"], r["seed"], tuple(r["lineup"].split("|")), r["perturb"], flow, lat)
            got = next(x for x in run_task(p.cfg, bots, t) if x["seat"] == r["seat"])
            n += 1
            if (got["pnl_sub"], got["digest"]) != (r["pnl_sub"], r["digest"]):
                bad.append((f.name, r["panel"], r["seed"], r["policy"]))
    if bad:
        raise StageError(f"{len(bad)} of {n} replayed episodes differ: {bad[:3]}")
    print(f"replay: {n} stored episodes re-run, all event digests and scores identical")
