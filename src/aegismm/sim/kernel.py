"""Deterministic scheduler, named RNG streams and the event recorder."""
from __future__ import annotations

import hashlib
import heapq
import json
import random


class RngStreams:
    """Independent seeded streams: one per participant / transport so that adding draws in one
    place never shifts another (exogenous shocks stay fixed across strategy comparisons)."""

    def __init__(self, seed: int) -> None:
        self.seed = seed
        self._cache: dict[str, random.Random] = {}

    def get(self, name: str) -> random.Random:
        r = self._cache.get(name)
        if r is None:
            digest = hashlib.sha256(f"{self.seed}/{name}".encode()).digest()
            r = random.Random(int.from_bytes(digest[:8], "big"))
            self._cache[name] = r
        return r


class Kernel:
    """Heap keyed by (time, priority, insertion sequence); no wall clock anywhere."""

    def __init__(self) -> None:
        self.t = 0
        self._q: list = []
        self._n = 0
        self.processed = 0
        self._pause = False

    def pause(self) -> None:
        """Stop `run` right after the event now executing. Everything still queued, including events at the same
        timestamp, stays queued in (time, priority, insertion) order, so resuming is indistinguishable from not pausing."""
        self._pause = True

    def at(self, t: int, fn, *args, prio: int = 5) -> None:
        if t < self.t:
            t = self.t
        heapq.heappush(self._q, (t, prio, self._n, fn, args))
        self._n += 1

    def run(self, until: int) -> bool:
        """True when every event up to `until` ran; False when an event asked for a pause."""
        q = self._q
        self._pause = False
        while q and q[0][0] <= until:
            t, _, _, fn, args = heapq.heappop(q)
            self.t = t
            self.processed += 1
            fn(*args)
            if self._pause:
                return False
        self.t = max(self.t, until)
        return True


class Recorder:
    """Append-only venue event log. Every line is hashed; optionally persisted as JSON lines.
    Venue state is a pure function of the ``cmd`` lines, which is what replay verifies.

    sink: optional evaluation-only observer called with every row. It is outside the hash and cannot change it."""

    def __init__(self, path: str | None = None, sink=None) -> None:
        self._sink = sink
        self._h = hashlib.sha256()
        self._f = open(path, "w") if path else None
        self.n = 0

    def emit(self, *row) -> int:
        self.n += 1
        line = json.dumps([self.n, *row], separators=(",", ":"))
        self._h.update(line.encode())
        self._h.update(b"\n")
        if self._f:
            self._f.write(line + "\n")
        if self._sink is not None:
            self._sink(row)
        return self.n

    @property
    def digest(self) -> str:
        return self._h.hexdigest()

    def close(self) -> None:
        if self._f:
            self._f.close()
            self._f = None
