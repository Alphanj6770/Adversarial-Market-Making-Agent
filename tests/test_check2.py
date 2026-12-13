"""Regression tests of the CHECK 2 audit (docs/design-history/CHECK2_RESULTS.md), grouped by its item numbers."""
import copy
import json
import math

import pytest

from aegismm.agent.bundle import load_bundle, sha
from aegismm.agent.fillmodel import FillModel
from aegismm.config import AgentCfg, load_config
from aegismm.evaluation import p4_report
from aegismm.evaluation import p4_stats as st
from aegismm.evaluation.p4_config import check_seeds
from aegismm.sim.scenarios import TUNE_REGIMES
from rl_helpers import ROOT
from test_check1 import refused, rl_raw, s4_raw
from test_p4_stats import SAFE, gate, match_rows, row

NAN, INF = float("nan"), math.inf
LOST = {"pnl": NAN, "scorable": False, "f_edge": None, "f_reval": None, "f_liq": None}


def hit(rows, n=1, policy=None, **kw):
    """The first n rows of a policy, changed."""
    out, left = [], n
    for r in rows:
        if left and policy in (None, r["policy"]):
            r, left = {**r, **kw}, left - 1
        out.append(r)
    assert not left
    return out


def pair(seeds=4, cells=("r1", "r2")):
    return [row(p, s, g, float(s + (p == "a"))) for s in range(seeds) for g in cells for p in "ab"]


# ------------------------------------------------------------------ C22: a lost cell never disappears silently
@pytest.mark.parametrize("bad", [LOST, {"pnl": INF}, {"pnl": -INF}, {"pnl": NAN}])
@pytest.mark.parametrize("who", ["a", "b"])
def test_a_contrast_with_a_lost_cell_has_no_interval_and_says_so(bad, who):
    full = st.contrast(pair(), "a", "b")
    c = st.contrast(hit(pair(), policy=who, **bad), "a", "b")
    assert "dropped_cells" not in full and full["lo"] is not None               # published results keep their exact form
    assert c["dropped_cells"] == 1 and c["mean"] == pytest.approx(1.0) and c["n_seeds"] == 4
    assert c["lo"] is c["hi"] is c["p"] is c["effect"] is None
    adj = st.with_holm([full, c])
    assert adj[0]["p_holm"] == pytest.approx(min(1.0, 2 * full["p"])) and adj[1]["p_holm"] is None      # still two claims
    json.dumps(adj, allow_nan=False)


def test_losing_every_cell_of_a_seed_or_of_all_seeds_is_reported():
    c = st.contrast(hit(pair(), 2, "b", **LOST), "a", "b")
    assert (c["dropped_cells"], c["n_seeds"], c["lo"]) == (2, 3, None)
    c = st.contrast(hit(pair(), 8, "b", **LOST), "a", "b")
    assert (c["dropped_cells"], c["n_seeds"], c["mean"], c["lo"]) == (8, 0, None, None)


def test_pairing_itself_refuses_lost_cells():
    """The pilot sizes the study from these values; a silently smaller sample must not reach it."""
    a, b = (st.select(hit(pair(), policy="a", **LOST), policy=p) for p in "ab")
    with pytest.raises(ValueError, match="no finite score"):
        st.paired(a, b)
    with pytest.raises(ValueError, match="no finite score"):
        st.boot_ci([1.0, NAN, 2.0])
    with pytest.raises(ValueError, match="two seeds"):
        st.boot_ci([1.0])


def test_a_pooled_difference_needs_the_same_cells_and_finite_scores():
    a, b = (st.select(pair(), policy=p) for p in "ab")
    assert st.boot_metric_diff(a, b, st.es5_of, 50)["lo"] == 1.0
    for x, y in ((a, b[:-1]), (a, [{**b[0], "cell": "other"}, *b[1:]]), (a, [{**b[0], "seat": 1}, *b[1:]]), (a + a[:1], b)):
        with pytest.raises(ValueError, match="cell"):
            st.boot_metric_diff(x, y, st.es5_of, 50)
    for bad in (LOST, {"pnl": INF}):
        d = st.boot_metric_diff(hit(a, **bad), b, st.es5_of, 50)
        assert d == {"diff": None, "lo": None, "hi": None, "undefined_draws": 50}


def test_a_report_with_a_lost_episode_is_valid_json_without_intervals():
    names, pairs = ("c", "s5h"), (("c", "s5h"),)
    rows = [row(n, s, g, float(s), panel=f"t_{k}", in_support=s % 2 == 0) for n in names for s in range(4) for g in TUNE_REGIMES for k in ("rand", "nom")]
    good = p4_report.panel_block(rows, "t", names, 0.95, "c", pairs)
    assert good["primary"]["lo"] == 0.0 and good["kl_worst_difference"]["0.05"]["lo"] is not None
    b = p4_report.panel_block(hit(rows, policy="s5h", **LOST), "t", names, 0.95, "c", pairs)
    json.dumps(b, allow_nan=False)
    assert b["primary"]["dropped_cells"] == 1 and b["primary"]["lo"] is None and b["secondary"][0]["p_holm"] is None
    assert b["tail_and_objective_difference"]["rand"]["es5"]["lo"] is None and b["kl_worst_difference"]["0.05"]["lo"] is None
    assert b["summary"]["rand"]["s5h"]["unsafe"]["unscorable"] == 1


# ------------------------------------------------------------------ C23: no promotion on invalid evidence of either side
@pytest.mark.parametrize("who", ["c", "inc"])
@pytest.mark.parametrize("bad", [LOST, {"pnl": INF}, {"pnl": NAN}, {"hard": 1}, {"gate": 1}, {"viol": 1}, {"integrity": 1}, {"halted": 1},
                                 {"nonfinite": 1}, {"clean": False}, {"conserved": False}, {"checks": 0}])
def test_the_gate_fails_if_either_policy_has_invalid_evidence(who, bad):
    r, h = gate()
    ok = st.gate(r, r, "c", "inc", h, 300.0, match_unsafe=SAFE)
    assert ok["pass"] and "reference_unsafe" not in ok
    for rnd, nom in ((hit(r, policy=who, **bad), r), (r, hit(r, policy=who, **bad))):
        g = st.gate(rnd, nom, "c", "inc", h, 300.0, match_unsafe=SAFE)
        assert not g["pass"] and "zero_safety_failures" in g["failed"]
        assert ("reference_unsafe" in g) == (who == "inc")                       # the report says whose evidence failed
        json.dumps(g, allow_nan=False)


def test_losing_the_incumbents_bad_seeds_cannot_promote():
    r, h = gate()
    g = st.gate(hit(r, 20, "inc", **LOST), r, "c", "inc", h, 300.0, match_unsafe=SAFE)
    assert g["randomized"]["dropped_cells"] == 20 and {"zero_safety_failures", "interval_above_zero"} <= set(g["failed"])
    with pytest.raises(ValueError, match="no scorable rows"):
        st.gate(hit(r, 60, "inc", **LOST), r, "c", "inc", h, 300.0, match_unsafe=SAFE)


def test_residual_lots_are_not_a_safety_failure():
    r, h = gate(unliquidated=3, stress_adj=-1.0)
    assert st.gate(r, r, "c", "inc", h, 300.0, match_unsafe=SAFE)["pass"]


@pytest.mark.parametrize("i", [0, 1])
@pytest.mark.parametrize("bad", [LOST, {"pnl": INF}, {"hard": 1}, {"clean": False}, {"conserved": False}])
def test_an_invalid_match_is_dropped_whoever_caused_it(i, bad):
    ms = match_rows({(s, k): (2.0, 1.0) for s in (1, 2, 3) for k in (0, 1)})
    ms[i] = {**ms[i], **bad}
    left = st.match_pairs(ms)
    assert len(left) == 4 and st.head_to_head(left, "a", "b")["matches"] == 4


def test_every_player_of_the_candidates_and_incumbents_matches_is_checked():
    ms = match_rows({(1, 0): (2.0, 1.0), (1, 1): (2.0, 1.0)}) + match_rows({(1, 0): (2.0, 1.0), (1, 1): (2.0, 1.0)}, ("x", "y"))
    assert not any(st.match_evidence(ms, ("a",)).values())
    assert st.match_evidence(hit(ms, policy="b", hard=1), ("a",))["hard"] == 1   # the opponent broke the rules
    assert st.match_evidence(hit(ms, policy="x", hard=1), ("a",))["hard"] == 0   # a match of two others


# ------------------------------------------------------------------ C24: hashed but meaningless bundles
BIG = 10 ** 400
NAMES = lambda v: "big" if v == BIG else None


@pytest.mark.parametrize("path, v", [
    (("policy_id",), []), (("policy_id",), {}), (("policy_id",), None), (("agent", "gamma"), BIG), (("agent", "beta"), [BIG, 0, 0]),
    (("fill_model", "a"), BIG), (("agent", "joint"), "no"), (("agent", "log_decisions"), 1), (("agent", "check_invariants"), None),
    (("agent", "fill_model_path"), 3), (("instrument",), []), (("instrument", "subticks"), "100"), (("instrument", "tick_value"), BIG)], ids=NAMES)
@pytest.mark.parametrize("make", [rl_raw, s4_raw])
def test_meaningless_values_are_bundle_errors(tmp_path, make, path, v):
    refused(tmp_path, changed(make(), path, v))


@pytest.mark.parametrize("path, v", [
    (("selector", "mean", 0), None), (("selector", "mean", 0), "0"), (("selector", "mean", 0), BIG), (("selector", "scale", 0), True),
    (("selector", "scale", 0), BIG), (("selector", "nets", 0, 0, 0, 0, 0), "1"), (("selector", "nets", 0, 0, 0, 0, 0), True),
    (("selector", "nets", 0, 0, 0, 0, 0), BIG), (("selector", "nets", 0, 0, 1, 0), "1"), (("selector", "action"), None), (("selector", "action"), True),
    (("selector", "params"), None), (("selector", "gate"), {"margin": True, "c": 0}), (("selector", "gate"), {"margin": 0, "c": BIG}),
    (("selector", "banned"), [1.5]), (("selector", "banned"), {}), (("selector", "zeroed"), {}), (("selector", "mode"), [])], ids=NAMES)
def test_meaningless_selector_values_are_bundle_errors(tmp_path, path, v):
    refused(tmp_path, changed(rl_raw(), path, v))


def changed(raw, path, v):
    raw = copy.deepcopy(raw)
    o = raw
    for k in path[:-1]:
        o = o[k]
    o[path[-1]] = v
    if path[0] == "fill_model":
        raw["fill_model_sha256"] = sha(raw["fill_model"])
    return raw


def test_the_split_hash_is_checked_in_both_schemas(tmp_path):
    for make in (rl_raw, s4_raw):
        assert "split" in refused(tmp_path, {**make(), "split": {"t": [2]}})


def test_duplicate_json_keys_are_refused(tmp_path):
    """Two readers may keep different ones, so the hash would not say which policy this is."""
    from aegismm.agent.bundle import BundleError
    p = ROOT / "results/phase3/selected_bundle.json"
    text = p.read_text()
    (tmp_path / "b.json").write_text('{"policy_id": "s5_direct",' + text.lstrip()[1:])
    load_bundle(p)
    with pytest.raises(BundleError, match="twice"):
        load_bundle(tmp_path / "b.json")


def test_agent_switches_must_be_switches():
    for k in ("joint", "log_decisions", "log_labels", "check_invariants", "snapshots_available"):
        with pytest.raises(ValueError, match=k):
            AgentCfg(**{k: 1})


# ------------------------------------------------------------------ C25: labels of the fill model
@pytest.mark.parametrize("v", [2, -1, 0.7, 1, None, "x"])
def test_a_fill_label_is_yes_or_no(v):
    m = FillModel()
    with pytest.raises(ValueError, match="label"):
        m.add((1, 0, 0, 0), v)
    assert m.total == 0 and not m.n and not m.outcomes                            # a refused label leaves no trace


# ------------------------------------------------------------------ C28: seeds already seen in development
def test_a_new_study_cannot_judge_on_seeds_of_the_published_development():
    seeds = load_config(ROOT / "configs/research-phase4.toml").extra["phase4"]["seeds"]
    check_seeds(seeds)
    fresh = {k: [900_000 + 10 * i, 900_005 + 10 * i] for i, k in enumerate(seeds)}
    check_seeds(fresh)
    check_seeds({**fresh, "train": seeds["train"], "select": seeds["select"]})    # development may continue on development seeds
    for split in ("validate", "validate_b", "locked", "locked_b", "flow", "match"):
        for used in ("debug", "train", "fit", "holdout", "select", "pilot"):
            lo = seeds[used][0]
            with pytest.raises(ValueError, match="already"):
                check_seeds({**fresh, split: [lo, lo]})
