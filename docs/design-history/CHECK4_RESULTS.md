# CHECK 4: results

**Verdict: KEEP S5H.** No challenger met every requirement on the development seeds, so the confirmation seeds were never opened and nothing was promoted. Deployment eligibility is a separate question and is **unconfirmed**, for S5H too ([section 9](#9-assignment-compliance-and-open-questions)).

Run on 13 December 2026 from commit `7ccddba` plus the changes committed together with this report. The protocol was fixed beforehand in [check4.md](check4.md), [CHECK4_PROTOCOL.md](../CHECK4_PROTOCOL.md) and [CHECK4_FINAL_AUDIT.md](../CHECK4_FINAL_AUDIT.md). Profit is in ticks per episode. A match gives 1 point for a win and ½ for a tie. ES5 is the mean profit of the worst 5% of episodes. Brackets are 95% intervals from 10,000 resamples of whole seeds. All markets are our own simulator.

## 1. Result

| Name | Policy | Role |
|---|---|---|
| H | S5H, the submitted agent | incumbent |
| C | c4_quantile, unchanged from Phase 4 | challenger |
| M | C, but H takes over while the reachable position is large | challenger |
| MP | M, and H also takes over when a pending cancel overlaps another order on the same side | challenger |
| A, B | S4_tuned and S2_fee | controls, not selectable |

Development used 32 fresh seeds, 11,904 episodes and 21,120 player rows. There were no safety failures of any kind.

| Difference from H | Needed | C | M | MP |
|---|---|---|---|---|
| Core profit | ≥ 2 | +19.0 [15.8, 22.0] | +11.3 [8.7, 13.9] | +8.8 [6.8, 10.7] |
| Core margin over the rival | ≥ −2 | +23.5 [19.0, 28.0] | +13.9 [10.2, 17.5] | +10.0 [6.8, 13.2] |
| Core points | ≥ −0.02 | +0.079 [0.053, 0.104] | +0.063 [0.039, 0.085] | +0.040 [0.014, 0.064] |
| Weak-market points | ≥ −0.02 | +0.100 [0.059, 0.143] | +0.092 [0.057, 0.129] | +0.045 [0.014, 0.078] |
| Core RMS inventory, lots | ≤ +0.25 | **+0.386** [0.317, 0.458] | +0.115 [0.069, 0.164] | +0.114 [0.074, 0.155] |
| Core ES5 | ≥ −5 | −2.8 [−13.0, 8.5] | −0.1 [−9.9, 9.1] | **−8.3** [−13.9, −2.5] |
| Solo nominal ES5 | ≥ −5 | +15.5 [3.6, 29.4] | +14.5 [−0.5, 29.9] | +14.5 [−0.5, 29.9] |
| Solo stress ES5 | ≥ −5 | −4.1 [−26.3, 19.8] | **−7.5** [−21.2, 7.9] | **−13.0** [−26.5, 1.1] |
| Decision p99, µs | ≤ 1,000 | 823 | 447 | **1,116** |
| Rules missed | 0 | 1 | 1 | 3 |

- **C** earns the most and wins the most, but carries too much inventory. CHECK 3 found the same excess (+0.33).
- **M** is the near miss. It fixed C's inventory excess and missed one rule, the solo-stress tail, by 2.5 ticks.
- **MP** is worse than M. Its extra trigger cost profit and points and did not reduce inventory.

The profit advantage of C and M over H on these markets is real evidence. It does not change the verdict: the limits were fixed first, and a risk limit that gives way whenever profit is high is not a limit.

### How firm the tail result is

The tail rule is a noisy test, and that should be said openly. Solo-stress ES5 is the mean of 12 episodes, with a standard error near 7.4 ticks against a limit of 5. From the interval widths and assuming independent panels, a policy truly equal to H would miss at least one of the three tail limits about half the time. So M was **not shown to be riskier than H**. It was not shown to be safe enough, and the protocol puts that burden on the challenger.

**What would change the verdict:** a new, separately registered study of M alone with many more solo-stress seeds. The confirmation seeds 912001–912160 may not be used to rescue M.

## 2. All policies on the same seeds

Core is four markets × four rivals × both seats. Time is seconds per 150 s episode with at least five lots.

| Policy | Core profit | Margin | Points | ES5 | RMS | Time ≥ 5 lots | Drawdown | Lots | Messages | Solo nominal | Solo stress |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H | 104.4 | 43.8 | .555 | −25.1 | 1.98 | 6.6 | 15.1 | 97.0 | 452 | 95.1 | 98.9 |
| C | 123.4 | 67.3 | .633 | −27.9 | 2.37 | 16.1 | 16.3 | 102.6 | 553 | 106.8 | 108.3 |
| M | 115.8 | 57.7 | .618 | −25.3 | 2.10 | 7.6 | 14.6 | 104.3 | 525 | 103.4 | 104.0 |
| MP | 113.3 | 53.8 | .594 | −33.4 | 2.10 | 7.5 | 15.1 | 100.5 | 541 | 103.2 | 104.8 |
| A | 114.2 | 56.8 | .594 | −44.9 | 2.95 | 19.2 | 24.2 | 106.3 | 502 | 99.1 | 105.5 |
| B | 79.0 | 21.2 | .558 | −30.3 | 1.18 | 0.5 | 11.7 | 113.5 | 512 | 79.4 | 74.7 |

Competition under stress, difference from H: C +15.4 ticks and +.139 points; M +13.8 and +.105; MP +8.0 and +.098; B +11.1 and +.148; A +0.6 and +.037.

The controls also fail. A misses seven rules, mainly inventory and tails. B misses seven, mainly profit (−25.4 in core).

## 3. Where the profit and the risk come from

Core profit difference from H, in ticks:

| | Execution edge | of which volume | of which edge per lot | Inventory revaluation | Liquidation | Total |
|---|---:|---:|---:|---:|---:|---:|
| C | +3.9 | +4.4 | −0.5 | +15.1 | +0.1 | +19.0 |
| M | +4.6 | +5.7 | −1.1 | +6.7 | +0.0 | +11.3 |
| MP | +2.8 | +2.7 | +0.1 | +6.1 | −0.0 | +8.8 |

- **C is paid mostly for holding positions in trends.** The trend market gives +53.7 ticks, about 70% of C's average gain, together with +1.14 lots of RMS inventory. Without trends C still gains +7.5 [4.0, 10.9].
- **M keeps the trading gain and gives up more than half of the trend gain (+21.9 against +53.7).** Against C it loses 7.7 ticks [6.0, 9.4] and 0.27 lots of RMS, and halves the time at five lots or more. Without trends it gains +7.8 [4.5, 11.1] over H.
- **Where M failed:** solo stress in the thin market, −3.9 [−13.0, 4.6]. Nine of its 12 worst stress episodes are thin or burst markets.
- **Why MP failed:** in thin markets its trigger is nearly always on, so H decides 77% of the time (21% for M). Against M it loses 2.5 ticks and .047 weak-market points, with no change in inventory and slightly more fills after a cancel request.

**Robustness of M against H, core.** The gain is positive without any one rival (10.1 to 12.9), without any one market (7.8 to 14.3), in both seats (+9.8, +12.9) and in both trend directions (+22.8, +20.4). Leaving out any one seed gives 10.8 to 11.9. It is weakest against `improver` (+6.7, +.010 points) and in balanced markets (+2.6 [−1.5, 6.6]).

**Extra costs.** Charging up to 0.10 more per lot and 0.05 per message on the same trades leaves the profit ranking C, M, A, MP, H, B unchanged. C's lead over H falls from 19.0 to 13.4, M's from 11.3 to 7.0.

**Diagnostics (1,024 episodes, 16 seeds each, decide nothing).**
- *Background size against cancel delay:* no clear interaction for any policy; every interval includes zero. MP's trigger never fired without the added cancel delay.
- *Price jumps and changing markets, against `improver`:* M is +2.3 [−5.1, 10.2] after jumps and −2.3 [−10.7, 6.1] when the market type shifts. C is −5.0 [−15.0, 5.1] on shifts. All policies win few of these matches (0 to 22% of points).

## 4. Candidates and the mathematics

**Handoff rule.** Let `q` be inventory and `ub`, `ua` all buy and sell lots that can still execute, including sent orders and orders with a pending cancel. The reachable range is `[q − ua, q + ub]` and `r = max(|q − ua|, |q + ub|)`.

- H takes over when `r ≥ 5`. MP adds: a cancel is pending on a side that still has another executable lot.
- C returns after two consecutive eligible decisions with `r ≤ 3` (for MP also without overlap). The gap between 5 and 3 prevents rapid switching.
- A new feed epoch starts in C, then applies the rule.

Whatever order fills arrive in, inventory stays in that range, because each lot moves it by one and counts once. The trigger uses only the agent's own orders. It is **not** a position limit: H may still add risk, and the hard limit of 10 stays with the separate risk gate.

Both children run as complete policies with their own histories, normalizers, networks and menus. Only the selected one acts. Q-values are never compared or mixed across them.

**Selection rule.** Feasibility comes first. Feasible challengers are then ranked by worst regret over five scaled gains: profit/10, margin/10, points/0.05, ES5/5 and weak points/0.05. This equals the maximum regret over all linear weightings, because a linear function over weights is largest at a corner. Here nothing was feasible, so nothing was ranked.

**Intervals.** A resample takes whole seeds, shared by all policies and panels, so pairing is kept. ES5 is recomputed for each policy in every resample before subtracting.

| Policy | Artifact SHA-256 |
|---|---|
| H | `9375a0843abcd3f62c8b8f7e94d15ad7dd9abe6adc43f11ebdebd1a69108f6a0` |
| C | `114ee0b2282af606abf40b878e56febdc3334875b2f1a297c5129af8b0ae463e` |
| M | `e57f8ab525465fc0b60248a0e61d8d0c1ea428664bb636f6d9933d1e5399de13` |
| MP | `0557c3c1d7f6a54250c3fe18f10fe905344b217d34c1a9d639b6aee78e7a480a` |
| A | `20ab692327ec748f117809605c834e54179d12a66fefdd6dc45004889859e5ba` |
| B | `bc476a8ad2cbb822b91d865e706c398c7a1d53f52df01e6df6a34e3875b06343` |

## 5. Defects found and repaired

Each was reproduced first, on both sides of the book. All involve contradictory messages that our own venue never sends, so no earlier result is affected. After a repair the engine changes no cash, inventory or reservation, stops quoting and asks for a snapshot.

| Defect in the old engine | Now | Test in `tests/test_check4_engine.py` |
|---|---|---|
| A fill worse than the order's limit was booked | refused | `test_a_fill_worse_than_the_limit_is_never_booked` |
| A wrong fee was booked | refused; declared fees and rebates are exact | `test_a_wrong_signed_fee_is_never_booked` |
| A fill after a confirmed empty cancel was booked | refused | `test_a_fill_after_a_confirmed_cancel_is_quarantined` |
| A rejection after an acceptance released the order's reservation | reservation kept | `test_a_rejection_after_an_acknowledgement_keeps_the_reservation` |
| A cancel report nobody asked for released the reservation | reservation kept | `test_a_cancel_report_nobody_asked_for_keeps_the_reservation` |
| A snapshot with another price for a known order passed the audit | refused whole | `test_a_snapshot_that_changes_an_order_is_refused_whole` |
| A snapshot audit did not compare fills and order state | compared at equal positions in the message stream | `test_an_audit_compares_fills_and_state_at_equal_watermarks` |

Legal surprises still work: a cancel report that overtakes the fill it counts, a fill before its acknowledgement, exact duplicates, and every legal ordering of two orders.

Defects in the evidence code, handled in the new CHECK 4 modules so that old studies stay reproducible:

| Defect | Now |
|---|---|
| Wrong types and impossible values passed row checks (`clean="False"`, negative lots, uptime 1.5) | Every field is checked before anything is added up |
| The 20% and 50% informed-flow episodes of one seed shared a key | Flow is part of the episode's identity |
| The time limit was checked only between chunks | Checked before every episode |

**Files.** `agent/engine.py` and `agent/orders.py` hold the repairs. New: `agent/handoff.py`, `agent/composite.py`, the evaluation modules `evaluation/check4*.py`, `configs/research-check4.toml`, two scripts and four test files. The submitted bundle and the default command are unchanged.

**One old test changed its expectation.** The last test in `tests/test_recovery.py` expected a contradictory fill to be booked. The audit requires the opposite, so the test now expects quarantine and has a new name.

## 6. Verification

| Check | Result |
|---|---|
| Full test suite | 1,395 passed with Torch; 1,367 passed and 2 skipped without |
| Repaired engine against the old one | 594 episodes byte-identical, including duplicated and dropped reports |
| `p4 reproduce` | 22 hashes, all statistics and 48 replays match |
| CHECK 3 evidence | 428 files match, decision reproduced |
| CHECK 4 decision | Rebuilt byte for byte from stored rows; 820 files match the manifest |
| Independent recomputation | `scripts/check4_recheck.py` imports nothing from the project; largest difference 1.4 × 10⁻¹⁴ |
| Confirmation after the failed gate | Refuses to run; the seed register shows it unopened |
| Audit probe, before and after | Every contradiction it injects is now refused, on both sides |
| `make verify`, `make bench`, `make docker-smoke` | Pass |
| Container, offline, without Torch | H, C, M and MP give the same artifact hashes and episode digests as natively |
| Policy replay | Same deliveries, same actions, for all six policies |

**Speed.** The one-command demo takes 15.2 s, or 12 s build plus 17 s run in Docker, against the 180 s allowed. Docker's base image was already on this machine.

| | Decision p99, µs | Events/s | Clean sample, s |
|---|---:|---:|---:|
| H | 398 | 37,000 | 3.8 |
| C | 823 | 38,000 | 3.6 |
| M | 447 | 33,000 | 4.0 |
| MP | 1,116 | 33,000 | 4.2 |

These are the frozen values, the worst of five runs with macOS background jobs active. At ten times the message load H processes 99,000 events/s with a p99 of 357 µs.

**MP's latency miss is noise and did not decide anything.** Four of its five runs were at 434–466 µs. Two later re-timings gave a worst run of 1,047 and 450 µs. The recorded value stands, because repeating a check until it passes is not a check. MP also failed two tail rules.

## 7. Evidence and how to repeat it

```bash
PYTHONPATH=src .venv/bin/python -m aegismm.evaluation.check4 reproduce   # decision from stored rows, no simulation
python3 scripts/check4_recheck.py runs/check4/v1/develop                 # independent arithmetic
sh scripts/check4_sample.sh M                                            # one policy, clean environment, all replay checks
```

| What | Where |
|---|---|
| Decision, freeze, inputs, seed claims, all tables | [results/check4/v1](../../results/check4/v1) |
| All rows | `runs/check4/v1`, ignored by git |
| Archive of rows and register | `runs/archive/check4-20261213/check4_run.tgz`, SHA-256 `0e3539c3a18c6011561816a28a9b378f3cbc973d534102e8eb39f7f9b4d97f09` |
| CHECK 3 as it was before any change | `runs/archive/check3-20261213` |

The first two commands need the rows. The archive is kept on the author's machine, so they do not work in a fresh clone. Frozen source: `6a4d1cd4022883ff069948a7c060094ae9875a47523c7636c8a8275eeffb801c`.

**Seeds.** Opened: development 911001–911032, diagnostics 914001–914016 and 915001–915016. Never opened: confirmation 912001–912160. No protected seed of an earlier phase was touched.

## 8. Limits and disclosures

- Debug seed 910001 was used in two sample runs shortly before the seeds were reserved. Debug seeds decide nothing.
- The first reservation was refused because two of our numbers appear in an old test as plain arithmetic. They were never played. The scan now lists mentions in tests and documents separately. Every mention is stored in `preflight.json`.
- M, MP and all limits were designed after seeing CHECK 3 results for H and C. The CHECK 4 seeds are fresh; the ideas are not.
- Three of four rivals are simple rules we wrote. Real opponents, fees, latency and scoring are unknown.
- Intervals cover market seeds. They do not cover retraining or a different simulator.
- Seeds used on other machines cannot be seen by the register.

## 9. Assignment compliance and open questions

**Lookup tables.** The assignment says: "Hardcoded logic, lookup tables, or over-fitted solutions will be disqualified." H, C, M, MP and A all use fitted counts of filled and unfilled orders, grouped in bins. We see them as a statistical estimate that feeds a price formula, not stored answers. Read literally, a binned table could still fall under the ban, and only the organizers can decide. Our reading is not a permission.

**If they say no,** every policy here except B is out, S5H included. B (`S2_fee`) uses a formula and contains no fill table. It had no safety failures and meets the absolute profit, tail and inventory requirements, but earns 25 ticks less than S5H in core. Its tuned parameters would need the same confirmation.

| Requirement | Status |
|---|---|
| One command under 3 minutes | Met on this machine |
| Pinned dependencies, container | Met: lock file and image digest |
| Tests of core invariants | Met |
| `SUBMISSION.md` of at most 800 words, eight sections | Met; checked by a test |
| Roll number in `SUBMISSION.md` | **Missing**; the candidate adds it |
| Final commit hash to the coordinator by 5 PM | The candidate sends it |
| Official tournament interface and scoring | Unknown |

## 10. For the oral defense

- **Why not ship the policy that earned more?** We fixed the risk limits before looking. C exceeded the inventory limit in two separate studies, and 70% of its gain came from holding positions in trends.
- **Why not the near miss?** M missed one of 36 development rules, by 2.5 ticks, on a noisy measure. That makes it the best idea for a next study. Moving the limit afterwards would make every other limit meaningless.
- **What is the handoff?** It looks at the worst position the open orders could still create. At five lots or more the cautious agent quotes until the risk has cleared for two decisions.
- **Why did the second trigger hurt?** In the thin market cancels take long to complete, so H was in control 77% of the time there and removed most of the gain.
- **Why can the two networks not be averaged?** They were trained with different objectives, so a score from one means nothing on the scale of the other.
- **What did the audit find?** The engine trusted contradictory reports from the venue. It now refuses them, keeps the reservation and asks for the true state.
- **Weakest point?** Everything is measured in our own simulator, and whether fitted counts are allowed is unanswered.

## 11. Recommendation

Submit S5H. Include the engine repairs, because they change nothing in normal trading and close real gaps. Ask the coordinator about fitted counts today. After the deadline, if the work continues, test M alone in a new registered study with a larger stress panel.

**Verdict: `KEEP S5H`**
**Deployment eligibility: unconfirmed**, pending the organizers' answer on fitted count estimators.
