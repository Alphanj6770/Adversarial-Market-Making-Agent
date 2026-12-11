"""Reachable-position bounds under generated event interleavings."""
import random

import pytest

from aegismm.agent.orders import CANCEL_PENDING, DONE, LIVE, SENT, OrderManager
from aegismm.agent.risk import RiskGate
from aegismm.domain import BUY, SELL


def gate(Q=10):
    return RiskGate(Q, 1000.0, 1000.0, 10**15, 100)


def test_hand_example_from_spec():
    g = gate(10)
    om = OrderManager()
    for _ in range(2):
        o = om.new_order(BUY, 100, 1, 0, 0)
        o.state = LIVE
    q = 7
    ub, ua = om.exposure()
    assert ub == 2
    assert g.capacity(q, ub, ua)[0] == 1                      # one extra bid lot fits
    for o in om.active():
        om.on_cancel_requested(o)                             # cancel requested, still reserved
    assert g.capacity(q, *om.exposure())[0] == 1
    # one old lot fills: q -> 8 and U_b -> 1, same upper endpoint
    first = om.active()[0]
    om.on_fill(first.cid, 1)
    q = 8
    assert om.exposure()[0] == 1 and g.reachable(q, *om.exposure())[1] == 9
    assert g.within_limits(q, *om.exposure())


def test_reachable_interval_endpoints_example():
    g = gate(10)
    assert g.reachable(7, 2, 0) == (7, 9)
    assert g.capacity(7, 2, 0) == (1, 10 + 7)


@pytest.mark.parametrize("seed", range(40))
def test_random_interleavings_never_breach(seed):
    rng = random.Random(seed)
    Q = rng.choice((2, 3, 5, 10))
    g = gate(Q)
    om = OrderManager()
    q = 0
    cash = 0
    venue: dict[int, dict] = {}      # cid -> {"rem": int, "state": ...}
    for step in range(400):
        op = rng.choice(("submit", "submit", "ack", "fill", "cancel", "cancel_ack", "reject"))
        ub, ua = om.exposure()
        if op == "submit":
            side = rng.choice((BUY, SELL))
            want = rng.randint(1, 3)
            ap = g.approve(want if side == BUY else 0, want if side == SELL else 0, q, ub, ua, cash,
                           om.reserved_buy_sub(100, 10), 100, 10)
            n = ap.n_b if side == BUY else ap.n_a
            if n > 0:
                o = om.new_order(side, 100, n, step, 0)
                venue[o.cid] = {"rem": n, "live": None, "cancel": False, "cum": 0}
        elif om.active():
            o = rng.choice(om.active())
            v = venue[o.cid]
            if op == "ack" and o.state == SENT and v["live"] is None:
                v["live"] = True
                om.on_ack(o.cid)
            elif op == "reject" and o.state == SENT and v["live"] is None and v["cum"] == 0:
                v["live"] = False
                om.on_reject(o.cid)
            elif op == "fill" and v["live"] and v["rem"] > 0:
                n = rng.randint(1, v["rem"])
                v["rem"] -= n
                v["cum"] += n
                q += o.side * n
                om.on_fill(o.cid, n)
                if v["rem"] == 0:
                    v["live"] = False
            elif op == "cancel" and o.state == LIVE:
                om.on_cancel_requested(o)
                v["cancel"] = True
            elif op == "cancel_ack" and v["cancel"]:
                v["live"] = False
                om.on_cancel_ack(o.cid, v["cum"])
        ub, ua = om.exposure()
        assert g.within_limits(q, ub, ua), (seed, step, q, ub, ua)
        assert abs(q) <= Q
