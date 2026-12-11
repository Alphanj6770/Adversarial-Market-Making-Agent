# Decisions, trade-offs and known limitations

Local design choices (not Yubi rules): one instrument, continuous price-time book, Python, integer
ticks/lots/subticks, deterministic discrete-event simulation. All numbers in `configs/` are hypotheses.

| Decision | Why | Cost / limit |
|---|---|---|
| Standard library only at runtime | `make run` builds in seconds, nothing to pin but the interpreter | pure-Python matcher; see 10x profile in the README |
| Integer ticks, lots, subticks (1 tick = 100) | exact cash/fees; half-tick midpoints stay exact | fee granularity is 0.01 tick |
| Per-stream monotone delivery, four streams (book, trade, ack, fill) | lets a cancel ack overtake an earlier fill report, the race the gate must survive | no cross-stream clock model beyond that |
| Venue heartbeat `BookUpdate` every 250 ms | a quiet book must be distinguishable from a dead feed | heartbeat period is a staleness floor |
| Exposure `U` counts cancel-pending orders until `final_cum` fills are accounted | exact bound under arbitrary fill order | a slow cancel temporarily blocks new size at the limit |
| One working order per side, replace = cancel + new | keeps queue priority when the quote is unchanged | no atomic cancel/replace is assumed |
| Never cancel an order still in `SENT` | a cancel could overtake its own submit on separate channels | a stale `SENT` quote is replaced one decision later |
| Fill-conditioned loss uses exchange timestamps for pre-fill mark and forecast | private and public delays differ; arrival order is not event order | a label resolves only after a later book update is delivered |
| Fill model uses displayed depth at the level, not true queue position | the feed carries no own-queue rank | depth-ahead is approximate; falls back to S3 when sparse |
| Background makers quote around a *lagged* noisy F | creates stale quotes the informed taker can pick off (the adversary) | adverse selection strength is a simulator parameter, not a measurement |
| Held-out regime `mixed` is excluded from every fit and selection | out-of-distribution test | only four base regimes are trained on |
| Opponent families are never used in tuning | head-to-head results are held out by construction | opponents are simple rule-based bots |

## Known limitations

* Synthetic data only; results say nothing about a real venue until the official contract is known.
* Single instrument, one-lot quotes; no cross-asset, RFQ or auction mechanics.
* The informed taker sees F exactly; real toxic flow is noisier.
* S4 needs a trained fill model; without enough comparable windows it is S3.
* `official.py` is intentionally unimplemented.
