# Phase 3 report: does learning when to switch quoting behaviour help?

**Yes, modestly, in this simulator.** The learned policy S5H chooses among 12 fixed quoting behaviours. On 1,000 unseen test episodes it
earned **6.8 ticks more per episode than the frozen S4_joint** (95 % CI [4.8, 8.8]; 96.1 against 89.3) with lower inventory and a
better tail. It passed every clause of the promotion rule fixed before the test, so it replaces S4_joint as the selected policy.

Four results limit that claim:

1. **Re-tuning S4 earns at least as much raw P&L.** S4_tuned made 98.7. S5H is better only after adjusting for risk.
2. **The gain was not seen in randomized markets.** There the difference was −0.9 [−3.4, 1.7], which is inconclusive.
3. **It comes from combining five networks.** Each S5H network alone earned 87 to 90, about the same as S4_joint.
4. **Adversarial training showed no benefit,** but the learned adversary was too weak for a strong test of the idea.

All data are synthetic. Nothing here is evidence about real markets or the official Yubi scoring. P&L is in ticks per 150 s episode.

## 1. What was compared

| Policy | Description |
|---|---|
| s2_fee, s3_alpha, s4_joint | frozen Phase 2 policies; **s4_joint is the incumbent** |
| s4_tuned | S4 re-tuned on the Phase 3 validation seeds |
| heuristic, random, bandit | switching by a tuned rule, at random, or by a linear model of immediate reward |
| s5m | the S5H network trained with no lookahead (discount 0) |
| **s5h** | Double DQN choosing among 12 behaviours |
| s5d | the same learner choosing among 25 direct quote pairs |
| s6r | s5h trained in randomized markets |
| s6a | s6r trained further against a learned adversary with a limited budget |
| s7 | s5h trained against a pool of rival makers |

Every learned arm had five networks and 2,000 training episodes per network. For each arm, validation chose between a single network,
the five-network average, and a *gate* that leaves S4's action only when the networks favour another one. The method is in
[PHASE_3_PLAN.md](PHASE_3_PLAN.md) and the mathematics in [PHASE_3_MATH.md](PHASE_3_MATH.md).

Training, tuning, champion choice, test, stress and match seeds are disjoint. The champion was chosen on seeds 12031–12080. Configuration,
code and policies were then hashed in [lock.json](../results/phase3/lock.json), and test seeds 13001–13100 were run once.

## 2. Primary result

S5H minus S4_joint, 100 seeds x 10 regimes, paired on identical markets: **+6.8 [4.8, 8.8]**. S5H was ahead in 63 % of episodes. The
interval is the wider of two bootstraps. An independent recomputation from the per-episode file gave +6.83 [4.81, 8.77].

| Promotion clause | S5H | Requirement | Result |
|---|---:|---:|---|
| lower end of the interval | 4.8 | above 0 | pass |
| risk-adjusted score J | 86.2 | at least 75.1 | pass |
| worst 5 % of episodes, mean | −7.2 | at least −16.7 | pass |
| RMS inventory (lots) | 1.64 | at most 2.17 | pass |
| mean P&L, nominal / perturbed | 96.1 / 98.8 | both positive | pass |
| feasibility limits, nominal and perturbed | met | met | pass |
| safety failures | 0 | 0 | pass |
| decision time, p99 | 0.33 ms | at most 1 ms | pass |

`J = mean − 0.5 max(0, −worst 5 %) − 2 RMS² − 0.01 fills`, unchanged from Phase 2.

## 3. All policies on the test seeds

| policy | mean P&L | SD | P&L/SD | worst 5 % | P&L ≤ 0 | RMS inv | max drawdown | uptime | fills | messages | J |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| s6r | 99.3 | 55.2 | 1.80 | 1.0 | 1.6 % | 1.50 | 12.1 | 0.73 | 104 | 517 | 93.8 |
| s7 | 96.3 | 59.7 | 1.61 | −5.6 | 2.2 % | 1.68 | 14.8 | 0.68 | 95 | 504 | 86.9 |
| **s5h (champion)** | 96.1 | 58.1 | 1.66 | −7.2 | 2.6 % | 1.64 | 13.1 | 0.71 | 98 | 451 | 86.2 |
| s4_tuned | 98.7 | 72.3 | 1.37 | −17.5 | 3.7 % | 2.40 | 20.4 | 0.75 | 103 | 517 | 77.4 |
| s2_fee | 84.3 | 48.0 | 1.75 | −8.0 | 3.1 % | 1.03 | 10.7 | 0.79 | 109 | 493 | 77.0 |
| s5d | 89.6 | 58.1 | 1.54 | −12.1 | 3.3 % | 1.89 | 15.9 | 0.69 | 97 | 376 | 75.5 |
| **s4_joint (incumbent)** | 89.3 | 59.0 | 1.51 | −11.7 | 3.1 % | 1.92 | 16.2 | 0.69 | 97 | 371 | 75.1 |
| s6a | 89.6 | 59.0 | 1.52 | −14.0 | 3.7 % | 1.91 | 16.2 | 0.69 | 98 | 380 | 74.4 |
| heuristic | 87.9 | 57.3 | 1.53 | −16.4 | 3.2 % | 1.81 | 15.0 | 0.67 | 96 | 366 | 72.3 |
| s3_alpha | 77.1 | 44.5 | 1.73 | −3.9 | 2.3 % | 1.16 | 10.2 | 0.81 | 98 | 702 | 71.5 |
| random | 34.7 | 30.2 | 1.15 | −18.1 | 8.7 % | 1.13 | 11.1 | 0.43 | 50 | 982 | 22.6 |
| s5m | 77.7 | 77.7 | 1.00 | −80.5 | 11.3 % | 2.85 | 30.5 | 0.58 | 81 | 375 | 20.3 |
| bandit | 2.5 | 110.1 | 0.02 | −248.4 | 52.3 % | 5.20 | 81.8 | 0.02 | 10 | 259 | −175.9 |

Random and bandit miss the Phase 2 feasibility limits (random on uptime; bandit on uptime, inventory and tail loss). P&L/SD is per episode
and not annualized. The worst 5 % is the mean of 50 episodes. The best static behaviour was S4_joint itself, so "best static" is the same row.

**S6R scored higher than the champion and is still not promoted.** The two were almost tied on validation (J 80.3 and 80.5), and the
rule picks the champion before the test. Switching now would be choosing on the test set. S6R is the natural candidate for a new
study on fresh seeds.

## 4. What each comparison shows

Difference in mean P&L with 95 % intervals. The p-values are Holm-adjusted over all 22 secondary contrasts.

| Question | Contrast | Difference | p | Reading |
|---|---|---:|---:|---|
| Is learning needed to switch? | s5h − heuristic | 8.2 [6.1, 10.2] | 0.005 | yes; the rule itself lost to S4_joint |
| Does lookahead matter? | s5h − s5m | 18.4 [14.8, 22.2] | 0.005 | yes, the clearest effect in the study |
| Does it beat a re-tuned S4? | s5h − s4_tuned | −2.7 [−5.1, −0.4] | 0.165 | **no, not on raw P&L** |
| Does it beat the matched baseline? | s5h − s2_fee | 11.8 [9.5, 14.2] | 0.005 | yes |
| Are direct quotes better than the catalogue? | s5d − s5h | −6.5 [−8.5, −4.4] | 0.005 | no |
| Does randomized training help? | s6r − s5h | 3.2 [1.5, 4.9] | 0.005 | yes on these markets; not shown in perturbed ones (section 5) |
| Does the adversary add to that? | s6a − s6r | −9.7 [−12.3, −7.0] | 0.005 | no, it was worse |
| Does training against rivals help? | s7 − s5h | 0.2 [−1.7, 2.1] | 1.000 | inconclusive |

Other contrasts with S4_joint: s4_tuned +9.5 [8.0, 11.0]; s6r +10.0 [7.4, 12.6]; s7 +7.1 [4.2, 9.8]; s5d +0.3 [−0.5, 1.2];
s6a +0.4 [−0.4, 1.2]; s5m −11.6 [−15.3, −8.0]. And s6r − s4_tuned is +0.6 [−2.5, 3.5]; s6a − s4_tuned is −9.1 [−10.5, −7.6].

**S5H against the re-tuned S4.** S4_tuned earns more by holding more inventory: RMS 2.40 against 1.64, and a worst 5 % of −17.5 against
−7.2. Its advantage is concentrated in trending markets. It would fail the promotion rule on both inventory and tail. On J, S5H leads by
8.7 [4.2, 13.5]. That interval was computed after the test and is exploratory. If only raw P&L counted, re-tuning S4 would be
the simpler choice.

**What S5H does.** It posts exactly S4_joint's quote in 81 % of decisions and departs from it in 19 %. Of those departures, 75 % go to the
cautious S2_fee quote and 19 % to S2_fee one tick wider. It departs most in thin markets (42 %) and least in trending ones (9 %), so in
effect it learned when S4 is too aggressive. This was measured after the evaluation, on 200 episodes with debug seeds 90001–90020
([behaviour_vs_incumbent.json](../results/phase3/behaviour_vs_incumbent.json)). The action shares stored in the evaluation cannot
show this, because when two behaviours give the same quote only the first name is recorded.

### By market regime

| regime | s4_joint | s5h | s6r | s4_tuned | s2_fee | s5h − s4_joint |
|---|---:|---:|---:|---:|---:|---:|
| balanced | 84.8 | 92.4 | 97.5 | 89.0 | 98.3 | 7.6 |
| trend | 196.2 | 193.9 | 181.3 | 244.1 | 74.5 | −2.3 |
| burst | 58.2 | 65.1 | 71.4 | 67.8 | 50.4 | 6.9 |
| thin | 91.1 | 97.1 | 89.0 | 91.3 | 77.1 | 6.0 |
| quiet | 20.7 | 22.5 | 29.6 | 19.6 | 32.8 | 1.8 |
| no_alpha | 84.4 | 93.3 | 97.3 | 88.2 | 97.6 | 8.9 |
| noisy_informed | 81.5 | 89.2 | 96.2 | 85.8 | 96.8 | 7.7 |
| jump_reversal * | 38.1 | 45.2 | 56.7 | 41.0 | 48.5 | 7.1 |
| queue_pressure * | 149.9 | 168.4 | 181.1 | 162.8 | 183.2 | 18.5 |
| shift * | 87.8 | 93.9 | 92.9 | 97.9 | 83.5 | 6.1 |

\* Never used for training or selection. `queue_pressure` contributes the most to the average. Over the other seven regimes the gain is
5.2 [2.9, 7.6] (exploratory).

### Every training run

The five networks of an arm are not five market samples, so each is listed. "Deployed" is the combined form chosen on validation.

| arm | deployed form | deployed P&L / J | P&L of each network | J of each network |
|---|---|---:|---|---|
| s5h | gate, margin 0, disagreement penalty 1 | 96.1 / 86.2 | 88.5, 90.1, 89.1, 87.4, 90.4 | 78.5, 70.2, 76.0, 71.0, 77.8 |
| s6r | average | 99.3 / 93.8 | 92.5, 88.0, 85.2, 87.4, 90.0 | 80.7, 76.2, 64.2, 79.0, 78.3 |
| s7 | average | 96.3 / 86.9 | 86.0, 85.9, 90.5, 86.8, 87.3 | 79.9, 52.8, 76.7, 75.2, 75.0 |
| s6a | gate, 0.15, 1 | 89.6 / 74.4 | 85.7, 81.9, 81.9, 84.4, 74.6 | 69.0, 53.7, 46.3, 69.9, 51.0 |
| s5d | gate, 0.4, 1 | 89.6 / 75.5 | 71.2, 64.0, 56.4, 68.1, 71.5 | 0.3, −57.8, −32.8, −41.0, 3.8 |
| s5m | gate, 0.4, 1 | 77.7 / 20.3 | −10.5, 0.6, −10.8, 0.1, −15.3 | −231.2, −234.8, −253.5, −309.9, −292.8 |

The combined form beat every individual network in every arm. For s5d, s6a and s5m the gate does much of the work by falling back to S4.
The primary interval covers market randomness for **this** set of five networks. It does not cover retraining with new random seeds.

## 5. Robustness

These runs use the separate stress seeds 14001–14040. Each difference is against S4_joint; intervals are exploratory.

| Condition (episodes per policy) | s4_joint | s5h | s5h difference | s6r difference | s6a difference |
|---|---:|---:|---:|---:|---:|
| randomized parameters, wider than in training (280) | 99.6 | 98.8 | −0.9 [−3.4, 1.7] | −1.7 [−5.5, 2.0] | −1.4 [−2.9, 0.2] |
| no adversary (280) | 97.7 | 100.2 | 2.5 [−1.3, 6.1] | 3.7 [−1.3, 8.5] | −1.1 [−2.6, 0.3] |
| random adversary (280) | 93.7 | 96.7 | 3.0 [−0.9, 6.5] | 1.5 [−3.2, 6.3] | 0.0 [−1.4, 1.4] |
| rule-based adversary (280) | 95.4 | 98.0 | 2.6 [−1.0, 6.0] | 1.8 [−2.9, 6.4] | −1.0 [−2.4, 0.5] |
| learned adversary (280) | 95.2 | 97.2 | 2.0 [−2.2, 5.7] | 2.7 [−1.8, 7.1] | −1.2 [−2.4, 0.0] |
| lost and duplicated private reports (80) | 85.5 | 88.0 | 2.5 [−2.9, 7.3] | 4.4 [−3.5, 12.3] | −0.7 [−3.6, 1.8] |
| fees x4 (80) | 107.7 | 111.1 | 3.4 [−0.9, 8.2] | 1.1 [−3.3, 5.7] | 1.1 [−1.1, 3.6] |

* **S5H has no demonstrated robustness advantage.** Every interval crosses zero. In randomized markets its worst 5 % was also lower than
  S4_joint's (−25.3 against −20.9), and S4_tuned was the best policy there (+11.0 [8.1, 13.9] over S4_joint).
* **Even unperturbed, the stress seeds show a smaller gain** (+2.5) than the test seeds. They have 40 seeds instead of 100 and omit the three
  structural regimes, where S5H gains most.
* **The learned adversary was weak.** It cost S4_joint 2.5 ticks; picking changes at random cost 4.0. The s6a result therefore says this
  adversary did not help, not that adversarial training cannot.

## 6. Head-to-head matches

Each row is 140 matches (7 regimes x 10 seeds x 2 seats). Both sides had equal latency except in the last row.

| Opponent of S5H | P&L, S5H / opponent | Mean difference | Wins / ties / losses |
|---|---:|---:|---:|
| s4_joint | 53.8 / 49.0 | 4.9 [−1.4, 10.8] | 83 / 0 / 57 |
| s2_fee | 54.9 / 43.4 | 11.5 [−0.4, 23.6] | 77 / 0 / 63 |
| tight | 51.8 / 6.3 | 45.5 [0.5, 93.3] | **62 / 0 / 78** |
| wide | 90.1 / −5.2 | 95.2 [81.3, 110.7] | 138 / 0 / 2 |
| inventory | 68.3 / 28.9 | 39.4 [23.3, 54.8] | 116 / 0 / 24 |
| adaptive | 81.4 / 13.6 | 67.7 [56.4, 79.1] | 132 / 0 / 8 |
| queue_keeper (not seen in training) | 86.2 / −2.1 | 88.3 [73.5, 104.3] | 137 / 0 / 3 |
| patient (not seen in training) | 75.1 / 19.4 | 55.7 [41.9, 70.4] | 118 / 0 / 22 |
| tight, our cancels 300 ms slower | 43.8 / 2.3 | 41.5 [−5.2, 92.7] | 51 / 0 / 89 |

S5H's advantage over S4_joint in direct competition is inconclusive. Against the tight quoter it **loses more matches than it wins**, while
winning on average P&L through a few large wins. If the tournament counts wins, that matters. S4_joint has the same
weakness (57 wins, 83 losses). Results for S4_joint, S7 and S2_fee are in [match/summary.json](../results/phase3/match/summary.json).

## 7. Safety and speed

* 44,000 test and 10,320 stress policy-episodes: 0 hard-limit, risk-gate, invariant or integrity failures, 0 halts, 0 unscorable episodes.
  422 million invariant checks ran on the test set. The learned policies go through the same risk gate as the others.
* The 5,180 matches had 0 violations on either side.
* Decision time for S5H: median 0.31 ms, p99 0.33 ms, maximum 0.48 ms (Apple M4, one process, checks on). S4_joint's p99 is 0.12 ms.
* The deployed policy needs no PyTorch. The bundle was run without it natively and in Docker with no network, with identical match tables.

## 8. Problems and limits

* **First controls run discarded.** Its S4 tuning grid varied a setting S4 ignores, so S4_tuned was effectively under-tuned. The grid was
  fixed and rerun before any training. This made the comparison harder for learning. The old results are in
  [controls_v1](../results/phase3/controls_v1/controls.json).
* **Added comparisons.** The contrasts with S4_tuned were added after the controls run and before the lock.
* **Missing record.** The count of invalid training episodes was not saved for s6a. It was zero in the other 25 runs.
* **Uncommitted code.** The evidence came from a working tree with uncommitted changes on top of `0b4094e`. Code hash `c4c3b0ee1adc44c3` identifies it.
  That hash differs from the one in the manifest because two files changed after `prepare` and before training. The exact source is in
  [locked_source.tar.gz](../results/phase3/locked_source.tar.gz).
* **Code added after the evaluation.** Episode export and frontend data for learned policies came later, so the current code hash differs from
  the lock. The exported episodes reproduce the locked test P&L exactly.
* **Scenarios shared with training.** The main evaluation uses new seeds, but seven of its ten regimes were also trained on.
* **Inherited limits.** One instrument, one-lot quotes, stylized informed traders.

**Not done:** the ablation removing the forecast and toxicity inputs; a model with history; a bootstrap over training seeds; a relative-P&L
reward for s7; match arms with faster feeds or slower rivals on the Phase 3 match seeds; any per-regime breakdown of the stress runs.
The official Yubi adapter is still blocked on the protocol.

## 9. Reproduce

```text
make rl-smoke            # every stage on debug seeds; correctness only
make docker-rl-smoke     # the trained bundle in matches: no PyTorch, no network
make phase3 OUT=runs/new # the full study, about 4 hours on an Apple M4
```

A rerun opens the same test seeds. It checks reproducibility and is not new evidence; a changed design needs new seeds.

| Evidence in [results/phase3](../results/phase3/) | Contents |
|---|---|
| `selected_bundle.json`, `s4_tuned_bundle.json` | the promoted policy and the strongest control |
| `manifest.json`, `lock.json` | provenance, hashes, contrasts and promotion rule |
| `controls.json`, `pilot.json`, `training.json`, `select.json` | every tuning candidate, learning curve and selection score |
| `evaluate/summary.json`, `evaluate/episodes.csv.gz` | test and stress results; one row per test episode |
| `match/summary.json` | all head-to-head results |
| `behaviour_vs_incumbent.json` | how often S5H departs from S4 (debug seeds, descriptive) |
| `locked_source.tar.gz` | the source code the lock refers to |

The networks of the other arms are only in `runs/p3/`, which git ignores.
