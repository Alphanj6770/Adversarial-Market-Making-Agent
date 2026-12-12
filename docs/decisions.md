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
| Strict reduce-only inside `drain_s` | pending sells counted | fills can still race pending cancels; reported as `pending_risk_at_final` |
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

## Known limitations

* Synthetic data only; the informed taker sees F (or F+ε) and trade flow is mechanically informative.
* Single instrument, one-lot quotes; S4 is verified for one lot only.
* The forecast is fitted on on-policy samples from a quoting bot; a different policy shifts the distribution.
* `official.py` is intentionally unimplemented; Docker could not be built in this environment (no daemon).
* Validation reuse: the validation seeds (3001–3016) informed both design v1 and v2 selection (allowed for validation, but
  validation scores are optimistic for the selected parameters).
