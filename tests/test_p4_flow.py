"""Controlled arrivals, the public competition tracker and the unseen rivals."""
import dataclasses

import pytest

from aegismm.agent.catalog import FrozenFillModel
from aegismm.agent.competition import CompetitionTracker
from aegismm.agent.orders import CANCEL_PENDING, DONE, LIVE, OrderManager
from aegismm.agent.policies import S4, View
from aegismm.agent.research import Improver, RefillResponder, S4Variant, SizedS2, Variant
from aegismm.config import AgentCfg
from aegismm.domain import BUY, SELL, BookUpdate, PublicTrade
from aegismm.evaluation import attribution as att
from aegismm.evaluation import flow_sweep as fs
from aegismm.evaluation.p4_run import Task, run_task
from aegismm.evaluation.runner import EpisodeSession, run_episode
from aegismm.sim.scenarios import build_plan
from rl_helpers import CFG, CHILDREN, FM, SEED, child_bot

S = 1_000_000


# ---------------------------------------------------------------- arrivals
def test_clock_side_and_noise_draws_do_not_depend_on_the_informed_share():
    a, b, c = (fs.attempts(fs.CELLS[n], SEED, 45 * S) for n in ("pi05", "pi20", "pi50"))
    assert [(t, d, z) for t, _, d, z in a] == [(t, d, z) for t, _, d, z in b] == [(t, d, z) for t, _, d, z in c]
    ia, ib, ic = ({t for t, inf, *_ in x if inf} for x in (a, b, c))
    assert ia < ib < ic                                                       # nested informed sets
    assert not any(inf for _, inf, *_ in fs.attempts(fs.CELLS["pi0"], SEED, 45 * S))
    assert len({t for t, *_ in a}) == len(a)


def test_transform_keeps_F_makers_and_total_attempts():
    plan = build_plan("balanced", SEED, CFG.sim)
    for c in fs.CORE:
        p = fs.transform(c, SEED, plan)
        assert p.F == plan.F and p.makers == plan.makers
        assert len(p.noise) + len(p.informed) == len(fs.attempts(c, SEED, plan.T_us))
        assert all(q == c.qty for *_, q in p.noise) and all(x[1] == c.qty for x in p.informed)


def test_exact_signal_zero_noise_and_lag():
    plan = build_plan("jump_reversal", SEED, CFG.sim)
    assert all(eps == 0.0 for *_, eps in fs.transform(fs.CELLS["pi50"], SEED, plan).informed)
    lag = fs.transform(dataclasses.replace(fs.CELLS["pi50"], lag_ms=300.0), SEED, plan)
    assert all(plan.f_at(t) + eps == pytest.approx(plan.f_at(max(0, t - 300_000))) for t, *_, eps in lag.informed)
    slow = fs.transform(fs.CELLS["slow_cancel"], SEED, plan)
    assert [b["extra_cancel_ms"] - a["extra_cancel_ms"] for a, b in zip(plan.segments, slow.segments)] == [300.0] * len(plan.segments)


def test_invalid_cells_are_refused():
    for kw in (dict(pi=1.1), dict(rate=0), dict(sd=-1), dict(qty=0), dict(lag_ms=-1), dict(qty=1.5)):
        with pytest.raises(ValueError):
            fs.FlowCell("x", **kw)


def test_hooks_absent_means_the_legacy_episode():
    specs = [child_bot("s2_fee", "a")]
    a = run_episode(CFG, "balanced", SEED, specs)
    log = []
    s = EpisodeSession(CFG, "balanced", SEED, specs, participants=fs.traced(log), sink=att.VenueTrace())
    s.k.run(s.T)
    assert s.finalize().digest == a.digest and log                            # tracing observes, never alters


def test_attempt_ledger_separates_attempts_submissions_and_hits():
    r = run_task(CFG, {"a": child_bot("s4_joint", "a")}, Task("flow", "balanced", SEED, ("a",), flow="pi50", detail=True))[0]
    assert r["att_informed"] >= r["sub_informed"] >= r["exec_informed"] >= r["hits_informed"]
    assert r["att_informed"] > r["sub_informed"]                              # informed traders abstain inside the spread
    assert r["att_noise"] == r["sub_noise"] >= r["exec_noise"] >= r["hits_noise"] > 0
    assert r["market_lots_noise"] >= r["lots_noise"]
    assert r["f_edge"] + r["f_reval"] + r["f_liq"] == pytest.approx(r["pnl"])
    assert sum(f["qty"] for f in r["_fills"]) == r["lots"]


# ---------------------------------------------------------------- public tracker
def bk(t, bid=(100, 5), ask=(103, 5)):
    return BookUpdate(t, t, (bid, (bid[0] - 1, 4)), (ask, (ask[0] + 1, 4)))


def test_refill_and_depletion_are_separate_and_decay():
    tr, om = CompetitionTracker(), OrderManager()
    assert tr.z(BUY, 0) == (0.0, 0.0)
    tr.on_public(bk(0), 0, om, 0)
    tr.on_public(bk(S, (100, 8)), S, om, 0)
    z, ok = tr.z(BUY, S)
    assert ok == 1.0 and z == pytest.approx(3 / 4)                             # R=3, D=0
    tr.on_public(bk(2 * S, (100, 2)), 2 * S, om, 0)
    assert tr.z(BUY, 2 * S)[0] == pytest.approx((1.5 - 6) / (1 + 1.5 + 6))
    assert tr.z(SELL, 2 * S) == (0.0, 1.0)


def test_price_change_resets_one_side_and_gap_resets_everything():
    tr, om = CompetitionTracker(), OrderManager()
    tr.on_public(bk(0), 0, om, 0)
    tr.on_public(bk(S, (100, 9), (103, 9)), S, om, 0)
    tr.on_public(bk(2 * S, (101, 9), (103, 9)), 2 * S, om, 0)
    assert tr.z(BUY, 2 * S) == (0.0, 0.0) and tr.z(SELL, 2 * S)[1] == 1.0
    assert tr.moves(BUY, 2 * S) == 1.0
    tr.on_public(bk(3 * S), 3 * S, om, 1)                                      # a new feed epoch
    assert tr.z(SELL, 3 * S) == (0.0, 0.0) and tr.moves(BUY, 3 * S) == 0.0
    tr.on_public(BookUpdate(4 * S, 4, ((100, 1),), ()), 4 * S, om, 1)          # one-sided book
    assert tr.z(BUY, 4 * S) == (0.0, 0.0)


def test_own_size_is_removed_and_ambiguous_updates_are_skipped():
    tr, om = CompetitionTracker(), OrderManager()
    tr.on_public(bk(0), 0, om, 0)
    o = om.new_order(BUY, 100, 2, 1, 0)                                        # in flight: the book may or may not hold it
    tr.on_public(bk(S, (100, 7)), S, om, 0)
    assert tr.z(BUY, S)[1] == 0.0
    o.state = LIVE
    tr.on_public(bk(2 * S, (100, 7)), 2 * S, om, 0)                            # the signature changed, so still no claim
    assert tr.z(BUY, 2 * S)[1] == 0.0
    tr.on_public(bk(3 * S, (100, 9)), 3 * S, om, 0)
    assert tr.z(BUY, 3 * S) == (pytest.approx(2 / 3), 1.0)                     # 2 external lots joined
    o.state = CANCEL_PENDING
    tr.on_public(bk(4 * S, (100, 1)), 4 * S, om, 0)
    assert tr.z(BUY, 4 * S)[0] == pytest.approx(1 / 2)                         # decayed only: R = 1


def finish(om, o):
    o.state = DONE
    om._active.pop(o.cid)


@pytest.mark.parametrize("ours", [True, False])
def test_own_fills_are_not_rival_depletion(ours):
    """The book shows a trade 1 ms before our fill report. Five lots, one of them ours; one lot trades."""
    tr, om = CompetitionTracker(), OrderManager()
    o = om.new_order(BUY, 100, 1, 1, 0)
    o.state = LIVE
    for t in (0, S):
        tr.on_public(bk(t, (100, 5)), t, om, 0)
    assert tr.z(BUY, S) == (0.0, 1.0)
    tr.on_public(PublicTrade(2 * S, 2, 100, 1, SELL), 2 * S + 5000, om, 0)
    tr.on_public(bk(2 * S, (100, 4)), 2 * S + 5000, om, 0)
    assert tr.side[BUY].D == 1.0                                               # until the report comes it looks external
    if ours:
        finish(om, o)
        assert tr.z(BUY, 2 * S + 6000) == (0.0, 1.0)                           # corrected before the next decision
    tr.on_public(bk(2 * S + 60_000, (100, 4)), 2 * S + 65_000, om, 0)
    assert tr.side[BUY].D == pytest.approx(0.0 if ours else 2.0 ** -0.06)
    tr.on_public(bk(3 * S, (100, 2)), 3 * S, om, 0)                            # later external changes count as before
    assert tr.side[BUY].D == pytest.approx(2.0 + (0.0 if ours else 0.5))


def test_a_fill_reported_before_the_book_needs_no_correction():
    tr, om = CompetitionTracker(), OrderManager()
    o = om.new_order(BUY, 100, 1, 1, 0)
    o.state = LIVE
    for t in (0, S):
        tr.on_public(bk(t, (100, 5)), t, om, 0)
    tr.on_public(PublicTrade(2 * S, 2, 100, 1, SELL), 2 * S, om, 0)
    finish(om, o)
    tr.on_public(bk(2 * S, (100, 6)), 2 * S + 1, om, 0)                        # 4 others before, 6 now: two lots joined
    assert (tr.side[BUY].R, tr.side[BUY].D) == (2.0, 0.0)


def test_a_fill_hidden_by_a_refill_is_still_found():
    """The book that shows our fill also shows a new lot: displayed size is unchanged, but one external lot joined."""
    tr, om = CompetitionTracker(), OrderManager()
    o = om.new_order(BUY, 100, 1, 1, 0)
    o.state = LIVE
    for t in (0, S):
        tr.on_public(bk(t, (100, 5)), t, om, 0)
    tr.on_public(PublicTrade(2 * S, 2, 100, 1, SELL), 2 * S, om, 0)
    tr.on_public(bk(2 * S, (100, 5)), 2 * S, om, 0)
    finish(om, o)
    assert tr.z(BUY, 2 * S) == (0.5, 1.0) and tr.side[BUY].ext == 5


def test_a_trade_already_in_the_book_does_not_advance_the_queue_twice():
    """Under feed jitter the book can arrive before the trade it contains."""
    tr, om = CompetitionTracker(), OrderManager()
    tr.on_public(bk(0, (100, 10)), 0, om, 0)
    o = om.new_order(BUY, 100, 1, 1, 0)
    tr.on_public(bk(S, (100, 10)), S, om, 0)
    o.state = LIVE
    tr.on_public(bk(2 * S, (100, 11)), 2 * S, om, 0)
    assert tr.ahead(o.cid) == 10.0
    tr.on_public(bk(3 * S, (100, 7)), 3 * S, om, 0)                            # four lots left: the estimate assumes cancels
    tr.on_public(PublicTrade(3 * S, 3, 100, 4, SELL), 3 * S + 9, om, 0)        # late print of the trade behind that book
    assert tr.ahead(o.cid) == 6.0


def test_a_cancel_during_a_trade_stays_ambiguous():
    tr, om = CompetitionTracker(), OrderManager()
    o = om.new_order(BUY, 100, 1, 1, 0)
    o.state = LIVE
    for t in (0, S):
        tr.on_public(bk(t, (100, 5)), t, om, 0)
    tr.on_public(PublicTrade(2 * S, 2, 100, 1, SELL), 2 * S, om, 0)
    o.state = CANCEL_PENDING
    tr.on_public(bk(2 * S, (100, 4)), 2 * S, om, 0)
    finish(om, o)
    tr.on_public(bk(3 * S, (100, 4)), 3 * S, om, 0)                            # filled or cancelled: cannot be told from the book
    assert tr.side[BUY].D == 0.0 and tr.side[BUY].trade is None


def test_queue_estimate_removes_trades_from_the_front_once():
    tr, om = CompetitionTracker(), OrderManager()
    tr.on_public(bk(0, (100, 6)), 0, om, 0)
    o = om.new_order(BUY, 100, 1, 1, 0)
    tr.on_public(bk(S, (100, 6)), S, om, 0)
    o.state = LIVE
    tr.on_public(bk(2 * S, (100, 7)), 2 * S, om, 0)
    assert tr.ahead(o.cid) == 6.0
    tr.on_public(PublicTrade(3 * S, 3, 100, 2, SELL), 3 * S, om, 0)
    tr.on_public(bk(3 * S + 1, (100, 5)), 3 * S + 1, om, 0)                    # the same two lots leave the book
    assert tr.ahead(o.cid) == 4.0
    tr.on_public(bk(4 * S, (100, 3)), 4 * S, om, 0)                            # two lots cancelled out of 4 external, all ahead
    assert tr.ahead(o.cid) == 2.0
    tr.on_public(PublicTrade(5 * S, 5, 100, 9, BUY), 5 * S, om, 0)             # an ask trade never touches the bid queue
    assert tr.ahead(o.cid) == 2.0
    far = om.new_order(BUY, 90, 1, 1, 10)
    tr.on_public(bk(6 * S, (100, 3)), 6 * S, om, 0)
    assert tr.ahead(far.cid) is None                                           # below the delivered depth: unknown, not zero


# ---------------------------------------------------------------- rivals
def view(bid=100, ask=103, q=0, **kw):
    d = dict(now=0, remaining_s=60.0, mid=(bid + ask) / 2, bid=bid, ask=ask, bsz=5, asz=5, bids=((bid, 5),), asks=((ask, 5),),
             q=q, V=1.0, alpha=0.0, n_b=10, n_a=10, fee=0.1, cfg=AgentCfg(), live_bid=None, live_ask=None,
             loss=lambda s, d: 0.0, rng=None)
    d.update(kw)
    return View(**d)


def test_improver_prices_and_inventory_thresholds():
    p = Improver()
    q = p.quote(view(100, 102))
    assert (q.bid_px, q.ask_px, q.bid_sz, q.ask_sz) == (100, 102, 1, 1)
    q = p.quote(view(100, 103))
    assert (q.bid_px, q.ask_px) == (101, 102)
    q = p.quote(view(100, 101))
    assert (q.bid_px, q.ask_px) == (100, 101)                                  # one-tick spread stays passive
    assert p.quote(view(q=6)).bid_px is None and p.quote(view(q=6)).ask_px == 102
    assert p.quote(view(q=-6)).ask_px is None and p.quote(view(q=5)).bid_px == 101
    own = dataclasses.replace(view(101, 104), bids=((101, 1), (100, 5)), asks=((104, 1), (105, 5)), live_bid=101, live_ask=104)
    q = p.quote(own)
    assert (q.bid_px, q.ask_px) == (101, 104)                                  # its own improvement is not a price to beat again
    q = p.quote(dataclasses.replace(own, bids=((101, 2), (100, 5))))
    assert (q.bid_px, q.ask_px) == (102, 104)                                  # a second lot at 101 is a rival's


def test_refill_responder_steps_back_only_on_the_replenishing_side():
    r, om = RefillResponder(), OrderManager()
    r.on_public(bk(0), 0, om, 0)
    r.on_public(bk(S, (100, 9)), S, om, 0)
    q = r.quote(view(now=S))
    assert (q.bid_px, q.ask_px) == (99, 103)
    r.on_public(bk(2 * S, (100, 9)), 2 * S, om, 1)                              # gap: back to the touch
    assert r.quote(view(now=2 * S)).bid_px == 100


def test_rivals_run_safely_against_each_other_with_slow_feeds_and_cancels():
    base = child_bot("s4_joint")
    sp = {"imp": dataclasses.replace(base, name="imp", factory=Improver), "ref": dataclasses.replace(base, name="ref", factory=RefillResponder)}
    for lat in ((), (("imp", "slow_cancel"),), (("ref", "slow_feed"),)):
        for r in run_task(CFG, sp, Task("m", "queue_pressure", SEED, ("imp", "ref"), lat=lat)):
            assert r["hard"] == r["gate"] == r["viol"] == r["integrity"] == 0 and r["clean"] and r["fills"] > 0


# ---------------------------------------------------------------- research variants
def test_neutral_s4_variant_is_the_incumbent_strategy():
    cfg, base = CHILDREN["s4_joint"], child_bot("s4_joint", "x")

    def run(factory):
        r = run_episode(CFG, "balanced", SEED, [dataclasses.replace(base, factory=factory)]).bots[0]
        return r.pnl_sub, r.fills, r.orders_sent

    want = run(lambda: S4(FrozenFillModel(FM), joint=True))
    assert run(lambda: S4Variant(cfg, FM, Variant())) == run(lambda: S4Variant(cfg, FM, Variant(prob="refill", b=0.0))) == want
    assert run(lambda: S4Variant(cfg, FM, Variant(alpha="zero", loss="zero"))) != want
    with pytest.raises(ValueError):
        S4Variant(cfg, FM, Variant(loss="typo"))


def test_sized_quotes_never_reduce_through_zero():
    p = SizedS2(AgentCfg(gamma=0.005), 3, 4)
    q = p.quote(view(q=2))
    assert q.bid_sz == 3 and q.ask_sz == 2
    q = p.quote(view(q=0))
    assert q.bid_sz == q.ask_sz == 3
    for bad in (0, 11, 1.5):
        with pytest.raises(ValueError):
            SizedS2(AgentCfg(), bad, 1)
