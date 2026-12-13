"""CHECK 4 research policies M and MP: c4_quantile quotes, S5H takes over while the position that could still be reached is large.

Both children are complete, unchanged catalogue policies. Each has its own menu, observation history, normalizer and networks and sees
every eligible View exactly once. Only the selected child's networks run and only its own menu turns its action into a quote, so no
action id, feature or Q-value ever crosses over. One whole quote leaves this policy; the engine, its ledger and its risk gate are shared.

    lo = q - ua,  hi = q + ub          every executable lot counts: sent, live and cancel-pending
    r  = max(|lo|, |hi|)               the largest position that the outstanding orders can still produce
    overlap                            a cancel is pending on a side that still has another executable lot
    danger = r >= 5, for MP also overlap

The trigger is computed before the decision. It is no position limit: S5H may still add risk, and the first overlap created by a decision
is only seen at the next one."""
from __future__ import annotations

from dataclasses import dataclass

from .catalog import Catalog
from .policies import Policy, Quote, View
from .rl_policy import CatalogPolicy, Choice
from .selector import SelectorSpec

H, C = "H", "C"


@dataclass(frozen=True)
class HandoffRule:
    overlap: bool                    # False = M, True = MP
    enter: int = 5                   # lots; half of Q
    release: int = 3
    clocks: int = 2                  # consecutive eligible decisions at or below `release`

    def __post_init__(self) -> None:
        if type(self.overlap) is not bool or any(type(x) is not int for x in (self.enter, self.release, self.clocks)) \
                or not 0 <= self.release < self.enter or self.clocks < 1:
            raise ValueError("bad handoff rule")


def reach(q: int, ub: int, ua: int) -> int:
    return max(abs(q - ua), abs(q + ub))


def overlapping(ub: int, ua: int, pend_b: int, pend_a: int) -> bool:
    return (pend_b > 0 and ub >= 2) or (pend_a > 0 and ua >= 2)


class Handoff:
    """The two-state rule alone: a pure function of the sequence of observable exposures."""

    def __init__(self, rule: HandoffRule) -> None:
        self.rule, self.mode, self.clear, self.epoch = rule, C, 0, None

    def step(self, q: int, ub: int, ua: int, pend_b: int, pend_a: int, epoch: int) -> str:
        if epoch != self.epoch:
            self.mode, self.clear, self.epoch = C, 0, epoch
        k = self.rule
        r, over = reach(q, ub, ua), k.overlap and overlapping(ub, ua, pend_b, pend_a)
        if r >= k.enter or over:
            self.mode, self.clear = H, 0
        elif self.mode == H:
            self.clear = self.clear + 1 if r <= k.release else 0             # `over` is False here
            if self.clear >= k.clocks:
                self.mode, self.clear = C, 0
        return self.mode


@dataclass
class Decision:
    """What the last decision was made from. Read by evaluation observers; the policy itself never looks back at it."""
    now: int
    mode: str
    choices: dict                    # child -> Choice
    action: int
    quote: Quote


class HandoffPolicy(Policy):
    needs_context = True

    def __init__(self, rule: HandoffRule, h: SelectorSpec, c: SelectorSpec) -> None:
        for n, s in ((H, h), (C, c)):
            if (s.kind, s.mode, s.obs_version, s.history) != ("hybrid", "network", 1, 1):
                raise ValueError(f"child {n} is not a deterministic network policy with the Phase 3 observation")
        self.rule = rule
        self.name = "handoff_mp" if rule.overlap else "handoff_m"
        self.children = {H: CatalogPolicy(h), C: CatalogPolicy(c)}
        self.state = Handoff(rule)
        self.last: Decision | None = None
        self._stats: dict[str, int] = {}

    def check(self, cfg) -> None:
        Catalog.check(cfg)

    def _bump(self, k: str) -> None:
        self._stats[k] = self._stats.get(k, 0) + 1

    def stats(self) -> dict:
        return {**self._stats, **{f"{n}:{k}": v for n, p in self.children.items() for k, v in p.stats().items()}}

    def _withdraw(self, e: Exception) -> Quote:
        """An empty quote cancels both sides. The count disqualifies the run (evaluation/safety.py reads this key)."""
        self._bump("nonfinite_withdraw")
        self.last = None
        return Quote(info={"policy": self.name, "action": "withdraw", "error": str(e)})

    def quote(self, v: View) -> Quote:
        c, before = v.ctx, self.state.mode
        mode = self.state.step(v.q, c.ub, c.ua, c.pend_b, c.pend_a, c.epoch)
        self._bump("decisions")
        self._bump(f"mode_{mode}")
        if mode != before:
            self._bump(f"to_{mode}")
        choices, fault = {}, None
        for n, p in self.children.items():                               # both, always: each keeps its own history
            try:
                choices[n] = p.observe(v)
            except (FloatingPointError, OverflowError) as e:
                fault = fault or e
        if fault is not None:
            return self._withdraw(fault)
        me, ch = self.children[mode], choices[mode]
        try:
            a = me.selector.choose(ch.x, ch.menu, v.rng)
        except (FloatingPointError, OverflowError) as e:
            return self._withdraw(e)
        q = me.act(ch, a)
        self.last = Decision(v.now, mode, choices, a, q)
        if v.cfg.log_decisions:
            q.info.update(id=a, mode=mode, mask=[i for i, ok in enumerate(ch.mask) if ok], scores=me.selector.last_q, incumbent=ch.menu.incumbent)
        return q


__all__ = ["C", "Choice", "Decision", "H", "Handoff", "HandoffPolicy", "HandoffRule", "overlapping", "reach"]
