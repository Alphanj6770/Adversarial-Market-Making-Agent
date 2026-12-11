"""Identical delivered history gives identical decisions; future events never leak backwards."""
import dataclasses

from aegismm.adapters.tournament_mock import run_stream
from aegismm.agent.engine import AgentEngine
from aegismm.agent.policies import make_policy
from aegismm.config import Config, with_sim
from aegismm.domain import BookUpdate, PublicTrade
from aegismm.evaluation.runner import run_episode, single

CFG = with_sim(Config(), episode_s=40.0)


def tapped(policy="s3", **kw):
    tap: dict = {}
    spec = single(CFG, "bot", policy=policy, beta=(0.4, 0.5, 0.2), **kw)
    run_episode(CFG, "burst", 5, [spec], tap=tap)
    return spec, tap["bot"]


def fresh_engine(spec):
    return AgentEngine(spec.cfg, CFG.instrument, make_policy(spec.cfg.policy), seed=0, t_end_us=int(CFG.sim.episode_s * 1e6))


def decisions_of(spec, events, times):
    # engine seed is irrelevant for deterministic policies
    return run_stream(fresh_engine(spec), events, times)


def test_replaying_recorded_history_reproduces_decisions():
    spec, rec = tapped()
    times = [t for t, _ in rec["decisions"]]
    got = decisions_of(spec, rec["events"], times)
    assert got == [a for _, a in rec["decisions"]]
    assert any(a for a in got)


def test_future_mutation_leaves_earlier_decisions_identical():
    spec, rec = tapped()
    times = [t for t, _ in rec["decisions"]]
    cut = times[len(times) // 2]
    base = decisions_of(spec, rec["events"], times)

    mutated = []
    for t, e in rec["events"]:
        if t > cut and isinstance(e, BookUpdate):
            e = dataclasses.replace(e, bids=tuple((p + 7, s) for p, s in e.bids), asks=tuple((p + 7, s) for p, s in e.asks))
        elif t > cut and isinstance(e, PublicTrade):
            e = dataclasses.replace(e, price=e.price + 7, aggressor=-e.aggressor)
        mutated.append((t, e))
    alt = decisions_of(spec, mutated, times)
    n = sum(1 for t in times if t <= cut)
    assert n > 10
    assert alt[:n] == base[:n]
    assert alt[n:] != base[n:]       # the mutation really does matter after the cut
