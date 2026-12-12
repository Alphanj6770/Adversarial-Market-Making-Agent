# Phase 4 — Research prompts for Astra

> **Task:** Produce a grounded Phase 4 implementation and research plan for [AegisMM](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent), using the eight reference repositories below as inspiration for specific improvements, not as replacement codebases. This document is a prompt scaffold, not the implementation plan. Investigate, challenge, prioritize and synthesize before deciding what should be built. Do not start implementing in this pass.

## 0. First establish the actual Phase 3 state

- Can you inspect the actual working tree, current branch, Git SHA, uncommitted changes, Phase 3 report, model artifacts, tests, configuration, evaluation outputs, and previous design decisions before proposing anything? The owner reports Phase 3 is complete; the publicly visible `main` checked when this scaffold was written still described Phase 2 and did not list an RL package. Treat the local Phase 3 implementation as authoritative if available. If unavailable, explicitly mark the gap and make proposals conditional rather than inferring completed features from `PHASE_3.md`.
- Can you read the original Yubi assignment PDF, `SUBMISSION.md`, `PHASE_2.md`, `PHASE_3.md`, `docs/MATH.md`, the Phase 2/3 evidence, `docs/PROTOCOL.md`, `docs/tournament.md`, and the current README? What are the exact grading requirements, constraints, and known/unknown tournament mechanics? Which requirements are already satisfied, and where is the highest remaining marginal scoring opportunity?
- What is actually implemented versus merely planned? Which learned and analytical policies have been trained, validated, tested, and packaged? Which Phase 3 components failed, were dropped, or provide no incremental economic benefit? Cite exact files, symbols, artifact hashes, and measured results where available.
- Which existing components should be preserved unchanged: matching engine, deterministic scheduling, exposure reservation, lifecycle reconciliation, snapshots, replay, ledger, terminal liquidation, bundle validation, CLI, Docker, frontend, and regression evidence? Which changes require evidence that an existing abstraction is insufficient?
- What was the strongest **deployable** Phase 3 strategy on validation, the strongest analytical baseline, the strongest head-to-head candidate, and the strongest conservative fallback? Are these different? Is the current weakness toxicity, fill estimation, inventory management, competition, training transfer, safety, latency, or something else?
- Which random seeds, regimes, opponent populations, parameter ranges, and model artifacts have already influenced development? How will you retire contaminated holdouts and create a genuinely new Phase 4 evaluation protocol?
- What is the smallest Phase 4 that would materially improve the submission, as opposed to merely increasing the number of strategy names or lines of code?

## 1. Reference-by-reference investigation protocol

For **each** repository below, can you independently establish its canonical URL, accessibility, commit SHA, relevant source files, license, accompanying paper or competition context, and the actual algorithm rather than trusting the earlier conversation's descriptions? If a repository cannot be accessed or a claimed technique is not present, say so and do not invent a substitute finding. Can you distinguish (a) verified upstream technique, (b) your independent mathematical adaptation, (c) the proposed experiment, and (d) evidence still needed? Can you prepare a short per-repository research memo with direct source links, exact formulas, integration seams, risks, and an adopt/adapt/reject recommendation? Prefer clean-room reimplementation, attribution, and small interfaces over copying third-party code. Do not run untrusted upstream scripts or change the current repo to evaluate an external project without a separate safe plan.

## 2. `thewilliamliu/orderbook` — informed flow and adverse-selection attribution

**Reference:** https://github.com/thewilliamliu/orderbook

### Prompt A — Extract the actual market microstructure

- How does the reference define informed and noise traders, their arrival processes, private information, conditional trading rules, liquidity demands, and matching priority? Which assumptions differ from the current AegisMM simulator? Does its informed-flow parameter mean arrival probability, submitted-order fraction, realized aggressive trade fraction, or fraction of executed volume?
- Which strategies actually appear in the code? How is signed trade flow used, what timing is assumed, and how does the reference separate inventory skew from adverse-selection protection? Are the reported baselines comparably tuned?
- Can you identify any useful missing mechanism in AegisMM rather than implementing a second order book? Are differences economic, statistical, or just implementation style?

### Prompt B — Develop counterparty-aware diagnostics

- Derive exact counterparty-conditioned execution edge and fundamental markout with sign convention, units, quantities, maker/taker fees and timestamp choice. Is `d*v*(F-p)-fee` a useful diagnostic here? How can you reconcile it to total wealth using fundamental revaluation, or distinguish it from the existing public-mark P&L decomposition without double counting? Show a hand-worked example for buy, sell, partial fill, fees and terminal liquidation.
- How can the venue/evaluation layer attach synthetic counterparty labels and true fundamental prices to fills while **never** exposing either to live policies, RL observations, action masks, or runtime bundles? Which fields are legitimate for offline reward design, and which could create privileged-information dependence?
- What are the minimum metrics to distinguish actual resilience from simply trading less: informed versus noise fill rates, executed volume, net edge per fill, fee-net markouts at multiple horizons, opportunity-adjusted performance, uptime, inventory, and full liquidation P&L?

### Prompt C — Test whether toxicity protection works

- Design a controlled toxicity sweep that holds total attempted arrival intensity fixed while varying informed fraction, information precision, order sizes, signal latency and cancellation delay. How will endogenous executed trade fractions differ from configured arrival fractions? What matched controls, paired random streams and confidence intervals are required?
- Can Glosten–Milgrom-style Bayesian pricing or another causal toxic-flow estimator improve on the existing delayed residual loss estimator? Derive the bid/ask conditional expectations, enumerate the symmetry assumptions, and explain why the toy-model spread is not an automatic optimal quote in a FIFO exchange with fees and competitors.
- Compare lagged flow, Bayesian filtering, a simple supervised toxicity model, and the existing Phase 3 approach. Which observable proxy labels are valid online? How will you handle class imbalance, overlapping horizons, missing data and fill-selection bias? Is a new predictive model justified by validation evidence or would an interpretable diagnostic suffice?

## 3. `joaquinbejar/market-maker-rs` — analytical control and production structure

**Reference:** https://github.com/joaquinbejar/market-maker-rs

### Prompt A — Audit engineering ideas

- Which strategy interfaces, position accounting, parameter validation, connector abstractions, latency measurements, risk limits and circuit breakers are genuinely implemented? Which are production-ready versus examples or placeholders? Map useful concepts to actual AegisMM files and avoid duplicating existing safety machinery.
- Can you identify missing numerical edge cases, property tests, deterministic event-transition tests, invalid artifact cases or operational failure scenarios? Which improvements increase the assignment's correctness and technical-defense score with minimal new code?
- Would a Rust rewrite improve anything measurable? Can you design a profiling experiment to justify (or reject) native acceleration while keeping Python as the default and maintaining the existing deployment contract?

### Prompt B — Stronger analytical benchmarks

- Does the reference implement GLFT, Avellaneda–Stoikov, arrival-rate fitting, adaptive spreads or other models? Locate the exact equations and source/paper attribution. What differences exist between the implementation and the canonical theory?
- If a GLFT/finite-inventory control baseline is not already implemented, derive the model from the continuous-time HJB or equivalent finite-state dynamic program. Include inventory bounds, terminal condition, arrival intensities, utility/objective, boundary conditions, feasible quote distances, time horizon, numerical stability and tick rounding. Distinguish finite-horizon numerical results from asymptotic approximations.
- Is the model's assumed Poisson intensity calibrated to the simulator or merely a declared hypothesis? Can you estimate intensities from valid exposure windows rather than fills alone, with censoring, queue dependence, uncertainty, and out-of-sample calibration?
- Compare a tuned GLFT baseline against Phase 3's strongest policies with the same data budget, fees, risk gates and decision frequency. Would it be a useful deployable policy, a research control, or unnecessary complexity? Which analytic fixtures and limiting-case tests would establish mathematical correctness?

## 4. `JJJerome/mbt_gym` — model-based RL environments and sample efficiency

**Reference:** https://github.com/JJJerome/mbt_gym

### Prompt A — Study the environment architecture

- How does this project factor arrival processes, execution/fill dynamics, price processes, controlled state, reward functions and policy interfaces? What analytical benchmark agents are actually included? What assumptions make the environment fast, and what realistic phenomena does it omit?
- Compare its reset/step semantics, vectorization, seeding, time discretization, terminal handling and reward accounting to the Phase 3 environment. Which mechanisms are already present and should not be reinvented?
- Can you extract interface and test patterns without bringing a second simulation framework into production or adding unnecessary runtime dependencies?

### Prompt B — Investigate fast-to-exact training transfer

- Is Phase 3 training limited by environment throughput, observation complexity, replay sampling, neural optimization, or insufficient diversity? Measure or request measurements before proposing a faster simulator.
- Would a separate lightweight stochastic-fill environment materially reduce training cost? Derive a candidate fill law from hazard/intensity, e.g. `P(fill)=1-exp(-lambda*dt)`, and state exactly when that equation is valid. How would queue priority, order age, cancellation latency, joint bid/ask fills and adverse selection be approximated without giving the agent unrealistic abilities?
- How would you calibrate and validate the approximate environment against the exact FIFO exchange? Define distributional checks for fill probability, holding time, markouts, inventory trajectories, and realized terminal P&L. What mismatch tolerance and stop criteria make pretraining defensible?
- Compare exact-only training, fast pretraining plus exact fine-tuning, and matched-compute controls. Can you demonstrate policy transfer on fresh exact-exchange validation scenarios? If not, should the fast environment be dropped? Which evidence is sufficient to say the training acceleration is useful rather than simulator exploitation?

## 5. `gym-mm-pooled-competition` — multi-agent market making

**Reference lead:** https://github.com/leandro-sbetancourt/gym-mm-pooled-competition (verify canonical owner/name; the earlier discussion did not establish provenance).

### Prompt A — Understand the competitive mechanism

- What is pooled in this simulator: demand, liquidity, actions, rewards, or an agent population? How are executions allocated, how do agents observe each other, and what information is public? Is this a price-time book, a pro-rata allocation, or a stylized competition model? Do not assume its allocation rules match AegisMM or Yubi.
- What opponent classes, training protocols and evaluation methods are actually provided? Are simultaneous decisions, seat/arrival precedence, latency asymmetry, and shared exogenous paths handled fairly?
- Can you extract opponent orchestration and policy evaluation ideas without replacing the exchange or treating a general-sum competition as zero-sum by assumption?

### Prompt B — Design meaningful opponent populations

- What are the most distinct realistic opponent families missing after Phase 3: tight-spread makers, inventory controllers, passive queue holders, quote improvers, regime-aware policies, stronger analytical agents, trained historical checkpoints, or other lawful participants? How would you parameterize them without encoding brittle exploitable identities?
- Is population-based training, fictitious self-play, a frozen checkpoint league, or simple opponent randomization the best next step? Derive the optimization objective for the chosen approach and justify absolute net P&L versus relative score, general-sum incentives, opponent sampling and stability.
- How should the agent infer competition only from public market events and own order state, not true opponent policy labels, owner IDs, private inventories or future actions? Is a recurrent history model justified by the evidence?
- Design an out-of-population tournament with unseen opponent types and parameters, balanced seats, latency swaps, multiple agents, round-robin payoff matrix, per-opponent win/tie/loss counts, payoff intervals and tail losses. How will you distinguish robust profitability from benefiting only against a weak fixed opponent?
- How should historical checkpoints be frozen, selected, hashed and separated into training, validation and test populations? How will you prevent co-adaptation and cyclic exploitability? Is league training actually better than a simpler opponent mixture at a comparable compute budget?

## 6. `Ranjan-V/RL-Market-Maker` — reward design and alternative learning algorithms

**Reference:** https://github.com/Ranjan-V/RL-Market-Maker

### Prompt A — Audit its real learning methods

- Which algorithms, observations, actions, network structures and hyperparameters are in the actual code? Is PPO, SAC, DQN or another method really trained, and what results are reproducible? What are the training seed counts, splits, evaluation assumptions, execution model and terminal wealth conventions?
- Which methods already exist after Phase 3? Does this reference suggest a genuinely new capability or just another neural optimizer with similar behaviour?
- Can you identify specific failures of the current learned policy that might justify an alternative algorithm: discrete action ties, high variance, partial observability, reward sparsity, overestimation, distribution shift, slow learning or brittle action masks?

### Prompt B — Audit reward mathematics

- Derive the reference's reward precisely, with cash, inventory marking, execution edge, transaction fees, risk costs, markouts and terminal liquidation. Compare it algebraically to the current Phase 3 reward. Are adverse selection or fees counted twice? Does discounting or reward clipping alter the stated objective?
- Should Phase 4 optimize exact liquidation wealth, integrated inventory exposure, downside/CVaR, message costs or relative tournament score? Which changes are justified by Yubi's actual rubric versus speculative local scoring? How will you choose weights using validation only and measure trade-offs?
- What reward-hacking behaviours might occur (idle policy, mark manipulation by own quotes, spread capture without liquidation, deliberately shifting risk beyond the horizon, message churn)? Can you specify deterministic fixtures and counterfactual tests that catch each?
- Compare a minimally shaped reward, inventory-shaped reward and any extra toxicity/risk shaping using matched algorithms and compute. Explain which differences arise from economic objectives versus easier credit assignment.

### Prompt C — Decide whether PPO/SAC/recurrent RL is worthwhile

- If Phase 3 uses discrete masked Double DQN, would masked PPO add value? Derive the clipped policy objective, masked action distribution, entropy, advantage estimation, and handling of no-decision/recovery intervals. How will the implemented policy-gradient target correspond to actual authorized actions?
- If continuous actions or size are considered, does SAC or another method map cleanly to tick-discrete, risk-constrained orders? How would projection, action rounding, cancellation races, infeasible choices and distribution mismatch affect the algorithm? Is a smaller discrete parameter grid preferable?
- Should recurrent RL or distributional RL be studied instead? What concrete failure does each solve, how do sequence resets/hidden states work after feed gaps, and what constitutes a fair control? Reject alternatives without evidence or meaningful benefit.

## 7. `octavi42/prediction-market-maker` — competition-aware quoting

**Reference:** https://github.com/octavi42/prediction-market-maker

### Prompt A — Extract transferable lessons, not market-specific constants

- What are the actual market instrument, competition rules, outcome metrics, quoting constraints and strategy improvements in this reference? Verify any claimed tournament placing against evidence and distinguish the author's report from independent confirmation.
- Which techniques depend on bounded binary-contract prices, outcome probabilities, expiry settlement or platform-specific matching? Which concepts transfer to a generic one-instrument FIFO limit order book? Explicitly reject inappropriate formulas or constants rather than transplanting them.
- How does the reference identify competition, one-sided pressure, sharp takers and favourable quoting windows? Which signals are already implemented in Phase 3 and which offer a genuinely new observable?

### Prompt B — Build a causal competition feature set

- Can you derive a compact set of decision-time features for external depth, spread, quote replenishment, queue age, estimated queue ahead, best-price changes, signed trade intensity, depth depletion, short-horizon price uncertainty and own live order status? Are external-only depth and exact queue position even observable under the actual adapter contract? Where necessary, use an explicitly documented approximation rather than inventing visibility.
- How would you normalize, decay, clip and reset each signal across variable tick sizes, latency, feed gaps and regime changes? Can you demonstrate no feature leaks the latent regime, opponent identity, future events, or unavailable exchange state?
- What competition-aware rule-based policy should serve as a matched baseline before adding new RL inputs? Derive the expected edge versus execution probability versus inventory cost relationship; consider a normalized edge-to-uncertainty rule only if justified by calibration. What price and time-in-force constraints remain under the independent risk gate?
- Which incremental feature groups actually improve performance? Design ablations for competition features, toxicity features, and history, with matched policies and training budgets. How will you isolate benefit from quote width, latency and reduced trading activity?

### Prompt C — Evaluate asymmetric sizing only if warranted

- Is one-lot quoting still the appropriate scope, or is there measurable unexploited opportunity from variable size? Can you derive the exact inventory transition and marginal quadratic cost for quantity `v`, including partial fills and simultaneous fills? What change is required to predict expected fill quantity rather than only probability of at least one fill?
- How would you distinguish inventory-increasing and inventory-reducing quotes while respecting position and credit reservations, existing live orders, cancellation-pending exposure, rate limits, and terminal reduce-only constraints? What does a legal price-size action mask look like?
- Would separate size decisions increase toxicity exposure, change queue priority, or produce false confidence from training on one-lot data? What small controlled size ladder and stress tests could justify a multi-lot extension? Should variable sizing be deferred if official lot-size rules are unknown?

## 8. `Leotaby/Market-Making-Simulator` — lightweight controls and parameter sweeps

**Reference:** https://github.com/Leotaby/Market-Making-Simulator

- What simulator and strategies are actually implemented? Does the reference contain tabular Q-learning, fixed-spread baselines, Avellaneda–Stoikov, or parameter sweeps? What execution assumptions differ from the exact AegisMM exchange?
- Does Phase 3 already have a tabular or linear policy baseline? If not, can a compact discretized Q-table or contextual-bandit control provide nearly the same utility as a neural policy? Derive the state bins, action count, memory cost, update equations, exploration schedule, legal action masks, sparse-state handling and deterministic tie-breaks.
- Can you identify a small, reproducible experiment comparing no learning, one-step contextual selection, tabular temporal-difference learning, and the Phase 3 neural policy? Which observations and training budgets must match? How will you check whether long-horizon RL, rather than increased feature access, produces the improvement?
- Can useful grid-sweep patterns be adapted to produce interpretable parameter-response surfaces, action distributions, regime-dependent policies and sensitivity to inventory penalties? Which parameter interactions deserve a targeted sweep rather than an enormous combinatorial search?
- What result would lead you to deploy the simpler policy instead of the neural network? What evidence would make tabular work redundant and justify skipping it entirely?

## 9. `deuavt/order-book-simulator` — execution edge cases and differential testing

**Reference:** https://github.com/deuavt/order-book-simulator

- What market mechanism, event loop, order types, cancellation semantics, partial fills and queue-priority rules are actually modeled? Which differ from the AegisMM venue? Is there a suitable independent reference matcher or only an illustrative simulator?
- Can you use the reference to identify missing test cases without using its implementation as an oracle for incompatible semantics? Consider equal-price FIFO, partial fills, order-ID reuse, empty and one-sided books, price-band boundaries, self-trade prevention, invalid quantities, integer overflow, duplicate events, timestamp ties, stale updates and end-of-session handling.
- Can you design a small differential/property-based test harness with canonical normalized commands and expected ledger/book outcomes? For semantic disagreements, which specification is authoritative? What invariants and minimal counterexample traces should be emitted?
- Does the reference offer simpler event generation or performance measurement ideas? What realistic load, queue stress or fault combinations are missing from current tests? How can you test deterministic replay and accounting conservation under those workloads?
- Would any change here improve submission reliability enough to justify touching the matching engine? If current behavior is already verified, can you keep the venue unchanged and add only targeted test fixtures?

## 10. Cross-repository synthesis — ask Astra to design the actual Phase 4

### Prompt A — Decide what matters, not how many things can be built

- After reviewing every reference and the actual completed Phase 3, which proposals are duplicates, which are low-cost diagnostic improvements, which address demonstrated weaknesses, and which are speculative research extensions? Create a matrix with reference, verified idea, existing AegisMM equivalent, remaining gap, plausible economic benefit, engineering cost, additional dependencies, evidence confidence, and adopt/adapt/reject decision.
- Can you rank improvements by marginal value for the assignment and tournament rather than novelty alone? Separate correctness, software engineering, mathematical rigor, adverse-selection resilience, and competitive performance. Verify rubric weights against the PDF before using them.
- What minimal core package and optional packages would you recommend? Specify dependencies between packages, explicit stop/go gates, estimated compute requirements, and a fallback path if a learned method does not improve outcomes. Which ideas should be intentionally excluded from Phase 4?
- Do any of the eight sources contradict each other or use incompatible market assumptions? What is the coherent design that resolves those conflicts without mixing unrelated objectives, duplicate estimators, or incompatible execution models?

### Prompt B — Formalize the mathematics and interfaces

- For each retained proposal, can you derive the objective, state/observation, stochastic assumptions, execution model, price/size actions, reward or analytical control law, bounds, units, and terminal condition? Separate mathematical identities, published results, modeling assumptions and heuristics. Include numerical worked examples and limiting cases.
- Where exactly would each component integrate into the existing code? Identify functions/classes, data flow, protocol boundaries, configuration, versioned artifacts, and required extensions to the current policy interface. Can you express the interface with pseudocode without committing to an unnecessary rewrite?
- Can you preserve the independent risk gate and all existing order lifecycle protections across every proposed strategy? Explain worst-case reachable inventory, credit reservation, message budgets, delayed acknowledgements, partial fills, terminal handling, and fail-closed behavior for invalid models or unavailable capabilities.
- Which observations are public, own-private, training-only, evaluation-only, or unavailable? Specify a feature/label timing contract and a leakage audit. In particular, can identical delivered event histories produce identical deterministic deployed decisions even if hidden simulator state differs?
- How would all new models be exported, validated and replayed with pinned configuration and hashes? Can the inference runtime remain small and offline, with training dependencies optional? What compatibility changes are needed for existing Phase 2/3 bundles and results?

### Prompt C — Design the decisive experiments

- What is the primary Phase 4 research hypothesis, and why is it a direct response to the strongest remaining weakness found in Phase 3? What would falsify it? Choose a single primary comparison and a limited set of motivated secondary comparisons rather than searching for a favourable result.
- Which frozen Phase 3 champion and strongest analytical baseline must be included? Which new ablation policies distinguish diagnostics, competition features, toxic-flow estimation, long-horizon learning, adversarial training, approximate pretraining, and opponent population effects? Can you keep training and hyperparameter budgets comparable?
- How should training, validation, stress scenarios, training RNG seeds, independent locked holdout seeds, and unseen opponent populations be separated? How many independent episodes and training replicates are needed? Estimate statistical precision or sample size from pilot/validation variance, never from the locked test outcomes.
- What metrics will distinguish genuine toxicity resilience from taking greater risk or avoiding all trades? Specify exact definitions for net liquidation P&L, downside/tail loss, inventory RMS and maximum, fee-net markouts, counterparty attribution, uptime, execution rate, message churn, drawdown, head-to-head payoff and latency. How will you reconcile accounting identities and handle missing/stale marks?
- How will you account for dependence from shared seeds, opponent seats, overlapping labels, and multiple comparisons? Specify paired estimators, cluster/stratified bootstrap intervals, effect sizes, uncertainty, and multiplicity treatment for secondary tests. What conditions must be met before describing a result as an improvement?
- What test matrix covers informed-flow intensity/precision, market regime shifts, thin liquidity, queue pressure, fees/rebates, position limits, opponent strength, latency asymmetry, delayed or missing events and recovery? Which parameters are training support, which are held-out interpolation, and which are deliberate out-of-distribution stress?
- How will you compare absolute profitability and competitive relative performance without pretending the local score is the official Yubi score? Can you report a Pareto frontier or sensitivity analysis across plausible scoring rules without selecting on the holdout?
- What deployment acceptance criteria should be predeclared on validation? Include zero hard-limit and accounting/integrity violations, meaningful execution activity, bounds on tail loss and inventory risk, inference latency, and an economically meaningful improvement against the incumbent. What policy should ship if no candidate clears the gate?

### Prompt D — Keep the final system submission-ready

- Can you propose a one-command offline reproduction path, regression command, training command, locked-evaluation command, competitive rehearsal command and Docker smoke test using the current repo conventions? Which should be fast defaults and which should be opt-in research runs? Check the original assignment's exact one-command requirement rather than assuming it.
- What additions to tests, CI, documentation, AI-assistance/originality disclosure, provenance manifests, and the existing frontend would improve technical defense without bloating the submission? Can each dashboard figure trace directly to generated evidence rather than hardcoded or illustrative results?
- How would you present toxicity sweeps, per-counterparty execution edge, opponent payoff matrices, model ablations, robustness degradation and example quote decisions in a compact evidence report? Distinguish evaluation-only privileged diagnostics from signals the agent actually uses.
- What official exchange capabilities and sample messages are still missing? How should the adapter remain isolated, and what protocol/score compatibility checks must pass when Yubi releases the tournament specification? Do not claim official integration from a local mock.

## 11. Requested Astra output

Can you now return a self-contained, prioritized **Phase 4 implementation plan** (not code yet) in Markdown, using the following structure?

1. **Verified starting point:** exact Phase 3 status and evidence, actual branch/SHA, remaining weaknesses and unresolved assumptions.
2. **Source audit:** a separate section for all eight reference repositories; verified relevant files, equations and limitations, licenses and direct links; what to adopt, adapt, reject or mark unverified.
3. **Phase 4 scope:** ranked proposals with an explicit minimal viable scope, optional extensions and non-goals; explain why each survives the audit.
4. **Mathematical specification:** complete derivations, variable definitions, units, numerical fixtures, modeling assumptions and connections to current strategies.
5. **Architecture and integration:** existing/new file-level changes, interfaces, pseudocode, event timing, risk preservation and artifact compatibility.
6. **Research design:** hypotheses, matched controls, ablation matrix, fresh split protocol, opponent population design, hyperparameter budget, metrics and statistical tests.
7. **Work packages:** ordered implementation tasks, dependencies, tests, acceptance gates, compute estimates and explicit stop conditions for unsuccessful experiments.
8. **Deployment and submission:** reproducible commands, local tournament rehearsal, operational fault testing, evidence exports, official adapter limitations and technical-defense preparation.
9. **Decision log:** every significant assumption or choice made without organizer guidance, alternative approaches rejected, remaining blockers and the evidence required to reconsider them.

Can you ensure that the plan is executable by a coding agent without guesswork, but that uncertain external claims and unsupported performance hypotheses are clearly labeled? Can you conclude with a short implementation priority table and a list of items to defer until the official tournament specification arrives? Do not fabricate research results, change existing holdout evidence, or recommend wholesale code copying. The goal is a more competitive and defensible agent, not maximum feature count.
