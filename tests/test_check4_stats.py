"""Rows, statistics and decision rules of CHECK 4, against hand examples and brute force."""
import copy
import dataclasses
import itertools
import math
import random
import subprocess
import sys
from collections import Counter

import pytest

from aegismm.evaluation import attribution as att, check4_report as rep, check4_stats as st, flow_sweep as fs
from aegismm.evaluation.check3_rows import Cell as OldCell
from aegismm.evaluation.check3_stats import Incomplete
from aegismm.evaluation.check4_rows import COUNTS, NUMBERS, TEXT, TRUE, ZERO, as_cell, cells_of, check_rows, problem_of
from aegismm.evaluation.check4_stages import diagnostic, panel
from aegismm.evaluation.metrics import worst_tail_mean
from aegismm.evaluation.p4_run import latency, perturbation
from aegismm.quant.tail import fractional_es
from aegismm.sim.scenarios import build_plan
from c4_helpers import FOCALS, GAIN, SETUP, cell, economy, row

CFG = SETUP.cfg


# ====================================================================== rows
def test_a_sound_row_passes():
    assert problem_of(row(cell(), 0)) is None and problem_of(row(cell(), 1, -250)) is None


@pytest.mark.parametrize("edit", [
    {"hard": 0.9}, {"hard": 1}, {"hard": True}, {"hard": -1}, {"clean": "False"}, {"clean": 1}, {"clean": False}, {"checks": True}, {"checks": 0}, {"checks": 10.0}, {"lots": -12},
    {"uptime": 1.5}, {"uptime": -0.1}, {"uptime": math.nan}, {"pnl": 9999}, {"pnl": 10.004}, {"pnl_sub": 1000.0}, {"pnl_sub": True}, {"pnl_sub": None}, {"scorable": False}, {"conserved": None},
    {"fees": 9.0}, {"fees": -10.0}, {"fees": 20.0}, {"fills": 99}, {"taker_fills": 1}, {"nonfinite": 1}, {"bad_rejects": 2}, {"rms": 11.0}, {"rms": math.inf}, {"max_q_event": 11},
    {"max_q_event": 3}, {"f_reval": 3.0}, {"int_q2": 1e6}, {"t_gt5": 2.0}, {"raced_after": 101}, {"orders": 99}, {"cancels": 201}, {"final_inv": 1}, {"unliquidated": 1}, {"seed": "1"},
    {"seat": False}, {"flow": None}, {"decisions": 0}, {"one_sided": 0.4}, {"active_after_drain": 1}])
def test_every_wrong_type_or_impossible_value_is_refused(edit):
    r = {**row(cell(), 0), **edit}
    assert problem_of(r) is not None
    c = cell()
    other = c._replace(bots=c.bots[::-1])
    rows = [r, row(c, 1), row(other, 0), row(other, 1)]
    assert check_rows(rows, [c, other], FOCALS)


@pytest.mark.parametrize("key", (*TEXT, *TRUE, *COUNTS, *NUMBERS, "seed", "seat", "pnl_sub", "final_inv"))
def test_every_field_is_required(key):
    r = row(cell(), 0)
    del r[key]
    assert problem_of(r) == f"{key} is missing"


def test_a_negative_count_cannot_offset_another_failure():
    c = cell("c4_nominal", bots=("C",))
    d = c._replace(seed=2)
    assert len(check_rows([row(c, 0, hard=1), row(d, 0, hard=-1)], [c, d], FOCALS)) == 4                     # both rows, and both seats are then missing


def test_legacy_reader_is_still_what_the_probe_describes():
    """The CHECK 3 reader is history and stays as it was; only CHECK 4 decisions use the strict one."""
    sys.path.insert(0, "scripts")
    import check4_probe
    assert all(v["passes_legacy_checks"] for v in check4_probe.row_cases().values())


def whole(cells, pnl=lambda c, i: 1000 * (i + 1)):
    return [row(c, i, pnl(c, i)) for c in cells for i in range(len(c.bots))]


def pair(**kw):
    c = cell(**kw)
    return [c, c._replace(bots=c.bots[::-1])]


def test_complete_evidence_passes_and_each_gap_is_named():
    cells = pair() + [cell("c4_nominal", bots=("C",))]
    rows = whole(cells)
    assert check_rows(rows, cells, FOCALS) == []
    assert check_rows([], cells, FOCALS) and check_rows(rows, [], FOCALS) and check_rows([], [], FOCALS)
    assert any("seats" in p for p in check_rows(rows[1:], cells, FOCALS))                                    # a player is missing
    assert any("seats" in p for p in check_rows(rows + rows[:1], cells, FOCALS))                             # a player twice
    assert any("no expected task" in p for p in check_rows(rows + whole([cell(seed=2)]), cells, FOCALS))
    assert any("twin" in p for p in check_rows(whole(cells[1:]), cells[1:], FOCALS))                         # a dropped reversal
    assert any("duplicate" in p for p in check_rows(rows, cells + cells[:1], FOCALS))
    swapped = copy.deepcopy(rows)
    for k in ("bot", "policy"):
        swapped[0][k], swapped[1][k] = swapped[1][k], swapped[0][k]
    assert any("seats" in p for p in check_rows(swapped, cells, FOCALS))
    mixed = copy.deepcopy(rows)
    mixed[0]["rec_digest"] = mixed[0]["digest"] + "0" * 48
    assert any("different episodes" in p for p in check_rows(mixed, cells, FOCALS))
    other = copy.deepcopy(rows)
    for r in other[:2]:
        r["plan"] = "another"
    assert any("exogenous plans" in p for p in check_rows(other, cells, FOCALS))
    moved = copy.deepcopy(rows)
    moved[4]["panel"] = "c4_stress"
    assert any("identity" in p for p in check_rows(moved, cells, FOCALS))
    assert any("no single focal" in p for p in check_rows(whole(pair(bots=("C", "H"))), pair(bots=("C", "H")), FOCALS))


def test_self_play_must_be_symmetric_only_where_latency_is_equal():
    cells = pair(bots=("H", "opp_h"))
    even, odd = whole(cells, lambda c, i: 1000 + i), whole(cells, lambda c, i: 1000 + i + (c.bots[0] == "H"))
    assert check_rows(even, cells, FOCALS) == [] and any("not symmetric" in p for p in check_rows(odd, cells, FOCALS))
    cells = pair(panel="c4_comp_stress", regime="thin", bots=("H", "opp_h"), perturb="stress", lat=(("H", "slow_feed"),))
    assert check_rows(whole(cells, lambda c, i: 1000 + i + (c.bots[0] == "H")), cells, FOCALS) == []


# ====================================================================== panels and identities
def test_panel_sizes_and_flow_identity():
    dev = panel(list(FOCALS), range(911001, 911033))
    assert len(dev) == len(set(dev)) == 11_904 and len(panel(["H", "C", "A", "B"], range(32))) == 7_936 and len(panel(["H", "C"], range(32))) == 3_968
    fin = panel(("MP", "H"), range(912001, 912161), True)
    cells = [as_cell(t) for t in fin]
    assert len(fin) == len({c.id for c in cells}) == 20_480 and sum(len(c.bots) for c in cells) == 35_840
    old = {OldCell(t.panel, t.regime, t.seed, t.bots, t.perturb, t.lat).key for t in fin}
    assert len(fin) - len(old) == 320                                                                         # what the CHECK 3 key would have lost
    assert cells_of([list(c) for c in cells]) == cells
    one = panel(("H",), [1], True)
    assert Counter(t.panel for t in one) == {"c4_core": 32, "c4_nominal": 7, "c4_stress": 7, "c4_comp_stress": 16, "c4_flow": 2}
    assert all(t.lat == (("H", "slow_feed" if t.regime == "thin" else "slow_cancel"),) and t.perturb == "stress" for t in one if t.panel == "c4_comp_stress")
    assert len(diagnostic("d1", ["H", "C", "M", "MP"], range(16))) == 768 and len(diagnostic("d2", ["H", "C", "M", "MP"], range(16))) == 256


def test_latencies_are_the_declared_ones():
    base, slow, feed = CFG.latency, latency(CFG, "slow_cancel"), latency(CFG, "slow_feed")
    assert (base.submit_ms, base.cancel_ms, base.book_ms, base.trade_ms) == (2, 2, 5, 5)
    assert slow == dataclasses.replace(base, cancel_ms=302.0) and feed == dataclasses.replace(base, book_ms=25.0, trade_ms=25.0)
    assert {s["extra_cancel_ms"] for s in build_plan("thin", 1, CFG.sim).segments} == {800.0} and {s["extra_cancel_ms"] for s in build_plan("trend", 1, CFG.sim).segments} == {0.0}


def _flow_plan(name, seed):
    t = next(t for t in diagnostic("d1", ["H"], [seed]) if t.flow == name) if name in ("pi20", "thin_book") else None
    c = fs.CELLS[name]
    return fs.transform(c, seed, build_plan("balanced", seed, CFG.sim, perturbation(t) if t else None))


def test_flow_pairs_share_their_attempts_and_nest_the_informed_ones():
    a, b = _flow_plan("pi20", 410005), _flow_plan("pi50", 410005)
    times = lambda p: sorted([x[0] for x in p.noise] + [x[0] for x in p.informed])
    assert times(a) == times(b) and {x[0] for x in a.informed} < {x[0] for x in b.informed} and a.F == b.F and a.makers == b.makers


def test_d1_changes_only_the_background_size():
    a, b = _flow_plan("pi20", 410005), _flow_plan("thin_book", 410005)
    da, db = dataclasses.asdict(a), dataclasses.asdict(b)
    assert [k for k in da if da[k] != db[k]] == ["segments"]
    diff = {k for x, y in zip(a.segments, b.segments) for k in x if x[k] != y[k]}
    assert diff == {"bg_size"} and (a.segments[0]["bg_size"], b.segments[0]["bg_size"]) == (5, 2)


# ====================================================================== tails and bootstrap
def test_the_two_tail_conventions_on_21_episodes():
    xs = [-10.0, -4.0] + [float(i) for i in range(1, 20)]
    assert st.es_count(xs) == -7 and fractional_es(xs, 0.05) == pytest.approx(-10.2 / 1.05)


def test_the_count_convention_is_the_one_of_phase_4():
    r = random.Random(1)
    for n in (1, 7, 19, 20, 21, 224, 280, 512, 1024, 1120, 2560, 5120):
        xs = [r.gauss(0, 10) for _ in range(n)]
        assert st.es_count(xs) == pytest.approx(worst_tail_mean(xs)[0], abs=1e-12) and st.tail_count(n) == worst_tail_mean(xs)[1]


@pytest.mark.parametrize("seeds,m", ((7, 3), (5, 8), (3, 1), (2, 40)))
def test_bootstrap_tail_equals_expanding_the_drawn_seeds(seeds, m):
    r = random.Random(seeds)
    groups = [[float(r.randint(-5, 5)) for _ in range(m)] for _ in range(seeds)]                              # many ties
    d = st.Draws(seeds, 11, 60)
    for frac in (False, True):
        got = d.es(groups, frac)
        for p, g in zip(d.picks, got):
            xs = [x for i in p for x in groups[i]]
            want = (fractional_es(xs, 0.05) if 0.05 * len(xs) >= 1 else min(xs)) if frac else st.es_count(xs)
            assert g == pytest.approx(want, abs=1e-12)


def test_draws_are_common_whole_seed_and_reproducible():
    a, b = st.Draws(6, 913001, 50), st.Draws(6, 913001, 50)
    assert a.picks == b.picks != st.Draws(6, 913002, 50).picks and a.linear([1.0] * 6) == [1.0] * 50
    assert all(max(w) >= 1 and sum(w) == 6 for w in a.weights()) and any(max(w) > 1 for w in a.weights())
    with pytest.raises(Incomplete):
        st.Draws(1, 1)
    with pytest.raises(Incomplete):
        a.linear([1.0] * 5)
    with pytest.raises(Incomplete):
        a.es([[1.0]] * 5 + [[1.0, 2.0]])
    assert st.stream(913001, "d1") != st.stream(913001, "d2") and st.stream(913001, "d1") == st.stream(913001, "d1")


def test_interval_bounds_are_the_declared_quantiles():
    i = st.interval(5.0, [float(x) for x in range(101)])
    assert (i["lo"], i["hi"], i["lo_one_sided"]) == (2.5, 97.5, 5.0)


# ====================================================================== comparison
def measure(seeds=(1, 2, 3, 4), gain=GAIN, focal="C", confirm=True, edit=lambda r: r):
    rows = [r for t in panel((focal, "H"), seeds, confirm) for r in economy(t, gain, edit)]
    return rows, st.compare(st.table(rows, focal), st.table(rows, "H"), list(seeds), st.Draws(len(seeds), 5, 100), confirm)


def test_a_constant_gain_is_measured_exactly_with_the_right_sign():
    rows, m = measure()
    for p in (*st.MAIN, st.COMP):
        assert m[p]["d_own"]["est"] == pytest.approx(3) and m[p]["d_own"]["lo"] == pytest.approx(3) and m[p]["d_es"]["est"] == pytest.approx(3) and m[p]["d_rms"]["est"] == 0
    assert m["core"]["d_margin"]["est"] == pytest.approx(3) and m["ex_trend"]["d_own"]["est"] == pytest.approx(3) and m["core"]["d_points"]["est"] >= 0
    assert m["flow"]["pi50"]["est"] == pytest.approx(3) and m["flow"]["interaction"]["est"] == pytest.approx(0) and m["core"]["episodes"] == 128 and m["stress"]["episodes"] == 28


def test_points_and_weak_points_against_a_plain_recount():
    rows, m = measure()
    by = {}
    for r in rows:
        if r["panel"] == "c4_core":
            by.setdefault(r["task"], []).append(r)
    won = {n: {"all": [], "weak": []} for n in "CH"}
    for rs in by.values():
        me = next(r for r in rs if r["policy"] in ("C", "H"))
        it = next(r for r in rs if r is not me)
        w = 1.0 if me["pnl_sub"] > it["pnl_sub"] else 0.5 if me["pnl_sub"] == it["pnl_sub"] else 0.0
        won[me["policy"]]["all"].append(w)
        if me["regime"] in ("thin", "queue_pressure"):
            won[me["policy"]]["weak"].append(w)
    avg = lambda xs: sum(xs) / len(xs)
    assert m["core"]["d_points"]["est"] == pytest.approx(avg(won["C"]["all"]) - avg(won["H"]["all"])) and m["weak"]["d_points"]["est"] == pytest.approx(avg(won["C"]["weak"]) - avg(won["H"]["weak"]))


def test_a_tie_in_subticks_is_half_a_point_and_one_subtick_is_a_win():
    assert [st.score({"x": x, "y": 100}) for x in (99, 100, 101)] == [0.0, 0.5, 1.0]


def test_missing_cells_are_never_joined_away():
    rows, _ = measure()
    a, b = st.table(rows, "C"), st.table(rows, "H")
    for panel_, s in (("core", 2), ("stress", 1), ("flow", 3)):
        c = copy.deepcopy(a)
        c[panel_][s].pop(next(iter(c[panel_][s])))
        with pytest.raises(Incomplete):
            st.compare(c, b, [1, 2, 3, 4], st.Draws(4, 5, 10), True)
    with pytest.raises(Incomplete):
        st.compare(a, b, [1, 2, 3, 4, 5], st.Draws(5, 5, 10), True)
    with pytest.raises(Incomplete):
        st.compare({k: v for k, v in a.items() if k != "flow"}, b, [1, 2, 3, 4], st.Draws(4, 5, 10), True)
    with pytest.raises(Incomplete):
        st.table(rows + [dict(r) for r in rows[:2]], "C")


# ====================================================================== rules
GOOD_RUN = {"p99_us": 400.0, "sample_s": 9.0, "replay": True}


def passing():
    x = lambda v: {"est": v, "lo": v - 1e-6, "hi": v + 1, "lo_one_sided": v}
    p = lambda **kw: {"own": 100.0, "own_inc": 90.0, "es": -30.0, "es_inc": -30.0, "d_es": x(0.0), "rms": 2.0, "rms_inc": 2.0, "d_rms": x(0.0), "uptime": 0.7, "uptime_inc": 0.7, "lots": 100.0, "lots_inc": 100.0,
                      "d_own": x(5.0), **kw}
    return {"core": p(d_margin=x(3.0), d_points=x(0.03)), "nominal": p(), "stress": p(), "comp_stress": p(d_points=x(0.0)), "weak": {"d_points": x(0.0)}, "ex_trend": {"d_own": x(1.0)},
            "flow": {"pi20": x(0.0), "pi50": x(0.0), "interaction": x(0.0)}}


def test_the_reference_case_passes_everything():
    assert st.failed(st.clauses(passing(), GOOD_RUN, {"vs_c": 100, "vs_c_seeds": 10, "vs_m": 50, "vs_m_seeds": 5}, True)) == []
    assert len(st.clauses(passing(), GOOD_RUN, None, True)) == 40 and len(st.clauses(passing(), GOOD_RUN)) == 34


EPS = 1e-9
EDGES = [(p, k, sub, limit, bad, f"{p}: {name}") for p in ("core", "nominal", "stress") for k, sub, limit, bad, name in (
    ("es", None, -200.0, -EPS, "ES5"), ("d_es", "est", -5.0, -EPS, "ES5 change"), ("rms", None, 3.0, EPS, "RMS inventory"), ("d_rms", "est", 0.25, EPS, "RMS inventory change"),
    ("lots", None, 90.0, -1e-6, "lots relative to H"), ("uptime", None, 0.63, -EPS, "uptime"))]
EDGES += [(p, "d_own", "est", -2.0, -EPS, f"{p}: profit change") for p in ("nominal", "stress")]
EDGES += [("core", "d_own", "est", 2.0, -EPS, "core: profit change"), ("core", "d_margin", "est", -2.0, -EPS, "core: margin change"), ("core", "d_points", "est", -0.02, -EPS, "core: points change"),
          ("weak", "d_points", "est", -0.02, -EPS, "weak markets: points change"), ("ex_trend", "d_own", "est", 0.0, -EPS, "core without trend: profit change"),
          ("comp_stress", "d_own", "est", -5.0, -EPS, "competition stress: profit change"), ("comp_stress", "d_points", "est", -0.05, -EPS, "competition stress: points change"),
          ("flow", "pi50", "est", -5.0, -EPS, "flow pi50: profit change"), ("flow", "interaction", "est", -5.0, -EPS, "flow pi50 minus pi20: profit change"),
          ("core", "d_margin", "lo_one_sided", -2.0, -EPS, "core: margin change, one-sided 95 %"), ("core", "d_points", "lo_one_sided", -0.02, -EPS, "core: points change, one-sided 95 %"),
          ("weak", "d_points", "lo_one_sided", -0.02, -EPS, "weak markets: points change, one-sided 95 %")]


@pytest.mark.parametrize("panel_,key,sub,limit,step,name", EDGES)
def test_every_limit_holds_at_equality_and_fails_just_outside(panel_, key, sub, limit, step, name):
    for value, good in ((limit, True), (limit + step, False), (math.nan, False), (None, False), (True, False), ("1", False)):
        m = passing()
        if sub:
            m[panel_][key][sub] = value
        else:
            m[panel_][key] = value
        assert (name not in st.failed(st.clauses(m, GOOD_RUN, None, True))) is good, (name, value)


@pytest.mark.parametrize("panel_,key,name", [(p, "own", f"{p}: own profit") for p in st.MAIN])
def test_strict_limits_fail_at_zero(panel_, key, name):
    for v, good in ((0.0, False), (EPS, True)):
        m = passing()
        m[panel_][key] = v
        assert (name not in st.failed(st.clauses(m, GOOD_RUN, None, True))) is good
    for v, good in ((0.0, False), (EPS, True)):
        m = passing()
        m["core"]["d_own"]["lo"] = v
        assert ("core: profit change, lower 95 %" not in st.failed(st.clauses(m, GOOD_RUN, None, True))) is good


def test_uptime_is_relative_to_h_with_an_absolute_floor_and_lots_need_a_denominator():
    m = passing()
    m["core"].update(uptime=0.5, uptime_inc=0.4)
    assert "core: uptime" not in st.failed(st.clauses(m, GOOD_RUN))
    m["core"].update(uptime=0.49)
    assert "core: uptime" in st.failed(st.clauses(m, GOOD_RUN))
    m["core"].update(lots_inc=0.0)
    assert "core: lots relative to H" in st.failed(st.clauses(m, GOOD_RUN))


def test_one_of_margin_or_points_must_improve():
    name = "core: margin or points improve"
    for dm, dw, good in ((2.0, 0.0, True), (0.0, 0.02, True), (1.99, 0.0199, False), (math.nan, 0.5, False)):
        m = passing()
        m["core"]["d_margin"]["est"], m["core"]["d_points"]["est"] = dm, dw
        assert (name not in st.failed(st.clauses(m, GOOD_RUN))) is good


@pytest.mark.parametrize("run,name", [({"p99_us": 1000.1}, "decision p99, us"), ({"sample_s": 180.0}, "cold sample, s"), ({"sample_s": 0.0}, "cold sample, s"), ({"replay": False}, "replay"), ({"replay": 1}, "replay"),
                                      ({"p99_us": None}, "decision p99, us")])
def test_runtime_limits(run, name):
    assert st.failed(st.clauses(passing(), {**GOOD_RUN, **run})) == [name]
    assert st.failed(st.clauses(passing(), {**GOOD_RUN, "p99_us": 1000.0})) == [] and len(st.failed(st.clauses(passing(), None))) == 3


@pytest.mark.parametrize("act,bad", [({"vs_c": 99, "vs_c_seeds": 10}, ["vs_c"]), ({"vs_c": 100, "vs_c_seeds": 9}, ["vs_c_seeds"]), ({"vs_c": 100, "vs_c_seeds": 10, "vs_m": 49, "vs_m_seeds": 5}, ["vs_m"]),
                                     ({"vs_c": 100, "vs_c_seeds": 10, "vs_m": 50, "vs_m_seeds": 4}, ["vs_m_seeds"]), ({"vs_c": 100, "vs_c_seeds": 10}, [])])
def test_a_wrapper_must_have_acted(act, bad):
    assert st.failed(st.clauses(passing(), GOOD_RUN, act)) == [f"activation: {k}" for k in bad]


# ====================================================================== regret
def arm(own=0.0, margin=0.0, points=0.0, es=0.0, weak=0.0, solo_es=0.0):
    e = lambda v: {"est": v}
    return {"core": {"d_own": e(own), "d_margin": e(margin), "d_points": e(points), "d_es": e(es)}, "weak": {"d_points": e(weak)}, "nominal": {"d_es": e(solo_es)}, "stress": {"d_es": e(solo_es)}}


def test_regret_by_hand():
    c = st.choose({"C": arm(own=20, margin=10, points=0.0, es=-2.5, weak=0.05), "M": arm(own=10, margin=10, points=0.05, es=0, weak=0)})
    assert c["utility"]["C"] == (2, 1, 0, -0.5, 1) and c["utility"]["M"] == (1, 1, 1, 0, 0)
    assert c["regret"] == {"H": 2, "C": 1, "M": 1} and c["selected"] == "M"                                  # tie on regret; M has the better worst tail
    assert st.choose({"C": arm(own=20, margin=10, points=0.0, es=0, weak=0.05), "M": arm(own=10, margin=10, points=0.05, es=0, weak=0)})["selected"] == "C"        # full tie: fixed order


def test_a_dominated_arm_and_a_small_gain_are_not_selected():
    c = st.choose({"C": arm(own=20, margin=20), "M": arm(own=10, margin=10)})
    assert c["dominated"] == ["M"] and c["selected"] == "C"
    assert st.choose({"C": arm(own=-1)})["selected"] is None and st.choose({"C": arm(own=-1)})["dominated"] == ["C"]
    assert st.choose({"C": arm(own=1.99)})["selected"] is None and st.choose({"C": arm(own=2.0)})["selected"] == "C"
    assert st.choose({})["selected"] is None


def test_regret_is_the_worst_case_over_all_linear_weights():
    r = random.Random(2)
    for _ in range(30):
        ms = {n: arm(*(r.uniform(-5, 20) for _ in range(2)), r.uniform(-.1, .1), r.uniform(-5, 5), r.uniform(-.1, .1)) for n in ("C", "M", "MP")}
        c = st.choose(ms)
        left = {n: c["utility"][n] for n in c["regret"]}
        for _ in range(200):
            w = [r.expovariate(1) for _ in range(5)]
            w = [x / sum(w) for x in w]
            s = {n: sum(a * b for a, b in zip(w, u)) for n, u in left.items()}
            assert all(max(s.values()) - s[n] <= c["regret"][n] + 1e-9 for n in left)


# ====================================================================== stage decision
def inputs(stage="develop", seeds=range(1, 13), focals=FOCALS, **kw):
    return {"stage": stage, "seeds": list(seeds), "focals": list(focals), "stat_seed": 3, "draws": 200, "runtime": {n: GOOD_RUN for n in focals}, **kw}


def stage(tasks, gain=GAIN, edit=lambda r: r):
    return [r for t in tasks for r in economy(t, gain, edit)], [as_cell(t) for t in tasks]


def test_development_selects_by_rule_and_controls_never():
    i = inputs()
    rows, cells = stage(panel(FOCALS, i["seeds"]), {**GAIN, "A": 5000})
    d = st.decide(rows, cells, i)
    assert d["pass"] and d["selected"] == "M" and d["feasible"] == ["C", "M", "MP"] and "A" not in d["choice"]["utility"] and d["arms"]["A"]["role"] == "control"
    assert "core: profit change" in d["arms"]["B"]["failed"]


def test_an_idle_wrapper_is_not_selected():
    i = inputs()
    rows, cells = stage(panel(FOCALS, i["seeds"]), edit=lambda r: {**r, "vs_c": 0, "vs_m": 0})
    d = st.decide(rows, cells, i)
    assert d["selected"] == "C" and {"activation: vs_c", "activation: vs_c_seeds"} <= set(d["arms"]["M"]["failed"])


def test_one_unsafe_rival_invalidates_the_whole_stage():
    i = inputs(seeds=range(1, 5), focals=("C", "H"))
    n = itertools.count()
    rows, cells = stage(panel(("C", "H"), i["seeds"]), edit=lambda r: {**r, "integrity": 1} if r["bot"] == "tight" and next(n) == 5 else r)
    d = st.decide(rows, cells, i)
    assert not d["pass"] and d["selected"] is None and d["problem_count"] and "arms" not in d


def test_h_below_an_absolute_floor_stops_the_study():
    i = inputs(seeds=range(1, 5), focals=("C", "H"))
    rows, cells = stage(panel(("C", "H"), i["seeds"]), edit=lambda r: {**r, "uptime": 0.4} if r["policy"] == "H" else r)
    d = st.decide(rows, cells, i)
    assert not d["pass"] and "diagnosis" in d["reason"]


def test_confirmation_judges_exactly_one_candidate():
    i = inputs("confirm", range(1, 13), ("C", "H"), candidate="C")
    rows, cells = stage(panel(("C", "H"), i["seeds"], True))
    d = st.decide(rows, cells, i)
    assert d["pass"] and d["selected"] == "C"
    assert not st.decide(rows, cells, {**i, "candidate": "M"})["pass"]
    rows, cells = stage(panel(("C", "H"), i["seeds"], True), {"C": 150})
    d = st.decide(rows, cells, i)
    assert not d["pass"] and "core: profit change" in d["arms"]["C"]["failed"]
    worse = stage(panel(("C", "H"), i["seeds"], True), edit=lambda r: {**r, "pnl_sub": r["pnl_sub"] - 900, "pnl": (r["pnl_sub"] - 900) / 100, "f_edge": r["f_edge"] - 9}
                  if r["policy"] == "C" and r["flow"] == "pi50" else r)[0]
    assert st.decide(worse, cells, i)["arms"]["C"]["failed"][:2] == ["flow pi50: profit change", "flow pi50 minus pi20: profit change"] or \
        {"flow pi50: profit change", "flow pi50 minus pi20: profit change"} <= set(st.decide(worse, cells, i)["arms"]["C"]["failed"])


def test_the_decision_needs_neither_the_simulator_nor_a_policy():
    code = ("import sys; import aegismm.evaluation.check4_report; "
            "bad = [m for m in sys.modules if m.startswith(('aegismm.sim', 'aegismm.agent.engine', 'aegismm.agent.polic', 'aegismm.evaluation.runner', 'aegismm.evaluation.p4'))]; sys.exit(str(bad) if bad else 0)")
    assert subprocess.run([sys.executable, "-c", code], env={"PYTHONPATH": "src"}, capture_output=True).returncode == 0


# ====================================================================== row-only analyses
def test_edge_split_is_the_attribution_module_one():
    for a in ((10, 5.0, 12, 9.0), (0, 0.0, 3, 1.0), (7, -2.0, 7, 4.0)):
        assert rep.split(*a) == att.volume_edge_split(*a)


def test_extra_costs_hit_both_players_in_exact_subticks():
    i = inputs(seeds=range(1, 4), focals=("C", "H"))
    rows, _ = stage(panel(("C", "H"), i["seeds"]), edit=lambda r: {**r, "orders": 260} if r["policy"] == "C" else r)
    c = rep.costs({n: st.table(rows, n) for n in ("C", "H")}, i["seeds"])
    free, dear = c["fee +0.00, message 0.00"]["values"], c["fee +0.05, message 0.05"]["values"]
    assert free["C"]["own"] - dear["C"]["own"] == pytest.approx(0.05 * 100 + 0.05 * 350) and free["H"]["own"] - dear["H"]["own"] == pytest.approx(0.05 * 100 + 0.05 * 290)
    assert free["H"]["margin"] == pytest.approx(dear["H"]["margin"]) and free["C"]["margin"] - dear["C"]["margin"] == pytest.approx(0.05 * 60)


def test_leaving_out_recomputes_the_slice():
    i = inputs(seeds=range(1, 5), focals=("C", "H"))
    boost = lambda r: {**r, "pnl_sub": r["pnl_sub"] + 4000, "pnl": (r["pnl_sub"] + 4000) / 100, "f_reval": r["f_reval"] + 40} if r["policy"] == "C" and r["regime"] == "trend" and r["seed"] == 2 else r
    rows, _ = stage(panel(("C", "H"), i["seeds"]), edit=boost)
    a, b = (st.table(rows, n)["core"] for n in ("C", "H"))
    x = rep.leave_out(a, b, i["seeds"])
    assert x["without_regime"]["trend"]["core"]["own"] == pytest.approx(3) and x["only_regime"]["trend"]["own"] == pytest.approx(13)
    assert x["without_seed_own"]["min"] == pytest.approx(3) and x["without_seed_own"]["min_without"] == 2 and x["trend_up"]["seeds"] == 4
    assert sum(v["own"] for v in x["seat"].values()) / 2 == pytest.approx(3 + 40 / 16)


def test_zero_list_is_what_the_old_safety_definition_counts():
    from aegismm.evaluation.safety import MEANING
    assert set(MEANING) - {"unscorable", "unclean", "unconserved", "unchecked"} <= set(ZERO)
