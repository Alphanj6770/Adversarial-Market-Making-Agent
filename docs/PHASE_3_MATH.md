# Phase 3 mathematics, as implemented

Units: prices and P&L in ticks, quantity in lots, time in seconds. Cash is in integer subticks (100 per tick). `Q` = 10 is the
position limit; the learned action value is written `Q_theta`. The Phase 2 mathematics is in [MATH.md](MATH.md).

## 1. The decision problem

Every 0.25 s the engine does its housekeeping and then may ask for a desired quote. The policy sees `x_i`: 58 bounded features from
delivered events and its own books ([observation.py](../src/aegismm/agent/observation.py)). The market state behind it is hidden
(fundamental, other queues, messages in flight), so this is a POMDP, and treating `x_i` as a state is an approximation. No
convergence or optimality guarantee of Q-learning carries over.

An action is a **desired quote**, not an order. The reduce-only rule, reconciliation, position / credit / message reservations and
recovery run after it, unchanged.

**Eligible decisions only.** When the engine may not quote (paused, stale book, halted, last 3 s) there is no valid observation.
Those intervals are folded into the current transition. A transition spanning `n` intervals is discounted by `gamma^n`.

The reward inside such a transition is a plain sum, not discounted inside the transition: three skipped intervals with rewards 1, 2, 3 and
`gamma = 0.9` give a reward of 6 and a bootstrap factor of 0.729, where a fixed-clock objective would give 1 + 1.8 + 2.43 = 5.23. This is a
deliberate convention (value is discounted between eligible decisions, money is never discounted between them), it keeps the raw
rewards an exact ledger, and every learner of Phases 3 and 4 uses it. The two objectives agree when no interval is skipped, which is the
normal case, or when `gamma = 1`. The last transition has no next value, so its `n` (always reported as 1) does not enter any target.

## 2. Reward

`P_i` = venue cash - initial cash + inventory x last valid midpoint, in integer subticks (a midpoint is a half-tick integer, so this is
exact). The final value is the `local_v2` liquidation score `P`.

    raw_i = P_{i+1} - P_i                                  sum_i raw_i = P            (exact, asserted in tests)
    r_i   = raw_i - lam_I * int (q_u/Q)^2 du - lam_M * messages_i

* The inventory integral is exact: `q` is piecewise constant between venue fills.
* Fees are already in cash and are never subtracted again.
* No two-sided book: the last valid mark is carried, and the change is booked when a mark returns. Before any mark `P` stays 0.
* Hidden fundamental values are never used, and the reward never enters the observation.

Worked example (a test): buy 1 at 999 with mid 1000 and fee 0.1 gives +0.9; mid falls to 997 gives -3.0; sell at 996 gives -1.1.
Sum -3.2, the liquidation result. Counting captured spread alone would have called the first trade a success.

## 3. Catalogue, masks and aliases

Hybrid catalogue (12): withdraw; S2_fee; S2_fee one tick wider / tighter; S3_alpha; S3; S4_joint; S4 bid-only / ask-only; S2_fee
bid-only / ask-only; keep. Direct catalogue (25): {withdraw, keep, join, improve, deeper} for each side.

The *effective* quote voids a side that the reduce-only rule gives no lots, or that needs a new order without capacity. Two actions
with the same effective quote have identical consequences, because the engine reads nothing else. This holds for one-lot quotes without hysteresis (a live order is kept only at its own price);
the catalogue refuses any other engine setting. Only the lowest id is offered, and
`rep` maps every other id to it. "Always S4" therefore means `rep[S4]`, and it reproduces stand-alone S4_joint digest for digest.

## 4. Masked Double DQN

    a* = argmax_{a' legal} Q_theta(x', a')
    y  = r + (1 - terminal) * gamma^n * Q_target(x', a*)
    L  = Huber_1( (Q_theta(x, a) - y) * s )

`s` is the reward scale: 0.1, or 0.02 for gamma = 1. The Huber threshold is therefore 10 (50) ticks. With a 1-tick threshold the
minimizer moves from the conditional mean toward the median, and the rare large adverse-selection losses that decide whether
quoting pays would be discounted. Terminal rows never evaluate their empty mask.

Numeric fixture: r = 0.3, gamma = 0.99, online next = [1, 5, 2], mask = [1, 0, 1], target next = [0.8, 9, 1.6] gives
y = 0.3 + 0.99 x 1.6 = 1.884.

Network 58-64-64-K (7,564 + 18 x 64 = 8,716 weights for K = 12). Adam, learning rate 3e-4 to 3e-5 (cosine), uniform replay of 200,000,
one update per 4 decisions, target sync every 1,000 updates. The exported network is an exponential average of the online weights.

**Held exploration.** An exploratory action is held for a geometric number of decisions (mean 4). To keep a long-run exploratory
share `eps`, a hold starts with probability `eps / (hold (1 - eps) + eps)`.

## 5. Mixtures

`K` independently trained networks give `Q_1..Q_K`.

* Ensemble: argmax of the mean.
* Gate around the incumbent `s` (whatever S4_joint would quote now):
  `D_k(a) = Q_k(a) - Q_k(s)`, `S(a) = mean_k D_k(a) - c * sd_k D_k(a)`; play `argmax S` if it exceeds `m`, otherwise `s`.

`m -> infinity` is S4_joint exactly (tested on digests). `c > 0` penalizes disagreement between replicas, which is a measure of training
noise, not a calibrated confidence level.

## 6. Contextual bandit control

One ridge regression per action on the immediate reward of uniformly random actions, with standardized features and an unpenalized
intercept: `theta_a = (lam I + Z'Z)^-1 Z'(r - mean r)`. It is the linear, gamma = 0 version of the same decision.

## 7. Randomization and the adversary

Randomization multiplies non-zero base parameters by log-uniform factors once per episode, as a pure function of (seed, regime).

The adversary picks one bounded change per 5 s block, for at most 8 of 30 blocks and at most 2 in a row. All base innovations are drawn
before the episode and are never shown to it:

| Change | Transformation of the coming block |
|---|---|
| volatility x1.5 | `F` gains an extra `0.5 sigma sqrt(dt) eps` per step, with the same `eps` |
| informed x1.5 | superpose an independent Poisson stream of rate `0.5 lambda_I` |
| noise x0.6, refresh x0.6 | thin arrivals with independent uniform marks |
| cancels +50 ms | applies to cancels sent during the block |

Superposing and thinning Poisson processes gives exactly the intended rates. An always-neutral controller reproduces the nominal
episode bit for bit. Reading the fundamental past the current block raises an error, so a causality bug cannot pass silently.

Its reward is minus the maker's shaped reward over the block, so *training* is zero-sum between the two. That is not a claim about real
competitors, and alternating best responses need not converge to a minimax point.

## 8. Statistics

* `J = mean(P) - 0.5 max(0, -ES5) - 2 RMS^2 - 0.01 fills`, where RMS is the average of per-episode RMS inventory. Unchanged from Phase 2.
* Contrasts pair policies on identical (regime, seed) markets. The seed-cluster bootstrap resamples whole seeds; the regime-stratified
  bootstrap resamples episodes within a regime. The wider interval governs.
* Training replicas are not extra market samples. Every replica's test result is reported separately.
