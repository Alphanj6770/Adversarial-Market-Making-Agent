"""Masked Double DQN (torch, training only) and the episode trainers for the maker and for the market adversary.

    a* = argmax_{legal a'} Q_online(x', a'),   y = r + (1 - done) gamma^n Q_target(x', a*),   loss = Huber(Q(x, a) - y)

n is the number of decision intervals the transition spans. Rewards are multiplied by `reward_scale` (0.1) so the Huber
threshold of 1 is 10 ticks: a small threshold would estimate something close to the median and ignore exactly the rare
large adverse-selection losses that matter. Exported weights are rescaled back to ticks."""
from __future__ import annotations

import math
import random
import time
import warnings
from dataclasses import dataclass

warnings.filterwarnings("ignore", message=".*Failed to initialize NumPy.*")
import torch                                  # noqa: E402
import torch.nn.functional as F               # noqa: E402
from torch import nn                          # noqa: E402

from ..evaluation.runner import stable_seed
from ..sim.adversary import ACTIONS as ADV_ACTIONS
from ..sim.adversary import OBS_FIELDS, Controller
from ..sim.scenarios import TUNE_REGIMES
from .domain_randomization import sample
from .environment import Scenario, TradingEnv
from .rewards import RewardAccumulator, RewardCfg


@dataclass(frozen=True)
class DQNCfg:
    gamma: float = 0.99
    lr: float = 3e-4
    lr_final: float = 3e-5
    batch: int = 128
    buffer: int = 200_000
    warmup: int = 10_000                # random decisions before the first update
    update_every: int = 4               # environment decisions per gradient step
    target_sync: int = 1000
    eps_final: float = 0.05
    eps_fraction: float = 0.6
    hold: float = 4.0                   # mean length (decisions) of one exploratory action
    reward_scale: float = 0.1
    clip: float = 10.0
    ema: float = 0.999                  # exported weights are an exponential average of the online weights
    hidden: int = 64


class QNet(nn.Module):
    def __init__(self, d: int, k: int, h: int) -> None:
        super().__init__()
        self.net = nn.Sequential(nn.Linear(d, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU(), nn.Linear(h, k))

    def forward(self, x):
        return self.net(x)


def ddqn_target(r, done, disc, next_mask, q_online_next, q_target_next):
    """Terminal rows never touch the (empty) next mask."""
    y = r.clone()
    act = ~done
    if act.any():
        a = q_online_next[act].masked_fill(~next_mask[act], -torch.inf).argmax(1, keepdim=True)
        y[act] += disc[act] * q_target_next[act].gather(1, a).squeeze(1)
    return y


class Replay:
    def __init__(self, cap: int, d: int, k: int, gen: torch.Generator) -> None:
        self.cap, self.n, self.i, self.gen = cap, 0, 0, gen
        self.x, self.x2 = torch.zeros(cap, d), torch.zeros(cap, d)
        self.m2 = torch.zeros(cap, k, dtype=torch.bool)
        self.a = torch.zeros(cap, dtype=torch.long)
        self.r, self.disc, self.done = torch.zeros(cap), torch.zeros(cap), torch.zeros(cap, dtype=torch.bool)

    def add_episode(self, rows: list) -> None:
        """rows: (x, a, r, x2 | None, m2 | None, discount). x2 None = natural termination (no bootstrap)."""
        n = len(rows)
        if not n:
            return
        idx = torch.arange(self.i, self.i + n) % self.cap
        d, k = self.x.shape[1], self.m2.shape[1]
        self.x[idx] = torch.tensor([t[0] for t in rows])
        self.a[idx] = torch.tensor([t[1] for t in rows])
        self.r[idx] = torch.tensor([t[2] for t in rows])
        self.x2[idx] = torch.tensor([t[3] if t[3] is not None else (0.0,) * d for t in rows])
        self.m2[idx] = torch.tensor([t[4] if t[4] is not None else [False] * k for t in rows])
        self.done[idx] = torch.tensor([t[3] is None for t in rows])
        self.disc[idx] = torch.tensor([t[5] for t in rows])
        self.i, self.n = (self.i + n) % self.cap, min(self.cap, self.n + n)

    def sample(self, b: int):
        j = torch.randint(self.n, (b,), generator=self.gen)
        return self.x[j], self.a[j], self.r[j], self.x2[j], self.m2[j], self.done[j], self.disc[j]


class Agent:
    def __init__(self, d: int, k: int, cfg: DQNCfg, seed: int, init=None) -> None:
        torch.set_num_threads(1)
        torch.manual_seed(stable_seed(seed, "weights"))
        self.cfg, self.k = cfg, k
        self.online, self.target, self.ema = (QNet(d, k, cfg.hidden) for _ in range(3))
        if init is not None:
            self._load(init)
        self.target.load_state_dict(self.online.state_dict())
        self.ema.load_state_dict(self.online.state_dict())
        self.opt = torch.optim.Adam(self.online.parameters(), lr=cfg.lr)
        self.replay = Replay(cfg.buffer, d, k, torch.Generator().manual_seed(stable_seed(seed, "minibatch")))
        self.rng = random.Random(stable_seed(seed, "exploration"))
        self.updates = 0
        self.loss = 0.0

    def greedy(self, x, mask) -> int:
        with torch.no_grad():
            q = self.online(torch.tensor(x)).tolist()
        return max((a for a in range(self.k) if mask[a]), key=lambda a: (q[a], -a))

    def update(self, lr: float) -> None:
        c = self.cfg
        for g in self.opt.param_groups:
            g["lr"] = lr
        x, a, r, x2, m2, done, disc = self.replay.sample(c.batch)
        with torch.no_grad():
            y = ddqn_target(r * c.reward_scale, done, disc, m2, self.online(x2), self.target(x2))
        loss = F.smooth_l1_loss(self.online(x).gather(1, a[:, None]).squeeze(1), y)
        if not torch.isfinite(loss):
            raise FloatingPointError("training diverged")
        self.opt.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(self.online.parameters(), c.clip)
        self.opt.step()
        self.updates += 1
        self.loss += 0.01 * (loss.item() - self.loss)
        with torch.no_grad():
            for e, p in zip(self.ema.parameters(), self.online.parameters()):
                e.lerp_(p, 1 - c.ema)
        if self.updates % c.target_sync == 0:
            self.target.load_state_dict(self.online.state_dict())

    def export(self) -> list:
        """EMA weights as plain float lists, output layer rescaled to ticks."""
        lin = [m for m in self.ema.net if isinstance(m, nn.Linear)]
        out = []
        for i, m in enumerate(lin):
            f = 1.0 / self.cfg.reward_scale if i == len(lin) - 1 else 1.0
            out.append([(m.weight.detach().double() * f).tolist(), (m.bias.detach().double() * f).tolist()])
        return out

    def extra_exports(self) -> dict:
        """Further networks derived from the same weights (distributional learners)."""
        return {}

    def _load(self, net) -> None:
        lin = [m for m in self.online.net if isinstance(m, nn.Linear)]
        with torch.no_grad():
            for i, (m, (W, b)) in enumerate(zip(lin, net)):
                f = self.cfg.reward_scale if i == len(lin) - 1 else 1.0
                m.weight.copy_(torch.tensor(W) * f)
                m.bias.copy_(torch.tensor(b) * f)


class HeldExploration:
    """epsilon = long-run share of exploratory decisions; each exploratory action is held for a geometric time so that
    behaviours are experienced with the queue position they would really have."""

    def __init__(self, hold: float, rng: random.Random) -> None:
        self.hold, self.rng, self.a, self.n = hold, rng, None, 0

    def reset(self) -> None:
        self.a, self.n = None, 0

    def pick(self, eps: float, menu, mask) -> int | None:
        if self.n > 0 and self.a is not None:
            self.n -= 1
            r = menu.rep[self.a]
            if r >= 0 and mask[r]:
                return r
        self.n = 0
        start = eps / (self.hold * (1 - eps) + eps)
        if self.rng.random() >= start:
            return None
        legal = [i for i, ok in enumerate(mask) if ok]
        self.a = legal[self.rng.randrange(len(legal))]
        while self.hold > 1 and self.rng.random() > 1 / self.hold:
            self.n += 1
        return self.a


@dataclass(frozen=True)
class Mix:
    """What training episodes look like. Probabilities of a randomized market, an adversary and a rival; the rest is
    nominal. Only TUNE_REGIMES are ever used here: the structural stress families are never trained on."""
    randomize: float = 0.0
    adversary: float = 0.0
    adversaries: tuple = ()
    opponent: float = 0.0
    opponents: tuple = ()


def training_scenario(seed_range: tuple, i: int, rep_seed: int, mix: Mix) -> Scenario:
    rng = random.Random(stable_seed(rep_seed, "episode", i))
    seed = rng.randint(*seed_range)
    reg = TUNE_REGIMES[rng.randrange(len(TUNE_REGIMES))]
    u_r, u_a, u_o = rng.random(), rng.random(), rng.random()
    pert = sample(stable_seed(rep_seed, i), reg) if u_r < mix.randomize else None
    adv = mix.adversaries[rng.randrange(len(mix.adversaries))] if u_a < mix.adversary and mix.adversaries else None
    opp = (mix.opponents[rng.randrange(len(mix.opponents))],) if u_o < mix.opponent and mix.opponents else ()
    return Scenario(reg, seed, pert, adv, opp, rng.randrange(2) if opp else 0)


def normalized(x, mean, scale, zero) -> list:
    z = [max(-5.0, min(5.0, (a - m) / s)) for a, m, s in zip(x, mean, scale)]
    for i in zero:
        z[i] = 0.0
    return z


def train_maker(cfg, maker, reward: RewardCfg, dq: DQNCfg, mix: Mix, seed_range: tuple, episodes: int, seed: int,
                checkpoints: tuple = (0.6, 0.8, 1.0), init=None, eps_start: float = 1.0, learner=None) -> dict:
    """One replica. Reads training seeds only. Returns checkpoint networks (EMA) and the learning curve."""
    t0 = time.time()
    spec = maker.rl
    n_f = len(spec.fields)
    zero = tuple(spec.fields.index(z) + n_f * i for i in range(spec.history) for z in spec.zeroed)
    env = TradingEnv(cfg, maker, reward)
    ag = (learner or Agent)(spec.input_dim, len(env_ids(spec.kind)), dq, seed, init)
    explore = HeldExploration(dq.hold, ag.rng)
    per_ep = cfg.sim.episode_s * 1000 / cfg.agent.decision_ms
    total = episodes * per_ep
    warm = dq.warmup if init is None else min(dq.warmup, 5 * per_ep)
    marks = {max(1, round(f * episodes)): f for f in checkpoints}
    steps = debt = invalid = 0
    nets, curve, pnl, acts = {}, [], [], {}
    for ep in range(1, episodes + 1):
        x, mask = env.reset(training_scenario(seed_range, ep, seed, mix))
        explore.reset()
        rows, done = [], x is None
        while not done:
            frac = min(1.0, steps / (dq.eps_fraction * total))
            eps = 1.0 if steps < warm and init is None else eps_start + (dq.eps_final - eps_start) * frac
            z = normalized(x, spec.mean, spec.scale, zero)
            a = explore.pick(eps, env.choice.menu, mask)
            if a is None:
                a = ag.greedy(z, mask)
            acts[a] = acts.get(a, 0) + 1
            x, mask, r, done, info = env.step(a)
            rows.append((z, a, r, None if done else normalized(x, spec.mean, spec.scale, zero), mask,
                         dq.gamma ** info["clocks"]))
            steps += 1
        if "invalid" in (info if rows else {}):
            invalid += 1                                  # reported; an unscorable episode has no defined return
            continue
        ag.replay.add_episode(rows)
        pnl.append(info["result"].pnl)
        if steps >= warm:
            debt += len(rows) / dq.update_every
            lr = dq.lr_final + (dq.lr - dq.lr_final) * 0.5 * (1 + math.cos(math.pi * min(1.0, steps / total)))
            while debt >= 1:
                ag.update(lr)
                debt -= 1
        if ep % 50 == 0:
            curve.append({"episode": ep, "steps": steps, "pnl_mean_50": sum(pnl[-50:]) / len(pnl[-50:]), "eps": eps,
                          "loss": ag.loss, "updates": ag.updates})
        if ep in marks:
            nets[str(marks[ep])] = ag.export()
            nets.update({f"{marks[ep]}:{k}": v for k, v in ag.extra_exports().items()})
    return {"nets": nets, "curve": curve, "steps": steps, "updates": ag.updates, "episodes": episodes, "seed": seed,
            "invalid_episodes": invalid, "action_counts": {env_ids(spec.kind)[a]: n for a, n in sorted(acts.items())},
            "wall_s": time.time() - t0}


def env_ids(kind: str) -> tuple:
    from ..agent.catalog import ACTION_IDS
    return ACTION_IDS[kind]


# ====================================================================== adversary
class _LearningController(Controller):
    def __init__(self, seed: int, ag: Agent, eps: float, reward_of) -> None:
        super().__init__(seed)
        self.ag, self.eps, self.reward_of = ag, eps, reward_of
        self.rows, self.prev = [], None

    def choose(self, obs, mask):
        if self.prev is not None:
            self.rows.append((*self.prev, -self.reward_of(self.k.t), obs, mask, 1.0))
        legal = [i for i, ok in enumerate(mask) if ok]
        a = legal[self.ag.rng.randrange(len(legal))] if self.ag.rng.random() < self.eps else self.ag.greedy(obs, mask)
        self.prev = (obs, a)
        return a


def train_adversary(cfg, maker, reward: RewardCfg, seed_range: tuple, episodes: int, seed: int) -> dict:
    """Best response of the budgeted adversary to a FROZEN maker: block reward = minus the maker's shaped reward, so
    the undiscounted game is zero-sum between them. The maker never learns here."""
    from ..evaluation.runner import BOT_OWNER0, EpisodeSession
    t0 = time.time()
    dq = DQNCfg(gamma=1.0, warmup=1500, update_every=1, target_sync=500, buffer=50_000, hidden=32, batch=128)
    ag = Agent(len(OBS_FIELDS), len(ADV_ACTIONS), dq, seed)
    blocks, returns = 0, []
    for ep in range(1, episodes + 1):
        sc = training_scenario(seed_range, ep, seed, Mix())
        eps = 1.0 if blocks < dq.warmup else max(0.1, 1.0 - 1.5 * ep / episodes)
        box: dict = {}
        ctl = _LearningController(sc.seed, ag, eps, lambda now: box["acc"].advance(now)[1])
        s = EpisodeSession(cfg, sc.regime, sc.seed, [maker], adversary=ctl)
        eng = s.live[0][0].engine
        box["acc"] = RewardAccumulator(reward, s.ex, BOT_OWNER0, eng.cfg.Q, eng.counters)
        s.k.run(s.T)
        me = s.finalize().bots[0]
        if not me.scorable:
            continue
        ctl.rows.append((*ctl.prev, -box["acc"].close(me.pnl_sub, s.T)[1], None, None, 1.0))
        ag.replay.add_episode(ctl.rows)
        blocks += len(ctl.rows)
        returns.append(me.pnl)
        if blocks >= dq.warmup:
            lr = dq.lr_final + (dq.lr - dq.lr_final) * (1 - ep / episodes)
            for _ in range(len(ctl.rows)):
                ag.update(lr)
    n = max(1, len(returns) // 5)
    return {"net": ag.export(), "blocks": blocks, "episodes": episodes, "maker_pnl_first": sum(returns[:n]) / n,
            "maker_pnl_last": sum(returns[-n:]) / n, "seed": seed, "wall_s": time.time() - t0}
