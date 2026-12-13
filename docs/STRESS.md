# Session guard and stress study

`make stress` (about 75 s on 4 cores). Code: `src/aegismm/agent/guardrails.py`, `src/aegismm/evaluation/stress.py`.
Evidence: `results/stress/` (summary, every episode with its replay digest, manifest with git SHA and code hash); the evidence from before the
reduce-only repair is kept in `results/stress/before_reduce_only_fix/`. Tests: `tests/test_guardrails.py`,
`tests/test_guard_reduce_only.py`, `tests/test_stress_evidence.py` (recomputes the summary and replays stored episodes).

## Why a second risk layer

`RiskGate` bounds position, credit and message rate before every submission. It never looks at money: a policy that
keeps losing inside its position limit is never stopped, and a numerical fault in the learned selector could quote any
legal price. Production market makers run a policy-independent layer for this. `SessionGuard` is that layer. It wraps
any policy, can only remove or widen quotes, and limits the size of new orders. Every order still passes `RiskGate`. It reads delivered
data and the agent's own ledger only, never the hidden fundamental.

| control | rule (ticks; once per 250 ms decision) | default |
|---|---|---|
| loss kill switch | marked wealth `W = C + q m` from the session start `<= -max_loss` → reduce-only for the rest of the session (latched) | 100 |
| drawdown throttle | `max W − W >= max_drawdown` → widen both quotes, stop adding to `|q| >= Q/2` | 40, +1 tick |
| toxicity breaker | mean 2 s markout of the last 6 own fills on one side `<= −1.5` (at least 4 fills) → that side is reduce-only for 5 s | on |
| shock breaker | delivered-mid range over 1 s `>= 4` → both sides are reduce-only for 3 s | on |
| price collar | quote more than 25 ticks from the delivered mid, or crossing the touch → dropped | on |

**Reduce-only.** `U_b` and `U_a` are all lots that can still execute: sent, live and cancel-pending. A reduce-only side may
submit at most `max(0, −q − U_b)` new lots to buy or `max(0, q − U_a)` to sell. The engine applies this limit after it has
sent its cancels and before `RiskGate`. An order that is being replaced therefore still counts: the replacement waits until
the venue confirms the cancel. An order at an acceptable price is kept, which sends nothing.

Invariant. Let `J = [min(0, q − U_a), max(0, q + U_b)]` after a decision. Once the kill switch has tripped `J` never grows, so
the position cannot leave the `J` of the trip. Orders that were already out at the trip are cancelled but may still fill, so
`J` can start wider than `[0, q]`. The runtime counter `guard_kill_breach` checks `J` after every decision (zero in every episode). With every
control out of reach the wrapped policy replays bit-identically (same event digest). The engine change is optional
hooks looked up with `getattr`; every golden digest and the Phase 4 replay are unchanged.

The guard is opt-in. The submitted bundle (S5H) is unchanged and plays without it, because the study below did not show
a benefit.

## Stress regimes

Four new families (never used for fit, selection or training) plus two existing stress families:

| regime | what it does |
|---|---|
| `flash_crash` | rare 12-tick non-reverting gaps while the background book is one lot deep and slow to re-quote |
| `toxic_surge` | informed arrival rate 15× balanced, less noise flow |
| `liquidity_drought` | higher volatility, a quarter of the noise flow, makers refresh rarely |
| `one_way` | persistent drift with informed flow chasing it |
| `jump_reversal`, `thin` | existing Phase 2 stress families |

## Protocol and result

Arms on identical exogenous episodes: S5H (submitted), S5H+guard (defaults above), S5H+noshock (ablation). 6 regimes ×
30 seeds, 120 s episodes; 95 % intervals resample whole seeds.

1. **v1, evaluated once on seeds 610001–610030 (now spent).** Kill switch at 60 ticks that flattened at the touch, no
   shock breaker. Result: −0.6 [−2.4, 1.0] ticks against S5H, worst-5 % mean −75.4 against −60.3. Every one of the 7
   kills ended lower than S5H on the same episode: the switch fires after a gap has already moved the mark, and joining the
   touch in a one-lot book sells at the bottom and gives up the spread that would have earned it back.
2. **v2 design on pilot seeds 600001–600020 only.** Kill threshold 100, reduce-only at the policy's own prices, shock
   breaker added. On the pilot it looked better (worst-5 % −25 against −35).
3. **v2, evaluated once on fresh seeds 620001–620030 (now spent).** −1.1 [−3.9, 1.7] against S5H, worst-5 % mean −63.9
   against −55.2. This is the only fresh evaluation of v2.
4. **Repair and regression rerun.** An external review (Codex) found that the guard sized a reduce-only quote by the position
   alone. While the venue was slow to confirm a cancel, each repricing added one more reducing order: from +1 with the kill
   switch on, the reachable positions went `[0, 1]`, `[−1, 1]`, `[−2, 1]`. The breach counter missed it because it looked at
   positions, not at what could still execute. In the stored study 285 of the 623 orders sent on a side under
   reduce-only went over the position, in 68 of 180 guarded episodes (a lower bound); after the repair 0 of 605
   (`scripts/reduce_only_overlap.py`). No threshold changed. The same seeds were run again as a **regression check, not a new
   evaluation**. All 180 S5H episodes are identical in every column; 53 guarded and 26 no-shock episodes changed:

| arm | mean P&L | worst 5 % | worst 1 % | mean max DD | RMS inv | kills | safety failures |
|---|---:|---:|---:|---:|---:|---:|---|
| S5H | 78.8 | −55.2 | −90.4 | 19.0 | 1.76 | 0 | none |
| S5H+guard | 77.9 | −65.4 | −155.2 | 19.4 | 1.74 | 1 | none |
| S5H+noshock | 78.3 | −67.1 | −155.2 | 19.7 | 1.76 | 1 | none |

Paired against S5H: guard −0.8 [−4.0, 2.4], no-shock −0.4 [−3.2, 1.7]; max drawdown +0.4 [−2.1, 3.1].
The repair moved the averages by less than a tick and made the tail slightly worse.
Per regime the shock breaker helps `jump_reversal` (worst 5 % +3.0 against −7.3), the guard improves the tail of
`liquidity_drought` with or without it (−52.3 against −61.0), and the shock breaker costs 5 ticks a session in `one_way`,
where it pulls quotes during the very drift S5H earns from.

**Conclusion.** On this simulator the guard costs nothing measurable and protects nothing measurable: no interval
excludes zero, the worst-5 % mean is lower with the guard, and the pilot improvement did not replicate (pilot-to-test shrinkage, the same lesson as Phase 2's v1).
The one large loss (`flash_crash` 620023, −253 against −79) is the kill switch's known weakness: reduce-only at the policy's
prices keeps a losing position through a second gap. A kill switch bounds *decisions*, not P&L, under gap risk. The
guard stays as an operational control (collar, latched kill, explicit invariants) for a venue whose behaviour is
unknown, not as a P&L improvement, and S5H is submitted without it.

## Known limits

* The engine's own final drain (last 10 s, every policy including S5H) has the same overlap for one cancel delay: 123 of 643
  drain orders of S5H, and in 7 of 240 episodes the position passed zero by one lot. The hard limit always holds. It is
  documented ([MATH.md](MATH.md) section 7) and not changed, because S5H was selected with it.
* The manifest of the superseded evidence names a commit and a code hash from the checkout where the guard was first
  written. Neither exists in this repository's history. Its 540 episodes were reproduced here before the repair. The current
  evidence names a commit of this repository.

## Next steps

* Trip on venue-level signals that lead the loss (depth withdrawal, own fill clustering within 250 ms) instead of
  markouts that lag it.
* Learn the pull decision inside the selector (a 13th behaviour "flat") rather than overriding it.
* A kill switch that hedges or crosses with an explicit cost budget, evaluated on new seeds.
