# CHECK 2 — Strategy improvement, competitive robustness and remaining correctness audit

**Repository:** [AegisMM](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent)  
**Source reviewed:** `509cfb3457ce2ee693f53e78b9e612b91aad0705` (`main`, 13 December 2026, 01:49 IST)  
**Prerequisite:** `check1.md`, `CHECK1_RESULTS.md`, Phase 2–4 reports.  
**Purpose:** A second, strategy-first review and implementation-planning brief for Astra/Codex.  
**Scope:** Trading policy, mathematics, simulator, runtime correctness, competitive evaluation, research integrity and optional Inspector improvements. **Do not modify CI or `SUBMISSION.md` as part of this task.**

---

## 0. Instructions to Astra / Codex

Read the current repository before writing a plan or changing code. Treat all proposals below as hypotheses, not as proven improvements or mandatory new features. The first deliverable should be a short evidence-backed implementation plan mapping each item to actual source, experiment, cost and expected decision value. Then implement only the selected work packages. Use the existing exact exchange and risk gate, not a second competing backend.

### Non-negotiable constraints

- Preserve the selected S5H bundle byte-for-byte and its hash `9375a0843abcd3f62c8b8f7e94d15ad7dd9abe6adc43f11ebdebd1a69108f6a0`. It is the incumbent, not the presumed winner of a new study.
- Keep the existing default demo and offline inference working. No training, online downloads, or PyTorch runtime requirements in the default execution path. A new experiment must not make `make run` expensive.
- Do not edit Phase 2/3/4 results, hashes, archives, locks, or the original predeclared promotion gates. Do not open or recycle any previously used, reserved or locked seed range for candidate selection. Even unopened Phase 4 final test seeds remain reserved.
- Never use simulator hidden fundamental, counterparty labels, true queue rank, future trades, competitor private positions or ex-post liquidation marks as deployed policy inputs. Those can be evaluation labels or explicitly declared training-only signals, not observations.
- No hardcoded scenario-to-action tables, no memorization of sample seeds, no bypass of the independent risk gate. Fitted binned counts already exist; their eligibility is an unresolved organizer question. Do not introduce new tabular action-value policies pending clarification.
- A policy changes if any of its effective quotes, timings, features, model parameters, action masks or execution semantics change. Version it, revalidate it and label the resulting evidence separately. A code-only fix is not automatically behaviour-preserving.
- Keep one-lot post-only quoting as the production contract. A future variable-size strategy needs a new model, proof and tests; do not loosen the existing contract simply to make it work.
- Do not assume the official tournament has the simulator's FIFO mechanism, fees, 150-second sessions, limits, public data or score. Maintain a local research objective and a separate conditional tournament objective.
- No new research results are asserted in this document. Values in the baseline section are repository-reported. Numeric thresholds and examples below are proposed starting points, to be accepted or amended *before* opening new evaluation seeds.

## 1. Current diagnosis: what actually limits the bot?

Read [Phase 4 report](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/509cfb3457ce2ee693f53e78b9e612b91aad0705/docs/PHASE_4_REPORT.md), [limitations](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/509cfb3457ce2ee693f53e78b9e612b91aad0705/docs/PHASE_4_LIMITATIONS.md), [Check 1 results](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/509cfb3457ce2ee693f53e78b9e612b91aad0705/CHECK1_RESULTS.md) and [config](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/509cfb3457ce2ee693f53e78b9e612b91aad0705/configs/research-phase4.toml).

### 1.1 Phase 4 validation B: randomized markets

| Policy | Mean liquidation P&L (ticks) | Worst 5% mean (ticks) | RMS inventory (lots) | J |
|---|---:|---:|---:|---:|
| S5H (incumbent) | 94.0 | -26.9 | 1.76 | 73.4 |
| c4_quantile | 101.4 | -39.2 | 1.90 | 73.5 |
| S6R | 94.1 | -28.7 | 1.56 | 73.9 |
| S4_tuned | 104.1 | -45.8 | 2.51 | 67.5 |

The c4_quantile challenger gained 7.4 ticks (97.5% interval [3.3, 11.4]) but its ES5 deteriorated by about 12.4 ticks, exceeding the predeclared five-tick margin. It passed 17 of 18 validation clauses. S6R failed its own gate. S5H remains selected. These are validation results, not an opened final locked test.

To understand why a higher mean can be misleading, use the current objective:

`J = mean(P) - 0.5 max(0, -ES5) - 2 (mean RMS_q)^2 - 0.01 mean(fills)`.

Using rounded B values, c4's gain of 7.4 is offset by approximately 6.15 extra tail penalty and 1.02 extra inventory penalty, before fill differences. Thus the principal opportunity is **reducing bad episodes without giving up the stronger candidate's gains**, not adding a larger network.

### 1.2 Competitive results

| Policy | Mean own P&L | Rank by P&L | Points/match | Rank by points |
|---|---:|---:|---:|---:|
| c4_quantile | 113.5 | 1 | 0.565 | 2 |
| S4_tuned | 102.2 | 2 | 0.465 | 6 |
| S7 | 101.0 | 3 | 0.484 | 4 |
| S6R | 100.1 | 4 | 0.477 | 5 |
| S5H | 97.0 | 5 | 0.433 | 9 |
| Improver | 66.8 | 7 | 0.625 | 1 |

S5H loses on average to c4_quantile by 17.8 ticks and to S4_tuned by 10.2 ticks in their direct matchups. Against a rival that cuts prices by one tick, its P&L drops from 103.1 in self-matches to 75.2 ticks. c4 earns more on average but still loses more than half its matches to aggressive price cutters. The panel is descriptive (30 seeds, balanced seats, many comparisons), not grounds for changing the champion.

**Research question:** are we losing because of queue starvation, conservative width, poor risk-adjusted action selection, stale orders, an objective mismatch, or a combination? Identify the mechanism before modifying the policy.

### 1.3 Adverse selection

S5H's mean P&L falls from 96.3 ticks at zero informed attempts to 49.3 at 50%. Approximately 30.4 of the 44.7 ticks of lost execution edge were attributed to lost volume and the remainder to worse per-lot edge. Replacing noise arrivals with informed arrivals mechanically reduces harmless trading opportunities. It is not evidence that every lost tick could be recovered by better prediction.

The best existing toxicity predictor barely beats a constant (Brier approximately 0.245 vs 0.247). Queue tracking is considerably better than raw displayed depth (mean error 0.28 vs 2.49 lots), but switching to the order-level hazard model reduced strategy P&L. Additional competition inputs, history, GLFT, PPO, discrete SAC, potential shaping and simple two-lot quoting did not improve results at the tested settings. Do not repeat those studies unchanged.

### 1.4 Priority matrix

| ID | Proposed work | Priority | Cost | Expected information/value |
|---|---|---|---|---|
| S01 | Tail-loss and competitive failure decomposition | P0 | Low–medium | Identify actionable failure modes |
| S02 | c4 + state-dependent inventory-risk overlay | P0 | Low–medium | Directly target failed promotion clause |
| S03 | Queue-priority and latency-aware candidate scoring | P1 | Medium | Improve execution opportunity |
| S04 | Competition-aware quoting rule and action catalogue | P1 | Medium | Challenge price cutters without blindly joining a race |
| S05 | Relative-reward / match-points strategy | P1 | Medium–high | Match training to tournament objective |
| S06 | Population self-play / robust opponent sampling | P1 | High | Generalization to changing opponents |
| S07 | Action-conditioned markout and economic toxicity model | P1 | Medium | Target actual adverse-selection loss |
| S08 | Non-tabular fill probability challenger | P1 conditional | Medium | Reduce rule ambiguity and test generalization |
| S09 | Event-triggered defensive cancellations | P1/P2 | Medium–high | Reduce stale exposure when fast rivals/informed bursts matter |
| S10 | Better horizon and reward / tail training | P2 | Medium–high | Correct objective alignment, reduce rare losses |
| S11 | Mechanism and opponent distribution stress | P1 | Medium | Improve robustness of evidence |
| S12 | Offline inference/runtime audit and optional UI | P2 | Low–medium | Maintain reproducible deployment |
| C22–C28 | Remaining correctness and research checks | P0–P2 | Low–medium | Prevent invalid conclusions or unsafe edge cases |

If time is limited, do S01 and a small S02/S04 pilot, plus confirmed low-risk corrections. A new training campaign is not required to retain the incumbent. Do not chase a higher score by running dozens of arms and selecting retrospectively.

---

## 2. S01 — Explain the bad episodes before optimizing

**Priority P0.** Use existing stored rows as exploratory diagnostics only. For granular data not already recorded, replay equivalent *development* scenarios or allocate a new diagnostic split. Do not call these replays independent confirmation. Use `evaluation/attribution.py`, `p4_run.py`, `p4_stats.py`, `p4_report.py`, `runner.py`, `frontend_phase4.py`.

### 2.1 Wealth decomposition

For fill i: direction `d_i ∈ {-1,+1}`, quantity `v_i`, price `p_i`, cash fee `c_i`, public midpoint `m_i` and fundamental `F_i` (evaluation only). A useful exact identity when marks exist is:

```
ΔW_i = d_i v_i (m_i - p_i) - c_i + q_before (m_i - m_previous)
```

Between executions, inventory revaluation continues; distinguish event ordering when price and fills share timestamps. At the end add the difference between terminal marked value and the simulator's liquidation score. Use the existing integer-subtick ledger and `attribution.reconcile`, not a second approximate P&L ledger. Repeat with a fundamental mark for diagnostics, and attribute edge by noise, informed, background and rival counterparty without double-counting inventory drift or liquidation.

Decompose tail differences into:

1. Fee-net execution edge, trade volume, bid vs ask, execution class and post-fill markout at 0.25/1/5 seconds.
2. Inventory revaluation, peak absolute inventory, exact time integral of inventory squared, maximum adverse price move while holding inventory and time spent close to the limit.
3. Terminal liquidation cost, residual inventory, unavailable depth, quote uptime and message rate.
4. Regime, volatility, jump direction, informed attempt fraction, actual submitted flow fraction, realized fills, latency and opponent family.
5. Quote action selected, incumbent action, action-value advantage, ensemble disagreement, keep/cancel behavior and queue rank estimates.

Use per-seed paired differences and examine the *same* losing market paths for S5H, c4 and S4_tuned. Compare each policy's own worst 5% as a descriptive panel, but do not interpret unmatched worst-5% episode sets as paired causal effects. Provide both unconditional results and conditional subgroup results with sample sizes and uncertainty.

### 2.2 Competitive attribution

For each valid seat-balanced pair, compute our own P&L, rival P&L, difference and points. Diagnose losses against tight and Improver with:

- Fraction of eligible time at best bid/ask, alone at best, joint best, behind best, withdrawn; distinguish desired quotes from venue-live quotes.
- Time to first fill, first-in-queue share, time spent cancel-pending, successful reprice vs reject, opportunity lost between old cancellation and replacement acknowledgement.
- Fill share by counterparty class, queue position before fill, per-lot execution edge conditional on joining or improving; no hidden truth in agent features.
- Opponent profit distribution, our loss distribution, frequency of small losses versus rare large wins.
- Terminal inventory sign and risk consumption versus the competing policy.

**Astra prompt:** identify the minimal 2–3 failure mechanisms with quantitative support. Does aggressive competition cause lower absolute edge or chiefly move harmless executions to the rival? Do c4 tail episodes arise from persistent position, adverse flow, or terminal liquidation? Which mechanisms can be observed causally and acted on before the loss? Do not fit a classifier to post-hoc tail labels and then claim an out-of-sample trading gain.

**Acceptance:** reproducible CSV/JSON diagnostics, correct ledger identity, clear separation of public and privileged variables, no policy changes. Choose later hypotheses based on actionable patterns, not just aggregate correlations.

---

## 3. S02 — Tail-aware c4: improve the strongest challenger first

**Priority P0.** Start with the frozen `results/phase4/main/bundles/c4_quantile.json` and the existing S5H as a control. Phase 4 found that selecting the lower tail of the quantile return distribution cost 17–19 ticks in mean performance. Do not simply repeat CVaR-only selection. Instead, limit identifiable inventory risk while retaining c4's profitable behaviors in ordinary conditions.

### 3.1 State-dependent soft inventory envelope

Let the venue hard limit be `Q=10`, confirmed inventory `q`, outstanding executable buy/sell quantities `U_b,U_a` (including cancel-pending and sent orders, exactly as `RiskGate` defines), decision horizon `τ` and public estimated variance rate `V` in ticks²/sec.

For a simple Brownian approximation, one-lot price risk over `h` seconds is `σ_h = sqrt(V h)` ticks. A provisional soft exposure budget `B` ticks yields:

```
Q_soft(s) = clamp(floor(B / max(z * sqrt(V h), ε)), Q_min, Q)
```

`z` is a chosen risk multiplier, not a calibrated probability guarantee. `h` should represent the realistic inventory holding/unwind horizon, not mechanically the 250 ms quote period. Use a bounded horizon with a time-to-end/liquidity adjustment. Alternatively, estimate `h` from development-only holding times. Begin with a simple volatility ratio schedule rather than fitting many parameters.

The soft cap must be applied to *reachable* inventory, not just confirmed q:

```
room_b_soft = max(0, Q_soft - q - U_b)
room_a_soft = max(0, Q_soft + q - U_a)
```

These are new-order capacities; retaining an already reserved order must not charge capacity twice. To determine whether a retained side is acceptable, evaluate actual reachable endpoints with and without its remaining exposure. If an already committed endpoint lies outside a newly lowered soft cap, reject new risk-increasing exposure and request cancellation of offending live orders; those orders stay reserved until evidence confirms cancellation. Do not claim the dynamic cap is an invariant that can be restored immediately through asynchronous transport. Only the fixed hard limit is guaranteed. Preserve risk-reducing actions whenever safe, including when q is outside the new soft envelope. Respect terminal reduce-only and credit/message gates.

Consider two implementations as distinct experimental arms:

- **S02-A (minimal):** frozen c4 plus one-sided veto of inventory-increasing quotes if realized volatility is high and reachable exposure is above a soft threshold. No learning; separate versioned wrapper.
- **S02-B:** filter the catalogue before action selection, so the policy can choose an alternative legal behavior rather than simply lose one side. Rebuild aliases/representatives after masking, preserve withdraw, update observations consistently. This changes the network's effective decision environment; train with the new mask if the frozen network is materially out of distribution.

A more continuous alternative:

```
a_eff(s) = a_base(s) * [1 + κ_V max(0, V / V_ref - 1) + κ_L illiquidity(s)]
R(q,s) = 0.5 a_eff q² + η max(0, abs(q) - Q_soft)^2
```

`a_base = γ_AS V τ` is the existing inventory-cost scale. Do not confuse `γ_AS` with RL discount `γ_RL`. Multiplying by a volatility ratio increases high-volatility sensitivity beyond the original A–S term; that is a proposed heuristic, not a derivation from the original model.

### 3.2 Time-aware and liquidity-aware liquidation defense

A position is risky if it cannot be passively reduced before closing. Estimate *observable* opposite-side executable depth and fill opportunities. Let `L(q,m)` be expected liquidation cost relative to the midpoint; compute a simple book-walk estimate at the last delivered depth for selling a long or buying back a short, including fees and conservative residual penalties. Never use hidden book or future depth. Penalize incremental liquidation cost:

```
ΔR_d = R(q+d,s) - R(q,s) + λ_L [L(q+d,s) - L(q,s)]
```

Cap and smooth changes to avoid oscillatory cancellations; compare the simpler one-sided veto to the continuous model. Final reduce-only semantics stay independent.

### 3.3 Illustrative fixture

For `Q=10`, `q=5`, `U_b=2`, `U_a=1`, `Q_soft=6`, reachable range is `[4,7]`. No new bid is allowed, and at least one buy lot should be cancelled if live and eligible; the existing buy exposure still counts while cancel-pending. Risk-reducing ask capacity may remain. Test a late buy fill followed by a cancel ACK, and a simultaneous ask fill. At no point may the hard reachable range exceed `[-10,10]`.

### 3.4 Promotion experiment

Compare S5H, frozen c4, c4 with soft-cap variants, and S4_tuned with the same overlay. This separates learned policy from wrapper effect. Use small preregistered development grid (e.g. Q_soft floor {3,5}, volatility threshold {1.5,2.5} relative to causal slow variance) or a risk-budget alternative, not both in a giant search. Baseline no overlay must match the original bundle exactly.

On fresh held-out development validation, measure improvement in ES5, mean P&L, inventory, drawdown, profit points, adverse-flow slope, uptime, fill count, cancellation load and all safety conditions. Target the five-tick ES5 margin relative to S5H while retaining positive mean gain. These are new-study hypotheses, not retroactive edits to Phase 4 gates.

**Astra prompt:** can a single causal risk envelope account for the tail episodes found in S01 without penalizing all profitable trades? If not, stop pursuing this overlay rather than adding arbitrary thresholds. Compare a fixed smaller cap as a control; changing the configured hard cap of a pretrained bundle would alter normalized inputs, so treat a soft cap separately and document exact state representation.

## 4. S03 — Queue-priority and latency-aware execution value

**Priority P1.** The Phase 4 queue estimator is useful even though its hazard model did not improve P&L. Investigate how it changes *economic decisions*, not just forecast metrics. Read `agent/competition.py`, `agent/research.py`, `quant/queueing.py`, `agent/policies.py`, `agent/fillmodel.py`, `agent/engine.py`, `agent/orders.py`, `adapters/local.py`, `evaluation/p4_research.py`.

### 4.1 Why S4's existing action value may be incomplete

For a quote at price `p` and side `d`, the existing one-lot score is approximately

```
G_d(p) = P_d(p) [d(m + α - p) - L_d - fee - ΔR_d].
```

The joint version also considers simultaneous fills and their inventory effect. However, the fill probability model groups price distance, displayed depth, and keep/new status, and may not capture the difference between being first and last at the same price, or between two orders with different cancellation horizons. A new quote is not immediately active. A kept quote may be very valuable due to existing queue priority, or very dangerous because cancellation has not yet arrived.

A candidate should distinguish the following action semantics:

| Action | Potential benefit | Real execution cost/risk |
|---|---|---|
| Keep | Preserves existing priority; no replacement latency | Existing price may become stale |
| Join | Avoid crossing and obtain a competitively priced order | Wait behind displayed queue, submit delay |
| Improve | Jump ahead of competing quotes if there is a legal tick inside spread | Earn less spread, possible counter-move |
| Deeper | Safer price and potentially larger edge | Lower execution probability, may be starved |
| Withdraw | Avoid harmful fills | Cancel-pending exposure persists; lost uptime and queue position |

Propose an action-specific expected value over a short exposure window `h`:

```
EV(a) = E[Σ_i fee_net_edge_i | public_state, a]
        - E[R(q_end) - R(q_start) | public_state, a]
        - λ_msg E[messages | state, a]
        - λ_stale E[adverse_exposure_during_transition | state, a].
```

The last term must not double-count losses already included in the edge expectation; it is an approximation for a transition not represented by the normal fill model. A transparent ablation with only a message penalty and keep bonus is preferable to an uncalibrated complicated objective.

### 4.2 Queue survival model as a reference, not an assumption of truth

Suppose a passive order has `K` lots ahead, one lot of our own, and unit marketable arrivals at rate `λ`. Ignoring cancellations and multi-lot sweeps:

```
N_h ~ Poisson(λ h)
P(fill within h | K) = P(N_h ≥ K+1)
                    = 1 - exp(-λ h) Σ_{j=0}^K (λ h)^j / j!.
```

This is monotone in K and h. With `λh=2`, K=0 gives ~0.865, K=2 gives ~0.323. It is a sanity check, not a calibrated estimate in the real simulator. Real order sizes vary, cancellation locations are unobserved, and opposing flow is endogenous. Reuse the existing queue tracker and competing-risk estimator rather than rewrite them.

For new orders, use a shorter effective exposure `max(0,h-L_submit)` as a first approximation. For replacement actions, include cancel/ack/submit sequencing based on what the engine actually does. For withdrawal, the risk window is not zero: an old order can execute before cancellation. Define exposure windows with consistent origins and labels; do not label a voluntarily cancelled order as if it had rested for the entire horizon.

### 4.3 Candidate comparison

Test these separately on matched development markets:

- Current S4/S4_tuned unchanged.
- Existing probability model plus explicit incremental message cost and calibrated queue-preservation penalty for switching. No unconditional bias toward keeping stale quotes.
- Blend the current estimator with a simple queue survival feature/estimate, with weight chosen on train/select only. This tests whether economic value improves before replacing the model wholesale.
- Transition-aware score that estimates old-order exposure plus new-order exposure over the same fixed decision window. If the data cannot identify this reliably, stop at the simpler rule.

Astra must check `v.live_bid/live_ask` semantics: a working SENT order is not necessarily venue-live; cancellation pending is not equivalent to withdrawn exposure. Validate that predicted depth and action semantics correspond to the actual reconciliation path, not desired quotes. Use only delivered state and own confirmed reports. If queue quality is missing or uncertain, use an explicit fallback and availability flag.

**Tests:** monotonic survival probability; empty and crowded queues; keep vs cancel/rejoin; book/trade event ordering without double depletion; own fills; feed gap reset; late acknowledgements; rejection; stale book; terminal cutoff. Compare queue prediction by order age and regime. Score filled probability calibration *and* fee-net realized edge, mean, ES5 and competitive points. Do not promote based on Brier alone.

---

## 5. S04 — Competition-aware analytical strategy and hybrid action catalogue

**Priority P1.** Phase 4's extra competition features did not help an existing network at the tested budget. This does not establish that a competition-aware *decision rule* is useless. A rule may give the learner a behavior it cannot currently express efficiently. Inspect `agent/catalog.py`, `agent/policies.py`, `agent/competition.py`, `agent/observation.py`, `agent/selector.py`, and the `Improver`/`RefillResponder` policies in `agent/research.py` or the actual implementation found by search.

### 5.1 A legal price improvement must pay for itself

For two bid candidates `join` and `improve`, let the one-tick price improvement cost Δp=1 tick per fill; let `E_j` be the fee-net conditional edge after inventory and adverse-selection adjustments at join. Under the simplified assumption that the extra price is the only edge change:

```
G_join    = P_j E_j
G_improve = P_i (E_j - Δp)
```

Improving is justified only if `P_i(E_j-Δp) > P_j E_j` after incremental switching costs. For `E_j=2`, `P_j=.2`, `P_i=.6`, expected values are .4 vs .6 ticks. For `E_j=.7`, improving destroys the assumed positive edge even at higher fill probability. Actual conditional markout risk differs by action; estimate it instead of assuming equal toxicity. The same derivation applies to ask improvement with opposite price direction.

The proposed strategy should not blindly undercut every rival. It should compare marginal execution probability, fee-adjusted edge, and risk, including the value of leaving an order in the queue. When the market spread is one tick, improving inside the spread is impossible for a one-tick grid; join, keep, deeper or withdraw are the legal options. Exclude our own confirmed displayed quantity where possible; uncertain external depth must not be treated as known rival presence.

### 5.2 Regime-based competition rule

Candidate public inputs: normalized external depth, best-price movement frequency, refill rate, estimated ahead lots, time since our quote became working, realized fill rate, spread, volatility, signed order flow, elapsed time, inventory headroom. Keep the state dimension small and audit missingness. No opponent labels or hidden private P&L.

Define a causal competition intensity `C_t` from smoothed external touch/depth and price-improvement frequency. Use development quantiles or a bounded physical scale; do not classify the market using the simulator's named regime. Then compare three behaviors:

1. **Competitive join/improve** in low-to-moderate risk, positive conditional edge, healthy position and high queue competition.
2. **Queue preservation** where our existing passive order has meaningful priority and public signals do not suggest a toxic move.
3. **Defensive asymmetric quote** where a side is inventory-increasing, adverse-flow pressure is high, or uncertainty and queue transition costs dominate.

Use a dead band/minimum dwell for policy regime changes only where appropriate. Risk-reducing or defensive actions must not be delayed by a minimum dwell. Use versioned rules, expose decisions in existing explanation logs, and test symmetry under price reflection with sign reversal.

### 5.3 Catalogue changes (only after analytical rule works)

The current hybrid catalogue has 12 actions; the direct catalogue has 25 pairs. It already includes S2 widths, S3/S4, single-side choices and keep. Do not add redundant actions without inspecting *effective* quotes. Proposed additional actions for a new schema could include:

- Competition-aware S4 candidate pair (a single new child behavior).
- Improve one side while keeping the other, under inventory-aware rules.
- Join a selected inventory-reducing side and widen/withdraw the inventory-increasing side.

First measure how often these actions produce quotes not already available; measure alias frequency, mask density, actual order changes, inference latency and message usage. If most are aliases, do not expand the network output. A new action schema requires new action IDs, normalization/weight provenance, serialization checks, training and a frozen comparison; never reinterpret the original 12 outputs.

**Astra prompt:** create a small, strong deterministic competitor, not an elaborate network. Can this rule match or exceed Improver's win points while improving its low absolute P&L? Test it as a standalone bot and then as a learner child only if it helps. Compare against S4_tuned, S5H, c4, tight and independent aggressive rules on fresh seeds and balanced seats. Avoid selecting on the historical 30-seed panel.

---

## 6. S05 — Optimize for competition, not merely isolated market making

**Priority P1.** The current S5H reward is own marked wealth change less inventory and message penalties. That objective is not the same as maximizing head-to-head points. The actual tournament score is still unspecified; create optional research policies, not an unsupported claim about Yubi scoring.

### 6.1 Three distinct objectives

Let `P_ours`, `P_rival` denote final liquidation P&L, and `D=P_ours-P_rival`.

```
Absolute profit:        E[P_ours]
Relative profit:        E[D]
Match points:           E[1(D>0) + 0.5·1(D=0)]
```

These are different. Example: a strategy winning 30% of matches by 50 ticks and losing 70% by 5 ticks has E[D]=11.5 ticks, but only 0.30 points/match. A strategy winning 60% by 3 and losing 40% by 3 has E[D]=0.6 but 0.60 points/match. Both can be rational under different rules. Relative profit alone may encourage both bots to lose, so constrain own absolute profit and safety.

A research-only combined objective:

```
E[P_ours + β D + κ·g(D)] - inventory/risk/message costs
```

`g(D)` may be exact win points at terminal time or a smooth surrogate such as `tanh(D/s)`; κ has units of ticks, β is dimensionless, s is a predeclared tick scale. A sigmoid approximation is not exact win probability; check results using exact subticks and points. Set β=κ=0 as the matched current-objective control. Consider one objective at a time before combining.

### 6.2 Reward implementation without information leakage

For relative-profit training, a simulator-only reward accumulator can track `ΔW_ours - β ΔW_rival` or `(1+β)ΔW_ours - β ΔW_rival` if the intended target is own profit plus βD. Each side must reconcile to its own terminal liquidation P&L exactly. The rival's private inventory and cash may be used in *training reward* if explicitly declared and never exposed in the runtime state. This is analogous to privileged reward shaping, not a permission to infer competitor accounts in live trading.

For match-point reward, start with existing dense own-profit shaping plus a terminal bonus, then compare pure terminal point utility if sample efficiency permits. A terminal score bonus must be paid exactly once, after both sides are scored; invalid matches must never become a neutral zero or a win. If both participants are learning, use an explicit agent-perspective reward and handle simultaneous event order deterministically.

If the official leaderboard exposes relative equity during play, its latency and semantics must be specified before it becomes an observation. Otherwise, treat competitor P&L as hidden, and learn from observable public dynamics only.

**Astra prompt:** can a small reweighting of reward improve match points without destroying absolute P&L and ES5? Compare S5H/S7/c4 with an own-P&L competitive-training control and the same architecture trained for relative profit or match points. Keep equal training budgets, replica seeds, opponents and validation criteria. Separate objective change from model change; a larger network is not the first intervention.

---

## 7. S06 — Opponent populations and actual self-play

**Priority P1, high cost.** Phase 4's frozen rival training did not help, and its self-play condition was only met after validation seeds were spent. A new study may test self-play legitimately; do not call the existing frozen-rival training true self-play. `rl/p4_train.py`, `rl/pipeline.py`, `rl/environment.py`, `evaluation/match.py`, `quant/games.py` are natural integration points.

### 7.1 Population construction and training

Start with fixed seed-independent opponent families: tight, wide, inventory-skewed, queue keeper, adaptive, competition-aware rule, S4 variants, S5H and c4. Include a no-rival market fraction to avoid over-specialization. Use parameterized opponent *families*, not just fixed exact parameter values. Keep entire opponent designs and parameter regimes out of training as generalization tests. Phase 4's already inspected rival types are now design knowledge, not unseen tests.

An implementable first iteration:

1. Start from a frozen challenger and train against sampled frozen opponents (including its own initial snapshot).
2. Periodically freeze immutable learner checkpoints and add to a bounded historical opponent population. Train a fresh learner or continue with a predeclared schedule; log checkpoint generation and selection rule.
3. Sample a mixture of uniform opponents, harder opponents identified on training data, and historical snapshots. For instance, `π_opp = 0.5 uniform + 0.3 hard + 0.2 history` is an example, not an optimal recipe. Maintain minimum support for each family and do not use final match data for prioritization.
4. Freeze all candidate policies before selection; evaluate against fresh opponents/seeds and both seats. Compare a fixed-population baseline at the same interaction budget to isolate self-play.

A low-cost alternative is fictitious-play-style best responses to an empirical mixture. Let `M_ij` be paired mean relative P&L of policy i against j. In a symmetric zero-sum model with balanced seats and consistent score, ideally `M_ij=-M_ji`. Check rather than assume exact symmetry. Solve or approximate:

```
max_{x ∈ simplex} min_{y ∈ simplex} xᵀ M y.
```

For a match-points game, center points at 0.5 to obtain a zero-sum payoff when each match awards one total point. A mixed policy can choose an entire frozen strategy at session start using a committed RNG stream, not randomly switch neural policies every tick without a state-transfer contract. This is a candidate approach only if the organizer permits such randomized execution. The empirical minimax mixture is robust only against listed opponents; report exploitability within the finite panel, not a real-market equilibrium guarantee.

### 7.2 Adversarial robustness and opponent distribution

Treat environment changes and rival strategies separately. Optimize a robust opponent mixture or group objective rather than assuming an adversary with full control over price. A bounded adversary may choose a legal opponent behavior or a bounded environment perturbation with no access to future random innovations. It must not manipulate exchange invariants, create impossible orders or use forbidden venue data. Avoid arbitrary worst-case settings that make trading impossible and reward permanent withdrawal.

**Success criterion:** credible improvement over frozen-population training on held-out rival families and fresh market seeds, with absolute-profit and tail-risk constraints. Record performance across independently retrained agents; checkpoint replicas are not additional independent market paths.

---

## 8. S07 — Economic, action-conditioned adverse-selection model

**Priority P1.** The existing classifier's Brier gain is small and the previous toxicity term did not improve trading. A more useful target is expected loss in ticks conditional on a candidate quote *being filled*, rather than whether a generic trade is informed. See `agent/features.py`, `quant/toxicity.py`, `agent/research.py`, `evaluation/p4_research.py`, `evaluation/flow_sweep.py`.

### 8.1 Define labels carefully

For a public midpoint observed at decision `m_t`, a quote at price `p`, a fill of side `d`, and a valid public midpoint at horizon `t_fill+H`, define fee-net markout:

```
Y = d (m_{t_fill+H} - p) - fee.
```

This differs from a forecast-residual label anchored to decision time. Choose one contract and stick to it; log decision timestamp, fill timestamp, venue timestamp, receipt timestamp, horizon and censorship reason. For a decision-time forecast `α`, the expected post-fill price movement conditional on execution can differ from unconditional α. Do not subtract the same predicted adverse move twice.

Two alternatives:

```
Direct:      E[Y | public_state, action, filled]
Residual:    d(m_t + α - p) - fee + E[d(m_H-m_t-α) | public_state, action, filled]
```

A residual loss `L=max(0,-E[residual])` is conservative (ignores positive residual benefits). Compare with a signed residual model and a no-loss control, but use matched forecasts and calibration; the Phase 4 limitation noted a forecast/loss-label mismatch in one control.

For action economics, estimate both probability and expected loss:

```
G(a) = P(fill|x,a) · E[Y|x,a,fill] - E[ΔR|x,a] - switch_cost(a).
```

One-lot fills simplify this. The conditional expectation is not identified for actions with little support. Collect randomized, legal probe actions on training paths, log offered actions and propensities, and use on-policy development checks. Do not regress missing/censored marks to zero. If no comparable fills exist, shrink toward a matched pooled estimate or withdraw conservatively.

### 8.2 Mechanism-based features

Candidates (choose a small ablation set): signed marketable trade imbalance on multiple causal horizons, acceleration of same-side trade flow, depletion/replenishment asymmetry, weighted mid relative to quote, public volatility surprise, quote staleness, order age, and queue conditions. Test conditional markout by aggressor direction rather than assuming volume alone indicates toxicity. A burst with a large public price move and low liquidity may justify a conservative side veto even if a classifier cannot separate informed and noise participants.

A simple supervised baseline is ridge regression with Huber or quantile loss on realized markouts; regularization and scales determined by training data only. The expected-value decision needs the conditional mean, so robust losses that target a median/quantile should be presented as conservative utilities, not mean estimates. For uncertainty, train independent episode-clustered fits and measure disagreement; do not call ensemble spread a calibrated prediction interval without testing coverage.

### 8.3 Separate toxicity from lost opportunity

Run two controlled sweeps with new seeds:

- Constant total arrival intensity, vary informed share (replaces harmless flow, as Phase 4 did).
- Constant noise arrival intensity, vary added informed arrivals (isolates additional informed pressure but increases total arrival intensity). Include a matched total-intensity control that adds noise instead.

Use realized submitted trade/fill fractions as well as attempted fractions; order selection affects the denominator. Compare P&L slopes, fill-conditioned markout, profitable noise-flow capture, quote withdrawal, and tail loss. Test fast jumps, partial book loss, varying signal quality, and correlated taker bursts. Do not claim robustness solely from positive mean P&L under a synthetic mix.

**Astra prompt:** does the proposed loss estimate improve *decision-weighted markout* and P&L, with uncertainty on paired episode differences? If predictive signal remains weak, prefer the simpler variance/inventory defensive mechanism and report the negative result honestly.

---

## 9. S08 — Non-tabular fill probability challenger (conditional eligibility fallback)

**Priority P1 conditional.** The existing count estimator is dynamically evaluated and statistically fitted, but the organizer's lookup-table restriction is undefined. Do not hide or relabel it. If a formula-based alternative is wanted, evaluate it as a new candidate, not a drop-in untested replacement.

A compact regularized logistic model:

```
p_i = sigmoid(βᵀ z_i)
L(β) = -Σ_i w_i[y_i log p_i + (1-y_i) log(1-p_i)]/Σ_i w_i + λ||β_nonintercept||²/2
```

Use state-dependent features known at decision time: side, continuous quote distance, displayed/tracked ahead depth with availability, kept/new flag, order age, spread, volatility and a few public flow features. Fit scalers and coefficients offline on independent development episodes, retaining the same exposure label contract as the old model (a known rejection is zero; unresolved/censored windows excluded). Weighting, if used, must reflect known probe sampling/target distribution, not use future information. A discrete-time survival model or competing-risk model already studied in Phase 4 is a comparison; do not rerun the failed model unchanged.

Implement stable sigmoid (branch on sign, avoid exponential overflow), standardization floors, clipping rules, finite probability checks, schema/version/hash verification. Evaluate monotonicity in distance and queue depth where economically justified; do not enforce a false monotonic relation in all conditional regimes. Compare ordinary ridge logistic, constrained/simple model and old count model on Brier, log loss, reliability and actual strategy P&L. No manually tuned table of output probabilities. Export a small coefficient vector and metadata to JSON for pure-Python inference.

Changing fill probability changes S4's candidate scores and the S4-dependent RL inputs/child choices. Test standalone S4 first, then construct a separate RL bundle and retrain or revalidate it. Preserve existing S5H. Never claim the replacement reproduces earlier research unless action traces prove it. If the organizer permits fitted counts and the non-tabular model loses, retain the existing model.

---
## 10. S09 — Defensive event-triggered cancellation (do not lower all latencies blindly)

**Priority P1/P2.** Current `LocalBot.tick()` is scheduled every `engine.dt_us` (250 ms) and `_deliver()` only passes events into `engine.on_event()`. A p99 compute latency near 0.34 ms does not imply sub-millisecond reaction to public market changes. For a shock uniformly distributed between fixed decision ticks, the expected wait for the next tick is 125 ms before transport delays. This is a model-based timing observation, not a measured tournament latency.

The old periodic loop is deterministic, easy to train and benchmark. First test whether losses in S01 are attributable to this wait. Compare 250/125/50 ms as *separately configured experimental policies*. Existing fill model exposure horizon, network timing inputs, reward discount, feature history, token consumption and action masks depend on cadence. Do not change decision_ms in a frozen bundle and assume compatibility. A faster agent also needs a fair latency assumption for its rivals.

A narrower change might be a separate event-triggered *cancel-only* safety overlay, leaving normal decisions on the old clock. Trigger on causal public events such as a sharp adverse midpoint move beyond a threshold, a stale/crossed/invalid book, a large same-direction marketable sweep, or a relevant feed gap. For a resting order at price p, define a conservative edge using the latest valid mark; cancel when it drops below a predeclared threshold and the order adds inventory or is economically dangerous. Do not trigger on hidden fundamental or future moves. Use a state machine with debouncing, minimum threshold for repeated signals and emergency priority; never bypass token limits. Preserve idempotency on duplicated events. Avoid unnecessary cancel/rejoin loops: this overlay may hurt by destroying queue priority.

### Integration design prompt

Astra should reason about where this overlay belongs. The engine is single writer and currently returns actions during decisions, not ordinary delivery. Introduce an explicit transport/engine interface for priority risk actions if needed. Do not create a second concurrent state writer or mutate exchange orders directly. Schedule at the current legal simulation time, preserve deterministic priority/insertion ordering, and reconcile a SENT order only after valid acknowledgement (or the official venue's documented cancellation semantics). Cancels retain reservations; snapshots, ordinary cancels and urgent cancels contend for the same priority budget. No emergency order submission through the overlay.

Use a shadow-only phase: record would-cancel timestamp, reasons, whether the existing order later filled before a normal decision and subsequent markout. This is a useful upper-bound diagnostic, not a causal counterfactual profit estimate. The exchange reacts to actual cancellations, so the strategy must be rerun on fresh paired markets to establish an effect.

**Acceptance tests:** duplicate and reordered events; cancel/late-fill races; simultaneous periodic tick and urgent cancel; SENT → LIVE → CANCEL_PENDING lifecycle; token exhaustion; cutoff and feed recovery; no action when venue state is ambiguous; exact replay under deterministic timing. Measure cancel arrival delay, adverse markouts, lost benign fills, message rate, mean P&L, ES5, match points, event throughput and p99 including the new work. Require no new safety failures.

---

## 11. S10 — Align learning reward, horizon and tail behavior

**Priority P2.** Existing Phase 4 quantile learning helped selection, but directly choosing low-tail actions hurt average P&L. Investigate objective alignment before changing neural architectures. See `rl/rewards.py`, `rl/environment.py`, `rl/dqn.py`, `rl/extensions.py`, `rl/p4_train.py`, `agent/selector.py` and `docs/PHASE_3_MATH.md`.

### 11.1 Discounting is a choice, not a confirmed defect

Check 1 documented that skipped decision intervals are grouped into a plain-sum reward, with `gamma^n` applied to the continuation. Do not silently replace that convention. With decision interval Δt=0.25 s and gamma=0.99, the nominal fixed-clock discount half-life is

```
half_life = Δt log(0.5)/log(0.99) ≈ 17.24 s.
```

That can significantly discount costs near the end of a 150 s session. The reward is not identical to undiscounted liquidation P&L. If training a new policy, compare an undiscounted episodic objective (gamma=1) and a physical-time half-life parameterization:

```
gamma(h) = exp(-log(2) h / H_discount)
y = R_discounted + gamma(h) (1-done) Q_target(next, argmax_valid Q_online(next))
```

For a gap spanning n fixed subintervals, a conventional fixed-clock reward is `Σ_{j=0}^{n-1} gamma^j r_j`; a grouped reward uses `Σ r_j`. For example [1,2,3] with gamma=.9 yields 5.23 versus 6. Both definitions can be intentional; they optimize different returns. Continue to record an independent raw subtick reward ledger whose *undiscounted* sum equals terminal score exactly. At termination, if the time to cutoff differs from one interval, document the clock and how terminal discount is applied. Changing training target requires new model weights, not just a runtime patch.

### 11.2 Tail-aware training rather than per-action pessimism

For terminal episode profit P, lower-tail expected shortfall at probability α has representation

```
ES_α(P) = max_η {η - (1/α) E[(η-P)_+]},     α=0.05.
```

An episode-level risk objective can combine mean with a penalty on negative ES or enforce an ES constraint. A simple soft constrained research objective:

```
maximize E[P] - λ max(0, -ES_0.05(P))
subject to safety invariants and inventory/activity limits.
```

This is not equivalent to greedily maximizing the lowest per-action return quantiles at each state; unconditional terminal tail risk and time-consistent conditional risk are distinct. A quantile network estimates a return distribution under its data and policy assumptions, not guaranteed real-world tail risk. If used, check quantile crossing, empirical quantile coverage, calibration by regime, and sensitivity to rare tail episodes.

Potential lightweight alternatives to a full new risk-sensitive RL algorithm:

- Train with larger inventory penalty only in high-volatility/low-liquidity public states, using an explicitly predeclared penalty schedule, then compare fixed-penalty training at equal budget. Preserve the original raw reward identity and distinguish reward penalty from evaluation score.
- Use development-only scenario-group reweighting (stress, thin markets, fast rivals, high toxicity) with minimum support for all groups, avoiding a policy that withdraws everywhere. A group robust objective such as `min_g E[P | g]` is sensitive to noisy small groups; report uncertainty and compare a weighted mean control.
- Use episode-level downside penalty or a dual variable for a fixed risk budget during training. Document what gradient estimator or surrogate is actually implemented; do not assert that a DDQN update automatically optimizes global CVaR.
- If tail failures are mostly terminal inventory, a better terminal-control child or soft cap may be simpler and more effective than changing the training objective.

**Astra prompt:** pick at most one new reward arm and one control after S01. Does it improve fresh-seed terminal ES5 at comparable P&L and competitive points? If not, preserve c4 and S5H without a new promotion. Reuse the existing network size and inference format unless evidence demonstrates capacity is a bottleneck.

---

## 12. S11 — More realistic stress and competition generalization

**Priority P1.** New hypotheses need more diverse test conditions, but all changes must be bounded, legal and documented. Do not turn a synthetic stress panel into a claim about the real market.

| Axis | Proposed contrast | Purpose |
|---|---|---|
| Opponent style | Narrow/wide, inventory-skew, queue preservation, price-improving, replenishment-aware, randomized policies | Avoid fitting only one opponent |
| Opponent reaction | Different decision clocks and cancel/submit latency, within explicitly declared limits | Separate competition from compute latency |
| Flow | Poisson vs clustered/bursty arrivals; correlated order direction; legal split orders | Test persistent toxicity |
| Signal quality | Noisy informed traders; finite signal delay; fewer profitable opportunities | Test partial observability |
| Prices | Drift reversal, abrupt jump, volatility clustering, near-bound prices | Inventory and stale-quote defense |
| Liquidity | Thin and deep book, transient one-sided book, replenishment changes | Queue and liquidation behavior |
| Costs/limits | Fee change, message budget, credit, different position limits | Adaptation to venue contract |
| Time | Different session lengths and terminal windows | Horizon robustness |
| Transport | Delayed/dropped/duplicated/reordered events within supported recovery contract | Verify fail-closed behavior |
| Competitor count | Solo, two, several independent bots, balanced/rotated seats | Multi-agent contention |

When changing instrument, lot size, fees, hard Q or cadence, inspect bundle compatibility and feature scales. Existing bundles are pinned to an instrument and fill horizon. Do not bypass validation to create a stress result. If an experimental override is legitimate, label it a new controlled intervention and construct an appropriate versioned artifact; report that the original production bundle was not evaluated unchanged under the changed contract. Distinguish robustness of the algorithm class from robustness of a particular frozen model.

Design group-level stress gates: no safety failures in any supported scenario; all invalid/unscorable outcomes remain visible; compare mean/tail in each group; no aggregate mean hiding a systematic failure. Unsupported venue features should be rejected or routed to a deliberately validated reduced-capability strategy, never silently fabricated. For official integration wait for the published API/scoring requirements; maintain a capability matrix and sample-message mapping checklist in `docs/tournament.md` rather than invent an adapter.

**Astra prompt:** implement the smallest new scenario families that discriminate the proposed policies. Keep the same exogenous RNG stream per seed across paired policies; endogeneity of fills and actions is expected, so do not require identical executed trade paths. Hold out entire parameter combinations/opponent implementations from training, not merely new RNG draws of the same mechanism.

---

## 13. S12 — Runtime, model inference and Inspector improvements

These are secondary to strategy quality. Existing reported S5H throughput is ~40k events/s at nominal load and p99 decision latency is ~0.34 ms. The fixed 250 ms decision clock is a larger potential strategic delay than Python inference. Do not rewrite Python into Rust/C++ or add a GPU to the deployment without a measured bottleneck.

- **Inference parity:** ensure exported network layer order, scalers, feature order, action schema, ReLU and ensemble averaging match the training implementation. Compare random bounded inputs and real causal observation traces with PyTorch offline; include near-tied action scores and masks. Compare action identities, not only float output tolerance. Verify no optional training framework imported in deployment. Keep pure Python runtime unless a measured change warrants a dependency.
- **Latency decomposition:** measure observation, catalogue enumeration/S4 scoring, model forward, mask/selector, risk reconciliation, event processing separately. Include worst-case 10× load, queue-heavy books and multi-agent episodes; keep invariant checks enabled. Report wall-time startup, CPU, memory, p50/p95/p99/pmax. Timing the simulator is not the same as latency to a live exchange.
- **Avoid unnecessary repeated work:** inspect frozen fill model memoization, repeated candidate-price evaluation, duplicate child quotes and normalization cost. Any memoization must depend only on immutable inputs and bounded keys. Prove exact action/digest parity on old bundles; prefer leaving code alone if gain is trivial.
- **Explainability:** preserve current decision logging and add optional fields for competition score, queue estimate and its availability, estimated execution probability/edge, soft risk cap, rejected/vetoed actions and urgency trigger. Log both the desired quote and actual commands/venue-live consequences. Do not call Q-network values calibrated profit probabilities. Keep detailed traces optional so runtime stays lean.
- **Inspector:** add a small experimental section for tail attribution, competitor matchup matrix (P&L versus points, sample count, invalid count), quote priority and markout by action, and compare S5H/c4/guarded variants on explicitly labeled new studies. Preserve archived graphs. Annotate missing confidence intervals as unavailable, not zero. Export statistics from the backend, not compute research claims in frontend. No new server/database is necessary unless the official interface requires one.

---

## 14. Remaining corrections and audit checks after Check 1

The current source review confirms the major Check 1 corrections are present. The following are narrower issues or research concerns. Distinguish **confirmed code behavior** from **hypotheses requiring a failing test**. No claim is made that these defects affected the published champion's normal execution.

### C22 — Paired statistics silently drop non-finite cells (confirmed, P1 for new studies)

**Source:** `src/aegismm/evaluation/p4_stats.py`, functions `seed_means`, `paired`, `boot_metric_diff`, `summary`, `gate`.

`paired` checks that both policies have matching cells and equal cell counts across seeds, but then filters differences by `v == v` (NaN removal), averages remaining cells and drops fully invalid seeds. This means a seed with 3 valid regimes and another with 7 can be averaged as if both represent the same complete market panel. Infinite values are not excluded by `v == v`. The report explicitly defers this because no such episode occurred in the published study, and candidate safety gates would fail. It is still an unsafe default for future research comparisons.

**Correction:** in new studies require valid, finite, scorable complete cells for every primary paired estimate; if either policy fails, mark the relevant inference unavailable and fail the promotion gate. If a descriptive complete-pair analysis is desired, predeclare whether to remove a paired cell or whole seed and report denominators, exclusions and selection bias risk. Never turn invalid rows into zero profit. For all estimators, including `boot_metric_diff`, check the same cell keys/seat/opponent/latency coverage, not just seed membership. Preserve the historical reproduction path explicitly if needed; do not rewrite sealed statistics.

**Tests:** one unscorable cell, all invalid in one seed, infinite P&L, mismatched seat, duplicate cell, one-seed/no-seed interval, all-equal data. Assert correct behavior on old valid fixtures and archived reports. Ensure a candidate cannot pass by becoming unscorable in losing episodes.

### C23 — Safety conditions of every compared policy and every match (audit, P1)

Check 1 centralized ten conditions in `evaluation/safety.py` for default demo and match runner. Phase 4 `p4_stats.gate` computes `safe` for the candidate's solo and match results. Verify the entire new-study pipeline handles an unsafe/unscorable incumbent or opponent without rewarding the candidate, accidentally producing a valid-looking comparison, or ignoring seat-swapped counterpart. Existing `run_match` invalidates both seats and reports failures. The newer research `match_pairs`/gate and old historical paths should have an explicit consistent interpretation for each use. Do not alter historical Phase 4 metrics if all rows were valid.

**Tests:** adversarial/invalid incumbent, invalid opponent only, one swapped seat failing, all invalid, one complete seed, stale mark and residual lots (which are valued under declared stress penalty and are not intrinsically safety failures). Promotion must fail or be unavailable if required reference evidence is invalid.

### C24 — Malformed but correctly hashed bundle edge cases (audit, P1/P2)

Check 1 added extensive validation in `agent/bundle.py`, `agent/fillmodel.py`, `agent/selector.py`, `agent/catalog.py`, `config.py`. Inspect these rather than repeat the completed fixes. Probe schema fuzz cases not yet covered by `tests/test_check1.py`/`tests/test_rl_bundle.py`: JSON object vs list/string/null, unhashable `policy_id`, bool masquerading as integer, very large integers or numeric strings converted to floats, malformed child map, unexpected keys, invalid dimensions, extreme scales and gate values, duplicated JSON keys, missing/negative count metadata, inconsistent outcome totals. For example `_load_rl` reads `pid = raw['policy_id']` then checks dict membership; a non-string unhashable value should produce a controlled `BundleError`, not an incidental TypeError. Check actual top-level CLI error handling before classifying any path as a crashing bug. A valid canonical hash is not semantic validation or authenticity; trusted expected hash is separate.

**Acceptance:** bad bundles stop before placing orders with documented error classification, legitimate published bundles load unchanged, no permissive fallback to another policy, no excessive memory/time on reasonable malformed inputs. Fuzz small bounded fixtures rather than deliberately consuming huge memory.

### C25 — Fill model input semantics and probability validation (audit, P2)

Check 1 validates counts, priors, keys and horizon on load. Verify constructor/add/merge public APIs enforce the same semantics if used for new experiments, including bool/label types, consistent filled outcome counters and metadata inheritance. A model with valid aggregate totals but inconsistent labeled fill counts may pass aggregate checks; determine whether the code relies on these counters for diagnostics or probability estimates before changing them. `FillModel.add` currently converts `filled` via `int(filled)`; audit caller discipline and reject non-binary labels if externally accessible. Check all modeled probabilities remain finite and in [0,1] at every candidate, including sparse/zero observations. Do not change the estimator or historical valid outputs in the guise of a validation fix.

### C26 — Timing and reward unit contracts (documented choice + audit, P2)

Revisit grouped reward only for a new experiment (Section 11). Validate the terminal reward when the last eligible decision precedes the session cutoff by multiple clock intervals, and ensure terminal liquidation is counted exactly once. Confirm potential-based shaping telescopes for the actual duration-weighting convention. Document that potential rewards may use venue truth in training only; no policy observation or serialized input may depend on it. Test gamma=1, gamma=.99, feed gaps and final-cancel intervals. Do not claim Check 1's documented convention is a new correctness bug.

### C27 — Competition tracker, history and soft-cap causality (audit, P1 if used)

Before promoting a strategy using `agent/competition.py` or ObservationV2/history, audit every event order and missing-data path. Check current code's reset, grace-window correction and fill handling. Own fills arriving after public book updates should not become rival cancellations; trades already reflected in the book should not deplete estimated ahead volume twice. Check partial/multiple fills, equal timestamps, delayed private reports beyond grace, hidden/out-of-depth quotes and SENT/CANCEL_PENDING ambiguity. Use `epoch` to prevent comparison across feed gaps; separate slow statistics that intentionally survive from invalid short-horizon differences. `FrameStack` is indexed by eligible decisions, not guaranteed exact wall-clock lags after skipped decisions; do not describe it as exact 1/2/3 s history unless implemented by timestamps. Add timestamp-based history only as a new schema with new training if experiments justify it. Existing S5H uses ObservationV1, so do not unnecessarily modify it.

### C28 — Study registration and reproducible selection (audit, P1)

Check 1 added range overlap checks and file locking to Phase 4. For the next study, register *all* development, selection, validation and protected final ranges, training replica seeds, any opponent generator seeds and hashes, and include reservations for the final splits before opening validation. Extend the historical overlap check to include every known new-study range; no need to mutate the archived Phase 4 registry except through its supported mechanism. Ensure a new study's namespace cannot collide with old split names, model IDs or report directories. Verify resumed stages use identical normalizer, training settings, source, task hashes and bundle digests; changes require new run IDs. Use held-out opponents independently of seed split. Validate new report output with strict JSON (no NaN/Infinity) and preserve an explicit missingness reason.

**Acceptance:** attempting to train on a reserved range is refused; new disjoint ranges allowed; concurrent opening of overlapping ranges fails deterministically; interrupted run can resume only its own task list; a changed feature schema/normalizer/model cannot silently reuse previous results. Use `evaluation/p4_config.py`, `phase4.py`, `p4_run.py`, `p4_select.py`, `rl/p4_train.py` as infrastructure references.

---

## 15. Proposed experimental design — a small, credible follow-up

### 15.1 Staged experiment plan

Do not run a giant nine-arm or larger campaign by default. The last full training consumed 82k episodes and hours of process time; most gains came from the analytical child. Plan a bounded study in a separate directory, e.g. `runs/check2/<study-id>/`. Prefer reusing the exact deterministic simulator, research task runner and versioned evidence interfaces.

| Stage | Work | Decision / exit |
|---|---|---|
| A | Freeze source, bundle hashes, old results and development/selection/final seed ranges. Define primary objective and safety gates. | No training until protocol and candidate list are recorded |
| B | S01 tail and competitive diagnostics; C22/C23 correctness checks | Identify one or two economically actionable causes |
| C | Small paired pilot of frozen c4 + soft cap, S4_tuned + same cap, and one analytical competitor | Drop ineffective proposals; do not promote on pilot |
| D | Select one tail-aware candidate and one competition candidate, if supported | Freeze architectures/coefficients/action schemas |
| E | Optional retraining only for an action/reward/feature change that showed signal | Compare same budget and at least several independent optimizer replicas; no locked data |
| F | Fresh validation, using predeclared decision rule | No winner if gate fails. Do not relax gate afterwards |
| G | One locked test of eligible winner(s), plus descriptive stress/match panel | Freeze results; if no winner passed validation, keep final seeds closed |
| H | Regression/digest parity for incumbent, runtime and evidence reproduction | New strategy is optional unless fully validated and organizer scoring supports it |

### 15.2 Seeds and budget

Use new nonoverlapping ranges **after checking every historical and reserved range**. Avoid assuming that arbitrary fresh numbers are unspent. Reserve train, fit, diagnostic, select, validate, final, stress, match, latency/debug and independent optimizer seeds. Candidate seeds must be chosen before inspecting their results; do not reuse Phase 4's 425001–425060, 440001–440080, 470001–470040, 480001–480030, or reserved 460001–460400 and 465001–465200. Full range list is in `configs/research-phase4.toml` and the registry.

A small pilot might use 20–40 fresh seeds across supported development regimes, then a larger selection panel if signal is visible. The pilot cannot establish final superiority. Estimate the number of independent seed clusters from the paired difference standard deviation `s_D` for an effect `δ` ticks, using the rough two-sided 95%/80% power approximation `n ≈ (2.8 s_D/δ)^2`. For `s_D=12, δ=3`, n≈126 seed clusters, not 126 episodes if multiple regimes/seats share a seed. Tail-risk power is different and requires enough adverse episodes and seed clusters; do not blindly use the mean-effect formula for ES5 or match points. Report uncertainty, including training-seed variation when applicable.

### 15.3 Metrics and gates

Pick one primary question per study, not whichever metric happens to improve. Example for tail rescue: improvement in randomized-market own P&L vs S5H with ES5 no worse than S5H minus 5 ticks. Example for competition: increase paired match points vs S5H on a fixed opponent mixture while maintaining positive own mean, a minimum activity level and predeclared tail/inventory limits. Official score may differ; design local results accordingly. Define the opponent-weighting rule explicitly and do not select weights after inspecting test results.

Candidate promotion rules to consider and lock *before* validation:

- Zero hard, gate, event, integrity, halt, nonfinite, unscorable, unclean, conservation and unchecked-invariant failures in all required valid-input panels.
- Positive mean P&L in nominal and randomized markets; predeclared noninferiority margin for own P&L when optimizing points.
- No more than five ticks of lower-tail deterioration vs S5H for a tail-safe challenger, and a fixed absolute floor. Use a paired seed-cluster interval or clearly describe a point-estimate gate if that is the rule; do not imply a point constraint is a statistical guarantee.
- RMS inventory at most the declared cap and a small margin relative to incumbent; report both time-sampled and exact inventory-path measures.
- Activity/volume floor and a message budget; an idle policy is not a good market maker merely because it avoids adverse selection.
- Positive improvement with a predeclared confidence level on the primary metric; correction for multiple primary claims or hierarchical testing. Secondary results descriptive unless their inference plan was declared.
- Deterministic repeatability, offline inference, acceptable compute and startup overhead, exact replay, no change to old bundle behavior.

For competition, report win/tie/loss and points, own profit, relative profit, ES5, matched pair intervals, worst opponent and subgroup breakdown. Use exact subticks for tie classification. Cluster by seed, keep seats balanced, separate policy replicas from market samples. Compare CIs from seed-cluster bootstrap and a sensitivity analysis if enough independent opponent families exist. No cherry-picking of a single rival or of favorable seeds.

### 15.4 Stop rules

- A weak or unidentifiable feature is grounds to stop, not expand the neural network.
- A candidate failing the gate is not promoted even if it has the highest mean.
- If no new strategy passes, the correct outcome is **retain S5H**, with optional research challengers and a clear explanation.
- Do not rerun until success on the same validation/final split. A follow-up study requires a newly declared hypothesis, new seeds and a transparent record of prior failures.

---

## 16. Implementation map and final deliverables

Names below are suggestions, not mandatory changes. Ask Astra to first map existing reusable abstractions and avoid unnecessary files.

| Component | Existing location / proposed extension |
|---|---|
| Tail/competitive attribution | `evaluation/attribution.py`, `p4_run.py`, new `evaluation/check2_diagnostics.py` if needed |
| Soft risk envelope | New experimental policy wrapper or versioned catalogue mask near `agent/catalog.py`; existing `agent/risk.py` remains authoritative |
| Competitive strategy | `agent/research.py`, `agent/policies.py`, `agent/competition.py`; version new behavior and its quote explanations |
| Fill and toxicity model | `agent/fillmodel.py`, `agent/features.py`, `quant/queueing.py`, `quant/toxicity.py`; distinct fitted resource schema |
| Event-triggered risk | `agent/engine.py`, `adapters/local.py`, `agent/orders.py`; explicit action dispatch and serialized event ordering |
| Competitive reward | `rl/rewards.py`, `rl/environment.py`, `rl/pipeline.py`; experimental reward type and exact terminal accounting |
| Self-play | Existing opponent mix + new immutable checkpoint population module if selected |
| Research driver | Reuse `evaluation/p4_run.py`, `p4_stats.py`, `p4_config.py` primitives without overwriting original studies |
| Evidence | `results/check2/<study-id>/` or a separate research output directory with manifests, hashes, seed registry and lock |
| Tests | `tests/test_check2.py` plus targeted existing tests; new deterministic fixtures and regression traces |
| Documentation | `docs/CHECK2_PLAN.md`, `docs/CHECK2_MATH.md`, `docs/CHECK2_RESULTS.md`, limitations and decision records |
| Inspector | Optional additional research view with explicit version/provenance and diagnostics |

### Final outputs expected from Astra/Codex

1. A source-grounded plan with each S/C item marked implement, test first, defer or reject, plus rationale. No unsupported claims of completed work.
2. Reproduction tests for confirmed issues; minimal corrections with evidence of old-behavior parity on valid inputs. Do not rewrite a validated subsystem for aesthetics.
3. A diagnostic report identifying the real tail and competition failure mechanisms; paired results and exact denominators.
4. A small experimental challenger set (prefer frozen c4 soft cap and one competition-aware rule first), with complete mathematical specification, parameters and versioned bundles. Only add RL training if diagnostic/pilot evidence supports it.
5. A preregistered study protocol with separate seed ranges, opponent families, gates, resource budget and stop rules. Independent test remains untouched unless a candidate passes.
6. A final strategy comparison showing absolute profit, relative profit, match points, downside, inventory, toxicity, activity, safety and timing. Distinguish pilot/validation/locked and synthetic/official. Record negative findings.
7. `CHECK2_RESULTS.md` with every item, source location, exact tests, old/new behavior, evidence effects, unresolved questions and a decision on whether the champion remains S5H. No CI or submission-report edits.

## 17. Final strategic recommendation for this follow-up

The best immediate opportunity is **not** another general-purpose neural architecture. The evidence points to c4_quantile's tail failure, the effectiveness of a stronger analytical child, and the gap between absolute profit and head-to-head points. Start with diagnostics, a small volatility/liquidity-aware risk overlay, and a queue/competition-aware deterministic challenger. Pursue relative-reward RL and population self-play only if the competition objective warrants the cost and fresh validation shows signal. Investigate toxicity through action-conditioned economic labels, not accuracy alone.

No proposed strategy is yet proven better than the selected S5H policy. The official mechanism, score and interpretation of fitted tabular parameters remain unknown. This is a planning and audit document based on source inspection and repository-reported evidence; it is not a new executed benchmark, a complete formal verification, or a recommendation to trade real capital. The previous check's regression results are reported by the repository, not independently rerun here.
