# CHECK 3 · Mathematics, evidence and implementation contract

Read with [the build and decision protocol](design-history/check3.md). The [archived brief](CHECK3_BRIEF.md) contains the original hypotheses. This specification resolves the open choices. Sections 1–5 and 8–9 cover the required build. Sections 6–7 specify contingent research, with no authority to extend the initial experiment.

## 1. Findings at CHECK 2

Reviewed tree `7ccddba7c3f3c7bd3810c2bd9f7e4b22be838bd2`. The three artifacts below loaded through `agent.bundle.load_bundle`. Pin the returned canonical SHA-256 as well as the raw input file hash in future manifests.

| Artifact relative to repository | Canonical SHA-256 |
|---|---|
| `results/phase3/selected_bundle.json` | `9375a0843abcd3f62c8b8f7e94d15ad7dd9abe6adc43f11ebdebd1a69108f6a0` |
| `results/phase3/s4_tuned_bundle.json` | `20ab692327ec748f117809605c834e54179d12a66fefdd6dc45004889859e5ba` |
| `results/phase4/main/bundles/c4_quantile.json` | `114ee0b2282af606abf40b878e56febdc3334875b2f1a297c5129af8b0ae463e` |

**Decision history.** [CHECK 2](design-history/CHECK2_RESULTS.md) reports 801 tests and 204 parity episodes across six bundles. S5H uses 58 V1 inputs, 12 catalogue actions and five Double DQN networks around analytical quotes. The selected path is a frozen, pure Python inference implementation. [Phase 4](PHASE_4_REPORT.md) found a randomized mean gain of 7.4 ticks for c4 with 97.5% interval [3.3,11.4], but ES5 deteriorated by about 12.4 ticks against a 5-tick allowance. The old J values were 73.5 and 73.4. The failed gate stands. S6R gained −1.9 [−4.8,.9]. Neither unopened judge set is available for another comparison.

Changing the analytical child gave more benefit than most learner changes. The reported c4 tail had lower peak and RMS inventory than its other episodes, with much worse execution edge and revaluation. That argues for inspecting *when* inventory was acquired. It gives no causal case for reducing Q. Queue accuracy improved in an older diagnostic but extra inputs, hazard replacement, GLFT, logistic loss, larger quotes, history, privileged shaping and frozen rivals did not deliver the intended gains. See [the experiments](PHASE_4_EXPERIMENTS.md) for budgets and [limitations](PHASE_4_LIMITATIONS.md) for interpretation.

### Recomputed diagnosis

Read only `results/phase4/main/evaluate/match.csv.gz`. Filter panel=match, blank latency, two participants, then group by regime, seed and ordered lineup. Each row below summarizes **60 matches on 30 seeds**, both seats. Focal is S5H unless marked S4 (tuned). T is Tight and I is Improver. Each difference is focal minus rival. Points use integer subticks. Edge/lot is the ratio of aggregate net fundamental edge to aggregate lots. The two seat columns are average margins when the focal is seated first and second.

| Rival / market | Points | Margin by seat 0 / 1 | Lots own / other | Edge/lot own / other | Volume | Unit edge | Revalue | Liquidate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| T balanced | .383 | 5.9 / −33.1 | 77.8 / 102.6 | .801 / .850 | −20.4 | −4.5 | 8.3 | 3.1 |
| T trend | .967 | 373.9 / 347.4 | 56.2 / 104.1 | .920 / .822 | −41.8 | 7.9 | 395.5 | −1.0 |
| T thin | .183 | −45.8 / −76.4 | 67.7 / 148.4 | .282 / .382 | −26.8 | −10.7 | −25.6 | 2.0 |
| T queue pressure | .083 | −50.9 / −77.5 | 163.1 / 215.3 | .895 / .894 | −46.6 | .2 | −18.4 | .6 |
| I balanced | .183 | −40.1 / −44.2 | 59.6 / 153.4 | .664 / .499 | −54.5 | 17.6 | −4.8 | −.5 |
| I trend | .800 | 119.4 / 92.5 | 39.3 / 179.0 | .694 / .442 | −79.4 | 27.5 | 164.3 | −6.4 |
| I thin | .400 | −11.1 / −20.6 | 46.1 / 225.8 | −.192 / −.062 | 22.8 | −17.7 | −17.4 | −.5 |
| I queue pressure | .350 | −8.8 / −22.4 | 155.4 / 279.2 | .843 / .505 | −83.4 | 73.5 | −5.8 | .0 |
| S4 vs T thin | .217 | −61.6 / −51.3 | 87.2 / 137.0 | .194 / .325 | −12.9 | −14.7 | −27.8 | −1.0 |
| S4 vs T queue pressure | .083 | −56.7 / −89.7 | 167.6 / 214.6 | .863 / .889 | −41.1 | −5.0 | −26.8 | −.3 |

For means of lots n and unit edges e, decompose n₁e₁−n₂e₂ exactly as (n₁−n₂)(e₁+e₂)/2 + (e₁−e₂)(n₁+n₂)/2. Add Δf_reval and Δf_liq to recover mean margin, up to displayed rounding. Report a missing unit split when either total volume is zero. In thin vs Improver both sides earned negative fundamental edge per lot. Lower volume helped the decomposition there. Chasing every fill is dangerous. S5H's cancellation averages vs Tight were 199.3/144.7 in thin and 198.7/180.5 under queue pressure. S4's corresponding figures were 157.1/142.2 and 244.9/186.8.

These rows reveal associations. They lack per-side queue residence, counterfactual missed executions and event sequencing. They cannot identify the value of a cancel or the profits on additional fills. Even a paired seed preserves only the exogenous scenario after quotes diverge. Collect live duration from venue acceptance to removal for **diagnostics only**, and observable age from send for inference. Count prevented replacements by comparing the parent's intended action and the executed reconciliation on the same prefix. Separate actual terminal effects of paired branches from the gross edge of observed fills.

## 2. State, units and exact objectives

Use the local [configuration](../configs/research-phase4.toml), [domain](../src/aegismm/domain.py), [engine](../src/aegismm/agent/engine.py), [scorer](../src/aegismm/evaluation/scoring.py) and [attribution](../src/aegismm/evaluation/attribution.py). One tick has S=100 subticks, tick value 0.01, and one lot at price p transfers pS subticks. Maker/taker fees are 10/20 subticks per lot locally. Side d=+1 buys and −1 sells. Prices are integer ticks, midpoints may be half ticks, times are integer μs with seconds for variance and decay. Nominal submit/cancel delays 2 ms, book/trade 5 ms, ack 3 ms and fill 6 ms are **simulator settings only**.

Iₜ contains delivered sequenced messages through decision time t, own reconciled ledger and order state, own actions and timers, public instrument data and permitted clocks. The agent sees a delayed estimate of the venue. No true queue, F, synthetic parameters, regime, owner class, undelivered event, rival ledger or future mark. Identical Iₜ and private RNG state must give identical actions.

### Accounting and partial fills

For each execution j of v lots with signed **total** fee f_sub, update q by dv and cash in subticks by −dvpS−f_sub. At any common mark m, wealth in ticks is C_sub/S+qm. Move the mark between events using the inventory held before that move. At each execution update the ledger at the new mark. Thus, starting flat,

```text
X = (W_liq,sub − C₀,sub) / S
  = Σ [dⱼ vⱼ (mⱼ−pⱼ) − fⱼ,sub/S] + Σ q_before Δm + R_liq
R_liq = X − [(C_T,sub−C₀,sub)/S + q_T m_T].
```

Use F as m only in evaluator attribution. R_liq is signed and added, unlike the positive cost convention of `Liquidation.liquidation_cost`. Clone the final book, unwind executable depth with taker fees, value remaining signed qᵣ at qᵣm_ref−|qᵣ|stress with half-tick rounding per `local_v2`. Nonzero terminal inventory without a valid reference is unscorable. Check cash in exact integer subticks, mark decomposition within 1e−7 tick and liquidation once.

Fixture with a two-lot order filled in two parts for ledger testing only. Buy one at 99 when m=100 and one at 99 when m=101, each fee .1. Mark remains 101 and both sell at 100 with taker fee .2 each. Cash gain 1.4 ticks = 2.8 edge + 1 revaluation − 2.4 residual. Mirror by reversing sides and reflecting around 100. Test partial depth, signed rebates, nonzero initial cash and missing reference. Never sum overlapping markouts into wealth.

### Intervention and signs

Use the 250 ms **decision** window B=1 for a qualifying execution at t < fill_ts ≤ t+250 ms. Primary forecast mark is the last valid public midpoint at or before t+5 s, consistent with `agent/features.py`. Require same epoch, configured maximum age and a watermark before resolving. Censor missing/stale/end marks. Also log fill-relative .25, 1 and 5 s public and F markouts separately to diagnose transient versus persistent selection. The latter clocks start at each fill. Do not switch target based on hidden regime.

```text
P = Pr(B=1 | Iₜ, do(a))
α = E[m_H−mₜ | Iₜ]                        reference forecast
ℓ = −E[d(m_H−mₜ−α) | Iₜ, do(a), B=1]
μ = d(mₜ+α−p) − fee − ℓ
E[B · realized net edge | Iₜ, do(a)] = P μ.
```

For mₜ=100, α=.2, buy at 99 then mark 98 gives ℓ=2.2 and μ=−1.1. Selling at 101 then marking 102 gives ℓ=1.8 and μ=−1.1. A buy marking 101 gives ℓ=−.8 and μ=1.9. The engine shrinks signed residuals then clips the estimated loss into [0,L_cap]. This discards favorable selection and may understate extreme loss. A model for net μ replaces the whole expression. A direct expectation for B×edge already includes P. Never add the forecast, loss, fee or execution probability twice.

## 3. From inventory control to executable quotes

**Continuous benchmark.** With constant inventory q and Gaussian change of variance Vτ, the exponential-utility certainty equivalent of terminal marked inventory is qm−γq²Vτ/2 from the normal moment generating function. Write κ=γVτ in ticks per lot² with unit lots, V in ticks²/s and τ=min(remaining,tau_cap) in seconds. Acquiring one lot changes risk by κ(q+.5), selling by κ(−q+.5). The midpoint of the two indifference prices is m−κq. For an exponential arrival A exp(−kδ), maximize exp(−kδ)[1−exp(−γ(δ−c))] for cost c. Differentiation gives exp(γ(δ−c))=1+γ/k. Half-width is κ/2+log1p(γ/k)/γ, limit 1/k as γ→0. V=0 removes diffusion risk. Integer prices, FIFO, conditional fills and limits invalidate the continuous optimum as a venue theorem. Keep S2 as a control.

**Discrete parent.** S4 enumerates withdraw, join, one tick deeper, one tick inside, and keeping a working order, subject to capacity and legal prices. The tuned artifact has policy ID `s4_joint`, γ=.006, τ cap 60 s, min_obs=30, min_gain=0, hysteresis=0 and residual loss. Instantiate by policy ID. The raw config's `joint` field alone does not identify dispatch. Model probability uses side, signed distance clipped to [−1,2], depth bucket 0/1–3/4+, and kept flag. With prior weight a,

```text
p_side=(k_s+.5)/(n_s+1)
p_dist=(k_d+a p_side)/(n_d+a)           same side, distance and kept
p_cell=(k_c+a p_dist)/(n_c+a).
```

Readiness checks n_d. A retained order subtracts own size from level depth. This approximates external depth, which can include orders behind it. Unsupported candidates are skipped. If a quoteable side lacks support the parent falls back to S3. Preserve that behavior. S4Variant's hazard path still consults count support. Improver improves both sides when the external spread is ≥3 and stops adding inventory at |q|≥6. Its external-touch helper can fall back to the displayed own price. RefillResponder steps back on z>.5. Neither provides an independent causal estimate of opportunity value.

**Joint fill calculation.** For one proposed bid and ask, the execution indicators can be dependent. Let b,a be fill probabilities and u their intersection. The probabilities of neither, buy only, sell only and both are 1−b−a+u, b−u, a−u, u. Expanding (q+B−A)² gives

```text
EΔR = κ [ q(b−a) + (b+a−2u)/2 ]
G   = b μ_b + a μ_a − EΔR
max(0,b+a−1) ≤ u ≤ min(b,a).
```

The lower Fréchet bound minimizes G for κ≥0. Using zero for u overcharges κu and becomes infeasible when b+a>1. Example b=.8,a=.6,q=2,κ=.1 gives minimum u=.4 and EΔR=.07. At b=a=u=1 risk change is zero. At b=0,a=1,q=2 it is −.15. Use zero probability for a withdrawn side in the **proxy**. Consider only strictly ordered pairs. Keep when its value including continuation matches or exceeds the alternative, and prefer withdrawal if every available incremental value is negative and there is no material residual exposure. A risk-reducing sale may be rational even at negative immediate edge.

**The live execution correction.** `orders.working` includes SENT and LIVE. `exposure` also includes CANCEL_PENDING. During `engine._reconcile` a LIVE order may become pending and a replacement can be sent in the same call if tokens, credit and capacity permit. A SENT order waits. With 302 ms cancel latency a new order can trade before the old cancel. At q=8, Q=10 and one bid pending, one new bid can be approved and both fills can bring q to 10. At q=9 the new one is barred. Withdrawal can still fill. Verify both orderings of report delivery, duplicate reports and rate denial.

For all one-lot executable interests i, including pending residuals, let Bᵢ be the additional fill indicator and dᵢ its sign. With known starting inventory,

```text
EΔR/κ = q Σ dᵢPᵢ + ½Σ Pᵢ + Σ_{i<j} dᵢdⱼ Pr(Bᵢ=Bⱼ=1).
```

For a conservative bound use upper intersections on same-side pairs and lower on opposite pairs. With several orders those pairwise extrema need not be jointly attainable. If true starting position is uncertain, retain E[q Bᵢ] in place of qPᵢ and account once for already executed but undelivered fills. No marginal formula identifies that joint law. The exact action value is the conditional expectation of terminal liquidated wealth under the reconciliation and continuation policy, or of its specified risk-adjusted objective. A one-clock G omits delayed fills, the q times endogenous mark move, subsequent decisions and market responses. Use paired terminal replay for those effects. Neither arm alters the engine to fit the proxy.

## 4. The two executable rules

These are deliberately small hypotheses about mispricing priority. All constants below are frozen **research choices**. They are neither measured treatment effects nor venue facts. Use the calibrated parent P and G in §3, `View.loss` and `View.dist` in both arms. Quote size one on each active side. Do not infer an external competitor from an unconfirmed own quote.

### Shared contract

1. Compute the parent once. For a known numeric fault in required inputs, probabilities outside [0,1], negative variance, invalid model score or nonfinite quote, return an empty `Quote` with a counted fault, making the episode ineligible. Catch only identified arithmetic faults. Unhandled programming errors should fail tests. At startup reject missing required capabilities. With temporary feed faults, engine recovery takes precedence.
2. Require a valid S4 result, both touches present and ordered, valid context, no reduce-only caps, no SENT or cancel-pending interest on either side, no recent ambiguity from a gap, and available tokens above the cancel reserve. For the gap rule reset on epoch change and require two fresh decision views in that epoch before any intervention. Wrap this small state outside the pure function. The first view only initializes. Handle stale market data exclusively through the existing engine gate.
3. Change at most one price by exactly one tick. No new side if parent withdrew. Require the opposite side to be either absent with no working order, a fresh parent order, or unchanged at its confirmed live price. Reject a proposal causing a cross with the displayed opposite touch, the other desired order or an outstanding own order. Verify exact integer type, band, one lot and capacity for new orders. Keep can reuse its existing reservation. For a risk-increasing side require |q|<6, i.e. skip if d·q≥6. Inventory reduction remains possible.
4. Require support for the complete baseline and alternative pair including kept status. For the modified side require at least 30 observations in both actual cells, beyond the parent distance-pool check. Compute G₀ and G₁ with identical opposite input. Never compare a one-sided score with a two-sided score. Check the recomputed baseline matches parent metadata to 1e−9 tick. If the parent is on a fallback path, pass it through. Record unsupported, ambiguous and rejected reasons.
5. For zero eligible proposals keep the parent. Compare eligible changes by largest positive adjusted Δ, then lower |q+d|, then BUY. Retain baseline on ties with it (ε=1e−12). Pass all decisions through `AgentEngine.finish`. `ctx.credit_lots` is only a midpoint proxy, so exact credit remains the gate's job. Record if the intended action was denied. No raw engine access inside the rule.

### R · retain_v1

Only a confirmed LIVE lot at its displayed touch, displayed size ≥2, age from send ≥.25 s, whose parent wants a one-tick move away from that live price in either direction. Require nonnegative standalone keep edge after marginal risk, μ_keep−κ(dq+.5)≥0. This avoids preserving a stale loss just to save a message. Use the present live price instead of the parent's replacement if

```text
b(age) = .02 × min(age_seconds / 1.0, 1)       ticks per decision
Δ_R = G_keep − G_parent + b(age) > ε.
```

The bonus is a capped proxy for value *beyond* the current fill window. Current-window keep probability already reflects average priority. Do not additionally subtract a queue reset cost or count avoided messages as P&L. Age from send is an imperfect proxy for resting age, especially under latency. If age=.5, G_parent=.120 and G_keep=.114 the adjusted gain is .004 tick. At age=.25 it is −.001. A .021 disadvantage always loses. With bonus zero the original optimizer should prevail. Log raw gaps and break-even bonus by age without using sensitivity plots to retune. A false positive may leave a quote exposed to adverse selection.

### S · step_v1

Only on a fresh side with zero executable interest there, no live order, spare capacity, parent joining its touch, displayed same-side depth ≥4 lots and spread ≥2 ticks. Step p₁=p₀+d, leaving the other desired side unchanged. A one-sided step in a two-tick spread is legal if the pair remains ordered. Two simultaneous steps could lock the book. Require μ₁−κ(dq+.5)>0. On this deep-queue subset only, test whether the count model understates the benefit of jumping the queue. Keep p₀'s probability and multiply **only the new fill odds** by 1.5.

```text
P₁* = 1.5 P₁ / (1 + .5 P₁)
Δ_S = G(pair with P₁*) − G_parent.
Act only if Δ_S > .005 tick + ε.
```

The odds multiplier is a bounded sensitivity assumption with fixed points 0 and 1. Report both raw and adjusted G. The tuned bundle's fresh deep buy join cell estimates .0275 from 8,334 windows, and its fresh inside buy estimates .2135 from 7,528. The latter pools different states. Raising it to about .2895 may overestimate actual execution. Measure calibration drift, realized edge and rejection rate on changed decisions. If the parent already stepped, this arm cannot claim credit.

Ignoring opposite fills for illustration, let e be join net edge after marginal risk and c the edge sacrificed to step (one tick plus the change in conditional loss). Then gain=(P₁−P₀)e−P₁c. For e>c the required P₁ is greater than (P₀e+buffer)/(e−c). For e≤c and nonnegative join value, reject. At e=2,c=1,P₀=.30,P₁=.65 the unbuffered gain is .05. At e=1.12,c=1,P₀=.0275,P₁=.2135, raw step value .02562 loses to .03080. Adjusted value about .03472 still fails the .005 buffer. At e=1.13 it passes the buffer while raw step still loses. Use the full pair calculation in code because the joint bound changes at b+a=1.

```text
decision(view, parent, model, rule):
    validate numeric inputs or withdraw with fault
    if parent fallback or shared prerequisites absent: return parent
    baseline = reconstruct_pair(parent, view, model)
    choices = []
    for d in (BUY, SELL):
        proposed = eligible_single_change(rule, d, baseline, view)
        if proposed absent or unsupported or illegal: continue
        delta = adjusted_value(proposed, rule) - baseline.G
        if delta > buffer(rule) + epsilon: append choice and raw diagnostics
    return best legal change with deterministic ties, else parent
```

Tests must include both signs, adverse loss flips, near-capacity keep, spread one, spread two, only own lot visible, empty depth, fresh versus stale view, no support, odds extremes, both sides eligible, locked pair, one-sided parent, disappearing quote, aborted cancel and zero-parameter parity. Repeated calls to the pure function cannot mutate the parent, model, clock or RNG.

## 5. Numerical and engineering audit

File names below refer to [the source tree](../src/aegismm/). Reproduce the defects with tiny fixtures. Preserve the legacy pathway whenever output could differ. Record whether historical inputs actually exercised each bug. No inference about historical P&L follows from a synthetic failure.

| Finding and status | Reproducer and expected behavior |
|---|---|
| **C27 initialization defect reproduced**, `agent/competition.py` | Set BUY levels to {100:3}, register CIDs priced 100 and 99 via `_track`. Current (traded,known) is (True,True) and (False,True). Seventh positional field is traded. Use explicit `traded=0, known=self._visible(...)` in a repaired version. Expect (0,True),(0,False). Test types as bool equals 0/1 in Python |
| **Queue lifecycle unresolved**, same file and `agent/research.py` | Check re-anchoring of SENT after invisibility, same-time ordering, the 100 ms late-fill grace, `_only_filled` disappearance, repeated `z()` reads that call `_own_fills`, and own-only touch fallback. Unknown whenever a comparison cannot distinguish self from external changes. No action depends on this tracker in R or S |
| **Derivative mismatch by inspection**, `quant/queueing.py:HazardModel.fit` | At z=31,e=1,y=0, clipped objective locally constant, supplied score exp(30). Check finite differences around ±30 and well inside. Record saturation counts before attributing any impact. Correct in a new fit version only, see §6 |
| **Panel collision reproduced**, `evaluation/p4_stats.py` | Build two panels with otherwise identical AB and BA at one seed. Give one A in panel X a hard failure. Panel Y alone yields two valid matches. Pooled legacy result yields zero because the reduced twin key drops panel. Diagnostic pairing must preserve both Y records and quarantine X. The full evidence gate still fails |
| **Missing twins and empty evidence**, `p4_stats.head_to_head`, `phase4._validate` | Empty input raises ValueError today. Global seat counts can hide missing per-seed reversals. Test AB on seed 1 and BA on seed 2, duplicated seat, one surviving seed, all invalid. Persist an incomplete outcome with reason and no fabricated CI. Check task inventory before statistics |
| **C28 partial historical coverage**, `p4_config.py`, `phase4._register/_claims` | Test an old unpublished development claim renamed as a judge, inclusive endpoints, parallel claimers and a crash after spending. Protect prior reserves and bind openings to code, config, participants and actual task list |
| **Gate invariant**, `agent/engine.py, orders.py, risk.py, ledger.py` | Randomly interleave submit, ack, partial, cancel, rejection, recovery and snapshot. Require q−Uₐ≥−Q and q+Uᵦ≤Q, including SENT/LIVE/pending. Cash_sub+credit_sub−reserved_buy_sub must cover each new buy including positive fee. Check priority token reserve, terminal caps, ledger conservation and exactly-once cleanup |
| **Capability limitation**, `adapters/contract.py, official.py`, `agent/bundle.py` | Reject absent private fills, required depth/trades/snapshots, inconsistent units, tick, clock or horizon at startup. Never fabricate data. A compatibility fallback needs its own validated contract. Keep official adapter unimplemented until supplied |
| **Schema and numeric invariants**, `agent/catalog.py, observation.py, selector.py, rl_policy.py` | Old bundle output must match on valid inputs. Reject reordered feature names, invalid shape, scale≤0, NaN/Inf, tampering, mask mismatch or unknown version. A new policy gets its own manifest and action semantics. A known runtime numeric failure causes a counted withdrawal |
| **Timing and information invariants**, `rl/environment.py, rewards.py, dqn.py, extensions.py`, `evaluation/runner.py` | Compare two identical delivered histories with changed F, rival ID, future messages and withheld fills. Require equal actions. Test gap, stale feed, resync, skipped clocks, duplicate close and final reward reconciliation. Private attribution never crosses the agent import boundary |
| **Resource hypothesis**, `evaluation/bench.py` | Benchmark actual full decision path and event processing separately with same fixture, warm-up, host and sample length. Record max as well as percentiles. Check default S5H sample from clean build and candidate research sample on identical inputs. The reported ~.34 ms S5H p99 and ~16.5 s demo are reference measurements |

### C27 oracle and limits

Venue truth is a test observer only. Establish initial ahead A=3, own size 1. A trade of 2 leaves A=1, the next trade of 1 reaches the front without filling us, and a further trade fills our lot. Append behind, cancel ahead/behind, replenish at the same price, move through the quote, re-enter depth and reset the feed epoch. Replay trade-before-book, book-before-trade, multiple equal timestamps, delayed private partials, lost/duplicate reports, empty depth and pending cancels. Never deplete twice for a trade and its book update. On unresolved ordering report uncertainty. Reads must be idempotent. A sent order has no guaranteed priority before acknowledgement. Do not restore exact rank simply because a level reappears.

Under a confirmed FIFO anchor, aggressive volume v consumes min(v,A) ahead then min(ours,max(0,v−A)) own lots. If c of E external lots cancel uniformly, K ahead cancellations have probability C(A,k)C(E−A,c−k)/C(E,c) for max(0,c−E+A)≤k≤min(c,A). E[K]=cA/E for E>0. With A=3,E=5,c=2 the possible remaining ranks are 1–3 and expectation 1.8. Uniformity is an assumption. Propagate extrema over all admissible histories when the order is uncertain. If anchoring is lost, report unknown. Compare MAE and interval coverage on identifiable events and the fraction withheld. Cleaner prediction alone cannot authorize a policy.

## 6. Conditional analytical research · deferred

A2 and A3 are designs for a **new** study when the required report identifies a specific limitation. Do not fit them during the first build.

### Queue and fill models

With unit Poisson arrivals of rate λ and exposure H seconds, fill needs A+1 trades. P=1−exp(−x)Σ₀ᴬ xʲ/j!, x=λH. Raising A by one subtracts exp(−x)x^(A+1)/(A+1)!, while ∂P/∂H=λ exp(−x)xᴬ/A!≥0. At A=0 use −expm1(−x). P→0 with H or λ and →1 for fixed A and growing x. Average over uncertain A. Plugging in its mean fails because the function is nonlinear. A deeper queue may empirically predict higher flow intensity. Monotonicity assumes constant intensity. A finite transient generator Q with absorbing fill rate vector f gives incidence ∫₀ᴴ ν exp(Qt)f dt. At rank zero a cancellation cannot fill the order. With competing removal, one minus survival counts both exits. Defer compound-volume generators and runtime matrix exponentials.

For constant independent fill/removal hazards λ,ρ use λ/(λ+ρ)·[1−exp(−(λ+ρ)H)], zero for zero total. A deterministic live cutoff truncates H. For latent hazard with z=xᵀβ, exposure e in seconds, event y, minimize mean[e exp(z)−yz]+r||Dβ||², D diagonal, intercept excluded. Gradient mean[(e exp(z)−y)x]+2rDβ, Hessian mean[e exp(z)xxᵀ]+2rD. Use finite line search rejecting steps outside a declared safe log-rate domain. Never evaluate one objective and differentiate another. Reject negative/nonfinite exposure, positive event at zero exposure, invalid dimensions and rank failures. A zero-exposure non-event carries no information. Use central differences for interior cases and explicit boundary tests. Independent censoring is doubtful for a policy deciding to cancel.

**Preferred A2.** Compare the parent counts against a fixed-window logistic model for the reconciled action actually attempted. Separate new and keep, with features intercept, signed distance, log(1+displayed external depth), kept, log(1+age_s), spread, d×flow, d×imbalance and √(V·.25). Include an audited queue estimate and its validity flag only in a second isolated comparison. Fit scaler on training only. Logistic p=σ(z), score mean[softplus(z)−yz]+r||Dβ||², gradient mean[(p−y)x]+2rDβ and Hessian mean[p(1−p)xxᵀ]+2rD. Use r=.001 after scaling as an initial fixed value. Stable softplus is max(z,0)+log1p(exp(−|z|)). Check sigmoid extremes and constant columns. For a complementary log-log model p=1−exp(−u), u=H exp(z), the scalar score derivative is (1−y)u−yu/expm1(u). Do not add a latency correction to a decision-window estimate already including submission delay.

Build labels using the explicit interval in §2, one row per CID and window. An outright post-only rejection is a known zero. Never count gate-blocked submissions as sent. Record true competing cancellations under the realized policy as zero if known unfilled through removal, and retain a separate interrupted label for comparison with legacy exclusions. Unknown via gap, unresolved watermark or episode end is censored. For k observed successes among n known and u unknown, report [k/(n+u),(k+u)/(n+u)]. A window starting with pending exposure needs a separate model. Avoid selecting only surviving orders. For randomized experiments log propensities over legal actions and reject unobserved support. A first eligible paired branch targets that state distribution only. Validate calibration on fresh whole-policy runs with seed splits, reliability by action and depth, log loss, Brier, fill-conditioned edge, coverage, P&L and tail. Do not change probabilities and conditional edge in the same ablation.

**Fully probabilistic alternative.** Estimate P by the logistic model and conditional net μ by ridge regression on filled windows with the same features and dα. Normal equations are (XᵀX+n rD)β=Xᵀy. Train an independent direct regression of B×edge as a comparator. On fresh unencumbered pairs maximize G from §3 over legal one-lot choices with the conservative joint bound, incumbent tie preference and explicit withdrawal. For unsupported states use the parent. If an audited queue model replaces the displayed-depth feature, test it alone. If adding a beyond-window continuation term, difference its paired future value **after** the same window and remove any wealth already scored. The cleanest check is the full paired terminal difference. For count-free eligibility start a separate plain S2 fee-adjusted control with no beta, loss buckets, learned count support, table fallback or learned child. Build an independently versioned formula-only policy with continuous logistic and ridge weights only if permitted. Use withdrawal for unsupported states. Refit on new legal probes and rerun parity, calibration, selection and both judges. Existing S4Variant cannot certify this path.

### Adverse selection and state

For a binary informed/noise toy model with prior π and likelihoods l_I,l_N of a fill on this side, posterior π'=πl_I/[πl_I+(1−π)l_N]. A zero denominator means no support. With unbiased noise and an adverse informed move h ticks, expected loss is π'h. A classifier only helps if its posterior changes economically marginal actions. Brier .245 vs .247 is about .81% relative skill. A .2-tick better conditional estimate at P=.1 moves the value by only .02 tick and may change no decision. Compare unconditional α, signed residual, direct conditional net edge and expected contribution separately. Use the same five-second horizon for comparability and inspect shorter fill-relative horizons for sparse or fast markets.

For diagnostics keep attempt intensity λ fixed and reassign fractions 0,.1,.25,.5 from noise to informed using common random uniforms. Separately hold noise fixed and add informed attempts at matched incremental rates. Report attempts, actual trades, lost noise lots, signed edge, revaluation and residual. Replacement mixes opportunity loss with selection. Added attempts can change prices and depletion. Neither alone identifies classifier profit. A two-state hidden-pressure filter would predict π⁻=p₀₁(1−π)+p₁₁π then apply Bayes to delivered flow and spread only. With π=.2,p₀₁=.1,p₁₁=.8 and likelihood ratio 2, π⁻=.24 and posterior ≈.387. Defer unless it beats simple observed flow out of sample. Reject hidden regime switching and unaudited event-triggered cancellation. The latter changes rate use, exposure and decision times.

### Liquidity risk

For marginal exit costs c⁺ᵢ=m−bidᵢ+fee_t and c⁻ᵢ=askᵢ−m+fee_t in ticks per lot, exclude known own size. Walk visible levels by lot. Let L(q) sum first |q| costs on bids for longs or asks for shorts, L(0)=0. At insufficient depth use a predeclared conservative marginal cost at least the last visible one, with missing-state flag. No invented executable depth. A proxy is R(q)=κ q²/2+λL(q), λ≥0. For q>0 buying adds κ(q+.5)+λc⁺_{q+1}, selling adds κ(.5−q)−λc⁺_q. For q<0 exchange bid/ask roles and replace q by |q|. From zero either direction pays κ/2 plus the respective first cost. For q=−1 to +1 the quadratic difference is zero and exit change λ(c⁺₁−c⁻₁). For joint fills sum the four probabilities times actual R(q')−R(q).

At a fixed book, nondecreasing costs on each side and c⁺₁+c⁻₁≥0 imply discrete convexity because successive slopes never decrease through zero. Different depths by sign preserve this. A cheaper second lot than the first or changing the book with q can break the proof. The proxy is a control penalty, never another charge to realized P&L. Use V_eff=V+Var(forecast error)/τ only for additional independent uncertainty over τ>0. Correlated uncertainty needs covariance and V may already contain it. Compare the unchanged parent, only incremental variance, only λL and only a risk-increasing-side veto when visible exit depth is insufficient. Diagnose tail by pre-fill inventory, exit depth and direction. Reject each variant if it only withdraws, reduces activity below the floor or fails paired economics. No smaller static Q.

## 7. Conditional RL and population design · deferred

**B1 only after a measured decision problem.** If an analytical policy meets the goal, stop. Otherwise require evidence that conditional intervention benefits change sign across observable states and simple rules leave material gains. A future study could compare the identical analytical parent against a masked two-action Double DQN selecting parent or one admissible intervention. Do not add an unconstrained price action. Version the state, normalization, menu, mask, tie order, fallback and weights. Never repurpose S5H's 58 fields or 12 action indices. Reuse `agent/catalog.py`, `observation.py`, `selector.py`, `rl_policy.py` and `bundle.py` as contracts. Compare exported pure Python predictions, masks and final orders on held-out transcripts with the training implementation.

**Partial observation and timing.** The state includes an unobserved venue and private opponent process. A delivered history induces a belief. A finite feature vector is an approximation. Include normalized q, hard capacities, pending flags, ages, public depth and spread, flow, V, remaining time, each action's P, μ, G and availability. No privileged observation. Between choices i and i+1 separated by nᵢ clocks, let Pᵢ be cumulative marked gain in subticks. Reset at zero. The last boundary is exact terminal settlement, replacing the mark.

```text
rawᵢ = (Pᵢ₊₁ − Pᵢ)/S
rᵢ = rawᵢ − λ_q ∫ (q/Q)² dt − λ_m Δmessages
a* = argmax over legal a of Q_online(o',a)
target = rᵢ + (1−done) γ^nᵢ Q_target(o',a*).
```

Use γ=1 and zero penalties in the first economic comparison. Then Σraw=X even across skipped decisions. With discounting aggregate intermediate rewards as Σⱼ γʲrᵢⱼ, which differs from discounting only at grouped boundaries. Legacy Phase 4 used .99 and shaping. Preserve that configuration for legacy reproduction. If marks go 0→100→−30 subticks, rewards 1 and −1.3 sum to −.3 tick. An illegal action worth 100 loses to a legal action worth 2. With next target value 1.5, r=.4, γ=.9 and n=2 the target is 1.615, terminal .4. Do not call argmax on a terminal empty mask. At a nonterminal empty mask fail closed. Any optional potential term γⁿΦ'−Φ telescopes with consistent discounting and zero endpoints. Privileged shaping stays isolated and separately tested.

A future five-replica ensemble can allow an intervention only if legal, economically admissible and mean predicted advantage over the parent minus one ensemble SD exceeds .05 **return ticks**. Dispersion is a heuristic, not a confidence bound. Parent wins ties. Log changed decisions, matched single-override continuations and full-policy gains across training replicas and market seeds. An ensemble is one deployed rule. Do not count its members as independent market samples. Reject if the no-RL arm is equally strong after costs.

**Distributional alternative.** For quantile levels τᵢ=(i−.5)/K use δᵢⱼ=r+γⁿ(1−done)Z⁻ⱼ(o',a*)−Zᵢ(o,a). Minimize the pairwise average of |τᵢ−1{δ<0}|·Huber_h(δ)/h with quadratic half-square through |δ|≤h and linear continuation h(|δ|−h/2). Select by mean to start. Cost scales as K² per target. A lower-tail greedy action need not optimize static episode ES. Prior tail-greedy results lost too much mean. For future constrained training the lower profit tail is max_η [η−E(η−X)₊/α]. A floor b yields Lagrangian E[X]+λ(ES−b) with λ≥0 minimized in λ and maximized in policy. Increase λ when ES<b, projecting to nonnegative values. This needs episode-level samples and independent tail evaluation. Defer QR, recurrent networks, PPO and SAC unless B1 exposes a specific deficiency.

**B2 competitive rewards.** On a shared clock, margin rewards are ΔP_own/S−ΔP_other/S, with both final corrections exactly once. Points reward is zero until termination then 1, .5 or 0 from integer comparison. A mixed reward is a fixed convex combination after explicit scaling. Opponent ledger is evaluator/training only. Solo has no opponent and needs its own loss. Example A earns [20,20,20] vs [21,21,21], B earns [2,2,2] vs [1,1,1], C earns [15,0,0] vs [0,1,1]. A leads own profit, B leads points, C leads mean margin. These rankings differ with no accounting error.

Use frozen-rival training before any response oracle, holding learner, action space, initial weights, seed schedules, balanced seats and total interactions fixed. One future budget could be five replicas × 2,000 episodes per arm, equal focus on solo and competition, uniform competition among fee-aware S2, S4, S5H, Tight and Improver. Compare absolute and relative reward first. No population change in this comparison. In a separate study compare a fixed mixture against one response round replacing half of competitive draws with historical checkpoints, keeping the same budget, frozen analytical controls and a new opponent family withheld. Domain randomization uses training bounds only. Compare nominal, unseen and adverse shifts separately. Never expose a regime or opponent ID to the policy.

For matched two-player margin payoffs Mᵢⱼ=E[Xᵢ−Xⱼ], a zero-sum row mixture maximizes v subject to x≥0, Σx=1 and xᵀM≥v1ᵀ. The column dual minimizes w with My≤w1. Restricted gap=maxᵢ(My)ᵢ−minⱼ(xᵀM)ⱼ. With M=[[0,2],[−2,0]], both choose row/column one at equilibrium, gap zero. Check seat symmetry before imposing antisymmetry. Absolute profit payoffs need not be zero-sum. Stop after one response round or earlier if no new best reply improves margin by 2 ticks on development. Report cycles, error bars and unseen opponent performance. No claim about unrestricted exploitability, no opponent lookup or runtime mixture. Whether self-play helps remains an empirical question.

## 8. Statistics, ranking and evidence tests

**Match construction.** For each task store study, stage, panel, market seed, regime, flow, perturbation, role-specific latency, ordered bot instance IDs, policy and bundle IDs, seat, episode digest and both integer outcomes. Assert exactly one row per expected bot and seat, same task digest within a match, names in lineup order, required checked fields and both seat orderings per non-self rivalry. Check solo separately. Normalize focal and rival roles **after** validating participants. Align policies by (stage, panel, seed, regime, shock, latency by role, rival, focal seat), never by literal lineup across different focals. Fail on foreign rows. A missing task cannot disappear through an inner join. In the row-only report list invalid cells and both seat twins without erasing them.

Let X and Y be terminal own and rival ticks. Use margin M=X−Y and points W=1{X_sub>Y_sub}+.5·1{equal}. Report wins, ties and losses separately. For linear metric g let D_s be the equally weighted within-seed mean of g_candidate−g_incumbent on the same cells. Then Δ=mean_s D_s. For nonlinear metrics compute each policy's full statistic **inside each shared resample** and take the difference. Do not take ES of differences or average per-seed ES. Implement resampling by integer seed multiplicities if sorting all rows 10,000 times is slow. Validate against direct row expansion on a toy panel.

Use `quant/tail.py:fractional_es` or an equivalent test. For ascending profits x₁…xₙ, h=.05n, k=floor(h),

```text
ES₅ = (Σᵢ₌₁ᵏ xᵢ + (h−k)xₖ₊₁)/h.
```

If h<1 this equals the worst observation. For 30 rows whose two worst are −10 and −4, ES₅=−8. The legacy ceiling average is −7. Report both with names. For an old-style J report mean X−.5 max(0,−ES_legacy)−2(mean RMS)²−.01 mean fills. Do not optimize it. RMS is the mean across episodes of the runner's sampled √mean(q²) within each path. Report exact time-integrated q² separately. Uptime is the runner's eligible two-sided sample fraction before final cancellation. Distinguish fills from lots.

**Selection only.** First discard infeasible candidates as in the root protocol. Among eligible candidates report the Pareto frontier for core (X,M,W) with higher better, using componentwise ≥ and at least one strict gain. Use common core cells only. For a transparent sensitivity analysis set zᵢ=(Xᵢ/2,Mᵢ/5,Wᵢ/.05), using the protocol's practical scales. Subtracting S5H from each policy before scaling leaves regret unchanged. For weights w≥0 summing to 1,

```text
Rᵢ = max_w max_{j feasible} w·(zⱼ−zᵢ)
   = max_k (max_{j feasible} zⱼₖ−zᵢₖ).
```

The last step holds because a linear function on the simplex reaches a maximum at a vertex. Drop dominated arms before tie breaking. A single feasible arm has zero relative regret and still must beat the incumbent through both gates. For already scaled rows A=(1,.1,.7), B=(.6,.7,.6), C=(.2,1,.3), regrets are .9,.4,.8. B wins. D=(.5,.5,.5) is dominated by B. Multiplying the **margin** coordinate by .1 makes A's regret .09. This illustrates why scale choices must precede evaluation. Uniform core weights are an assumption. As diagnostics recompute worst rival and worst regime by allowing the entire cell mixture to concentrate on each, and show leave-one-rival-out estimates. Do not select on those additional plots.

Historical aggregate rankings illustrate the problem. c4's 113.5 ticks and .565 points versus Improver's 66.8 and .625 give opposing preferences. S5H's 97 and .433 trail c4 on those two summaries, yet c4 failed the original tail criterion. Rivals differ across those averages. No valid common-panel regret winner can be inferred from them. If a real score appears, implement its version against an organizer example and register a fresh study. Do not recalculate a new acceptance rule on either judge split.

**Gate fixture.** Fabricate complete two-seat records for a passing dataset plus a pure metric-level passing fixture. In the latter use core, nominal and stress own X=100, ΔX=+3 [1,5], ΔM=+4 [1,7], ΔW=.06 [.01,.11] overall and weak, ES=−20 with Δ=+1 [−2,4], RMS=1.5 with Δ=0 [−.1,.1], uptime=.7, lots 100 vs 100, every subpanel ΔX=+3 and ΔW=.06, valid manifests, clean safety, p99=400 μs, sample 20 s. Mutate one field at a time for every requirement. Include primary L=0, ΔW=.04999, tail L=−5.001, uptime=.499, zero incumbent lots, missing rival, lost twin, nonfinite opponent, broken seal, p99=1,001 and build time exactly 180 s. Check inclusive boundaries separately. Assert each failure is named and prevents the next split. Ensure a failed integrity test cannot be masked by an attractive economic result.

## 9. Dispositions, sources and defense

| Original sections | Decision and reason |
|---|---|
| 0–2 | Accept causal boundary and exact settlement. Revise attribution to separate volume, edge and signed liquidation. Reject any guarantee of a perfect policy |
| 3 and 8 | Retain the analytical S4 comparator. Test earned priority and a one-tick step independently. Reject mutual exclusivity of old and new fills. Defer HMM, live switching and faster cancel paths |
| 4 | Require tracker tests. Retain age as a cheap observable proxy. Defer queue inference for action selection pending calibration and economics |
| 5–6 | Prefer fixed-window logistic and signed conditional edge only if A1 shows a tractable calibration problem. Reject a wholesale hazard swap and classifier-only success claims |
| 7 | Accept asymmetric exit diagnosis. Defer new penalties until conditional tail evidence supports them. Reject automatic Q reduction and extra accounting charges |
| 9 and 11 | Defer bounded DDQN, then distributional or population training. A matched analytical control, interaction budget and independent replica analysis are essential |
| 10 | Use constraints before Pareto and scaled regret. Confirm one practical hypothesis on fresh common-panel comparisons. Reject post-test weight changes |
| 12–15 | Require targeted audit, A0/A1/A4/C and a complete negative-result path. Keep historical artifacts sealed and default unchanged |
| 16 | Use primary literature for assumptions and mathematical controls, with local venue tests deciding relevance |

The following are methodological references. The two interventions, numeric tolerances, scoring proxy and gates are local design choices. [Phase 4 reference notes](PHASE_4_REFERENCES.md) document prior repository inspiration. Keep the exact exchange and reconciled ledger when comparing with external simplified environments. No external implementation is required.

For Claude, the most useful transfers from that prior repository review are the separate component tests in `mbt_gym`, counterparty attribution in `thewilliamliu/orderbook`, and the question of how competing depth changes execution in `gym-mm-pooled-competition`. Keep the exact FIFO venue in every case. The replenishment idea from `octavi42/prediction-market-maker` depends here on passing C27. The GLFT reasoning inspired by `market-maker-rs` already has an implementation. Reuse the reward-conservation test prompted by `Ranjan-V/RL-Market-Maker` and use response surfaces from the Leotaby example only to explain behavior. Do not copy the tabular policy or infer anything from the unavailable repository.

- [Avellaneda and Stoikov](https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf) motivates the constant-time diffusion benchmark. [Guéant, Lehalle and Fernandez-Tapia](https://arxiv.org/abs/1105.3115) treats bounded inventory under stylized execution intensities. The local GLFT underperformance is consistent with model mismatch, without identifying a cause. Another inventory-state solve needs positive evidence on the intensity assumptions.
- [Glosten and Milgrom](https://www.sciencedirect.com/science/article/pii/0304405X85900443) motivates inference conditional on the trading side. The binary example is a constant-time teaching model. Actual informed labels are unavailable live.
- [Double DQN](https://arxiv.org/abs/1509.06461) separates selection and target evaluation. [Quantile regression DQN](https://arxiv.org/abs/1710.10044) estimates a return distribution. Both already have local precedents. New costs come from training replicas, export parity and changed policy evaluation.
- [Rockafellar and Uryasev](https://sites.math.washington.edu/~rtr/papers/rtr179-CVaR1.pdf) gives the loss-tail optimization principle. Apply it to −profit for lower-tail reward. Empirical sorting costs O(n log n) offline.
- [Lanctot et al.](https://arxiv.org/abs/1711.00832) motivates restricted response oracles. The matrix needs O(number of policies²) pairings before uncertainty runs. Defer until simpler fixed opponents expose an exploitable weakness.

**Defense standard.** Show how a quote was selected using only its delivered history, why both live and pending orders count toward risk, how a fee enters once, why a profitable mean may lose most matches and which evidence would reject the candidate. A documented failure leaves a safer decision than an unsupported claim of superiority.
