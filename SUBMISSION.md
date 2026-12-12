# Project 3 — Adversarial Market-Making Agent (AegisMM)

Candidate: Nigam Jee, IIT Delhi · Roll: <fill in> · Problem 3 · Repo: <URL> · Commit: <frozen SHA; report-SHA convention to be confirmed with the coordinator>

## 1. Problem Definition
A market maker earns spread but pays for inventory risk, fees and adverse selection: informed takers and faster rivals fill harmless quotes elsewhere and leave stale ones exposed. We test whether estimating adverse-selection cost separately per side improves net liquidation P&L over a matched inventory-aware baseline under hard position limits. The brief leaves mechanism, fees, limits and scoring unspecified; one instrument, a price-time book and Python are local choices.

## 2. Solution Approach with usecase
A deterministic local exchange with hidden-fundamental regimes, lagged background makers, noise and informed takers. One engine consumes delivered events, quotes through an independent risk gate, recovers from lost or conflicting reports, and is scored by forced liquidation. The same frozen bundle plays seat-swapped matches against rule-based rivals; the official adapter awaits the organizer's contract.

## 3. User Interface Design
CLI and TOML: `make run` (demo), `make verify`, `make research` (fit, then one locked evaluation), `make tournament-mock BUNDLE=…`, `make bench`. Each run writes a manifest (git SHA, hashes, seeds), a replay-verifiable event log, per-decision edge components, gate reasons and CSV/JSON evidence.

## 4. System Architecture & Technical Approach
Integer ticks, lots and subticks; FIFO book with atomic self-trade prevention and exact fee accounting. Policies: S0 fixed width, S1 inventory skew, S2 Avellaneda–Stoikov (`r=m−γVτq`, half-width `½γVτ+ln(1+γ/k)/γ`), matched fee-aware ablations (forecast α from trade/order-flow imbalance, fill-conditioned loss `L_d`), a guarded variant, and S4, a per-side candidate scorer using a calibrated fill model. Derivations and citations: `docs/MATH.md`.

## 5. Invariants, Concurrency & Edge Conditions
Single writer. Every execution report is validated before any state changes; conflicts, gaps, ack timeouts and mismatched snapshots pause new risk and request an authoritative snapshot; unanswered snapshots retry, then halt. Exposure and credit are reserved per order before submission; cancel-pending orders stay reserved until implied fills are accounted, bounding position in `[q−U_a, q+U_b]⊆[−Q,Q]`. Strict reduce-only near the end; session freeze, drain, reconcile, then sweep. 209 tests including a differential matcher and random-interleaving properties.

## 6. Empirical Benchmarks & Performance Metrics
Fresh holdout: 30 seeds × 10 regimes (3 stress families never used for fit or selection), 300 episodes per policy, evaluated once. With the forecast frozen, the toxicity term changes P&L by −0.2 ticks (95% CI [−2.3, 2.1]): the hypothesis is not supported. The forecast does not beat the matched baseline on average (−5.1 [−8.7, −1.5], Holm p=0.038). The validation-selected S4 earns +11.4 ticks over S2 [5.8, 17.4] but at twice the RMS inventory, lower uptime and a lower Sharpe-like ratio. Zero hard-limit, invariant or integrity violations across 3,300 episodes and fault arms. Head-to-head: 864 matches, zero own violations. Runtime: 86–113k events/s at 10× load across policies, decision p99 ≤ 164 µs.

## 7. Trade-Off Analysis & Scalability Limits
Synthetic informed flow is stylized; the forecast is small (1.8% RMSE gain) and fitted on-policy; S4 is one-lot only and its joint-penalty variant is algebraically identical to the marginal one at these fill rates. An early design that appeared to show a 20-tick alpha gain was a tuning artifact and is retired. A 10× load exposed an O(history) invariant check, fixed. Remaining bottlenecks: pure-Python event heap and recorder hashing. The container (digest-pinned base) builds in 8 s and runs the demo offline with an identical replay digest.

## 8. AI Assistance Audit Log
Claude Code (claude-sonnet-5-5) wrote the implementation. An independent review found nine P0 defects in its Phase 1 code (credit priced at the wrong limit, lost final report invisible, fills applied before validation, marks kept through one-sided books, among others); each was reproduced by a failing test, then fixed. Its own Phase 2 errors are logged with regression tests, including a staleness bug, an O(history) check, and a run invalidated by an edit during execution. Full log: `docs/ai-audit.md`.
