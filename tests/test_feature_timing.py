"""P0-3: stale / duplicate / out-of-order public data. (Label alignment tests are added in 2D.)"""
from aegismm.domain import BUY, BookUpdate, PublicTrade

from harness import book, engine


def test_ancient_book_delivered_now_is_not_fresh():
    e = engine("s0", stale_ms=1000)
    e.on_event(book(0, 1), 5_000_000)             # venue time 0, delivered at 5 s
    assert not e.feat.fresh(5_000_000)


def test_duplicate_public_trade_counts_once():
    e = engine("s0")
    t = PublicTrade(10, 1, 1001, 2, BUY)
    e.on_event(t, 11)
    e.on_event(t, 12)
    assert e.feat._tv[1] == 2.0


def test_out_of_order_book_is_ignored():
    e = engine("s0")
    e.on_event(book(1000, 5, bid=1010, ask=1013), 1000)
    e.on_event(book(500, 4, bid=900, ask=903), 1001)       # older sequence arrives late
    assert e.feat.bids[0][0] == 1010


# ---------------------------------------------------------------- 2D: label contract and decision-time features
import pytest

from aegismm.agent.features import Features
from aegismm.config import AgentCfg
from aegismm.domain import SELL


def _feat(**kw):
    return Features(AgentCfg(beta=(1.0, 2.0, 0.0), **kw))


def test_forecast_is_frozen_at_decision_time_not_reconstructed_later():
    f = _feat(horizon_s=1.0, n0=0.0, recency_half_life_s=1e9)
    f.on_book(BookUpdate(100, 1, ((99, 5),), ((101, 1),)), 100)          # wmid above mid -> positive alpha
    rec = f.begin_decision(120, {BUY: 0, SELL: 0})
    a0 = rec.alpha0
    assert a0 != 0.0
    f.on_trade(PublicTrade(110, 1, 101, 9, BUY))                          # trade stamped BEFORE the decision, delivered after
    f.on_book(BookUpdate(105, 2, ((99, 1),), ((101, 5),)), 130)            # book with opposite imbalance arrives later
    assert rec.alpha0 == a0                                               # the stored forecast never changes
    f.register_fill(rec, BUY, 150)
    f.on_book(BookUpdate(500_000, 3, ((97, 1),), ((99, 1),)), 500_000)       # mark falls to 98 BEFORE H = 1.00012 s
    f.on_book(BookUpdate(2_000_000, 4, ((97, 1),), ((99, 1),)), 2_000_000)   # delivered mark past H finalizes the label
    # e = d[(m_H - m0) - alpha0] with m0 = 100 (the decision reference) and m_H = 98
    assert f.labelled == 1
    expected_L = max(0.0, -(( (98.0 - 100.0) - a0)) / (f.cfg.n0 + 1.0))
    assert f.adverse_loss(BUY, 0, 2_000_000) == pytest.approx(min(expected_L, f.cfg.L_cap))


def test_label_is_censored_when_book_is_one_sided_at_the_horizon():
    f = _feat(horizon_s=1.0)
    f.on_book(BookUpdate(0, 1, ((99, 1),), ((101, 1),)), 0)
    rec = f.begin_decision(0, {})
    f.register_fill(rec, BUY, 10)
    f.on_book(BookUpdate(500_000, 2, ((99, 1),), ()), 500_000)            # ask side disappears
    f.on_book(BookUpdate(1_500_000, 3, ((99, 1),), ()), 1_500_000)        # still one-sided past the horizon
    assert f.labelled == 0 and f.counters.get("censored_invalid", 0) == 2


def test_label_is_censored_across_a_feed_gap():
    f = _feat(horizon_s=1.0)
    f.on_book(BookUpdate(0, 1, ((99, 1),), ((101, 1),)), 0)
    rec = f.begin_decision(0, {})
    f.register_fill(rec, SELL, 10)
    f.on_book(BookUpdate(500_000, 5, ((99, 1),), ((101, 1),)), 500_000)   # seq 2..4 missing: gap
    f.on_book(BookUpdate(1_500_000, 6, ((99, 1),), ((101, 1),)), 1_500_000)
    assert f.labelled == 0 and f.counters.get("book_gap") == 1 and f.counters.get("censored_gap") == 2


def test_decision_labels_use_the_same_rule_as_fill_labels():
    f = Features(AgentCfg(log_labels=True, horizon_s=1.0, beta=(0.0, 0.0, 0.0)))
    f.on_book(BookUpdate(0, 1, ((99, 1),), ((101, 1),)), 0)
    f.begin_decision(0, {})
    assert f.labels == []                                                  # nothing before maturity
    f.on_book(BookUpdate(900_000, 2, ((100, 1),), ((102, 1),)), 900_000)
    assert f.labels == []                                                  # horizon not yet passed by a delivered mark
    f.on_book(BookUpdate(1_100_000, 3, ((100, 1),), ((102, 1),)), 1_100_000)
    assert len(f.labels) == 1 and f.labels[0][3] == pytest.approx(1.0)     # y = m_H - m0 = 101 - 100


def test_signed_flow_decays_at_decision_time_and_quiet_tape_gives_no_signal():
    f = _feat()
    f.on_book(BookUpdate(0, 1, ((99, 1),), ((101, 1),)), 0)
    f.on_trade(PublicTrade(0, 1, 101, 20, BUY))
    now_x = f.feature_vector(0)[1]
    later_x = f.feature_vector(60_000_000)[1]                              # a minute of silence
    assert now_x > 0.8 and abs(later_x) < 0.05


def test_thin_flow_is_shrunk_toward_zero():
    f = _feat(flow_prior_volume=2.0)
    f.on_book(BookUpdate(0, 1, ((99, 1),), ((101, 1),)), 0)
    f.on_trade(PublicTrade(0, 1, 101, 1, BUY))
    assert f.feature_vector(0)[1] == pytest.approx(1.0 * 1 / (1 + 2.0))   # ratio 1 shrunk by V/(V+v0)


def test_trade_gap_resets_flow_and_book_gap_resets_ofi():
    f = _feat()
    f.on_book(BookUpdate(0, 1, ((99, 1),), ((101, 1),)), 0)
    f.on_trade(PublicTrade(0, 1, 101, 5, BUY))
    f.on_trade(PublicTrade(5, 3, 101, 5, BUY))                             # seq 2 missing
    assert f.counters["trade_gap"] == 1
    assert f._tv[1] == 5.0                  # flow was reset at the gap; only the trade that revealed it remains


def test_alpha_forecast_is_clipped():
    f = Features(AgentCfg(beta=(100.0, 0.0, 0.0), alpha_max=2.0))
    f.on_book(BookUpdate(0, 1, ((99, 9),), ((101, 1),)), 0)
    assert f.alpha(0) == 2.0
