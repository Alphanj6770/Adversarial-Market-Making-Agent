# Phase 4 progress

Work happens on the local branch `phase4`. Nothing is pushed. Times are IST.

## Deadline

The assignment says Sunday, 5:00 PM IST and gives no date. The earliest reading is Sunday 13 December 2026. The plan keeps the last three hours free of risky work, so experiments stop by 14:00 on that day at the latest.

## Milestones

| Milestone | State |
|---|---|
| Baseline verified: 336 tests, golden digests, input hashes | Done 12 Dec |
| Mathematical audit with numerical fixtures | Done 12 Dec |
| Counterparty attribution, controlled flow, tracker, rivals | Done, tested |
| Reinforcement-learning extensions | Done, tested |
| Frontend pages and data contract | Done, built from the real results |
| Two independent reviews (learning and lock, mathematics) | Done 12 Dec; all confirmed findings fixed with regression tests |
| Study B training | Done 12 Dec: 41 replicas, c3 and c4 retrained after the review |
| Selection, estimators, economic ablations, pilot, validation | Done 12 Dec; both studies failed validation |
| Lock, flow panel, matches, timing | Done 13 Dec 00:18; the locked test seeds stayed closed |
| Report, submission documents, final audit | Done 13 Dec; see the completion matrix in [docs/PHASE_4_IMPLEMENTATION.md](docs/PHASE_4_IMPLEMENTATION.md) |

## Decisions

1. Research policies are built through `BotSpec.factory`. They cannot be written to or loaded from a bundle, so a test rival can never be deployed by mistake.
2. The evaluation hooks added to the simulator (`sink`, `participants`, `plan_transform`) do nothing by default. The golden digests recorded before Phase 3 still match.
3. Phase 3 bundles load byte for byte. New observation shapes are identified by the observation schema inside the bundle.
4. Study B was added with its own seeds and a stricter interval. See [docs/PHASE_4_EXPERIMENTS.md](docs/PHASE_4_EXPERIMENTS.md).

## Log

* **12 Dec, morning.** Audit of the specification, references and baseline. Two corrections to the mathematics (A1, A2).
* **12 Dec, 15:53.** Study B training starts from commit `8ee7986` (9 arms, 41 replicas, 9 processes).
* **12 Dec, 16:00 to 16:40.** Reliability tests find that a refused order id could be reused. Fixed. Frontend pages built on debug data.
* **12 Dec, 17:00.** The learning and lock review reports seven defects. Two change training: the quantile threshold (c4) and own fills in the competition signal (c3). Both arms will be retrained. No selection, validation or locked seed has been used.
* **12 Dec, 17:10.** The mathematical review confirms the accounting, the statistics and the gate, and reports defects in the estimator study, the queue estimate and displayed text. All fixed. 548 tests pass.
* **12 Dec, 21:22 to 22:55.** Selection. c4_quantile wins. No combined arm, GRU or tail-objective arm is triggered.
* **12 Dec, 22:55 to 23:40.** Estimators, ablations, pilot (N = 206) and validation. Study A fails 4 checks, study B fails only the tail in randomized markets. S5H is retained.
* **12 Dec, 23:40 to 13 Dec, 00:19.** Lock, flow panel, matches, timing, report. The reproduction check agrees. The match panel meets the condition for self-play. It was not run, for the reason given in [docs/PHASE_4_EXPERIMENTS.md](docs/PHASE_4_EXPERIMENTS.md).
* **13 Dec, 00:20 to 00:35.** Final audit. 554 tests pass with PyTorch; a clean clone without it passes 526 and skips 2 modules. 41 frontend unit tests and 53 browser tests pass. Demo 6 s, smoke 123 s, reproduction 17 s. Docker demo and trained agent run offline.
