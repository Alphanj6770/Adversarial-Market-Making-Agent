"""Audit of docs/CHECK3_PLAN.md section 5: every defect is reproduced on the legacy code and shown repaired in a research version."""
import json
import math
import random

import pytest

from aegismm.agent.check3_tracker import CompetitionTrackerV2
from aegismm.agent.competition import CompetitionTracker
from aegismm.agent.engine import AgentEngine
from aegismm.agent.orders import CANCEL_PENDING, LIVE, SENT, OrderManager
from aegismm.agent.policies import Policy, Quote
from aegismm.config import AgentCfg
from aegismm.domain import BUY, SELL, BookUpdate, CancelAck, CancelOrder, FillReport, Instrument, OrderAck, PublicTrade, SubmitOrder
from aegismm.evaluation import p4_stats
from aegismm.evaluation.check3_rows import check_rows, quarantine, unsafe
from aegismm.quant import hazard_v2, queueing
from c3_helpers import cell, row, rows_for


# ---------------------------------------------------------------------- C27: queue records
def registered(cls):
    om, t = OrderManager(), cls()
    t.levels[BUY] = {100: 3}
    for p in (100, 99):
        om.new_order(BUY, p, 1, 0, 0)
    t._track(om)
    return [(q.traded, q.known) for q in t.queue.values()]


def test_c27_new_queue_records_confuse_visibility_with_trades_and_the_research_version_does_not():
    assert registered(CompetitionTracker) == [(True, True), (False, True)]
    assert registered(CompetitionTrackerV2) == [(0, True), (0, False)]


@pytest.mark.parametrize("cls, known", [(CompetitionTracker, True), (CompetitionTrackerV2, False)])
def test_c27_an_order_outside_the_delivered_depth_has_no_queue_estimate_before_the_next_book(cls, known):
    om, t = OrderManager(), cls()
    t.on_public(BookUpdate(1, 1, ((100, 3),), ((103, 3),)), 1, om, 0)
    o = om.new_order(BUY, 99, 1, 2, 0)
    t.on_public(PublicTrade(3, 1, 100, 1, SELL), 3, om, 0)
    assert (t.ahead(o.cid) is not None) is known


def test_tracker_reads_are_idempotent_and_a_trade_is_not_counted_twice():
    om, t = OrderManager(), CompetitionTrackerV2()
    book = lambda ts, seq, n: BookUpdate(ts, seq, ((100, n),), ((103, 3),))
    t.on_public(book(1, 1, 3), 1, om, 0)
    o = om.new_order(BUY, 100, 1, 2, 0)
    t.on_public(book(3, 2, 4), 3, om, 0)                # still sent: anchored at the whole level
    om.on_ack(o.cid)
    t.queue[o.cid].ahead, t.queue[o.cid].shown, t.queue[o.cid].ours = 3.0, 4, 1
    t.on_public(PublicTrade(4, 1, 100, 2, SELL), 4, om, 0)
    assert t.ahead(o.cid) == 1
    t.on_public(book(4, 3, 2), 5, om, 0)                # the book that shows the same trade
    assert t.ahead(o.cid) == 1
    before = [t.features(6) for _ in range(3)]
    assert before[0] == before[1] == before[2]
    t.on_public(book(7, 4, 2), 7, om, 1)                # new epoch: the old record is gone, the order is anchored again
    assert t.epoch == 1 and t.queue[o.cid].traded == 0


# ---------------------------------------------------------------------- clipped hazard
def legacy_functions(rows, names=("x",)):
    """The objective and gradient that HazardModel.fit hands to the optimizer."""
    got = {}

    def grab(gh, x0, obj, tol):
        got.update(gh=gh, obj=obj)
        return x0
    real, queueing.newton_fit = queueing.newton_fit, grab
    try:
        queueing.HazardModel.fit(names, rows, ridge=0.0)
    finally:
        queueing.newton_fit = real
    return got["obj"], got["gh"]


def slope(f, b, i, h=1e-5):
    up, dn = list(b), list(b)
    up[i] += h
    dn[i] -= h
    return (f(up) - f(dn)) / (2 * h)


ROWS = [((float(i % 2),), 1.0, int(i % 3 == 0)) for i in range(60)]


def test_legacy_hazard_gradient_contradicts_its_clipped_objective():
    obj, gh = legacy_functions(ROWS)
    inside = [0.4, 0.2]
    assert slope(obj, inside, 0) == pytest.approx(gh(inside)[0][0], abs=1e-6)
    b = [31.0, 0.0]                                     # every z = 31: the rate is constant there, only the event term moves
    events = sum(r[2] for r in ROWS) / len(ROWS)
    assert slope(obj, b, 0, 0.5) == pytest.approx(-events, abs=1e-2)
    assert gh(b)[0][0] > 1e12


@pytest.mark.parametrize("z", (-29.9, -5.0, 0.0, 5.0, 29.9))
def test_repaired_hazard_has_one_objective(z):
    X = [((1.0, x[0] - 0.5), e, y) for x, e, y in ROWS]
    b = [z, 0.1]
    f = lambda c: hazard_v2.objective(c, X, 1e-3)
    g, H = hazard_v2.gradient_hessian(b, X, 1e-3)
    for i in range(2):
        assert slope(f, b, i) == pytest.approx(g[i], rel=1e-5, abs=1e-5)
        for j in range(2):
            assert slope(lambda c: hazard_v2.gradient_hessian(c, X, 1e-3)[0][j], b, i) == pytest.approx(H[i][j], rel=1e-5, abs=1e-5)
    for out in ([31.0, 0.0], [-31.0, 0.0], [math.nan, 0.0]):
        assert f(out) == math.inf
        with pytest.raises(ValueError):
            hazard_v2.gradient_hessian(out, X, 1e-3)


def test_repaired_fit_agrees_with_the_original_away_from_the_boundary_and_refuses_bad_windows():
    r = random.Random(3)
    rows = []
    for _ in range(2000):
        x = (r.gauss(0, 1), r.gauss(0, 2))
        e = r.uniform(0.05, 0.25)
        rows.append((x, e, int(r.random() < 1 - math.exp(-math.exp(-0.5 + 0.4 * x[0]) * e))))
    a, b = queueing.HazardModel.fit(("a", "b"), rows), hazard_v2.fit(("a", "b"), rows + [((0.0, 0.0), 0.0, 0)])
    assert a.beta == pytest.approx(b.beta, abs=1e-6)
    for bad in (((0.0, 0.0), -1.0, 0), ((0.0, 0.0), math.nan, 0), ((0.0, 0.0), 0.0, 1), ((0.0,), 0.1, 0), ((math.inf, 0.0), 0.1, 0), ((0.0, 0.0), 0.1, 2)):
        with pytest.raises(ValueError):
            hazard_v2.fit(("a", "b"), rows + [bad])
    with pytest.raises(ValueError, match="rank"):
        hazard_v2.fit(("a", "c"), [((x[0], 1.0), e, y) for x, e, y in rows])


# ---------------------------------------------------------------------- matches
def two_panels():
    ts = [cell(p, "thin", 1, b) for p in ("X", "Y") for b in (("A", "B"), ("B", "A"))]
    rows = rows_for(ts)
    rows[0]["hard"] = 1
    return ts, rows


def test_panel_collision_of_the_legacy_twin_key():
    ts, rows = two_panels()
    assert len(p4_stats.match_pairs([r for r in rows if r["panel"] == "Y"])) == 2
    assert p4_stats.match_pairs(rows) == []              # the failure in X removes the twins of Y as well
    good, lost = quarantine(rows)
    assert {r["panel"] for r in good} == {"Y"} and len(good) == 4 and {r["panel"] for r in lost} == {"X"}
    assert unsafe(rows)["hard"] == 1                     # the whole evidence still fails


def test_missing_twins_and_empty_evidence_are_named():
    ab, ba = cell("c3_core", "thin", 1, ("A", "B")), cell("c3_core", "thin", 2, ("B", "A"))
    rows = rows_for([ab, ba])
    with pytest.raises(ValueError):
        p4_stats.head_to_head(p4_stats.match_pairs([]), "A", "B")
    assert p4_stats.head_to_head(p4_stats.match_pairs(rows), "A", "B")["matches"] == 2       # global seat counts hide the missing reversals
    assert sum("twin" in p for p in check_rows(rows, [ab, ba])) == 2
    assert check_rows([], []) == ["no tasks"]
    full = [ab, ab._replace(bots=("B", "A"))]
    ok = rows_for(full)
    assert check_rows(ok, full) == []
    assert check_rows([], full) and check_rows(ok[:-1], full) and check_rows(ok + [ok[0]], full)
    assert check_rows(ok + rows_for([ba]), full)[0].startswith("foreign")
    assert check_rows([{**ok[0], "seat": 1}, *ok[1:]], full)
    assert check_rows([{**ok[0], "digest": "other"}, *ok[1:]], full) and check_rows([{**ok[0], "pnl_sub": None}, *ok[1:]], full)
    assert check_rows([{**ok[0], "rms": None}, *ok[1:]], full) and check_rows([{**ok[0], "lots": math.nan}, *ok[1:]], full)


# ---------------------------------------------------------------------- cancel and replace
class Script(Policy):
    name = "script"

    def __init__(self):
        self.next = Quote()

    def quote(self, v):
        return self.next


def long_engine(q, **kw):
    """An engine that really bought q lots, with one live bid at 100."""
    p = Script()
    e = AgentEngine(AgentCfg(policy="s0", check_invariants=True, **kw), Instrument(), p, seed=1, t_end_us=10**12)
    st = {"t": 0, "ack": 0, "fill": 0, "book": 0}

    def step(px):
        st["t"] += 250_000
        st["book"] += 1
        e.on_event(BookUpdate(st["t"], st["book"], ((100, 5),), ((104, 5),)), st["t"])
        p.next = Quote(px, None, int(px is not None), 0)
        return e.decide(st["t"])

    def ack(cid):
        st["ack"] += 1
        e.on_event(OrderAck(st["t"], st["ack"], cid), st["t"])

    def fill(cid, dup=False):
        st["fill"] += 1
        f = FillReport(st["t"] + 1, st["fill"], st["fill"], cid, BUY, e.orders.orders[cid].price, 1, 10)
        for _ in range(1 + dup):
            e.on_event(f, st["t"] + 1)

    def cancelled(cid, ok, cum):
        st["ack"] += 1
        e.on_event(CancelAck(st["t"], st["ack"], cid, ok, cum), st["t"])
    for k in range(q + 1):
        (s,) = [a for a in step(100) if isinstance(a, SubmitOrder)]
        ack(s.cid)
        if k < q:
            fill(s.cid)
    assert e.ledger.inventory == q and e.orders.orders[s.cid].state == LIVE
    return e, s.cid, step, ack, fill, cancelled


@pytest.mark.parametrize("old_first", (True, False))
@pytest.mark.parametrize("dup", (True, False))
def test_a_replacement_and_its_dying_predecessor_may_both_fill_up_to_the_limit(old_first, dup):
    e, old, step, ack, fill, cancelled = long_engine(8)
    acts = step(101)
    new = next(a for a in acts if isinstance(a, SubmitOrder)).cid
    assert any(isinstance(a, CancelOrder) for a in acts) and e.orders.orders[old].state == CANCEL_PENDING and e.orders.orders[new].state == SENT
    assert e.orders.exposure() == (2, 0) and e.risk.capacity(8, 2, 0)[0] == 0
    ack(new)
    for cid in (old, new) if old_first else (new, old):
        fill(cid, dup)
    cancelled(old, False, 1)
    assert e.ledger.inventory == 10 and e.orders.exposure() == (0, 0) and not e.violations
    assert not [a for a in step(100) if isinstance(a, SubmitOrder)]


def test_at_nine_the_replacement_is_barred_until_the_old_order_is_gone():
    e, old, step, ack, fill, cancelled = long_engine(9)
    acts = step(101)
    assert [type(a) for a in acts] == [CancelOrder]
    assert not [a for a in step(101) if isinstance(a, SubmitOrder)]
    cancelled(old, True, 0)
    assert [a.price for a in step(101) if isinstance(a, SubmitOrder)] == [101]
    assert not e.violations


def test_without_tokens_a_cancel_passes_and_the_replacement_waits():
    e, old, step, *_ = long_engine(3)
    now = 250_000 * 5
    while e.risk.take_message(now):                      # spend everything an ordinary submission may use
        pass
    acts = step(101)
    assert [type(a) for a in acts] == [CancelOrder]
    assert e.orders.orders[old].state == CANCEL_PENDING and e.orders.exposure() == (1, 0) and not e.violations


def test_no_manifest_passes_as_a_bundle(tmp_path):
    from aegismm.agent.bundle import BundleError, load_bundle
    from aegismm.evaluation.check3_policies import load_setup
    from rl_helpers import ROOT
    m = load_setup(ROOT / "configs/research-check3.toml").manifests["retain_v1"]
    f = tmp_path / "x.json"
    f.write_text(json.dumps(m))
    with pytest.raises(BundleError):
        load_bundle(f)


def test_row_helper_is_complete():
    assert check_rows([row(cell("c3_nominal", "thin", 1, ("A",)), 0, 0)], [cell("c3_nominal", "thin", 1, ("A",))]) == []
