# Phase 3 — Robust and Adversarial Reinforcement Learning for AegisMM

**Project:** Yubi Problem Statement 3 — Adversarial Market-Making Agent  
**Repository:** https://github.com/Alphanj6770/Adversarial-Market-Making-Agent  
**Status:** Proposed implementation specification, not completed research  
**Date:** 12 December 2026  
**Target reader:** Developer implementing this plan in the existing AegisMM repository

---

## 0. Executive decision and scope

Build a small, reproducible reinforcement-learning extension to the existing exchange and agent. Preserve all Phase 2 evidence and the existing matching engine, order lifecycle, ledger, risk gate, snapshot recovery and terminal scoring. The learning policy may recommend quotes; it must never directly mutate venue state, submit orders around the gate, inspect hidden state, or override operational safeguards.

**Primary approach:** a hybrid, masked Double DQN that chooses among existing mathematical quoting behaviours (S5H). **Secondary approach:** a direct masked Double DQN over the existing S4-style action pairs (S5D). Then train the same selected architecture under domain randomization (S6R) and a bounded adaptive adversary (S6A). Population/self-play (S7) is optional and must follow meaningful single-agent results. Retain a frozen S4 candidate and a conservative matched S2 baseline as deployable alternatives. Do not implement an LLM simply to satisfy the word “agent.”

The central question is whether learning **when and how to quote** improves risk-adjusted net liquidation P&L and resilience to unfamiliar trading opponents beyond a tuned analytical strategy. A negative result is an acceptable research result. A neural network is not an improvement unless tested against matched controls.

### 0.1 Organizer requirement and unknowns

Yubi asks for an automated market maker with profitable quoting and resilience to adverse selection/toxic flow, and announces a head-to-head tournament with a leaderboard and live final. There is no explicit requirement for RL, a neural network, an LLM, a server, or a particular trading protocol in the provided wording. The scoring rule, exchange mechanism, SDK, market observability, tick/lot units, fees, order rules, limits, and time constraints remain unknown. This specification therefore targets the repository's **local** continuous FIFO limit order book and `local_v2` score. Treat all local parameters, stress distributions and objectives as hypotheses, not organizer rules. The official adapter remains unimplemented until the actual specification arrives.

### 0.2 Phase 2 starting point (reported, not rerun for this plan)

| Policy | Mean terminal P&L (ticks) | RMS inventory (lots) | Uptime | Episode mean/SD |
|---|---:|---:|---:|---:|
| S2 | 86.2 | 0.95 | 0.83 | 1.98 |
| S2_fee | 88.9 | 1.03 | 0.79 | 1.93 |
| S3_alpha | 83.9 | 1.17 | 0.81 | 1.84 |
| S3 | 83.7 | 1.44 | 0.84 | 1.69 |
| S4 / S4_joint | 97.6 | 1.95 | 0.70 | 1.68 |

The 300-episode Phase 2 design-v2 holdout shows S3 minus S3_alpha = −0.2 ticks (95% CI [−2.3, 2.1]); S3_alpha minus S2_fee = −5.1 [−8.7, −1.5]; S4_joint minus S2 = +11.4 [5.8, 17.4]. S4 increases raw P&L but uses more inventory and is not the strongest risk-adjusted policy. The report also notes operational fault performance, limited forecasting benefit and equivalence of S4_joint/S4 and S3_guarded/S3_alpha in the studied setting. The existing results do not establish that RL will help. All previously evaluated Phase 1/2 seeds, including 5001–5030, are retired for Phase 3 selection/testing.

Read `README.md`, `docs/MATH.md`, `docs/PHASE_2_REPORT.md`, `docs/PROTOCOL.md`, `docs/tournament.md`, `PHASE_2.md`, `SUBMISSION.md` before implementation. Pin the actual starting Git SHA in the run manifest before touching code. This plan is based on inspecting `main`, not independently executing its tests.

### 0.3 Priority order and definition of done

| Priority | Deliverable | Gate |
|---|---|---|
| P0 | Safe resumable simulator and exact reward | Existing regression remains unchanged; deterministic transition/reward tests |
| P0 | Baselines and frozen split protocol | Fresh Phase 3 seeds, identical economic accounting and controls |
| P1 | Hybrid action catalogue and masked linear/bandit controls | Legal actions, causal features, deterministic inference |
| P1 | Hybrid Double DQN with trained artifact | Repeatable training, offline inference parity, no bypass of safety |
| P1 | Domain randomization and robustness tests | Comparison with non-randomized model using matched budgets |
| P2 | Direct 25-action DDQN | Only if hybrid integration and evidence are sound |
| P2 | Bounded adversary and alternating best responses | Explicit budget, no arbitrary reward tampering, frozen-opponent validation |
| P3 | Population training/self-play, recurrent/distributional RL | Optional, justified by observed failures |
| P0 final | Tournament readiness, report and one-command reproduction | Explicit artifact, safety evidence, limitations and no fabricated official compatibility |

---

## 1. Architecture and boundaries

```mermaid
flowchart TD
  P[Episode plan and named RNG streams] --> X[Exchange and deterministic kernel]
  O[Noise traders / informed trader / opponents] --> X
  X -->|delayed public and private reports| L[LocalBot adapter]
  L --> E[AgentEngine single writer]
  E --> F[Features and observable state]
  F --> A[Masked action catalogue]
  A --> H[Hybrid or direct RL policy]
  H --> Q[Desired Quote]
  Q --> G[Terminal adjust / reconcile / RiskGate]
  G --> L
  L -->|approved submit cancel snapshot| X
  X -->|training-only economic truth| R[Reward and transition collector]
  R --> T[Offline trainer and validation]
  T --> B[Hashed frozen model bundle]
  B --> H
```

The dashed conceptual boundary is critical: the exchange ledger and hidden simulator state may be used by the **training environment to calculate reward**, but not as input to the deployed decision function. Policies receive only observable, delivered data. An observation cannot be improved retrospectively after a delayed event arrives. The learner is not an exchange participant with privileges beyond other makers.

### 1.1 Proposed file layout

```text
configs/
  research-phase3.toml          # protocol, split, gates, economic and training config
  rl-smoke.toml                 # small disposable debug split, never evidence
  phase3-adversary.toml         # fixed bounded perturbation catalogue
src/aegismm/
  agent/
    policies.py                # add policy factory hooks, leave old strategies intact
    engine.py                  # optional predecision hook, observation extension, tracing
    rl_policy.py               # pure-Python frozen policy and fallback handling
    action_catalog.py          # shared deterministic actions, masks, quote construction
    bundle.py                  # v2 RL support, v1 compatibility
  sim/
    kernel.py                  # resumable boundary scheduling API if required
    scenarios.py               # opt-in domain randomization, causal adversarial shocks
    adversary.py               # bounded controllers; separate from maker observation
  rl/
    environment.py             # reset/step, persistent exchange, external action injection
    observations.py            # immutable, versioned feature vector + mask
    rewards.py                 # accounting and shaping, exact terminal adjustment
    replay_buffer.py           # training transitions and sampling
    networks.py                # PyTorch training-only MLP/optional GRU
    dqn.py                     # masked Double DQN trainer
    controls.py                # random, static, rule switch, contextual bandit
    domain_randomization.py    # parameter sampling and manifests
    adversarial_training.py    # alternating frozen policies
    population.py              # optional frozen opponent pool
    export.py                  # canonical JSON weights + inference parity tests
  evaluation/
    runner.py                  # extract episode builder/finalizer shared with RL env
    research_rl.py             # fit/select/freeze/evaluate; no test during selection
    match.py                   # accept explicit opponent BotSpecs and frozen models
    metrics.py                 # risk-adjusted and robustness metrics
  cli.py                       # explicit train/evaluate/export/match commands
  site.py                      # Phase 3 evidence ingestion, do not overwrite Phase 2
scripts/
  reproduce_phase3.py
  profile_rl.py
tests/
  test_rl_env.py
  test_rl_reward.py
  test_rl_observations.py
  test_rl_actions.py
  test_rl_learning.py
  test_rl_bundle.py
  test_rl_adversary.py
  test_rl_evaluation.py
docs/
  PHASE_3.md                   # this plan
  PHASE_3_MATH.md              # living implemented math, divergences from plan
  PHASE_3_REPORT.md            # measured evidence, not predictions
results/phase3/                # frozen small reproducibility evidence
runs/                          # ignored large checkpoints, replay buffers and raw logs
```

Do not create competing simulator, order book, or terminal-scoring implementations. Factor shared code instead of copying it into `rl/environment.py`. Keep all new code optional when invoking existing Phase 2 paths.

### 1.2 Existing interfaces and changes

- `evaluation/runner.py::run_episode` currently builds the plan, exchange, participants and `LocalBot`, calls `Kernel.run(T)`, freezes matching, drains reports, reconciles ledgers, cancels owner orders, liquidates on a book clone, and scores. Extract an `EpisodeSession` factory and a single finalization path that both old `run_episode` and the new RL environment call.
- `LocalBot.tick` calls `engine.decide(now)` and sends returned actions; it schedules the next tick. Add an opt-in controllable decision boundary for the training maker only. Other makers, informed/noise participants and transport continue normally. Do not add a second independent periodic tick for the learner.
- `AgentEngine.decide` performs recovery, freshness checks, feature sampling, `begin_decision`, policy invocation, terminal adjustment, reconciliation, records and invariant checks. Split into prepare/execute or use a scheduler pause hook at the exact policy boundary. Preserve ordering and ensure each hook runs once. The policy object may hold model state, but it has no exchange reference.
- `View` currently contains time, midpoint, visible depth, inventory, variance, alpha, capacity, fee, existing quote prices and a loss callable. Extend with an immutable observable context for pending exposure, message tokens, freshness age, features and bounded histories; no hidden price or opponent private data. Preserve backward-compatible constructors/defaults for old tests.
- `BotSpec`/`make_policy` currently pass policy name, fill model and fallback flag; add explicit typed policy resources for RL weights/child configs. Ensure CLI, runner, exporter, replay, tournament mock and site can resolve the new resources. Do not add an untracked global checkpoint path.
- `StrategyBundle` currently schema v1 and fixed supported policy IDs. Add strict v2 schema for RL, keep v1 reader and regression, validate all new fields and capabilities. Only explicit policy loading; never use “latest checkpoint”.

---

## 2. Financial and market microstructure foundations

### 2.1 Units and notation

Prices p and mid m are ticks per lot; quantity q is signed integer lots; cash C is ticks of money (stored as integer subticks with S=100 subticks/tick). Time is seconds in formulas and integer microseconds for simulated scheduling. Variance rate V is ticks²/s. Fees c_m, c_t are ticks per lot. Q is the hard inventory limit, not the RL action-value function, which will be written Q_θ. Use γ_AS for risk aversion and γ_RL for discount to avoid confusion. All experiments are one-lot quoting unless explicitly revalidated.

Current reference configuration: one synthetic instrument SYN, tick_value=0.01 currency units, maker fee 0.10 tick/lot, taker fee 0.20, Q=10, Δ=0.25 s, horizon H=5 s, episode 150 s, reduce-only window 10 s, final cancellation 3 s. Typical latency 2 ms submit/cancel, 5 ms book/trade, 3 ms ack and 6 ms fill. These are defaults to preserve in nominal experiments, not official exchange parameters.

### 2.2 Latent market and adversarial participants

The repository uses an arithmetic diffusion with jumps:

$$F_{t+dt}=F_t+\mu_z dt+\sigma_z\sqrt{dt}\,\epsilon_t+J_t,\qquad \epsilon_t\sim N(0,1).$$

For independent noise arrival intensity λ_N, the number of arrivals in a grid interval is Poisson(λ_N dt). Background makers estimate lagged noisy F and mildly skew by inventory. An informed trader sees $I_t=F_t+\epsilon^I_t$; it buys only if $I_t-a_t>c_I$ and sells if $b_t-I_t>c_I$. Orders execute through the actual book, so fills depend on current quotes, available depth, queue, competing orders and delays. The adversary may not fabricate fills or bypass matching.

A conditional toxic buy fill can be expressed as $E[m_{t+H}-p\mid\mathrm{buy\ fill}]<0$ before fees; a toxic sell fill has $E[p-m_{t+H}\mid\mathrm{sell\ fill}]<0$. A positive buy imbalance need not be toxic; it is a potential signal requiring empirical validation. Separate volume pressure, price movement, and adverse residual after forecast. Do not label all losses “informed trades” or expose informed trader IDs to the learner unless official market data provides comparable information.

### 2.3 Exact economic accounting

Let d=+1 for a maker buy, −1 for a maker sell, v lots, execution price p, and actual fee f in ticks including quantity. Then

$$q'=q+dv,\qquad C'=C-dvp-f.$$

Marked wealth $W=C+qm$. At a fill at fixed reference mid m:

$$\Delta W_{\mathrm{execution}}=dv(m-p)-f.$$

With a subsequent new mark m':

$$W'-W=dv(m-p)-f+(q+dv)(m'-m).$$

For multiple fills and marks use the existing exact attribution semantics, not an approximate sum of spread captures. A profit from holding inventory is revaluation, not guaranteed market-making skill. Preserve fee-account conservation and exact integer subticks. Use a floating representation only in the neural loss after exact accounting.

**Hand fixture:** C0=0, q0=0, m0=1000. Buy one at 999 with 0.1 fee: C=−999.1, q=1, wealth at 1000 = +0.9. Mid falls to 997: W=−2.1. Sell at 996 with 0.1 fee: C=−3.2, q=0, final W=−3.2. Attribution: +0.9 execution net, −3 revaluation, −1.1 execution net = −3.2. A spread-only reward would incorrectly favour holding the position.

### 2.4 Terminal score

Use `evaluation/scoring.py::liquidate` unchanged. After freeze, drain and reconciliation, cancel own quotes and sweep a *clone* of final book, paying taker fees. If not enough liquidity exists, value residual long lots at reference m−stress and short lots at m+stress. No hidden F may be substituted for a missing valid mark.

$$P=W_{\rm liq}-W_0,\qquad W_0=C_{\rm initial}\quad(q_0=0).$$

An episode with residual inventory and no valid reference is unscorable; flag it as a failed evidence gate. Do not silently replace it with zero P&L in reported means.

---

## 3. Analytical priors and controls to retain

### 3.1 Avellaneda–Stoikov (S2)

Assume arithmetic driftless reference, exponential utility $U(W)=-e^{-\gamma_{AS}W}$, and a Gaussian holding return over τ. For fixed q,

$$E[e^{-\gamma_{AS}q\Delta m}]=e^{\gamma_{AS}^2 q^2 V\tau/2}.$$

The certainty equivalent is therefore $q m-R(q)$ where $R(q)=\frac12\gamma_{AS} V\tau q^2$. Its marginal inventory term gives reservation centre $r=m-\gamma_{AS} V\tau q$. In the exponential-intensity approximation $\lambda(\delta)=A e^{-k\delta}$, maximize a one-sided CARA gain factor proportional to $e^{-k\delta}(1-e^{-\gamma_{AS}(\delta-c_*)})$. Differentiating in δ gives $e^{-\gamma_{AS}(\delta-c_*)}=k/(k+\gamma_{AS})$ and hence $\delta=c_*+\ln(1+\gamma_{AS}/k)/\gamma_{AS}$, where $c_*$ represents the relevant reservation/holding cost in this simplified local derivation. Using the symmetric one-lot inventory approximation yields the existing policy:

$$r=m-\gamma_{AS} V\tau q,\quad h=\frac12\gamma_{AS}V\tau+\frac{\log(1+\gamma_{AS}/k)}{\gamma_{AS}}.$$

For γ_AS→0 the last term tends to 1/k. τ is clipped at `tau_cap_s` in AegisMM. This is an A–S-inspired approximation, not the exact solution of the simulator's adversarial limit-order game. The simulator does not generate all fills using that exponential intensity; k is a tuned parameter. In `s2_fee`, include maker fee and matched minimum width/legalization. Keep rounding bid down, ask up, strictly passive placement and price bands.

**Fixture:** m=1000, γ_AS=.004, V=.64, τ=60, q=5, k=.7. Risk coefficient a=.1536, r=999.232, h≈1.5013053. Quotes before rounding 997.7307/1000.7333; outward rounded 997/1001 if legal. Existing tests cover this.

### 3.2 Observed variance, alpha and toxicity (S3)

For fresh sampled mid observations, EWMA variance rate:

$$V_i=\rho V_{i-1}+(1-\rho)\frac{(m_i-m_{i-1})^2}{dt},\quad \rho=2^{-dt/h_V}.$$

Weighted midpoint $m_w=(aB+bA)/(B+A)$ and imbalance $(B-A)/(B+A)$ use best sizes B,A. Signed-flow feature uses decayed signed volume S and total N: $x_2=S/(N+v_0)$ (zero when effectively no flow). OFI event increment is

$$e_i=\mathbf1_{b_i\ge b_{i-1}}B_i-\mathbf1_{b_i\le b_{i-1}}B_{i-1}-\mathbf1_{a_i\le a_{i-1}}A_i+\mathbf1_{a_i\ge a_{i-1}}A_{i-1}.$$

The code decays and normalizes OFI by depth, clips to [−1,1], resets prior top across gaps. Freeze $x_t=(m_w-m,x_2,x_3)$ at the decision. Ridge regression fits standardized Z without intercept:

$$\hat b=(Z^TZ+n\lambda I)^{-1}Z^Ty,\quad y=m_{t+H}-m_t.$$

Map coefficients back to raw units and clip α. A label is valid only after a delivered update later than H establishes the last valid mark at/before H and the feed epoch matches. Missing/invalid/stale labels are censored. Keep attribution to the existing order's decision record, not a future reconstructed feature vector.

For a maker fill, signed residual $e=d[(m_H-m_0)-\alpha_0]$ separates unanticipated price changes from the forecast. Estimate

$$L_d=\min(L_{cap},\max(0,-\frac{\sum_iw_ie_i}{n_0+\sum_iw_i})),\quad w_i=2^{-age_i/h_L},\quad n_{eff}=\frac{(\sum w_i)^2}{\sum w_i^2}.$$

S3: $r'=r+\alpha$, $b=r'-(h+c_m+wL_b)$, $a=r'+(h+c_m+wL_a)$, plus minimum width and legalization. S3_guarded adds soft inventory and volatility adjustments. Because Phase 2 found no incremental toxicity benefit, include **alpha-off and toxicity-off actions/ablations**, and do not force the RL agent to rely on either.

### 3.3 S4 and S4_joint: myopic optimizer versus long-horizon RL

S4 estimates probability of ≥1 fill during a decision-length send-to-fill window. Counts indexed by side, clipped price distance, approximate visible queue depth, and kept/fresh. It shrinks sparse bins to a distance pool and then side pool. Rejected orders are zeros; interrupted or unresolved windows are censored, not falsely declared no-fill. This is smoothing, not an independently calibrated Bayesian posterior.

$$G_d(p)=P_d(p)\left[d(m+\alpha-p)-L_d-c_m-\Delta R_d\right],\quad \Delta R_d=\frac{a}{2}(2qd+1),\ a=\gamma_{AS}V\tau.$$

If B,A are Bernoulli bid and ask fill indicators, then

$$E[R(q+B-A)-R(q)]=a\left[q(P_b-P_a)+\frac12(P_b+P_a-2P_{ba})\right].$$

Use Fréchet bounds $\max(0,P_b+P_a-1)\le P_{ba}\le\min(P_b,P_a)$. Existing S4_joint uses the lower bound for a conservative penalty. Both fills with probability 1 imply zero net inventory change. The model estimates probability and edge over a limited horizon, with an explicit inventory proxy. RL can estimate future returns conditioned on state and action, including queue retention, subsequent competitive behaviour and finite session horizon. It can also overfit more severely.

Keep baseline controls: idle, S0/S1, S2, tuned S2_fee, S3 variants, S4_joint, static hybrid choice, heuristic switch, and nonsequential contextual bandit with same features/actions. Tune baseline parameters with a comparable validation budget; also report frozen Phase 2 bundles as historical controls separately. Do not accidentally refit baselines on Phase 3 holdout.

---

## 4. The mathematical RL problem

### 4.1 POMDP rather than fully observable MDP

The latent simulator state $s_t$ includes F, regime, full queues, competing agents' internal states, transport buffers and future random shocks not yet realized. The agent sees only delivered observations $o_t\sim O(s_t)$. Hidden information and delayed reports make this a partially observable stochastic control problem (POMDP). The policy is $\pi(a_t\mid h_t)$ where $h_t=(o_0,a_0,\ldots,o_t)$; a finite vector plus bounded history is an approximation to sufficient statistics. Neither the exact state transition nor a truly Markov observation is guaranteed.

The environment advances the existing continuous event stream at decision epochs $t_i=i\Delta$. Actions are **desired quote intentions**; stochastic execution and gate outcomes occur inside transition $P(s_{i+1}\mid s_i,a_i)$. Session time is included to make the finite-horizon decision meaningful. Define an admissible action set $\mathcal A(o_t)$ via public/local safety and legality checks. Hard constraints are enforced by the existing engine, not by a reward penalty.

Finite-horizon return:

$$G_i=\sum_{j=i}^{N-1}\gamma_{RL}^{j-i}r_j.$$

Start with γ_RL=1 for a finite episode with exact economic alignment and compare 0.995 and 0.999 on validation only if stability or horizon credit assignment is problematic. With Δ=.25 s, γ=.995 has an approximate effective horizon 50 seconds, γ=.999 about 250 seconds; γ<1 changes the objective by discounting later rewards and breaks exact telescoping, so label this choice. An optional duration-aware discount $e^{-\kappa\Delta t}$ is needed only if decision intervals vary.

### 4.2 Objective and risk constraints

Economic score is the primary outcome. Train a dense shaped reward and validate with the declared selection function, separately:

$$\max_\pi E[P-\lambda_I I-\lambda_M M],\qquad I=\int_0^T(q_t/Q)^2dt,$$

where M counts actual agent submit/cancel messages (define snapshot messages separately). This is not identical to Phase 2 selection J; the difference is intentional and must be measured, not hidden. An unshaped control uses λ_I=λ_M=0 with all hard limits intact. The inventory penalty's units are ticks/s times normalized squared inventory integrated over time. Prefer exact event-time integration of venue inventory, with sampled approximation only if tested against exact values.

Hard constraints:

$$-Q\le q-U_a\le q+U_b\le Q,\quad H_{credit}\ge0,\quad tokens\ge0.$$

For a proposed buy quantity $n_b\le\max(0,Q-q-U_b)$, sells $n_a\le\max(0,Q+q-U_a)$; $U$ includes SENT, LIVE and CANCEL_PENDING. Credit reserves limit notional plus worst fee until accounted fills and terminal evidence. The message bucket preserves capacity for cancellations/snapshots. On stale data, pause/recover/cancel according to engine rules. RL cannot choose actions in a paused/halted state or override terminal reduce-only rules. The policy's feasible mask can improve sample efficiency but is not a proof of execution safety.

### 4.3 Reward design and proof of telescoping

Use a training-only economic ledger and reference marks from the same venue semantics as Phase 2. Let P_i be a valid marked equity difference from W0 at a boundary. During an invalid-mark interval do not use F, a fabricated mid, or NaN. Choose an explicit carried valuation: retain last valid mid for accounting continuity, mark that reference stale/invalid, accumulate all cash and inventory changes, and reconcile when a valid mark returns. Before the first mark use initial cash as accounting anchor and defer marking until a valid mark; no hidden price. These bookkeeping proxies are not reported as valid observed wealth and cannot enter the deployed observation. Never drop accumulated changes. At terminal always substitute the exact liquidation score P. If unscorable, record failure, exclude from training sample as an invalid episode (or stop run) and fail evidence gate; report counts and reasons, never quietly delete difficult valid episodes.

For i<N−1:

$$r_i=P_{i+1}-P_i-\lambda_I\int_{t_i}^{t_{i+1}}(q_u/Q)^2du-\lambda_M M_i.$$

For final transition, use P_N=P (not both mark-to-market and a second full P reward). Initialize P_0=0 even if predecision events occur; incorporate any initial interval into first reward. With γ_RL=1:

$$\sum_i r_i=P-\lambda_I I-\lambda_M M.$$

Log both raw ΔP and shaped reward. Do not subtract maker fees a second time; C already includes them. Do not reward raw fill volume; do not reward inventory markups independently of the wealth delta. Never penalize compulsory safety actions in a way that changes the engine's decisions; track message categories for analysis. Freeze training if accounting mismatch exceeds one subtick in exact raw sum.

**Numerical example:** equity 0 → 0.9 → −2.1, terminal liquidation −3.2. Raw step rewards 0.9, −3.0, −1.1 sum to −3.2. If total normalized inventory integral is .015 s, λ_I=2 ticks/s and 4 chargeable messages at λ_M=.01 tick/message, total shaped reward is −3.27. No terminal penalty duplication.

Alternative research objectives (optional, not default): lower-tail CVaR of terminal P, risk-sensitive utility or distributional DQN. CVaR lower-tail reward $\operatorname{CVaR}_{\alpha}(P)=\max_\eta[\eta-\alpha^{-1}E[(\eta-P)_+]]$ for α=.05. A mean-CVaR training loss requires an appropriate episodic/distributional method; a per-step penalty on worst daily P is not an equivalent Bellman reward. Do not claim a standard DQN optimizes CVaR just because validation reports it.

---

## 5. Observable feature contract

Implement `ObservationV1` with ordered names, units, transform, bounds, availability bits, source and timestamp semantics. Define a finite fixed dimension D from the catalogue, not a magic number in network code. All data are available by the predecision boundary, never by event venue timestamp alone if the report arrived later. Freshness includes receipt and source ages. Reset histories on episode reset; on data gaps invalidate dependent history and recurrent state where applicable.

| Group | Example feature(s) | Transform / source |
|---|---|---|
| Inventory | q, U_b, U_a, remaining bid/ask capacity | divide by Q; local ledger and OrderManager |
| Credit | affordable buy lots, credit headroom fraction | cap and normalize; no giant raw cash values |
| Clock | elapsed, remaining, drain/final flags | divide by T; known clock only |
| Market | spread, midpoint movement at 1s/5s, weighted-mid diff | relative ticks, clip; delivered fresh book |
| Liquidity | top sizes, imbalance, depth per side (up to 3) | log1p size; missing masks |
| Flow | signed-flow ratio, OFI, volume, recent buy/sell activity | bounded; causal decay; use explicit flow shrinkage |
| Variance | V, fast/slow V ratio | log1p or sqrt normalized; prevent division by zero |
| Prediction | alpha (optional), coefficient availability | clip ±alpha_max; train-only fitted artifact |
| Toxicity | L_b/L_a at touch/deeper, effective count/weight | normalize by cap; low support flag |
| Existing orders | working bid/ask distances, age, state, remaining lots | signed distances; absent/state masks |
| Competition | observable changes at touch, queue/depth proxy, own quote relative rank | no other owners' internal state or hidden identity |
| Transport | book/trade receipt age, source age, gap flags, token fraction | normalized local state; never configured hidden latency schedule |
| Recent own execution | signed fill rate, realized fee, recent delivered markout | causally resolved events only |
| History | last 4–8 observations/action outcomes | optional; no future, reset across sessions/gaps |

Use translation-invariant price features rather than absolute F or absolute price unless price band proximity matters. Keep known price-to-band distances if needed. For stable normalization: fit mean/scale on training observations only (or fixed documented physical scales), use min scale epsilon, clip to e.g. ±5, freeze at export. For missing data use deterministic sentinel plus bit, not a future imputation. Use only the same input pipeline at training and deployment. Never fit normalizer across test data. Include field order/hash in artifact. The zero-forecast and absent-capability case must be explicit.

**Leakage tests:** perturb hidden fundamental/opponent state while replaying identical delivered histories, assert identical observations, masks and quotes; delay a report across a boundary, assert absent before delivery; change all future events, assert prior decisions identical. Do not expose regime labels, seed, opponent IDs, future order flow, exchange ledger cash/inventory before corresponding delivered reports, authoritative unseen queue position, or training reward as a deployment input. Simulator-only telemetry goes in a separate `info` object unavailable to policy.

---

## 6. Action designs and safe masks

### 6.1 Primary hybrid policy S5H (small action count)

A hybrid policy chooses a mathematical behaviour at each valid decision. Initially use a fixed catalogue of 12 action IDs. Freeze child strategy configs selected from training/validation; use the same delivered View and feature definitions for all children. Child policy `quote` must be side-effect-free with respect to state (stateful guard statistics must not be mutated by enumerating candidates). Either refactor guards to explicit per-step updates or keep stateful guard out of v1. A single engine owns orders, not one per child.

| ID | Behaviour |
|---:|---|
| 0 | withdraw both desired sides (always admissible as intention) |
| 1 | matched S2_fee (alpha=0, toxicity weight=0) |
| 2 | S2_fee + one tick wider per side before legalization |
| 3 | S2_fee − one tick narrower per side, subject to min width/passivity |
| 4 | S3_alpha (frozen alpha, w=0) |
| 5 | S3 full (same frozen forecast, toxicity applied) |
| 6 | S4_joint (frozen fill model and config) |
| 7 | S4_joint bid-only |
| 8 | S4_joint ask-only |
| 9 | S2_fee bid-only |
| 10 | S2_fee ask-only |
| 11 | keep current working quotes (if any; no new risk) |

Do not call S4 with missing model or unsupported observations and label it S4. Disable candidate or use an explicitly logged configured child fallback; prefer disable when possible. Ensure S2_fee alpha=0 even though shared feature layer estimates alpha; replace only child view fields and cfg, not global engine state. Children may have different tuned γ_AS/k; preserve the shared inventory/fee/message contract. Recompute full quote legality after width changes. S4 action logs must reflect the actually selected child. Deduplicate equivalent actions deterministically (lowest ID or keep-priority declared once); if distinct state effects exist, do not deduplicate merely because current desired price matches. Same action catalogue for hybrid DDQN, static and contextual bandit comparisons.

The hybrid design is preferred because the policies already encode financial priors and the network learns when each is suitable. It also remains explainable. Potential drawback: the best quote might be outside the fixed catalogue.

### 6.2 Direct policy S5D (25 nominal combinations)

For best bid b and ask a, define per-side actions:

| action ID | bid price | ask price |
|---:|---|---|
| 0 withdraw | None | None |
| 1 keep | live bid | live ask |
| 2 join | b | a |
| 3 improve | b+1 | a−1 |
| 4 deeper | b−1 | a+1 |

Pair ID = 5*i_bid+i_ask, outputs 0…24. Quote one lot per selected side, as in current S4. Do not add arbitrary continuous prices until this baseline is validated. Keep preserves existing reserved exposure; new quotes require available capacity; price-band and opposite-touch checks apply. A bid/ask pair must not cross itself. With a one-tick spread, improve can be illegal. With no live quote, keep is unavailable. If a new candidate equals an existing working quote, collapse to keep subject to current engine semantics. SENT/CANCEL_PENDING orders may block new execution; masks should account for working state but not pretend cancellations complete immediately. Label “withdraw” as desired cancellation, not guaranteed instantaneous disappearance.

### 6.3 Action masking and execution semantics

Define binary vector $M(o)\in\{0,1\}^K$. The mask should exclude definitely invalid/unsupported desired actions (band, crossing, capability, known capacity, quote size, terminal restrictions); avoid claiming a guaranteed fill or immediate cancel. A safe no-new-order intention must always exist. The risk gate remains definitive, and may clip or reject actions after mask construction due to reconciliation state. Use a canonical deterministic tie-break and the same mask in exploration, exploitation, target computation, validation and frozen inference.

Record selected ID, decoded requested quote, effective approved actions, engine rejection/reason, kept order and terminal override. **Store selected intention as action in replay**, not a retrospectively relabelled execution: the transition includes the stochastic gate response. Do not give learning credit for a different action. Report the intervention rate. If most actions alias to the same result, improve the action design rather than inflating model complexity. Repeated unsafe intention rate should be an explicit diagnostic even when hard gates prevent actual violations.

---
## 7. Simulator-to-RL integration (P0, before training)

### 7.1 Reset and step contract

Implement an optional Gymnasium-style interface (the core may use plain Python; an optional wrapper can expose Gymnasium). `reset(seed, scenario, opponent_specs)` builds a fresh session, returns first observable observation and mask, and initializes reward accounting, no previous episode state. `step(action_id)` consumes exactly one prepared decision, then advances events to the next boundary or terminal. It returns `(obs, reward, terminated, truncated, info)`. Define a fixed action space K and observation vector D; return masks in observation or info consistently. Do not call `run_episode` from `step` or recreate the book each time.

Critical detail: `Kernel.run(until)` currently drains **all** events at timestamps ≤ until, including same-timestamp events ordered by priority and insertion sequence. A naive `run(next_decision_time)` then manually injecting a policy decision can process later-priority events too early. Add an explicit pause/resume at a designated prepolicy event, or an incremental event cursor whose stop condition includes `(timestamp, priority, insertion_seq)`. Never pop and discard the remainder at that timestamp. Keep the learner's original seat priority and exact order of recovery/feature/reconciliation calls. Do not run future events to construct `obs`. Assert kernel time and sequence monotonicity. An immutable `PreparedDecision` should contain the exact View and decision record created after prechecks; ensure `finish_decision` can only be invoked once. Trace the original policy selected quote and actions if using old baseline in the new environment.

During stale/paused/halted decisions, the engine performs required housekeeping without asking for a learned action. Maintain a fixed decision clock by exposing a forced no-choice/withdraw intent with mask `{0}` and no policy override, or aggregate forced intervals into a transition with correct elapsed time; **choose fixed-clock forced transitions for v1**. A forced transition is valid and its economic effect remains in replay; mask only the safe action. If engine halts, continue mandated close/recovery simulation to terminal; do not hide resulting P&L or count it as a clean episode. Training may use this as a failure signal while evaluation fails the operational gate. Distinguish actual invalid simulator episodes from economically poor but valid episodes.

```python
# Pseudocode; names illustrate intended interface, not existing functions.
def reset(seed, scenario, opponents):
    session = build_session(config, seed, scenario, opponents)
    session.advance_to_predecision_or_terminal()
    reward_accumulator.start(initial_wealth=session.initial_wealth)
    return make_observation(session.prepared), public_info()

def step(action_id):
    prepared = session.prepared
    assert prepared is not None and prepared.mask[action_id]
    quote = decode_action(action_id, prepared.observable_context)
    session.finish_prepared_decision(quote)   # ordinary engine, gate, transport
    session.advance_to_predecision_or_terminal()
    if session.at_cutoff:
        result = session.finalize_once()       # original freeze/drain/sweep path
        return terminal_observation(), reward_accumulator.close(result), True, False, audit(result)
    return make_observation(session.prepared), reward_accumulator.advance(), False, False, audit()
```

At terminal, distinguish `terminated=True` (natural end incl liquidation) from an external debug/time-budget truncation. Truncated incomplete episodes cannot be reported as full tournament outcomes. When using replay, bootstrap a truncation only from a valid nonterminal next observation with correct mask; if not available discard that transition and report it. Never bootstrap a terminal liquidation. Preserve `record_path` and replay digest ability.

### 7.2 Validation of the environment itself

Run existing S2 and S4 through both original runner and RL wrapper with a deterministic scripted selection returning exactly original desired quotes. For the same regime, seed, configuration and seats compare exact command sequence, event digest, fills, cash/inventory, score, invariant counts and order lifecycle. Test ties at same timestamps, fill-before-ack, cancel races, queued reports across end time, no valid mark, initial invalid mark, stale feed, dropped/duplicated reports. Differences must be explained and fixed; if a deliberate new simulator version changes old digests, version it and rerun all comparison policies in the new environment. Preserve legacy Phase 2 path and evidence. Do not proceed to learning until parity tests pass.

---

## 8. Learning algorithms and training specification

### 8.1 Minimal controls before deep RL

1. **Uniform legal action control:** sample from mask with seeded RNG. Tests decoding, masks, economics and exploration coverage. Never used as final candidate solely on test P&L.
2. **Best static behaviour:** choose one hybrid ID on validation, including the matched S2/S4 options. Separates gains from action catalogue selection versus state dependence.
3. **Heuristic switch:** choose conservative/wide or one-side risk-reducing action when variance, exposure or stale-adjacent signals exceed frozen thresholds; otherwise S4. Tune thresholds with fixed budget. No regime-label access.
4. **Contextual bandit (linear):** estimate immediate shaped reward `r`, use ridge regression per action $\hat\theta_a=(\lambda I+\sum_{i:a_i=a}x_ix_i^T)^{-1}\sum_{i:a_i=a}x_ir_i$. Explore masked legal actions with ε-greedy or UCB during training; greedy on validation. This is a myopic control; it does not claim logged transitions are IID or that actions have no future consequences. Compare γ_RL=0 DQN with same capacity as a matched nonlinear myopic ablation.
5. Optional tabular Q-learning on coarsened inventory/spread/vol/imbalance/time for a tiny fixture. Useful for checking sign, target and masking, not intended to beat the full model.

### 8.2 Double DQN derivation

For policy π, value is $Q^\pi(h,a)=E_\pi[G_i\mid h_i=h,a_i=a]$. For fully Markov state the optimal Bellman relation is

$$Q^*(s,a)=E[r+\gamma_{RL}\max_{a'\in\mathcal A(s')}Q^*(s',a')\mid s,a].$$

For approximate observation x, train $Q_\theta(x,a)$ by temporal difference. Ordinary DQN maximizes and evaluates with the same target estimate, creating possible overestimation. Double DQN separates selection (online) and evaluation (target):

$$a^*=\arg\max_{a':M'(a')=1}Q_\theta(x',a'),$$
$$y=r+(1-d)\gamma_{RL}Q_{\bar\theta}(x',a^*),\quad d=\mathbf1_{\rm terminated},$$
$$\mathcal L(\theta)=\frac1B\sum_{j=1}^B\operatorname{Huber}_{\delta}(Q_\theta(x_j,a_j)-y_j).$$

Huber loss: $L_\delta(u)=u^2/2$ if |u|≤δ and $\delta(|u|-\delta/2)$ otherwise. δ=1 in scaled reward units. Gradient only through selected online action value, detach targets. For terminal rows do not compute argmax over all-zero next mask. Ensure no action selected with mask false. Use `-inf` (or a safe negative bound in numerical implementation) only for selection, not as a learned regression target. Target network updated periodically by copying online weights; no backprop through target. The Bellman relation is exact only for Markov state; observation aliasing, approximation and finite replay prevent any optimality/convergence guarantee here.

Exploration: with probability ε sample a legal action uniformly; otherwise greedy argmax with deterministic tie break. Anneal ε by eligible training decision count (not by wall-clock); avoid test-time exploration. Use distinct RNGs for episode shocks, opponent selection, action exploration, weight initialization and minibatch sampling. Report effective distribution of actions and masks rather than assumed exploration coverage.

### 8.3 Architecture

Hybrid K=12 or direct K=25. Input dimension D from schema. Two hidden layers 64/64 with ReLU, linear output K. Number of parameters including biases is

$$N_p=64(D+1)+64(64+1)+K(64+1).$$

For D=40, K=12: 7,564 parameters; K=25: 8,409. This is deliberately small, CPU-friendly, and easy to export. Use no softmax for Q-values. Optional dueling head only after baseline: $Q=V+A-\operatorname{mean}(A)$ with a defined legal-mask centering convention; ablate parameter count and architecture. Use an MLP with bounded history before attempting an LSTM/GRU. A recurrent variant requires episode sequences, hidden-state reset, burn-in and masks; do not train it from independently shuffled one-step transitions with arbitrary hidden state.

```python
class QNet(nn.Module):
    def __init__(self, d, k):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(d, 64), nn.ReLU(),
                                 nn.Linear(64, 64), nn.ReLU(), nn.Linear(64, k))
    def forward(self, x):
        return self.net(x)

# Sketch: split terminal rows before argmax to avoid empty terminal masks.
with torch.no_grad():
    y = rewards.clone()
    active = ~terminated
    if active.any():
        scores = online(next_obs[active]).masked_fill(~next_mask[active], -torch.inf)
        chosen = scores.argmax(dim=1, keepdim=True)
        y[active] += discount[active] * target(next_obs[active]).gather(1, chosen).squeeze(1)
pred = online(obs).gather(1, actions[:, None]).squeeze(1)
loss = F.smooth_l1_loss(pred, y)
optimizer.zero_grad(set_to_none=True)
loss.backward()
torch.nn.utils.clip_grad_norm_(online.parameters(), 10.0)
optimizer.step()
```

### 8.4 Initial hyperparameters (proposed, not optimized)

| Item | First implementation |
|---|---|
| Model | 2×64 ReLU, masked DDQN |
| Optimizer | Adam, learning rate 3e−4 |
| Replay | Uniform circular buffer 200,000 transitions; no prioritized replay initially |
| Batch | 128 |
| Warmup | 10,000 decisions, mask-respecting random actions |
| Update | 1 gradient update per 4 eligible environment decisions after warmup |
| Target sync | every 1,000 gradient updates |
| Epsilon | 1.0 to .05 linearly over 60% training decisions |
| Discount | 1.0 first; .995/.999 validation variants if justified |
| Reward scale | fixed 1 tick/unit initially, optional train-only fixed rescale; no silent clipping |
| Inventory penalty λ_I | 2 ticks/s of normalized q², compare 0 and 0.5 |
| Message penalty λ_M | 0.01 tick/submit or cancel, compare 0 |
| Clip gradient norm | 10 |
| Seed replicas | 3 during development, 5 locked full-training replicas for selected protocol |
| Small smoke | 5–20 episodes, only correctness, no research claims |
| Pilot | 200–500 episodes per training replica |
| Full initial cap | 2,000 episodes or 1.2M fixed-clock decisions per replica (150 s nominal) |

1.2M decisions at Δ=.25 s over 150 s ≈ 2,000 episodes; forced/no-choice intervals still counted in transition sequence. Actual simulator throughput and gradient time determine practical budget; profile on the target machine rather than promise training time. Limit grid e.g. eight candidate configurations × three seeds on validation, choose finalists by J then train five predeclared replicas. Baselines should receive a reasonable comparable tuning effort, documented trial counts, not identical compute where models differ inherently. Training reruns can sample new training episodes from the declared train range; checkpoint selection on validation only. Report wall time, decisions, gradient updates, CPU/GPU and total candidates. Avoid a large search just to get lucky on validation.

### 8.5 Replay contract and training loop

Transition stores immutable copies of x, M, intended action ID, raw reward, shaped reward, x', M', terminal/truncated flag, effective duration, episode ID, step index, scenario/seed metadata for diagnostics only, and actual actions/rejections in optional separate audit. Ring buffer never mixes validation or test transitions. Track by scenario and rare toxic events; only introduce prioritized/stratified sampling with explicit controls and correct weighting if necessary. Avoid saving enormous order logs by default; keep sampled audit episodes and manifests.

```text
for training replica:
    initialize online, target, optimizer, replay, RNG streams
    for episode_id in training schedule:
        pick train-only scenario, seed and frozen opponent
        reset environment
        while not terminal:
            compute current mask, choose epsilon-greedy action
            step existing exchange and record transition
            update Q on train replay at defined cadence
            periodically sync target
        log exact liquidation P&L and constraint audit
        at fixed checkpoint cadence:
            evaluate greedy on validation only (no gradient/replay writes)
            record candidate J and safety gates
    select feasible checkpoint using predeclared rule
    freeze weights, feature normalization, catalogue and config
```

Determinism: seed Python and Torch, set deterministic algorithms when supported, use CPU for reference, record thread count/platform/version. Cross-device floating reproducibility is not guaranteed; distinguish exact simulator replay and numerical training reproducibility. Test network forward parity and action stability away from tie thresholds. Evaluate with deterministic argmax, no exploration and no gradient. Do not continue training after seeing locked holdout.

---

## 9. Adversarial robustness: distinguish three kinds of adversary

The current informed taker already is adversarial in the sense of exploiting stale quotes. Yubi's competitive tournament may additionally involve rival makers. These are different from a training-time controller choosing market conditions. Keep separate interfaces and experimental names.

### 9.1 S6R: domain randomization first

Let θ denote market parameters and ω denote opponent policy. Train under a declared distribution:

$$\max_\pi E_{\theta\sim D_{train},\omega\sim\Omega_{train}}E[P-\lambda_I I-\lambda_M M\mid\theta,\omega,\pi].$$

Sample θ at episode start with separate named RNG. Start with Phase 2 tuning regimes (balanced, trend, burst, thin, quiet, no_alpha, noisy_informed), and multiplicative perturbations to nonzero base parameters. Proposed bounds (all local): volatility multiplier [0.6,1.6], |drift| multiplier [0.5,1.5] with randomized sign, noise arrival multiplier [0.5,2], informed rate multiplier [0.5,2] for nonzero rates, background refresh multiplier [0.5,2], background size multiplier [0.5,2] rounded ≥1, latency jitter 0–10 ms, extra cancel delays from fixed bounded catalogue [0,50,150,300] ms. Preserve a genuine no-alpha control with zero informed arrivals; do not turn it into a private-information regime by multiplication of zero. Respect tick/lot limits, nonnegative rates and supported config validation. Train with a mixture of nominal and perturbed episodes (e.g. 30% nominal, 70% perturbations), and log sampled settings. Keep stress families jump_reversal/queue_pressure/shift out of train if using them as unseen structural test families; do not train on their exact definitions via another name. Additional stress bounds should be registered before evaluation. No distribution is claimed to represent a real exchange.

Use the same original scenario generator with opt-in overrides, not hidden new dynamics in the nominal path. Pair exogenous RNG streams across policies where possible. For domain-randomized training choose a separate environment RNG from neural seed; for every evaluation cell record the full parameter vector and episode ID. Compare S5 vs S6R with identical architecture, reward, optimizer and interaction budget.

### 9.2 S6A: bounded adaptive adversary

Robust objective with an explicit adversary policy ν and budget:

$$\max_\pi\min_{\nu\in\mathcal V_B} E_{\pi,\nu}[P-\lambda_I I-\lambda_M M].$$

This is a zero-sum *training* game when adversary reward is exactly negative maker shaped return. Real competing market makers are not necessarily zero-sum; each may earn positive P&L from noise trades. Do not conflate minimax score with actual tournament rule. If adversary uses own informed-taker P&L, that is a separate general-sum experiment and should be reported as such.

A simple first adversary: every 5 s chooses one discrete perturbation for the next block, not every maker decision. Use neutral + bounded actions such as volatility ×1.5, informed arrival ×1.5, noise arrival ×0.6, background refresh ×0.6, and extra learner cancel delay +50 ms. Example budget B=8 non-neutral blocks per 150 s episode, with at most one perturbation active, no more than two consecutive non-neutral blocks and explicit action costs (default 1 unit). Budget decremented before activation, nonnegative; neutral always available. Keep no-alpha control's informed rate zero. Volatility/arrival changes affect only future innovations, never rewrite already scheduled messages, existing fills, prior price paths, or the ledger. Delay changes affect new messages only; existing in-flight delays and per-channel FIFO preserved. Use exact configured bounds and record them. Choose initial perturbation catalogue once before training.

Adversary observations: public market book/flow, own remaining budget and clock, optional maker inventory/wealth only if explicitly labeled as a privileged training stress controller; v1 avoid privileged maker state except scalar reward after block. Never allow it to see future innovations, choose invalid prices, force fills, alter score, drop reports arbitrarily or reset the RNG to select bad futures. Existing operational fault injection remains independent stress testing, not a reward hack. Avoid trivial market shutdown: positive noise lower bound and background depth ≥1; report market activity/uptime so the adversary cannot win by producing meaningless episodes. If budgeted attacks are selected using a hidden future shock path, that is hindsight optimization and must not be presented as causal adversarial RL.

For block j reward:

$$r^{adv}_j=-\sum_{i\in block\ j}r^{MM}_i.$$

With undiscounted sums, total adversary return is exactly negative maker return. A perturbation cost can be implemented as hard budget rather than modifying reward; if adding a cost term, report the game as regularized and no longer exactly zero-sum unless maker receives opposite term. Adversary has its own mask and RNG. When block boundaries overlap decision events, define and test deterministic scheduling order (e.g. perturbation takes effect for future innovations after current boundary). The current `build_plan` precomputes F and arrivals; **do not mutate the existing precomputed plan after the fact**. Implement a versioned online generator or pre-sampled causal innovations with thinning/arrival transformations, consuming independent named streams and respecting base draw semantics. Keep the Phase 2 generator unchanged. Under adaptive adversaries, exact exogenous path may diverge between policies because adversary reacts; pair initial seeds and innovations, not claim identical realized market path.

### 9.3 Alternating learning, not two moving targets at once

Start with deterministic rule adversary and random budgeted adversary controls. Then a small adversary DDQN (same masked algorithm, lower-frequency steps) trained against frozen maker. Suggested sequence:

```text
warm start maker from S6R (frozen copy)
for round in 1..5 (predeclared):
    freeze maker; train adversary for K_adv decisions
    freeze resulting adversary; add checkpoint to training adversary pool
    train maker against mixture: nominal/random/frozen learned adversaries
    evaluate maker on validation opponents and stress controllers only
    retain frozen candidate and audit adversary budget/use
freeze all final artifacts before locked evaluation
```

Use explicit model hashes and replay separation across rounds. Old replay collected under different opponents represents a mixture, not stationary MDP; either clear per round or store opponent version in metadata and sample from a deliberately defined stationary frozen pool. No opponent identity as maker input. Ensure comparison S6R has matched *maker* interaction budget; report additional adversary computation separately. Select final checkpoint by predeclared validation criterion. Alternating best responses in neural games need not converge to minimax/Nash; report cycling, regret proxies and performance against frozen pools, not convergence claims. A constrained stress optimizer over fixed scenarios can be an easier alternative if online adaptive generator is too complex.

### 9.4 S7: competitive population/self-play (optional)

Extend `evaluation/match.py` to accept explicit frozen `BotSpec` opponent bundles instead of only string names. Preserve separate engines, per-bot latencies, swapped seats and exact-subtick ties. Train against pool containing tight/wide/inventory/adaptive controls, tuned S2/S4, and historical checkpoints. Sample a frozen opponent per episode, with fixed mixture (e.g. 40% analytical, 40% historical, 20% recent); maintain finite pool and deterministic replacement policy. The same market can have both agents profiting; train maker on own P&L first. Optional relative objective:

$$r_i^{rel}=r_i^{own}-\kappa r_i^{opp,economic},$$

where opponent reward is training-only economic ledger delta with exact terminal adjustment. κ=0 main, κ=0.25 experimental; κ=1 pure relative economic score only if own shaping is also accounted separately. Relative return can favour reducing an opponent's gains while losing money; report absolute P&L and never select a policy that wins merely by harming competitors while systematically losing. Do not enable opponent-private wealth feature at inference. No collusion, self-trades or rule violations. Reserve entire opponent families/checkpoints for final test. Validate both 1v1 and 3–5 maker competitions if simulator supports separate owners and ledger constraints. Avoid training solely against your own latest checkpoint (nonstationarity/cycling); freeze and sample the pool.

---

## 10. Research protocol: fair evidence and promotion criteria

### 10.1 Fresh splits and locking

Proposed seed ranges (check repository and any additional runs for collisions before committing): training 10001–11999, validation 12001–12040, locked test 13001–13060, operational/adversarial stress 14001–14040, tournament holdout 15001–15040, smoke/debug 90001–90020. Use separate neural initialization seeds and independent RNG namespaces. Train range may be sampled across episodes; validation/test run all specified seed × regime cells. Commit a split manifest and scenario/opponent distribution hash **before training**. A person reviewing test data during tuning has contaminated it; retire that split, document why, create a new one. Existing Phase 2 results may motivate design but cannot count as new out-of-sample evidence.

`fit` stage reads train/val only, writes immutable candidate bundle(s) and explicit selected candidate. `evaluate` verifies locked config/code/weights/hash and fresh test path; refuse overwrite. Holdout accessed once per preregistered comparison design, including all selected replicas, not repeatedly for checkpoint choice. If code defects discovered after evaluation, retain invalid run and retire seeds as appropriate. Save dependency lock, Python/Torch versions, platform, git dirty flag and diff hash, configuration hashes, policy/artifact digests, seed manifests, runtime and environment version. No test-derived thresholds or normalizer.

### 10.2 Experimental matrix

| Question | Matched comparison |
|---|---|
| Does learned state-dependent switching help? | S5H vs best static hybrid and heuristic switch |
| Does long-horizon learning help? | S5H γ=1 vs γ=0 nonlinear and linear contextual bandit |
| Does the RL approach improve on incumbent? | preselected S5H vs frozen/tuned S4_joint and S2_fee |
| Is a richer action space necessary? | S5D vs S5H with matched feature and training budgets |
| Does randomization improve generalization? | S6R vs same architecture trained nominally |
| Does adaptive adversary add benefit? | S6A vs S6R and random budgeted adversary |
| Does competition training improve performance? | S7 vs same model without population training |
| Does toxicity/alpha contribute to RL? | mask relevant actions and remove corresponding features, retrain on same protocol |
| Does sequence history help? | history-augmented model vs single-step features, report capacity change |

Do not require all optional comparisons to finish. Predeclare one primary contrast: **validation-selected RL candidate versus matched S4_joint on mean net liquidation P&L**, with separate hard safety and risk-adjusted noninferiority/promotion conditions below. If the research emphasis is robustness rather than raw profit, predeclare stress-stratified contrast or risk-adjusted J as primary *before running the new holdout*, not after seeing results. Secondary contrasts Holm-adjusted, exploratory results labeled accordingly. Evaluate both historical Phase 2 frozen baseline and a newly tuned baseline if scenario mechanics have changed. Keep `local_v2` score identical. Tests across a different simulator are not comparable by direct raw P&L if fees/horizons differ.

### 10.3 Metrics and definitions

For N valid independent or grouped episodes with terminal P_i:

$$\bar P=N^{-1}\sum_iP_i,\quad s_P=\sqrt{\frac{1}{N-1}\sum_i(P_i-\bar P)^2},\quad S_{episode}=\bar P/s_P.$$

No annualization or risk-free-rate assumption; label mean/SD as Sharpe-like, not real-market Sharpe. If zero variance, report undefined. Worst-5% mean: sort ascending, average first ceil(.05N) and report n. Inventory RMS per episode $\sqrt{T^{-1}\int q_t^2dt}$, report aggregation convention identical across policies (existing sample-based metric for continuity; exact integration optional supplemental). Maximum drawdown on valid equity sequence $\max_t(\max_{u\le t}W_u-W_t)$ in ticks; mark gaps disclosed. Uptime is eligible sampled fraction with both sides resting; one-sided uptime separately. Fills, notional/turnover, cancellations, messages, rejected/clipped actions, inference latency P50/P95/P99, throughput and peak memory. Markout signed at 1/5/10s after fill (define venue vs receipt times, use consistent reference, report missing/stale counts); distinguish existing decision-conditioned residual from actual fill-conditioned markout. Report negative P&L fraction, residual inventory, terminal liquidation cost, spread capture, revaluation, fees and first-mark attribution. Safety: hard position/credit/message violations, invariant checks run, invalid reports, recovery failures, reconciliation mismatches, unscorable episodes and pending risk at cutoff. Fault arms may deliberately trigger recoverable anomalies; count injected events separately from genuine integrity failures and require correct handling, no unsafe state or silent mismatch.

Selection score preserve Phase 2 convention:

$$J=\bar P-0.5\max(0,-ES_5)-2RMS_q^2-0.01\overline{N_{fills}}.$$

Check implementation `aggregate` for exact RMS aggregation before reproducing. This is a declared heuristic in ticks, not a universally correct risk-adjusted utility; changing horizon requires adjusting penalties or reporting separately. Training reward differs from J; report tradeoffs.

### 10.4 Statistical tests

Within a common evaluation cell (regime, seed, parameter draw, opponent, seats, model replicate protocol), compute paired difference $D_i=P_i^{RL}-P_i^{base}$. For each seed shared across regimes, preserve correlation via seed-cluster bootstrap; also regime-stratified bootstrap as Phase 2 and report wider interval or predeclared conservative method. Use at least 2,000 resamples (10,000 for final if practical), deterministic bootstrap RNG, percentile 95% interval. Do not treat individual fills or overlapping labels as independent episodes. Seat-swapped pair is one cluster: $D=(D_{seat0}+D_{seat1})/2$. Five RL replicas evaluated on same cells are not five independent market outcomes; report each replica and use a two-level bootstrap resampling model training seeds and market clusters (or preselect one validation-chosen deployable replica and clearly distinguish its conditional estimate). Do not cherry-pick best test replica. For tail/risk J intervals recompute statistic inside bootstrap, not average per-episode J invented from ES. Multiple secondary p-values apply Holm correction with declared family size. If interval crosses zero, call inconclusive, not equivalence. If comparing noninferiority, preregister margin and one-sided decision rule. Power planning: use validation paired SD $s_D$, rough independent approximation $N\approx[(z_{.975}+z_{.8})s_D/\Delta]^2$ for target mean gain Δ, then inflate for seed clustering; use validation only to size final test before lock.

### 10.5 Proposed gates (local engineering targets, not official rules)

Mandatory: zero hard risk breaches, zero genuine unreconciled integrity incidents, zero unscorable episodes, all invariant checks enabled, reproducible terminal ledger/digest, no leakage, no NaN/inf actions, no unsafe fallback, no stale inference. For designed faults require safe recovery/halt and ledger reconciliation; do not mislabel expected fault alerts as implementation violations. Minimum nominal uptime ≥0.50, RMS inventory ≤3 lots, worst5 mean ≥−200 ticks (Phase 2 gates), unless changed before experiment with explicit rationale. Require measured decision latency within configured decision interval and a proposed p99 inference+policy budget of 1 ms on a documented CPU (not a claim about organizer limit); compare with existing policy timing and profile recovery separately.

For deployment promotion, proposed strict rule: primary paired CI lower bound >0 vs S4, positive P&L on nominal and robust pools, J ≥ S4, and no material tail or inventory degradation (propose ES5 noninferiority margin 5 ticks and RMS increase ≤0.25 lots vs S4; finalize margins using validation before lock). For robustness-focused deployment predeclare stress-primary rule with nominal noninferiority instead. If failed, keep incumbent, report learning results and diagnose. If both S4 and RL fail a safety gate in new environment, do not auto-promote any; use safe conservative verified alternative or stop. No claims of official tournament score, win probability or real profitability from simulation.

### 10.6 Tournament rehearsal

Run identical frozen candidates against tight/wide/inventory/adaptive, tuned S2, tuned S4, unseen rule family (e.g. queue-preserving inventory-aware competitor), and optional withheld population checkpoint. Use independent tournament seeds, at least two seats per cell; same clock, instrument, fees, rules, and decision budget unless explicit asymmetric latency arm. Each bot liquidates on its own copy of final book as existing score. Report absolute P&L and relative difference; exact ties use integer subticks. Win rate = wins / all matches (ties separate), also seat-averaged wins. Cluster CIs by seed/regime, not by each seat independently. Test equal latency, ours delayed cancel, rival delayed cancel, ours/rival faster feed, fee shocks, thin depth, burst and shifted regimes. If four-way mode introduced, define seat permutation sampling and per-bot scoring before tests, never let one bot's liquidation alter another's cloned score. Do not present mock leaderboard as Yubi's actual leaderboard.

---
## 11. Runtime deployment, artifact security and observability

### 11.1 Train with PyTorch, deploy without PyTorch

Keep training dependencies in a separate optional group (`uv sync --frozen --group rl` after updating the lock). PyTorch CPU is adequate to test the small MLP; benchmark before switching to GPU. Avoid introducing heavy runtime dependencies or internet requirements into current `make run`/`make docker-smoke`. Export each fully connected layer's weight matrix W (out × in), bias b, normalization parameters, input and action schema, model version, required venue capabilities, child strategy configs and hashes. Runtime computes

$$h_1=\max(0,W_1x+b_1),\quad h_2=\max(0,W_2h_1+b_2),\quad z=W_3h_2+b_3,$$

and masks illegal actions then chooses deterministic argmax. Python implementation can use fixed tuples and `math.fsum` or consistent accumulation, benchmark p99; optionally use a compiled backend only with evidence of need. No training in live execution. No dynamic code execution, pickle loading, arbitrary Python expressions or external network calls from bundle. JSON size/dimensions bounded to known architecture; validate integer IDs, finite coefficients, normalization scales >0, array shapes, hash, compatible instrument and capabilities. Reject mismatches before opening a trading session. Guard non-finite runtime inputs and outputs; do not emit orders based on NaN.

Float64 Python versus Torch float32 may change near-tie actions. Export validation: compare outputs on at least 1,000 representative train/validation states including masks/extremes, define e.g. absolute tolerance 1e−4 + relative 1e−5, enforce identical argmax when top gap >2× tolerance, deterministic reference tie handling, report near-tie frequency. If inference differences cause meaningful behaviour differences, evaluate using the deployed runtime itself; final holdout must run the exported runtime, not only Torch policy. Validate feature and child action parity too. Do not infer equivalence merely from similar network weights.

### 11.2 StrategyBundle v2 proposed contract

```json
{
  "schema_version": 2,
  "policy_id": "s5_hybrid_ddqn",
  "policy_version": "1",
  "instrument": "full validated Instrument record, not a symbol string in implementation",
  "agent": "full validated AgentCfg record",
  "observation_schema": {"version": 1, "ordered_fields": [], "transforms": [], "sha256": "..."},
  "normalizer": {"mean": [], "scale": [], "clip": 5.0},
  "action_schema": {"version": 1, "ids": [], "sha256": "..."},
  "network": {"type": "mlp_relu", "dims": [40, 64, 64, 12], "layers": [], "sha256": "..."},
  "children": {},
  "fill_model": {},
  "training_split_hash": "...",
  "training": {"algorithm": "masked_ddqn", "seed": 123, "steps": 0, "reward_version": "p3-v1"},
  "validation": {},
  "capabilities_required": {},
  "fallback": {"mode": "fail_closed_or_explicit_safe_policy", "policy_id": "s2_fee"},
  "hashes": {},
  "bundle_sha256": "..."
}
```

Illustrative schema only: replace placeholders with validated nested typed records. Retain v1 compatibility without treating a v1 bundle as RL. Child S4 must contain its fitted fill model with matching horizon. Normalizer dimension equals D, output dimension equals catalogue K. Use canonical JSON sorted keys, compact separators, strict JSON (`allow_nan=False`) and existing SHA-256 convention for all embedded resources. Never accept missing or unknown critical capability. Extend capability validation to snapshots when required (existing loader's check should be audited), trade/depth availability and compatible decision interval/time semantics. Refuse unknown architecture or silently substituted policy. If user explicitly configures fallback, name and hash the fallback, log trigger/active policy and count uptime and returns under fallback separately; a paused/halted engine still cancels/recovers rather than invoking fallback to bypass safeguards. Default malformed artifact: abort before live execution.

### 11.3 Logs and Inspector

For each sampled decision log: timestamp, market mark validity and age, feature schema hash, delivered observation summary, mask, selected action, top Q-values and margin, mathematical child rationale, desired prices and size, gate-approved actions, fallback, execution acknowledgements/fills, inventory/cash changes, reward components, reference availability, adversary block/budget (training-only evidence), opponent hash and provenance. Log action frequency by regime/time/inventory; mask cardinality, duplicated action count, forced action rate, policy switching and quote churn; compare predictions with realized returns by action bucket as descriptive calibration (not a claim that Q estimates are true probabilities).

Extend static Inspector with a Phase 3 tab built from committed evidence: comparison vs S2/S4, paired CI forest plot, stress heatmap, P&L distribution/tail, training/validation learning curves (never test curves used in training), action frequencies, selected policy timeline, inventory/markout timeline, liquidation decomposition, adverse controller budget timeline, head-to-head matrix and provenance. Keep browser offline and evidence-driven; no JS recalculating official statistics or presenting predicted results as measured. Existing site must still render Phase 2 unchanged. Add tests that exported numbers exactly equal evidence file values and labels name the actual evaluated artifact.

---

## 12. Engineering test matrix and failure modes

| Test | Required assertion |
|---|---|
| Nominal parity | Same S2/S4 action sequence, fill ledger, score and digest through legacy runner and wrapper |
| Boundary priority | Same-timestamp earlier/later events processed in correct priority/sequence order |
| Reset isolation | No inventory, orders, hidden history, RNG or replay state leaks to next session |
| Raw reward telescopes | Raw step rewards sum to terminal local_v2 score in exact subticks |
| Shaping integral | Piecewise-constant inventory integral matches hand calculation; fees counted once |
| Invalid marks | Missing/stale marks never create fake valid prices or NaN; reconcile deferred change |
| Terminal | Freeze/drain/reconcile/sweep once; no double reward; residual stress valuation correct |
| Terminal mask | DDQN does not argmax empty terminal mask or bootstrap natural termination |
| Truncation | Incomplete transition never masquerades as a completed episode |
| Feature causality | Same delivered history → same observation, mask and policy choice, independent of latent state |
| Feature schemas | No dimension mismatch; missing masks; normalization fit train only |
| Legal action mask | One-tick spread, band extremes, no working quote, exhausted capacity and insufficient credit |
| Action identity | Stored intended action never replaced by gate-approved outcome |
| Keep/cancel | Existing queue and reserved exposure preserved; delayed cancel cannot be assumed done |
| Fail-closed | Bad weights, nonfinite outputs, unsupported capabilities, corrupted bundle → abort/no new risk |
| Token bucket | RL cannot spend reserved cancellation capacity; test jitter and pending events |
| Snapshot recovery | Drop/duplicate/out-of-order private reports, invalid ack and final missing report handled safely |
| Learning math | Hand Bellman target, terminal target, mask target and Huber loss; gradients finite |
| Tiny known environment | DDQN learns known better action on deterministic toy; not proof of trading performance |
| Exploration | Never choose masked action; deterministic given exploration RNG |
| Export parity | Torch vs runtime Q-values and stable greedy decisions, actual deployment score |
| Budget adversary | Bounded effects, no future observations, causal innovations, neutral always available |
| Opponent isolation | Separate inventory/ledger/recurrent state and latency; seat swap only precedence |
| Split guard | Train/val/test disjoint incl historical seeds; fit refuses test access |
| Frozen evaluation | Explicit artifacts, no test-dependent update, code/config hash mismatch fails |
| Performance | Bounded memory/replay; no O(history) per-decision scans; p99 budget reported |
| Reproducibility | Recreate reported audited evaluation from fresh checkout and pinned artifact |

### 12.1 Additional numerical fixtures

- Risk capacity: Q=10, q=8, U_b=2, U_a=1. Buy capacity 0, sell capacity 17. The latter is a worst-case upper bound on *additional executable sell lots*, not permission for one-lot policy to send 17. If a pending buy fills, q becomes 9, U_b becomes 1; upper endpoint remains 10. Cancel request alone changes neither capacity nor reserved credit.
- DDQN target: r=0.3, γ=.99, next online Q=[1, 5, 2], mask=[1,0,1], target Q=[0.8,9,1.6]. Select action 2, y=0.3+.99×1.6=1.884. Terminal y=0.3 regardless of next scores. Ordinary max over unmasked outputs is incorrect.
- Inventory integral: Q=10, q=2 for .1 s then q=−1 for .15 s; normalized integral = .1×.04+.15×.01=.0055 s. λ_I=2 gives .011 tick penalty. Exact times and signs verified.
- Joint risk: q=3, a=.2, P_b=.4, P_a=.7, lower bound P_ba=.1. Expected penalty = .2[3(−.3)+.5(.4+.7−.2)]=−.09 ticks. A negative incremental inventory penalty is economically sensible when trades are expected to reduce risk. Both sides fill surely → 0.
- Adversary budget: 8 units, nine requested non-neutral unit-cost blocks. At most eight approved; ninth neutral if no budget. A block changing arrival intensity may not modify existing events/fills. With zero informed rate, multiplying by 1.5 keeps it zero.

### 12.2 Risks and mitigation

| Failure mode | Diagnostic | Mitigation |
|---|---|---|
| Simulator exploitation | high reward only under one queue/marking convention; extreme churn | parity and accounting tests, randomization, alternative book scenarios |
| Directional inventory speculation | P&L mostly revaluation, high inventory/tail risk | inventory shaping and hard limits, attribution, compare with buy-and-hold-like control |
| Withdrawal collapse | uptime below threshold, no fills | feasibility gate, balanced reward, inspect masks and opportunity cost; do not blindly reward fills |
| Overtrading | messages/rejects spike | message penalty, min-gain/hysteresis, mask aliases, token bucket unchanged |
| Lookahead | unrealistic accuracy and P&L | delivered event-only observations, independent leakage fixtures |
| Adversarial collapse | learned opponent stops useful market | bounded action/budget/arrival floors, nominal mixture, compare random adversary |
| Model drift / OOD | low support, large Q gaps in unfamiliar states | capability checks, stress validation, explicit conservative fallback if configured |
| Winner's curse | only best neural seed looks good | replicated training, validation-only selection, locked test and cluster inference |
| Poor transfer to official venue | features or actions unavailable | protocol adapter, revalidate against official examples, stop if incompatible |
| Excessive implementation scope | many untested components | P0→P1 gates, stop at validated hybrid if no time for direct/adversary |

---

## 13. Commands and reproducibility contract

The following are **proposed targets**, not currently available commands. Implement with clear argparse validation and explicit paths. Existing targets remain unchanged; training is optional and should not be forced by the default demo.

```bash
# Pinned runtime and training dependencies, optional group
uv sync --frozen --group rl
make verify                      # existing regression suite and demo
make rl-smoke                    # tiny deterministic wrapper + training smoke, no evidence claims
make rl-train CONFIG=configs/research-phase3.toml OUT=runs/p3-dev
make rl-export CHECKPOINT=runs/p3-dev/selected.pt OUT=runs/p3-dev/bundle.json
make rl-evaluate BUNDLE=runs/p3-dev/bundle.json CONFIG=configs/research-phase3.toml OUT=runs/p3-locked
make rl-match BUNDLE=runs/p3-dev/bundle.json OUT=runs/p3-match
make phase3-report RUN=runs/p3-locked
make phase3-site RUN=runs/p3-locked
make docker-rl-smoke BUNDLE=results/phase3/selected_bundle.json
```

Implement a single `make phase3` orchestration target for a preregistered full fit→select→export→locked evaluation→report, fail on safety or provenance issue; no overwrite and no auto selection from test. `make rl-smoke` must not touch test seeds. Smoke bundles cannot be mislabeled as research winners or tournament candidates. Use CLI `--bundle` paths for actual inference, support local no-network demo via Docker pinned base digest after first build. Consider a separate training Docker image/profile if necessary, do not force Torch into lightweight tournament image. Use a read-only mount for explicit artifact and writable output volume for audit; no database or HTTP server unless actual organizer protocol demands it. Document commands for Mac arm64 and Linux amd64 where tested; do not assert portability without tests. Existing `make docker-smoke` is a local demo target, not official tournament integration.

### 13.1 Official protocol checklist (blocking external dependency)

Obtain official instrument, tick/lot, market schedule, event schema, order API/authentication, order IDs, partial fill/cancel semantics, book/trade feed sequence semantics, order type support, post-only behaviour, rate limits, position/credit limits, fees, snapshot/recovery support, transport and wall-clock deadlines, official score and exact sample match. Map to normalized domain events; validate adapter via recorded sample messages and official scored example. If feature missing, use an explicitly trained reduced-feature artifact or a capability-compatible conservative strategy. Do not replace missing features with hidden simulator state, fake fills, or assume official mechanism matches local FIFO. No live trades or real-money deployment as part of local benchmark. Once rule known, adjust action catalogue, rewards and metrics, create new held-out protocol and rerun; do not reinterpret old scores as official.

---

## 14. Implementation work packages (ordered, exit-gated)

### 3A — Baseline audit and specification freeze (P0)

- Record current commit and dependency lock. Run `make verify` and Phase 2 regression, note actual counts; retain evidence and failing tests if any. Confirm seed collisions and initial manifests. Read official wording and write assumptions matrix.
- Commit observation/action/reward versions, metric gates and experiment matrix before training. Decide how forced transitions, mark gaps and terminal score are treated.
- Exit: clean baseline or documented blocker; immutable test split; no unrelated edits.

### 3B — Resumable session and reward (P0)

- Extract shared runner session and finalizer; implement pause/resume cursor at correct priority. Add `PreparedDecision` and trace wrapper; optional hook preserves old behaviour.
- Build exact wealth/reward accumulator with invalid mark handling and normalized inventory integral. Test terminal and failure paths.
- Exit: legacy + wrapper parity on representative seeds/regimes and transport faults; reward identity, exact conservation, deterministic replay.

### 3C — Observation, actions, nonlearning controls (P1)

- Implement versioned features, normalization, mask, hybrid child quote decode, direct catalogue behind optional path. Add safe no-choice transition. Make candidate enumeration side-effect-free. Add heuristic switch and uniform/static/bandit controls.
- Exit: causal tests, mask and lifecycle tests, baseline comparisons on train/val only; all safety assertions active.

### 3D — Train and export hybrid DDQN (P1)

- Implement replay, masked Double DQN, fixed-clock reward, checkpointing and training logs. Run toy learning fixture and smoke. Run pilot, inspect Q scale, action distribution, returns and wall time; fix defects without touching locked test.
- Export canonical artifact; add pure runtime policy, v2 bundle reader and inference parity. Re-run validation using deployed runtime. Compare with tuned S2/S4, static and myopic controls; choose model based on preregistered J and gates.
- Exit: trained safe artifact and validation evidence, no test touched. If hybrid fails badly, diagnose (reward, state aliasing, insufficient action variety) before adding neural complexity.

### 3E — Robust training and direct model (P1/P2)

- Add opt-in domain randomization; compare same model/budget to nominal. Implement direct DDQN if warranted and compute permits. If training interactions limited, prioritize hybrid + randomization over large grids.
- Exit: reproducible robustness validation results with uncertainty, explicit selected candidate and fallback policy.

### 3F — Bounded adversary and optional population (P2/P3)

- Implement causal online disturbances without changing nominal path; test budget and causality. Start with fixed/random stress controllers, then frozen adaptive adversary. Alternate training; optional self-play after safety/learning gates.
- Exit: model hashes, matched budget and stress diagnostics; no claims of minimax convergence. If infeasible, mark optional work incomplete and retain prior validated model.

### 3G — Locked evaluation and submission (P0 final)

- Freeze candidate, baselines, opponent pools, report schema, evaluation code/config and splits. Run one holdout, test fault arms and tournament rehearsal; compute paired uncertainty and risk gates. Report all predeclared contrasts and failed runs. Do not tune on test.
- Generate Phase 3 report, Inspector evidence, model bundle, single-command demo and Docker smoke; record performance and provenance. Update README and SUBMISSION with actual measured results and real limitations. If RL not promoted, keep original deployable policy and still report research experiment.
- Exit: reproducible evidence from explicit artifact, no unsafe fallback, official adapter status accurate.

### 14.1 Minimum viable submission versus stretch

If constrained by deadline: finish 3A–3D, add 3E randomization if feasible, then 3G. A correct hybrid model with matched negative/positive results is better than an untested adversarial multi-agent architecture. 3F is stretch; avoid unfinished code masquerading as capability. No part of this plan is a statement that S5/S6/S7 exists today.

---

## 15. What to explain in an interview

The project is a quantitative decision agent, not a chatbot. The original engine maps delayed public and private market events into a quote intent, risk gates execute only admissible orders, and economic scoring uses exact cash/inventory and liquidation. The analytical strategies estimate spreads and execution edge; the new hybrid RL policy learns a state-dependent switching rule and can optimize later consequences of quote choices. The market is partially observable, so the policy uses only causal public/local features. A masked DDQN estimates return for each allowed behaviour; adversarial training samples or adaptively selects bounded future market perturbations. Every learning policy is subject to the same hard risk controls. The comparison against S4 and other matched controls determines whether the added learning actually helps. A tournament integration is conditional on the official exchange contract.

If asked why not full RL directly: analytical priors shrink exploration space, retain interpretability and improve fallback; direct RL is a useful comparison because hybrid catalogue may miss opportunities. If asked why not PPO: small discrete action space, off-policy replay efficiency and deterministic lightweight export make DDQN a sensible first choice; PPO or recurrent architectures are later experiments, not guaranteed improvements. If asked why adversarial training: simulation parameters are uncertain and other policies adapt, so exposure to bounded worst-case conditions may improve robustness; prove it with held-out environments and competing policies, not training return alone. If asked why RL instead of fitted ridge: RL optimizes sequential action outcomes; supervised forecasting optimizes predictive loss, which Phase 2 showed need not correlate with trading P&L. If asked whether RL is profitable in real markets: the evidence is synthetic and cannot establish that.

---

## 16. Research references and their role

1. Avellaneda, M.; Stoikov, S. (2008). *High-frequency trading in a limit order book*. Quantitative Finance 8(3), 217–224. https://doi.org/10.1080/14697680701381228 — mathematical starting point for S2, not a guarantee in this simulator.
2. Cont, R.; Kukanov, A.; Stoikov, S. (2014). *The price impact of order book events*. Journal of Financial Econometrics 12(1). https://arxiv.org/abs/1011.6402 — order-flow imbalance and price impact; contemporaneous relationship does not automatically imply forecastability.
3. Spooner, T.; Fearnley, J.; Savani, R.; Koukorinis, A. (2018). *Market Making via Reinforcement Learning*. https://arxiv.org/abs/1804.04216 — precedent for temporal-difference market making with simulated order book; reference code https://github.com/tspooner/rl_markets (review license before reuse).
4. Spooner, T.; Savani, R. (2020). *Robust Market Making via Adversarial Reinforcement Learning*. IJCAI. https://www.ijcai.org/Proceedings/2020/633 ; https://arxiv.org/abs/2003.01820 — direct precedent for adversarial market-condition selection, motivating bounded stress controller. Our proposed FIFO simulator and constraints are different; their findings are not our results.
5. van Hasselt, H.; Guez, A.; Silver, D. (2016). *Deep Reinforcement Learning with Double Q-learning*. https://arxiv.org/abs/1509.06461 — online selection/target evaluation split to reduce overestimation.
6. Wang, Z.; Ventre, C.; Polukarov, M. (2023). *Robust Market Making: To Quote, or not To Quote*. ICAIF. https://doi.org/10.1145/3604237.3626858 ; https://arxiv.org/abs/2508.16588 — supports investigating one-sided/no-quote actions.
7. Repository-specific references: https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/main/docs/MATH.md ; https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/main/docs/PHASE_2_REPORT.md ; https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/main/src/aegismm/evaluation/research.py ; https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/main/src/aegismm/agent/engine.py ; https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/main/src/aegismm/evaluation/runner.py — source of current implementation contracts and reported evidence. Pin actual commit in implementation for reproducibility.

All new hyperparameters, catalogue IDs, training budgets, split ranges, robust distributions, thresholds and proposed file/CLI names above are design decisions, not published optimal settings or Yubi requirements. The academic references motivate the method; no published experimental number has been imported as this project's evidence. Actual code and experiments must update `PHASE_3_MATH.md` and `PHASE_3_REPORT.md` to reflect implementation deviations.

---

## 17. Final acceptance checklist

- [ ] Phase 2 baseline preserved; nominal replay and wrapper parity verified.
- [ ] Observation causal; no access to F, future events, or other participants' private state.
- [ ] Existing engine, risk gate, cancellation reservations and terminal rules never bypassed.
- [ ] Exact reward and liquidation identity verified in subticks; invalid mark handling explicit.
- [ ] Action catalogue and masks versioned, legal and tested; actual execution traced.
- [ ] Hybrid DDQN trained and compared with static, myopic and S4 controls.
- [ ] Optional direct/randomized/adversarial/population models explicitly identified and separately evaluated.
- [ ] Training, validation and holdout seed manifests disjoint from all used splits; locked before test.
- [ ] Explicit model bundle and pure runtime inference parity; capability and hash validation fail closed.
- [ ] Paired evaluation, tail/risk metrics, latency and hard safety audits reported, including failures.
- [ ] No promotion unless predeclared criteria met; conservative incumbent retained otherwise.
- [ ] Reproducible commands, offline demo, evidence-driven Inspector and report available.
- [ ] Official Yubi adapter remains blocked until actual organizer protocol is obtained and verified.

**Bottom line:** Build learning on top of the existing economic and execution foundation, demonstrate its incremental value with fair experiments, and retain the strongest verified strategy regardless of algorithmic sophistication.
