# CHECK 3 — Score-agnostic competitive market making: mathematical research and implementation brief

**Repository:** [AegisMM / Adversarial-Market-Making-Agent](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent)  
**Reviewed main:** `7ccddba7c3f3c7bd3810c2bd9f7e4b22be838bd2` (CHECK 2)  
**Purpose:** Astra develops and challenges the mathematics and experiment design; Claude implements the approved, independently testable plan; Codex reviews the implementation and evidence.  
**Status:** proposals, not proven performance improvements. No official tournament API or scoring function is available. This is a new research track, not an instruction to replace the validated submission.

## 0. Instructions to Astra

Read the current `main` before planning. In particular inspect `CHECK1_RESULTS.md`, `CHECK2_RESULTS.md`, `check2.md`, `docs/PHASE_4_REPORT.md`, `docs/PHASE_4_EXPERIMENTS.md`, `docs/PHASE_4_LIMITATIONS.md`, `docs/PHASE_3_MATH.md`, `docs/MATH.md`, the actual bundle schemas, simulator, risk gate and tests. Treat this document as a mathematical starting point. Do not assume the proposed design is optimal, or that all suggested files or policy identifiers exist. Resolve contradictions using the source and the stored experimental results. Do not write implementation code at this stage.

The question is **what kind of market maker is robust when the only known tournament fact is that agents compete against each other?** We do not know whether judges use absolute profit, relative profit, win points, tail risk, an aggregate leaderboard, or another metric. We also do not know the market data contract, whether rivals' positions/P&L are public, latency, fees or exact match duration. A candidate must not rely on imagined capabilities or a specific scoring rule.

Produce `docs/CHECK3_PLAN.md` with:

1. A verified map of the current implementation, reusable components, defects and assumptions, anchored to an exact commit.
2. Expanded mathematical derivations for every retained hypothesis, including units, signs, limiting cases, counterexamples and causal information sets.
3. A small set of falsifiable strategy experiments. Prefer a stronger analytical controller before adding a learner. Identify a baseline and one isolated change per experiment.
4. A decision on what is necessary now, what can be deferred, and how to keep the validated S5H fallback unchanged. Provide an explicit no-go rule for each stage.
5. File-level implementation tasks, interfaces, regression tests, fresh seed allocations, resource estimates and evidence/reporting requirements for Claude.
6. An explicit critique of every proposal in this file: accept, revise, reject or defer, with justification. Do not silently carry forward my assumptions.

**Non-negotiable constraints.** No use of hidden fundamental prices, true queue position, rival identities, rival P&L or future events by the deployed agent unless an official contract explicitly exposes the relevant variable. Training-only privileged information must be isolated and separately ablated. Keep the engine and hard independent risk gate. Maintain one-lot actions initially. No network access, runtime retraining, precomputed test answers or policy selection based on final test rows. Do not overwrite, relabel, or reopen the locked Phase 3/4 evidence. The fitted count-table rule is still ambiguous; do not conceal or rename an estimator to circumvent a rule. No CI or `SUBMISSION.md` changes are part of this brief. If the candidate is already frozen, all strategy work remains research-only until changes are authorized.

## 1. Verified starting point and diagnosis

Source: `CHECK2_RESULTS.md`, `docs/PHASE_4_REPORT.md`, `configs/research-phase4.toml`, `src/aegismm/agent/research.py`, `src/aegismm/quant/queueing.py` at the reviewed state. The following are repository-reported synthetic-market results, not independently reproduced here.

| Policy | Competitive mean own P&L (ticks) | Mean points | P&L rank | Points rank |
|---|---:|---:|---:|---:|
| c4_quantile | 113.5 | 0.565 | 1 | 2 |
| S4_tuned | 102.2 | 0.465 | 2 | 6 |
| S7 | 101.0 | 0.484 | 3 | 4 |
| S6R | 100.1 | 0.477 | 4 | 5 |
| S5H | 97.0 | 0.433 | 5 | 9 |
| Improver | 66.8 | 0.625 | 7 | 1 |

Only six of the nine ranked policies are listed here. The ranking is descriptive on an already examined opponent panel. S5H stays selected under the original promotion rule. The data do not authorize replacing it with c4.

- S5H takes about 40% of points against `tight` but earns a mean margin of +55 ticks. Trend: about 97% of points; thin: 18%; queue pressure: 8%. The latter two regimes have margins around -60 ticks. This suggests execution opportunity starvation or allocation problems, not simply a lack of predictive power.
- Phase 4 validation B: c4's randomized mean 101.4 versus S5H 94.0; ES5 -39.2 versus -26.9; J 73.5 versus 73.4. c4 misses the original tail gate. Its advantage is concentrated in trend (+44 ticks), and it loses in thin (-11.6 ticks). CHECK 2 shows the tail has smaller average peak and RMS position, not larger: 4.4 versus 4.6 peak lots, 1.78 versus 1.91 RMS. Fundamental revaluation -35.7 versus +29.7 ticks, execution edge -0.6 versus +81.1 ticks. This does not establish a causal mechanism or rule out conditional inventory risk.
- Frozen-rival training, extra queue/replenishment features, history stacking, privileged potential shaping, PPO/SAC at the tested budget, GLFT, hazard replacement, logistic loss and two-lot feasibility did not show the desired improvements. Do not repeat them unchanged. Better S4 child parameters produced more benefit than most changes to the learner. The queue tracker improved mean queue estimation error (0.28 versus 2.49 lots in its test), but prediction accuracy alone did not translate into P&L. `CompetitionTracker` remains unaudited by CHECK 2.
- S5H has 58 inputs, 12 actions and five exported Double DQN networks. It is a catalogue supervisor around analytical quoting, not an end-to-end unrestricted trading network. Offline PyTorch training; pure Python inference. S5H is reported to execute in about 16.5 seconds on a fresh local clone; p99 decision latency about 0.34 ms. Do not trade this deployment simplicity for speculative improvements.
- Current local reference configuration: one synthetic instrument, integer prices in ticks and lot quantities, 100 subticks per tick, maker fee 0.1 tick/lot, taker fee 0.2; hard Q=10 lots, decisions every 250 ms, 150-second research session; nominal submit/cancel 2 ms, book/trade 5 ms, ack 3 ms, fill 6 ms. These are simulator assumptions, NOT Yubi specifications.

**Astra prompts:** Decompose losses by regime, seat, opponent, quote-side, fill count, conditional edge, queue time, cancellations, and inventory revaluation. Use published rows only for diagnosis. Which observations distinguish bad execution opportunity from bad selection among fills? Which conclusions are not identifiable without new controlled interventions? Quantify the contribution of each before proposing a change.

## 2. Information, units, and the economic objective

Let t be local decision time in seconds, T session cutoff, H decision/exposure horizon, S integer subticks per tick, m_t observed midpoint in ticks, p_d price in ticks, d=+1 for bid/buy and d=-1 for ask/sell. q_t is signed inventory in lots; C_t is cash in tick-lot value (convert exact integer subtick cash only at the analytics boundary). V_t has units ticks²/s. Fees f_m, f_t are ticks per lot. F_t denotes the simulator's hidden fundamental, not a deployable feature. Let I_t be the sigma-field generated by **delivered** public messages, confirmed private messages, previous actions, local clock and permitted venue contract. A policy must be I_t-measurable. Explicitly separate source/venue timestamps from reception timestamps.

For one lot executed at p, mark-to-market wealth W=C+qm has instantaneous increment at a fixed mark:

```
ΔC = -d p - f_m
Δq = d
ΔW = d(m-p) - f_m
```

Across a subsequent mark change, wealth also changes by q_new Δm. Summing fills and holding intervals, with a consistent event ordering, gives exactly the cash and inventory valuation identity. End wealth uses the actual local scoring liquidation procedure (walk the final cloned book, apply fees and residual stress price), not a hidden-F mark or mid-only mark. Keep raw cash integer arithmetic unchanged. If terminal mark cannot be established with nonzero residual, the result is invalid, not zero profit.

For any proposed action a at t, define a random execution indicator B_d(a) in {0,1} for the one-lot side d. The key conditional expected edge is

```
P_d(a) = Pr(B_d(a)=1 | I_t, do(a))
μ_d(a) = E[d (m_{t+H*}-p_d) - f_m | I_t, do(a), B_d(a)=1]
E[B_d μ_d realized] = P_d μ_d
```

Here H* must be a clearly defined common future mark horizon or post-fill horizon; the two are not interchangeable. With endogenous actions the notation `do(a)` is a target estimand, not something identified automatically by historical correlations. Action randomization with known support can help estimate it. The conditioning on a fill is essential: a fill selects a different distribution of price moves than an unconditional forecast.

If one writes α=E[m_{t+H*}-m_t | I_t] and a signed selection residual

```
ℓ_d(a) = -E[d ((m_{t+H*}-m_t)-α) | I_t, do(a), B_d(a)=1]
μ_d(a) = d(m_t+α-p_d) - f_m - ℓ_d(a).
```

The exact identity allows negative ℓ (beneficial selection); clipping to nonnegative values is an intentional conservative approximation, not an equality. The present loss estimator uses decayed residuals and a cap. If a new conditional markout model directly predicts μ, do not subtract ℓ or add α a second time. If the model predicts gross conditional price movement, subtract fee once. If fees or actions change, preserve units and label definition.

**Astra prompts:** Verify all tick/subtick/lot conventions against `domain.py`, `scoring.py`, `features.py`, `attribution.py`. Derive the exact wealth decomposition with partial fills even though the new controller is one lot. Explain why selecting quotes on unconditional forecast error, classifier accuracy or fill-rate alone can reduce actual profit. Define target horizon and how an action spanning an unknown fill time will be labelled.

## 3. Re-derive the analytical baseline and build the strongest simple controller

### 3.1 Avellaneda–Stoikov as a control, not as the venue model

Under an arithmetic diffusion dm=σ dB, CARA utility -exp(-γW), independent Poisson fills of intensity A exp(-kδ) and symmetric fees ignored for the classical derivation, the reservation price is approximately

```
r = m - γ V τ q
h = (γ V τ)/2 + log(1+γ/k)/γ
bid = r-h; ask = r+h
```

where τ is remaining risk horizon (capped in implementation), γ has reciprocal wealth units in the normalized one-lot setting, k inverse ticks, A fills/s. The log term follows by maximizing the exponential-intensity utility gain: set derivative of exp(-kδ)(1-exp(-γδ)) to zero, giving exp(-γδ)=k/(k+γ). The log term tends to 1/k as γ→0. Derive the inventory correction separately via the Gaussian certainty equivalent: a fixed q earns normally distributed change of variance q²Vτ, so its risk cost is γq²Vτ/2. The difference between adjacent q states is γVτ(dq+1/2). Fee, discrete ticks, finite inventory, queue, cancellation latency, price bounds and asymmetric information change the optimum; this is why S4's enumeration is a stronger local benchmark. Derive the exact discrete objective rather than calling A–S optimal in this simulator.

### 3.2 S4 and joint fills

For independent decisions about bid and ask, use a **joint** action a=(a_b,a_a), with each side in {withdraw, keep, join, improve, deeper}. Current S4 already enumerates these choices; do not advertise enumeration itself as novel. Denote P_b, P_a, P_ba=Pr(B_b=B_a=1). For R(q)=κq²/2, κ=γVτ,

```
Δq = B_b - B_a
E[Δq] = P_b-P_a
E[(Δq)^2] = P_b+P_a-2P_ba
E[R(q+Δq)-R(q)] = κ [q(P_b-P_a)+(P_b+P_a-2P_ba)/2]
G(a) = P_b μ_b + P_a μ_a - E[ΔR] - C(a)
```

Joint probability must lie between max(0,P_b+P_a-1) and min(P_b,P_a). The lower Fréchet bound yields the largest quadratic risk term, holding the marginals fixed. Independence P_ba=P_b P_a is a control, not guaranteed. Phase 4 reported negligible effect of the joint correction under its distribution; do not spend a large study on it absent a reason. For nonlinear R, enumerate four states with probabilities 1-P_b-P_a+P_ba, P_b-P_ba, P_a-P_ba, P_ba. Use the exact expected increment, not the cost at expected inventory (Jensen's inequality). The simultaneous-fill case returns q to its initial value, but interim risk, cash and order lifecycle still matter.

### 3.3 Competition-aware improvement threshold

Suppose a currently resting buy is at p, conditional net edge e>0 and fill probability P_K. Improving by one tick sacrifices one tick of gross edge for a one-lot buy, holding the conditional future value fixed. An analogous ask improves by lowering its price. Let P_I be improvement fill probability and ΔC the incremental costs, including actual latency exposure and lost option value only if not already incorporated into P and continuation. Then improve if

```
P_I(e-1) - P_K e > ΔC + ΔE[risk] + adjustment for different conditional markout.
```

If e>1, no extra cost and unchanged risk/markout, threshold P_I/P_K > e/(e-1) for P_K>0. Example e=2, P_K=.30, P_I=.65 gives expected edges .60 and .65 ticks: the margin is only .05 ticks, so a small adverse-selection increase reverses the preference. If e≤1, improving is not justified by standalone expected spread under these assumptions, though inventory reduction or future value can still make it beneficial. If P_K=0 use the original difference, never divide by zero.

The competitive improvement must be feasible after actual cancellation/submission, tick rounding, post-only check, remaining credit, unresolved fills and rate limits. Never cross, quote against oneself, or layer orders beyond existing risk reservations. Let the hard gate remain independent of the scoring formula.

**Astra prompts:** Derive the true candidate score under the current lifecycle; compare `S4_tuned`, `S4Variant`, `Improver`, `RefillResponder`. Which features of their behaviour are genuinely new? Propose one simple adaptive price-improvement rule and one fully probabilistic controller, both without RL, with parameter sensitivity and analytic toy cases. Specify all cases in which withdraw or keep should win. Do not invent a queue penalty that charges a cost already reflected in P_fill.

## 4. FIFO queue position, uncertainty, and the value of waiting

### 4.1 Queue state and causal reconstruction

At price p let A be external lots in front of our one-lot resting order, B behind, and D=A+B external displayed depth. A newly arriving order joins after all orders already present. A trade of v lots at that level removes front volume first, so with our order still live,

```
fill = min(1,max(0,v-A))
A_next = max(0,A-v)
```

A cancellation of c external lots has an unknown allocation. Under uniform cancellation over external lots, the number J of cancellations in front is hypergeometric:

```
Pr(J=j) = choose(A,j) choose(D-A,c-j) / choose(D,c)
E[J] = c A/D
Var(J) = c(A/D)(1-A/D)(D-c)/(D-1)     for D>1
```

For D=0 only c=0 is feasible; for D=1 the feasible outcome is deterministic. New same-price orders behind us do not increase A for a confirmed resting order. With only aggregate book deltas the net change cannot distinguish simultaneous arrival/cancellation or tell where cancellation occurred; use a bounded interval or distribution, not falsely exact reconstruction. Trade feeds can arrive before/after corresponding book update; do not consume the same trade twice. Own acknowledgements and fills can lag public messages, so avoid subtracting unconfirmed own size as if known. When price leaves visible depth, or a sequence gap occurs, invalidate or broaden the estimate; reappearance is not proof of original queue priority.

The existing `quant/queueing.py` has FIFO, hypergeometric and competing-risk utilities; `agent/competition.py` has a public tracker. Reuse rather than reimplement unless correctness requires revision. `agent/research.py:queue_ahead` already uses estimated ahead for kept orders and displayed size for new orders. Audit `others_best`: if all visible levels on a side are own-only or ambiguous, returning the displayed touch may still treat own price as external. Distinguish unknown external touch from proven absence; do not force improvement against self. This is a potential edge case, not a reproduced deployment defect.

### 4.2 First-fill probability from a simple queue model

With no cancellations, no queue additions in front, unit-sized aggressive events N~Poisson(λH), and A known integer lots ahead, a one-lot order fills iff N≥A+1:

```
P_fill(A,H) = 1 - exp(-λH) Σ_{j=0}^{A} (λH)^j/j!
```

For A=0, this reduces to 1-exp(-λH). For H→0 or λ→0, it tends to zero. With uncertain A, average the survival probability over its posterior, not simply substitute E[A]. Use stable Poisson survival or recurrence in production if needed. This model is deliberately limited: market orders can be multi-lot, prices move, orders cancel, and fill arrivals are state-dependent. Extend by a compound Poisson volume model or a finite-state birth/death process only if validation justifies it.

For an illustrative finite Markov queue with states A=0,...,M and absorbing fill state, let transient generator Q have transitions from i to i-1 at effective depletion rate μ_i (trade or ahead cancellation) for i>0, from i=0 to fill at actual aggressive trade rate, and optional competing removal state. Cancellations at front when A=0 cannot fill our order. With initial row distribution ν, survival across all nonterminal states is ν exp(QH) 1 if fill is the only absorbing event. If cancel/price removal is another absorbing event, use cumulative incidence rather than 1-survival to isolate fills. Solve small systems using uniformization or recurrence; benchmark inference cost. Do not use a precomputed policy table or a grid of answers to tournament inputs.

### 4.3 Waiting value and execution friction

A quote has a continuation value from queue priority. A principled one-step approximation is

```
G(a) = E[immediate execution edge - ΔR - explicit message fees
         + V_cont(s_next,a) | I_t,do(a)] - V_cont(s_t)
```

Here V_cont is incremental **future** opportunity after H, not immediate probability already used. An economical baseline sets continuation to zero and compares P_K and P_I over the same wall-clock horizon. Next, estimate continuation value using the probability of a future favorable fill given the queue that survives and a short horizon H2. Do not assume an independent probability if the event of surviving H selects the queue distribution. For cancel/replace, model the transition sequence: old order remains executable until cancel acknowledged or otherwise reconciled; replacement may be sent only as allowed by the engine; new order starts behind others. A rough delay loss can be expressed as the difference in expected edge over full vs effective exposure, but **not charged twice** if probability already includes delay. Explicit message penalties should reflect measured rate budget, not arbitrary repeated taxes.

**Astra prompts:** Audit C27 with deterministic event transcripts and a reference tracker from venue truth used solely as test oracle. Cover trade-before-book, book-before-trade, delayed fills, multiple same-time events, queue reset, own cancellation, crossing, empty depth, partial fills, lost/duplicated reports, same-price replenish, and depth reappearance. Compare a point estimate versus conservative uncertainty intervals. Prove monotonicity in queue-ahead and horizon under the simple model; explain violations possible in empirical data. Choose a computationally light continuation-value approximation and ablate it against just better P_fill. Measure prediction calibration AND strategy P&L on fresh data.

## 5. Fill probability: fitted functions, competing risks, and execution distribution shift

### 5.1 Current estimator and eligibility

Current hierarchy: for side pooled successes k_s of n_s exposures, distance/keep pool k_d,n_d, bucket k_b,n_b, prior a>0:

```
p_s = (k_s+0.5)/(n_s+1)
p_d = (k_d+a p_s)/(n_d+a)
p_b = (k_b+a p_d)/(n_b+a)
```

This is smoothed empirical estimation from training exposures, not hardcoded trading decisions. Nevertheless the assignment bans lookup tables ambiguously, and the current model is a binned statistical estimator with runtime memoization. Eligibility cannot be determined without the coordinator. Preserve it as the incumbent; don't assume it is permitted or prohibited. A functional parametric estimator is a research option that avoids binned counts but still needs independent validation and rule clarification.

### 5.2 Regularized logistic or complementary log-log model

Let x(s,a) be observable continuous features including signed distance to external touch, log(1+queue ahead), keep/new, age, spread, short/long volatility, flow into side, replenishment, latency estimates and validity flags. All fit scaling from training only. Use no hidden or opponent-private fields. A simple fixed-horizon classifier is p=σ(βᵀx). For known randomized actions with complete binary labels y, minimize

```
L(β) = (1/n) Σ_i [softplus(βᵀx_i)-y_i βᵀx_i] + (λ/2)||β_nonintercept||²
∇L = Xᵀ(p-y)/n + λDβ
H = Xᵀ diag(p_i(1-p_i)) X/n + λD
```

D has zero for intercept. Stable softplus avoids overflow; Newton with line search or L-BFGS is offline only. A hazard parameterization λ_f(x)=exp(βᵀx) and p=1-exp(-H_eff λ_f) gives complementary log-log with log(H_eff) offset. This naturally accommodates differing available exposure. Features should not include realized future holding time or label-dependent quantities. If one wants monotonicity in queue distance or ahead, sign constraints in an appropriately oriented feature basis can encode it; verify if interactions violate monotonicity and allow data-driven alternatives. Do not impose monotonicity of marginal empirical fill rate across heterogeneous regimes without conditioning.

For time-varying fill and cancel/reject hazards λ_f(u), λ_c(u), under a specified competing-risk process

```
S(u)=exp(-∫_0^u [λ_f(v)+λ_c(v)] dv)
P_fill(H)=∫_0^H S(u) λ_f(u) du
```

For constant rates this is λ_f/(λ_f+λ_c) [1-exp(-(λ_f+λ_c)H)]. If both zero, define p=0. Deterministic planned cancellation at t_c truncates H; censoring due to lost observation is not a competing economic event. A decision to cancel because a quote looks toxic is informative, so treating it as independent censoring can bias estimated hypothetical keep probability. Define the target (actual probability under chosen action, or counterfactual probability if kept). Keep these targets separate. Estimate competing risks with the existing Aalen–Johansen utility on appropriately observed events, or action-conditioned hazard likelihood:

```
L_f(β) = (1/n) Σ_i [e_i exp(x_iᵀβ) - y_i x_iᵀβ] + λ||β_nonintercept||²
```

where e_i exposure seconds, y_i first-fill event indicator. If using piecewise time-varying covariates, sum the integrated hazard over intervals. At fixed covariates gradient contribution is (e_i λ_i-y_i)x_i; Hessian e_i λ_i x_ix_iᵀ. Audit existing hazard implementation: it clips exponent argument to [-30,30] but uses the unclipped linear predictor in the event term and standard unclipped derivatives. Outside clip region, these derivatives need not match the objective. Test finite differences near and beyond clip limits; prefer bounded optimization, stable exact likelihood in a safe domain, or a mathematically consistent capped objective. This is a source-derived numerical concern, not evidence of wrong published weights.

### 5.3 Identification and deployment

Fit probe exposures with logged action probabilities. For target policy π and behaviour b, importance ratio π(a|x)/b(a|x) is valid only where b>0, with known probabilities and no hidden confounding in the logging mechanism. Sequential off-policy evaluation needs stronger support and products of ratios with potentially huge variance; exact simulator rollouts are preferred. Report Brier/log loss, reliability, calibration by side/distance/keep/rival/regime, coverage and on-policy realized P&L. A more accurate hazard can still choose worse trades because calibration near the decision boundary and conditional edge matter more than overall predictive accuracy. Phase 4 already showed this failure; specify how the new model differs (short decision horizon, joint conditional value, on-policy recalibration, or uncertainty). Compare frozen coefficients to counts and quantify latency and worst-case output. No full model fitting during live evaluation; at most causal low-dimensional adaptation with explicit validation.

**Astra prompts:** Decide whether to reuse `HazardModel`, fit fixed-window logistic regression or use queue survival. Derive gradients including penalties and exact label formation. Specify the smallest defensible feature set, test out-of-support actions and calibration drift, and build one research-only analytic policy with model inputs explicitly visible. If rules disallow all binned counts, formulate a standalone fallback that never relies on the table, and specify training/revalidation required; do not change S5H in place.

## 6. Adverse selection: predict economic loss conditional on actions

### 6.1 Bayesian benchmark and directional signs

A useful toy benchmark is a two-value market F=m±Δ, equal prior, informed taker fraction η and noise takers buying/selling with equal probability. Informed buys occur only in high state, informed sells only in low state (assume a trade occurs and these conditional rules hold). Then

```
Pr(buy | high) = η + (1-η)/2 = (1+η)/2
Pr(buy | low) = (1-η)/2
Pr(high | buy) = (1+η)/2
E[F | buy] = m + ηΔ
E[F | sell] = m - ηΔ
```

A competitive zero-profit ask is m+ηΔ and bid m-ηΔ before fees, giving spread 2ηΔ. The maker is adversely selected when it sells just before a rise (d=-1) or buys just before a fall (d=+1). This is Glosten–Milgrom-style intuition under explicit stylized assumptions, not a realistic label for Yubi or a proof that the real adverse-selection cost is symmetric. Unknown arrival shares and endogenous participation invalidate direct substitution of a hidden simulation fraction.

Use past delivered trades to estimate directional pressure, not to identify an informed trader. A causal discounted signed-volume statistic can be written

```
I_t = [Σ_{i:recv_i≤t} e^{-(t-recv_i)/h} u_i v_i] /
      [v_prior + Σ_{i:recv_i≤t} e^{-(t-recv_i)/h} v_i]
```

where u_i is the aggressive trade sign (buy +1) and v_i lots. The maker side likely to fill from an aggressive buy is the ask d=-1. For venue-time decay, use only delivered timestamps and handle delay explicitly; never use future deliveries. A one-step forecast from a two-state latent pressure HMM has predicted state vector π^-_t=π_{t-1}P(Δt), updated π_t(j) proportional to likelihood of delivered observations under state j times π^-_t(j). Fit transition and observation parameters on training only. Phase 4's two-state filter did not beat a constant in toxicity classification; no repeat without a new economically testable target.

### 6.2 Two-part model for adverse edge

Given quote a, let z=(s,a) and y=d(m_future-p)-f_m be realized one-lot net markout, measured at a predefined horizon. Estimate P_fill(z) and μ(z)=E[y|fill,z]. A simple loss model separates event probability from severity:

```
P_neg(z) = σ(θᵀz)
L_neg(z) = E[-y | y<0,fill,z] ≥ 0
G_pos(z) = E[y | y≥0,fill,z] ≥ 0
μ(z) = (1-P_neg) G_pos - P_neg L_neg
G_fill(z) = P_fill(z) μ(z)
```

The mean conditional net edge is the quantity required by the optimizer. Predict negative-tail severity separately if using a downside constraint. Another option is a direct regression on the observed action reward with zero for no fill, i.e. Y=1_fill y. This estimates expected edge directly and may be less data-efficient for sparse fills; compare with the two-part approach under matched support. Avoid treating unobserved marks as zeros. Use only genuinely mature labels from delivered events. No hidden F in policy features; use F for evaluation attribution only.

If model predictions are uncertain, use conservative bounds: for positive conditional μ, P_low μ_low can bound expected edge; for negative μ, P_high μ_low is the adverse corner. In general optimize over a coherent joint uncertainty set rather than blindly multiply two lower confidence bounds, since a low P can actually reduce a negative expected return. Estimate uncertainty from independent seed clusters or model ensembles, report coverage, and do not call an ensemble spread a calibrated confidence interval.

**Astra prompts:** Compare unconditional alpha, conditional residual, direct conditional edge, and expected edge regression. Which horizon is appropriate under thin markets versus trend? Derive signed markout labels with one unit test per side. Explain why Brier .245 versus constant .247 is weak evidence and quantify the economic value of forecast improvements at the actual quoting margin. Propose stress tests where informed attempts replace noise at fixed total attempt intensity, and another where toxic flow is added rather than replacing noise; distinguish selection cost from missing volume. Make no claim that toxicity detection improves until fresh on-policy evidence supports it.

## 7. Liquidity- and volatility-sensitive inventory risk: target the mechanism, not a smaller hard cap

CHECK 2 rejects the simple cap idea on observational evidence: bad c4 episodes have lower average inventory, yet much worse valuation and edge. A smaller Q may discard profitable trades and still lose in thin markets. Retain Q=10 as hard venue constraint in the local benchmark, with one-lot quotes and exposure reservations. Investigate **conditional** risk cost and exit liquidity, not a global cap. Do not infer that conditional risk is proven merely because q²V is mathematically plausible.

### 7.1 Diffusion and directional uncertainty

For fixed q over H, dW=q dm and dm=μ dt+σ dB. Then E[dW]=qμdt and Var(dW)=q²Vdt. Over a predictable inventory process under square-integrable diffusion assumptions the martingale component has variance E[∫q_t²V_t dt] by Itô isometry. This excludes jumps, endogenous price effects and drift covariance. With jump intensity λ_J and independent zero-mean jump size J, the instantaneous quadratic variation has an extra λ_J E[J²]. Estimate a separate jump stress scenario rather than silently trusting a diffusion estimate for all tails.

A conditional certainty equivalent with Gaussian change is

```
CE(q) = q μ H - γ q² V H/2
R_vol(q) = γ q² V H/2
```

This is the fixed-position approximation, not a complete stochastic-control value. When a forecast already enters the execution edge, be explicit about the horizon and avoid double-counting directional drift in inventory value. The full risk cost can use an expected future holding time H_hold that depends on inventory, liquidity and time left. A model of flattening time is optional, not an excuse to fit an arbitrary multiplier.

### 7.2 Exit book and asymmetric liquidity

For long q>0, liquidation consumes bids; for q<0, asks. Given visible opposite-side levels (p_i,D_i) in best-to-worst order and midpoint m, define the mechanical liquidation cost

```
x_i(q) = min(D_i, max(0, |q|-Σ_{j<i} D_j))
L_book(q) = Σ_i x_i(q) [sign(q)(m-p_i)+f_t] + residual_stress(q)
```

For a short, sign(q)=-1 and p_i ask, so cost is p_i-m+f_t. Exclude confirmed own quotes; ambiguous own volume reduces confidence. If visible levels do not cover inventory, residual cost must be an explicit conservative approximation or invalid condition. Do not treat current displayed book as guaranteed future exit liquidity. A smooth proxy, separate for sign of q, could be

```
R_t(q) = κ_t q²/2 + λ_ℓ q²/(D_exit(sign(q))+ε)
κ_t = γ V_t H_hold
R_t(0)=0
```

Depth measured in lots, ε positive lot floor, λ_ℓ chosen in tick-compatible units. The penalty increases as exit-side depth falls; bound it to avoid singular or runaway widening. For q crossing zero, evaluate both sign-dependent costs exactly. Compare against the mechanically calculated L_book and a simpler spread/volatility gate. Do not add full L_book at every step as a fee; instead use difference in a risk/continuation value, and final liquidation costs remain charged once at scoring.

For one-lot pair a, compute E[ΔR_t] with four-state joint fill probabilities from section 3. If risk is convex, inventory-reducing trades can have negative risk increment (a benefit) even with small or negative immediate spread. For asymmetric R, the two sides need not be symmetric. Preserve credit, rate, terminal reduce-only and all exposure bounds separately. A soft gate can prohibit **new risk-increasing** actions when estimated exit risk exceeds a threshold; never release reserved exposure early. When the position changes sign, recalculate the risk-reducing direction; outstanding fills can race cancellations.

### 7.3 Diagnose before fitting

Use old data descriptively, then fresh development episodes. Stratify revaluation and conditional edge by pre-fill q, q²V, exit depth, spread, remaining time, age, fill direction and subsequent move. Examine time-integrated q²V, realized holding duration and final liquidation shortfall. Thin-market losses may come chiefly from not capturing harmless trades rather than inventory. If added risk penalty merely widens into starvation, reject it. Avoid selecting a risk formula using only the realized worst 5% subset; tail membership is post-outcome, and comparisons are confounded. Use paired policy interventions and report effects on both ordinary and stressful regimes.

**Astra prompts:** Derive the discrete marginal cost for both sides and for a sign-crossing position. Prove or disprove convexity when depth varies by sign. Identify whether the penalty is a proxy for future risk or a true cost, and make accounting consistent. Compare a no-extra-penalty control, volatility-aware penalty, liquidity-aware penalty and one simple state gate. Establish a small validation plan that can reject all four. Do not enforce a reduced static Q based only on CHECK 2.

## 8. New analytical controller: competitive, queue-aware, and bounded

Provisional research label `S-QCOMP` (not an existing policy ID). This is the highest-priority strategy experiment; choose a name and design after auditing source. Keep current S4_tuned and S5H as mandatory controls. A new policy should be able to trade without any neural network. If it cannot beat simpler methods, adding RL is not the remedy.

### 8.1 Candidate space and action economics

At each eligible decision construct feasible pair a. Each side may withdraw, keep, join external touch, improve by one tick when legal, or quote one tick deeper. Consider a price based on the A–S reservation if it adds genuinely distinct feasible choices. Deduplicate candidates only when their effective engine consequences are identical, including cancels, outstanding order quantity, hysteresis, credit, terminal rule, message tokens and actual quote replacement. Current CHECK 1 requires zero hysteresis for the RL catalogue; do not change that invariant casually. Legalization must be applied before probability/edge scoring; if it changes price, recompute features at the effective price. Avoid conflating desired quote with actual executed order.

For each side, model the exposure plan (existing order during cancel latency, no replacement until allowed, new queue placement after submission, rejection possibility). On a one-step model with possibly mutually exclusive old/new fills, compute expected economic edge for the actual exposure path, not just a fresh quote as if installed instantly. Start with one-lot and same-side replacement only. Opposite-side cancellation races must remain safe under the independent hard gate.

A proposed base objective is

```
G(a) = Σ_d E[B_d(a) μ_d(a)]
       - E[R(q_next)-R(q)]
       - c_msg E[N_messages(a)]
       + ΔV_cont(a)
```

All terms in ticks of one-lot monetary value. With old/new prices in the window use a sum over mutually exclusive outcomes or integrate price-specific rewards; do not multiply a probability by an already averaged expected payoff. Avoid explicit queue/latency fees when their effects are already in P_fill and V_cont. If adding risk-adjusted uncertain value, use a scenario ensemble with shared parameters so probabilities and markouts co-vary coherently:

```
G_rob(a) = mean_k G_k(a) - λ_unc std_k G_k(a)
```

or min over a calibrated small uncertainty set. This is a conservative heuristic, not a confidence interval. Always retain a safe withdraw action and compare to keeping/defensive actions. A tolerance margin for switching prevents tiny estimated gains from causing churn. Define the incumbent as a legal effective candidate, not a banned action ID.

### 8.2 Liquidity states, regime inference and adaptation

Use only observable signals to distinguish a competitive thin/queue-heavy state from a trend state: spread, total external depth, estimated queue ahead, trade arrival rate, best-price age, replenishment, short/long volatility, directional flow, realized fill share of observable market volume where identifiable. True simulator regime name is not a feature. A smooth low-dimensional score u=σ(wᵀx), with fixed learned coefficients or transparent fixed thresholds trained on development data, can interpolate aggression or risk parameters. For example aggression increases only when estimated edge remains positive after price improvement and uncertainty. Include minimum dwell, or a smooth transition, to prevent switching on noisy signals. Never assume low depth alone is safe to undercut: thin books can imply costly exits and stale quotes.

An online opportunity signal may compare own delivered fills to total public market volume in a recent window, with a lag/coverage flag. It is not the competitor's market share: other orders, noise, background traders and hidden ownership all contribute. Do not infer rival identity or P&L from anonymous depth. A competitor reaction model can estimate probability of touch being displaced after our quote from public state; it cannot guarantee causality without randomized interventions. Avoid logic that strategically submits orders with intent not to execute; use genuine executable quotes and cancel only for ordinary risk or price management.

### 8.3 Latency-aware defensive actions

An optional later engine extension separates a 250 ms normal decision clock from defensive cancellation on delivered material state changes. Example: cancel when expected conservative fill edge becomes sufficiently negative and the stale quote still has outstanding risk; keep normal new submissions on the regular clock initially. For current quote p, evaluate a short cancellation-latency horizon H_c, with stale risk approximately P_fill(H_c) times conditional adverse edge while executable. Cancel-vs-keep comparison must account for the fact that cancellation itself takes time, pending state remains reserved, and a fill may arrive during cancel. Throttle by existing token bucket, ensure monotone clocks and duplicate-event idempotence. No event-triggered action in training that the deployed path cannot reproduce. Measure not just average inference latency but queue-to-cancel dispatch, p95/p99/max, message rates, missed reductions and deadline effects. This is optional until the analytical policy shows a benefit and the lifecycle proof is maintained.

**Astra prompts:** Specify the exact action score and sequence of legal candidates. Derive the optimizer under (i) no competition tracking, (ii) audited queue state, (iii) conditional edge, (iv) soft liquidity risk. Show which components can be isolated in matched ablations. Compare with a deliberately simple selective Improver variant. Provide pseudocode and interfaces, including fail-closed behaviour, without bypassing `AgentEngine.finish` or `RiskGate`. Choose the simplest working design; prove or test all legality cases. Explain what the strategy does when depth, trades or snapshots are missing rather than fabricating inputs.

## 9. RL should stay as a bounded supervisor, not a prerequisite for quoting

RL is valuable if there are sequential tradeoffs: preserving queue position, changing quote aggression, balancing inventory now against future flow, responding to changing competition. It is harmful if the reward is misaligned with the unknown tournament or the simulator teaches shortcuts. Preserve S5H and c4 as frozen controls. First establish whether the new analytical controller beats them without RL; only then test a learner that improves it.

### 9.1 State, actions and Bellman formulation

A POMDP has latent market state s_t, causal observation o_t∈I_t, hidden opponent behaviour, action a_t and next-state kernel. The agent sees x_t=φ(I_t), not latent fundamental or true queue. x_t is an approximation to a sufficient statistic; a larger network is not a substitute for observability. Existing hybrid catalogue selects among 12 quote behaviours. A new catalogue should include the analytical competitive child as incumbent, plus bounded variants (wider/tighter when legal, selective side withdrawal, queue-preserving keep, existing S2/S3/S4). New action IDs, observation fields or child policy semantics require a versioned bundle and retraining/revalidation; do not graft new meanings onto old weights.

For transition spanning n decision clocks, existing implementation uses grouped undiscounted reward r_i and bootstrap γ^n; this defines its own semi-Markov convention. If a new study wants fixed-clock discount, explicitly define

```
R_i = Σ_{j=0}^{n-1} γ^j r_{i,j}
Q*(x,a)=E[R_i + γ^n (1-terminal) max_{a'∈legal(x')} Q*(x',a')]
```

For physical discount rate ρ (1/s), use γ^n=exp(-ρΔt). The raw unshaped wealth increments must still reconcile to terminal P&L when summed without discount. The reward and terminal transition definitions must agree with the chosen objective; no bootstrap at actual episode end. A truncated training batch is not necessarily a terminated episode. Derive reward timing for skipped decisions and the closing drain; do not change existing convention and claim historical parity.

Masked Double DQN target:

```
a* = argmax_{a' in M(x')} Q_θ(x',a')
y = R_i + (1-done) γ^n Q_θbar(x',a*)
L(θ) = E[Huber(Q_θ(x,a)-y)]
```

The online network chooses and target network evaluates, reducing maximization bias. All modes must respect the final legal mask (CHECK 1 corrected ablation fallback); terminal or invalid numeric inputs withdraw/fail closed. A mask is an execution feasibility tool, not an economic guarantee. No policy may defeat the independent gate. Train off-line on the same episode engine used for evaluation; export pure Python numerical parameters and test parity against PyTorch on legal, extreme and stale/recovery observations.

### 9.2 Distributional RL

The quantile challenger is the strongest existing competitive candidate but failed tail criteria. For a return random variable Z(x,a), use K quantiles with levels τ_i=(i-0.5)/K. Quantile regression with Huber loss for residual u=target_j-z_i:

```
L_κ(u) = u²/2 if |u|≤κ else κ(|u|-κ/2)
ρ_τ^κ(u) = |τ - 1[u<0]| L_κ(u)/κ
L = (1/K²) Σ_i Σ_j ρ_{τ_i}^κ(y_j-z_i)
y_j = R_i + (1-done) γ^n z_target,j(x',a*)
```

Actions may be selected by mean of target quantiles, or explicitly defined risk functional in a separate experiment. Check reward scale: κ must correspond to intended tick threshold after normalization; The Phase 4 research audit previously corrected a 10-vs-1 tick threshold issue (refer to exact audit history rather than treating that as a new bug). A lower-tail score is approximated by integrating quantile function over [0,α] (use fractional boundary weight). A conditional lower-tail action preference is not automatically dynamically consistent with terminal CVaR; selecting CVaR greedily at every state may optimize neither total CVaR nor expected return. For an episodic terminal tail objective, use predeclared trajectory-level methods or constrained risk penalty, with a rigorous definition. Evaluate quantile calibration and crossing as well as trading outcomes. Phase 4 lower-tail action selection hurt mean by 17–19 ticks, so do not simply repeat it with a new name.

### 9.3 Economic and uncertainty gate

Given an incumbent analytical action a0 and proposed RL action a, let D_k(a)=Q_k(x,a)-Q_k(x,a0) across ensemble members. Current S5H uses an ensemble advantage gate. For n>1,

```
mean_D = Σ D_k/n
sd_D = sqrt(Σ(D_k-mean_D)^2/(n-1))
accept RL if mean_D - c sd_D > margin
```

Ensemble members are correlated, so sd_D is disagreement, not sampling uncertainty or a formal confidence bound. If a0 is no longer legal, compare only legal candidates. Consider an additional economic veto G(a)≥G(a0)-ε_econ using conservative expected edge/risk. This may reject beneficial long-horizon actions; calibrate and ablate veto rather than proclaiming optimality. In an out-of-distribution state, fallback to the analytical controller if available and safe, otherwise withdraw. OOD checks could use valid ranges, feature clipping frequency, uncertainty or distance to training support; no memorized per-state action table. Avoid a threshold that creates starvation in thin markets. Benchmark the full controller at realistic load; no runtime PyTorch, fitting or network.

### 9.4 When to remove RL from the primary policy

Decide with evidence. If the analytical controller matches or beats supervised RL across the predeclared competitive objectives and has better safety/latency/interpretability, use it as the research candidate and keep RL as an optional challenger. If a bounded supervisor improves robust score without unacceptable tail or regime degradation, keep RL in the candidate. Do not keep RL solely because it sounds advanced. Do not remove validated S5H before new evidence. Compare identical market paths, execution/risk constraints, and counterparties; match tuning and training budgets as reasonably as possible.

**Astra prompts:** Expand the POMDP and semi-Markov reward derivation, prove the Bellman masking and terminal behaviour on small toy examples, audit training/deployment parity and old catalogue semantics. Design a minimal RL arm with a competitive analytical incumbent and one matched no-RL arm. Explain how to diagnose when the learner's override is actually useful using matched frozen rollouts, rather than only logging Q-values. Decide whether DDQN or distributional RL is the first learner; PPO/SAC and recurrent networks remain deferred unless a specific observed limitation warrants them.

## 10. Unknown scoring: robust multi-objective strategy selection

This is the central design constraint. Do not pick an objective merely because it favours a particular policy in the old panel. Do not claim any local score is Yubi's official score. A strategy should earn positive absolute wealth, compete effectively, control downside and remain safe under several plausible market conditions. Some objectives genuinely conflict, so there need not be one dominant policy.

### 10.1 Define separate score axes

Let X_i(j,ω) be terminal liquidation P&L of policy i against rival j in market scenario ω, and Y_i(j,ω) the rival's P&L on the **same** exchange realization (not a solo run). The panel weights over j and ω must be fixed before validation. Define

```
J_abs(i) = E[X_i]
J_rel(i) = E[X_i-Y_i]
J_pts(i) = E[1(X_i>Y_i)+0.5*1(X_i=Y_i)]
J_tail(i) = ES_α(X_i) = (1/α)∫_0^α F_X^{-1}(u) du
J_inv(i) = -sqrt(E[(1/T)∫_0^T q_i(t)^2 dt])
```

Use exact integer subticks to determine win/tie/loss. ES here is **lower-tail P&L**, higher is better, not positive expected shortfall of losses. At a finite sample, use an explicitly chosen ceil-count or fractional ES convention; don't silently change the published metric. The global RMS above differs from mean of per-episode RMS used in previous J; report both if useful, but do not compare their numbers as if identical. Report worst-rival and worst-regime values as well as average, and the paired differences to incumbents. P&L margin is not generally equivalent to maximizing points. Example: ten matches with four +100 tick margins and six -10 tick margins have mean +34 ticks but 40% win rate. Another policy with six +5 and four -5 has mean +1 but 60% win rate. Neither wins on both metrics. The old S5H vs tight findings resemble this tradeoff.

Consider tournament modes with 2+ participants, absolute P&L aggregate over a fixed set of matches, relative rank, and points for wins. For more than two competitors, define rank with tied positions explicitly; avoid summing a two-player margin as if it directly predicts a pooled leaderboard. Do not reward intentionally losing money merely to impair another agent. The economic objective and hard safety constraints remain primary even if relative profit is explored.

### 10.2 Pareto frontier and uncertainty

Define vector J=(J_abs,J_rel,J_pts,J_tail,J_inv), all to maximize, with hard safety requirements as constraints (not objectives that can be traded off). Policy A dominates B if J_k(A)≥J_k(B) for every k and strictly exceeds for at least one k. On finite noisy data, empirical dominance can be misleading. Report paired intervals per axis and label near ties/inconclusive comparisons. If a formal dominance claim is made, control joint uncertainty (simultaneous confidence bounds or preregistered multiplicity control). Non-dominated does not mean superior or safe; require feasibility first. Report unaggregated outcomes rather than hiding an unacceptable tail behind one high score.

### 10.3 Minimax regret over unknown scoring rules

Candidate scores are in different units: ticks, probabilities, lots. Fix meaningful scale factors s_k>0 using development data or economic ranges (e.g. a specified meaningful profit difference in ticks, point difference in probability, and inventory tolerance in lots). Fix reference b_k and normalize

```
u_k(i) = (J_k(i)-b_k)/s_k
u_k^* = max_{i in feasible candidate set} u_k(i)
regret_k(i)=u_k^*-u_k(i)
R_max(i)=max_k regret_k(i)
i_rob = argmin_i R_max(i)
```

This minimizes maximum regret over the considered pure scoring axes. For a plausible convex scoring family w in W (nonnegative weights sum to 1), let score S_w(i)=wᵀu(i). Regret is max_{w∈W}[max_j wᵀu(j)-wᵀu(i)]. For W the entire simplex, the maximum is the worst axis; for a restricted W, solve by evaluating vertices or linear programs. For any fixed j, the objective is linear in w. Interchanging max_j and max_w is valid for finite candidates/compact W. Normalization and W materially determine selection; predeclare them, run sensitivity analysis on development only, and avoid claiming robustness to rules outside W. A hard maximum regret may favour a mediocre generalist; compare a constrained Pareto selection requiring economically meaningful gains, minimum points, and no material tail regression.

Toy example, normalized scores only (not actual repository values): A=(1,.1,.7), B=(.6,.7,.6), C=(.2,1,.3). The axis maxima are (1,1,.7). Maximum regrets: A=.9, B=.4, C=.8. B is the compromise under those units even though not best on any axis. If relative weights or feasible set change, the answer may change. Test this example and a scale-rescaling counterexample in the selection module.

**Important inference distinction:** use selection/development to compute the Pareto set, normalization and candidate choice. Freeze the candidate, score family, thresholds and rivals before opening validation/holdout. On the holdout evaluate the already selected policy and its prespecified controls; do not use the test frontier or test best-per-axis to choose a new champion. A descriptive test regret computed against frozen comparators is allowed if clearly labelled and not fed back into selection. Bootstrap seed clusters and keep all regimes/seats nested. If comparator estimates are noisy, compute uncertainty of regret by repeating the statistic within each bootstrap draw, not by independently combining individual confidence limits. No promotion if evidence invalid or incomplete.

### 10.4 Robustness to opponent and market mixture

Let u_{i,j,r,k} be normalized performance for strategy i versus opponent j, regime r, axis k. Let opponent/regime mixture ω range over a predeclared ambiguity set Ω near a reference distribution, or over named stress cells with a minimum sample per cell. A conservative selector can maximize minimum expected utility across ω and scoring weights w, subject to a lower bound on nominal absolute P&L and a tail constraint:

```
max_i min_{ω∈Ω,w∈W} Σ_{j,r} ω_{j,r} wᵀu_{i,j,r}
subject to all safety conditions, absolute profit/activity floors, tail constraints
```

This worst-case objective differs from regret: one protects absolute lower utility, the other opportunity loss compared with best feasible candidate. Compare both on development. Do not average conditional ES values to estimate unconditional mixture ES: pool weighted outcome distributions and then evaluate the quantile integral. Worst-regime ES can be reported as a separate robustness axis. Overly pessimistic objectives may choose an idle agent; enforce economically meaningful activity, absolute profit, and competition coverage. Do not let a weighted average trade away hard position breaches.

**Astra prompts:** Determine a parsimonious scoring family and economically interpretable scales without choosing them to favour c4 or S5H. Show Pareto/robust-regret selection on hypothetical score matrices and old descriptive data only, then freeze rules for a fresh study. Specify which axes are hard constraints versus optimization objectives, equivalence/noninferiority margins, and uncertainty treatment. Explain why an official unknown score cannot be solved exactly and how to adapt after rules become known without misusing earlier holdouts.

## 11. Competitive RL rewards and population self-play — conditional extensions

Do not require new RL training to implement the first analytical experiment. If it succeeds, explore alternative RL objectives with explicit controls and bounded research budgets. Since official scoring is unknown, self-play is still useful for exposure to competing behaviours, but win-only reward is not a default. Frozen-rival training failed to help in Phase 4 at the tested settings; a genuinely adaptive opponent population is a different, more costly hypothesis.

### 11.1 Reward families

Define terminal own liquidation X_T and rival liquidation Y_T for a training match. During a training episode, use own and rival marked equity increments ΔW, reconciled to their terminal scores (training-only for rival information unless the venue explicitly publishes it). A proposed relative reward is

```
r_t = ΔW_own - η ΔW_rival - λ_I ∫(q/Q)^2 dt - λ_M N_msg
η ∈ {0, some predeclared intermediate value, 1} on development only
```

At η=0 the profit component is own P&L, η=1 relative margin. If γ=1 and costs zero, telescoping gives X_T-ηY_T. For γ<1, it is a discounted trajectory objective, not necessarily the same as terminal margin; reconcile units and report separately. With an unknown opponent P&L at inference, do not put it into the observation or use live score-dependent aggressiveness. It is legitimate to use simulator opponent wealth as a training reward only; test policy invariance when hidden fields change without changing delivered history. No deceptive attempts to reduce rival wealth; optimize bona fide liquidity provision.

A smooth terminal points proxy can be

```
M = X_T-Y_T
R_points(M)=tanh(M/s)   or 2σ(M/s)-1
```

s>0 ticks controls smoothness; as s→0 this approximates signed win/loss with tie at zero. Scaling matters: the proxy is dimensionless; combine with normalized own P&L and risk if desired, with fixed coefficients. The true points objective is 1(M>0)+.5 1(M=0). A smooth proxy emphasizes small margins; may sacrifice profit or encourage unnecessary risk, so compare direct points and relative P&L outcomes. If shaping M during an episode use differences of the proxy only if the intended telescoping/discount convention holds; don't add terminal proxy twice.

Tail constraint alternative: for lower-tail P&L at level α,

```
ES_α(X)=max_z [ z - (1/α) E[(z-X)_+] ]
```

Derive by differentiating with respect to z where differentiable: optimum is an α-quantile; ties use subgradients. For a constraint ES_α(X)≥L, a Lagrangian reward for maximizing E[X] can add λ (z-(z-X)_+/α-L), λ≥0, and optimize z jointly on training data. The outer problem handles constraint violations (min over λ or dual updates in the correct direction). This is an episodic objective and may have high variance for α=.05, especially with replay and off-policy learning. If using an empirical surrogate, report exact realized ES on fresh episodes, not just shaped reward. Phase 4 quantile-tail action selection was unsuccessful; prioritize economically motivated conditional risk before a full constrained learner. Do not introduce a penalty merely duplicating actual P&L markout losses; explain the additional risk preference.

### 11.2 Population and empirical game

Construct frozen opponent types: tight and wide quotes, inventory skew, selective Improver, queue-preserving competitor, S4, S5H, c4, and varied latency/fees/market conditions. Keep a distinct holdout opponent family and independently developed reactive policies unavailable in training. Initially sample from a fixed diverse mixture and compare with the Phase 4 frozen-rival recipe. Later add historical checkpoints of newly trained best responses, not just the latest policy. Cap total training interactions and ensure each learner sees the same distribution of opponents/market seeds where feasible. Frozen opponents must never share hidden state with the learner. Seat/arrival priority randomized or balanced.

For two-player win/margin game, define M_{ij}=E[X_i-Y_i | i vs j] with balanced seats. If same symmetric conditions and scoring, M approximately antisymmetric and M_{ii}≈0 in expectation; finite samples and asymmetries may violate it. Enforce/estimate antisymmetry only if justified by data construction. A zero-sum mixture x solves

```
maximize v over x in simplex
subject to Σ_i x_i M_ij ≥ v for each rival j.
```

This is the row player's maximin LP. Dual minimizes upper payoff over column mixtures. Absolute own P&L matrix U_{ij}=E[X_i|i vs j] is generally not zero-sum, so do not call this LP its Nash equilibrium. For absolute-P&L robustness maximin can still be a decision rule, not a game equilibrium. If an opponent distribution y is chosen, a restricted-game best response maximizes Σ_j y_j M_{ij}; adding new best responses approximates policy-space response-oracle iterations. Restricted exploitability gap for zero-sum matrix M is max_i e_iᵀ M y - min_j xᵀ M e_j. It says nothing about strategies outside the population; report uncertainty and held-out opponents. Do not implement per-opponent policy lookup tables at inference. A mixture may be a training opponent distribution; any deployment randomization or switching must be legal, reproducible and evaluated without hidden opponent identity. If a mixed policy is considered, define whether randomization occurs once per episode or per decision; these induce different games and risk trajectories.

### 11.3 Domain randomization and adversarial robustness

Use physically coherent perturbations of volatility, drift, jump/reversal, noise/informed attempt mix, background-maker refresh, order sizes, cancellation/submit/feed latency, tick/fee assumptions and price constraints where applicable. Avoid arbitrary unrealistic settings that reward exploitation of simulator bugs. Opponent should be allowed to react to the same delivered public data, not secretly see the learner's next action. For minimax training write max_π min_{ζ∈Z} E[R(π,ζ)] with a bounded admissible perturbation or opponent family Z. A trainable adversary is not automatically stronger than fixed/random adversaries; Phase 3 observed a weaker learned adversary. Compare fixed nominal, random, worst-of-K sampled scenarios and adaptive opponent before investing in adversarial RL. Preserve safety under all perturbations; don't use the test adversary to tune.

**Astra prompts:** Derive relative and points rewards with exact terminal accounting and discount convention. Construct toy trajectories demonstrating how own P&L, margin, and points diverge. Propose a small opponent-curriculum experiment with non-RL controls and matched interaction budget. Determine whether self-play helps both profit and points even before official scoring is known. Use a held-out rival family and avoid cycling/overfitting. Expand the game-theoretic math and give a stopping rule for best-response training. If analytical gains are sufficient, recommend no additional RL.

## 12. Required remaining engineering and numerical audit (before new strategy)

These are research/implementation concerns, not new confirmed critical failures of the frozen deployment. First reproduce on current code. Fix only verified defects; keep unchanged paths and artifact parity. Do not use this section as a reason to churn stable code.

| Audit | Source target | Acceptance test / concern |
|---|---|---|
| C27 competition tracker | `agent/competition.py`, `agent/research.py`, `quant/queueing.py` | deterministic lifecycle transcript and venue-truth test oracle; no future or double-counted event; unknown state explicitly tracked; no own quote mistaken for a competitor |
| Queue model likelihood | `quant/queueing.py`, `quant/linalg.py` | analytic vs finite-difference gradients/Hessian around exponential clipping; zero/excessive exposure; monotonicity; stable evaluation; verify published weights not affected before changing |
| Paired match keys | `evaluation/p4_stats.py:match_pairs` | invalidation key must include panel if pooling panels; preserve balanced twins within a panel, verify both swaps expected per cell; incomplete panels cannot produce valid promotion evidence |
| All-invalid head-to-head | `evaluation/p4_stats.py:head_to_head`, `phase4.py:_validate` | explicit failure/incomplete outcome, no misleading zero or CI; fail closed with diagnostics even if every match invalid or only one seed remains |
| Historical seed ledger | `evaluation/p4_config.py`, `phase4.py` | CHECK 2 blocks old published development seeds for judges; extend only if new study needed to registry of all studies/development/evaluation ranges, numeric overlap and transactional claims; cannot reopen reserved Phase 4 splits |
| Exact risk and cash | `agent/engine.py`, `risk.py`, `orders.py`, `ledger.py` | property tests for every new action/reconciliation race, rate reserve and terminal state; no early release; no negative cash headroom from overbuying |
| Capability-aware features | `adapters/contract.py`, `agent/bundle.py`, `adapters/official.py` | explicit required public/private messages, depth, clock/position/rate units; refuse unsupported policy or use separately validated compatible fallback; no fabricated official API |
| Versioning | `agent/catalog.py`, `observation.py`, `selector.py`, `bundle.py` | any changed action/observation semantics, feature order, normalization and estimator parameters are versioned; old bundles retain old behaviour and remain loadable |
| Runtime numerical safety | `agent/rl_policy.py`, `selector.py`, new policy | finite probability in [0,1], finite edge, risk, model and scores; deterministic safe withdrawal on known numeric fault, not blanket exception swallowing; counter and diagnostics |
| Reward timing | `rl/environment.py`, `rl/rewards.py`, `rl/dqn.py`, `rl/extensions.py` | exact reward reconciliation, skip clocks, terminal liquidation only once; if new objective, dedicated schema and tests instead of altering old reward |
| Causality | `evaluation/runner.py`, `sim/*`, new observation code | two environments with same delivered messages and own states but different hidden F/rival IDs/undelivered future must give same action; tests of stale book and recovery |
| Latency and resources | `evaluation/bench.py`, deployment inference | benchmark full action decision, event throughput, peak memory, message budget, demo runtime and loading. Never replace hot loops before profiling; existing deployment reported p99 .34 ms |

Additional statistical subtleties: seed is independent cluster, not fill, decision, or each seat. New studies must test training-replica variance separately from market-seed variance. An estimator fit on probes may fail under own quoting policy; check on-policy calibration. A clean bootstrap does not fix selection bias or unrepresentative simulator. Do not reclassify failed comparisons after seeing their outputs. Preserve results of negative experiments.

**Astra prompts:** For each row classify confirmed defect vs design limitation vs hypothesis. Give a minimal reproducer, desired behaviour, implementation scope and regression fixture. Identify code dependencies before suggesting new modules. If a fix changes published behaviour, retain original sealed evidence and produce a clearly identified correction or fresh study; do not edit locked rows to make old results match.

## 13. Fresh study design and promotion criteria

### 13.1 Ordered experiments and stop rules

| Stage | Question | Required comparators | Stop rule |
|---|---|---|---|
| A0 | Can we audit the tracker and reproduce the incumbent? | frozen S5H, S4_tuned; reference queue oracle only in tests | stop if valid-input parity or safety fails |
| A1 | Does selective price improvement and queue retention help? | simple selective Improver, S4_tuned, S5H, c4 | reject if no meaningful thin/queue benefit or nominal/tail damage |
| A2 | Does better fill/edge modelling improve decisions? | A1 fixed, counts vs formula vs queue probability | reject if on-policy economics do not improve, even if prediction does |
| A3 | Does conditional volatility/exit-liquidity risk repair the tail? | same controller with/without risk component, c4/S5H | reject if mainly reduces activity or worsens thin competition |
| A4 | Is a purely analytical competitive candidate sufficient? | best feasible A1–A3, frozen RL policies | select on fresh development only; stop adding complexity if already meets objectives |
| B1 | Does bounded DDQN/quantile supervisor add value over A4? | A4 identical controller without RL, S5H, c4 | no promotion if added complexity fails meaningful robust gain |
| B2 | Do alternative reward or population-training improve robustness? | same learner and budget, absolute P&L vs relative/mixed vs optional points | defer unless clear prior limitation and available time |
| C | Does the one selected candidate generalize? | frozen primary incumbent(s) and prespecified rival family | one validation gate then locked holdout only if passed; failure retains S5H |

Astra should narrow this to the minimum practical experiment set. These are research stages, not a commitment to train all arms. Do not run more long experiments merely because the roadmap contains them. If the final submission deadline or frozen commit disallows changes, execute only allowed research and leave deployment alone.

### 13.2 Seed and data protocol

Use disjoint ranges for development simulator fit, estimator calibration, policy tuning/selection, optimizer replicas, pilot variance, one validation gate and final locked holdout. Existing Phase 4 ranges 410001–490020 include training, pilot, reserved locked ranges and competition; do not simply select a number not shown in one report. Audit entire historical registry, current configs and all prior exploratory runs. Define new range identifiers in an explicit new study config after verifying no overlap, reserve them atomically and record exact code/config/model/rival hashes. Unopened reserved splits are not a free future holdout. Old stored data may motivate the hypotheses, not judge the new policy. If the official protocol appears, treat it as a new study with new rules and seeds, not a retroactive change of gate.

Select train/validation/test by episode or seed, not random rows/fills from same episode. Use common random exogenous streams for paired policies with two seats swapped per head-to-head cell. Endogenous paths differ once policies interact; same seed does not imply same fill sequence. Include solo and paired competitive scenarios, nominal and stress, thin and queue-pressure, trends and reversals, varied participant mixes and latency conditions, plus opponent holdout. Add multi-agent matches if relevant, with seat-order balance. Define a representative market weighting and stress cells before opening validation; do not overweight thin merely because old plots showed weakness without documenting the target deployment distribution.

### 13.3 Sample sizes and uncertainty

For paired differences D_s averaged over prespecified cells within independent seed s, estimate mean and sample SD on pilot only. Approximate n≥((z_{1-α/2}+z_{1-β})σ_D/δ)^2 for target detectable mean difference δ at power 1-β. E.g. z sum ~2.8 for 5% two-sided and 80% power. This approximation concerns difference versus zero, not probability of passing a multi-clause gate including an estimate threshold. Tail and points need their own power/precision; rare failures need large samples. For ES5, 420 episodes yield only about 21 tail observations and fewer independent seed clusters; do not treat those 21 as IID if multiple regimes per seed. Use paired seed-cluster bootstrap with common draws; report count, CI, difference, valid cells, and training replica variation. Match points uncertainty is likewise clustered; no naive binomial interval treating correlated seats as independent.

Report effect sizes rather than just p-values. Predeclare primary outcome (e.g. robust regret or Pareto improvement plus absolute P&L floor) and a small set of critical secondary comparisons. Control multiple testing via Holm or prespecified alpha allocation; distinguish exploratory slices from promotion claims. Tune only on development. If you compare many candidates, report selection optimism and all tried arms. Once validation opens, do not adjust thresholds based on observed misses; if a new hypothesis arises, start a new properly registered study.

### 13.4 Candidate promotion policy (Astra to finalize before evaluation)

Start with the Phase 4 economic thresholds as a reference, not automatically the correct new gate. The official score is unknown; the new study should define a broader competitive gate before training, not merely lower the old c4 tail threshold after the fact. Proposed components:

- Zero safety/invalid/integrity/nonfinite failures for candidate, incumbent and relevant opponents in evidence. No missing cells, no hidden state leaks. Preserve legal venue/exposure/credit/terminal constraints.
- Nominal and stress absolute P&L positive and noninferior within a predeclared practical margin; material improvement in target competitive weak regimes assessed on fresh seeds; require adequate activity/fill volume, not excessive withdrawal.
- Require a meaningful competitive improvement in a prespecified primary composite/robust-regret axis with uncertainty; show raw absolute profit, relative profit, points and worst-rival metrics separately, with practical noninferiority for other major axes. Set numerical margins based on economics and pilot precision before validation, not old validation results.
- Tail ES and inventory constraints with defined estimators and uncertainty; do not allow average profits to hide severe tail deterioration. Explicitly compare conditional liquidity/stress cells. Confirm event-to-action latency, deterministic replay and resource constraints without retraining during execution.
- Require a fresh locked evaluation of the chosen policy with unchanged config, bundles, source, seed set, opponents and gate. If any condition fails, retain S5H and document why. A strategy cannot be called champion merely because it is best on the test frontier.

**Astra prompts:** Propose the exact primary hypothesis, metric units, score normalization, noninferiority margins, decision rule, split sizes, opponent/regime weights, safety list and selection stages. Give a toy gate test where each individual clause fails; ensure missing opponent/incumbent results block promotion. Make sure an old Phase 4 seed cannot be used as a new judge. Estimate runtime from actual measured simulator throughput and pilot results, distinguish process time from wall time, and produce a capped plan that can stop early without looking at final test evidence.

## 14. Claude implementation handoff and deliverables

Astra should output a file-by-file plan, not a massive rewrite. Likely reuse targets below; names of new modules are suggestions only, to be confirmed against the current tree.

| Existing area | Intended responsibility |
|---|---|
| `agent/competition.py`, `quant/queueing.py` | audit and reuse causal queue features; optional queue probability model |
| `agent/research.py`, `agent/policies.py` | research-only competitive controller, analytic variants and simple controls |
| `agent/fillmodel.py`, `quant/queueing.py`, `quant/toxicity.py` | frozen estimator interface, conditional edge model and numerical checks; existing count bundle untouched |
| `agent/engine.py`, `risk.py`, `orders.py` | preserve lifecycle and hard safety; optional throttled defensive cancel extension only after proof |
| `agent/catalog.py`, `observation.py`, `selector.py`, `bundle.py` | optional new schema/version for bounded supervisor, validated pure-Python inference |
| `rl/environment.py`, `rewards.py`, `dqn.py`, `extensions.py` | separate experimental reward/learner changes; reuse exact simulator, no hidden live inputs |
| `evaluation/p4_stats.py`, `phase4.py`, `p4_config.py` | fix verified remaining edge cases; build a separate study config/pipeline rather than changing sealed Phase 4 |
| `quant/games.py` and evaluation reports | score-agnostic Pareto/regret and opponent analysis, explicit test-vs-selection semantics |
| `tests/` | focused regression, property, causality, numerical, bundle, lifecycle, statistics, and parity tests |

Suggested research outputs (do not overwrite prior artifacts): `docs/CHECK3_PLAN.md` from Astra; mathematical audit appendix with exact derivations; config and manifest for new study; `CHECK3_RESULTS.md` listing each hypothesis, its comparator, budget, data split, results, verdict, regressions and any skipped work. Store generated evidence separately from historic Phase 4. If new controller becomes eligible, package a distinct named bundle, not an in-place replacement. Record model fitting seeds, training code hash, schema, calibration, official capabilities if known, and policy selection rule.

Claude should implement in small steps: reproduce audit concerns; implement tests; repair verified code; build the no-RL controller as research-only; validate the minimal hypotheses; then add the bounded RL arm only if warranted. For every changed path verify old S5H and published bundles are unaffected on valid inputs or document the difference explicitly. Include tests showing math on hand-calculable cases and random valid inputs. Codex should independently check formulas, implementation, test adequacy, hidden-state leakage, evidence registry and whether claimed improvements are supported. Do not optimize against the final holdout during review.

## 15. Final decision tree

1. Is the current selected submission safe and reproducible? Preserve S5H and its frozen bundle. CHECK 2 reports yes for its tested local scenarios; this is not proof for an unspecified official market.
2. Is the official interface/scoring known? No. Keep a multi-objective research design and explicitly identify unsupported assumptions.
3. Is the competition tracker causally sound? Audit before using it to choose actions. If not, repair or use a simpler safe observable proxy.
4. Can a small analytical strategy improve thin/queue-heavy competitive execution with controlled tails? Test first. If not, diagnose missing information or model mismatch rather than adding arbitrary neural complexity.
5. Does a bounded RL supervisor materially improve that same analytical controller across fresh competition and stress metrics? If not, the analytical policy can be a better research candidate, with RL retained as a benchmark/fallback. If yes, keep it, with economic and safety gates.
6. Does any candidate pass the predeclared multi-objective and safety gate and final locked evaluation? Only then consider deployment, subject to actual rules and permission to change the submitted artifact. Otherwise retain S5H.

**Core hypothesis:** execution opportunity, queue preservation, conditional expected edge and exit liquidity are more promising immediate levers than increasing network complexity. This is a testable hypothesis, not a conclusion from the old results. The objective of CHECK 3 is to build a stronger, explainable, robust competitor under uncertainty about the tournament, without pretending to know its scoring function.

## 16. References and reading prompts

Use the repository's existing `docs/PHASE_4_REFERENCES.md` and mathematical docs first. Astra should verify external papers against the actual equations before attributing them; these are suggested primary reading directions, not newly reviewed literature in this brief.

- Avellaneda & Stoikov, *High-frequency trading in a limit order book* — derive reservation price and quote optimization under exponential intensity; distinguish approximations.
- Guéant, Lehalle & Fernandez-Tapia, *Dealing with the inventory risk: a solution to the market making problem* — bounded-inventory stochastic control; identify why GLFT lost locally rather than repeating it.
- Glosten & Milgrom, *Bid, ask and transaction prices in a specialist market with heterogeneously informed traders* — conditional value under adverse selection.
- van Hasselt, Guez & Silver, *Deep Reinforcement Learning with Double Q-learning* (arXiv:1509.06461) — selection/evaluation split and max bias.
- Dabney et al., *Distributional Reinforcement Learning with Quantile Regression* (arXiv:1710.10044) — quantile Huber loss and limitations of risk-sensitive action selection.
- Rockafellar & Uryasev, *Optimization of Conditional Value-at-Risk* — upper-tail loss convention; translate carefully to lower-tail profit.
- Lanctot et al., *A Unified Game-Theoretic Approach to Multiagent Reinforcement Learning* (arXiv:1711.00832) — policy-space response oracles, restricted-game limitations.
- Existing Phase 4 implementations `quant/queueing.py`, `quant/games.py`, `agent/research.py`, and the published empirical report — compare with exact FIFO lifecycle, not idealized continuous models.

For every external technique, state its assumptions, its relevance to the local simulator, computational cost, whether implementation is genuinely new and why it is worth testing despite previous negative results. Cite actual sources in the expanded Astra plan. No copying third-party implementation without license and attribution checks.
