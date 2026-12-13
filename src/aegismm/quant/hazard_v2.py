"""Research version of the hazard fit with the CHECK 3 repair (docs/CHECK3_PLAN.md sections 5 and 6). No policy uses it.

Minimize mean(e exp(z) - y z) + r |beta without intercept|^2 with z = x . beta, exposure e in seconds, event y in {0, 1}. The original
clips z to [-30, 30] inside the rate but differentiates the unclipped expression, so objective and gradient disagree outside. Here
the objective is infinite outside the domain |z| <= Z_MAX and the line search rejects such a step: no clipping anywhere."""
from __future__ import annotations

import math

from .linalg import newton_fit
from .queueing import HazardModel

Z_MAX = 30.0


def _z(b, x) -> float:
    return math.fsum(p * q for p, q in zip(b, x))


def objective(b, rows, ridge: float) -> float:
    """rows: (x with leading 1, exposure, event)."""
    t = []
    for x, e, y in rows:
        z = _z(b, x)
        if not abs(z) <= Z_MAX:
            return math.inf
        t.append(e * math.exp(z) - y * z)
    return math.fsum(t) / len(rows) + ridge * math.fsum(v * v for v in b[1:])


def gradient_hessian(b, rows, ridge: float):
    d, n = len(b), len(rows)
    g, H = [0.0] * d, [[0.0] * d for _ in range(d)]
    for x, e, y in rows:
        z = _z(b, x)
        if not abs(z) <= Z_MAX:
            raise ValueError("derivative requested outside the domain of the objective")
        m = e * math.exp(z)
        for i, xi in enumerate(x):
            g[i] += (m - y) * xi
            for j in range(i + 1):
                H[i][j] += m * xi * x[j]
    g = [v / n + (2 * ridge * b[i] if i else 0.0) for i, v in enumerate(g)]
    for i in range(d):
        for j in range(i + 1):
            H[i][j] = H[j][i] = H[i][j] / n + (2 * ridge if i == j and i else 0.0)
    return g, H


def check(names, rows) -> None:
    d = len(names)
    for x, e, y in rows:
        if len(x) != d or not all(math.isfinite(v) for v in x):
            raise ValueError("every feature vector needs one finite number per name")
        if not math.isfinite(e) or e < 0:
            raise ValueError("exposure must be finite and non-negative")
        if y not in (0, 1) or (y and e == 0):
            raise ValueError("an event is 0 or 1 and needs exposure")


def fit(names: tuple, rows: list, ridge: float = 1e-3) -> HazardModel:
    """Same scaling and model class as the original. A window without exposure and event carries no information and is dropped."""
    check(names, rows)
    if not math.isfinite(ridge) or ridge < 0:
        raise ValueError("ridge must be finite and non-negative")
    rows = [r for r in rows if r[1] > 0]
    n, d = len(rows), len(names)
    if n < 10 * (d + 1) or sum(r[2] for r in rows) < 10:
        raise ValueError("not enough exposure to fit a hazard")
    mean = tuple(math.fsum(r[0][j] for r in rows) / n for j in range(d))
    scale = tuple(math.sqrt(math.fsum((r[0][j] - mean[j]) ** 2 for r in rows) / n) for j in range(d))
    if any(s <= 1e-12 for s in scale):
        raise ValueError("a constant feature makes the fit rank deficient")
    X = [((1.0, *((v - m) / s for v, m, s in zip(x, mean, scale))), e, y) for x, e, y in rows]
    start = [math.log(sum(r[2] for r in rows) / math.fsum(r[1] for r in rows))] + [0.0] * d
    beta = newton_fit(lambda b: gradient_hessian(b, X, ridge), start, lambda b: objective(b, X, ridge), tol=1e-7)
    return HazardModel(names, mean, scale, tuple(beta))
