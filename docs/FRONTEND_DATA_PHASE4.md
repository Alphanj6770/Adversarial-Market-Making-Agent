# Frontend data contract, Phase 4 (schema_version 1)

`make frontend-data` writes these files to `frontend/public/data/phase4/`, next to the Phase 2 and Phase 3 files. They are built by `src/aegismm/frontend_phase4.py` from the sealed evidence in `results/phase4/main/`, plus four episodes that are run again from fixed seeds and compared with the stored rows. If `results/phase4/main/report.json` does not exist, no Phase 4 file is written.

**The frontend must not compute statistics.** Every number, interval, sentence and pass/fail flag is final. P&L is in **ticks** per episode, quantities in **lots**, times in **seconds** unless a name ends in `_us` or `_ms`. All data are synthetic. `null` means "not available". Show a dash, never a zero.

The zod schemas in `frontend/src/data/schemas-phase4.ts` are the exact definition. A unit test checks that they drop no published field.

## Two labels every panel needs

**Evidence class** says how far a number can be trusted.

| Class | Meaning |
|---|---|
| `confirmatory` | Locked seeds, opened once, rule fixed before the run |
| `validation` | Decided whether the locked seeds could be opened |
| `exploratory` | Many comparisons on pilot or estimator seeds; suggests ideas only |
| `descriptive` | Opened once under the lock; no decision rests on it |

**Hidden information.** Edge against the true value, trader type, attempted orders and the true queue position exist only inside the simulator. Panels that use them have a dashed border and the "Hidden from the agent" badge. This applies to most of `flow.json` and to `queue` in `estimators.json`.

## Shared objects

| Object | Fields |
|---|---|
| Interval | `mean, lo, hi, level, p, n_seeds, seeds_ahead, sd_paired, effect`. The unit of resampling is the seed. `effect` is the mean divided by the paired standard deviation, or null |
| Contrast | An interval plus `a, b, label, reading` and, for secondary contrasts, `p_holm`. The difference is always a minus b. `reading` is `higher`, `lower` or `inconclusive` |
| Clause | `id, label, observed, required, unit, pass`. `observed` and `required` are display strings |

Policy ids: `s5h` (incumbent), `p4` (best newly trained policy), `s6r`, `s7`, `s4_tuned`, `s4_joint`, `s2_fee`, and the rivals `tight`, `improver`, `refill`. Names and descriptions are in `index.json`.

## Files

**index.json** has the same fields as in Phase 3, plus `labels{policy: {label, description, kind}}` and `behaviour_labels`. `episode_note` says how the replay episodes were chosen.

**overview.json** has `headline{severity, title, text}`, `decision{deploy, retained_incumbent, passed[]}`, `answers[]{question, answer, text, kind, link}`, `episodes{panel: count}`, `sample{pilot_sd, N, half_width, note}` and `units`.

**studies.json** has two studies, `a` (S6R against S5H) and `b` (the best new learner against S5H).
* `validation` and `locked` each hold `split, pass, clauses[], randomized, nominal`. `locked` is null when `opened` is false, and `reason_closed` then says why.
* `rows[]` holds every metric per policy and panel (`rand`, `nom`) from `summary_split`, which is the locked split if it was opened and the validation split otherwise.
* `by_regime` and `worst_case` exist only for an opened study. `worst_case_difference{radius}` is the paired difference of the worst-case means, with `worst_difference`, `lo` and `hi`.

**risk.json** has `panels[]` per study and panel: `points[]` with `efficient_tail_loss` and `efficient_rms` (no other policy is better on both mean and that risk), and `distribution` with histograms of P&L, RMS inventory and largest position. `degradation{study}` compares nominal with randomized markets.

**flow.json** has 19 market conditions in `cells[]`, one row per condition and policy in `rows[]`, and `effects{cell}`, the paired change against `reference_cell`.
* `f_edge + f_reval + f_liq = mean` for every row.
* `by_class{informed, noise, background}`: `attempts` are opportunities, `submitted_share` the part that became orders, `hits_per_attempt` the part that traded with us. `m0_25_lot`, `m1_lot` and `m5_lot` are markouts per lot, and the matching `_coverage` is the share of lots that had a midpoint at that horizon.
* `edge_change_pi0_to_pi50` splits the change of edge into `volume` and `unit_edge`.

**estimators.json**
* `fill{set}.models[]` gives Brier score, log loss, calibration error, `deciles[]` and `brier_difference` against the table in use. The sets are three kinds of held-out episodes.
* `queue{set}` compares the tracked queue estimate and the displayed size with the venue's exact queue.
* `incidence{set}` gives the share of orders filled or cancelled by age.
* `joint{set}` says how often bid and ask fill in the same window. `sizes[]` gives the share of orders that traded at least 1, 2 or 3 lots.
* `toxicity.models[]` scores predictions of a losing fill, `toxicity.horizon_s` seconds after it. `intensity{set}` is the fitted fill rate by distance.
* `economic.panels{none, stress}[]` gives the P&L effect of each change on pilot seeds, with `labels{id}` for display. `s4:no_forecast` is the control without a forecast whose loss labels were also learned without it.

**competition.json** has `payoff{i}{j}` (own P&L of i against j, both seats), `head_to_head[]` with wins, ties and losses, `ranking[]` under three rules, `rank_changes_with_rule[]`, `dominated[]`, `game` (regret and best-response cycles among these policies only), `latency`, `three_way` and `unseen[]` (rivals that no policy was trained against).

**training.json** has one entry per arm with its question, reference arm, `single_J[]`, cost and learning curves, and `table[]` with every form scored on the selection seeds. Show `curve_note` on the chart: the curves do not rank the arms.

**strategy.json** has `observed[]`, `hidden[]` and `items[]{title, formula, text, parameters[]}`.

**provenance.json** has the lock, the manifest without the configuration, decision times, every seed range with its use and state, the append-only record of opened splits (`spent[]` with `kind`, `validation` or `locked`, and `stamp`, the hash of what was tested), and the number of sealed files.

**episodes/\<id\>/** has the same six files as in Phase 3.
