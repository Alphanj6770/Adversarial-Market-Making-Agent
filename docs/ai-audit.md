# AI assistance audit log

Only incidents that actually happened are recorded. **Tool used:** Claude Code (model `claude-sonnet-5-5`) wrote the
Phase 1 implementation from `idea.md` / `YUBI_MARKET_MAKING_PLAN.md` and the Phase 2 changes from `PHASE_2.md` (an
independent engineering review that was itself checked against the code, not assumed). Add your own review findings
before submission; this log must not be padded.

## A. Flaws in AI-generated Phase 1 code, found by the independent review and reproduced by failing tests

Each was reproduced at baseline commit `e37447c` by a test that failed for the intended reason
(`docs/phase2/2A_failures.txt`), then fixed; the same test is now the regression.

| ID | Flaw in the generated code | Evidence of the flaw | Fix | Regression test |
|---|---|---|---|---|
| P0-1 | Credit check priced every executable buy at the *new* quote and ignored fees: old 1@120 + new 1@100 under 21 000 subticks of credit was approved (needs 22 020) | `assert [SubmitOrder(...)] == []` failed | per-order reservation at its own limit + worst fee, integer arithmetic | `tests/test_credit.py` |
| P0-2 | A lost final ack/fill was invisible; a dropped rejection left an order `SENT` forever; a stale snapshot rolled the ledger back; the fill-sum invariant was skipped after the first reconcile | 4 failing tests | ack timeouts, audited periodic snapshots, submit watermark + rejected rows, generation numbers, bounded retry then halt, baseline-relative invariants | `tests/test_recovery.py` |
| P0-3 | Freshness used receipt age only; duplicate/out-of-order public data was accepted | 3 failing tests | venue-timestamp age, sequence watermarks, gap handling resets flow and censors labels | `tests/test_feature_timing.py` |
| P0-4 | Invalid side/qty/price raised or was accepted (bool, float); a self-cross raised `AssertionError` **after** fills had mutated the book | 5 failing tests | strict validation; atomic self-trade prevention (taker remainder cancelled) | `tests/test_reference_matcher.py` (incl. 25×400-command differential test vs an independent matcher) |
| P0-5 | Invariant checks were off in scored runs (0 violations meant "not run"); selection silently fell back to infeasible; CLI exited 0 on failure; replay accepted unknown rows | failing tests | checks default on and counted; fail-closed selection; exit codes; strict versioned replay | `tests/test_research_gates.py` |
| P0-6 | No config validation (step 0, NaN, overlapping seeds, typo keys); token bucket could overdraw by ~burst and snapshots bypassed it; terminal "reduce-only" ignored pending sells | failing tests | validated dataclasses; hard bucket with cancel reserve; worst-case reachable reduce-only | `tests/test_research_gates.py` |
| P0-7 | `tournament-mock` silently used the latest local run or untuned defaults; `--policy s4` silently fell back to S3; quick and full runs overwrote each other; README said 12 seeds × 3 regimes but the CLI default ran 4 seeds (24 matches) | failing tests + README vs CLI | explicit validated bundle, `ValueError` without a model, unique run ids refusing overwrite, match count asserted | `tests/test_tournament_bundle.py`, `test_research_gates.py` |
| P0-8 | A fill was applied to cash/inventory *before* its order was checked; overfills, wrong side and unknown orders were accepted; a conflicting payload under a known execution id was silently dropped | failing tests | validate-before-mutate, payload-aware dedupe, incident ⇒ pause + snapshot | `tests/test_recovery.py` |
| P0-9 | The mark series kept the old midpoint through a one-sided book; fills before the first mark were mis-attributed (residual 2 ticks); terminal score ignored starting wealth; a missing mark fell back to the hidden fundamental | failing tests | mark validity intervals, exact `first_mark` term, `local_v2` score with W₀, no oracle fallback | `tests/test_scoring_marks.py` |

**Code written by another tool, reviewed before commit.** `evaluation/exporter.py`, `tests/test_export.py` and the `export`
command were written by a different AI coding tool working on the frontend in the same tree. Review findings, all fixed with
tests in `tests/test_export.py`: (1) S4 without a bundle silently fell back to S3 while labelled S4; (2) `--policy` (default
`s3`) overrode a bundle's own policy, so an S4 bundle ran as S3 with S4's parameters; (3) an incomplete attribution was
written as residual 0.0; (4) fills were linked to decisions by counting `SubmitOrder` actions, which breaks when a snapshot
adopts orders (now uses each order's send time); (5) exit code 0 despite hard or invariant violations; (6) silent overwrite
of an existing export; (7) no git SHA or dirty flag in its manifest. Not a defect: its replay-based series and quote
reconstruction follows the runner's timing rules.

**The earlier frontend (another tool), reviewed 2026-12-12.** Its arithmetic was right (bootstrap port, fill
decomposition, a TypeScript replay matching the Phase 2 matcher incl. self-trade prevention; 20 unit tests passed), but:
it displayed only the **retired Phase 1 runs**, so it presented a conclusion Phase 2 showed to be a tuning artifact; its
verdict logic was hard-coded to Phase 1 policy names and would show nothing for Phase 2 evidence; it recomputed statistics
that Python already writes (two implementations that can drift); and its quote waterfall was wrong for `s3_guarded`.
**The last one was my defect, not the frontend's:** `S3Guarded` logged `r` *including* α and the soft penalty and `half`
*including* the fee, while S3 logged them excluded, so any consumer double-counted. Fixed by one `components()` schema for
every policy (`test_reported_components_reproduce_the_quote_exactly`, 15 cases). The backend now exports a precomputed data contract
(`python -m aegismm frontend-data`, `docs/FRONTEND_DATA.md`) so a frontend has nothing to compute.

**Review claim not reproduced:** "IOC orders are not inserted in `orders`, so a duplicate IOC executes twice." The code
already registered IOC ids and rejected duplicates; `test_duplicate_ioc_id_does_not_execute_twice` passed at baseline.
Status NOT_REPRODUCED (the test is kept as a guard).

## B. Errors made during Phase 2 work (all caught before they reached the evidence)

| Date | What the AI wrote | Actual flaw | How it was found | Fix | Regression |
|---|---|---|---|---|---|
| 2026-12-11 | `_terminal_mark` returned the age of a mark as time since its last **change** | A quiet book unchanged for 40 s still has a valid mark but was flagged stale | new test `test_terminal_reference_is_the_last_valid_venue_mark_never_hidden_f` failed (40 s vs 35 s) | age = time since the mark ceased to be valid (0 if still valid at T) | same test, extended with the still-valid case |
| 2026-12-11 | `fit_stage` required every deployable policy (incl. S4) to be feasible | One infeasible S4 aborted the whole fit although another policy was feasible | quick-mode run printed `FIT FAILED CLOSED: s4 ... rms_inventory` | require only that **at least one** deployable policy is feasible; others are flagged non-qualifying | `test_selection_with_no_feasible_candidate_fails_closed` (both branches) |
| 2026-12-11 | Matched baseline `s2_fee` inherited S2's γ and S4 had no γ axis | The matched baseline and S4 were not tuned with the same budget as S2 (S4's inventory penalty was too small to bind, giving it RMS inventory 5 with identical joint/marginal results) | inspecting the quick-mode `fit.json` | the ablation family inherits `s2_fee`'s own tuned γ; S4/S4-joint get a γ grid | none (experimental design); evidence is `validation_grid.csv` |
| 2026-12-11 | `test_forecast_is_frozen_at_decision_time...` expected the post-drop mark | The price drop was delivered **after** H, so the correct m_H was still 100 and the code was right | test failed 0.667 vs 2.667 | moved the drop before H | same test |
| 2026-12-11 | `test_trade_gap...` asserted `... and tv == 0 or tv == 0` | `or` made the assertion vacuous and the zero-volume expectation was wrong (the trade that reveals a gap is kept) | test failed on the real value 5.0 | assert counter == 1 and volume == 5 | same test |
| 2026-12-11 | `test_snapshot_request_respects_the_budget` assumed a submission consumes the last token | The new cancel reserve forbids that, so the budget was never exhausted | test failed | exhaust the bucket explicitly and check refill | same test + `test_submissions_cannot_use_the_cancel_reserve` |
| 2026-12-11 | Edited source files while the full research run was executing | Spawned workers import the edited modules, so the run's recorded code hash no longer matched the tree | noticed after the edit | killed my own run, marked `runs/p2-d69d391e-*/ABORTED.txt`, committed first and relaunched with a clean tree (`git_dirty=false` in the manifest) | the research CLI now re-hashes the code at the end of a run and fails (exit 4) if it changed; this guard later caught a *different* process editing the tree during run 2, which was then re-run from an isolated clone with byte-identical output |
| 2026-12-12 | `check_invariants` summed over every order ever created | Check cost grew with session length: +97 % at 1× and **+215 % at 10×** event load, so scalability claims were optimistic | `make bench`-style profile showed 43 k events/s vs 113 k after the fix | retired-order tally, check is O(active orders) | `test_invariant_check_cost_does_not_grow_with_order_history` (fails on the old code: 15.5× cost for 15× history, measured) |
| 2026-12-12 | `s4_joint` used the Fréchet lower bound P_ba = max(0, P_b+P_a−1) | With that bound the joint penalty is algebraically the sum of the marginals whenever P_b+P_a ≤ 1, so the "joint" variant could never differ from S4 here (identical results on 300 episodes) | identical numbers prompted an algebra check, not a wiring bug | documented as a limitation; not changed (the bound is the conservative choice) | `test_frechet_joint_penalty_equals_the_marginal_sum_when_fill_probabilities_are_small` |
| 2026-12-12 | Report draft said a 10× load "costs about 2.5× the memory" and that S4 was "the least robust under faults" | Both were written from memory and were wrong (memory scales ~linearly with events; `s3_alpha` was lowest under faults, `s2_fee` best) | re-checking every report claim against the evidence files | corrected in `docs/PHASE_2_REPORT.md` | none (documentation); the claims now cite files |
| 2026-12-12 | Reported "alpha beats the baseline by ~20 ticks" (design v1) | An artifact: the tuning grid could not change the quote width, so the fee-aware baseline was one tick wider by rounding | `s2_fee − s2 = −36` in v1 prompted the check; v2 tunes k | design v2, v1 test seeds retired, v1 result reported as an artifact | `results/phase2/run1-design-v1/` vs `run2-design-v2/` |
| 2026-12-12 | Dockerfile change to `uv sync --no-editable` to stop a rebuild at container start | The CLI locates `configs/` relative to its own source file; installed non-editable it resolved to site-packages, silently fell back to default settings and produced a different demo (digest `961b02c31369` instead of `341edfeff374`) | the replay digest printed by the container run did not match | keep the editable install, run `/app/.venv/bin/python` directly (no rebuild, root `/app`) | `make docker-smoke` output must show digest `341edfeff374`. **Open:** the CLI should fail rather than fall back silently when `configs/` is missing |
| 2026-12-11 | Two shell commands containing Makefile text with a recursive delete (Phase 1) or complex quoting (Phase 2) | Refused by the harness safety check; nothing ran | tool error | write files with the file tools; no delete targets in the Makefile | none |
| 2026-12-11 (Phase 1) | `test_vol_estimator...` built midpoints with `int(mid*2)//2` | Truncation made the series constant | first `pytest` run | integer-tick bids/asks | `test_vol_estimator_uses_time_not_event_count` |

### Phase 3 (Claude Code, model `claude-opus-5-5`)

| Date | What the AI wrote | Actual flaw | How it was found | Fix | Regression |
|---|---|---|---|---|---|
| 2026-12-12 | The S4 re-tuning grid varied `w` and `k` | S4 ignores both, so the control was effectively not re-tuned and learning would have faced a weaker opponent | identical scores for different settings in `controls.json` | grid over γ, minimum gain and toxicity cap; controls rerun before any training. J of the control rose from 87.5 to 93.3 | none (experimental design); both runs are kept in `results/phase3/` |
| 2026-12-12 | Selection required every learned arm to be feasible | one infeasible arm aborted the whole stage | end-to-end smoke run | infeasible arms are recorded and barred from being champion | `tests/test_rl_pipeline.py` |
| 2026-12-12 | Decision time was measured while parallel workers were running | p99 reflected CPU contention, not the policy | implausible smoke numbers | separate single-process latency pass | none |
| 2026-12-12 | First version of the causality test rebuilt the event order by timestamp | ties were reordered, so the test failed on correct code | test failure | replay the exact delivered order | `tests/test_rl_observations.py` |
| 2026-12-12 | S6A training did not save its count of invalid episodes | the number is missing from the record | checking replica files after training | disclosed in the report; not fixed, because it cannot be recovered without retraining | none |
| 2026-12-12 | The report said S5H "picks S2_fee 46 % of the time" | When two behaviours give the same quote the first name is recorded, so the figure overstated how often S5H departs from S4 (19 % of decisions) | adding the incumbent to the exported decisions showed overrides in only 12–17 % of them | measured directly by `scripts/behaviour_vs_incumbent.py`; report corrected | `tests/test_frontend_phase3.py` |

## C. Review checklist (what was checked, not incidents)

Cancel releases reservation early (`test_cancel_request_keeps_exposure_until_fills_accounted`, random-interleaving
property test); microprice weights (`wmid = (aB+bA)/(B+A)`); markout uses a future mid at decision time
(`test_future_mutation_leaves_earlier_decisions_identical`, `test_forecast_is_frozen_at_decision_time...`); fee applied twice
(fee-account conservation); same-price FIFO (differential matcher); volatility by event count; A–S spread mistaken for
half-width (`test_as_half_spread_is_half_width_and_zero_risk_limit`).
