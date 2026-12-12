# AegisMM — PHASE 2: correctness, quantitative research, tournament readiness

**Implementation handoff for Claude Code | Yubi Problem 3 | Review date: 2026-12-11**

Repository: https://github.com/Alphanj6770/Adversarial-Market-Making-Agent

Reviewed commit: `e37447cd207331681e3b2d22155f18eadb117536` ([snapshot](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/tree/e37447cd207331681e3b2d22155f18eadb117536)). Original specification: [YUBI_MARKET_MAKING_PLAN.md](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/e37447cd207331681e3b2d22155f18eadb117536/YUBI_MARKET_MAKING_PLAN.md), especially §§4–13. This is a follow-up, not a replacement for that specification or the assignment.

## 0. Instructions to the implementation agent

Read this file, the original plan, `idea.md`, `README.md`, `SUBMISSION.md`, `docs/decisions.md`, `docs/tournament.md`, and the original Yubi brief. Inspect the actual current working tree before changes. Retain existing architecture and standard-library runtime if possible. Do not rewrite the engine, invent an official API, alter old results, or optimize for a simulator loophole. Treat source findings below as hypotheses to reproduce with failing tests before patching; distinguish confirmed bugs, design limitations, and optional experiments. Keep the normal submission runnable throughout; implement P0 before P1, and P2 only after the evidence gates pass. Do not use the previous test seeds for model selection. Do not change the final frozen submission after the official deadline. Keep all research local and simulated; no real orders or credentials.

The local source was checked at `e37447cd207331681e3b2d22155f18eadb117536`. Both design documents were read in full. `make verify` passed all 79 tests and reproduced the demo replay digest prefix `a6ab7deb1093`. The existing local research manifest matches the source hash `e8e709f09b1a0417`. The full research run was not repeated for this review. Small local fixtures reproduced the credit defect in P0-1, the pre-mark attribution and one-sided mark defects in P0-9, and permissive replay parsing in P0-5. Other findings are source-level unless accompanied by a measured result. The rubric points below are planning estimates. Official integration awaits the organizer’s contract.

## 1. Baseline score and plan coverage

| Rubric | Max | Current | Phase 2 target |
|---|---:|---:|---:|
| Core math and function |12|10|11|
| Hard invariants |10|8|10|
| Adversarial edges |8|6|7|
| Generalization |5|4|5|
| Architecture |7|7|7|
| Tests |7|6|7|
| Reproducibility |5|4|5|
| Documentation/interface |4|3|3|
| Error handling |2|2|2|
| Quant depth |7|6|7|
| Empirical evidence |6|5|6|
| Efficiency |4|4|4|
| Scalability |3|2|2|
| Math defense |6|5|6|
| Architecture defense |6|5|5|
| Trade-offs |4|3|4|
| Live adaptation |4|3|3|
| **Total** |100|83|94|

Correctness 28→33/35; engineering 22→24/25; performance 17→19/20; defense 16→18/20 (provisional until live). Original plan coverage (rough estimates): normal 85%; strategy math 80%; mock tournament 70%; competitive research 65%; official adapter 0% (externally blocked). Do not average these percentages into a single completion statistic.

| Milestone | State | Remaining gate |
|---|---|---|
| M0 skeleton | near complete | actual cold Docker run, pinned image, metadata |
| M1 exchange | mostly | differential slow reference, invalid/duplicate/self-cross safety |
| M2 accounting/risk | mostly | credit, recovery, limits, fail-closed verification |
| M3 simulator | mostly | harder adversaries, independent market observables, per-seat latency |
| M4 strategies | implemented | clarify A–S approximations, causality/units, conditional edge |
| M5 normal | near complete | fresh evidence, robust ablations, completed report |
| M6 mock | mostly | model artifact wiring, true seat asymmetry and clustered comparison |
| M7 official | blocked | actual organizer SDK/rules, score fixture and sandbox |
| M8 research | partial | fresh holdout, risk-adjusted results, calibration and stress |
| M9 polish | partial | final reproducibility, defense, freeze |

Repository labels: S0 fixed, S1 inventory, S2 A–S, S3 combined adaptive, S4 candidate scorer. Original plan had more separately numbered ablations; use names rather than renumber code. Idle/probe are controls. GLFT, RL, multi-asset, external data and GUI are not mandatory.

## 2. What the existing evidence says

README reports 60 paired synthetic episodes (12 seeds × 5 regimes), 300 s per episode. Terminal liquidation P&L ticks: idle 0, S0 −10.8, S1 13.8, S2 133.4, S3 alpha-only 222.3, residual-only 88.4, combined 238.6, S4 357.9. Combined vs S2 +105 [68,146]; alpha-only +89 [58,121]; residual-only −45 [−57,−32]; combined minus alpha-only +16 [−4,35]; S4 minus combined +119 [95,145]. Reported RMS inventory 1.34 for S2, 3.44 alpha-only, 4.09 combined, 6.13 S4 (Q=10). S4 uptime 0.60 vs S2 0.89. Worst 5% uses only three episodes. No reported hard position violations; note below that internal invariant checking is off by default in research. Runtime ~100k events/s at 10×, p99 <50 μs; build+demo 6.3s with warm uv cache, not fresh uncached Docker.

Interpretation: alpha works in this simulator; residual toxicity does not show incremental benefit at current statistical power. S4 has largest raw P&L but also substantially higher risk and lower uptime. Not evidence of risk-adjusted superiority, real-market profitability, or tournament victory. Negative research results are legitimate. The hypothesis about toxicity is central to the assignment: improve the mechanism and measure adverse-fill losses directly, even if the simplest policy wins. Do not remove inconvenient scenarios. README head-to-head win counts vs tight/inventory are even despite positive mean differences. Report both means and wins.

## 3. Mathematical audit: what is right and what needs revision

All prices in ticks per lot, q in integer lots, money in integer subticks. Document conversion `cash_currency = cash_sub / subticks * tick_value`. Time units: microseconds for events, seconds for horizons, V in ticks²/s. One-lot equations are not automatically correct for multi-lot quotes.

### 3.1 Avellaneda–Stoikov baseline (correct approximate formula)

Source `agent/policies.py::as_terms`. Under driftless arithmetic Brownian mid-price, exponential utility, unit fills and intensity λ(δ)=A exp(−kδ), approximate reservation price r=m−γqVτ; half-spread h=(γVτ)/2+log(1+γ/k)/γ. Bid=r−h, ask=r+h. Full spread is 2h. `log1p` and limit h→1/k as γ→0 are correct. γ has inverse tick-value units under the one-lot normalization, k inverse ticks. Inventory q>0 shifts quotes downward. Local implementation clips τ at 60 s and uses estimated V and a fixed k; this is an A–S-inspired heuristic, not an exact solution to the constrained adversarial game. Fee correction in S3 but not S2 confounds the ablation; introduce matched fee-aware baseline. Source [R1].

Hand test with m=1000, γ=.004, V=.64, τ=60, q=5 and k=.7 gives risk coefficient 0.1536, r=999.232 and h=1.501305278659432. Raw bid and ask are 997.7306947213406 and 1000.7333052786594. Outward rounding gives 997 and 1001 before book and price-band checks. Verify zero inventory, opposite q, gamma→0, τ→0, nonfinite inputs. Do not fit k without exposure; if fitting, use actual time at risk and likelihood, below.

### 3.2 Volatility, weighted midpoint and OFI (correct signs; timing limitations)

`agent/features.py`: V_t=ρV_prev+(1−ρ)(Δm)^2/Δt, ρ=2^(−Δt/half-life), is a reasonable elapsed-time EWMA of variance rate. It estimates squared moves (drift and bid/ask effects included), not exact latent diffusion variance. Weighted midpoint (aB+bA)/(B+A) = m+spread/2×(B−A)/(B+A), correct, not full Stoikov microprice [R3]. OFI increment e=1[b≥b_prev]B−1[b≤b_prev]B_prev−1[a≤a_prev]A+1[a≥a_prev]A_prev, correct per best-book update [R2]. Snapshot coalescing, own quotes and cross-channel delays mean it is an approximate public-feed feature; the paper's contemporaneous price-impact relation does not establish causal prediction. Decay on ingestion only leaves stale signal at decision time; normalized signed flow ratio may remain constant during inactivity. Add flow age/activity feature and decision-time decay toward a prior; do not simply decay numerator and denominator equally and claim ratio changes. Use zero/invalid depth guards. Compare mark/vol from own-inclusive vs observable own-excluded depth (only when reliable).

### 3.3 Causal alpha and the time-alignment defect (P0/P1)

`evaluation/research.py::collect_alpha_samples` learns y=m(t+h)−m(t) on idle observer decision timestamps. `Features.on_book` stores alpha under exchange timestamp but computes it from currently delivered trade state. A public trade with venue ts greater than book.ts can already be delivered if trade latency is shorter. Later `_resolve` uses this stored forecast as if strictly before fill exchange time. This is not necessarily future information at decision time, but the retrospective residual is misaligned and can include information not available at quote placement. Also training decision-time targets differ from fill-time target. Correct by storing immutable decision records with decision receive time, event watermarks, reference mid, prediction, action/distance/size and order cid. Link immutable decision records to the actual order and retain its acceptance time separately. For each eligible fill, record the applicable reference and forecast at a well-defined information time. Use the decision-time contract below for the first implementation and condition residuals on quote age where samples support it. Never retrospectively reconstruct alpha using a later feature vector. Mark at h using only a delivered book whose timestamp establishes horizon completion; if horizon unavailable, censor and count. Use event sequence to resolve same timestamp ambiguity. Evaluate delays independently.

**Phase 2 default label contract.** Use one decision-time forecast specification for the first implementation. At decision time $t_0$, record the delivered feature vector $x_0$, observable reference $m_0$, forecast $\alpha_0$ and exact decision watermark. Predict $m_H-m_0$ at $H=t_0+h$ using the last valid reference at or before $H$ within the configured age bound. Require a delivered book watermark past $H$ before finalizing the label. A watermark and the horizon mark can come from different messages. Feed gaps or invalid books that leave the reference at $H$ uncertain yield unknown labels. Apply this same reference, clock and labeling rule in training, validation and online updates. An eligible fill must occur by $H$ on an action attributed to that decision. Start a fresh decision window for a deliberate KEEP and attribute each execution once to the covering window, with an explicit boundary rule. Report executions outside eligible windows. Use venue event order only where the local clocks and sequencing establish eligibility. Preserve a separate fill-time diagnostic $d(m_{t_f+h}-p)$. A five-second fill-time markout and a five-second decision target differ when the quote waits to fill.

For this decision-horizon target, the signed residual is $e=d[(m_H-m_0)-\alpha_0]$. Signed edge at the horizon obeys $d(m_H-p)-c=d(m_0+\alpha_0-p)-c+e$, with fee $c$ per lot in ticks. A buy at 99.5 with $m_0=100$, $\alpha_0=0.2$, $m_H=99$ and $c=0.1$ has forecast net edge 0.6, residual −1.2 and realized net markout −0.6. This identity supplies a regression fixture. For the loss-only ablation, pass zero forecast into both quote placement and the residual collector. For the incremental loss comparison, freeze the same forecast and all common quote controls in both arms. Update time-decayed residual statistics on label availability, or insert historical observations with weights evaluated at a common timestamp. A late valid label must never make the accumulator clock run backwards. Compute $n_{eff}$ from observed weights and report prior weight separately.

Test: deliver book(ts=100) after trade(ts=110), fill(ts=105) later; the stored pre-fill forecast must exclude trade ts110 if using exchange-time semantics; if using decision-time semantics, use the forecast captured before submitting the order, never a later reconstructed forecast. Test delayed and duplicate fills and identical history future-mutation. Ensure labels are consumed only after maturity and delivery. Keep actual forecast diagnostics separate from venue truth used for offline analysis.

Ridge fit solves (XᵀX+nλI)β=Xᵀy. Current 3-feature implementation is reasonable for toy research but add feature scaling, finite checks, coefficient cap, optional intercept policy documented, report holdout forecast MAE/RMSE, correlation and directional accuracy against zero forecast; avoid claims based only on trading P&L. Use fresh on-policy or probe training data on training seeds only; compare idle-only versus on-policy and external/public own-excluded reference. Split episodes before computing samples; overlapping 5s labels not independent observations. Cross-validation by episode. [R2,R3] motivate features, not proof of profitable alpha.

### 3.4 Adverse-selection estimate (sign correct, insufficient evidence)

For maker buy d=+1, sell d=−1, signed markout M_h=d(m_{t+h}−p). Adverse signed drift A_h=d(m_{t+h}−m_{t−}). Residual e=d((m_future−m_ref)−α_ref); L=max(0,−Σw e/(n0+Σw)). Good sign: buying before price falls gives negative e, increases bid width. Current estimator clips negative residual benefits, pools by side and two distance buckets, no uncertainty estimate. Long quotes can be canceled or drift far from original distance; `ManagedOrder.dist` is send-time, not fill-time distance. A five-second public forecast applied at an unrelated fill time creates mismatch. Fix timing first. Report by side, age, spread/vol/flow regime, fill count and effective sample size n_eff=(Σw)^2/Σw². Use shrinkage and a small bounded loss; no unbounded widening. Prefer direct conditional signed fill markouts and compare to alpha-adjusted residual. Make baseline with fees and same width control, include alpha-only, loss-only, combined, no-forecast and zero-loss. Evaluate net markout after maker fee, not just adverse drift. If corrected toxicity still fails, deploy alpha-only with defensive regime/size controls and disclose result. Research [R4].

### 3.5 Candidate optimizer S4 (valid first-order heuristic; improve)

`policies.py::S4`: for unit size R(q)=a q²/2, a=γVτ. ΔR=R(q+d)−R(q)=a(2qd+1)/2. Net edge g=d(m+α−p)−L−fee−ΔR. P(fill)×g is valid expected incremental value under a single-fill, additive approximation; withdraw=0. Correct algebra. But summing independent buy and sell values double counts the quadratic penalty when both fill. For B,A Bernoulli fill indicators and unit lots, Δq=B−A. E[ΔR]=a[q(P_b−P_a)+.5(P_b+P_a−2P_ba)]. Separate marginal penalties overestimate by aP_ba. For quantities n_b,n_a replace with E[(n_b B−n_a A)^2] or expected partial fills. Do not assume independent sides unless justified; estimate joint probability or bound max(0,P_b+P_a−1)≤P_ba≤min(P_b,P_a). A robust lower bound for objective can use P_ba=lower bound. Optional improvement, not a reason to rewrite working baseline.

Critical code issues: `cap` in S4 quote loop is unused, so it can optimize infeasible quotes and the gate clips later; risk utility evaluated for unit size even when cfg.size>1. Candidate prices bypass legalize and price-band checks until venue rejection. Hysteresis can keep quotes different from scored actions and log stale chosen action names. Phase 2: restrict S4/Probe to size=1 until size-aware math is verified; construct feasible action pairs including keep (existing reserved exposure) versus new submit (remaining capacity); consider credit, token, post-only band and outstanding cancel-pending orders. Score actual executable price and size after rounding. Re-evaluate stale quote retention; log chosen/executed action and fallback. For joint optimization use penalty at expected changes only with second moments, not square of expected position. Include cancellation/latency cost, queue reset, fee and no-trade action. Validate no unsafe action passes even if policy proposes garbage.

### 3.6 Fill model (reasonable initial estimator; invalid exposure assumptions under faults)

`agent/fillmodel.py`: side probability (k_s+.5)/(n_s+1), distance shrinkage (k_d+a p_s)/(n_d+a), bucket shrinkage (k_b+a p_d)/(n_b+a). Hierarchical smoothing heuristic, not independent conjugate posterior because nested data reused. Readiness uses pooled distance count; report actual bucket counts and calibration. `AgentEngine._open_windows` starts windows for SENT orders, `_close_windows` uses fixed 2×decision lag and labels based on delivered fills. Rejected orders, cancel/recovery uncertainty and delayed fills can be mislabeled as no-fill, and early canceled windows selected out informatively. Make target explicit: probability of *actual executable fill within fixed horizon under a specified action*, or probability conditional on acceptance and time live. Record send/ack/exchange acceptance/cancel/fill times, risk refusal and post-only rejection. Use reliable watermark or end-of-run venue truth for offline label audit (never as online input). Distinguish rejected, not-exposed, censored, filled, no-fill. For accepted order hazard λ, estimate λ=N_fills/Σ exposure seconds for constant hazard; for exponential distance fit Poisson likelihood Σ[n_j log λ_j−T_jλ_j] with λ=A exp(−kδ), using valid risk intervals. Fixed-window P=1−exp(−λΔ), not λΔ except small λΔ. For censoring use exposure likelihood under noninformative censoring; if cancellation depends on toxicity, stratify or model competing risks and disclose selection. Prefer simple corrected empirical window model first. Test 600ms delayed fill with 250ms decision; cannot be declared negative before reconciliation. Test rejected, partial, cancel, snapshot, terminal windows.

Choose the probability used by S4 before collecting more data. The simplest actionable target is $P(\text{at least one fill before }t_0+\Delta \mid x_0,\text{action},\pi_{keep})$, where $\pi_{keep}$ specifies the allowed intervention during the window. Label new actions from the send time so submit latency is part of the estimand. For KEEP, use the already-live order and its remaining quantity. Keep separate outcome codes for filled, accepted-no-fill, rejected, never sent and unknown. A known rejection contributes zero to the **send-to-fill** target and stays outside the **conditional-on-acceptance** target. If fitting both models, $P(\text{fill}|\text{send})=P(\text{accept}|\text{send})P(\text{fill}|\text{accept, send})$ with both factors evaluated against the same decision deadline. Never-sent actions have no observed outcome. A confirmed early cancel is a zero only for a policy whose label definition includes that cancel. Otherwise censor it and report informative selection. At one lot a known fill makes the binary outcome positive even if an interruption follows. Require the recorded action and exposure horizon to match at training and inference. Include a pooled probability baseline, action-stratified support and a low-support fallback before promoting S4.

Report Brier score, log loss with clipping, reliability by action/side/regime and counts, probe and on-policy. Calibration alone not proof of profit.

### 3.7 P&L and risk metrics

`evaluation/metrics.py::fill_attribution`: ΔW=dv(m0−p)−f+(q+dv)(m1−m0) correct. Reconcile the entire path to initial-to-final marked wealth using P0-9, then subtract terminal liquidation cost to get score. Use integer subticks for exact ledger; float mark calculations tolerances documented. `markouts` counts fills rather than volume despite a comment about lots; report both per fill and quantity-weighted. `runner.py` uses last two-sided midpoint and hidden F fallback if none at end; hidden F is evaluation-only but not realistic executable reference. Track missing/stale mark coverage and stress rule; do not quietly substitute oracle mark for score. Include equity at t=0 and terminal liquidation in drawdown; sample frequency explicit. Sharpe-like statistic across independent episode P&Ls = mean/sd (not annualized), or fixed-time wealth increments with sampling and serial-correlation caveat. Report expected shortfall empirical sample count, RMS inventory, max |q|, time near limit, two-sided uptime and eligible time, order/fill ratios, maker/taker fees, reject/timeout counts, exposure and quote cancellation rates. No unsupported annualization. Markout horizon 1s,5s,10s with coverage, net fees and confidence intervals by episode.

## 4. P0: hard correctness and engineering issues

Source locations below are relative to `src/aegismm/` unless noted. Reproduce each with a minimal failing test; repair before tuning.

### P0-1 — Credit reservation at the wrong price and without fees

`agent/risk.py::approve` calculates `(ub+nb)*bid_px*subticks`, incorrectly pricing all existing buys at the new quote. Example old executable buy 1@120, new 1@100, subticks=100, cash+credit=21000. Code accepts 20000, actual principal 22000 plus fees. Need per-order reservation R_b=Σ remaining_i*(limit_price_i*subticks+max(0, applicable_fee_sub_per_lot)) over SENT/LIVE/CANCEL_PENDING, including fill amounts not yet reflected in ledger. New bid size bounded by floor((cash+credit−R_b)/cost_per_lot). Use integer arithmetic and the worst fee for the allowed execution roles. Confirmed rebates enter cash only after application. A sell with fee greater than its minimum permitted proceeds can debit cash. Either validate that sells always have nonnegative net proceeds under the supported fee/price rules, or reserve that downside for each potentially executable sell. For per-lot reservation $w_i$ and actual debit $D_i$ on a fill of $v$ lots, available headroom changes from $C+K-R$ to $C+K-R+vw_i-D_i$. It cannot decrease when $D_i\le vw_i$ and ledger and reservation updates are atomic. When a terminal ACK proves an upper bound on cumulative executions, using remaining unaccounted cumulative fills as the reserved size is safe only after validating that terminal evidence. Keeping the original remaining quantity reserved until all fills arrive is also conservative. The credit fixture was run directly against `RiskGate.approve` and approved the unsafe new lot. Exercise the same state through cancel-and-replace, where `working()` excludes cancel-pending orders while `exposure()` still includes them. Check starting state, clamp nonnegative sizes, preserve position proof. Test exact boundary, price heterogeneity, fees/rebates, partial fills, cancel ACK before fill, snapshot. Existing huge default credit masks defect; use small credit in tests. Distinguish credit limit from margin; only model official margin if specified.

### P0-2 — Lost final private event and snapshot recovery

`agent/engine.py::_on_private` detects only gaps when a subsequent sequence appears. A dropped last ACK/rejection/fill is invisible, and paused snapshot request has no retry timeout. `sim/exchange.py::request_snapshot` includes accepted orders only; dropped rejection leaves order absent, `OrderManager.apply_snapshot` keeps absent SENT forever because it cannot distinguish in-flight from rejected. Implement authoritative request/submit watermark or per-order query status in local protocol; unknown cannot release exposure, known rejection can. Track send/ack/cancel timeout, periodic reconciliation or authoritative watermarks. On timeout pause new submissions, attempt bounded cancel/query/snapshot with deadline and backoff; stale snapshots must not roll back cash, sequence or order state. Reconcile unknown live venue orders by quarantine/cancel and reserve, or fail closed; no silent skip. Snapshot version, order validation, contiguous buffered sequence replay, idempotency. Re-enable invariant accounting after reconciliation with a documented ledger baseline; current `check_invariants` skips fill-sum check forever after first reconciliation. Test no later event, lost snapshot, reordered/duplicate snapshot, dropped rejection, unknown order, stale ack, late fill, restart, partial fill and terminal. Check venue and agent positions/exposure/cash consistency after drain. Protocol capability guard if no snapshot/query: halt safely, no guessed inventory.

### P0-3 — Public data staleness, duplicates and gaps

`Features.fresh` only uses receipt age and book shape; an ancient book arriving now can pass, no check of source time. `AgentEngine.on_event` accepts book/trade sequence unconditionally. Track book and trade watermarks, reject duplicates/out-of-order, gap handling per capability. For local comparable clocks use both age since venue ts and receive age; in official clock domains estimate offset or use sequence/heartbeat guarantees, no naive clock subtraction. Fresh heartbeat with stale upstream source is not proof of freshness. Pause quoting/cancel when stale, reset OFI across gaps, invalidate pending labels if history unavailable. Test high latency old book newly delivered, duplicate public trade not counted twice, sequence reset only after authoritative resync, crossed/zero depth. For a marketable own stale quote, cancel subject to venue capabilities and reserved exposure. Ensure timer progression and message budget.

### P0-4 — Cancellation and self-trading semantics; input validation

`sim/book.py::limit/ioc` lacks full side/type/band validation; IOC not inserted in `orders` so same owner/cid IOC can execute repeatedly. `_match` raises on self trade, potentially after earlier fills mutated book but before venue applies fills to ledger. Implement declared self-trade prevention (e.g. cancel taker remainder at first own maker) with atomic matching/ledger semantics; never raise after partially mutating without returning fills. Track all client IDs incl IOC; choose explicit duplicate replay/rejection policy, no second execution. Validate side ∈{−1,+1}, exact integer qty/tick, positive quantity, price bounds and order-type-specific inputs, no bools/floats. Test crossing external order before own at same/worse price, duplicate IOC, invalid side/qty/price, orderbook invariants and cash conservation after every command. Independent slow sorted-list reference matcher and randomized differential tests comparing fills, remaining orders, FIFO and ledger. Keep priority on cancel/repost documented.

### P0-5 — Verification and hard feasibility must fail closed

`AgentCfg.check_invariants=False` default; research `single()` does not enable it. `run_episode` reports `gate_violations=len(eng.violations)`, so 0 can mean checks not run. `research.select`: `ok=[feasible] or table` silently selects infeasible config. `cmd_research` and `cmd_match` return 0 unconditionally. Enable invariant checks in all scored runs or record explicit NOT_RUN and never claim pass; measure overhead separately. Verify conservation, attribution residual, terminal accounting, venue limits, order state, data validity and credit. Fail closed when no feasible configuration; idle is a safe diagnostic fallback but cannot be called qualifying (uptime). Make `research` exit nonzero if required checks fail or selected deployment candidate infeasible; experimental baselines may legitimately violate research soft thresholds and must be reported separately, not make unrelated candidate pass. Ensure manifests include check execution counts. Test intentionally infeasible grid, injected violation, zero episodes, malformed model, all-idle, failed replay, missing artifact. Count repeated violations vs unique incident explicitly.

**Replay is an evidence gate.** `replay_log` silently ignores unknown row kinds and treats any unrecognized command as a cancel. A fixture containing a valid empty terminal row followed by an unknown row returns `ok=True` when no digest is supplied. Require a versioned row schema, contiguous record IDs, recognized operations, exactly one terminal row as the final record, and manifest config/instrument validation. The CLI release path must require the expected digest. Include malformed post-terminal data and wrong fee/config fixtures. Compare final order state or its canonical digest as well as fills and cash. This replay uses the production matcher. The independent differential matcher in P0-4 provides behavioral evidence against a shared matching bug.

### P0-6 — Parameter validation, hard rate limits, terminal reduce-only

`config.py`: validate finite numbers and positive durations/heartbeat/step/half-lives; enforce train/val/test nonempty disjoint seeds, valid Q/size, gamma/k, nonnegative fees where model assumes, min_obs, credit, message and price limits; unknown top-level keys should be rejected unless explicitly reserved. Prevent step=0 and scheduler hangs. Token bucket `priority` path allows debt down to approximately −burst (not just one token as doc states), and snapshot requests bypass budget. Either document emergency allowance as local soft limit or enforce actual hard aggregate budget, reserving cancellation capacity inside budget; no violation during pauses. Terminal adjustment currently considers settled inventory only; multiple pending reducing sells could overshoot to short. Use worst-case reachable position and all live orders. For q>0, cap total new+existing sell exposure by q if strict reduce-only; cancel buys and await confirmation before declaring terminal state safe; for q<0 symmetric. Existing fills can race; report unavoidable pending risk, not falsely guarantee reduce-only. Test q=1 with two cancel-pending sells; q=0 with outstanding orders; zero/negative config values, NaN, huge latency, token burst and snapshot. Forced terminal cleanup at venue is part of local scoring, not proof that agent cleanly canceled all quotes. Count live/unknown orders pre-sweep.

### P0-7 — Submission, reproducibility, artifacts

Complete candidate roll, URL and frozen SHA fields in `SUBMISSION.md` (≤800 words). Confirm date of Sunday deadline with coordinator (calendar inference Dec 13, 2026 5pm IST, not explicit date in brief) and self-referential SHA convention; submit actual final hash externally. README stale text says workspace isn't Git, update with current facts. Docker base digest pin, exact Python version, pinned uv bootstrap and build-time dependencies including hatchling, and a checked dependency lock; verify `make run` on clean copy/empty caches and Docker on amd64 or declare ARM-only evidence, record cold download/build/runtime separately; CI currently runs uv tests/demo but not Docker. Target <180s total default demo on documented environment, network needed for cold dependency download; no live service at runtime. Keep research separate (minutes). Add CI for lint if lightweight, tests, demo, replay, Docker smoke, artifact outputs. Record commit SHA/dirty state, hashes of code/config/model/lockfile, seeds, hardware and wall time. Do not include large event logs in repo; tracked compact evidence JSON/CSV + CI artifact or reproducible command. Ensure every README number maps to exact run ID, config and SHA. `cli.py::cmd_research` run dir only config hash; quick/full overwrites same folder; make unique run id include code, split, policy version, quick flag, and timestamp or deterministic content hash; reject overwrites. `cmd_match` silently uses untuned defaults if tuned path missing; fail if explicit artifact invalid. Make `tournament-mock` explicit artifact path, not latest directory. README claims 12 seeds × 3 regimes × seat swaps (72 matches/opponent), but displayed W/T/L totals 24 and CLI default --seeds=4. Reproduce actual counts and correct labels. `--policy s4` currently creates BotSpec without fill_model: S4 falls back to S3. Load `fill_model.json` from exact matching manifest, validate hash/version, enforce explicit S4 fallback status. Test known model gives S4 path, missing model fails unless explicit fallback. Keep AI audit actual observed errors only, cite regression.

### P0-8 — Validate execution reports before mutating the ledger

`AgentEngine._apply_private` applies a fill to cash and inventory before checking its order. `OrderManager.on_fill` silently ignores unknown client IDs and accepts overfills. `Ledger` deduplicates by execution ID alone and cannot identify conflicting payloads. Validate the entire report before changing cash, positions, reservation, execution dedup state or features. Local checks include session/owner linkage, known client ID, matching side, positive integer size, permissible execution price, cumulative fill bounds and valid fee. An exact duplicate is idempotent. A conflicting payload for the same execution identity, or a repeated in-scope sequence with changed contents, pauses risk and triggers reconciliation. Keep stream-sequence identity separate from execution identity. A snapshot makes covered reports historical only through explicit watermarks. Preserve the original plan’s trade-off on retention: evict identifiers only after the protocol guarantees they cannot recur.

Test an exact replay, same execution ID with changed price or fee, overfill, wrong side, unknown client order, duplicate across snapshot, valid fill-before-ACK and valid cancel ACK before fill. Rejected inputs must leave all accounting and signal state unchanged while raising an integrity incident. Validate and stage snapshots before replacing ledger or order state. Increment a generation or watermark and publish the reconciled state atomically. Buffer limits and unrecoverable overflow must block new submissions and record evidence. During recovery use the current receive clock for state transitions while retaining the original event timestamps for audit and label eligibility.

### P0-9 — Score valid marks, terminal wealth and pre-mark fills consistently

`Exchange.mid_at` stores midpoint **changes**, so it serves the old midpoint through a one-sided book. A local fixture posts 99/101, cancels the ask and still receives midpoint 100 well after the cancel. Store validity intervals as well as price changes. Distinguish an unchanged fresh two-sided book from missing/invalid coverage. Use that series in scoring, drawdown and markouts, with bounded, explicit stale-mark handling. Make missing terminal reference visible. With zero residual inventory, final cash needs no mark. With residual inventory and no valid reference, apply a predefined finite local stress rule or record an unscorable episode and fail the release evidence gate. Never replace the missing mark with hidden fundamental value.

For exact local arithmetic let $S$ be subticks per tick and $M_i$ the reference in half-ticks. Marked wealth in subticks is $W_i=C_i+q_i M_i S/2$, which is integral for even $S$. Include starting wealth and the terminal score after any executed unwind. With initial wealth $W_0$, pre-liquidation wealth $W_T$, and terminal wealth $W_{liq}$, define $P=W_{liq}-W_0=(W_T-W_0)-(W_T-W_{liq})$. Treat depth-executable cash and the residual stress valuation as separate components of $W_{liq}$. A starting cash balance of 100 ticks with no fills gives final wealth 100 and P&L zero. Preserve the historical local score as regression evidence and version changes to the scoring convention.

`metrics.decompose` sets a pre-mark fill’s execution mark to its own price, then misses revaluation when the first reference arrives. Buy two at 99 with no fee before the first valid mark of 100. The current function returns wealth 2, execution 0, revaluation 0 and residual 2. Use a declared initial reference, or aggregate the pre-mark segment as a separate first-mark contribution $C_{first}+q_{first}M_{first}S/2-W_0$ in subticks when $W_0$ is defined. In the flat-start fixture this is 2 ticks. Report incomplete attribution if starting inventory cannot be valued. Compare attribution to the independently recorded venue ledger, with an exact zero residual for valid integer-subtick paths. For lot-weighted net markout compute $\sum_i[v_i d_i(m_{h,i}-p_i)-f_i/S]/\sum_i v_i$ over covered fills. Report per-fill net markout and covered lots alongside it.

Make session boundaries explicit in the runner. At the venue cutoff, record actual live orders and agent unknown exposure **before** any venue sweep. Freeze matching, reject post-cutoff arrivals and drain only previously generated private reports through a bounded deadline. Reconcile agent vs venue before declaring clean shutdown. Use a fixed, documented book snapshot for local liquidation. Test a cancel arriving just before and just after cutoff, a fill reported after cutoff, a no-liquidity terminal book, and a fill on the last eligible event. Distinguish a documented close sweep from evidence that the agent independently canceled every order.

## 5. P1: competitive research — develop a stronger but defensible strategy

### 5.1 Research question and frozen splits

Primary question: Can a risk-matched adaptive policy earn positive net terminal P&L while reducing adverse selection under genuinely unseen conditions? Secondary: can it beat simple competing bots with more reliable wins, not merely large occasional wins?

The old test seeds 1001–1012 and old `mixed` results are already seen. Label them `phase1_regression` and never call them fresh holdout again. Use a new split generated and recorded before fitting, e.g. train 2001–2024, validation 3001–3016, final test 4001–4030. These are suggested, not mandatory; check disjointness. Reserve stress families entirely unseen during tuning and selection. If test results influence design, retire that test and create a new independent final holdout. Freeze exact configuration, model and commit before test. Record all attempted validation candidates, failed runs and selection rules.

Split research into explicit fit/select and locked evaluation entry points. Fit/select may read train and validation only and produces a frozen bundle plus validation evidence. Evaluation loads the bundle and predeclared holdout manifest, verifies schema and hashes, then runs the fixed candidate and prespecified controls. Use one primary contrast (combined vs matched alpha-only for the incremental loss question) and report paired interval plus activity and risk feasibility. Treat remaining contrasts as secondary unless predeclared with a multiplicity plan. If using simultaneous confirmatory claims, use a documented adjustment such as Holm. Keep the old benchmark in regression mode before running the new holdout. If a failed integrity check invalidates the holdout run, retain the failed artifact and record the cause and whether the repaired rerun needs new seeds. Avoid using leaderboard feedback to tune after freeze.

Keep paired shocks across strategies, but remember that actions alter book state and prices. Name independent RNG streams; fix exogenous paths/arrival schedules and use separate policy randomness; do not seed different variants merely by different policy names if measuring randomized policy changes; predeclare pairing. Train on several simulated market families, not one oracle-informed taker. Use no hidden F or future trades in agent features. A public mark affected by own quote is allowed information, but not proof of independent alpha; compare performance with evaluation-only external mark as a diagnostic, never expose latent truth.

### 5.2 Robust simulator families

Extend `sim/scenarios.py` and `sim/participants.py` with configurable data-generating processes, keeping Phase 1 scenarios untouched for regression. Use train/validation variants and distinct stress families:

| Scenario | Mechanism | Evaluate |
|---|---|---|
| Quiet/low liquidity | lower order rate, wider spread | participation, stale signal decay |
| No alpha control | balanced independent takers; no informed signal | spread net fees, unnecessary skew |
| Noisy informed | private signal F+ε, variable accuracy and cost | conditional markout and resilience |
| Jump/reversal | symmetric jumps, trend switches, transient spikes | tail loss, recovery, inventory |
| Quote competition | tighter/faster but lawful maker, varying depth | fill rates, ranking |
| Queue pressure | more depth changes, partial fills, varying cancellation rate | execution model calibration |
| Latency mismatch | per-seat asymmetric book/trade/submit/cancel/fill delays | actual stale fills and recovery |
| Fee stress | higher fee, zero fee, maker rebate if allowed locally | after-fee break-even |
| Regime shift | new parameters and unseen mixtures | OOD robustness |
| Operational faults | drop/duplicate, delays, snapshots unavailable | fail closed, zero hard violations |

Do not model manipulative or prohibited trading; test against lawful aggressive quoting and informed execution, not fake orders intended to deceive participants. Each stress regime must include realistic order flow and sufficient variation; publish parameters. Parameter ranges are hypotheses, not real market calibration. Add assertions that every intended stress actually occurs (e.g. jump count, fills during latency race). If own top-of-book quotes distort reference, compute own-excluded best from depth only when own quantity/acceptance is known and external levels are visible; otherwise mark unavailable and use conservative fallback. Use external simulator marks only for offline diagnostics. Test latency perturbations with the same underlying market path and seat-specific RNG/transport.

### 5.3 Strategy ladder for Phase 2 (preserve current names)

| Variant | Change from baseline | Role |
|---|---|---|
| `idle` | no quotes | negative control, not qualifying |
| `s0` | fixed width | sanity baseline |
| `s1` | inventory skew | simple robust baseline |
| `s2` | existing A–S | original reproduction |
| `s2_fee` | A–S plus fee, same min width and legalization as S3 | matched baseline |
| `s3_alpha` | fee baseline + causal forecast | isolate alpha |
| `s3_loss` | fee baseline + corrected fill loss, no alpha | isolate toxicity |
| `s3` | both | incremental effect |
| `s3_guarded` | alpha and inventory-aware side gating + activity/volatility regime | deployable candidate |
| `s4` | corrected candidate objective with calibrated fill model | advanced candidate |
| `s4_joint` | optional joint-risk/cancel-cost correction | only after S4 verified |

Do not require S4 to win. If S3_guarded is robust and simpler, choose it. Keep original S2/S3/S4 as Phase 1 regression policies or preserve exact old commit for reproducibility. Implement a shared legalize/gate path; reference baseline fee and width identical except explicitly ablated terms. Constrain candidate sizes to one lot for Phase 2 unless all risk/utility/partial-fill models are upgraded together.

### 5.4 Defensive adaptation and inventory

Proposed interpretable guard (new heuristic, not a theorem): set normalized risk z=q/Q. Bound forecast α_hat to a fixed number of ticks using validation. Choose reservation shift `a*q + k_soft*sign(q)*max(0,|z|−z0)^2` (k_soft in ticks); ensure monotonic in q. Set base width `max(min_width/2, h_AS + fee + c_vol*sqrt(V*horizon))`, with coefficients in compatible units. Adding vol width on top of A–S is deliberate robustness heuristic; ablate to avoid double count. For each side compute expected signed edge after residual loss, fee, and marginal inventory risk. If edge below floor or toxicity high, withdraw risk-increasing side while retaining beneficial reduction where safe; never force quoting at hard limit to achieve uptime. Separate normal/volatile/low-confidence/endgame modes with hysteresis and minimum dwell time. Maintain explicit reasons and risk budget. Use validated thresholds, not arbitrary regime oracle.

Risk-matched tuning: choose risk and participation constraints before model selection, e.g. zero hard violations, uptime >=0.5 (previous local requirement), RMS inventory <=3 lots for Q=10 or within a predeclared relative band, max drawdown/tail budget based on validation not test. A numeric bound here is a proposal; report feasibility and sensitivity. Compare P&L conditional on similar inventory RMS, fees and uptime. Use fixed baseline parameters plus a fair tuning budget across models. If no model feasible, stop, report failure and revise training, not quietly relax test constraints. For final selection prioritize hard feasibility, then robust objective `mean(PnL) − λ_ES max(0,−ES_5%) − λ_q E[q²] − λ_turnover turnover` (penalty units explicitly ticks; coefficients chosen validation only), or Pareto frontier; do not reuse PnL itself as every metric. For bonus ranking if rules emphasize wins use validation expected win probability / score quantile as appropriate; official objective unknown.

### 5.5 Quantitative evidence to publish

Track `episodes.csv`, `summary.json`, `manifest.json`, `model_manifest.json`, `validation_grid.csv`, `by_regime.csv`, `calibration.csv`, `markouts.csv`, `head_to_head.csv`, `risk_audit.json`, `performance.json` per run. Compact evidence in `results/phase2/`; store large logs as separate artifacts. Include baseline, predeclared candidate and ablations, all regimes/seeds, number excluded and why, check execution counts, uncertainty and risk. Report:

- Mean/median/sd net terminal P&L, win fraction vs baseline, paired difference, 95% bootstrap CI, worst 5% mean plus number of tail episodes. At 150 episodes the reported ceil-based 5% tail includes 8 observations. The effective independent sample can be smaller when regimes share seeds. For 60 episodes tail size 3 is weak evidence. For fixed regimes resample independent seeds within regime only if independent; same seed reused across regimes may induce dependence: cluster by seed across regimes when appropriate. For seat swaps always cluster paired seat outcomes under one `(regime,seed)` unit. Predeclare resampling and report sensitivity to both approaches. If only few clusters, avoid overconfident CI.
- P&L attribution (execution edge, revaluation, fees, liquidation), per-side markout 1/5/10s net/gross and quantity-weighted, mark coverage, conditional loss; compare adverse markouts at similar fill counts or stratify by quote distance/age. Reduced adverse markouts with near-zero volume is not a successful result by itself.
- RMS/max inventory, near-limit time, worst-case reachable bound, credit, message counts, uptime/one-sided availability, fills, rejected orders, unliquidated lots, drawdown including t=0 and liquidation, reconciliation incidents and stale durations.
- Alpha error/correlation by regime and on-policy calibration; fill model Brier/log loss, reliability counts, fallback rate, realized edge by predicted score, and rejection/censor rates. Check distribution shift explicitly.
- Runtime p50/p95/p99/max decision latency, event throughput, peak memory, 1× and 10×, policy S3/S4, same environment and logging mode; separate core latency from adapter IO. No need for C++ unless a measured official deadline is missed. Profile via cProfile/tracemalloc; bound order history and event log streaming if memory is an issue. Preserve replay correctness; never evict idempotency state inside its valid retention horizon.

Recommended minimum new experiment: 24 training seeds, 16 validation, 30 final × five regimes if feasible. A smaller clearly documented split is acceptable if deadline tight. Run quick mode only for smoke; label results and never overwrite full evidence. Do not manufacture profits or confidence intervals. A safe strategy with null gain should be honestly reported; select best feasible baseline if necessary. Numerical pass criteria: no new invariant failures; reproducible paired outputs/digests, exact ledger reconciliation, correct label timing, no selection on test, valid finite metrics. Research success criteria (not promises): positive lower paired CI vs matched baseline and nonnegative incremental toxicity contribution or transparent null result plus demonstrable resilient risk control, with risk constraints satisfied. Prefer proof of safety over optimistic gain.

## 6. Bonus track — tournament implementation plan

### 6.1 Fix the existing mock before adding an official adapter

`evaluation/match.py` currently creates one Exchange latency cfg for both bots; `with_latency(cfg,cancel_ms=300)` changes *both* sides and the reported label says tight opponent delayed. Implement per-subscriber latency and per-LocalBot outbound latency (either explicit `BotSpec.latency` or adapter override), with market background unchanged; test recorded submit/cancel/ack times for each seat. Use both ours-fast/opp-slow and vice versa; include equal latency control. Existing scenario delay (thin 800ms) also applies both; label correctly. Preserve fair seat swaps: same paired exogenous path, swap queue priority and seats, record latency identity tied to bot not seat. For head-to-head uncertainty, average both seat scores within each independent (regime,seed), bootstrap clusters; publish individual W/T/L and paired win percentage separately. README W/T/L 24 corresponds to 4 seeds ×3×2, not claimed 12 seeds. Require count assertion. Use the exact local score for W/T/L with a versioned tie rule. The current mock counts absolute differences below 0.5 ticks as ties. Freeze whether the next local score retains that tolerance or uses exact equality in subticks, and document it. Test a zero difference and both sides of the boundary. Report hard and gate violations for each bot, not just combined; match exit nonzero for own hard failure. Include S4 with actual serialized model, not implicit fallback, and explicitly test S3 vs S4 vs guarded policy; don't assume solo winner is competitive winner.

### 6.2 Tournament readiness before official protocol

| Module | Existing | Phase 2 |
|---|---|---|
| `adapters/contract.py` | capabilities | validate unsupported combinations, score/version, clock guarantees |
| `adapters/tournament_mock.py` | stream + batch | replay same event schedule incl gaps, missing depth, private report mismatch |
| `adapters/local.py` | local transport | per-bot latency, bounded retries, rate accounting |
| `adapters/official.py` | intentionally blocked | keep placeholder until organizer contract |
| `evaluation/match.py` | head-to-head | explicit model, fresh split, seat cluster, opponent latency |
| `evaluation/scoring.py` | local score | independent official scorer only on published rules |

Add a versioned `StrategyBundle` model JSON containing policy ID/version, normalized instrument units, config and fill model hashes, alpha coefficients, selected parameters, training split hash, validation criteria, allowed capabilities, required inputs. Loader validates schema and finite values; same bundle for mock/normal demo where specified. Do not rely on hidden local `runs/` or network. Create `configs/deploy.toml` only after selection on validation, `make tournament-mock BUNDLE=...` with explicit path, verify deterministic replay and mock score. If model missing/invalid fail closed or select explicitly documented safe inventory-only fallback, never label S3 as S4. Add test for a valid model actually invoking S4 scorer, not fallback on every decision. Track fallback reason distributions and quote action rate. Include a basic runbook: startup validation, session ID, clock/sequence check, inventory reconciliation, no new quotes during gap, shutdown cancel/drain according to actual venue. No real-world exchange connections.

### 6.3 Official adapter (blocked — highest priority once received)

Ask organizer for market type, instrument ticks/lots and units, order lifecycle and post-only semantics, execution IDs, sequence/watermark/snapshot/heartbeat rules, request idempotency, cancellation guarantees, SDK and allowed language, deadline and rate/margin limits, score/fees/rebates, final liquidation and session reset, packaging, permitted parameter changes/freeze. Confirm if CLOB, turn-based, auction or RFQ. Do not infer from bonus description. Only adapt to supplied official interface. In `docs/PROTOCOL.md`, map each published event and field to internal types; describe unavailable signals/capability degradation. In CLOB use price-time only if specified; in RFQ replace queue P(fill) by acceptance probability, reserve firm quote through expiry, no invented market depth. In synchronous mode maintain exact action/turn IDs; no assumptions about asynchronous reports. Build contract tests from official examples and score at least one official scored fixture before trust. Use sandbox only. Check deadlines, payload, unit roundtrip, no crossed quotes unless permitted, rate limits, position/credit, deterministic startup and stop; validate terminal treatment. Strategy selection may change based on official rules, then repeat validation and fresh holdout before freeze. If official rules remain absent, submit complete local system and explicitly state that live compatibility is not established. No fake leaderboard claims.

## 7. Proposed repo evolution (incremental, not rewrite)

```text
Adversarial-Market-Making-Agent/
├── PHASE_2.md                        # this local handoff (optional tracked)
├── README.md / SUBMISSION.md         # final public docs, <=800 word report
├── configs/
│   ├── demo.toml / research.toml / tournament-mock.toml
│   ├── research-phase2.toml           # new split and parameters
│   └── deploy.toml                    # only after selection
├── docs/
│   ├── decisions.md / ai-audit.md / tournament.md
│   ├── MATH.md                        # actual implemented derivations/units
│   ├── PROTOCOL.md                    # official when known, local clearly labeled
│   └── PHASE_2_REPORT.md              # issues and measured evidence
├── src/aegismm/
│   ├── agent/
│   │   ├── engine.py / orders.py / ledger.py / risk.py
│   │   ├── features.py / fillmodel.py / policies.py
│   │   └── bundle.py                  # optional typed model artifact loader
│   ├── sim/
│   │   ├── book.py / exchange.py / kernel.py
│   │   └── scenarios.py / participants.py
│   ├── adapters/                      # same contract, local/mock/official
│   ├── evaluation/
│   │   ├── runner.py / research.py / metrics.py / match.py
│   │   ├── scoring.py / replay.py / bench.py
│   │   └── evidence.py                # optional manifests/validation metrics
│   └── cli.py / config.py / domain.py
├── tests/
│   ├── existing tests (retain)
│   ├── test_credit.py
│   ├── test_recovery.py
│   ├── test_reference_matcher.py
│   ├── test_feature_timing.py
│   ├── test_fill_exposure.py
│   ├── test_research_gates.py
│   └── test_tournament_bundle.py
├── results/phase2/                    # compact measured evidence, no large logs
├── Dockerfile / uv.lock / Makefile / pyproject.toml
└── .github/workflows/ci.yml
```

Names are suggestions; use existing modules where clean. Avoid redundant modules for a few functions. Do not track credentials, private official SDK, or large logs unless allowed. Keep code changes small and reviewed.

## 8. Phase 2 implementation sequence and acceptance tests

| Stage | Priority | Work | Exit gate |
|---|---|---|---|
| 2A | P0 | snapshot baseline and reproduce the P0 correctness fixtures | defects reproduced or explicitly not reproducible, tests fail for intended reason |
| 2B | P0 | fix order and report integrity, credit, matcher, recovery, freshness and terminal scoring | all tests green, differential matcher, zero hard violations under fault suite |
| 2C | P0 | fail-closed research, bundle, CI, reproducibility | clean timed run, explicit invariant execution, no infeasible selection |
| 2D | P1 | aligned alpha/loss labels and exposure model | causal timing tests, correct censor handling, calibration report |
| 2E | P1 | matched ablation, guarded S3, feasible S4 | risk-adjusted validation and frozen candidate, model artifact |
| 2F | P1 | independent stress and final holdout | complete paired metrics/uncertainty, no fabricated gains |
| 2G | P1 | competitive mock, per-seat latency and clustering | valid explicit bundle, match counts, no own hard violations |
| 2H | P0 when available | official contract/sandbox | exact rules, protocol and scoring fixtures, permitted entrypoint |
| 2I | P0 | final docs, technical defense, freeze | ≤800 words, actual final SHA and CI evidence |

If time is very limited: 2A–C plus 2D timing and the corrected matched baseline before additional optimization. Reproduce existing research then fresh holdout of selected strategy. Treat 2H as blocked until organizer response. Time spent on optional neural nets, RL or dashboard is low value. Aim to preserve the solid BondForge fallback; only one Yubi project is submitted.

### 8.1 Minimal test matrix (expand as needed)

| Test | Expected behavior |
|---|---|
| Old bid 120, new bid 100, tight credit | reject or clip new bid, account all fees |
| Cancel ACK cum=1 before fill | reservation stays until accounting catches up |
| Last private ACK lost with no next event | timeout triggers pause/reconciliation |
| Lost rejection, snapshot lacks order | no indefinite unsafe guessing; explicit authoritative status |
| Stale snapshot arrives after new one | no rollback, ignore or fail closed |
| Delayed old book newly received | not fresh |
| Duplicate public trade | no second feature contribution |
| Same-owner taker crosses after other fill | atomic consistent ledger and defined STP |
| Duplicate IOC ID | no second execution |
| Invalid side, bool qty, NaN cfg, zero heartbeat | typed rejection, no hang |
| Pending sells at end with q=1 | no new order causing reachable short |
| Rate limit at burst + emergency | documented strict budget or explicit exception accounting |
| All validation candidates infeasible | fail, no deployment artifact |
| Research checks disabled | evidence marked NOT_RUN, cannot pass release gate |
| Conflicting execution ID or overfill | preserve ledger and reservations, pause and reconcile |
| Unknown replay row or extra row after terminal | reject artifact |
| Fill before first valid mark | two ticks reconciled in the 2@99 → 100 fixture |
| Book becomes one-sided at the horizon | invalid mark recorded and label censored or terminal stress rule applied |
| Nonzero initial cash, no fills | terminal P&L is zero |
| Outstanding order at cutoff | report unresolved state before sweep and audit already-generated reports through bounded drain |
| Trade ts after book ts but delivered earlier | no retrospective forecast misalignment |
| Fill reported after label grace | unknown/censored until authoritative closure |
| Rejected fresh order | no fabricated accepted exposure |
| S4 candidate out of price bounds / size>1 | reject or legalize, no scoring false quantity |
| S4 model missing | explicit error/fallback, never mislabel |
| Both sides fill | joint inventory penalty analytical check |
| Seat latency swap | only intended opponent latency changes |
| Quick then full research | distinct artifact directories, explicit manifests |
| Full default run clean Docker | offline runtime, timed <180s on documented env |

### 8.2 Proposed commands and release gates

Existing commands (confirmed Makefile): `make run`, `make verify`, `make research`, `make tournament-mock`, `make bench`. Existing CLI uses global flags before subcommand; `PYTHONPATH=src uv run --frozen python -m aegismm --config configs/research.toml research --quick`. Add flags/targets only after implementing them and update README. Proposed full Phase 2 run: `make verify`; `make research-phase2`; `make tournament-mock BUNDLE=<validated path>`; `make bench`; `make docker-smoke` (new). Record stdout, exit status, runtime, manifest and test counts. Ensure one-command default remains small and network-independent at runtime. A passing exit code must not mean skipped tests. Run replay against exact manifest config, not a different default. Do not use shell wildcards selecting stale runs.

Release checklist: all P0 issues fixed or explicitly blocked with safe behavior; invariant checks executed in actual research, no hard breach; valid official adapter only when rules available; no stale claims; raw evidence traceable; risk and alpha ablations honest; test split genuinely fresh; candidate identity and versioned bundle; Docker and pinned deps; report within 800 words; AI audit actual; technical defense rehearsed; SHA confirmed/frozen externally. Run from a clean checkout (not just dev environment). Keep test and model hashes, report clean/dirty state. Do not alter committed report to contain its own literal SHA without coordinator-approved convention.

## 9. Technical defense — prepare these answers

1. Derive reservation price from exponential utility and Brownian mid; why q>0 lowers it.
2. Derive full/half spread and gamma→0 limit. What assumptions break in an adversarial book?
3. Why V uses ticks²/s and elapsed time, not event counts? What happens when data stale?
4. Derive weighted midpoint and OFI signs. Why isn't weighted midpoint the full microprice?
5. Why does contemporaneous OFI price impact not prove future prediction?
6. Why idle-observer alpha fails to establish on-policy generalization? What is causal timestamp alignment?
7. Derive buy/sell signed markout and residual loss; explain null incremental result honestly.
8. Derive marginal inventory penalty and joint fill cross-term; why size one matters.
9. Difference between acceptance, exposure, fill probability and censoring; derive exponential arrival relation.
10. Prove worst-case position interval; show invariance after a buy fill (q increases, U_b decreases).
11. Derive credit reservation with heterogeneous prices and fees; why old gate was wrong.
12. Explain cancel ACK before fill, gap detection, authoritative snapshot, duplicate idempotency.
13. Explain why a dropped last private event requires timeout/watermark and what safe fallback is.
14. Demonstrate no look-ahead by future mutation; distinguish evaluation truth from policy input.
15. Reconcile exact cash/inventory and fees; derive P&L attribution and terminal score.
16. Explain why S4 raw P&L isn't risk-adjusted, and why uptime/RMS inventory matter.
17. Explain matched baseline, fee confound and ablations; why old test seeds are retired.
18. Explain bootstrap pairing, cluster dependence from seat swap and noisy tail statistic.
19. Explain mock vs official rules, per-bot latency, conditional adaptation to RFQ or turn game.
20. Explain bottlenecks (event heap, JSON hashing, retained state), and 10× scaling plan.
21. Demonstrate one genuine AI error and regression, not generic audit claims.
22. Live modification: implement a new quote guard, change hard limit and prove behavior with pending fills; explain code without AI.

## 10. Mathematical and technical references

These sources motivate the models; the repository's heuristic extensions and empirical performance are not claims of these papers. Link formulas to code and tests in `docs/MATH.md`.

- [R1] Avellaneda & Stoikov (2008), *High-frequency trading in a limit order book*, Quantitative Finance 8(3), 217–224. https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf — exponential utility, reservation price and spread approximation. DOI 10.1080/14697680701381228.
- [R2] Cont, Kukanov & Stoikov (2014), *The Price Impact of Order Book Events*, Journal of Financial Econometrics 12(1), 47–88. https://arxiv.org/abs/1011.6402 — OFI definition and empirical price impact; not automatic forecast.
- [R3] Stoikov (2018), *The micro-price: a high-frequency estimator of future prices*. https://doi.org/10.1080/14697688.2018.1489139 — micro-price vs simple weighted midpoint.
- [R4] Lehalle & Mounjid (2017), *Limit Order Strategic Placement with Adverse Selection Risk and the Role of Latency*. https://arxiv.org/abs/1610.00261 — latency and liquidity imbalance/selection.
- [R5] Guéant, Lehalle & Fernandez-Tapia (2013), *Dealing with the Inventory Risk: A Solution to the Market Making Problem*. https://arxiv.org/abs/1105.3115 — finite inventory-constrained stochastic control; optional, not implemented.
- [R6] Byrd, Hybinette & Balch, *ABIDES: Towards High-Fidelity Market Simulation*. https://arxiv.org/abs/1904.12066 — discrete-event agent-based simulation motivation, no dependency required.
- [R7] Original plan §16 has additional research references; retain attributions. Ridge, quadratic penalty, reservation proof, bootstrap procedure and P&L decomposition in this file are elementary derivations or proposed engineering rules; do not describe them as new published results. Recheck exact paper assumptions before implementing advanced models.

Source anchors (all under reviewed commit, not moving main): [policies](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/e37447cd207331681e3b2d22155f18eadb117536/src/aegismm/agent/policies.py), [features](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/e37447cd207331681e3b2d22155f18eadb117536/src/aegismm/agent/features.py), [risk](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/e37447cd207331681e3b2d22155f18eadb117536/src/aegismm/agent/risk.py), [engine](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/e37447cd207331681e3b2d22155f18eadb117536/src/aegismm/agent/engine.py), [research](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/e37447cd207331681e3b2d22155f18eadb117536/src/aegismm/evaluation/research.py), [match](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/e37447cd207331681e3b2d22155f18eadb117536/src/aegismm/evaluation/match.py), [README](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/e37447cd207331681e3b2d22155f18eadb117536/README.md), [tournament runbook](https://github.com/Alphanj6770/Adversarial-Market-Making-Agent/blob/e37447cd207331681e3b2d22155f18eadb117536/docs/tournament.md). Additional files named in issue descriptions exist in reviewed tree.

## 11. Required implementation report

Write `docs/PHASE_2_REPORT.md`: reviewed baseline SHA, new SHA, each issue ID and status FIXED/DEFERRED/BLOCKED/NOT_REPRODUCED with test name, reproduction, actual output and changed files; list preserved tests, new count, cold timing, run IDs, risk violations and check counts, old regression vs fresh holdout, validation choice, model hash, explicit research failures, observed AI defects, official integration status, remaining limitations and updated rubric. Do not report a target as measured. Attach compact artifacts with commands. Candidate owns final submission metadata/freeze. Stop optional work if mandatory gates fail.
