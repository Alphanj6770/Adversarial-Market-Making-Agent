"""CHECK 3 research rules: one bounded correction of the S4 quote, to protect or to buy queue priority
(docs/CHECK3_PLAN.md section 4). Built only through BotSpec.factory: unknown to `make_policy` and to the bundle schema, so
no deployed agent can load it.

    parent   S4_joint of the tuned bundle, asked exactly once per decision
    retain   keep a confirmed order at its touch although the parent wants to move it one tick
    step     price a fresh join one tick inside a deep touch

`decide` is a pure function of (view, parent quote, fill model, rule). The wrapper holds the only state, a count of views
since the last feed gap. Whatever is returned still goes through the engine's terminal rule, reconciliation and risk gate.

The constants are research choices, not estimates: the retention bonus stands for value beyond the current fill window,
the odds multiplier for a possible understatement of the fill chance ahead of a deep queue."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from ..config import AgentCfg, is_number
from ..domain import BUY, SELL
from .fillmodel import FillModel, key_of
from .policies import S4, Policy, Quote, View, as_terms, expected_inventory_penalty, legal_price

RULES = ("none", "retain", "step")
EPS = 1e-12                       # ties go to the parent
MATCH_TOL = 1e-9                  # recomputed parent value against its own metadata, ticks
ARITHMETIC = (OverflowError, ZeroDivisionError, FloatingPointError)
NO_FILL = (0.0, 0.0)              # (probability, net edge) of a side without a quote


@dataclass(frozen=True)
class RuleSpec:
    rule: str = "none"
    bonus: float = 0.02           # retain: ticks per decision once the order is `bonus_age_s` old
    bonus_age_s: float = 1.0
    min_age_s: float = 0.25
    min_touch: int = 2            # retain: displayed lots at the touch, ours included
    odds: float = 1.5             # step: multiplier on the fill odds of the stepped quote only
    buffer: float = 0.005         # step: required gain, ticks per decision
    min_depth: int = 4
    min_spread: int = 2
    min_cell_obs: int = 30        # in the exact cells of the changed side, on top of the parent's pool check
    q_stop: int = 6               # no intervention on a side that adds to |q| >= q_stop

    def __post_init__(self) -> None:
        if self.rule not in RULES:
            raise ValueError(f"unknown rule {self.rule!r}")
        for n in ("bonus", "min_age_s", "buffer"):
            if not is_number(getattr(self, n)) or getattr(self, n) < 0:
                raise ValueError(f"{n} must be a finite non-negative number")
        for n in ("bonus_age_s", "odds"):
            if not is_number(getattr(self, n)) or getattr(self, n) <= 0:
                raise ValueError(f"{n} must be a finite positive number")
        for n in ("min_touch", "min_depth", "min_spread", "min_cell_obs", "q_stop"):
            if type(getattr(self, n)) is not int or getattr(self, n) < 1:
                raise ValueError(f"{n} must be a positive integer")


@dataclass(frozen=True)
class Decision:
    quote: Quote
    reason: str                              # why the parent's quote stands, or "changed"
    changed: bool = False
    fault: bool = False
    side: int | None = None
    price: int | None = None                 # of the changed side
    parent_price: int | None = None
    g_parent: float | None = None            # ticks per decision, as the parent scores its pair
    g_raw: float | None = None               # the same score of the changed pair
    gain: float | None = None                # adjusted score of the changed pair minus g_parent
    p_parent: float | None = None            # fill probabilities of the changed side
    p_raw: float | None = None
    p_effective: float | None = None
    age_s: float | None = None
    depth: int | None = None                 # displayed lots at the touch
    skipped: tuple = ()                      # ((side, reason), ...) of the sides without a legal proposal


@dataclass(frozen=True)
class _Proposal:
    side: int
    price: int
    p_raw: float
    p_effective: float
    g_raw: float
    gain: float
    age_s: float
    depth: int


def raise_odds(p: float, m: float) -> float:
    """Multiply the odds of `p` by m. Fixed points 0 and 1."""
    return m * p / (1.0 + (m - 1.0) * p)


def pair_value(kappa: float, q: int, b: tuple, a: tuple) -> float:
    """G = P_b mu_b + P_a mu_a - E[change of kappa q^2 / 2], each argument (P, mu). Same expression as the parent."""
    return b[0] * b[1] + a[0] * a[1] - expected_inventory_penalty(kappa, q, b[0], a[0])


def standalone_edge(kappa: float, q: int, side: int, mu: float) -> float:
    """Net edge of one fill on `side` after its own inventory risk."""
    return mu - kappa * (side * q + 0.5)


def _live(v: View, side: int):
    return v.live_bid if side == BUY else v.live_ask


def _leg(v: View, model: FillModel, side: int, price: int | None):
    """((P, mu), observations in the cell), or None where the parent itself would have no support."""
    if price is None:
        return NO_FILL, None
    kept = price == _live(v, side)
    key = key_of(side, v.dist(side, price), max(0, v.level(side, price) - (v.cfg.size if kept else 0)), kept)
    p, n_cell, n_pool = model.p(key)
    if n_pool < v.cfg.min_obs:
        return None
    return (p, side * (v.mid + v.alpha - price) - v.loss(side, v.dist(side, price)) - v.fee), n_cell


def _finite_inputs(v: View, q: Quote) -> bool:
    nums = (v.mid, v.V, v.alpha, v.fee, v.remaining_s, v.loss(BUY, None), v.loss(SELL, None), *(v.ctx.x0 if v.ctx else ()))
    prices = (v.bid, v.ask, v.q, *(p for p in (q.bid_px, q.ask_px, v.live_bid, v.live_ask) if p is not None))
    return all(map(is_number, nums)) and v.V >= 0 and all(type(p) is int for p in prices)


def _blocked(v: View, q: Quote, warm: bool) -> str | None:
    """The reason why no side may be changed now, or None. Anything ambiguous leaves the parent alone."""
    c = v.ctx
    if q.info.get("policy") != "s4" or "acts" not in q.info:
        return "parent_fallback"
    if not warm:
        return "after_gap"
    if c is None:
        return "no_context"
    if not v.bids or not v.asks or v.bid >= v.ask:
        return "no_touch"
    if c.caps is not None:
        return "reduce_only"
    if c.bid_order[0] == 1 or c.ask_order[0] == 1 or c.pend_b or c.pend_a:
        return "order_in_flight"
    if c.tokens_frac <= v.cfg.cancel_reserve_frac:
        return "message_budget"
    if q.bid_px is None and q.ask_px is None:
        return "parent_withdrew"
    return None


def _propose(v: View, quote: Quote, model: FillModel, r: RuleSpec, side: int, kappa: float, g0: float, own: tuple, other: tuple):
    """One legal change of one side, or the reason why there is none. `own`, `other`: the parent's legs."""
    px, opp = (quote.bid_px, quote.ask_px) if side == BUY else (quote.ask_px, quote.bid_px)
    live, opp_live = _live(v, side), _live(v, -side)
    touch = v.bid if side == BUY else v.ask
    order = v.ctx.bid_order if side == BUY else v.ctx.ask_order
    depth = v.level(side, touch)
    if px is None:
        return "parent_withdrew_side"
    if side * v.q >= r.q_stop:
        return "inventory"
    if opp_live is not None and opp != opp_live:
        return "other_side_moves"                       # its old order would still be executable
    if r.rule == "retain":
        if live is None or order[0] != 2:
            return "no_live_order"
        if px == live:
            return "parent_keeps"
        if abs(px - live) != 1:
            return "move_larger_than_a_tick"
        if live != touch:
            return "not_at_touch"
        if depth < r.min_touch:
            return "alone_at_touch"
        if not order[1] >= r.min_age_s:
            return "too_young"
        new = live
    else:
        if live is not None or (v.ctx.ub if side == BUY else v.ctx.ua):
            return "not_fresh"
        if (v.n_b if side == BUY else v.n_a) < 1:
            return "no_capacity"
        if px != touch:
            return "parent_not_joining"
        if depth < r.min_depth:
            return "shallow_queue"
        if v.ask - v.bid < r.min_spread:
            return "spread"
        new = px + side
    if not legal_price(v, side, new) or (opp is not None and side * (opp - new) <= 0):
        return "illegal_price"
    alt = _leg(v, model, side, new)
    if alt is None or alt[1] < r.min_cell_obs or own[1] < r.min_cell_obs:
        return "unsupported"
    (p, mu), _ = alt
    edge = standalone_edge(kappa, v.q, side, mu)
    value = lambda prob: (pair_value(kappa, v.q, (prob, mu), other[0]) if side == BUY else pair_value(kappa, v.q, other[0], (prob, mu)))
    raw = value(p)
    if r.rule == "retain":
        if edge < 0:
            return "negative_edge"
        eff, gain, need = p, raw - g0 + r.bonus * min(order[1] / r.bonus_age_s, 1.0), 0.0
    else:
        if edge <= 0:
            return "negative_edge"
        eff = raise_odds(p, r.odds)
        gain, need = value(eff) - g0, r.buffer
    if not (math.isfinite(raw) and math.isfinite(gain)):
        raise FloatingPointError("non-finite pair value")
    if not gain > need + EPS:
        return "not_worth_it"
    return _Proposal(side, new, p, eff, raw, gain, order[1], depth)


def decide(v: View, parent: Quote, model: FillModel, r: RuleSpec, warm: bool = True) -> Decision:
    """The parent's quote, or a copy with one side moved by one tick. Mutates nothing. A numerical fault withdraws."""
    try:
        if not _finite_inputs(v, parent):
            return _fault("non-finite input")
        why = "rule_off" if r.rule == "none" else _blocked(v, parent, warm)
        if why:
            return Decision(parent, why)
        kappa = as_terms(v)[2]
        b, a = _leg(v, model, BUY, parent.bid_px), _leg(v, model, SELL, parent.ask_px)
        if b is None or a is None:
            return Decision(parent, "unsupported_parent")
        if not all(0.0 <= x[0][0] <= 1.0 and math.isfinite(x[0][1]) for x in (b, a)):
            return _fault("bad fill probability")
        g0 = pair_value(kappa, v.q, b[0], a[0])
        if not is_number(parent.info.get("G")) or not math.isfinite(g0):
            return _fault("non-finite score")
        if abs(g0 - parent.info["G"]) > MATCH_TOL:
            return Decision(parent, "score_mismatch", g_parent=g0)
        good, skipped = [], []
        for side, own, other in ((BUY, b, a), (SELL, a, b)):
            x = _propose(v, parent, model, r, side, kappa, g0, own, other)
            if isinstance(x, str):
                skipped.append((side, x))
            elif not 0.0 <= x.p_raw <= 1.0 or not 0.0 <= x.p_effective <= 1.0:
                return _fault("bad fill probability")
            else:
                good.append(x)
    except ARITHMETIC as e:
        return _fault(type(e).__name__)
    if not good:
        return Decision(parent, "no_proposal", g_parent=g0, skipped=tuple(skipped))
    x = max(good, key=lambda c: (c.gain, -abs(v.q + c.side), c.side == BUY))
    px0 = parent.bid_px if x.side == BUY else parent.ask_px
    info = {**parent.info, "policy": "check3", "rule": r.rule, "changed_side": x.side, "parent_price": px0, "g_parent": g0, "g_raw": x.g_raw,
            "gain": x.gain}
    q = replace(parent, info=info, **({"bid_px": x.price, "bid_sz": 1} if x.side == BUY else {"ask_px": x.price, "ask_sz": 1}))
    return Decision(q, "changed", True, side=x.side, price=x.price, parent_price=px0, g_parent=g0, g_raw=x.g_raw, gain=x.gain,
                    p_parent=(b if x.side == BUY else a)[0][0], p_raw=x.p_raw, p_effective=x.p_effective, age_s=x.age_s, depth=x.depth,
                    skipped=tuple(skipped))


def _fault(why: str) -> Decision:
    return Decision(Quote(info={"policy": "check3", "fault": why}), f"fault: {why}", fault=True)


class Check3Policy(Policy):
    """S4_joint followed by at most one change. `limit` caps the number of changes (paired replay: 1)."""
    name = "check3"
    needs_context = True

    def __init__(self, cfg: AgentCfg, model: FillModel, rule: RuleSpec, limit: int | None = None) -> None:
        from .catalog import FrozenFillModel
        if cfg.policy != "s4_joint":
            raise ValueError("the parent must be the S4_joint bundle")
        self.rule, self.limit = rule, limit
        self.parent = S4(FrozenFillModel(model), joint=True)
        self.check(cfg)
        self.last: Decision | None = None               # read by the research observer, never by the engine
        self._epoch: int | None = None
        self._views = 0
        self._n: dict[str, int] = {}

    def check(self, cfg: AgentCfg) -> None:
        self.parent.check(cfg)
        if cfg.hysteresis != 0 or cfg.min_gain != 0:
            raise ValueError("the rules are defined for the tuned parent: no hysteresis and no minimum gain")

    def _bump(self, k: str) -> None:
        self._n[k] = self._n.get(k, 0) + 1

    def stats(self) -> dict:
        """Overlay counters, the parent's under their own prefix, and the fault counter every safety check reads."""
        return {"nonfinite_withdraw": self._n.get("fault", 0), **{f"overlay:{k}": n for k, n in sorted(self._n.items())},
                **{f"parent:{k}": n for k, n in sorted(self.parent.stats().items())}}

    def quote(self, v: View) -> Quote:
        epoch = v.ctx.epoch if v.ctx is not None else None
        self._views = self._views + 1 if epoch == self._epoch else 1
        self._epoch = epoch
        try:
            q = self.parent.quote(v)                    # once per decision
        except ARITHMETIC as e:
            d = _fault(type(e).__name__)
        else:
            rule = self.rule if self.limit is None or self._n.get("changed", 0) < self.limit else RuleSpec()
            d = decide(v, q, self.parent.model, rule, warm=self._views >= 2)
        self.last = d
        self._bump("fault" if d.fault else d.reason)
        for _, why in d.skipped:
            self._bump(f"side:{why}")
        return d.quote


class TouchHolder(Policy):
    """The rival kept for the final transfer test. Joins both displayed touches, keeps a confirmed passive quote within one
    tick of its touch until `hold_s` after it was sent, then rejoins. Stops adding inventory at |q| >= q_stop."""
    name = "touch_holder"
    needs_context = True

    def __init__(self, hold_s: float = 1.0, q_stop: int = 5) -> None:
        self.hold_s, self.q_stop = hold_s, q_stop

    def quote(self, v: View) -> Quote:
        def want(side: int, order: tuple) -> int:
            live, touch = _live(v, side), v.bid if side == BUY else v.ask
            held = (live is not None and order[0] == 2 and order[1] <= self.hold_s and abs(v.dist(side, live)) <= 1
                    and legal_price(v, side, live))
            return live if held else touch
        b, a = want(BUY, v.ctx.bid_order), want(SELL, v.ctx.ask_order)
        if b >= a:                                      # two held quotes one tick inside a narrow market would lock it
            b, a = v.bid, v.ask
        if v.q >= self.q_stop:
            b = None
        if v.q <= -self.q_stop:
            a = None
        return Quote(b, a, int(b is not None), int(a is not None), {"policy": self.name})
