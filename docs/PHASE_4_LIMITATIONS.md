# Phase 4 limitations

What Phase 4 does not show, and why. The results are in [PHASE_4_REPORT.md](PHASE_4_REPORT.md).

## The market is synthetic

* We wrote the true value, the informed traders and the background makers. Informed traders know the value, or the value plus noise. They do not adapt to our policy and do not split orders.
* Trade flow carries information because the simulator makes it so. The strength of that link in a real market is unknown.
* There is one instrument, one venue, a fixed session of 150 seconds and a fee that does not change.
* Nothing here is evidence about live markets or about the official tournament. Its rules are not known to us.

## What the statistics cover

* Every interval is over market seeds for frozen policies. It does not cover what would happen if the networks were trained again. Five replicas per arm show that this variation exists. They do not measure it precisely.
* Two studies were allowed to promote a policy. Study A uses 95 % and Study B 97.5 %, so the chance of at least one false promotion is at most 7.5 % for the interval clause alone. The other clauses make it smaller.
* The flow, competition, estimator and ablation panels are descriptive. Many numbers are shown, and some intervals will exclude zero by chance. None of them was used to promote a policy.
* The same seeds serve all policies within a panel. Differences between policies are therefore precise. The absolute level of P&L is not.

## Learning

* All arms have the Phase 3 network size and 2,000 training episodes. A learner that needs more data, such as PPO, is at a disadvantage. Arms p1 and p2 have three replicas and answer "does it work at this budget", not "which algorithm is best".
* The arms were trained with two versions of the source code. The review fixes changed two arms, which were retrained. The other recipes give identical weights under both versions.
* Arm c3 uses input scaling measured before its tracker was corrected.
* Arm c6 sees the hidden value during training. Its deployed inputs are public.
* Input ablations replace a feature group by its training average in a network that was trained with it. They show what this network relies on. They do not show what a network trained without the group would earn.
* **The action ablations of S5H were computed with a defect.** When the quote S4 asked for carried the name of a removed action, the gate still compared against that action and could play it. The deployed S5H removes nothing, so it is not affected. The published table is kept as it was sealed. Run again on the same pilot seeds with the correction (the old code reproduces the published means exactly):

| Removed | Market | Published | Corrected |
|---|---|---:|---:|
| width choices | nominal | −0.9 [−2.2, 0.5] | −2.3 [−3.7, −0.8] |
| forecast choices | nominal | +0.4 [−1.0, 1.8] | −1.4 [−3.8, 0.9] |
| S2 family | nominal | −5.6 [−8.2, −3.1] | −6.8 [−9.5, −4.2] |
| width choices | randomized | +0.8 [−0.9, 2.7] | +0.1 [−1.8, 2.0] |
| forecast choices | randomized | −0.6 [−2.0, 0.8] | +0.7 [−1.1, 2.4] |
| S2 family | randomized | −1.0 [−3.6, 1.7] | −2.5 [−5.3, 0.3] |

  Removing the one-sided choices or `keep` gives identical episodes before and after. One conclusion changes: in nominal markets S5H does use its width choices. No ablation entered a promotion decision.

## Estimators

* The exposure and toxicity studies use quotes of a random policy, which gives every behaviour a known chance but is not how a good policy quotes. One on-policy check with S4_tuned is included.
* Forecasts and loss labels look five seconds ahead. Other horizons were not tuned.
* The control with the trade-sign filter (`alpha_filter`) keeps loss labels learned under the original forecast. The matched control exists only for "no forecast".
* The logistic loss model uses one regularization strength. The specification suggested comparing three.
* The queue position is estimated from displayed size. Its error against the venue's true queue is reported.

## Rivals

* S5H, the retained policy, ranks last of nine by points and fifth by P&L in the match panel. The promotion rule did not consider this beyond one common rival.
* `Improver` and `RefillResponder` are simple rules. They were never used in training, but a human designed both with this market in mind.
* The empirical game contains only the listed frozen policies. Its equilibrium says nothing about a rival that is not on the list.
* In three-way matches the order of seats is balanced, but there are only two rival types.

## Not built

* **Continuous actions, recurrent networks and group-robust training.** The reasons and conditions are in [PHASE_4_EXPERIMENTS.md](PHASE_4_EXPERIMENTS.md).
* **Self-play.** Its condition was met in the match panel, but only after the validation seeds were spent. It needs a new study.
* **More than one lot in production.** The fill model, the reduce-only rule and the risk proof are verified for one lot. The size study uses a simple policy and shows feasibility only.
* **An official adapter.** The organizer's specification has not arrived. `adapters/official.py` raises an error on purpose.

## Engineering

* Decision times are measured for Python on one laptop. They say nothing about a production system.
* Event digests and scores are identical on macOS and Linux. Some statistics differ in the last digit because the C library rounds differently, so the reproduction check allows 1e−9.
* The lock protects against accidental reuse of seeds and against changes to code or policies. It cannot stop a person who edits the registry by hand. The registry and the evidence are committed, so such an edit would be visible in the history.
