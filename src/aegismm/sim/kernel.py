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

    def at(self, t: int, fn, *args, prio: int = 5) -> None:
        if t < self.t:
            t = self.t
        heapq.heappush(self._q, (t, prio, self._n, fn, args))
        self._n += 1

    def run(self, until: int) -> None:
        q = self._q
        while q and q[0][0] <= until:
            t, _, _, fn, args = heapq.heappop(q)
            self.t = t
            self.processed += 1
            fn(*args)
        self.t = max(self.t, until)


class Recorder:
    """Append-only venue event log. Every line is hashed; optionally persisted as JSON lines.
    Venue state is a pure function of the ``cmd`` lines, which is what replay verifies."""

    def __init__(self, path: str | None = None) -> None:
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
        return self.n

    @property
    def digest(self) -> str:
        return self._h.hexdigest()

    def close(self) -> None:
        if self._f:
            self._f.close()
            self._f = None
