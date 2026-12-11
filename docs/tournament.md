# Tournament integration (bonus track)

**Status: official contract not received.** Nothing below is a claim about the official venue. The
brief leaves market mechanism, feed, matching priority, fees, limits, scoring and SDK unspecified.
`src/aegismm/adapters/official.py` raises `NotImplementedError` on purpose.

## What exists

| Piece | Where | Evidence |
|---|---|---|
| Capability declaration, degrade-to-inventory-only rule | `adapters/contract.py` | `tests/test_adapters.py::test_capabilities_degrade_predictors` |
| Stream (async reports) and batch (synchronous turns) mocks over one reducer | `adapters/tournament_mock.py` | `test_batch_and_stream_agree` |
| Two independent bots on one exchange, seat swap, paired by seed | `evaluation/match.py`, `make tournament-mock` | `runs/tournament-mock/summary.json` |
| Gap detection, pause, snapshot reconciliation, duplicate suppression | `agent/engine.py` | `test_lifecycle.py`, `test_adapters.py` fault tests |
| Terminal behaviour (reduce-only, cancel, drain, liquidation score) | `engine.py`, `evaluation/scoring.py` | `test_end_to_end.py` |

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

Market type and instrument units; SDK/language/packaging; feed fields and sequence IDs; cancel/replace
and post-only semantics; fees/rebates; position, credit and message limits; score definition and
terminal inventory treatment; whether code or parameters may change after submission; final round
length and reset policy; the calendar date of the Sunday 5 PM IST deadline and the commit-SHA
convention for the report.
