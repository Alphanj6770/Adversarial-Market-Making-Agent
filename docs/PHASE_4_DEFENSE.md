# Phase 4: questions and answers for the technical defence

Short answers first, then the detail to give if asked. Numbers come from [PHASE_4_REPORT.md](PHASE_4_REPORT.md).

## The result

**What did Phase 4 achieve if nothing was promoted?** It answered two questions with fresh data. S6R is not more robust than S5H (−1.9 [−4.8, 0.9] in randomized markets). A learner that predicts the return distribution earns 7.4 [3.3, 11.4] ticks more than S5H there, but its worst 5 % of episodes are 12.4 ticks worse. The rule allowed 5.

**Why not promote it anyway? It passed 17 of 18 checks.** The limit was fixed before training. If we move a limit after we see the result, the test no longer means anything. A bootstrap also says that the worse tail is probably real (−21.1 to −2.0).

**Is S5H then the best agent for a tournament?** Not necessarily. In our matches it ranks fifth of nine by profit and last by points, and c4_quantile ranks first by profit. That panel was descriptive and was not allowed to choose a policy. With the official scoring rule we would run a new test on new seeds.

**What gave the most improvement?** The better analytical strategy inside the learner, not a more complex learning algorithm. PPO, SAC, observation history and extra market inputs did not help at this budget.

## Mathematics

**Derive the reservation price.** With value `x + qS` and risk cost `γσ²τq²/2`, holding one more lot changes the cost by `γσ²τ(q + ½)`. The price at which we are indifferent to a small trade is `r = m − qγσ²τ`. A long position lowers both quotes, so the ask fills sooner and the bid later. The `½` goes into the spread.

**What is different in GLFT?** Avellaneda–Stoikov is an approximation with no position limit. GLFT solves the problem with a limit `|q| ≤ Q`. The substitution `v = exp(…θ)` turns the HJB equation into a linear system `v' = −Mv` with a tridiagonal `M`. The optimal distance is `c + ln(1 + γ/k)/γ + θ_q − θ_(q±1)`, so it depends on `q` in a nonlinear way close to the limit.

**Why not plain implicit Euler?** `M` can have a negative eigenvalue. If the time step is too large, `I + ΔtM` is no longer an M-matrix and the solution can become negative. The distance is the logarithm of a ratio of `v`, so it then does not exist. We solve for `e^(−2ηt)v` instead. That adds `2η` to the diagonal, keeps the matrix dominant for every step and leaves the ratios unchanged. Audit item A2, with a test that shows the failure.

**Did you find an error in your own specification?** Yes, two. The long-run GLFT slope used the arrival rate without the fee (A1), and the Euler scheme could lose positivity (A2). Both are in [PHASE_4_MATH_AUDIT.md](PHASE_4_MATH_AUDIT.md).

**How do you estimate a fill probability without bias?** By exposure: the model sees fills and live seconds for every order, also for orders that were cancelled. Dropping cancelled orders answers a different question and overstates the chance. The cumulative-incidence chart shows the size of that error.

**Why is the two-state filter not a better toxicity signal by construction?** It assumes that trade signs persist given a hidden state. If signs do not persist, its best persistence parameter is zero and it says nothing. We estimate that parameter on training episodes and test the filter on others.

**Expected shortfall: which definition?** The promotion gate uses the mean of the lowest `ceil(0.05n)` episodes, as in Phase 3. The fractional definition weights the last observation partially. Both are in the report. We did not change the gate's definition, because that would make the two phases impossible to compare.

## Statistics

**What is the unit of replication?** The seed. Seven regimes on one seed share random draws, so treating them as seven observations would make the interval too narrow by up to √7. We average the paired difference over regimes within a seed and resample seeds. A test builds perfectly dependent regimes and checks that the interval does not shrink.

**Why two studies?** S6R against S5H was the open question of Phase 3. The new learners are a different hypothesis. Each has its own validation and locked seeds. The familywise error is at most 5 % + 2.5 % = 7.5 %.

**Could you have tuned on the test set?** The lock file stores the hash of the code, the configuration, the policies and the task list before any locked seed is opened. A separate append-only file records every opening. A second lock cannot open a spent split. If a validation gate fails, the locked split of that study stays closed for good.

**What does the sample size guarantee?** 80 % power against zero at a true effect of 2 ticks. It does not guarantee 80 % power for the whole gate, which also needs an estimate of at least 2 ticks. At a true effect of exactly 2 that clause passes about half the time.

**Does the interval cover retraining?** No. It is conditional on the frozen networks. A new training run could be better or worse. The spread between single networks of one arm gives an impression of that variance, and Phase 3 already showed that it is large.

## Architecture and systems

**Why is the risk gate outside the learner?** Limits must hold for any network output, including a corrupted one. The gate reserves capacity for every live and in-flight order, so the position stays inside the limit for every order in which messages can arrive.

**What happens when a message is lost?** A sequence gap starts a new epoch. The engine stops quoting, asks for a snapshot, reconciles orders and fills against it, and drops duplicates by fill id. The reliability tests run whole episodes with lost, duplicated and delayed messages, and check the ledger and the limits.

**How do you know the matching engine is right?** A second, deliberately simple matcher replays the same random commands. The two must agree on every fill, every rejection and the complete book. The comparison also has to catch a planted bug (last in, first out), so we know that it can fail. It found one real defect in Phase 4: a refused order id could be used again.

**How do you prove there is no leakage?** In three ways. The agent package cannot import the evaluation modules that see the true value, and a test checks the imports. A test changes the hidden state, delivers the same messages, and requires identical decisions. The frontend marks every panel that uses hidden information.

**Arm c6 uses the true value in training. Is that not leakage?** It is privileged information in training only. The deployed network receives public inputs. The extra reward is the difference of a potential that is zero at both ends of an episode, so every trajectory keeps the same discounted return, and the best policy does not change. It is recorded as an explicit decision in [decisions.md](decisions.md).

**Why pure Python?** Correctness and review come first, and the measured decision time is far below the 250 ms decision interval. The profile shows that no single function dominates, so a native rewrite of one hot loop would gain little.

**What does the container guarantee?** The agent runs offline, without PyTorch, from a bundle whose hash, schema and shapes are checked. A bundle that fails a check is refused. It never falls back to another policy silently.

## Learning

**Why Double DQN and not only PPO?** The action set is small and discrete, data from old policies can be reused, and the mask of legal actions is easy to apply to both the choice and the target. We ran masked PPO and discrete SAC with the same budget as feasibility arms to check this choice.

**Why no continuous action?** Prices are integer ticks and useful quotes are within a few ticks of the touch. After rounding, the value is a step function of the action, so the gradient that continuous SAC relies on is zero almost everywhere.

**What does domain randomization do here?** Training episodes draw volatility, drift, depth, noise, informed flow, refresh rate and latency from bounds in the configuration. The stress panel draws from wider bounds. The report separates cells inside the training bounds from cells outside.

**Why not self-play?** It was allowed only if the payoff matrix showed a best-response cycle, or a rival that beat the incumbent by more than 10 ticks. There was no cycle, but c4_quantile beat S5H by 17.8 ticks, so the condition was met. We saw this only after the validation seeds were spent. Running it then would have been a new study designed with the answers in view, so we left it open and say so.

## Assignment rules

**Lookup tables are forbidden. Is the fill model one?** It holds counts of filled and unfilled orders for a few combinations of side, distance, depth and order age, and turns them into smoothed probabilities. We say that openly. It is an estimator with learned parameters, like a regression on categories: it stores no market, seed or answer. A logistic alternative (the hazard model) predicted fills about as well, so the agent does not depend on the table form, but it earned less. If the coordinator reads the rule more strictly, S2_fee needs no fill model.

**What breaks at ten times the load?** The analytical agent handles 124,000 events per second at ten times the normal message rate on one core, so the simulator's own speed is not the limit. An O(history) check was the first real bottleneck and is fixed. Next are the Python event heap and network inference at 0.3 ms per decision.

## Limits to admit without being asked

* All data are synthetic. Informed traders know the true value of a model that we wrote.
* The agent quotes one lot. Larger sizes were measured with S2 only.
* The rivals are simple rules and our own policies. The official opponents may behave differently.
* The official tournament rules are not known. The adapter is a documented stub.
* Python timing is not evidence about a production system.
