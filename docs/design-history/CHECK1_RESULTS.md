# CHECK 1: results

Answer to [check1.md](check1.md), which reviewed commit `8259924`. Work of 13 December 2026, done by Claude Code.

**Outcome.** The default command now runs the submitted agent. Every confirmed defect has a fix and a regression test in [tests/test_check1.py](../../tests/test_check1.py) unless another file is named.
S5H stays selected, its bundle is untouched, no locked seed was opened and no published result file was changed.

**The fixes do not change the submitted agent on valid input.** Evidence:

* 204 episodes of six published bundles, alone and against each other, with and without injected faults: identical event digests, scores and counters before and after.
* `make p4-reproduce`: 22 hashes, every statistic recomputed exactly, 48 stored episodes replayed identically.
* All 37 rows of the published Phase 3 match table replayed through the new validity checks: 5,180 matches, none invalid, every number identical.
* The baseline digest `341edfeff374` is unchanged.

## Items

"External" means that only the candidate or the coordinator can close it. All code changes are in commit `b09a463`.

| ID | Status | Reproduction and test | Fix | Effect on S5H or evidence | Remaining risk |
|---|---|---|---|---|---|
| C01 | fixed | `make run` ran five untuned rules. `test_the_demo_runs_the_champion_and_really_infers`, `test_a_wrong_demo_input_stops_before_trading` | `demo` runs S5H, S4 and S2_fee from pinned bundles, replays one episode and plays matches. Any failed check gives a nonzero exit code. The old demo is `baseline-demo` | none | The demo has few episodes and proves function, not performance |
| C02 | fixed | The image had no bundle. `test_the_image_contains_every_bundle_of_the_default_command`, CI | Three bundles are copied into the image, its default command is the demo, and `make docker-run` was added | none | The first pull of the base image depends on the network and was not timed |
| C03 | external | `test_submission_has_eight_sections_and_at_most_800_words` | Repository URL filled in. Final SHA goes with the submission message, because a commit cannot contain its own SHA | none | Roll number, AI tool list and deadline need the candidate |
| C04 | fixed locally | See "Runs" below | CI now runs `make run` and `make docker-run` | none | GitHub CI for the final commit runs only after the push |
| C05 | external | none | Nothing was hidden or renamed. The question is below | none | Eligibility of fitted counts is the coordinator's decision |
| C06 | fixed | Old code: an unscorable position against a rival at −10 gave 4 wins by +10. `test_an_unscorable_match_is_neither_a_win_nor_a_tie`, `test_one_invalid_seat_drops_both_seats_and_nothing_else` | No score, both seats dropped, attempted and valid counts reported, exit code 1 | no published match was invalid | none known |
| C07 | fixed | `test_every_safety_failure_of_either_side_invalidates_the_match` (nine failures, both sides), `test_an_unbalanced_ledger_invalidates_and_residual_lots_do_not` | One list of ten failures in `evaluation/safety.py`, used by the demos and matches. The test suite holds it equal to the Phase 4 gate's list | none | Residual lots are reported and valued with the declared penalty, not treated as an error |
| C08 | fixed | Old code: a bundle of size 2 loaded and traded two lots. `test_unsupported_sizes_are_refused_when_building_loading_and_constructing`, `test_malformed_learned_bundles_are_bundle_errors`, `test_snapshots_are_required_for_both_schema_versions` | Size, hysteresis, child roles and capability declarations are checked. Malformed files give a `BundleError` | all published bundles still load | none known |
| C09 | fixed | Old code: 9 fills in 1 window gave p = 6.05, prior 0 divided by zero. `test_inconsistent_fill_counts_are_refused`, `test_a_frozen_model_ignores_later_changes_of_its_source` | Counts, keys, totals, prior and horizon are checked. The memoized copy owns its counts | probabilities identical | none known |
| C10 | fixed | `test_two_bundles_with_one_policy_id_stay_apart` | The hash is part of the name. The run id covers code, configuration, bundles, rivals and seeds, and is claimed before the first episode. `--versus` plays two bundles against each other | match numbers identical | none known |
| C11 | fixed | `test_seeds_are_spent_by_number_not_by_name`, `test_the_published_registry_protects_the_seeds_that_were_never_opened` | Ranges are compared, a lock reserves its unopened ranges, and a task hash is stored | registry file unchanged | A person can still edit the file. Git history would show it |
| C12 | fixed | `test_of_concurrent_openings_and_publications_exactly_one_succeeds`, `test_a_run_directory_has_one_writer`, `test_a_damaged_registry_keeps_everything_closed` | File lock around check and append, publication that cannot overwrite, one writer per run directory | none | Needs a local file system with hard links and file locks (macOS, Linux) |
| C13 | fixed | `test_a_banned_incumbent_is_replaced_by_the_best_legal_action`, `test_every_mode_plays_only_offered_actions` | Every selector plays only offered actions | S5H bans nothing. **Three of five action ablations in the Phase 4 study change, and so does one conclusion**: in nominal markets S5H does use its width choices. Old and corrected values: [limitations](../PHASE_4_LIMITATIONS.md) | The sealed table keeps the old values. The inspector shows a note |
| C14 | fixed | Old code: a NaN forecast became 0. `test_a_failing_observation_withdraws_live_quotes_and_the_session_stays_clean`, `test_overflow_inside_the_network_is_an_error_even_if_the_output_is_finite` | Non-finite input, activation or score withdraws both quotes and is counted. Programming errors are not caught | none on finite input | none known |
| C15 | not a defect, now documented | `test_the_grouped_reward_is_a_plain_sum_with_a_discounted_bootstrap` | [PHASE_3_MATH.md](../PHASE_3_MATH.md) states the convention with the 6 against 5.23 example. No retraining | none | It is a choice. A fixed-clock objective could train a different policy |
| C16 | checked, documented | `test_actions_with_one_representative_have_one_consequence` (real engine, including the closing rule), `test_slow_averages_survive_a_feed_gap_and_differences_do_not` | Aliases hold without hysteresis, so other settings are refused. Comments now state what survives a feed gap and what the history spacing means | none | The fill averages do not decay during a feed gap. Changing that would change S5H under faults and need new seeds |
| C17 | fixed | `test_bad_match_requests_fail_fast_with_one_line`, `test_other_commands_report_bad_input_without_a_traceback`, `test_meaningless_study_values_are_refused` | Wrong requests and files end with one line and exit code 2. Study values have ranges. A run is replayed with its own stored configuration | none | none known |
| C18 | partly already fixed, two gaps closed | `test_a_lock_that_names_other_splits_is_refused`, `test_selection_refuses_networks_trained_with_another_normalizer` (both in `tests/test_p4_pipeline.py`) | The lock's list of splits must match. New training runs record their input scaling | evidence unchanged | The published study used two source versions, as its limitations say |
| C19 | checked, one part deferred | `tests/test_p4_evidence.py`, 53 browser tests | Match summaries use null instead of NaN | none | `p4_stats.paired` averages the remaining cells if one has no score. It never happened, and such an episode fails the gate anyway. Changing it would change the report format |
| C20 | fixed | `tests/test_p4_evidence.py` | Speed of S5H measured and stated separately from S3. Test count updated | none | Numbers are from one laptop |
| C21 | external | `adapters/official.py` still raises an error on purpose | none | none | No official protocol or scoring rule is known |

## Runs

Apple M4, macOS, Python 3.12, Docker on linux/arm64.

| Check | Result |
|---|---|
| Tests with PyTorch | 698 passed, 0 skipped |
| Tests from a clean clone without PyTorch | 670 passed, 2 skipped, which need PyTorch |
| `make run`, fresh clone, empty uv cache | 16.5 s |
| `make run`, warm | 15.2 s |
| `make docker-smoke`, no layer cache, base image present, `--network none` | 8.3 s build, 16.8 s run. Image 259 MB, no PyTorch |
| `make docker-run` while eight other simulations were running | 46 s |
| `make docker-rl-smoke` | passed, every match valid |
| `p4 smoke`, `p4 reproduce` | passed (114 s, 17 s) |
| Inspector: lint, build, browser tests | passed, 53 browser tests |
| `make bench` with S5H, checks on | 40,166 events/s at 1×, 100,071 at 10×. Decision p99 0.34 and 0.35 ms |
| `SUBMISSION.md` | 792 words, limit 800 |

From `make run`:

    Submitted agent: S5H = s5_hybrid, bundle sha256 9375a0843abcd3f62c8b8f7e94d15ad7dd9abe6adc43f11ebdebd1a69108f6a0
    Recorded episode thin/410018: +88.2 ticks, 98 fills, 466 decisions, 466 network inferences, 223 of them changed S4's quote.
       Replay of 6232 venue commands: OK, digest 271d4e138bf04ae07ce0c157459c1a9eaa743f1f8ed94cd936a2dad3c024e79c
    DEMO PASSED in 15.1s

The digest is the same on macOS and in the Linux container. In the demo S5H loses its few matches against the tight quoter and S2_fee on average. This agrees with the Phase 4 match panel and is printed as it is.

**CI.** The last finished run is [49015267337](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/actions/runs/49015267337), for `8259924`; all four jobs passed. The run for the final commit appears on the repository's Actions page after the push.

## Open questions for the coordinator

1. "Our fill-probability estimator fits counts of completed execution opportunities offline, pools sparse observations hierarchically, and uses the estimates in a real-time optimizer; it does not store predefined outputs or actions. Are fitted binned statistical estimators and frozen learned model parameters permitted under the lookup-table restriction?"
2. Is training before the submission allowed, and does the three-minute limit apply to running the agent on sample data?
3. Is the final commit SHA given in the submission form or message?
4. Is the cutoff Sunday 13 December 2026, 17:00 IST?
5. What are the official venue interface, market rules, limits, fees and scoring rule, and may an adapter be added after the freeze?
