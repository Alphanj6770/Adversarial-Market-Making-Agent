"""Toxic-flow estimators (M2.2, M4): Glosten-Milgrom control, two-state pressure filter, ridge-logistic residual model."""
from __future__ import annotations

import math

from .linalg import newton_fit

EPS = 1e-6


def gm_quotes(u: float, pi: float, c: float = 0.0) -> float:
    """Break-even half-width when F = m +- u equally likely and a fraction pi of trades knows which: pi u + c."""
    if u < 0 or not 0 <= pi <= 1:
        raise ValueError("need u >= 0 and 0 <= pi <= 1")
    return pi * u + c


def gm_posterior(pi: float, side: int, prior: float = 0.5) -> float:
    """Pr(F high | one trade on `side`)."""
    hi, lo = (1 + side * pi) / 2, (1 - side * pi) / 2
    return prior * hi / (prior * hi + (1 - prior) * lo)


class PressureFilter:
    """Hidden pressure Z in {-1, +1} with switching rates a (- to +) and b (+ to -) per second. A delivered trade sign
    s has Pr(s | z) = (1 + s z rho)/2. Silence carries no information under this law, only decay towards a/(a+b)."""

    def __init__(self, rho: float, a: float = math.log(2) / 2, b: float = math.log(2) / 2) -> None:
        if not 0 <= rho < 1 or a < 0 or b < 0:
            raise ValueError("need 0 <= rho < 1 and non-negative rates")
        self.rho, self.a, self.b = rho, a, b
        self.reset()

    def reset(self) -> None:
        s = self.a + self.b
        self.p, self.t = (self.a / s if s > 0 else 0.5), None

    def predict(self, t_s: float) -> float:
        """Prior Pr(Z = +1) at time t_s, before any new trade."""
        if self.t is None:
            return self.p
        s = self.a + self.b
        if s == 0:
            return self.p
        m = self.a / s
        return m + (self.p - m) * math.exp(-s * max(0.0, t_s - self.t))

    def update(self, t_s: float, sign: int) -> float:
        p = min(1 - EPS, max(EPS, self.predict(t_s)))
        z = math.log(p / (1 - p)) + sign * (math.log1p(self.rho) - math.log1p(-self.rho))
        self.p, self.t = min(1 - EPS, max(EPS, 1 / (1 + math.exp(-z)))), t_s
        return self.p

    def sign_probability(self, t_s: float, sign: int) -> float:
        """Predictive probability of the next trade's sign (the prequential score used to fit rho)."""
        return (1 + sign * self.rho * (2 * self.predict(t_s) - 1)) / 2


def fit_rho(tapes: list[list[tuple[float, int]]], grid: tuple = (0.0, 0.1, 0.2)) -> tuple[float, dict]:
    """rho with the smallest one-step-ahead sign log loss over (time, sign) tapes."""
    loss = {}
    for rho in grid:
        tot, n = 0.0, 0
        for tape in tapes:
            f = PressureFilter(rho)
            for t, s in tape:
                tot -= math.log(f.sign_probability(t, s))
                f.update(t, s)
                n += 1
        loss[rho] = tot / n if n else float("nan")
    return min(grid, key=lambda r: (loss[r], r)), loss


def fit_scale(xy: list[tuple[float, float]]) -> float:
    """Least-squares displacement u in y = u x through the origin; 0 when x never moves."""
    den = math.fsum(x * x for x, _ in xy)
    return math.fsum(x * y for x, y in xy) / den if den > 0 else 0.0


def softplus(z: float) -> float:
    return max(z, 0.0) + math.log1p(math.exp(-abs(z)))


class LogisticLoss:
    """Pr(negative signed residual | public features), turned into an expected loss with the training class means."""

    def __init__(self, mean: tuple, scale: tuple, beta: tuple, mu1: float, mu0: float) -> None:
        self.mean, self.scale, self.beta, self.mu1, self.mu0 = mean, scale, beta, mu1, mu0

    @classmethod
    def fit(cls, rows: list[tuple[tuple, float]], lam: float = 0.01) -> "LogisticLoss":
        """rows: (features, signed residual e); the label is e < 0."""
        y = [1 if e < 0 else 0 for _, e in rows]
        n, n1 = len(rows), sum(y)
        if n1 == 0 or n1 == n:
            raise ValueError("a residual class is missing: the fit is disabled")
        d = len(rows[0][0])
        mean = tuple(math.fsum(r[0][j] for r in rows) / n for j in range(d))
        scale = tuple(max(1e-6, math.sqrt(math.fsum((r[0][j] - mean[j]) ** 2 for r in rows) / n)) for j in range(d))
        X = [(1.0, *((v - m) / s for v, m, s in zip(r[0], mean, scale))) for r in rows]
        dot = lambda b, x: sum(p * q for p, q in zip(b, x))

        def obj(b):
            return math.fsum(softplus(dot(b, x)) - t * dot(b, x) for x, t in zip(X, y)) / n + lam / 2 * sum(v * v for v in b[1:])

        def gh(b):
            g, H = [0.0] * (d + 1), [[0.0] * (d + 1) for _ in range(d + 1)]
            for x, t in zip(X, y):
                z = dot(b, x)
                p = 1 / (1 + math.exp(-z)) if z > -700 else 0.0
                for i in range(d + 1):
                    g[i] += (p - t) * x[i] / n
                    for j in range(d + 1):
                        H[i][j] += p * (1 - p) * x[i] * x[j] / n
            for i in range(1, d + 1):
                g[i] += lam * b[i]
                H[i][i] += lam
            return g, H

        b = newton_fit(gh, [math.log(n1 / (n - n1))] + [0.0] * d, obj, tol=1e-8)
        mu = lambda c: math.fsum(e for (_, e), t in zip(rows, y) if t == c) / sum(1 for t in y if t == c)
        return cls(mean, scale, tuple(b), mu(1), mu(0))

    def p(self, x: tuple) -> float:
        z = self.beta[0] + sum(b * (v - m) / s for b, v, m, s in zip(self.beta[1:], x, self.mean, self.scale))
        return 1 / (1 + math.exp(-max(-700.0, min(700.0, z))))

    def loss(self, x: tuple) -> float:
        p = self.p(x)
        return max(0.0, -p * self.mu1 - (1 - p) * self.mu0)


def pr_area(pairs: list[tuple[float, int]]) -> float | None:
    """Average precision (area under the precision-recall step curve); ties are handled as one threshold."""
    pos = sum(y for _, y in pairs)
    if not pos:
        return None
    s = sorted(pairs, key=lambda t: -t[0])
    tp = n = i = 0
    area = prev = 0.0
    while i < len(s):
        j = i
        while j < len(s) and s[j][0] == s[i][0]:
            tp += s[j][1]
            n += 1
            j += 1
        rec = tp / pos
        area += (rec - prev) * tp / n
        prev, i = rec, j
    return area
