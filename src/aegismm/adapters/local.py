"""Transport between an AgentEngine and the local exchange (simulated delay, per-channel FIFO)."""
from __future__ import annotations

import time

from ..config import LatencyCfg
from ..domain import CancelOrder, RequestSnapshot, SubmitOrder
from ..agent.engine import AgentEngine
from ..sim.exchange import Exchange
from ..sim.kernel import Kernel
from ..sim.scenarios import EpisodePlan
from .contract import Capabilities


class LocalBot:
    def __init__(self, name: str, owner: int, engine: AgentEngine, ex: Exchange, kernel: Kernel,
                 lat: LatencyCfg, rng, prio: int, plan: EpisodePlan | None = None,
                 t_end_us: int = 0, time_decisions: bool = True) -> None:
        self.name, self.owner, self.engine, self.ex, self.k = name, owner, engine, ex, kernel
        self.lat, self.rng, self.prio, self.plan = lat, rng, prio, plan
        self.t_end = t_end_us
        self.time_decisions = time_decisions
        self.sub = ex.subscribe(owner, self._deliver, prio, lat)
        self._last = {"submit": 0, "cancel": 0}
        self.actions_sent = 0
        self.on_prepared = None         # external control: called with (bot, Prepared) instead of the policy

    def capabilities(self) -> Capabilities:
        return Capabilities(max_position=self.engine.cfg.Q, msgs_per_s=self.engine.cfg.msgs_per_s)

    def _deliver(self, ev, now: int) -> None:
        self.engine.on_event(ev, now)

    def start(self, first: int = 0) -> None:
        self.k.at(first, self.tick, first, prio=self.prio)

    def tick(self, now: int) -> None:
        if self.on_prepared is not None:
            p = self.engine.prepare(now)
            if p.view is not None:
                self.on_prepared(self, p)          # the controller must call complete(p, quote)
            else:
                self.complete(p, None)
            return
        t0 = time.perf_counter_ns() if self.time_decisions else 0
        acts = self.engine.decide(now)
        if self.time_decisions:
            self.engine.decision_ns.append(time.perf_counter_ns() - t0)
        self._after(acts, now)

    def complete(self, p, quote) -> None:
        self._after(p.acts if p.closed else self.engine.finish(p, quote), p.now)

    def _after(self, acts, now: int) -> None:
        self.send(acts, now)
        nxt = now + self.engine.dt_us
        if nxt < self.t_end:
            self.k.at(nxt, self.tick, nxt, prio=self.prio)

    def _delay(self, base_ms: float) -> int:
        j = self.rng.uniform(0.0, self.lat.jitter_ms) if self.lat.jitter_ms > 0 else 0.0
        return int((base_ms + j) * 1000)

    def send(self, acts, now: int) -> None:
        for a in acts:
            self.actions_sent += 1
            if isinstance(a, SubmitOrder):
                t = max(self._last["submit"], now + self._delay(self.lat.submit_ms))
                self._last["submit"] = t
                self.k.at(t, self.ex.submit, self.owner, a.cid, a.side, a.price, a.qty, a.post_only, t, prio=self.prio)
            elif isinstance(a, CancelOrder):
                extra = self.plan.params_at(now)["extra_cancel_ms"] if self.plan else 0.0
                t = max(self._last["cancel"], now + self._delay(self.lat.cancel_ms + extra))
                self._last["cancel"] = t
                self.k.at(t, self.ex.cancel, self.owner, a.cid, t, prio=self.prio)
            elif isinstance(a, RequestSnapshot):
                t = now + self._delay(self.lat.submit_ms)
                self.k.at(t, self.ex.request_snapshot, self.owner, t, prio=self.prio)
