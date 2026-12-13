"""Session guard: a policy-independent overlay of P&L and flow-toxicity controls (opt-in).

The RiskGate bounds *position*, *credit* and *messages*. It does not look at money: a policy that keeps losing inside its
position limit is never stopped. Production market makers run a second, policy-independent layer for that. This module
is that layer. It wraps any policy (analytical or learned) and only ever *removes* or *widens* quotes, so it cannot add
risk the wrapped policy would not have taken (the one exception, the flatten quote of the kill switch, reduces |q|).

Controls, all in ticks and evaluated once per decision on delivered data only (never the hidden fundamental):

1. Loss kill switch. W_t = C_t + q_t m_t is the marked wealth of the agent's own ledger (0 at the start). If
   W_t <= -max_loss_ticks the guard latches into reduce-only for the rest of the session: no quote may increase |q|,
   and the reducing side is placed at the touch to flatten. Latched means it never re-arms inside the session.
2. Drawdown throttle. D_t = max_{s<=t} W_s - W_t. While D_t >= max_drawdown_ticks both quotes are widened by
   dd_widen_ticks (less fill rate, more edge per fill) and the inventory-increasing side is quoted only when |q| is
   below half the hard limit.
3. Toxicity circuit breaker. Every own fill is marked out after tox_markout_s on the delivered mid:
   m_buy = m_{t+h} - p, m_sell = p - m_{t+h} (ticks per lot; negative = picked off). If the mean of the last
   tox_window markouts on one side is <= -tox_threshold_ticks (with at least tox_min_fills of them), that side is
   pulled for tox_cooldown_s unless quoting it reduces |q|. The evidence is cleared after a trip, so it re-arms only on
   new fills. This is a per-side, fill-conditioned version of the "VPIN-style" pull that desks use around news.
4. Price collar (fat-finger). A quote further than collar_ticks from the delivered mid, or one that would cross the
   delivered touch, is dropped. The policies already legalize prices, so this should never fire; it exists so that a
   numerical bug in a learned model cannot send an absurd price.

Invariants (tests/test_guardrails.py): after the kill switch trips no submitted order increases |q|; no submitted
price is outside the collar; with the guard disabled every replay digest is unchanged.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

from ..domain import BUY, SELL, FillReport
from .policies import Policy, Quote, View, make_policy


@dataclass(frozen=True)
class GuardCfg:
    max_loss_ticks: float = 100.0       # kill switch threshold on marked wealth, ticks
    max_drawdown_ticks: float = 40.0    # throttle threshold on drawdown from the session peak, ticks
    dd_widen_ticks: int = 1             # extra distance per side while throttled
    tox_window: int = 6                 # last N markouts per side
    tox_min_fills: int = 4              # evidence needed before the breaker may trip
    tox_markout_s: float = 2.0          # markout horizon
    tox_threshold_ticks: float = 1.5    # mean adverse markout per lot that trips the side
    tox_cooldown_s: float = 5.0         # how long a tripped side stays pulled
    collar_ticks: int = 25              # max distance of a quote from the delivered mid
    jump_ticks: float = 4.0             # shock breaker: delivered-mid range over jump_window_s that pulls both sides (0 = off)
    jump_window_s: float = 1.0
    spread_ticks: int = 0               # shock breaker: delivered spread at or above this pulls both sides (0 = off)
    shock_cooldown_s: float = 3.0
    kill_flatten: bool = False          # after the kill, place the reducing side at the touch (False: policy price only)

    def __post_init__(self) -> None:
        if not (self.max_loss_ticks > 0 and self.max_drawdown_ticks > 0):
            raise ValueError("guard loss and drawdown limits must be positive")
        if self.dd_widen_ticks < 0 or self.collar_ticks < 1:
            raise ValueError("guard widening must be >= 0 and the collar >= 1 tick")
        if not (1 <= self.tox_min_fills <= self.tox_window):
            raise ValueError("need 1 <= tox_min_fills <= tox_window")
        if self.jump_ticks < 0 or self.spread_ticks < 0 or self.jump_window_s <= 0 or self.shock_cooldown_s < 0:
            raise ValueError("guard shock parameters out of range")
        if not (self.tox_markout_s > 0 and self.tox_cooldown_s >= 0 and self.tox_threshold_ticks > 0):
            raise ValueError("guard toxicity parameters out of range")

    @classmethod
    def from_dict(cls, d: dict | None) -> "GuardCfg":
        d = dict(d or {})
        known = set(cls.__dataclass_fields__)
        bad = set(d) - known
        if bad:
            raise ValueError(f"unknown guard keys {sorted(bad)}")
        return cls(**d)


@dataclass
class _Pending:
    due: int
    side: int
    price: int
    qty: int


@dataclass
class SessionGuard:
    cfg: GuardCfg
    subticks: int = 1
    killed: bool = False
    killed_at: int | None = None
    peak: float = 0.0
    last_equity: float = 0.0
    paused_until: dict = field(default_factory=lambda: {BUY: -1, SELL: -1})
    marks: dict = field(default_factory=lambda: {BUY: deque(), SELL: deque()})
    pending: deque = field(default_factory=deque)
    mids: deque = field(default_factory=deque)
    shock_until: int = -1
    counters: dict = field(default_factory=dict)
    _ledger: object = None
    _orders: object = None
    kill_bound: int | None = None       # |q| can never exceed this after the kill (position + in-flight exposure at the trip)
    _w0: float | None = None

    def _bump(self, k: str, n: int = 1) -> None:
        self.counters[k] = self.counters.get(k, 0) + n

    # ------------------------------------------------------------ inputs
    def attach(self, ledger, subticks: int, orders=None) -> None:
        self._ledger, self.subticks, self._orders = ledger, subticks, orders

    def on_fill(self, f: FillReport, now: int) -> None:
        self.pending.append(_Pending(f.ts + int(self.cfg.tox_markout_s * 1e6), f.side, f.price, f.qty))

    def _mark_out(self, now: int, mid: float) -> None:
        c = self.cfg
        while self.pending and self.pending[0].due <= now:
            p = self.pending.popleft()
            m = (mid - p.price) if p.side == BUY else (p.price - mid)
            d = self.marks[p.side]
            d.append(m)
            while len(d) > c.tox_window:
                d.popleft()
            if len(d) >= c.tox_min_fills and sum(d) / len(d) <= -c.tox_threshold_ticks:
                self.paused_until[p.side] = now + int(c.tox_cooldown_s * 1e6)
                d.clear()
                self._bump("guard_tox_trip_" + ("bid" if p.side == BUY else "ask"))

    def _reach(self, inv: int) -> int:
        """Largest |q| reachable if every order already sent, live or cancel-pending fills (RiskGate's [q-U_a, q+U_b])."""
        ub, ua = self._orders.exposure() if self._orders is not None else (0, 0)
        return max(abs(inv + ub), abs(inv - ua))

    # ------------------------------------------------------------ the overlay
    def review(self, q: Quote, v: View) -> Quote:
        c, now, mid, inv = self.cfg, v.now, v.mid, v.q
        why: list[str] = []
        if not math.isfinite(mid):
            return Quote(info={**q.info, "guard": ["nonfinite_mid"]})
        self._mark_out(now, mid)
        w = self._ledger.mark_ticks(mid) if self._ledger is not None else 0.0
        if self._w0 is None:
            self._w0 = w                       # session baseline at the first eligible decision
        eq = w - self._w0
        self.last_equity = eq
        self.peak = max(self.peak, eq)
        bid_px, ask_px, bid_sz, ask_sz = q.bid_px, q.ask_px, q.bid_sz, q.ask_sz

        # 1. kill switch (latched): reduce-only, flatten at the touch
        if not self.killed and eq <= -c.max_loss_ticks:
            self.killed, self.killed_at = True, now
            self._bump("guard_kill")
            self.kill_bound = self._reach(inv)
        if self.killed:
            if self.kill_bound is not None and abs(inv) > self.kill_bound:
                self._bump("guard_kill_breach")          # runtime invariant; must stay 0
            self.kill_bound = min(self.kill_bound, self._reach(inv))
            why.append("kill_reduce_only")
            if inv > 0:
                bid_px, bid_sz = None, 0
                if c.kill_flatten:
                    ask_px = v.ask if ask_px is None else min(ask_px, v.ask)
                    ask_px = max(ask_px, v.bid + 1)
                    ask_sz = max(ask_sz, 1)
                ask_sz = min(ask_sz, inv, v.n_a)
            elif inv < 0:
                ask_px, ask_sz = None, 0
                if c.kill_flatten:
                    bid_px = v.bid if bid_px is None else max(bid_px, v.bid)
                    bid_px = min(bid_px, v.ask - 1)
                    bid_sz = max(bid_sz, 1)
                bid_sz = min(bid_sz, -inv, v.n_b)
            else:
                bid_px = ask_px = None
                bid_sz = ask_sz = 0
            self._bump("guard_kill_decisions")
        else:
            # 2. drawdown throttle
            if self.peak - eq >= c.max_drawdown_ticks:
                why.append("drawdown_widen")
                self._bump("guard_dd_decisions")
                w = c.dd_widen_ticks
                if bid_px is not None:
                    bid_px = max(v.price_min, bid_px - w)
                if ask_px is not None:
                    ask_px = min(v.price_max, ask_px + w)
                half = v.cfg.Q // 2
                if inv >= half:
                    bid_sz = 0
                if inv <= -half:
                    ask_sz = 0
            # 3a. shock breaker: the delivered mid jumped or the book gapped open; pull both sides unless reducing |q|
            self.mids.append((now, mid))
            while self.mids and self.mids[0][0] < now - int(c.jump_window_s * 1e6):
                self.mids.popleft()
            ms = [m for _, m in self.mids]
            if (c.jump_ticks > 0 and max(ms) - min(ms) >= c.jump_ticks) or (c.spread_ticks > 0 and v.ask - v.bid >= c.spread_ticks):
                if now >= self.shock_until:
                    self._bump("guard_shock_trip")
                self.shock_until = now + int(c.shock_cooldown_s * 1e6)
            if now < self.shock_until:
                why.append("shock_pull")
                self._bump("guard_shock_decisions")
                if not inv < 0:
                    bid_sz = 0
                if not inv > 0:
                    ask_sz = 0
            # 3b. toxicity breaker: pull a tripped side unless it reduces |q|
            if now < self.paused_until[BUY] and not inv < 0 and bid_sz > 0:
                bid_sz = 0
                why.append("tox_pull_bid")
                self._bump("guard_tox_pulled_bid")
            if now < self.paused_until[SELL] and not inv > 0 and ask_sz > 0:
                ask_sz = 0
                why.append("tox_pull_ask")
                self._bump("guard_tox_pulled_ask")

        # 4. collar (always on)
        if bid_px is not None and bid_sz > 0 and (mid - bid_px > c.collar_ticks or bid_px >= v.ask):
            bid_sz = 0
            why.append("collar_bid")
            self._bump("guard_collar")
        if ask_px is not None and ask_sz > 0 and (ask_px - mid > c.collar_ticks or ask_px <= v.bid):
            ask_sz = 0
            why.append("collar_ask")
            self._bump("guard_collar")
        if bid_sz <= 0:
            bid_px, bid_sz = None, 0
        if ask_sz <= 0:
            ask_px, ask_sz = None, 0
        if not why:
            return q
        return Quote(bid_px, ask_px, bid_sz, ask_sz, {**q.info, "guard": why})


class GuardedPolicy(Policy):
    """Any policy behind a SessionGuard. Forwards the hooks the engine looks for."""

    def __init__(self, inner: Policy, cfg: GuardCfg) -> None:
        self.inner = inner
        self.guard = SessionGuard(cfg)
        self.name = f"{inner.name}+guard"
        self.needs_context = inner.needs_context
        obs = getattr(inner, "on_public", None)
        if obs is not None:
            self.on_public = obs

    def check(self, cfg) -> None:
        self.inner.check(cfg)

    def attach_engine(self, eng) -> None:
        self.guard.attach(eng.ledger, eng.inst.subticks, eng.orders)

    def on_own_fill(self, f: FillReport, now: int) -> None:
        self.guard.on_fill(f, now)

    def quote(self, v: View) -> Quote:
        return self.guard.review(self.inner.quote(v), v)

    def stats(self) -> dict:
        s = getattr(self.inner, "stats", None)
        out = dict(s()) if callable(s) else {}
        out.update(self.guard.counters)
        out["guard_killed"] = int(self.guard.killed)
        return out


def guarded_policy(name: str, fill_model, allow_fallback: bool, rl, cfg: GuardCfg) -> GuardedPolicy:
    """Picklable factory (use with functools.partial in a BotSpec)."""
    return GuardedPolicy(make_policy(name, fill_model, allow_fallback, rl), cfg)
