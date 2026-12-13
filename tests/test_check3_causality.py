"""The research rules in the real engine and venue: parity, information boundary and the observer. Reserved debug seeds only."""
import dataclasses
from functools import partial

import pytest

from aegismm.adapters.tournament_mock import run_stream
from aegismm.agent import check3 as c3
from aegismm.agent.check3 import Check3Policy, RuleSpec
from aegismm.agent.engine import AgentEngine
from aegismm.config import with_latency, with_sim
from aegismm.domain import BookUpdate, PublicTrade, SubmitOrder
from aegismm.evaluation import check3_trace as tr
from aegismm.evaluation.check3_policies import load_setup
from aegismm.evaluation.p4_run import Task, run_task
from aegismm.evaluation.runner import EpisodeSession, run_episode
from rl_helpers import ROOT

SET = load_setup(ROOT / "configs/research-check3.toml")
CFG = with_sim(SET.cfg, episode_s=45.0)
FAULTS = with_latency(CFG, drop_private_from_s=14.0, drop_private_to_s=18.0, fill_dup_prob=0.2, jitter_ms=10.0)
SEED = SET.raw["seeds"]["debug"][0]
PARENT = SET.bots["s4_tuned"]
OFF = dataclasses.replace(PARENT, factory=partial(Check3Policy, PARENT.cfg, PARENT.fill_model, RuleSpec()))
# the same machinery with a gate that opens often, so that 45 s contain changed decisions
EAGER = RuleSpec("retain", bonus=0.5, min_age_s=0.0)
LOUD = {a: dataclasses.replace(PARENT, name=a, factory=partial(Check3Policy, PARENT.cfg, PARENT.fill_model, r)) for a, r in (("retain_v1", EAGER), ("step_v1", RuleSpec("step", odds=50.0, buffer=0.0)))}


MARKET = {"retain_v1": "thin", "step_v1": "balanced"}             # where 45 s contain a change


def players(**kw):
    return {**SET.bots, **LOUD, **kw}


@pytest.mark.parametrize("cfg", (CFG, FAULTS))
@pytest.mark.parametrize("regime", ("thin", "queue_pressure"))
def test_a_disabled_rule_is_the_parent_to_the_last_subtick(cfg, regime):
    for bots in (("s4_tuned", "tight"), ("s4_tuned",)):
        t = Task("c3_debug", regime, SEED, bots)
        a, b = run_task(cfg, players(), t), run_task(cfg, players(s4_tuned=OFF), t)
        assert [(r["digest"], r["pnl_sub"], r["fees"], r["f_liq"]) for r in a] == [(r["digest"], r["pnl_sub"], r["fees"], r["f_liq"]) for r in b]


@pytest.mark.parametrize("arm", LOUD)
def test_the_observer_changes_nothing_and_repeats_are_identical(arm):
    t = Task("c3_debug", MARKET[arm], SEED, (arm, "tight"))
    plain, seen = run_task(CFG, players(), t), tr.play(CFG, players(), t)
    assert seen == tr.play(CFG, players(), t)
    for a, b in zip(plain, seen):
        assert a == {k: b[k] for k in a}
    me = seen[0]
    assert me["c3_real_buy"] + me["c3_real_sell"] > 0 and me["c3_filled"] <= me["c3_orders"] <= me["c3_real_buy"] + me["c3_real_sell"]
    assert me["c3_prop_buy"] + me["c3_prop_sell"] == me["c3_real_buy"] + me["c3_real_sell"] + me["c3_denied"]
    assert seen[1]["c3_orders"] == 0 and me["bad_rejects"] == 0 and me["live_n"] > 0 and me["live_s"] > 0


def test_the_engine_asks_once_per_decision_and_finishes_once(monkeypatch):
    calls = {"rule": 0, "parent": 0, "prepare": 0, "finish": 0}

    def count(cls, name, key):
        real = getattr(cls, name)

        def f(self, *a):
            calls[key] += name != "prepare"
            r = real(self, *a)
            if name == "prepare":
                calls[key] += r.view is not None
            return r
        monkeypatch.setattr(cls, name, f)
    count(Check3Policy, "quote", "rule")
    count(c3.S4, "quote", "parent")
    count(AgentEngine, "prepare", "prepare")
    asked = []
    real = AgentEngine.finish
    monkeypatch.setattr(AgentEngine, "finish", lambda self, p, q: (asked.append(q is not None), real(self, p, q))[1])
    run_task(CFG, players(), Task("c3_debug", "thin", SEED, ("retain_v1",)))
    assert calls["rule"] == calls["parent"] == calls["prepare"] == sum(asked) > 100


def recorded(arm):
    tap = {}
    run_episode(CFG, MARKET[arm], SEED, [LOUD[arm], SET.bots["tight"]], tap=tap)
    return tap[arm]


def replayed(arm, events, times, seed=0):
    e = AgentEngine(PARENT.cfg, CFG.instrument, LOUD[arm].factory(), seed=seed, t_end_us=int(CFG.sim.episode_s * 1e6))
    return run_stream(e, events, times), e


@pytest.mark.parametrize("arm", LOUD)
def test_decisions_follow_from_the_delivered_history_alone(arm):
    """No venue, rival, regime or seed behind the stream: the recorded messages are enough, and private randomness is unused."""
    rec = recorded(arm)
    times = [t for t, _ in rec["decisions"]]
    for seed in (0, 99):
        got, e = replayed(arm, rec["events"], times, seed)
        assert got == [a for _, a in rec["decisions"]]
        assert e.policy.stats()["overlay:changed"] > 0


@pytest.mark.parametrize("arm", LOUD)
def test_the_future_does_not_reach_back(arm):
    rec = recorded(arm)
    times = [t for t, _ in rec["decisions"]]
    cut = times[len(times) // 2]
    alt = [(t, e if t <= cut else dataclasses.replace(e, bids=tuple((p + 7, s) for p, s in e.bids), asks=tuple((p + 7, s) for p, s in e.asks)) if isinstance(e, BookUpdate)
            else dataclasses.replace(e, aggressor=-e.aggressor) if isinstance(e, PublicTrade) else e) for t, e in rec["events"]]
    a, b = replayed(arm, rec["events"], times)[0], replayed(arm, alt, times)[0]
    n = sum(t <= cut for t in times)
    assert a[:n] == b[:n] and a[n:] != b[n:]


def test_a_rival_under_another_name_gives_the_same_decisions():
    t = lambda n: run_task(CFG, players(other=dataclasses.replace(SET.bots["tight"], name="other")), Task("c3_debug", "thin", SEED, ("retain_v1", n)))[0]
    assert {k: v for k, v in t("tight").items() if k not in ("lineup", "digest")} == {k: v for k, v in t("other").items() if k not in ("lineup", "digest")}


@pytest.mark.parametrize("arm", LOUD)
def test_safety_under_gaps_duplicates_and_jitter(arm):
    for lat in ((), ((arm, "slow_cancel"),), ((arm, "slow_feed"),)):
        for r in tr.play(FAULTS, players(), Task("c3_debug", "queue_pressure", SEED, (arm, "tight"), lat=lat)):
            assert (r["hard"], r["gate"], r["viol"], r["nonfinite"], r["halted"]) == (0, 0, 0, 0, 0) and r["checks"] > 0 and r["conserved"]


def test_a_kept_order_keeps_its_identity_and_no_message_is_sent():
    s = EpisodeSession(CFG, "thin", SEED, [LOUD["retain_v1"], SET.bots["tight"]])
    e = s.live[0][0].engine
    seen, finish = [], e.finish

    def spy(p, q):
        d = e.policy.last if p.view is not None else None
        old = e.orders.working(d.side) if d is not None and d.changed else None
        acts = finish(p, q)
        if old is not None:
            assert e.orders.working(d.side).cid == old.cid and old.price == d.price and not [a for a in acts if isinstance(a, SubmitOrder) and a.side == d.side]
            assert old.cid not in [getattr(a, "cid", None) for a in acts]
            seen.append(old.cid)
        return acts
    e.finish = spy
    s.k.run(s.T)
    s.finalize()
    assert seen


def test_paired_replay_shares_the_prefix_and_differs_after_one_decision():
    got = [tr.paired_replay(CFG, PARENT, EAGER, SET.bots["tight"], "thin", SEED + i, seat) for i in range(2) for seat in (0, 1)]
    hit = [g for g in got if g["changed"]]
    assert hit and all(g["prefix"] for g in hit)
    none = tr.paired_replay(CFG, PARENT, RuleSpec("retain", bonus=0.0, min_age_s=44.0), SET.bots["tight"], "thin", SEED, 0)
    assert not none["changed"] and none["digest_parent"] == none["digest_changed"]
