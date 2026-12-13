"""Shared fixtures of the CHECK 4 tests."""
import random

from aegismm.evaluation.check4_rows import Cell, as_cell
from aegismm.evaluation.check4_stages import load_setup
from rl_helpers import ROOT

CONFIG = ROOT / "configs/research-check4.toml"
SETUP = load_setup(CONFIG)
FOCALS = ("H", "C", "A", "B", "M", "MP")


def cell(panel="c4_core", regime="balanced", seed=1, bots=("C", "tight"), **kw):
    return Cell(panel, regime, seed, tuple(bots), **kw)


def row(c, seat, pnl_sub=1000, **kw):
    """A sound row of one player."""
    ident = c._replace(bots=(), lat=())                                  # the exogenous plan knows no player
    r = {"panel": c.panel, "regime": c.regime, "seed": c.seed, "perturb": c.perturb, "flow": c.flow, "seat": seat, "policy": c.bots[seat], "bot": c.bots[seat],
         "lineup": "|".join(c.bots), "lat": ";".join(f"{n}:{x}" for n, x in c.lat), "task": c.id, "digest": c.id[:16], "rec_digest": c.id, "plan": ident.id[:32],
         "pnl_sub": pnl_sub, "pnl": pnl_sub / 100, "scorable": True, "clean": True, "conserved": True, "checks": 5000, "decisions": 570, "lots": 100, "fills": 100,
         "orders": 200, "cancels": 90, "snapshots": 20, "max_q": 4, "max_q_event": 5, "rms": 1.5, "int_q2": 340.0, "uptime": 0.7, "one_sided": 0.2, "max_dd": 12.0,
         "fees": 10.0, "t_ge5": 1.0, "t_gt5": 0.5, "f_edge": pnl_sub / 100 - 3.0, "f_reval": 2.0, "f_liq": 1.0, "edge_informed": -1.0, "edge_noise": 2.0,
         "stress_adj": 0.0, "width_sum": 900.0, "peak_reach": 6, "final_inv": 0, "unliquidated": 0, "resting_at_cutoff": 0, "active_at_cutoff": 0, "active_after_drain": 0,
         "late_commands": 0, "raced_before": 0, "raced_at": 0, "raced_after": 3, "clocks": 560, "overlap_clocks": 4, "new_overlap": 3, "enlarging": 60, "would_cross": 1,
         "f_move": 1, "regime_changes": 0, "h_clocks": 0, "to_h": 0, "to_c": 0, "h_enlarging": 0, "c_new_overlap": 0, "vs_c": 0, "vs_m": 0, "m_mode_differs": 0,
         **dict.fromkeys(("hard", "gate", "viol", "integrity", "halted", "nonfinite", "bad_rejects", "taker_fills"), 0)}
    return {**r, **kw}


GAIN = {"C": 300, "M": 500, "MP": 400, "A": 200, "B": -500}


def economy(t, gain=GAIN, edit=lambda r: r):
    """Rows of an invented market: a focal policy earns a fixed number of subticks more than H in the same cell and no rival reacts."""
    c = as_cell(t)
    focal = [n for n in c.bots if n in FOCALS][0]
    rival = [n for n in c.bots if n != focal]
    out = []
    for seat, n in enumerate(c.bots):
        mine = n == focal
        r = random.Random(f"{c.panel}|{c.regime}|{c.seed}|{c.perturb}|{c.flow}|{rival}|{seat if mine else 1 - seat}")
        base = 8000 + r.randrange(-1500, 1500)
        if rival == ["opp_h"]:                                          # copies of H: the seat alone decides
            base = 8000 + random.Random(f"{c.panel}|{c.regime}|{c.seed}|{seat}").randrange(-1500, 1500)
            x = base + (gain.get(focal, 0) if mine else 0)
        else:
            x = base + gain.get(focal, 0) if mine else base - r.randrange(-400, 900)
        out.append(edit(row(c, seat, x, **({"vs_c": 5, "vs_m": 3} if n in ("M", "MP") else {}))))
    return out
