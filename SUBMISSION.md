# Project 3 — Adversarial Market-Making Agent (AegisMM)

Candidate: Nigam Jee, IIT Delhi · Roll: <fill in> · Problem 3 · Repo: <URL> · Commit: <frozen SHA, see note in README>

## 1. Problem Definition
A market maker earns spread but pays for inventory risk, fees and adverse selection: informed takers and faster rivals fill harmless quotes elsewhere and leave stale ones exposed. We ask whether estimating the loss separately for bid and ask improves net terminal liquidation P&L over an inventory-aware baseline under hard position limits. The brief leaves market mechanism, fees, limits and scoring unspecified; one instrument, a price-time book and Python are local choices.

## 2. Solution Approach with usecase
A deterministic local exchange with hidden fundamental regimes, lagged background makers, noise and informed takers. One decision engine consumes delivered events, quotes, passes an independent gate, and is scored by forced liquidation. The same engine runs behind a mock adapter for head-to-head play; the official adapter awaits the organizer's contract.

## 3. User Interface Design
CLI: `make run` (demo), `make verify`, `make research`, `make tournament-mock`, `make bench`. TOML configs; each run writes manifest, event log, per-decision edge components and gate reasons, episodes CSV and summary.

## 4. System Architecture & Technical Approach
Integer ticks, lots and subticks; FIFO book with exact ledger and fee account. Policies S0 fixed width, S1 reservation `m−ηq`, S2 Avellaneda–Stoikov (`r=m−γVτq`, half-width `½γVτ+ln(1+γ/k)/γ`), S3 adds a public-move forecast α and side loss `L_d` (delayed fill markouts after α, zero-residual prior), S4 scores keep/join/improve/deeper/withdraw by fill probability × net edge.

## 5. Invariants, Concurrency & Edge Conditions
Single writer; four delayed streams ordered within each. Fills are idempotent; sequence gaps pause risk and trigger snapshot reconciliation. Exposure reserved before submit; cancel-pending stays reserved until venue-confirmed fills are accounted, bounding position in `[q−U_a, q+U_b]⊆[−Q,Q]` (random-interleaving tests). Identical history gives identical decisions (future-mutation test); replay reproduces ledger and digest. 79 tests.

## 6. Empirical Benchmarks & Performance Metrics
60 paired test episodes (12 seeds × 5 regimes, mixed regime held out). Terminal P&L ticks: S2 133, S3 239, S3 alpha-only 222, S3 residual-only 88, S4 358. S3−S2 +105 [68,146]; S3−alpha-only +16 [−4,35] (not significant); residual-only−S2 −45 [−57,−32]. The side-specific loss therefore did not help; gains came from the public forecast and with higher inventory (RMS 4.1 vs 1.3). Zero hard violations. Runtime: 100k events/s at 10× load, decision p99 <50 µs, fresh build+demo 6.3 s.

## 7. Trade-Off Analysis & Scalability Limits
Synthetic informed flow is stronger and cleaner than real flow; alpha was fit on an idle observer; S4 lowers uptime (0.60). At 10× event load throughput held (~100k events/s) but pure-Python scheduling and per-event hashing would bottleneck next. Fill model uses displayed depth, not queue rank.

## 8. AI Assistance Audit Log
Claude Code (claude-sonnet-5-5) generated the implementation from the design documents. Observed flaw: a generated volatility test truncated midpoints to integers, giving a constant series and a false failure (0.0 vs 0.25); fixed and covered by `test_vol_estimator_uses_time_not_event_count`. Full log: docs/ai-audit.md.
