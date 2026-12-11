"""Exposure-window labels: send-to-fill target, outcome codes, delayed reports, audited closure."""
from aegismm.agent.fillmodel import FillModel
from aegismm.domain import BUY, SELL, FillReport, OrderAck, OrderReject, Snapshot, SubmitOrder

from harness import book, engine


def _setup():
    e = engine("s0", decision_ms=250)
    e.on_event(book(0, 1), 0)
    acts = e.decide(0)
    s = {a.side: a for a in acts if isinstance(a, SubmitOrder)}
    e.on_event(OrderAck(10_000, 1, s[BUY].cid), 10_000)
    e.on_event(OrderAck(10_000, 2, s[SELL].cid), 10_000)
    return e, s


def _tick(e, t, seq):
    e.on_event(book(t, seq), t)
    return e.decide(t)


def _outcomes(e):
    return [o for _, o in e.exposure_log]


def test_delayed_fill_is_not_declared_negative_before_reconciliation():
    e, s = _setup()
    _tick(e, 250_000, 2)
    _tick(e, 500_000, 3)
    assert _outcomes(e) == []                      # window (0, 250ms] still unresolved: no fake "no_fill"
    # the fill happened at 100 ms but its report is delivered at 700 ms
    e.on_event(FillReport(100_000, 1, 1, s[BUY].cid, BUY, s[BUY].price, 1, 10), 700_000)
    assert _outcomes(e).count("filled") == 1


def test_audited_snapshot_closes_windows_as_no_fill():
    e, s = _setup()
    for i in range(1, 6):
        _tick(e, i * 250_000, i + 1)
    snap = Snapshot(1_000_000, 2, 0, 0, 0, ((s[BUY].cid, BUY, s[BUY].price, 1, 0, "live"),
                                            (s[SELL].cid, SELL, s[SELL].price, 1, 0, "live")), s[SELL].cid, 1)
    e.on_event(snap, 1_000_100)
    assert e.counters.get("audit_ok") == 1
    assert "no_fill" in _outcomes(e) and "filled" not in _outcomes(e)


def test_rejected_order_is_a_zero_for_send_to_fill_not_a_fabricated_exposure():
    e = engine("s0")
    e.on_event(book(0, 1), 0)
    acts = e.decide(0)
    bid = next(a for a in acts if isinstance(a, SubmitOrder) and a.side == BUY)
    e.on_event(OrderReject(5_000, 1, bid.cid, "would_cross"), 5_000)
    assert "rejected" in _outcomes(e)
    m = e.fill_model()
    assert m.outcomes["rejected"] == 1 and sum(m.k.values()) == 0 and sum(m.n.values()) == 1


def test_cancel_before_window_end_and_gap_are_censored_not_zero():
    e, s = _setup()
    e._interrupt_windows(s[BUY].cid, 100_000)        # cancelled inside its window
    assert "censored" in _outcomes(e)
    e2, s2 = _setup()
    e2.on_event(FillReport(20_000, 5, 9, s2[BUY].cid, BUY, s2[BUY].price, 1, 10), 20_000)   # fill seq 5: gap
    assert e2.paused and "censored" in _outcomes(e2)


def test_finalize_censors_unresolved_windows():
    e, _ = _setup()
    e.finalize()
    assert set(_outcomes(e)) == {"censored"}
    m = e.fill_model()
    assert m.censored == 2 and not m.n


def test_fill_attribution_boundary_rule_is_a_half_open_window():
    e, s = _setup()
    _tick(e, 250_000, 2)
    # a fill stamped exactly at the second decision belongs to the FIRST window (t0, next t0]
    e.on_event(FillReport(250_000, 1, 1, s[BUY].cid, BUY, s[BUY].price, 1, 10), 256_000)
    assert _outcomes(e).count("filled") == 1
    assert e.counters.get("fill_outside_window", 0) == 0


def test_model_records_its_window_and_rejects_a_mismatched_horizon(tmp_path):
    from aegismm.agent.bundle import BundleError, build_bundle, load_bundle, save_bundle
    from aegismm.config import AgentCfg
    from aegismm.domain import Instrument
    m = FillModel()
    m.meta = {"window_ms": 500}
    raw = build_bundle("s4", AgentCfg(policy="s4", decision_ms=250), Instrument(), m, {}, {"train": [1]}, {}, {})
    save_bundle(raw, tmp_path / "b.json")
    import pytest
    with pytest.raises(BundleError):
        load_bundle(tmp_path / "b.json")
