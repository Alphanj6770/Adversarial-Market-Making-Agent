"""Statistics and the decision contract of CHECK 3 against hand-made numbers and a slow reference."""
import copy
import math
import random

import pytest

from aegismm.evaluation import check3_stats as st
from aegismm.evaluation.check3_rows import check_rows, unsafe
from aegismm.evaluation.check3_stages import panel
from aegismm.quant.tail import fractional_es
from c3_helpers import as_cells, economy, rows_for

SEEDS = [1, 2, 3, 4, 5]


@pytest.fixture(scope="module")
def data():
    ts = as_cells(panel(("retain_v1", "s5h"), SEEDS, True))
    return ts, rows_for(ts, economy)


# ---------------------------------------------------------------------- matching
def test_policies_align_by_role_and_not_by_lineup(data):
    ts, rows = data
    a, b = st.cells(rows, "retain_v1"), st.cells(rows, "s5h")
    assert {k: len(v[1]) for k, v in a.items()} == {"core": 24, "nominal": 7, "stress": 7, "latency": 4, "transfer": 8}
    for p in a:
        st.aligned(a[p], b[p], SEEDS, p)
    assert ("queue_pressure", "none", "focal:slow_cancel;", "tight", 1) in a["latency"][1]
    lost = [r for r in rows if not (r["seed"] == 3 and r["policy"] == "s5h" and r["regime"] == "thin" and r["panel"] == "c3_nominal")]
    with pytest.raises(st.Incomplete):
        st.measure(lost, "retain_v1", "s5h", SEEDS, None)
    with pytest.raises(st.Incomplete):
        st.measure(rows, "retain_v1", "s5h", [*SEEDS, 6], None)
    with pytest.raises(st.Incomplete):
        st.cells(rows + [rows[0]], "retain_v1")


def test_an_improver_focal_does_not_mix_with_its_rival_role():
    rows = rows_for(as_cells(panel(("s5h", "improver"), [1])), economy)
    assert len(st.cells(rows, "improver")["core"][1]) == 16 and len(st.cells(rows, "s5h")["core"][1]) == 24
    assert check_rows(rows, as_cells(panel(("s5h", "improver"), [1]))) == []


def test_points_compare_integer_subticks():
    assert [st.points(*x) for x in ((1, 0), (5, 5), (0, 1), (10**17 + 1, 10**17))] == [1.0, 0.5, 0.0, 1.0]


# ---------------------------------------------------------------------- bootstrap
def test_weighted_resampling_equals_row_expansion(data):
    _, rows = data
    a, b = (st.cells(rows, n)["core"] for n in ("retain_v1", "s5h"))
    d = st.Draws(5, 7, 200)
    xa, xb = ([[r["own"] for r in z[s].values()] for s in SEEDS] for z in (a, b))
    quick = [u - v for u, v in zip(d.es(xa), d.es(xb))]
    slow = [fractional_es([x for i in p for x in xa[i]], .05) - fractional_es([x for i in p for x in xb[i]], .05) for p in d.picks]
    assert quick == pytest.approx(slow)
    lin = st.seed_diff(a, b, SEEDS, "margin")
    flat = lambda z, p: [r["margin"] for i in p for r in z[SEEDS[i]].values()]
    assert d.linear(lin) == pytest.approx([math.fsum(flat(a, p)) / 120 - math.fsum(flat(b, p)) / 120 for p in d.picks])


def test_small_tails_use_the_worst_observation():
    d = st.Draws(3, 1, 50)
    xs = [[1.0], [-5.0], [2.0]]
    assert d.es(xs) == [min(xs[i][0] for i in p) for p in d.picks]
    assert st.es_exact([3.0, -2.0]) == -2.0 and st.es_exact([-10.0, -4.0, *[5.0] * 28]) == pytest.approx(-8)


def test_shared_draws_are_reproducible_and_intervals_need_seeds():
    assert st.Draws(9, 5, 20).picks == st.Draws(9, 5, 20).picks != st.Draws(9, 6, 20).picks
    with pytest.raises(st.Incomplete):
        st.Draws(1, 5, 20)
    assert st.interval(1.0, [float(i) for i in range(101)]) == {"est": 1.0, "lo": 2.5, "hi": 97.5, "interval": True}


def test_measure_recovers_a_constant_advantage(data):
    _, rows = data
    m = st.measure(rows, "retain_v1", "s5h", SEEDS, st.Draws(5, 1, 300), True)
    for p in st.MAIN:
        assert (m[p]["d_own"]["est"], m[p]["d_own"]["lo"], m[p]["d_own"]["hi"]) == pytest.approx((3, 3, 3))
        assert m[p]["d_es"]["est"] == pytest.approx(3) and m[p]["episodes"] == 5 * {"core": 24}.get(p, 7)
    assert m["core"]["d_margin"]["est"] == pytest.approx(3) and m["weak"]["matches"] == 60
    assert m["core"]["win"] + m["core"]["tie"] + m["core"]["loss"] == 120
    one = st.pointwise(m)
    assert one["core"]["d_points"]["lo"] == one["core"]["d_points"]["hi"] == m["core"]["d_points"]["est"]


# ---------------------------------------------------------------------- the gate, clause by clause
def fixture():
    iv = lambda est, lo, hi: {"est": est, "lo": lo, "hi": hi, "interval": True}
    part = lambda: {"d_own": 3.0, "d_points": 0.06}
    main = lambda: {"own": 100.0, "d_own": iv(3, 1, 5), "es": -20.0, "d_es": iv(1, -2, 4), "rms": 1.5, "d_rms": iv(0, -.1, .1), "uptime": .7, "lots": 100.0, "lots_inc": 100.0}
    m = {"core": {**main(), "d_margin": iv(4, 1, 7), "d_points": iv(.06, .01, .11)}, "nominal": main(), "stress": main(), "weak": {"d_points": iv(.06, .01, .11)},
         "rivals": {r: part() for r in st.CORE_RIVALS}, "regimes": {g: part() for g in st.WEAK}, "latency": part(), "transfer": part()}
    safe = {"hard": 0, "gate": 0, "viol": 0, "unscorable": 0, "unchecked": 0}
    return {"m": m, "problems": [], "unsafe": safe, "runtime": {"p99_us": 400.0, "sample_s": 20.0, "replay": True}, "transfer": True}


def judged(f):
    f = copy.deepcopy(f)
    return st.gate(f.pop("m"), **f)


def test_the_passing_fixture_passes():
    g = judged(fixture())
    assert g["pass"] and g["failed"] == [] and len(g["clauses"]) == 47


BREAK = [("m.weak.d_points.est", .04999, "primary_weak_points"), ("m.weak.d_points.lo", 0.0, "primary_weak_points_interval"), ("m.core.own", 0.0, "core_own_profit"),
         ("m.core.d_own.lo", -2.001, "core_own_change"), ("m.core.d_margin.lo", -5.001, "core_margin_change"), ("m.core.d_points.lo", -.0501, "core_points_change"),
         *[(f"m.rivals.{r}.d_points", -.0501, f"rival_{r}_points") for r in st.CORE_RIVALS], *[(f"m.rivals.{r}.d_own", -5.001, f"rival_{r}_own") for r in st.CORE_RIVALS],
         *[(f"m.regimes.{g}.d_points", -.0501, f"regime_{g}_points") for g in st.WEAK], *[(f"m.regimes.{g}.d_own", -5.001, f"regime_{g}_own") for g in st.WEAK],
         *[(f"m.{p}.own", 0.0, f"{p}_own_profit") for p in ("nominal", "stress")], *[(f"m.{p}.d_own.lo", -2.001, f"{p}_own_change") for p in ("nominal", "stress")],
         *[x for p in st.MAIN for x in ((f"m.{p}.es", -200.1, f"{p}_tail"), (f"m.{p}.d_es.lo", -5.001, f"{p}_tail_change"), (f"m.{p}.rms", 3.001, f"{p}_rms"),
                                         (f"m.{p}.d_rms.hi", .2501, f"{p}_rms_change"), (f"m.{p}.uptime", .499, f"{p}_uptime"), (f"m.{p}.lots", 89.99, f"{p}_activity"),
                                         (f"m.{p}.lots_inc", 0.0, f"{p}_activity"))],
         *[x for p in ("latency", "transfer") for x in ((f"m.{p}.d_own", -5.001, f"{p}_own_change"), (f"m.{p}.d_points", -.0501, f"{p}_points_change"))],
         ("runtime.p99_us", 1001.0, "decision_p99_us"), ("runtime.sample_s", 180.0, "sample_seconds"), ("runtime.sample_s", 0.0, "sample_seconds"),
         ("runtime.replay", False, "offline_replay"), ("runtime.replay", None, "offline_replay"), ("unsafe.hard", 1, "safety"), ("unsafe", {}, "safety"),
         ("problems", ["lost twin"], "evidence_complete")]


def put(f, path, value):
    f = copy.deepcopy(f)
    *ks, last = path.split(".")
    at = f
    for k in ks:
        at = at[k]
    at[last] = value
    return f


@pytest.mark.parametrize("path, value, clause", BREAK)
def test_each_clause_fails_alone(path, value, clause):
    assert judged(put(fixture(), path, value))["failed"] == [clause]


def test_every_clause_was_broken_once():
    assert set(judged(fixture())["clauses"]) == {c for *_, c in BREAK}


@pytest.mark.parametrize("bad", (math.nan, math.inf, -math.inf, None, True, "3"))
def test_meaningless_numbers_fail_every_numeric_clause(bad):
    for path, _, clause in BREAK:
        if not path.startswith(("unsafe", "problems", "runtime.replay")) and not path.endswith("lots_inc"):
            assert clause in judged(put(fixture(), path, bad))["failed"], path


def test_boundaries_are_inclusive_where_the_contract_says_so():
    f = fixture()
    for path, v in (("m.weak.d_points.est", .05), ("m.core.d_own.lo", -2.0), ("m.core.d_margin.lo", -5.0), ("m.core.d_points.lo", -.05), ("m.core.es", -200.0),
                    ("m.core.d_es.lo", -5.0), ("m.core.rms", 3.0), ("m.core.d_rms.hi", .25), ("m.core.uptime", .5), ("m.core.lots", 90.0),
                    ("m.rivals.tight.d_own", -5.0), ("m.latency.d_points", -.05), ("runtime.p99_us", 1000.0), ("runtime.sample_s", 179.99)):
        f = put(f, path, v)
    assert judged(f)["pass"]


def test_missing_parts_are_failures_and_never_defaults():
    f = fixture()
    f["m"] = {}
    g = judged(f)
    assert not g["pass"] and set(g["failed"]) == set(g["clauses"]) - {"evidence_complete", "safety", "decision_p99_us", "sample_seconds", "offline_replay"}
    f = fixture()
    del f["m"]["rivals"]["improver"]
    assert judged(f)["failed"] == ["rival_improver_points", "rival_improver_own"]
    f["runtime"] = {}
    assert {"decision_p99_us", "sample_seconds", "offline_replay"} <= set(judged(f)["failed"])


# ---------------------------------------------------------------------- selection
def test_regret_example_of_the_specification():
    z = {"A": (1, .1, .7), "B": (.6, .7, .6), "C": (.2, 1, .3)}
    assert st.regret(z) == pytest.approx({"A": .9, "B": .4, "C": .8})
    assert st.dominated({**z, "D": (.5, .5, .5)}) == {"D"}
    assert st.regret({k: (v[0], v[1] / 10, v[2]) for k, v in z.items()})["A"] == pytest.approx(.09)
    r = random.Random(1)
    for _ in range(50):                                  # the vertex formula against random weights
        z = {n: tuple(r.uniform(-1, 1) for _ in range(3)) for n in "abcd"}
        for n, worst in st.regret(z).items():
            for _ in range(20):
                w = [r.random() for _ in range(3)]
                w = [x / sum(w) for x in w]
                assert max(sum(p * (a - b) for p, a, b in zip(w, z[j], z[n])) for j in z) <= worst + 1e-12


def test_rank_order_and_ties():
    arm = lambda own, margin, points, weak=.4, msgs=100: dict(own=own, margin=margin, points=points, weak_points=weak, messages=msgs)
    assert st.rank({}) == [] and st.rank({"x": arm(1, 1, 1)}) == ["x"]
    assert st.rank({"a": arm(10, 0, .5), "b": arm(9, 4, .5)}) == ["b", "a"]
    assert st.rank({"b": arm(1, 1, .5), "a": arm(1, 1, .5)}) == ["a", "b"]
    assert st.rank({"a": arm(1, 1, .5), "b": arm(1, 1, .5, msgs=90)})[0] == "b"
    assert st.rank({"a": arm(1, 1, .5), "b": arm(1, 1, .5, weak=.41, msgs=900)})[0] == "b"
    assert st.rank({"a": arm(1, 1, .5), "b": arm(0, 1, .5, weak=.9)}) == ["a"]                 # dominated


# ---------------------------------------------------------------------- precision
def test_sample_size_example_and_undefined_dispersion(data):
    assert st.sample_size(.20, .05) == 126 and st.sample_size(0.0, 2) == 0
    for bad in (math.nan, math.inf):
        with pytest.raises(st.Incomplete):
            st.sample_size(bad, 1)
    with pytest.raises(st.Incomplete):
        st.sd([1.0])
    ts, rows = data
    p = st.plan_n(rows, "retain_v1", "s5h", SEEDS, st.Draws(5, 3, 200))
    assert len(p["contrasts"]) == 12 and p["required"] == max(c["n"] for c in p["contrasts"].values())


def test_unsafe_counts_every_player(data):
    _, rows = data
    assert unsafe([]) == {} and not any(unsafe(rows).values())
    for k in ("hard", "gate", "viol", "integrity", "halted", "nonfinite", "bad_rejects"):
        assert unsafe([rows[0], {**rows[1], k: 2}])[k] == 2
    assert unsafe([{**rows[0], "scorable": False, "clean": False, "conserved": False, "checks": 0}]) | {} and \
        {k: v for k, v in unsafe([{**rows[0], "scorable": False, "clean": False, "conserved": False, "checks": 0}]).items() if v} == \
        {"unscorable": 1, "unclean": 1, "unconserved": 1, "unchecked": 1}
