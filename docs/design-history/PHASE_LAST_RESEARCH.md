# PHASE LAST: which score would prefer which policy?

Answer to [PHASE_LAST.md](PHASE_LAST.md), 13 December 2026. Written for the model or person who implements it today.

**Decision.** S5H stays the default. Add one read-only command, `make objective-report`, that takes a scoring rule and says which frozen policy it prefers, by how much, and how sure we are. No training, no new seeds, no mode switch in `make run`.

**Why this is the fastest version that is still worth having.** The report uses only stored episodes and takes about 8 seconds. It answers the question an interviewer will ask ("what if we scored by Sharpe?"), and the rubric gives 20% for adapting to changed constraints. A deployable selector would need new evidence, new packaging and permission to switch, and there is no time for any of the three.

**Status.** The mathematics below is implemented in `src/aegismm/evaluation/objectives.py`, on top of `cb241ba`. Section 7 is the release plan as written on the day; the patch it names is that implementation.

Policy names: **S5H** is the submitted agent. **c4_quantile** is the Phase 4 challenger (`p4` in old tables, C in CHECK 4). **M** is the handoff that quotes c4_quantile and gives control to S5H when the reachable position is 5 lots or more.

---

## 1. What the evidence is

| Evidence | Where | Use here |
|---|---|---|
| Phase 4 matches: 6 policies x 9 shared rivals x 4 markets x 2 seats x 30 seeds | `results/phase4/main/evaluate/match.csv.gz`, sealed and tracked | panel `phase4_match`, 2,160 episodes per policy |
| CHECK 4: 6 policies, 32 other seeds. Matches, alone, alone under stress | `runs/check4/v1`, **ignored by git** | panels `check4_*`; the patch commits a 142 KB extract |
| `p4` is c4_quantile | lock, selection and bundle hash agree (`114ee0b2…`) | verified |
| Equity paths over time | not stored | time-series Sharpe is **unavailable** |
| S6R and S7 in CHECK 4; M in Phase 4 | never played | no comparison of M with S6R is possible |

All of it is retrospective: earlier studies already used these seeds. Nothing here is a fresh test and nothing here promotes a policy.

**The unequal-opponent problem in the brief is real but changes nothing.** The old ranking leaves out self-play, so each policy met a different field. With all nine rivals shared, S5H moves from 97.05 to 97.72 ticks and from .433 to .441 points. It is still fifth of nine by profit and last by points.

## 2. What was wrong with the brief's formulation

1. **Risk alone is not an objective.** An agent that never trades has zero drawdown, zero inventory and zero tail loss. A selector that maximises "ES5" or "minus RMS" as separate goals is asking for that agent. Risk can only enter as a price on profit.
2. **Hand-picked scales decided the answer.** With 10 ticks = 0.05 points = 0.25 lots, the worst regret of S5H, S6R, S7 and c4_quantile comes from one thing: S2_fee carries less inventory. The ranking measured the scale, not the policies.
3. **Regret is not a metric.** It summarises the others, so putting it in the metric vector counts them twice.
4. **An objective-to-policy table in code would look like the lookup table the assignment forbids.** The winner must be computed from rows each time. The patch contains no such table.

## 3. The mathematics

### 3.1 One number replaces the scales

Let `mu` be mean profit per episode and `rho` a risk: volatility (SD), RMS inventory, mean drawdown, or tail loss (minus ES5). H is the incumbent. An additive score is

    J(pi) = mu(pi) - sum_i c_i * rho_i(pi)

State each price as the **share of the incumbent's own profit that the penalty takes**:

    c_i = theta_i * mu(H) / rho_i(H)

Then `J(H) = mu(H) * (1 - sum_i theta_i)`. Not trading scores 0. So a score that ranks the incumbent above doing nothing has `sum theta_i < 1`, and every sensible additive score lies in the simplex `theta_i >= 0, sum theta_i <= 1`. That bound comes from the problem, not from us.

For one penalty, the gain over the incumbent is

    G_theta(pi) = mu(H) * [ (mu(pi)/mu(H) - 1)  -  theta * (rho(pi)/rho(H) - 1) ]
                             relative profit gain          relative risk gain

**Break-even share:** `theta* = relative profit gain / relative risk gain`. If profit and risk both rise, the challenger wins below `theta*`. If both fall, it wins above it. If profit rises and risk does not, it always wins.

In words: c4_quantile earns 16.5% more with 22.3% more volatility, so it wins until a volatility penalty takes 16.5/22.3 = 74% of S5H's profit.

### 3.2 Sharpe is the end of the same line

At `theta = 1`: `G_1(pi) = mu(pi) - (mu(H)/rho(H)) * rho(pi) = rho(pi) * [mu(pi)/rho(pi) - mu(H)/rho(H)]`.

Its sign is the sign of the difference in profit per unit of risk. So with volatility, `theta = 0` is plain profit and `theta = 1` is the Sharpe ranking against H. Drawdown gives the Calmar-type ratio and tail loss the profit-to-ES ratio. One dial covers all of them.

Sharpe here is per episode, zero benchmark, sample SD, pooled over markets and rivals, **not annualised**. It is not a t-statistic: the t-statistic also grows with the number of episodes.

### 3.3 Checking the corners covers every mix

G is linear in `(theta_1..theta_4)`, and a linear function on a simplex takes its minimum at a corner. So if a policy beats H at `theta = 0` and at each single penalty of size `t`, it beats H for **every mix** of penalties with total share up to `t`. Regret, `max_rho J(rho) - J(pi)`, is a maximum of linear functions, so it is convex and its worst case is also at a corner. Five corners plus points replace an infinite family of scores.

**Testing.** "Better under every score up to `t`" is an intersection-union test. Each corner is tested one-sided at 5%, and all must pass. No correction is needed across scores for one policy (Berger 1982). A correction **is** needed across policies, which is one reason these results are labelled exploratory.

### 3.4 Points

With match margin `D = X - Y`, points are `p = P(D > 0) + P(D = 0)/2`. Convert to ticks without a scale: the tick value of a policy's points is **the cash gift per episode that would lift H to the same points**, rival unchanged. It is a quantile of H's margin distribution, it does not depend on which other policies are compared, and it is zero for H.

Under a normal approximation, total profit over N independent sessions beats a rival with probability `Phi(sqrt(N) * m / s)`. For c4_quantile against S5H directly, `m = 17.8` and `s = 38.4`: 68% for one session (observed .69), 85% for five, 93% for ten. Longer finals favour mean profit; short ones are close to a coin weighted 2 to 1.

### 3.5 Changing the opponents or the markets

Let `d_k` be the gain in market-and-rival cell k, with equal weights. The smallest share of the mix that must move to the worst cell before the average gain is zero is found greedily: move weight from the best cells first. Report that share. It needs no assumed ambiguity radius.

### 3.6 Game theory, only what holds

Points satisfy `B_ij + B_ji = 1` exactly, so the points game is symmetric and zero-sum. Absolute profit is not zero-sum, because both agents also trade with outsiders. In the sampled 6-policy points game c4_quantile scores at least .50 against every one of the six, so it is a pure equilibrium and no linear program or mixing is needed. Against all nine, the equilibrium is the rule `improver`: .61 points, but 61 ticks of profit and an ES5 of -135. It shows how far wins and profit can part. It is not a bundle and not a candidate. These are sampled games over 30 seeds, not a statement about the tournament.

### 3.7 Estimators and refusals

| Quantity | Estimator | Refuse or flag when |
|---|---|---|
| Volatility | sample SD, recomputed in each resample | fewer than 2 seeds |
| Tail loss | fractional ES5: worst 5% of mass, part-weight on the boundary episode | H's tail loss is not positive in **every** resample: print the raw change, "no price" |
| RMS inventory | mean over episodes of `sqrt(int q^2 dt / 150 s)`, event time | negative or non-finite |
| Drawdown | mean over episodes of the stored maximum | negative or non-finite |
| Intervals | 10,000 resamples of whole seeds, the same draw for all policies, `random.Random(1717)` | seeds, markets, rivals or seats differ between policies |

Two ES conventions exist. The old gates average the worst `ceil(5% n)` episodes; this report uses the fractional form. On CHECK 4 matches c4_quantile minus S5H is -2.8 in the first and -3.0 in the second. Old verdicts keep their own number.

### 3.8 Toy example, used as a test

Rival always earns 5 ticks.

| Policy | Outcomes | Mean | SD | Sharpe | Worst 10% | Points |
|---|---|---:|---:|---:|---:|---:|
| R | +30 (20%), +1 (80%) | **6.80** | 11.60 | 0.59 | 1.0 | .20 |
| W | +6 (90%), -14 (10%) | 4.00 | 6.00 | 0.67 | -14.0 | **.90** |
| S | +3 or +4.9 | 3.95 | 0.95 | **4.16** | **3.0** | .00 |

Three scores, three winners. (SD here is the population value; the code uses the sample value.)

## 4. Results

Gain over S5H. "Below .74" means the policy wins while that penalty takes less than 74% of S5H's profit.

**Phase 4 matches** (S5H: 97.7 ticks, Sharpe 1.39, points .441)

| Policy | Profit | Points | Volatility | Inventory | Drawdown | Tail loss |
|---|---:|---:|---|---|---|---|
| c4_quantile | +16.1 [13.3, 19.1] | +.117 | +22%, below .74 | +20%, below .82 | +10%, below 1.69 | -10%, always |
| S6R | +2.9 [0.0, 5.8] | +.039 | -4%, always | -7%, always | -9%, always | -23%, always |
| S7 | +4.0 [0.8, 7.3] | +.045 | -2%, always | +4%, below 1.15 | -5%, always | -15%, always |
| S4_tuned | +4.4 [0.8, 8.2] | +.028 | +29%, below .16 | +45%, below .10 | +56%, below .08 | +34%, below .13 |
| S2_fee | -22.8 [-27.4, -18.4] | +.026 | -21%, above 1.11 | -44%, above .53 | -28%, above .83 | -28%, above .83 |

**CHECK 4 matches** (S5H: 104.4 ticks, Sharpe 1.50, points .555)

| Policy | Profit | Points | Volatility | Inventory | Drawdown | Tail loss |
|---|---:|---:|---|---|---|---|
| c4_quantile | +19.0 [15.8, 22.1] | +.079 | +23%, below .78 | +19%, below .94 | +8%, below 2.37 | +12%, below 1.57 |
| M | +11.3 [8.8, 13.9] | +.063 | +7%, below 1.51 | +6%, below 1.87 | -3%, always | +1%, below 8.87 |

**CHECK 4 alone under stress** (S5H: 98.9 ticks)

| Policy | Profit | Volatility | Inventory | Drawdown | Tail loss, ticks |
|---|---:|---|---|---|---:|
| c4_quantile | +9.4 [5.1, 13.7] | +18%, below .53 | +10%, below .97 | +16%, below .61 | 4.7 worse |
| M | +5.1 [1.8, 8.5] | +5%, below .98 | +3%, below 1.80 | +6%, below .91 | 7.5 worse |

Per-episode Sharpe in matches: Phase 4: S6R 1.50, S7 1.48, S5H 1.39, c4_quantile 1.32. CHECK 4: M 1.55, S5H 1.50, c4_quantile 1.44.

### What they mean

1. **S5H is not the best policy under any score tested in matches.** Say this before someone else does. Its case is the burden of proof and its behaviour alone under stress, where it has the smallest tail loss and ties for the best Sharpe (1.23).
2. **If the tournament scores profit or wins, c4_quantile is the better entry.** Two studies with different seeds agree. With one-sided 95% confidence it survives a volatility penalty of up to 60% of S5H's profit in both match panels, and 35% alone under stress. For **every mix** of the four penalties the figure is 60% in Phase 4 but only 30% in CHECK 4, where the tail estimate is noisy. The gain would vanish only if 36% (Phase 4) or 49% (CHECK 4) of the market-and-rival mix moved to its worst cell; for points 22% and 18%.
3. **If it scores Sharpe, c4_quantile loses** and S6R or M leads. These two were never played on the same seeds.
4. **c4_quantile's gain comes mostly from trends:** +48 and +54 ticks there, +5.4 and +7.5 on average over the other three markets. In balanced markets it is -3.7 and +0.4. If the venue does not trend, most of the edge is gone.
5. **S6R looks better than S5H everywhere in the Phase 4 matches, but do not act on it.** Its lower bound on profit is +0.4 before any correction for five policies, it loses 11.6 ticks in trends, and it failed its fresh validation (-1.9 [-4.8, 0.9]).

### Hard limits and old verdicts

Position, credit, message, fee and accounting checks are hard in every study and had zero failures here. No score can trade against them. The +0.25-lot inventory limit and the 5-tick tail limit were **promotion limits**: preferences fixed in advance, not venue rules. The old verdicts stand as written. In the language of section 3, refusing c4_quantile on inventory means valuing a lot of RMS inventory at more than 49 ticks on CHECK 4, which is 94% of what would make S5H itself worthless. That is a legitimate house limit. It is not an estimate of the tournament's score.

**Drain.** In the last 10 seconds a repriced order and its replacement can both be live for one cancel delay, so the position can pass zero. The ±10 limit still holds. The branch documents this and leaves it unchanged. Write "reduce-only quotes", never "strict reduce-only".

## 5. The selection rule

1. Official score known: compute that score on the stored rows. Additive rules with `--price`. A nonlinear rule needs a small reviewed function, never an expression typed on the command line.
2. Score unknown: report break-even shares, and the minimax-regret policy at caps 0.5 and 1. Do not average over scores; that would be a hidden prior.
3. A policy replaces the default only after a **new** study with fixed rules. This report cannot do it.
4. Ties go to the incumbent, then alphabetical.

Minimax regret over profit, points and all penalty mixes, in ticks: at cap 0.5, c4_quantile leads both match panels (0.0 and 0.8, against 20.8 and 19.0 for S5H). At cap 1, S6R leads Phase 4 (13.2) and M leads CHECK 4 (11.9). Regret depends on which policies are in the list; break-even shares do not. Prefer the shares when the two disagree.

## 6. Why there is no fresh confirmation today

It would not change what ships. The one open question is M's tail under stress: -7.5 ticks against a limit of -5, with a standard error of 7.4. To show "no worse than -5" with 80% power if M truly equals S5H, the standard error must fall to `5 / (1.645 + 0.842) = 2.0`. That takes about 434 seeds, or 6,100 episodes for both policies, near 10 minutes at the 10.1 episodes per second measured in CHECK 4. The run is cheap. Registering it, packaging a two-network composite for `make run` and Docker, and defending a default changed an hour before the cutoff are not. Keep it as the stated next study. Do not use seeds 912001-912160 for it.

## 7. Plan to 17:00

**Two things come first.**

- **The disk ran full at 15:10** (137 MB free) and tests failed with "No space left on device". At 15:14 it had 4.7 GB free. Check `df -h` before the Docker build and the final clone. If you clean up, keep `runs/check4` and `runs/p4`: the raw evidence is only there.
- **No commit can be submitted yet.** `SUBMISSION.md` still says `Roll: <fill in>` on both branches.

| By | Step | Done when |
|---|---|---|
| 15:25 | `git switch feature/industry-enhancements`, which is `main` plus 10 commits with green CI. Fill in the roll number, commit, push | CI running: this is the **fallback SHA** |
| 15:30 | Send the coordinator the questions below | sent |
| 15:35 | `rm scripts/phase_last_audit.py` (the patch contains it with one fix), then `git apply --index patches/phase_last_objectives.patch` | `pytest tests/test_objectives.py`: 16 pass |
| 15:50 | Read `objectives.py` against section 3. You must be able to derive 3.1 to 3.3 on a whiteboard | reviewed |
| 16:05 | Documentation (section 8) | word count at most 800 |
| 16:15 | `make lint`, full `pytest` (about 4 min), `make run`, `make p4-reproduce`, `make docker-smoke` | all pass |
| **16:20** | Commit, fast-forward `main`, push. **Hard stop for code.** CI takes 14 to 22 minutes | CI running |
| 16:45 | CI green: fresh clone, `make run`, send that SHA. Not green: send the fallback SHA | sent |

If anything slips, drop the patch and submit the fallback. The phase is optional; a valid SHA is not.

**Questions for the coordinator**

> 1. How is the tournament scored: total profit, matches won, or a risk-adjusted measure? Does leftover inventory count?
> 2. After 5 PM, may we choose between configurations already inside the frozen commit?
> 3. Are fill probabilities fitted from simulated data acceptable under the "lookup tables" rule?

**Decision tree**

| Answer | Action |
|---|---|
| No answer by 16:10 | Submit S5H |
| Profit or wins, and one entry only | Your call, and it needs an honest label: "chosen for the announced score from retrospective evidence; it failed our inventory limit". Add the configuration below |
| Profit or wins, and switching allowed | Default S5H, plus the configuration below |
| Sharpe or another risk-adjusted score | S5H. The leaders, S6R and M, each failed the gate fixed for them |
| A custom formula | `make objective-report PRICES="--price inventory=10 --price tail=1"` |

The configuration is a copy of `configs/submission-demo.toml` with c4_quantile first in both tables:

```toml
[demo.bundles]
C4 = "results/phase4/main/bundles/c4_quantile.json"
# ... the three existing lines
[demo.sha256]
C4 = "114ee0b2282af606abf40b878e56febdc3334875b2f1a297c5129af8b0ae463e"
# ... the three existing lines
```

Tested: `python -m aegismm --config <that file> demo` passes every check in 25 s. Docker also needs one `COPY` line for the bundle. No configuration can play the official venue: `adapters/official.py` is still unimplemented because the contract is unknown.

## 8. Implementation contract

| File | Content |
|---|---|
| `src/aegismm/evaluation/objectives.py` | rows, per-seed sums, `gain`, `break_even`, `analyse`, `regrets`, `custom`, `tolerance`, `report`. No simulator import |
| `scripts/objective_rows.py`, `scripts/phase_last_audit.py` | validate the sealed evidence, then write the two row files |
| `results/objectives/` | `phase4_rows.csv.gz`, `check4_rows.csv.gz` (hashes pinned in the module), `report.json` |
| `cli.py`, `Makefile` | `aegismm objectives [--price RISK=TICKS] [--draws N] [--out-file F]`, `make objective-report` |
| `tests/test_objectives.py` | toy example, break-even, Sharpe equivalence, random mixes against the corners, ES and SD against the plain formulas, refusals, agreement with both sealed studies |

**Traps found while building it**

- The seed inventory test scans `results/**/*.csv*` and `scripts/*.py` for seed numbers. One combined row file broke it, and so does the current untracked `scripts/phase_last_audit.py`. Rows are therefore split by study, and the script reads its seeds from `develop_inputs.json`.
- A JSON file under `results/` with a `bundle_sha256` key is loaded as a bundle by `test_check1.py`.
- Adding a field to `AgentCfg`, `SimCfg` or `Config` changes `config_hash` and breaks `make p4-reproduce`. The patch adds none.
- When H's tail loss is near zero, a ratio explodes. The first version simply dropped that column, which hid the one place where the challengers are worse. It now prints the raw change.

**Acceptance numbers** (exact, no resampling): Phase 4 c4_quantile profit +16.08, points +.1167, volatility break-even .738. CHECK 4 c4_quantile +19.01 and .779; M +11.33 and 1.51; M's stress tail loss +7.5.

**`SUBMISSION.md`** is at exactly 800 words, so every addition needs a cut. These edits give 798, and the roll number saves one more:

1. Section 3: "shows Phases 2–4 and replays decisions" becomes "replays decisions".
2. Section 5: 1,459 and 1,431 tests become 1,475 and 1,447.
3. Section 6, CHECK 4: the last paragraph becomes "None passed: S5H stays. No safety violations. Decision p99 0.36 ms."
4. Section 6, new: "**Other scores** (same matches, `make objective-report`): c4_quantile earns 18% more with 23% more volatility: it leads on profit and wins, not per-episode Sharpe (S5H 1.50, c4_quantile 1.44, M 1.55)."
5. Section 6, Stress: "**Stress**, 180 episodes: an optional loss guard changed P&L by −0.8 [−4.0, 2.4]; not deployed."
6. Section 7: drop ", where c4_quantile ranked first by P&L"; "quotes are one lot, and intervals do not cover retraining" becomes "quotes are one lot; intervals exclude retraining".

Also add one `README.md` line for the command, one row in `docs/ai-audit.md` (the hidden tail column is a good example of an AI mistake), and move this file and `PHASE_LAST.md` to `docs/design-history/`.

## 9. Review checklist

- [ ] `make run` still plays S5H with the same hash and replay digest
- [ ] Nothing under `results/phase*`, `results/check*` or `state/` changed
- [ ] No policy named as the answer to a score anywhere in code
- [ ] The report says "retrospective" and "promotes nothing"
- [ ] `patches/`, the zip and `CHANGES (1).md` are not committed
- [ ] The SHA sent is the SHA whose CI is green

## 10. In the interview

"We did not know the score, so we asked which scores would change our answer. We express a risk penalty as the share of our own agent's profit it takes. Zero is pure profit, one is Sharpe. Our challenger earns about 17% more with 22% more volatility, so it wins until the penalty takes about three quarters of our profit. We still ship the incumbent: the challenger failed a limit we fixed before looking, and this analysis uses seeds we had already seen. If you tell me your score now, I can show you which policy it prefers."
