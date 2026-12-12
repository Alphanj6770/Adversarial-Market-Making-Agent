"""Fill probability P_d(side, distance, depth ahead, kept) estimated from exposure windows."""
from __future__ import annotations

import json
from collections import defaultdict

from ..config import is_number


def depth_bucket(depth_ahead: int) -> int:
    return 0 if depth_ahead <= 0 else (1 if depth_ahead <= 3 else 2)


def key_of(side: int, dist: int, depth_ahead: int, kept: bool) -> tuple:
    return (side, max(-1, min(2, dist)), depth_bucket(depth_ahead), int(kept))


def _check_key(key) -> tuple:
    """(side, distance, depth bucket, kept) as produced by `key_of`; anything else would pool silently into nonsense."""
    if (not isinstance(key, (tuple, list)) or len(key) != 4 or any(type(v) is not int for v in key) or key[0] not in (-1, 1)
            or not -1 <= key[1] <= 2 or not 0 <= key[2] <= 2 or key[3] not in (0, 1)):
        raise ValueError(f"invalid fill-model cell {key!r}")
    return tuple(key)


def _count(name: str, v) -> int:
    if type(v) is not int or v < 0:
        raise ValueError(f"fill model: {name} must be a count, got {v!r}")
    return v


class FillModel:
    """Counts of equal-duration exposure windows labelled 'filled before expiry'. Sparse buckets
    shrink toward the (side, distance, kept) pool, which shrinks toward the side pool."""

    def __init__(self, prior_strength: float = 5.0) -> None:
        if not is_number(prior_strength) or prior_strength <= 0:
            raise ValueError(f"fill model: prior strength must be finite and positive, got {str(prior_strength)[:40]!r}")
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
        _check_key(key)
        if type(filled) is not bool:
            raise ValueError(f"fill model: the label must be true or false, got {filled!r}")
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
        """A hash proves which bytes these are, not that they mean something: every count is checked, nothing is clipped.
        `outcomes` and `meta` may be missing (older files); if present they must agree with the cells."""
        try:
            d = json.loads(s)
            m = cls(d["a"])
            m.censored, m.total = _count("censored", d["censored"]), _count("total", d["total"])
            for key, n, k in d["cells"]:
                key = _check_key(key)
                if key in m.n:
                    raise ValueError(f"fill model: duplicate cell {key}")
                if _count("k", k) > _count("n", n):
                    raise ValueError(f"fill model: {k} fills in {n} windows at {key}")
                m.n[key], m.k[key] = n, k
            outcomes, m.meta = d.get("outcomes", {}), d.get("meta", {})
            if not isinstance(outcomes, dict) or not isinstance(m.meta, dict):
                raise ValueError("fill model: outcomes and meta must be objects")
            m.outcomes.update({o: _count(f"outcome {o}", v) for o, v in outcomes.items()})
        except (KeyError, TypeError) as e:
            raise ValueError(f"malformed fill model: {type(e).__name__} {e}") from e
        if sum(m.n.values()) + m.censored != m.total:
            raise ValueError("fill model: cells and censored windows do not add up to the total")
        if outcomes and (sum(outcomes.values()) != m.total or outcomes.get("censored", 0) != m.censored):
            raise ValueError("fill model: outcome labels do not add up to the total")
        w = m.meta.get("window_ms")
        if w is not None and (type(w) is not int or w <= 0):
            raise ValueError("fill model: window_ms must be a positive integer")
        return m

    def merge(self, other: "FillModel") -> None:
        if other.a != self.a or self.meta.get("window_ms", other.meta.get("window_ms")) != other.meta.get("window_ms", self.meta.get("window_ms")):
            raise ValueError("fill models with different priors or exposure windows cannot be merged")
        for k, n in other.n.items():
            self.n[k] += n
            self.k[k] += other.k[k]
        self.censored += other.censored
        self.total += other.total
        for k, v in other.outcomes.items():
            self.outcomes[k] += v
