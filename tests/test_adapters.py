"""Batch/stream parity, fault injection through the real transport, rejected actions."""
from aegismm.adapters.tournament_mock import run_batch, run_stream
from aegismm.adapters.contract import Capabilities
from aegismm.agent.engine import AgentEngine
from aegismm.agent.policies import make_policy
from aegismm.config import Config, with_latency, with_sim
from aegismm.domain import BUY, SELL, BookUpdate, FillReport, OrderAck, OrderReject, SubmitOrder
from aegismm.evaluation.runner import run_episode, single

CFG = with_sim(Config(), episode_s=60.0)


def eng(policy="s1", **kw):
    spec = single(CFG, "x", policy=policy, check_invariants=True, **kw)
    return AgentEngine(spec.cfg, CFG.instrument, make_policy(policy), seed=0, t_end_us=10**12), spec


def fixture():
    ev = []
    t = 0
    for i in range(1, 41):
        t = i * 100_000
        ev.append((t + 5000, BookUpdate(t, i, ((1000 + (i // 7) % 3, 5),), ((1003 + (i // 7) % 3, 5),))))
    ev.append((1_200_000, OrderAck(1_195_000, 1, 1)))
    ev.append((1_900_000, FillReport(1_890_000, 1, 1, 1, BUY, 999, 1, 10)))
    return ev


def test_batch_and_stream_agree():
    times = list(range(250_000, 4_000_001, 250_000))
    e1, _ = eng()
    e2, _ = eng()
    a = run_stream(e1, fixture(), times)
    b = run_batch(e2, fixture(), times)
    assert a == b
    assert (e1.ledger.cash_sub, e1.ledger.inventory) == (e2.ledger.cash_sub, e2.ledger.inventory)
    assert e1.orders.exposure() == e2.orders.exposure()
    assert any(a)


def test_rejected_submit_releases_reservation():
    e, _ = eng()
    e.on_event(BookUpdate(0, 1, ((1000, 5),), ((1003, 5),)), 0)
    acts = e.decide(0)
    sub = next(a for a in acts if isinstance(a, SubmitOrder) and a.side == BUY)
    assert e.orders.exposure()[0] == 1
    e.on_event(OrderReject(1, 1, sub.cid, "would_cross"), 1)
    assert e.orders.exposure()[0] == 0 and e.counters["reject_would_cross"] == 1


def test_capabilities_degrade_predictors():
    c = Capabilities(depth_levels=0, public_trades=False, private_fills=False)
    p = c.predictors_available()
    assert not any(p.values())
    assert all(Capabilities().predictors_available().values())


def test_dropped_private_messages_trigger_snapshot_reconciliation():
    lat = dict(drop_private_from_s=20.0, drop_private_to_s=24.0)
    cfg = with_latency(CFG, **lat)
    spec = single(cfg, "bot", policy="s0", check_invariants=True)
    r = run_episode(cfg, "balanced", 3, [spec], keep_engines=True)
    b = r.bots[0]
    triggers = sum(b.counters.get(k, 0) for k in ("gap", "ack_timeout", "lost_tail"))
    assert triggers >= 1 and b.counters.get("reconciled", 0) >= 1
    assert b.gate_violations == 0 and b.hard_violations == 0
    # after reconciliation the agent ledger equals venue truth
    assert b.engine.ledger.inventory == b.final_inv


def test_duplicate_fill_reports_do_not_double_count():
    cfg = with_latency(CFG, fill_dup_prob=0.5)
    spec = single(cfg, "bot", policy="s0", check_invariants=True)
    r = run_episode(cfg, "balanced", 3, [spec], keep_engines=True)
    b = r.bots[0]
    assert b.counters.get("duplicate_private", 0) > 0
    assert b.engine.ledger.inventory == b.final_inv and b.engine.ledger.fills == b.fills
    assert b.gate_violations == 0
