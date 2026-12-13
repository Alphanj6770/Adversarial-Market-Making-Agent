"""CHECK 3 tables and reproduction from stored files. Reads evidence, writes only report/ and MANIFEST.json, never imports the simulator.
Excluded from the source hash: nothing here can change a row or a decision."""
from __future__ import annotations

import hashlib
import json

from collections import Counter, defaultdict
from pathlib import Path

from . import check3_stats as st
from .check3_rows import EvidenceError, canonical, cells_of, digest, read_rows, unpack

ORDER = ("develop", "pilot", "validate", "final")
DERIVED = ("report", "MANIFEST.json", ".lock", "status.jsonl")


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
    tasks = cells_of(ids)
    return read_rows(d / "shards", digest(inputs), tasks, inputs["chunk"]), tasks, {**inputs, **_json(d / "cost.json")}


def decided(out: Path) -> list[str]:
    s = [x for x in ORDER if (Path(out) / x / "decision.json").is_file()]
    if not s:
        raise EvidenceError(f"no finished stage in {out}")
    return s


def evidence_files(out: Path) -> dict[str, str]:
    return {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob("*")) if p.is_file() and p.relative_to(out).parts[0] not in DERIVED}


def reproduce(out: Path) -> int:
    """Every decision again from the stored rows, compared byte by byte, and every file against the manifest of the last report."""
    out = Path(out)
    for s in decided(out):
        rows, tasks, inputs = load(out, s)
        want = (out / s / "decision.json").read_bytes()
        if canonical(st.decide(rows, tasks, inputs)) != want:
            raise EvidenceError(f"the stored decision of {s} does not follow from its rows")
        print(f"{s}: {len(tasks)} episodes, {len(rows)} rows, decision reproduced exactly")
    if (out / "MANIFEST.json").is_file():
        old, now = _json(out / "MANIFEST.json")["files"], evidence_files(out)
        bad = sorted(k for k in old if now.get(k) != old[k])
        if bad:
            raise EvidenceError(f"changed or missing since the report: {bad[:5]}")
        print(f"{len(old)} files match the manifest")
    return 0


# ====================================================================== tables
def f(x, n=2) -> str:
    return "–" if x is None else f"{x:.{n}f}"


def iv(d: dict, n=2) -> str:
    return f"{d['est']:+.{n}f} [{d['lo']:+.{n}f}, {d['hi']:+.{n}f}]"


def table(head, rows) -> str:
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(str, r)) + " |" for r in rows)])


def comparison(m: dict) -> str:
    r = [("weak points", f(m["weak"]["points"], 3), f(m["weak"]["points_inc"], 3), iv(m["weak"]["d_points"], 3)), ("weak own profit", f(m["weak"]["own"]), f(m["weak"]["own_inc"]), iv(m["weak"]["d_own"])),
         ("core margin", f(m["core"]["margin"]), f(m["core"]["margin_inc"]), iv(m["core"]["d_margin"])), ("core points", f(m["core"]["points"], 3), f(m["core"]["points_inc"], 3), iv(m["core"]["d_points"], 3))]
    for p in st.MAIN:
        x = m[p]
        r += [(f"{p} own profit", f(x["own"]), f(x["own_inc"]), iv(x["d_own"])), (f"{p} ES5", f(x["es"]), f(x["es_inc"]), iv(x["d_es"])), (f"{p} RMS inventory", f(x["rms"]), f(x["rms_inc"]), iv(x["d_rms"])),
              (f"{p} uptime", f(x["uptime"], 3), f(x["uptime_inc"], 3), ""), (f"{p} lots", f(x["lots"], 1), f(x["lots_inc"], 1), ""), (f"{p} old J", f(x["J"]), f(x["J_inc"]), "")]
    return table((f"{m['seeds']} seeds", m["candidate"], m["incumbent"], "difference [95%]"), r)


def slices(m: dict) -> str:
    r = [(f"{k} {n}", f(d["d_points"], 3), f(d["d_own"]), f(d["margin"]), f"{d['win']}/{d['tie']}/{d['loss']}", f"{d['win_inc']}/{d['tie_inc']}/{d['loss_inc']}")
         for k, part in (("rival", "rivals"), ("market", "regimes"), ("cell", "cells"), ("without", "without_rival"), ("seat", "seats")) for n, d in m[part].items()]
    r += [(p, f(m[p]["d_points"], 3), f(m[p]["d_own"]), f(m[p]["margin"]), f"{m[p]['win']}/{m[p]['tie']}/{m[p]['loss']}", f"{m[p]['win_inc']}/{m[p]['tie_inc']}/{m[p]['loss_inc']}") for p in ("latency", "transfer") if p in m]
    return table(("slice", "Δ points", "Δ own", "margin", "W/T/L", f"W/T/L {m['incumbent']}"), r)


def clauses(g: dict) -> str:
    return table(("clause", "value", "rule", "result"), [(k, f(v["value"], 4) if isinstance(v["value"], float) else v["value"], v["rule"], "pass" if v["pass"] else "**FAIL**") for k, v in g["clauses"].items()])


SUMS = ("pnl_sub", "lots", "fees", "cancels", "orders", "rejects", "f_edge", "f_reval", "f_liq", "live_s", "live_n", "cancel_lag_s", "cancel_lag_n", "raced_fills", "c3_prop_buy", "c3_prop_sell",
        "c3_real_buy", "c3_real_sell", "c3_denied", "c3_orders", "c3_filled", "c3_edge", "c3_pm5", "c3_pm5_lots", "c3_expected", "c3_gain", "c3_raw_gap", "c3_age", "c3_depth", "decisions", "unliquidated")


def attribution(rows: list[dict], focals) -> list[dict]:
    """Exact sums per focal, panel, market, rival and seat, with the rival's own sums beside them."""
    by, n, why, other = defaultdict(Counter), Counter(), defaultdict(Counter), defaultdict(Counter)
    ep = defaultdict(list)
    for r in rows:
        ep[r["panel"], r["regime"], r["seed"], r["perturb"], r["lineup"], r["lat"]].append(r)
    for rs in ep.values():
        for r in rs:
            o = next((x for x in rs if x is not r), None)
            if r["policy"] not in focals or (o is not None and o["policy"] in focals and r["policy"] == "improver"):
                continue
            k = (r["policy"], r["panel"], r["regime"], o["policy"] if o else "", r["seat"])
            n[k] += 1
            by[k].update({c: r.get(c) or 0 for c in SUMS})
            why[k].update(json.loads(r.get("c3_why") or "{}"))
            if o:
                other[k].update({c: o.get(c) or 0 for c in ("pnl_sub", "lots", "f_edge", "f_reval", "f_liq", "cancels")})
    return [{"policy": k[0], "panel": k[1], "market": k[2], "rival": k[3], "seat": k[4], "episodes": n[k], "sum": dict(by[k]), "rival_sum": dict(other[k]), "reasons": dict(why[k])} for k in sorted(by)]


def merged(att: list[dict], **kw) -> dict | None:
    xs = [a for a in att if all(a[k] in v if isinstance(v, (tuple, set)) else a[k] == v for k, v in kw.items())]
    if not xs:
        return None
    s, o, w = Counter(), Counter(), Counter()
    for a in xs:
        s.update(a["sum"])
        o.update(a["rival_sum"])
        w.update(a["reasons"])
    return {"episodes": sum(a["episodes"] for a in xs), "sum": s, "rival_sum": o, "reasons": w}


def mechanism(att: list[dict], focals) -> str:
    rows = []
    for p in focals:
        for g in ("balanced", "trend", "thin", "queue_pressure"):
            a = merged(att, policy=p, panel=st.PANELS["core"], market=g)
            if a:
                s, o, n = a["sum"], a["rival_sum"], a["episodes"]
                per = lambda x, y: f(x / y, 3) if y else "–"
                rows.append((p, g, f(s["pnl_sub"] / 100 / n), f((s["pnl_sub"] - o["pnl_sub"]) / 100 / n), f(s["lots"] / n, 1), f(o["lots"] / n, 1), per(s["f_edge"], s["lots"]), per(o["f_edge"], o["lots"]),
                             f(s["f_reval"] / n), f(s["f_liq"] / n), f(s["cancels"] / n, 1), f((s["c3_real_buy"] + s["c3_real_sell"]) / n, 2)))
    return table(("policy", "market", "own", "margin", "lots", "rival lots", "edge/lot", "rival edge/lot", "reval", "liquidation", "cancels", "changes"), rows)


def changes(att: list[dict]) -> str:
    rows = []
    for a in st.ARMS:
        m = merged(att, policy=a)
        if not m:
            continue
        s, w = m["sum"], m["reasons"]
        real = s["c3_real_buy"] + s["c3_real_sell"]
        per = lambda x, y, n=3: f(x / y, n) if y else "–"
        rows += [(a, "decisions", s["decisions"]), (a, "proposed buy / sell", f"{s['c3_prop_buy']} / {s['c3_prop_sell']}"), (a, "realized buy / sell", f"{s['c3_real_buy']} / {s['c3_real_sell']}"), (a, "denied by the engine", s["c3_denied"]),
                 (a, "share of decisions changed", f"{100 * real / s['decisions']:.3f}%"), (a, "orders concerned / filled", f"{s['c3_orders']} / {s['c3_filled']}"), (a, "mean modelled fill chance per window", per(s["c3_expected"], real)),
                 (a, "fundamental edge per filled lot", per(s["c3_edge"], s["c3_filled"])), (a, "5 s public markout per filled lot", per(s["c3_pm5"], s["c3_pm5_lots"])), (a, "mean raw score gap, ticks", per(s["c3_raw_gap"], real, 4)),
                 (a, "mean adjusted gain, ticks", per(s["c3_gain"], real, 4)), (a, "mean age, s / depth, lots", f"{per(s['c3_age'], real)} / {per(s['c3_depth'], real)}"),
                 (a, "main reasons", ", ".join(f"{k.split(':', 1)[1]} {n}" for k, n in w.most_common(8)))]
    return table(("arm", "quantity", "value"), rows)


def outcome(out: Path) -> str:
    """The one sentence that may be quoted."""
    d = {s: _json(out / s / "decision.json") for s in decided(out)}
    if "final" in d:
        return "local research challenger passed" if d["final"]["pass"] else "final failed: " + ", ".join(d["final"]["gate"]["failed"])
    if "validate" in d and not d["validate"]["pass"]:
        return "validation failed: " + ", ".join(d["validate"]["gate"]["failed"]) + "; the final split stays sealed"
    if "pilot" in d and not d["pilot"]["pass"]:
        return f"stopped at the pilot: {d['pilot']['reason']}; both judge splits stay sealed"
    if not d["develop"]["pass"]:
        return "no eligible arm on development; pilot, validation and final stay sealed"
    return "unfinished"


def report(out: Path) -> int:
    out = Path(out)
    parts = [f"# CHECK 3 tables\n\nOutcome: **{outcome(out)}**."]
    att = {}
    for s in decided(out):
        rows, tasks, inputs = load(out, s)
        d = _json(out / s / "decision.json")
        parts.append(f"\n## {s}\n\n{len(tasks)} episodes on seeds {inputs['seeds'][0]}–{inputs['seeds'][-1]}, {inputs['seconds']:.0f} s.")
        focals = inputs["focals"]
        if s != "pilot" and not d.get("problems"):                   # the pilot's effects are not for reading
            att[s] = attribution(rows, focals)
        if s == "develop" and not d["problems"]:
            parts.append(table(("policy", "core own", "margin", "points", "weak points", "ES5", "nominal own", "stress own", "messages"),
                               [(n, *(f(x["core"][k], 3 if k == "points" else 2) for k in ("own", "margin", "points")), f(x["weak"]["points"], 3), f(x["core"]["es"]), f(x["nominal"]["own"]), f(x["stress"]["own"]),
                                 f(x["core"]["messages"], 0)) for n, x in d["focals"].items()]))
            for a, x in d["arms"].items():
                parts += [f"\n### {a}: {'eligible' if x['feasible'] else 'not eligible'}\n\nFailed: {', '.join(x['failed']) or 'nothing'}. Coverage: {json.dumps(x['coverage'])}", "\nAgainst the parent\n\n" + comparison(x["vs_parent"]),
                          "\nAgainst S5H\n\n" + comparison(x["vs_incumbent"]), "\n" + slices(x["vs_incumbent"]), "\n" + clauses(x["floors"])]
            for n, m in d["baselines"].items():
                parts.append(f"\n### {n} against S5H, descriptive\n\n" + comparison(m))
            parts += ["\n### What the changes did\n\n" + changes(att[s]), "\n### Mechanism on core\n\n" + mechanism(att[s], focals)]
        elif s == "pilot":
            parts.append(f"\n{'passed' if d['pass'] else d['reason']}\n\n" + (table(("contrast", "SD", "gap", "seeds"), [(k, f(v["sd"], 4), v["gap"], v["n"]) for k, v in d["plan"]["contrasts"].items()]) if "plan" in d else ""))
        elif s in ("validate", "final"):
            parts += [f"\n{'passed' if d['pass'] else 'failed: ' + ', '.join(d['gate']['failed'])}\n\n" + clauses(d["gate"])]
            if d["measure"]:
                parts += ["\n" + comparison(d["measure"]), "\n" + slices(d["measure"]), "\n" + mechanism(att[s], focals)]
    (out / "report").mkdir(exist_ok=True)
    (out / "report" / "tables.md").write_text("\n".join(parts) + "\n")
    (out / "report" / "attribution.json").write_text(json.dumps(att, indent=1))
    (out / "MANIFEST.json").write_bytes(canonical({"files": evidence_files(out), "outcome": outcome(out)}))
    print(outcome(out))
    return 0
