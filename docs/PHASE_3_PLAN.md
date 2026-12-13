# Phase 3 plan: how the experiments are built, compared and combined

This is the working plan for [PHASE_3.md](design-history/PHASE_3.md) (the specification). It was written **before any Phase 3 training**.
It says what is built, in what order, how candidates are compared, how the best one *or a mixture* is chosen, and what would make
us keep the incumbent. Deviations from the specification are listed in section 7. Starting commit: `0b4094e`.

## 1. Question

Does a policy that learns **when** to use each quoting behaviour beat the frozen S4_joint incumbent on net liquidation P&L, on
episodes nobody has looked at, without worse tails or inventory? "No" is an acceptable answer, and then S4_joint stays.

## 2. What is built

| Layer | Module | Contents |
|---|---|---|
| Pausable session | `evaluation/runner.py`, `sim/kernel.py` | one `EpisodeSession` used by `run_episode` *and* the RL environment; one finalizer |
| Engine split | `agent/engine.py` | `decide = prepare + policy + finish`; nothing else moves |
| Observation v1 | `agent/observation.py` | named, bounded, causal features plus availability bits |
| Catalogue | `agent/catalog.py` | 12 hybrid behaviours / 25 direct pairs, masks, exact alias removal |
| Selectors | `agent/selector.py` | static, random, heuristic switch, linear bandit, Q-network, **gated ensemble**; no torch |
| Artifact | `agent/bundle.py` schema v2 | children, fill model, normalizer, networks, hashes; v1 still loads |
| Environment | `rl/environment.py`, `rl/rewards.py` | `reset/step`, integer-subtick reward that telescopes to `local_v2` |
| Learner | `rl/dqn.py` | masked Double DQN (torch, training only) |
| Randomization | `rl/domain_randomization.py` | bounded episode-level perturbations, opt-in |
| Adversary | `sim/adversary.py` | budgeted causal block controller: none / random / rule / learned |
| Pipeline | `rl/pipeline.py` | pilot → train → select → **lock** → evaluate → report |

## 3. The candidates

| ID | What differs | Question it answers |
|---|---|---|
| S2_fee, S3_alpha, S4_joint | frozen Phase 2 bundles | incumbents |
| S4_tuned | S4_joint re-tuned on Phase 3 validation | was the incumbent just under-tuned? |
| Random | uniform legal behaviour | sanity floor |
| Best static | one behaviour, always | is *any* switching needed? |
| Heuristic switch | rule on inventory / variance, tuned | is *learning* needed? |
| Linear bandit | ridge on immediate reward per behaviour | is a *network* needed? |
| S5M | DDQN with gamma = 0 | is *long horizon* needed? |
| S5H | hybrid DDQN, nominal training | the main model |
| S5D | direct 25-action DDQN | is the catalogue too small? |
| S6R | S5H + domain randomization | does randomization generalize? |
| S6A | S6R fine-tuned against a learned budgeted adversary | does adaptivity add to randomization? |
| S7 | S5H trained against a frozen pool of rival makers | does competition training matter? |

Every learned arm gets the same network, optimizer, episode budget and number of training seeds.

## 4. Mixtures

A single network is a noisy estimate, so for each learned arm three forms compete **on validation**:

1. **single**: the best replica by validation score;
2. **ensemble**: average Q over all replicas, then the masked argmax;
3. **gated ensemble**: play the incumbent's action unless the ensemble is confident that another is better:

   `a = argmax_a [mean_k D_k(a) - c * sd_k D_k(a)]`, with `D_k(a) = Q_k(a) - Q_k(incumbent)`, used only if that value exceeds a margin `m`.

   `m = infinity` is exactly S4_joint, so this family contains the incumbent and moves away from it only as far as the evidence
   supports. `(m, c)` come from a small declared grid.

## 5. Selection: three walls

```text
train 10001-11999 ──► networks, normalizer, bandit coefficients
val-A 12001-12030 ──► pilot hyper-parameters, checkpoint, replica, form (single / ensemble / gate), control tuning
val-B 12031-12080 ──► ONE champion among the arm winners (fresh seeds, so val-A winner's curse does not decide)
        ▼  lock.json: hashes of bundles, configuration, code, seeds, contrasts, promotion rule
test  13001-13100 ──► primary contrast, once        stress 14001-14040 ──► perturbed and adversarial markets
match 15001-15010 ──► head-to-head, seats swapped   smoke 90001-90020 ──► debugging only
```

Score: the Phase 2 objective `J = mean - 0.5 max(0,-ES5) - 2 RMS^2 - 0.01 fills`, subject to the Phase 2 feasibility limits. Half of
each validation set is nominal and half is randomized markets. The structural stress families (`jump_reversal`, `queue_pressure`,
`shift`) are never trained on or selected on.

## 6. Decision rule (fixed before the test)

* **Primary contrast:** champion minus frozen S4_joint, mean terminal P&L, test seeds, all 10 regimes. The wider of the seed-cluster
  and regime-stratified 95 % intervals governs.
* **Promote** only if: the interval's lower bound is above 0; J is at least S4's; ES5 is no more than 5 ticks worse; RMS inventory
  is at most 0.25 lots higher; mean P&L is positive on both the nominal and the perturbed set; there are zero hard, invariant,
  integrity or unscorable failures; and p99 decision time is below the 1 ms policy budget (excess is reported, see section 7).
* Otherwise S4_joint stays, and the report says why. An interval that crosses zero is "inconclusive", not "equal".
* Added after the controls stage and before the lock: the champion and the main learned arms are also compared with **S4_tuned**,
  because re-tuning S4 alone was worth about 6 points of J on validation. Beating only the frozen S4 would not credit learning.
* All other contrasts are secondary (Holm-adjusted) or labelled exploratory. Every training replica's test result is shown.

## 7. Deliberate deviations from the specification

| Specification | Here | Why |
|---|---|---|
| gamma = 1 first | pilot over {0, 0.95, 0.99, 1} | per-step noise (~1 tick) is far above per-step action differences (~0.05), so the horizon is an empirical question |
| Huber threshold of 1 tick | threshold of 10 ticks | Huber with a small threshold estimates something nearer the median, which hides exactly the rare large adverse-selection losses |
| forced steps as transitions with mask {0} | folded into the previous transition, discount `gamma^n` | a paused or stale engine has no valid observation; reward still telescopes exactly |
| per-step uniform exploration | an exploratory action is held for a few decisions | re-quoting randomly every 250 ms throws away queue position, so behaviours would never be seen as they are really used |
| 40 validation, 60 test seeds | 80 and 100 | episodes are cheap; more seeds shrink selection noise and the test interval |
| `rl-export`, `phase3-report` and `phase3-site` commands | not built; `select` writes the bundles, the report is a document | fewer commands; `make frontend-data` covers the site data |
| two-level bootstrap over training seeds | every replica reported; interval is conditional on the five trained networks | five replicas are too few to estimate that variance well |
| feature-removal and history ablations | not run | optional in the specification |
| commit the split before training | hashes in `lock.json`; evaluation refuses a mismatch | committing is left to the repository owner |

## 8. Order of work and exit gates

1. **Refactor** → the existing tests and digests are unchanged; scripted S2_fee / S4_joint through the environment reproduce `run_episode` exactly.
2. **Reward** → raw rewards sum to terminal P&L in exact subticks, including under faults.
3. **Catalogue and observation** → static behaviours 1 and 6 equal the stand-alone policies; causality and mask tests pass.
4. **Learner** → hand-computed Bellman targets; a toy problem is solved; torch and runtime agree.
5. **Pilot** (val-A) → fix hyper-parameters. 6. **Train** all arms. 7. **Select**, **lock**, **evaluate once**, **report**.
