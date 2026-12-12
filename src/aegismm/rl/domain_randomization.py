"""Bounded episode-level randomization. Hypotheses about a local simulator, not a model of any real exchange."""
from __future__ import annotations

import math

from ..sim.kernel import RngStreams
from ..sim.scenarios import Perturbation

# multiplicative factors are log-uniform; delays in ms
TRAIN_BOUNDS = {"vol": (0.6, 1.6), "drift": (0.5, 1.5), "noise": (0.5, 2.0), "informed": (0.5, 2.0), "refresh": (0.5, 2.0),
                "size": (0.5, 2.0), "jitter_ms": (0.0, 10.0), "cancel_ms": (0.0, 50.0, 150.0, 300.0)}
# wider than anything seen in training or selection: used only by the final stress evaluation
STRESS_BOUNDS = {"vol": (0.5, 2.0), "drift": (0.5, 2.0), "noise": (0.35, 2.5), "informed": (0.5, 3.0), "refresh": (0.35, 2.5),
                 "size": (0.4, 2.5), "jitter_ms": (0.0, 20.0), "cancel_ms": (0.0, 50.0, 150.0, 300.0, 500.0)}


def sample(seed: int, tag: str, bounds: dict = TRAIN_BOUNDS) -> Perturbation:
    """Pure function of (seed, tag): the same cell gets the same market for every policy."""
    r = RngStreams(seed).get(f"domain/{tag}")
    kw = {n: math.exp(r.uniform(math.log(bounds[n][0]), math.log(bounds[n][1])))
          for n in ("vol", "drift", "noise", "informed", "refresh", "size")}
    return Perturbation(**kw, jitter_ms=r.uniform(*bounds["jitter_ms"]), cancel_ms=r.choice(bounds["cancel_ms"]))
