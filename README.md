# AegisMM — adversarial adaptive market maker (Yubi Problem 3)

A reproducible local exchange, a market-making agent that explains each quote in ticks, and a benchmark built to answer one
question honestly: **does estimating adverse-selection cost separately per side improve net liquidation P&L over a matched
inventory-aware baseline when informed traders and rival makers compete for the same liquidity?**

**Short answer on this simulator: no.** On a fresh 300-episode holdout the fill-conditioned toxicity term adds −0.2 ticks
(95 % CI [−2.3, 2.1]) once the forecast is held fixed, and the forecast itself is *worse* than the matched baseline on average.
The highest-P&L policy (the S4 candidate scorer) is +11.4 ticks over the original A–S baseline but not better risk-adjusted. Full
numbers, intervals, caveats and unresolved issues: [docs/PHASE_2_REPORT.md](docs/PHASE_2_REPORT.md).

Everything is synthetic. The brief leaves the official mechanism, fees, limits and scoring unspecified, so one instrument, a
continuous price-time book and Python are local choices ([docs/decisions.md](docs/decisions.md)). The official adapter is
intentionally unimplemented ([docs/PROTOCOL.md](docs/PROTOCOL.md), [docs/tournament.md](docs/tournament.md)).
Design: [idea.md](idea.md), [YUBI_MARKET_MAKING_PLAN.md](YUBI_MARKET_MAKING_PLAN.md); review: [PHASE_2.md](PHASE_2.md);
mathematics with units and references: [docs/MATH.md](docs/MATH.md).

## Run

Prerequisite: [uv](https://docs.astral.sh/uv/) 0.13.13. The runtime has **no third-party dependencies**.

```text
make run                 # lock-pinned sync + offline demo (~5 s on a warm cache); untuned defaults; replay-verified
make verify              # 209 tests + demo
make research            # Phase 2 pipeline: fit/select on train+validation, then ONE locked evaluation (~10 min)
make regression          # Phase 1 parameters on the retired Phase 1 seeds (regression check, not a holdout)
make tournament-mock BUNDLE=runs/<run>/fit/model_manifest.json    # explicit artifact only
make bench               # events/s, decision latency percentiles, memory, 10x profile
make docker-smoke        # no-cache build from the pinned digest, then the demo with --network none (verified on arm64 locally and amd64 in CI)
python -m aegismm replay runs/<demo-run>/       # re-derives the venue ledger; a digest is mandatory
python -m aegismm export trend 101 --out <dir> [--bundle model.json]   # one-episode bundle for the Inspector UI
```

`research` refuses to overwrite an existing run (`runs/p2-<code>-<config>-<quick|full>`), exits 3 if no deployable policy
satisfies the declared limits (no artifact is produced), and exits 4 if any risk gate fails or the code changed during the run.
Every manifest records the git SHA and dirty flag, code/config/lockfile hashes, seeds, Python and platform.

## Inspector (static, offline)

```text
make site                # builds site/ from the committed Phase 2 evidence; open site/index.html (no server, no network)
```

One HTML page, one vanilla JS file, inline SVG; no npm and no build step. It **computes no statistics**: every number is
copied from the evidence files (`results/phase2/`) or from two episodes it exports with the frozen bundles, and
`tests/test_site.py` checks that. Sections: verdict (primary contrast + forest plot of all contrasts with both intervals),
policies, per-regime results, safety and stress arms, head-to-head, forecast and fill-model quality, an episode explorer
(price, resting quotes, fills, inventory against the limit, wealth; click a fill to decompose it, scrub decisions to see each
quote built up in ticks) and provenance. The earlier `frontend/` (React, written by another tool) is superseded: it showed the
retired Phase 1 results and is not tracked in git.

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
| `evaluation/` | runner (cutoff: freeze → drain → reconcile → sweep), `local_v2` score, exact attribution, strict replay, research, head-to-head, bench |

## What the evidence shows (design v2; test seeds 5001–5030, evaluated once, 300 episodes per policy, ticks)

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

## Limitations and status

Synthetic data; one instrument; one-lot quotes (S4 is verified for one lot only). The forecast is small and fitted on-policy.
`s3_guarded` and `s4_joint` are implemented and tested but behave identically to `s3_alpha`/`s4` in this simulator (explained in
the report). Docker is verified on linux/arm64 (8.1 s no-cache build, 5.2 s offline demo) and in CI on amd64, both with the same replay digest. Roll number, repository
URL, deadline date and the report-SHA convention are the candidate's to fill in `SUBMISSION.md`. AI assistance and every flaw
found are logged in [docs/ai-audit.md](docs/ai-audit.md).
