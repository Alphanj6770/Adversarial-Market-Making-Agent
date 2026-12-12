"""CatalogPolicy: the deployed Phase 3 policy = catalogue + observation + selector. No learning, no torch, no I/O.

It sees a View and returns a desired Quote. Orders, cancels, reservations, the reduce-only rule and recovery stay in the
engine. Any non-finite value in the observation or the inference makes it withdraw for that decision (fail closed) and
count `nonfinite_withdraw`. Other errors are programming errors and are not caught."""
from __future__ import annotations

from dataclasses import dataclass

from .catalog import WITHDRAW, Catalog, Menu
from .competition import CompetitionTracker
from .observation import FrameStack, ObservationBuilder
from .policies import Policy, Quote, View
from .selector import Selector, SelectorSpec


@dataclass
class Choice:
    """One eligible decision, before an action is chosen."""
    view: View
    menu: Menu
    x: tuple
    mask: list


class CatalogPolicy(Policy):
    needs_context = True

    def __init__(self, spec: SelectorSpec) -> None:
        self.spec = spec
        self.name = f"s5_{spec.kind}"
        self.catalog = Catalog(spec.kind, spec.children, spec.fill_model)
        self.obs = ObservationBuilder(spec.children["s2_fee"])
        self.selector = Selector(spec)
        self.tracker = self.stack = None
        if spec.obs_version == 2:
            self.tracker = CompetitionTracker()
            self.on_public = self.tracker.on_public      # the engine forwards delivered public events only if this exists
        if spec.history > 1:
            self.stack = FrameStack(spec.history)
        self._stats: dict[str, int] = {}
        self._last: int | None = None

    def check(self, cfg) -> None:
        Catalog.check(cfg)

    def stats(self) -> dict:
        return dict(self._stats)

    def _bump(self, k: str, n: int = 1) -> None:
        self._stats[k] = self._stats.get(k, 0) + n

    def observe(self, v: View) -> Choice:
        """Exactly once per eligible decision (the observation keeps history)."""
        menu = self.catalog.menu(v)
        x = self.obs.build(v, menu)
        if self.tracker is not None:
            x += self.tracker.features(v.now)
        if self.stack is not None:
            x = self.stack.push(x, v.ctx.epoch)
        return Choice(v, menu, x, self.selector.mask(menu))

    def act(self, c: Choice, action: int) -> Quote:
        q = self.catalog.quote(c.view, c.menu, action)
        self._bump("decisions")
        self._bump(f"a_{self.catalog.ids[action]}")
        self._bump("mask_size", sum(c.mask))
        if self._last is not None and action != self._last:
            self._bump("switches")
        self._last = action
        return q

    def quote(self, v: View) -> Quote:
        c = None
        try:
            c = self.observe(v)
            a = self.selector.choose(c.x, c.menu, v.rng)
        except (FloatingPointError, OverflowError) as e:
            self._bump("nonfinite_withdraw")
            if c is None:                                     # not even a menu: an empty quote cancels both sides
                self._bump("decisions")
                return Quote(info={"policy": self.name, "action": "withdraw", "error": str(e)})
            a = WITHDRAW
        q = self.act(c, a)
        if v.cfg.log_decisions:
            q.info.update(id=a, mask=[i for i, ok in enumerate(c.mask) if ok], scores=self.selector.last_q,
                          incumbent=c.menu.incumbent)
        return q
