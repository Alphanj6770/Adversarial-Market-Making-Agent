"""Tail risk, quantile losses and KL-robust means (M7)."""
from __future__ import annotations

import math


def fractional_es(xs: list[float], alpha: float) -> float:
    """Mean of the worst alpha mass with fractional weight at the cutoff (negative = loss). The promotion gate keeps the
    older ceil-count statistic `metrics.worst_tail_mean`; the two differ whenever alpha n is not an integer."""
    if not xs or not 0 < alpha <= 1:
        raise ValueError("need data and 0 < alpha <= 1")
    s, m = sorted(xs), alpha * len(xs)
    full = min(len(s), int(math.floor(m + 1e-12)))
    frac = m - full
    tot = math.fsum(s[:full]) + (frac * s[full] if frac > 1e-12 and full < len(s) else 0.0)
    return tot / m


def es_variational(xs: list[float], alpha: float, t: float) -> float:
    """t - E max(t - L, 0)/alpha, whose maximum over t is the fractional ES (Rockafellar-Uryasev)."""
    return t - math.fsum(max(t - x, 0.0) for x in xs) / len(xs) / alpha


def huber(u: float, kappa: float = 1.0) -> float:
    a = abs(u)
    return u * u / 2 if a <= kappa else kappa * (a - kappa / 2)


def quantile_huber(z: list[float], y: list[float], kappa: float = 1.0) -> float:
    """Mean over atoms i (level (i - 1/2)/N) and targets j of |tau_i - 1[y_j < z_i]| Huber(y_j - z_i)/kappa."""
    n = len(z)
    return math.fsum(abs((i + 0.5) / n - (1.0 if yj < zi else 0.0)) * huber(yj - zi, kappa) / kappa
                     for i, zi in enumerate(z) for yj in y) / (n * len(y))


def trajectory_utility(x: float, t: float, beta: float, alpha: float = 0.05) -> float:
    """(1 - beta) L + beta [t - max(t - L, 0)/alpha]: the per-episode target of a CVaR-aware objective."""
    return (1 - beta) * x + beta * (t - max(t - x, 0.0) / alpha)


def kl_worst_mean(p: list[float], m: list[float], eps: float) -> tuple[float, list[float]]:
    """min_w sum w m  subject to  KL(w || p) <= eps. -> (value, weights). w_k is proportional to p_k exp(-m_k / eta)."""
    if len(p) != len(m) or any(x <= 0 for x in p) or abs(math.fsum(p) - 1) > 1e-9 or eps < 0:
        raise ValueError("need matching cells, positive prior mass summing to one and eps >= 0")
    mean = math.fsum(a * b for a, b in zip(p, m))
    lo = min(m)
    mass = math.fsum(a for a, b in zip(p, m) if b == lo)
    if eps == 0 or mass > 1 - 1e-15:
        return mean, list(p)
    if eps >= -math.log(mass) - 1e-15:
        return lo, [a / mass if b == lo else 0.0 for a, b in zip(p, m)]

    def weights(eta):
        e = [math.log(a) - (b - lo) / eta for a, b in zip(p, m)]
        top = max(e)
        z = top + math.log(math.fsum(math.exp(v - top) for v in e))
        return [math.exp(v - z) for v in e]

    def kl(w):
        return math.fsum(a * math.log(a / b) for a, b in zip(w, p) if a > 0)

    a, b = 1e-9 * (1 + max(m) - lo), 1.0 + max(m) - lo
    while kl(weights(b)) > eps:
        b *= 2
    for _ in range(200):                      # KL decreases in eta
        c = (a + b) / 2
        a, b = (c, b) if kl(weights(c)) > eps else (a, c)
    w = weights(b)
    return math.fsum(x * y for x, y in zip(w, m)), w
