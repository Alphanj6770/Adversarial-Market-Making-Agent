"""P0-2 and P0-8: lost last events, snapshot recovery and execution-report validation."""
from aegismm.agent.orders import DONE, LIVE, SENT
from aegismm.config import LatencyCfg
from aegismm.domain import (BUY, SELL, CancelAck, FillReport, OrderAck, RequestSnapshot, Snapshot,
                            SubmitOrder)

from harness import book, engine, world


def _quote(e, t=0):
    e.on_event(book(t, 1), t)
    acts = e.decide(t)
    return {a.side: a for a in acts if isinstance(a, SubmitOrder)}


# ---------------------------------------------------------------- P0-2
def test_lost_last_ack_with_no_later_event_triggers_reconciliation():
    e = engine("s0")
    s = _quote(e)
    assert s
    seen = []
    for i in range(1, 41):                       # 10 s of only public heartbeats; the acks never arrive
        t = i * 250_000
        e.on_event(book(t, i + 1), t)
        seen += e.decide(t)
    assert any(isinstance(a, RequestSnapshot) for a in seen)


def test_dropped_rejection_is_released_by_authoritative_snapshot():
    lat = LatencyCfg(drop_private_from_s=0.0, drop_private_to_s=5.0)
    k, ex, eng, bot = world(lat)
    ex.submit(1, 1, SELL, 1001, 5, True, 0)                       # external ask at 1001
    ex.submit(1, 2, BUY, 999, 5, True, 0)
    o = eng.orders.new_order(BUY, 1005, 1, 0, 0)                   # would cross -> venue rejects
    ex.submit(100, o.cid, BUY, 1005, 1, True, 10)
    k.run(1_000_000)
    assert o.state == SENT                                         # reject report was lost
    ex.request_snapshot(100, 1_000_000)
    k.run(2_000_000)
    assert o.state == DONE, "snapshot must release an order the venue rejected"


def test_stale_snapshot_does_not_roll_back_state():
    e = engine("s0")
    s = _quote(e)
    cid = s[BUY].cid
    e.on_event(OrderAck(1, 1, cid), 1)
    e.on_event(FillReport(2, 1, 1, cid, BUY, s[BUY].price, 1, 10), 2)
    newer = Snapshot(10, 1, 1, -s[BUY].price * 100 - 10, 1, ((cid, BUY, s[BUY].price, 1, 1, "done"),), cid, 2)
    e.on_event(newer, 10)
    older = Snapshot(5, 1, 0, 0, 0, ((cid, BUY, s[BUY].price, 1, 0, "live"),), cid, 1)
    e.on_event(older, 11)
    assert e.ledger.inventory == 1, "older snapshot rolled the ledger back"


def test_invariants_still_checked_after_reconciliation():
    e = engine("s0", check_invariants=True)
    s = _quote(e)
    cid = s[BUY].cid
    snap = Snapshot(5, 1, 0, 0, 0, ((cid, BUY, s[BUY].price, 1, 0, "live"),), cid, 1)
    e.paused = True
    e.on_event(snap, 5)
    assert e.counters.get("reconciled") == 1
    e.ledger.inventory += 3                       # corrupt after reconciliation
    assert e.check_invariants(), "fill-sum check must keep running after a reconcile"


# ---------------------------------------------------------------- P0-8
def _live_bid(e):
    s = _quote(e)
    e.on_event(OrderAck(1, 1, s[BUY].cid), 1)
    return s[BUY]


def test_conflicting_execution_payload_pauses_and_keeps_ledger():
    e = engine("s0")
    b = _live_bid(e)
    e.on_event(FillReport(2, 1, 77, b.cid, BUY, b.price, 1, 10), 2)
    e.on_event(FillReport(3, 2, 77, b.cid, BUY, b.price + 1, 1, 10), 3)   # same id, different price
    assert e.ledger.inventory == 1 and e.ledger.fills == 1
    assert e.paused and e.counters.get("integrity_incident", 0) >= 1


def test_overfill_is_rejected_without_mutation():
    e = engine("s0")
    b = _live_bid(e)
    e.on_event(FillReport(2, 1, 1, b.cid, BUY, b.price, 1, 10), 2)
    cash = e.ledger.cash_sub
    e.on_event(FillReport(3, 2, 2, b.cid, BUY, b.price, 1, 10), 3)        # order qty is 1
    assert e.ledger.inventory == 1 and e.ledger.cash_sub == cash and e.paused


def test_wrong_side_and_unknown_order_leave_state_unchanged():
    e = engine("s0")
    b = _live_bid(e)
    e.on_event(FillReport(2, 1, 1, b.cid, SELL, b.price, 1, 10), 2)       # wrong side
    assert e.ledger.inventory == 0 and e.ledger.cash_sub == 0
    e2 = engine("s0")
    _live_bid(e2)
    e2.on_event(FillReport(2, 1, 1, 999, BUY, 1000, 1, 10), 2)            # unknown client id
    assert e2.ledger.inventory == 0 and e2.paused


def test_valid_fill_before_ack_is_still_accepted():
    e = engine("s0")
    s = _quote(e)
    e.on_event(FillReport(2, 1, 1, s[BUY].cid, BUY, s[BUY].price, 1, 10), 2)
    assert e.ledger.inventory == 1 and not e.paused


# ---------------------------------------------------------------- 2B additions: recovery paths
def _rows(*orders):
    return tuple(orders)


def test_lost_final_fill_is_recovered_from_the_snapshot():
    e = engine("s0")
    b = _live_bid(e)
    # the only fill report (seq 1) is lost; nothing later arrives. A snapshot proves the fill happened.
    snap = Snapshot(500_000, 1, 1, -b.price * 100 - 10, 1, ((b.cid, BUY, b.price, 1, 1, "done"),), b.cid, 1)
    e.on_event(snap, 500_001)
    assert e.counters.get("lost_tail") == 1 and e.ledger.inventory == 1
    assert e.wm["fill"] == 1 and not e.paused


def test_snapshot_retry_then_halt_cancels_and_blocks_new_risk():
    e = engine("s0", snapshot_timeout_ms=1000, max_snapshot_retries=1)
    b = _live_bid(e)
    e.paused, e._need_snapshot = True, True
    kinds = []
    for i in range(1, 9):                                   # snapshots never arrive
        kinds += [type(a).__name__ for a in e.decide(i * 600_000)]
    assert e.halted and e.counters.get("snapshot_retry", 0) >= 1
    assert "RequestSnapshot" in kinds
    late = e.decide(10_000_000)
    assert not any(isinstance(a, SubmitOrder) for a in late)
    assert any(type(a).__name__ == "CancelOrder" for a in late) or e.orders.orders[b.cid].state != LIVE


def test_duplicate_and_reordered_snapshots_are_idempotent():
    e = engine("s0")
    b = _live_bid(e)
    snap = Snapshot(10, 1, 0, 0, 0, ((b.cid, BUY, b.price, 1, 0, "live"),), b.cid, 5)
    e.on_event(snap, 10)
    before = (e.ledger.cash_sub, e.ledger.inventory, dict(e.counters))
    e.on_event(snap, 11)                                     # same generation again
    e.on_event(Snapshot(9, 1, 0, 0, 0, ((b.cid, BUY, b.price, 1, 0, "live"),), b.cid, 4), 12)   # older generation
    assert (e.ledger.cash_sub, e.ledger.inventory) == before[:2]
    assert e.counters.get("stale_snapshot") == 2


def test_invalid_snapshot_does_not_replace_anything():
    e = engine("s0")
    b = _live_bid(e)
    e.on_event(FillReport(2, 1, 1, b.cid, BUY, b.price, 1, 10), 2)
    inv, cash = e.ledger.inventory, e.ledger.cash_sub
    bad = Snapshot(10, 1, 1, 0, 0, ((b.cid, BUY, b.price, 1, 5, "done"),), b.cid, 3)   # cum 5 > qty 1
    e.on_event(bad, 10)
    assert (e.ledger.inventory, e.ledger.cash_sub) == (inv, cash)
    assert e.counters.get("incident_snapshot_bad_quantity") == 1 and e.paused


def test_duplicate_across_snapshot_is_not_double_counted():
    e = engine("s0")
    b = _live_bid(e)
    snap = Snapshot(5, 1, 1, -b.price * 100 - 10, 1, ((b.cid, BUY, b.price, 1, 1, "done"),), b.cid, 1)
    e.paused = True
    e.on_event(snap, 5)
    assert e.ledger.inventory == 1
    e.on_event(FillReport(2, 1, 1, b.cid, BUY, b.price, 1, 10), 6)       # covered by the snapshot watermark
    assert e.ledger.inventory == 1 and e.counters.get("duplicate_private") == 1


def test_restart_adopts_unknown_live_orders_and_reserves_their_exposure():
    e = engine("s0")                                                    # fresh process, knows nothing
    e.paused, e._need_snapshot = True, True
    snap = Snapshot(5, 0, 0, 0, 0, ((7, BUY, 1000, 2, 0, "live"),), 7, 1)
    e.on_event(snap, 5)
    assert e.orders.exposure() == (2, 0) and e.orders.next_cid >= 7
    o = e.orders.new_order(SELL, 1010, 1, 6, 0)
    assert o.cid > 7                                                    # no client-id collision


def test_unknown_submitted_order_below_watermark_is_an_incident():
    e = engine("s0")
    s = _quote(e)
    snap = Snapshot(5, 0, 0, 0, 0, (), 99, 1)          # venue says it processed cid<=99 but knows none of ours
    e.paused = True
    e.on_event(snap, 5)
    assert e.counters.get("incident_unknown_submitted_orders") == 1


def test_mixed_watermarks_pause_for_a_fresh_snapshot():
    e = engine("s0")
    b = _live_bid(e)
    e.on_event(FillReport(2, 1, 1, b.cid, BUY, b.price, 1, 10), 2)     # fill seq 1 delivered, ack seq 1 delivered
    mixed = Snapshot(5, 3, 0, 0, 0, ((b.cid, BUY, b.price, 1, 0, "live"),), b.cid, 1)   # acks ahead, fills behind
    e.on_event(mixed, 5)
    assert e.paused and e.counters.get("incident_mixed_watermarks") == 1
    assert e.ledger.inventory == 1                                       # untouched


def test_audit_mismatch_is_an_incident():
    e = engine("s0")
    b = _live_bid(e)
    snap = Snapshot(5, 1, 0, 1234, 0, ((b.cid, BUY, b.price, 1, 0, "live"),), b.cid, 1)   # wrong cash at fill_seq 0
    e.on_event(snap, 5)
    assert e.counters.get("incident_audit_mismatch") == 1 and e.paused


def test_buffer_overflow_halts():
    e = engine("s0", max_buffer=3)
    b = _live_bid(e)
    e.paused = True
    for i in range(2, 8):
        e.on_event(FillReport(i, i, 100 + i, b.cid, BUY, b.price, 1, 10), i)
    assert e.halted


def test_ack_timeout_pauses_and_requests_a_snapshot():
    e = engine("s0", ack_timeout_ms=1000)
    _quote(e)
    kinds = []
    for i in range(1, 12):
        e.on_event(book(i * 250_000, i + 1), i * 250_000)
        kinds += [type(a) for a in e.decide(i * 250_000)]
    assert e.counters.get("ack_timeout") == 1 and RequestSnapshot in kinds
    assert not any(k is SubmitOrder for k in kinds[kinds.index(RequestSnapshot):])


def test_without_snapshot_capability_an_incident_halts_instead_of_guessing():
    e = engine("s0", snapshots_available=False)
    b = _live_bid(e)
    e.on_event(FillReport(2, 1, 1, b.cid, SELL, b.price, 1, 10), 2)     # wrong side
    assert e.halted and e.ledger.inventory == 0


def test_invariant_checks_run_and_are_counted():
    e = engine("s0", check_invariants=True)
    _live_bid(e)
    assert e.checks_run > 0 and not e.violations


def test_invariant_check_cost_does_not_grow_with_order_history():
    """The inventory invariant must not iterate every order ever created (it did, so it got slower all session)."""
    import time
    e = engine("s0", check_invariants=True)
    t0 = time.perf_counter()
    for i in range(1, 400):
        o = e.orders.new_order(BUY, 1000, 1, i, 0)
        e.orders.on_reject(o.cid)                       # retire it; history keeps growing
    for _ in range(2000):
        e.check_invariants()
    small_history_cost = time.perf_counter() - t0
    for i in range(400, 6000):
        o = e.orders.new_order(BUY, 1000, 1, i, 0)
        e.orders.on_reject(o.cid)
    t1 = time.perf_counter()
    for _ in range(2000):
        e.check_invariants()
    assert time.perf_counter() - t1 < 4 * small_history_cost + 0.05      # not proportional to the 15x larger history
    assert e.check_invariants() == []


def test_a_fill_on_an_order_retired_without_fills_is_quarantined_and_keeps_the_invariant():
    e = engine("s0", check_invariants=True)
    s = _quote(e)
    cid = s[BUY].cid
    e.on_event(OrderAck(1, 1, cid), 1)
    e.orders.on_cancel_requested(e.orders.orders[cid], 1)
    e.on_event(CancelAck(2, 2, cid, True, 0), 2)           # retired with zero fills
    assert e.orders.orders[cid].state == DONE
    e.on_event(FillReport(3, 1, 9, cid, BUY, s[BUY].price, 1, 10), 3)   # venue contradicts itself (booked before CHECK 4)
    assert e.check_invariants() == [] and e.ledger.inventory == 0 and e.paused and e.counters["incident_fill_after_final"] == 1
