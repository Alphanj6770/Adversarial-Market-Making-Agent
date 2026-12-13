Submission Header: Problem 3 – Adversarial Market-Making Agent (AegisMM)
Candidate Name: Nigam Jee
Institution & Roll Identifier: IIT Delhi | 2023MT10985
GitHub Repository Link: https://github.com/Alphanj6770/Adversarial-Market-Making-Agent
Target Commit Hash: 361b660b7b44f112523e2f9bff8bf61238fe21c2

Validated implementation commit `361b660b7b44f112523e2f9bff8bf61238fe21c2` passed all four GitHub Actions jobs; external submission specifies the final documentation commit SHA.

## 1. Problem Definition
Market makers earn spread while paying inventory risk, fees, and adverse selection when informed takers or faster rivals hit stale quotes. We test whether per-side adverse selection pricing improves liquidation P&L and whether learned switching beats fixed policies under hard position limits. Mechanism, fees, limits, and scoring stay open; one instrument, FIFO book, and Python are local choices.

## 2. Solution Approach with usecase
A deterministic exchange models latent regimes, background makers, noise takers, and informed takers. Unchanged agent S5H:
1. reads delivered book, trade, order, and fill events;
2. estimates volatility, drift, adverse selection, and fill probability;
3. uses five averaged Double DQNs every 250 ms over 12 behaviours, keeping S4 unless strongly favouring a switch;
4. enforces an independent risk gate;
5. drains exposure before liquidation.

Trade-off: discrete behaviours cap upside while keeping quoting explainable.

## 3. User Interface Design
CLI and TOML configs drive execution: `make run` or `make docker-run` plays frozen S5H offline without training and prints PASS or FAIL. `make objective-report` inspects scoring sensitivity on stored rows only. A web inspector replays decisions and marks simulator hidden state.

## 4. System Architecture & Technical Approach
State uses integer ticks, lots, and subticks with atomic self-trade prevention and exact fees. Baselines include fixed spreads, inventory skew, Avellaneda Stoikov (`r=m−γVτq`, half-width `½γVτ+ln(1+γ/k)/γ`), finite GLFT, and S4 scoring quotes per side via calibrated fill probabilities. S5H consumes 58 causal features in pure Python; training uses PyTorch with equity rewards less inventory and message penalties (`docs/MATH.md`, `docs/PHASE_4_MATH_AUDIT.md`).

## 5. Invariants, Concurrency & Edge Conditions
Single-writer engine validates price, fee, and order state before updates. Gaps, timeouts, or contradictions pause quoting and request snapshots; unresolved faults halt safely. Exposure stays reserved until fills clear, keeping reachable inventory in `[−Q, Q]`. Cutoff performs reduce-only quoting, cancel, drain, reconciliation, and sweep. Verification passes 1,475 full tests, 1,447 torch-free tests, and 41 frontend tests covering matcher parity, faults, interleavings, and leakage.

## 6. Empirical Benchmarks & Performance Metrics
Ticks per episode with 95% seed intervals on Apple M4 and Linux CI (Python 3.12). CI verified a 61.99-second no-cache Docker build and offline run (`7.88 s` build, `54.11 s` execution).

**Phase 3**, 1,000 locked test episodes: S5H beats S4 by +6.8 [4.8, 8.8], reducing RMS inventory (1.64 vs 1.92) and worst 5% ES (−7.2 vs −11.7).

**Phase 4**, fresh randomized validation vs S5H:
- S6R: −1.9 [−4.8, 0.9];
- c4_quantile: +7.4 [3.3, 11.4] (97.5%), worst 5% ES −39.2 vs −26.9.

Both failed predeclared promotion gates; 50% informed flow costs S5H 47 ticks.

**CHECK 4**, 32 fresh match seeds vs S5H: c4_quantile gains +19.0 [15.8, 22.0] with +0.39 RMS lots (limit +0.25); handoff M gains +11.3 [8.7, 13.9] with −7.5 solo stress ES5 (limit −5). All challengers failed, confirmation seeds stay closed, decision p99 is 0.36 ms, and S5H stays unchanged.

**Retrospective vs promotion**: Objective analysis (`make objective-report`) on opened Phase 4 and CHECK 4 matches shows c4_quantile leads profit (+18%) and wins while lagging Sharpe (1.44 vs S5H 1.50, M 1.55); this retrospective analysis promotes nothing and cannot override validated policy promotion. Stress guard gave −0.8 [−4.0, 2.4] over 180 episodes (unused); Phase 2 side loss gave −0.2 [−2.3, 2.1].

## 7. Trade-Off Analysis & Scalability Limits
Preferring tail and inventory bounds ranked S5H fifth by P&L and last by points across 17,640 matches. Flow is synthetic, quotes are one lot, and intervals exclude retraining. Fill probabilities use fitted pooled counts, not hardcoded answers; tournament lookup rules remain unconfirmed. S5H sustains 40k events/s (100k at 10× load); bottlenecks are Python heap scheduling and inference, remediable via per-instrument processes and native code.

## 8. AI Assistance Audit Log
Claude Code (Sonnet 5.5, Opus 5.5) wrote core modules, Google Antigravity built the inspector, OpenAI Codex assisted Phase 4 planning, and Astra/Codex ran external audits (`docs/design-history/`), catching venue validation and match scoring bugs. Notably, quantile loss used a 10-tick threshold instead of 1 due to missing reward scaling; a toy fixture caught this bias (−2.20 vs −1.10), adding a regression test before evaluation. Full log: `docs/ai-audit.md`.
