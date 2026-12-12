"""reset/step interface over the unmodified episode: same kernel, exchange, engine, risk gate and finalizer.

The learner's engine pauses the kernel right after `prepare` and before any quote is chosen. `step(action)` finishes
that one decision through the ordinary engine path and resumes the event loop. Decisions at which the engine allows no
choice (paused, stale, halted, final cancel) are completed by the engine itself and folded into the running
transition; `info["clocks"]` is the number of decision intervals it spans, so a discount can be applied per interval.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from ..config import Config
from ..evaluation.runner import BOT_OWNER0, BotSpec, EpisodeSession
from ..sim.adversary import make_controller
from .rewards import Potential, RewardAccumulator, RewardCfg

LEARNER = "learner"


@dataclass(frozen=True)
class Scenario:
    regime: str
    seed: int
    perturb: object | None = None
    adversary: tuple | None = None
    opponents: tuple = ()           # BotSpecs of frozen rivals
    seat: int = 0


class TradingEnv:
    def __init__(self, cfg: Config, maker: BotSpec, reward: RewardCfg) -> None:
        if maker.rl is None:
            raise ValueError("the learner needs a catalogue policy")
        self.cfg, self.maker, self.reward_cfg = cfg, maker, reward
        self.choice = None
        self.result = None

    def reset(self, sc: Scenario):
        """-> (observation, mask) of the first eligible decision, or (None, None) if there is none."""
        bots = list(sc.opponents)
        seat = min(sc.seat, len(bots))
        bots.insert(seat, dataclasses.replace(self.maker, name=LEARNER))
        self.controller = make_controller(sc.adversary, sc.seed)
        self.s = EpisodeSession(self.cfg, sc.regime, sc.seed, bots, perturb=sc.perturb, adversary=self.controller)
        self.bot = self.s.live[seat][0]
        self.policy = self.bot.engine.policy
        self.seat = seat
        self.bot.on_prepared = self._on_prepared
        self.reward = RewardAccumulator(self.reward_cfg, self.s.ex, BOT_OWNER0 + seat, self.bot.engine.cfg.Q,
                                        self.bot.engine.counters, self.cfg.sim.initial_cash_sub)
        g = self.reward_cfg.potential_gamma
        self.potential = None if g is None else Potential(g, self.reward, self.s.plan)
        self.choice = self._prep = self.result = None
        self._advance()
        return self._view()

    def _on_prepared(self, bot, prep) -> None:
        self._prep = prep
        self.choice = self.policy.observe(prep.view)
        self.s.k.pause()

    def _advance(self) -> None:
        self.choice = None
        if self.s.k.run(self.s.T):
            self.result = self.s.finalize()

    def _view(self):
        return (None, None) if self.choice is None else (self.choice.x, self.choice.mask)

    def step(self, action: int):
        """-> (observation, mask, shaped reward, terminated, info). Uses exactly one prepared decision."""
        c, prep = self.choice, self._prep
        if c is None:
            raise RuntimeError("no decision is pending; call reset")
        if not (0 <= action < len(c.mask) and c.mask[action]):
            raise ValueError(f"illegal action {action}")
        t0 = prep.now
        self.bot.complete(prep, self.policy.act(c, action))
        self._advance()
        if self.choice is None:
            me = self.result.bots[self.seat]
            if not me.scorable:
                return None, None, 0.0, True, {"invalid": "unscorable", "clocks": 1, "raw_sub": 0}
            raw, r = self.reward.close(me.pnl_sub, self.s.T)
            if self.potential is not None:
                r += self.potential.term(self.s.T, 1, True)
            return None, None, r, True, {"raw_sub": raw, "clocks": 1, "result": me}
        now = self._prep.now
        raw, r = self.reward.advance(now)
        clocks = max(1, round((now - t0) / self.bot.engine.dt_us))
        if self.potential is not None:
            r += self.potential.term(now, clocks, False)
        return self.choice.x, self.choice.mask, r, False, {"raw_sub": raw, "clocks": clocks}
