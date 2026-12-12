"""Estimator studies: labels, scoring rules and the economic ablations, checked on hand data and on one debug episode."""
import math

import pytest

from aegismm.config import load_config
from aegismm.domain import BUY, SELL, Instrument
from aegismm.evaluation import p4_research as pr
from aegismm.evaluation.p4_config import load
from aegismm.evaluation.runner import EpisodeSession, run_episode
from aegismm.sim.book import Book
from rl_helpers import ROOT

P = load(load_config(ROOT / "configs/research-phase4.toml"))
DEBUG = 410011


# ---------------------------------------------------------------- hand data
def test_true_queue_counts_live_lots_in_front_only():
    class Ex:
        book = Book(Instrument())
    b = Ex.book
    b.limit(1, 1, SELL, 101, 4)
    b.limit(2, 1, SELL, 101, 3)
    b.limit(9, 1, SELL, 101, 1)
    b.limit(1, 2, SELL, 101, 7)                                   # behind us
    assert pr._true_ahead(Ex, 9, 1) == 7
    b.ioc(3, 1, BUY, 2, None)
    assert pr._true_ahead(Ex, 9, 1) == 5
    b.cancel(2, 1)
    assert pr._true_ahead(Ex, 9, 1) == 2
    b.ioc(3, 2, BUY, 3, None)                                     # fills the head and us
    assert pr._true_ahead(Ex, 9, 1) is None and pr._true_ahead(Ex, 9, 5) is None


def episodes(probs, hits, seeds):
    rows = [{"q": q, "hit": h, "dist": 0, "kept": True, "s": s} for q, h, s in zip(probs, hits, seeds)]
    return [{"seed": s, "rows": [r for r in rows if r["s"] == s]} for s in sorted(set(seeds))]


def test_calibration_scores_by_hand():
    eps = episodes([0.1, 0.9, 0.5, 0.5], [0, 1, 1, 0], [1, 1, 2, 2]) * 5
    c = pr.calibration(eps, {"ref": lambda r: 0.5, "m": lambda r: r["q"]})
    assert c["n"] == 20 and c["ref"]["brier"] == pytest.approx(0.25)
    assert c["m"]["brier"] == pytest.approx((0.01 + 0.01 + 0.25 + 0.25) / 4)
    assert c["m"]["log_loss"] == pytest.approx(-(2 * math.log(0.9) + 2 * math.log(0.5)) / 4)
    assert c["m"]["mean_predicted"] == pytest.approx(0.5) and c["m"]["observed"] == 0.5
    assert sum(d["n"] for d in c["m"]["deciles"]) == 20 and c["m"]["strata"]["dist0-kept"]["n"] == 20
    d = c["m"]["brier_minus_ref"]                                 # seed 1 gains 0.24, seed 2 gains nothing
    assert d["mean"] == pytest.approx(-0.12) and d["n_seeds"] == 2 and d["lo"] >= -0.24 - 1e-12 and d["hi"] <= 1e-12


def test_cancelled_orders_are_not_failures():
    lives = [(1.0, "fill"), (1.0, "cancel"), (3.0, "fill"), (5.0, "censored")]
    assert pr._naive(lives, 2.0) == pytest.approx(1 / 3)          # the cancelled order leaves the denominator
    assert pr._naive([(1.0, "cancel")], 2.0) is None


def test_refill_shift_and_rank_correlation():
    assert pr.shift(0.3, 0.0, 5.0) == 0.3 and pr.shift(0.0, 0.5, 1.0) == 0.0
    assert pr.shift(0.5, 0.5, 2.0) == pytest.approx(1 / (1 + math.e))
    assert pr._ranks([3, 1, 1, 2]) == [3.0, 0.5, 0.5, 2.0]
    assert pr._spearman([1, 2, 3], [10, 20, 30]) == pytest.approx(1) and pr._spearman([1, 2, 3], [3, 2, 1]) == pytest.approx(-1)
    assert pr._spearman([1, 1, 1], [1, 2, 3]) is None


# ---------------------------------------------------------------- one real episode
@pytest.fixture(scope="module")
def episode():
    seen, fin = {}, EpisodeSession.finalize

    def keep(self, *a, **k):
        seen["r"] = fin(self, *a, **k)
        return seen["r"]
    EpisodeSession.finalize = keep
    try:
        e = pr.collect(P.cfg, pr.probes(P)["random"], None, "balanced", DEBUG, "none")
    finally:
        EpisodeSession.finalize = fin
    return e, seen["r"]


def test_collection_observes_without_changing_the_market(episode):
    e, r = episode
    plain = run_episode(P.cfg, "balanced", DEBUG, [pr.probes(P)["random"]])
    assert (r.digest, r.bots[0].pnl_sub) == (plain.digest, plain.bots[0].pnl_sub)


def test_labels_and_exposure_are_consistent(episode):
    e, r = episode
    rows = e["rows"]
    assert len(rows) > 200 and 0 < sum(x["hit"] for x in rows) <= r.bots[0].fills
    assert all(0 <= x["live"] <= pr.WINDOW_S + 1e-9 for x in rows)
    assert all(0 <= x["pm"] <= 1 and x["est"] >= 0 and x["depth"] >= 0 for x in rows)
    assert any(x["true"] is not None for x in rows) and all(x["kept"] for x in rows if x["true"] is not None)
    assert sum(k == "fill" for _, k in e["lives"]) <= r.bots[0].fills and all(t >= 0 for t, _ in e["lives"])
    q = pr.queue_error([e])
    assert 0 < q["coverage"] <= 1 and q["tracked"]["mae"] <= q["displayed"]["mae"]


def test_every_ablation_changes_one_term(episode):
    logi = {"mean": [0.0] * 5, "scale": [1.0] * 5, "beta": [0.0] * 6, "mu1": 1.0, "mu0": 0.0}
    est = {"parameters": {"toxicity": {"rho": 0.1, "u": 0.1, "flow_ticks": 0.2, "logistic": {"1": logi, "-1": logi}},
                          "hazard": {"hazard": {"names": ["bias"], "mean": [0.0], "scale": [1.0], "beta": [0.0, 0.0]}}, "intensity": {"A": 2.0, "k": 1.7}}}
    bots, group = pr.economic_bots(P, est)
    assert set(bots) == set(group) and set(group.values()) == {"s4_terms", "glft", "size"}
    base = bots["s4:base"].factory().var
    import dataclasses
    for n, b in bots.items():
        if group[n] == "s4_terms" and n != "s4:base":
            v = b.factory().var
            changed = {f.name for f in dataclasses.fields(v) if getattr(v, f.name) != getattr(base, f.name)}
            assert len(changed & {"loss", "alpha", "prob"}) == 1, (n, changed)
    for g in (0.001, 0.004, 0.01):
        assert bots[f"s4:gamma{g}"].cfg == dataclasses.replace(P.bots["s4_tuned"].cfg, gamma=g)
    same = run_episode(P.cfg, "balanced", DEBUG, [bots["s4:base"]])
    assert same.digest == run_episode(P.cfg, "balanced", DEBUG, [P.bots["s4_tuned"]]).digest
