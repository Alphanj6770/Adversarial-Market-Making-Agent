"""Writes results/objectives/{phase4,check4}_rows.csv.gz: the columns that evaluation/objectives.py needs, from validated evidence.

From the repo root: PYTHONPATH=src python3 scripts/objective_rows.py
Phase 4 rows come from the sealed archive. CHECK 4 rows need the original shards in runs/check4/v1, which git ignores; every shard is
checked against the committed manifest first."""
import csv
import gzip
import hashlib
import io
from pathlib import Path

import phase_last_audit as audit
from aegismm.evaluation import check4_report, check4_stats
from aegismm.evaluation.objectives import COLUMNS

OUT = Path("results/objectives")
NAMES = {"p4": "c4_quantile", "H": "s5h", "C": "c4_quantile", "A": "s4_tuned", "B": "s2_fee", "M": "handoff_m", "MP": "handoff_mp"}


def phase4():
    _, tasks = audit.archive()
    for r in audit.panel("evaluate/match.csv.gz", tasks):
        if r["panel"] == "match" and r["policy"] in audit.BOTS:
            yield "phase4_match", NAMES.get(r["policy"], r["policy"]), r["regime"], r["rival"], r["seat"], r["seed"], r["pnl_sub"], r["y"], r["int_q2"], r["max_dd"]


def check4():
    audit.local()                                                       # manifest, completeness and safety
    stored, _, inputs = check4_report.load(Path("runs/check4/v1"), "develop")
    for n in inputs["focals"]:
        t = check4_stats.table(stored, n)
        for p in check4_stats.MAIN:
            for g in t[p].values():
                for k, c in g.items():
                    r = c["row"]
                    rival = k[2] if p == check4_stats.CORE else ""
                    yield f"check4_{p}", NAMES[n], r["regime"], rival, r["seat"], r["seed"], r["pnl_sub"], "" if c["y"] is None else c["y"], r["int_q2"], r["max_dd"]


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("phase4", phase4()), ("check4", check4())):        # the seed inventory expects a study's seeds in files named after it
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(COLUMNS)
        w.writerows(sorted(rows))
        f = OUT / f"{name}_rows.csv.gz"
        f.write_bytes(gzip.compress(buf.getvalue().encode(), 9, mtime=0))
        print(f, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest())
