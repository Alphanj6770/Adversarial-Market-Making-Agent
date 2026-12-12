"""Restricted empirical games between frozen policies (M8). Both sides trade with outsiders, so the game is general-sum:
the absolute payoff matrix U is the object, and relative payoffs are a derived view."""
from __future__ import annotations

import math


def check(U: dict, names: list[str]) -> None:
    """Every ordered cell including self-play must be measured; a missing cell is an error, never a zero."""
    miss = [(i, j) for i in names for j in names if U.get(i, {}).get(j) is None or not math.isfinite(U[i][j])]
    if miss:
        raise ValueError(f"payoff cells missing: {miss[:5]}")


def relative(U: dict, names: list[str]) -> dict:
    return {i: {j: U[i][j] - U[j][i] for j in names if j != i} for i in names}


def value(U: dict, i: str, mix: dict) -> float:
    return math.fsum(w * U[i][j] for j, w in mix.items())


def regret(U: dict, names: list[str], x: dict) -> float:
    """Gain of the best single deviation against the population x in the symmetric restricted game."""
    check(U, names)
    own = math.fsum(w * value(U, i, x) for i, w in x.items())
    return max(value(U, i, x) for i in names) - own


def fictitious_play(U: dict, names: list[str], steps: int = 5000) -> tuple[dict, float]:
    """Average of best responses, starting from uniform. -> (mixture, its regret). Convergence is not assumed: the
    returned regret says how far the result is from an equilibrium of the SAMPLED game."""
    check(U, names)
    y = {n: 1 / len(names) for n in names}
    for k in range(1, steps + 1):
        best = max(names, key=lambda i: (value(U, i, y), -names.index(i)))
        y = {n: (1 - 1 / (k + 1)) * w + (1 / (k + 1) if n == best else 0.0) for n, w in y.items()}
    return y, regret(U, names, y)


def best_response_cycle(U: dict, names: list[str]) -> list[str]:
    """Follow pure best responses from every start; the longest cycle found ([x] = x is a pure symmetric equilibrium)."""
    check(U, names)
    br = {j: max(names, key=lambda i: (U[i][j], -names.index(i))) for j in names}
    longest: list[str] = []
    for s in names:
        path = [s]
        while br[path[-1]] not in path:
            path.append(br[path[-1]])
        cyc = path[path.index(br[path[-1]]):]
        if len(cyc) > len(longest):
            longest = cyc
    return longest
