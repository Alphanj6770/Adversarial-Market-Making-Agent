"""Split walls, the lock and the promotion rule."""
import copy
import json

import pytest

from aegismm.config import Config, load_config
from aegismm.evaluation.match import run_match
from aegismm.rl import pipeline as pl
from rl_helpers import CFG, ROOT, child_bot

CONF = load_config(ROOT / "configs/research-phase3.toml")


def with_seeds(**kw):
    ex = copy.deepcopy(CONF.extra)
    ex["phase3"]["seeds"].update(kw)
    return Config(CONF.instrument, CONF.latency, CONF.agent, CONF.sim, CONF.seeds, ex)


def test_declared_splits_are_disjoint_and_fresh():
    p = pl.load(CONF)
    s = [set(p.seeds(n)) for n in p.raw["seeds"]]
    assert sum(map(len, s)) == len(set().union(*s)) and not set().union(*s) & pl.HISTORICAL


@pytest.mark.parametrize("kw", [dict(test=[12050, 12090]), dict(train=[5001, 5100]), dict(val_b=[12030, 12040])])
def test_overlapping_or_retired_seeds_are_refused(kw):
    with pytest.raises(ValueError):
        pl.load(with_seeds(**kw))


def test_evaluation_refuses_without_lock_or_after_any_change(tmp_path):
    p = pl.load(CONF)
    with pytest.raises(pl.StageError):
        pl.stage_evaluate(p, tmp_path, "code")
    pl._save(p, tmp_path / "bundles" / "s2_fee.json", pl.frozen_bot(p, "s2_fee"), {})
    (tmp_path / "select.json").write_text(json.dumps({"champion": "s2_fee"}))
    pl.stage_lock(p, tmp_path, "code", {})
    assert pl.verify_lock(p, tmp_path, "code")["champion"] == "s2_fee"
    with pytest.raises(pl.StageError):
        pl.verify_lock(p, tmp_path, "other code")
    with pytest.raises(pl.StageError):
        pl.verify_lock(pl.load(with_seeds(test=[13001, 13099])), tmp_path, "code")
    pl._save(p, tmp_path / "bundles" / "late.json", pl.frozen_bot(p, "s4_joint"), {})
    with pytest.raises(pl.StageError):
        pl.stage_evaluate(p, tmp_path, "code")
    with pytest.raises(pl.StageError):
        pl.stage_lock(p, tmp_path, "code", {})


def test_promotion_needs_every_clause():
    p = pl.load(CONF)
    good = {"J": 100.0, "worst5_mean": 0.0, "rms_inv": 1.9, "pnl_mean": 110.0, "infeasible": [], "invariant_checks_min": 5,
            **{k: 0 for k in ("hard_violations", "gate_violations", "violation_events", "integrity_incidents", "unscorable",
                              "unclean_shutdowns", "halted", "nonfinite")}}
    base = {**good, "J": 90.0, "pnl_mean": 98.0}
    lk = {"champion": "s5h", "promotion": p.raw["promotion"]}

    def rule(ci=(1.0, 9.0), p99=500.0, **kw):
        c = {**good, **kw}
        return pl.promotion(p, lk, {"s5h": c, "s4_joint": base}, {"ci": ci}, {"perturbed": {"summary": {"s5h": c}}}, {"s5h": {"p99_us": p99}})
    assert rule()["promote"] and rule()["deploy"] == "s5h"
    for bad in (dict(ci=(-0.1, 9.0)), dict(J=80.0), dict(worst5_mean=-6.0), dict(rms_inv=2.3), dict(pnl_mean=-1.0),
                dict(infeasible=["uptime"]), dict(hard_violations=1), dict(nonfinite=1), dict(p99=1500.0)):
        r = rule(**bad)
        assert not r["promote"] and r["deploy"] == "s4_joint"


def test_selection_prefers_feasible_rows():
    rows = [{"name": "a", "J": 9, "infeasible": ["x"]}, {"name": "b", "J": 1, "infeasible": []}]
    assert pl.best(rows)["name"] == "b"
    with pytest.raises(pl.StageError):
        pl.best(rows[:1])


def test_match_accepts_an_explicit_opponent_and_clusters_seats():
    r = run_match(CFG, child_bot("s4_joint", "me"), child_bot("s2_fee", "opp_s2"), ["balanced"], [90001], "t")
    assert r["matches"] == 2 and r["clusters"] == 1 and r["opponent"] == "s2"
    with pytest.raises(ValueError):
        run_match(CFG, child_bot("s4_joint", "same"), child_bot("s2_fee", "same"), ["balanced"], [90001], "t")
