# CHECK 1 — Final correctness, execution and submission audit

**Project:** AegisMM — Yubi Problem 3, Adversarial Market-Making Agent  
**Repository:** https://github.com/Alphanj6770/Adversarial-Market-Making-Agent  
**Reviewed revision:** [`825992416363818fad1d33e446cd0dcf09a22341`](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/commit/825992416363818fad1d33e446cd0dcf09a22341)  
**Review date:** 13 December 2026 IST  
**Purpose:** implementation and review handoff for Astra/Codex; not a new strategy research phase.

## 0. Instructions to the implementing agent

Read this file, inspect the actual checked-out commit and working tree, and compare it to the reviewed revision before acting. Read the original `IIT Delhi_Yubi Assignment.pdf`, `README.md`, `SUBMISSION.md`, `docs/PROTOCOL.md`, `docs/tournament.md`, Phase 3/4 reports, the relevant source and tests. Do not assume all findings remain present in a later revision. Do not overwrite candidate changes. Work in small reviewable commits before the official freeze; do not push to the submitted branch after the cutoff.

**Preserve the selected S5H policy and evidence.** Phase 4 challengers failed their declared promotion rules. Do not promote them retrospectively, change acceptance criteria, rerun spent test seeds to select models, change results to fit a narrative, remove safety checks, or rewrite working modules. Focus on the deployment path, invalid input handling, and submission compliance. A behavior-changing fix to the selected policy requires explicit impact assessment and fresh evaluation where appropriate. Published evidence remains immutable and tied to its original locked source; compatibility and reproduction checks are not new out-of-sample evidence.

For each item below:

1. Locate the exact current source and trace callers. Determine whether the item is still applicable.
2. Reproduce a confirmed static defect or audit hypothesis using the smallest failing test before making a fix. Record fixture, expected behavior and observed behavior. For a packaging/compliance issue, reproduce with an actual command or inspect the official requirement instead.
3. Fix the underlying cause, not the assertions. Prefer a minimal change and explicit errors over hidden fallbacks. Run the relevant regression tests and full suite.
4. Record status (`fixed`, `already fixed`, `not reproducible`, `deferred`, `external blocker`), code paths, test names, commands, outputs and whether selected-agent decisions or historical evidence changed. Add genuine AI-generated flaws and their diagnosis to `docs/ai-audit.md`.
5. Stop if an external rule is not known. Never invent the official API, scoring rules, deadlines, or permissions. Ask the candidate/coordinator where necessary.

### Evidence labels

- **Confirmed static:** directly visible in reviewed source; not independently executed by this reviewer. Reproduce with tests.
- **Audit hypothesis:** plausible edge condition or inconsistency; verify before changing behavior.
- **Compliance:** derived from assignment/report/entry-point inspection, not necessarily a software bug.
- **Research limitation:** documented limitation; not grounds to rewrite the agent before submission.
- **External blocker:** resolution depends on organizer information.

### Scope and limitations of this audit

The reviewer inspected the current `main` tree, selected source functions, README, submission report, research reports and the GitHub Actions API. The full suite, Docker build, training pipeline and every frontend page were not independently run or visually inspected. No code has been modified. Findings below do not assert that any published episode was affected unless evidence establishes it. At the latest status check, CI for this revision was still in progress; [run 49015267337](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/actions/runs/49015267337). The previous Phase 3 run [48957108488](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/actions/runs/48957108488) passed, but cannot certify Phase 4. Reported metrics are from committed evidence, not independently measured here.

## 1. Executive assessment and prioritization

The project is already substantial: deterministic FIFO exchange, integer ledger, delayed event transport, independent risk gate, recovery, analytical market making, calibrated fill counts, masked Double DQN ensemble, alternative learning algorithms, attribution, empirical games, locked experiments and read-only Inspector. The reported 554 tests and Phase 4 evidence are valuable. Do not add infrastructure solely to look production-grade. No database, HTTP service or always-on frontend is expressly required for Problem 3.

Phase 3 promoted S5H: 96.1 vs 89.3 ticks per episode over frozen S4, +6.8 [4.8, 8.8], with lower RMS inventory. Phase 4 retained S5H. C4 quantile improved randomized validation P&L (+7.4 ticks; 97.5% CI [3.3, 11.4]) but failed the tail guard (ES5 −39.2 vs −26.9; permitted deterioration 5 ticks). The final locked promotion test seeds were not opened. Neither this outcome nor the weak head-to-head rank is a code defect.

| ID | Priority | Item | Evidence |
|---|---|---|---|
| C01 | P0 | Default `make run` actually runs selected S5H | Confirmed static / compliance |
| C02 | P0 | Docker default, clean checkout, under 3 minutes | Confirmed static / compliance |
| C03 | P0 | Fill submission header and freeze | Compliance |
| C04 | P0 | Final CI and actual reproducibility | Compliance |
| C05 | P0 external | Lookup-table rule clarification | External blocker |
| C06 | P1 | Unscorable legacy matches recorded as valid zero P&L | Confirmed static |
| C07 | P1 | Legacy demo/match incomplete safety gates | Confirmed static |
| C08 | P1 | RL parent size and instrument/child contract validation | Confirmed static + audit |
| C09 | P1 | Fill-model semantic validation | Confirmed static |
| C10 | P1 | Duplicate model identities, hash collisions in match runs | Confirmed static |
| C11 | P1 | Spent seed registry checks names rather than ranges | Confirmed static |
| C12 | P1 | Registry and output concurrency/no-clobber | Audit hypothesis / confirmed check-then-write |
| C13 | P2 | Selector ablation mask bypass | Confirmed static |
| C14 | P2 | Nonfinite observations/inference sanitization | Confirmed static + audit |
| C15 | P2 | RL elapsed-time discount convention | Audit hypothesis |
| C16 | P2 | Feed epochs, observation history and alias equivalence | Audit hypothesis |
| C17 | P2 | CLI input/config validation and error contracts | Confirmed static + audit |
| C18 | P2 | Phase 4 evidence origin/lock and training provenance | Audit hypothesis |
| C19 | P2 | Robustness of stats and frontend data on invalid runs | Audit hypothesis |
| C20 | P2 | Documentation/benchmark accuracy and defense | Compliance |
| C21 | P0 external | Official exchange adapter/scoring | External blocker |

**P0**: complete before submission, except clearly disclosed external blockers. **P1**: correctness hardening; prioritize regression tests and impact on the selected runtime. **P2**: targeted audits; defer changes that would require retraining or invalidate the evidence if not essential for submission. Scope can be narrowed if the cutoff is imminent. Do not treat this as a mandatory feature list.

## 2. C01 — Default run must demonstrate the actual submitted agent (P0)

**Source:** `Makefile: run`, `src/aegismm/cli.py: cmd_demo`, `README.md: Run`.

The default target runs `uv sync --frozen` and `python -m aegismm demo`. `cmd_demo()` constructs `names = ["idle", "s0", "s1", "s2", "s3"]` with untuned defaults and records an S3 replay. It never loads S4 or S5H. This is a concrete usability/submission gap, even though a separate bundle-driven tournament command exists. The evaluator should not need to discover which old research command to execute.

**Fix design:** retain legacy demo as explicitly named baseline/regression demo if it is needed for golden digests; make `make run` invoke a new or extended submission demo. Load the actual frozen champion `results/phase3/selected_bundle.json`; use `load_bundle()` and `BotSpec(..., rl=b.rl)` as in the working bundle execution path. Load S4 from its committed bundle and use a documented fee-aware S2 comparator; do not accidentally fall back to untuned models under tuned names. Use a few representative synthetic scenarios, including informed flow and competition, with explicit demo/debug seeds and published config. The demo is a functionality check, not new evidence. Do not open locked Phase 4 test seeds. Keep the existing integer settlement, risk, replay and liquidation machinery. Include at least one S5H recorded episode and a short head-to-head run if it fits the budget. Print policy IDs, full or short model hashes (full in manifest), source/config hash, scenario assumptions, scores, safety checks, fills, time, and explicit pass/fail. Persist usable logs/CSV/JSON. Ensure safety failure returns nonzero, not a success message. A missing/corrupt bundle must abort with a clear diagnostic. Do not download, retrain, use hidden simulator features in inference, or silently switch to S3.

**Tests / acceptance:** clean checkout `make run` prints `s5_hybrid` or clearly named S5H, uses the expected bundle hash, exercises nonzero eligible RL decisions and genuine inference (not merely loading the file), reports scorable results with invariant checks and valid replay digest; all policies use correct model resources. Test missing file, wrong hash, wrong instrument, zero decisions, invalid result and repeated runs. Compare selected-policy outputs with the existing path on identical config and seed; preserve historical golden regressions. Measure end-to-end wall clock, including setup. If workload cannot fit, reduce number/duration of demo episodes, not the safety checks. Keep longer research commands optional.

## 3. C02 — Docker and cold-start execution (P0)

**Source:** `Dockerfile`, `.dockerignore`, `Makefile: docker-smoke, docker-rl-smoke`, CI, README.

Docker currently copies source/configs/lockfiles and defaults to `demo`; the selected trained bundle is not copied into the image. `docker-rl-smoke` mounts a host bundle and runs `match`, which is helpful but not the default one-command submission. This is not an argument for a server or a database. It is a packaging and evaluation issue.

- Package only the explicitly selected frozen bundle and required comparison artifacts (not the entire multi-MB research tree) in the production image. Use stable relative paths resolved from a known application root, or an explicit environment/config contract. Verify bundle hashes after copying. Keep `--network none` at runtime; allow network only for initial pinned build/dependency acquisition. No PyTorch in runtime image. Preserve base-image digest and lockfile; do not silently fetch `latest` or use unpinned runtime libraries.
- Provide a documented one-command path, e.g. `make docker-run`, building the image then running the submission demo with a writable output mount. Default `docker run` should demonstrate the champion if that is the documented entry point. Do not require npm install or UI build for backend evaluation. Frontend is optional unless coordinator says otherwise.
- Test from a genuinely clean clone, cold dependency cache and both supported architectures if available. Record platform, hardware, network/cache conditions, `time` output, image digest and peak memory. Distinguish cold build from warm runtime. Three-minute requirement applies to end-to-end sample execution; organizer may pre-provision images but do not assume that. Verify output is accessible outside the container if needed.
- Build and run in CI with pinned versions and test `docker run --rm --network none ...` without mounting a model from the host. Document prerequisite Docker/uv installation, no hidden environment variables and expected output directory. Do not claim a universal cold-build time based on one warm cache or unusually fast machine.

**Acceptance:** documented primary command completes within 180 seconds on the declared clean evaluation environment; CI verifies selected policy and replay, no training, no network during runtime, nonzero exit on failure, saved summary identifies the exact bundle. If the full cold build cannot be guaranteed under network variability, disclose measured conditions and provide the reliable prebuilt/pinned local route.

## 4. C03–C05 — Submission compliance, CI and lookup tables (P0)

### C03. Submission header and freeze

`SUBMISSION.md` is now approximately 774 whitespace-separated words (previously 947). All eight sections exist. The actual Yubi brief specifies max 800 words; preserve a margin after replacing placeholders and adding any material corrections. The header still has `Roll: <fill in>`, `Repo: <URL>`, and an unresolved commit SHA. Candidate must fill accurate full name, institution, roll identifier, repository URL, problem number/title and frozen SHA as required by coordinator. Do not invent personal data or a hash. A commit cannot embed its own exact SHA without changing it; ask coordinator whether the final SHA should be given in the submission form/message, or whether a report-SHA convention is permitted. Record the final clean SHA after all changes and pass that exact SHA to the coordinator. Confirm repository access from reviewer account/public view. The brief says Sunday 5 PM IST; verify actual date with coordinator, do not infer a deadline solely from the weekday. Do not push post-cutoff changes to the submitted branch.

Check the AI audit lists every actually used tool (Claude, Antigravity, Codex, Astra/ChatGPT where used), real flawed logic and its regression evidence. Add this audit only if it was actually used; distinguish AI review from implemented fixes. Check report counts, timings, and claims against evidence; do not count a screenshot or a model's assertion as an executed test.

### C04. Exact-commit CI and reproduction

At review, latest Phase 4 CI was in progress. Check all jobs against the *final* SHA: backend, optional RL group, frontend data/lint/build/tests, Docker, Phase 4 smoke and reproduction. Run `make verify`, optional RL pytest, `make rl-smoke`, `make p4-smoke`, `make p4-reproduce`, `make docker-smoke`, `make docker-rl-smoke`, and the new default entrypoint. If a documented smoke accepts failure-to-promote (exit 3), distinguish expected no-candidate selection from an execution failure. Record actual test count and skip count; never say all passed if some jobs are pending. Do not rerun the four-hour Phase 3 or Phase 4 training study just to prove the entrypoint.

Preserve the historical artifacts and locked sources. If a bug fix changes a historical replay, report the divergence and reproduce the old evidence using its archived source. Do not edit golden digests or SHA256SUMS to hide a semantic regression. A bug that affects the selected policy should receive fresh out-of-sample validation if time permits, otherwise explicitly disclose and decide with the candidate. If no behavior changes on the original inputs, demonstrate that with digest/output parity.

### C05. Coordinator clarification: fitted count estimator

The brief says hardcoded logic, lookup tables or over-fitted solutions will be disqualified. It does not define lookup table. `agent/fillmodel.py` stores empirical counts `n_b,k_b` and computes hierarchical smoothed estimates, not predetermined actions. S4 calculates quote values dynamically. This is a legitimate statistical argument but not an official exemption. The model also has a memoization layer (`FrozenFillModel`), and S5H stores neural weights. Explain both honestly. Do not disguise tables or remove documentation to evade a rule.

Send coordinator this question: “Our fill-probability estimator fits counts of completed execution opportunities offline, pools sparse observations hierarchically, and uses the estimates in a real-time optimizer; it does not store predefined outputs or actions. Are fitted binned statistical estimators and frozen learned model parameters permitted under the lookup-table restriction?” Clarify whether preprocessing/training before submission is allowed and whether the three-minute limit applies to inference on sample data (the brief requires end-to-end sample run, not explicitly retraining).

If explicitly disallowed, investigate a regularized logistic/hazard estimator using only causal quote distance, queue size, keep/new indicator, side and other available features. Fit offline with fresh train/validation data, store coefficients, and infer using stable sigmoid, not live retraining. Replacing the fill model can change S4, catalogue actions and RL observations; it is not a drop-in equivalence. Revalidate all affected policies and retrain if necessary. Phase 4 alternative models underperformed: do not claim they are an improvement. If time does not permit, use a separately validated analytical policy if compliant and approved, or ask for clarification. No guarantee of eligibility can be given without the coordinator's ruling.

## 5. C06 — Legacy match scorer treats unscorable episodes as real results (P1)

**Source:** `src/aegismm/evaluation/runner.py: EpisodeSession.finalize`, `evaluation/match.py: run_match`, `cli.py: cmd_match`.

Confirmed static: when residual inventory has no valid reference mark, runner sets `scorable=False`, `pnl=nan`, and placeholder `pnl_sub=0`. The legacy `run_match` immediately subtracts `mine.pnl_sub - theirs.pnl_sub` with no `scorable` check. If ours is unscorable and opponent has −10 ticks, the code counts a +10 tick win; if both are unscorable, it counts a tie. Cluster intervals can include fake observations, and command can return success. This is especially relevant to unseen/stressed books. The newer Phase 4 `match_pairs` already has an invalid-pair handling pattern; compare it before implementing.

**Fix:** define one explicit contract for invalid match results. For a submission smoke, fail closed (nonzero) with reason, seed, regime, seat, affected participant and no valid score. For descriptive research, keep invalid rows as invalid with null scores, count separately, exclude both seat swaps from paired statistics if either is invalid, and report valid/attempted counts. Never replace missing P&L with zero. If there are insufficient valid clusters, report unavailable CI, not a fabricated interval. Preserve exact-subtick tie rule on valid episodes. Distinguish invalid market vs participant safety violation; do not silently exclude the latter from safety audits.

**Regression:** monkeypatch `run_episode` to return one `scorable=False` result and one negative score; assert no win or zero-valued tie, no contaminated CI, nonzero smoke exit. Test both invalid, one invalid seat, all invalid, and valid exact ties. Add deterministic integration fixture with stale/one-sided terminal book and residual position. Existing valid match tables and scores should remain unchanged. Review Phase 3 match runner for the same assumption.

## 6. C07 — Centralize safety checks across execution paths (P1)

**Source:** `cli.py: cmd_demo, cmd_match`, `evaluation/match.py`, `evaluation/runner.py: aggregate, finalize`, `evaluation/p4_stats.py: unsafe`, `evaluation/phase4.py`.

Confirmed static: `cmd_match()` returns nonzero only for own hard and gate violations. `cmd_demo()` checks hard violations, violation events and minimum invariant checks, plus replay, but not all of the safety/validity conditions already available. The older match runner only accumulates hard and gate counters for either participant. The Phase 4 `unsafe()` checks hard, gate, violation events, integrity incidents, halts, nonfinite withdrawals, unscorable, unclean, unconserved and unchecked. A recovery incident may be expected in deliberate fault-injection tests; the appropriate policy must be explicit rather than treating every fault identically or quietly passing.

Design a single result-level safety summary used by submission demo, tournament mock, evidence evaluation and reporting. Map each field from `BotResult` / `EpisodeResult` accurately: position-limit breach, risk-gate breach, invariant failures, integrity incidents, halts, nonfinite withdrawal, `scorable`, `clean_shutdown`, ledger conservation, `invariant_checks>0`, any unreconciled exposure. Decide whether unliquidated inventory is an allowed stress-adjusted outcome or an error under the particular scoring contract; do not confuse terminal stress valuation with ledger inconsistency. Explicitly count live/pending orders at cutoff separately from those after the forced close sweep. Do not report automatic venue sweep as successful agent cancellations. For a fault-injection run, distinguish expected input faults from failures of the recovery mechanism; record expected/observed counts and require successful reconciliation or documented fail-closed outcome.

**Tests:** inject each safety flag independently; verify result invalidation/exit and report reason, including opponent faults without silently calling our bot a winner. Test no invariant checks, inconsistent ledger, lost final report, conflicting report, halts, stale mark and forced close. Match and demo manifest should include safety policy version and actual counts. Do not merely change the stdout wording. Validate that normal demo, match, Phase 4 evidence and existing golden digests remain valid.

## 7. C08 — Enforce the RL bundle execution contract (P1)

**Source:** `agent/bundle.py: _load_rl, build_rl_bundle, _check_venue`, `agent/catalog.py: Catalog.__init__, _effective, quote`, `agent/policies.py: S4.quote`, `agent/engine.py`.

Confirmed static: `_load_rl()` checks all children use `size == 1`, matching decision interval and Q, but not the parent `agent.size == 1`. `Catalog.quote()` uses the parent `v.cfg.size`; `_effective()` and child S4 assume one lot. A correctly hashed bundle with parent size 2, child size 1 can pass this specific contract check and cause two-lot outputs without a corresponding learned fill model or action equivalence proof. RiskGate still limits position, so do not claim a proven position breach.

**Fix:** reject unsupported parent size at build/load and direct CatalogPolicy construction/use before any quote. Also ensure the underlying standalone S4 bundle rejects unsupported sizes at load rather than waiting for first decision. Check children are exactly expected names and role/config semantics (S2_fee child should actually be fee-aware with no forecast/loss, etc.), consistent interval/Q/size, and intended price/fee/instrument semantics; do not require unrelated tuned parameters to match. Validate every capability required by policy schema, including top depth, trade stream, private fills, timestamp semantics and snapshot recovery. `_check_venue` enforces `snapshots` only for schema v2, while v1 builder also declares it: verify and make v1 behavior consistent with declared contract. Reject malformed capability declarations. For actual official adapter, always pass truthful venue capabilities, not `None` to bypass the check. A distinct explicitly validated degraded mode may be supported later; never relabel a degraded policy as S5H.

**Tests:** create a validly rehashed bundle with parent size=2 and children size=1; build/load must fail clearly; same for standalone S4 size 2. Test inconsistent interval/Q, missing/extra child, mismatched instrument and snapshot/depth support for both schema versions. Ensure committed champion, comparison and Phase 4 bundles still load and reproduce on valid inputs. Verify invalid JSON, Unicode/IO errors and malformed nested types become actionable `BundleError` rather than raw tracebacks. Do not change bundle hash algorithm or historical artifacts without a versioned migration.

## 8. C09 — Semantic validation of fitted fill model (P1)

**Source:** `agent/fillmodel.py: FillModel.__init__, add, from_json, merge, p`, `agent/bundle.py`, `agent/catalog.py: FrozenFillModel`.

Confirmed static: deserialization assigns `a`, `n`, `k`, `censored`, `total`, `outcomes` and cells without checking count consistency and valid domain. A content hash proves byte identity, not mathematical meaning. Example malformed model: prior strength 0 and unseen side/distance -> division by zero; `k=9,n=1` -> probability greater than one; negative counts -> nonsensical pooling; duplicate cells overwritten. This is an input validation issue, not evidence that committed counts are wrong.

The estimator is:

```
p_side = (k_s + 0.5)/(n_s + 1)
p_dist = (k_d + a*p_side)/(n_d + a)
p_bucket = (k_b + a*p_dist)/(n_b + a)
```

Require finite `a>0`, exact integer counts (booleans excluded), `0<=k<=n`, valid key `(side, dist, depth_bucket, kept)` with side ±1, distance −1..2, depth 0..2, kept 0/1; reject duplicate keys, malformed row structures, negative/invalid totals and inconsistent label counts. Inspect actual historical schemas for legacy optional metadata/outcomes before imposing total reconciliation; explicitly document compatible defaults. Require positive integer window_ms when provided, match decision horizon, require it for new deployment models. Validate allowed keys on `add` and compatible prior/window semantics on `merge`. Do not clip invalid probabilities to hide malformed input. Verify every computed probability lies in [0,1] and that unseen buckets shrink to appropriate pools. For frozen memoized models, verify mutable source counts cannot silently change cached estimates; consider defensive copy or immutable structure, not a behavioral change to valid data.

**Tests:** malformed count tuples, `a=0`, negative or NaN prior, invalid side/dist/depth/kept, duplicate cell, fractional/bool count, `k>n`, inconsistent censor totals, absent/wrong horizon, old valid artifact, round trip, unseen pool, repeated prediction, mutation after freezing. Assert original model probabilities and selected-agent decisions remain identical on valid inputs. Explain fitted counts and memoization transparently to coordinator; input hardening does not settle eligibility.

## 9. C10 — Repeatable bundle CLI and run provenance (P1)

**Source:** `cli.py: cmd_match, main`, `evaluation/match.py: run_tournament_mock`.

Confirmed static: repeatable `--bundle` names every bundle `bundle_{b.policy_id}`. Distinct S5H and S6R both have `policy_id=s5_hybrid`; they therefore receive the same display identity. `match` directory tag hashes names, config hash, seeds and regimes, not the bundle hashes or full opponent setup/code version. Different weights with same policy ID can collide, or comparisons become ambiguous. This is not proof that single-bundle official demo scores were wrong.

**Fix:** derive unique stable labels from explicit user names or validated bundle hash suffix; reject duplicate labels/artifacts unless intentional duplicate comparison with distinct seats/names. Store full artifact hash, resolved path or portable artifact ID, policy ID, training metadata, engine config, instrument, latency assumptions, opponent config/version, seed set, score version and git/source hash in manifest. Compute run ID from canonical structured data (not concatenated ambiguous strings). Check existing run directory before executing expensive simulations. Preserve no-overwrite behavior; allow an explicit new run output directory or run ID, not silent replacement. If multiple bundles are passed, clarify that legacy `match` evaluates each against built-in rivals, not each other; provide or document the proper pairwise command. Remove dead expression `dataclasses.replace(... ) if False else b.agent`; explicitly state why bundle decision interval is authoritative.

**Tests:** two different hybrid bundles, same policy ID -> distinct names and distinct run IDs; same input -> same reproducible content ID; duplicate label -> clear error; changed bundle weights/config/code/seed/latency -> different ID; existing output fails before simulation. No ambiguous CSV rows. Test actual head-to-head path separately from built-in opponent sweep.

## 10. C11–C12 — Phase 4 seed registry and concurrent writes (P1)

### C11. Seed registry compares split names rather than actual ranges

**Source:** `evaluation/phase4.py: _registry, _unspent, _register, stage_lock`, `evaluation/p4_config.py: check_seeds`, `results/phase4/spent_seeds.jsonl`, README Phase 4 instructions.

Confirmed static: `_unspent(p,splits,stamp)` rejects prior rows if `e["split"] in splits` and stamp differs. `_register` returns if any prior row has the same split name. Registry rows contain a range, but the checks do not compare ranges. README says a new study needs new seed ranges. A disjoint new `validate` range may still be rejected solely because the name already appeared. Conversely a reused numerical range under another split name may not be caught by the historical registry (within-current-config `check_seeds` only checks current splits and hardcoded earlier-phase ranges). This is a future-study reproducibility flaw, not a reason to rewrite the published Phase 4 results.

**Fix:** register a versioned study/run ID and exact opened seed set or interval plus task hash, configuration, policy digest and split purpose. Check numerical overlap against all historical opened evaluation ranges regardless of new split name; allow disjoint new study ranges with same logical purpose. Check new training, selection and validation ranges against previously opened evaluation seeds where protocol requires disjointness. Preserve strict single-opening and resume-under-identical-lock guarantees. For partially opened ranges (`N` subset), conservatively reserve full declared range unless exact task seeds are recorded. Do not retroactively redefine the registry or delete historical entries. Separate debug-only registry and historical migration. Do not open actual locked seeds to test this; use a temporary registry with fake ranges.

**Tests:** same split/new disjoint range accepted; different split/same or overlapping range rejected; same stamp but changed range/tasks rejected; exact interrupted resume accepted; unrelated historical Phase 1–3 ranges rejected; old registry read supported with explicit interpretation; locked test never opened if gate fails. Verify a new study can actually run with genuinely fresh ranges.

### C12. Registry check-then-append and output races

**Source:** `_register`, `p4_config.py: write_bytes`, `phase4.py: stage_lock`, `p4_run.py: run_tasks`.

`_register` checks then appends without an interprocess lock; `write_bytes()` does an `exists()` check followed by writing a shared `.tmp` path and `os.replace`. Atomic replace prevents partial file reads in ordinary single-writer use, but does not itself enforce no-overwrite in a concurrent writer race. `stage_lock` uses O_EXCL for the lock file, but inspect whether lock body publication and archived source writes can race or leave a partial lock on interruption. Existing pipeline may intentionally assume one orchestrator; verify and document. This matters mainly if running multiple concurrent Astra/Codex processes or resuming the same study.

Prefer enforcing single writer for registry/run directory with a real interprocess lock or atomic exclusive claim; serialize registry check+append; use unique temp names and atomic publication that cannot overwrite an existing immutable artifact. Define crash recovery and fsync requirements proportional to local research use. Do not add a distributed database or overengineer. Validate shard stamp/task hash and completeness before reuse; an orphan temp file must not become evidence.

**Tests:** concurrent conflicting registration in temporary directory, concurrent output publication, process interruption after claim and before body, orphan temp recovery, exact identical resume. At most one conflicting run succeeds; no corrupted or overwritten evidence. If concurrency is explicitly unsupported, fail on second writer and document it.

## 11. C13 — Action ablation masks are not enforced by every selector (P2)

**Source:** `agent/selector.py: Selector.mask, choose, _rep`, `agent/catalog.py: Menu`, `agent/rl_policy.py: act, quote`, `tests/test_rl_observations.py`, `tests/test_p4_rl.py`.

Confirmed static: the network selector derives `legal` from the post-ablation mask, but when gated it sets `best = inc` from `menu.incumbent`, even if that incumbent representative is not legal under the ablation mask. Static and heuristic modes resolve aliases without checking bans either. The mask deliberately allows another non-banned ID that aliases the same effective quote; therefore do not assume banning one label should ban all equivalent quotes. Reproduce with a menu where incumbent quote is unique and banned, and an alternative is legal but fails the margin. Expected: select a legal action; current code can return incumbent. The normal selected S5H has no ablation bans, so impact may be limited to research variants.

Define precise semantics: ID ban vs effective-action ban. Apply them consistently across static, heuristic, random, linear, network, gated and training `step` paths. If incumbent is unavailable, use documented legal fallback or score only legal actions; no illegal baseline return. Withdrawal must always be available. Keep lowest-ID tie-breaking deterministic. Validate `CatalogPolicy.act()` on legal choices where appropriate; if callers intentionally act via a nonrepresentative alias, resolve it consistently. Log intended ID, representative and effective quote separately so action attribution remains interpretable.

**Tests:** unique banned incumbent with large margin; alias of banned ID allowed via non-banned action; static/heuristic requesting banned action; only-withdraw legal; direct 25-action catalogue; training and pure runtime parity. Assert `mask[action]` for selected representatives on randomized legal menus. Test the actual ablation policy bundles used in published reports; if affected, annotate precisely which results are impacted and reproduce with archived code. Do not retune the champion to compensate for a change in descriptive ablations.

## 12. C14 — Non-finite observation and numerical failure handling (P2)

**Source:** `agent/observation.py: ObservationBuilder.build`, `agent/engine.py: _view`, `agent/selector.py: normalize, forward, choose`, `agent/rl_policy.py: quote`.

Confirmed inconsistency: the RL policy docstring promises withdrawal for any non-finite value, but the observation builder replaces non-finite features with zero; the engine sanitizes invalid volatility and alpha to priors; `quote()` only catches `FloatingPointError` during `choose`, not `observe`. Missing history deliberately uses zero plus validity bits. A numeric failure should be distinguished from an expected absent observation. Additionally, `normalize` uses `zip`, which truncates mismatched lengths silently, and ReLU can hide a NaN intermediate (`v > 0` false). Large finite weights or inputs may produce overflow during `math.sumprod`, summation or squaring ensemble disagreement; check intermediate values and handling. These are static concerns, not observed failures on the committed model.

**Fix:** explicitly define feature validity and missingness contract. Validate structural feature dimensions and finite inputs/normalizer means/scales, and finite intermediate activations, ensemble deltas and final scores. Avoid silently clipping NaN to finite values. For valid absent observations preserve documented sentinels and existing trained model behavior. For unexpected numerical invalidity, withdraw/cancel through the independent risk path, count reason, and expose diagnostic; if the state itself is unsafe, pause/recover rather than blindly trade. Ensure the guard wraps the entire observation+inference path for numerical errors while allowing programming errors to fail loudly rather than blanket-catching exceptions. Avoid arbitrary changes to the 58-feature schema and pre-trained normalizer; new features need versioned artifacts.

**Tests:** NaN/±inf feature, malformed observation length, invalid normalization, finite input causing overflow, nonfinite hidden layer, ensemble arithmetic failure, missing-history legitimate zeros, no-valid-book path. Test that fail-closed policy sends no new risk and that withdrawal reconciles existing quotes; pending SENT or cancel-pending exposure remains reserved. Check valid inputs yield the original actions, not just similar P&L.

## 13. C15 — RL reward and elapsed-time discount semantics (P2; research audit)

**Source:** `rl/environment.py: TradingEnv.step`, `rl/rewards.py: RewardAccumulator, Potential`, `rl/dqn.py`, `rl/extensions.py`, `docs/PHASE_3_MATH.md`, `PHASE_4_MATH.md`.

The raw wealth increment is exact and telescopes to terminal liquidation P&L. Preserve this invariant. The documented semi-Markov transition combines all intervals between eligible choices and discounts bootstrap by gamma^n. If the intended objective is discounted reward per 250 ms decision clock, the exact grouped reward is:

```
R_i = sum_{j=0}^{n_i-1} gamma^j * r_{i,j}
y_i = R_i + (1-done_i) * gamma^n_i * Q_target(x_next, argmax_legal Q_online(x_next))
```

Current `advance(now)` aggregates undiscounted wealth change, integrated inventory cost and message costs over the entire elapsed transition, while `gamma**clocks` is applied to next-state value. This is a defensible alternative lumped-reward semi-Markov convention if explicitly chosen, but not identical to a fixed-clock discounted objective when n>1. Terminal transition currently returns `clocks=1` despite potentially spanning the final-cancel window. With zero bootstrap, the terminal `clocks` does not change the standard DDQN target; it can matter for diagnostics, other algorithms or a new intra-transition discount definition. For potential-based shaping, check all learners use the same discount in target and shaping, gamma^n, consistent initial potential and zero terminal potential. The telescoping shaping claim depends on these conditions; do not confuse the exact undiscounted raw ledger sum with discounted training return.

**Action:** inspect actual training code for each learner (DDQN, quantile, PPO, discrete SAC), how it stores discount and termination, and whether it intentionally defines rewards at eligible decision boundaries. Write a short note explaining the actual objective and trade-off. Do not retrain immediately merely because an alternative convention exists. If there is a mismatch between intended and implemented objective, design a corrected version with per-clock reward accumulation while preserving a separate raw undiscounted ledger, and use fresh training/validation if deploying it. Test numerical fixture with three skipped intervals, gamma=0.9, rewards 1,2,3, expected grouped discounted reward 1+1.8+2.43=5.23 vs raw 6, bootstrap factor 0.729. Test gamma=1 equivalence, gamma=0, final-cancel interval, no eligible decisions, and potential telescoping on a complete trajectory. Check reward scaling/unscaling for distributional losses, terminal masks, target detachment, no future leakage and inference parity. Do not alter published Phase 3/4 evidence in place.

## 14. C16 — Feed recovery, state history and action-equivalence audit (P2)

**Source:** `agent/engine.py: prepare, _view, _terminal_caps, _reconcile, on_event`, `agent/observation.py: ObservationBuilder, FrameStack`, `agent/competition.py`, `agent/catalog.py: _effective, menu`, `agent/orders.py`, `agent/features.py`.

These are targeted hypotheses, not confirmed failures of the selected strategy. Existing tests cover many lifecycle and causality cases; inspect them before adding duplicates.

### A. Epoch changes and decayed features

On observation epoch change, `ObservationBuilder` clears `hist` and `prev` but does not reset `fill_rate`, `signed` or `v_slow`. During the next eligible decision it skips decay/update because `prev` is None. If the documented contract says all dependent history is invalidated on feed gap, decide which features legitimately survive private/public recovery (e.g. own reconciled inventory) and which must reset or decay across elapsed time. Add epoch tests with nonzero prior flow, long gap, snapshot inventory correction, and subsequent decision. Never construct a delta across incompatible ledger epochs. Changing these features may change selected-policy behavior only during faults; benchmark on fresh fault fixtures and preserve normal-market parity.

### B. History stack time semantics

`FrameStack` stores frames by eligible-decision count using fixed `HISTORY_SPACING`. Comments say frames 1,2,3 seconds earlier; skipped decisions or a changed interval may mean that elapsed wall time is longer. Verify fixed 250ms contract or use timestamp-based retrieval/missingness if claiming exact lags. This arm was not deployed; prefer accurate documentation rather than schema change before submission. Test skipped intervals and epoch reset. Note observation history is not a recurrent neural network.

### C. Effective quote aliasing and hysteresis

`_effective()` voids a side requiring a new order when capacity is zero, unless desired price equals live. Engine `_reconcile()` can keep a less aggressive live quote through `_keep_ok()` hysteresis even when desired price differs; it can also retain SENT orders pending acknowledgment or defer cancellations for token budget. The catalogue's claim that all same-effective-quote actions have identical engine consequences may be false in some combinations. Construct explicit one-lot fixture: live bid, capacity zero, nonzero hysteresis, desired bid within keep band vs withdrawal. Compare actual cancels/submits under identical cloned engine state. If aliasing merges actions with different consequences, refine effective-action computation or constrain the validated catalogue to supported hysteresis/config semantics. Check exact champion config and whether affected cases occur in committed evidence before any change. Preserve position/credit gate authority. Test every pair of aliases on randomized reachable states and compare action sequences/state deltas, not just prices.

### D. Competition tracker and asynchronous events

Prior Phase 4 fixes addressed own fills counted as rival depletion and duplicated queue decrements when trade follows book. Do not redo blindly. Stress equal timestamps, partial fills, duplicate public reports, book sequence gaps, delayed private fills beyond grace, ack/cancel transitions, missing depth and same-price changes. Verify feature values only use delivered history, own size is not subtracted before confirmation, and future corrections do not retroactively change decisions. The competition feature arm did not win; this is lower priority than deployed safety.

### E. Independent risk invariants under unusual input

Review terminal reduce-only semantics: preexisting orders may race cancels, so guaranteed position limit and reduce-only new-risk constraints are distinct. Verify `[-Q,Q]` reachability for all outstanding exposure, including SENT and CANCEL_PENDING; credit reservation with fees/rebates; token bucket tolerances; unknown/duplicate report handling; no use of future simulator truth. Validate exact integer pricing and positive tick/lot constraints. Test zero available credit, partial fill during cancel, simultaneous terminal fills, no snapshot capability, timeouts, and extreme but valid latency. Do not assert strict terminal inventory zero if official or local book cannot absorb it; report residual stress valuation honestly.

## 15. C17 — CLI validation and error contracts (P2)

**Source:** `cli.py: main, cmd_match, cmd_demo, cmd_export`, `Makefile`, configuration dataclasses.

- `--seeds` is an unrestricted integer followed by a list slice. Zero gives an empty match set; negative values slice off the end instead of rejecting; a too-large request silently uses fewer seeds than requested. Enforce positive count within available range, or document explicit behavior, before simulation. Validate nonempty unique regime list and allowed names, trim whitespace, reject duplicate names/seeds that would make clusters or task hashes misleading. Require sufficient independent clusters for a CI or report it unavailable.
- `--untuned s4` uses an intentional thrown ValueError in a generator expression; other unsupported policy IDs may fail later. Give clean usage diagnostics (return 2) for missing bundle, unknown policy, impossible config, malformed bundle and incompatible capabilities. Do not swallow real internal errors as success.
- Repeatable `--bundle`/`--untuned` require unique names (C10). Quote file paths in Makefile targets to handle spaces; do not trust user strings as shell code. Use paths relative to explicit root, not current shell directory implicitly. Ensure output exists checks happen before expensive runs; default demo currently uses `mkdir(exist_ok=True)` with fixed config-derived directory and overwrites evidence, so label it a disposable demo or create distinct run directories with explicit overwrite option. Do not allow a demo to overwrite published research artifacts.
- Check `make frontend-data` and export error handling when source evidence is missing or invalid. Strict JSON: do not emit Python NaN/Infinity as JSON; use null plus availability reason. Check status codes and actionable errors in CLI and UI.
- Inspect `Config` validation and Phase 4 config range validation: known keys alone do not enforce meaningful positive integer training counts, workers, gate bounds, gamma in [0,1], nonnegative penalties, ordered seed ranges and bootstrap levels. Test invalid extremes with minimal fixtures; prefer clear validation over expensive accidental runs. Avoid changing historical valid config defaults.

**Acceptance:** `--help` reflects actual commands; invalid inputs fail quickly with clear diagnostics; valid commands from clean clone generate distinct, auditable outputs. Tests cover boundary values, wrong model, unsupported policy, empty/regime duplicates, duplicate artifact, existing output and normal invocation.

## 16. C18 — Evidence origin, locks, and training provenance (P2)

**Source:** `evaluation/p4_config.py`, `p4_run.py`, `p4_select.py`, `phase4.py`, `p4_report.py`, `rl/p4_train.py`, `results/phase4/main/{lock.json,manifest.json,SHA256SUMS,locked_source.tar.gz}`.

The project already implements substantial provenance checks; preserve them. Review gaps rather than weakening checks to get a green run.

1. `stage_select()` verifies replicas within an arm have identical code/config hashes and settings; published Phase 4 acknowledges two source versions. Ensure normalizer/schema, base bundle hashes, data split and reward settings are explicitly bound to every trained replica and that current selection uses the intended artifact. Distinguish an intentional, reviewed cross-version artifact reuse with parity evidence from a silent mismatch. Do not demand identical source for every arm if the preregistered study explicitly allows reviewed reuse; document code hashes and justification. The c3 tracker fix occurred after its normalization was measured; report that as an experimental limitation, not proof of a numerical defect in S5H.
2. Audit `check_origins`, `verify_lock`, `bundle_hashes`, `plan_tasks` and `run_tasks` against tampering of source, config, model, report, task list, shard rows and output files. Verify the exact locked test splits stay closed after failed validation, and that descriptive flow/match panels are labeled differently. `verify_lock` recomputes expected tasks and checks stored hashes; also check expected set/count of task keys and schema, not just those iterated. Ensure all final artifacts are tied to the corresponding run and archived source. A source guard detects accidental edits; it is not a cryptographic guarantee against someone manually rewriting the registry. No need for a blockchain or remote registry.
3. Reproduction: distinguish file-hash integrity, recomputation of stored statistics, deterministic episode replay, and rerunning training. `make p4-reproduce` claims hashes, stats and 48 replays, not full training reproduction. Verify these claims; retain the 1e−9 platform tolerance only for floating summary values, not exact integer ledger/digest mismatches. If code changes after lock, use archived source for historical reruns and document current compatibility. Check `make p4-reproduce` still passes after nonbehavioral hardening.
4. Record all spent seed ranges and never use Phase 3 test, Phase 4 validation, match/flow diagnostics, or failed candidate results as new independent evidence. A new tournament objective based on observed competition results requires a new study on fresh seeds and a predeclared criterion. Do not open previously sealed Phase 4 final seeds just because a new candidate looks promising unless the original protocol explicitly authorizes it; for a changed design use a new split. Keep published evidence unchanged.

**Tests:** mismatched policy digest, normalizer/schema and configuration, duplicate/corrupt shards, missing/extra task entries, interrupted resume, source mutation during run, report row tampering, archived source reproducibility. Use debug fixtures; do not consume real locked seeds.

## 17. C19 — Statistics and frontend invalid-data behavior (P2)

**Source:** `evaluation/p4_stats.py`, `evaluation/metrics.py`, `evaluation/p4_report.py`, `frontend_data.py`, `frontend_phase3.py`, `frontend_phase4.py`, `frontend/src/data/schemas.ts`, loaders, Phase 4 pages/tests.

- `paired()` drops NaN differences after checking cell coverage. If a seed loses some cells because one arm is unscorable, remaining cells are averaged for that seed, potentially changing the regime weights. Promotion must fail on unsafe episodes; descriptive results should report explicit missingness and paired denominator or require complete seed clusters. Check gate logic and whether both incumbent and challenger need scorable data. For all-invalid rows, `summary` raises `ValueError("no scorable rows")`; choose a documented fail-closed diagnostic rather than incomplete reports pretending success. `boot_metric_diff` checks seed sets, not cell alignment; ensure callers supply correctly paired rows. Check `j_of` and `es5_of` handling of NaN, empty samples, and no valid bootstrap resamples. Avoid changing the published ES5 convention; fractional ES can be reported separately with its definition.
- Audit the Phase 4 18-clause gate: thresholds, candidate safety in all matches, exact positivity, p99 units in microseconds, J formula, tail floor vs margin, and common-rival points. Do not loosen thresholds after failed validation. The interval is over market seeds for frozen policies, not over retrained replicas; descriptive multiple comparisons are not proof of generalization. Distinguish P&L/SD from annualized Sharpe. The P4 report discloses these limitations; ensure UI preserves them.
- Validate frontend data from a fresh checkout; generated files are not in git. Ensure error messages for missing/corrupt evidence, malformed schema, null/NaN values, unavailable intervals and closed locked test panels. Do not compute new statistics client-side or show hypothetical values as measured. Check route navigation, selected-agent labels, units, signs, legends, current/retained vs rejected policies, hidden evaluation-only fields, mobile and desktop overflow. Test actual built site and at least one episode replay. Compare every key displayed number against committed report JSON/CSV; ensure plots use correct policy names and validation vs test labels. Frontend CI was successful at the reviewed status, but reviewer did not independently inspect every visual page. Do not expand UI before fixing execution gates.

## 18. C20 — Documentation, benchmark precision and technical defense (P2)

**Source:** README, `SUBMISSION.md`, `docs/PHASE_4_REPORT.md`, `docs/PHASE_4_LIMITATIONS.md`, `docs/PHASE_4_DEFENSE.md`, `docs/PHASE_4_MATH_AUDIT.md`, `docs/ai-audit.md`, CI logs.

Correct or verify the following in the final write-up:

- The selected S5H uses Phase 3 bundle, not C4 quantile. Phase 4 is an empirical study that retained S5H; avoid saying “Phase 4 model deployed” or “adversarial RL won”. P&L +6.8 ticks refers to frozen S4 comparison on Phase 3 holdout, not retuned S4 or real trading. S5H vs retuned S4 has lower raw mean at lower risk in Phase 3.
- Phase 4 validation is not a locked final promotion test. Final promotion seeds remain closed; flow and competition are descriptive panels. The two randomized validation studies use different seeds; do not mix 94.0 vs 94.1 means in validation B with −1.9 contrast from study A. Use paired intervals for the correct panel. C4 tail deterioration is ~12.4 ticks from unrounded data; 39.2−26.9=12.3 from rounded displayed values, so explain rounding if asked.
- Head-to-head S5H ranks fifth by P&L, last by points among nine in local panel. Improver earns less but wins more; tournament ranking depends on official scoring. Do not claim best-in-field performance. Phase 4 found no policy significantly better at toxicity resilience; P&L falls from 96.3 to 49.3 across informed-attempt shares 0–50%. That is a share of attempts, not necessarily share of executed fills. Separate volume loss, per-lot edge and complete P&L (inventory revaluation/liquidation). Reported queue estimate error is conditional on observed sample, not guaranteed real-world accuracy.
- Phase 4 GLFT, alternative fill estimators, toxicity models, PPO, SAC and history were investigated; many underperformed at tested budget. Population self-play, recurrent models, production multi-lot and official adapter were deferred. Do not claim these are implemented/deployed. The hidden-fundamental reward-shaping arm is training-only; selected policy sees causal delivered features. A learned adversary underperformed random adversarial changes; no minimax convergence guarantee.
- Correct benchmark context: 114k/124k events per second at 1x/10x is S3 analytical benchmark, not S5H throughput. S5H p99 0.36 ms is decision time on Apple M4, not end-to-end exchange latency or hardware-independent bound. 250 ms virtual decision interval differs from actual computation time and network latency. Measure selected policy at 1x/10x if feasible on the final code, record workload/event rates, warmup, repeat variation, memory and stage costs. State whether invariant checks and logging are on. No speed claims from unexecuted tests. Avoid unnecessary native rewrite.
- Count tests accurately (554 is reported at reviewed commit; use actual final pytest collected/passed/skipped). Explain that 82,000 training episodes and 17.4 process-hours are historical offline training, not sample runtime. Phase 4 reproduction check is not a full retraining. Ensure README run commands, docs paths, model hash and artifact availability match final checkout.
- Verify licensing/attribution of external inspirations in `docs/PHASE_4_REFERENCES.md`. Distinguish ideas, adapted code, and independently implemented algorithms. Check copied code/dependencies licenses if any; do not claim provenance without reviewing actual sources.

### Defense preparation (candidate, not more coding)

Be able to derive reservation price and half-spread of Avellaneda–Stoikov, explain fill-count pooling and why it generalizes, define adverse markout signs, derive S4 marginal and joint inventory penalties, demonstrate reachable-position/credit invariant, walk through cancel/fill race, explain the 58 features and 12 actions, derive masked Double DQN target, ensemble disagreement gating and exact raw reward identity, explain why C4 failed promotion despite higher mean, and distinguish offline training from inference. Practice modifying position limit/latency/fees in a supported config; learned bundles pin contracts, so demonstrate safe rejection or use a supported analytical policy rather than pretending a frozen learned model generalizes to arbitrary instruments. Know the official unknowns and why the adapter is not fabricated.

## 19. C21 — Official tournament integration (P0 external)

**Source:** `adapters/official.py`, `adapters/contract.py`, `docs/PROTOCOL.md`, `docs/tournament.md`.

The official adapter raises `NotImplementedError` intentionally because Yubi has not provided the protocol. This is a real integration blocker, not a missing algorithm. Do not invent an exchange API or create an unnecessary HTTP server/DB to claim completion.

Ask coordinator for venue SDK/API and authentication, event schemas and sequencing/snapshots, timestamps, order types/tick size/lot size, fee/rebate convention, position and credit limits, cancel/amend semantics, rate limits, decision timing, instruments and sessions, scoring and tie/invalid-match rules, participant visibility, connectivity and runtime packaging, allowed training/pretrained parameters, and whether code changes/adapters may be submitted separately after freeze. Clarify scoring before optimizing tournament objective. If final challenge uses a separate provided wrapper, integrate through existing normalized event/action boundary and retain the hard risk gate. Obtain one official scored example and reproduce it. Validate with recorded messages and simulated disconnects, stale feeds, duplicate/missing fills, unknown schema, market close and order reconciliation. Do not assume a FIFO venue if actual mechanics differ. Reject incompatible capability/instrument bundles or use a separately validated compatible policy, explicitly labeled.

If protocol still unavailable before cutoff, submit the documented reproducible local solution with external blocker clearly stated; do not represent local tournament-mock as official tournament readiness. Keep candidate artifacts (S5H, S6R, S4_tuned, C4 quantile, etc.) with their actual validation status. No retrospective promotion. No post-cutoff modifications to submitted branch unless organizer explicitly permits a separate live integration process.

## 20. Recommended execution order and final gates

### Work package A — submission-critical (do first)

- C01–C04: default champion demo, Docker packaging, clean timed run, final header and CI. Keep lookup question C05 and protocol C21 with candidate/coordinator in parallel.
- C06–C07: fail closed on unscorable matches and harmonize safety. These directly affect the path graders may execute.
- C08–C10: model contract and semantic validation, unique artifact identity and run provenance. Test committed bundles and unchanged normal outputs.

### Work package B — integrity hardening

- C11–C12: seed registry and no-clobber concurrency using temporary fixtures; no research seeds consumed.
- C13–C17: reproduce selector, numerical, observation and CLI edge cases; fix only verified defects within time budget. Escalate changes that affect champion behavior or require retraining. For ambiguous RL convention, document and defer if unnecessary for submission.
- C18–C20: confirm evidence reproduction and documentation/defense; update frontend only if a concrete mismatch is found.

### Regression commands (adapt to final Makefile)

```bash
# inspect current checkout and ensure expected source is being audited
git status --short
git rev-parse HEAD
uv sync --frozen
PYTHONPATH=src uv run --frozen pytest
# optional training dependencies and smoke only
PYTHONPATH=src uv run --frozen --group rl pytest
make rl-smoke
make p4-smoke
make p4-reproduce
# actual submission path; measure cold/warm separately
time make run
make docker-smoke
make docker-rl-smoke
# new make docker-run or equivalent if introduced
time make docker-run
# explicit bundle tournament
make tournament-mock BUNDLE=results/phase3/selected_bundle.json
# frontend evidence contract
make frontend-data
(cd frontend && npm ci && npm run lint && npm run build && npm test)
# final report word count; leave room for completed header
wc -w SUBMISSION.md
```

Use unique disposable output directories for smoke, tournament and regression reruns; the legacy match refuses existing output. Do not rerun locked studies or replace committed results. The `make docker-run` target above is proposed, not a currently verified command. Run only commands applicable to final code/environment. Record errors and exact outputs, not invented completion status.

### Acceptance checklist

- [ ] Actual final `main` / submitted SHA identified and all changes reviewed.
- [ ] One primary command builds and runs the frozen S5H on representative sample inputs within 180 seconds in declared environment, no training.
- [ ] Docker equivalent runs offline after build, with champion packaged and clear output path.
- [ ] Selected agent hash, inference decisions, risk checks, valid liquidation and replay digest are printed or in manifest.
- [ ] No unscorable/unsafe match becomes a valid win, tie or success exit code.
- [ ] Malformed bundle and unsupported size/capability/count configurations fail before trading.
- [ ] Model identity/run IDs are unambiguous and evidence cannot be silently overwritten.
- [ ] Normal selected-policy behavior preserved or any intentional difference documented, tested and revalidated on fresh data as needed.
- [ ] Original evidence and archived locked source remain intact; reproduction passes or divergence is explicitly explained.
- [ ] All applicable tests and all CI jobs pass on final frozen SHA; actual test count recorded.
- [ ] `SUBMISSION.md` is at most 800 words after real header completion; exact report claims verified.
- [ ] Candidate/coordinator resolves lookup-table ambiguity and official protocol where possible; unresolved issues disclosed.
- [ ] AI audit is accurate; technical defense ready; correct repo access and frozen SHA sent before confirmed cutoff.

## 21. Required handoff output from implementing agent

Produce a concise `CHECK1_RESULTS.md` (or equivalent) with one row per C01–C21:

| ID | Status | Reproduction/test | Fix/commit | Impact on champion/evidence | Remaining risk |
|---|---|---|---|---|---|
| C01 | pending | command output | SHA | none / behavior change | ... |

Include actual final SHA, CI URLs/status, measured cold/warm runtime, test counts and skip counts, example output showing S5H and its hash, bundle validation tests, evidence reproduction result, final word count, and exact unresolved coordinator questions. Do not claim success from static inspection alone. No further research phase is required to close this audit.

## 22. Source pointers

All source paths above refer to the reviewed commit. Use the pinned revision for comparison rather than assuming moving `main` still matches.

- [README](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/825992416363818fad1d33e446cd0dcf09a22341/README.md)
- [Submission report](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/825992416363818fad1d33e446cd0dcf09a22341/SUBMISSION.md)
- [Makefile](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/825992416363818fad1d33e446cd0dcf09a22341/Makefile)
- [CLI](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/825992416363818fad1d33e446cd0dcf09a22341/src/aegismm/cli.py)
- [Phase 3 report](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/825992416363818fad1d33e446cd0dcf09a22341/docs/PHASE_3_REPORT.md)
- [Phase 4 report](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/825992416363818fad1d33e446cd0dcf09a22341/docs/PHASE_4_REPORT.md)
- [Phase 4 limitations](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/825992416363818fad1d33e446cd0dcf09a22341/docs/PHASE_4_LIMITATIONS.md)
- [Assignment PDF in repository](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/825992416363818fad1d33e446cd0dcf09a22341/IIT%20Delhi_Yubi%20Assignment.pdf), pp. 1–4; original supplied assignment also reviewed in prior audit.

**Final recommendation:** prioritize a small, auditable hardening patch and submission compliance over new models. The research is sufficient; the remaining risk lies in default execution, failure handling, model contracts, provenance, and the unknown official tournament rules.
