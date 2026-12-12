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


@dataclass(frozen=True)
class Context:
    """Extra observable state, built only for policies with `needs_context`. Delivered reports and the agent's own
    books only: no venue truth, no hidden fundamental, no configured latency, no regime label."""
    x0: tuple                        # (wmid - mid, shrunk signed flow, normalized OFI)
    ub: int                          # executable lots incl. sent and cancel-pending
    ua: int
    pend_b: int                      # cancel-pending lots
    pend_a: int
    bid_order: tuple                 # (0 none | 1 sent | 2 live, age in s)
    ask_order: tuple
    tokens_frac: float
    credit_lots: float
    recv_age_s: float
    source_age_s: float
    trade_age_s: float | None
    epoch: int                       # feed epoch; a change means a gap
    elapsed_s: float
    fills: int
    caps: tuple | None               # reduce-only (bid, ask) lot limits, None outside the drain window
    loss_weight: tuple               # evidence behind the toxicity estimate, (bid, ask)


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
    ctx: Context | None = None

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
    if (bid is not None and not math.isfinite(bid)) or (ask is not None and not math.isfinite(ask)):
        return None, None                      # non-finite model output: quote nothing rather than crash or guess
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


def components(r: float, half: float, *, alpha: float = 0.0, soft: float = 0.0, fee: float = 0.0, vol: float = 0.0,
               w: float = 0.0, L_bid: float = 0.0, L_ask: float = 0.0, extra: float = 0.0) -> dict:
    """The quote explained in ticks, with ONE meaning for every policy (the Inspector's waterfall relies on it):

        r        midpoint minus the inventory term (A-S gamma V tau q, or eta q)
        r_prime  r - soft + alpha                       (soft = guard penalty, alpha = forecast)
        bid      r_prime - bid_edge,   bid_edge = half + fee + vol + w L_bid + extra
        ask      r_prime + ask_edge,   ask_edge = half + fee + vol + w L_ask + extra

    `extra` is the symmetric widening needed to reach `min_width`. Rounding (bid down, ask up) and the
    passive clamp happen afterwards in `legalize`; the logged desired price shows their effect."""
    base = half + fee + vol + extra
    return {"r": r, "soft": soft, "alpha": alpha, "r_prime": r - soft + alpha, "half": half, "fee": fee, "vol": vol,
            "w": w, "L_bid": L_bid, "L_ask": L_ask, "extra": extra,
            "bid_edge": base + w * L_bid, "ask_edge": base + w * L_ask}


class Policy:
    name = "base"
    needs_context = False

    def check(self, cfg: AgentCfg) -> None:
        """Raises ValueError for an engine configuration this policy is not defined for. Called before the first event."""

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
        return Quote(b, a, v.cfg.size, v.cfg.size, components(v.mid, h))


class S1(Policy):
    """Reservation price r = m - eta q, same width."""
    name = "s1"

    def quote(self, v: View) -> Quote:
        r = v.mid - v.cfg.eta * v.q
        h = v.cfg.h0
        b, a = legalize(v, r - h, r + h)
        return Quote(b, a, v.cfg.size, v.cfg.size, components(r, h))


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
        return Quote(b, a, v.cfg.size, v.cfg.size, components(r, h))


class S3(Policy):
    """r' = r + alpha; bid = r' - (h_AS + c + w L_bid), ask = r' + (h_AS + c + w L_ask)."""
    name = "s3"

    def edges(self, v: View, dist_b: int | None = None, dist_a: int | None = None) -> dict:
        shift, h, _ = as_terms(v)
        c, w = v.fee, v.cfg.w
        Lb, La = v.loss(BUY, dist_b), v.loss(SELL, dist_a)
        total = 2 * (h + c) + w * (Lb + La)
        extra = (v.cfg.min_width - total) / 2 if total < v.cfg.min_width else 0.0
        return components(v.mid - shift, h, alpha=v.alpha, fee=c, w=w, L_bid=Lb, L_ask=La, extra=extra)

    def quote(self, v: View) -> Quote:
        e = self.edges(v)
        b, a = legalize(v, e["r_prime"] - e["bid_edge"], e["r_prime"] + e["ask_edge"])
        # refine the loss with the distance bucket the first pass implies (comparable distances)
        if b is not None and a is not None:
            e = self.edges(v, v.dist(BUY, b), v.dist(SELL, a))
            b, a = legalize(v, e["r_prime"] - e["bid_edge"], e["r_prime"] + e["ask_edge"])
        return Quote(b, a, v.cfg.size, v.cfg.size, e)


def expected_inventory_penalty(a: float, q: int, pb: float, pa: float, pba: float | None = None) -> float:
    """E[R(q + B - A) - R(q)] for unit fills B~Bern(pb), A~Bern(pa), R(x) = a x^2 / 2:
    a [ q (pb - pa) + (pb + pa - 2 pba) / 2 ]. pba is the joint fill probability; the default is the
    Frechet lower bound max(0, pb + pa - 1), which makes the penalty (and so the objective) conservative.
    Adding two marginal penalties instead over-counts by a * pba."""
    if pba is None:
        pba = max(0.0, pb + pa - 1.0)
    return a * (q * (pb - pa) + 0.5 * (pb + pa - 2.0 * pba))


def legal_price(v: View, side: int, p: int) -> bool:
    """Executable and passive: inside the price band and strictly inside the opposite touch."""
    if type(p) is not int or not (v.price_min <= p <= v.price_max):
        return False
    return p < v.ask if side == BUY else p > v.bid


class S4(Policy):
    """Candidate scorer: per side choose among keep / join / improve / deeper / withdraw by
    G_d(p) = P_d [ d (m + alpha - p) - L_d - c - {R(q+d) - R(q)} ], one lot only.

    Candidates are executable by construction (band, passive, capacity). `keep` reuses reserved
    exposure and needs no new capacity; every other candidate needs gate capacity. With joint=True
    the inventory penalty uses the pair's second moment, E[dR] = a [ q (P_b - P_a) +
    (P_b + P_a - 2 P_ba)/2 ] with the conservative bound P_ba = max(0, P_b + P_a - 1), instead of
    adding two marginal penalties (which over-counts a P_ba cross term). Falls back to S3 where
    comparable observations are missing, and says why (stats())."""
    name = "s4"

    def __init__(self, model: FillModel | None, joint: bool = False, allow_fallback: bool = False) -> None:
        if model is None and not allow_fallback:
            raise ValueError("S4 needs a fill model; pass allow_fallback=True only for an explicit S3 fallback")
        self.model = model
        self.joint = joint
        self.fallback = S3()
        self._stats: dict[str, int] = {}

    def check(self, cfg: AgentCfg) -> None:
        if cfg.size != 1:
            raise ValueError("S4 scores one-lot quotes only")

    def _bump(self, k: str) -> None:
        self._stats[k] = self._stats.get(k, 0) + 1

    def stats(self) -> dict:
        return dict(self._stats)

    def _candidates(self, v: View, side: int) -> dict[str, int]:
        best = v.bid if side == BUY else v.ask
        step = 1 if side == BUY else -1
        live = v.live_bid if side == BUY else v.live_ask
        cap = v.n_b if side == BUY else v.n_a
        c: dict[str, int] = {}
        if cap >= 1:
            c["join"], c["deeper"], c["improve"] = best, best - step, best + step
        if live is not None:
            c["keep"] = live
        out = {}
        for name, p in c.items():
            if legal_price(v, side, p):
                if name != "keep" and live is not None and p == live:
                    continue          # same price as the live order is the keep action
                out[name] = p
        return out

    def _prob(self, v: View, side: int, p: int, live: int | None):
        kept = live is not None and p == live
        depth = v.level(side, p) - (v.cfg.size if kept else 0)
        key = key_of(side, v.dist(side, p), max(0, depth), kept)
        if not self.model.ready(key, v.cfg.min_obs):
            return None
        return self.model.p(key)[0]

    def quote(self, v: View) -> Quote:
        self._bump("decisions")
        if v.cfg.size != 1:
            raise ValueError("S4 is verified for one-lot quotes only")
        if self.model is None:
            self._bump("fallback_no_model")
            return self.fallback.quote(v)
        a = as_terms(v)[2]                              # a = gamma V tau
        opts: dict[int, list] = {}
        for side in (BUY, SELL):
            live = v.live_bid if side == BUY else v.live_ask
            lst = [("withdraw", None, 0.0, 0.0)]
            for name, p in self._candidates(v, side).items():
                prob = self._prob(v, side, p, live)
                if prob is None:
                    self._bump("unsupported_candidate")
                    continue
                gross = side * (v.mid + v.alpha - p) - v.loss(side, v.dist(side, p)) - v.fee
                lst.append((name, p, prob, gross))
            if len(lst) == 1 and (live is not None or (v.n_b if side == BUY else v.n_a) >= 1):
                self._bump("fallback_no_support")
                return self.fallback.quote(v)
            opts[side] = lst
        best, best_val, cur_val = None, -1e18, None
        for nb, pb, Pb, gb in opts[BUY]:
            for na, pa, Pa, ga in opts[SELL]:
                if pb is not None and pa is not None and pb >= pa:
                    continue
                if self.joint:
                    val = Pb * gb + Pa * ga - expected_inventory_penalty(a, v.q, Pb, Pa)
                else:
                    val = Pb * (gb - a * (2 * v.q + 1) / 2) + Pa * (ga - a * (-2 * v.q + 1) / 2)
                if pb == v.live_bid and pa == v.live_ask:
                    cur_val = val
                if val > best_val + 1e-12:
                    best, best_val = (nb, pb, na, pa), val
        if best is None:
            self._bump("withdraw")
            return Quote(info={"policy": "s4", "action": "withdraw"})
        if cur_val is not None and best_val < cur_val + v.cfg.min_gain and (v.live_bid or v.live_ask):
            pb, pa, an = v.live_bid, v.live_ask, ("keep", "keep")
            best_val = cur_val
        else:
            pb, pa, an = best[1], best[3], (best[0], best[2])
        self._bump(f"bid_{an[0]}")
        self._bump(f"ask_{an[1]}")
        info = {"policy": "s4", "acts": an, "G": best_val, "joint": self.joint}
        return Quote(pb, pa, v.cfg.size if pb is not None else 0, v.cfg.size if pa is not None else 0, info)


class S3Guarded(S3):
    """Deployable candidate (a new heuristic, not a theorem). Reservation shift is a q plus a soft
    quadratic penalty beyond |q/Q| = z0 (monotone in q); width has a volatility term sqrt(V h);
    forecast is clipped at alpha_max; a risk-increasing side is withdrawn when its expected edge
    after loss, fee and marginal inventory risk is below the floor, or at |q/Q| >= z_hard, while the
    risk-reducing side keeps quoting. Normal/volatile modes switch with a minimum dwell time."""
    name = "s3_guarded"

    def __init__(self) -> None:
        self.mode = "normal"
        self.mode_since = 0
        self.v_slow: float | None = None
        self._stats: dict[str, int] = {}

    def stats(self) -> dict:
        return dict(self._stats)

    def _bump(self, k: str) -> None:
        self._stats[k] = self._stats.get(k, 0) + 1

    def quote(self, v: View) -> Quote:
        c = v.cfg
        z = v.q / c.Q
        if self.v_slow is None:
            self.v_slow = v.V
        else:
            self.v_slow += (v.V - self.v_slow) * (1 - 0.5 ** (c.decision_ms / 1000.0 / (5 * c.vol_half_life_s)))
        want = "volatile" if v.V > c.vol_ratio * self.v_slow else "normal"
        if want != self.mode and (v.now - self.mode_since) >= c.dwell_s * 1e6:
            self.mode, self.mode_since = want, v.now
            self._bump(f"mode_{want}")
        shift, h_as, risk = as_terms(v)
        soft = c.k_soft * (1 if v.q > 0 else -1 if v.q < 0 else 0) * max(0.0, abs(z) - c.z0) ** 2
        r = v.mid - shift - soft + v.alpha
        cv = c.c_vol * (2.0 if self.mode == "volatile" else 1.0)
        vol = cv * math.sqrt(max(0.0, v.V * c.horizon_s))
        extra = max(0.0, c.min_width / 2 - (h_as + v.fee + vol))
        half = h_as + v.fee + vol + extra
        Lb, La = v.loss(BUY, None), v.loss(SELL, None)
        b, a = legalize(v, r - (half + c.w * Lb), r + (half + c.w * La))
        if b is not None and a is not None:
            Lb, La = v.loss(BUY, v.dist(BUY, b)), v.loss(SELL, v.dist(SELL, a))
            b, a = legalize(v, r - (half + c.w * Lb), r + (half + c.w * La))
        dr_b = risk * (2 * v.q + 1) / 2
        dr_a = risk * (-2 * v.q + 1) / 2
        eb = (v.mid + v.alpha - b - c.w * Lb - v.fee - dr_b) if b is not None else None
        ea = (a - (v.mid + v.alpha) - c.w * La - v.fee - dr_a) if a is not None else None
        reasons = []
        if b is not None and v.q >= 0 and (abs(z) >= c.z_hard or eb < c.edge_floor):
            b = None
            reasons.append("bid_withdrawn")
        if a is not None and v.q <= 0 and (abs(z) >= c.z_hard or ea < c.edge_floor):
            a = None
            reasons.append("ask_withdrawn")
        for rs in reasons:
            self._bump(rs)
        info = {**components(v.mid - shift, h_as, alpha=v.alpha, soft=soft, fee=v.fee, vol=vol, w=c.w,
                             L_bid=Lb, L_ask=La, extra=extra),
                "mode": self.mode, "edge_bid": eb, "edge_ask": ea, "withdrawn": reasons}
        return Quote(b, a, v.cfg.size if b is not None else 0, v.cfg.size if a is not None else 0, info)


class Probe(Policy):
    """Exposure collector for the fill model: randomizes the distance of each side's one-lot quote,
    keeping the previous quote with probability probe_keep_prob so kept and fresh orders are both seen."""
    name = "probe"

    def quote(self, v: View) -> Quote:
        if v.cfg.size != 1:
            raise ValueError("probe is defined for one-lot quotes only")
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


VARIANTS = {"s2_fee", "s3_alpha", "s3_loss"}   # S3 with terms switched off by configuration (matched ablations)


CATALOG_POLICIES = {"s5_hybrid": "hybrid", "s5_direct": "direct"}


def make_policy(name: str, fill_model: FillModel | None = None, allow_fallback: bool = False, rl=None) -> Policy:
    n = name.lower()
    if n in CATALOG_POLICIES:
        from .rl_policy import CatalogPolicy          # local import: rl_policy builds on this module
        if rl is None or rl.kind != CATALOG_POLICIES[n]:
            raise ValueError(f"{n} needs an explicit {CATALOG_POLICIES[n]} selector resource")
        return CatalogPolicy(rl)
    if rl is not None:
        raise ValueError(f"policy {n} does not take a selector resource")
    if n == "idle":
        return Idle()
    if n == "s0":
        return S0()
    if n == "s1":
        return S1()
    if n == "s2":
        return S2()
    if n in ("s3",) or n in VARIANTS:
        return S3()
    if n == "s3_guarded":
        return S3Guarded()
    if n == "s4":
        return S4(fill_model, joint=False, allow_fallback=allow_fallback)
    if n == "s4_joint":
        return S4(fill_model, joint=True, allow_fallback=allow_fallback)
    if n == "probe":
        return Probe()
    raise ValueError(f"unknown policy {name}")
