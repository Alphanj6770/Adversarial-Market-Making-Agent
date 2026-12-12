"""Head-to-head rehearsal: two independent bots on one exchange, seats swapped, clustered by match.

* Latency belongs to the BOT (BotSpec.latency), not to the exchange and not to the seat, so a
  "delayed cancels" scenario delays exactly one named bot. Seat swaps change only arrival precedence
  at equal timestamps.
* Score = terminal liquidation P&L difference in exact integer subticks, each side liquidated on its
  own copy of the final book. Tie rule `exact_subticks_v2`: a tie is exactly equal subticks (Phase 1
  used |diff| < 0.5 ticks).
* Every (regime, seed) is played twice with the seats swapped; the two outcomes form ONE cluster for
  the bootstrap (they share the exogenous path), and the match count is asserted.
* A match counts only if both bots could be scored and neither failed a safety check (`safety.problems`). Otherwise it
  has no score, its seat-swapped twin is dropped with it, and nobody wins; the failure stays in the safety counters of
  the bot that caused it. Nothing is replaced by zero.
"""
from __future__ import annotations

import dataclasses

from ..config import Config, LatencyCfg
from ..sim.scenarios import REGIMES
from . import metrics, safety
from .runner import BotSpec, run_episode

TIE_RULE = "exact_subticks_v2"

OPPONENTS = {
    "tight": dict(policy="s0", h0=1.0),
    "wide": dict(policy="s0", h0=4.0),
    "inventory": dict(policy="s1", h0=1.5, eta=0.4),
    "adaptive": dict(policy="s3", gamma=0.004, w=1.0, beta=(0.3, 0.0, 0.0)),
}


def check_panel(regimes: list[str], seeds: list[int]) -> None:
    """Every (regime, seed) is one independent cluster, so it may appear once only."""
    unknown = [r for r in regimes if r not in REGIMES and r not in ("mixed", "shift")]
    if not regimes or unknown:
        raise ValueError(f"unknown regimes {unknown}" if unknown else "no regime given")
    if not seeds or len(set(regimes)) != len(regimes) or len(set(seeds)) != len(seeds):
        raise ValueError("regimes and seeds must be non-empty and free of duplicates")


def run_match(cfg: Config, ours: BotSpec, opp: str | BotSpec, regimes: list[str], seeds: list[int], tag: str,
              ours_latency: LatencyCfg | None = None, opp_latency: LatencyCfg | None = None) -> dict:
    """`opp` is a built-in rule name or an explicit frozen BotSpec (named opp_*)."""
    check_panel(regimes, seeds)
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
    ours_safe: dict = {}
    opp_safe: dict = {}
    for reg in regimes:
        for sd in seeds:
            pair = []
            for swap in (False, True):
                bots = [opp_spec, me] if swap else [me, opp_spec]
                r = run_episode(cfg, reg, sd, bots)
                mine = next(b for b in r.bots if b.name == me.name)
                theirs = next(b for b in r.bots if b.name == opp_spec.name)
                pm, pt = safety.problems(mine, r.book_conserved), safety.problems(theirs, r.book_conserved)
                ours_safe, opp_safe = safety.add(ours_safe, pm), safety.add(opp_safe, pt)
                why = [f"{who}:{k}={v}" for who, x in (("ours", pm), ("theirs", pt)) for k, v in safety.failed(x).items()]
                d_sub = mine.pnl_sub - theirs.pnl_sub
                pair.append((d_sub, ";".join(why)))
                rows.append({"scenario": tag, "opponent": opp, "regime": reg, "seed": sd, "swap": swap,
                             "ours_pnl": mine.pnl if mine.scorable else None, "theirs_pnl": theirs.pnl if theirs.scorable else None,
                             "diff": d_sub / cfg.instrument.subticks,
                             "ours_fills": mine.fills, "theirs_fills": theirs.fills,
                             "ours_rms_inv": mine.rms_inv, "theirs_rms_inv": theirs.rms_inv,
                             "ours_uptime": mine.uptime, "theirs_uptime": theirs.uptime,
                             "ours_hard": mine.hard_violations, "ours_gate": mine.gate_violations,
                             "theirs_hard": theirs.hard_violations, "theirs_gate": theirs.gate_violations,
                             "ours_unliquidated": mine.unliquidated, "theirs_unliquidated": theirs.unliquidated,
                             "ours_policy_stats": mine.policy_stats})
            bad = any(why for _, why in pair)
            for row, (d_sub, why) in zip(rows[-2:], pair):
                row["valid"], row["reason"] = not bad, why or ("seat-swapped twin is invalid" if bad else "")
                if bad:
                    row["diff"] = None
            if not bad:
                clusters[(reg, sd)] = [d / cfg.instrument.subticks for d, _ in pair]
                win += sum(d > 0 for d, _ in pair)
                tie += sum(d == 0 for d, _ in pair)
                loss += sum(d < 0 for d, _ in pair)
    attempted, expected = len(regimes) * len(seeds) * 2, 2 * len(clusters)
    if win + tie + loss != expected or len(rows) != attempted:
        raise AssertionError(f"match count {win + tie + loss} != {expected}")
    per_cluster = {k: [sum(v) / len(v)] for k, v in clusters.items()}      # both seat outcomes -> one unit
    mean, lo, hi = metrics.cluster_bootstrap(per_cluster) if per_cluster else (None, None, None)
    if len(per_cluster) < 2:
        lo = hi = None                                                     # one cluster has no interval
    paired_win = sum(1 for v in per_cluster.values() if v[0] > 0)
    paired_tie = sum(1 for v in per_cluster.values() if v[0] == 0)
    return {"opponent": opp, "scenario": tag, "tie_rule": TIE_RULE, "bot": me.name,
            "mean_diff": mean, "lo": lo, "hi": hi, "win": win, "tie": tie, "loss": loss, "matches": expected,
            "attempted": attempted, "invalid": attempted - expected,
            "clusters": len(per_cluster), "paired_win": paired_win, "paired_tie": paired_tie,
            "paired_loss": len(per_cluster) - paired_win - paired_tie,
            "ours_violations": {k: ours_safe[k] for k in ("hard", "gate")}, "opp_violations": {k: opp_safe[k] for k in ("hard", "gate")},
            "ours_safety": ours_safe, "opp_safety": opp_safe, "safety_version": safety.SAFETY_VERSION, "rows": rows}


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
    """Each bot against the built-in rules, not against each other; `run_match` with a BotSpec opponent does that."""
    res = []
    for ours in bots:
        for tag, opp, lo, lp in scenarios(cfg):
            res.append(run_match(cfg, ours, opp, regimes, seeds, tag, lo, lp))
    return res
