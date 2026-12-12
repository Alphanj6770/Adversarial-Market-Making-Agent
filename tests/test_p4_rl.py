"""Phase 4 learners, observation V2, frame stacks and the privileged training potential."""
import dataclasses
import json
import math
import random

import pytest

from aegismm.agent.bundle import BundleError, build_rl_bundle, load_bundle, save_bundle
from aegismm.agent.competition import FEATURES
from aegismm.agent.observation import DIM, FIELDS, HISTORY_SPACING, FrameStack, fields, observation_schema
from aegismm.agent.rl_policy import CatalogPolicy
from aegismm.evaluation.runner import run_episode
from aegismm.rl.environment import Scenario, TradingEnv
from aegismm.rl.rewards import RewardCfg
from rl_helpers import CFG, FM, ROOT, SEED, CHILDREN, bot, spec

SPLIT = {"train": [1, 2]}


def shaped_spec(version, history, seed=0):
    d, r = len(fields(version)) * history, random.Random(seed)
    lay = lambda i, o: (tuple(tuple(r.gauss(0, 0.3) for _ in range(i)) for _ in range(o)), tuple(r.gauss(0, 0.1) for _ in range(o)))
    return spec("network", nets=((lay(d, 8), lay(8, 12)),), mean=(0.0,) * d, scale=(1.0,) * d, obs_version=version, history=history)


# ---------------------------------------------------------------- observation versions
def test_phase3_schema_is_untouched_and_new_versions_extend_it():
    stored = json.loads((ROOT / "results/phase3/selected_bundle.json").read_text())["observation_schema"]
    assert observation_schema() == stored == observation_schema(1, 1)
    assert fields(2)[:DIM] == FIELDS and fields(2)[DIM:] == FEATURES
    assert len({observation_schema(v, h)["sha256"] for v in (1, 2) for h in (1, 4)}) == 4
    for bad in ((3, 1), (1, 2), (0, 1)):
        with pytest.raises(ValueError):
            observation_schema(*bad)


def test_v2_prefix_equals_v1_in_the_same_market():
    seen = {1: [], 2: []}

    class Spy(CatalogPolicy):
        def observe(self, v):
            c = super().observe(v)
            seen[self.spec.obs_version].append(c.x)
            return c

    for ver in (1, 2):
        s = spec("static", action=1, obs_version=ver)
        run_episode(CFG, "queue_pressure", SEED, [dataclasses.replace(bot(s), factory=lambda s=s: Spy(s))])
    assert len(seen[1]) == len(seen[2]) > 100
    assert [x[:DIM] for x in seen[2]] == seen[1]
    extra = [x[DIM:] for x in seen[2]]
    assert all(math.isfinite(f) and abs(f) <= 5 for e in extra for f in e)
    used = [name for i, name in enumerate(FEATURES) if len({e[i] for e in extra}) > 1]
    assert set(used) == set(FEATURES)                                    # every feature moves; none is a dead input


def test_frame_stack_order_padding_and_gap_reset():
    f, out = FrameStack(4), None
    for i in range(20):
        out = f.push((float(i),), 0)
    assert out == (19.0, 19.0 - HISTORY_SPACING, 19.0 - 2 * HISTORY_SPACING, 19.0 - 3 * HISTORY_SPACING)
    assert f.push((99.0,), 1) == (99.0,) * 4                             # a new feed epoch never mixes with the old one
    f2 = FrameStack(4)
    for i in range(6):
        out = f2.push((float(i),), 0)
    assert out == (5.0, 1.0, 0.0, 0.0)


@pytest.mark.parametrize("version,history", [(2, 1), (1, 4), (2, 4)])
def test_new_shapes_round_trip_through_a_bundle(tmp_path, version, history):
    b = bot(shaped_spec(version, history))
    raw = build_rl_bundle(b.rl, b.cfg, CFG.instrument, SPLIT, {}, {}, {})
    save_bundle(raw, tmp_path / "b.json")
    got = load_bundle(tmp_path / "b.json", CFG.instrument)
    assert (got.rl.obs_version, got.rl.history) == (version, history)
    a = run_episode(CFG, "balanced", SEED, [b])
    c = run_episode(CFG, "balanced", SEED, [dataclasses.replace(b, cfg=got.agent, rl=got.rl)])
    assert a.digest == c.digest and a.bots[0].fills > 0
    raw["observation_schema"]["version"] = 1 if version == 2 else 2      # right hash, wrong meaning
    from aegismm.agent.bundle import sha
    raw.pop("bundle_sha256")
    raw["bundle_sha256"] = sha(raw)
    save_bundle(raw, tmp_path / "c.json")
    with pytest.raises(BundleError):
        load_bundle(tmp_path / "c.json", CFG.instrument)


def test_wrong_input_width_is_refused():
    with pytest.raises(ValueError):
        dataclasses.replace(shaped_spec(1, 1), obs_version=2)
    with pytest.raises(ValueError):
        dataclasses.replace(shaped_spec(1, 1), zeroed=("refill_bid",))   # a V2 name on a V1 policy


# ---------------------------------------------------------------- privileged potential
@pytest.mark.parametrize("gamma", [0.99, 1.0])
def test_potential_changes_no_trajectory_return(gamma):
    """The discounted sum of r' equals that of r on the same actions, whatever the hidden path did."""
    out = {}
    for pot in (None, gamma):
        env = TradingEnv(CFG, bot(spec("random")), RewardCfg(2.0, 0.01, pot))
        x, mask = env.reset(Scenario("jump_reversal", SEED))
        rng, total, disc, done, n, terms = random.Random(1), 0.0, 1.0, False, 0, []
        while not done:
            legal = [i for i, ok in enumerate(mask) if ok]
            x, mask, r, done, info = env.step(legal[rng.randrange(len(legal))])
            total += disc * r
            terms.append(r)
            disc *= gamma ** info["clocks"]
            n += 1
        out[pot] = (total, terms, info["result"].pnl_sub)
    assert out[None][2] == out[gamma][2]
    assert out[None][0] == pytest.approx(out[gamma][0], abs=1e-7)
    assert out[None][1] != out[gamma][1]                                 # the timing of the reward did change


def test_potential_is_refused_without_a_discount_and_never_stored_in_a_bundle():
    with pytest.raises(ValueError):
        RewardCfg(potential_gamma=0.0)
    for f in (ROOT / "src/aegismm/agent").glob("*.py"):
        assert "rewards" not in f.read_text() and "potential" not in f.read_text(), f


# ---------------------------------------------------------------- learners (torch)
torch = pytest.importorskip("torch", reason="training dependency group not installed")

from aegismm.agent.selector import forward                                          # noqa: E402
from aegismm.rl.dqn import DQNCfg, Mix, train_maker                                  # noqa: E402
from aegismm.rl.extensions import (ATOMS, TAIL, QuantileAgent, _logp, _sample, gae, quantile_loss, train_dsac,  # noqa: E402
                                   train_ppo)
from aegismm.rl.pipeline import freeze_net, load, placeholder                       # noqa: E402
from aegismm.config import load_config                                              # noqa: E402

T = torch.tensor


def test_quantile_loss_by_hand_and_minimizer():
    # one predicted atom (tau = .5), target 2 away: |.5 - 0| * (2 - .5) = .75
    assert float(quantile_loss(T([[0.0]]), T([[2.0]]))) == pytest.approx(0.75)
    # two atoms tau = .25, .75 at 0 against one target at -.5: Huber .125, weights |.25 - 1| and |.75 - 1|
    assert float(quantile_loss(T([[0.0, 0.0]]), T([[-0.5]]))) == pytest.approx((0.75 + 0.25) * 0.125 / 2)
    g = torch.Generator().manual_seed(0)
    y = torch.where(torch.rand(4000, generator=g) < 0.1, -20.0, 1.0)     # a rare large loss
    th = torch.zeros(1, ATOMS, requires_grad=True)
    opt = torch.optim.Adam([th], lr=0.2)
    for _ in range(1500):
        opt.zero_grad()
        quantile_loss(th, y[None]).backward()
        opt.step()
    a = sorted(th.detach()[0].tolist())
    assert a[0] < -18 and a[-1] > 0.5 and sum(a) / ATOMS == pytest.approx(float(y.mean()), abs=0.6)


def test_quantile_exports_are_linear_reductions_of_the_atoms():
    ag, r = QuantileAgent(DIM, 12, DQNCfg(), 1), random.Random(0)
    mean, tail = freeze_net(ag.export()), freeze_net(ag.extra_exports()["cvar"])
    for _ in range(20):
        x = [r.gauss(0, 1) for _ in range(DIM)]
        with torch.no_grad():
            z = ag.ema.atoms(T([x]))[0] / ag.cfg.reward_scale
        assert forward(mean, x) == pytest.approx(z.mean(1).tolist(), abs=1e-3)
        assert forward(tail, x) == pytest.approx(z[:, :TAIL].mean(1).tolist(), abs=1e-3)


def test_quantile_learner_prefers_the_mean_and_its_tail_prefers_safety():
    """Action 0 pays .4 for sure; action 1 pays 1 with probability .9 and -2.5 otherwise (mean .65, worst quarter < 0)."""
    ag, rng = QuantileAgent(2, 2, DQNCfg(gamma=0.99, batch=64, target_sync=50, reward_scale=1.0, ema=0.9, hidden=16), 3), random.Random(0)
    s = (1.0, 0.0)
    for _ in range(3000):
        a = rng.randrange(2)
        ag.replay.add_episode([(s, a, 0.4 if a == 0 else (1.0 if rng.random() < 0.9 else -2.5), None, None, 0.99)])
    for _ in range(3000):
        ag.update(3e-3)
    m, t = forward(ag.export(), s), forward(ag.extra_exports()["cvar"], s)
    assert m[1] > m[0] and t[0] > t[1]


def test_the_quantile_threshold_is_one_tick_at_the_training_reward_scale():
    """Pays +1 tick with probability .9 and -20 otherwise: mean -1.1, mean of the lowest quarter -7.4. With a threshold of
    ten ticks (the reward scale forgotten) the same run reads -2.2 and -8.9."""
    ag, rng = QuantileAgent(2, 2, DQNCfg(gamma=0.99, batch=256, target_sync=50, ema=0.99, hidden=16), 3), random.Random(0)
    assert ag.cfg.reward_scale == 0.1
    s = (1.0, 0.0)
    for i in range(4000):
        ag.replay.add_episode([(s, 0, -20.0 if i % 10 == 0 else 1.0, None, None, 0.99)])
    for k in range(4000):
        ag.update(3e-3 if k < 3000 else 3e-4)
    m, t = forward(ag.export(), s)[0], forward(ag.extra_exports()["cvar"], s)[0]
    assert m == pytest.approx(-1.1, abs=0.5) and t == pytest.approx(-7.4, abs=1.0)


def test_gae_by_hand():
    # two transitions, the first spans two intervals: discounts gamma^2, gamma
    adv = gae([1.0, 2.0], [0.5, 1.0], [0.81, 0.9], 0.5)
    assert adv[1] == pytest.approx(1.0)                                  # terminal: 2 - 1
    assert adv[0] == pytest.approx(1 + 0.81 * 1.0 - 0.5 + 0.81 * 0.5 * 1.0)


def test_masked_policy_never_samples_an_illegal_action_and_survives_one_legal_action():
    lp = _logp(T([9.0, 0.0, 0.0]), T([False, True, True]))
    assert float(lp.exp()[1]) == pytest.approx(0.5) and float(lp.exp()[0]) == 0.0
    r = random.Random(0)
    assert {_sample(lp, r) for _ in range(200)} == {1, 2}
    one = _logp(T([9.0, -50.0]), T([False, True]))
    assert _sample(one, r) == 1 and float(one[1]) == 0.0


@pytest.fixture(scope="module")
def p3():
    return load(load_config(ROOT / "configs/research-phase3.toml"))


@pytest.mark.parametrize("which", ["ppo", "dsac", "qr", "potential", "v2h4"])
def test_short_training_is_reproducible_legal_and_loadable(p3, which):
    p = dataclasses.replace(p3, cfg=CFG)
    ver, hist = (2, 4) if which == "v2h4" else (1, 1)
    d = len(fields(ver)) * hist
    nm = {"mean": (0.0,) * d, "scale": (1.0,) * d, "obs_version": ver, "history": hist}
    maker = bot(placeholder(p, "hybrid", nm))
    rw = RewardCfg(2.0, 0.01, 0.99 if which == "potential" else None)
    mix = Mix(randomize=0.7)

    def once():
        if which == "ppo":
            return train_ppo(CFG, maker, rw, 0.99, mix, (90001, 90020), 4, 7, (1.0,), per_batch=2)
        if which == "dsac":
            return train_dsac(CFG, maker, rw, 0.99, mix, (90001, 90020), 4, 7, (1.0,), warmup=200, update_every=20)
        return train_maker(CFG, maker, rw, DQNCfg(warmup=200, update_every=20), mix, (90001, 90020), 4, 7, (1.0,),
                           learner=QuantileAgent if which == "qr" else None)

    a, b = once(), once()
    assert a["nets"] == b["nets"] and a["updates"] > 0 and a["invalid_episodes"] == 0
    for net in a["nets"].values():
        s = dataclasses.replace(maker.rl, mode="network", nets=(freeze_net(net),))
        r = run_episode(CFG, "balanced", SEED, [bot(s)]).bots[0]
        assert r.hard_violations == r.gate_violations == 0 and r.policy_stats.get("nonfinite_withdraw", 0) == 0
    assert set(a["nets"]) == ({"1.0", "1.0:cvar"} if which == "qr" else {"1.0"})
