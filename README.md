# AegisMM — adversarial adaptive market maker (Yubi Problem 3)

A reproducible local exchange, a market-making agent that explains every quote in ticks, and a
benchmark that asks one question: **does estimating adverse-selection cost separately for each
side beat an inventory-aware baseline when informed traders and faster rivals compete for the same
liquidity?** Design: [idea.md](idea.md) (what to build) and
[YUBI_MARKET_MAKING_PLAN.md](YUBI_MARKET_MAKING_PLAN.md) (math references). Everything is synthetic:
the brief leaves the official mechanism, fees, limits and scoring unspecified, so a single
instrument, a continuous price-time book and Python are *local* choices
([docs/decisions.md](docs/decisions.md)). The official adapter is intentionally unimplemented
([docs/tournament.md](docs/tournament.md)).

## Run

Prerequisite: [uv](https://docs.astral.sh/uv/). The runtime has **no third-party dependencies**.

```text
make run               # lock-pinned sync + offline demo (seconds); writes runs/demo-*/
make verify            # pytest (invariants, properties, causality, adapters) + demo
make research          # fit on train, select on validation, report once on untouched test seeds
make tournament-mock   # paired head-to-head rehearsal, seats swapped
make bench             # events/s, p50/p99 decision time, 10x event-load profile
python -m aegismm replay runs/demo-*/   # re-derive the venue ledger from the event log
```

`runs/<id>/` holds `manifest.json` (code hash, config hash, seeds, Python), `events.jsonl` (venue
command and fill log), `decisions.jsonl` (inputs, edge components, gate reasons per decision),
`episodes.csv` and `summary.json`.

## Architecture

```text
 hidden fundamental F ──► background makers (lagged, noisy)      ┐
 noise takers ───────────► Exchange: FIFO book + exact ledger ◄──┤  one seeded RNG stream per
 informed taker (knows F)► event log + hash                      │  participant / transport
                              │ 4 delayed streams: book, trade, ack, fill
                              ▼
        AgentEngine (single writer) ── delivered events only ──► Features ► Policy S0..S4
             ledger (idempotent) · OrderManager · RiskGate ◄──── reserve BEFORE submit
                              │ actions (submit / cancel / snapshot)
                              ▼
                      LocalBot transport (FIFO per channel, latency)
```

| Module | Role |
|---|---|
| `sim/book.py` | price-time matching, partial fills, cancel, exact integer ledger incl. fee account |
| `sim/exchange.py` | delivery with per-stream ordering, heartbeats, fault injection (drop/duplicate) |
| `sim/scenarios.py` | regimes (balanced, trend, burst, thin, mixed), exogenous shocks fixed across strategies |
| `agent/engine.py` | reducer: duplicates ignored, gaps pause and request a snapshot, decision loop |
| `agent/orders.py`, `risk.py` | cancel-pending stays reserved until fills are accounted; reachable-position bounds |
| `agent/features.py` | causal vol, public-move alpha, fill-conditioned loss with delayed labels |
| `agent/policies.py` | S0 fixed, S1 inventory, S2 Avellaneda–Stoikov, S3 adaptive, S4 candidate scorer |
| `evaluation/` | runner, local liquidation score, paired bootstrap, replay verification, matches, bench |

## Strategy ladder

* **S0** one lot each side at `m ± h0`. **S1** reservation `r = m − η q`.
* **S2** Avellaneda–Stoikov: `r = m − γVτq`, half-width `½γVτ + ln(1+γ/k)/γ` (k declared, V online).
* **S3** `r' = r + α`; bid `r' − (h_AS + c + w L_bid)`, ask `r' + (h_AS + c + w L_ask)` where `L_d` is
  the side's residual adverse drift *after* the public forecast, estimated from delayed fill
  markouts with a zero-residual prior.
* **S4** (bonus) per side keep / join / improve / deeper / withdraw by
  `G_d(p) = P_d [ d(m+α−p) − L_d − c − {R(q+d) − R(q)} ]`, with `P_d` from a trained fill model;
  falls back to S3 where comparable observations are missing.

## Invariants (all tested)

Exact cash/fee conservation; FIFO within a price; unique executions; position interval
`[q − U_a, q + U_b]` inside `±Q` after every transition for random event interleavings; cancel
exposure released only when the venue confirms and earlier fills are accounted; identical delivered
history ⇒ identical decisions (future-mutation test); replay of the command log reproduces fills,
ledger and digest; batch and stream mocks agree.

## Results (measured, synthetic, see caveats)

Reproduce with `make research` (≈4.5 min on an Apple-silicon laptop, Python 3.12.16). Run id
`research-1840501d`, config hash and seed lists in its `manifest.json`. Selection used the 8
validation seeds only; the table is 12 untouched test seeds × 5 regimes (60 paired episodes,
300 s each, `mixed` regime-switching held out of every fit). Terminal liquidation P&L in ticks
(1 tick = 0.01 currency per lot); limits recorded before testing: zero hard violations, uptime
≥ 0.5, worst-5 % mean ≥ −300.

| policy | P&L mean | worst 5 % (n=3) | fills | RMS inv | uptime | hard viol |
|---|---:|---:|---:|---:|---:|---:|
| idle | 0.0 | 0.0 | 0 | 0.00 | 0.00 | 0 |
| S0 fixed width | −10.8 | −237.3 | 19 | 2.06 | 0.97 | 0 |
| S1 inventory | 13.8 | −77.8 | 24 | 0.55 | 0.98 | 0 |
| **S2 Avellaneda–Stoikov (baseline)** | 133.4 | −73.7 | 150 | 1.34 | 0.89 | 0 |
| S3 alpha only (w = 0) | 222.3 | −15.0 | 132 | 3.44 | 0.90 | 0 |
| S3 residual only (α = 0) | 88.4 | −103.5 | 80 | 1.58 | 0.94 | 0 |
| S3 combined | 238.6 | −37.0 | 102 | 4.09 | 0.91 | 0 |
| S4 candidate scorer | 357.9 | −57.9 | 192 | 6.13 | 0.60 | 0 |

Paired difference vs S2 (mean, 95 % regime-stratified bootstrap, n = 60): S3 combined **+105 [68, 146]**,
S3 alpha only +89 [58, 121], **S3 residual only −45 [−57, −32]**, S4 +225 [171, 277]. S3 combined minus
alpha only: **+16 [−4, +35]**. S4 minus S3: +119 [95, 145].

**What this does and does not show.**

* The adaptive quote beats the inventory-aware A–S baseline, but almost all of the gain comes from the
  *public-move forecast* (trade imbalance and order-flow imbalance inputs, fit on idle-bot data).
  The hypothesis in the title, that **side-specific fill-conditioned loss** helps, is **not supported
  here**: on its own it is significantly worse than S2, and on top of alpha its gain is not
  distinguishable from zero. Keep S3 alpha-only if simplicity matters.
* Gains come with more inventory (RMS 3.4–4.1 vs 1.3) and a mixed tail. S4's extra P&L came with the
  lowest uptime (0.60) and RMS inventory 6.1 of a 10-lot limit; do not read it as risk-adjusted.
* The informed taker sees F exactly and trade flow is mechanically informative in this simulator.
  The alpha was fit on an *idle* observer and deployed on a quoting bot (own fills enter the public
  trade stream), a distribution shift that is untested. Nothing here transfers to a real venue.
* Validation: fill-probability calibration on held-out probe windows is close in every bin
  (predicted/observed 0.002/0.002, 0.012/0.012, 0.052/0.035, 0.128/0.150, 0.233/0.250; 34 597 windows,
  none censored). Markout coverage is 1.0 at a 5 s horizon.
* Demo (`make run`) uses untuned defaults (α = 0), so its S3 row is *not* the tuned result above.

Paired head-to-head rehearsal (`make tournament-mock`, 12 test seeds × {balanced, trend, burst}, seats
swapped, 180 s, tuned S3 against rule-based opponents never used in tuning; each side liquidated on its
own copy of the final book): mean score difference (ours − opponent) in ticks, [95 % CI], W/T/L —
tight +163 [87, 240] 12/0/12; wide +169 [142, 198] 22/0/2; inventory +73 [43, 105] 12/0/12;
adaptive +126 [93, 162] 17/0/7; tight opponent with 300 ms cancel latency +207 [142, 273] 14/0/10.
Means are driven by large wins; against *tight* and *inventory* opponents the win count is even.

**Runtime** (`make bench`, 120 s mixed episodes): 108 800 events/s at 1×, 99 900 events/s at 10×
event load (190 811 events, 188 simulated s per wall s). Decision time p50 19 µs / p99 ≤ 37 µs at 1×
and p50 24 µs / worst-episode p99 46 µs at 10×. Fresh build plus demo from a clean copy: 6.3 s
(warm uv cache, `make run`). Bottleneck at larger scale: pure-Python heap scheduling and per-event
JSON hashing in the recorder (both noted in `docs/decisions.md`).

## Limitations and status

Synthetic data, single instrument, one-lot quotes. The official adapter is not implemented because
no contract was supplied. A Dockerfile is provided but its base image is not digest-pinned and it was
not built here. The workspace is not a git repository; no commit SHA exists yet. AI assistance is
logged in [docs/ai-audit.md](docs/ai-audit.md).
