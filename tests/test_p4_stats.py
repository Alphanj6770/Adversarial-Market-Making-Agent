"""Phase 4 statistics by hand: pairing, seed clusters, tails, gates and match accounting."""
import math

import pytest

from aegismm.evaluation import p4_stats as st
from aegismm.evaluation.attribution import CLASSES

SAFE = {k: 0 for k in st.SAFETY}


def row(policy="a", seed=1, regime="r1", pnl=0.0, panel="x", **kw):
    r = {"panel": panel, "cell": regime, "regime": regime, "seed": seed, "perturb": "none", "seat": 0, "policy": policy, "bot": policy,
         "lineup": policy, "lat": "", "in_support": None, "pnl": pnl, "pnl_sub": round(pnl * 100), "scorable": True, "fills": 10, "lots": 10,
         "fees": 1.0, "rms": 1.0, "max_q": 2, "max_q_event": 2, "max_dd": 1.0, "uptime": 0.8, "one_sided": 0.1, "hard": 0, "gate": 0, "viol": 0,
         "integrity": 0, "halted": 0, "nonfinite": 0, "clean": True, "conserved": True, "checks": 5, "orders": 20, "cancels": 5, "snapshots": 0,
         "rejects": 0, "unliquidated": 0, "stress_adj": 0.0, "width_sum": 30.0, "two_sided": 10, "decisions": 12, "int_q2": 4.0,
         "f_edge": pnl, "f_reval": 0.0, "f_liq": 0.0, "pub_edge": 1.0, "pub_edge_lots": 10}
    for h in ("0.25", "1", "5"):
        r[f"pm{h}"], r[f"pm{h}_lots"] = 1.0, 10
    for c in CLASSES:
        r[f"fills_{c}"] = r[f"lots_{c}"] = 10 if c == "noise" else 0
        r[f"edge_{c}"] = pnl if c == "noise" else 0.0
        for h in ("0.25", "1", "5"):
            r[f"m{h}_{c}"], r[f"m{h}_lots_{c}"] = 0.0, 10 if c == "noise" else 0
    return {**r, **kw}


def test_seed_is_the_unit_not_the_episode():
    """Seven perfectly dependent regimes must not shrink the interval by sqrt(7)."""
    d = [3.0, -1.0, 2.0, 5.0, -2.0, 4.0]
    one = [row(p, s, "r0", d[s] if p == "a" else 0.0) for s in range(6) for p in "ab"]
    seven = [row(p, s, f"r{g}", d[s] if p == "a" else 0.0) for s in range(6) for g in range(7) for p in "ab"]
    x, y = st.contrast(one, "a", "b"), st.contrast(seven, "a", "b")
    assert (x["mean"], x["lo"], x["hi"], x["sd_paired"]) == pytest.approx((y["mean"], y["lo"], y["hi"], y["sd_paired"]))
    assert x["mean"] == pytest.approx(11 / 6) and y["n_seeds"] == 6


def test_pairing_refuses_missing_and_duplicate_cells():
    a, b = [row("a", s) for s in (1, 2)], [row("b", s) for s in (1, 2)]
    assert st.paired(a, b) == {1: 0.0, 2: 0.0}
    with pytest.raises(ValueError):
        st.paired(a, b[:1])
    with pytest.raises(ValueError):
        st.paired(a + a[:1], b)
    with pytest.raises(ValueError):
        st.paired(a + [row("a", 1, "r2")], b + [row("b", 1, "r2")])           # unequal cells per seed


def test_bootstrap_is_fixed_and_directional():
    x = st.boot_ci([1.0, 1.0, 1.0])
    assert (x["lo"], x["hi"], x["effect"]) == (1.0, 1.0, None) and x["p"] == pytest.approx(1 / 10001)
    y = st.boot_ci([-2.0, -3.0, -1.0, -2.5, -1.5])
    assert y["hi"] < 0 and y == st.boot_ci([-2.0, -3.0, -1.0, -2.5, -1.5])
    z = st.boot_ci([-2.0, 2.0, -1.0, 1.0])
    assert z["lo"] < 0 < z["hi"] and z["p"] > 0.5
    wide = st.boot_ci([float(v) for v in range(10)], level=0.975)
    narrow = st.boot_ci([float(v) for v in range(10)])
    assert wide["lo"] < narrow["lo"] and wide["hi"] > narrow["hi"]


def test_empirical_coverage_of_the_seed_interval():
    import random
    r, hit = random.Random(5), 0
    for _ in range(200):
        x = [r.gauss(1.0, 5.0) for _ in range(60)]
        c = st.boot_ci(x, 400)
        hit += c["lo"] <= 1.0 <= c["hi"]
    assert 0.89 <= hit / 200 <= 0.985


def test_ratios_have_denominators_or_are_missing():
    s = st.summary([row(pnl=2.0), row(pnl=4.0, seed=2)])
    assert s["by_class"]["informed"]["edge_lot"] is None and s["by_class"]["noise"]["edge_lot"] == pytest.approx(6 / 20)
    assert s["width"] == 3.0 and s["messages"] == 25 and s["messages_per_fill"] == 2.5 and s["J"] == pytest.approx(3 - 2 - 0.1)
    n = st.summary([row(fills=0, lots=0, pub_edge_lots=0, pub_edge=0.0, two_sided=0, width_sum=0.0, **{f"{k}_{c}": 0 for k in ("lots", "fills") for c in CLASSES})])
    assert n["messages_per_fill"] is None and n["width"] is None and n["by_class"]["noise"]["share"] is None


def test_undefined_ratio_in_a_resample_is_reported_not_imputed():
    a = [row("a", s, lots_informed=int(s == 1), edge_informed=-1.0 * (s == 1)) for s in range(5)]
    b = [row("b", s, lots_informed=1, edge_informed=-2.0) for s in range(5)]
    fn = lambda rs: st.ratio(sum(r["edge_informed"] for r in rs), sum(r["lots_informed"] for r in rs))
    d = st.boot_metric_diff(a, b, fn, 200)
    assert d["diff"] == pytest.approx(1.0) and d["lo"] is None and d["undefined_draws"] > 0


def test_sample_size_matches_the_plan():
    assert st.sample_size(10.0) == 196 and st.sample_size(0.1) == 100 and st.sample_size(20.0) == 784
    for bad in (float("nan"), -1.0):
        with pytest.raises(ValueError):
            st.sample_size(bad)


def match_rows(pnls, pol=("a", "b"), regime="balanced"):
    """pnls: {(seed, seat of a): (a's pnl, b's pnl)}"""
    out = []
    for (s, seat), (x, y) in pnls.items():
        line = "|".join(pol if seat == 0 else pol[::-1])
        out += [row(pol[0], s, regime, x, "match", seat=seat, lineup=line), row(pol[1], s, regime, y, "match", seat=1 - seat, lineup=line)]
    return out


def test_head_to_head_is_exact_seat_balanced_and_seed_clustered():
    r = match_rows({(1, 0): (2.0, 1.0), (1, 1): (1.0, 1.0), (2, 0): (0.0, 1.0), (2, 1): (5.0, 1.0)})
    m = st.match_pairs(r)
    h = st.head_to_head(m, "a", "b")
    assert (h["win"], h["tie"], h["loss"], h["score"], h["n_seeds"]) == (2, 1, 1, 0.625, 2)
    assert h["own"] == 2.0 and h["mean"] == pytest.approx(1.0) and h["seat_gap"] == pytest.approx(0.0 - 2.0)
    assert st.head_to_head(m, "b", "a")["mean"] == pytest.approx(-1.0)
    with pytest.raises(ValueError):
        st.head_to_head(st.match_pairs(r[:2]), "a", "b")                       # one seat only


def test_match_needs_both_seats():
    with pytest.raises(ValueError):
        st.match_pairs(match_rows({(1, 0): (2.0, 1.0)})[:1])


def test_payoff_and_rankings_can_disagree():
    U = {"a": {"a": 1, "b": 5, "c": 5}, "b": {"a": 4, "b": 1, "c": 9}, "c": {"a": 4, "b": 8.5, "c": 0}}
    h = {(i, j): {"mean": U[i][j] - U[j][i], "score": float(U[i][j] > U[j][i])} for i in U for j in U if i != j}
    r = {x["policy"]: x for x in st.ranking(h, list(U), U)}
    assert r["b"]["rank_mean_wealth"] == 1 and r["a"]["rank_points"] == 1      # richer is not the same as winning


def gate(delta=3.0, **kw):
    n = 30
    base = [row("inc", s, g, 10.0 + (s % 3) * 0.1) for s in range(n) for g in ("r1", "r2")]
    cand = [row("c", s, g, 10.0 + delta + (s % 5) * 0.1, **kw) for s in range(n) for g in ("r1", "r2")]
    h = {"c": {"own": 5.0, "win_frac": 0.6}, "inc": {"own": 5.0, "win_frac": 0.6}}
    return base + cand, h


def test_gate_passes_only_when_every_clause_holds():
    r, h = gate()
    assert st.gate(r, r, "c", "inc", h, 300.0, match_unsafe=SAFE)["pass"]
    cases = [(dict(delta=1.0), {}, 300.0, "randomized_gain"), (dict(rms=1.3), {}, 300.0, "inventory_randomized"),
             (dict(uptime=0.7), {}, 300.0, "uptime_nominal"), (dict(lots=8), {}, 300.0, "volume_randomized"),
             (dict(hard=1), {}, 300.0, "zero_safety_failures"), (dict(clean=False), {}, 300.0, "zero_safety_failures"),
             (dict(checks=0), {}, 300.0, "zero_safety_failures"),
             ({}, {}, 1200.0, "decision_p99"), ({}, {"own": -1.0}, 300.0, "common_rival_wealth"),
             ({}, {"win_frac": 0.5}, 300.0, "common_rival_wins")]
    for kw, hh, p99, want in cases:
        r, h = gate(**kw)
        h["c"].update(hh)
        g = st.gate(r, r, "c", "inc", h, p99, match_unsafe=SAFE)
        assert not g["pass"] and want in g["failed"], (kw, hh, g["failed"])


def test_a_safety_failure_in_a_match_fails_the_gate():
    r, h = gate()
    g = st.gate(r, r, "c", "inc", h, 300.0, match_unsafe={**SAFE, "viol": 1})
    assert g["failed"] == ["zero_safety_failures"] and g["unsafe"]["matches"]["viol"] == 1


def test_an_episode_without_a_score_fails_the_gate_instead_of_crashing():
    r, h = gate()
    i = next(i for i, x in enumerate(r) if x["policy"] == "c")
    r[i] = {**r[i], "pnl": float("nan"), "scorable": False, "f_edge": None, "f_reval": None, "f_liq": None}
    g = st.gate(r, r, "c", "inc", h, 300.0, match_unsafe=SAFE)
    assert g["failed"] == ["zero_safety_failures", "interval_above_zero"] and g["unsafe"]["nominal"]["unscorable"] == 1   # no interval on incomplete pairs
    assert g["randomized"]["mean"] == g["randomized"]["mean"] and g["randomized"]["n_seeds"] == 30


def test_an_unscorable_match_is_dropped_with_its_seat_swapped_twin():
    ms = match_rows({(s, k): (2.0, 1.0) for s in (1, 2, 3) for k in (0, 1)})
    n = len(st.match_pairs(ms))
    bad = [dict(x) for x in ms]
    bad[0]["pnl"] = float("nan")
    left = st.match_pairs(bad)
    assert len(left) == n - 2
    assert st.head_to_head(left, "a", "b")["matches"] == 4                     # seats are still balanced


def test_a_large_mean_with_a_bad_tail_is_rejected():
    r, h = gate(delta=30.0)
    for x in r:
        if x["policy"] == "c" and x["seed"] == 0:
            x["pnl"] = -60.0
    g = st.gate(r, r, "c", "inc", h, 300.0, match_unsafe=SAFE)
    assert g["randomized"]["mean"] > 20 and "tail_randomized" in g["failed"] and not g["pass"]


def test_independent_recomputation_of_the_interval():
    """Same estimator written without the module: whole-seed resampling of seed means with the declared generator."""
    import random
    x = [1.0, 4.0, -2.0, 3.5, 0.5, 2.0, 7.0, -1.0]
    rng = random.Random(495001)
    sims = sorted(sum(rng.choices(x, k=8)) / 8 for _ in range(10_000))
    h = lambda q: sims[math.floor(q * 9999)] + (q * 9999 - math.floor(q * 9999)) * (sims[math.ceil(q * 9999)] - sims[math.floor(q * 9999)])
    c = st.boot_ci(x)
    assert c["lo"] == pytest.approx(h(0.025), abs=1e-9) and c["hi"] == pytest.approx(h(0.975), abs=1e-9)
