"""Batch (synchronous turns) and stream mocks that drive the same engine reducer from a fixture.

A fixture is a list of ``(delivery_time_us, event)`` plus decision times. The stream mock feeds
events one by one and decides at each decision time; the batch mock groups the events due before
each decision into one snapshot-and-action turn. Equivalent timing must give equal decisions and
ledger state (tests/test_adapters.py).
"""
from __future__ import annotations

from dataclasses import dataclass

from ..agent.engine import AgentEngine
from ..domain import Action


@dataclass
class Turn:
    now: int
    events: list


def _ordered(fixture: list) -> list:
    return sorted(fixture, key=lambda x: x[0])   # stable: preserves stream order at equal times


def run_stream(engine: AgentEngine, fixture: list, decision_times: list[int]) -> list[list[Action]]:
    out = []
    evs = _ordered(fixture)
    i = 0
    for t in decision_times:
        while i < len(evs) and evs[i][0] <= t:
            engine.on_event(evs[i][1], evs[i][0])
            i += 1
        out.append(engine.decide(t))
    return out


def run_batch(engine: AgentEngine, fixture: list, decision_times: list[int]) -> list[list[Action]]:
    evs = _ordered(fixture)
    turns, i = [], 0
    for t in decision_times:
        j = i
        while j < len(evs) and evs[j][0] <= t:
            j += 1
        turns.append(Turn(t, evs[i:j]))
        i = j
    out = []
    for turn in turns:            # one observation snapshot -> one action list per turn
        for ts, ev in turn.events:
            engine.on_event(ev, ts)
        out.append(engine.decide(turn.now))
    return out
