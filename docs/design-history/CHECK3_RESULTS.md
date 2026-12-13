# CHECK 3: results

**Neither rule is eligible. S5H stays the agent.** Two one-tick corrections of the analytical quoter S4_tuned were tested once, on 40 fresh seeds and 9,760 episodes. Neither won more matches than S4_tuned in the two weak markets (thin and queue pressure). The study stopped there, as [check3.md](check3.md) requires. Pilot, validation and final were never opened.

Run on 13 December 2026 from commit `7ccddba` plus the changes described here. Protocol: [check3.md](check3.md) and [docs/CHECK3_PLAN.md](../CHECK3_PLAN.md). Profit is in ticks per episode. A match gives 1 point for a win and ½ for a tie. Brackets are 95% intervals from 10,000 resamples of whole seeds. They are descriptive: the development screen uses point estimates only.

## Result

- **`retain_v1`** keeps a confirmed order at the best price when S4_tuned wants to move it by one tick.
- **`step_v1`** prices a new order one tick better when the queue at the best price is deep.

| Requirement on development | Needed | `retain_v1` | `step_v1` |
|---|---|---|---|
| Realized changes / seeds with one | ≥100 / ≥10 | 23,816 / 40 | 967 / 40 |
| Safety failures, all players | 0 | 0 | 0 |
| **Weak-market points against S4_tuned** | **> 0** | **−0.002** [−0.029, 0.027] | **−0.008** [−0.023, 0.004] |
| Weak-market profit against S4_tuned | ≥ 0 | +2.46 [0.65, 4.32] | −0.62 [−1.10, −0.15] |
| Weak-market points against S5H | ≥ 0.050 | +0.019 [−0.031, 0.069] | +0.013 [−0.035, 0.060] |
| Core tail (ES5) against S5H | ≥ −5 | −11.8 | −14.3 |
| Core inventory RMS against S5H | ≤ +0.25 | +0.95 | +0.98 |

**First failure, both arms: no gain in weak-market points over S4_tuned.** Both also fail the point target against S5H, and the limits on tail change and inventory change on all three main panels. `step_v1` also loses profit against S4_tuned in the weak markets and exceeds the core inventory limit (3.007 against 3.0).

## All policies on the same 40 seeds

| Policy | Core profit | Margin | Points | Weak points | Core ES5 | Solo nominal | Solo stress | Messages |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S5H, the submitted agent | 100.9 | 57.1 | .593 | .494 | −45.7 | 91.5 | 91.5 | 443 |
| S4_tuned, the parent | 110.8 | 71.2 | .609 | .515 | −60.0 | 94.0 | 95.8 | 499 |
| `retain_v1` | 112.5 | 73.1 | .613 | .512 | −57.5 | 96.0 | 98.4 | 480 |
| `step_v1` | 110.4 | 70.7 | .603 | .506 | −60.0 | 94.3 | 95.3 | 500 |
| c4_quantile | 118.7 | 78.3 | .631 | .537 | −35.1 | 100.7 | 99.0 | 555 |
| improver | 67.9 | 71.9 | .698 | .594 | −107.5 | 55.3 | 22.5 | 646 |

`improver` plays only two of the three rivals, so its core columns are not comparable with the others. c4_quantile looks better than S5H here, but it failed its own tail gate in Phase 4 and was declared not selectable before this run. Promoting it now would be choosing after seeing the result.

## Why it failed

**Keeping priority earned a little money but did not change who won.** `retain_v1` changed 2.4% of decisions. Of the 15,583 orders it kept, 7,227 were filled, at an average edge of 0.86 ticks. Its weak-market record was 246 wins and 234 losses, against 247 and 233 for S4_tuned.

**The lost volume has another cause.** The idea was that cancelled orders explain the 47 lots by which S4_tuned trailed Tight under queue pressure in Phase 4. Keeping orders cut cancels there from 248 to 236 per match, but own volume rose only from 183 to 185 lots.

**Stepping ahead was rarely possible and paid badly.** It applied to 0.1% of decisions. 71% of the stepped orders filled, at an average edge of 0.35 ticks, so the better price cost more than the extra fills returned.

**The parent itself is too far from the risk limits.** S4_tuned carries 0.98 lots more RMS inventory than S5H, and the limit is 0.25. A rule that moves one quote by one tick could not realistically close that gap. A future study should start from a parent that already meets the risk limits.

**Markets where `retain_v1` is worse.** Against `improver` in thin markets it scores 0.087 points less than S5H. In balanced markets it earns 4.8 ticks less than S5H. Under slow data or slow cancels it gains nothing against S5H (−0.7 ticks, equal points).

**What would change this reading:** a positive weak-points difference between `retain_v1` and S4_tuned on new seeds. The interval still allows up to +0.027. That is about half the 0.05 target the study set against S5H.

## Worked examples

All use debug seeds. `scripts/check3_examples.py` prints them.

**A fill of a kept order** (queue pressure, seed 810001). At 65.000 s S4_tuned wants to move its bid from 1000 to 999. The order is 0.75 s old, so its bonus is 0.02 × 0.75 = 0.015. Keeping scores 0.0342 and moving scores 0.0395, so the adjusted gain is 0.0342 + 0.015 − 0.0395 = +0.0097 and the order stays. At 65.437 s it buys one lot at 1000 and pays a 0.1 fee. True value is 1000.12, so the edge is +0.02. The public mid price five seconds later is 1001, which makes +0.9 after the fee.

**A cancel race** (queue pressure, seed 810002). The agent is short 3 and sends a cancel for its bid at 17.2500 s. The venue had already filled that bid at 17.2467 s, and the report arrives at 17.2527 s. The pending cancel still counted as a possible buy, so the highest reachable position was −2 before the report and is −2 after it. The venue then answers that the cancel came too late. Nothing is counted twice.

**A losing change** (thin, seed 810013, first seat). The rule keeps one bid at 991 instead of moving to 990. Everything before that decision is identical in both runs. From there the agent ends 20.8 ticks worse, the rival 15.4 better, and the match turns from a win into a loss.

In 24 such one-change replays, `retain_v1` ended better 6 times, worse 7 times and the same 11 times, with a mean of −0.9. `step_v1` found something to change in 9 of 24, with a mean of −1.9. These illustrate the mechanism; they are too few to estimate it.

**A replay anyone can repeat:** `sh scripts/check3_sample.sh retain_v1` must print digest `78760658cb76e1dd` for its first match.

## Audit of older code

Each defect now has a regression test that reproduces it. The original code is untouched, so old results stay reproducible. The repairs are separate research versions that no agent uses.

| Finding | Status |
|---|---|
| C27: a new queue record stores "price is visible" as a trade count | Reproduced and repaired in `agent/check3_tracker.py`. S5H and both rules do not use the tracker. S6 and S7 do, and the effect on their old results was not measured |
| Hazard fit: objective and gradient disagree outside ±30 | Reproduced and repaired in `quant/hazard_v2.py`. Whether a historical fit reached that region is unknown |
| A failed match in one panel also removed valid matches from another | Reproduced. The new evidence code keeps panels apart |
| Missing seat twins and empty evidence could go unnoticed | New code names the problem and refuses a result |
| Seeds could be reused under another name | New append-only register, `state/seed_claims.jsonl`, covers all earlier ranges |
| A cancelled order and its replacement can both fill | Safe: at inventory 8 both fit under the limit of 10, at 9 the replacement waits. Tested in both report orders and with duplicates |

Other queue-tracker behaviour listed in the plan, such as late fills and re-entering visible depth, was only partly tested and stays unresolved.

## Checks

| Check | Result |
|---|---|
| Full test suite | 1,013 passed and 2 skipped without torch; 1,041 passed with it. Before CHECK 3: 773 and 801 |
| Old behaviour | 204 of 204 parity episodes identical. `p4 reproduce`: 22 file hashes, all statistics and 48 replays match |
| Rule switched off | Identical to S4_tuned on every compared episode. The observer changes nothing |
| Development decision | Rebuilt exactly from stored rows without the simulator. A separate script with its own arithmetic gives the same differences |
| Later stages | Pilot, freeze, validation and final all refuse to run. Only the development seeds are marked as opened |
| Synthetic study | An invented market passes every stage through final. Each gate clause was also made to fail alone |
| `make verify`, `make bench`, `make docker-smoke` | All pass. The S5H demo takes 15.2 s, or 16.4 s in the container after a 12 s build |

| Decision time, µs (worst of 5 runs) | p50 | p95 | p99 | Max |
|---|---:|---:|---:|---:|
| S5H | 319 | 337 | 349 | 499 |
| S4_tuned | 100 | 118 | 130 | 143 |
| `retain_v1` | 55 | 69 | 80 | 94 |
| `step_v1` | 54 | 65 | 72 | 7,967 |

The rules are faster than S4_tuned only because they cache its fill table. The single 8 ms maximum of `step_v1` was not investigated. Process memory peaked at about 65 MB. The clean one-command sample takes 1.7 s, or 2.6 s without a package cache. The slowest part of the submitted agent remains its five networks, well inside the 1,000 µs limit.

**Budget.** Simulation and statistics took 584 s of the 3 hours allowed. The smoke stage used 268 of the 720 debug episodes. The examples and manual sample runs added roughly 50. Repeated test runs also use debug seeds and are not counted.

## Limits and disclosures

- **Eligibility is unconfirmed.** S4_tuned, S5H, c4_quantile and both rules use fitted tables of fill counts. Whether the assignment's ban on lookup tables covers them is a question for the organizers.
- The official API, fees, latency and scoring are unknown. All of this is our own simulator.
- Before the seeds were reserved, eight exploratory episodes ran on an old debug seed (410001) to see how often the rules act. No constant was changed afterwards.
- Tests and one sample run also used debug seed 810001 shortly before its reservation was written. Debug seeds never decide anything.
- Coverage counts changes over each arm's whole development panel; the protocol did not say which panel to use.
- While writing the tests, two of my own errors were found and fixed before development opened: the replay check included the venue's closing line, and the gate crashed on a text value instead of failing.
- Runs on other machines cannot be seen by the seed register.
- The decision, inputs, seed claims and tables are in [results/check3/v1](../../results/check3/v1). The episode rows are in `runs/check3/v1`, which git ignores; they are archived on the author's machine and are not in a fresh clone.

**AI assistance.** Claude Code wrote the rules, study code, tests and this report from the protocol supplied by the team. The checks above were run on this machine. Before using this in the submission or the defense, a person should review the two rules in `agent/check3.py` and the gate in `evaluation/check3_stats.py`.

## Run it again

```bash
export PYTHONPATH=src
uv run --frozen python -m aegismm.evaluation.check3 reproduce --out runs/check3/v1   # decision from stored rows
uv run --frozen python -m aegismm.evaluation.check3 report --out runs/check3/v1      # every table, in report/tables.md
uv run --frozen pytest -q tests/test_check3_*.py
uv run --frozen python scripts/check3_examples.py
sh scripts/check3_sample.sh retain_v1
```

The stages were run in the order `preflight`, `smoke`, `develop`, each with `--config configs/research-check3.toml --out runs/check3/v1`. Development cannot be repeated: its seeds are spent.
