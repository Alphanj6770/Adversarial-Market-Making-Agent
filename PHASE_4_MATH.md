# AegisMM Phase 4 mathematical specification

Read this before choosing experiments. This is a proposed research specification. Only the explicitly identified legacy behavior has been implemented. The examples are analytical fixtures. The reference audit in [the plan](PHASE_4_PLAN.md#2-source-audit) distinguishes upstream code from the independent adaptations below.

## M1. Decision problem and invariants

Use seconds internally in models and integer microseconds for ordered events. One lot earning one tick changes wealth by one tick. At decision i the information set H_i consists of events delivered by the scheduler before prepare, session terms, prior actions and reconciled own state. Equal timestamps alone do not establish availability. A deterministic policy is a function of H_i and fixed artifact only. It selects a desired quote from the legal representative set A_i. The engine maps this to sends and cancels. Execution outcomes remain random conditional on H_i.

Optimize expected final liquidation profit L in the primary comparison. Report risk, participation and latency as separate constraints. Let q be accounted inventory, U_b and U_a unaccounted possible buys and sells, including sent and cancel-pending orders. Every possible sequence satisfies

    q − U_a ≤ q_true ≤ q + U_b
    b_new ≤ Q − q − U_b,    a_new ≤ Q + q − U_a
    b_new (S p_bid + max(fee_sub,0)) ≤ cash_sub + credit_sub − reserved_buy_sub.

These follow by taking only sells or only buys in the worst case. Each confirmed buy increases q and decreases U_b equally. Its debit is bounded by the released reservation. A cancel request releases nothing. For a long position cap new reducing sells at max(0,q−U_a), forbid new buys and cancel outstanding increases. Mirror for shorts. At zero forbid both. A token bucket replenishes to min(burst,tokens+rate·elapsed) and charges every message, preserving the configured priority reserve for risk reduction. A mask never grants authority to bypass these checks.

## M2. Wealth, pricing and analytical controls


### M2.1 Exact accounting and diagnostic marks

Let t be execution time in venue microseconds, d=+1 for our buy and −1 for our sell, v positive executed lots, p price in ticks, S=100 subticks/tick, f total signed role fee in subticks divided by S (negative rebate). Use actual execution fee fields. For a fill, Δq=dv, ΔC=−dvp−f. With F from EpisodePlan.f_at(t), Δ(C+qF) at fixed F is

    e = dv(F−p)−f
    M_h = dv(F(t+h)−p)−f = e + dv(F(t+h)−F(t))

Use h=0, 250 ms, 1 s, 5 s. Mark absent after T. For public comparisons substitute contemporaneous valid venue mid or explicitly named delivered mark, never interpolate through gaps. Positive favors us. Partition e by opposite owner class and maker/taker role. M_h overlaps other positions and must never be added to P&L.

With initial inventory zero and mark F_i at each fill, include terminal F_T as a final mark after the last fill. Between fills the change is q_previous ΔF. Let L be terminal liquidation wealth less initial wealth per `evaluation/scoring.py::liquidate`. Then

    L = Σe + Σ q_previous ΔF + [L − (C_T−C_0+q_T F_T)].

Bracket includes actual depth sweep, taker fees and residual stress valuation. It is zero for flat close. Prove by telescoping C+qF. Use exact subtick cash checks and accurate floating summation for synthetic F (absolute tolerance 1e−7 tick per episode). Parallel public attribution in `evaluation/metrics.py` remains separate.

**Fixture.** Two of three bid lots execute at 99 with F=100 and .1 fee/lot. C=−198.2, q=2, e=1.8. Cancel the remainder. F rises to 101, adding 2. Sell one passively at 102, fee .1, e=.9, C=−96.3, q=1. Liquidate at 100 with .2 taker fee. Final 3.5 equals 1.8+2+.9−1.2. Buy markout at F=101 is 3.8. Repeat with short inventory, two partial fills at different marks, zero fee, signed rebate and inadequate depth. For residual r signed lots use r·mid_ref−|r|·stress_ticks with scorer rounding. Missing reference and nonzero inventory means unscorable. Never replace it with F.

### M2.2 Toxicity and competition hypotheses

Toy Bayesian check only. Suppose F=m±u equiprobably, fraction π of arriving trades informed, perfectly correct, everyone trades one unit, noise sides uniform. Bayes gives Pr(high|buy)=(1+π)/2 and Pr(high|sell)=(1−π)/2. Break-even maker ask/bid are m±(πu+c) with fee c per lot. Example π=.2,u=2,c=.1 gives half-width .5. At π=0 only fees remain. Opportunity fraction in the simulator is **not** π. Conditional abstention, FIFO, spreads, inventories and competitors violate these assumptions. Never supply hidden π to a policy.

Current delayed residual is d[(m_H−m_0)−α_0]. Loss L_d is the positive part of negative decayed residual sum divided by prior count plus weight sum. Follow [existing label timing](docs/MATH.md) for this estimator. Optional comparison uses a common 1 s horizon from decision, an own fill before 250 ms and both fill report and horizon mark delivered before update. Drop invalid epochs, late or ambiguous labels with reason counts. Compare unchanged estimator, lagged signed-volume widening, a two-state public filter and ridge-logistic negative-residual prediction on identical valid windows. Filter prior p←.5+(p−.5)2^(−Δt/1s), then multiply odds by (1+ρ)/(1−ρ) for buyer initiation and reciprocal for seller. Fit ρ∈{0,.1,.2} on train by next-side log loss. Use predicted displacement u(2p−1) in place of α with u fit by training least squares to forward moves. Never add these alternative forecasts together. For logistic estimate loss via probability-weighted train class means of residual, floored at zero after negation. Report prevalence, PR area, Brier and calibration by side. Use natural prevalence, episode splits, clustered intervals and exposure counts. A conditional fill sample cannot identify unquoted counterfactuals. Require randomized safe probe support before extrapolating.

**One-lot control.** For candidate side d define g=d(m+α−p)−c−L_d. For bid/ask fill indicators B,A, quadratic cost R(q)=aq²/2 with a=γVτ as in S4. Expand R(q+B−A) to get

    score = P_b g_b + P_a g_a − a[q(P_b−P_a)+(P_b+P_a−2P_ba)/2].

Use the existing conservative Fréchet lower bound P_ba=max(0,P_b+P_a−1) and S4 candidate constraints. For q=2,a=.2,bid only,P_b=.3,g=.8, score=.09 ticks. With arbitrary executed v the increment is a(qdv+v²/2). Two fills require E[(v_b−v_a)²], including cross moment. A one-lot probability cannot predict partial size. Keep size one. Any later {1,2} experiment requires new exposure data, fill-quantity distributions, both-side worst-case reservations and cancel-race tests.

**Optional observable rule.** Reuse V1 spread, weighted mid, signed flow, variance, age, depth and status. For consecutive valid delivered books at the same best price accumulate positive and negative parts of displayed size change in separate sums R,D decayed by 2^(−Δt/1s). Reset that side on price change, both on epoch change, stale book or recovery. Suppress updates spanning own submit/cancel/fill ambiguity. Proxy z=(R−D)/(1+R+D), missing→0 with availability bit. Count best changes similarly. Estimate ahead at submission by displayed lots at price, floor at zero after subtracting confidently included own remaining size. Flag unknown outside top three or while in flight. No exact queue or owner inference. Normalize prices by tick, size by lot, age by 1 s, clip scaled values to ±5. For supported P in (0,1), compare replacing logit P by logit P−b z, b∈{0,.25,.5}, against b=0 with identical candidate set. More replenishment may reduce our execution chance. Require better validation calibration and economic results before RL use. Keep endpoint probabilities fixed.

### M2.3 Optional bounded analytical control

Assume Brownian mid volatility σ ticks/√s, independent unit fill intensities A exp(−kδ) per second, k,γ>0 per tick, inventory −Q…Q and remaining τ seconds. Objective maximize expected −exp[−γ(C_T+q_T m_T−ℓ(q_T))]. Substitute −exp[−γ(C+qm+θ_q(τ))] in the HJB. Diffusion contributes −γσ²q²/2 to θ′. Each allowed neighbor j=q+d adds

    max_δ A exp(−kδ) [1−exp(−γ(δ−c+θ_j−θ_q))]/γ.

Derivative zero gives δ*=c+log1p(γ/k)/γ+θ_q−θ_j. Set v=exp(kθ) to cancel the nonlinear neighbor ratio. Then v′=−Mv, v(0)=exp(−kℓ), diagonal kγσ²q²/2, adjacent entries −A exp(−kc)(1+γ/k)^(−1−k/γ). Omit outward transitions at ±Q. For c=ℓ=0 this matches the cited GLFT system. Long-horizon approximation δ≈base+(1/2+dq)√[σ²γ(1+γ/k)^(1+k/γ)/(2kA)] is distinct from finite exp(−Mτ)v(0).

Use ℓ=0 for theory control. Terminal simulator still liquidates. Solve tridiagonal implicit Euler in training diagnostics, halve step from .25 s to max error <.001 tick versus previous grid, stop after 10 halvings if unresolved. Rescale positive vector each step, reject nonfinite inputs. Compare against small dense exponential in tests. Round bids down, asks up and enforce local passive feasibility. These projections break continuous optimality. Verify q↔−q symmetry, terminal base+c, γ→0 base→1/k, Q=0 withdrawal and missing outward side. For k=1,γ=.1,c=.1,τ=0,ℓ=0 distance is 1.0531 ticks before rounding.

Fit counts per live order exposure time with log likelihood Σ[N(log A−kδ)−E A exp(−kδ)], splitting at price/queue changes. Include zero-fill time, right-censor at effective cancel or end, exclude unknown gaps and separate rejects. Stratify queue and age, bootstrap episodes, validate predicted versus realized hazards. This differs from FillModel's fixed-window sent-action probability including rejects. Drop GLFT if unsupported or poorly calibrated. Compare at 250 ms and same limits, fees and train data, with at most three γ choices {.001,.004,.01} and three matched S4 risk settings on validation only.
## M3. Queue, censoring and competing events

For an order resting at p, let K be lots ahead and v our remaining lots. Under strict FIFO with no hidden priority, a trade of w lots reaching this level executes min(v,max(0,w−K)) of ours and leaves max(0,K−w) ahead. New orders at p join behind. Cancels ahead remove at most K. A displayed decrement cannot distinguish a trade, our own removal or a cancellation behind. Never process a public trade and the corresponding depth change as two known removals.

A sensitivity model for c canceled lots among D external lots assigns j ahead with probability

    Pr(j) = choose(K,j) choose(D−K,c−j) / choose(D,c).

This assumes uniform cancellation without replacement. Thus E[j]=cK/D for D>0. Compare all-behind and maximal-ahead bounds. For K=3,D=6,c=2 the mean is 1. A subsequent trade of three lots fills one of our two lots if j=1. With delayed aggregate depth, initialize a distribution over K at arrival via train-only replay of public changes during submit latency. Propagate through each admissible transition, multiply by likelihood of own reported fills, normalize. Unknown ordering, lost reports or zero mass invalidate the estimate. Use the simpler displayed-depth proxy until it loses calibration.

**Two targets.** The existing send-to-fill model includes known rejections as zero. Conditional live hazard starts only at venue acceptance. For first fill F and effective removal C with rates λ_F,λ_C per second, survival over dt is multiplied by 1−(λ_F+λ_C)dt+o(dt). Therefore

    S(t)=exp(−∫₀ᵗ(λ_F+λ_C)du)
    Pr(first fill by h)=∫₀ʰ S(t)λ_F(t)dt
    constant rates → λ_F/(λ_F+λ_C) · [1−exp(−(λ_F+λ_C)h)].

Both rates zero gives zero. At rates 2 and 1 over .25 s the probability is .35176, versus .39347 with no cancellation. Fixed effective cancel time c truncates integration at min(c,h). A strategic cancellation is a competing event. Administrative end of observation is censoring. If cancellation depends on omitted information, these rates do not identify hypothetical continuous exposure.

To recover sent-action probability integrate conditional live incidence at h−l over the joint subdistribution of acceptance and arrival lag l≤h. For kept orders use existing age and no submit lag. For multiple lots update K,v after each partial execution. For piecewise rates λ_j=exp(x·β_j), maximize Σ(event_j x·β_j−exposure_seconds λ_j) per cause, using train-only standardized distance, log depth, age, keep, refill and intercept. Penalize nonintercepts with .001 times squared norm on mean loss. Fit by damped Newton steps, reject failed convergence or unsupported strata. Compare out-of-episode reliability, Brier and log loss to frozen FillModel on the same sent windows. Report missingness by reason. Sensitivity bounds with k successes, n resolved and u unresolved are [k/(n+u),(k+u)/(n+u)]. Empty denominator is unavailable.

## M4. Dynamic public toxicity filter

Use a two-state hidden pressure process Z∈{−,+}. It is a model for signed flow, never a known identity. Let transition rates −→+ and +→− be a,b per second. Solving p′=a−(a+b)p yields

    p_prior = a/(a+b) + (p_old−a/(a+b)) exp(−(a+b)Δt).

When a+b=0 retain the old posterior. For delivered aggressor sign s=±1 use Pr(s|Z=z)=(1+s z ρ)/2 with z=±1. Bayes multiplies prior odds by (1+sρ)/(1−sρ). Compute in log odds, clip posterior to [1e−6,1−1e−6]. This assumes equal type-independent observation intensity and conditionally independent signs. Coalesce fragments of the same known trade when supported. Without IDs, use one sign per delivered trade and test sensitivity to aggregation by timestamp. Do not infer toxicity from silence under this law.

Symmetric rates a=b=log(2)/2 recover M2's one-second half-life. From .5 with ρ=.2 a buy gives .6. One second later the prior is .55. A sell then gives .22/(.22+.27)=.44898. A gap restarts at stationary probability, or .5 for two zero rates. Fit ρ by prequential sign loss before updating. Fit u=Σxy/Σx² for x=2p−1 and matured public move y, use zero on zero denominator. If α changes, regenerate residual labels under that α. Never subtract a residual learned under a different forecast without a matched control.

For the alternative logistic model minimize mean[logaddexp(0,xβ)−y xβ]+λ‖β_nonintercept‖²/2 with y=1 for negative signed residual. Compare λ∈{.001,.01,.1}. Use only current public flow, OFI, spread, volatility and own side. For predicted probability p and training class residual means μ₁,μ₀ set L=max(0,−pμ₁−(1−p)μ₀). Missing class means disable this fit. Score probability before online label maturation. Separate prediction of a loss from prediction of a counterparty class.

## M5. Joint fills, risk and legal size

For arbitrary filled lots X,Y on bid and ask, terminal inventory is q+X−Y. Expanding gives expected incremental quadratic cost

    a q(E X−E Y) + a/2 (E X² + E Y² − 2 E XY).

With q=2,a=.2,X=2,Y=1, cost=.5 ticks. Separate marginal costs sum to .9, overstating cost by .4. Use the full joint empirical law or bound the cross moment. For unit orders, marginal probabilities .7 and .6 imply joint probability in [.3,.6]. A draw from one uniform random variable partitioned into probabilities P_ba, P_b−P_ba, P_a−P_ba and 1−P_b−P_a+P_ba preserves the chosen law. For variable size E X=Σ Pr(X≥j) and E X²=Σ(2j−1)Pr(X≥j) over j=1…size. If per-lot edge depends on quantity, average realized total edge over outcomes instead of multiplying independent averages.

A proposed {0,1,2} ladder masks each price-size pair against M1, passivity, valid tick bands, credit, message capacity and terminal constraints. Keep consumes no additional capacity. Replacing loses priority and must include old exposure until release. Require measured quantity outcomes for each size and joint state. Until then only one lot is supported.

## M6. Learning and action projections

For eligible decision gaps n_i, raw rewards are consecutive changes in marked equity with the last mark replaced by liquidation. Their sum is L. Training reward r_i subtracts λ_I times the exact integral of (q/Q)² in seconds and λ_M times submit/cancel count. At q=5,Q=10 for two seconds, λ_I=2 and three messages at .01, the penalty is 1.03 ticks. Check raw reward identity in integer subticks independently. With γ<1, discounting moves value toward earlier marks. A +10 temporary mark and −10 reversal one step later earn .1 at γ=.99 while L=0. Use γ=1 for terminal-objective experiments.

**Controls.** For linear bandit fit each legal action's centered reward by ridge on train observations with unpenalized intercept. For tabular research only, bin q exactly, time by min(5,floor(6t/T)), choose among canonical legal IDs by ε-greedy with ε declining linearly .2→.02 over training. Break ties by lowest ID, default unseen states to legal incumbent. Update Q by (target−Q)/visits^.6 with target r+γ^n max_legal Q_next and zero continuation at terminal. The assignment rules exclude deployment of this table. For masked Double DQN select next action by online argmax and evaluate with target network. Match feature access by also fitting the neural control on binned inputs if testing representation effects.

**[PPO](https://arxiv.org/abs/1707.06347).** Apply softmax only to legal unique quote representatives. Store behavior log probability and mask. For gap n set δ=r+γ^n V′−V and A=δ+(γλ)^n A′ with zero terminal continuation. Freeze advantage and value target A+V_old. For ratio R=exp(log π_new−log π_old), maximize mean

    min(R A, clip(R,1−ε,1+ε) A) − c_v(V−target)² + c_H H(π).

H=−Σπ log π over legal IDs. With A=2,R=1.4,ε=.2 the surrogate is 2.4. A single legal action has zero entropy. Empty masks at ineligible times generate no actor row. Record the sampled desired action and actual engine outcome separately. Do not train the actor as though a rejected submit was a deliberate withdrawal.

**[SAC](https://arxiv.org/abs/1801.01290).** For latent continuous offsets x sampled via a squashed Gaussian and projected to legal quote a=P_H(x), executed probability mass is ∫ over the preimage of a of density f(x)dx. Rounding, clipping, aliasing and cancel restrictions change these masses. Two distinct densities may induce identical orders. Optimizing continuous entropy can reward variation entirely inside a tick. Prefer the following discrete adaptation if entropy exploration is warranted.

    V′ = Σ legal π(a|H′)[min_j Q_target,j(H′,a) − α log π(a|H′)]
    y = r + γ^n V′
    critic loss_j = mean (Q_j(H,a)−y)²
    actor loss = mean Σ legal π(a|H)[α log π(a|H)−min_j Q_j(H,a)].

Here α is entropy temperature in ticks. Stop gradients through y and critic values in actor updates. Terminal V′=0. For equal Q and two legal choices the entropy optimum is uniform. Compare against equally budgeted DDQN before attributing gains to continuous control.

**History.** Compare four stacked eligible observations plus age and validity to a recurrent update h_i=GRU(x_i,h_previous). Use session and recovery boundaries as resets. For replay sample contiguous within-epoch sequences with 16 burn-in and 32 scored steps, disallow future padding influence, initialize from zero and mask padding. Burn-in approximates earlier history. Verify full-prefix inference separately. Require identical decisions after reset for distinct pre-gap histories with identical post-gap state.

## M7. Distributional risk and robustness

For profit L define lower-tail value at mass α by

    ES_α = max_t [t − E max(t−L,0)/α].

Away from atoms the derivative is 1−Pr(L<t)/α, so a maximizing t is a lower α quantile. Loss CVaR is −ES_α for loss −L. For a sorted finite sample use fractional mass at the cutoff. Example L=[−10,0,5,9] at α=.375 gives (−10+.5·0)/1.5=−6.667. The legacy ceil-count mean gives −5. Preserve the legacy statistic for promotion and label fractional ES separately.

For [quantile regression DQN](https://arxiv.org/abs/1710.10044) output 40 values z_i per legal action at τ_i=(i−.5)/40. With legal online choice a′ and target atoms y_j=r+γ^n z_target,j(H′,a′), minimize the mean over i,j of

    |τ_i−1[y_j−z_i<0]| Huber_κ(y_j−z_i)/κ
    Huber_κ(u) = u²/2 for |u|≤κ, else κ(|u|−κ/2).

Use κ=1 tick as a starting hypothesis. At terminal y_j=r. Compare greedy mean versus mean of two lowest sorted atoms for a 5% tail proxy. Report quantile crossings and empirical coverage. A local tail-greedy policy need not optimize episode CVaR. For the latter use raw undiscounted L and a fixed training quantile t with trajectory utility (1−β)L+β[t−max(t−L,0)/.05]. Alternate t updates on training episodes with policy updates using the whole trajectory utility, include accumulated wealth and time in state and score final L independently. β=0 recovers mean wealth. Do not combine this penalty with J in training.

**Distribution shifts.** For frozen regime probabilities p_k>0, estimated mean payoffs m_k and radius ε, consider the minimum of Σw_k m_k over probability weights with Σw_k log(w_k/p_k)≤ε. A multiplier η≥0 on the constraint and normalization gives

    w_k ∝ p_k exp(−m_k/η)
    robust mean = sup_{η>0} [−η log Σ p_k exp(−m_k/η) − ηε].

Use stable log-sum-exp and bisection on η to meet the radius. Radius zero yields the original mean. If ε≥−log(total prior mass of minimizing cells), concentrate on minima. For p=(.5,.5), m=(2,8) the value ranges from 5 to 2. Report radii 0,.05,.2 on validation and recompute within seed bootstrap draws. This exercise only reweights observed scenarios. New mechanisms require explicit stress simulation. For relative robustness use paired differences m_k computed on identical paths.

## M8. Opponent populations and strategic evaluation

Define U_ij as average own L for i against j after averaging both seats within each seed and regime. Both agents trade with outsiders, so U_ij+U_ji need not be zero. Relative payoff D_ij=U_ij−U_ji is antisymmetric on shared matches by construction. For example if both earn 12 and 8, the relative scores are ±4 while aggregate gain is 20. An opponent mixture w gives absolute value Σ_j w_j U_ij. The initial training target is .3 solo + .7 uniform over six frozen opponents. Use the same weights for every replica.

A restricted best response to a fixed rival mixture y maximizes (Uy)_i. For own mixture x, row regret is max_i(Uy)_i−xᵀUy. In a symmetric role-balanced population, column regret is max_j(Ux)_j−yᵀUx. Zero joint regret applies only to the sampled finite game. Missing match cells, including self-play, cannot be filled with zeros. Collect independent self-play seats before computing this optional statistic. For the core report pairwise outcomes only.

A possible fictitious-play study starts from the same six snapshots and averages empirical best responses with update y_next=(1−1/(k+1))y+e_best/(k+1) after k observations. Store snapshot hash, ancestry and training draws. General-sum convergence is not assumed. Compare equal total maker episodes including every response round to static randomization. Stop if worst-rival L or unseen-population regret fails to improve on independent validation. A cycle is evidence for reporting the full matrix, not evidence of a successful training algorithm.

## M9. Experimental inference

The matrix of paths is blocked by independent seed. For regime k and seed s let d_sk=L_challenger−L_incumbent. The primary variable D_s=Σ_k d_sk/7 includes all paired paths. Its sampling standard error is sampleSD(D)/√N. Equating effect/SE to 1.96+.84 gives the plan's approximate two-sided 80% power calculation. An all-constant pilot does not prove zero variance. Preserve the minimum N. With N=196 and SD=10 the nominal half-width is 1.40 ticks. The probability of also exceeding a point threshold of 2 when the true effect is exactly 2 is approximately one half. Treat the power calculation as a test against zero only.

Bootstrap seed indices once per draw and reuse across arms and all observations nested within that seed. Recompute ratios from summed numerators and denominators. With many missing denominators report availability and suppress an interval if any resample is undefined. For secondary ordered p-values p_(i), report min(1,max_{j≤i}[(m−j+1)p_(j)]). The primary result is conditional on the frozen networks. For paired retraining comparisons resample independent training pairs and market blocks separately, then average the crossed grid. Repeated members of one ensemble do not generate independent ensemble performance samples.

**Mechanism decomposition.** For class volume V and mean per-lot edge g, change in total edge is exactly

    V₁g₁−V₀g₀ = (V₁−V₀)(g₁+g₀)/2 + (g₁−g₀)(V₁+V₀)/2.

If V falls from 100 to 60 and g rises from −.5 to −.3, the +32 tick improvement splits into +16 volume and +16 unit edge. If either volume vanishes only total edge is identified. This descriptive identity does not establish causal pricing advantage. Add inventory revaluation and terminal residual from M2 before reconciling to L.

## M10. Mathematical acceptance order

1. M1–M2 accounting, causality and frozen-policy behavior must pass before collecting labels.
2. M3–M5 distinguish send, live exposure, execution and adverse selection. Validate observable support before changing a quote.
3. M7–M9 define risk measures, opponent comparisons and estimators before opening any confirmatory path.
4. M6 and optional extensions in M7–M8 need a separate failure hypothesis and independent validation. A formula alone does not justify training.

The companion plan defines exact artifact IDs, experiment populations, ranges, stage permissions and deployment thresholds. The original [Phase 2 mathematics](docs/MATH.md) and [Phase 3 mathematics](docs/PHASE_3_MATH.md) remain the compatibility reference for frozen behavior.
