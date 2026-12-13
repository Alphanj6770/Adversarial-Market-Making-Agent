# Phase 4 mathematical audit

This audits [PHASE_4_MATH.md](design-history/PHASE_4_MATH.md) (sections M1 to M10) before any of it is used in an experiment. I re-derived each result by hand and turned every stated number into an executable check. The checks are in [tests/test_p4_math.py](../tests/test_p4_math.py) and the implementation is in [src/aegismm/quant](../src/aegismm/quant).

**Summary.** All worked numbers in the specification are correct. Two statements needed a correction (A1, A2). Eight statements are correct but need an assumption spelled out.

## Corrections

### A1. The long-run GLFT slope must use the fee-adjusted arrival rate

M2.3 gives the asymptotic slope `√[σ²γ(1+γ/k)^(1+k/γ) / (2kA)]` and, in the same section, a system whose off-diagonal entries are `A·e^(−kc)·(1+γ/k)^(−1−k/γ)`. The fee `c` has to appear in both. Substituting `A → A·e^(−kc)` gives

    slope = √[ σ²γ(1+γ/k)^(1+k/γ) / (2k A e^(−kc)) ]

The formula as written understates the slope by the factor `e^(kc/2)`. It is right only at zero fee, which is the case in the published paper. Check: `test_asymptotic_slope_needs_the_fee_adjusted_rate` compares both with the converged finite-horizon solution.

### A2. Plain implicit Euler can lose positivity

M2.3 asks for implicit Euler on `v' = −Mv`. `M` has negative off-diagonal entries of size η, so its smallest eigenvalue can be negative and `v` then grows. When `2η·Δt > 1` at the start of the grid, `I + ΔtM` is no longer an M-matrix and the solution can turn negative. The distances are logarithms of ratios of `v`, so they then do not exist.

The fix is to solve for `w = e^(−2ηt)v` instead. This adds `2η` to the diagonal, makes the matrix diagonally dominant for every step, and leaves all ratios unchanged. Check: `test_naive_implicit_euler_loses_positivity_and_the_shift_fixes_it`.

For use inside a policy I also implemented uniformization, a convergent series with only positive terms. It agrees with the shifted Euler solution and with a dense matrix exponential (`test_three_solvers_agree`).

## Correct, with an assumption that must be stated

| # | Where | Point |
|---|---|---|
| B1 | M2.2 | The Glosten–Milgrom half-width `πu + c` needs `π` to be the informed share of *trades*. In our simulator the configured share is of *opportunities*. Informed traders abstain when the touch offers them nothing, so the two differ a lot. One debug episode at `π = 0.5` had 148 informed opportunities, 16 submissions and 6 fills against us. |
| B2 | M2.3 | Arrival intensity must be fitted by exposure (`fills − rate × live seconds`). Regressing the log of fill times on distance ignores orders that never filled. `test_intensity_mle_uses_zero_fill_exposure` shows that regression is badly biased on data with known parameters. |
| B3 | M3 | The uniform-cancellation law gives the mean number of cancelled lots ahead, `cK/D`. It is a model. The real share is not identified from displayed depth. We measure the error against venue truth. |
| B4 | M4 | The filter assumes signs are independent given the hidden state and that silence says nothing. If trade signs do not persist, the best persistence parameter is zero and the filter is useless. That is a testable claim, and we test it. |
| B5 | M6 | `(γλ)^n` for a transition of `n` intervals is a modelling choice. We apply `γ^n` for time and `λ` once per transition. |
| B6 | M7 | The quantile loss may be summed or averaged over predicted atoms. The minimizer is the same and only the gradient scale changes. We average, so that the Phase 3 clipping threshold keeps its meaning. |
| B7 | M7 | The promotion statistic ES5 averages the lowest `ceil(0.05n)` results. Fractional expected shortfall weights the last one partially. Both are reported and the gate keeps the old one. |
| B8 | M9 | The sample-size formula gives 80 % power against *zero* at a true effect of 2 ticks. The gate also requires the estimate to be at least 2. At a true effect of exactly 2 that clause passes about half the time. |

## Verified results

| Section | Result | Check |
|---|---|---|
| M1 | `q − U_a ≤ q_true ≤ q + U_b`, capacity and credit bounds | Derived by taking only buys or only sells; enforced by the existing risk gate and its property tests |
| M2.1 | Wealth identity `L = Σe + Σ q ΔF + liquidation cost` | Hand fixture −198.2 / −96.3 / 3.5 and its short, partial, zero-fee, rebate and thin-depth variants in [tests/test_p4_attribution.py](../tests/test_p4_attribution.py). Holds within 1e−7 ticks on every real episode, or the run aborts |
| M2.2 | Posterior `(1+π)/2`; half-width 0.5 at `π=.2, u=2, c=.1` | Closed form and simulation |
| M2.2 | One-lot score 0.09 at `q=2, a=.2, P=.3, g=.8` | Direct |
| M2.3 | Optimal distance `c + ln(1+γ/k)/γ + θ_q − θ_j` | Brute-force maximization; the value vector satisfies the HJB equation; distance 1.0531 at `k=1, γ=.1, c=.1, τ=0` |
| M3 | FIFO transition, `E[j] = cK/D` | Enumeration; value 1 at `K=3, D=6, c=2` |
| M3 | Competing risks: 0.35176 against 0.39347 | Closed form against numerical integration |
| M4 | Filter: .6, .55, .44898 | Direct, and equality with a brute-force Bayes recursion |
| M5 | Joint cost 0.5; separate marginals overstate by 0.4 | Enumeration of the joint law |
| M6 | Penalty 1.03; discount leak 0.1; clipped surrogate 2.4 | Direct |
| M7 | Fractional tail −6.667 against −5 | Both definitions, plus the variational form |
| M7 | Quantile Huber minimizer; KL-worst mean | Numerical minimization; dual against direct search; the limits at radius 0 and at full concentration |
| M8 | Relative payoff is antisymmetric; regret; fictitious play | Small games with known equilibria, and a rock-paper-scissors cycle |
| M9 | N = 196 at SD 10; Holm step-down; exact volume/edge split | Direct |

## Published and independent

| Item | Source |
|---|---|
| Bounded-inventory control with exponential arrivals | Guéant, Lehalle, Fernandez-Tapia, [arXiv:1105.3115](https://arxiv.org/abs/1105.3115). The per-lot fee `c` is our extension |
| Zero-profit quotes under adverse selection | Glosten and Milgrom (1985), in its two-point form |
| Tail optimization | Rockafellar and Uryasev (2000) |
| Quantile-regression DQN, PPO, discrete SAC | [arXiv:1710.10044](https://arxiv.org/abs/1710.10044), [arXiv:1707.06347](https://arxiv.org/abs/1707.06347), [arXiv:1910.07207](https://arxiv.org/abs/1910.07207) |
| Potential-based reward shaping | Ng, Harada and Russell (1999) |
| Competing-risk incidence | Aalen and Johansen (1978) |
| Counterparty attribution, opportunity/submission/execution ledger, public refill proxy, queue tracker, gates | Independent, specific to this exchange |

## Consequences for the implementation

1. The GLFT policy is a **control**. Rounding to ticks, the passive clamp and the 250 ms clock all break its optimality, so it is never described as optimal here.
2. Hazard and intensity models are fitted on live exposure. The existing `FillModel` is kept, because it answers a different question: the chance that a *sent action* fills within the window, rejections included.
3. The filter, the logistic loss model and the residual estimator are alternatives. They are never added together.
4. `ObservationBuilder` clears price history after a feed gap but keeps its slow variance and its decayed fill counts. This is the frozen Phase 3 behaviour. The new tracker and frame stack reset completely.
