# Phase 2 report

Written for: the candidate and reviewers preparing the technical defense. Everything below is either measured (with the
file that holds it) or explicitly marked as not done. Targets from `PHASE_2.md` are not reported as achieved.

## 1. Provenance

| Item | Value |
|---|---|
| Reviewed baseline | `e37447cd207331681e3b2d22155f18eadb117536` (79 tests) |
| Evidence-of-record code | `d7790d2727084fda79c781c99301230d3e2aeb33` (code hash `d3d3757da2cbc551`, `git_dirty=false`) |
| Final code commit | `e01d6e6` = evidence code + one behaviour-neutral efficiency fix (§7). The docs commit that adds this report follows it; a report cannot contain its own SHA (`git log` gives it). |
| Tests (fresh clone of `e01d6e6`) | **209 passed** in 8.2 s (baseline 79; +130) |
| Episode exporter (written by another tool) | `evaluation/exporter.py`, `tests/test_export.py`, `export` command: appeared in the working tree during the evidence run (§9), excluded from the evidence, later reviewed, fixed (7 issues, `docs/ai-audit.md`) and committed after the Phase 2 evidence. It reads the event log only; no simulation code changed. |

Evidence directories (compact copies in `results/phase2/`, full outputs under `runs/`):

| Run | What | Status |
|---|---|---|
| `p2-f7af2036-8cb26b14-full` (commit `afd0ceb`) | design v1 fit + locked evaluation, test seeds 4001–4030 | valid, but its test seeds are **retired** (v1 results motivated the v2 design). `results/phase2/run1-design-v1/` |
| `p2-d69d391e-8cb26b14-full` | first v1 launch | **aborted** by me (I edited source during it); marked `ABORTED.txt`, not evidence |
| `p2-d3d3757d-1e3ccb2e-full` in the **isolated clone** of `d7790d2` | design v2, test seeds 5001–5030, evaluated once | **evidence of record**. `results/phase2/run2-design-v2/` |
| `p2-d3d3757d-1e3ccb2e-full` in the working tree | same commit | `risk_failures=['code_changed_during_run']`: the guard caught the foreign edit. Its outputs are **byte-identical** to the clone's (checked with `cmp` on episodes, by-regime, markouts, validation grid, fill model, summary and bundle hash), so it is marked `INVALID_PROVENANCE.txt` and not used |
| `match-c14151e5` | head-to-head with frozen bundles | `results/phase2/match-design-v2/` |
| `phase1_regression.json` | Phase 1 parameters, retired seeds | `results/phase2/` |

## 2. Issue status

Status: FIXED / NOT_REPRODUCED / DEFERRED / BLOCKED. "Reproduction" is the failing output at baseline
(`docs/phase2/2A_failures.txt`); every fix is guarded by the named test.

| ID | Status | Reproduction at baseline | Test | Main files |
|---|---|---|---|---|
| P0-1 credit | **FIXED** | new 1@100 approved while old 1@120 pending: `Left contains one more item: SubmitOrder(cid=2, side=1, price=100…)` | `test_credit.py` (3) | `agent/risk.py`, `orders.py`, `engine.py`, `domain.py` |
| P0-2 lost final event / snapshot | **FIXED** | lost last ack: no `RequestSnapshot`; dropped reject: `'sent' == 'done'`; stale snapshot: `0 == 1`; invariant skipped after reconcile | `test_recovery.py` (23 incl. retry→halt, mixed watermarks, lost-tail, adoption, buffer overflow) | `engine.py`, `orders.py`, `sim/exchange.py`, `domain.py` |
| P0-3 public staleness/dup/gap | **FIXED** | `fresh(5s old) is True`; duplicate trade `4.0 == 2.0`; out-of-order book `900 == 1010` | `test_feature_timing.py` (11) | `features.py` |
| P0-4 validation, STP, matcher | **FIXED** | side 0 → `KeyError`; bool/float accepted; self-cross → `AssertionError: self-trade` after fills mutated the book | `test_reference_matcher.py` incl. 25 seeds × 400 commands vs an independent reference | `sim/book.py` |
| P0-4 duplicate IOC executes twice | **NOT_REPRODUCED** | the code already registered IOC ids and rejected duplicates; the test passed at baseline | `test_duplicate_ioc_id_does_not_execute_twice` (kept as a guard) | — |
| P0-5 fail closed | **FIXED** | `check_invariants` default False; infeasible selection returned silently; replay accepted `["mystery"]` row and unknown op as cancel; CLI exit 0 | `test_research_gates.py` | `config.py`, `research.py`, `replay.py`, `cli.py` |
| P0-6 config, budget, reduce-only | **FIXED** | `step_ms=0`, NaN, overlapping seeds, unknown key accepted; `10 <= 5` token overdraw; snapshot bypassed budget; sold into short with 2 pending sells | `test_research_gates.py` (21: invalid configs, budget, terminal, fail-closed selection) | `config.py`, `risk.py`, `engine.py` |
| P0-7 reproducibility | **PARTIAL** | untuned/latest-run silent use, S4→S3 silent fallback, quick/full overwrite | `test_research_gates.py`, `test_tournament_bundle.py` | `cli.py`, `agent/bundle.py`, `Makefile`, `pyproject.toml` |
| P0-8 report validation | **FIXED** | overfill `2 == 1`; wrong side `-1 == 0`; conflicting id not paused | `test_recovery.py` | `engine.py`, `ledger.py` |
| P0-9 marks, wealth, cutoff | **FIXED** | one-sided mid still `100.0`; pre-mark fill residual `2.0`; no starting wealth | `test_scoring_marks.py` (12) | `sim/exchange.py`, `metrics.py`, `scoring.py`, `runner.py` |

**P0-7 detail.** FIXED: unique run ids that refuse to overwrite (`p2-<code>-<config>-<quick|full>`), explicit
`make tournament-mock BUNDLE=…` (no wildcard, no latest run), `--policy s4` loads the bundle's model and raises without one,
match counts asserted (README's old "12 seeds × 3 regimes" claim was wrong: the CLI default ran 4 seeds = 24 matches),
hatchling pinned to 1.33.0, uv pinned to 0.13.13 in the Dockerfile and CI, git SHA/dirty flag and lockfile hash in manifests.
**Docker (verified 2026-12-12, OrbStack, linux/arm64):** base image pinned to `python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`;
`make docker-smoke` builds with `--no-cache` in 8.1 s (base image already pulled; first pull not timed) and the demo runs with
`--network none` in 5.2 s, reproducing replay digest `341edfeff374`. Image 256 MB. GitHub Actions run 48913456833 (ubuntu, amd64) passed both jobs: 209 tests, the demo, the quick research
pipeline, and the container demo with the same replay digest `341edfeff374`, so results are identical across arm64 and amd64. Roll number,
repository URL, deadline date and the report-SHA convention are candidate-owned (`SUBMISSION.md` placeholders).

P1 items: 2D aligned labels + exposure model **FIXED** (`DecisionRec`, `test_feature_timing.py`, `test_fill_exposure.py`);
matched ablation family **FIXED**; `s3_guarded` **implemented** (inert here, §5); S4 executability, one-lot guard and
joint-penalty variant **implemented** (joint ≡ marginal here, §5); fresh holdout **done** (§3); competitive mock with
per-bot latency and clustering **done** (§6); 2H official adapter **BLOCKED** (no contract).

## 3. Method

* Splits declared in `configs/research-phase2.toml` before fitting: train 2001–2024, validation 3001–3016, test 5001–5030
  (design v2). Disjointness is enforced by `SeedsCfg`; `evaluate_locked` refuses if any test seed was used by the fit.
* Families: seven tuning regimes (balanced, trend, burst, thin, quiet, no_alpha, noisy_informed) and three **stress
  families never used for fit or selection** (jump_reversal, queue_pressure, regime-shift); plus fee-stress (zero/high/rebate),
  tight-limit (Q=4) and operational-fault arms. Each stress occurs (`plan_stats`: e.g. jump_reversal has 10 large moves per
  150 s; queue_pressure has 2 725 maker refreshes vs 934).
* Limits declared up front: zero hard/invariant violations and integrity incidents, invariant checks actually run,
  no unscorable episode, clean shutdown, uptime ≥ 0.5, RMS inventory ≤ 3, worst-5% mean ≥ −200 ticks.
  Objective `J = mean − 0.5·max(0,−ES5) − 2·RMS² − 0.01·fills` (ticks). Selection fails closed (no deployment artifact) when
  no deployable policy is feasible.
* One **primary** contrast declared: `s3 − s3_alpha` (incremental toxicity with the forecast frozen). Ten secondary contrasts
  with Holm adjustment. Two intervals per contrast (regime-stratified and seed-cluster); the wider governs.
* Design change after v1: A–S width ≈ 1/k and the v1 grid only varied γ, so the grid could not move the width. v2 tunes k and
  γ for `s2` and `s2_fee` separately, the ablation family inherits `s2_fee`'s values, and S4 got its own γ axis. Because that
  change was motivated by v1 test results, the v1 test seeds were retired.

## 4. Forecast and fill model (fit on train, scored on validation)

| | Value (`fit.json`) |
|---|---|
| Forecast training samples (on-policy, decision-level) | 97 230; chosen fit `policy_all`, β = (0.481 wmid, 0.835 flow imbalance, 0.308 OFI) |
| Validation RMSE gain over the zero forecast | **1.79 %**; correlation 0.188; directional accuracy 56.3 %. The weighted-midpoint-only fit gains 0.61 %. Overlapping labels are not independent; these are accuracy figures, not tests |
| Fill model windows (train probes) | 184 637 (filled 14 660, no_fill 169 071, rejected 28, censored 878) |
| Calibration on held-out probe windows (123 912) | Brier **0.0672** vs 0.0734 pooled baseline; log loss **0.2323** vs 0.2783 |

Calibration shows skill over a pooled probability; it is not evidence of profit.

## 5. Results: design v2 holdout (300 episodes per policy: 30 seeds × 10 regimes; 150 s; ticks)

`results/phase2/run2-design-v2/summary.json`. Terminal liquidation P&L, score `local_v2`.

| policy | mean | median | win % | worst-5 % (n=15) | fills | RMS inv | max \|q\| | uptime | Sharpe-like |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| idle | 0.0 | 0.0 | 0 | 0.0 | 0 | 0.00 | 0 | 0.00 | – |
| s0 | −0.0 | 0.0 | 47 | −105.0 | 4.9 | 0.98 | 10 | 0.95 | −0.00 |
| s1 | 7.1 | 2.8 | 57 | −24.7 | 7.3 | 0.34 | 5 | 0.95 | 0.35 |
| **s2** (original A–S) | 86.2 | 85.1 | 99 | 8.8 | 89.6 | 0.95 | 7 | 0.83 | **1.98** |
| s2_fee (matched baseline) | 88.9 | 91.0 | 99 | −4.1 | 111.5 | 1.03 | 7 | 0.79 | 1.93 |
| s3_alpha | 83.9 | 86.2 | 98 | −4.9 | 99.9 | 1.17 | 7 | 0.81 | 1.84 |
| s3_loss | 90.6 | 90.3 | 99 | −0.4 | 89.6 | 1.21 | 8 | 0.83 | 1.95 |
| s3 (alpha + toxicity) | 83.7 | 79.2 | 98 | −4.4 | 83.0 | 1.44 | 9 | 0.84 | 1.69 |
| s3_guarded | 83.9 | 86.2 | 98 | −4.9 | 99.9 | 1.17 | 7 | 0.81 | 1.84 |
| s4 / **s4_joint** (deployment candidate) | **97.6** | 92.6 | 98 | −2.1 | 102.2 | 1.95 | 10 | 0.70 | 1.68 |

Contrasts (mean paired difference, 95 % interval, seed-cluster | regime-stratified; Holm p for secondaries):

| contrast | mean | seed-cluster CI | regime CI | Holm p |
|---|---:|---:|---:|---:|
| **PRIMARY** s3 − s3_alpha | **−0.2** | [−2.3, 2.1] | [−2.1, 1.7] | (p = 0.86) |
| s3_alpha − s2_fee | −5.1 | [−8.7, −1.5] | [−7.4, −2.6] | 0.038 |
| s3_loss − s2_fee | +1.7 | [−0.4, 4.0] | [−0.1, 3.6] | 0.656 |
| s2_fee − s2 | +2.7 | [1.4, 4.1] | [1.4, 4.0] | 0.002 |
| s3_alpha − s2 | −2.3 | [−5.7, 1.2] | [−4.7, 0.1] | 0.815 |
| s4_joint − s2 | **+11.4** | [5.8, 17.4] | [8.0, 15.2] | 0.002 |
| s4 − s3_guarded | +13.7 | [9.8, 17.4] | [10.9, 16.6] | 0.002 |
| s3_guarded − s3_alpha; s4_joint − s4 | 0.0 | [0.0, 0.0] | [0.0, 0.0] | 1.0 |

Interpretation, as measured:

1. **The central hypothesis is not supported.** With the forecast frozen, adding the fill-conditioned toxicity term changes P&L by
   −0.2 ticks (CI includes 0). Toxicity alone is +1.7 vs the matched baseline, also not significant after adjustment.
2. **The forecast does not help on average.** `s3_alpha` is *worse* than the matched baseline (−5.1, Holm 0.038). By regime it helps
   in trend (118.5 vs 82.8), shift (88.0 vs 76.5) and burst (77.6 vs 71.0) and costs money elsewhere (balanced 87.8 vs 103.5,
   no_alpha 87.9 vs 102.8, thin 60.1 vs 79.8, jump_reversal 45.7 vs 57.2). With a 1.8 % RMSE gain the skew is mostly noise.
3. **The earlier v1 headline (alpha beats the baseline by ~20 ticks) was a tuning artifact**, not a result: with the width
   untunable the fee-aware baseline was one tick wider by rounding (`s2_fee − s2 = −36` in v1, +2.7 in v2).
4. **S4 has the highest P&L, not the best risk-adjusted result.** +11.4 over the original S2, but RMS inventory 1.95 vs 0.95,
   max |q| 10 (the hard limit, never breached), uptime 0.70 vs 0.83, Sharpe-like 1.68 vs 1.98, and the most adverse markouts
   (signed move −0.26 bid / −0.31 ask vs −0.17 / −0.23 for s2). Its edge is concentrated in trend (198.6 vs 75.5) and regime
   shift (104.0 vs 74.9); in balanced/no_alpha/quiet/queue_pressure it is below s2/s2_fee. Under the operational-fault arm (2 regimes × 10 seeds) s2_fee is best (91.0), s4_joint 78.4 and s3_alpha 74.2.
5. **`s4_joint ≡ s4` and `s3_guarded ≡ s3_alpha` here, and both are explained, not bugs.** With P_ba = max(0, P_b+P_a−1) the joint
   inventory penalty equals the sum of marginals whenever P_b + P_a ≤ 1 (always true at these fill probabilities;
   `test_frechet_joint_penalty_equals_the_marginal_sum…`). The guard withdraws a side only near the inventory limit or at
   negative edge; inventory stays near RMS 1 of Q = 10, so it never acts (it differs slightly only in the Q = 4 arm: 89.2 vs 89.0).
6. **Risk audit:** across 3 300 evaluation episodes plus all arms: 0 hard violations, 0 invariant-violation events, 0 integrity
   incidents, 0 unclean shutdowns, 0 unscorable episodes; 2.7–3.0 M invariant checks per policy actually executed. `s0` left
   3 lots unliquidated across 300 episodes (stress-valued, reported).
7. **Arms:** fee-stress, Q = 4 and the fault suite (4 s private-message drop + 20 % duplicate fills) all had zero violations.
   Under fee stress (zero/high/rebate) s4_joint is best and s3_alpha ≥ s2_fee, but these arms use only balanced and trend
   (10 seeds each), where the forecast does comparatively well, so they do not overturn the pooled result above.

Design v1 (for the record, retired seeds): s2 72.2, s2_fee 35.7, s3_alpha 55.3, s3 45.4, s4 91.0; primary −9.9 [−12.0, −7.8].
`results/phase2/run1-design-v1/`. The sign of the primary contrast flipped from clearly negative to null once width was tunable.

## 6. Mock tournament (frozen bundles, seeds 5001–5006, regimes balanced/trend/burst, seats swapped, 180 s)

`results/phase2/match-design-v2/`. 36 matches per row (3 regimes × 6 seeds × 2 seats, asserted); tie rule `exact_subticks_v2`;
CI clustered by (regime, seed) with both seat outcomes averaged. Latency belongs to the named bot; "ours delayed" delays only
our cancels. **Own hard + gate violations: 0 in all 864 matches.** Opponents are simple rule-based bots never used in tuning.

| bot (bundle) vs opponent | scenario | mean diff | 95 % CI | W/T/L | paired W/T/L |
|---|---|---:|---:|---:|---:|
| s4_joint vs tight | equal latency | +170.7 | [63.8, 306.1] | 23/0/13 | 11/0/7 |
| s4_joint vs wide | equal | +144.8 | [113.9, 183.2] | 36/0/0 | 18/0/0 |
| s4_joint vs inventory | equal | +87.7 | [57.2, 123.0] | 34/0/2 | 17/0/1 |
| s4_joint vs adaptive | equal | +115.3 | [94.1, 139.6] | 36/0/0 | 18/0/0 |
| s4_joint vs tight | ours cancels +300 ms | +180.2 | [67.0, 314.0] | 25/0/11 | 12/0/6 |
| s4_joint vs tight | opponent cancels +300 ms | +209.4 | [91.8, 358.3] | 24/0/12 | 12/0/6 |
| s4_joint vs tight | ours faster feed | +190.0 | [81.7, 326.9] | 26/0/10 | 13/0/5 |
| s4_joint vs tight | opponent faster feed | +144.0 | [36.4, 281.5] | 22/0/14 | 11/0/7 |
| s3_guarded (= s3_alpha) vs tight | equal | +129.4 | [26.4, 252.8] | 18/0/18 | 9/0/9 |
| s3_guarded vs wide / inventory / adaptive | equal | +113.9 / +53.6 / +76.8 | all > 0 | 36/0/0, 34/0/2, 36/0/0 | |

Against the tight opponent S4 wins 22–26 of 36 matches and the S3 family 18–26 of 36 (18/18 at equal latency) although every mean
difference is positive: a few large wins dominate the mean. The S3 and S4 numbers are *not* a statement about risk-adjusted skill or about a real field.

## 7. Phase 1 regression and performance

**Regression** (Phase 1 selected parameters, retired Phase 1 seeds, 60 episodes each, Phase 2 code; `phase1_regression.json`):
S0 −10.87 (reported −10.8), S1 +13.89 (13.8), S2 +133.1 (133.4), S3 +243.7 (238.6). The baselines reproduce to ≤ 0.3 ticks; S3
differs by +5.1 because the forecast is now clipped and thin flow is shrunk. All with 0 violations and ≥ 16 000 invariant checks.
These seeds were already seen; this is a regression check, not a holdout.

**Performance** (3 × 120 s mixed episodes, Apple silicon, Python 3.12.16; `performance.json`, post-fix; one machine, noisy):

| policy | load | events/s | decision p50 / p95 / p99 / max (µs) | check overhead | peak MB (1 episode) |
|---|---|---:|---|---:|---:|
| s3 | 1× | 96 070 | 25 / 36 / 38 / 70 | +17 % | 6.9 |
| s3 | 10× | 112 734 | 31 / 37 / 40 / 55 | +21 % | 54.0 |
| s3_guarded | 10× | 85 908 | 33 / 47 / 95 / 213 | +27 % | 54.1 |
| s4 | 1× | 71 401 | 96 / 115 / 120 / 144 | +12 % | 2.1 |
| s4 | 10× | 98 579 | 121 / 148 / 164 / 393 | (−29 %: noise) | 13.9 |

Before the fix (`performance_before_check_fix.json`): s3 10× ran at 42 812 events/s with a **+215 %** check overhead. Cause: my
`check_invariants` summed over every order ever created, so it slowed down all session. It is now O(active orders) (a retired-order
tally); `test_invariant_check_cost_does_not_grow_with_order_history` fails on the old code (15.5× cost for 15× history, measured)
and passes now. The evidence run (`d7790d2`) predates the fix; the fix changes no decision (demo replay digest `341edfeff374`
and P&L figures identical before and after). Demo end to end in a fresh clone: 4.5–5.0 s with a warm uv cache. **Not measured:**
cold-cache install, first base-image pull, 10× on a different machine.
Peak memory (tracemalloc, one episode) is roughly proportional to the event count: 54 MB at about 240 000 events (the 6.9 MB 1×
figure for s3 includes one-off allocations; s3_guarded measured 2.4 MB). Per-session history (venue orders, mark series, fills,
agent orders) is not pruned and was not profiled; the other scaling limits are the pure-Python event heap and per-event JSON
hashing in the recorder.

## 8. Unresolved issues and honest limitations

1. Docker verified on linux/arm64 (local) and amd64 (CI); the first base-image pull was not timed.
2. Candidate-owned: roll number, repository URL, deadline date (the brief gives none), report-SHA convention.
3. Official adapter, scoring and protocol: blocked on Yubi's contract. `docs/PROTOCOL.md` documents only the local protocol.
4. The deployment candidate (S4) is chosen by the predeclared validation objective, but on the holdout it has worse
   risk-adjusted statistics than the simple original S2 and is not the most robust under injected faults (s2_fee is). If robustness is preferred, S2/s2_fee is
   the defensible choice; I did not override the declared rule after seeing test results.
5. Forecast skill is small (1.8 % RMSE gain) and fitted on-policy; it did not pay for itself. The toxicity term adds nothing here.
   `s3_guarded` and `s4_joint` are implemented and tested but behaviourally inert in this simulator.
6. The informed trader is stylized; "no_alpha", "noisy_informed" and the stress families are hypotheses, not calibrations.
7. Validation seeds were reused across design v1 and v2 selection (permitted for validation, but selected scores are optimistic).
8. The research CLI now re-hashes the code at the end of a run (the guard that caught the foreign edit); the head-to-head and bench
   scripts are not covered by that guard (they ran in isolated clones).
9. Head-to-head opponents are four fixed rule-based bots; results do not transfer to a field of adaptive competitors.

## 9. Incidents during this work (details in `docs/ai-audit.md`)

* I edited source while the first evidence run was active; I aborted it, committed, relaunched.
* During the second run another process added an exporter to the working tree. My new code-change guard flagged the run
  invalid, I re-ran from an isolated clone, and the outputs were byte-identical. Those files were later reviewed,
  fixed and committed as the `export` command (spec'd in `frontend.md` §4).
* A performance defect of my own (O(history) invariant check) was found by the benchmark and fixed after the evidence run.

## 10. Reproduce

```text
make verify                                   # 209 tests + demo (replay digest 341edfeff374)
make research                                 # fit + locked evaluation (~10 min, 8 workers); refuses to overwrite
make regression                               # Phase 1 parameters on the retired Phase 1 seeds
make tournament-mock BUNDLE=runs/<run>/fit/model_manifest.json
PYTHONPATH=src uv run python scripts/bench_phase2.py runs/<run>/fit performance.json
```

## 11a. Inspector (added after the report)

`make site` builds a static, offline page from the committed evidence (`src/aegismm/site.py`, `site_assets/`). It computes
no statistics; `tests/test_site.py` asserts that its numbers equal the evidence files, that both exported episodes replay
and decompose exactly, and that it references no network resource. Checked in headless Chrome: all sections render, no
console errors, fill and decision interactions work. Review of the earlier React frontend: `docs/ai-audit.md`.

## 11. Phase 2 target vs state (planning rubric from `PHASE_2.md`; no re-score is claimed)

| Area | State |
|---|---|
| Hard invariants, error handling, tests | all reviewed P0 items fixed with regression tests; checks executed and counted in scored runs |
| Reproducibility | provenance in manifests, strict replay, unique run ids, pinned build backend and base-image digest; Docker verified on arm64 and in CI on amd64 |
| Quant depth / empirical evidence | fresh holdout, primary contrast, Holm, dual intervals, stress families; **the strategy hypothesis is null** |
| Scalability | O(active) checks; 10× profile measured; recorder/heap bottlenecks identified, not removed |
| Live adaptation / defense | derivations in `docs/MATH.md`; official integration absent |
