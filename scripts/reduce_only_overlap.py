"""Counts orders that leave more reducing lots executable than the position holds, on the spent stress seeds 620001-620030.

  PYTHONPATH=src python scripts/reduce_only_overlap.py          (about 40 s)

guard   orders submitted on a side the session guard restricts (kill, shock, toxicity); must be 0 since the repair
drain   orders submitted in the engine's own final drain (docs/MATH.md section 7); a known, accepted overlap of one cancel delay
cross   S5H episodes whose position changed sign inside the drain, over the stress regimes plus balanced and trend
It only observes: every episode is the one the stress study plays. Run it in an older checkout to see the guard before the repair
(its toxicity label covers only refused quotes there, so the count is a lower bound)."""
from __future__ import annotations

import collections
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from aegismm.agent.bundle import load_bundle
from aegismm.agent.engine import AgentEngine
from aegismm.agent.guardrails import GuardCfg
from aegismm.config import load_config
from aegismm.domain import BUY, SubmitOrder
from aegismm.evaluation.runner import run_episode
from aegismm.evaluation.stress import BUNDLE, arms
from aegismm.sim.scenarios import GUARD_STRESS_REGIMES

ROOT = Path(__file__).resolve().parents[1]
CFG = load_config(ROOT / "configs/submission-demo.toml")
SPECS = arms(load_bundle(ROOT / BUNDLE, CFG.instrument), GuardCfg())
COUNT, PATH = collections.Counter(), []
_reconcile, _on_event = AgentEngine._reconcile, AgentEngine.on_event


def in_drain(now: int) -> bool:
    return CFG.sim.episode_s - now / 1e6 <= CFG.agent.drain_s


def reconcile(self, quote, view, now, acts, reasons):
    k = len(acts)
    _reconcile(self, quote, view, now, acts, reasons)
    q, (ub, ua) = self.ledger.inventory, self.orders.exposure()
    why = quote.info.get("guard", []) if quote is not None and quote.info else []
    for a in acts[k:]:
        if isinstance(a, SubmitOrder):
            over = (ub if a.side == BUY else ua) > max(0, -a.side * q)
            tox = ("tox_pull_bid", "tox_reduce_bid") if a.side == BUY else ("tox_pull_ask", "tox_reduce_ask")
            if any(w in ("kill_reduce_only", "shock_pull", *tox) for w in why):
                COUNT.update(guard=1, guard_over=int(over))
            if in_drain(now):
                COUNT.update(drain=1, drain_over=int(over))


def on_event(self, ev, now):
    before = self.ledger.inventory
    out = _on_event(self, ev, now)
    if self.ledger.inventory != before and in_drain(now):
        PATH.append((before, self.ledger.inventory))
    return out


def play(task):
    regime, seed, arm = task
    COUNT.clear()
    PATH.clear()
    AgentEngine._reconcile, AgentEngine.on_event = reconcile, on_event
    run_episode(CFG, regime, seed, [SPECS[arm]])
    start = PATH[0][0] if PATH else 0
    return regime, arm, dict(COUNT), max([0] + [-after * (1 if start > 0 else -1) for _, after in PATH]) if start else 0


def main() -> None:
    seeds = range(620001, 620031)
    tasks = [(r, s, i) for r in GUARD_STRESS_REGIMES for s in seeds for i in range(len(SPECS))]
    tasks += [(r, s, 0) for r in ("balanced", "trend") for s in seeds]
    total, crossed = collections.defaultdict(collections.Counter), []
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for regime, arm, c, cross in pool.map(play, tasks, chunksize=8):
            if arm == 0:
                crossed.append(cross)
            if regime in GUARD_STRESS_REGIMES:
                total[SPECS[arm].name].update({**c, "guard_episodes": int(c.get("guard_over", 0) > 0), "drain_episodes": int(c.get("drain_over", 0) > 0)})
    for name, c in total.items():
        print(f"{name:12s} guard: {c['guard_over']} of {c['guard']} orders over the position, {c['guard_episodes']} of 180 episodes;  "
              f"drain: {c['drain_over']} of {c['drain']} orders, {c['drain_episodes']} episodes")
    print(f"S5H cross: {sum(x > 0 for x in crossed)} of {len(crossed)} episodes, at most {max(crossed)} lot(s) past zero")


if __name__ == "__main__":
    main()
