# Phase 4 implementation

This document explains how Phase 4 is built and where to look in the code. The results are in [PHASE_4_REPORT.md](PHASE_4_REPORT.md), the protocol in [PHASE_4_EXPERIMENTS.md](PHASE_4_EXPERIMENTS.md), and the mathematics in [PHASE_4_MATH.md](../PHASE_4_MATH.md) with corrections in [PHASE_4_MATH_AUDIT.md](PHASE_4_MATH_AUDIT.md).

## What changed, in one paragraph

The exchange, the engine, the risk gate and the scoring are the ones from Phase 3. Phase 4 adds measurement around them: who traded with us and what it cost, controlled changes of the flow, rivals that no policy was trained on, better estimators, three more learning algorithms, and a locked evaluation with two separate hypotheses. A policy that needs new code at decision time could only be promoted if it fits the existing bundle format, so the deployed agent still has no dependency outside the Python standard library.

## Map from mathematics to code

| Section | Subject | Code | Tests |
|---|---|---|---|
| M2.1, M9 | Edge against the true value, markouts, wealth identity, volume/edge split | `evaluation/attribution.py` | `test_p4_attribution.py` |
| M2.2, M4 | Glosten–Milgrom control, two-state pressure filter, logistic loss model | `quant/toxicity.py` | `test_p4_math.py`, `test_p4_estimators.py` |
| M2.3 | Finite-horizon GLFT quotes: shifted implicit Euler, uniformization, asymptotic limit, intensity fit | `quant/glft.py`, `quant/linalg.py` | `test_p4_math.py` |
| M3 | Queue position, competing fill and cancel hazards, cumulative incidence | `quant/queueing.py`, `agent/competition.py` | `test_p4_math.py`, `test_p4_flow.py` |
| M5 | Joint fills, executed quantity per order | `evaluation/p4_research.py` | `test_p4_estimators.py` |
| M6 | Masked PPO, discrete SAC, potential-based reward, stacked observations | `rl/extensions.py`, `rl/environment.py`, `agent/observation.py` | `test_p4_rl.py` |
| M7 | Quantile DQN, expected shortfall, KL-worst mean | `rl/extensions.py`, `quant/tail.py` | `test_p4_rl.py`, `test_p4_math.py` |
| M8 | Payoff matrix, regret, best-response cycles | `quant/games.py`, `evaluation/p4_stats.py` | `test_p4_math.py`, `test_p4_stats.py` |
| M9 | Seed-clustered bootstrap, Holm correction, sample size, gate | `evaluation/p4_stats.py` | `test_p4_stats.py` |

All paths are under `src/aegismm/` and `tests/`.

## Changes to code that existed before

Every change is off by default or leaves old episodes byte-identical. The event digests recorded before Phase 3 still match.

| File | Change |
|---|---|
| `sim/kernel.py`, `evaluation/runner.py` | Optional hooks: a log sink, a plan transform, and a participant factory. Without them nothing differs |
| `agent/engine.py` | Forwards delivered public events to a policy that asks for them |
| `agent/observation.py`, `agent/selector.py`, `agent/bundle.py` | A second observation version with 12 competition features, and stacks of four observations. Version 1 with one frame gives the same schema hash as before, so Phase 3 bundles load unchanged |
| `rl/environment.py`, `rl/dqn.py` | Optional training potential; exported weights as an exponential average, as before |
| `sim/book.py` | A refused order now spends its client id (see "Defect found" below) |

## Counterparty attribution

`VenueTrace` listens to the venue and records the two owners of each fill. `fill_rows` joins that with the hidden value and the public midpoints. `reconcile` then checks, for every episode of every study, that

    wealth = edge at the fills + change of the true value on the inventory + cost of liquidation

holds within 1e−7 ticks. A failure aborts the run. Markouts at 0.25, 1 and 5 seconds are reported beside the identity and are never added to P&L, because they overlap later fills. A fill without a midpoint at the horizon counts as missing, and the coverage is reported.

Nothing in `agent/` or `rl/` may import this module. A test checks the imports. Another test changes the hidden state while the delivered events stay the same, and requires identical decisions.

## Controlled flow

A cell of `flow_sweep.py` fixes the times, sides and random marks of attempted orders and changes one property: the informed share, the precision or age of the private signal, the order size, our cancel latency, volatility, depth, or the regime. An attempt is informed if its uniform mark is below the informed share, so the informed sets of two cells are nested. Four different numbers are kept apart: attempts, submitted orders, executed orders, and fills against us.

## Rivals

`Improver` undercuts the best price of the others by one tick when the spread leaves room. `RefillResponder` steps back where public data show replenishment. Both are test-only: they are built through `BotSpec.factory`, which the bundle format cannot express, and a test checks that no training module mentions them.

## Learning

All new learners use the Phase 3 environment, catalogue, masks and episode generator. They export plain ReLU networks, so the pure-Python runtime loads them without a new code path.

* **Quantile DQN** predicts 32 quantiles per action. The loss is quadratic below one tick and linear above it. Two exports are possible: the mean of the quantiles and the mean of the lowest quarter. Both are linear in the last layer.
* **PPO and discrete SAC** use the legal-action mask in the softmax, so an illegal action has probability zero in training and in evaluation.
* **Potential-based reward** (arm c6) uses the hidden value during training only. The potential is zero at the start and the end of an episode, so it adds exactly zero to the discounted return of any trajectory. The exported network takes the same public inputs as the others.

`rl/p4_train.py` defines the arms. Each differs from its reference in one component. If at least two of c3 to c6 help by 2 J or more, the first selection stops, `p4 train --arms f1_combined` trains their combination, and a second call of `p4 select` scores only that arm and closes the selection. `evaluation/p4_select.py` scores the exported networks and is kept outside the training package, so that training cannot import evaluation.

## Workflow and lock

`evaluation/phase4.py` runs the stages in order. Each stage writes its output once and refuses to overwrite it.

    prepare → train → select → estimators → economic → pilot → validate → lock → evaluate → match → timing → report → reproduce

* **Seeds.** `p4_config.py` checks that no Phase 4 range overlaps another one or any range used in Phases 1 to 3.
* **Origin.** Every stage output from selection onward has a `made_by` block with the hash of the source code, the configuration and the content of every policy that played. The content includes weights, fill models and parameters, not names.
* **Lock.** `lock.json` stores the hash of every source file, the configuration, the policies, the task list and the sample size. It also says which splits may be opened. A failed validation gate leaves that split closed. The lock refuses any earlier result whose origin differs from the code, configuration and policies being locked, so a policy cannot be changed between validation and test.
* **Spent seeds.** Opening a validation or locked split appends a line to `results/phase4/spent_seeds.jsonl`. A validation split belongs to one origin. All locked splits belong to one lock: a second lock cannot open even a split that nobody touched, and deleting the lock file does not help.
* **Interrupted runs.** Finished chunks are written atomically with the origin (or the lock hash) and the hash of their task list. A resumed run uses a chunk only if both match. The source on disk is hashed again before each chunk is stored, so an edit during a run stops it.
* **Report.** `p4_report.compute` is a pure function from stored rows to `report.json`. `p4 reproduce` recomputes it, checks every file hash, and replays a sample of stored episodes.

## Defects found

**By the differential test.** The differential test replays random order traces on the production book and on a small reference matcher, and shrinks any disagreement. It found that an order id refused by the post-only rule could be used again. [PROTOCOL.md](PROTOCOL.md) says an id is spent on first use, and a snapshot could have listed one id twice. The smallest failing trace has three commands and is now a regression case in `tests/test_p4_reliability.py`. Our engine and the background participants never reuse ids, so no recorded episode changes.

**By two independent reviews** of the learning code and the mathematics, before any selection, validation or locked seed was used. Every confirmed finding has a regression test. The list is in [ai-audit.md](ai-audit.md). The four that mattered most:

1. The quantile loss used a threshold of 10 ticks instead of 1. On a small problem with a known answer, the exported mean was −2.20 where the truth is −1.10. After the fix it is −1.09. Arm c4 was retrained.
2. The replenishment signal counted our own fills as depletion by rivals. The book that shows a trade arrives before the report that the trade was ours. The tracker now corrects its last comparison when the report arrives. Against the venue's true book this lowers the mean error from 0.0511 to 0.0504 without jitter and from 0.0591 to 0.0585 with it, so the effect is small. A first fix that waited for the report was worse (0.0582) and was dropped. Arm c3 was retrained.
3. The lock did not check which code and policies had produced the validation result.
4. A safety failure during a match did not fail the promotion gate.

## Reliability tests

`tests/test_p4_reliability.py` compares the book with the reference matcher on thousands of random operations, including crowded books, and checks that a deliberately broken matcher (last in, first out) is caught. It also runs two agents at ten times the normal flow, and an episode that combines lost, duplicated and delayed messages. After each run it checks conservation of lots and cash, the risk limits, and that two runs give the same digest.

## Frontend

`frontend_phase4.py` turns the sealed evidence into ten JSON files and four replay episodes. The pages under `frontend/src/pages/phase4/` only display them. The contract is in [FRONTEND_DATA_PHASE4.md](FRONTEND_DATA_PHASE4.md). Panels that use simulator-only information have a dashed border and a badge.

## Commands

| Command | What it does |
|---|---|
| `make p4-smoke` | The whole locked workflow on debug seeds in a temporary directory. It shows that the code works; its numbers mean nothing |
| `make p4-reproduce` | Checks the published evidence from a clean checkout |
| `make p4-prepare p4-train p4-select` | Training and selection (needs PyTorch) |
| `make p4-estimators p4-economic p4-pilot p4-validate` | Everything before the lock |
| `make p4-lock p4-evaluate p4-match p4-timing p4-report` | Lock, locked panels and report |
| `make p4-profile` | Where training time goes |
| `make frontend-data` | Writes the data files for the inspector |
