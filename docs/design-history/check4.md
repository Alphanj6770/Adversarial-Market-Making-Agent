# CHECK 4 — Final five-hour competitive selection study

**Purpose:** Make the strongest defensible choice of submitted market-making agent when the official tournament scoring, protocol and opponents are unknown. This is a single bounded research study, not another architecture rewrite. Give this document to Astra to check the protocol and produce a short frozen execution plan; then give the approved protocol to Claude to implement and run. Codex may independently review the selection, safety and deployment paths. Do not spend the deadline on generating another long plan.

**Starting point:** public `main` = `7ccddba7c3f3c7bd3810c2bd9f7e4b22be838bd2` at review; CHECK 3 results were supplied separately and describe uncommitted work. Verify actual local HEAD and working tree before doing anything. The time budget is the user's stated five hours, not an independently verified deadline. Stop new experiments at least 60 minutes before the actual cutoff (earlier if submission logistics require it).

**Sources:** [Phase 4 report](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/7ccddba7c3f3c7bd3810c2bd9f7e4b22be838bd2/docs/PHASE_4_REPORT.md), [CHECK 2 results](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/7ccddba7c3f3c7bd3810c2bd9f7e4b22be838bd2/CHECK2_RESULTS.md), uploaded `CHECK3_RESULTS.md` (especially lines 3–49, 65–112), and original `check3.md`. All quoted performance is historical synthetic evidence; new values below are proposed protocol constants, not measured gains. No official Yubi scoring rule is assumed. No guarantee of tournament superiority.

## 0. Executive instruction — do not optimize the wrong problem

The last three investigations already established substantial infrastructure and quantitative depth. The remaining question is **which fixed policy to deploy**, not how many algorithms we can implement. The best use of five hours is to compare the existing strongest bundles under a broad, predeclared tournament-oriented objective, with at most two tightly scoped new candidates. Keep S5H as the incumbent unless a new policy passes a fresh, prospectively specified gate.

Do not launch another full RL training campaign, PPO/SAC experiment, large architecture search, self-play population, full queue-model rewrite or multi-lot strategy. Phase 4 used 82,000 episodes and 17.4 aggregate process-hours; the training bottleneck is the simulator. A new trained network is not required to answer the immediate selection question. The one-tick CHECK 3 modifications have already failed their gate. Do not retune them on those same seeds or reopen Phase 4's protected final panels.

This study asks a **new competitive selection question**, not a rerun of the failed Phase 4 promotion test. Phase 4's conclusions and CHECK 3's rejection remain true under their protocols. A new competitive study can evaluate c4 again because the tournament goal is now explicitly multi-objective; it cannot erase the old solo downside finding or waive the same safety and tail constraints to make c4 pass. If no policy passes, keeping S5H is a valid result.

## 1. Diagnosis from evidence already available

### 1.1 What matters

| Evidence | S5H | c4_quantile | S4_tuned | Interpretation |
|---|---:|---:|---:|---|
| Phase 4 randomized solo mean | 94.0 | 101.4 | 104.1 | c4 increases profit, mathematical parent highest mean |
| Phase 4 randomized solo ES5 | -26.9 | -39.2 | -45.8 | c4 failed the -5 tick tail tolerance; parent worse |
| Phase 4 randomized solo RMS | 1.76 | 1.90 | 2.51 | c4 within historical +0.25 RMS allowance; parent not |
| Phase 4 competitive mean | 97.0 | 113.5 | 102.2 | c4 first by competitive profit |
| Phase 4 competitive points | .433 | .565 | .465 | c4 substantially stronger against that panel |
| CHECK 3 core competitive mean | 100.9 | 118.7 | 110.8 | c4 again first among comparable candidates |
| CHECK 3 core competitive margin | 57.1 | 78.3 | 71.2 | c4 stronger relative profit |
| CHECK 3 core competitive points | .593 | .631 | .609 | c4 again ahead |
| CHECK 3 weak-market points | .494 | .537 | .515 | c4 stronger on thin/queue-pressure aggregate |
| CHECK 3 core competitive ES5 | -45.7 | -35.1 | -60.0 | c4 also has better competitive tail on this panel |

These panels are not interchangeable. In particular, competitive ES5 and solo ES5 are different distributions; a better competitive tail does not invalidate the failed Phase 4 solo tail gate. CHECK 3 is now development evidence, not a holdout for any new decision. The evidence strongly motivates **testing the unchanged c4 bundle first**, and not treating it as a newly trained policy or a validated replacement.

### 1.2 What CHECK 3 ruled out, and what it did not

`retain_v1` improved weak-market profit by +2.46 ticks [0.65, 4.32] versus its S4_tuned parent, but weak points changed by -0.002 [-0.029, 0.027]. It kept some orders and saved messages, yet volume barely improved (183 to 185 lots in the cited queue-pressure matches). `step_v1` changed only 0.1% of decisions and lost weak-market mean profit (-0.62 ticks). Both inherited a parent approximately +0.98 RMS inventory above S5H, versus the +0.25 tolerance. Neither is eligible under its frozen protocol. Do not rescue them by changing the old gate.

The failure of these local rules does not test the full action-conditioned queue economics in CHECK 3. But that broader optimizer is not the highest-priority implementation today: we already have a much stronger c4 challenger without needing new training.

### 1.3 Mechanism worth targeting

CHECK 2 found c4's worst randomized solo episodes had peak inventory 4.4 versus 4.6 in other episodes, RMS 1.78 versus 1.91, fundamental edge -0.6 versus +81.1 and revaluation -35.7 versus +29.7. This is observational evidence, not causality. A static smaller inventory limit is poorly motivated. Thin markets are a better target: c4 lost -11.6 [-21.2, -2.0] versus S5H there, while trending markets favored c4 by +44.0 [31.5, 56.2]. The two new candidates should target **liquidity stress and risk-increasing exposure**, not indiscriminately reduce trading activity.

## 2. Time budget and stopping rules

Times are maximum elapsed allocations, not predictions of runtime. Let `T_cutoff` be the actual deadline. Set a hard experiment stop at `T_cutoff - 60min`. If the available time shrinks, drop optional candidates or reduce the preregistered panel *before opening any evaluation seed*, rather than weaken a gate or truncate a panel after observing results.

| Elapsed | Work | Required output |
|---|---|---|
| 0–25 min | Freeze local baseline, archive CHECK 3, Astra sanity-check; inspect bundle/engine contracts, benchmark 20–40 debug episodes | protocol + hashes + time estimate |
| 25–75 min | Implement small evaluator using existing runner; optional one or two guards only if safe and deployable; synthetic tests | smoke results; exact candidate list frozen |
| 75–135 min | Development panel and mechanism diagnosis; select one challenger | complete rows, objective scores and deterministic selection |
| 135–210 min | Single fresh locked confirmation on the chosen challenger vs incumbent; safety, stress and paired statistics | pass/fail, complete evidence |
| 210–240 min | Package only if passed; independent regression and actual cold-run timing | final decision, executable bundle, archive |
| 240–300 min | Protected deadline buffer, review and submit | frozen validated agent, no additional research |

CHECK 3 reports 9,760 episodes and 584 s for simulation plus statistics (roughly 16.7 episodes/sec aggregate, on its machine and workload). This is encouraging, **not a runtime promise**. Measure current workload, especially two-RL-agent matches, slower latency and stress. Target at most 8–12k development and 10–20k confirmation episodes if measured throughput permits. Estimate conservative wall time with 2x overhead on a representative smoke batch. Never open confirmation if the entire panel cannot finish before the hard experiment stop. If an experiment is interrupted, retain its claim and mark it incomplete; never use partial results to promote.

## 3. Candidate slate: make the simplest strong comparison first

### Required, existing policies (no training)

| ID | Artifact | Role |
|---|---|---|
| H | `results/phase3/selected_bundle.json` | S5H incumbent; untouched fallback |
| C | `results/phase4/main/bundles/c4_quantile.json` | unchanged competitive challenger |
| A | `results/phase3/s4_tuned_bundle.json` | analytical comparator; optionally selectable only if all gates pass |
| B | `results/phase2/bundles/s2_fee.json` | simpler analytical comparator; investigate as count-free contingency if required |

Verify exact canonical hashes, instrument, tick/lot sizes, supported venue capabilities and full bundle schema from local source; do not invent the c4 digest. The current S5H hash reported by CHECK 1 is `9375a0843abcd3f62c8b8f7e94d15ad7dd9abe6adc43f11ebdebd1a69108f6a0`. Do not assume compatible engine configs because both bundles have the same catalogue label. Compare `AgentCfg`, observation schema, children, feature parameters and normalizer. Replay each unchanged policy standalone first. Include S6R and S7 only if their frozen artifacts, tracker caveats and measured runtime justify it; do not expand the slate after seeing development data. Improver and tight are useful rivals, not automatically eligible deployment candidates. Do not promote retain/step under the new study merely because they already have code.

### Optional candidate G: c4 with a liquidity-sensitive economic guard

Implement only if it can be done with an isolated research wrapper and validated in the implementation time box. Use existing c4 weights, child configs and observation schema; run its original selector. Filter the desired quote, not the model parameters or the risk gate. One-lot quotes remain mandatory. Do not reinterpret model Q-values as calibrated terminal P&L or probabilities.

Let `d=+1` denote buy and `d=-1` sell. Let `q` be confirmed inventory, `U_b,U_a` be all still-executable exposure (SENT, LIVE, CANCEL_PENDING). The reachable interval is `[q-U_a,q+U_b]`. A desired order that keeps an existing quote does not add its exposure again. For a new quote, compute the resulting interval with the additional size, conservatively retaining all old executable exposure until terminal confirmation. A soft envelope cannot magically cancel pending orders. Always keep the existing hard `Q=10`, credit, token, stale-feed, post-only and end-of-session constraints unchanged.

Derive an executable liquidation cost from **delivered** exit-side book only. For a long of `n` lots, the observed sell VWAP is `sum_i p_i min(v_i, remaining)/n` over visible bids, excluding confirmed own size where attribution is reliable. For shorts, walk visible asks. Relative to midpoint `m`, define `L_exit(q)` as the nonnegative cost including an explicitly documented conservative residual-depth penalty and taker fee, in ticks. Unknown depth must not be interpreted as infinite liquidity. This is an estimate, not access to the venue's true queue or terminal book. If own-order subtraction is ambiguous, use a conservative estimate or mark the guard's input unavailable.

A simple risk functional (units: ticks):

```
R_t(q) = 0.5 * gamma_eff * V_t * tau_eff * q^2 + lambda_exit * L_exit(q)
```

`V_t` is delivered variance rate in ticks²/sec; `gamma_eff` has inverse-tick units, `tau_eff` seconds, `q` lots (normalized single-instrument convention). `L_exit` is total ticks across lots; `lambda_exit` dimensionless. Do not add the same liquidation cost twice if a score already includes it. For a single fill the increment is `R_t(q+d)-R_t(q)`. For simultaneous fills use the joint reachable outcome, or conservatively evaluate each endpoint. The guard should suppress a new risk-increasing quote only when the *incremental* potential exposure violates a predeclared stress budget, or when a calibrated economic loss bound is exceeded. Reducing exposure should not be blocked solely by the guard. If current exposure already exceeds the soft budget, do not add to that endpoint, and request legal cancellation of risk-increasing live orders where appropriate. The engine owns cancellation and reconciliation.

**Simpler implementation option:** use a monotone continuous liquidity stress score instead of book VWAP if available depth semantics are uncertain. For example, with `D_exit` in lots and a small positive floor `eps`, form `ell = log(1 + |q|/(D_exit+eps))`, plus a standardized spread and volatility component. Calibrate any coefficient/threshold on development only. Make a single guard form with at most a small fixed set of threshold values declared before running. It must respond to observable liquidity and exposure, not simulator regime labels. Do not introduce extra policy training. If the guard cannot be made deployable with consistent semantics in time, omit G entirely and compare existing bundles.

### Optional candidate M: conditional c4/S5H supervisor

This is a distinct hypothesis: c4 has better competitive returns in normal/trending conditions, while S5H may be preferable under genuinely adverse liquidity. Use a frozen continuous score of delivered liquidity and volatility (no hidden `regime`, `F`, opponent identity, other agent P&L, future fills, or seed). Let `z_t` be standardized causal inputs such as spread, outside depth, rate of observed best-level depletion, and volatility. For deadline scope, prefer only features already reliable in the engine; the CHECK 3 tracker repair is not fully audited.

```
mode = H if stress_t >= hi
mode = C if stress_t <= lo
otherwise retain previous mode
```

with `lo < hi` and a short dwell/hysteresis in policy selection (not order reconciliation hysteresis). Thresholds and any normalization fit only on debug/development; freeze before confirmation. Both models must receive the same delivered events and update their observation histories consistently at every eligible decision, even when inactive, or define and validate a reset/warm-up rule. Never reuse independent S5H and c4 run outcomes to infer the performance of this state-dependent switch: they see different inventory/order paths. Test the combined policy end-to-end on the real FIFO engine. If engine/feature configurations differ, do not pretend that shadow policies produce their standalone behavior; explicitly define the shared estimator contract or drop M. Separate state and RNG streams where necessary, no direct orders from either child. Gate chosen quote through the same engine. Benchmark the two-network-ensemble cost; no increase beyond the predeclared p99 and runtime requirements. If too complex, **drop M**, not the deadline buffer.

Both G and M must have unambiguous versioned resource descriptions and runtime availability, not a research-only `BotSpec.factory` that cannot be loaded by the production command. Do not write a new selector by splicing or averaging incompatible Q-values. Preserve all prior bundles, code snapshots, reported results and replay digests. New candidates cannot be submitted if they only run inside a custom evaluation script.

## 4. Multi-objective selection under unknown scoring

The tournament may rank own profit, relative profit, match victories or an unspecified combination of risk and return. It might use different market rules entirely. We cannot prove which candidate is best for the real event. Use one prospectively defined **robust local selection objective** rather than retrospectively choosing the axis where a preferred bot wins.

For each policy `i`, against common opponents and market cells, define `P_i` as terminal liquidation P&L, `D_i=P_i-P_o` as exact-subtick margin converted to ticks, and `W_i = 1(D_i>0)+0.5*1(D_i=0)` as match points. The risk score `ES5_i` is the mean of the worst 5% of *episode outcomes*, not 5% of seed averages. Compute the original repository convention consistently (including any rounding of the tail count); record it. Report RMS inventory, exact integrated inventory squared, turnover, drawdown, zero safety failures and latency as separate metrics.

For each candidate's comparison with H, compute:

- `Delta profit = E[P_i-P_H]` over identically specified market/opponent/seat cells (separate episodes, same exogenous seed).
- `Delta margin = E[(P_i-P_o) - (P_H-P'_o)]` where each opponent is the same frozen policy in its own match; opponent outcomes can differ between matches.
- `Delta points = E[W_i-W_H]`.
- `Delta ES5 = ES5(P_i)-ES5(P_H)` on each fixed panel; do not compute ES of paired differences as a substitute.
- `Delta weak points`, using the preregistered thin/queue-pressure subset; use the true public state for trading, regime labels only for evaluation.

### 4.1 Feasibility before ranking

Keep the original safety and tail standards as safeguards. The following proposed limits must be checked and frozen by Astra **before** opening development; retain historical risk margins unless a genuinely new, documented requirement justifies a different protocol (not results). On solo nominal, solo randomized/stress and core competition separately:

1. Zero failures for candidate, incumbent and all matched opponents: hard positions, gate, engine checks, integrity, halt, nonfinite, unscorable, unclean, unconserved, unchecked. No missing or invalid pair, no promotion on incomplete evidence. A software flaw affecting an opponent invalidates evidence, not a win for us.
2. Mean own terminal profit positive; ES5 no worse than H by more than 5 ticks, absolute floor -200 ticks; RMS <= min(3.0, RMS_H+0.25). Preserve fee and terminal scoring assumptions. Report residual lots and stress adjustment.
3. Uptime >= max(0.5, 0.9*H uptime) on solo panels and volume >= 0.9*H volume where comparable; do not require arbitrary solo uptime thresholds on a fundamentally different venue protocol. Declare exact match activity constraints before running (recommend same relative thresholds, with a debug feasibility check, not post hoc).
4. p99 decision <= 1ms in comparable local benchmark; no unexplained repeated max-latency or memory failures; cold one-command sample <=180 s. Hard Q unchanged. Runtime inference offline, no training, optional torch not needed.
5. Competitive noninferiority point margins: mean own and relative P&L no more than 2 ticks worse than H; overall and weak-market points no more than 0.02 worse (absolute fraction). These are proposed practical margins, not official rules. The primary competitive goal is improvement, not simply survival. A candidate that materially worsens a plausible score axis cannot be considered robust.

Report uncertainty, not just pass/fail point estimates. Predefine whether each risk constraint is point-estimate based (consistent with earlier gates) or additionally requires an interval bound. For this short study, use point gates plus confidence intervals for every risk metric, explicitly acknowledge limited power. A large uncertain downside is a reason to keep H. Do not invent precision or treat nonsignificance as equivalence.

### 4.2 Scale-independent regret ranking

Restrict selection to feasible candidates; include H as the fallback even if the local simulator itself violates an absolute feasibility limit, in which case report no qualified replacement and investigate. For a compact objective use fixed practical units, not test-panel min/max scaling:

```
u1(i) = (mean own profit_i - mean own profit_H) / 10 ticks
u2(i) = (mean margin_i - mean margin_H) / 10 ticks
u3(i) = (points_i - points_H) / 0.05
u4(i) = (competitive ES5_i - competitive ES5_H) / 5 ticks
u5(i) = (weak points_i - weak points_H) / 0.05
```

All axes are higher-is-better. Fix these scales up front (sensitivity report using alternative predeclared scales is descriptive only). Avoid double weighting strongly correlated axes in a weighted sum. Let `F` be the set of feasible policies and `u*_k=max_{j in F} u_k(j)`. Compute `regret(i)=max_k(u*_k-u_k(i))`. This is worst regret over the convex hull of the five normalized single-axis linear scoring rules (the maximum of a linear function over a simplex occurs at a vertex). It is not a theorem about arbitrary unknown nonlinear tournament scores. Compute nondominated frontier as well. Select the single feasible challenger with the smallest regret if it is better than H by a preregistered tolerance, and require at least one material improvement. If H wins/ties or no challenger is feasible, stop; do not open locked evaluation. Deterministic tie-break: lower safety risk/tail deterioration, then lower complexity, then fixed ID order declared ahead of time. Report all candidates, including failures. Use the regret rule on development ONLY; do not select the best policy on the confirmation panel.

For locked confirmation predeclare a primary claim: **competitive own P&L improvement at least 2 ticks in estimate with paired 95% lower bound >0, competitive margin and points not materially worse, all safety/risk constraints above, and at least one additional material improvement (e.g. +2 ticks margin or +0.02 points).** For points and margin noninferiority, choose before the run whether the one-sided 95% lower bound must exceed the declared negative margin (recommended, if powered) or treat point estimates as screening only and report intervals. A single candidate comparison avoids a final model-selection multiplicity problem; if asserting superiority on multiple endpoints, use Holm or simultaneous intervals, otherwise clearly distinguish primary claim from descriptive secondary checks. If the candidate fails, H stays; no next-best fishing on that same final panel.

## 5. Experiment protocol: identical opportunities, disjoint seeds, no leakage

### 5.1 Freeze before opening any new seed

Create a concise local `docs/CHECK4_PROTOCOL.md`, with exact candidate hashes, candidate parameters, code hash, seed ranges, opponent panel, cell weights, metric functions, gates, power target, stopping rule and expected task count. Inspect CHECK 3's local `state/seed_claims.jsonl`, its config, Phase 4 registry and all earlier debug/development ranges. Reserve entirely unused ranges for smoke, development and final; do not assume a range is unused merely because a number is large. A later study must not use these ranges as fresh judges. Ensure registry is durable and archived. Seed claims must be reserved before simulation, with panel and task hashes. Different seats share the same exogenous path; use the same seed for every candidate in a cell, but no seed as an input to the policy.

Use old CHECK 3 rows only for diagnosis and possible design motivation. No old rows in new final confidence intervals. If using old rows for fitting a model or threshold, record them as development data; no use of official scoring, since it is unknown. Protect all earlier unopened locked ranges, even if they were never run.

### 5.2 Panel layout

Use the same frozen opponent set for every candidate. A minimal diverse panel is tight S0, Improver (test-only rival), an inventory-skew maker, and a frozen adaptive/S4 or learned rival. Include at least one competitive learned rival if available and compatible; use a frozen identical copy as an opponent across all candidates, and disambiguate self-matches and bundle identities. A candidate's own policy cannot be excluded from the common pool only for itself; if self-play is included, define distinct owners and score it consistently. Do not let rivals know the candidate identity. Avoid the unresolved tracker for a newly selectable policy; a tracker-based opponent may be used only with its limitations declared and identical across candidates.

Core competition: balanced, trend, thin, queue pressure, each with fixed common opponents, both seats, nominal settings. Add a predeclared stress competition panel on thin/queue pressure (e.g. stress perturbations and slow cancel/feed), same paired design and opponents. Solo nominal and stress: all existing tune regimes or a fixed subset explicitly listed before opening; include the thin and trend cases that motivated the study. Include one held-out structural stress (informed-flow substitution or abrupt liquidity reduction) using current supported engine/scenario tools; don't create an artificial opponent designed only to defeat one candidate. Record fee, spread, liquidity, latency and toxic flow assumptions. No official rule claims.

Example full development budget: 4–6 candidates x 40 market seeds x 4 core regimes x 4 opponents x 2 seats = 5,120–7,680 competitive episodes; plus 4–6 x 40 x 7 solo regimes x 2 conditions = 2,240–3,360; plus optional stress subset ~1–2k. Actual count depends on exact candidate list and common rivals; use `Task` enumeration to verify. Example confirmation: H and one challenger x 100 seeds x 4 regimes x 4 rivals x 2 seats = 6,400 core matches; plus 2 x 100 x 7 x 2 = 2,800 solo episodes; plus stress subset. At the measured rate these may fit, but verify smoke throughput and budget before choosing size. No '40 fresh seeds' counted as thousands of independent samples: independence is at seed level. If runtime permits, determine final N from the pilot/development paired SD, with a preregistered minimum (e.g. 100) and maximum dictated by time. The formula `N=ceil(((z_(1-alpha/2)+z_power)*s_D/delta)^2)` approximates power for a positive mean difference versus zero, not power for satisfying all risk gates. Use effect size fixed a priori; no sample enlargement after seeing final outcomes. If insufficient power for meaningful points noninferiority, report uncertainty and keep H when the required criterion cannot be met.

### 5.3 Paired statistics and evidence integrity

Define per-seed differences by averaging the exact same fixed regime/rival/seat cells for every compared policy. Keep panel in the cell identifier (CHECK 3 identified cross-panel removal bugs). Both seat twins must exist, no duplicate cells, complete fixed coverage. Distinguish the actual outcome of each match from the comparison of two policies against a common opponent. Bootstrap whole seeds with identical resampling across all metrics/policies; use 10,000 draws if affordable. Recompute ES5 on the pooled episode rows of each sampled seed vector, preserving duplicates from resampling. Nonfinite/invalid scores, missing pairs and safety issues fail closed; a diagnostic mean of complete cells is not inferential evidence. Report absolute metrics and paired differences with intervals, number of independent seeds and exact match counts. Validate summary code against small synthetic examples, including tied subticks, bad opponent, both invalid seat twins, panel collisions and all-invalid samples.

### 5.4 Required diagnostic tables

For H, C and any surviving G/M, display aggregate and by regime/opponent: P&L, relative P&L, points, ES5, RMS, integrated q², drawdown, fills/lots, realized fundamental execution edge and revaluation (evaluation only), public markout coverage, liquidation residual/cost, message count, rejects, order retention, cancel latency and guard activations. Record the guard's actual action changes and number of seeds affected; a guard that never changes behavior is not a new result. For worst episodes compare causal pre-decision liquidity, spread, volatility, exposure and actual exit cost with the rest; do not use post-event variables as live features. If C has high profit but fails the old tail margin again, explicitly state that it is not a safe replacement under this study either.

## 6. Implementation and safety checklist (Claude)

Reuse existing `evaluation/runner.py`, `evaluation/match.py`, `evaluation/safety.py`, `evaluation/p4_stats.py`, new CHECK 3 evidence/registry code *after inspecting it locally*. Public main does not yet contain CHECK 3, so no claim that its new APIs are correct. Prefer a small versioned study script/config and output directory, not a fork of the simulator. Do not edit Phase 4 reports or old evidence. No unrelated UI/CI rewrite. Inspect the exact loader and schema for c4, and verify standalone parity against archived replays. Make any deployment wrapper optional and explicit. Ensure original `make run` still loads H until a final pass is recorded. Maintain `Q`, pending exposure, credit, message limits, reduce-only/cancel/drain, exact fees, post-only, causality and single-writer semantics. No reward/observation schema changes to existing bundles. No unvalidated change to order hysteresis or decision clock. Do not use hidden fundamental price, exact simulator queue, counterparty labels, future data, true opponent balances or scenario labels in live decisions.

Mandatory tests before development: pinned hashes, invalid resources, one-lot exposure, all pending-state races, nonfinite guard inputs, feed gap behavior, no-tracker fallback, own-depth ambiguity, no future leakage, deterministic duplicate and replay, wrapper-off parity. Mandatory after selection: fresh-clone one-command run with selected candidate, compare old H demo and replay, standalone and Docker offline inference without torch, complete safety report and decision latency. If G/M cannot load or time budget exceeded, they cannot be selected. If final validation fails, do not change default execution. Check that no unsafe result or incomplete run is silently converted to a pass.

## 7. Lookup-table eligibility and official protocol (parallel human action)

The assignment's literal lookup-table restriction remains unresolved. H, C, A and the CHECK 3 rules use fitted bucket counts, and possibly memoized estimates. Statistical interpretation is not permission. Ask coordinator now whether fitted count estimators and frozen learned parameters are permitted; do not disguise or rename them to evade the rule. If prohibited, these candidates are ineligible regardless of backtest performance. B (`s2_fee`) is a plausible simpler non-count baseline: inspect its *actual* code and bundle dependencies, verify it contains no required fill table, and ask whether its fitted parameters are permitted. Validate it under the same safety and execution criteria; describe performance honestly. If only the binned estimator is banned, a parametric logistic/hazard model would be a new policy with new action distribution and validation requirements, not a drop-in equivalent to trained c4. Do not initiate full retraining as a last-minute workaround. If clarification never arrives, flag the uncertainty explicitly; no guaranteed eligibility claim. Official API/scoring unknown; do not fabricate adapter or claim live compatibility. Respect the repository freeze and organizer instructions; no changes after the cutoff.

## 8. Decision tree and handoff

1. Verify evidence, configuration and deadline. If CHECK 3 archive is still ignored, save raw compressed rows, hashes, manifests, protocol, registry and report to a durable local/approved archive now. Do not blindly commit massive files; record exact reproducible locations. Preserve the original S5H path.
2. Run the frozen baseline comparison and optional guards within their time boxes. If implementation exceeds budget, compare H and unchanged C directly; A/B controls are useful but optional when time is tight. No new feature search once development opens.
3. Pick one candidate on development using the predeclared feasibility and regret rule. If none improves on H, stop. If a candidate passes development, lock it and run one fresh confirmation panel versus H, no tuning. If candidate fails any required criterion or evidence is incomplete, H stays. If H is ineligible due to coordinator ruling, select only among explicitly permitted policies with valid safety evidence; do not label an untested replacement as superior.
4. Only if a challenger passes confirmation and eligibility review, change the actual default execution to its exact pinned artifact. Verify replay, cold time, deterministic output, deployment and rollback. Do not claim Phase 4's old rejection was incorrect; the new protocol and result must be separately described. Keep H as rollback, not runtime seed-dependent hidden selection.
5. At `T_cutoff - 60min`, stop strategy work even if the result is inconclusive. Reserve time for a stable final version, manual defense and submission. If confirmation is not finished, do not promote from development.

**Astra output:** concise `docs/CHECK4_PROTOCOL.md` with exact candidate set (default H/C/A/B; G/M only if practical), exact formula/threshold choices, seed claims, task counts, feasibility and regret definitions, deterministic tie-break, final N rule, time budget, stop rules and any corrected mathematics. Challenge assumptions rather than implementing everything. No new broad research agenda.

**Claude output:** `CHECK4_RESULTS.md` with HEAD and input hashes, exact frozen protocol, raw row archive and digest, candidate status, paired estimates and intervals, safety counts, diagnosis, runtime and evidence reproduction; explicit final line `KEEP S5H`, `PROMOTE <pinned bundle>` or `ELIGIBILITY BLOCKED`. Include test results, changes from old code, constraints and any failed/aborted stage. No invented results. A negative result is acceptable.

**Codex review:** verify that the selected strategy is what the default execution actually loads, no post hoc thresholds or seed reuse, all earlier sealed artifacts unchanged, any new guard uses only causal observations, invalid evidence never qualifies, and the stated time/latency measurements include the relevant cold path. Review the exact candidate bundle, not just its report. If in doubt, freeze the known validated version instead of a partially tested improvement.
