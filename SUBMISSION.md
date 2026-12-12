# Project 3 — Adversarial Market-Making Agent (AegisMM)

Candidate: Nigam Jee, IIT Delhi · Roll: <fill in> · Problem 3 · Repo: https://github.com/Alphanj6770/Adversarial-Market-Making-Agent · Commit: final SHA sent with the submission

## 1. Problem Definition
A market maker earns spread but pays for inventory risk, fees and adverse selection: informed takers and faster rivals leave it with stale quotes. We test whether pricing adverse selection per side improves net liquidation P&L, and whether a learned policy that switches quoting behaviour beats fixed ones, under hard position limits. The brief leaves mechanism, fees, limits and scoring open. One instrument, a price-time book and Python are our choices.

## 2. Solution Approach with usecase
A deterministic local exchange with hidden-value regimes, background makers, noise and informed takers. For each session the agent:
1. reads delivered book, trade, order and fill events;
2. estimates volatility, drift, adverse selection and fill probability;
3. lets five averaged Double DQNs choose one of 12 quoting behaviours every 250 ms, keeping the analytical S4 unless they clearly favour a change (policy S5H);
4. sends quotes through an independent risk gate;
5. stops, cancels and is scored by forced liquidation.

Trade-off: choosing among understood behaviours limits the upside but keeps every decision explainable and legal.

## 3. User Interface Design
CLI and TOML: `make run` or `make docker-run` plays the frozen S5H on sample inputs and prints PASS or FAIL, without training or network; also `make verify`, `make bench`, `make p4-reproduce`. A read-only web inspector shows every study and replays episodes decision by decision. It calculates no statistics, and marks data hidden from the agent. Runs write hashes, seeds and a replay-verifiable event log.

## 4. System Architecture & Technical Approach
Integer ticks, lots and subticks; FIFO book with atomic self-trade prevention and exact fees. Baselines: fixed, inventory skew, Avellaneda–Stoikov (`r=m−γVτq`, half-width `½γVτ+ln(1+γ/k)/γ`), finite-inventory GLFT, and S4, which scores quotes per side with calibrated fill probabilities. S5H sees 58 features from delivered events only. Its reward is the exact change in venue equity less inventory and message penalties. Training uses PyTorch; the deployed agent is pure Python. Mathematics: `docs/MATH.md`, `docs/PHASE_4_MATH_AUDIT.md`.

## 5. Invariants, Concurrency & Edge Conditions
Single writer. Reports are validated before state changes. Gaps, timeouts and conflicts pause new risk and request a snapshot; unanswered snapshots retry, then halt. Exposure is reserved per order before submission and stays reserved until fills are accounted, bounding position in `[q−U_a, q+U_b]⊆[−Q,Q]`. Near the end: reduce-only, cancel, drain, reconcile, sweep. 698 tests include a reference matcher, random interleavings, lost and duplicated messages, and leakage checks.

## 6. Empirical Benchmarks & Performance Metrics
Ticks per episode, 95% intervals over seeds unless stated; Apple M4, Python 3.12.

**Phase 3**, 1,000 locked test episodes: S5H beats the earlier S4 by +6.8 [4.8, 8.8], with less inventory (1.64 against 1.92) and a better worst-5% mean (−7.2 against −11.7).

**Phase 4**, fresh validation seeds, randomized markets, against S5H:
- S6R, trained in randomized markets: −1.9 [−4.8, 0.9].
- c4_quantile, best of nine training recipes: +7.4 [3.3, 11.4] (97.5%), but worst-5% −39.2 against −26.9.

Both failed the rule fixed beforehand, so S5H stays and the locked seeds remain closed. Raising the informed share of flow from 0 to 50% costs S5H 47 ticks. No safety violations in any Phase 4 evaluation. Decision p99 0.36 ms.

**Phase 2**: the per-side toxicity term changed P&L by −0.2 [−2.3, 2.1]; that hypothesis is not supported.

## 7. Trade-Off Analysis & Scalability Limits
We kept the safer tail over higher average profit. The cost: S5H ranked fifth of nine by P&L and last by points in 17,640 local matches, where c4_quantile ranked first by P&L. Most learning gain came from a better analytical strategy, not a more complex algorithm. All flow is synthetic, quotes are one lot, and intervals do not cover retraining. The fill model uses fitted, pooled counts, not hardcoded answers.

The simulator with S5H processes 40k events/s, and 100k at 10× message load (analytical S3: 114k and 124k). An earlier 10× run exposed an O(history) check, now fixed. Next bottlenecks: the Python event heap and network inference. Remedy: one process per instrument, then native book and inference.

## 8. AI Assistance Audit Log
Claude Code (claude-sonnet-5-5 for Phases 1–2, claude-opus-5-5 for Phases 3–4) wrote the implementation; Google Antigravity helped build the web inspector; OpenAI Codex assisted the Phase 4 plan. Independent AI reviews found serious defects, including fills applied before validation and unscorable matches counted as wins. One Phase 4 example: the quantile loss used a 10-tick threshold instead of 1, because the reward scaling was forgotten. A toy problem with a known answer showed the bias (−2.20 for a true −1.10). We fixed it, added a regression test and retrained before using any evaluation seed. Full log: `docs/ai-audit.md`.
