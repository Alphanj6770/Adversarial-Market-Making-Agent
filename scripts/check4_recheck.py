"""A second opinion on a CHECK 4 stage: reads the stored shards with the standard library only and imports nothing from the package.

    python3 scripts/check4_recheck.py runs/check4/v1/develop

Point estimates are recomputed from integer subticks in exact fractions. Intervals use another method on purpose (normal approximation of the
paired seed differences), so they agree with the stored bootstrap only roughly. Exit status 1: a point estimate or an episode count differs."""
import gzip
import hashlib
import json
import math
import sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

stage = Path(sys.argv[1])
inputs, stored = (json.loads((stage / n).read_bytes()) for n in ("inputs.json", "decision.json"))


def opened(p):
    """A stored file is gzip around {"sha256", "body"}, the body being JSON text."""
    d = json.loads(gzip.decompress(p.read_bytes()))
    if hashlib.sha256(d["body"].encode()).hexdigest() != d["sha256"]:
        sys.exit(f"{p} is damaged")
    return json.loads(d["body"])


rows = [r for p in sorted((stage / "shards").glob("*.json.gz")) for r in opened(p)["rows"]]
cells = opened(stage / "tasks.json.gz")
focals, seeds = inputs["focals"], inputs["seeds"]
episodes = defaultdict(list)
for r in rows:
    episodes[r["rec_digest"], r["task"]].append(r)
bad = []
if len(episodes) != len(cells) or len(rows) != sum(len(c[3]) for c in cells):
    bad.append(f"{len(episodes)} episodes and {len(rows)} rows for {len(cells)} tasks")
unsafe = sum(any(r[k] for k in ("hard", "gate", "viol", "integrity", "halted", "nonfinite", "bad_rejects", "taker_fills")) or not (r["clean"] and r["scorable"] and r["conserved"])
             for r in rows)
if unsafe:
    bad.append(f"{unsafe} unsafe rows")

# one record per (focal, panel, seed): own ticks, margin, points, and what the gates need
t = defaultdict(list)
for rs in episodes.values():
    me = next(r for r in rs if r["policy"] in focals)
    other = next((r for r in rs if r is not me), None)
    x = me["pnl_sub"]
    d = None if other is None else x - other["pnl_sub"]
    t[me["policy"], me["panel"], me["seed"]].append((me["regime"], Fraction(x, 100), None if d is None else Fraction(d, 100),
                                                     None if d is None else Fraction(1 + (d > 0) - (d < 0), 2), me["rms"], me["uptime"], me["lots"], me["flow"]))


def avg(xs):
    xs = list(xs)
    return sum(xs) / len(xs)


def series(n, panel, col, keep=lambda e: True):
    return [avg(e[col] for e in t[n, panel, s] if keep(e)) for s in seeds]


def es(n, panel):
    xs = sorted(e[1] for s in seeds for e in t[n, panel, s])
    k = -(-5 * len(xs) // 100)
    return sum(xs[:k]) / k


MAIN = (("core", "c4_core"), ("nominal", "c4_nominal"), ("stress", "c4_stress"), ("comp_stress", "c4_comp_stress"))
worst = 0.0
for n in focals:
    if n == "H":
        continue
    m = stored["arms"][n]["measure"]

    def check(name, est, ref, sd=None):
        global worst
        gap = abs(float(est) - ref["est"] if isinstance(ref, dict) else float(est) - ref)
        worst = max(worst, gap)
        if gap > 1e-9:
            bad.append(f"{n} {name}: {float(est)} here, {ref} stored")
        if isinstance(ref, dict) and sd is not None:
            half = 1.96 * sd / math.sqrt(len(seeds))
            print(f"{n:3} {name:28} {float(est):+9.4f}  here [{float(est) - half:+8.3f}, {float(est) + half:+8.3f}]  stored [{ref['lo']:+8.3f}, {ref['hi']:+8.3f}]")

    def paired(name, panel, col, ref, keep=lambda e: True):
        d = [a - b for a, b in zip(series(n, panel, col, keep), series("H", panel, col, keep))]
        mu = avg(d)
        check(name, mu, ref, math.sqrt(float(sum((float(x - mu)) ** 2 for x in d)) / (len(d) - 1)))
    for p, panel in MAIN:
        paired(f"{p} profit", panel, 1, m[p]["d_own"])
        paired(f"{p} RMS", panel, 4, m[p]["d_rms"])
        check(f"{p} ES5", es(n, panel), m[p]["es"])
        check(f"{p} ES5 of H", es("H", panel), m[p]["es_inc"])
        check(f"{p} ES5 change", es(n, panel) - es("H", panel), m[p]["d_es"])
        for col, key in ((1, "own"), (4, "rms"), (5, "uptime"), (6, "lots")):
            check(f"{p} {key}", avg(series(n, panel, col)), m[p][key])
            check(f"{p} {key} of H", avg(series("H", panel, col)), m[p][key + "_inc"])
        if p in ("core", "comp_stress"):
            paired(f"{p} margin", panel, 2, m[p]["d_margin"])
            paired(f"{p} points", panel, 3, m[p]["d_points"])
    paired("weak points", "c4_core", 3, m["weak"]["d_points"], lambda e: e[0] in ("thin", "queue_pressure"))
    paired("profit without trend", "c4_core", 1, m["ex_trend"]["d_own"], lambda e: e[0] != "trend")
    if "flow" in m:
        for f in ("pi20", "pi50"):
            paired(f"flow {f}", "c4_flow", 1, m["flow"][f], lambda e, f=f: e[7] == f)
print(json.dumps({"stage": stored["stage"], "episodes": len(episodes), "rows": len(rows), "largest_gap": worst, "differences": bad, "stored_pass": stored["pass"],
                  "selected": stored["selected"]}))
sys.exit(1 if bad else 0)
