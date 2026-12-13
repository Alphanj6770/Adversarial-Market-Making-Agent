# Project 3 — Adversarial Market-Making Agent (AegisMM)

Candidate: Nigam Jee, IIT Delhi · Roll: 2023MT10985 · Problem 3 · Repo: https://github.com/Alphanj6770/Adversarial-Market-Making-Agent · Commit: final SHA sent with the submission

## 1. Problem Definition
A market maker earns spread but pays for inventory risk, fees and adverse selection: informed takers and faster rivals leave it with stale quotes. We test whether pricing adverse selection per side improves net liquidation P&L, and whether learned switching between quoting behaviours beats fixed ones, under hard position limits. The brief leaves mechanism, fees, limits and scoring open. One instrument, price-time book and Python are our choices.

## 2. Solution Approach with usecase
A deterministic local exchange simulates hidden-value regimes, background makers, noise and informed takers. The agent:
1. reads delivered book, trade, order and fill events;
2. estimates volatility, drift, adverse selection and fill probability;
3. lets five averaged Double DQNs choose one of 12 quoting behaviours every 250 ms, keeping the analytical S4 unless they clearly favour a change (policy S5H);
4. sends quotes through an independent risk gate;
5. stops, cancels and is scored by forced liquidation.

Trade-off: choosing among known behaviours limits upside but keeps decisions explainable.

## 3. User Interface Design
CLI and TOML: `make run` or `make docker-run` plays the frozen S5H on sample inputs and prints PASS or FAIL, without training or network. A read-only web inspector replays decisions, marking data hidden from the agent. Runs write hashes, seeds and a replayable event log.

## 4. System Architecture & Technical Approach
Integer ticks, lots and subticks; FIFO book with atomic self-trade prevention and exact fees. Baselines: fixed, inventory skew, Avellaneda–Stoikov (`r=m−γVτq`, half-width `½γVτ+ln(1+γ/k)/γ`), finite-inventory GLFT, and S4, which scores quotes per side with calibrated fill probabilities. S5H sees 58 features from delivered events only. Reward: exact change in venue equity less inventory and message penalties. Training uses PyTorch; deployment is pure Python. Mathematics: `docs/MATH.md`, `docs/PHASE_4_MATH_AUDIT.md`.

## 5. Invariants, Concurrency & Edge Conditions
Single writer. Reports, including price, fee and order state, are validated first. Gaps, timeouts and contradictions pause new risk and request a snapshot; unanswered requests retry, then halt. Exposure is reserved per order before submission and stays reserved until fills are accounted, bounding position in `[q−U_a, q+U_b]⊆[−Q,Q]`. End: reduce-only quotes, cancel, drain, reconcile, sweep. 1,475 tests (1,447 without PyTorch) include a reference matcher, random interleavings, lost and duplicated messages, and leakage checks.

## 6. Empirical Benchmarks & Performance Metrics
Ticks per episode, 95% intervals over seeds; Apple M4, Python 3.12.

**Phase 3**, 1,000 locked test episodes: S5H beats the earlier S4 by +6.8 [4.8, 8.8], with less inventory (1.64 against 1.92) and a better worst-5% mean (−7.2 against −11.7).

**Phase 4**, fresh validation seeds, randomized markets, against S5H:
- S6R, trained there: −1.9 [−4.8, 0.9].
- c4_quantile, best of nine recipes: +7.4 [3.3, 11.4] (97.5%), but worst-5% −39.2 against −26.9.

Both failed the rule fixed beforehand. Raising the informed share of flow from 0 to 50% costs S5H 47 ticks.

**CHECK 4**, 32 fresh seeds, matches, difference from S5H:
- c4_quantile: +19.0 [15.8, 22.0], but inventory RMS +0.39 lots (limit +0.25).
- M, which hands c4_quantile over to S5H at large positions: +11.3 [8.7, 13.9], but solo-stress worst-5% −7.5 (limit −5).

None passed: S5H stays. No safety violations. Decision p99 0.36 ms.

**Other scores** (same matches, `make objective-report`): c4_quantile earns 18% more with 23% more volatility: it leads on profit and wins, not per-episode Sharpe (S5H 1.50, c4_quantile 1.44, M 1.55).

**Stress**, 180 episodes: an optional loss guard changed P&L by −0.8 [−4.0, 2.4]; not deployed.

**Phase 2**: the per-side toxicity term changed P&L by −0.2 [−2.3, 2.1]: not supported.

## 7. Trade-Off Analysis & Scalability Limits
We preferred tail and inventory limits over average profit. Cost: S5H ranked fifth of nine by P&L and last by points in 17,640 local matches. All flow is synthetic, quotes are one lot; intervals exclude retraining. The fill model uses fitted, pooled counts, not hardcoded answers; whether the lookup-table rule covers them is unconfirmed.

The simulator with S5H processes 40k events/s, and 100k at 10× message load. Next bottlenecks: the Python event heap and network inference. Remedy: one process per instrument, then native code.

## 8. AI Assistance Audit Log
Claude Code (claude-sonnet-5-5 for Phases 1–2, claude-opus-5-5 for Phases 3–4 and CHECK 1–4) wrote the implementation; Google Antigravity helped build the web inspector; OpenAI Codex assisted the Phase 4 plan. Astra/Codex wrote external audits and study briefs (`docs/design-history/`), finding serious defects, including fills booked beyond an order's limit and unscorable matches counted as wins. One example: the quantile loss used a 10-tick threshold instead of 1, because reward scaling was forgotten. A toy problem exposed the bias (−2.20 for a true −1.10). We fixed it, added a regression test and retrained before evaluation. Full log: `docs/ai-audit.md`.
