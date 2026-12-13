# Phase 4 implementation and research plan for AegisMM

Start with the [mathematical specification](PHASE_4_MATH.md), then use this roadmap for implementation and release.

Planning record · 12 December 2026 IST · local synthetic venue only · no Phase 4 results

**Recommendation.** Fix submission risks first. Then measure who trades against us and run one new comparison of the frozen S6R ensemble against the deployed S5H gate under randomized market conditions. Use S4_tuned as a serious alternative and S7 as a competitive diagnostic. Leave the execution path alone. A negative result with a reproducible explanation of adverse selection is a useful deliverable.

**Time constraint.** The [assignment](IIT%20Delhi_Yubi%20Assignment.pdf) specifies Sunday 17:00 IST without a calendar date. If it means the next Sunday, that is **13 December 2026**. Confirm immediately with the coordinator. Budget against that earliest plausible cutoff until confirmed. Reserve the last three hours for clean checkout, final report, reviewer access and submission. Skip the study if it cannot finish before that buffer. Never push after the cutoff.

## 1. Verified starting point

### 1.1 Evidence and provenance

Inspected local `main` at `5c610e6803f10b83e6978e5ecc418dc43f220293`, remote [origin](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent). Before this plan the only status entry was untracked `PHASE_4.md`. [Phase 2](PHASE_2.md) and [Phase 3](PHASE_3.md) are design history. Use [README](../../README.md), [decisions](../decisions.md), [Phase 2 report](../PHASE_2_REPORT.md), [Phase 3 report](../PHASE_3_REPORT.md), [implementation math](../MATH.md), [RL math](../PHASE_3_MATH.md) and actual artifacts for claims. The current tree includes training, evaluation, pure Python inference, CLI, Docker, frontend exports and tests. Local `PYTHONPATH=src .venv/bin/python -m pytest -q` completed all 336 tests. No training, Docker build or holdout rerun in this audit.

[Phase 3 lock](../../results/phase3/lock.json) records dirty base `0b4094e94d7b948b543fd5eae19e69c4aec46893`, code `c4c3b0ee1adc44c3`, config `811573218ba1e2ac`. The prepare manifest predates edits. Use the locked source archive for historical reproduction. Current export code came later. File SHA-256 values measured locally differ by design from canonical bundle content hashes.

| File | Byte SHA-256 |
|---|---|
| results/phase3/locked_source.tar.gz | `7c1b219ed67e8e779dd260bc38d712565ba5f160d323684ed41d17b3684ef919` |
| results/phase3/lock.json | `e7b696f2a2ddfc6f458e5672b6d418a37d7ca6e35c75744adf604f94167a04eb` |
| results/phase3/selected_bundle.json | `fbcc6a1cb6e048ff64cfbb1951f8975f682fb0fdc71c0719f03e39e2616ea957` |
| results/phase3/s4_tuned_bundle.json | `659575261f4fb438350f5aa3214df68af40ed5eb6b9571128a9d157877e3e703` |
| runs/p3/bundles/s6r.json | `995ad84be5bac7ae1fdcaac4bf05fc5dcd68d0495b16b19b36d55e075ee9926d` |

Loaded all 14 JSONs under git-ignored `runs/p3/bundles` through `agent.bundle.load_bundle`. All canonical hashes matched the lock, including S6R `0fd6156a7c25c4f40f1b1755072a2fbbeb5a87da165864f6ea2c75428de3577d` and S7 `001bbdcd36744bd1a2a8c4b52cd6106234c144fe41b13ff82cd8c018685aab73`. Preserve these two in a **new** tracked input directory before relying on a clean checkout. Phase 2 already tracks S2_fee, S3_alpha and S4_joint. Never change prior results.

### 1.2 What the evidence supports

[Validation B](../../results/phase3/select.json), [test](../../results/phase3/evaluate/summary.json) and [matches](../../results/phase3/match/summary.json) answer different questions. Values below are historical, in ticks per 150 s except inventory in lots. J is defined in §6.

| Policy | Validation J | Nominal / perturbed validation mean | Test mean | Test RMS / ES5 | Role |
|---|---:|---:|---:|---:|---|
| S5H | 80.49 | 89.46 / 92.59 | 96.1 | 1.64 / −7.2 | Promoted, five networks gated around S4_joint |
| S6R | 80.32 | 92.05 / 94.08 | 99.3 | 1.50 / +1.0 | Frozen challenger, five-network average |
| S4_tuned | 75.58 | 96.30 / 100.22 | 98.7 | 2.40 / −17.5 | Strongest analytical raw return |
| S4_joint | 74.73 | 86.15 / 90.41 | 89.3 | 1.92 / −11.7 | Historical comparator |
| S7 | 73.84 | 91.78 / 88.61 | 96.3 | 1.68 / −5.6 | Rival-trained match candidate |
| S2_fee | 62.31 | 75.86 / 76.38 | 84.3 | 1.03 / −8.0 | Low-inventory analytical fallback on compatible feeds |

* S5H gained 6.8 [4.8, 8.8] against S4_joint across 100 seeds × 10 regimes. Against S4_tuned it gave up 2.7 ticks for lower risk. S5H matched S4 quotes 81% of the time in a debug analysis. Individual S5H networks earned only 87–90. S6R's old +3.2 versus S5H cannot justify switching after the fact.
* Randomized stress versus S4_joint gave S5H −0.9 [−3.4, 1.7] and S6R −1.7 [−5.5, 2.0]. S4_tuned gained 11.0 [8.1, 13.9]. The unresolved issue is robustness to parameter shifts. A specific cause such as toxic fills, queue loss or model miscalibration has yet to be isolated.
* S7 beat S4_joint by 11.50 [4.54, 18.41] and S5H by 2.35 [−2.41, 7.05] with 79/2/59 wins/ties/losses against S5H. It is promising for mean payoff. Against tight, S7 earned 58.25 but won 59/140, S5H earned 51.79 and won 62, S2_fee won 64. S5H won only 51 with +300 ms cancel delay. No universal match winner. S6R and S4_tuned lack this comparison.
* Phase 2 v2 saw −0.2 [−2.3, 2.1] from adding the loss term at fixed forecast and −5.1 [−8.7, −1.5] from forecast alone. Reject claims that toxicity protection already works. S4 joint and marginal were equivalent in the observed fill range. The initial Phase 3 tuning grid varied an ignored input and was replaced before training.
* [Training](../../results/phase3/training.json) and [pilot](../../results/phase3/pilot.json) cover five replicas × 2,000 maker episodes per neural arm, selected discount .99 and inventory weight 2 for forward-looking arms. S5D direct actions lost 6.5 to S5H, S5M myopic lost 18.4, S6A lost 9.7 to S6R with a weak adversary and missing invalid-run counts. Random and ridge bandit failed feasibility. Heuristic, static controls and S3_alpha were evaluated. History networks, complete feature ablations and training-seed inference remain undone.
* Reported zero violations over 54,320 policy-episodes and 5,180 matches. S5H decision p99 0.33 ms on M4. Phase 2 reported 86–113k events/s at 10×. These measurements give little reason to rewrite the engine.

### 1.3 Assignment priorities

PDF pp. 1–4 requires profitable quoting resilient to adverse selection and toxic flow. Problem 3 automatically enters a leaderboard and live head-to-head final. No score formula, exchange or mandated ML method. The four criteria are correctness and invariants **35%**, engineering rigor and maintainability **25%**, optimization and quantitative depth **20%**, technical defense **20%**. No additional numeric weight is specified for the tournament.

Existing structure, tests, pinned Python lock, Docker and demo cover much of the brief. Verify the clean build and end-to-end sample command within 180 s, including setup. The [submission](../../SUBMISSION.md) currently counts **947 words** by `wc -w` against 800 maximum and lacks roll, URL and frozen SHA. Hardcoded solutions, lookup tables and overfitting are explicitly disallowed. Review fitted bucket estimates and the fixed action catalogue in §8 before freeze. No score prediction follows from rubric weights.

## 2. Source audit

Static review of public Git objects and GitHub source. Each link pins the inspected revision where available. License names refer to root LICENSE files. No upstream programs, models or notebooks executed. Upstream results are author claims. All proposed experiments and numerical gates below are local designs.

### 2.1 thewilliamliu/orderbook · MIT

[Revision `8d3d6ab6bffddc0eed27507a8324394039d2e143`](https://github.com/thewilliamliu/orderbook/tree/8d3d6ab6bffddc0eed27507a8324394039d2e143) · [License](https://github.com/thewilliamliu/orderbook/blob/8d3d6ab6bffddc0eed27507a8324394039d2e143/LICENSE)

[Simulator](https://github.com/thewilliamliu/orderbook/blob/8d3d6ab6bffddc0eed27507a8324394039d2e143/src/simulator.py) · [traders](https://github.com/thewilliamliu/orderbook/blob/8d3d6ab6bffddc0eed27507a8324394039d2e143/src/traders.py) · [quotes](https://github.com/thewilliamliu/orderbook/blob/8d3d6ab6bffddc0eed27507a8324394039d2e143/src/market_maker.py) · [book](https://github.com/thewilliamliu/orderbook/blob/8d3d6ab6bffddc0eed27507a8324394039d2e143/src/book.py) · [accounting](https://github.com/thewilliamliu/orderbook/blob/8d3d6ab6bffddc0eed27507a8324394039d2e143/src/pnl.py)

Simulation study. Quotes are canceled and reposted before Poisson(λ) noise orders each tick. Fair coin sides, fixed sizes, market orders or jittered limits, FIFO. A Bernoulli(p) opportunity trades only when |V(t+k)−mid| exceeds the threshold, toward future V. Thus p is an opportunity probability. MM0 fixes width, MM1 centers on m−γq, MM2 adds β|sum of recent signed executed quantities| to half-width. Flow is observed before current arrivals. Equal optimization budgets unverified. Final marking at V differs from local liquidation.

**Adapt** counterparty accounting and lagged-flow control. Our `sim/participants.py::InformedTaker.fire` uses current F plus error against executable touch with a cost threshold and bounded IOC. Noise is IOC, background makers refresh asynchronously. Do not introduce future information. Test fixed-intensity sweeps in §6.

### 2.2 joaquinbejar/market-maker-rs · MIT

[Revision `a1458b2fe339f0bb83634767a1c8464842ef59a4`](https://github.com/joaquinbejar/market-maker-rs/tree/a1458b2fe339f0bb83634767a1c8464842ef59a4) · [License](https://github.com/joaquinbejar/market-maker-rs/blob/a1458b2fe339f0bb83634767a1c8464842ef59a4/LICENSE)

[GLFT](https://github.com/joaquinbejar/market-maker-rs/blob/a1458b2fe339f0bb83634767a1c8464842ef59a4/src/strategy/glft.rs) · [AS](https://github.com/joaquinbejar/market-maker-rs/blob/a1458b2fe339f0bb83634767a1c8464842ef59a4/src/strategy/avellaneda_stoikov.rs) · [intensity](https://github.com/joaquinbejar/market-maker-rs/blob/a1458b2fe339f0bb83634767a1c8464842ef59a4/src/analytics/intensity.rs) · [adaptive spread](https://github.com/joaquinbejar/market-maker-rs/blob/a1458b2fe339f0bb83634767a1c8464842ef59a4/src/strategy/adaptive_spread.rs) · [interfaces](https://github.com/joaquinbejar/market-maker-rs/blob/a1458b2fe339f0bb83634767a1c8464842ef59a4/src/strategy/interface.rs) · [execution](https://github.com/joaquinbejar/market-maker-rs/tree/a1458b2fe339f0bb83634767a1c8464842ef59a4/src/execution) · [position](https://github.com/joaquinbejar/market-maker-rs/tree/a1458b2fe339f0bb83634767a1c8464842ef59a4/src/position) · [risk](https://github.com/joaquinbejar/market-maker-rs/tree/a1458b2fe339f0bb83634767a1c8464842ef59a4/src/risk)

Rust library. Sync/async AS traits, InventoryPosition, P&L, parameter validation, ExchangeConnector and MarketDataStream traits, latency histograms, RiskLimits and CircuitBreaker states exist. Interfaces alone give no end-to-end venue guarantee. Adaptive inputs include (B−A)/(B+A). AS full width γσ²τ+2 log1p(γ/k)/γ matches twice local S2 half-width after unit conversion. GLFT provides both finite and asymptotic methods (§4), year-scaled absolute volatility and millisecond clocks. FillObservation uses distance and time to fill, so do not infer unbiased exposure calibration from recorded fills.

**Adapt** numerical tests and optional [GLFT model](https://arxiv.org/abs/1105.3115). Preserve RiskGate, engine recovery, adapter and existing benchmarks. Reject Rust migration absent measured bottleneck.

### 2.3 JJJerome/mbt_gym · BSD-3-Clause

[Revision `1e1aa38ca35c4fa472777e3574f9c907f89bb5b0`](https://github.com/JJJerome/mbt_gym/tree/1e1aa38ca35c4fa472777e3574f9c907f89bb5b0) · [License](https://github.com/JJJerome/mbt_gym/blob/1e1aa38ca35c4fa472777e3574f9c907f89bb5b0/LICENSE)

[Paper](https://arxiv.org/abs/2209.07823) · [environment](https://github.com/JJJerome/mbt_gym/blob/1e1aa38ca35c4fa472777e3574f9c907f89bb5b0/mbt_gym/gym/TradingEnvironment.py) · [dynamics](https://github.com/JJJerome/mbt_gym/blob/1e1aa38ca35c4fa472777e3574f9c907f89bb5b0/mbt_gym/gym/ModelDynamics.py) · [processes](https://github.com/JJJerome/mbt_gym/tree/1e1aa38ca35c4fa472777e3574f9c907f89bb5b0/mbt_gym/stochastic_processes) · [rewards](https://github.com/JJJerome/mbt_gym/blob/1e1aa38ca35c4fa472777e3574f9c907f89bb5b0/mbt_gym/rewards/RewardFunctions.py) · [agents](https://github.com/JJJerome/mbt_gym/blob/1e1aa38ca35c4fa472777e3574f9c907f89bb5b0/mbt_gym/agents/BaselineAgents.py)

Vectorized trajectories, reset of processes, seeds offset by process, fixed Δt, common done test at T−Δt/2. Separate arrival, price, fill, impact, state and reward models. PoissonArrivalModel compares U with λΔt, NonLinear uses 1−exp(−λΔt). Exponential depth response, P&L, running inventory and exponential utility options, fixed, AS and Cartea–Jaimungal controls. Model steps avoid explicit queue and private-report simulation. Local TradingEnv advances to eligible decisions and drains to liquidation.

**Adopt** component-level tests. Defer approximate dynamics until profiling and transfer gates in §7.

### 2.4 leandro-sbetancourt/gym-mm-pooled-competition · BSD-3-Clause

[Revision `c8557b6c1b07912b3477f456ff0842d3222744a6`](https://github.com/leandro-sbetancourt/gym-mm-pooled-competition/tree/c8557b6c1b07912b3477f456ff0842d3222744a6) · [License](https://github.com/leandro-sbetancourt/gym-mm-pooled-competition/blob/c8557b6c1b07912b3477f456ff0842d3222744a6/LICENSE)

[Inventory](https://github.com/leandro-sbetancourt/gym-mm-pooled-competition/blob/c8557b6c1b07912b3477f456ff0842d3222744a6/mbt_gym/stochastic_processes/competition_inventory.py) · [fills](https://github.com/leandro-sbetancourt/gym-mm-pooled-competition/blob/c8557b6c1b07912b3477f456ff0842d3222744a6/mbt_gym/stochastic_processes/fill_probability_models.py) · [dynamics](https://github.com/leandro-sbetancourt/gym-mm-pooled-competition/blob/c8557b6c1b07912b3477f456ff0842d3222744a6/mbt_gym/gym/ModelDynamics.py) · [experiment](https://github.com/leandro-sbetancourt/gym-mm-pooled-competition/blob/c8557b6c1b07912b3477f456ff0842d3222744a6/notebooks/Learning_MM_with_competition.ipynb)

The supplied owner resolves. This mbt_gym variant pools rival inventory. Signed arrivals missed by the focal trader update pooled q. A Brownian shift z gives rival bid/ask depths α±(βq+z). Conditional fill probability is exp(−k max(0,δ−tick−δ_comp)). The notebook specifies PPO and 500M timesteps. There is no demonstrated independent roster, seat fairness or price-time allocation here. Do not assume the process state is a public feed. The inherited README cites the mbt_gym paper, insufficient to attribute this particular competition law to it.

**Adapt** sensitivity to competing depth via actual frozen bots and public proxies. Reject the allocation rule and any inference of zero-sum payoffs.
### 2.5 Ranjan-V/RL-Market-Maker · MIT

[Revision `dcca0dfe64a4229849804a179e2e7113a2dfdbb7`](https://github.com/Ranjan-V/RL-Market-Maker/tree/dcca0dfe64a4229849804a179e2e7113a2dfdbb7) · [License](https://github.com/Ranjan-V/RL-Market-Maker/blob/dcca0dfe64a4229849804a179e2e7113a2dfdbb7/LICENSE)

[README](https://github.com/Ranjan-V/RL-Market-Maker/blob/dcca0dfe64a4229849804a179e2e7113a2dfdbb7/README.md) · [PPO](https://github.com/Ranjan-V/RL-Market-Maker/blob/dcca0dfe64a4229849804a179e2e7113a2dfdbb7/python/training/train_ppo.py) · [SAC](https://github.com/Ranjan-V/RL-Market-Maker/blob/dcca0dfe64a4229849804a179e2e7113a2dfdbb7/python/training/train_sac.py) · [configuration](https://github.com/Ranjan-V/RL-Market-Maker/blob/dcca0dfe64a4229849804a179e2e7113a2dfdbb7/configs/training_config.yaml) · [artifacts](https://github.com/Ranjan-V/RL-Market-Maker/tree/dcca0dfe64a4229849804a179e2e7113a2dfdbb7/logs/tensorboard)

Author identifies ICCIDE 2026 paper 550. Stable Baselines3 scripts and PPO/SAC checkpoint paths exist. Defaults 500k steps, seed 42, learning rate .0003, γ=.99, PPO rollout 2048/batch 64, SAC batch 256. README reports PPO 256/256/128, SAC 256/256, 100 × 1,000-step evaluations without separate validation. Scripts seed evaluation at +1000. Both import `env.market_env` absent from the untruncated Git tree. Runtime reward, signed penalty, executed features and results cannot be independently reproduced here.

Documentation describes BTC/USDT inventory, price, spread, volatility, clock, step P&L, imbalance, second price proxy and rolling OFI, continuous offsets ±.005, full .001 BTC fills with probability clip(.5 exp(−200|offset|)(1±imbalance),0,1). Claimed reward Δcash_net−.01q²−.001 normalizedSpread²+signed adverse term omits Δ(qm) needed for marked wealth. Terminal marked at mid. **Reject** that objective and optimizer migration. Audit local reward and liquidation directly.

### 2.6 octavi42/prediction-market-maker · MIT

[Revision `3ae051bc16fbfd7fdc6bb2c7f801e5f09822637f`](https://github.com/octavi42/prediction-market-maker/tree/3ae051bc16fbfd7fdc6bb2c7f801e5f09822637f) · [License](https://github.com/octavi42/prediction-market-maker/blob/3ae051bc16fbfd7fdc6bb2c7f801e5f09822637f/LICENSE)

[Challenge description](https://github.com/octavi42/prediction-market-maker/blob/3ae051bc16fbfd7fdc6bb2c7f801e5f09822637f/README.md) · [strategy](https://github.com/octavi42/prediction-market-maker/blob/3ae051bc16fbfd7fdc6bb2c7f801e5f09822637f/strategies/strategy_documented.py) · [engine](https://github.com/octavi42/prediction-market-maker/blob/3ae051bc16fbfd7fdc6bb2c7f801e5f09822637f/orderbook_pm_challenge/engine.py)

Paradigm binary YES/NO, passive FIFO 1–99 cents, 2,000 steps. Author reports second place and $41.09 mean edge, independently unconfirmed. Score sums signed quantity times true probability minus price in consistent units, with sign applied to the difference. Explicit rival best prices reveal missing sides. Strategy estimates available edge (spread−2)/2 divided by max(EMA absolute mid changes, 39.9φ/√remaining), adjusts inventory asymmetrically and sizes to retail demand. Arbitrage comes before retail. This is a proxy for favorable windows, no verified live taker classifier.

**Adapt** public replenishment and uncertainty diagnostics. Reject explicit rival prices, binary settlement, retail sizing constants, one-sided aggression and cancel-all. AegisMM cannot see equivalent owner-separated depth.

### 2.7 Leotaby/Market-Making-Simulator · MIT

[Revision `a6acdc20c5e3f346969994c57a0549defe38b94d`](https://github.com/Leotaby/Market-Making-Simulator/tree/a6acdc20c5e3f346969994c57a0549defe38b94d) · [License](https://github.com/Leotaby/Market-Making-Simulator/blob/a6acdc20c5e3f346969994c57a0549defe38b94d/LICENSE)

[Simulation](https://github.com/Leotaby/Market-Making-Simulator/blob/a6acdc20c5e3f346969994c57a0549defe38b94d/src/market_maker/simulation.py) · [controls](https://github.com/Leotaby/Market-Making-Simulator/blob/a6acdc20c5e3f346969994c57a0549defe38b94d/src/market_maker/agents.py) · [learner](https://github.com/Leotaby/Market-Making-Simulator/blob/a6acdc20c5e3f346969994c57a0549defe38b94d/src/market_maker/rl_agent.py) · [sweep](https://github.com/Leotaby/Market-Making-Simulator/blob/a6acdc20c5e3f346969994c57a0549defe38b94d/scripts/generate_outputs.py)

Educational fixed-spread, AS and ε-greedy Q-learning comparison. Per-side draws with probability 1−exp(−A exp(−k max(δ,0))Δt). Inventory × time bins, nine pairs from {0.5,1,1.5}². Update Q←Q+α[ΔmarkedPnL−λq_next²Δt+γ max Q_next−Q], zero terminal continuation, linear ε decay. No price-time queue. **Adopt** small response surfaces. Reject a deployed lookup table under the PDF. Existing ridge bandit and S5M already challenge the need for lookahead. A table with 21 inventories × 6 times × 12 actions would need 6,048 float32 bytes before visit counts and still omit queue state. No new table experiment in submission.

### 2.8 deuavt/order-book-simulator · source unavailable

[Supplied URL](https://github.com/deuavt/order-book-simulator) appeared in a search index. Git clone failed and [repository API](https://api.github.com/repos/deuavt/order-book-simulator) returned 404. Indexed README describes stochastic limit/market/cancel flow, lazy cancellation, price-time priority and AS, naming src/orderbook.py and src/simulation.py. Current owner, revision, license, event loop, partial fills, equations and cancellation behavior are **unverified**. No substitute project. **Reject** as oracle. Extend the local independent matcher only for coverage gaps.

## 3. Phase 4 scope

| Rank and source | Existing equivalent → remaining gap | Expected value | Cost / new dependencies | Confidence and choice |
|---|---|---|---|---|
| 0 · Yubi | Demo and report → word cap, identity, provenance, reproducible entry | Eligibility | Small / none | High, required |
| 1 · Liu | Public markouts → counterparty attribution and fixed-rate stress | Explain toxic losses and inactivity | Medium / none | High accounting, unknown profit, adapt |
| 2 · mbt_gym | Exact environment → fresh paired randomized evaluation | Resolve deployment uncertainty | Medium / none | High method, unknown outcome, adopt tests |
| 3 · pooled competition | S7 and pair runner → new rivals and balanced delays | Identify fragile matchups | Medium / none | Medium, adapt |
| 4 · deuavt | Independent matcher → combined fault/load traces | Prevent regressions | Small / none | High local need, upstream unverified |
| 5 · Leotaby | Existing controls → small sweep plots | Explain parameter sensitivity | Small / none | High, adopt plots only |
| 6 · octavi42 | Depth, OFI, age → refill and depletion | Possible queue advantage | Medium / none | Low economic confidence, conditional |
| 7 · Rust | AS and empirical fills → bounded control | Stronger mathematical benchmark | Medium / optional research solver | High theory, uncertain calibration, defer |
| 8 · Ranjan | Masked DDQN → objective audit | Guard accounting | Small test / none | Adopt test, reject optimizer change |

**Minimum viable delivery** includes submission repairs, verified inputs, attribution fixtures, controlled validation stress, frozen comparison, narrow paired matches and evidence report. A failed validation gate ends promotion work early. If the clock only permits submission repairs, retain Phase 3 claims and explicitly mark Phase 4 untested. No new runtime dependency, matcher, risk engine, training framework or live connector. Shared principle across incompatible simulators is to test hypotheses inside one FIFO venue with one liquidation convention.

## 4. Mathematical specification

Read [PHASE_4_MATH.md](PHASE_4_MATH.md) first. It contains the derivations, numerical fixtures, assumptions and optional research objectives. The mapping below defines which results drive each work package. References elsewhere to §4 refer to this specification.

| Math | Application | Required check | Packages |
|---|---|---|---|
| M1, M2.1 | Frozen safety, execution accounting and liquidation | Both signs, partial fills, late ack, fees, stressed residual, identical delivered histories | W0–W2 |
| M2.2, M4 | Controlled flow, public pressure and residual models | Keep opportunity fraction separate from trade posterior. Compare on the same matured labels | W2, W4 |
| M2.3, M3 | GLFT and competing hazards | Integrate acceptance and latency before comparing with S4 sent windows. Reject unsupported extrapolation | Optional after W4 |
| M5 | Joint prices and sizes | Reconcile second moments and worst-case reservations. Preserve one lot in core | W2 tests, optional sizing |
| M6 | Reward, masks and optimizer alternatives | Raw reward telescopes, no illegal or invented actions, fair compute | W4 checks, separate training study |
| M7 | Tail risk and parameter shifts | Preserve legacy ES5 for promotion. Report fractional tails and KL sensitivity separately | W3–W5 |
| M8 | General-sum rivals | Complete paired seat rows. Require self-play before estimating regret | W3–W5 |
| M9 | Power, intervals and economic attribution | One independent block per seed, volume and edge decomposition, no post-test selection | W3–W6 |

**Before coding**, freeze the definitions in M10 alongside the study config. For the primary experiment use the existing policies unchanged. New filters, hazard fits, robust objectives, PPO, SAC and quantile critics are independent extensions. Each must beat its specified matched control on new development data before a new confirmatory design is locked.

## 5. Architecture and integration

Paths below are relative to `src/aegismm/` unless stated. New modules are proposals. Preserve CLI behavior, existing schemas, deterministic priority, book, venue ledger, lifecycle, score, replay and historical frontend exports. Do not mutate frozen config objects.

| Change | Contract |
|---|---|
| New `configs/research-phase4.toml` at root, `evaluation/phase4.py`, `cli.py` | New p4 subcommand. Read common settings from pinned research-phase3.toml and strict separate Phase 4 tables for splits, cells, inputs, gates, workers, output. Reject unknown fields, nonfinite numbers, booleans as ints, overlaps and duplicate policy/cell keys. |
| New `evaluation/flow_sweep.py` | Pure function transforming a fresh EpisodePlan from sim.scenarios.build_plan. Replace noise and informed lists in controlled sweep only. Pass via optional plan transform in evaluation.runner.EpisodeSession before participants register. No adversary wrapper in that mode. |
| New `evaluation/attribution.py` | Start with existing Recorder fill event from sim.exchange.Exchange._after plus fills_by_owner and plan.f_at. Join by run/cell/seat/fill_id and owner after episode. Use actual fee and side. For sweep attempts add evaluation-only trace of callbacks, no change to IOC logic. |
| `evaluation/runner.py`, new `evaluation/p4_matches.py` | Wrap run_episode and reuse BotSpec, exact scoring and evaluation.match.run_match where sufficient. Save per-seat rows before aggregation. If temporary JSONL is too expensive, add a filtered sink outside the hashed payload and verify digest equality. |
| New `evaluation/p4_stats.py`, `frontend_phase4.py` | Pure aggregators over immutable rows, deterministic bootstrap seeds and versioned read-only exports. No imports into agent or rl. |
| Optional `agent/competition.py`, `agent/policies.py` | Only after calibration gate, implement separate Policy.quote(View) with §4 transform. Share S4 candidate generation. Keep old classes and fields stable. No registration needed for the frozen focal policies. For the two new test rivals add explicit research-only factory entries in make_policy, excluded from runtime bundle IDs, with tests for passive price, minimum spread, stale reset and inventory thresholds. |

**Timing and data boundary**

    build immutable market innovations once per cell
    for each policy and seat reconstruct independent plan, kernel, book and engines
        deliver ordered events, retain actual receive and venue times
        AgentEngine.prepare(now) performs safety and eligibility checks
        when eligible, CatalogPolicy.observe once, Selector.choose, CatalogPolicy.act
        AgentEngine.finish sends only approved actions via existing reconciliation
        venue records executions independent of network delivery
    freeze, drain, reconcile, sweep, liquidate on separate book copies
    offline join executed fills to opposite owners, attempts and F path
    verify identities, then write diagnostics and paired rows

Frozen selector contract from `agent/selector.py::Selector.choose` uses the same 58-field input and 12-action menu. S6R maximizes the mean of five Q values over legal representatives, breaking ties by lowest ID. For S5H take incumbent s as the S4_joint representative, form D_k(a)=Q_k(a)−Q_k(s) and score mean(D)−sampleSD(D). Keep s unless an alternative beats zero by the implementation tolerance 1e−12. This disagreement penalty is a heuristic. For D=[0,0,0,0,1], mean .2 is below SD .447, so the gate stays put. Do not substitute a vote for this rule.

No second observation build for instrumentation. Use `Catalog.menu` aliases and lowest-id legal representatives. Log effective quotes, gate reasons and actual sends separately. Equal quote aliases do not establish different behavior.

| Visibility | Permitted information |
|---|---|
| Public at receipt | Top three aggregated levels, timestamps, sequences, trade price/quantity/aggressor, time and published terms |
| Own private | Validated acknowledgements, own fills, snapshots, reserved orders, inventory, credit, tokens, own action history |
| Training only | Venue equity increments, exact inventory integral, message counts, episode termination, matured observable labels, training RNG |
| Evaluation only | True F, type and owner, opportunity stream, queue truth, regime, opponent checkpoint, hidden delays, future markouts |
| Unavailable in deployment | Exact rival depth, inventory, order identity, future prices, counterfactual fills |

For delayed labels require delivered book watermark strictly past H and latest valid venue timestamp ≤H within mark_max_age_s, continuous epoch and fill time in (decision,next decision]. Report censor counts. Replay identical delivered prefixes with different hidden paths and unrelated future events. Assert byte-identical features, legal representatives, decisions, commands and policy-state hashes. Run recorder on/off and compare replay digests. Check V1 gap behavior explicitly. ObservationBuilder clears hist and prev on epoch change but retains v_slow and decayed fill statistics. Document this behavior and test it before proposing a versioned reset. Do not silently alter old networks.

**Safety proof obligation.** For accounted q and remaining executable bids/asks U_b,U_a, including sent, pending cancels and implied unreported fills, require [q−U_a,q+U_b] within [−Q,Q]. New bid capacity Q−q−U_b and ask Q+q−U_a, clipped at zero. Reserve each bid at its own limit × S plus worst nonnegative fee per lot. Sum must fit cash plus credit. Example q=8,Q=10,U_b=2 allows zero new buys even after sending a cancel. A one-lot fill raises q to 9 and lowers U_b to 1. Only definitive release restores capacity. Keep RiskGate.approve/take_message, cancel reserve, post-only price bands, no crossing and engine-managed cancellation. Terminal caps include outstanding reducing quantity. Do not assume pending increases disappeared. No IOC shortcut. Conflicting or missing reports pause risk, request authoritative snapshots, retry then halt. Preserve generation/watermark checks and bounded buffers. Count live orders before sweep.

**Artifact rules.** New study manifest schema p4.v1 contains clean SHA, full source/config/lockfile hashes, mathematical specification and plan hashes, platform, dependencies, input byte and canonical hashes, parent lock, splits, RNG derivation, opponent definitions, scoring version and gates. Verify every stage. Use existing load_bundle with expected instrument and capabilities plus external content hash. Fail closed on missing artifacts, dimension or field order mismatch, nonfinite weights, incompatible lot/fees/limits or unavailable capabilities. No automatic substitution. Explicit separate fallback launch after compatibility checks. New learned features would require OBS_VERSION 2, ordered names and transforms, new schema dispatch, train-only normalizer, finite JSON arrays, parity tests on logits within 1e−6 and identical choices including ties. Preserve V1 loading unchanged. No pickle, Torch or network at inference.

## 6. Research design

### 6.1 One primary test

**Question.** Does the exact frozen S6R average improve mean net liquidation wealth over frozen S5H under randomized parameters without unacceptable risk or loss of activity? Domain randomization during training motivates this test. Old randomized evidence gives ample reason to expect failure. The estimand compares two deployed bundles, including their different aggregation rules. It cannot isolate training randomization.

Use the seven TUNE_REGIMES equally weighted, 150 s, 250 ms, Q=10, size=1, 100 subticks, maker/taker 10/20 subticks, base submit/cancel/book/trade/ack/fill delays 2/2/5/5/3/6 ms plus scenario effects. For every primary cell draw once via `rl.domain_randomization.sample(seed, regime, STRESS_BOUNDS)`. No opponent beyond background in primary. Also score identical seed/regime nominal controls. Four core bots S5H, S6R, S4_tuned and S4_joint. S2_fee on validation, toxicity and match panels. S7 on matches. Lock all before testing.

**Three secondary comparisons** on randomized cells are S6R−S4_tuned, S5H−S4_tuned and S5H−S4_joint. All slices, matches, stress changes and additional ablations are exploratory. Always publish all arms, including losses. Do not substitute the best observed opponent or regime.

### 6.2 Split ledger and market support

Retire all prior data for confirmatory purposes. Phase 1 seeds 1–8, 101–108, 1001–1012. Phase 2 train 2001–2024, validation 3001–3016, retired v1 4001–4030, v2 5001–5030 including match subset. Phase 3 train 10001–11999, validation 12001–12030 and 12031–12080, test 13001–13100, stress 14001–14040, match 15001–15010, debug 90001–90020. Also retire all other smoke, pilot and tuning paths, including replica RNG 100–102, 1000–1004 and S6A round seeds from `rl/pipeline.py`. Scan configs, manifests and ignored runs before allocating. Never call an old family unseen because its seed changed.

| Proposed namespace, inclusive | Use |
|---|---|
| 410001–410020 | Debug only, tests and profiling |
| 420001–423000 | Optional training and calibration |
| 430001–430040 | Pilot variance, diagnostic design, optional tuning |
| 440001–440080 | Single validation gate, all 80 seeds |
| 450001–450005 | Optional paired optimizer replicas |
| 460001–460400 | First N for single locked primary and nominal panels |
| 470001–470040 | Locked toxicity and structural stress |
| 480001–480030 | Locked competitive panel |
| 490001–490020 | Fault/load tests only |

Create a study ID, canonical full allocation and hash before pilot. Reject collisions, including transformed seeds. Use separate named streams for markets, timing, rival parameters and statistics. Keep test generation inaccessible to tune/validate stages. Precommit N after pilot. Require clean committed source and atomic exclusive lock before generating any test path. Record spent IDs outside deletable output in an append-only registry. Crash recovery only by verified identical task hashes with no review of interim outputs. Otherwise retire the entire split. No selective deletion, reseeding or lock reuse.

Prior families are balanced, trend, burst, thin, quiet, no_alpha, noisy_informed plus jump_reversal, queue_pressure and shift. [Bounds](../../src/aegismm/rl/domain_randomization.py) below are multipliers except delays. Nonzero factors are log-uniform, jitter uniform and cancel increments discrete. Existing 70% branch rates for randomized S6R and opponent S7 are historical.

| Factor | Previous train | Primary range |
|---|---|---|
| Volatility / drift | .6–1.6 / .5–1.5 | .5–2 / .5–2 |
| Noise / informed | .5–2 / .5–2 | .35–2.5 / .5–3 |
| Refresh / size | .5–2 / .5–2 | .35–2.5 / .4–2.5 |
| Jitter ms | 0–10 | 0–20 |
| Extra cancel ms | 0,50,150,300 | same plus 500 |

Tag each sampled vector inside or outside training bounds. These wider ranges were used in Phase 3 stress. Report interpolation and extrapolation separately with counts. New structural stress combines queue_pressure with informed fraction .5, 3-lot attempts and +500 ms cancel, plus jump_reversal with a 300 ms signal lag. Run each and its single-factor controls. Do not describe these local mixtures as real markets.

### 6.3 Controlled flow experiment

On balanced background generate a common Poisson clock at 2.1 opportunities/s. For each attempt pre-draw time, uniform type mark U, sign, standard normal Z and quantity marks independent of policy. Informed iff U<π, π∈{0,.05,.2,.5}. Signal F(max(0,t−lag))+σ_e Z. Keep cost .5, integer IOC limit and strict current-touch conditions of InformedTaker. Can encode lag via eps=signal−F(t) in the offline plan. Noise uses fair sides. Base one lot for both types, σ_e=0, lag=0, extra cancel=0. At π=.2 vary one factor at a time to σ_e=1.5 ticks, quantity=3 both types, lag=300 ms, cancel=+300 ms. Add π=.5 with +300 ms cancel. Nine cells × 40 seeds × five policies = 1,800 episodes. Use pilot seeds for development and 470xxx after lock. Preserve equal-time priority and deterministic ordering. Check identical clocks and nested type assignments. Constant attempted rate permits endogenous abstention and different executed shares.

For each class record opportunities, submitted IOCs, distinct IOCs reaching us, total executed market lots, our lots, our fills and live-side seconds. Associate attempt IDs before matching including abstentions. Use the recorded IOC command owner and cid to join executions to submitting callbacks. An evaluation wrapper around each fire method records the pre/post cid and per-owner attempt ordinal without drawing RNG, reading future prices or changing priority. An unchanged cid identifies abstention. Report submissions/attempts, hits/attempts, hits/submissions, our lots/market lots, edge/fill, edge/lot, M_h/lot and L per 100 total attempts. Use ratio of totals with denominators and missing counts, NA for zero. Compare loss from π=0 to .5 within seed and difference of those changes between policies. Separate total edge into volume × unit edge. Report uptime, spread, risk and execution changes alongside. A smaller informed loss achieved by withdrawal alone does not establish better pricing.

### 6.4 Competitive panel

S7 previously sampled tight, wide, inventory, adaptive, S2_fee and S4_joint. Queue_keeper and patient were already evaluated. Freeze all historical hashes. For new optional training draw uniformly from the original six with probability .7, otherwise solo. No live checkpoint updates. Validation adds S0 h0=1.5 and S1 h0=2,η=.25. Test-only rivals below must stay out of training and selection.

* **Improver** joins touch at spread ≤2 and improves each side one tick at spread ≥3. Withdraw inventory-increasing side at |q|≥6.
* **Refill responder** joins both touches unless valid side z>.5 from §4, then steps back one tick on that side. Use zero when unavailable. Both use the same independent limits and terminal logic. No access to identities.
* Round robin of S5H, S6R, S4_tuned, S7, S2_fee, tight and the two new rivals. Equal latency across balanced, trend, thin and queue_pressure. 28 unordered pairs × 4 × 30 × 2 seats = 6,720 matches. Play all seats with identical exogenous innovations. Also compare S5H and S6R to tight and improver under +300 ms cancel or +20 ms book/trade delay applied first to one bot then the other, both seats (1,920 matches). Latency follows bot. Audit seat-assigned RNG and scheduling precedence, report seat gaps.
* Optional three-way S5H or S6R plus tight and improver, all six permutations per cell. Verify bot owner IDs, same-time event ordering and liquidation copies first. No ranking claims across different lineups.
* Each bot gets L on its own final-book clone. Report payoff L_i−L_j, each absolute L, ES5, exact-subtick W/T/L, paired seat mean and interval by rival. Show ranks under mean wealth, equal-weight mean differential and wins plus half ties. Flag sign reversals and dominated policies. No composite leaderboard tuning.

### 6.5 Precision, metrics and promotion

For seed s form D_s as mean over seven paired randomized regime differences. Use pilot SD s_D from 40 independent seeds. For two-sided 5%, 80% power at a 2-tick difference choose N=max(100,ceil[(2.80 s_D/2)²]). Example only, s_D=10 gives 196, expected half-width 1.4. If N>400 or wall budget insufficient, stop before opening the holdout and report validation only. This powers a comparison to zero. The additional economic threshold below makes promotion harder.

Estimate mean D and percentile 95% interval from 10,000 whole-seed bootstrap resamples with fixed RNG 495001, keeping arms, regimes, delays, seats and overlapping labels together. Recompute ratios and tails each draw. Report paired SD and mean/SD when defined. For three secondaries use two-sided centered bootstrap p=(1+count(|D*−mean D|≥|mean D|))/10001 and Holm step-down at .05. Do not count replicas or individual fills as independent samples. Conditional inference covers frozen policies and declared mixture only.

Use `runner.BotResult` definitions. ES5 averages the lowest ceil(.05n) L. RMS is mean of per-episode square root of mean sampled q². Also report event maximum |q|, time integral q², terminal residual and stressed lots. Uptime is fraction of samples before final cancel with both sides live. Report one-sided time, fills, lots/s, submits+cancels+snapshot requests per second and per fill, rejects, peak-to-trough valid sampled equity drawdown including 0 and L, mark staleness/coverage, p50/p95/p99/max decision and full transport latency separately. No hidden mark substitution. J=mean L−.5 max(0,−ES5)−2 RMS²−.01 mean fills. Score assumptions are local.

**Gate twice**, on validation B then once on locked data. Proposed tolerances are engineering choices. Require all of the following.

1. Zero hard, gate, conservation, unexplained integrity, invalid model, replay or unscorable failures. No halts in healthy runs. Injected faults require expected responses.
2. Randomized paired mean ≥+2 ticks against S5H and lower 95% endpoint >0. Nominal mean difference ≥−2. Positive absolute means in both panels.
3. In each panel J≥S5H, ES5≥max(−200,S5H ES5−5), RMS≤min(3,S5H RMS+.25), uptime≥.50 and ≥90% of incumbent, executed lots ≥90% of incumbent. Decision p99≤1 ms on declared single-process host with checks enabled.
4. On the common tight matchup require mean absolute L>0 and win fraction no more than five percentage points below S5H on both validation and test. Use same four regimes, both seats, equal latency on validation seeds. Treat as a deployment guard only.

If validation fails, retain S5H and leave final splits closed. If locked results fail, publish and retire them. If an interval crosses zero call the result inconclusive. A negative upper endpoint contradicts the positive effect hypothesis. Even a pass supports only this deployment comparison. No claims of superior toxicity resilience without paired sweep evidence and preserved activity.
## 7. Work packages

Effort is a planning estimate for one implementer. Compute times are separate. Do not begin optional work on the submission branch under deadline pressure.

| Package | Depends on | Changes and tests | Exit or stop | Effort |
|---|---|---|---|---|
| W0 | None | Shorten report, check metadata, archive inputs under results/phase4/inputs, verify hashes and demo from clean clone | Reproducible baseline, unresolved organizer questions logged | 1–2 h |
| W1 | W0 | Add p4 config, manifest, split registry, strict artifact checks and stage guards. tests/test_p4_lock.py | Negative tests for edited code/config/input, duplicate cell, partial write, spent seed and overwrite | 2–3 h |
| W2 | W1 | Offline joins, sweep transform and count ledger. tests/test_p4_attribution.py and test_p4_flow.py | M1–M2 fixtures pass, no unmatched fills, unchanged legacy replay and no leakage | 3–5 h |
| W3 | W1 | Paired runner, statistics, schedules, opponents. tests/test_p4_stats.py and test_p4_matches.py | Constant differences give point intervals, arm reversal negates contrast, missing seats fail, identifiers never enter policies | 3–5 h |
| W4 | W2,W3 | Debug fault/load suite, pilot and validation. Write count, precision, latency and budget reports | Stop on safety, feasibility, time or validation failure. Export negative evidence | 2–3 h plus compute |
| W5 | W4 pass | Freeze manifest, one locked run, matched rehearsal and independent recomputation from rows | Exact score/row parity, decision according to §6, no reselection | 1–2 h plus compute |
| W6 | W0 and latest completed stage | Evidence export, defense notes, final clean Docker run and submission checks | No invented claims, links resolve, versions pinned, report within limit | 1–2 h |

**Time triage.** W0 and W6 take precedence even if no other stage fits. A compressed diagnostic release may run W1–W2 on debug/pilot seeds only. Keep it clearly exploratory. Do not shrink locked N after seeing results.

**Reliability suite.** Extend `tests/test_reference_matcher.py` rather than import another engine. Existing 25×400 random commands cover the basic differential path. Use normalized (time,priority,sequence,owner,cid,kind,side,price,qty,post_only) traces and a slow independent list-based FIFO oracle. Compare ordered fills, remaining quantities, reject reasons, book, cash, inventory and fees after each command. Sum inventory changes to zero and cash changes plus fees to zero. Conserve each order across filled, live and canceled lots. Replay shortest failing prefix, then delete chunks while preserving failure. Save minimized seed, commands, expected/actual and digest.

Target FIFO partial head then same-time cancel, ID reuse after IOC, self-cross after external partial, empty/one-sided book, minimum/maximum allowed prices, invalid sign/zero/bool/fraction, huge integer serialization and final cutoff ties. Verify local [protocol](../PROTOCOL.md) over any conflicting oracle. Run 1× and 10× with crowded levels, stale book, cancel ack before fill, last report lost, duplicate and conflicting private messages, stale snapshot generation, timeout, retry exhaustion, depleted tokens and restart with outstanding exposure. Require no double mutation, no speculative release, no new risk during recovery, identical replay and expected bounded halt for unrecoverable faults. Only change venue behavior on a minimized failing trace with an independent spec argument.

**Compute budget.** Core randomized plus nominal is 56N policy-episodes, 10,976 at N=196. Pilot and validation cost 40×7×2×4 and 80×7×2×5 respectively, plus tight validation 1,280 matches and diagnostic sweeps. Full locked competition is 8,640 matches. Time 100 solo and 100 paired debug runs with recording settings, benchmark both single worker and configured pool up to nine. Estimate wall seconds as 1.3×Σ(count / measured aggregate jobs per second) plus bootstrap/export. Example at 5 solo/s and 3 matches/s, locked core including 1,800 sweep episodes and 8,640 matches takes about two hours before extra structural tests. This is an assumption. Measure disk per row and reserve twice estimated space. Keep only compressed rows plus deterministic exemplar logs, not all event logs. Historical training wall entries for S5H/S6R/S7 span 937–1,210 s per replica under prior scheduling. The old full study took about four hours on M4. No new training in core.

### Optional research backlog with gates

All optional tests use training and pilot splits only, then new preregistered splits if promoted to a separate study. No additional tuning on the core validation gate.

| Question | Matched control and budget | Go criterion |
|---|---|---|
| Is fill prediction stale under rivalry? | Existing FillModel reliability by side/distance/depth/keep versus pooled probability. Refilling rule §4 versus b=0. Also match mean width and uptime using a static width offset selected on train | ≥2% relative Brier reduction on valid windows and positive paired L without activity breach |
| Is delayed protection useful? | Existing loss, zero loss with α fixed, normalized signed-volume widening of 0/.25/.5 ticks at full imbalance, public filter and logistic alternatives. Same probe tapes, three hyperparameter choices maximum per model | Better calibration plus narrower toxicity degradation at matched risk and volume. Otherwise publish diagnostics only |
| Do features or rival sampling help? | Fresh DDQN control, plus refill, plus loss inputs removed, plus short history of four decisions, and separately randomization only, opponent only and both. Run one contrast per diagnosed failure | ≥2 ticks paired pilot gain with no risk breach and same sign in ≥4/5 replica pairs before independent validation |
| Is shaping responsible? | Identical DDQN with raw, raw−2∫(q/Q)²dt, then existing additional −.01 messages. Compare γ=1 first, .99 separately | Require terminal economic and risk gain. No extra hidden toxicity reward |
| Are stronger controls necessary? | GLFT versus S4_tuned after hazard checks. Compare S5M, ridge and heuristic before any new short-horizon control | Drop if no gain in L or J, or p99 fails |

For optional DDQN use matched 5×2,000 episodes, identical market draws and optimizer seeds across arms, same 12-action legal catalogue and schedules, fixed final checkpoint and ensemble mean. Compare one-step versus forward-looking using same input access. Zeroing SIGNAL_FIELDS alone leaves signals in S4 child actions. Call this a direct-input ablation. For complete removal also neutralize child forecast/loss and derived recommendations in both train and inference, rebuild aliases and report the action-set change. For new history clear on epoch and session reset. Report every replica and separate seed-pair dispersion from frozen-ensemble uncertainty. Five replicas cannot establish precise generalization across retraining. A training-method claim requires independent ensemble repetitions.

Optimize expected absolute Σγ^elapsed r over markets and fixed opponent mixture. At eligible intervals r=Δvenue marked equity−λ_I∫(q/Q)²dt−λ_M messages. Carry last valid training mark, final value local_v2. Raw increments telescope to L, fees once. Discount γ^n across n skipped decisions changes the economic objective. No reward clipping or repeated markout charge. Assert idle=0, own quote movements cancel at flat close, fee signs, final adverse unwind, churn costs, gap intervals and no deferred end risk. No league unless a fixed mixture demonstrably cycles against archived checkpoints. Freeze opponents before training with disjoint checkpoint ancestry, sampling weights and hashes. No relative objective absent official scoring.

**Deferred algorithms.** If action instability is demonstrated, a masked PPO comparator uses π(a)=exp(logit_a)/Σ_legal exp(logit), zero outside legal representatives, H=−Σπ log π. With n eligible-gap intervals use δ=r+γ^n V_next−V, A=δ+(γλ)^n A_next, terminal continuation zero. Maximize mean min(ratio·A,clip(ratio,1−ε,1+ε)·A)+entropy weight·H with separate value loss. Store sampled legal alias, actual mask and old log probability before risk reconciliation. Fold recovery rewards into preceding transition, never train on fictitious decisions. SAC's continuous offsets collapse under rounding and cancel races. Recurrence needs incremental value beyond finite history, distributional RL needs a demonstrated tail objective. None currently warrants implementation.

**Acceleration gate.** Profile training with environment, observation, replay, gradient, hashing and scheduler times separated. Consider native acceleration only for a measured dominant hot loop (>50% wall time), ≥2× end-to-end speedup, event parity and no new deployment burden. Consider approximate pretraining only if exact environment exceeds 60% and compute limits replication. Conditional deterministic Poisson hazard gives Pr(no fill)=exp(−∫λdt), from multiplying (1−λdt) over infinitesimal intervals. Constant rate gives 1−exp(−λΔt) for at least one fill. Random intensity needs path averaging. Fit train-only piecewise hazards with depth, age, pending cancel and volatility, shared flow shocks for both sides and conditional price moves. Preserve latency, pending exposure, terminal settlement and masks. On fresh exact pilot require absolute fill and joint-fill rate errors ≤.02, holding-time and inventory CDF distances ≤.10, mean markout error ≤.2 ticks/lot and L difference ≤2 ticks in supported strata. Sparse cells fail qualification. Compare exact-only, half fast then half exact and equal-wall-clock exact controls. Require ≥2× speed at equivalent exact validation quality and no gate failures. Otherwise discard.

## 8. Deployment and submission

**Existing commands** from [Makefile](../../Makefile). Preserve `make run` as the one clearly designated sample execution command. Current demo uses untuned defaults. Document that distinction, and add a short frozen-bundle sample to the same entry only if clean end-to-end timing passes. Cold dependency acquisition may require network. Use the prebuilt container to demonstrate runtime offline.

```sh
time make run
make verify
make regression
make bench
make tournament-mock BUNDLE=results/phase3/selected_bundle.json
make docker-smoke
make docker-rl-smoke
```

**Proposed targets, currently unavailable.** Implement via Makefile and `python -m aegismm p4 <stage> --run <OUT>` with a dedicated Phase 4 config flag, frozen uv environment, optional rl group only for training. Each target reads existing immutable previous stages. Use fresh OUT directories. Smoke must never read study seeds.

```sh
make p4-smoke OUT=runs/p4-debug
make p4-prepare OUT=runs/p4-a
make p4-pilot OUT=runs/p4-a
make p4-validate OUT=runs/p4-a
# Only after validation passes
make p4-lock OUT=runs/p4-a
make p4-evaluate OUT=runs/p4-a
make p4-match OUT=runs/p4-a
make p4-report OUT=runs/p4-a
# Separate optional study only
make p4-train OUT=runs/p4-extension
```

Allow report from the latest completed stage including failed validation. Reserve matching seeds under the same lock with a separate one-use completion marker. Existing `make rl-train OUT=runs/new-p3` is historical training only. Never count `make phase3` as fresh evidence. Add `make p4-reproduce` to recompute all published statistics offline from frozen compressed rows and verify expected hashes without reopening markets. For a frozen image, document a single `docker run --rm --network none aegismm:smoke demo` after image build. Test actual champion via `make docker-rl-smoke BUNDLE=results/phase4/selected_bundle.json` only after publishing that exact artifact.

**Evidence contract.** Track `results/phase4/<study>/` manifest.json, lock.json when applicable, validation.json, episodes.csv.gz, attempts.csv.gz, fills.csv.gz, matches.csv.gz, summary.json, gates.json, timings.json, SHA256SUMS and example replay references. Rows carry schema, study, split, cell, regime, seed, policy hash, seat, scenario and units. Add time, role, class, decision/order/fill IDs, fee, validity flags and horizon coverage where relevant. Export deterministic first seed per regime plus worst drawdown case with selection rule. Report attempted and completed counts, exclusions and reason codes. Do not ship privileged data in runtime image.

Add `docs/PHASE_4_REPORT.md`, source notes, decisions and AI audit entries. Extend existing read-only inspector via generated phase4/index.json with schema, source hashes, row filters, units and intervals per chart. Show paired wealth and downside, sweep with volume and uptime, class edge and coverage, rival payoff matrix with W/T/L, optional ablation rows only if run, and one decision timeline separating delivered information from later diagnostics. Missing evidence renders unavailable. Recompute every chart aggregate in Python and compare to exports in CI. No browser-side statistical recomputation.

**Release checklist**

1. Retain [CI jobs](../../.github/workflows/ci.yml), add smoke, pin action revisions and toolchain, check dependency locks, tests with and without Torch, manifest tampering, legacy bundles, frontend schema, reproducible build and demo runtime <180 s. Verify no reliance on ignored runs or cached artifacts. Record cold and warm times separately.
2. PDF forbids lookup tables. `agent/fillmodel.py` stores empirical exposure counts and calculates shrunken probabilities. Document how it learns and generalizes, inspect every deployed child and ask the coordinator how the rule applies. Do not assume an exemption for fitted counts. If unresolved, use an explicitly verified count-free analytical path such as S2_fee after inspecting its serialized payload and behavior, or S2 with compatible venue settings. Do not relabel challenger results as fallback performance.
3. Rewrite SUBMISSION.md to ≤750 words including header as buffer. Keep eight required sections in order covering problem, stepwise use case and trade-offs, UI, architecture/math, invariants/concurrency/edge cases, empirical setup and benchmarks, scalability at 10×, AI assistance. List Claude tools already recorded and OpenAI Codex/GPT-6 planning assistance. Include a concrete AI error, diagnosis, correction and regression, e.g. ignored S4 tuning input. Acknowledge upstream inspiration, license and clean-room scope. Preserve failures.
4. Header requires problem number/title, full name, institution and roll, accessible GitHub URL, exact 7–40 character SHA. A commit cannot practically contain its own hash. Confirm report convention before freezing, e.g. approved code SHA in report plus exact final submission SHA to coordinator. Never fake a SHA. Verify reviewer access, checkout that SHA into a fresh directory, run sample and confirm coordinator receipt before cutoff. No post-cutoff commits or pushes.
5. Prepare a live explanation of the subtick fixture, late cancel, missing final fill, leakage test, S4 versus S5H risk difference, paired uncertainty and negative randomized result. Demonstrate a tighter limit through configuration and tests only with a compatible policy.

## 9. Decision log and unresolved dependencies

| Decision | Basis and reconsideration trigger |
|---|---|
| Keep S5H unless every gate passes | Existing promotion and no decisive randomized result. Eligibility or incompatible protocol overrides local ranking |
| Test frozen S6R first | Near tie on validation and artifacts available. Fresh failure ends this hypothesis, no substitution of S7 |
| Equal-weight seven regimes, absolute L, 2-tick target and local gate tolerances | Predeclared engineering choices. Replace only in a new study when official scoring or economics arrive |
| Synthetic labels offline only | Agent cannot observe hidden value or identity. A public equivalent requires a documented feed and timing tests |
| One-lot passive quotes and existing controls | No local evidence supports additional size or continuous control. Revisit after lot rules and quantity calibration |
| No wholesale code reuse | Different market mechanisms, licensing and reproducibility gaps. Revisit missing sources only at a verifiable revision |
| No immediate UI rewrite, native port or new optimizer | Existing execution and visualization are adequate. Require measured failure and matched gains |
| Calendar, identity, report hash and fitted-count interpretation unresolved | Coordinator confirmation required for release. These do not block local diagnostics |

### Implementation priority

| Priority | Deliverable | Ship condition |
|---|---|---|
| P0 | Submission and artifact integrity, clean demo, fault regressions | Mandatory before freeze |
| P1 | Offline attribution, fixed-rate toxicity and fresh validation | Reconciled, causal, reproducible |
| P2 | Locked S6R comparison and balanced rivalry | Time and validation gates pass |
| P3 | Optional competition or analytical study | Specific measured weakness, separate study |

### Defer until the official tournament specification arrives

* Official adapter, SDK, transport, session authentication, heartbeat, restart and packaging. Keep `adapters/official.py` isolated. [Tournament mock](../tournament.md) is local only.
* Market mechanism, price-time priority, multi-instrument scope, tick/lot conversion, price bands, order types, TIF, post-only, cancel/replace, self-trade and size semantics. RFQ or auction requires a new acceptance model.
* Obtain actual book, trade, submit, rejection, partial fill, cancel race, snapshot, sequence gap, reconnect and close message examples. Verify identity, units, clocks, sequence ordering and watermarks against [PROTOCOL](../PROTOCOL.md). Disable unsupported predictors and block live risk where authoritative recovery is impossible.
* Confirm hard position, credit, fee/rebate, rate and deadline limits. Stress incompatible settings as explicit rejection tests. For economic sensitivity use separately versioned, compatible analytical configurations at Q=5/10 and maker fee −5/0/10/40 subticks where supported. Never bypass a frozen bundle check.
* Official score, close treatment, leaderboard aggregation, tie rules, live-final duration, reset policy and post-submission change permissions. Implement a versioned scorer alongside local_v2 only after an official scored example reproduces exactly. Rehearse sandbox serialization, latency, recovery and settlement before claiming integration.
