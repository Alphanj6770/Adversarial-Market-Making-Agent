"""Numerical fixtures of docs/design-history/PHASE_4_MATH.md and independent checks of its derivations (docs/PHASE_4_MATH_AUDIT.md)."""
import itertools
import math
import random

import pytest

from aegismm.agent.policies import expected_inventory_penalty
from aegismm.evaluation.metrics import holm, worst_tail_mean
from aegismm.quant import games, glft, queueing as qz, tail, toxicity as tox
from aegismm.quant.linalg import cholesky_solve, tridiagonal_solve

APX = pytest.approx


# ---------------------------------------------------------------- M2.2 / M5 inventory penalty
def test_one_lot_score_fixture():
    assert 0.3 * 0.8 - expected_inventory_penalty(0.2, 2, 0.3, 0.0) == APX(0.09)


def _cost(a, q, law):
    return sum(p * a / 2 * ((q + x - y) ** 2 - q * q) for (x, y), p in law.items())


def test_joint_quantity_cost_expansion_and_overcount():
    a, q = 0.2, 2
    assert _cost(a, q, {(2, 1): 1.0}) == APX(0.5)
    sep = a * (q * 2 + 2) + a * (-q * 1 + 0.5)
    assert sep == APX(0.9) and sep - 0.5 == APX(a * 2 * 1)
    r = random.Random(3)
    law = {k: r.random() for k in itertools.product(range(3), range(3))}
    z = sum(law.values())
    law = {k: v / z for k, v in law.items()}
    E = lambda f: sum(p * f(*k) for k, p in law.items())
    closed = a * q * E(lambda x, y: x - y) + a / 2 * (E(lambda x, y: x * x) + E(lambda x, y: y * y) - 2 * E(lambda x, y: x * y))
    assert closed == APX(_cost(a, q, law))
    tailp = lambda j: sum(p for (x, _), p in law.items() if x >= j)
    assert E(lambda x, y: x * x) == APX(sum((2 * j - 1) * tailp(j) for j in (1, 2)))


# ---------------------------------------------------------------- M2.3 GLFT
P = glft.GlftParams(sigma2=0.64, A=1.0, k=0.7, gamma=0.05, Q=5, c=0.1)


def test_hjb_first_order_condition_by_brute_force():
    """max over delta of A exp(-k d)(1 - exp(-g (d - c + th)))/g is at c - th + ln(1+g/k)/g with value A e^{-k d*}/(k+g)."""
    g, k, A, c, th = P.gamma, P.k, P.A, P.c, 0.37
    f = lambda d: A * math.exp(-k * d) * (1 - math.exp(-g * (d - c + th))) / g
    star = P.base - th
    grid = max((f(star + i * 1e-4), i) for i in range(-20000, 20001))
    assert abs(grid[1]) <= 1 and f(star) == APX(A * math.exp(-k * star) / (k + g))


def test_value_vector_solves_the_hjb():
    """theta = ln(v)/k from the solver satisfies theta' = -g s2 q^2/2 + sum_j A e^{-k d*_j}/(k+g) (finite difference)."""
    tau, h = 7.0, 1e-4
    grow = lambda t: [x * math.exp(0) for x in glft.uniformized(P, t)]
    # ratios only: compare differences of theta' between neighbouring inventories
    th = lambda t: [math.log(x) / P.k for x in grow(t)]
    up, dn, w = th(tau + h), th(tau - h), grow(tau)
    d_num = [(a - b) / (2 * h) for a, b in zip(up, dn)]

    def rhs(q):
        b, a = glft.distances(P, w, q)
        return -P.gamma * P.sigma2 * q * q / 2 + sum(P.A * math.exp(-P.k * d) / (P.k + P.gamma) for d in (b, a) if d is not None)
    for q in range(-P.Q, P.Q):
        i = q + P.Q
        assert d_num[i + 1] - d_num[i] == APX(rhs(q + 1) - rhs(q), abs=1e-6)


def _dense_expm(p, tau):
    n = 2 * p.Q + 1
    M = [[-(p.alpha * (i - p.Q) ** 2) if i == j else (p.eta if abs(i - j) == 1 else 0.0) for j in range(n)] for i in range(n)]
    s = 12
    X = [[v * tau / 2 ** s for v in r] for r in M]
    mul = lambda a, b: [[math.fsum(a[i][k] * b[k][j] for k in range(n)) for j in range(n)] for i in range(n)]
    R = T = [[float(i == j) for j in range(n)] for i in range(n)]
    for m in range(1, 14):
        T = [[v / m for v in r] for r in mul(T, X)]
        R = [[a + b for a, b in zip(u, v)] for u, v in zip(R, T)]
    for _ in range(s):
        R = mul(R, R)
    return [math.fsum(a * b for a, b in zip(r, p.w0())) for r in R]


@pytest.mark.parametrize("p", [P, glft.GlftParams(0.64, 2.0, 1.2, 0.01, 4, 0.1, terminal=0.3), glft.GlftParams(2.0, 0.3, 0.5, 0.2, 3)])
def test_three_solvers_agree(p):
    tau = 10.0
    dense, uni = _dense_expm(p, tau), glft.uniformized(p, tau)
    eul, dt, _ = glft.converged(p, tau)
    for q in range(-p.Q, p.Q + 1):
        d, u, e = (glft.distances(p, w, q) for w in (dense, uni, eul))
        for x, y, z in zip(d, u, e):
            assert (x is None) == (y is None) == (z is None)
            if x is not None:
                assert y == APX(x, abs=1e-8) and z == APX(x, abs=3e-3)


def test_naive_implicit_euler_loses_positivity_and_the_shift_fixes_it():
    """The audit correction: backward Euler on M itself inverts I + dt M, which is not an M-matrix when 2 eta dt > 1."""
    p = glft.GlftParams(0.64, 20.0, 0.7, 0.01, 5)
    dt = 0.25
    assert 2 * p.eta * dt > 1
    n = 2 * p.Q + 1
    off = [-dt * p.eta] * n
    naive = tridiagonal_solve(off, [1 + dt * p.alpha * q * q for q in range(-p.Q, p.Q + 1)], off, [1.0] * n)
    assert min(naive) < 0
    assert min(glft.implicit_euler(p, 60.0, dt)) > 0


def test_glft_limits_and_symmetry():
    q0 = glft.GlftParams(0.64, 1.0, 1.0, 0.1, 4, 0.1)
    assert glft.distances(q0, q0.w0(), 0)[0] == APX(1.0531, abs=1e-4)                 # tau = 0 fixture
    w = glft.uniformized(P, 30.0)
    for q in range(-P.Q, P.Q + 1):
        b, a = glft.distances(P, w, q)
        a2, b2 = reversed(glft.distances(P, w, -q))
        assert (b is None) == (a2 is None) and (b is None or b == APX(a2)) and (a is None or a == APX(b2))
    assert glft.distances(P, w, P.Q)[0] is None and glft.distances(P, w, -P.Q)[1] is None
    assert glft.GlftParams(0.64, 1.0, 0.7, 1e-9, 3).base == APX(1 / 0.7, rel=1e-6)
    zero = glft.GlftParams(0.64, 1.0, 0.7, 0.01, 0)
    assert glft.distances(zero, glft.uniformized(zero, 5.0), 0) == (None, None)
    for bad in (dict(gamma=0.0), dict(k=-1.0), dict(A=float("nan")), dict(sigma2=-1.0)):
        with pytest.raises(ValueError):
            glft.GlftParams(**{**dict(sigma2=0.64, A=1.0, k=0.7, gamma=0.01, Q=3), **bad})


def test_asymptotic_slope_needs_the_fee_adjusted_rate():
    """Audit correction: with a fee c the approximation must use A exp(-k c). The exact solution decides."""
    p = glft.GlftParams(sigma2=0.3, A=1.0, k=1.5, gamma=0.02, Q=30, c=0.5)
    w = glft.uniformized(p, 4000.0)
    slope = (glft.distances(p, w, 3)[0] - glft.distances(p, w, -3)[0]) / 6
    right = (glft.asymptotic(p, 3)[0] - glft.asymptotic(p, -3)[0]) / 6
    wrong = right * math.exp(-p.k * p.c / 2)
    assert slope == APX(right, rel=0.02) and abs(slope - wrong) > 0.25 * slope


def test_intensity_mle_uses_zero_fill_exposure():
    r, A, k = random.Random(5), 1.3, 0.8
    rows, naive = [], {}
    for d in (0.5, 1.5, 2.5, 3.5):
        lam, E, N = A * math.exp(-k * d), 0.0, 0
        times = []
        for _ in range(4000):
            t = r.expovariate(lam)
            E += min(t, 1.0)
            N += t < 1.0
            times += [t] if t < 1.0 else []
        rows.append((d, E, N))
        naive[d] = 1 / (sum(times) / len(times))
    Ah, kh, info = glft.fit_intensity(rows)
    assert abs(math.log(Ah / A)) < 4 * info["se_logA"] and abs(kh - k) < 4 * info["se_k"]
    naive_k = math.log(naive[0.5] / naive[3.5]) / 3        # regression on observed fill times only (the reference's method)
    assert naive_k < 0.3                                    # badly biased: fast fills are all it ever sees
    with pytest.raises(ValueError):
        glft.fit_intensity([(1.0, 10.0, 3)])
    with pytest.raises(ValueError):
        glft.fit_intensity([(1.0, 10.0, 1), (2.0, 10.0, 9)])


# ---------------------------------------------------------------- M3
def test_queue_transition_and_cancellation_allocation():
    assert qz.fifo_trade(2, 2, 3) == (1, 0, 1) and qz.fifo_trade(3, 2, 3) == (0, 0, 2) and qz.fifo_trade(0, 2, 9) == (2, 0, 0)
    pmf = qz.cancel_ahead_pmf(3, 6, 2)
    assert sum(pmf.values()) == APX(1) and sum(j * p for j, p in pmf.items()) == APX(1.0)
    cnt = [len(set(c) & {0, 1, 2}) for c in itertools.combinations(range(6), 2)]          # enumeration
    for j, p in pmf.items():
        assert p == APX(cnt.count(j) / len(cnt))


def test_competing_risk_formula_against_integration_and_fixture():
    assert qz.fill_probability(2, 1, 0.25) == APX(0.35176, abs=1e-5) and qz.fill_probability(2, 0, 0.25) == APX(0.39347, abs=1e-5)
    n, h = 200_000, 0.25
    num = math.fsum(math.exp(-3 * (i + 0.5) * h / n) * 2 for i in range(n)) * h / n
    assert num == APX(qz.fill_probability(2, 1, h), abs=1e-9)
    assert qz.fill_probability(0, 0, 1) == 0 and qz.fill_probability(2, 0, 1, cancel_at=0.25) == APX(0.39347, abs=1e-5)
    assert qz.sensitivity_bounds(3, 10, 5) == (0.2, 8 / 15) and qz.sensitivity_bounds(0, 0, 0) is None


def test_cumulative_incidence_does_not_treat_censoring_as_no_fill():
    r = random.Random(1)
    rows = []
    for _ in range(20000):
        f, c, z = r.expovariate(2), r.expovariate(1), r.uniform(0, 0.6)
        t = min(f, c, z)
        rows.append((t, "fill" if t == f else "cancel" if t == c else "censored"))
    est = qz.cumulative_incidence(rows, [0.25, 0.5])
    assert est[0] == APX(qz.fill_probability(2, 1, 0.25), abs=0.015) and est[1] == APX(qz.fill_probability(2, 1, 0.5), abs=0.015)
    naive = sum(1 for t, e in rows if e == "fill" and t <= 0.5) / len(rows)
    assert naive < est[1] - 0.05


def test_hazard_model_recovers_rates():
    r = random.Random(2)
    rows = []
    for _ in range(8000):
        x = (r.uniform(-1, 2), r.uniform(0, 1))
        lam = math.exp(-0.5 - 0.9 * x[0] + 0.4 * x[1])
        t = r.expovariate(lam)
        rows.append((x, min(t, 0.5), int(t < 0.5)))
    m = qz.HazardModel.fit(("d", "z"), rows, ridge=1e-6)
    assert m.rate((1.0, 0.5)) == APX(math.exp(-0.5 - 0.9 + 0.2), rel=0.08)
    assert m.p((1.0, 0.5), 0.0) == 0.0
    with pytest.raises(ValueError):
        qz.HazardModel.fit(("d",), [((1.0,), 1.0, 0)] * 500)


# ---------------------------------------------------------------- M2.2 / M4
def test_glosten_milgrom_fixture_and_posterior_by_simulation():
    assert tox.gm_quotes(2, 0.2, 0.1) == APX(0.5) and tox.gm_quotes(2, 0.0, 0.1) == APX(0.1)
    r, hi, n = random.Random(4), 0, 0
    for _ in range(200_000):
        f = r.choice((-1, 1))
        s = f if r.random() < 0.2 else r.choice((-1, 1))
        if s == 1:
            n += 1
            hi += f == 1
    assert hi / n == APX(tox.gm_posterior(0.2, 1), abs=0.005) and tox.gm_posterior(0.2, -1) == APX(0.4)


def test_pressure_filter_fixture_gap_and_bounds():
    f = tox.PressureFilter(0.2)
    assert f.update(10.0, 1) == APX(0.6)
    assert f.predict(11.0) == APX(0.55)
    assert f.update(11.0, -1) == APX(0.22 / 0.49)
    f.reset()
    assert f.p == 0.5 and f.predict(99.0) == 0.5
    g = tox.PressureFilter(0.9, 0.0, 0.0)
    for i in range(200):
        g.update(i, 1)
    assert g.p == APX(1 - 1e-6) and g.predict(1e6) == g.p              # no decay when both rates are zero
    asym = tox.PressureFilter(0.1, 0.3, 0.1)
    assert asym.p == APX(0.75)
    p, dt = 0.2, 1e-5                                                   # ODE p' = a - (a + b) p
    asym.p, asym.t = p, 0.0
    for _ in range(int(2 / dt)):
        p += dt * (0.3 - 0.4 * p)
    assert asym.predict(2.0) == APX(p, abs=1e-5)


def test_filter_is_the_exact_bayes_recursion():
    """Two-trade posterior by summing over all hidden paths with the exact two-state transition matrix."""
    a, b, rho, dt = 0.4, 0.2, 0.3, 1.5
    s = a + b
    up = a / s * (1 - math.exp(-s * dt))
    T = {(-1, 1): up, (-1, -1): 1 - up, (1, -1): b / s * (1 - math.exp(-s * dt)), (1, 1): 1 - b / s * (1 - math.exp(-s * dt))}
    L = lambda o, z: (1 + o * z * rho) / 2
    prior = {1: a / s, -1: b / s}
    w = {z2: sum(prior[z1] * L(1, z1) * T[z1, z2] * L(-1, z2) for z1 in (-1, 1)) for z2 in (-1, 1)}
    f = tox.PressureFilter(rho, a, b)
    f.update(0.0, 1)
    assert f.update(dt, -1) == APX(w[1] / (w[1] + w[-1]))


def test_fit_rho_and_logistic_loss():
    r = random.Random(8)
    tapes = []
    for _ in range(30):
        z, tape = 1, []
        for i in range(200):
            z = -z if r.random() < 0.02 else z
            tape.append((i * 0.05, 1 if r.random() < (1 + 0.6 * z) / 2 else -1))
        tapes.append(tape)
    assert tox.fit_rho(tapes)[0] == 0.2
    assert tox.fit_rho([[(i * 0.5, r.choice((-1, 1))) for i in range(3000)]])[0] == 0.0
    assert tox.fit_scale([(0.0, 1.0)]) == 0.0 and tox.fit_scale([(1.0, 2.0), (2.0, 4.0)]) == APX(2.0)
    rows = []
    for _ in range(3000):
        x = r.gauss(0, 1)
        neg = r.random() < 1 / (1 + math.exp(-(0.5 + x)))
        rows.append(((x,), -2.0 if neg else 1.0))
    m = tox.LogisticLoss.fit(rows, 1e-6)
    assert m.p((0.0,)) == APX(1 / (1 + math.exp(-0.5)), abs=0.03)
    assert m.loss((3.0,)) > m.loss((0.0,)) >= 0 and m.loss((-9.0,)) == 0.0
    with pytest.raises(ValueError):
        tox.LogisticLoss.fit([((1.0,), 1.0)] * 10)
    assert tox.pr_area([(0.9, 1), (0.8, 1), (0.1, 0)]) == APX(1.0) and tox.pr_area([(0.5, 1), (0.5, 0)]) == APX(0.5)


# ---------------------------------------------------------------- M6 / M7
def test_reward_fixtures():
    assert 2 * 2.0 * (5 / 10) ** 2 + 3 * 0.01 == APX(1.03)
    assert 10 - 0.99 * 10 == APX(0.1)


def test_fractional_es_differs_from_the_promotion_statistic():
    xs = [-10, 0, 5, 9]
    assert tail.fractional_es(xs, 0.375) == APX(-20 / 3) and worst_tail_mean(xs, 0.375)[0] == APX(-5)
    r = random.Random(0)
    ys = [r.gauss(0, 5) for _ in range(137)]
    grid = max(tail.es_variational(ys, 0.05, t) for t in ys)              # the maximum sits at an observation
    assert grid == APX(tail.fractional_es(ys, 0.05))
    assert tail.fractional_es(ys, 1.0) == APX(sum(ys) / len(ys))


def test_quantile_huber_is_minimized_near_the_quantiles():
    r = random.Random(1)
    y = [r.gauss(0, 10) for _ in range(400)]
    z = [sorted(y)[int((i + 0.5) / 5 * 400)] for i in range(5)]
    base = tail.quantile_huber(z, y, 0.01)
    for i in range(5):
        for d in (-3.0, 3.0):
            assert tail.quantile_huber([v + d * (j == i) for j, v in enumerate(z)], y, 0.01) > base


def test_kl_worst_mean_limits_duality_and_feasibility():
    p, m = [0.5, 0.5], [2.0, 8.0]
    assert tail.kl_worst_mean(p, m, 0.0)[0] == APX(5) and tail.kl_worst_mean(p, m, math.log(2))[0] == 2.0
    prev = 5.0
    for eps in (0.05, 0.2, 0.5):
        v, w = tail.kl_worst_mean(p, m, eps)
        assert sum(w) == APX(1) and sum(a * math.log(a / b) for a, b in zip(w, p)) == APX(eps, abs=1e-6)
        dual = max(-e * math.log(sum(a * math.exp(-b / e) for a, b in zip(p, m))) - e * eps for e in (i * 0.01 + 0.2 for i in range(6000)))
        assert v == APX(dual, abs=1e-3) and v < prev
        prev = v
    assert tail.kl_worst_mean([0.3, 0.7], [4.0, 4.0], 0.2)[0] == APX(4.0)
    with pytest.raises(ValueError):
        tail.kl_worst_mean([0.5, 0.6], [1, 2], 0.1)


def test_trajectory_utility_limits():
    assert tail.trajectory_utility(7.0, 1.0, 0.0) == 7.0
    xs = [-10.0, 0.0, 5.0, 9.0]
    t = 0.0
    assert sum(tail.trajectory_utility(x, t, 1.0, 0.375) for x in xs) / 4 == APX(tail.es_variational(xs, 0.375, t))


# ---------------------------------------------------------------- M8 / M9
def test_games():
    names = ["r", "p", "s"]
    rps = {"r": {"r": 5, "p": 4, "s": 6}, "p": {"r": 6, "p": 5, "s": 4}, "s": {"r": 4, "p": 6, "s": 5}}
    mix, reg = games.fictitious_play(rps, names, 20000)
    assert all(v == APX(1 / 3, abs=0.02) for v in mix.values()) and reg < 0.02
    assert len(games.best_response_cycle(rps, names)) == 3
    rel = games.relative(rps, names)
    assert rel["r"]["p"] == -rel["p"]["r"] == -2
    assert games.regret(rps, names, {"r": 1.0}) == APX(1.0)
    dom = {"a": {"a": 3, "b": 9}, "b": {"a": 2, "b": 1}}
    assert games.best_response_cycle(dom, ["a", "b"]) == ["a"]
    with pytest.raises(ValueError):
        games.regret({"a": {"a": 1.0}}, ["a", "b"], {"a": 1.0})


def test_holm_formula_matches_the_specification():
    p = {"a": 0.01, "b": 0.04, "c": 0.03}
    s = sorted(p.values())
    want = [min(1, max((3 - j) * s[j] for j in range(i + 1))) for i in range(3)]
    got = holm(p)
    assert [got[k] for k in sorted(p, key=p.get)] == APX(want)


def test_linear_algebra_rejects_bad_systems():
    assert cholesky_solve([[4.0, 1.0], [1.0, 3.0]], [1.0, 2.0]) == APX([1 / 11, 7 / 11])
    with pytest.raises(ValueError):
        cholesky_solve([[1.0, 2.0], [2.0, 1.0]], [1.0, 1.0])
