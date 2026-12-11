"""P0-1: credit must reserve every executable buy at ITS OWN limit price plus worst-case fees."""
from aegismm.agent.orders import LIVE
from aegismm.domain import BUY, SELL, SubmitOrder

from harness import book, engine


def _setup(credit_sub, old_bid=120):
    e = engine("s0", h0=1.0, credit_sub=credit_sub, Q=10)
    old = e.orders.new_order(BUY, old_bid, 1, 0, 0)
    old.state = LIVE
    e.on_event(book(0, 1, bid=100, ask=102), 0)     # market moved down; S0 now wants bid 100
    return e


def _buys(acts):
    return [a for a in acts if isinstance(a, SubmitOrder) and a.side == BUY]


def test_old_bid_120_new_bid_100_tight_credit_rejects_new_lot():
    # old 1@120 (12000 + 10 fee) stays reserved while its cancel is pending; new 1@100 needs 10010
    e = _setup(credit_sub=21_000)
    acts = e.decide(0)
    assert _buys(acts) == []


def test_new_bid_credit_includes_maker_fee():
    e = engine("s0", h0=1.0, credit_sub=10_000, Q=10)       # principal 10000 fits, fee 10 does not
    e.on_event(book(0, 1, bid=100, ask=102), 0)
    assert _buys(e.decide(0)) == []


def test_exact_boundary_is_accepted():
    e = _setup(credit_sub=22_020)                           # 12010 + 10010
    assert len(_buys(e.decide(0))) == 1
