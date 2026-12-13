# PHASE LAST — Objective-Conditioned Policy Selection for AegisMM

**Research handoff to Astra | Yubi Engineering Campus Challenge, Problem 3**

**Purpose:** Develop the mathematical specification, experimental design, release rules and implementation plan for a final objective-aware policy selector. This is a research and engineering brief, not authorization to train another model or silently change the submitted policy.

Repository: https://github.com/Alphanj6770/Adversarial-Market-Making-Agent

Deadline: Sunday, 13 December 2026, 17:00 IST. The assignment requires one frozen Git SHA, reproducible execution within three minutes, pinned dependencies, invariant tests, generalization, and an 800-word maximum SUBMISSION.md. Check the actual remaining time and current repository state before proposing execution.

## 1. Motivation and central question

The official brief asks for profitable quoting resilient to adverse selection and toxic flow and announces a head-to-head bonus tournament. It does **not** specify the venue contract, objective, fees, inventory limits, treatment of terminal inventory, frequency of scoring, or whether policy selection after the deadline is allowed. No tournament bonus marks are specified.

AegisMM currently deploys S5H because challengers failed predeclared promotion gates that combine economic improvements with inventory and downside constraints. That is reasonable for the local research objective. It does not establish that S5H maximizes an unknown tournament objective.

**Central research question:** Can a frozen, safety-certified catalog of existing policies, together with a general objective-conditioned selector, produce a more defensible tournament submission than an unconditional choice of S5H, without overfitting, changing historical protocols, or introducing a new release risk?

The desired system should distinguish:

1. Hard system invariants and official constraints that no policy can override.
2. Optional economic preferences (risk aversion, Sharpe, drawdown, expected shortfall, etc.).
3. An explicit organizer-provided scoring function, if and when available.
4. A robust default when the scoring function is unknown.

The selector is a pre-session deployment decision, not a new RL agent or online strategy switch. Freeze code, artifacts, config options, and selection methodology before the cutoff. Do not assume that selecting a mode after the cutoff is allowed. Ask the coordinator; absent permission, submit a single default and treat alternative modes as research evidence only.

## 2. Grounding in existing evidence

Astra must inspect the current Git tree, actual release artifacts, CI, and reports. The following are observations from the previously inspected Phase 4 report, not fresh validation. Do not infer Sharpe or Sortino from mean P&L alone.

| Policy | Mean competitive P&L (ticks) | P&L rank | Match points (fraction) | Points rank |
|---|---:|---:|---:|---:|
| p4 / c4_quantile | 113.5462 | 1 | 0.56458 | 2 |
| s4_tuned | 102.2423 | 2 | 0.46510 | 6 |
| s7 | 101.0139 | 3 | 0.48411 | 4 |
| s6r | 100.1035 | 4 | 0.47682 | 5 |
| s5h | 97.0484 | 5 | 0.43333 | 9 |
| s2_fee | 74.8346 | 6 | 0.46224 | 7 |
| improver | 66.8401 | 7 | 0.62500 | 1 |
| tight | 28.6669 | 8 | 0.54427 | 3 |
| refill | 24.5456 | 9 | 0.44453 | 8 |

Source: `results/phase4/main/report.json`, `competition.ranking`. Verify the mapping between `p4` and the actual quantile artifact. These rankings use the report's opponent pool, which excludes each policy's own self-play in its aggregate. This creates unequal opponent sets across policies; recompute apples-to-apples rankings before relying on them. An opponent baseline is not automatically an eligible deployment policy.

Other evidence to reconcile:

- Phase 3: S5H vs earlier S4 +6.8 ticks [4.8, 8.8] on 1,000 locked test episodes, with lower RMS inventory and better ES5.
- Phase 4: c4_quantile randomized-market mean 101.4 vs S5H 94.0; ES5 -39.2 vs -26.9; RMS 1.90 vs 1.76. Its profit improvement did not pass the predeclared tail gate. S4_tuned mean 104.1 in the same panel, with ES5 -45.8 and RMS 2.51. Do not conflate solo and competitive metrics.
- CHECK 4: quantile +19.0 ticks [15.8, 22.0] in matches, but RMS +0.39 lots vs allowed +0.25; inventory handoff M +11.3 [8.7, 13.9], but solo-stress ES5 difference -7.5 vs allowed -5. No promotion and confirmation seeds remained closed. Verify exact panel and CI definitions in the current report.
- The optional SessionGuard stress study, if present on the current branch, did not demonstrate an economic benefit. It documented a terminal drain reduce-only overlap in the default engine (hard position cap still held). Do not claim strict reduce-only for that path without a verified fix. Review current source and regression tests; a fix changing valid policy actions invalidates the assumption of behavioral parity and may require revalidation.
- `OfficialAdapter` was deliberately unimplemented in the inspected source because the official contract was absent.
- A fitted, bucketed fill estimator is not a hardcoded answer table, but the assignment prohibits lookup tables. Explain the estimator and obtain clarification if necessary. Never implement objective-to-policy selection as a disguised hardcoded solution to hidden evaluation inputs.

### Files to read (discover moved files rather than assuming paths)

- `README.md`, `SUBMISSION.md`, `Makefile`, `Dockerfile`, `pyproject.toml`, `uv.lock`, CI workflow.
- `docs/MATH.md`, `docs/tournament.md`, `docs/PHASE_4_REPORT.md`, `docs/PHASE_4_EXPERIMENTS.md`, `docs/PHASE_4_LIMITATIONS.md`, `docs/PHASE_4_MATH_AUDIT.md`, `docs/CHECK4_PROTOCOL.md`, `docs/STRESS.md` (if present).
- CHECK 1–4 reports / audits (possibly under `docs/design-history/`), evidence manifests, seed registries and lock files.
- `src/aegismm/agent/{catalog,bundle,selector,risk,engine,orders,ledger,fillmodel}.py`; `src/aegismm/adapters/`.
- `src/aegismm/evaluation/{scoring,metrics,match,p4_stats,p4_report,p4_select,submission,check4_stats,check4_rows}.py` and their tests.
- `results/phase3/`, `results/phase4/main/` (especially `evaluate/match.csv.gz`, `validate_a/`, `validate_b/`, `report.json`), `results/check3/`, `results/check4/`, and stress evidence where available. Check provenance, hashes and whether each row set is actually tracked or materialized. Do not reconstruct unavailable raw rows from summaries.

## 3. Mathematical research required from Astra

### 3.1 Exact score definitions and objective semantics

Let policy π produce terminal liquidation P&L X in integer subticks, with a consistent conversion to ticks. In the local scorer X is terminal liquidated/stress-valued wealth minus initial cash. Official scoring may differ. Distinguish cash P&L, mark-to-market wealth, realized P&L, liquidation costs and residual positions.

Define and derive estimators for the following, including units, interpretation and edge cases:

- Mean P&L μ = E[X]; expected total P&L for comparable horizons. If official aggregate is a sum across heterogeneous sessions, use the official aggregation rather than averaging arbitrary per-session numbers.
- Episode Sharpe S = E[R-r_f]/SD(R-r_f), with R a comparable session return or P&L when capital/horizon are fixed and the zero benchmark is explicit. Use sample SD and report count. Do not annualize synthetic episodes; do not confuse Sharpe with t-statistic or mean/standard error. If capital varies, normalize consistently.
- Time-series Sharpe on fixed-clock returns derived from a causal marked-equity series, using a defined marking and capital convention. Explain serial correlation, non-synchronous marks, and why event-time increments cannot automatically be treated as equal-duration returns. Only use a time-series Sharpe objective if the required trajectories exist and are reliable. Research HAC or block-bootstrap uncertainty; do not invent official sampling rules.
- Sortino = (E[R]-τ)/sqrt(E[min(R-τ,0)^2]), with explicit target τ and denominator including all observations, not only losing ones.
- Lower-tail expected shortfall ES_α as (1/α) times integral of the quantile function from 0 to α. For sorted equal-weight samples, derive fractional boundary weighting when αn is not integer. Keep this consistent with any legacy ES convention; do not rewrite old evidence. Larger ES (less negative) is better.
- Maximum drawdown max_t(max_{u≤t} W_u-W_t), and normalized drawdown if official scoring uses it. Include initial wealth, actual terminal treatment, and chronological ordering. Report mean MDD and worst-case MDD separately.
- RMS inventory sqrt((1/T) ∫q(t)^2 dt), event-time integration, and peak reachable inventory. Distinguish actual filled position, outstanding executable exposure, sampled RMS, and terminal residual.
- Expected points / win probability under the official tie convention; local proxy: P(X_π>X_opponent)+0.5P(tie). Separately derive mean margin E[X_π-X_opponent], rank utility, top-k probability and tournament aggregation. A larger mean margin need not imply a larger probability of winning.
- Opportunity cost and regret under uncertain opponent mixtures or scoring rules; do not equate this with the existing restricted empirical game's Nash regret without a definition.

For zero variance/downside deviation, missing trajectories, no trades, nonfinite values, too few independent seeds, incomplete panels, or unscorable episodes: return typed status and an explicit reason. Never turn invalid metrics into +infinity or select an invalid policy via a silent default. A genuinely constant profitable policy is mathematically special, not evidence of infinite reliable Sharpe.

### 3.2 Safety feasibility before optimization

Let Π be the set of audited, deployable, frozen policies; define Π_safe only after passing all mandatory hard checks under the same engine and applicable venue rules. At minimum:

- Position interval: [-Q,Q] contains [q-U_a, q+U_b] for all executable sent/live/cancel-pending orders.
- New buy/sell quantities are bounded by max(0,Q-q-U_b) and max(0,Q+q-U_a).
- Cash/credit reservations, fee arithmetic, message budgets, no self-trades, no duplicate booking, causal observations, valid order transitions, correct snapshot reconciliation, no unaccounted terminal positions under the declared contract.
- Complete, finite evidence; validated bundle hashes; deterministic deployment/replay; no hidden market state or opponent-only information.
- Any known drain overlap or risk exception must be stated precisely and either repaired and validated or excluded from unsupported claims. Never let a weighted score compensate for a mandatory failure.

Distinguish hard constraints from *historical promotion limits*. A failed 0.25-lot RMS improvement gate or 5-tick ES preference is not necessarily a violation of the venue's hard position bound. But a challenger that failed a historical release criterion is not thereby certified for a new default. Define an independent, prospectively specified eligibility protocol for objective modes; retain historical verdicts verbatim. If a limit is official or a genuine non-negotiable risk requirement, keep it hard across every mode. Do not relax safety to promote a profitable policy.

### 3.3 Multi-objective selection

Build a metric vector with consistent orientation (higher is better):

v(π) = (mean P&L, Sharpe, Sortino, ES5, -MDD, match points, -RMS inventory, -regret).

Derive Pareto dominance: π dominates ρ iff v_j(π) ≥ v_j(ρ) for every selected valid metric and strict inequality for at least one. Discuss sampling uncertainty, near ties, and how adding metrics can inflate the apparent frontier. Do not remove candidates merely because their point estimate is slightly dominated without considering uncertainty.

For an organizer-specified linear preference, derive J_w(π) = Σ_j w_j z_j(π), w_j ≥ 0, Σw_j=1. Use dimensionless metrics with **fixed scales** derived from development-only baselines or prospectively specified economic units. State how to handle zero scale and clipping. Candidate-set-dependent min-max normalization can alter choices when candidates are added; analyze this, and avoid recomputing scales on confirmation data. A weighted sum may miss nonconvex portions of a Pareto frontier; compare ε-constraint and lexicographic methods. If official scoring is nonlinear, evaluate its actual formula and aggregation directly, not an invented weighted surrogate.

### 3.4 Robust default for an unknown objective

Define a finite, defensible family of plausible objective profiles K (P&L, Sharpe, points, downside-aware, composite). Fix K and scales before fresh validation. Let J_k be normalized score for profile k:

R_k(π) = max_{ρ∈Π_safe} J_k(ρ) - J_k(π).

π_robust = argmin_{π∈Π_safe} max_{k∈K} R_k(π).

Investigate worst-case regret across market regimes and opponent distributions, not just objective weights. Compare with maximin utility, regret quantiles, and a lower-confidence-bound selection. Explain conservative tie breaking (prefer previously certified default or simpler policy when meaningful differences are unresolved). Do not treat all profiles as equally likely unless explicitly identified as an assumption. Sensitivity to objective set, normalization, regime weights and opponent pool must be reported. A robust choice is not automatically S5H or c4_quantile.

If objective weights are genuinely unknown and the deadline prevents valid selection, keep S5H as the default, explicitly limit claims, and provide the retrospective frontier as evidence only.

### 3.5 Game theory and competitive score uncertainty

For a shared opponent set Ω and a regime distribution, construct a payoff matrix A_ij = E[X_i|opponent j] and a separate points matrix B_ij = E[win points|opponent j]. Preserve seat symmetry, regime weights and comparable seed panels. Compare expected score against a fixed mixture p, worst-opponent score, and distributionally robust optimization over a predeclared ambiguity set of mixtures. Include self-play uniformly or use a separate fixed external opponent pool; don't exclude a different rival for every row and call them identical comparisons.

If proposing mixed strategies, derive a finite zero-sum maximin LP for an appropriate relative payoff and explain why absolute-P&L market-making is generally not a zero-sum game. Do not claim a universal Nash equilibrium from a restricted local payoff matrix. Randomizing policy between sessions requires organizer permission and explicit seed reproducibility; no random switching within sessions in this phase.

## 4. Experimental protocol (no retraining by default)

### Stage A — provenance and evidence audit

Record Git SHA, clean/dirty state, bundle hashes, engine/config/scorer version, all source data hashes, and existing seed claims. Inventory row schemas, horizons, roles, policy IDs, regimes and actual deployment pathways. Run existing release smoke checks. Never modify historical evidence, spent-seed registries or frozen bundles. Distinguish research candidates, baselines used only as opponents, and deployable policies.

### Stage B — retrospective metric analysis

Use existing episode-level rows to compute the metrics above for S5H, S4_tuned, c4_quantile, S6R, other genuinely deployable frozen policies and any handoffs that can be loaded safely. Report unsupported metrics as unavailable. Preserve separate solo/competition panels, event timing and official vs proxy score semantics. Do not pool across different fees, horizon, market regimes or engine versions without explicit normalization and rationale.

Require complete paired panels, exact row identity, expected seed × regime × seat × opponent counts, no duplicates, no hidden drop of failures, and consistent event and artifact digests. An invalid or unscorable row blocks the comparison or candidate eligibility according to a prospectively specified rule. Do not cherry-pick only successful matches.

Historical validation/test panels have already been inspected. Any use now for policy selection is retrospective/development use only; it cannot be called an untouched final test. Check the current seed registry before reserving any new seed IDs. Do not automatically reuse CHECK 3/4 confirmation ranges just because they were previously closed.

### Stage C — freeze the new objective-selection protocol

Before fresh data are opened, record candidate IDs/hashes, allowed objectives, metric estimators, normalization anchors, opponent and regime weights, hard gates, practical economic constraints, confidence levels, tie-break rules, task budget, new unique seed panels, and selection/fallback rules. Save a versioned machine-readable protocol and manifest. Fix which policy is selected for each mode using development data. Freeze the robust default candidate or its development-only selection rule.

### Stage D — fresh confirmation, only if time permits

Evaluate the fixed objective winners against S5H and shared held-out opponents under fresh, independently claimed seeds. Use paired common exogenous randomness, both seats, regime variation, and actual delivered observation constraints. Do not assume identical endogenous fills across policies. Reserve time for verification, CI and submission before the cutoff.

- Resample independent market seeds as clusters; keep seat/opponent/regime siblings together where they share randomness. For stratification, preserve the declared deployment mixture.
- Recompute nonlinear ratios (Sharpe, Sortino, ES) inside each bootstrap replicate, not by averaging per-episode ratios. Report effective independent sample size, confidence intervals, downside counts and tail sample adequacy.
- Compare paired objective differences; define an economically meaningful improvement threshold and uncertainty rule before the data. If multiple modes are claimed superior, control multiplicity (e.g., Holm-adjusted tests or simultaneous bootstrap intervals) or label exploratory results accordingly.
- Evaluate all required hard gates on every row; no missing rows, no partial pass, no optional opponent filtering. Report tail performance even in profit mode.
- Do not reselect on confirmation. If a candidate fails or is inconclusive, fall back to the previously certified policy for that mode or mark mode unavailable, using the predefined rule. Do not open more test panels until the result looks good.

Astra should propose a minimal time-bounded experiment after measuring actual throughput. If the full panel cannot be completed, use only a predeclared reduced protocol chosen before opening seeds, or omit confirmation entirely and keep alternative modes research-only. Never substitute a tiny noisy smoke run for evidence of superiority. No new RL training unless explicitly approved after considering the deadline; it is not part of this phase.

## 5. Implementation specification for Claude / Codex after Astra's review

Prefer a small additive module integrated with existing catalog, bundle and CLI APIs. Verify exact names and conventions before writing code. Avoid rewriting the exchange, reward, or RL training pipeline. Proposed components (not mandatory file names):

- `evaluation/objectives.py`: typed metric results, estimators, panel aggregation, direction and units, provenance.
- `evaluation/objective_selection.py`: Pareto frontier, weighted scores, minimax regret, deterministic ties, eligibility and result audit.
- `configs/objectives.toml`: versioned metric definitions, declared preferences and frozen normalization; no hidden score-dependent hacks.
- `results/objectives/`: evidence manifest, metric table, Pareto and sensitivity reports, eligibility status, per-mode selections and confidence intervals; compact reproducible evidence with no large duplicate model files.
- CLI / existing Makefile integration: `make run` remains the certified one-command route. Illustrative optional commands: `make run OBJECTIVE=pnl`, `... OBJECTIVE=sharpe`, `... OBJECTIVE=points`, `... OBJECTIVE=robust`; only ship as deployment modes if verified and allowed. Otherwise expose `objective-report` as offline analysis only.

Possible mode contract:

| Mode | Objective | Initial candidate hypothesis, not a decision |
|---|---|---|
| balanced | Existing risk-aware utility | S5H |
| pnl | Mean net liquidation P&L | c4_quantile / S4_tuned; shared-panel comparison needed |
| sharpe | Explicitly defined Sharpe | Unknown |
| sortino | Explicitly defined Sortino | Unknown |
| points | Expected match points | Improver leads historical ranking; verify deployability and common-opponent results |
| tail | Maximize ES5 under minimum activity/profit constraints | Unknown |
| regret | Minimize opponent-relative regret | Quantile candidate suggested by historical game only |
| robust | Minimize regret across plausible objectives | Unknown |
| custom | Versioned, validated official formula | Only once official contract is supplied and configuration is permitted |

Fail closed on unknown modes, missing artifacts, changed hashes, unvalidated selectors, invalid weights, unavailable objectives, or unsupported venue assumptions. Make fallback explicit and observable; never silently substitute an analytical policy for a claimed learned policy. The chosen policy is logged before the session, with objective spec, bundle hash and eligibility evidence. Do not permit arbitrary code execution through a custom scoring string; use validated declarative definitions or a versioned explicit scorer. Preserve the independent RiskGate for every mode. Package only required deployment artifacts, not the training environment.

### Required tests and release gates

- Hand-calculated means, sample SD, Sharpe, Sortino, fractional ES, drawdown, points and regret fixtures; zero-variance and missing-data cases.
- Pareto examples with dominance, ties, incomparable policies; weight normalization, units, ordering invariance, deterministic ties, zero scales, nonlinear objectives.
- Common opponent pool test; mismatched seats/regimes, duplicate/missing rows, invalid evidence, seed leakage and cluster-bootstrap checks.
- Unsafe policy with arbitrarily high P&L must never be selectable; hard limits unchanged across all modes; test artifact hash mismatch, unknown mode, nonfinite scores and missing bundle.
- Default path must replay prior valid behavior unless a documented repair requires revalidation. Selected mode must use the exact logged artifact, and pure-Python deployment must not import PyTorch unexpectedly.
- Run targeted tests, full existing CI as time permits, and exact cold `make run` / Docker path with the 180-second wall-clock cap. Verify offline execution and output provenance. Preserve reproducibility and default command on fresh checkout.
- Audit SUBMISSION.md: fill candidate name and roll number, exact intended frozen hash convention (the commit cannot literally contain its own hash), <=800 words with margin, accurate test counts, AI audit, clear limitations, no claim of official tournament compatibility without protocol.

## 6. Expected Astra deliverable

Write `PHASE_LAST_RESEARCH.md` as an implementation-ready mathematical and empirical design. Include:

1. Current-source audit and precise evidence table: what is measured, what is missing, what is historical and what is fresh.
2. Detailed derivations for all candidate objectives, metric estimators and uncertainty methods, including numerical toy counterexamples showing why expected P&L, Sharpe, ES and points can disagree.
3. A principled definition of hard feasibility vs soft risk preferences; adjudicate the existing promotion limits and known drain issue without retroactively changing old verdicts.
4. Concrete multi-objective, robust-regret and game-theoretic selector specification, with comparison of alternatives, assumptions, complexity and deterministic tie-breaks.
5. A minimal experiment matrix and seed protocol with exact row counts, expected artifact schemas, confidence/promotion rules and compute budget. Base timing on measured local throughput; identify which studies can be omitted without misrepresenting evidence.
6. Repo-specific file-by-file implementation plan, CLI/config/API contract, pseudocode, tests, risks and expected acceptance criteria. Do not hallucinate current symbols or available rows; inspect source.
7. Final deployment decision tree: scoring known / unknown, rule permits switching / forbids switching, confirmation succeeds / fails / cannot finish. Make clear which modes are release-ready vs research-only.
8. A concise suggested SUBMISSION.md revision and interview explanation, with honest results and no unsupported performance claims. Keep the full report within the assignment limit.

**Priorities in order:** mandatory compliance and frozen working default; correctness and safety; meaningful objective selection from existing evidence; fresh validation if time allows; optional reporting/visualization last. Do not sacrifice a complete passing release to implement this phase. If the new selector cannot be certified, retain the existing default and submit the analysis separately in the same frozen repository only if it is accurate and does not imply unsupported deployment capability.

## 7. Prompt to Astra

> Read this brief, the assignment PDF, and the current AegisMM repository in full wherever needed. Treat the historical figures as pointers to verify, not as final selection evidence. Expand every mathematical topic rigorously and derive a statistically defensible objective-conditioned selection protocol. Identify any flawed assumptions in this brief, especially Sharpe semantics, unequal opponent pools, soft versus hard risk limits, normalization, multi-objective uncertainty and the unknown official score. Inspect exact source paths and saved rows. Do not propose new RL training or change the historical promotion verdicts. Produce PHASE_LAST_RESEARCH.md with an actionable minimal implementation plan for Claude and a review checklist for Codex. Measure or conservatively bound the time budget, protect the known working submission, and clearly distinguish research hypotheses, retrospective analysis, fresh confirmation, and certified deployment. If organizer rules or missing data block a claim, say so. The outcome should be a general scoring-rule-aware decision framework, not a hardcoded answer table or a last-minute gamble on the leaderboard.
