"""Duplicate fills, cancel races, lost acknowledgements and reconciliation."""
from aegismm.agent.engine import AgentEngine
from aegismm.agent.orders import CANCEL_PENDING, DONE, LIVE, SENT
from aegismm.agent.policies import make_policy
from aegismm.config import AgentCfg
from aegismm.domain import (BUY, SELL, BookUpdate, CancelAck, FillReport, Instrument, OrderAck,
                            RequestSnapshot, Snapshot, SubmitOrder)

INST = Instrument()


def engine(**kw):
    cfg = AgentCfg(policy="s0", check_invariants=True, **kw)
    return AgentEngine(cfg, INST, make_policy("s0"), seed=1, t_end_us=10**12)


def book(ts, seq, bid=1000, ask=1003):
    return BookUpdate(ts, seq, ((bid, 5),), ((ask, 5),))


def quoted(e, t=0):
    e.on_event(book(t, 1), t)
    acts = e.decide(t)
    subs = [a for a in acts if isinstance(a, SubmitOrder)]
    assert len(subs) == 2
    return {a.side: a for a in subs}


def test_duplicate_fill_applied_once():
    e = engine()
    s = quoted(e)
    e.on_event(OrderAck(1, 1, s[BUY].cid), 1)
    f = FillReport(2, 1, 77, s[BUY].cid, BUY, s[BUY].price, 1, 10)
    e.on_event(f, 2)
    e.on_event(f, 3)                      # same report again
    assert e.ledger.inventory == 1 and e.ledger.fills == 1
    assert e.counters.get("duplicate_private") == 1
    # even without the sequence guard the ledger itself is idempotent by fill id
    assert e.ledger.apply_fill(f) is False and e.ledger.inventory == 1
    assert not e.violations


def test_cancel_request_keeps_exposure_until_fills_accounted():
    e = engine()
    s = quoted(e)
    cid = s[BUY].cid
    e.on_event(OrderAck(1, 1, cid), 1)
    o = e.orders.orders[cid]
    e.orders.on_cancel_requested(o)
    assert o.state == CANCEL_PENDING and e.orders.exposure()[0] == 1   # still reserved
    # venue says: cancelled after 1 lot had already filled. The ack overtakes the fill report.
    e.on_event(CancelAck(2, 2, cid, True, 1), 2)
    assert o.state != DONE and e.orders.exposure()[0] == 1   # fill not yet accounted
    e.on_event(FillReport(1, 1, 5, cid, BUY, s[BUY].price, 1, 10), 3)
    assert o.state == DONE and e.orders.exposure() == (0, 1)
    assert e.ledger.inventory == 1 and not e.violations


def test_cancel_of_filled_order_is_late_but_consistent():
    e = engine()
    s = quoted(e)
    cid = s[SELL].cid
    e.on_event(OrderAck(1, 1, cid), 1)
    e.on_event(FillReport(2, 1, 9, cid, SELL, s[SELL].price, 1, 10), 2)
    assert e.orders.orders[cid].state == DONE        # fully filled
    e.on_event(CancelAck(3, 2, cid, False, 1), 3)    # too-late cancel is harmless
    assert e.ledger.inventory == -1 and not e.violations


def test_gap_pauses_requests_snapshot_and_reconciles():
    e = engine()
    s = quoted(e)
    cid = s[BUY].cid
    e.on_event(OrderAck(1, 1, cid), 1)
    # fill report seq 1 is lost; seq 2 arrives -> gap
    lost = FillReport(2, 1, 11, cid, BUY, s[BUY].price, 1, 10)
    later = FillReport(3, 2, 12, s[SELL].cid, SELL, s[SELL].price, 1, 10)
    e.on_event(later, 3)
    assert e.paused and e.counters["gap"] == 1
    acts = e.decide(250_000)
    assert [type(a) for a in acts] == [RequestSnapshot]      # no new risk while paused
    assert e.decide(500_000) == []                           # snapshot already requested
    cash = -s[BUY].price * 100 - 10 + s[SELL].price * 100 - 10
    snap = Snapshot(4, ack_seq=1, fill_seq=1, cash_sub=-s[BUY].price * 100 - 10, inventory=1,
                    orders=((cid, BUY, s[BUY].price, 1, 1, "done"), (s[SELL].cid, SELL, s[SELL].price, 1, 0, "live")),
                    submit_wm=s[SELL].cid, gen=1)
    e.on_event(snap, 5)
    assert not e.paused
    # buffered fill (seq 2 > watermark 1) is applied on top of the snapshot
    assert e.ledger.inventory == 0 and e.ledger.cash_sub == cash
    assert e.orders.orders[cid].state == DONE
    e.on_event(lost, 6)                                      # stale seq 1 ignored: already in snapshot
    assert e.ledger.inventory == 0

