"""Session guard: a policy-independent overlay of P&L and flow-toxicity controls (opt-in).

The RiskGate bounds *position*, *credit* and *messages*. It does not look at money: a policy that keeps losing inside its
position limit is never stopped. Production market makers run a second, policy-independent layer for that. This module
is that layer. It wraps any policy (analytical or learned), only ever *removes* or *widens* quotes (the one exception is
the optional flatten quote of the kill switch) and limits the size of new orders. The RiskGate still approves every order.

Controls, all in ticks and evaluated once per decision on delivered data only (never the hidden fundamental):

1. Loss kill switch. W_t = C_t + q_t m_t is the marked wealth of the agent's own ledger (0 at the start). If
   W_t <= -max_loss_ticks the guard latches into reduce-only (below) for the rest of the session. It never re-arms.
2. Drawdown throttle. D_t = max_{s<=t} W_s - W_t. While D_t >= max_drawdown_ticks both quotes are widened by
   dd_widen_ticks (less fill rate, more edge per fill) and the inventory-increasing side is quoted only when |q| is
   below half the hard limit.
3. Toxicity circuit breaker. Every own fill is marked out after tox_markout_s on the delivered mid:
   m_buy = m_{t+h} - p, m_sell = p - m_{t+h} (ticks per lot; negative = picked off). If the mean of the last
   tox_window markouts on one side is <= -tox_threshold_ticks (with at least tox_min_fills of them), that side is
   reduce-only for tox_cooldown_s. The evidence is cleared after a trip, so it re-arms only on
   new fills. This is a per-side, fill-conditioned version of the "VPIN-style" pull that desks use around news.
4. Price collar (fat-finger). A quote further than collar_ticks from the delivered mid, or one that would cross the
   delivered touch, is dropped. The policies already legalize prices, so this should never fire; it exists so that a
   numerical bug in a learned model cannot send an absurd price.

4b. Shock breaker. When the delivered mid moved by jump_ticks within jump_window_s, both sides are reduce-only for a while.

Reduce-only. Let U_b, U_a be all executable lots: sent, live and cancel-pending. A cancelled order can fill until the venue
confirms the cancel, so the size of one quote says nothing about the position. A reduce-only side may submit at most
    buys: max(0, -q - U_b),   sells: max(0, q - U_a)
new lots. The engine asks for this limit (`submit_cap`) after it has sent its cancels and before the RiskGate, so an order
that is being replaced still counts: with no room left the cancel goes first and the replacement waits for its confirmation.
An order that already rests at an acceptable price is kept, which adds nothing. Orders sent before the control tripped
cannot be recalled; they are cancelled and may still fill.

Invariants (tests/test_guardrails.py, tests/test_guard_reduce_only.py). With J = [min(0, q - U_a), max(0, q + U_b)] after a
decision, J never grows once the kill switch has tripped: fills and confirmed cancels shrink [q - U_a, q + U_b], and a new
reduce-only order ends at or before zero. So q stays inside the J of the trip. `on_reconciled` checks this after every
decision (counter guard_kill_breach, must stay 0). No submitted price is outside the collar. With every control out of
reach each replay digest is unchanged.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

from ..domain import BUY, SELL, FillReport
from .orders import price_keeps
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
    kill_reach: tuple | None = None     # J after the last decision since the kill; the position can never leave it
    reduce_only: set = field(default_factory=set)      # sides limited in the current decision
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

    @staticmethod
    def _reach(inv: int, ub: int, ua: int) -> tuple[int, int]:
        """J: zero and every position reachable if any of the orders already sent, live or cancel-pending fill."""
        return min(0, inv - ua), max(0, inv + ub)

    def _reduce(self, side: int, px: int | None, sz: int, v: View) -> tuple[int | None, int]:
        """The quote of a side that may only reduce the position: nothing, the working order as it is, or a new price."""
        self.reduce_only.add(side)
        room = max(0, -side * v.q)
        if room == 0 or px is None or sz <= 0:
            return None, 0
        w = self._orders.working(side) if self._orders is not None else None
        if w is not None:
            if self._orders.exposure()[0 if side == BUY else 1] > room:
                return None, 0                                  # more is out than the position: cancel, replace nothing
            if w.remaining <= sz and price_keeps(side, w.price, px, v.cfg.hysteresis):
                return px, w.qty                                # the engine keeps an order of the same size
        return px, min(sz, room)                                # what may really be sent is decided in submit_cap

    # ------------------------------------------------------------ called by the engine while it reconciles orders
    def submit_cap(self, side: int, q: int, ub: int, ua: int) -> int | None:
        """New lots a side may send now, given everything that can still execute. None: not limited by the guard."""
        if not self.killed and side not in self.reduce_only:
            return None
        return max(0, -q - ub) if side == BUY else max(0, q - ua)

    def on_reconciled(self, q: int, ub: int, ua: int) -> None:
        """The runtime invariant on what the decision left executable, not on the position it has led to so far."""
        if not self.killed:
            return
        lo, hi = self._reach(q, ub, ua)
        if self.kill_reach is not None and not (self.kill_reach[0] <= lo and hi <= self.kill_reach[1]):
            self._bump("guard_kill_breach")                     # must stay 0
        self.kill_reach = (lo, hi)

    # ------------------------------------------------------------ the overlay
    def review(self, q: Quote, v: View) -> Quote:
        c, now, mid, inv = self.cfg, v.now, v.mid, v.q
        why: list[str] = []
        self.reduce_only.clear()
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

        # 1. kill switch (latched): reduce-only
        if not self.killed and eq <= -c.max_loss_ticks:
            self.killed, self.killed_at = True, now
            self._bump("guard_kill")
            self.kill_reach = self._reach(inv, *(self._orders.exposure() if self._orders is not None else (0, 0)))
        if self.killed:
            why.append("kill_reduce_only")
            if c.kill_flatten and inv > 0:
                ask_px = max(v.ask if ask_px is None else min(ask_px, v.ask), v.bid + 1)
                ask_sz = max(ask_sz, 1)
            elif c.kill_flatten and inv < 0:
                bid_px = min(v.bid if bid_px is None else max(bid_px, v.bid), v.ask - 1)
                bid_sz = max(bid_sz, 1)
            bid_px, bid_sz = self._reduce(BUY, bid_px, bid_sz, v)
            ask_px, ask_sz = self._reduce(SELL, ask_px, ask_sz, v)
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
            # 3a. shock breaker: the delivered mid jumped or the book gapped open; both sides reduce-only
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
                bid_px, bid_sz = self._reduce(BUY, bid_px, bid_sz, v)
                ask_px, ask_sz = self._reduce(SELL, ask_px, ask_sz, v)
            # 3b. toxicity breaker: a tripped side is reduce-only
            if now < self.paused_until[BUY] and bid_sz > 0:
                bid_px, bid_sz = self._reduce(BUY, bid_px, bid_sz, v)
                why.append("tox_pull_bid" if bid_sz <= 0 else "tox_reduce_bid")
                self._bump("guard_tox_pulled_bid", int(bid_sz <= 0))
            if now < self.paused_until[SELL] and ask_sz > 0:
                ask_px, ask_sz = self._reduce(SELL, ask_px, ask_sz, v)
                why.append("tox_pull_ask" if ask_sz <= 0 else "tox_reduce_ask")
                self._bump("guard_tox_pulled_ask", int(ask_sz <= 0))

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

    def submit_cap(self, side: int, q: int, ub: int, ua: int) -> int | None:
        return self.guard.submit_cap(side, q, ub, ua)

    def on_reconciled(self, q: int, ub: int, ua: int) -> None:
        self.guard.on_reconciled(q, ub, ua)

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
