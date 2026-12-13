# Session guard and stress study

`make stress` (about 75 s on 4 cores). Code: `src/aegismm/agent/guardrails.py`, `src/aegismm/evaluation/stress.py`.
Evidence: `results/stress/` (summary, every episode, manifest with git SHA and code hash). Tests: `tests/test_guardrails.py`.

## Why a second risk layer

`RiskGate` bounds position, credit and message rate before every submission. It never looks at money: a policy that
keeps losing inside its position limit is never stopped, and a numerical fault in the learned selector could quote any
legal price. Production market makers run a policy-independent layer for this. `SessionGuard` is that layer. It wraps
any policy and can only remove or widen quotes, so it adds no risk the wrapped policy would not take. It reads delivered
data and the agent's own ledger only, never the hidden fundamental.

| control | rule (ticks; once per 250 ms decision) | default |
|---|---|---|
| loss kill switch | marked wealth `W = C + q m` from the session start `<= -max_loss` → reduce-only for the rest of the session (latched) | 100 |
| drawdown throttle | `max W − W >= max_drawdown` → widen both quotes, stop adding to `|q| >= Q/2` | 40, +1 tick |
| toxicity breaker | mean 2 s markout of the last 6 own fills on one side `<= −1.5` (at least 4 fills) → pull that side 5 s unless it reduces `|q|` | on |
| shock breaker | delivered-mid range over 1 s `>= 4` → pull both sides 3 s unless reducing `|q|` | on |
| price collar | quote more than 25 ticks from the delivered mid, or crossing the touch → dropped | on |

Invariants. After the kill switch trips, no order is submitted that increases `|q|`, and `|q|` never exceeds the
reach at the trip `max(|q+U_b|, |q−U_a|)` (runtime counter `guard_kill_breach`, zero in every episode). With every
control out of reach the wrapped policy replays bit-identically (same event digest). The engine change is two optional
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
3. **v2, evaluated once on fresh seeds 620001–620030:**

| arm | mean P&L | worst 5 % | worst 1 % | mean max DD | RMS inv | kills | safety failures |
|---|---:|---:|---:|---:|---:|---:|---|
| S5H | 78.8 | −55.2 | −90.4 | 19.0 | 1.76 | 0 | none |
| S5H+guard | 77.7 | −63.9 | −154.2 | 19.0 | 1.73 | 1 | none |
| S5H+noshock | 78.9 | −65.1 | −154.2 | 19.2 | 1.75 | 1 | none |

Paired against S5H: guard −1.1 [−3.9, 1.7], no-shock +0.2 [−2.7, 2.5]; max drawdown +0.0 [−2.4, 2.5].
Per regime the shock breaker helps `jump_reversal` (worst 5 % +3.0 against −7.3), the guard improves the tail of
`liquidity_drought` with or without it (−52.3 against −61.0), and the shock breaker costs 5 ticks a session in `one_way`,
where it pulls quotes during the very drift S5H earns from.

**Conclusion.** On this simulator the guard costs nothing measurable and protects nothing measurable: no interval
excludes zero, and the pilot improvement did not replicate (pilot-to-test shrinkage, the same lesson as Phase 2's v1).
The one large loss (`flash_crash` 620023, −251 against −79) is the kill switch's known weakness: reduce-only at the policy's
prices keeps a losing position through a second gap. A kill switch bounds *decisions*, not P&L, under gap risk. The
guard stays as an operational control (collar, latched kill, explicit invariants) for a venue whose behaviour is
unknown, not as a P&L improvement, and S5H is submitted without it.

## Next steps

* Trip on venue-level signals that lead the loss (depth withdrawal, own fill clustering within 250 ms) instead of
  markouts that lag it.
* Learn the pull decision inside the selector (a 13th behaviour "flat") rather than overriding it.
* A kill switch that hedges or crosses with an explicit cost budget, evaluated against the same seeds.
