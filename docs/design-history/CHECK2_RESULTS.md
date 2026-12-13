# CHECK 2: results

Answer to `check2.md`, an external AI audit of commit `509cfb3`. Work of 13 December 2026, done by Claude Code.

**Outcome.** S5H stays the submitted agent. The audit's code findings were real in the research and loading code, and are fixed with regression tests in [tests/test_check2.py](../../tests/test_check2.py). Its first strategy idea, an inventory cap for the rejected challenger, is not supported by the stored data. No strategy was trained or promoted, no new seed was used, and the bundle, published results, CI file and `SUBMISSION.md` are unchanged.

**Published results do not move.** `p4 reproduce` recomputes the report exactly from stored rows and replays 48 episodes identically. 204 episodes of six published bundles give identical digests and scores before and after. All 801 tests pass.

## Correctness items

| ID | Status | What was wrong (reproduced on the old code) | Now |
|---|---|---|---|
| C22 | fixed | An episode without a score vanished from paired comparisons, and the interval was computed on the rest. The bootstrap of tail differences did not check that both policies had the same episodes | An incomplete comparison reports `dropped_cells` and has no interval or p-value. Different episode sets are refused. A pilot with invalid episodes cannot size a study |
| C23 | fixed | The promotion gate checked only the candidate. It passed when the incumbent's episodes were unsafe or unscorable, and passed a candidate with infinite P&L | A safety failure of the candidate, the incumbent or an opponent in their matches blocks promotion, and the report names the incumbent when it is the cause. Invalid matches are dropped with their seat-swapped twin. Residual lots are still not a failure |
| C24 | fixed | 5,088 altered but correctly hashed bundles were loaded. Some ended in a traceback (a list as policy name, a number too large for a float). Others loaded with meaningless values: text as a normalizer mean, text as a switch | All end in a `BundleError`. Instrument, switches, selector numbers, the split hash of schema 1 and repeated JSON keys are checked. All published bundles still load |
| C25 | fixed | `FillModel.add` accepted 2 as a label and counted two fills in one window | Labels must be true or false, and a refused one leaves no trace. The estimator is unchanged |
| C26 | no change | The reward convention is documented and was tested in CHECK 1. No new reward is used | none |
| C27 | deferred | The submitted S5H does not use the competition tracker. It must be audited before any policy that does is promoted | Not audited here |
| C28 | fixed in part | The registry already protected validation and locked seeds. A new study could still judge on seeds that the published study had used for training, selection or its pilot | Refused when the configuration is loaded. A larger study framework was not built |

One existing assertion became stricter: an unscorable candidate episode now also fails `interval_above_zero`. One test row gained the P&L column that real rows always have.

## S01: why the challenger failed and why matches are lost

Computed by `PYTHONPATH=src python scripts/check2_diagnostics.py` from published rows. These rows had been examined before, so this is diagnosis, not evidence for a promotion. Intervals are 95 % and resample seeds. P&L is in ticks per episode.

**Tail of the rejected challenger c4_quantile, randomized markets.**

* Its worst 5 % of episodes average −39.2, against −26.9 for S5H: −12.4 [−20.7, −2.1]. The gap is not just noise.
* The tail is not an inventory problem. In those episodes it peaks at 4.4 lots on average, against 4.6 in its other episodes, with RMS inventory 1.78 against 1.91. What differs is the price moving against small positions (−35.7 against +29.7) and almost no spread earned (−0.6 against +81.1).
* It loses to S5H on average only in thin markets: −11.6 [−21.2, −2.0]. Most of its advantage comes from trending markets: +44.0 [+31.5, +56.2].

**Matches.** S5H takes 40 % of the points against the tight quoter but earns 55 ticks more per match. It wins 97 % of the points in trending markets by a wide margin, and loses thin and queue-pressure markets (18 % and 8 %) by about 60 ticks. There the rival quotes tighter and takes more of the flow.

## Strategy items

| ID | Decision | Reason |
|---|---|---|
| S01 | done | Above |
| S02 inventory cap | not now | Bad episodes hold no more inventory than good ones, so a cap would also restrict profitable ones. This is observational; only a new experiment could rule it out. Thin markets are the better target |
| S03, S04 queue-aware and competition-aware quoting | best next experiment | Thin and queue-pressure markets are where matches are lost. Needs a new rule, fresh seeds and its own gate |
| S05, S06 reward for winning, self-play | only if the official score is match points | The scoring rule is unknown. On average S5H earns clearly more than two of these three rivals; against `improver` the lead of 8.8 is inconclusive [−1.6, 19.4] |
| S07, S09, S10 toxicity labels, event-triggered cancels, tail training | deferred | New models or engine behaviour, not safe to introduce on the day of the deadline |
| S08 formula instead of fill counts | only if the coordinator rules out fitted count tables | It would be a new policy needing full validation |
| S11, S12 more stress tests, inspector | deferred | They do not change the submitted agent |
