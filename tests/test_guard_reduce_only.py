"""Reduce-only must bound what can still execute, not the size of one quote.

A cancelled order can fill until the venue confirms the cancel. The first guard capped each reducing quote at |q| and forgot the orders already
out, so every re-pricing added one more executable lot: [0, 1], [-1, 1], [-2, 1] from a position of +1. The books below are kept by the test from
the raw actions and reports; they do not ask the engine or the guard what it thinks is outstanding."""
import random

import pytest

from aegismm.agent.engine import AgentEngine
from aegismm.agent.guardrails import GuardCfg, GuardedPolicy
from aegismm.agent.policies import Policy, Quote
from aegismm.config import AgentCfg
from aegismm.domain import BUY, SELL, BookUpdate, CancelAck, CancelOrder, FillReport, Instrument, OrderAck, RequestSnapshot, Snapshot, SubmitOrder

KILL = GuardCfg(max_loss_ticks=1, max_drawdown_ticks=1e9, jump_ticks=0, tox_threshold_ticks=1e9, collar_ticks=1000)
STEP = 250_000
sides = pytest.mark.parametrize("sign", [1, -1], ids=["long", "short"])


class Scripted(Policy):
    name = "scripted"

    def __init__(self):
        self.want = Quote()

    def check(self, cfg):
        pass

    def quote(self, v):
        w = self.want
        return Quote(w.bid_px, w.ask_px, w.bid_sz, w.ask_sz)


class Desk:
    """One engine, its venue reports written by hand, and independent books of what may still execute."""

    def __init__(self, cfg=KILL, Q=10):
        self.p = Scripted()
        self.policy = GuardedPolicy(self.p, cfg)
        self.guard = self.policy.guard
        self.e = AgentEngine(AgentCfg(Q=Q, check_invariants=True, msgs_per_s=1000.0, msg_burst=1000), Instrument(), self.policy, 0)
        self.now, self.seq, self.ack, self.fill, self.q = 0, 0, 0, 0, 0
        self.open = {}                                       # cid -> [side, price, lots that can still execute, cancel requested]
        self.rows = {}                                       # cid -> [side, price, qty, filled, live], everything ever sent
        self.cash, self.ask_snap, self.acked = 0, False, set()
        self.intervals = []

    def book(self, mid=1000):
        self.seq += 1
        self.e.on_event(BookUpdate(self.now, self.seq, ((mid - 1, 9), (mid - 2, 9)), ((mid + 1, 9), (mid + 2, 9))), self.now)

    def reach(self):
        return (self.q - sum(o[2] for o in self.open.values() if o[0] == SELL), self.q + sum(o[2] for o in self.open.values() if o[0] == BUY))

    def decide(self, side=None, px=None, sz=0, mid=1000):
        self.now += STEP
        self.book(mid)
        self.p.want = Quote() if side is None else Quote(px, None, sz, 0) if side == BUY else Quote(None, px, 0, sz)
        acts = self.e.decide(self.now)
        for a in acts:
            if isinstance(a, SubmitOrder):
                self.open[a.cid] = [a.side, a.price, a.qty, False]
                self.rows[a.cid] = [a.side, a.price, a.qty, 0, "live"]
            elif isinstance(a, CancelOrder):
                self.open[a.cid][3] = True
        self.intervals.append(self.reach())
        self.ask_snap |= any(isinstance(a, RequestSnapshot) for a in acts)
        ub, ua = self.e.orders.exposure()
        assert self.e.paused or (self.e.ledger.inventory - ua, self.e.ledger.inventory + ub) == self.reach()
        return [a for a in acts if isinstance(a, (SubmitOrder, CancelOrder))]

    def accept(self, cid):
        self.acked.add(cid)
        self.ack += 1
        self.e.on_event(OrderAck(self.now + 1, self.ack, cid), self.now + 1)

    def execute(self, cid, n=1):
        side, px, left, _ = self.open[cid]
        self.fill += 1
        self.q += side * n
        self.cash -= side * px * 100 * n + 10 * n
        self.rows[cid][3] += n
        self.open[cid][2] = left - n
        if left == n:
            self.rows[cid][4] = "done"
            del self.open[cid]
        self.e.on_event(FillReport(self.now + 2, self.fill, self.fill, cid, side, px, n, 10 * n), self.now + 2)

    def confirm(self, cid):
        self.ack += 1
        self.open.pop(cid, None)
        self.rows[cid][4] = "done"
        self.e.on_event(CancelAck(self.now + 3, self.ack, cid, True, self.rows[cid][3]), self.now + 3)

    def answer(self):
        """The venue's account of everything, if the engine asked for it."""
        if self.ask_snap:
            for cid in [c for c in self.open if c not in self.acked]:   # an order the venue reports has been acknowledged first
                self.accept(cid)
            rows = tuple((cid, side, px, qty, cum, st) for cid, (side, px, qty, cum, st) in self.rows.items())
            self.e.on_event(Snapshot(self.now + 4, self.ack, self.fill, self.cash, self.q, rows, max(self.rows), self.now), self.now + 4)
            self.ask_snap = False

    def position(self, q):
        """Buys (or sells) |q| lots before any loss."""
        side = BUY if q > 0 else SELL
        (a,) = self.decide(side, 1000 - side, abs(q))
        self.accept(a.cid)
        self.execute(a.cid, abs(q))
        assert self.e.ledger.inventory == q and not self.guard.killed and not self.open
        self.intervals.clear()

    def ok(self):
        assert self.e.violation_events == 0 and self.guard.counters.get("guard_kill_breach", 0) == 0
        assert not self.e.counters.get("integrity_incident")


def submits(acts):
    return [a for a in acts if isinstance(a, SubmitOrder)]


def killed(q, **kw):
    """A desk with position q whose mark has moved far enough against it."""
    d = Desk(**kw)
    d.position(q)
    return d, (SELL if q > 0 else BUY), 1000 - (20 if q > 0 else -20)


# ------------------------------------------------------------------ the reported defect
@sides
def test_repricing_with_delayed_cancels_never_crosses_zero(sign):
    d, side, mid = killed(sign)
    (a,) = submits(d.decide(side, mid + sign, 1, mid))
    d.accept(a.cid)
    for k in range(2, 12):                                   # the venue never confirms the cancel
        acts = d.decide(side, mid + sign * k, 1, mid)
        assert not submits(acts), "a second executable lot against a position of one"
    assert d.guard.killed and set(d.intervals) == {(0, 1) if sign > 0 else (-1, 0)}
    d.execute(a.cid)                                         # the cancelled order fills after all: flat, not reversed
    assert d.q == 0 and not submits(d.decide(side, mid + sign, 1, mid)) and d.reach() == (0, 0)
    d.ok()


@sides
def test_the_replacement_follows_once_the_cancel_is_confirmed(sign):
    d, side, mid = killed(sign)
    (a,) = submits(d.decide(side, mid + sign, 1, mid))
    d.accept(a.cid)
    (c,) = d.decide(side, mid + 4 * sign, 1, mid)
    assert isinstance(c, CancelOrder) and c.cid == a.cid
    d.confirm(a.cid)
    (b,) = d.decide(side, mid + 4 * sign, 1, mid)
    assert isinstance(b, SubmitOrder) and b.price == mid + 4 * sign and b.qty == 1
    d.ok()


# ------------------------------------------------------------------ keeping is not submitting
@sides
def test_an_order_at_an_acceptable_price_is_kept_without_messages(sign):
    d, side, mid = killed(sign)
    (a,) = submits(d.decide(side, mid + sign, 1, mid))
    assert d.decide(side, mid + sign, 1, mid) == []          # still SENT
    d.accept(a.cid)
    assert d.decide(side, mid + sign, 1, mid) == []          # LIVE
    assert list(d.open) == [a.cid]
    d.ok()


@sides
def test_a_sent_order_counts_before_it_is_acknowledged(sign):
    d, side, mid = killed(sign)
    assert submits(d.decide(side, mid + sign, 1, mid))
    assert d.decide(side, mid + 5 * sign, 1, mid) == []      # can be neither cancelled nor doubled yet
    d.ok()


@sides
def test_a_replacement_overlaps_only_within_the_position(sign):
    """|q| = 3: the pending cancel of 2 lots leaves room for exactly one more."""
    d, side, mid = killed(3 * sign)
    (a,) = submits(d.decide(side, mid + sign, 2, mid))
    d.accept(a.cid)
    acts = d.decide(side, mid + 4 * sign, 2, mid)
    (b,) = submits(acts)
    assert b.qty == 1 and len(acts) == 2 and d.reach() == ((0, 3) if sign > 0 else (-3, 0))
    d.accept(b.cid)
    assert not submits(d.decide(side, mid + 7 * sign, 2, mid))
    d.ok()


@sides
def test_a_smaller_order_at_a_good_price_is_not_churned(sign):
    d, side, mid = killed(3 * sign)
    (a,) = submits(d.decide(side, mid + sign, 2, mid))
    d.accept(a.cid)
    (b,) = submits(d.decide(side, mid + 4 * sign, 2, mid))
    d.accept(b.cid)
    d.confirm(a.cid)
    assert d.decide(side, mid + 4 * sign, 2, mid) == []      # one lot rests where two are wanted: keep its queue place
    d.ok()


# ------------------------------------------------------------------ partial fills
@sides
def test_a_partial_fill_shrinks_position_and_order_together(sign):
    d, side, mid = killed(3 * sign)
    (a,) = submits(d.decide(side, mid + sign, 3, mid))
    d.accept(a.cid)
    d.execute(a.cid, 1)
    assert d.decide(side, mid + sign, 3, mid) == []          # 2 of 3 lots left against a position of 2: kept
    d.execute(a.cid, 1)
    assert not submits(d.decide(side, mid + 4 * sign, 3, mid))   # re-priced: 1 lot pending, position 1, no room
    d.execute(a.cid, 1)
    assert d.q == 0 and d.reach() == (0, 0)
    d.ok()


@sides
def test_a_fill_of_the_cancelled_order_leaves_no_room_for_its_replacement(sign):
    d, side, mid = killed(3 * sign)
    (a,) = submits(d.decide(side, mid + sign, 2, mid))
    d.accept(a.cid)
    (b,) = submits(d.decide(side, mid + 4 * sign, 2, mid))
    d.accept(b.cid)
    d.execute(a.cid, 2)                                      # both lots of the "cancelled" order
    assert d.q == sign and d.reach() == ((0, 1) if sign > 0 else (-1, 0))
    assert not submits(d.decide(side, mid + 9 * sign, 2, mid))
    d.execute(b.cid)
    assert d.q == 0
    d.ok()


# ------------------------------------------------------------------ exposure from before the trip
@sides
def test_orders_already_out_at_the_trip_are_cancelled_and_never_added_to(sign):
    """Before the trip the inner policy may re-price freely, so two reducing lots can be out against one. The guard cannot recall them. It adds none."""
    d, side, mid = killed(sign)
    d.guard.cfg = GuardCfg(max_loss_ticks=1000, jump_ticks=0, max_drawdown_ticks=1e9, tox_threshold_ticks=1e9, collar_ticks=1000)
    (a,) = submits(d.decide(side, 1000 + sign, 1))
    d.accept(a.cid)
    (b,) = submits(d.decide(side, 1000 + 4 * sign, 1))
    d.accept(b.cid)
    assert d.reach() == ((-1, 1) if sign > 0 else (-1, 1))
    d.guard.cfg = KILL
    (c,) = d.decide(side, mid + 4 * sign, 1, mid)
    assert d.guard.killed and isinstance(c, CancelOrder) and c.cid == b.cid
    for k in range(3):
        assert not submits(d.decide(side, mid + (5 + k) * sign, 1, mid))
    d.execute(a.cid)
    d.execute(b.cid)                                         # both race the cancel: reversed by orders older than the trip
    assert d.q == -sign
    (x,) = submits(d.decide(-side, mid - sign if side == SELL else mid + abs(sign), 1, mid))
    assert x.side == -side and x.qty == 1                    # and the new direction is reduce-only too
    d.ok()


@sides
def test_the_growing_side_is_cancelled_and_stays_empty(sign):
    d = Desk()
    d.position(sign)
    side = BUY if sign > 0 else SELL
    (a,) = submits(d.decide(side, 1000 - 5 * sign, 1))
    d.accept(a.cid)
    mid = 1000 - 20 * sign
    (c,) = d.decide(side, mid - sign, 1, mid)
    assert d.guard.killed and isinstance(c, CancelOrder)
    assert d.decide(side, mid - sign, 1, mid) == []
    d.ok()


# ------------------------------------------------------------------ the temporary breakers use the same rule
@sides
@pytest.mark.parametrize("breaker", ["shock", "toxicity"])
def test_a_pulled_side_may_reduce_but_not_reverse(sign, breaker):
    d, side, mid = killed(sign, cfg=GuardCfg(max_loss_ticks=1e9, max_drawdown_ticks=1e9, jump_ticks=0, collar_ticks=1000))
    far = 10**12
    if breaker == "shock":
        d.guard.shock_until = far
    else:
        d.guard.paused_until[side] = far
    (a,) = submits(d.decide(side, mid + sign, 1, mid))
    d.accept(a.cid)
    for k in range(2, 6):
        assert not submits(d.decide(side, mid + k * sign, 1, mid))
    assert not d.guard.killed and set(d.intervals) == {(0, 1) if sign > 0 else (-1, 0)}
    d.ok()


@sides
def test_without_a_tripped_control_orders_flow_as_before(sign):
    d, side, _ = killed(sign, cfg=GuardCfg(max_loss_ticks=1e9, max_drawdown_ticks=1e9, jump_ticks=0, tox_threshold_ticks=1e9, collar_ticks=1000))
    (a,) = submits(d.decide(side, 1000 + sign, 1))
    d.accept(a.cid)
    assert submits(d.decide(side, 1000 + 4 * sign, 1))       # the overlap is the inner policy's business; RiskGate bounds it


# ------------------------------------------------------------------ the independent gate and the runtime check
@sides
def test_the_risk_gate_still_has_the_last_word(sign):
    """The hook can only lower a size. Allowing everything changes nothing for the gate."""
    d, side, mid = killed(sign, Q=2)
    d.guard.submit_cap = lambda *a: None
    d.policy.submit_cap = None
    d.e._submit_cap = lambda *a: 10**6
    for k in range(1, 9):
        for a in submits(d.decide(side, mid + k * sign, 1, mid)):
            d.accept(a.cid)
    lo, hi = d.reach()
    assert -2 <= lo and hi <= 2 and min(d.intervals)[0] == (-2 if sign > 0 else -1)
    assert d.guard.counters["guard_kill_breach"] > 0         # with the limit removed the runtime check sees the defect


def test_the_runtime_check_is_signed():
    g = Desk().guard
    g.killed, g.kill_reach = True, (0, 1)
    g.on_reconciled(1, 0, 1)
    assert "guard_kill_breach" not in g.counters
    g.on_reconciled(1, 0, 2)                                 # |q| <= 1 on both ends: the first version saw nothing here
    assert g.counters["guard_kill_breach"] == 1


# ------------------------------------------------------------------ any order of events
def test_random_interleavings_never_leave_the_range_of_the_trip():
    """Random sizes, prices, delays, partial fills and lost races. After the trip every reachable range, with zero added, lies inside the one before."""
    trips = overlaps = reversals = recoveries = 0
    for seed in range(1000):
        r = random.Random(seed)
        d = Desk()
        q0 = r.choice([-1, 1]) * r.randint(1, 4)
        d.position(q0)
        s, mid, last = (1 if q0 > 0 else -1), 1000, None
        for step in range(40):
            if step == 4:
                mid = 1000 - 30 * s
            side = r.choice([BUY, SELL, SELL if q0 > 0 else BUY, None])
            before = d.q
            acts = d.decide(side, None if side is None else mid - side * r.randint(1, 4), r.randint(1, 3), mid)
            lo, hi = d.reach()
            if d.guard.killed:
                trips += last is None
                hull = (min(lo, 0), max(hi, 0))
                assert last is None or (last[0] <= hull[0] and hull[1] <= last[1]), (seed, step, last, hull)
                last = hull
                for a in submits(acts):
                    assert a.side * before < 0, (seed, step)
                    assert sum(o[2] for o in d.open.values() if o[0] == a.side) <= abs(before), (seed, step)
                    overlaps += any(o[0] == a.side and o[3] for o in d.open.values())
            for cid in list(d.open):
                if cid not in d.acked and r.random() < 0.7:
                    d.accept(cid)
                if cid in d.acked and r.random() < 0.15:
                    d.execute(cid, r.randint(1, d.open[cid][2]))
                if cid in d.open and d.open[cid][3] and r.random() < 0.3:
                    d.confirm(cid)
            recoveries += d.e.paused and d.ask_snap
            if r.random() < 0.6:
                d.answer()
            if last is not None:
                assert last[0] <= d.q <= last[1]
                reversals += d.q * q0 < 0
        d.ok()
    assert trips > 700 and overlaps > 50 and reversals > 0 and recoveries > 50   # the cases the test is about did happen


@sides
def test_the_cap_holds_after_the_kill_even_without_a_review(sign):
    d, side, mid = killed(sign)
    d.decide(side, mid + sign, 1, mid)
    assert d.guard.killed
    d.guard.reduce_only.clear()                              # e.g. a decision whose mid is not a number
    assert d.guard.submit_cap(side, sign, 0, 0) == 1 and d.guard.submit_cap(-side, sign, 0, 0) == 0
