"""Learning mathematics by hand, a solvable toy, and torch/runtime agreement. Needs the `rl` dependency group."""
import random

import pytest

torch = pytest.importorskip("torch", reason="training dependency group not installed")

from aegismm.agent.observation import DIM                                     # noqa: E402
from aegismm.agent.selector import forward                                    # noqa: E402
from aegismm.rl.dqn import Agent, DQNCfg, HeldExploration, Mix, ddqn_target, train_maker, training_scenario  # noqa: E402
from aegismm.rl.pipeline import bot as pbot, freeze_net, load, placeholder     # noqa: E402
from aegismm.rl.rewards import RewardCfg                                       # noqa: E402
from aegismm.sim.scenarios import TUNE_REGIMES                                 # noqa: E402
from rl_helpers import CFG, NORM, ROOT                                         # noqa: E402

T = torch.tensor


def test_masked_double_dqn_target_by_hand():
    on, tg = T([[1.0, 5.0, 2.0], [9.0, 9.0, 9.0]]), T([[0.8, 9.0, 1.6], [7.0, 7.0, 7.0]])
    m = T([[True, False, True], [False, False, False]])
    y = ddqn_target(T([0.3, 0.3]), T([False, True]), T([0.99, 0.99]), m, on, tg)
    assert y.tolist() == pytest.approx([1.884, 0.3])


def test_solves_a_known_two_step_problem():
    """State s0: action 0 pays 0.2 now and ends; action 1 pays 0 and leads to s1, where action 1 pays 1 (action 2 is
    illegal there and would pay 5). A myopic learner prefers 0, the correct long-horizon choice is 1."""
    s0, s1 = (1.0, 0.0), (0.0, 1.0)
    for gamma, want in ((0.99, 1), (0.0, 0)):
        ag = Agent(2, 3, DQNCfg(gamma=gamma, lr=3e-3, batch=32, target_sync=50, reward_scale=1.0, ema=0.9, hidden=16), 3)
        rng = random.Random(0)
        for _ in range(300):
            a, b = rng.randrange(2), rng.randrange(2)
            ep = [(s0, a, 0.2 if a == 0 else 0.0, None if a == 0 else s1, None if a == 0 else [True, True, False], gamma)]
            if a == 1:
                ep.append((s1, b, float(b), None, None, gamma))
            ag.replay.add_episode(ep)
        for _ in range(800):
            ag.update(3e-3)
        assert ag.greedy(s0, [True, True, False]) == want
        assert ag.greedy(s1, [True, True, False]) == 1


def test_runtime_matches_torch_on_random_states():
    ag = Agent(DIM, 12, DQNCfg(), 1)
    net, r = freeze_net(ag.export()), random.Random(2)
    near = 0
    for _ in range(1000):
        x = [r.gauss(0, 1.5) for _ in range(DIM)]
        with torch.no_grad():
            q = [v / ag.cfg.reward_scale for v in ag.ema(T(x)).tolist()]
        p = forward(net, x)
        assert p == pytest.approx(q, abs=1e-4, rel=1e-5)
        top = sorted(q, reverse=True)
        if top[0] - top[1] > 2e-4:
            assert p.index(max(p)) == q.index(max(q))
        else:
            near += 1
    assert near < 20


def test_export_import_round_trip():
    a = Agent(DIM, 12, DQNCfg(), 1)
    b = Agent(DIM, 12, DQNCfg(), 2, init=a.export())
    x = [0.1] * DIM
    assert b.online(T(x)).tolist() == pytest.approx(a.ema(T(x)).tolist(), abs=1e-5)


def test_exploration_is_legal_held_and_has_the_requested_share():
    class M:
        rep = [0, 1, 1, 3]
    h, n, seen = HeldExploration(4.0, random.Random(1)), 0, set()
    for _ in range(40_000):
        a = h.pick(0.3, M, [True, True, False, False])
        n += a is not None
        seen.add(a)
    assert seen == {None, 0, 1} and n / 40_000 == pytest.approx(0.3, abs=0.02)


def test_training_never_leaves_the_declared_split_or_regimes():
    p = load(__import__("aegismm.config", fromlist=["x"]).load_config(ROOT / "configs/research-phase3.toml"))
    lo, hi = p.raw["seeds"]["train"]
    for i in range(2000):
        s = training_scenario((lo, hi), i, 7, Mix(randomize=0.5, adversary=0.5, adversaries=(("random",),)))
        assert lo <= s.seed <= hi and s.regime in TUNE_REGIMES


def test_training_is_reproducible_and_finite():
    p = load(__import__("aegismm.config", fromlist=["x"]).load_config(ROOT / "configs/research-phase3.toml"))
    mk = pbot(p, "learner", placeholder(p, "hybrid", NORM))
    run = lambda: train_maker(CFG, mk, RewardCfg(), DQNCfg(warmup=300, batch=32), Mix(), (90001, 90020), 6, 1)
    a, b = run(), run()
    assert a["nets"] == b["nets"] and a["updates"] > 50 and a["invalid_episodes"] == 0
