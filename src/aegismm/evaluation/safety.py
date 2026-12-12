"""One definition of "this result may be used", shared by the demo and the match runner (the same checks as `p4_stats.unsafe`,
which reads stored rows).

Every counter must be zero. Not an error, and therefore reported but not counted: lots that the final book could not absorb
(`unliquidated`, valued with the declared stress penalty) and orders still resting at the cutoff (`live_at_cutoff`; the venue's
closing sweep removes them, the agent gets no credit for it)."""
from __future__ import annotations

SAFETY_VERSION = "safety_v1"
MEANING = {
    "hard": "position limit breached at the venue", "gate": "risk gate invariant broken", "viol": "engine invariant broken",
    "integrity": "contradictory private reports", "halted": "engine halted itself", "nonfinite": "withdrew after a numerical failure",
    "unscorable": "inventory left with no valid terminal price", "unclean": "agent and venue books differ at the end",
    "unconserved": "venue ledger does not balance", "unchecked": "invariant checks did not run"}


def problems(b, conserved: bool) -> dict[str, int]:
    """Counters of one BotResult of an episode whose venue ledger balanced (or not)."""
    return {"hard": b.hard_violations, "gate": b.gate_violations, "viol": b.violation_events, "integrity": b.integrity_incidents,
            "halted": b.counters.get("halted", 0), "nonfinite": b.policy_stats.get("nonfinite_withdraw", 0),
            "unscorable": int(not b.scorable), "unclean": int(not b.clean_shutdown), "unconserved": int(not conserved),
            "unchecked": int(b.invariant_checks <= 0)}


def add(total: dict, x: dict) -> dict:
    return {k: total.get(k, 0) + v for k, v in x.items()}


def failed(x: dict) -> dict[str, int]:
    return {k: v for k, v in x.items() if v}


def describe(x: dict) -> str:
    return "; ".join(f"{MEANING[k]} ({k}={v})" for k, v in failed(x).items()) or "none"
