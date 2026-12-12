# Protocol

**Local protocol only.** Yubi's official tournament protocol has not been supplied and is **not** described here or
guessed anywhere in this repository (`adapters/official.py` raises `NotImplementedError`). This file documents the
normalized contract the engine consumes today so that an official adapter can be mapped onto it, and records the
guarantees the local exchange gives and the engine relies on.

## Normalized events (venue → agent), `domain.py`

| Event | Fields | Stream (own sequence) |
|---|---|---|
| `BookUpdate` | `ts, seq, bids, asks` (best-first `(price,size)`, top 3). Doubles as a heartbeat. | book |
| `PublicTrade` | `ts, seq, price, qty, aggressor` | trade |
| `OrderAck` / `OrderReject` | `ts, seq, cid[, reason]` | ack |
| `CancelAck` | `ts, seq, cid, ok, cum_filled` (venue cumulative fill when the cancel was processed) | ack |
| `FillReport` | `ts, seq, fill_id, cid, side, price, qty, fee_sub` | fill |
| `Snapshot` | `ts, ack_seq, fill_seq, cash_sub, inventory, orders[(cid,side,price,qty,cum,status)], submit_wm, gen` | snap |

Actions (agent → venue): `SubmitOrder(cid, side, price, qty, post_only)`, `CancelOrder(cid)`, `RequestSnapshot()`.
Client order ids are chosen by the agent, strictly increasing, and namespace the venue's order index.

## Guarantees the local exchange provides (and the engine relies on)

1. **Per-stream order.** Within each of book/trade/ack/fill, delivery order equals creation order. Streams may overtake
   each other (a cancel ack can arrive before an earlier fill report; the engine therefore keeps exposure reserved until
   all fills implied by the ack's `cum_filled` are accounted for).
2. **Sequence numbers** are contiguous per private stream; a gap is detectable when a later event arrives.
3. **Snapshot ordering.** A snapshot is delivered after every private event created before it. Hence, at delivery, a
   watermark above the engine's own means events were *lost* (not in flight) — which is how a lost **final** report is
   found. `gen` is strictly increasing so reordered/stale snapshots are ignored. `submit_wm` is the highest client id the
   venue has processed (accepted or rejected); a known id at or below it that the snapshot omits is an integrity incident,
   while an id above it is still in flight.
4. **Heartbeats.** The book stream emits a `BookUpdate` at least every `heartbeat_ms`; freshness requires both a recent
   receipt **and** a recent venue timestamp (comparable clocks are a local assumption).
5. **Session cutoff.** At the end time matching is frozen (later arrivals are rejected and counted), private reports
   already generated are drained for `drain_ms`, agent and venue state are reconciled and reported, and only then does
   the documented venue sweep cancel remaining orders. The sweep is **not** evidence that the agent cancelled its quotes;
   `live_at_cutoff` and `agent_active_at_cutoff` are recorded before it.
6. Matching: price-time FIFO, post-only orders that would cross are rejected, self-trade prevention cancels the taker's
   remainder, ids are unique per owner. An IOC order and a refused order also spend their id: a later order with that id
   is refused as `duplicate_id`, so a snapshot never lists one id in two states.

## Failure handling (engine)

| Condition | Response |
|---|---|
| Invalid, unknown-order, wrong-side, over-filling, or conflicting execution report | no mutation; incident; pause new risk; request snapshot |
| Sequence gap, unanswered submit/cancel past `ack_timeout_ms`, mixed/stale/mismatched snapshot | pause new risk; request snapshot |
| Snapshot unanswered within `snapshot_timeout_ms` | bounded retries, then **halt** (cancel everything, no new risk) |
| No snapshot capability and an incident | **halt**; inventory is never guessed |
| Buffered events exceed `max_buffer` | halt |

## Mapping an official venue (to be completed on receipt of the organizer's contract)

Fill in one row per published message/field: official name → normalized event/field, units and conversion at ingress
(price→ticks, size→lots, fee→subticks), identity (session, order id, execution id), ordering/sequence/watermark and
snapshot semantics, rate limits, terminal inventory treatment. Capabilities that the official feed lacks (depth, trades,
private fills, snapshots) must be declared in `Capabilities`; predictors that need them are then disabled and the agent
quotes on inventory only. If the venue is RFQ/discrete-turn rather than a CLOB, S4's queue-fill model does not apply.
