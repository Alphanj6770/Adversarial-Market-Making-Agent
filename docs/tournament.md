# Tournament integration (bonus track)

**Status: official contract not received (still true after Phase 4).** Nothing below is a claim about the official venue. The
brief leaves market mechanism, feed, matching priority, fees, limits, scoring and SDK unspecified.
`src/aegismm/adapters/official.py` raises `NotImplementedError` on purpose.

## What exists

| Piece | Where | Evidence |
|---|---|---|
| Capability declaration, degrade-to-inventory-only rule | `adapters/contract.py` | `tests/test_adapters.py::test_capabilities_degrade_predictors` |
| Stream (async reports) and batch (synchronous turns) mocks over one reducer | `adapters/tournament_mock.py` | `test_batch_and_stream_agree` |
| Two independent bots on one exchange, seat swap, per-bot latency, clustered by (regime, seed), exact tie rule | `evaluation/match.py`, `make tournament-mock BUNDLE=…` | `results/phase2/match-design-v2/` (864 matches, 0 own violations) |
| Versioned, hashed strategy bundle that fails closed; S4 never silently becomes S3 | `agent/bundle.py` | `tests/test_tournament_bundle.py` |
| Gap detection, pause, snapshot reconciliation, duplicate suppression | `agent/engine.py` | `test_lifecycle.py`, `test_adapters.py` fault tests |
| Terminal behaviour (reduce-only, cancel, drain, liquidation score) | `engine.py`, `evaluation/scoring.py` | `test_end_to_end.py` |

**Phase 3 candidate:** `results/phase3/selected_bundle.json` (S5H). `make docker-rl-smoke` plays it offline without PyTorch. If the
organizer scores by matches won instead of P&L, note that S5H lost 78 of 140 local matches to the tight quoter. If the official market
differs from the local one, the networks were trained on the wrong environment and need retraining; use an analytical policy until then.

**Phase 4:** S5H stays the bundle to deploy. Both challengers failed validation ([PHASE_4_REPORT.md](PHASE_4_REPORT.md)). In 17,640 further local matches
S5H ranked fifth of nine by P&L and last by points. The rejected policy c4_quantile (`results/phase4/main/bundles/`) ranked first by P&L and second by points.
If the official score rewards profit against other bots, test it against S5H on new seeds with that score before the freeze. Do not switch on these results alone.

## Runbook once the organizer's kit arrives

1. **Market type.** If it is not a CLOB (RFQ/dealer, auction, discrete game) the queue-fill model
   (S4) does not apply; use the supplied reference, requested side, size and deadline, reserve
   binding responses until expiry, and replace fill probability with acceptance probability.
2. **Normalize.** Map each message/turn to `aegismm.domain` events (`BookUpdate`, `PublicTrade`,
   `OrderAck`/`OrderReject`/`CancelAck`, `FillReport`, `Snapshot`). Convert price and tick to
   currency per lot at ingress. Keep per-stream sequence numbers; if none exist, synthesize them
   and declare `snapshots=False`.
3. **Declare capabilities** truthfully. Missing depth or trades disable wmid/imbalance/OFI; missing
   private fills disable the fill-conditioned loss. The agent then quotes on inventory only.
4. **Scoring and limits.** Implement the published rule as a versioned class next to
   `scoring.LOCAL_V1`, reproduce a *scored official example* before trusting any number, and pick
   terminal behaviour (`drain_s`, `final_cancel_s`, liquidation) from the actual rule.
5. **Sandbox.** Check tick/lot conversion, serialization, deadlines (p99 decision time is
   reported by `make bench`), restart behaviour and rate limits against the supported sandbox.
6. **Package.** Accepted entry point, locked dependencies (`uv.lock`), record SDK/config/artifact
   hashes (`manifest.json` already records code and config hashes), rehearse a clean session.
7. **Freeze.** Only changes validated on local paired matches are permitted before the freeze. The
   leaderboard is an external outcome and is never used for tuning.

## Questions for the coordinator (unanswered)

Whether fitted fill-rate counts (`agent/fillmodel.py`) fall under the "lookup tables" rule; market type and instrument units; SDK/language/packaging; feed fields and sequence IDs; cancel/replace
and post-only semantics; fees/rebates; position, credit and message limits; score definition and
terminal inventory treatment; whether code or parameters may change after submission; final round
length and reset policy; the calendar date of the Sunday 5 PM IST deadline and the commit-SHA
convention for the report.
