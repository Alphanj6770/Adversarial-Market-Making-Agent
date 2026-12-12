"""Head-to-head rehearsal: two independent bots on one exchange, seats swapped, clustered by match.

* Latency belongs to the BOT (BotSpec.latency), not to the exchange and not to the seat, so a
  "delayed cancels" scenario delays exactly one named bot. Seat swaps change only arrival precedence
  at equal timestamps.
* Score = terminal liquidation P&L difference in exact integer subticks, each side liquidated on its
  own copy of the final book. Tie rule `exact_subticks_v2`: a tie is exactly equal subticks (Phase 1
  used |diff| < 0.5 ticks).
* Every (regime, seed) is played twice with the seats swapped; the two outcomes form ONE cluster for
  the bootstrap (they share the exogenous path), and the match count is asserted.
"""
from __future__ import annotations

import dataclasses

from ..config import Config, LatencyCfg
from . import metrics
from .runner import BotSpec, run_episode

TIE_RULE = "exact_subticks_v2"

OPPONENTS = {
    "tight": dict(policy="s0", h0=1.0),
    "wide": dict(policy="s0", h0=4.0),
    "inventory": dict(policy="s1", h0=1.5, eta=0.4),
    "adaptive": dict(policy="s3", gamma=0.004, w=1.0, beta=(0.3, 0.0, 0.0)),
}


def run_match(cfg: Config, ours: BotSpec, opp: str | BotSpec, regimes: list[str], seeds: list[int], tag: str,
              ours_latency: LatencyCfg | None = None, opp_latency: LatencyCfg | None = None) -> dict:
    """`opp` is a built-in rule name or an explicit frozen BotSpec (named opp_*)."""
    if isinstance(opp, BotSpec):
        opp_spec = dataclasses.replace(opp, latency=opp_latency or opp.latency)
        opp = opp.name.removeprefix("opp_")
    else:
        opp_spec = BotSpec(f"opp_{opp}", dataclasses.replace(cfg.agent, **OPPONENTS[opp]), latency=opp_latency)
    if opp_spec.name == ours.name:
        raise ValueError("the two bots need different names")
    me = dataclasses.replace(ours, name=ours.name, latency=ours_latency or ours.latency)
    clusters: dict = {}
    win = tie = loss = 0
    rows = []
    ours_viol = {"hard": 0, "gate": 0}
    opp_viol = {"hard": 0, "gate": 0}
    for reg in regimes:
        for sd in seeds:
            for swap in (False, True):
                bots = [opp_spec, me] if swap else [me, opp_spec]
                r = run_episode(cfg, reg, sd, bots)
                mine = next(b for b in r.bots if b.name == me.name)
                theirs = next(b for b in r.bots if b.name == opp_spec.name)
                d_sub = mine.pnl_sub - theirs.pnl_sub
                clusters.setdefault((reg, sd), []).append(d_sub / cfg.instrument.subticks)
                if d_sub == 0:
                    tie += 1
                elif d_sub > 0:
                    win += 1
                else:
                    loss += 1
                ours_viol["hard"] += mine.hard_violations
                ours_viol["gate"] += mine.gate_violations
                opp_viol["hard"] += theirs.hard_violations
                opp_viol["gate"] += theirs.gate_violations
                rows.append({"scenario": tag, "opponent": opp, "regime": reg, "seed": sd, "swap": swap,
                             "ours_pnl": mine.pnl, "theirs_pnl": theirs.pnl, "diff": d_sub / cfg.instrument.subticks,
                             "ours_fills": mine.fills, "theirs_fills": theirs.fills,
                             "ours_rms_inv": mine.rms_inv, "theirs_rms_inv": theirs.rms_inv,
                             "ours_uptime": mine.uptime, "theirs_uptime": theirs.uptime,
                             "ours_hard": mine.hard_violations, "ours_gate": mine.gate_violations,
                             "theirs_hard": theirs.hard_violations, "theirs_gate": theirs.gate_violations,
                             "ours_policy_stats": mine.policy_stats})
    expected = len(regimes) * len(seeds) * 2
    if win + tie + loss != expected:
        raise AssertionError(f"match count {win + tie + loss} != {expected}")
    per_cluster = {k: [sum(v) / len(v)] for k, v in clusters.items()}      # both seat outcomes -> one unit
    mean, lo, hi = metrics.cluster_bootstrap(per_cluster)
    paired_win = sum(1 for v in per_cluster.values() if v[0] > 0)
    paired_tie = sum(1 for v in per_cluster.values() if v[0] == 0)
    return {"opponent": opp, "scenario": tag, "tie_rule": TIE_RULE, "bot": me.name,
            "mean_diff": mean, "lo": lo, "hi": hi, "win": win, "tie": tie, "loss": loss, "matches": expected,
            "clusters": len(per_cluster), "paired_win": paired_win, "paired_tie": paired_tie,
            "paired_loss": len(per_cluster) - paired_win - paired_tie,
            "ours_violations": ours_viol, "opp_violations": opp_viol, "rows": rows}


def scenarios(cfg: Config) -> list[tuple[str, str, LatencyCfg | None, LatencyCfg | None]]:
    """(tag, opponent, ours_latency, opp_latency). A latency applies to exactly one named bot."""
    base = cfg.latency
    out = [(f"equal_latency", o, None, None) for o in OPPONENTS]
    slow_cancel = dataclasses.replace(base, cancel_ms=300.0)
    fast_feed = dataclasses.replace(base, book_ms=1.0, trade_ms=1.0, submit_ms=1.0, cancel_ms=1.0)
    out += [("ours_cancels_delayed_300ms", "tight", slow_cancel, None),
            ("opponent_cancels_delayed_300ms", "tight", None, slow_cancel),
            ("ours_faster_feed", "tight", fast_feed, None),
            ("opponent_faster_feed", "tight", None, fast_feed)]
    return out


def run_tournament_mock(cfg: Config, bots: list[BotSpec], regimes: list[str], seeds: list[int]) -> list[dict]:
    res = []
    for ours in bots:
        for tag, opp, lo, lp in scenarios(cfg):
            res.append(run_match(cfg, ours, opp, regimes, seeds, tag, lo, lp))
    return res
