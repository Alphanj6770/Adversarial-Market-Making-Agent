"""The pausable session is the same simulator, and the reward is the same score."""
import importlib.util
import json
import random

import pytest

from aegismm.adapters.local import LocalBot
from aegismm.domain import US
from aegismm.evaluation.runner import EpisodeSession, run_episode
from aegismm.rl.domain_randomization import sample
from aegismm.rl.environment import Scenario, TradingEnv
from aegismm.rl.rewards import RewardAccumulator, RewardCfg
from aegismm.sim.kernel import Kernel
from rl_helpers import CFG, CHILDREN, FAULTS, ROOT, SEED, bot, child_bot, spec


def play(env, sc, pick):
    x, mask = env.reset(sc)
    rows, done = [], x is None
    while not done:
        a = pick(env, mask)
        x, mask, r, done, info = env.step(a)
        rows.append((a, r, info))
    return rows


def rand(seed=1):
    r = random.Random(seed)
    return lambda env, mask: r.choice([i for i, ok in enumerate(mask) if ok])


def test_refactor_reproduces_digests_recorded_before_phase3():
    s = importlib.util.spec_from_file_location("golden", ROOT / "scripts" / "golden_digests.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    assert m.compute() == json.loads((ROOT / "tests/data/golden_digests.json").read_text())


def test_pause_keeps_same_timestamp_order():
    def trace(pause):
        k, out = Kernel(), []
        def ev(n):
            out.append(n)
            if n == 1:
                if pause:
                    k.pause()
                else:
                    k.at(5, ev, 9, prio=1)          # what the resumed decision would schedule
        for prio, n in ((1, 0), (2, 1), (2, 2), (9, 3)):
            k.at(5, ev, n, prio=prio)
        if not k.run(5):
            assert out == [0, 1] and k.t == 5       # later events at the same timestamp are still queued
            k.at(5, ev, 9, prio=1)
            assert k.run(5)
        return out
    assert trace(True) == trace(False) == [0, 1, 9, 2, 3]


@pytest.mark.parametrize("cfg", [CFG, FAULTS], ids=["nominal", "faults"])
@pytest.mark.parametrize("regime", ["balanced", "thin", "shift"])
@pytest.mark.parametrize("action,child", [(1, "s2_fee"), (6, "s4_joint")])
def test_scripted_environment_equals_run_episode(cfg, regime, action, child):
    ref = run_episode(cfg, regime, SEED, [child_bot(child, "learner")])
    env = TradingEnv(cfg, bot(spec("static", action=action)), RewardCfg())
    rows = play(env, Scenario(regime, SEED), lambda e, m: e.choice.menu.rep[action])
    a, b = ref.bots[0], env.result.bots[0]
    assert env.result.digest == ref.digest and env.result.events == ref.events
    assert (b.pnl_sub, b.fills, b.counters, b.rms_inv) == (a.pnl_sub, a.fills, a.counters, a.rms_inv)
    assert sum(i["raw_sub"] for _, _, i in rows) == ref.bots[0].pnl_sub


@pytest.mark.parametrize("cfg", [CFG, FAULTS], ids=["nominal", "faults"])
@pytest.mark.parametrize("kind", ["hybrid", "direct"])
def test_rewards_telescope_to_the_liquidation_score(cfg, kind):
    for regime in ("balanced", "thin", "jump_reversal"):
        env = TradingEnv(cfg, bot(spec(kind=kind)), RewardCfg(2.0, 0.01))
        rows = play(env, Scenario(regime, SEED, sample(SEED, regime), ("random",)), rand())
        me, R = env.result.bots[0], env.reward
        assert sum(i["raw_sub"] for _, _, i in rows) == me.pnl_sub == R.total_sub
        assert sum(r for _, r, _ in rows) == pytest.approx(me.pnl - 2.0 * R.total_inventory - 0.01 * R.total_messages)
        assert R.total_messages == me.orders_sent + me.cancels_sent
        assert me.hard_violations == me.violation_events == 0
        # exact integral against an independent walk over the venue fills
        q = t = acc = 0
        for f in env.s.ex.fills_by_owner[100]:
            acc += q * q * (f[0] - t)
            q, t = q + f[1] * f[3], f[0]
        acc += q * q * (env.s.T - t)
        assert R.total_inventory == pytest.approx(acc / US / 100)


class _Ex:
    def __init__(self):
        from aegismm.domain import Instrument
        self.inst, self.mid = Instrument(), None
        self.ledger = type("L", (), {"cash": {1: 0}, "inv": {1: 0}})()
        self.fills_by_owner = {1: []}

    def mid_at(self, t):
        return self.mid

    def fill(self, ts, side, px, qty, fee):
        self.fills_by_owner[1].append((ts, side, px, qty, fee))
        self.ledger.cash[1] += -side * px * qty * 100 - fee
        self.ledger.inv[1] += side * qty


def test_hand_accounting_fixture():
    ex = _Ex()
    ex.mid = 1000.0
    r = RewardAccumulator(RewardCfg(0, 0), ex, 1, 10, {})
    ex.fill(1, 1, 999, 1, 10)
    assert r.advance(10)[0] == 90
    ex.mid = 997.0
    assert r.advance(20)[0] == -300
    ex.fill(25, -1, 996, 1, 10)
    assert r.close(-320, 30)[0] == -110
    with pytest.raises(RuntimeError):
        r.close(-320, 30)


def test_inventory_integral_and_message_penalty_by_hand():
    ex, c = _Ex(), {}
    ex.mid = 1000.0
    r = RewardAccumulator(RewardCfg(2.0, 0.01), ex, 1, 10, c)
    ex.fill(0, 1, 1000, 2, 0)
    ex.fill(100_000, -1, 1000, 3, 0)
    c.update(orders_sent=3, cancels_sent=1)
    raw, shaped = r.advance(250_000)
    assert raw == 0 and r.total_inventory == pytest.approx(0.0055) and shaped == pytest.approx(-0.011 - 0.04)


def test_invalid_marks_are_carried_then_reconciled():
    ex = _Ex()
    r = RewardAccumulator(RewardCfg(0, 0), ex, 1, 10, {})
    ex.fill(1, 1, 999, 1, 10)
    assert r.advance(5)[0] == 0                     # no mark has ever existed: nothing is invented
    ex.mid = 1000.0
    assert r.advance(10)[0] == 90
    ex.mid = None
    ex.fill(12, -1, 1001, 1, 10)
    assert r.advance(15)[0] == 90 and r.stale_marks == 2
    assert r.total_sub == 180


def test_reset_isolation_and_single_use():
    env = TradingEnv(CFG, bot(spec()), RewardCfg())
    a = play(env, Scenario("trend", SEED), rand())
    play(env, Scenario("thin", SEED + 1), rand(7))
    b = play(env, Scenario("trend", SEED), rand())
    assert [(x[0], x[1]) for x in a] == [(x[0], x[1]) for x in b]
    with pytest.raises(RuntimeError):
        env.step(0)
    with pytest.raises(RuntimeError):
        env.s.finalize()


def test_illegal_action_is_refused_and_a_decision_cannot_finish_twice():
    env = TradingEnv(CFG, bot(spec()), RewardCfg())
    _, mask = env.reset(Scenario("balanced", SEED))
    with pytest.raises(ValueError):
        env.step(mask.index(False))
    prep = env._prep
    env.step(0)
    with pytest.raises(RuntimeError):
        env.bot.complete(prep, env.policy.act(env.choice, 0))


def test_forced_intervals_are_folded_and_counted():
    env = TradingEnv(FAULTS, bot(spec()), RewardCfg())
    rows = play(env, Scenario("burst", SEED), rand())
    assert max(i["clocks"] for _, _, i in rows) > 1


def test_early_finalize_is_refused():
    s = EpisodeSession(CFG, "balanced", SEED, [child_bot("s2_fee")])
    with pytest.raises(RuntimeError):
        s.finalize()
