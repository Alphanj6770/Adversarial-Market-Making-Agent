# CHECK 3 — Build and test a competitive market maker

**Claude Code handoff · research only · reviewed at `7ccddba7c3f3c7bd3810c2bd9f7e4b22be838bd2`**

> **Prompt for Claude Code**  
> Read this root file and [the mathematical specification](docs/CHECK3_PLAN.md) in full. Implement the required track below in this repository, run its tests, measure effects and write `CHECK3_RESULTS.md`. Start by checking the working tree and the baseline. Preserve concurrent work. Work through A0, A1, A4 and C in order while each prerequisite passes. If a gate closes, finish the independent tests, evidence checks and report, leave later splits sealed and explain the first failure. Return a working implementation and reproducible evidence, including negative results. Keep S5H as the deployed default. Do not commit, submit or publish anything.

This file sets scope, schedule and decisions. The [math and audit](docs/CHECK3_PLAN.md) specifies the algorithms and test cases. The [original questions](docs/CHECK3_BRIEF.md) are archived verbatim for context. Their proposed experiments and instructions are not additional work orders. Recheck differences from the reviewed SHA and record them before beginning. A material change to the scorer, policy, venue or assignment requires a new protocol.

## 1. What we are optimizing

Build an automated liquidity provider that earns money after fees and forced liquidation, including against informed flow. The [assignment](IIT%20Delhi_Yubi%20Assignment.pdf) weights correctness and invariants 35%, engineering 25%, performance and quantitative reasoning 20%, and defense 20%. The head-to-head bonus has no supplied scoring formula here. The local research target is better match points in two weak scenarios while preserving absolute profit, margin, tails, activity and runtime. This is a falsifiable proxy. No strategy can guarantee optimality for every scoring rule.

**First bet — protect earned FIFO priority.** Against Tight under queue pressure S4_tuned cancelled about 245 times per match versus 187 for Tight, filled 47 fewer lots and gave up about 41 ticks through lower volume. A small tolerance for keeping an economically viable live quote might recover fills without crossing the spread. **Second bet — buy priority selectively.** Test one tick of price improvement only on a fresh join where the extra chance of execution might pay for it. Run these independently against exactly the same analytical parent. Choose at most one. No combined arm, new learner or open-ended parameter sweep.

| Question | Matched comparison | Disconfirming observation |
|---|---|---|
| Does keeping priority help? | `retain_v1` vs `s4_tuned` | Few actual replacements prevented, worse net economics, or cancellations fall while profit and points do not improve |
| Does paying for priority help? | `step_v1` vs `s4_tuned` | Low coverage, little extra execution, or lost unit edge and revaluation consume the gain |
| Would the assignment benefit? | One frozen candidate vs `s5h` on identical opponents, seeds and seats | Any required gate fails, including evidence quality or feasibility |

### Boundaries

- Leave the default demo, S5H, S4_tuned, c4, existing bundle loaders, CI, `SUBMISSION.md`, historical configs, reports, result files and locked sources intact. Never train on or reopen earlier judge splits. Use existing local data only for historical diagnosis. Keep any concurrent Phase 4 work separate.
- Respect the assignment's disqualification rules on hardcoded answers, lookup tables and overfitting. S4's learned binned fill counts are a rules question, including inside learned policies. Disclose them. Until resolved, mark eligibility **unconfirmed**. If forbidden, the count-based family is ineligible. See the independent formula-only route in the spec. Never relabel the estimator to gain eligibility.
- The official API, latency, fees, allowed observables and score are unknown. No official adapter guesses. Never use rival identity, P&L, regime, seed, simulator truth, future data or a test keyed policy in inference. Keep the research runner and diagnostic traces outside the policy. Indian bars, bond prices and crypto candles cannot supply this venue's fills, queue or cancellation labels.
- Preserve one-lot post-only quotes, the independent gate, integer settlement, sequence recovery, message limits, terminal drain and exact liquidation. No network, fitting, Torch or filesystem reads on the quote path. No modification of an already frozen submission. An eligible result still needs a separate release decision.

## 2. Implement in small, reviewable changes

All source paths below are relative to `src/aegismm/`. Names beginning with `check3` below are **new**. Use the existing locked dependencies. Establish a baseline with `git status --short --branch`, `git rev-parse HEAD`, `uv sync --frozen`, `PYTHONPATH=src uv run --frozen pytest -q`, `make run` and `make bench`. Preserve the output and SHA of each input. Do not silently fix unrelated failures.

### A0 · Evidence and safety first

1. Inspect [CHECK 2](CHECK2_RESULTS.md), [the Phase 4 report](docs/PHASE_4_REPORT.md), [limitations](docs/PHASE_4_LIMITATIONS.md), [experiments](docs/PHASE_4_EXPERIMENTS.md), [Phase 3 math](docs/PHASE_3_MATH.md), [engine math](docs/MATH.md) and the actual call paths. Use `agent/bundle.py:load_bundle` and `evaluation/p4_config.py:bundle_bot`. Verify internal bundle digests against the spec and separately record raw file hashes. Verify horizon, tick, size, fee and capability contracts. No implicit S3 substitute for an unreadable bundle.
2. Add minimal failing fixtures from the audit in the spec **before** repairs. Cover C27, clipped hazard derivatives, panel collision, missing seat twins, blank evidence, registry overlap and the cancel/replace race. Put corrected tracker and estimator behavior behind explicit research versions if legacy output could change. Keep the frozen paths reproducible. New arms need neither tracker nor new hazard. Never route V2 observations through a changed tracker silently.
3. Create `evaluation/check3_evidence.py` for a strict expected-task manifest, policy digests, global seed claims, checksummed shards and resumability. Reuse `p4_config.exclusive`, atomic writes and `p4_run.Task` where compatible. Add `evaluation/check3_stats.py` for exact matching, paired estimates, score sensitivity and gate. Leave legacy readers usable. Fail with a reason and nonzero exit on malformed evidence. Keep raw failures.
4. Add `configs/research-check3.toml` and `evaluation/check3.py` with the CLI in §6. Pin the local instrument, agent and simulation to [the reference config](configs/research-phase4.toml). Load policies with **their own** saved agent settings. Use `evaluation/runner.py:BotSpec.factory` for picklable research constructors. Hash the complete constructor specification, parent model and source, never a callable's string representation.
5. Verify old actions and exact terminal subticks on deterministic fixtures, including disabled wrappers vs parent, plain script vs worker, native vs loaded bundles and repeated runs. Use fresh debug seeds for any new simulations. Match the RNG stream name for parity, because the runner derives policy RNG from the bot name. Compare the same delivered prefix for the causality test. Existing CHECK 2 numbers are historical references only.

**Stop before strategy evidence** on any unresolved safety, causal, reproducibility or evidence problem touching the new path. Quarantine optional failed estimators and report their status. Do not make a speculative tracker repair a prerequisite for using the independent price and age rule.

### A1 · Two isolated analytical policies

Implement `agent/check3.py` with immutable `RuleSpec`, a pure `decide(view, parent_quote, parent_model, rule) -> Decision` and a thin `Policy` wrapper with `needs_context = True`. Define `Decision` as the returned quote plus reason, selected side, baseline and proposed score, effective probability assumptions and eligibility flags. Make all fields finite or explicitly absent. Delegate parent validation and record parent and overlay counters separately.

- Construct the exact S4 joint parent from the tuned bundle. Call its `quote(v)` once. Follow [§4 of the spec](docs/CHECK3_PLAN.md#4-the-two-executable-rules) exactly. Preserve the parent's fallback and its decision when the intervention is unavailable. No direct submissions, messages or changing the view. Use fresh quote objects and metadata when intervening.
- Validate the engine calls `prepare → policy → finish` exactly once per permitted decision. Trace **proposed, accepted, submitted, resting, executed and cancelled** separately using a research-only observer around the runner. The gate or stale state can prevent a desired order. A retained order keeps its CID. Observe fills by CID and fill ID. Confirm instrumentation does not change the digest.
- Add `evaluation/check3_trace.py` for episode attribution and optional single-decision paired replay. Reuse `evaluation/attribution.py` for hidden diagnostics only. Persist denominators, reasons, seat, side, age, visible depth, cancel lag, displayed quote time, comparable markouts, lots, rejects, fees, revaluation and signed liquidation residual. Report separately by rival, scenario and seat. No unobserved queue estimate presented as truth.
- Run the exact development panel below. Audit retained or stepped opportunities, fraction actually changed, prevented cancels, fill lift, edge per lot, inventory revaluation and P&L. On debug seeds replay the first eligible difference once with the alternative forced, then resume the parent. Verify equal prefix digests and measure terminal differences. This explains the mechanism, while whole-policy runs decide selection.

### A4 · Select once on development

Use `s4_tuned`, `s5h`, `c4_quantile`, `retain_v1`, `step_v1` and the simple `improver` as focals. For Improver omit the self-match from descriptive results and exclude it from common-panel rankings unless restricting **all** focals to the shared rivals. Never impute a tie. Use all three common rivals for candidate selection.

An arm needs ≥100 realized changes across ≥10 development seeds, at least one on each side, zero failed safety checks, positive weak-panel points gain over its parent and no decrease in mean weak-panel own P&L against its parent. Require the point-estimate floors in §5 vs S5H, including the primary effect size, before ranking. No confidence test for screening. Log **every** arm, failure and baseline. Rank feasible arms by minimum normalized worst regret in the spec, then higher weak-panel points, then fewer messages, then lexicographic ID. If neither qualifies, end with a negative report. No post hoc combination, threshold repair or promotion of c4.

### C · Freeze, size, judge

Freeze exactly one arm, parent, thresholds, implementation, rival definitions and manifest before the pilot. Use the pilot for precision and runtime only. Freeze N and full task hashes before validation. On a passing validation, seal the same candidate and evaluate once on the untouched final split with its additional unseen rival. A failed, underpowered or incomplete stage cannot authorize another arm. Recompute the decision from saved rows only. The only success label is **local research challenger passed**.

## 3. Exact experimental design

Use the 150-second research session. Treat the previously published queue-pressure and reversal families as known challenges in this new study. Their results cannot establish transfer to an unseen market family. Keep old phase splits, selectors and their restrictions intact. All market seeds within a split see the full panel. Same exogenous streams, different endogenous executions. Preserve equal weight per seed. No random split of rows, fills or seats.

| Panel | Conditions per focal per seed | Weighting |
|---|---|---|
| Core competition | `balanced, trend, thin, queue_pressure` × `tight, improver, val_s1` × both seat orders | 24 matches, equal weights. Weak panel uses the 12 thin and queue-pressure matches |
| Solo nominal | All seven `sim.scenarios.TUNE_REGIMES`, `perturb=none` | 7 equal |
| Solo stress | Same seven, `perturb=stress` | 7 equal, reported separately |
| Execution stress | `jump_reversal` vs Tight with focal `slow_feed`, `queue_pressure` vs Tight with focal `slow_cancel`, both seats | 4 equally weighted matches, separate from primary |
| Final transfer only | Same four core regimes × one held-out rival × both seats | 8 equally weighted matches, separate gate |

Use `phase4.rule_bots` definitions with the reference configuration. Tight is S0 with h0=1, val_s1 is S1 with h0=2 and η=.25. Improver uses the original research factory. Phase 4 has already disclosed those behaviors. Keep its own test-only restrictions intact. Check 3 uses a **new** rival for transfer. Define a deterministic, one-lot, age-based market maker that joins both displayed touches at entry, keeps a confirmed passive quote within one tick of its side's touch for up to 1 second from send, then rejoins. Withdraw the inventory-increasing side at |q|≥5. Use the same gate and drain, no self identification or hidden state. Freeze this factory before selection. Unit-test on fabricated views only until final. Never tune against transfer results. Keep stress latency attached to focal role on seat swaps. Report additional multi-agent games only in a separately registered future study if the official format requires them.

### Reservations and lock

These inclusive blocks are **proposed**, unclaimed. Inventory every prior phase, demo, smoke, pilot, validation, published reserve, bootstrap, optimizer, run directory and registry available locally. Include abandoned and unopened claims. Preserve the entire 410001–490020 historical region and 495001. Never treat an absent run directory as proof of freshness. If there is any conflict, shift the whole proposed allocation by successive 100000 blocks to the first auditable free block **before playing**, then persist the actual allocation. Document unobservable external runs. If local freshness cannot be established, stop evidence collection.

| Purpose | Inclusive seeds | Usage |
|---|---|---|
| Debug / parity | 810001–810020 | Fixtures, smoke and paired interventions only |
| Development | 811001–811040 | Only selection set |
| Pilot | 812001–812040 | Paired dispersion and cost |
| Validation | 813001–813240 | First N, once |
| Final | 814001–814240 | First N, once after pass |
| Statistical RNG | 815001–815010 | One fixed stream per stage, record mapping |
| Future fit, calibration, optimizer | 816001–816200, 817001–817080, 818001–818005 | Quarantined, unused here. Any extension needs fresh selection and judge blocks |

Store append-only claims outside deletable run output in a shared repository-level state location, with explicit override for shared checkouts. Guard overlap check and reservation under one exclusive lock. Normalize numeric intervals independent of study name. Mark an opening spent **before** the first episode. Seal canonical sorted JSON of source snapshot including untracked implementation, lockfile, config, thresholds, bootstrap settings, seed list, bundles, rivals and task order. Disallow changes mid-stage. Use one writer, fsync and atomic rename. Resume only missing verified tasks under the identical stamp. Fail on duplicate or corrupt shards, digest drift, abandoned split reuse, overlapping endpoints and concurrent claims. Never weaken old registries. Changes to report output alone must not invalidate source hashing.

## 4. Precision, time and stopping

Use the paired seed SD from 40 pilot seeds, never the pilot mean for selection. For linear statistics compute SD on the per-seed panel differences. For each confidence requirement size on its own panel, then take the maximum across them. For each planning contrast use `ceil(((1.96+0.842) × sd / gap)^2)`. Use gaps .05 for weak points, 2 ticks for own profit, 5 for margin and ES, .05 for overall points, .25 lots for RMS. For nonlinear ES use SD of bootstrap differences times √40 as an approximate effective SD. Size for the primary and confidence floors in §5. Set N to the maximum and at least 120. If N>240, variance is undefined, or the available budget cannot support both stages, stop as **insufficient precision/budget**. Never cap N then claim adequate power. This is planning for one contrast at a time. It does not guarantee joint power or passing a point threshold. For example SD=.20 and gap=.05 needs 126 seeds. At 120 seeds solo stress has 840 observations and 42 tail equivalents, still only 120 independent clusters.

Budget before debug and measurement overhead is 9,760 development episodes (6×42−8 per seed), 3,360 pilot, 84N validation and 100N final. At N=240 that is **57,280** episodes. Cap debug and replay at 720 additional episodes. Phase 4 reported 17.4 process hours for 82,000 training episodes, about .764 process seconds each. At that rate 58,000 is 12.3 process hours, roughly 1.95 h at its observed parallel efficiency on nine workers. Evaluation and training differ. Reforecast from a timed debug batch with both solo and matches, include bootstrap, I/O, memory and available workers. Default ceiling 3 wall hours for simulation and statistics, at most 9 workers. Check remaining budget before each stage. No outcome-based peeking or partial gate on timeout. A new, larger study requires a separate plan.

## 5. Decision contract

All changes Δ are candidate minus S5H on matched cells. Compute each draw by sampling entire seeds with replacement, preserving multiplicity and all paired cells. Use 10,000 common draws per stage. L and U are the 2.5th and 97.5th percentiles of paired bootstrap estimates using linear interpolation. Print estimates, both bounds, units, counts and raw metrics. For development, pilot, validation and final use statistical seeds 815001, 815002, 815003 and 815004 respectively, plus any allocation shift. One directional primary claim. The other requirements are conjunctive safeguards. No compensating across failures. Use Holm correction for any additional formal family of claims, label all slices exploratory otherwise.

| Applies at validation and final unless specified | Required result |
|---|---|
| Integrity and safety | Exact complete manifest for all policies and rivals, every episode scorable with checks>0, clean, book conserved, zero hard/gate/violation/integrity/halt/nonfinite events, no invalid order or unreconciled terminal state. Report legitimate post-only rejects and stress-valued residuals separately |
| **Primary** | Weak-panel Δpoints ≥ .050 and L(Δpoints)>0 |
| Core competition | Mean own X>0, L(ΔX)≥−2 ticks, L(Δmargin)≥−5 ticks, L(Δpoints)≥−.05 |
| Concentration | Each core rival and each weak regime separately has estimated Δpoints≥−.05 and ΔX≥−5 ticks. Report worst rival, seat difference and trend |
| Absolute economics | Separately for solo nominal and stress, mean X>0 and L(ΔX)≥−2 ticks |
| Tail | Separately for core and each solo panel, fractional lower ES5≥−200 ticks and L(ΔES5)≥−5 ticks |
| Exposure and liquidity provision | Each of those three panels has mean path RMS≤3 lots, U(ΔRMS)≤.25, mean two-sided uptime≥.50 and mean lots ≥.90×incumbent with positive incumbent lots |
| Latency stress and final transfer | Each applicable panel separately has estimated ΔX≥−5 ticks and Δpoints≥−.05, no safety failures |
| Runtime | Full focal policy decision p99≤1,000 μs on the same host and harness (use the debug benchmark below), deterministic offline replay, pinned one-command sample build and run <180 s. Record loading, throughput, p50/p95/p99, peak RSS, message use, CPU and repetitions |

For the gate use `evaluation.bench._run` with checks=True, the actual BotSpec, mixed regime at nominal load, debug seed 1 as warm-up and debug seeds 2–6 as five separate measured runs (positions within the allocated block). Require nonempty decision samples, report all per-run p99s and require the largest measured p99 to pass. Profile 10× load and memory separately. Use the same host, configuration and background load for every policy. Include the candidate in an offline, one-command research smoke path with a pinned build, separate from the unchanged submission demo. Record clean build and run times for both.

The 5-point target means one more win per 20 decisive matches at unchanged ties. Two ticks is the previous practical profit scale. Five ticks of margin allows a small opponent response, and the ES, activity, RMS and runtime limits retain the Phase 4 discipline. These are local research choices. Do not loosen them to pass. Use **point values in place of L/U only for development**. Missing, NaN, one seed, unbalanced, empty or zero-denominator required metrics mean incomplete. A failed final gate leaves the validation result unchanged and closes the study.

## 6. Commands, tests and completion

Implement this new CLI. Each command checks its prerequisites itself. No automatic opening of final evidence from a test, default demo, report or smoke command.

```bash
export PYTHONPATH=src
export C3_OUT=runs/check3/v1
check3_stage() {
  uv run --frozen python -m aegismm.evaluation.check3 "$1" \
    --config configs/research-check3.toml --out "$C3_OUT"
}
check3_stage preflight
check3_stage smoke
uv run --frozen pytest -q
check3_stage develop
# Continue only on an eligible selection and sufficient budget
check3_stage pilot
check3_stage freeze
check3_stage validate
# Only when validation passes and the seal still verifies
check3_stage final
# Always finish these for completed stages, even on a negative finding
check3_stage report
check3_stage reproduce
make verify
make bench
make docker-smoke
```

- `preflight` audits and reserves. `smoke` uses debug only. `develop` writes the selection seal. `pilot` writes dispersion, N and cost. `freeze` seals the judge manifests. `validate` and `final` reject unauthorized state transitions. `report` and `reproduce` are read-only with respect to evidence, never import the simulator for row-only recomputation. Support a temporary isolated fixture registry in tests. Record a missing Docker daemon as unverified.
- Add `tests/test_check3_{audit,math,policy,causality,evidence,stats,pipeline}.py`. Include hand examples from the math spec, randomized legal views, sequence faults, hidden-state twins, action parity, serialized model corruption, each gate clause failing alone, threshold equality, swapped rivals, race claims, crash recovery, post-freeze mutation and refusal to open final after failure. Test a synthetic passing pipeline through final and exact row-only reproduction without touching any real split.
- Under the run directory write hashes, config snapshot, task inventory, stage status, versioned policy manifests, compressed per-episode rows, attribution summaries, debug traces, timings, bootstrap configuration, full gate JSON and a checksum manifest. Do not store raw training data in a deployment bundle. Research factories must remain distinct from accepted deployment schemas.
- Write `CHECK3_RESULTS.md` with actual commands, version, tests, exclusions, first failure, every attempted arm, effect sizes and intervals, budget, selected or retained policy, skipped stages, limitations and what would falsify the interpretation. Include one worked fill, one cancel race, one losing scenario and one reproducible replay. Record AI-assisted changes and verification for the eventual ≤800-word, eight-section submission and defense. Leave submission files alone.
- Finish with a short diff summary, artifact paths, how to rerun checks, measured bottleneck and eligibility status. Optional A2/A3/B work in the mathematical spec is outside this build. A rigorous negative result completes the assignment research task.
