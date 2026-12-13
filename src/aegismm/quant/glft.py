"""Finite-inventory market making with exponential fill intensities (M2.3).

Model: dm = sigma dW, fills at rate A exp(-k delta) at distance delta, CARA utility gamma, fee c per fill, inventory in
[-Q, Q], terminal penalty l(q). With theta_q(tau) the certainty-equivalent value of inventory, v = exp(k theta) obeys

    v' = -M v,   v(0) = exp(-k l),   M_qq = alpha q^2,   M_{q,q+-1} = -eta
    alpha = k gamma sigma^2 / 2,   eta = A exp(-k c) (1 + gamma/k)^(-(1 + k/gamma))
    delta*(q -> q+d) = c + ln(1 + gamma/k)/gamma + (ln v_q - ln v_{q+d}) / k

Published: Gueant, Lehalle & Fernandez-Tapia (2013), arXiv:1105.3115, with c = l = 0. The fee term and the audit
corrections below are ours.

Numerics. M has eigenvalues down to about -2 eta, so v GROWS and implicit Euler on M itself keeps v positive only while
2 eta dt < 1. Only ratios of v matter, so we evolve w = exp(-2 eta tau) v, whose matrix B = M + 2 eta I is weakly
diagonally dominant with non-positive off-diagonals: (I + dt B) is an M-matrix for every dt and positivity is
unconditional. `uniformized` is an independent method built from non-negative terms only (no cancellation)."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .linalg import newton_fit, tridiagonal_solve


@dataclass(frozen=True)
class GlftParams:
    sigma2: float                  # ticks^2 / s
    A: float                       # fills / s at distance 0
    k: float                       # 1 / tick
    gamma: float                   # 1 / tick
    Q: int
    c: float = 0.0                 # fee per fill, ticks
    terminal: float = 0.0          # l(q) = terminal * |q|, ticks

    def __post_init__(self) -> None:
        if not all(math.isfinite(x) for x in (self.sigma2, self.A, self.k, self.gamma, self.c, self.terminal)):
            raise ValueError("GLFT parameters must be finite")
        if self.sigma2 < 0 or self.A <= 0 or self.k <= 0 or self.gamma <= 0 or self.terminal < 0:
            raise ValueError("GLFT needs sigma2 >= 0, A > 0, k > 0, gamma > 0, terminal >= 0")
        if type(self.Q) is not int or self.Q < 0:
            raise ValueError("Q must be a non-negative integer")

    @property
    def alpha(self) -> float:
        return self.k * self.gamma * self.sigma2 / 2

    @property
    def eta(self) -> float:
        return self.A * math.exp(-self.k * self.c - (1 + self.k / self.gamma) * math.log1p(self.gamma / self.k))

    @property
    def base(self) -> float:
        """Distance when inventory has no value: c + ln(1 + gamma/k)/gamma -> c + 1/k as gamma -> 0."""
        return self.c + math.log1p(self.gamma / self.k) / self.gamma

    def w0(self) -> list[float]:
        return [math.exp(-self.k * self.terminal * abs(q)) for q in range(-self.Q, self.Q + 1)]


def _bands(p: GlftParams, shift: float) -> tuple[list, list, list]:
    n = 2 * p.Q + 1
    off = [-p.eta] * n
    return off, [p.alpha * q * q + shift for q in range(-p.Q, p.Q + 1)], off


def _rescale(w: list[float], log_scale: float) -> tuple[list[float], float]:
    m = max(w)
    if not (math.isfinite(m) and m > 0) or min(w) <= 0:
        raise ArithmeticError("value vector lost positivity")
    return [x / m for x in w], log_scale + math.log(m)


def implicit_euler(p: GlftParams, tau: float, dt: float) -> list[float]:
    """w(tau) up to a positive factor, by backward Euler on the shifted system."""
    lo, di, up = _bands(p, 2 * p.eta)
    n = max(1, math.ceil(tau / dt - 1e-12))
    h = tau / n
    lo, di, up = [h * x for x in lo], [1 + h * x for x in di], [h * x for x in up]
    w, s = p.w0(), 0.0
    if tau <= 0:
        return w
    for _ in range(n):
        w, s = _rescale(tridiagonal_solve(lo, di, up, w), s)
    return w


def converged(p: GlftParams, tau: float, dt0: float = 0.25, tol: float = 1e-3, max_halvings: int = 10) -> tuple[list, float, int]:
    """Halve the step until no distance moves by more than `tol` ticks. -> (w, step used, halvings)."""
    dt, w = dt0, implicit_euler(p, tau, dt0)
    for i in range(1, max_halvings + 1):
        w2 = implicit_euler(p, tau, dt / 2)
        err = max((abs(a - b) for a, b in zip(_gaps(p, w), _gaps(p, w2))), default=0.0)
        dt, w = dt / 2, w2
        if err < tol:
            return w, dt, i
    raise ArithmeticError("time stepping did not converge")


def _gaps(p: GlftParams, w: list[float]) -> list[float]:
    return [(math.log(w[i]) - math.log(w[i + 1])) / p.k for i in range(len(w) - 1)]


def uniformized(p: GlftParams, tau: float, w: list[float] | None = None, tol: float = 1e-13) -> list[float]:
    """exp(-B tau) w with B = M + 2 eta I through P = I - B/L >= 0: sum_n Poisson(n; L tau) P^n w. Every term is
    non-negative, so there is no cancellation; long horizons are split so that exp(-L tau) does not underflow."""
    w = p.w0() if w is None else list(w)
    if tau <= 0:
        return w
    _, diag, _ = _bands(p, 2 * p.eta)
    L = max(diag) * 1.0000001
    if L <= 0:
        return w
    parts = max(1, math.ceil(L * tau / 200.0))
    x = L * tau / parts
    stay, move = [1 - d / L for d in diag], p.eta / L
    n = len(w)
    for _ in range(parts):
        term, coef = w, math.exp(-x)
        acc = [coef * t for t in term]
        mass, j = coef, 0
        while mass < 1 - tol and j < 20_000:
            j += 1
            term = [stay[i] * term[i] + move * ((term[i - 1] if i else 0.0) + (term[i + 1] if i < n - 1 else 0.0))
                    for i in range(n)]
            coef *= x / j
            mass += coef
            acc = [a + coef * t for a, t in zip(acc, term)]
        w, _ = _rescale(acc, 0.0)
    return w


def distances(p: GlftParams, w: list[float], q: int) -> tuple[float | None, float | None]:
    """(bid distance, ask distance) from the midpoint at inventory q; None where the trade would leave [-Q, Q]."""
    if abs(q) > p.Q:
        raise ValueError("inventory outside the model")
    i = q + p.Q
    here = math.log(w[i])
    bid = None if q == p.Q else p.base + (here - math.log(w[i + 1])) / p.k
    ask = None if q == -p.Q else p.base + (here - math.log(w[i - 1])) / p.k
    return bid, ask


def asymptotic(p: GlftParams, q: int) -> tuple[float, float]:
    """Long-horizon approximation. The square root uses the fee-adjusted rate A exp(-k c): with a fee, writing plain A
    (as docs/design-history/PHASE_4_MATH.md does) understates the inventory slope by exp(k c / 2)."""
    slope = math.sqrt(p.sigma2 * p.gamma / (2 * p.k * p.A * math.exp(-p.k * p.c))
                      * math.exp((1 + p.k / p.gamma) * math.log1p(p.gamma / p.k)))
    return p.base + (0.5 + q) * slope, p.base + (0.5 - q) * slope


def fit_intensity(rows: list[tuple[float, float, int]]) -> tuple[float, float, dict]:
    """Maximum likelihood for lambda(delta) = A exp(-k delta) from exposure: rows are (delta, live seconds, fills).
    Zero-fill exposure is included, which is exactly what a regression on observed fill times leaves out.
    -> (A, k, {standard errors, counts}). Raises ValueError if the data cannot identify a decaying intensity."""
    rows = [(d, e, n) for d, e, n in rows if e > 0]
    if len({d for d, _, _ in rows}) < 2 or sum(n for *_, n in rows) < 2:
        raise ValueError("intensity is not identified: need two distances and some fills")
    tot = sum(e for _, e, _ in rows)

    def obj(b):
        return math.fsum(e * math.exp(b[0] + b[1] * d) - n * (b[0] + b[1] * d) for d, e, n in rows) / tot

    def gh(b):
        g, H = [0.0, 0.0], [[0.0, 0.0], [0.0, 0.0]]
        for d, e, n in rows:
            m = e * math.exp(b[0] + b[1] * d)
            g[0] += (m - n) / tot
            g[1] += (m - n) * d / tot
            H[0][0] += m / tot
            H[0][1] += m * d / tot
            H[1][1] += m * d * d / tot
        H[1][0] = H[0][1]
        return g, H

    N = sum(n for *_, n in rows)
    b = newton_fit(gh, [math.log(N / tot), 0.0], obj)
    if not b[1] < 0:
        raise ValueError("fitted intensity does not decay with distance")
    _, H = gh(b)
    det = (H[0][0] * H[1][1] - H[0][1] ** 2) * tot
    return math.exp(b[0]), -b[1], {"se_logA": math.sqrt(H[1][1] / det), "se_k": math.sqrt(H[0][0] / det), "fills": N,
                                   "exposure_s": tot}
