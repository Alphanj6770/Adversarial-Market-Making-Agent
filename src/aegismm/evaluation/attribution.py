"""Who traded against us and what it cost, reconciled to terminal wealth (M2.1, M9). EVALUATION ONLY: it reads the hidden
fundamental F and the owner of the other side. Nothing in `agent/` or `rl/` may import this module (tested).

For a fill of v lots on side d at price p with signed role fee f (ticks):

    e   = d v (F(t) - p) - f                                         edge against the fundamental, fee included once
    M_h = d v (F(t+h) - p) - f                                       markout; overlaps later fills, never added to P&L
    L   = sum e  +  sum q_before dF  +  [L - (C_T - C_0 + q_T F_T)]   exact; the bracket is the cost of liquidation"""
from __future__ import annotations

import math
from bisect import bisect_right

from ..domain import BUY, US
from ..sim.participants import INFORMED_OWNER, NOISE_OWNER
from .runner import BOT_OWNER0

HORIZONS = {"0.25": 250_000, "1": US, "5": 5 * US}
CLASSES = ("informed", "noise", "background", "rival")
ABS_TOL = 1e-7                                            # ticks per episode


def owner_class(owner: int) -> str:
    if owner == INFORMED_OWNER:
        return "informed"
    if owner == NOISE_OWNER:
        return "noise"
    return "rival" if owner >= BOT_OWNER0 else "background"


class VenueTrace:
    """Recorder sink that keeps the counterparties of each execution. It is outside the hashed log."""

    def __init__(self) -> None:
        self.fills: dict[int, tuple] = {}                 # fill_id -> (maker owner, maker cid, taker owner, taker cid)
        self.taken: dict[tuple, int] = {}                 # (taker owner, cid) -> executed lots

    def __call__(self, row) -> None:
        if row[0] == "fill":
            _, _, fid, _, qty, mo, mc, to, tc, _ = row
            self.fills[fid] = (mo, mc, to, tc)
            self.taken[to, tc] = self.taken.get((to, tc), 0) + qty


def fill_rows(session, owner: int, trace: VenueTrace) -> list[dict]:
    """One row per execution of `owner`, in venue order, joined to its counterparty and to the hidden path."""
    plan, ex, T, sub = session.plan, session.ex, session.T, session.ex.inst.subticks
    out = []
    for ts, d, p, v, fee, maker, cid, fid, mid_idx in ex.fills_by_owner[owner]:
        who = trace.fills.get(fid)
        if who is None:
            raise AssertionError(f"execution {fid} has no counterparty record")
        other = who[2] if maker else who[0]
        F, f = plan.f_at(ts), fee / sub
        mid = ex.mid_val[mid_idx - 1] if mid_idx else None
        row = {"fill_id": fid, "t": ts, "side": d, "price": p, "qty": v, "fee": f, "maker": maker, "cid": cid,
               "owner": other, "taker_cid": who[3], "cls": owner_class(other), "F": F, "edge": d * v * (F - p) - f,
               "pub_edge": None if mid is None else d * v * (mid - p) - f}
        for h, us in HORIZONS.items():
            inside = ts + us <= T
            row[f"m{h}"] = d * v * (plan.f_at(ts + us) - p) - f if inside else None
            m = _mid(ex, ts + us) if inside else None
            row[f"pm{h}"] = None if m is None else d * v * (m - p) - f
        out.append(row)
    return out


def _mid(ex, t: int):
    i = bisect_right(ex.mid_ts, t)
    return ex.mid_val[i - 1] if i else None


def reconcile(session, owner: int, rows: list[dict], pnl_sub: int) -> dict:
    """The wealth identity. Cash is checked in exact subticks; F is a float path, so the rest has an absolute tolerance."""
    ex, sub = session.ex, session.ex.inst.subticks
    w0 = session.cfg.sim.initial_cash_sub
    cash = -sum(d * p * v * sub + fee for _, d, p, v, fee, *_ in ex.fills_by_owner[owner])
    if cash != ex.ledger.cash[owner] - w0:
        raise AssertionError("fill log does not reproduce the venue cash balance")
    q, reval, last, terms = 0, 0.0, 0.0, []
    for r in rows:
        terms.append(q * (r["F"] - last))
        q, last = q + r["side"] * r["qty"], r["F"]
    if q != ex.ledger.inv[owner]:
        raise AssertionError("fill log does not reproduce the venue inventory")
    F_T = session.plan.f_at(session.T)
    terms.append(q * (F_T - last))
    reval = math.fsum(terms)
    edge = math.fsum(r["edge"] for r in rows)
    L = pnl_sub / sub
    residual = L - (cash / sub + q * F_T)
    return {"edge": edge, "revaluation": reval, "liquidation": residual, "pnl": L, "q_T": q,
            "identity_error": L - (edge + reval + residual)}


def aggregate(rows: list[dict]) -> dict:
    """Flat totals per counterparty class: numerators and denominators only, so any later grouping stays exact."""
    out = {}
    for c in CLASSES:
        rs = [r for r in rows if r["cls"] == c]
        out[f"fills_{c}"], out[f"lots_{c}"] = len(rs), sum(r["qty"] for r in rs)
        out[f"edge_{c}"] = math.fsum(r["edge"] for r in rs)
        for h in HORIZONS:
            cov = [r for r in rs if r[f"m{h}"] is not None]
            out[f"m{h}_{c}"], out[f"m{h}_lots_{c}"] = math.fsum(r[f"m{h}"] for r in cov), sum(r["qty"] for r in cov)
    for h in HORIZONS:
        cov = [r for r in rows if r[f"pm{h}"] is not None]
        out[f"pm{h}"], out[f"pm{h}_lots"] = math.fsum(r[f"pm{h}"] for r in cov), sum(r["qty"] for r in cov)
    cov = [r for r in rows if r["pub_edge"] is not None]
    out["pub_edge"], out["pub_edge_lots"] = math.fsum(r["pub_edge"] for r in cov), sum(r["qty"] for r in cov)
    out["taker_fills"] = sum(1 for r in rows if not r["maker"])
    return out


def attempt_counts(log: list, trace: VenueTrace, rows: list[dict]) -> dict:
    """Opportunity -> submission -> execution -> execution against us, per trader class."""
    hits = {(r["owner"], r["taker_cid"]) for r in rows if r["maker"]}
    out = {}
    for owner, c in ((INFORMED_OWNER, "informed"), (NOISE_OWNER, "noise")):
        mine = [a for a in log if a[0] == owner]
        sent = [a[2] for a in mine if a[2] is not None]
        out[f"att_{c}"], out[f"sub_{c}"] = len(mine), len(sent)
        out[f"exec_{c}"] = sum(1 for i in sent if trace.taken.get((owner, i)))
        out[f"market_lots_{c}"] = sum(trace.taken.get((owner, i), 0) for i in sent)
        out[f"hits_{c}"] = sum(1 for i in sent if (owner, i) in hits)
    return out


def volume_edge_split(V0: float, E0: float, V1: float, E1: float) -> dict:
    """Exact split of a change in total edge E = V g into volume and unit-edge parts; undefined when a volume is zero."""
    if V0 <= 0 or V1 <= 0:
        return {"total": E1 - E0, "volume": None, "unit_edge": None}
    g0, g1 = E0 / V0, E1 / V1
    return {"total": E1 - E0, "volume": (V1 - V0) * (g1 + g0) / 2, "unit_edge": (g1 - g0) * (V1 + V0) / 2}


def inventory_path(rows: list[dict], T: int) -> dict:
    """Exact event-time inventory statistics: integral of q^2 and the largest |q| ever held."""
    q, t, acc, top = 0, 0, 0, 0
    for r in rows:
        acc += q * q * (r["t"] - t)
        q, t = q + (r["qty"] if r["side"] == BUY else -r["qty"]), r["t"]
        top = max(top, abs(q))
    return {"int_q2": (acc + q * q * (T - t)) / 1e6, "max_q_event": top}
