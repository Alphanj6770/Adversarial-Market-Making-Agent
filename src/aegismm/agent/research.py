"""Research-only policies of Phase 4. They are built through BotSpec.factory, are unknown to `make_policy` and to the
bundle schema, and therefore cannot be loaded as a deployed agent.

Rivals (test only): Improver, RefillResponder. Controls: S4Variant (one term of S4 replaced at a time), GlftPolicy
(calibrated bounded-inventory control), SizedS2 (multi-lot feasibility). All decide from the View and delivered public
events; every order still goes through the engine's terminal rule, reconciliation and risk gate."""
from __future__ import annotations

import dataclasses
import math

from ..config import AgentCfg
from ..domain import BUY, SELL
from ..quant.glft import GlftParams, distances, uniformized
from .competition import CompetitionTracker
from .fillmodel import FillModel
from .policies import S3, S4, Policy, Quote, View, legalize


# ====================================================================== unseen rivals
def others_best(v: View, side: int) -> int:
    """Best price on a side without the policy's own single lot, so that it never competes with itself."""
    live = v.live_bid if side == BUY else v.live_ask
    for p, s in v.bids if side == BUY else v.asks:
        if p != live or s > 1:
            return p
    return v.bid if side == BUY else v.ask


class Improver(Policy):
    """Joins the others' touch at spread <= 2, improves both sides by one tick at spread >= 3, drops the side that would
    add inventory at |q| >= q_stop."""
    name = "improver"

    def __init__(self, q_stop: int = 6) -> None:
        self.q_stop = q_stop

    def quote(self, v: View) -> Quote:
        bid, ask = others_best(v, BUY), others_best(v, SELL)
        d = 1 if ask - bid >= 3 else 0
        b, a = legalize(v, bid + d, ask - d)
        if v.q >= self.q_stop:
            b = None
        if v.q <= -self.q_stop:
            a = None
        return _one_lot(b, a, self.name)


class RefillResponder(Policy):
    """Joins both touches, but steps back one tick on a side whose external depth is replenishing (z > threshold)."""
    name = "refill_responder"

    def __init__(self, threshold: float = 0.5, q_stop: int = 6) -> None:
        self.threshold, self.q_stop = threshold, q_stop
        self.tracker = CompetitionTracker()

    def on_public(self, ev, now, orders, epoch) -> None:
        self.tracker.on_public(ev, now, orders, epoch)

    def quote(self, v: View) -> Quote:
        zb, za = self.tracker.z(BUY, v.now)[0], self.tracker.z(SELL, v.now)[0]
        b, a = legalize(v, v.bid - (zb > self.threshold), v.ask + (za > self.threshold))
        if v.q >= self.q_stop:
            b = None
        if v.q <= -self.q_stop:
            a = None
        return _one_lot(b, a, self.name)


def _one_lot(b, a, name: str, info: dict | None = None) -> Quote:
    return Quote(b, a, int(b is not None), int(a is not None), {"policy": name, **(info or {})})


# ====================================================================== S4 with exactly one term replaced
HAZARD_FIELDS = ("dist", "log_ahead", "kept", "age", "half_spread", "refill_z", "refill_ok", "flow_into", "sqrt_V", "|q|/Q",
                 "dist<0", "dist>=2")


def hazard_x(v: View, side: int, price: int, trk: CompetitionTracker, kept: bool, age_s: float, ahead: float) -> tuple:
    """Covariates of the first-fill hazard, all known at the decision."""
    d = v.dist(side, price)
    z, ok = trk.z(side, v.now)
    return (float(max(-2, min(4, d))), math.log1p(max(0.0, ahead)), float(kept), min(1.0, age_s / 5), (v.ask - v.bid) / 4, z, ok,
            -side * v.ctx.x0[1], math.sqrt(max(0.0, v.V)), abs(v.q) / v.cfg.Q, float(d < 0), float(d >= 2))


@dataclasses.dataclass(frozen=True)
class Variant:
    loss: str = "residual"          # residual (incumbent) | zero | flow (symmetric widening by |signed flow|) | logistic
    flow_ticks: float = 0.0
    logistic: object | None = None  # quant.toxicity.LogisticLoss per side: {BUY: .., SELL: ..}
    alpha: str = "fitted"           # fitted (incumbent) | zero | filter (u (2 Pr(up) - 1) from the pressure filter)
    rho: float = 0.0
    u: float = 0.0
    prob: str = "counts"            # counts (incumbent) | refill (logit shift by b z) | hazard
    b: float = 0.0
    hazard: object | None = None    # quant.queueing.HazardModel
    submit_s: float = 0.002


class S4Variant(S4):
    name = "s4_variant"
    needs_context = True

    def __init__(self, cfg: AgentCfg, model: FillModel, var: Variant) -> None:
        from .catalog import FrozenFillModel
        from ..quant.toxicity import PressureFilter
        if var.loss not in ("residual", "zero", "flow", "logistic") or var.alpha not in ("fitted", "zero", "filter") \
                or var.prob not in ("counts", "refill", "hazard"):
            raise ValueError("unknown S4 variant")
        super().__init__(FrozenFillModel(model), joint=True)
        self.cfg, self.var = cfg, var
        self.tracker = CompetitionTracker()
        self.filter = PressureFilter(var.rho)
        self._epoch: int | None = None
        self._orders = None

    def on_public(self, ev, now, orders, epoch) -> None:
        self.tracker.on_public(ev, now, orders, epoch)
        if self._epoch is not None and epoch != self._epoch:
            self.filter.reset()
        self._epoch = epoch
        if hasattr(ev, "aggressor"):
            self.filter.update(ev.ts / 1e6, ev.aggressor)
        self._orders = orders

    def quote(self, v: View) -> Quote:
        var, kw = self.var, {"cfg": self.cfg}
        imb = v.ctx.x0[1]
        if var.alpha == "zero":
            kw["alpha"] = 0.0
        elif var.alpha == "filter":
            kw["alpha"] = var.u * (2 * self.filter.predict(v.now / 1e6) - 1)
        if var.loss == "zero":
            kw["loss"] = lambda side, dist: 0.0
        elif var.loss == "flow":
            kw["loss"] = lambda side, dist: var.flow_ticks * abs(imb)
        elif var.loss == "logistic":
            x = logistic_x(v)
            val = {s: min(self.cfg.L_cap, m.loss(signed_x(x, s))) for s, m in var.logistic.items()}
            kw["loss"] = lambda side, dist: val[side]
        return super().quote(dataclasses.replace(v, **kw))

    def _prob(self, v: View, side: int, p: int, live: int | None):
        base = super()._prob(v, side, p, live)
        var = self.var
        if base is None or var.prob == "counts":
            return base
        if var.prob == "refill":
            z, _ = self.tracker.z(side, v.now)
            if not 0.0 < base < 1.0 or var.b == 0.0:
                return base
            return 1 / (1 + math.exp(-(math.log(base / (1 - base)) - var.b * z)))
        kept = live is not None and p == live
        order = v.ctx.bid_order if side == BUY else v.ctx.ask_order
        x = hazard_x(v, side, p, self.tracker, kept, order[1] if kept else 0.0, queue_ahead(v, side, p, kept, self.tracker, self._orders))
        return var.hazard.p(x, v.cfg.decision_ms / 1000 - (0.0 if kept else var.submit_s))


def queue_ahead(v: View, side: int, price: int, kept: bool, trk: CompetitionTracker, orders) -> float:
    """Estimated lots in front: the tracked queue for a kept order, the displayed size for a new one."""
    if kept and orders is not None:
        w = orders.working(side)
        a = trk.ahead(w.cid) if w is not None else None
        if a is not None:
            return a
    return float(max(0, v.level(side, price) - (v.cfg.size if kept else 0)))


def logistic_x(v: View) -> tuple:
    """Public features of the residual model before signing: flow, OFI, wmid - mid, spread, sqrt(V)."""
    x = v.ctx.x0
    return (x[1], x[2], x[0], (v.ask - v.bid) / 4, math.sqrt(max(0.0, v.V)))


def signed_x(x: tuple, side: int) -> tuple:
    return (side * x[0], side * x[1], side * x[2], x[3], x[4])


# ====================================================================== bounded-inventory analytical control
class GlftPolicy(Policy):
    """Quotes the finite-horizon solution at the current variance estimate. Rounding outwards and the passive clamp
    break the continuous optimality, so this is a control, not an optimal policy for the exchange."""
    name = "glft"
    DT, GRID = 5.0, 12                                 # value vectors every 5 s up to tau_cap; V on a log grid

    def __init__(self, cfg: AgentCfg, A: float, k: float, gamma: float) -> None:
        self.cfg, self.A, self.k, self.gamma = cfg, A, k, gamma
        self._memo: dict = {}

    def _w(self, V: float, tau: float, fee: float):
        b = round(self.GRID * math.log2(max(1e-3, V)))
        i = max(0, min(int(self.cfg.tau_cap_s / self.DT), round(tau / self.DT)))
        key = (b, i)
        if key not in self._memo:
            p = GlftParams(2.0 ** (b / self.GRID), self.A, self.k, self.gamma, self.cfg.Q, fee)
            self._memo[key] = (p, p.w0() if i == 0 else uniformized(p, self.DT, self._w(V, (i - 1) * self.DT, fee)[1]))
        return self._memo[key]

    def quote(self, v: View) -> Quote:
        tau = max(0.0, min(v.remaining_s, self.cfg.tau_cap_s))
        p, w = self._w(v.V, tau, v.fee)
        db, da = distances(p, w, max(-p.Q, min(p.Q, v.q)))
        b, a = legalize(v, None if db is None else v.mid - db, None if da is None else v.mid + da)
        return _one_lot(b, a, self.name, {"db": db, "da": da})


# ====================================================================== multi-lot feasibility
class SizedS2(S3):
    """S2_fee prices with `up` lots on a side that adds inventory and `down` lots on a side that reduces it. A size
    larger than what is needed to flatten is cut to the position, so reducing orders cannot overshoot through zero."""
    name = "sized_s2"

    def __init__(self, cfg: AgentCfg, up: int, down: int) -> None:
        if not (type(up) is int and type(down) is int and 1 <= up <= cfg.Q and 1 <= down <= cfg.Q):
            raise ValueError("sizes must be integers within the position limit")
        self.cfg, self.up, self.down = cfg, up, down

    def quote(self, v: View) -> Quote:
        q = super().quote(dataclasses.replace(v, cfg=self.cfg, alpha=0.0))
        size = lambda side: self.up if v.q * side >= 0 else max(1, min(self.down, abs(v.q)))
        q.bid_sz = size(BUY) if q.bid_px is not None else 0
        q.ask_sz = size(SELL) if q.ask_px is not None else 0
        return q
