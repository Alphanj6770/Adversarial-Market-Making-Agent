# Frontend data contract, Phase 3 (schema_version 1)

`make frontend-data` writes these files to `frontend/public/data/phase3/`, next to the unchanged Phase 2 files. They come from
the locked evidence in `results/phase3/`, plus four episodes re-run from fixed seeds.

**The frontend must not compute statistics.** Every number, interval, sentence and pass/fail flag below is final. P&L is in **ticks** per
episode, quantities in **lots**, times in **seconds** unless a name ends in `_us`. All data are synthetic.

Policy ids: `s5h` (promoted, learned), `s6r`, `s7`, `s5d`, `s6a`, `s5m` (other learned), `s4_joint` (incumbent), `s4_tuned`, `s2_fee`,
`s3_alpha`, `heuristic`, `bandit`, `random`. One sentence about each is in `policies.json`.

## Contrast object
Used in `verdict.json` and `robustness.json`. It is the Phase 2 contrast with extra fields.

| Field | Meaning |
|---|---|
| `a, b, label` | the difference is always a minus b; `label` is a question or `a - b` |
| `mean, ci_seed_cluster[lo,hi], ci_regime_stratified[lo,hi]` | as in Phase 2 |
| `ci[lo,hi]` | the wider of the two intervals. **This one governs; show it as the number** |
| `reading` | `higher`, `lower` or `inconclusive`, decided from `ci` |
| `p_seed_cluster, win_frac, n, clusters` | as in Phase 2 |
| `p_holm, survives_adjustment` | secondary contrasts only. When `survives_adjustment` is false, never present the row as a clear result, even if `reading` is not `inconclusive` |

## index.json
`schema_version` (refuse to render if not 1), `phase` (3), `files[]`, `episodes[]` (`id, label, regime, seed, policy, fills, decisions, digest,
terminalPnl`), `episode_note` (show it in the episode picker), `source{git_sha, git_dirty, code_hash, config_hash}`, `synthetic`.

## verdict.json
* Phase 2 fields with the same meaning: `headline{severity, title, text}`, `primary`, `secondary[]`, `note`, `deployment_candidate`, `test_seeds[]`,
  `regimes[]`, `stress_regimes[]`, `units`.
* `promotion{promoted, clauses[]}`; clause: `id, label, observed, required, unit, pass`. `observed` and `required` are display strings.
* `limits[]`: `title, text`. **Always visible beside the headline**, never behind a tab or a collapsed section.
* `plot_domain[lo,hi]`: x-axis range for the forest plot. Contrasts with `bandit` fall outside it: clip them with an arrow at the edge and
  print their value.

## policies.json
`baseline` (`s4_joint`), `candidate` (`s5h`), `score_formula` (caption for J), `markout_horizon_s`, and `rows[]` in display order: `name, description,
is_candidate, is_learned, note` (string or null; show it when present), all Phase 2 policy fields, plus `J` (risk-adjusted score),
`infeasible[]` (reasons; empty = feasible), `messages`, `execution`, `revaluation`, `halted`, `nonfinite`. There is no `markouts` array.

## regimes.json
Same shape as Phase 2: `baseline, policies[], rows[]{name, stress, values{policy}, vs_baseline{policy}}`. The baseline is `s4_joint`.

## distribution.json
`unit`, and two histogram blocks: `pnl` (policies `s5h, s4_joint, s4_tuned, s6r, s2_fee`) and `paired_difference` (`a, b`, one series called
`difference`). A block has `bin_width, bin_start[], counts{series: int[]}` (aligned with `bin_start`, 1,000 episodes each) and
`quantiles{series: {p01, p05, p25, p50, p75, p95, p99}}`.

## robustness.json
`baseline, champion, stress_seeds[2], note`, and `arms[]`: `arm, description, episodes` (per policy), `rows[]{name, pnl_mean, worst5_mean, rms_inv, uptime, J}`,
`contrasts[]` (contrast objects against the baseline). The set of policies differs between arms.

## behaviour.json
* `vs_incumbent`: how often the champion's quote differs from S4's. `override_fraction`, `override_to{behaviour: share of overrides}`,
  `by_regime{regime: override fraction}`, `seeds, episodes, decisions`, `incumbent_recorded_as` (diagnostic, not for display).
  `vs_incumbent_note` is its caption. **This is the headline of the page.**
* `rows[]{policy, switch_rate, share{behaviour: fraction}}`: recorded behaviour names per policy. Show `note` with it. These shares do **not** say
  how often a policy departs from S4.
* `labels{behaviour: text}` and `order[]` (12 behaviour ids).

## training.json
`curve_note` (show it on the chart) and `arms[]`: `arm, description, chosen_form, chosen_form_label, test_combined{pnl_mean, J}`, `networks[5]{network, episodes,
invalid_episodes (null = not recorded), test_pnl_mean, test_J, curve[]{episode, pnl_mean_50, exploration}}`.

## selection.json
* `steps[]{step, seeds (null or [first, last]), decides}`: the order of decisions, for a step diagram.
* `pilot{rows[], chosen, chosen_no_lookahead}`; row: `gamma, lam_inventory, J_mean, J_replicas[], pnl_nominal`.
* `forms[]{arm, rows[]}`: every network, average and gate tried per arm, sorted by J. `champion{name, rows[]}`: the final choice.
  `s4_tuning[]`: the S4 settings tried. Row: `name, J, feasible, infeasible_reasons[], nominal_*, perturbed_*` (`pnl_mean, rms_inv, uptime, worst5_mean`), and
  where it applies `label, chosen`. These are **validation** scores; label them so and never mix them with test results.

## safety.json
`all_clear`, `totals{}`, `rows[]` per policy, `stress_rows[]` per arm and policy. Counters: `hard_violations, gate_violations, violation_events,
integrity_incidents, unscorable, unclean_shutdowns, halted, nonfinite`. Rows also have `episodes, invariant_checks_min, invariant_checks_total, rms_inv,
max_abs_inv, near_limit_frac, uptime, feasible, infeasible_reasons[]`. `latency[]{name, p50_us, p99_us, max_us, n}`, `latency_budget_us`, `latency_machine`.

`feasible: false` (bandit, random) means a policy missed a performance limit. It is not a safety violation.

## h2h.json
`tie_rule, bots[], opponents[]`, and `rows[]` with the Phase 2 fields plus `ours_pnl, theirs_pnl, unseen_opponent`. `scenario` is `equal_latency` or
`ours_cancels_delayed_300ms`. Individual matches are not included.

## provenance.json
`manifest` (seeds, hashes, python, platform), `lock` (what was frozen before the test: `locked_at, code_hash, config_hash, bundles{}, champion, primary,
secondary, promotion, seeds, test_regimes, stress_bounds`), `notes[]` (show verbatim).

## episodes/&lt;id&gt;/
`episode, series, fills, quotes, decisions.json` as in Phase 2, with these differences:

* `decisions[].rlChoice` is null for S4 and when the policy was not asked. Otherwise:

| Field | Meaning |
|---|---|
| `action` | behaviour chosen |
| `incumbent` | the recorded name of what S4 wanted, or null. If both quotes are equal it can be another behaviour's name |
| `overridesIncumbent` | true when the posted intention differs from S4's. **Use this flag, not the names** |
| `scoreKind` | `advantage_over_incumbent`: estimated ticks better than S4, after a disagreement penalty; or `value` |
| `options[]` | `action, score, chosen, isIncumbent` for each distinct legal choice |

* For `s5h`, `quoteSteps` and `s4Choice` are null: show `rlChoice` instead. For `s4_joint`, use `s4Choice`.
* `behaviour.json`: `segments[]{t0, t1, action, overridesIncumbent}` covers the episode without gaps (`action` null = not asked),
  `share{}`, `learned_decisions`, `override_fraction` (null for S4).

Each regime has an `s5h` and an `s4_joint` episode in the same market, so the two can be compared side by side.
