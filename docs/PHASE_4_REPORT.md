# Phase 4 report

**No new policy is promoted. S5H, the Phase 3 policy, stays.** Two challengers were tested on fresh seeds under a rule fixed before those seeds were opened. Its limits date from before training; one safety check was made stricter during training. Both failed validation, so the final test seeds were never opened.

The protocol is in [PHASE_4_EXPERIMENTS.md](PHASE_4_EXPERIMENTS.md), the limits in [PHASE_4_LIMITATIONS.md](PHASE_4_LIMITATIONS.md). P&L is in ticks per episode. ES5 is the mean of the worst 5 % of episodes. J is mean P&L less half of any worst-5 % loss, two ticks per squared lot of RMS inventory and 0.01 per fill. Brackets are 95 % intervals over market seeds unless stated. All markets are simulated.

## 1. Main result

| Difference to S5H | Randomized markets | Normal markets | Checks passed |
|---|---:|---:|---:|
| A: S6R, trained in randomized markets | −1.9 [−4.8, 0.9] | +3.6 [1.4, 5.9] | 14 of 18 |
| B: c4_quantile, the best of nine new training recipes | **+7.4 [3.3, 11.4]** (97.5 %) | **+11.1 [8.8, 13.5]** | 17 of 18 |

**Study A answers the open question of Phase 3 with no.** Phase 3 had suggested that S6R is the more robust policy. On fresh seeds it is not better in randomized markets, and its tail there is worse (−55.4 against −45.5). It is better in normal markets.

**Study B is a near miss with a real cause.** c4_quantile earns more than S5H in both kinds of market. Its worst randomized episodes are worse:

| Validation B | Mean | ES5 | RMS inventory | J |
|---|---:|---:|---:|---:|
| c4_quantile, randomized | 101.4 | **−39.2** | 1.90 | 73.5 |
| S5H, randomized | 94.0 | −26.9 | 1.76 | 73.4 |
| S4_tuned, randomized | 104.1 | −45.8 | 2.51 | 67.5 |
| c4_quantile, normal | 106.2 | 10.5 | 1.94 | 97.8 |
| S5H, normal | 95.1 | −1.7 | 1.76 | 87.2 |
| S4_tuned, normal | 99.8 | −23.2 | 2.63 | 73.5 |

The gate allows a tail at most 5 ticks worse. The candidate was 12.4 ticks worse. ES5 over 420 episodes is noisy, but a bootstrap made after the result gives −21.1 to −2.0 for the difference, so the tail is probably worse. J in randomized markets is equal: the extra profit came with extra risk. We did not change the limit after seeing the result.

## 2. What made the new policies better

Selection scores (J, 40 seeds) are optimistic and have no interval. They suggest an order, not an effect size.

* **The mathematical strategy inside the learner mattered most.** Giving the learner the re-tuned S4 as its fallback raised J by 5.1 (c1 to c2). S4_tuned alone also earns more than S5H: +4.9 [2.2, 7.6] and +10.1 [7.4, 12.9] in the two randomized validation panels, with more inventory and a worse tail.
* **Learning a return distribution added 2.7 J** (c2 to c4). Acting on its lower tail did not help. It cost 17 to 19 ticks of mean.
* **c4_quantile does not beat S4_tuned on mean P&L** in randomized markets (−2.8 [−6.7, 1.1]). Its advantage over S4_tuned is lower inventory and a better J.

## 3. Rejected ideas

| Idea | Evidence | Verdict |
|---|---|---|
| Frozen rivals in training (c1) | J −2.2 against c0 | Not useful here |
| Public replenishment and queue inputs (c3) | −0.7 against c2 | Not useful here |
| Four stacked observations (c5) | −2.0 against c2 | Not useful here; GRU not run |
| Potential-based reward using the true value (c6) | +0.1 against c2 | No gain |
| PPO (p1), discrete SAC (p2) | −7.1 and −2.9 against c2, three replicas | Work at this budget, not better |
| GLFT with inventory limit | 15 to 106 ticks below S4 with the same risk aversion | Rejected. It ignores the queue and the book |
| Order-level fill hazard in S4 | −6.4 [−10.2, −2.6] and −6.8 [−10.2, −3.5] | Rejected, although it predicts fills about as well |
| Flow-based, logistic or no loss term in S4 | All lower on mean in stressed markets (−10.6 to −23.3) | Rejected on mean. Better ES5 in normal markets |
| Quoting two lots on both sides (simple S2 policy) | −8.0 and −12.9 | Rejected |

## 4. Informed flow

S5H loses P&L steadily as the share of informed attempts rises.

| Informed share of attempts | 0 % | 5 % | 20 % | 50 % |
|---|---:|---:|---:|---:|
| S5H | 96.3 | 89.4 | 77.8 | 49.3 |
| S6R | 98.2 | 94.9 | 82.5 | 53.4 |
| S4_tuned | 89.9 | 82.0 | 70.2 | 44.0 |
| c4_quantile | 97.4 | 93.8 | 83.0 | 53.9 |

* Of the edge S5H loses between 0 and 50 %, about two thirds (30.4 of 44.7 ticks) is lost volume and one third is a worse edge per lot. Informed traders replace noise traders, so there is less harmless flow to earn from.
* No learned policy loses significantly less than S5H from this change. None is shown to be better at detecting toxicity.
* High volatility hurts most. S5H falls from 77.8 to 25.0.

## 5. Estimators

* **Queue position.** The tracker is wrong by 0.28 lots on average on S4_tuned's own orders. The displayed size is wrong by 2.49.
* **Fills.** Dropping cancelled orders would overstate the chance of a fill: within 2 s, 75 % instead of 31 %.
* **Joint fills.** Bid and ask fills are close to independent inside an episode. The covariance interval contains zero in two of three samples. Ignoring joint fills overstates S4's inventory cost by at most 0.0015 ticks.
* **Toxicity.** Predicting which fill will lose is barely possible. The best Brier scores are 0.245 against 0.247 for a constant. The two-state filter is not shown to beat the constant.

## 6. Competition

Each pair played 240 matches, with seats swapped, on 30 seeds. This panel was not part of the promotion rule.

| Policy | Mean own P&L | Rank by P&L | Points per match | Rank by points |
|---|---:|---:|---:|---:|
| c4_quantile | 113.5 | 1 | 0.565 | 2 |
| S4_tuned | 102.2 | 2 | 0.465 | 6 |
| S7 | 101.0 | 3 | 0.484 | 4 |
| S6R | 100.1 | 4 | 0.477 | 5 |
| **S5H** | **97.0** | **5** | **0.433** | **9** |
| Improver (simple rule) | 66.8 | 7 | 0.625 | 1 |

* **S5H, the policy we keep, is weak head-to-head.** It loses to c4_quantile by 17.8 ticks [13.3, 22.2] and to S4_tuned by 10.2 [5.5, 14.6], and it ranks last of nine by points.
* c4_quantile earns the most against every opponent in the list. It still loses more than half its matches to the two most aggressive price cutters, `tight` and `Improver`, while earning more on average.
* The ranking depends on the rule. Improver wins the most matches and ranks seventh by P&L.
* A rival that cuts prices by one tick costs S5H about a quarter of its P&L (75.2 against 103.1 when it plays itself).

**What this means for the tournament.** The promotion rule protects the tail. A tournament that ranks by profit against other bots may reward something else. If the official rules do, c4_quantile is the natural candidate to test next, on fresh seeds and with that scoring rule. These results alone do not justify the switch.

## 7. Safety and speed

* No breach of a position limit, invariant, ledger or event-integrity check in validation, flow or matches.
* 99th percentile decision time: 0.36 ms for S5H, 0.34 ms for c4_quantile. The decision interval is 250 ms.
* `make bench` with S5H, the submitted agent, and all checks on (measured 13 December 2026): 40,000 events per second at normal load, 100,000 at ten times the load, 99th percentile decision 0.34 and 0.35 ms, peak memory 2 and 12 MB. Network inference dominates: the number of decisions is fixed by the clock, so more messages per decision raise the rate.
* `python -m aegismm bench --policy s3`, the analytical policy, with all checks on: 114,000 events per second at normal load, 124,000 at ten times the load, 99th percentile decision 0.044 ms. The checks cost about a fifth of the run time.
* Training spends 69 % of its time in the simulator, 16 % in gradient steps and 4 % in choosing actions. No single function takes more than 3.2 %, so rewriting one hot loop in a faster language would not help much. Even a free simulator would speed training up by at most 3.2 times. Fast approximate pretraining was therefore not built. (`results/phase4/training_profile.json`, 40 debug episodes)
* Training all arms took 17.4 hours of process time for 82,000 episodes.
* The published files reproduce: hashes, every statistic, and 48 replayed episodes.

## 8. What we would do next

1. Aim at the tail of c4_quantile directly, for example with a tighter inventory cap in volatile markets, and validate on new seeds.
2. Run self-play as a new study. The match panel met the condition for it (see [PHASE_4_EXPERIMENTS.md](PHASE_4_EXPERIMENTS.md)).
3. Choose the gate again once the official scoring rule is known.
