"""Fill probability P_d(side, distance, depth ahead, kept) estimated from exposure windows."""
from __future__ import annotations

import json
from collections import defaultdict


def depth_bucket(depth_ahead: int) -> int:
    return 0 if depth_ahead <= 0 else (1 if depth_ahead <= 3 else 2)


def key_of(side: int, dist: int, depth_ahead: int, kept: bool) -> tuple:
    return (side, max(-1, min(2, dist)), depth_bucket(depth_ahead), int(kept))


class FillModel:
    """Counts of equal-duration exposure windows labelled 'filled before expiry'. Sparse buckets
    shrink toward the (side, distance, kept) pool, which shrinks toward the side pool."""

    def __init__(self, prior_strength: float = 5.0) -> None:
        self.a = prior_strength
        self.n: dict[tuple, int] = defaultdict(int)
        self.k: dict[tuple, int] = defaultdict(int)
        self.censored = 0
        self.total = 0
        self.outcomes: dict[str, int] = defaultdict(int)
        self.meta: dict = {}    # e.g. window_ms: the exposure horizon this model was fitted for

    def add(self, key: tuple, filled: bool, censored: bool = False, outcome: str | None = None) -> None:
        """Target: P(at least one fill within the window | action sent at the window start), so a known
        rejection counts as a zero. Censored windows (interrupted, gap, unresolved) are excluded."""
        self.total += 1
        self.outcomes["censored" if censored else (outcome or ("filled" if filled else "no_fill"))] += 1
        if censored:
            self.censored += 1
            return
        self.n[key] += 1
        self.k[key] += int(filled)

    def _agg(self, pred) -> tuple[int, int]:
        n = k = 0
        for key, c in self.n.items():
            if pred(key):
                n += c
                k += self.k[key]
        return n, k

    def p(self, key: tuple) -> tuple[float, int, int]:
        """(probability, n at bucket, n at distance pool)."""
        side, dist, _, kept = key
        ns, ks = self._agg(lambda x: x[0] == side)
        p_side = (ks + 0.5) / (ns + 1.0)
        nd, kd = self._agg(lambda x: x[:2] == key[:2] and x[3] == kept)
        p_dist = (kd + self.a * p_side) / (nd + self.a)
        nb, kb = self.n.get(key, 0), self.k.get(key, 0)
        return (kb + self.a * p_dist) / (nb + self.a), nb, nd

    def ready(self, key: tuple, min_obs: int) -> bool:
        _, nb, nd = self.p(key)
        return nd >= min_obs   # depth-aware when the bucket is rich, otherwise effectively depth-free

    def to_json(self) -> str:
        return json.dumps({"a": self.a, "censored": self.censored, "total": self.total,
                           "outcomes": dict(self.outcomes), "meta": self.meta,
                           "cells": [[list(k), self.n[k], self.k[k]] for k in sorted(self.n)]})

    @classmethod
    def from_json(cls, s: str) -> "FillModel":
        d = json.loads(s)
        m = cls(d["a"])
        m.censored, m.total = d["censored"], d["total"]
        m.outcomes.update(d.get("outcomes", {}))
        m.meta = d.get("meta", {})
        for k, n, kk in d["cells"]:
            m.n[tuple(k)] = n
            m.k[tuple(k)] = kk
        return m

    def merge(self, other: "FillModel") -> None:
        for k, n in other.n.items():
            self.n[k] += n
            self.k[k] += other.k[k]
        self.censored += other.censored
        self.total += other.total
        for k, v in other.outcomes.items():
            self.outcomes[k] += v
