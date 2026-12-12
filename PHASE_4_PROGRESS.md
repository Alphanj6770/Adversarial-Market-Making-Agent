# Phase 4 progress

Work happens on the local branch `phase4`. Nothing is pushed. Times are IST.

## Deadline

The assignment says Sunday, 5:00 PM IST and gives no date. The earliest reading is Sunday 13 December 2026. The plan keeps the last three hours free of risky work, so experiments stop by 14:00 on that day at the latest.

## Milestones

| Milestone | State |
|---|---|
| Baseline verified: 336 tests, golden digests, input hashes | Done 12 Dec |
| Mathematical audit with numerical fixtures | Code and 27 tests done; document pending |
| Counterparty attribution, controlled flow, tracker, rivals | Done, tested |
| Reinforcement-learning extensions | Done, tested |
| Study B training | Started 12 Dec |
| Study A pilot, validation | Pending |
| Lock and locked evaluation | Pending |
| Matches, reports, frontend, submission documents | Pending |

## Decisions

1. Research policies are built through `BotSpec.factory`. They cannot be written to or loaded from a bundle, so a test rival can never be deployed by mistake.
2. The evaluation hooks added to the simulator (`sink`, `participants`, `plan_transform`) do nothing by default. The golden digests recorded before Phase 3 still match.
3. Phase 3 bundles load byte for byte. New observation shapes are identified by the observation schema inside the bundle.
4. Study B was added with its own seeds and a stricter interval. See [docs/PHASE_4_EXPERIMENTS.md](docs/PHASE_4_EXPERIMENTS.md).

## Log
