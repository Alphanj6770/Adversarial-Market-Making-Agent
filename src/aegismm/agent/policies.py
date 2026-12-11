"""Quoting policies. All work in ticks and lots and return desired passive quotes.

S0 fixed width, S1 inventory reservation price, S2 Avellaneda-Stoikov reference, S3 adaptive
(alpha + side-specific fill-conditioned loss), S4 candidate-action scorer (bonus experiment).
`idle` quotes nothing; `probe` randomizes distance to collect fill-probability exposure data.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from ..config import AgentCfg
from ..domain import BUY, SELL
from .fillmodel import FillModel, key_of

LiveInfo = tuple  # (price, qty) or None


@dataclass
class View:
    """Immutable-by-convention snapshot handed to a policy."""
    now: int
    remaining_s: float
    mid: float
    bid: int
    ask: int
    bsz: int
    asz: int
    bids: tuple
    asks: tuple
    q: int
    V: float
    alpha: float
    n_b: int                         # capacity from the risk gate (lots)
    n_a: int
    fee: float                       # maker fee per lot, ticks
    cfg: AgentCfg
    live_bid: int | None
    live_ask: int | None
    loss: Callable[[int, int | None], float]   # (side, dist) -> L_d
    rng: object
    price_min: int = 1
    price_max: int = 10**6

    def level(self, side: int, price: int) -> int:
        lv = self.bids if side == BUY else self.asks
        for p, s in lv:
            if p == price:
                return s
        return 0

    def dist(self, side: int, price: int) -> int:
        return (self.bid - price) if side == BUY else (price - self.ask)

    @property
    def tau(self) -> float:
        return max(0.0, min(self.remaining_s, self.cfg.tau_cap_s))


@dataclass
class Quote:
    bid_px: int | None = None
    ask_px: int | None = None
    bid_sz: int = 0
    ask_sz: int = 0
    info: dict = field(default_factory=dict)


def legalize(v: View, bid: float | None, ask: float | None) -> tuple[int | None, int | None]:
    """Round conservatively (bid down, ask up) and enforce tick, band and passive placement."""
    b = None if bid is None else math.floor(bid + 1e-9)
    a = None if ask is None else math.ceil(ask - 1e-9)
    if b is not None:
        b = max(v.price_min, min(b, v.ask - 1))
    if a is not None:
        a = min(v.price_max, max(a, v.bid + 1))
    if b is not None and a is not None and b >= a:
        # cannot hold both passively inside a one-tick market without crossing ourselves
        a = b + 1 if b + 1 <= v.price_max else None
        if a is not None and a < v.bid + 1:
            a = v.bid + 1
    return b, a


class Policy:
    name = "base"

    def quote(self, v: View) -> Quote:
        raise NotImplementedError


class Idle(Policy):
    name = "idle"

    def quote(self, v: View) -> Quote:
        return Quote(info={"policy": "idle"})


class S0(Policy):
    """Fixed half-width h0 around the external midpoint, one lot each side."""
    name = "s0"

    def quote(self, v: View) -> Quote:
        h = v.cfg.h0
        b, a = legalize(v, v.mid - h, v.mid + h)
        return Quote(b, a, v.cfg.size, v.cfg.size, {"r": v.mid, "half": h})


class S1(Policy):
    """Reservation price r = m - eta q, same width."""
    name = "s1"

    def quote(self, v: View) -> Quote:
        r = v.mid - v.cfg.eta * v.q
        h = v.cfg.h0
        b, a = legalize(v, r - h, r + h)
        return Quote(b, a, v.cfg.size, v.cfg.size, {"r": r, "half": h})


def as_terms(v: View) -> tuple[float, float, float]:
    """(reservation shift gamma V tau q, half-spread h_AS, risk coefficient gamma V tau)."""
    g, k, tau = v.cfg.gamma, v.cfg.k, v.tau
    risk = g * v.V * tau
    h = 0.5 * risk + (math.log1p(g / k) / g if g > 1e-12 else 1.0 / k)
    return risk * v.q, h, risk


class S2(Policy):
    """Avellaneda-Stoikov: r = m - gamma V tau q, half-spread h_AS (a half-width, not the full spread)."""
    name = "s2"

    def quote(self, v: View) -> Quote:
        shift, h, _ = as_terms(v)
        r = v.mid - shift
        b, a = legalize(v, r - h, r + h)
        return Quote(b, a, v.cfg.size, v.cfg.size, {"r": r, "half": h})


class S3(Policy):
    """r' = r + alpha; bid = r' - (h_AS + c + w L_bid), ask = r' + (h_AS + c + w L_ask)."""
    name = "s3"

    def edges(self, v: View, dist_b: int | None = None, dist_a: int | None = None) -> dict:
        shift, h, _ = as_terms(v)
        r = v.mid - shift
        rp = r + v.alpha
        c, w = v.fee, v.cfg.w
        Lb, La = v.loss(BUY, dist_b), v.loss(SELL, dist_a)
        width_b, width_a = h + c + w * Lb, h + c + w * La
        total = width_b + width_a
        if total < v.cfg.min_width:
            extra = (v.cfg.min_width - total) / 2
            width_b += extra
            width_a += extra
        return {"r": r, "r_prime": rp, "alpha": v.alpha, "half": h, "fee": c, "L_bid": Lb, "L_ask": La,
                "bid_edge": width_b, "ask_edge": width_a}

    def quote(self, v: View) -> Quote:
        e = self.edges(v)
        b, a = legalize(v, e["r_prime"] - e["bid_edge"], e["r_prime"] + e["ask_edge"])
        # refine the loss with the distance bucket the first pass implies (comparable distances)
        if b is not None and a is not None:
            e = self.edges(v, v.dist(BUY, b), v.dist(SELL, a))
            b, a = legalize(v, e["r_prime"] - e["bid_edge"], e["r_prime"] + e["ask_edge"])
        return Quote(b, a, v.cfg.size, v.cfg.size, e)


class S4(Policy):
    """Candidate scorer: per side choose among keep / join / improve / deeper / withdraw by
    G_d(p) = P_d [ d (m + alpha - p) - L_d - c - {R(q+d) - R(q)} ]. Falls back to S3 where the
    fill model lacks comparable observations."""
    name = "s4"

    def __init__(self, model: FillModel | None) -> None:
        self.model = model
        self.fallback = S3()
        self.fallbacks = 0
        self.decisions = 0

    def _candidates(self, v: View, side: int) -> dict[str, int]:
        best = v.bid if side == BUY else v.ask
        opp = v.ask if side == BUY else v.bid
        step = 1 if side == BUY else -1
        c: dict[str, int] = {"join": best, "deeper": best - step}
        imp = best + step
        if (side == BUY and imp < opp) or (side == SELL and imp > opp):
            c["improve"] = imp
        live = v.live_bid if side == BUY else v.live_ask
        if live is not None and ((side == BUY and live < opp) or (side == SELL and live > opp)):
            c["keep"] = live
        return c

    def _score(self, v: View, side: int, name: str, p: int, live: int | None):
        kept = live is not None and p == live
        depth = v.level(side, p) - (v.cfg.size if kept else 0)
        key = key_of(side, v.dist(side, p), max(0, depth), kept)
        if not self.model.ready(key, v.cfg.min_obs):
            return None
        prob = self.model.p(key)[0]
        _, _, risk = as_terms(v)
        inv = risk * (2 * v.q * side + 1) / 2
        net = side * (v.mid + v.alpha - p) - v.loss(side, v.dist(side, p)) - v.fee - inv
        return prob * net

    def quote(self, v: View) -> Quote:
        self.decisions += 1
        if self.model is None:
            self.fallbacks += 1
            return self.fallback.quote(v)
        opts: dict[int, list] = {}
        ok = True
        for side, cap in ((BUY, v.n_b), (SELL, v.n_a)):
            live = v.live_bid if side == BUY else v.live_ask
            lst = [("withdraw", None, 0.0)]
            for name, p in self._candidates(v, side).items():
                g = self._score(v, side, name, p, live)
                if g is None:
                    ok = False
                    break
                lst.append((name, p, g))
            if not ok:
                break
            opts[side] = lst
        if not ok:
            self.fallbacks += 1
            return self.fallback.quote(v)
        best, best_val = None, -1e18
        cur_val = None
        for nb, pb, gb in opts[BUY]:
            for na, pa, ga in opts[SELL]:
                if pb is not None and pa is not None and pb >= pa:
                    continue
                val = gb + ga
                is_cur = (pb == v.live_bid) and (pa == v.live_ask)
                if is_cur:
                    cur_val = val
                if val > best_val + 1e-12:
                    best, best_val = (nb, pb, na, pa), val
        if best is None:
            return Quote(info={"policy": "s4", "action": "withdraw"})
        if cur_val is not None and best_val < cur_val + v.cfg.min_gain:
            pb, pa = v.live_bid, v.live_ask
            best_val = cur_val
        else:
            pb, pa = best[1], best[3]
        info = {"policy": "s4", "acts": (best[0], best[2]), "G": best_val}
        return Quote(pb, pa, v.cfg.size if pb is not None else 0, v.cfg.size if pa is not None else 0, info)


class Probe(Policy):
    """Exposure collector for the fill model: randomizes the distance of each side's one-lot quote,
    keeping the previous quote with probability probe_keep_prob so kept and fresh orders are both seen."""
    name = "probe"

    def quote(self, v: View) -> Quote:
        out = []
        for side in (BUY, SELL):
            live = v.live_bid if side == BUY else v.live_ask
            best = v.bid if side == BUY else v.ask
            opp = v.ask if side == BUY else v.bid
            step = 1 if side == BUY else -1
            if live is not None and v.rng.random() < v.cfg.probe_keep_prob and (
                    (side == BUY and live < opp) or (side == SELL and live > opp)):
                out.append(live)
                continue
            d = v.rng.choice((-1, 0, 0, 1, 2))
            p = best - step * d
            if (side == BUY and p >= opp) or (side == SELL and p <= opp):
                p = best
            out.append(p)
        b, a = out
        if b >= a:
            b, a = v.bid, v.ask
        return Quote(b, a, v.cfg.size, v.cfg.size, {"policy": "probe"})


def make_policy(name: str, fill_model: FillModel | None = None) -> Policy:
    n = name.lower()
    if n == "idle":
        return Idle()
    if n == "s0":
        return S0()
    if n == "s1":
        return S1()
    if n == "s2":
        return S2()
    if n == "s3":
        return S3()
    if n == "s4":
        return S4(fill_model)
    if n == "probe":
        return Probe()
    raise ValueError(f"unknown policy {name}")
