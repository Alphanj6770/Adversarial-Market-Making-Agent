"""CHECK 3: what the two rules may and may not do (docs/CHECK3_PLAN.md section 4)."""
import copy
import dataclasses
import math
import random

import pytest

from aegismm.agent.check3 import Check3Policy, RuleSpec, TouchHolder, decide
from aegismm.agent.policies import S4, Quote, make_policy
from aegismm.domain import BUY, SELL
from c3_helpers import PARENT, RETAIN, STEP, Table, ask_rule, mirrored, view

FM = PARENT.fill_model
KEEP = {(s, 0, 2, 1): 0.08 for s in (BUY, SELL)} | {(s, 1, 0, 0): 0.0485 for s in (BUY, SELL)}      # moving deeper is worth .00125 more
JUMP = {(s, 0, 2, 0): 0.03 for s in (BUY, SELL)} | {(s, -1, 0, 0): 0.09 for s in (BUY, SELL)}
sides = pytest.mark.parametrize("flip", [False, True])


def retain_view(age=0.8, **kw):
    return view(**{**dict(live=(100, None), order=((2, age), (0, 0.0)), cap=(9, 0), fee=0.0), **kw})


def step_view(**kw):
    return view(**{**dict(cap=(9, 0), fee=0.0), **kw})


def run(v, model, rule, flip, **kw):
    return ask_rule(mirrored(v) if flip else v, model, rule, **kw)


def px(q, flip):
    return q.ask_px if flip else q.bid_px


@sides
def test_both_rules_act_on_both_sides(flip):
    parent, d = run(retain_view(), Table(KEEP, 0.0), RETAIN, flip)
    live = 103 if flip else 100
    assert d.changed and d.side == (SELL if flip else BUY) and px(d.quote, flip) == live and abs(px(parent, flip) - live) == 1
    parent, d = run(step_view(), Table(JUMP, 0.0), STEP, flip)
    assert d.changed and px(d.quote, flip) - px(parent, flip) == d.side and d.p_effective > d.p_raw
    assert d.quote is not parent and d.quote.info is not parent.info and d.quote.info["policy"] == "check3"


@sides
@pytest.mark.parametrize("change, why", [
    (dict(order=((1, 0.8), (0, 0.0))), None), (dict(order=((2, 0.2), (0, 0.0))), "too_young"), (dict(bids=((100, 1),)), "alone_at_touch"),
    (dict(bid=101, ask=104, bids=((101, 5), (100, 5))), None), (dict(q=6), "inventory"), (dict(live=(None, None), order=((0, 0.0), (0, 0.0))), "no_live_order")])
def test_retain_needs_a_confirmed_shared_old_order_at_the_touch(flip, change, why):
    _, d = run(retain_view(**change), Table(KEEP, 0.0), RETAIN, flip)
    assert not d.changed and (why is None or why in dict(d.skipped).values())


@sides
def test_retain_refuses_a_stale_loss_even_if_it_saves_a_message(flip):
    """The order at the touch loses money on a fill; the bonus alone would have kept it."""
    m = Table({(s, 0, 2, 1): 0.001 for s in (BUY, SELL)}, 0.0)
    v = retain_view(age=5.0, loss=lambda s, d: 1.6 if d == 0 else 0.0)
    parent, d = run(v, m, RETAIN, flip)
    if px(parent, flip) is not None:
        assert dict(d.skipped)[SELL if flip else BUY] == "negative_edge"
    q = Quote(99, None, 1, 0, {"policy": "s4", "acts": ("deeper", "withdraw"), "G": 0.0})
    d = decide(retain_view(age=5.0, loss=lambda s, d: 1.6 if d == 0 else 0.0), q, m, RETAIN)
    assert dict(d.skipped)[BUY] == "negative_edge"


@sides
@pytest.mark.parametrize("change, why", [
    (dict(bids=((100, 3),)), "shallow_queue"), (dict(ask=101, asks=((101, 5),)), "spread"), (dict(q=6), "inventory"), (dict(ub=1), "not_fresh"),
    (dict(fee=1.0), "negative_edge"), (dict(loss=0.6), "negative_edge")])
def test_step_needs_a_deep_queue_room_and_a_positive_edge(flip, change, why):
    v = step_view(**{k: x for k, x in change.items() if not (flip and k == "ub")}, **({"ub": 1} if flip and "ub" in change else {}))
    q = S4(Table(JUMP, 0.001), joint=True).quote(mirrored(v) if flip else v)
    touch = {False: 100, True: v.bid + v.ask - 100}[flip]
    q = dataclasses.replace(q, **({"ask_px": touch, "ask_sz": 1} if flip else {"bid_px": touch, "bid_sz": 1}))
    w = mirrored(v) if flip else v
    from aegismm.agent.check3 import _leg, as_terms, pair_value
    m = Table(JUMP, 0.001)
    q.info.update(G=pair_value(as_terms(w)[2], w.q, _leg(w, m, BUY, q.bid_px)[0], _leg(w, m, SELL, q.ask_px)[0]))
    d = decide(w, q, m, STEP)
    assert not d.changed and dict(d.skipped)[SELL if flip else BUY] == why, d


def test_step_in_a_two_tick_market_is_legal_one_sided_and_cannot_lock_the_pair():
    m = Table(JUMP | {(s, -1, 0, 0): 0.5 for s in (BUY, SELL)}, 0.0)
    v = view(ask=102, asks=((102, 5),), fee=0.0, cap=(9, 0))
    q = Quote(100, None, 1, 0, {"policy": "s4", "acts": ("join", "withdraw"), "G": 0.03 * 1.0})
    # raw edge of the step is zero in a two-tick market without a forecast, so a forecast is needed
    v = dataclasses.replace(v, alpha=0.5)
    q.info["G"] = 0.03 * 1.5
    d = decide(v, q, m, STEP)
    assert d.changed and d.quote.bid_px == 101 < v.ask
    both = Quote(100, 101, 1, 1, {"policy": "s4", "acts": ("join", "improve"), "G": 0.0})
    w = dataclasses.replace(v, n_a=9)
    from aegismm.agent.check3 import _leg, pair_value
    both.info["G"] = pair_value(0.0, 0, _leg(w, m, BUY, 100)[0], _leg(w, m, SELL, 101)[0])
    d = decide(w, both, m, STEP)
    assert not d.changed and dict(d.skipped)[BUY] == "illegal_price"             # 101 is the other desired price


@pytest.mark.parametrize("change, why", [
    (dict(caps=(1, 1)), "reduce_only"), (dict(pend_a=1), "order_in_flight"), (dict(ask_order=(1, 0.1)), "order_in_flight"),
    (dict(tokens_frac=0.25), "message_budget")])
def test_ambiguous_states_leave_the_parent_alone(change, why):
    v = step_view()
    v = dataclasses.replace(v, ctx=dataclasses.replace(v.ctx, **change))
    parent, d = ask_rule(v, Table(JUMP, 0.0), STEP)
    assert d.quote is parent and d.reason == why


def test_first_view_after_a_gap_only_initializes():
    p = Check3Policy(PARENT.agent, FM, STEP)
    p.parent.model = Table(JUMP, 0.0)
    v = step_view()
    gap = dataclasses.replace(v, ctx=dataclasses.replace(v.ctx, epoch=1))
    got = [p.quote(x).info["policy"] for x in (v, v, v, gap, gap)]
    assert got == ["s4", "check3", "check3", "s4", "check3"] and p.stats()["overlay:after_gap"] == 2


def test_parent_fallback_and_missing_support_pass_through():
    v = step_view()
    s3 = make_policy("s3").quote(v)
    assert decide(v, s3, FM, STEP).reason == "parent_fallback" and decide(v, s3, FM, STEP).quote is s3
    m = Table(JUMP, 0.0, thin={(BUY, -1, 0, 0)})
    assert dict(ask_rule(v, m, STEP)[1].skipped)[BUY] == "unsupported"            # the parent's pool check passes, the cell does not
    m = Table(KEEP, 0.0, thin={(BUY, 0, 2, 1)})
    assert dict(ask_rule(retain_view(), m, RETAIN)[1].skipped)[BUY] == "unsupported"
    q = S4(Table(JUMP, 0.0), joint=True).quote(v)
    q.info["G"] += 1e-6
    assert decide(v, q, Table(JUMP, 0.0), STEP).reason == "score_mismatch"


@pytest.mark.parametrize("bad", [dict(mid=math.nan), dict(alpha=math.inf), dict(V=-1.0), dict(V=math.nan), dict(fee=math.nan), dict(loss=lambda s, d: math.nan),
                                 dict(q=0.5), dict(bid=100.0)])
def test_numeric_faults_withdraw_and_are_counted(bad):
    v = dataclasses.replace(step_view(), **bad)
    p = Check3Policy(PARENT.agent, FM, STEP)
    out = [p.quote(v) for _ in range(2)]
    assert all(q.bid_px is None and q.ask_px is None and (q.bid_sz, q.ask_sz) == (0, 0) for q in out) and p.stats()["nonfinite_withdraw"] == 2


@pytest.mark.parametrize("p", [1.5, -0.1, math.nan])
def test_probabilities_outside_the_unit_interval_withdraw(p):
    v = step_view()
    q = Quote(100, None, 1, 0, {"policy": "s4", "acts": ("join", "withdraw"), "G": 0.0})
    for cell in ((BUY, 0, 2, 0), (BUY, -1, 0, 0)):
        m = Table(JUMP | {cell: p}, 0.0)
        q.info["G"] = 0.03 * 1.5
        d = decide(v, q, m, STEP)
        assert d.fault or not d.changed
        if cell[1] == 0:
            assert d.fault


def test_unexpected_programming_errors_are_not_swallowed():
    p = Check3Policy(PARENT.agent, FM, STEP)
    with pytest.raises(TypeError):
        p.quote(dataclasses.replace(step_view(), loss=None))


def test_choice_between_two_sides():
    """Both sides may step. Larger gain first, then the side that reduces the position, then BUY."""
    m = Table({(s, 0, 2, 0): 0.05 for s in (BUY, SELL)} | {(s, -1, 0, 0): 0.075 for s in (BUY, SELL)}, 0.0)
    v = view(fee=0.0, bid=100, ask=105, asks=((105, 5),))
    _, d = ask_rule(v, m, STEP)
    assert d.side == BUY and dict(d.skipped) == {}
    assert ask_rule(dataclasses.replace(v, q=1), m, STEP)[1].side == SELL
    assert ask_rule(dataclasses.replace(v, q=-1), m, STEP)[1].side == BUY
    assert ask_rule(dataclasses.replace(v, alpha=-0.3), m, STEP)[1].side == SELL
    assert d.quote.ask_px == 105                                                  # one price changes, never two


def test_the_other_side_must_stand_still():
    v = step_view(live=(None, 103), order=((0, 0.0), (2, 1.0)), cap=(9, 9))
    q = Quote(100, 104, 1, 1, {"policy": "s4", "acts": ("join", "deeper"), "G": 0.0})
    from aegismm.agent.check3 import _leg, pair_value
    m = Table(JUMP, 0.01)
    q.info["G"] = pair_value(0.0, 0, _leg(v, m, BUY, 100)[0], _leg(v, m, SELL, 104)[0])
    assert dict(decide(v, q, m, STEP).skipped)[BUY] == "other_side_moves"


def random_table(r):
    """Plausible fill chances: better prices and older orders fill more often, with noise."""
    f = lambda d, k: min(1.0, r.uniform(0.3, 1.7) * {-1: 0.2, 0: 0.06, 1: 0.03, 2: 0.01}[d] * (1 + k))
    return Table({(s, d, b, k): f(d, k) for s in (BUY, SELL) for d in (-1, 0, 1, 2) for b in (0, 1, 2) for k in (0, 1)},
                 thin={(BUY, 0, 1, 1)} if r.random() < 0.1 else ())


def random_view(r):
    bid = r.randint(50, 60)
    ask = bid + r.randint(1, 6)
    lv = lambda top, s: tuple((top - s * i, r.randint(1, 9)) for i in range(r.randint(1, 3)))
    live, order, use = [], [], []
    for s, top in ((1, bid), (-1, ask)):
        st = r.choice((0, 0, 0, 2, 2, 2, 2, 2) * 2 + (1,))
        p = top - s * r.choice((0, 0, 0, 1, 2, -1)) if st else None
        if p is not None and not (p < ask if s > 0 else p > bid):
            p = top
        live.append(p)
        order.append((st, r.choice((0.0, 0.24, 0.25, 0.5, 1.0, 9.0)) if st else 0.0))
        use.append(int(st > 0))
    if live[0] is not None and live[1] is not None and live[0] >= live[1]:
        live[0], live[1] = bid, ask
    q = r.randint(-9, 9)
    pend = [int(r.random() < 0.05) for _ in range(2)]
    cap = (max(0, 10 - q - use[0] - pend[0]), max(0, 10 + q - use[1] - pend[1]))
    a, b = r.uniform(0, 0.8), r.uniform(0, 0.8)
    v = view(bid, ask, lv(bid, 1), lv(ask, -1), tuple(live), tuple(order), q, cap, r.choice((None,) * 9 + ((1, 1),)), r.uniform(0, 1), r.gauss(0, 0.5),
             lambda s, d: a if s > 0 else b, ub=use[0] + pend[0], ua=use[1] + pend[1], pend_b=pend[0], pend_a=pend[1], tokens_frac=r.choice((1.0,) * 9 + (0.2,)))
    return v


@pytest.mark.parametrize("rule", [RETAIN, STEP, RuleSpec("retain", bonus=0.5), RuleSpec("step", odds=20.0, buffer=0.0)])
def test_random_legal_views_change_one_price_by_one_tick_and_nothing_else(rule):
    r, n = random.Random(7), 0
    for _ in range(6000):
        v, m = random_view(r), r.choice((FM, random_table(r)))
        before = copy.deepcopy((v.ctx, v.bids, v.asks, v.q, sorted(m.n.items()), sorted(m.k.items())))
        q, d = ask_rule(v, m, rule)
        q0 = copy.deepcopy(q)
        assert decide(v, q, m, rule) == d and q == q0                            # pure
        assert before == (v.ctx, v.bids, v.asks, v.q, sorted(m.n.items()), sorted(m.k.items())) and not d.fault
        if not d.changed:
            assert d.quote is q
            continue
        n += 1
        new, old = (d.quote.bid_px, d.quote.ask_px), (q.bid_px, q.ask_px)
        i = 0 if d.side == BUY else 1
        assert new[1 - i] == old[1 - i] and abs(new[i] - old[i]) == 1 and type(new[i]) is int
        assert new[0] is None or new[0] < v.ask
        assert new[1] is None or new[1] > v.bid
        assert None in new or new[0] < new[1]
        assert (d.quote.bid_sz, d.quote.ask_sz) == tuple(int(p is not None) for p in new) and d.side * v.q < rule.q_stop
        assert v.ctx.caps is None and not (v.ctx.pend_b or v.ctx.pend_a) and 1 not in (v.ctx.bid_order[0], v.ctx.ask_order[0])
        if rule.rule == "retain":
            assert new[i] == (v.live_bid, v.live_ask)[i] and v.level(d.side, new[i]) >= 2
        else:
            assert (v.live_bid, v.live_ask)[i] is None and (v.n_b, v.n_a)[i] >= 1 and v.ask - v.bid >= 2
        assert d.gain > (0 if rule.rule == "retain" else rule.buffer)
    assert n > 20


def test_zero_parameters_are_the_parent():
    r = random.Random(3)
    for _ in range(4000):
        v = random_view(r)
        for rule in (RuleSpec(), RuleSpec("retain", bonus=0.0), RuleSpec("step", odds=1.0, buffer=0.0)):
            q, d = ask_rule(v, FM, rule)
            assert d.quote is q, (rule, d)


def test_replay_limit_changes_once():
    p = Check3Policy(PARENT.agent, FM, STEP, limit=1)
    p.parent.model = Table(JUMP, 0.0)
    assert [p.quote(step_view()).info["policy"] for _ in range(4)] == ["s4", "check3", "s4", "s4"]


@pytest.mark.parametrize("kw", [dict(rule="both"), dict(bonus=-1.0), dict(bonus=math.nan), dict(odds=0.0), dict(min_touch=0), dict(q_stop=2.0), dict(buffer=True)])
def test_rules_are_validated(kw):
    with pytest.raises(ValueError):
        RuleSpec(**kw)


@pytest.mark.parametrize("kw", [dict(policy="s4"), dict(size=2), dict(hysteresis=1), dict(min_gain=0.1)])
def test_only_the_tuned_parent_is_accepted(kw):
    with pytest.raises(ValueError):
        Check3Policy(dataclasses.replace(PARENT.agent, **kw), FM, RETAIN)


def test_research_rules_are_unknown_to_the_deployment_path():
    for n in ("check3", "retain_v1", "step_v1", "touch_holder"):
        with pytest.raises(ValueError):
            make_policy(n, FM)


def test_transfer_rival_on_fabricated_views():
    r = TouchHolder()
    order = lambda b, a: dict(order=(b, a))
    q = lambda **kw: (lambda x: (x.bid_px, x.ask_px))(r.quote(view(**kw)))
    assert q() == (100, 103)                                                      # joins at entry
    assert q(live=(99, 104), **order((2, 0.9), (2, 0.9))) == (99, 104)            # one tick away and young: held
    assert q(live=(99, 104), **order((2, 1.0), (2, 1.01))) == (99, 103)           # held up to one second
    assert q(live=(98, 103), **order((2, 0.1), (2, 0.1))) == (100, 103)           # two ticks away
    assert q(live=(99, 103), **order((1, 0.1), (2, 0.1))) == (100, 103)           # not confirmed
    assert q(live=(101, 102), **order((2, 0.1), (2, 0.1))) == (101, 102)
    assert q(ask=102, asks=((102, 5),), live=(101, 101), **order((2, 0.1), (2, 0.1))) == (100, 102)       # never locks itself
    assert q(q=5) == (None, 103) and q(q=-5) == (100, None) and q(q=4) == (100, 103)
