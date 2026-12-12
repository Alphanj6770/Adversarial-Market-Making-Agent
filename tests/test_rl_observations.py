"""Causality and schema of the observation; legality and alias rules of the catalogues."""
import dataclasses
import math

import pytest

from aegismm.agent.catalog import DIRECT_IDS, HYBRID_IDS, Catalog, FrozenFillModel
from aegismm.agent.engine import AgentEngine
from aegismm.agent.observation import DIM, FIELDS, ObservationBuilder, observation_schema
from aegismm.agent.policies import Context, View, make_policy
from aegismm.config import AgentCfg
from aegismm.domain import BUY, SELL
from aegismm.evaluation.runner import run_episode, stable_seed
from rl_helpers import CFG, CHILDREN, FAULTS, FM, SEED, bot, child_bot, net, NORM, spec


def view(bid=1000, ask=1003, live=(None, None), q=0, n_b=9, n_a=9, caps=None, now=1_000_000, remaining=100.0, **ctx):
    c = Context(x0=(0.1, 0.2, 0.1), ub=0, ua=0, pend_b=0, pend_a=0, bid_order=(0, 0.0), ask_order=(0, 0.0), tokens_frac=1.0,
                credit_lots=1e6, recv_age_s=0.0, source_age_s=0.005, trade_age_s=None, epoch=0, elapsed_s=now / 1e6, fills=0,
                caps=caps, loss_weight=(0.0, 0.0))
    c = dataclasses.replace(c, **ctx)
    return View(now=now, remaining_s=remaining, mid=(bid + ask) / 2, bid=bid, ask=ask, bsz=3, asz=3, bids=((bid, 3),),
                asks=((ask, 3),), q=q, V=0.64, alpha=0.3, n_b=n_b, n_a=n_a, fee=0.1, cfg=CHILDREN["s4_joint"],
                live_bid=live[0], live_ask=live[1], loss=lambda s, d: 0.2, rng=None, ctx=c)


def menu(kind="hybrid", **kw):
    v = view(**kw)
    return v, Catalog(kind, CHILDREN, FM).menu(v)


def test_decisions_depend_only_on_delivered_history():
    """Replay the delivered events of a real episode into a fresh engine that has never seen a simulator."""
    for cfg in (CFG, FAULTS):
        s = bot(spec("network", nets=(net(seed=1), net(seed=2)), gate={"margin": 0.0, "c": 0.5}, **NORM))
        log: list = []                                        # one list: exact interleaving of events and decisions
        run_episode(cfg, "trend", SEED, [s], tap={"x": {"events": log, "decisions": log}})
        eng = AgentEngine(s.cfg, cfg.instrument, make_policy(s.cfg.policy, rl=s.rl), seed=stable_seed(SEED, "x"),
                          t_end_us=int(cfg.sim.episode_s * 1e6))
        n = 0
        for t, item in log:
            if isinstance(item, list):
                assert eng.decide(t) == item
                n += 1
            elif t < int(cfg.sim.episode_s * 1e6):
                eng.on_event(item, t)
        assert n == 180


def test_future_events_do_not_change_past_decisions():
    s = bot(spec("network", nets=(net(seed=3),), **NORM))
    long, short = {}, {}
    run_episode(CFG, "burst", SEED, [s], tap=long)
    import aegismm.sim.scenarios as sc
    orig = sc.build_plan

    def changed(*a, **k):
        p = orig(*a, **k)
        cut = len(p.F) // 2
        p.F = p.F[:cut] + [f + 25.0 for f in p.F[cut:]]          # a different future of the hidden fundamental
        return p
    import aegismm.evaluation.runner as rn
    rn.build_plan = changed
    try:
        run_episode(CFG, "burst", SEED, [s], tap=short)
    finally:
        rn.build_plan = orig
    half = int(CFG.sim.episode_s * 1e6) // 2
    a = [d for d in long["x"]["decisions"] if d[0] < half]
    b = [d for d in short["x"]["decisions"] if d[0] < half]
    assert a == b and long["x"]["decisions"] != short["x"]["decisions"]


def test_context_and_view_carry_no_privileged_field():
    names = {f.name for f in dataclasses.fields(Context)} | {f.name for f in dataclasses.fields(View)}
    assert not names & {"F", "regime", "seed", "plan", "ex", "ledger", "latency", "opponents", "owner"}


def test_schema_is_fixed_and_vectors_are_bounded():
    assert len(set(FIELDS)) == DIM and observation_schema()["sha256"] == observation_schema()["sha256"]
    b = ObservationBuilder(CHILDREN["s2_fee"])
    v, m = menu()
    x = b.build(v, m)
    assert len(x) == DIM and all(math.isfinite(f) and abs(f) <= 5 for f in x)
    assert x[FIELDS.index("move_5s_ok")] == 0.0
    x = ObservationBuilder(CHILDREN["s2_fee"]).build(dataclasses.replace(v, V=1e300), m)
    assert all(math.isfinite(f) and abs(f) <= 5 for f in x)                    # large but finite: clipped
    for bad in (dict(V=float("nan")), dict(alpha=float("inf")), dict(alpha=float("nan"))):
        with pytest.raises(FloatingPointError):                               # not finite: never disguised as a 0
            ObservationBuilder(CHILDREN["s2_fee"]).build(dataclasses.replace(v, **bad), m)


def test_moves_need_history_and_a_gap_clears_it():
    b = ObservationBuilder(CHILDREN["s2_fee"])
    i, ok = FIELDS.index("move_1s/2"), FIELDS.index("move_1s_ok")
    cat = Catalog("hybrid", CHILDREN, FM)
    for n in range(5):
        v = view(bid=1000 + n, ask=1003 + n, now=1_000_000 + n * 250_000)
        x = b.build(v, cat.menu(v))
    assert x[ok] == 1.0 and x[i] == pytest.approx(4 / 2)
    v = view(bid=1010, ask=1013, now=2_250_000, epoch=1)
    x = b.build(v, cat.menu(v))
    assert x[ok] == 0.0 and x[i] == 0.0


# ------------------------------------------------------------------ catalogue
def test_withdraw_is_always_legal_and_aliases_collapse_to_the_lowest_id():
    for kind in ("hybrid", "direct"):
        for kw in ({}, dict(n_b=0, n_a=0), dict(caps=(0, 0)), dict(bid=1000, ask=1001), dict(live=(999, 1004))):
            v, m = menu(kind, **kw)
            assert m.mask[0] and m.rep[0] == 0
            from aegismm.agent.catalog import _effective
            eff = [_effective(v, *m.quotes[i]) for i, ok in enumerate(m.mask) if ok]
            assert len(set(eff)) == len(eff)
            for i, r in enumerate(m.rep):
                assert (r == -1) == (m.quotes[i] is None)
                assert r == -1 or (r <= i and m.mask[r])


def test_no_capacity_or_flat_drain_leaves_only_withdraw():
    for kw in (dict(n_b=0, n_a=0), dict(caps=(0, 0))):
        for kind in ("hybrid", "direct"):
            assert sum(menu(kind, **kw)[1].mask) == 1


def test_reduce_only_and_capacity_void_exactly_one_side():
    v, m = menu("direct", caps=(0, 3), q=3)
    assert all(DIRECT_IDS[i].startswith("withdraw/") for i, ok in enumerate(m.mask) if ok) and sum(m.mask) > 1
    v, m = menu("direct", n_b=0, live=(1000, None))           # keeping reserved exposure needs no new capacity
    assert {DIRECT_IDS[i].split("/")[0] for i, ok in enumerate(m.mask) if ok} == {"withdraw", "keep"}


def test_direct_prices_are_passive_in_band_and_never_cross_each_other():
    for bid, ask in ((1000, 1001), (1000, 1002), (1, 2), (999_999, 1_000_000)):
        v, m = menu("direct", bid=bid, ask=ask)
        v = dataclasses.replace(v, price_max=1_000_000)
        for q in (Catalog("direct", CHILDREN, FM).menu(v).quotes):
            if q is None:
                continue
            b, a = q
            assert b is None or (1 <= b < ask)
            assert a is None or (bid < a <= 1_000_000)
            assert b is None or a is None or b < a


def test_keep_needs_a_working_quote():
    assert menu()[1].quotes[HYBRID_IDS.index("keep")] is None
    assert menu(live=(999, None))[1].quotes[HYBRID_IDS.index("keep")] == (999, None)


def test_enumeration_is_pure_and_children_match_standalone_policies():
    v = view(live=(1000, 1003))
    cat = Catalog("hybrid", CHILDREN, FM)
    assert cat.menu(v).quotes == cat.menu(v).quotes
    s4 = make_policy("s4_joint", FM).quote(v)
    assert cat.menu(v).children["s4_joint"] == (s4.bid_px if s4.bid_sz else None, s4.ask_px if s4.ask_sz else None)
    assert cat.child_quotes(dataclasses.replace(v, alpha=3.0))["s2_fee"] == cat.child_quotes(v)["s2_fee"]   # no forecast in S2


def test_missing_fill_model_disables_s4_instead_of_relabelling_it():
    m = Catalog("hybrid", CHILDREN, None).menu(view())
    assert all(m.quotes[HYBRID_IDS.index(n)] is None for n in ("s4_joint", "s4_bid_only", "s4_ask_only")) and m.incumbent == -1


def test_frozen_fill_model_is_the_same_estimate():
    f = FrozenFillModel(FM)
    for key in [*FM.n, (BUY, -1, 0, 1), (SELL, 2, 2, 0)]:
        assert f.p(key) == FM.p(key) == f.p(key)
    with pytest.raises(TypeError):
        f.add((BUY, 0, 0, 0), True)


@pytest.mark.parametrize("kind", ["hybrid", "direct"])
def test_random_legal_actions_never_break_a_hard_limit(kind):
    s = bot(spec(kind=kind))
    tight = dataclasses.replace(s, cfg=dataclasses.replace(s.cfg, Q=2, msgs_per_s=3.0, msg_burst=4.0))
    for cfg in (CFG, FAULTS):
        for b in (s, tight):
            r = run_episode(cfg, "thin", SEED, [b]).bots[0]
            assert r.hard_violations == r.violation_events == 0 and r.invariant_checks > 0 and r.max_abs_inv <= b.cfg.Q
