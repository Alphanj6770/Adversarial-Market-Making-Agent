"""Phase 4 report blocks and their export for the frontend, on small hand-made tables."""
from pathlib import Path

import pytest

import aegismm
from aegismm import frontend_phase4 as fe
from aegismm.evaluation import p4_report as rp
from aegismm.evaluation import p4_stats as st
from aegismm.rl import p4_profile as prof
from aegismm.sim.scenarios import TUNE_REGIMES
from test_p4_stats import gate as gate_rows
from test_p4_stats import SAFE, match_rows, row

H2H = {"own": 5.0, "win_frac": 0.6}


# ---------------------------------------------------------------- gate table
def test_every_gate_clause_is_displayed_and_the_text_agrees_with_the_decision():
    r, _ = gate_rows(delta=3.0)
    for x in r:
        x["policy"] = {"c": "p4", "inc": "s5h"}[x["policy"]]
    for over in ({}, {"pnl": -300.0}, {"rms": 4.0}, {"uptime": 0.3}, {"lots": 1}, {"hard": 1}):
        rows = [{**x, **over} if x["policy"] == "p4" else x for x in r]
        g = st.gate(rows, rows, "p4", "s5h", {"p4": H2H, "s5h": H2H}, 1500.0, match_unsafe=SAFE)
        shown = fe.clause_rows(g, st.GATES)
        assert [c["id"] for c in shown] == list(g["clauses"]) and {c["id"]: c["pass"] for c in shown} == g["clauses"]
        assert all(c["label"] and c["observed"] and c["required"] for c in shown)
        for c in shown:                                                        # where both sides are single numbers, redo the comparison
            word, _, lim = c["required"].partition(" ")
            if word in ("at", "above") and "/" not in c["observed"]:
                a, b = float(c["observed"].rstrip("%")), float(lim.split()[-1].rstrip("%"))
                tol = 0.051                                                    # printed values are rounded
                ok = a <= b + tol if "most" in c["required"] else a >= b - tol
                assert ok or not c["pass"], c
                assert c["pass"] or not (a < b - tol if "most" in c["required"] else a > b + tol), c


def test_a_clause_without_a_display_rule_is_an_error():
    r, h = gate_rows()
    g = st.gate(r, r, "c", "inc", h, 300.0, match_unsafe=SAFE)
    g["clauses"]["brand_new"] = True
    with pytest.raises(KeyError):
        fe.clause_rows(g, st.GATES)


# ---------------------------------------------------------------- sentences follow the numbers
def ci(mean, lo, hi):
    return {"a": "s6r", "b": "s5h", "mean": mean, "lo": lo, "hi": hi, "level": 0.95, "n_seeds": 10}


def test_reading_and_headline_follow_the_numbers():
    assert [fe.reading(ci(*x)) for x in ((1, 0.5, 2), (-1, -2, -0.5), (1, -1, 3), (0, 0, 0))] == ["higher", "lower", "inconclusive", "inconclusive"]
    s = {"opened": False, "locked": None, "validation": {"randomized": fe.contrast(ci(1, -1, 3))}}
    h = fe.headline({"decision": {"deploy": "s5h", "retained_incumbent": True}}, [s])
    assert h["severity"] == "warn" and "S5H stays" in h["title"] and "not opened" in h["text"]
    blocked = {"question": "q", "promoted": False, "opened": True, "locked": {"randomized": fe.contrast(ci(4, 2, 6)), "clauses": [{"pass": False}]}}
    assert fe.study_verdict(blocked, blocked["locked"]["randomized"]) == "Higher P&L, but not promoted"
    s = {"opened": True, "locked": {"randomized": fe.contrast(ci(4, 2, 6))}}
    h = fe.headline({"decision": {"deploy": "s6r", "retained_incumbent": False}}, [s])
    assert h["severity"] == "ok" and h["title"] == "S6R replaces S5H" and "+4.0" in h["text"] and "not opened" not in h["text"]


def test_pareto_marks_only_undominated_points():
    p = [{"mean": 10, "rms": 1.0}, {"mean": 12, "rms": 2.0}, {"mean": 9, "rms": 1.5}, {"mean": 12, "rms": 2.0}]
    fe.pareto(p, "rms")
    assert [x["efficient_rms"] for x in p] == [True, True, False, True]          # equal points do not eliminate each other


def test_histograms_count_every_episode_including_the_edges():
    rows = [row(n, s, "r", v, rms=abs(v) / 40, max_q_event=s) for n in "ab" for s, v in enumerate((-40.0, -20.0, 0.0, 19.999, 20.0, 60.0))]
    d = fe.distributions(rows, "x", "ab")
    for b in d.values():
        assert all(sum(c) == 6 for c in b["counts"].values())
    assert d["pnl"]["bin_start"][0] == -40.0 and d["pnl"]["counts"]["a"] == [1, 1, 2, 1, 0, 1]


# ---------------------------------------------------------------- report blocks
def test_worst_case_weights_only_lower_the_mean_and_stay_a_distribution():
    rows = [row("a", s, g, 10.0 * i + s) for i, g in enumerate(TUNE_REGIMES) for s in range(3)]
    t = rp.kl_table(rows, ["a"])["a"]
    prev = t["nominal"]
    assert prev == pytest.approx(31.0)
    for e in ("0.05", "0.2"):
        w = t[e]["weights"]
        assert t[e]["worst_mean"] < prev and sum(w.values()) == pytest.approx(1.0) and min(w.values()) >= 0
        assert t[e]["worst_mean"] == pytest.approx(sum(w[g] * (10.0 * i + 1) for i, g in enumerate(TUNE_REGIMES)), abs=1e-6)
        prev = t[e]["worst_mean"]


def test_worst_case_of_a_paired_difference():
    """Seed noise common to both policies cancels, and a difference that is equal everywhere cannot be reweighted away."""
    noise = {s: 40.0 * (s % 3) for s in range(12)}
    rows = [row(n, s, g, noise[s] + 5.0 * i + (n == "a") * (2.0 if i else 2.0 - d)) for d in (0.0,) for i, g in enumerate(TUNE_REGIMES)
            for s in range(12) for n in "ab"]
    d = rp.kl_difference(rows, "a", "b")
    assert list(d) == ["0.0", "0.05", "0.2"] and all(v[k] == pytest.approx(2.0) for v in d.values() for k in ("worst_difference", "lo", "hi"))
    rows = [{**r, "pnl": r["pnl"] - 9.0 * (r["policy"] == "a" and r["regime"] == TUNE_REGIMES[0])} for r in rows]
    d = rp.kl_difference(rows, "a", "b")
    assert d["0.0"]["worst_difference"] == pytest.approx(2.0 - 9.0 / 7) and d["0.2"]["worst_difference"] < d["0.05"]["worst_difference"] < 0.2


def test_flow_effects_are_paired_by_seed_and_split_exactly():
    def cell(c, n, s, pnl, lots, edge):
        return row(n, s, "balanced", pnl, "flow", cell=c, lots=lots, lots_noise=lots, f_edge=edge, f_reval=pnl - edge, edge_noise=edge,
                   **{f"{k}_{t}": v for t in ("informed", "noise") for k, v in (("att", 50), ("sub", 40), ("hits", 10), ("market_lots", 20))})
    rows = []
    for s in range(4):
        for c, shift in (("pi0", 0.0), ("pi20", 5.0), ("pi50", 20.0)):
            rows += [cell(c, "s5h", s, 100.0 + s - shift, 80 - shift, 60.0 - shift), cell(c, "s6r", s, 90.0 + s * s - 2 * shift, 70, 50.0 - 2 * shift)]
    f = rp.flow_block(rows)
    e = f["effects"]["pi50"]
    assert e["reference_cell"] == "pi0" and e["change"]["s5h"]["mean"] == pytest.approx(-20.0) and e["change"]["s5h"]["sd_paired"] == pytest.approx(0.0)
    assert e["change_minus_s5h"]["s6r"]["mean"] == pytest.approx(-20.0) and "s5h" not in e["change_minus_s5h"]
    for x in f["edge_change_pi0_to_pi50"].values():
        assert x["volume"] + x["unit_edge"] == pytest.approx(x["total"])
    assert f["edge_change_pi0_to_pi50"]["s6r"]["volume"] == pytest.approx(0.0)   # same lots: all of it is edge per lot
    one = next(r for r in f["cells"] if (r["cell"], r["policy"]) == ("pi0", "s5h"))
    assert one["wealth_per_100_attempts"] == pytest.approx(101.5)               # 100 attempts per episode
    with pytest.raises(ValueError):
        rp.flow_block(rows[:-1])                                                # one policy is missing a seed


def test_match_block_accounts_for_every_match_and_finds_the_cycle():
    """Rock-paper-scissors among three policies: every pure choice can be beaten, so the game value needs a mixture."""
    names, rows = ("s5h", "s6r", "s4_tuned"), []
    win = {("s5h", "s6r"), ("s6r", "s4_tuned"), ("s4_tuned", "s5h")}
    for i, a in enumerate(names):
        for b in names[i:]:
            u = (2.0, 0.0) if (a, b) in win else (0.0, 2.0) if (b, a) in win else (1.0, 1.0)
            if a == b:
                rows += [row(a, s, "balanced", 1.0, "match", seat=k, lineup=f"{a}|{a}#2") for s in (1, 2) for k in (0, 1)]
            else:
                rows += match_rows({(s, seat): u for s in (1, 2) for seat in (0, 1)}, (a, b))
    c = rp.match_block(rows)
    assert len(c["head_to_head"]) == 6 and all(h["win"] + h["tie"] + h["loss"] == h["matches"] == 4 for h in c["head_to_head"])
    assert set(c["game"]["longest_best_response_cycle"]) == set(names) and c["dominated"] == []
    assert all(v == pytest.approx(1.0) for v in c["game"]["regret_of_pure"].values())
    assert all(abs(v - 1 / 3) < 0.05 for v in c["game"]["restricted_equilibrium"].values())
    assert {n: sum(v.values()) for n, v in c["unsafe"].items()} == dict.fromkeys(c["names"], 0)


def test_reproduction_forgives_the_last_digit_and_nothing_else():
    a = {"x": [1.5, {"y": 0.1 + 0.2}], "n": 3, "p": True, "s": "ab", "z": None}
    assert rp.differences(a, {"x": [1.5, {"y": 0.3}], "n": 3, "p": True, "s": "ab", "z": None}) == []
    for bad, where in (({**a, "x": [1.5, {"y": 0.3 + 1e-7}]}, ".x[1].y"), ({**a, "n": 4}, ".n"), ({**a, "n": 3.0}, ".n"), ({**a, "p": 1}, ".p"),
                       ({**a, "z": 0.0}, ".z"), ({**a, "x": [1.5]}, ".x"), ({**a, "extra": 1}, ".extra")):
        assert rp.differences(a, bad) == [where]


# ---------------------------------------------------------------- profile
def test_the_stopwatch_charges_nested_calls_once():
    class Box:
        def outer(self):
            return self.inner() + 1

        def inner(self):
            return 1
    w = prof.Watch()
    undo = [w.wrap(Box, "outer", "outer"), w.wrap(Box, "inner", "inner")]
    assert Box().outer() == 2 and w.n == {"outer": 1}
    assert Box().inner() == 1 and w.n == {"outer": 1, "inner": 1} and w.depth == 0
    for u in undo:
        u()
    Box().outer()
    assert w.n == {"outer": 1, "inner": 1}


def test_profile_groups_name_real_modules():
    src = Path(aegismm.__file__).parent
    for k, _ in prof.GROUPS:
        assert (src / k).exists(), k
