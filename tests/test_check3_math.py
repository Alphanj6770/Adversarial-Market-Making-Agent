"""CHECK 3: the formulas of docs/CHECK3_PLAN.md against its hand examples and against brute force."""
import itertools
import math
import random

import pytest

from aegismm.agent.check3 import pair_value, raise_odds, standalone_edge
from aegismm.config import AgentCfg
from aegismm.domain import BUY, SELL, Instrument
from aegismm.evaluation.metrics import worst_tail_mean
from aegismm.evaluation.scoring import liquidate
from aegismm.quant.queueing import cancel_ahead_pmf, fifo_trade
from aegismm.quant.tail import fractional_es
from aegismm.sim.book import Book
from c3_helpers import RETAIN, STEP, Table, ask_rule, view


def enumerated(kappa, q, b, a, u):
    """G from the four joint outcomes, without the closed form."""
    (pb, mb), (pa, ma) = b, a
    risk = lambda x: kappa * x * x / 2
    return sum(p * ((mb if x else 0) + (ma if y else 0) - risk(q + x - y) + risk(q))
               for p, x, y in ((1 - pb - pa + u, 0, 0), (pb - u, 1, 0), (pa - u, 0, 1), (u, 1, 1)))


def test_pair_value_equals_the_enumeration_at_the_lower_joint_bound_and_the_hand_examples():
    r = random.Random(1)
    for _ in range(500):
        pb, pa, q, k = r.random(), r.random(), r.randint(-10, 10), r.random()
        b, a = (pb, r.gauss(0, 2)), (pa, r.gauss(0, 2))
        u = max(0.0, pb + pa - 1)
        g = pair_value(k, q, b, a)
        assert g == pytest.approx(enumerated(k, q, b, a, u), abs=1e-12)
        assert g <= enumerated(k, q, b, a, min(pb, pa)) + 1e-12                   # the bound is conservative
    risk = lambda pb, pa, q=2, k=0.1: -pair_value(k, q, (pb, 0.0), (pa, 0.0))
    assert risk(0.8, 0.6) == pytest.approx(0.07) and risk(1, 1) == pytest.approx(0.0) and risk(0, 1) == pytest.approx(-0.15)
    assert standalone_edge(0.1, 2, SELL, -0.1) > 0                                # a reducing sale may have a negative immediate edge


def test_odds_multiplier():
    assert raise_odds(0.0, 1.5) == 0.0 and raise_odds(1.0, 1.5) == 1.0 and raise_odds(0.3, 1.0) == pytest.approx(0.3)
    assert raise_odds(0.2135, 1.5) == pytest.approx(0.2895, abs=2e-4)
    for p in (1e-9, 0.01, 0.5, 0.99, 1 - 1e-9):
        x = raise_odds(p, 1.5)
        assert p < x < 1 and x / (1 - x) == pytest.approx(1.5 * p / (1 - p))


def test_step_break_even_of_the_specification():
    """Join net edge e, one tick sacrificed, P .0275 -> .2135. e = 1.12 fails the buffer, e = 1.13 passes it."""
    for e, raw_gain, acts in ((1.12, 0.02562 - 0.03080, False), (1.13, None, True)):
        b0, b1, eff = 0.0275 * e, 0.2135 * (e - 1), raise_odds(0.2135, 1.5) * (e - 1)
        if raw_gain is not None:
            assert b1 - b0 == pytest.approx(raw_gain, abs=1e-5) and eff == pytest.approx(0.03472, abs=3e-5)
        assert b1 < b0 and (eff - b0 > 0.005) is acts
        # the same numbers through the rule: V = 0, so the only terms are edge and probability; mid 101.5, join 100, fee makes e
        m = Table({(BUY, 0, 2, 0): 0.0275, (BUY, -1, 0, 0): 0.2135}, default=0.0)
        v = view(fee=1.5 - e)
        parent, d = ask_rule(v, m, STEP)
        assert parent.bid_px == 100 and d.changed is acts
        if acts:
            assert (d.quote.bid_px, d.side) == (101, BUY) and d.g_raw < d.g_parent < d.g_parent + d.gain
            assert d.gain == pytest.approx(raise_odds(0.2135, 1.5) * (e - 1) - 0.0275 * e)


@pytest.mark.parametrize("age, g_keep, gain", [(0.5, 0.114, 0.004), (0.25, 0.114, -0.001), (5.0, 0.099, -0.001), (1.0, 0.1001, 0.0001)])
def test_retention_bonus_of_the_specification(age, g_keep, gain):
    """The parent wants to move one tick deeper (worth .120); the live order at the touch is worth g_keep."""
    v = view(live=(100, None), order=((2, age), (0, 0.0)), cap=(9, 0), fee=0.0)
    m = Table({(BUY, 0, 2, 1): g_keep / 1.5, (BUY, 1, 0, 0): 0.120 / 2.5}, default=0.0)
    parent, d = ask_rule(v, m, RETAIN)
    assert parent.bid_px == 99 and d.changed is (gain > 0)
    if gain > 0:
        assert d.quote.bid_px == 100 and d.gain == pytest.approx(gain) and d.g_raw - d.g_parent < 0


def test_two_part_fill_fixture_and_its_mirror():
    """Buys at 99 when m = 100 and when m = 101, both sold at 100 with taker fees: 2.8 edge + 1 revaluation - 2.4 residual."""
    for s in (1, -1):
        inst, w0 = Instrument(), 12_345
        px = lambda p: 100 + s * (p - 100)
        cash, q, m, edge, reval = w0, 0, px(100), 0.0, 0.0
        for mark, price in ((100, 99), (101, 99)):
            reval += q * (px(mark) - m)
            m = px(mark)
            q += s
            cash -= s * px(price) * 100 + 10
            edge += s * (m - px(price)) - 0.1
        book = Book(inst)
        book.limit(1, 1, BUY if s > 0 else SELL, 100, 2, True)
        book.limit(1, 2, SELL if s > 0 else BUY, px(102), 2, True)
        L = liquidate(book, 100, cash, q, inst, float(m), 5.0, w0)
        residual = L.terminal_pnl_sub / 100 - ((cash - w0) / 100 + q * m)
        assert (edge, reval, residual) == (pytest.approx(2.8), pytest.approx(1.0), pytest.approx(-2.4)) and L.terminal_pnl_sub == 140
        with pytest.raises(ValueError):
            liquidate(book, 100, cash, q, inst, None, 5.0, w0)


def test_partial_depth_is_valued_with_the_stress_penalty():
    inst = Instrument()
    b = Book(inst)
    b.limit(1, 1, BUY, 100, 1, True)
    L = liquidate(b, 100, 0, 3, inst, 100.5, 5.0)
    assert (L.unliquidated, L.terminal_pnl_sub) == (2, 100 * 100 - 20 + 2 * (10050 - 500))


def test_tail_definitions_differ_and_are_both_named():
    xs = [-10.0, -4.0] + [0.0] * 28
    assert fractional_es(xs, 0.05) == pytest.approx(-8.0) and worst_tail_mean(xs)[0] == pytest.approx(-7.0)
    assert fractional_es([3.0, -2.0], 0.05) == pytest.approx(-2.0)


def test_fifo_and_uniform_cancellation_oracle():
    assert [fifo_trade(3, 1, 2), fifo_trade(1, 1, 1), fifo_trade(0, 1, 1)] == [(0, 1, 1), (0, 0, 1), (1, 0, 0)]
    pmf = cancel_ahead_pmf(3, 5, 2)
    left = {3 - k: p for k, p in pmf.items()}
    assert set(left) == {1, 2, 3} and sum(k * p for k, p in left.items()) == pytest.approx(1.8)
    brute = [sum(i < 3 for i in c) for c in itertools.combinations(range(5), 2)]
    assert {k: brute.count(k) / len(brute) for k in set(brute)} == pytest.approx(pmf)


def test_units_of_the_risk_coefficient():
    from aegismm.agent.policies import as_terms
    v = view(V=0.5, cfg=AgentCfg(policy="s4_joint", gamma=0.006))
    assert as_terms(v)[2] == pytest.approx(0.006 * 0.5 * 60) and as_terms(v)[0] == 0.0 and math.isfinite(as_terms(v)[1])
