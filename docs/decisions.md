# Decisions, trade-offs and known limitations

Local design choices (not Yubi rules): one instrument, continuous price-time book, Python, integer
ticks/lots/subticks, deterministic discrete-event simulation. All numbers in `configs/` are hypotheses.

## Phase 1 decisions (retained)

| Decision | Why | Cost / limit |
|---|---|---|
| Standard library only at runtime | `make run` builds in seconds; nothing to pin but the interpreter | pure-Python matcher; see the 10× profile in `docs/PHASE_2_REPORT.md` |
| Integer ticks, lots, subticks (1 tick = 100) | exact cash/fees; half-tick midpoints stay exact | fee granularity 0.01 tick |
| Four delivery streams (book, trade, ack, fill), ordered within each | lets a cancel ack overtake an earlier fill report, the race the gate must survive | no cross-stream clock model beyond that |
| Heartbeat `BookUpdate` every 250 ms | a quiet book must be distinguishable from a dead feed | heartbeat period is a staleness floor |
| Exposure counts cancel-pending orders until the implied fills are accounted | exact bound under any fill order | a slow cancel can block new size at the limit |
| One working order per side; replace = cancel + new; never cancel `SENT` | keeps queue priority; a cancel cannot overtake its own submit | a stale `SENT` quote is replaced one decision later |
| Background makers quote around a *lagged* noisy F | creates the stale quotes the informed taker picks off | adverse-selection strength is a simulator parameter, not a measurement |

## Phase 2 decisions

| Decision | Why | Cost / limit |
|---|---|---|
| **Fail closed** on any ambiguity (invalid/conflicting report, gap, timeout, mixed or mismatched snapshot) | exposure must never be guessed | a flaky venue means long pauses; bounded retries then halt |
| Snapshots are a **local protocol guarantee**: delivered after every earlier private event | lets a watermark above ours prove loss (lost final report) | the official venue may not offer it; then the agent halts rather than guesses (`snapshots_available=False`) |
| Periodic audited snapshots (every `reconcile_every_ms`) | the only way to see a lost *last* private event | costs message budget (one token per audit) |
| Exposure windows resolve `no_fill` only after an **audited snapshot** | a delayed report must never be mislabeled a miss | labels arrive up to one audit interval late; the final tail is censored |
| Decision-time label contract (`DecisionRec`) | forecast, reference and epoch are frozen when the order is decided | one record per decision per side; memory is bounded per order |
| Local score `local_v2` = `W_liq − W₀`, last valid venue mark, stress for unliquidated lots | no oracle fallback; starting wealth included | stress value is a convention, reported separately |
| Credit/limit proofs rely on `fee ≤ minimum notional` | sells can never debit cash | `Instrument` rejects larger fees |
| Strict reduce-only inside `drain_s` | pending sells counted | fills can still race pending cancels, and a repriced order overlaps its replacement for one cancel delay (MATH.md section 7); reported as `pending_risk_at_final` |
| **k (A–S arrival decay) is a tuned scenario parameter** (design v2) | the half-width is ≈ 1/k, so with k fixed the grid could not move the width, the dominant P&L driver | k is chosen on validation only; it is not estimated from fills |
| Ablation family inherits the matched baseline's tuned γ and k | the only differences inside the family are the ablated terms | the original `s2` keeps its own tuning, so `s2_fee − s2` measures the fee/legalization handicap |
| One predeclared **primary** contrast (`s3` vs `s3_alpha`, forecast frozen); all others secondary with Holm adjustment | multiplicity control | a null primary is reported as null |
| Two intervals for every contrast (regime-stratified and seed-cluster); the wider governs | a seed is shared across regimes | conservative |
| Test seeds from design v1 (4001–4030) **retired** after they motivated the v2 design | test-informed design needs a fresh holdout | v2 uses 5001–5030, evaluated once |
| `StrategyBundle` (JSON, schema-versioned, hashed, loads offline, fails closed) | no hidden `runs/` dependency; S4 is never mislabelled | the bundle embeds the fill model (size grows with cells) |
| Per-bot latency in `BotSpec`, not per seat or per exchange | "delayed cancels" delays exactly the named bot | one latency config per bot for both directions |
| The frontend computes nothing: `frontend-data` writes final JSON (incl. quote steps, execution edges, verdict headline) | one source of truth; the UI cannot disagree with the report | a new view needs a new field in `frontend_data.py` |
| Every policy reports quote components with one schema (`policies.components`) | one waterfall is exact for every policy; tested | policies must not log ad-hoc keys |
| Tie rule `exact_subticks_v2` | Phase 1's 0.5-tick tolerance hid small differences | exact ties are rare, so W/T/L is mostly W/L |

## Phase 3 decisions

| Decision | Why | Cost / limit |
|---|---|---|
| Learn **which behaviour** to use, not raw prices | small action space, interpretable, analytical fallback | cannot find quotes outside the catalogue; the direct 25-action model did worse |
| The risk gate and engine stay outside the learner | hard limits never depend on a network | the learner's intention can be overridden; that is part of the environment |
| PyTorch for training only; inference in pure Python | zero runtime dependencies, offline container | 0.33 ms p99 per decision for five networks |
| Single network, average and gated ensemble compete on validation | one network is noisy; the gate contains S4 as a limit | five networks to train and evaluate |
| Separate seeds for tuning, champion choice and test | tuning luck must not decide the champion | more episodes |
| `lock.json` hashes configuration, code and bundles; evaluation refuses a mismatch and a second run | the test set is opened once | any source edit after the lock blocks evaluation |
| **S5H promoted; S6R not**, although S6R scored higher on the test | the champion is fixed on validation | S6R needs a new study on fresh seeds |
| S4 re-tuned as a control | learning must be compared with plain re-tuning | S4_tuned matched or beat S5H on raw P&L, at higher risk |

## Phase 4 decisions

| Decision | Why | Cost / limit |
|---|---|---|
| Two hypotheses with separate seeds: A (frozen S6R against S5H) and B (best newly trained learner against S5H) | A was the open question of Phase 3. The brief also asks for new learners, and mixing them into A would change its hypothesis | Two chances of a false positive. A keeps 95 %, B uses 97.5 %, so the familywise error is at most 7.5 % |
| Every training arm changes one component of its reference arm | A gain can then be assigned to that component | Interactions are tested only by the one follow-up arm that the rule allows |
| **Arm c6 reads the hidden true value during training.** Its reward adds a potential that is zero at the start and at the end | It moves the credit for an adverse fill closer to the fill, and cannot change the return of any trajectory | Training uses information the agent never has. The deployed inputs are public. A win of c6 would have to be reported with this caveat |
| The flow and match panels are opened once under the lock, even if both studies fail validation | The counterparty and competition questions matter when the incumbent stays | This departs from [PHASE_4_PLAN.md](design-history/PHASE_4_PLAN.md), which would have kept them closed. They are labelled descriptive and choose nothing |
| The latency matches follow the plan's description, which gives 3,840 matches for S5H and S6R, not the 1,920 it states | The stated number is half of what its own list of conditions multiplies to | Twice the episodes. The Study B policy adds 1,920 more |
| A new policy can be promoted only as a bundle in the existing format | No new code path in the deployed agent | Research policies (GLFT, S4 variants, sized S2) cannot be deployed, whatever they score |
| An order id is spent on first use, also when the order is refused | The differential test found that the book allowed reuse, against [PROTOCOL.md](PROTOCOL.md) | None. No participant reuses ids, and all earlier digests still match |
| Arms c0, c1, c2, c5, c6, p1 and p2 keep the weights trained before the review fixes; c3 and c4 are retrained | The fixes touch only the competition features (c3) and the quantile loss (c4). A check trains the other recipes with both code versions and compares the weights: 50 episodes of each recipe gave identical files | Two code versions in one comparison. `select.json` records the code hash of every arm |
| c3 keeps the input scaling measured with the old tracker | The scaling is a fixed affine map shared by all arms, and the change of the tracker is small | The 12 new inputs are not scaled to exactly unit variance |
| An episode without a valid final price is left out of the averages and fails the safety clause | It has no P&L. Filling in a number would be an invention | It has not happened in any episode so far |
| **S5H is retained** although c4_quantile earned 7.4 ticks more in randomized markets | It failed the tail check, which was fixed before training. The limit was not changed after the result | S5H is weaker in matches. If the official score is profit against other bots, this choice should be tested again on new seeds |
| Self-play was not run although its condition was met | The condition was seen in the match panel, after validation was spent. It would be a new study with new seeds | The question stays open |
| The fitted `FillModel` stays in the deployed agent, although the assignment disqualifies "lookup tables" | It is a statistical estimate: pooled, shrunken fill rates learned from training episodes, used as one input of a price formula. It stores no answers, seeds or scenarios, and the agent was tested on markets it never saw | The rule does not define the term. The question is open with the coordinator. S2_fee needs no fill model and is the fallback |
| Continuous SAC, group-robust training and multi-lot production quotes are not built | Reasons and evidence are in [PHASE_4_EXPERIMENTS.md](PHASE_4_EXPERIMENTS.md) | These questions stay open |

## Known limitations

* Phase 3: the gain is not shown in randomized markets, and the interval does not cover retraining with new random seeds.
* Phase 3 action shares use the first name when two behaviours give the same quote; use `behaviour_vs_incumbent.json` to see departures from S4.

* Synthetic data only; the informed taker sees F (or F+ε) and trade flow is mechanically informative.
* Single instrument, one-lot quotes; S4 is verified for one lot only.
* The forecast is fitted on on-policy samples from a quoting bot; a different policy shifts the distribution.
* `official.py` is intentionally unimplemented; Docker could not be built in this environment (no daemon).
* Validation reuse: the validation seeds (3001–3016) informed both design v1 and v2 selection (allowed for validation, but
  validation scores are optimistic for the selected parameters).
