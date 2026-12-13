"""Shared fixtures of the CHECK 3 tests."""
import dataclasses
import random

from aegismm.agent.bundle import load_bundle
from aegismm.agent.check3 import RuleSpec, decide
from aegismm.agent.fillmodel import FillModel
from aegismm.agent.policies import S4, Context, View
from aegismm.evaluation.check3_rows import Cell, as_cell, digest
from rl_helpers import ROOT

PARENT = load_bundle(ROOT / "results/phase3/s4_tuned_bundle.json")
RETAIN, STEP = RuleSpec("retain"), RuleSpec("step")


class Table(FillModel):
    """Fill probabilities by hand. `p` per (side, distance, depth bucket, kept); anything else has `default`."""

    def __init__(self, probs=None, default=0.1, n=1000, thin=()):
        super().__init__()
        self.probs, self.default, self.obs, self.thin = probs or {}, default, n, set(thin)

    def p(self, key):
        return self.probs.get(key, self.default), (5 if key in self.thin else self.obs), self.obs


def view(bid=100, ask=103, bids=None, asks=None, live=(None, None), order=((0, 0.0), (0, 0.0)), q=0, cap=(9, 9), caps=None, V=0.0, alpha=0.0,
         loss=0.0, fee=0.1, now=5_000_000, cfg=None, **ctx):
    c = Context(x0=(0.0, 0.0, 0.0), ub=int(live[0] is not None), ua=int(live[1] is not None), pend_b=0, pend_a=0, bid_order=order[0],
                ask_order=order[1], tokens_frac=1.0, credit_lots=1e6, recv_age_s=0.0, source_age_s=0.005, trade_age_s=None, epoch=0,
                elapsed_s=now / 1e6, fills=0, caps=caps, loss_weight=(0.0, 0.0))
    c = dataclasses.replace(c, **ctx)
    bids, asks = bids or ((bid, 5),), asks or ((ask, 5),)
    return View(now=now, remaining_s=100.0, mid=(bid + ask) / 2, bid=bid, ask=ask, bsz=bids[0][1], asz=asks[0][1], bids=bids, asks=asks, q=q, V=V,
                alpha=alpha, n_b=cap[0], n_a=cap[1], fee=fee, cfg=cfg or PARENT.agent, live_bid=live[0], live_ask=live[1],
                loss=loss if callable(loss) else (lambda s, d: loss), rng=None, ctx=c)


def ask_rule(v, model, rule, warm=True):
    """(parent quote, decision)"""
    q = S4(model, joint=True).quote(v)
    return q, decide(v, q, model, rule, warm)


def mirrored(v: View) -> View:
    """The same situation for a seller: prices reflected, position and forecast negated."""
    x = v.bid + v.ask
    f = lambda p: None if p is None else x - p
    c = v.ctx
    return dataclasses.replace(v, bids=tuple((x - p, s) for p, s in v.asks), asks=tuple((x - p, s) for p, s in v.bids), bsz=v.asz, asz=v.bsz, q=-v.q,
                               alpha=-v.alpha, n_b=v.n_a, n_a=v.n_b, live_bid=f(v.live_ask), live_ask=f(v.live_bid), loss=lambda s, d, g=v.loss: g(-s, d),
                               ctx=dataclasses.replace(c, ub=c.ua, ua=c.ub, pend_b=c.pend_a, pend_a=c.pend_b, bid_order=c.ask_order, ask_order=c.bid_order))


# ---------------------------------------------------------------------- stored evidence
def cell(panel, regime, seed, bots, perturb="none", lat=()):
    return Cell(panel, regime, seed, tuple(bots), perturb, tuple(lat))


def row(t, seat, pnl_sub, **kw):
    """A valid result row of one player."""
    key = t.key
    base = {"panel": t.panel, "regime": t.regime, "seed": t.seed, "perturb": t.perturb, "seat": seat, "policy": t.bots[seat], "bot": t.bots[seat],
            "lineup": key[4], "lat": key[5], "digest": digest(list(key))[:16], "pnl_sub": pnl_sub, "pnl": pnl_sub / 100, "scorable": True, "hard": 0, "gate": 0,
            "viol": 0, "integrity": 0, "halted": 0, "nonfinite": 0, "clean": True, "conserved": True, "checks": 100, "bad_rejects": 0, "rms": 1.5,
            "uptime": 0.7, "lots": 100, "fills": 100, "orders": 200, "cancels": 100, "decisions": 560, "c3_real_buy": 0, "c3_real_sell": 0, "c3_denied": 0}
    return {**base, **kw}


def rows_for(tasks, pnl=lambda t, seat: 100 * seat, **kw):
    return [row(t, i, pnl(t, i), **kw) for t in tasks for i in range(len(t.bots))]


def as_cells(tasks):
    return [as_cell(t) for t in tasks]


GAIN = {"retain_v1": 300, "step_v1": -100, "s4_tuned": -100, "c4_quantile": 50}


def economy(t, seat):
    """Subticks of an invented market in which the gain of a policy over S5H is the same constant everywhere and nobody else reacts."""
    rival = {"tight", "improver", "val_s1", "touch_holder"}
    other = [n for n in t.bots if n in rival]
    r = random.Random(f"{t.panel}|{t.regime}|{t.seed}|{t.perturb}|{other}|{bool(t.lat)}|{seat}")
    own = 10_000 + r.randrange(-2000, 2000)
    if len(t.bots) == 2:
        r = random.Random(f"{t.panel}|{t.regime}|{t.seed}|{other}|{t.bots[0] in rival}")
        own, lead = 10_000 + r.randrange(-2000, 2000), r.randrange(-1400, 600)
        if t.bots[seat] in rival and t.bots[1 - seat] not in rival:
            return own - lead
    return own + GAIN.get(t.bots[seat], 0)
