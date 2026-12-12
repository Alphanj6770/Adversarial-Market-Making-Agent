"""Queue position, competing risks and censoring (M3)."""
from __future__ import annotations

import math

from .linalg import newton_fit


def fifo_trade(ahead: int, ours: int, traded: int) -> tuple[int, int, int]:
    """A trade of `traded` lots reaches a level where `ahead` lots queue before ours. -> (our fill, ahead left, ours left)."""
    if min(ahead, ours, traded) < 0:
        raise ValueError("quantities must be non-negative")
    got = min(ours, max(0, traded - ahead))
    return got, max(0, ahead - traded), ours - got


def cancel_ahead_pmf(ahead: int, external: int, cancelled: int) -> dict[int, float]:
    """Pr(j of the cancelled lots were ahead), cancels uniform without replacement over the external lots."""
    if not (0 <= ahead <= external and 0 <= cancelled <= external):
        raise ValueError("need 0 <= ahead, cancelled <= external")
    tot = math.comb(external, cancelled)
    return {j: math.comb(ahead, j) * math.comb(external - ahead, cancelled - j) / tot
            for j in range(max(0, cancelled - (external - ahead)), min(ahead, cancelled) + 1)}


def fill_probability(lf: float, lc: float, h: float, cancel_at: float | None = None) -> float:
    """Pr(first fill by h) with constant fill and cancel hazards; a known cancel time truncates the window."""
    if min(lf, lc, h) < 0:
        raise ValueError("rates and horizon must be non-negative")
    t = h if cancel_at is None else min(h, max(0.0, cancel_at))
    s = lf + lc
    return 0.0 if s == 0 else lf / s * -math.expm1(-s * t)


def sensitivity_bounds(k: int, n: int, u: int) -> tuple[float, float] | None:
    """Fill-rate bounds when u of n + u windows are unresolved; None when nothing was observed."""
    return None if n + u == 0 else (k / (n + u), (k + u) / (n + u))


def cumulative_incidence(rows: list[tuple[float, str]], grid: list[float], cause: str = "fill") -> list[float]:
    """Aalen-Johansen estimate of Pr(cause by t). rows are (time, event): event is the cause, another event (a competing
    risk) or 'censored'. Censoring removes exposure without counting as 'no fill'."""
    ev = sorted(rows)
    at_risk, surv, cif, i, out = len(ev), 1.0, 0.0, 0, []
    for t in grid:
        while i < len(ev) and ev[i][0] <= t:
            s, d_cause, d_any, gone = ev[i][0], 0, 0, 0
            while i < len(ev) and ev[i][0] == s:
                d_cause += ev[i][1] == cause
                d_any += ev[i][1] != "censored"
                gone += 1
                i += 1
            cif += surv * d_cause / at_risk
            surv *= 1 - d_any / at_risk
            at_risk -= gone
        out.append(cif)
    return out


class HazardModel:
    """First-fill hazard lambda(x) = exp(x . beta) per second, x[0] = 1. Fitted by penalized Poisson likelihood on
    (x, exposure seconds, event): minimize mean(exposure * lambda - event * x.beta) + ridge * |beta without intercept|^2."""

    def __init__(self, names: tuple, mean: tuple, scale: tuple, beta: tuple) -> None:
        self.names, self.mean, self.scale, self.beta = names, mean, scale, beta

    @classmethod
    def fit(cls, names: tuple, rows: list[tuple[tuple, float, int]], ridge: float = 1e-3) -> "HazardModel":
        n, d = len(rows), len(names)
        if n < 10 * (d + 1) or sum(r[2] for r in rows) < 10:
            raise ValueError("not enough exposure to fit a hazard")
        mean = tuple(math.fsum(r[0][j] for r in rows) / n for j in range(d))
        scale = tuple(max(1e-6, math.sqrt(math.fsum((r[0][j] - mean[j]) ** 2 for r in rows) / n)) for j in range(d))
        X = [((1.0, *((v - m) / s for v, m, s in zip(r[0], mean, scale))), r[1], r[2]) for r in rows]

        def lam(b, x):
            return math.exp(max(-30.0, min(30.0, sum(p * q for p, q in zip(b, x)))))

        def obj(b):
            return (math.fsum(e * lam(b, x) - y * sum(p * q for p, q in zip(b, x)) for x, e, y in X) / n
                    + ridge * sum(v * v for v in b[1:]))

        def gh(b):
            g = [0.0] * (d + 1)
            H = [[0.0] * (d + 1) for _ in range(d + 1)]
            for x, e, y in X:
                m = e * lam(b, x)
                r = m - y
                for i, xi in enumerate(x):
                    g[i] += r * xi
                    mi = m * xi
                    row = H[i]
                    for j in range(i + 1):
                        row[j] += mi * x[j]
            g = [v / n + (2 * ridge * b[i] if i else 0.0) for i, v in enumerate(g)]
            for i in range(d + 1):
                for j in range(i + 1):
                    H[i][j] = H[j][i] = H[i][j] / n + (2 * ridge if i == j and i else 0.0)
            return g, H

        ev, ex = sum(r[2] for r in rows), math.fsum(r[1] for r in rows)
        return cls(names, mean, scale, tuple(newton_fit(gh, [math.log(ev / ex)] + [0.0] * d, obj, tol=1e-7)))

    def rate(self, x: tuple) -> float:
        z = self.beta[0] + sum(b * (v - m) / s for b, v, m, s in zip(self.beta[1:], x, self.mean, self.scale))
        return math.exp(max(-30.0, min(30.0, z)))

    def p(self, x: tuple, live_s: float) -> float:
        """Pr(fill) over `live_s` seconds of exposure (window minus the submission delay of a new order)."""
        return -math.expm1(-self.rate(x) * max(0.0, live_s))

    def to_json(self) -> dict:
        return {"names": list(self.names), "mean": list(self.mean), "scale": list(self.scale), "beta": list(self.beta)}
