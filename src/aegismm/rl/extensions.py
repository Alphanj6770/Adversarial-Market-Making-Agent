"""Phase 4 learners (torch, training only): quantile-regression DQN, masked PPO and discrete SAC.

All three use the Phase 3 environment, catalogue, masks and episode generator, and all export plain ReLU networks of the
Phase 3 shape, so the deployed runtime needs no new code path:

    QR-DQN   Z(x, a) = {theta_1..theta_N}; export = mean of the atoms ("1.0") and mean of the lowest quarter ("1.0:cvar")
             (both are linear in the last layer, hence still a 64-64-k network)
    PPO/SAC  export = action logits; the deployed policy plays the mode of the learned stochastic policy"""
from __future__ import annotations

import math
import random
import time

import torch
import torch.nn.functional as F
from torch import nn

from ..evaluation.runner import stable_seed
from .dqn import Agent, DQNCfg, HeldExploration, Mix, QNet, Replay, env_ids, normalized, training_scenario
from .environment import TradingEnv
from .rewards import RewardCfg

ATOMS, TAIL = 32, 8


class QuantileNet(QNet):
    def __init__(self, d: int, k: int, h: int, n: int = ATOMS) -> None:
        super().__init__(d, k * n, h)
        self.k, self.n = k, n

    def atoms(self, x):
        return self.net(x).view(-1, self.k, self.n)

    def forward(self, x):
        z = self.net(x)
        return z.view(*z.shape[:-1], self.k, self.n).mean(-1)


def quantile_loss(pred, target, kappa: float = 1.0):
    """pred, target: (batch, N). Mean over both atom indices; the usual sum over predicted atoms is the same objective
    multiplied by N."""
    n = pred.shape[1]
    tau = (torch.arange(n, dtype=pred.dtype) + 0.5) / n
    u = target[:, None, :] - pred[:, :, None]
    hub = torch.where(u.abs() <= kappa, 0.5 * u * u, kappa * (u.abs() - 0.5 * kappa))
    return ((tau[None, :, None] - (u.detach() < 0).to(pred.dtype)).abs() * hub / kappa).mean()


class QuantileAgent(Agent):
    """Double DQN action choice on the mean; the target is the chosen action's whole set of target atoms."""

    def __init__(self, d, k, cfg: DQNCfg, seed, init=None) -> None:
        if init is not None:
            raise ValueError("the quantile learner starts from scratch")
        super().__init__(d, k, cfg, seed)
        torch.manual_seed(stable_seed(seed, "weights"))
        self.online, self.target, self.ema = (QuantileNet(d, k, cfg.hidden) for _ in range(3))
        self.target.load_state_dict(self.online.state_dict())
        self.ema.load_state_dict(self.online.state_dict())
        self.opt = torch.optim.Adam(self.online.parameters(), lr=cfg.lr)

    def update(self, lr: float) -> None:
        c = self.cfg
        for g in self.opt.param_groups:
            g["lr"] = lr
        x, a, r, x2, m2, done, disc = self.replay.sample(c.batch)
        i = torch.arange(len(a))
        with torch.no_grad():
            y = (r * c.reward_scale)[:, None].expand(-1, ATOMS).clone()
            act = ~done
            if act.any():
                best = self.online(x2[act]).masked_fill(~m2[act], -torch.inf).argmax(1)
                y[act] += disc[act][:, None] * self.target.atoms(x2[act])[torch.arange(len(best)), best]
        loss = quantile_loss(self.online.atoms(x)[i, a], y, c.reward_scale)    # rewards are scaled, so this is one tick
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

    def _reduce(self, atoms) -> list:
        lin = [m for m in self.ema.net if isinstance(m, nn.Linear)]
        out = [[m.weight.detach().double().tolist(), m.bias.detach().double().tolist()] for m in lin[:-1]]
        f, k = 1.0 / self.cfg.reward_scale, self.k
        W = lin[-1].weight.detach().double().view(k, ATOMS, -1)[:, atoms].mean(1) * f
        b = lin[-1].bias.detach().double().view(k, ATOMS)[:, atoms].mean(1) * f
        return [*out, [W.tolist(), b.tolist()]]

    def export(self) -> list:
        return self._reduce(slice(None))

    def extra_exports(self) -> dict:
        return {"cvar": self._reduce(slice(0, TAIL))}


# ====================================================================== shared pieces of the policy-gradient learners
def _logp(logits, mask):
    """Masked log-probabilities; an illegal action has probability zero and never contributes to a gradient."""
    return F.log_softmax(logits.masked_fill(~mask, -1e9), -1)


def _plain(net) -> list:
    return [[m.weight.detach().double().tolist(), m.bias.detach().double().tolist()] for m in net.net if isinstance(m, nn.Linear)]


class _Run:
    """Episode bookkeeping common to both trainers."""

    def __init__(self, cfg, maker, reward: RewardCfg, gamma: float, mix: Mix, seed_range, episodes: int, seed: int, checkpoints) -> None:
        torch.set_num_threads(1)
        torch.manual_seed(stable_seed(seed, "weights"))
        self.t0 = time.time()
        s = maker.rl
        self.spec, self.k, self.d = s, len(env_ids(s.kind)), s.input_dim
        self.env, self.gamma = TradingEnv(cfg, maker, reward), gamma
        self.mix, self.seed_range, self.episodes, self.seed = mix, seed_range, episodes, seed
        self.marks = {max(1, round(f * episodes)): f for f in checkpoints}
        self.rng = random.Random(stable_seed(seed, "exploration"))
        self.steps = self.invalid = 0
        self.nets, self.curve, self.pnl, self.acts = {}, [], [], {}

    def z(self, x):
        return normalized(x, self.spec.mean, self.spec.scale, ())

    def episode(self, ep: int, act) -> list | None:
        """rows (z, mask, a, r, z2 | None, mask2 | None, discount, extra); None when the episode cannot be scored."""
        x, mask = self.env.reset(training_scenario(self.seed_range, ep, self.seed, self.mix))
        rows, done, info = [], x is None, {}
        while not done:
            z, m = self.z(x), mask
            a, extra = act(z, m)
            self.acts[a] = self.acts.get(a, 0) + 1
            x, mask, r, done, info = self.env.step(a)
            rows.append((z, m, a, r, None if done else self.z(x), mask, self.gamma ** info["clocks"], extra))
            self.steps += 1
        if not rows or "invalid" in info:
            self.invalid += 1
            return None
        self.pnl.append(info["result"].pnl)
        return rows

    def log(self, ep: int, net, **kw) -> None:
        if ep % 50 == 0 and self.pnl:
            w = self.pnl[-50:]
            self.curve.append({"episode": ep, "steps": self.steps, "pnl_mean_50": sum(w) / len(w), **kw})
        if ep in self.marks:
            self.nets[str(self.marks[ep])] = _plain(net)

    def result(self, updates: int) -> dict:
        ids = env_ids(self.spec.kind)
        return {"nets": self.nets, "curve": self.curve, "steps": self.steps, "updates": updates, "episodes": self.episodes,
                "seed": self.seed, "invalid_episodes": self.invalid,
                "action_counts": {ids[a]: n for a, n in sorted(self.acts.items())}, "wall_s": time.time() - self.t0}


def _sample(logp, rng) -> int:
    u, acc, p = rng.random(), 0.0, logp.exp().tolist()
    last = max(range(len(p)), key=p.__getitem__)
    for a, w in enumerate(p):
        acc += w
        if w > 0 and u < acc:
            return a
    return last


# ====================================================================== masked PPO
def gae(rewards, values, discounts, lam: float) -> list[float]:
    """Generalized advantages for one terminated episode. A transition spanning n decision intervals carries gamma^n;
    lambda is applied per transition."""
    adv, out, nxt = 0.0, [0.0] * len(rewards), 0.0
    for i in range(len(rewards) - 1, -1, -1):
        last = i == len(rewards) - 1
        delta = rewards[i] + (0.0 if last else discounts[i] * nxt) - values[i]
        adv = delta + (0.0 if last else discounts[i] * lam * adv)
        out[i], nxt = adv, values[i]
    return out


def train_ppo(cfg, maker, reward: RewardCfg, gamma: float, mix: Mix, seed_range, episodes: int, seed: int,
              checkpoints=(0.8, 1.0), reward_scale: float = 0.1, hidden: int = 64, per_batch: int = 8, epochs: int = 4,
              minibatch: int = 256, clip: float = 0.2, lam: float = 0.95, lr: float = 3e-4, ent: float = 0.01) -> dict:
    R = _Run(cfg, maker, reward, gamma, mix, seed_range, episodes, seed, checkpoints)
    actor, critic = QNet(R.d, R.k, hidden), QNet(R.d, 1, hidden)
    opt = torch.optim.Adam([*actor.parameters(), *critic.parameters()], lr=lr)
    gen = torch.Generator().manual_seed(stable_seed(seed, "minibatch"))
    batch, updates = [], 0

    def act(z, m):
        with torch.no_grad():
            lp = _logp(actor(torch.tensor(z)), torch.tensor(m))
        a = _sample(lp, R.rng)
        return a, float(lp[a])

    for ep in range(1, episodes + 1):
        rows = R.episode(ep, act)
        if rows is not None:
            X = torch.tensor([t[0] for t in rows])
            with torch.no_grad():
                v = critic(X).squeeze(1).tolist()
            adv = gae([t[3] * reward_scale for t in rows], v, [t[6] for t in rows], lam)
            batch.append((X, torch.tensor([t[1] for t in rows]), torch.tensor([t[2] for t in rows]),
                          torch.tensor([t[7] for t in rows]), torch.tensor(adv), torch.tensor([a + b for a, b in zip(adv, v)])))
        if ep % per_batch == 0 and batch:
            X, M, A, L0, G, Y = (torch.cat(c) for c in zip(*batch))
            G = (G - G.mean()) / (G.std() + 1e-8)
            batch = []
            for g in opt.param_groups:
                g["lr"] = lr * max(0.05, 1 - ep / episodes)
            for _ in range(epochs):
                perm = torch.randperm(len(A), generator=gen)
                for i in range(0, len(A), minibatch):
                    j = perm[i:i + minibatch]
                    lp = _logp(actor(X[j]), M[j])
                    ratio = (lp.gather(1, A[j, None]).squeeze(1) - L0[j]).exp()
                    pg = -torch.min(ratio * G[j], ratio.clamp(1 - clip, 1 + clip) * G[j]).mean()
                    H = -(lp.exp() * lp.masked_fill(~M[j], 0.0)).sum(1).mean()
                    loss = pg + 0.5 * F.smooth_l1_loss(critic(X[j]).squeeze(1), Y[j]) - ent * H
                    if not torch.isfinite(loss):
                        raise FloatingPointError("training diverged")
                    opt.zero_grad(set_to_none=True)
                    loss.backward()
                    nn.utils.clip_grad_norm_([*actor.parameters(), *critic.parameters()], 0.5)
                    opt.step()
                    updates += 1
        R.log(ep, actor)
    return R.result(updates)


# ====================================================================== discrete soft actor-critic
def train_dsac(cfg, maker, reward: RewardCfg, gamma: float, mix: Mix, seed_range, episodes: int, seed: int,
               checkpoints=(0.8, 1.0), reward_scale: float = 0.1, hidden: int = 64, batch: int = 128, warmup: int = 10_000,
               update_every: int = 4, lr: float = 3e-4, tau: float = 0.005, entropy_share: float = 0.3) -> dict:
    """Twin critics, categorical actor, learned temperature with target entropy = entropy_share * log(#legal). The actor
    is updated on next states, whose masks the replay already stores."""
    R = _Run(cfg, maker, reward, gamma, mix, seed_range, episodes, seed, checkpoints)
    actor, q1, q2, t1, t2 = (QNet(R.d, R.k, hidden) for _ in range(5))
    t1.load_state_dict(q1.state_dict())
    t2.load_state_dict(q2.state_dict())
    log_a = torch.zeros(1, requires_grad=True)
    oq, oa, ot = (torch.optim.Adam(p, lr=lr) for p in ([*q1.parameters(), *q2.parameters()], actor.parameters(), [log_a]))
    rep = Replay(200_000, R.d, R.k, torch.Generator().manual_seed(stable_seed(seed, "minibatch")))
    hold, debt, updates = HeldExploration(4.0, R.rng), 0.0, 0

    def act(z, m):
        if R.steps < warmup:
            a = hold.pick(1.0, R.env.choice.menu, m)
            if a is not None:
                return a, 0.0
        with torch.no_grad():
            return _sample(_logp(actor(torch.tensor(z)), torch.tensor(m)), R.rng), 0.0

    for ep in range(1, episodes + 1):
        hold.reset()
        rows = R.episode(ep, act)
        if rows is not None:
            rep.add_episode([(z, a, r, z2, m2, g) for z, _, a, r, z2, m2, g, _ in rows])
            if R.steps >= warmup:
                debt += len(rows) / update_every
        while debt >= 1:
            debt -= 1
            x, a, r, x2, m2, done, disc = rep.sample(batch)
            alpha, act_ = log_a.exp().detach(), ~done
            with torch.no_grad():
                y = r * reward_scale
                lp = _logp(actor(x2[act_]), m2[act_])
                soft = (lp.exp() * (torch.min(t1(x2[act_]), t2(x2[act_])) - alpha * lp.masked_fill(~m2[act_], 0.0))).sum(1)
                y[act_] += disc[act_] * soft
            lq = sum(F.smooth_l1_loss(q(x).gather(1, a[:, None]).squeeze(1), y) for q in (q1, q2))
            oq.zero_grad(set_to_none=True)
            lq.backward()
            nn.utils.clip_grad_norm_([*q1.parameters(), *q2.parameters()], 10.0)
            oq.step()
            lp = _logp(actor(x2[act_]), m2[act_])
            p, safe = lp.exp(), lp.masked_fill(~m2[act_], 0.0)
            with torch.no_grad():
                q = torch.min(q1(x2[act_]), q2(x2[act_]))
            la = (p * (alpha * safe - q)).sum(1).mean()
            if not (torch.isfinite(lq) and torch.isfinite(la)):
                raise FloatingPointError("training diverged")
            oa.zero_grad(set_to_none=True)
            la.backward()
            nn.utils.clip_grad_norm_(actor.parameters(), 10.0)
            oa.step()
            gap = (-(p * safe).sum(1) - entropy_share * m2[act_].sum(1).float().log()).detach().mean()
            ot.zero_grad(set_to_none=True)
            (log_a.exp() * gap).sum().backward()
            ot.step()
            updates += 1
            with torch.no_grad():
                for o, t in ((q1, t1), (q2, t2)):
                    for s, d in zip(o.parameters(), t.parameters()):
                        d.lerp_(s, tau)
        R.log(ep, actor, alpha=math.exp(log_a.item()))
    return R.result(updates)
