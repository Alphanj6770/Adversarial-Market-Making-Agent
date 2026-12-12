"""Action catalogues for the Phase 3 policies: what each action id quotes, which ids are legal now, and which ids are
the same thing.

An action is a desired quote, never an order: the engine's terminal rule, reconciliation and risk gate still decide
what is sent. Enumerating the catalogue has no side effects on the engine.

Aliases. The engine reacts to an action only through the desired (price, size) per side, so two ids whose *effective*
quotes are equal have identical consequences. Only the lowest such id is offered; `rep[a]` maps every available id to it.
"""
from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import math
from dataclasses import dataclass

from ..config import AgentCfg
from ..domain import BUY, SELL
from .fillmodel import FillModel
from .policies import S3, S4, Quote, View, as_terms, legal_price, legalize

HYBRID_IDS = ("withdraw", "s2_fee", "s2_fee_wide", "s2_fee_tight", "s3_alpha", "s3_full", "s4_joint", "s4_bid_only",
              "s4_ask_only", "s2_fee_bid_only", "s2_fee_ask_only", "keep")
SIDE_IDS = ("withdraw", "keep", "join", "improve", "deeper")
DIRECT_IDS = tuple(f"{b}/{a}" for b in SIDE_IDS for a in SIDE_IDS)
ACTION_IDS = {"hybrid": HYBRID_IDS, "direct": DIRECT_IDS}
CATALOG_VERSION = 1
WITHDRAW = 0
CHILDREN = ("s2_fee", "s3_alpha", "s3", "s4_joint")


def action_schema(kind: str) -> dict:
    body = {"version": CATALOG_VERSION, "kind": kind, "ids": list(ACTION_IDS[kind])}
    return {**body, "sha256": hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()}


class FrozenFillModel(FillModel):
    """Same estimates as FillModel, memoized. It copies the counts, so later changes of the source cannot make the cache
    disagree with them."""

    def __init__(self, src: FillModel) -> None:
        self.__dict__.update({k: copy.copy(v) for k, v in src.__dict__.items()})
        self._memo: dict = {}

    def add(self, *a, **k) -> None:
        raise TypeError("frozen fill model")

    merge = add

    def p(self, key: tuple) -> tuple[float, int, int]:
        r = self._memo.get(key)
        if r is None:
            r = self._memo[key] = super().p(key)
        return r


@dataclass
class Menu:
    """Everything the catalogue derived from one View."""
    quotes: list              # per id: (bid or None, ask or None), or None when unavailable
    rep: list                 # per id: representative id (lowest id with the same effective quote), or -1
    mask: list                # True only for available representatives
    children: dict            # child name -> (bid, ask)
    incumbent: int = -1       # representative id whose effective quote is S4_joint's, -1 if the catalogue has none


def _effective(v: View, bid, ask) -> tuple:
    """The part of a desired quote that can have an effect: a side is void when the reduce-only rule gives it no lots,
    or when it needs a new order and there is no capacity for one."""
    cb, ca = v.ctx.caps if v.ctx.caps is not None else (1, 1)
    if bid is not None and (cb < 1 or (bid != v.live_bid and v.n_b < 1)):
        bid = None
    if ask is not None and (ca < 1 or (ask != v.live_ask and v.n_a < 1)):
        ask = None
    return bid, ask


class Catalog:
    def __init__(self, kind: str, children: dict[str, AgentCfg], fill_model: FillModel | None) -> None:
        if kind not in ACTION_IDS:
            raise ValueError(f"unknown catalogue {kind}")
        missing = [c for c in CHILDREN if c not in children]
        if missing:
            raise ValueError(f"catalogue needs child configurations {missing}")
        for n, c in children.items():
            if n not in CHILDREN or c.policy != n:
                raise ValueError(f"child {n} (policy {c.policy}) does not match its role")
            self.check(c)
        if children["s2_fee"].w or children["s3_alpha"].w:
            raise ValueError("s2_fee and s3_alpha are defined without the fill-conditioned loss term")
        self.kind, self.ids, self.children = kind, ACTION_IDS[kind], children
        self.s3 = S3()
        self.s4 = S4(FrozenFillModel(fill_model), joint=True) if fill_model is not None else None

    @staticmethod
    def check(cfg: AgentCfg) -> None:
        """What the alias rule and the fill model assume: one lot per side, and a live quote is kept only at its own price."""
        if cfg.size != 1:
            raise ValueError(f"the catalogue is verified for one-lot quotes only, not size {cfg.size}")
        if cfg.hysteresis != 0:
            raise ValueError("the catalogue is verified without quote hysteresis only")

    # ------------------------------------------------------------ mathematical children
    def _child(self, v: View, name: str) -> View:
        """The engine already clamps the loss at its own cap; a child with a lower cap applies that one."""
        c = self.children[name]
        return dataclasses.replace(v, cfg=c, alpha=0.0 if name == "s2_fee" else v.alpha, loss=lambda side, dist: min(v.loss(side, dist), c.L_cap))

    def _shifted_s2(self, v: View, shift: int) -> tuple:
        """S2_fee with each side moved `shift` ticks outwards before legalization, never below the minimum width."""
        c = self._child(v, "s2_fee")
        e = self.s3.edges(c)
        lo, hi = e["r_prime"] - e["bid_edge"] - shift, e["r_prime"] + e["ask_edge"] + shift
        gap = c.cfg.min_width - (hi - lo)
        if gap > 0:
            lo, hi = lo - gap / 2, hi + gap / 2
        return legalize(c, lo, hi)

    def child_quotes(self, v: View) -> dict:
        out = {}
        for n in ("s2_fee", "s3_alpha", "s3"):
            q = self.s3.quote(self._child(v, n))
            out[n] = (q.bid_px, q.ask_px)
        if self.s4 is not None:
            q = self.s4.quote(self._child(v, "s4_joint"))
            out["s4_joint"] = (q.bid_px if q.bid_sz else None, q.ask_px if q.ask_sz else None)
        return out

    # ------------------------------------------------------------ menu
    def menu(self, v: View) -> Menu:
        ch = self.child_quotes(v)
        quotes = self._hybrid(v, ch) if self.kind == "hybrid" else self._direct(v)
        rep, first = [-1] * len(quotes), {}
        for i, q in enumerate(quotes):
            if q is not None:
                rep[i] = first.setdefault(_effective(v, *q), i)
        s4 = ch.get("s4_joint")
        return Menu(quotes, rep, [rep[i] == i for i in range(len(quotes))], ch,
                    first.get(_effective(v, *s4), -1) if s4 else -1)

    def _hybrid(self, v: View, ch: dict) -> list:
        s2, s4 = ch["s2_fee"], ch.get("s4_joint")
        live = (v.live_bid, v.live_ask)
        return [(None, None), s2, self._shifted_s2(v, 1), self._shifted_s2(v, -1), ch["s3_alpha"], ch["s3"], s4,
                (s4[0], None) if s4 else None, (None, s4[1]) if s4 else None, (s2[0], None), (None, s2[1]),
                live if live != (None, None) else None]

    def _direct(self, v: View) -> list:
        def side(s: int) -> list:
            best, step = (v.bid, 1) if s == BUY else (v.ask, -1)
            live, cap = (v.live_bid, v.n_b) if s == BUY else (v.live_ask, v.n_a)
            px = [None, live, best, best + step, best - step]
            ok = [True, live is not None] + [legal_price(v, s, p) and (cap >= 1 or p == live) for p in px[2:]]
            return [(o, p) for o, p in zip(ok, px)]
        out = []
        bids, asks = side(BUY), side(SELL)
        for okb, b in bids:
            for oka, a in asks:
                out.append((b, a) if okb and oka and (b is None or a is None or b < a) else None)
        return out

    def quote(self, v: View, menu: Menu, action: int) -> Quote:
        if not (0 <= action < len(self.ids)) or menu.quotes[action] is None:
            raise ValueError(f"action {action} is not available")
        b, a = menu.quotes[action]
        size = v.cfg.size
        return Quote(b, a, size if b is not None else 0, size if a is not None else 0,
                     {"policy": f"s5_{self.kind}", "action": self.ids[action]})


def reservation_gap(v: View, child: AgentCfg) -> float:
    """A-S inventory shift gamma V tau q in ticks (a feature)."""
    return as_terms(dataclasses.replace(v, cfg=child))[0] if math.isfinite(v.V) else 0.0
