# AegisMM — adversarial adaptive market maker (Yubi Problem 3)

A reproducible local exchange, a market-making agent that explains each quote in ticks, and a benchmark built to answer one
question honestly: **does estimating adverse-selection cost separately per side improve net liquidation P&L over a matched
inventory-aware baseline when informed traders and rival makers compete for the same liquidity?**

**Short answer on this simulator: no.** On a fresh 300-episode holdout the fill-conditioned toxicity term adds −0.2 ticks
(95 % CI [−2.3, 2.1]) once the forecast is held fixed, and the forecast itself is *worse* than the matched baseline on average.
The highest-P&L policy (the S4 candidate scorer) is +11.4 ticks over the original A–S baseline but not better risk-adjusted. Full
numbers, intervals, caveats and unresolved issues: [docs/PHASE_2_REPORT.md](docs/PHASE_2_REPORT.md).

**Phase 3: does learning when to switch quoting behaviour help? Yes, modestly.** A Double DQN that picks among 12 fixed behaviours earns
+6.8 ticks per episode over the frozen S4 (95 % CI [4.8, 8.8], 1,000 fresh episodes), with less inventory and a better tail. It
passed the promotion rule fixed before the test. Re-tuning S4 alone earns at least as much raw P&L at higher risk, and the gain was not
seen in randomized markets: [docs/PHASE_3_REPORT.md](docs/PHASE_3_REPORT.md).

**Phase 4: does a better learner or a more robust training recipe beat that policy? Not enough to replace it.** Nine new training recipes were
compared. The best one, c4_quantile, earns more than S5H in randomized markets: +7.4 [3.3, 11.4] ticks (97.5 % interval), but its worst 5 % of episodes
are 12.4 ticks worse and the rule fixed beforehand allowed 5. The frozen policy trained in randomized markets shows no gain there (−1.9 [−4.8, 0.9]).
S5H stays, and the final test seeds were never opened: [docs/PHASE_4_REPORT.md](docs/PHASE_4_REPORT.md).

**Two follow-up studies, same answer.** CHECK 3 tested two one-tick corrections of the analytical quoter; neither won more matches:
[CHECK3_RESULTS.md](docs/design-history/CHECK3_RESULTS.md). CHECK 4 tested c4_quantile again and two versions that hand over to S5H when positions get large. All three earned
more than S5H (+8.8 to +19.0 ticks), and each missed at least one risk limit fixed beforehand, so the confirmation seeds stayed closed and S5H is still the
agent: [CHECK4_RESULTS.md](docs/design-history/CHECK4_RESULTS.md).

Everything is synthetic. The brief leaves the official mechanism, fees, limits and scoring unspecified, so one instrument, a
continuous price-time book and Python are local choices ([docs/decisions.md](docs/decisions.md)). The official adapter is
intentionally unimplemented ([docs/PROTOCOL.md](docs/PROTOCOL.md), [docs/tournament.md](docs/tournament.md)).
Design: [idea.md](docs/design-history/idea.md), [YUBI_MARKET_MAKING_PLAN.md](docs/design-history/YUBI_MARKET_MAKING_PLAN.md); review: [PHASE_2.md](docs/design-history/PHASE_2.md);
Phase 3 specification: [PHASE_3.md](docs/design-history/PHASE_3.md), plan: [docs/PHASE_3_PLAN.md](docs/PHASE_3_PLAN.md);
mathematics with units and references: [docs/MATH.md](docs/MATH.md).

## Run

Prerequisite: [uv](https://docs.astral.sh/uv/) 0.13.13. The runtime has **no third-party dependencies**;
only training the Phase 3 networks needs PyTorch (optional group `rl`).

```text
make run                 # THE SUBMITTED AGENT (S5H) on sample inputs: trades, replays, plays opponents, PASS/FAIL. No training, no network
make docker-run          # the same in a container; needs only Docker. Output in runs/demo-*/
make verify              # full test suite + both demos (tests that need PyTorch are skipped without it)
make research            # Phase 2 pipeline: fit/select on train+validation, then ONE locked evaluation (~10 min)
make regression          # Phase 1 parameters on the retired Phase 1 seeds (regression check, not a holdout)
make tournament-mock BUNDLE=runs/<run>/fit/model_manifest.json    # explicit artifact only
make bench               # S5H: events/s, decision latency percentiles, memory, 10x profile
make stress              # S5H with and without the session guard in 6 stress regimes x 30 seeds (~75 s); safety-gated
make lint                # ruff correctness rules (pinned 0.17.7 via uvx)
make docker-smoke        # no-cache build from the pinned digest, then the same demo with --network none
python -m aegismm baseline-demo                 # the untuned rules of Phase 1; regression check of one replay digest
python -m aegismm match --bundle A.json --versus B.json    # two bundles against each other (without --versus: built-in rules)
python -m aegismm replay runs/<demo-run>/       # re-derives the venue ledger; a digest is mandatory
python -m aegismm export trend 101 --out <dir> [--bundle model.json]   # one-episode bundle for the Inspector UI
```

Phase 3 (the `rl-*` training targets install PyTorch on first use):

```text
make rl-smoke            # every Phase 3 stage on debug seeds; correctness only, not evidence
make phase3 OUT=runs/new # full study: tune, train, select, lock, evaluate once, matches (~4 h on an Apple M4)
make docker-rl-smoke     # the trained policy in matches: no PyTorch, no network
make tournament-mock BUNDLE=results/phase3/selected_bundle.json
```

Phase 4:

```text
make p4-smoke            # the whole locked workflow on debug seeds (~2 min); correctness only, not evidence
make p4-reproduce        # published evidence: file hashes, every statistic from stored rows, 48 replayed episodes (~20 s)
make objective-report     # which frozen policy each possible score would prefer, from stored episodes (~10 s, retrospective)
make p4-prepare p4-train p4-select P4_OUT=runs/p4/new      # ~4.5 h on an Apple M4; installs PyTorch
make p4-estimators p4-economic p4-pilot p4-validate p4-lock p4-evaluate p4-match p4-timing p4-report P4_OUT=runs/p4/new
make p4-profile          # where training time goes
```

The validation and match seeds of Phase 4 are spent. A new study needs new seed ranges in `configs/research-phase4.toml`; the code refuses to reuse the old ones.

`research` refuses to overwrite an existing run (`runs/p2-<code>-<config>-<quick|full>`), exits 3 if no deployable policy
satisfies the declared limits (no artifact is produced), and exits 4 if any risk gate fails or the code changed during the run.
Every manifest records the git SHA and dirty flag, code/config/lockfile hashes, seeds, Python and platform.

## Inspector (frontend)

A read-only web app over the evidence: a system overview, then every Phase 2, 3 and 4 result and an episode explorer. Needs Node.js.

```text
make frontend-data       # writes frontend/public/data/ (not in git; run this first)
cd frontend && npm ci && npm run dev
```


```text
npm run build            # static site in frontend/dist/
npm test                 # unit and browser tests (browser tests need the build and Google Chrome)
```

The backend hands a frontend **final numbers only**: verdict headline, contrasts with both intervals, per-policy and
per-regime tables, safety, head-to-head, model quality, provenance, and three replayed episodes with per-fill execution
edges, fee-net markouts and a step-by-step quote explanation for every decision. Field reference:
[docs/FRONTEND_DATA.md](docs/FRONTEND_DATA.md); build brief for the UI: [frontend.md](docs/design-history/frontend.md).
The same command writes the Phase 3 files: [docs/FRONTEND_DATA_PHASE3.md](docs/FRONTEND_DATA_PHASE3.md), brief: [frontend_phase3.md](docs/design-history/frontend_phase3.md).
Phase 4 files: [docs/FRONTEND_DATA_PHASE4.md](docs/FRONTEND_DATA_PHASE4.md).

## Architecture

```text
 hidden fundamental F ──► background makers (lagged, noisy)      ┐
 noise takers ───────────► Exchange: FIFO book + exact ledger ◄──┤  one seeded RNG stream per
 informed taker (F + eps)► versioned event log + hash            │  participant / transport
                              │ 4 delayed streams: book, trade, ack, fill (+ snapshots)
                              ▼
        AgentEngine (single writer) ── delivered events only ──► Features ► Policy
             ledger · OrderManager · RiskGate (reserves BEFORE submit) · recovery (timeouts, audited snapshots)
                              │ actions (submit / cancel / snapshot)
                              ▼
                      LocalBot transport (per-bot latency, FIFO per channel)
```

| Module | Role |
|---|---|
| `sim/book.py`, `sim/exchange.py` | price-time matching with atomic self-trade prevention; exact integer ledger incl. fee account; mark validity intervals; session freeze; fault injection |
| `sim/scenarios.py` | Phase 1 regimes (bit-identical) + quiet, no_alpha, noisy_informed, jump_reversal, queue_pressure, regime-shift |
| `agent/engine.py` | reducer; validates every report before mutating state; gap/timeout/snapshot recovery; halts rather than guesses |
| `agent/risk.py`, `orders.py` | per-order credit reservation; cancel-pending exposure stays reserved until implied fills are accounted; hard message budget |
| `agent/features.py` | decision-time forecast, frozen `DecisionRec` label contract, fill-conditioned loss with delayed labels |
| `agent/policies.py` | S0 fixed, S1 inventory, S2 Avellaneda–Stoikov, `s2_fee`/`s3_alpha`/`s3_loss`/`s3` matched ablations, `s3_guarded`, `s4`/`s4_joint` |
| `agent/bundle.py` | versioned, hashed `StrategyBundle`; loading fails closed; S4 can never silently become S3 |
| `agent/catalog.py`, `observation.py`, `selector.py`, `rl_policy.py` | Phase 3: 12 behaviours / 25 direct pairs with masks, 58 causal features, pure-Python network inference, gate around S4 |
| `sim/adversary.py` | bounded market changes: none, random, rule-based or learned |
| `rl/` | training environment, exact reward, Double DQN, randomization, staged pipeline with a lock before the test |
| `quant/` | Phase 4 mathematics: GLFT quotes, toxicity filters, queue hazards, tail risk, empirical games |
| `evaluation/p4_*.py`, `phase4.py` | Phase 4: attribution, controlled flow, rivals, estimator studies, seed-clustered statistics, lock and report |
| `evaluation/` | runner (cutoff: freeze → drain → reconcile → sweep), `local_v2` score, exact attribution, strict replay, research, head-to-head, bench |
| `agent/guardrails.py`, `evaluation/stress.py` | opt-in session guard (loss kill switch, drawdown throttle, toxicity and shock breakers, price collar) and its stress study |

## What the Phase 2 evidence shows (design v2; test seeds 5001–5030, evaluated once, 300 episodes per policy, ticks)

| policy | mean P&L | worst 5 % (n=15) | RMS inv | uptime | Sharpe-like |
|---|---:|---:|---:|---:|---:|
| s2 (original A–S) | 86.2 | 8.8 | 0.95 | 0.83 | 1.98 |
| s2_fee (matched baseline) | 88.9 | −4.1 | 1.03 | 0.79 | 1.93 |
| s3_alpha (+ forecast) | 83.9 | −4.9 | 1.17 | 0.81 | 1.84 |
| s3 (+ forecast + toxicity) | 83.7 | −4.4 | 1.44 | 0.84 | 1.69 |
| s4 / s4_joint (selected on validation) | **97.6** | −2.1 | 1.95 | 0.70 | 1.68 |

* Primary contrast `s3 − s3_alpha` = −0.2 [−2.3, 2.1]: **toxicity adds nothing**. `s3_alpha − s2_fee` = −5.1 [−8.7, −1.5]
  (Holm p = 0.038): **the forecast does not help on average** (it pays in trend/shift, costs elsewhere; 1.8 % RMSE gain).
* `s4_joint − s2` = +11.4 [5.8, 17.4], but with 2× the RMS inventory, lower uptime and more adverse markouts.
* An earlier design (v1) showed "alpha beats the baseline by ~20 ticks"; that was an artifact of a tuning grid that could not
  move the quote width. It is reported, its test seeds are retired, and v2 tunes k.
* Safety: 0 hard-limit, 0 invariant-violation and 0 integrity incidents over 3 300 evaluation episodes plus fee, tight-limit and
  fault arms; 2.7–3.0 M invariant checks per policy actually ran.
* Head-to-head (frozen bundles vs four rule-based opponents, seats swapped, 864 matches, 0 own violations): S4 mean differences
  +88 … +209 ticks; against the tight opponent S4 wins 22–26 of 36 matches and the S3 family 18–26 of 36, depending on the latency scenario.
* Phase 1 parameters on the retired Phase 1 seeds reproduce with the fixed code: S0/S1/S2 within 0.3 ticks of the old report.
* Speed (invariant checks on): S3 runs at 96 k events/s (1×) and 113 k (10×); S4 71 k and 99 k; at 10× S3 was 43 k before an O(history) check was fixed.

## What the Phase 3 evidence shows (test seeds 13001–13100, evaluated once, 1,000 episodes per policy, ticks)

| policy | mean P&L | worst 5 % | RMS inv | J (risk-adjusted) |
|---|---:|---:|---:|---:|
| **s5h (learned switching, promoted)** | 96.1 | −7.2 | 1.64 | 86.2 |
| s6r (same, trained in randomized markets) | 99.3 | 1.0 | 1.50 | 93.8 |
| s4_tuned (S4 re-tuned on Phase 3 validation) | 98.7 | −17.5 | 2.40 | 77.4 |
| s4_joint (frozen incumbent) | 89.3 | −11.7 | 1.92 | 75.1 |
| s2_fee | 84.3 | −8.0 | 1.03 | 77.0 |

* s6r scored higher on the test, but the champion was chosen on validation, where the two were almost tied. Switching after the test would be cherry-picking.
* Each S5H network alone only matches S4_joint (87–90 ticks); the gain comes from combining five.
* In randomized markets S5H − S4_joint is −0.9 [−3.4, 1.7]: no robustness advantage was shown. Adversarial training did not help, against a weak adversary.
* S5H beats S4_joint by 4.9 [−1.4, 10.8] head-to-head (inconclusive) and loses 78 of 140 matches to the tight quoter while winning on average P&L.
* Safety: 0 violations in 54,320 test and stress policy-episodes. Decision p99 0.33 ms without PyTorch.

## What the Phase 4 evidence shows (validation seeds 425001–425060, opened once, 420 randomized episodes per policy, ticks)

| policy | mean P&L | worst 5 % | RMS inv | J (risk-adjusted) |
|---|---:|---:|---:|---:|
| **s5h (retained)** | 94.0 | −26.9 | 1.76 | 73.4 |
| c4_quantile (best new learner, not promoted) | 101.4 | −39.2 | 1.90 | 73.5 |
| s6r | 94.1 | −28.7 | 1.56 | 73.9 |
| s4_tuned | 104.1 | −45.8 | 2.51 | 67.5 |

* Most of the gain came from a better analytical strategy inside the learner. PPO, SAC, observation history and extra market inputs did not help at this budget.
* S5H is weak against other agents: fifth of nine by P&L and last by points in 17,640 descriptive matches. c4_quantile is first by P&L.
* More informed flow hurts every policy. About two thirds of S5H's lost edge is lost volume, and no policy is shown to protect itself better.
* A more accurate fill model and a supervised toxicity model both lowered P&L.
* Safety: no violation in validation, flow or match episodes. Limits: [docs/PHASE_4_LIMITATIONS.md](docs/PHASE_4_LIMITATIONS.md).

## Session guard and stress study (seeds 620001–620030, 180 episodes per arm, ticks)

A policy-independent P&L layer on top of `RiskGate`: latched loss kill switch (reduce-only), drawdown throttle, per-side
toxicity breaker on own-fill markouts, a shock breaker on delivered-mid jumps, and a fat-finger collar. It only removes,
widens or shrinks quotes; with its controls out of reach it replays bit-identically. Four new stress regimes: `flash_crash`,
`toxic_surge`, `liquidity_drought`, `one_way`.

| arm | mean P&L | worst 5 % | worst 1 % | mean max DD | safety failures |
|---|---:|---:|---:|---:|---|
| S5H (submitted) | 78.8 | −55.2 | −90.4 | 19.0 | none |
| S5H + guard | 77.9 | −65.4 | −155.2 | 19.4 | none |

* Guard − S5H = −0.8 [−4.0, 2.4]: **no measurable benefit on average**, and the worst episodes were worse (one kill in `flash_crash` ended at −253 against −79), so S5H is submitted without it. A first version
  (flatten at the touch on a 60-tick loss) was worse on its own seeds, now spent; a pilot gain did not replicate.
* These are a regression rerun on the same, spent seeds after a repair: the guard had ignored orders still waiting for their cancel, so a
  reduce-only side could pass zero. The one fresh evaluation, before the repair, gave −1.1 [−3.9, 1.7]. Every S5H episode is identical in both.
* Since the repair the reachable positions never grow after the kill switch trips; this is checked after every decision.
* Details, protocol and next steps: [docs/STRESS.md](docs/STRESS.md).

## Limitations and status

Synthetic data; one instrument; one-lot quotes (S4 is verified for one lot only). The forecast is small and fitted on-policy.
`s3_guarded` and `s4_joint` are implemented and tested but behave identically to `s3_alpha`/`s4` in this simulator (explained in
the report). Measured on an Apple M4: `make run` takes 16 s from a fresh clone with an empty uv cache and 15 s after that; the image
builds in 8 s (base image already pulled) and runs the same demo offline in 17 s with the same replay digest. Slower machines need longer: with
every core busy the container took 39 s. The roll number and the final commit SHA are the candidate's to fill in. AI assistance and every flaw
found are logged in [docs/ai-audit.md](docs/ai-audit.md).
