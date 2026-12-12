"""The little dense linear algebra the research fits need (Cholesky solve, tridiagonal solve)."""
from __future__ import annotations

import math


def cholesky_solve(A: list[list[float]], b: list[float]) -> list[float]:
    """Solve A x = b for symmetric positive definite A. Raises ValueError when A is not numerically SPD."""
    n = len(b)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = A[i][j] - math.fsum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                if not s > 0.0 or not math.isfinite(s):
                    raise ValueError("matrix is not positive definite")
                L[i][i] = math.sqrt(s)
            else:
                L[i][j] = s / L[j][j]
    y = [0.0] * n
    for i in range(n):
        y[i] = (b[i] - math.fsum(L[i][k] * y[k] for k in range(i))) / L[i][i]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (y[i] - math.fsum(L[k][i] * x[k] for k in range(i + 1, n))) / L[i][i]
    return x


def tridiagonal_solve(lower: list[float], diag: list[float], upper: list[float], rhs: list[float]) -> list[float]:
    """Thomas algorithm. lower[0] and upper[-1] are ignored. Stable for the diagonally dominant systems used here."""
    n = len(diag)
    c, d = [0.0] * n, [0.0] * n
    piv = diag[0]
    if piv == 0.0:
        raise ValueError("zero pivot")
    c[0], d[0] = upper[0] / piv if n > 1 else 0.0, rhs[0] / piv
    for i in range(1, n):
        piv = diag[i] - lower[i] * c[i - 1]
        if piv == 0.0:
            raise ValueError("zero pivot")
        c[i] = upper[i] / piv if i < n - 1 else 0.0
        d[i] = (rhs[i] - lower[i] * d[i - 1]) / piv
    for i in reversed(range(n - 1)):
        d[i] -= c[i] * d[i + 1]
    return d


def newton_fit(grad_hess, beta: list[float], objective, tol: float = 1e-9, max_iter: int = 60) -> list[float]:
    """Damped Newton for a convex objective. grad_hess(beta) -> (g, H). Raises ValueError when it does not converge,
    because an unconverged fit must be rejected, not used."""
    f = objective(beta)
    for _ in range(max_iter):
        g, H = grad_hess(beta)
        if max(abs(v) for v in g) < tol:
            return beta
        step = cholesky_solve(H, g)
        t = 1.0
        while True:
            trial = [b - t * s for b, s in zip(beta, step)]
            ft = objective(trial)
            if math.isfinite(ft) and ft <= f + 1e-15 * max(1.0, abs(f)):
                break
            t *= 0.5
            if t < 1e-8:
                raise ValueError("line search failed")
        beta, f = trial, ft
    g, _ = grad_hess(beta)
    if max(abs(v) for v in g) > 1e-6:
        raise ValueError("Newton iteration did not converge")
    return beta
