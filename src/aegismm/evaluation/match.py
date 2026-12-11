"""Head-to-head rehearsal: two independent bots on one exchange, seats swapped, paired by seed."""
from __future__ import annotations

import dataclasses

from ..config import Config, with_latency
from . import metrics
from .runner import BotSpec, run_episode

OPPONENTS = {
    "tight": dict(policy="s0", h0=1.0),
    "wide": dict(policy="s0", h0=4.0),
    "inventory": dict(policy="s1", h0=1.5, eta=0.4),
    "adaptive": dict(policy="s3", gamma=0.004, w=1.0, beta=(0.3, 0.0, 0.0)),
}


def run_match(cfg: Config, ours: BotSpec, opp: str, regimes: list[str], seeds: list[int], tag: str = "") -> dict:
    """Score = terminal liquidation P&L difference (ours - opponent), each liquidated on its own
    copy of the final book. Every (regime, seed) is played twice with arrival precedence swapped."""
    opp_spec = BotSpec(f"opp_{opp}", dataclasses.replace(cfg.agent, **OPPONENTS[opp]))
    diffs: dict[str, list[float]] = {}
    win = tie = loss = 0
    rows = []
    for reg in regimes:
        for sd in seeds:
            for swap in (False, True):
                bots = [opp_spec, ours] if swap else [ours, opp_spec]
                r = run_episode(cfg, reg, sd, bots)
                mine = next(b for b in r.bots if b.name == ours.name)
                theirs = next(b for b in r.bots if b.name == opp_spec.name)
                d = mine.pnl - theirs.pnl
                diffs.setdefault(reg, []).append(d)
                if abs(d) < 0.5:
                    tie += 1
                elif d > 0:
                    win += 1
                else:
                    loss += 1
                rows.append({"regime": reg, "seed": sd, "swap": swap, "ours": mine.pnl, "theirs": theirs.pnl,
                             "ours_fills": mine.fills, "theirs_fills": theirs.fills,
                             "hard_violations": mine.hard_violations + theirs.hard_violations})
    mean, lo, hi = metrics.paired_bootstrap(diffs)
    return {"opponent": opp, "scenario": tag, "mean_diff": mean, "lo": lo, "hi": hi,
            "win": win, "tie": tie, "loss": loss, "episodes": win + tie + loss, "rows": rows}


def run_tournament_mock(cfg: Config, ours: BotSpec, regimes: list[str], seeds: list[int]) -> list[dict]:
    out = []
    for opp in OPPONENTS:
        out.append(run_match(cfg, ours, opp, regimes, seeds, "balanced_latency"))
    delayed = with_latency(cfg, cancel_ms=300.0)
    out.append(run_match(delayed, ours, "tight", regimes, seeds, "tight_opponent_delayed_cancels"))
    return out
