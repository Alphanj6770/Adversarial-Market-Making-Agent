"""P0-9: valid marks, pre-mark fills, starting wealth and session cutoff."""
import pytest

from aegismm.config import Config, LatencyCfg
from aegismm.domain import BUY, SELL, Instrument
from aegismm.evaluation.metrics import decompose, markouts
from aegismm.evaluation.scoring import liquidate
from aegismm.sim.book import Book
from aegismm.sim.exchange import Exchange
from aegismm.sim.kernel import Kernel, Recorder, RngStreams

INST = Instrument()


def test_one_sided_book_has_no_valid_midpoint():
    k = Kernel()
    ex = Exchange(k, INST, RngStreams(1), LatencyCfg(), Recorder(), {})
    ex.submit(1, 1, BUY, 99, 1, True, 0)
    ex.submit(1, 2, SELL, 101, 1, True, 0)
    assert ex.mid_at(10) == 100.0
    ex.cancel(1, 2, 1_000_000)
    assert ex.mid_at(5_000_000) is None


def test_fill_before_first_valid_mark_is_fully_attributed():
    # buy two at 99, no fee, before the first valid mark of 100
    fills = [(5, BUY, 99, 2, 0, 1, 1, 1, 0)]
    out = decompose(fills, [10], [100.0], 100, 100.0)
    assert out["wealth"] == pytest.approx(2.0)
    assert out["residual"] == pytest.approx(0.0)


def test_starting_cash_without_fills_scores_zero():
    liq = liquidate(Book(INST), owner=9, cash_sub=100 * 100, inventory=0, inst=INST,
                    mid_ref=100.0, stress_ticks=10.0, initial_cash_sub=100 * 100)
    assert liq.terminal_pnl == 0.0


def test_markout_is_censored_when_book_is_one_sided_at_the_horizon():
    mid_ts, mid_val = [0, 1_000_000], [100.0, None]
    fills = [(100, BUY, 99, 1, 0, 1, 1, 1, 1)]
    out = markouts(fills, mid_ts, mid_val, 2_000_000, 10_000_000)
    assert out["coverage"] == 0.0


# ---------------------------------------------------------------- 2B additions: cutoff, terminal mark, scoring
from aegismm.config import with_latency, with_sim
from aegismm.evaluation.runner import _terminal_mark, run_episode, single

SHORT = with_sim(Config(), episode_s=40.0)


def test_terminal_reference_is_the_last_valid_venue_mark_never_hidden_f():
    k = Kernel()
    ex = Exchange(k, INST, RngStreams(1), LatencyCfg(), Recorder(), {})
    ex.submit(1, 1, BUY, 99, 1, True, 0)
    ex.submit(1, 2, SELL, 101, 1, True, 0)
    ex.cancel(1, 2, 5_000_000)                                  # one-sided from 5 s on
    ref, age, stale = _terminal_mark(ex, 40_000_000, 30.0)
    assert ref == 100.0 and age == pytest.approx(35.0) and stale        # invalid since 5 s: flagged, not replaced by F
    ex3 = Exchange(Kernel(), INST, RngStreams(1), LatencyCfg(), Recorder(), {})
    ex3.submit(1, 1, BUY, 99, 1, True, 0)
    ex3.submit(1, 2, SELL, 101, 1, True, 0)
    ref3, age3, stale3 = _terminal_mark(ex3, 40_000_000, 30.0)         # unchanged for 40 s but still valid
    assert ref3 == 100.0 and age3 == 0.0 and not stale3
    k2 = Kernel()
    ex2 = Exchange(k2, INST, RngStreams(1), LatencyCfg(), Recorder(), {})
    assert _terminal_mark(ex2, 10, 30.0)[0] is None


def test_no_valid_mark_and_residual_inventory_is_unscorable_not_guessed():
    with pytest.raises(ValueError):
        liquidate(Book(INST), 9, 0, 3, INST, None, 10.0)
    flat = liquidate(Book(INST), 9, 100 * 100, 0, INST, None, 10.0, initial_cash_sub=100 * 100)
    assert flat.terminal_pnl_sub == 0


def test_no_liquidity_terminal_book_reports_unliquidated_with_stress_value():
    liq = liquidate(Book(INST), 9, -500 * 100, 5, INST, 100.0, 10.0)
    assert liq.unliquidated == 5 and liq.pnl_liquidated == pytest.approx(-500.0)
    assert liq.stress_adj == pytest.approx(5 * 90.0)             # long: valued at mid - stress
    short = liquidate(Book(INST), 9, 500 * 100, -5, INST, 100.0, 10.0)
    assert short.stress_adj == pytest.approx(-5 * 110.0)         # short: owed at mid + stress
    assert liq.terminal_pnl_sub == int(round(liq.terminal_pnl * 100))


def test_exchange_freeze_processes_the_last_eligible_event_and_rejects_later_ones():
    k = Kernel()
    ex = Exchange(k, INST, RngStreams(1), LatencyCfg(), Recorder(), {})
    ex.submit(1, 1, SELL, 101, 1, True, 0)
    k.at(100, ex.ioc, 9, 1, BUY, 1, None, 100)         # arrives exactly at the cutoff: eligible
    k.run(100)
    assert ex.ledger.inv[9] == 1
    ex.frozen = True
    ex.submit(1, 2, SELL, 101, 1, True, 101)
    ex.cancel(1, 2, 101)
    assert ex.post_cutoff_rejects == 2 and (1, 2) not in ex.book.orders


def test_fill_report_after_cutoff_is_drained_inside_the_window_or_flagged():
    slow = with_latency(SHORT, fill_ms=1500.0, ack_ms=1500.0)
    r = run_episode(slow, "trend", 3, [single(slow, "b", policy="s0")])
    assert r.bots[0].clean_shutdown, r.bots[0].shutdown_note           # 2 s drain covers a 1.5 s report delay
    too_slow = with_latency(SHORT, fill_ms=12000.0, ack_ms=12000.0)
    flagged = 0
    for seed in range(1, 7):
        b = run_episode(too_slow, "trend", seed, [single(too_slow, "b", policy="s0", final_cancel_s=0.0, drain_s=0.0)]).bots[0]
        if not b.clean_shutdown:
            flagged += 1
            assert b.shutdown_note                                       # honest: explains what differs
    assert flagged >= 1                                                  # reports later than the drain are not claimed clean


def test_cutoff_records_live_orders_before_the_sweep():
    r = run_episode(SHORT, "balanced", 5, [single(SHORT, "b", policy="s0", final_cancel_s=0.0, drain_s=0.0)])
    b = r.bots[0]
    assert b.live_at_cutoff >= 1 and b.agent_active_at_cutoff >= 1      # no final cancel: orders are live at the cutoff
    r2 = run_episode(SHORT, "balanced", 5, [single(SHORT, "b", policy="s0")])
    assert r2.bots[0].live_at_cutoff == 0                                # the agent cancelled by itself


def test_start_wealth_and_scoring_are_exact_integer_subticks():
    r = run_episode(SHORT, "trend", 4, [single(SHORT, "b", policy="s1")])
    b = r.bots[0]
    assert isinstance(b.pnl_sub, int) and b.pnl == b.pnl_sub / 100
    assert b.scorable and abs(b.attribution["residual"]) < 1e-9


def test_attribution_with_a_gap_in_marks_stays_exact():
    fills = [(5, BUY, 99, 2, 0, 1, 1, 1, 1)]                    # one fill after the first mark
    out = decompose(fills, [0, 10, 20], [100.0, None, 102.0], 100, 102.0)
    assert out["wealth"] == pytest.approx(2 * 102 - 2 * 99)
    assert out["residual"] == pytest.approx(0.0)
    assert out["execution"] == pytest.approx(2 * (100 - 99)) and out["revaluation"] == pytest.approx(2 * 2)
