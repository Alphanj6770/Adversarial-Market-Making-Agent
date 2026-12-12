"""CHECK 2, item S01: where the bad episodes and the lost matches come from. Reads only published Phase 4 rows, runs no
episode and opens no seed. Descriptive: these rows were examined before, so nothing here can promote a strategy.

    PYTHONPATH=src python scripts/check2_diagnostics.py
"""
import math
from pathlib import Path

from aegismm.evaluation import p4_stats as st
from aegismm.evaluation.phase4 import load_rows
from aegismm.sim.scenarios import TUNE_REGIMES

D = Path(__file__).resolve().parents[1] / "results/phase4/main"


def mean(rows, k):
    return math.fsum(abs(r[k]) if k == "final_inv" else r[k] for r in rows) / len(rows)


def ci(d, v="mean"):
    return f"{d[v]:+.1f} [{d['lo']:+.1f}, {d['hi']:+.1f}]"


def tails(rows):
    cols = ("pnl", "f_edge", "f_reval", "f_liq", "max_q_event", "rms", "final_inv")
    for tag in ("rand", "nom"):
        x = st.select(rows, panel=f"validate_b_{tag}")
        print(f"\n{tag}: worst 5 % of episodes against the rest\n{'policy':9s} part  n   " + " ".join(f"{c:>11s}" for c in cols))
        for n in ("s5h", "p4", "s4_tuned"):
            r = sorted(st.select(x, policy=n), key=lambda r: r["pnl"])
            k = math.ceil(0.05 * len(r))
            for part, q in (("tail", r[:k]), ("rest", r[k:])):
                print(f"{n:9s} {part} {len(q):4d} " + " ".join(f"{mean(q, c):11.2f}" for c in cols))
        for n in ("p4", "s4_tuned"):
            print(f"ES5 difference {n} - s5h {ci(st.boot_metric_diff(st.select(x, policy=n), st.select(x, policy='s5h'), st.es5_of), 'diff')}")
        for g in TUNE_REGIMES:
            print(f"  P&L difference p4 - s5h in {g:15s} {ci(st.contrast(st.select(x, regime=g), 'p4', 's5h'))}")


def duels(rows):
    print("\nmatches by market type: points, own P&L, rival P&L, margin")
    ms = st.match_pairs(st.select(rows, panel="match"))
    for me, opp in (("s5h", "tight"), ("s5h", "improver"), ("s5h", "refill"), ("p4", "s5h")):
        for g in sorted({m["regime"] for m in ms}):
            h = st.head_to_head([m for m in ms if m["regime"] == g], me, opp)
            print(f"{me:4s} {opp:9s} {g:15s} {h['score']:.2f} {h['own']:7.1f} {h['theirs']:7.1f} {ci(h)}")


if __name__ == "__main__":
    tails(load_rows(D / "validate_b/episodes.csv.gz"))
    duels(load_rows(D / "evaluate/match.csv.gz"))
