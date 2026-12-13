"""CHECK 4, private reports that contradict the venue contract. Nothing may be booked or released on the strength of such a report:
the engine keeps cash, inventory and reservations, stops quoting and asks for an authoritative snapshot. The second half
fixes what must stay possible: reordering between the two private channels, duplicates, delayed fills and recovery."""
import itertools
import random

import pytest

from aegismm.agent.engine import AgentEngine
from aegismm.agent.orders import CANCEL_PENDING, DONE, LIVE, SENT
from aegismm.agent.policies import S0
from aegismm.config import AgentCfg
from aegismm.domain import BUY, SELL, BookUpdate, CancelAck, FillReport, Instrument, OrderAck, OrderReject, RequestSnapshot, Snapshot, SubmitOrder

SIDES = pytest.mark.parametrize("side", (BUY, SELL))


def live(side, inst=Instrument(), n=1, **kw):
    """An engine with n acknowledged one-lot orders at 100."""
    e = AgentEngine(AgentCfg(check_invariants=True), inst, S0(), t_end_us=10**12, **kw)
    os = [e.orders.new_order(side, 100, 1, 0, 0) for _ in range(n)]
    for i, o in enumerate(os, 1):
        e.on_event(OrderAck(1, i, o.cid), 1)
    return (e, *os)


def fill(o, side, price=100, fee=10, seq=1, fid=1, ts=3, qty=1):
    return FillReport(ts, seq, fid, o.cid, side, price, qty, fee)


def untouched(e, kind, exposure):
    assert (e.ledger.cash_sub, e.ledger.inventory, e.ledger.fees_sub, e.ledger.fills) == (0, 0, 0, 0)
    assert e.orders.exposure() == exposure
    assert e.counters.get(f"incident_{kind}") == 1 and e.counters["integrity_incident"] == 1 and e.paused
    assert e.check_invariants() == []
    e.on_event(BookUpdate(250_000, 1, ((100, 5),), ((104, 5),)), 250_000)
    acts = e.decide(250_000)
    assert any(isinstance(a, RequestSnapshot) for a in acts) and not any(isinstance(a, SubmitOrder) for a in acts)


def one(side):
    return (1, 0) if side == BUY else (0, 1)


# ---------------------------------------------------------------------- contradictions
@SIDES
@pytest.mark.parametrize("worse", (1, 7))
def test_a_fill_worse_than_the_limit_is_never_booked(side, worse):
    e, o = live(side)
    e.on_event(fill(o, side, 100 + side * worse), 7)
    untouched(e, "price_worse_than_limit", one(side))


@SIDES
def test_a_resting_order_cannot_fill_better_than_its_price_at_this_venue(side):
    e, o = live(side)
    e.on_event(fill(o, side, 100 - side), 7)
    untouched(e, "price_not_order_price", one(side))


@SIDES
@pytest.mark.parametrize("inst,fee", [(Instrument(), 55), (Instrument(), 20), (Instrument(), -10), (Instrument(), 0), (Instrument(maker_fee_sub=-10), 10)])
def test_a_wrong_signed_fee_is_never_booked(side, inst, fee):
    e, o = live(side, inst)
    e.on_event(fill(o, side, fee=fee), 7)
    untouched(e, "wrong_fee", one(side))


@SIDES
@pytest.mark.parametrize("fee", (-10, 0, 10))
def test_the_declared_fee_or_rebate_is_booked_exactly(side, fee):
    e, o = live(side, Instrument(maker_fee_sub=fee))
    e.on_event(fill(o, side, fee=fee), 7)
    assert (e.ledger.cash_sub, e.ledger.inventory) == (-side * 10_000 - fee, side) and not e.incidents


@SIDES
def test_another_venue_convention_must_be_declared_and_still_protects_the_limit(side):
    e, o = live(side, exact_maker=False)
    e.on_event(fill(o, side, 100 - side, fee=3), 7)
    assert (e.ledger.cash_sub, e.ledger.inventory) == (-side * (100 - side) * 100 - 3, side) and not e.incidents
    e, o = live(side, exact_maker=False)
    e.on_event(fill(o, side, 100 + side, fee=3), 7)
    untouched(e, "price_worse_than_limit", one(side))


@SIDES
def test_a_fill_after_a_confirmed_cancel_is_quarantined(side):
    e, o = live(side)
    e.orders.on_cancel_requested(o, 2)
    e.on_event(CancelAck(4, 2, o.cid, True, 0), 5)
    assert o.state == DONE and e.orders.exposure() == (0, 0)
    e.on_event(fill(o, side), 7)
    untouched(e, "fill_after_final", (0, 0))


@SIDES
def test_a_fill_after_a_rejection_is_quarantined(side):
    e = AgentEngine(AgentCfg(), Instrument(), S0(), t_end_us=10**12)
    o = e.orders.new_order(side, 100, 1, 0, 0)
    e.on_event(OrderReject(2, 1, o.cid, "would_cross"), 2)
    e.on_event(fill(o, side), 7)
    untouched(e, "fill_after_final", (0, 0))


@SIDES
def test_a_rejection_after_an_acknowledgement_keeps_the_reservation(side):
    e, o = live(side)
    e.on_event(OrderReject(4, 2, o.cid, "would_cross"), 5)
    untouched(e, "reject_after_accept", one(side))
    assert o.state == LIVE and o.final_cum is None


@SIDES
def test_an_acknowledgement_after_a_rejection_is_an_incident(side):
    e = AgentEngine(AgentCfg(), Instrument(), S0(), t_end_us=10**12)
    o = e.orders.new_order(side, 100, 1, 0, 0)
    e.on_event(OrderReject(2, 1, o.cid, "would_cross"), 2)
    e.on_event(OrderAck(3, 2, o.cid), 3)
    untouched(e, "ack_after_reject", (0, 0))


@SIDES
@pytest.mark.parametrize("ok,cum", [(False, 0), (True, 0), (True, 1), (False, 1)])
def test_a_cancel_report_nobody_asked_for_keeps_the_reservation(side, ok, cum):
    e, o = live(side)
    e.on_event(CancelAck(4, 2, o.cid, ok, cum), 5)
    untouched(e, "unsolicited_cancel", one(side))
    assert o.state == LIVE and o.final_cum is None


@SIDES
def test_a_cancel_refused_for_an_order_that_is_neither_filled_nor_gone_keeps_the_reservation(side):
    e, o = live(side)
    e.orders.on_cancel_requested(o, 2)
    e.on_event(CancelAck(4, 2, o.cid, False, 0), 5)                    # "not live" and "nothing filled"
    untouched(e, "cancel_refused_unfilled", one(side))
    assert o.state == CANCEL_PENDING


@SIDES
def test_a_cancel_report_below_the_known_fills_is_an_incident(side):
    e, o = live(side)
    e.orders.on_cancel_requested(o, 2)
    e.on_event(fill(o, side), 3)
    before = (e.ledger.cash_sub, e.ledger.inventory)
    e.on_event(CancelAck(4, 2, o.cid, True, 0), 5)
    assert e.counters.get("incident_cancel_below_fills") == 1 and (e.ledger.cash_sub, e.ledger.inventory) == before and e.paused


# ---------------------------------------------------------------------- snapshots
def snap(o, side, price=100, qty=1, cum=0, status="live", ack=1, fills=0, cash=0, inv=0, gen=1):
    return Snapshot(4, ack, fills, cash, inv, ((o.cid, side, price, qty, cum, status),), o.cid, gen)


@SIDES
@pytest.mark.parametrize("bad", [{"price": 110}, {"price": 100.0}, {"qty": 2}, {"qty": True}, {"cum": False}])
def test_a_snapshot_that_changes_an_order_is_refused_whole(side, bad):
    e, o = live(side)
    e.on_event(snap(o, side, **bad), 7)
    assert "audit_ok" not in e.counters and e.counters["integrity_incident"] == 1 and e.paused
    assert (o.price, o.qty, o.filled, o.state) == (100, 1, 0, LIVE) and e.orders.exposure() == one(side)


@SIDES
def test_an_unknown_live_order_needs_a_legal_price_before_it_is_adopted(side):
    e = AgentEngine(AgentCfg(), Instrument(), S0(), t_end_us=10**12)
    e.paused = e._need_snapshot = True
    e.on_event(Snapshot(4, 0, 0, 0, 0, ((7, side, 0, 1, 0, "live"),), 7, 1), 5)
    assert e.paused and not e.orders.active() and "reconciled" not in e.counters


@SIDES
def test_an_audit_compares_fills_and_state_at_equal_watermarks(side):
    e, o = live(side)
    e.on_event(snap(o, side, cum=0, status="done"), 7)                  # gone, but no report says so
    assert "audit_ok" not in e.counters and e.counters["incident_snapshot_state_mismatch"] == 1
    e, o = live(side)
    e.on_event(fill(o, side), 3)
    e.on_event(snap(o, side, cum=0, status="live", fills=1, cash=e.ledger.cash_sub, inv=side), 7)
    assert "audit_ok" not in e.counters and e.counters["incident_snapshot_state_mismatch"] == 1
    assert e.ledger.inventory == side


@SIDES
def test_an_older_snapshot_is_compared_with_its_own_watermark(side):
    e, o = live(side)
    e.on_event(fill(o, side), 3)
    e.on_event(snap(o, side, cum=0, status="live", fills=0), 7)          # taken before the fill: consistent
    assert e.counters["audit_ok"] == 1 and not e.incidents and e.ledger.inventory == side and o.state == DONE


@SIDES
def test_a_snapshot_revives_an_order_that_a_false_report_retired(side):
    """The venue never cancelled it. Its exposure must come back, or the next quotes could pass the position limit."""
    e, o = live(side)
    e.orders.on_cancel_requested(o, 2)
    e.on_event(CancelAck(4, 2, o.cid, True, 0), 5)
    assert e.orders.exposure() == (0, 0)
    e.on_event(snap(o, side, ack=2), 7)                                  # the audit notices
    assert e.paused and e.counters["incident_snapshot_state_mismatch"] == 1
    e.on_event(snap(o, side, ack=2, gen=2), 9)                           # recovery adopts the venue's books
    assert not e.paused and o.state == LIVE and e.orders.exposure() == one(side) and e.check_invariants() == []
    e.on_event(fill(o, side), 11)
    assert e.ledger.inventory == side and o.state == DONE and e.check_invariants() == []


@SIDES
def test_recovery_after_a_quarantined_fill_takes_the_account_from_the_venue(side):
    e, o = live(side)
    e.on_event(fill(o, side, fee=55), 7)
    cash = -side * 10_000 - 10
    e.on_event(snap(o, side, cum=1, status="done", fills=1, cash=cash, inv=side), 9)
    assert not e.paused and (e.ledger.cash_sub, e.ledger.inventory) == (cash, side)
    assert o.state == DONE and e.orders.exposure() == (0, 0) and e.check_invariants() == []


# ---------------------------------------------------------------------- what must stay possible
@SIDES
def test_the_cancel_report_may_overtake_the_fill_it_counts(side):
    e, o = live(side)
    e.orders.on_cancel_requested(o, 2)
    e.on_event(CancelAck(4, 2, o.cid, False, 1), 5)
    assert e.orders.exposure() == one(side) and o.state == CANCEL_PENDING          # reserved until the fill is here
    f = fill(o, side)
    e.on_event(f, 7)
    e.on_event(f, 8)
    assert (e.ledger.cash_sub, e.ledger.inventory, e.ledger.fills) == (-side * 10_000 - 10, side, 1)
    assert e.orders.exposure() == (0, 0) and o.state == DONE and not e.incidents and e.counters["duplicate_private"] == 1


@SIDES
def test_a_fill_may_arrive_before_the_acknowledgement(side):
    e = AgentEngine(AgentCfg(check_invariants=True), Instrument(), S0(), t_end_us=10**12)
    o = e.orders.new_order(side, 100, 1, 0, 0)
    e.on_event(fill(o, side), 3)
    e.on_event(OrderAck(2, 1, o.cid), 5)
    assert o.state == DONE and e.ledger.inventory == side and not e.incidents and not e.violations


def test_every_legal_interleaving_of_two_orders_gives_the_same_books():
    """Ack and fill channels may overtake each other, never themselves. One order is cancelled, one loses the race to a fill."""
    for a_side, b_side in itertools.product((BUY, SELL), repeat=2):
        ends = set()
        for mask in itertools.combinations(range(5), 1):                 # position of the single fill among four ack-channel reports
            e = AgentEngine(AgentCfg(check_invariants=True), Instrument(), S0(), t_end_us=10**12)
            a, b = e.orders.new_order(a_side, 100, 1, 0, 0), e.orders.new_order(b_side, 100, 1, 0, 0)
            acks = [OrderAck(1, 1, a.cid), OrderAck(1, 2, b.cid), CancelAck(4, 3, a.cid, True, 0), CancelAck(4, 4, b.cid, False, 1)]
            seq = list(acks)
            seq.insert(mask[0], fill(b, b_side))
            for i, ev in enumerate(seq):
                if isinstance(ev, CancelAck):
                    for o in (a, b):
                        if o.cid == ev.cid and o.state in (SENT, LIVE):
                            e.orders.on_cancel_requested(o, 2)
                        elif o.cid == ev.cid and o.state == DONE and o.cancel_ts is None:
                            o.cancel_ts = 2                              # requested before the fill report came in
                e.on_event(ev, 10 + i)
            assert not e.incidents and not e.violations, (mask, e.incidents)
            ends.add((e.ledger.cash_sub, e.ledger.inventory, e.orders.exposure()))
        assert ends == {(-b_side * 10_000 - 10, b_side, (0, 0))}


def test_random_corrupted_streams_never_book_or_release_more_than_the_truth_allows():
    """Property: after any corrupted report the engine is paused, its invariants hold, and the reachable position is inside Q."""
    r = random.Random(4)
    for _ in range(300):
        side = r.choice((BUY, SELL))
        e, *os = live(side, n=3)
        o = r.choice(os)
        before = (e.ledger.cash_sub, e.ledger.inventory, e.orders.exposure())
        bad = r.choice([fill(o, side, 100 + r.choice((-3, -1, 1, 3))), fill(o, -side), fill(o, side, fee=r.choice((-10, 0, 11, 20))), fill(o, side, qty=2),
                        OrderReject(4, 4, o.cid, "x"), CancelAck(4, 4, o.cid, r.random() < .5, r.choice((0, 1))), CancelAck(4, 4, o.cid, True, 5)])
        e.on_event(bad, 9)
        assert e.paused and (e.ledger.cash_sub, e.ledger.inventory, e.orders.exposure()) == before and e.check_invariants() == [], bad


def test_a_late_cancel_report_for_an_order_seen_filled_is_harmless():
    e, o = live(BUY)
    e.orders.on_cancel_requested(o, 2)
    e.on_event(fill(o, BUY), 3)
    e.on_event(CancelAck(4, 2, o.cid, False, 1), 5)
    assert not e.incidents and e.ledger.inventory == 1
