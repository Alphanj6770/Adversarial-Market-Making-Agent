# Mathematics as implemented

Units: prices in **ticks**, quantities in integer **lots**, money in integer **subticks** (S per tick, S even),
time in microseconds for events and **seconds** for horizons, variance rate V in ticks²/s. Currency =
`ticks × tick_value`; cash in currency = `cash_sub / S × tick_value`. Everything here is a one-lot model unless
stated. What is a published result and what is this repository's own heuristic is marked **[ref]** vs **[heuristic]**.

References: **[R1]** Avellaneda & Stoikov (2008), *High-frequency trading in a limit order book*, Quantitative
Finance 8(3) 217–224, doi:10.1080/14697680701381228. **[R2]** Cont, Kukanov & Stoikov (2014), *The price impact of
order book events*, J. Financial Econometrics 12(1), arXiv:1011.6402. **[R3]** Stoikov (2018), *The micro-price*,
doi:10.1080/14697688.2018.1489139. **[R4]** Lehalle & Mounjid (2017), *Limit order strategic placement with adverse
selection risk and the role of latency*, arXiv:1610.00261. **[R5]** Guéant, Lehalle & Fernandez-Tapia (2013),
arXiv:1105.3115 (not implemented). **[R6]** Byrd, Hybinette & Balch, *ABIDES*, arXiv:1904.12066 (design motivation
only). Ridge regression, the quadratic penalty, the reservation proof, the bootstrap and the P&L decomposition below
are elementary derivations or engineering rules, **not** published results. Nothing here claims real-market profit.

## 1. Avellaneda–Stoikov baseline `agent/policies.py::as_terms`, `S2` — [R1] approximation + [heuristic] use

Under a driftless arithmetic mid with variance rate V, exponential (CARA) utility with risk aversion γ, one-lot fills
with intensity λ(δ)=A·e^(−kδ), holding q lots for τ seconds has certainty-equivalent cost R(q)=γVτq²/2, giving the
approximate reservation price and **half**-spread

    r = m − γ V τ q,      h = ½ γ V τ + ln(1 + γ/k)/γ        (full spread = 2h).

γ→0 limit: `ln(1+γ/k)/γ → 1/k` (code uses it below 1e-12). q>0 lowers r, which lowers the ask and discourages the bid.
Hand fixture (`tests/test_policy_math.py::test_as_hand_fixture_matches_the_review`): m=1000, γ=.004, V=.64, τ=60, q=5,
k=.7 ⇒ γVτ=0.1536, r=999.232, h=1.501305278659432, raw quotes 997.7307/1000.7333, rounded outward 997/1001.
Caveats **[heuristic]**: V is estimated, k is a declared scenario parameter, τ is clipped at `tau_cap_s`; this is an
A–S-*inspired* quote, not a solution of the adversarial queueing game. `s2_fee` adds the maker fee c and the same width
rule/legalization as S3 so that ablations are matched; **it is tuned with the same budget as S2**.

## 2. Volatility, weighted midpoint, OFI, signed flow `agent/features.py`

* V: `V_i = ρ V_{i−1} + (1−ρ)(Δm)²/Δt`, `ρ = 2^(−Δt/half-life)`, one observation per `vol_dt` on equally spaced fresh
  marks; a gap resets rather than smears. It estimates squared mid moves (drift and tick/bid-ask effects included), not
  latent diffusion variance exactly.
* Weighted mid `(aB + bA)/(B + A) = m + (spread/2)(B−A)/(B+A)` — a simpler cousin of the micro-price **[R3]**, not it.
* OFI increment per best-quote update **[R2]**: `e = 1[b≥b']B − 1[b≤b']B' − 1[a≤a']A + 1[a≥a']A'` (primes = previous).
  [R2] documents a *contemporaneous* price impact; it does not establish a causal forecast, so the coefficient is fitted
  and validated, not assumed. A feed gap resets the previous top so no increment spans it.
* Signed flow ratio and OFI are evaluated **at decision time**: both decay with elapsed time, and the ratio is shrunk by
  activity `c = V/(V+v0)` so a quiet tape stops carrying a stale signal (decaying numerator and denominator equally would
  leave the ratio unchanged, which is why the shrinkage is explicit). **[heuristic]**

## 3. Forecast and the label contract `Features.begin_decision`, `_resolve` — [heuristic]

At decision time t₀ the engine freezes `DecisionRec(x₀, m₀, α₀, epoch)`, where α₀ = clip(β·x₀, ±alpha_max). Define
H = t₀ + h and **m_H = the last valid two-sided mark with venue time ≤ H** (age ≤ `mark_max_age_s`). A label is
finalized only when a *delivered* book update has venue time > H. It is **censored and counted, never guessed** when the
mark is missing, stale, invalid (one-sided book) or the feed had a gap since t₀. The same rule produces the
decision-level forecast sample `(x₀, y = m_H − m₀)` used for training and the fill residual used online, so no label is
reconstructed from a later information set. An execution is attributed once, to the latest record of its order with
`t₀ < fill time` (window `(t₀, next t₀]`).

Fit: `fit_alpha` solves `(ZᵀZ + nλI)b = Zᵀy` on standardized features Z (no intercept), maps back to raw units, and caps
|b|. It is scored on **held-out validation seeds** against the zero forecast (RMSE, MAE, correlation, directional
accuracy); overlapping five-second labels are not independent, so these are accuracy descriptors, not significance tests.

## 4. Fill-conditioned adverse selection (the toxicity term) — sign conventions

Side d=+1 for a maker buy, −1 for a sell; fee c per lot in ticks. For a fill at price p, with the frozen m₀, α₀:

    forecast net edge  d(m₀+α₀−p) − c
    residual           e = d[(m_H − m₀) − α₀]
    realized net edge  d(m_H − p) − c = forecast net edge + e          (identity; tested)

Fixture: buy at 99.5, m₀=100, α₀=0.2, m_H=99, c=0.1 ⇒ 0.6 + (−1.2) = −0.6. Loss estimate per side and distance bucket

    L_d = max(0, −Σ w e / (n₀ + Σ w)),    n_eff = (Σw)²/Σw²,

with recency weights w=2^(−age/half-life) updated on label availability: **a late label never rewinds the accumulator
clock** (its weight is aged instead). `n₀` is prior weight (reported separately from n_eff). L is bounded by `L_cap`.
Distance bucket (at/inside touch vs deeper) uses the distance **at the decision**, not at send time.
`loss_basis="drift"` is the alternative that does not subtract α (use it only when α is not used in quoting).
The negative-residual (benefit) side is clipped at zero by design — a limitation: it cannot narrow a quote.

## 5. Quotes `S3`, `S3Guarded` — [heuristic]

S3: `r' = r + α₀`, `bid = r' − (h + c + w L_bid)`, `ask = r' + (h + c + w L_ask)`, widened symmetrically to `min_width`,
rounded bid-down/ask-up, then forced passive and inside the band (`legalize`; non-finite model output → no quote).
S3-Guarded adds: reservation `r = m − γVτq − k_soft·sign(q)·max(0,|q/Q|−z0)² + α₀` (strictly decreasing in q, tested);
half-width `max(min_width/2, h + c + c_vol√(V h_s))`; per-side expected edge after loss, fee and marginal inventory cost,
and a **risk-increasing side is withdrawn** if that edge is below the floor or |q/Q| ≥ z_hard, while the reducing side
keeps quoting; a volatile/normal mode with minimum dwell. Not a theorem; validated and ablated.

## 6. Fill probability and S4 `agent/fillmodel.py`, `S4` — [heuristic]

Target (fixed before data collection): **P(≥1 fill within Δ after the action is sent | features, action)**, Δ = decision
interval, so submit latency is part of the estimand. Outcome codes: `filled`, `no_fill`, `rejected` (a known rejection is a
zero for send-to-fill), `censored` (interrupted by a cancel/gap/pause or unresolved; excluded and counted). A window is a
`no_fill` only after an **audited snapshot** proves every fill up to its watermark is accounted for; a delayed report can
therefore never be mislabeled as a miss. Estimator: nested shrinkage `(k_b + a·p_dist)/(n_b + a)` toward the (side,
distance, kept) pool, toward the side pool. Nested reuse of the same data makes this a smoothing heuristic, **not** a
posterior. Reported: Brier and log loss vs a pooled baseline, reliability by bin and side/distance counts.

Per-side value `G_d(p) = P_d [ d(m+α−p) − L_d − c − ΔR_d ]`, `ΔR_d = R(q+d) − R(q) = a(2qd+1)/2`, `a = γVτ`. Adding the
two marginals over-counts when both sides fill. With Bernoulli fills B (bid), A (ask), Δq = B−A:

    E[R(q+B−A) − R(q)] = a [ q(P_b − P_a) + ½(P_b + P_a − 2P_ba) ],       max(0, P_b+P_a−1) ≤ P_ba ≤ min(P_b, P_a)

`expected_inventory_penalty` uses the Fréchet lower bound on P_ba (conservative: larger penalty). Checks: P_b=P_a=1 ⇒ 0
(position unchanged); P_b=1,P_a=0 ⇒ a(2q+1)/2. `s4_joint` uses it; `s4` keeps marginals. Candidates are executable by
construction (price band, passive, gate capacity; `keep` needs no new capacity). One-lot only. Fallback to S3 is explicit,
counted by reason, and requires `allow_fallback`.

## 7. Risk invariants `agent/risk.py`, `agent/orders.py`

*Position.* With q filled, U_b/U_a executable buy/sell lots (sent + live + cancel-pending) every fill order keeps the
position in [q−U_a, q+U_b]; an order contributes until DONE. New sizes `n_b ≤ max(0,Q−q−U_b)`, `n_a ≤ max(0,Q+q−U_a)` keep
both endpoints in [−Q,Q]. A buy fill of v lots moves q→q+v and U_b→U_b−v: the upper endpoint is unchanged. DONE needs the
venue's terminal evidence **and** all implied fills accounted (cancel ack with cumulative c releases only when filled ≥ c).

*Credit.* Each buy reserves `w_i = limit_i·S + max(0, fee)` per lot. Headroom `H = cash + K − Σ rem_i w_i`; new size
`≤ ⌊H/(pS + fee)⌋`. A fill of v lots at p_i ≤ limit_i debits D ≤ v·w_i and releases v·w_i, so H cannot decrease.
Sells never debit cash because `Instrument` requires fees ≤ the minimum notional of a lot.

*Messages.* Hard token bucket, never negative; submissions must leave a cancel reserve; cancels and snapshot requests may
use the whole bucket.

*Terminal.* Inside `drain_s` a quote is reduce-only: for q>0 at most q less the sells whose cancel is pending, and no buys
(symmetric for q<0), none at q=0. This is not a bound on the reachable position. A decision that reprices the working order
sends its cancel and the replacement together, so both can fill until the cancel is confirmed. On the stress seeds 123 of 643
drain orders of S5H were such overlaps, and in 7 of 240 episodes the position passed zero in the drain, by one lot
(`scripts/reduce_only_overlap.py`). The hard bound [q−U_a, q+U_b]⊆[−Q,Q] holds throughout. The rule is kept because S5H was
selected with it. Exposure left at the end is **reported** (`pending_risk_at_final`), not hidden.

## 8. Accounting and the local score `evaluation/metrics.py`, `scoring.py` (score version `local_v2`)

Fill of v lots, sign d, price p, fee f, from midpoint m₀ to the next mark m₁: ΔW = d·v(m₀−p) − f + (q+dv)(m₁−m₀). With
marks that may be invalid (None), `wealth − W₀ = execution − fees + revaluation + first_mark` **exactly**, where fills
made before the first valid mark have no execution reference and are aggregated into
`first_mark = (C + q·M) − W₀ + fees_before` (C cash, M the first valid mark, all in ticks) at the first valid mark (fixture: buy 2 at 99, mark 100 ⇒ 2).
Score `P = W_liq − W₀` in integer subticks: cash after walking the final book with taker fees, plus a predeclared stress
value `ref ∓ stress` per unliquidated lot. The reference is the last valid venue mark (never the hidden fundamental); a
missing mark with residual inventory makes the episode **unscorable**, which fails the evidence gate.
Phase 1 (`local_v1`) omitted W₀, scored a mark-less book against hidden F, and treated a one-sided book as the last mid.

## 9. Statistics

Paired differences are per episode. Two intervals are reported: **regime-stratified** bootstrap (resample episodes within
regime) and **seed-cluster** bootstrap (resample whole seeds, because a seed is shared across regimes and may induce
dependence); the wider governs. Head-to-head units are `(regime, seed)` with both seat outcomes averaged. One primary
contrast is predeclared; secondary contrasts get Holm-adjusted bootstrap p-values. Worst-5% means always carry their
sample count (ceil(0.05·N)). Sharpe-like = mean/sd of independent episode P&Ls, never annualized (Lo, 2002, *The statistics of Sharpe ratios*, warns that
serial dependence invalidates naive scaling; it does not arise across independent episodes but would within one).
