# Phase 4 experiments

Part 1 is the protocol. It was committed before any Phase 4 training or evaluation episode ran. Part 2, the results, is filled in afterwards and never changes part 1. Every number in part 2 is read from files under `results/phase4/`.

## Part 1. Protocol

The base design is section 6 of [PHASE_4_PLAN.md](../PHASE_4_PLAN.md). The machine-readable version is [configs/research-phase4.toml](../configs/research-phase4.toml). This section lists what was added or made precise.

### Study A: does the frozen S6R beat the frozen S5H under randomized parameters?

Exactly as planned. `D_s` is the mean over the seven tuning regimes of the paired difference S6R − S5H at seed `s`, with parameters drawn from `STRESS_BOUNDS`. The pilot (430001–430040) fixes N. The validation gate (440001–440080) decides whether the locked seeds (460001 onward, first N) are opened.

### Study B: does a different training recipe beat S5H?

The assignment brief for Phase 4 also asks for new learners. They form a second, separate hypothesis with its own seeds.

| Arm | Reference | The one thing that changes |
|---|---|---|
| c0_s6r | none | The Phase 3 S6R recipe, retrained on fresh seeds |
| c1_rivals | c0_s6r | Half of the training episodes include a frozen rival |
| c2_child | c1_rivals | The S4 inside the catalogue uses the S4_tuned parameters |
| c3_compete | c2_child | 12 public replenishment, queue and best-age features |
| c4_quantile | c2_child | Quantile-regression DQN, exported as its mean or its lowest quarter |
| c5_history | c2_child | Four stacked observations, one second apart |
| c6_potential | c2_child | Potential-based reward `Φ = q(F − mark)`; same objective, earlier credit |
| p1_ppo | c2_child | Masked PPO (3 replicas, feasibility) |
| p2_dsac | c2_child | Discrete soft actor-critic (3 replicas, feasibility) |

- Budget: 2,000 episodes per replica, 5 replicas per arm (3 for the two feasibility arms), matched optimizer seeds.
- Selection uses only seeds 424001–424040. The score is the Phase 3 one: the mean of J over the nominal and the randomized panel. Single replicas show training variance and cannot be selected.
- At most one follow-up arm may combine components. It is allowed only if at least one of c3 to c6 beats c2 by 2 J or more on the selection seeds, it combines exactly the components that did, and it runs before seeds 425001 onward are touched. With exactly one such component the combination is that arm itself, so nothing is trained.
- The winner of selection faces the Study A gate on seeds 425001–425060. If it passes, it is tested once on seeds 465001–465200.
- Study B uses a 97.5 % interval. Study A keeps its preregistered 95 %. The familywise error is therefore at most 7.5 %, and this is reported.

`c6_potential` reads the hidden fundamental while training. The potential is zero at the start and at the end, so it adds exactly zero to the discounted return of every trajectory. It changes when a loss is seen, not which policy is best. The trained policy sees public data only.

### Panels opened once, under the lock, whatever the gates say

The controlled-flow panel (470001–470040) and the competitive panel (480001–480030) describe behaviour and choose nothing. They run once after the lock. This departs from the plan, which would have kept them closed after a failed validation gate. The reason is that the counterparty and competition questions matter even if S5H is retained.

### Deployment rule

1. If no candidate passes validation and then the locked test, S5H stays.
2. If one passes, it is deployed.
3. If both pass, the one with the higher J on seeds 425001–425060 is deployed.

### Arms not planned, with reasons

| Idea | Decision | Reason |
|---|---|---|
| Recurrent network (GRU) | Only if c5_history beats c2 by 2 J or more | A GRU is a costlier version of the same hypothesis and needs a new runtime path |
| Trajectory-CVaR objective | Only if the quantile tail export improves ES5 without losing more than 2 ticks of mean | Same hypothesis at lower cost |
| Self-play | Only if the payoff matrix shows a best-response cycle or a rival that beats S5H by more than 10 ticks | Without either, a league has nothing to learn |
| Continuous SAC | Not run | Prices are integer ticks and quotes usually sit within three ticks of the touch. Rounding makes the critic piecewise constant in the action, so the reparameterized gradient is zero almost everywhere |
| Group DRO training | KL-worst means reported, not trained | Phase 3's adversarial arm S6A already lost 9.7 ticks to S6R |
| Multi-lot actions | Feasibility run with the analytical policy only | The fill model, the reduce-only rule and the risk proof are verified for one lot |

### Amendments

Each was made and committed before the seeds it touches were used for anything.

| Date | Change | Seeds | Reason |
|---|---|---|---|
| 12 Dec 2026 | Estimator study also measures how often bid and ask fill together, and how many lots of a 2- or 3-lot order trade | fit and holdout, unused | The brief asks for joint fills and partial execution. S4 charges inventory risk as if both sides never fill together |
| 12 Dec 2026 | Economic study also runs the frozen S5H with one input group set to its training average, or one action group removed | pilot, unused | Feature and action ablations were left undone in Phase 3. No training is involved |
| 12 Dec 2026 | **c4_quantile retrained from scratch.** The quantile loss switched from quadratic to linear at 10 ticks instead of the declared 1 tick | train | Code review. The scaled reward had been forgotten in the threshold. The first replicas are kept in `runs/p4/superseded/` and were never scored |
| 12 Dec 2026 | **c3_compete retrained from scratch.** The replenishment signal counted our own fills as rival depletion, and the queue estimate could count one trade twice | train | Two reviews. The fix was chosen by its error against the venue's true book on debug seeds. The first replicas are kept and were never scored |
| 12 Dec 2026 | The safety clause of both gates also counts the candidate's matches | validate, validate_b, locked, locked_b, match, all unused | The clause said "zero safety failures", but the code only looked at the solo panels |
| 12 Dec 2026 | Toxicity labels use the 5 s horizon of the forecast, the flow loss is fitted to the expected loss instead of the mean of the losses, and joint-fill dependence is measured inside an episode | fit and holdout, unused | Mathematical review. The old labels mixed a 5 s forecast with 1 s moves |
| 12 Dec 2026 | One more control, `s4:no_forecast`: S4 without a forecast whose loss labels are also learned without it | pilot, unused | M4 forbids reusing loss labels learned under another forecast without a matched control |
| 12 Dec 2026 | KL radii are 0, 0.05 and 0.2 as in M7, with an interval for the paired difference | locked and locked_b, unused | The code had other radii and no interval |
| 12 Dec 2026 | If both studies pass, J is the mean over the nominal and the randomized panel of 425001–425060 | validate_b, unused | The rule above did not say which panel. This is the definition used for selection |
| 12 Dec 2026 | `Improver` ignores its own order when it looks for the best price | match, unused | It kept undercutting itself, against the plan's one-tick rule |

## Part 2. Results

To be filled in from the result files.
