# Project 3 — AegisMM: Adversarial Adaptive Market-Making Agent

**Codex implementation specification | Yubi Engineering Campus Challenge | Problem 3**

**Candidate:** Nigam Jee, IIT Delhi (confirm roll identifier before submission)  
**Status:** design and acceptance criteria, not an implemented system or measured trading result.  
**Design objective:** build a small, correct, competitive market maker whose strategy is portable across a deterministic local exchange and the official tournament environment once its contract is available.

## 0. Instructions to Codex (read first)

Implement this plan incrementally, not as a single generated code dump. Start with the exchange, accounting and risk invariants; do not tune a strategy on an invalid simulator. Keep the default implementation in Python. No LLM in the trading loop, no network dependencies in the offline demo, no unnecessary Kafka/Kubernetes, and no RL before the analytical baseline works. Write tests before or alongside each module. Commit only verified milestones. If implementation constraints conflict with this document, record the decision and justification in `docs/DECISIONS.md` and amend tests. Never invent measurements, official tournament interfaces, or an AI bug for the audit. All numerical defaults below are local hypotheses, not Yubi rules. Use the cited literature as mathematical reference, not as evidence that the proposed extensions are profitable.

## 1. Official challenge and deliverables

The supplied `IIT Delhi_Yubi Assignment.pdf`, pp. 1–4, defines Problem 3 as an automated market-making agent with profitable quoting strategies resilient to adverse selection and toxic order flow. Candidates choosing it automatically enter an open algorithmic trading tournament with a real-time leaderboard and a live head-to-head final. The document calls for selecting **one** of five problems, not submitting multiple solutions.

| Official requirement | Implementation response |
|---|---|
| README with architecture and run command | `make run` executes offline sample end-to-end; `make verify` runs correctness checks |
| End-to-end build and execution within 3 minutes | Small pinned dependency set; measure a fresh build plus demo, including dependency installation |
| Reproducibility | Python version, complete dependency lock, container digest, seeds, scenario configs, result manifests |
| Automated invariant verification | Unit, property, integration, adversarial, replay and adapter contract tests |
| Out-of-sample / dynamic evaluation | Held-out regimes and opponents, configurable parameters, no hardcoded challenge answers |
| `SUBMISSION.md`, max 800 words | Eight required headings, actual metrics and AI audit |
| Frozen commit SHA, accessible repository | External submission includes exact final SHA, name, roll, problem ID, URL; no post-cutoff pushes |
| Deadline Sunday, 5 PM IST | PDF does not specify calendar date; if this is the coming Sunday, 13 Dec 2026, verify with coordinator |

Official weights: correctness/invariants 35%; software engineering 25%; performance/quantitative depth 20%; technical defense 20%. Tournament weighting relative to selection is **not stated**.

### 1.1 Two deliverables, one shared strategy

1. **Normal assessment:** complete standalone simulated exchange, agent, adversarial scenarios, benchmark and documented invariants. Runnable with no tournament access.
2. **Bonus tournament:** package the same agent behind an official adapter, with robust lifecycle handling, resource limits, validation harness, configurable scoring objective and tested fallback. Do not assume the tournament accepts Docker, Python, REST, WebSocket, or any particular method signature until the rules arrive.

### 1.2 Unknowns / ask campus coordinator immediately

- Is the market a continuous limit order book (CLOB), RFQ/dealer market, auction, or discrete synchronous game? Single or multiple assets? Asset units, tick sizes, lots, price bounds?
- Where is the official SDK, protocol, sample bot, sandbox and registration page? What language/runtime and packaging are permitted?
- Market data fields: L1/L2/L3, trades, aggressor side, timestamps, sequence IDs, own orders, account snapshots, opponent visibility?
- Execution: price-time or pro-rata? Partial fills? Cancel/replace semantics? Post-only, IOC, market orders, self-trade prevention? Does an action replace all quotes atomically?
- Position/cash/gross notional limits, leverage/shorting, fees/rebates, starting cash/inventory, min quote size, message caps, time budget and network latency?
- Tournament score: marked or realized P&L, terminal liquidation, inventory/drawdown penalties, quoting uptime, violations, tie breakers? Are parameters/code changes permitted after submission freeze? What is final-round duration and reset policy?
- Is external data permitted? Is the evaluation environment offline? What must be submitted for the bonus round and when?

Until answered, document these as unknown, not guessed facts. Local exchange defaults are clearly distinct. If RFQ, use the dealer adapter (§11.8), not a fictional order book.

## 2. Scope and differentiation

The project's central claim to test: **inventory-aware, side-specific adverse-selection controls improve net risk-adjusted market-making performance over fair baselines while independently enforcing position limits.** Profit cannot be guaranteed in arbitrary markets. A strategy may rationally decline to quote during unprofitable conditions, subject to official participation requirements.

| Priority | Deliverable |
|---|---|
| P0 | Deterministic price-time exchange and accounting; asynchronous lifecycle; fixed spread + inventory baseline; simple toxicity-aware adaptive strategy; hard risk guard; adversarial simulation; out-of-sample report; one-command run; adapter contract and tournament mock |
| P1 | Avellaneda–Stoikov (A–S) reference; weighted mid, OFI, volatility and delayed markouts; parameter search; robust stress and ablation studies; official adapter when supplied |
| P2 | Fill-intensity calibration, side-specific candidate quote optimization, historical data replay, richer competitors, optional multi-asset or RFQ models, local dashboard |
| P3 | Full GLFT HJB solver, RL, neural models, C++/Rust rewrite, distributed exchange; only after evidence of need |

Choose small transparent modules over a sprawling simulator. The default is a single instrument, integer tick/lot accounting, event-driven simulation, and one writer per state machine. Optional features must not block P0. For the actual tournament, official adapter compatibility becomes P0 once the protocol is known.

## 3. Architecture and data flow

```mermaid
flowchart TD
  G[Regime generator + participant agents] --> E[Deterministic exchange + event scheduler]
  E --> M[Market data adapter]
  E --> F[Execution reports]
  M --> S[Public market state]
  F --> O[Order manager + ledger]
  S --> X[Online feature engine]
  X --> Q[Quote policy]
  O --> Q
  Q --> R[Independent risk gate]
  O --> R
  R --> A[Execution adapter]
  A --> E
  E --> B[Audit / benchmark collector]
  O --> B
  Q --> B
  R --> B
```

For tournament, substitute `OfficialAdapter` for the simulator adapter; the official venue supplies events and owns matching. No hidden simulator state may enter the policy. Keep latent fundamental value, adversary type, future events and official score out of `MarketView` unless explicitly public in actual rules. Exchange accounting and agent accounting are separate so delayed delivery is real. Never fill an agent's order merely because a market price touches its quote.

### 3.1 Repository tree

```text
yubi-market-making/
├── README.md
├── SUBMISSION.md                     # <=800 words, final report
├── PLAN.md                           # this specification
├── AI_AUDIT.md                       # real generated bugs and fixes
├── LICENSE                          # choose own code license
├── THIRD_PARTY_NOTICES.md
├── Dockerfile                       # pinned base image digest
├── .dockerignore
├── .gitignore
├── Makefile
├── pyproject.toml
├── uv.lock                          # or fully hashed requirements lock
├── .github/workflows/ci.yml
├── configs/
│   ├── demo.toml
│   ├── training.toml
│   ├── validation.toml
│   ├── heldout.toml
│   ├── strategies/{fixed,inventory,as,adaptive}.toml
│   ├── scenarios/{normal,trend,shock,toxic,thin,competition}.toml
│   └── tournament.example.toml       # explicitly NOT official defaults
├── src/aegismm/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── config.py
│   ├── domain/
│   │   ├── types.py                 # frozen types/enums
│   │   ├── events.py
│   │   └── units.py                 # ticks/lots/cash conversion
│   ├── exchange/
│   │   ├── book.py                  # price levels, FIFO, order index
│   │   ├── matching.py
│   │   ├── venue.py                 # exchange validation and lifecycle
│   │   └── fees.py
│   ├── simulation/
│   │   ├── scheduler.py             # heap event queue
│   │   ├── runner.py
│   │   ├── fundamentals.py
│   │   ├── regimes.py
│   │   ├── latency.py
│   │   └── participants.py          # noise, value, momentum, competitor
│   ├── execution/
│   │   ├── protocol.py              # internal venue boundary
│   │   ├── sim_adapter.py
│   │   ├── order_manager.py
│   │   └── reconciliation.py
│   ├── state/
│   │   ├── market.py
│   │   ├── ledger.py
│   │   └── portfolio.py
│   ├── signals/
│   │   ├── volatility.py
│   │   ├── imbalance.py
│   │   ├── ofi.py
│   │   ├── markouts.py
│   │   └── features.py
│   ├── strategies/
│   │   ├── base.py
│   │   ├── fixed.py
│   │   ├── inventory.py
│   │   ├── avellaneda.py
│   │   ├── adaptive.py
│   │   ├── optimizer.py             # optional candidate quote search
│   │   └── factory.py
│   ├── risk/
│   │   ├── limits.py
│   │   ├── gate.py
│   │   ├── circuit_breaker.py
│   │   └── sizing.py
│   ├── analytics/
│   │   ├── pnl.py
│   │   ├── metrics.py
│   │   ├── attribution.py
│   │   └── reporting.py
│   ├── experiments/
│   │   ├── seeds.py
│   │   ├── evaluate.py
│   │   ├── tune.py
│   │   └── ablation.py
│   └── tournament/
│       ├── adapter.py               # mock or verified official API only
│       ├── mock_venue.py
│       ├── runner.py
│       ├── capabilities.py
│       └── packaging.py
├── tests/
│   ├── unit/{test_book,test_matching,test_ledger,test_signals,test_strategy}.py
│   ├── property/{test_conservation,test_risk,test_determinism}.py
│   ├── integration/{test_roundtrip,test_latency,test_reconciliation}.py
│   ├── adversarial/{test_toxic,test_shocks,test_faults}.py
│   ├── tournament/{test_adapter_contract,test_mock_venue}.py
│   └── fixtures/
├── benchmarks/{bench_matching,bench_policy,bench_end_to_end}.py
├── data/
│   ├── README.md
│   ├── fixtures/                    # small synthetic/permitted fixtures
│   └── raw/                         # gitignored, optional market replay
├── results/                         # generated runs, selected measured summaries
└── docs/
    ├── ARCHITECTURE.md
    ├── MATH.md
    ├── DECISIONS.md
    ├── PROTOCOL.md
    ├── INVARIANTS.md
    ├── TOURNAMENT.md
    ├── BENCHMARKS.md
    └── DEFENSE.md
```

Brace notation above abbreviates multiple files. Avoid empty modules solely to match this tree: combine small related components where sensible and document deviations.

### 3.2 Stack

Python 3.12 (pin exact supported patch), standard library `dataclasses`, `enum`, `heapq`, `collections`, `math`, `json`, `tomllib`, `argparse`, `logging`; NumPy for experiments, SciPy optional for calibration, pytest and Hypothesis for tests. Matplotlib optional for offline plots; prefer CSV/JSON and simple generated HTML to a web framework. Use a resolver to produce a full lock, not invented version pins. Build from a digest-pinned slim Python image. Verify native wheels on evaluator architecture. Avoid pandas in hot loop. Add profiling before JIT or compiled rewrites. Separate dev dependencies from minimal runtime.

## 4. Market-making mathematics and units

All formulas in this document use price in currency per unit and quantity in asset units unless otherwise specified. Internally prices and quantities are integer ticks/lots. Let tick size be $\pi$, lot size $L$, price tick index $p$, quantity lots $n$. Trade monetary value is $p\pi nL$. Choose an exact integer cash quantum that represents price × lot × fees, or use `Decimal` for accounting; never repeatedly round fractional fees without a documented venue rule. Strategy floats are allowed, exchange/ledger floats are not. For A–S use unit-lot quantities and prices per lot or convert consistently; do not use $q$ in lots with price per asset and unconverted risk parameters. Time is integer nanoseconds or microseconds internally; use seconds for vol and intensity. Synthetic prices are in generic currency; Yubi has not specified INR or USD.

### 4.1 Order book and inventory

Best bid $b_t$, best ask $a_t$, valid $b_t<a_t$; midpoint and spread:

$$m_t=(a_t+b_t)/2,\qquad s_t=a_t-b_t.$$

A market maker posts a buy quote below its valuation and sell quote above it. Buying one lot at 99 and selling at 101 earns 2 price units gross; costs and inventory changes may eliminate this. Reference book should exclude own quotes when observable (avoid self-referential signals); if only consolidated data exists, subtract own confirmed displayed quantity where safe or flag degraded input rather than fabricate depth.

For a maker fill of signed quantity $z$ (positive buy, negative sell), execution price $p$, fee $f$ (negative for rebate):

$$q'=q+z,\qquad C'=C-zp-f,\qquad W=C+qm.$$

Net session P&L is $W_T-W_0$ with fees already in cash. Report terminal mark-to-market and executable liquidation value separately; if liquidation is mandated, walk book depth and apply taker costs. If depth is insufficient, report residual position and a conservative stress valuation, not a fictional fill. Drawdown on equity $W$ is $\max_{u\le t} W_u-W_t$. With fixed initial capital $K>0$, return series at regular intervals $r_i=(W_i-W_{i-1})/K$ is a P&L-normalized return proxy; label accordingly. Do not call dollar P&L volatility an annualized investment return.

### 4.2 Risk-aware valuation: derive Avellaneda–Stoikov

Source [R1], §§2.1–2.4, equations (3), (6)–(8), and §3.2, equations (29)–(30). Assumptions: arithmetic Brownian midpoint $dS=\sigma dB$, constant volatility, one-unit fills, exponentially decreasing Poisson arrival intensities, CARA utility, finite horizon and terminal marking at midpoint. No explicit queue, latency, fees, informed trader or impact in the analytical baseline.

$$\max E_t[-\exp(-\gamma(C_T+q_TS_T))].$$

For fixed inventory and $\tau=T-t$,

$$E_t[-e^{-\gamma(C+q S_T)}]=-\exp[-\gamma(C+qS_t)+\tfrac12\gamma^2q^2\sigma^2\tau].$$

The certainty equivalent is $CE=C+qS-\frac{\gamma}{2}q^2\sigma^2\tau$. Compare CE before and after buying/selling one unit. The indifference bid and ask are

$$r_b=S-\gamma\sigma^2\tau(q+1/2),\quad r_a=S-\gamma\sigma^2\tau(q-1/2).$$

Their average is the reservation price

$$r=S-\gamma q\sigma^2\tau.$$

If long inventory, both quotes shift down; short inventory shifts them up. For order distance $\delta$ from midpoint, assume $\lambda(\delta)=A e^{-k\delta}$ with $A$ in fills/sec and $k$ in inverse price units. Probability of at least one arrival in $\Delta t$ is $1-e^{-\lambda\Delta t}$, not $\lambda\Delta t$ except as a small-step approximation. An approximate A–S full spread is

$$s^*=\gamma\sigma^2\tau+\frac{2}{\gamma}\log(1+\gamma/k).$$

Use half-width $h=s^*/2$ and quote $r-h,r+h$. Implement using `log1p(gamma/k)`; limit $\log(1+\gamma/k)/\gamma \to 1/k$ as gamma→0. Require positive $k$ and nonnegative volatility/horizon; use passive clipping, hard limits, tick rounding and fee floor as engineering extensions, not a theorem of optimality. A–S approximates an HJB solution, not a universal optimal strategy. It does not solve adverse selection. At terminal time inventory skew vanishes in the textbook formula, so use an explicit liquidation policy if required by game scoring.

For lot-sized fill $v$ in asset units, the marginal CE risk cost for a buy is $\gamma\sigma^2\tau(qv+v^2/2)$; for a sell replace $q$ by $-q$. Per-unit divide by $v$. This is a derivation from the quadratic CE, not a claim that the original one-unit spread formula remains exact for arbitrary lot sizes. More rigorous finite-inventory control: Guéant–Lehalle–Fernandez-Tapia [R2], Guéant [R3]. Implement GLFT only as optional extension.

**Hand check:** midpoint 100, unit lots, $q=5,\gamma=0.1,\sigma=0.2$ price units per square-root second, $\tau=10$ seconds, $k=2$: $r=99.8$, $h=0.02+\log(1.05)/0.1\approx0.50790$. Raw bid ≈99.29210, ask≈100.30790; long inventory shifts both down versus flat. These are illustrative inputs, not tuned values.

### 4.3 Estimate short-horizon volatility online

Sample midpoint at fixed clock interval $\Delta$ rather than treating irregular events as equally spaced. Let $d_i=m_i-m_{i-1}$. EWMA variance rate:

$$v_i=\rho v_{i-1}+(1-\rho)d_i^2/\Delta,\quad \sigma_i=\sqrt{v_i},\quad\rho=2^{-\Delta/H},$$

where $H$ is half-life in seconds. Units are price squared/sec. This is a proposed EWMA estimator with standard exponential weighting; it is not the A–S constant-volatility assumption. Use only available past observations. Warm up before adaptive quoting; clamp to configurable min/max, flag missing or stale quotes, and cap extreme changes by entering shock mode rather than pretending they did not occur. No annualization needed.

### 4.4 Queue imbalance and weighted midpoint

For best-quote quantities $B,A$:

$$I=(B-A)/(B+A),\quad m_w=(aB+bA)/(B+A)=m+(s/2)I.$$

When bid depth dominates, weighted midpoint moves toward ask. The algebra is a simple weighted-mid heuristic, **not** Stoikov's full multi-step micro-price estimator. Literature motivation: [R4] Gould & Bonart on one-tick direction; [R5] Stoikov on future mid-price estimation. Empty book or zero denominator => unavailable feature, never divide by zero. For multi-level imbalance optional weighted sum with documented decay, but only if venue supplies depth.

Example: $b=99,a=101,B=300,A=100$ gives $I=0.5,m_w=100.5$. Test equal depths, empty side, extreme imbalance and invariance to scaling both depths.

### 4.5 Order-flow imbalance (OFI)

Use Cont–Kukanov–Stoikov [R6], event contribution for L1 updates, with $P^b_n,Q^b_n,P^a_n,Q^a_n$ the new best prices and quantities:

$$e_n=\mathbf1_{P^b_n\ge P^b_{n-1}}Q^b_n-\mathbf1_{P^b_n\le P^b_{n-1}}Q^b_{n-1}-\mathbf1_{P^a_n\le P^a_{n-1}}Q^a_n+\mathbf1_{P^a_n\ge P^a_{n-1}}Q^a_{n-1}.$$

At unchanged prices this equals bid depth increase minus ask depth increase. Aggregate over a **past** window: $OFI_t=\sum e_n$. Normalize by mean displayed depth in that window plus epsilon, clip extreme values, and reset on gaps/snapshots. Distinguish this from signed trade volume. Cont et al. study contemporaneous price impact; using lagged OFI to predict future prices is a hypothesis to test, not a proven forecast.

### 4.6 Signed flow and toxicity

For a window of completed public trades with aggressor sign $u_i=+1$ for buyer initiated and $-1$ for seller initiated,

$$F_t=\frac{\sum_i u_i v_i}{\sum_i v_i+\epsilon}.$$

Positive flow can hurt a passive seller if it precedes upward price moves; negative flow can hurt a passive buyer. If aggressor sign absent, use a documented quote/tick rule with unknown class and uncertainty or disable the signal. Do not infer it from future data or treat every trade as known aggressor side. Absolute flow imbalance is not a calibrated probability of informed trading. Do not label it VPIN; VPIN uses volume buckets and has a disputed interpretation [R10, R11].

For own maker fill sign $d=+1$ buy and $-1$ sell, define post-fill markout per unit:

$$M_h=d(m_{t+h}-p_{fill}),\quad E_0=d(m_{t^-}-p_{fill}),\quad A_h=d(m_{t+h}-m_{t^-}),\quad M_h=E_0+A_h.$$

$E_0$ is execution edge, $A_h$ is subsequent signed price move. Negative $A_h$ is adverse revaluation; negative $M_h$ means spread capture did not cover it (before fees). Use non-self midpoint if reliable; note reference choice. Use fixed clock horizons e.g. 100ms, 1s, 5s if supported by event frequency. When a fill arrives, enqueue its due markout time. Do not update markout statistics until due time and a fresh observed midpoint are available; censor missing/stale observations and report coverage. In a delayed-feed game use timestamps that were actually observable. Markout is a diagnostic not a second P&L charge. Maintain per-side rolling mean or EWMA of adverse loss $\max(0,-A_h)$, with count and warm-up priors. Lehalle–Mounjid [R7] motivates imbalance/latency-aware adverse selection; the following composite is our own heuristic.

$$L_b=\max(0,-\widehat{\Delta m})+w_f\max(0,-F_t)\,\pi+w_m\overline{\max(0,-A_h)}_b,$$
$$L_a=\max(0,\widehat{\Delta m})+w_f\max(0,F_t)\,\pi+w_m\overline{\max(0,-A_h)}_a.$$

Units: currency per unit; $w_f,w_m$ dimensionless. These loss estimates are proxies, not independent expected losses; overlapping features may double-count risk. Ablate terms and clip. A directional fair-price shift plus side widening is intentional conservative adjustment; test whether both help. No information from latent adversary labels is used.

### 4.7 Causal alpha model (P1)

Simple prediction in price units:

$$\widehat{\Delta m}_{t,h}=\operatorname{clip}(\theta_1(m_w-m)+\theta_2\pi OFI_{norm}+\theta_3\pi F_t+\theta_4\Delta m_{past},-c_\alpha\pi,c_\alpha\pi).$$

Start with $\theta_1$ only, then add features with validation. Optional ridge fit using chronological training examples, $y_t=m_{t+h}-m_t$, standardize using training statistics only, purge samples whose label horizon crosses split boundaries, and keep weights frozen for test. Calibrate forecast on held-out data with MAE and directional accuracy against zero-change/weighted-mid baselines. Forecast quality is not equivalent to trading profitability because fills are selective. If inputs absent, set feature contribution to neutral and enter documented fallback; never fabricate values.

### 4.8 Strategy ladder (same risk guard for all)

- **S0 fixed:** symmetric $m\pm h_0$, constant size; hard risk gate still applies.
- **S1 inventory:** $r=m-\kappa_q(q/Q_{soft})\pi$, fixed width; $Q_{soft}>0$.
- **S2 A–S:** §4.2, calibrated/frozen or preset $k,\gamma$; fixed horizon and passive clipping.
- **S3 alpha:** S1 or S2 plus causal fair-price adjustment.
- **S4 toxicity:** S1 or S2 plus side-specific loss and volatility controls (alpha shift disabled in ablation, retain forecast only if documented as toxicity input; use separate flag for forecast loss term).
- **S5 Aegis:** combined inventory, alpha, volatility, asymmetric width, size and kill switches.
- **S6 optional:** candidate quote optimization (§4.11); keep S5 as reliable fallback.

Our practical P0/P1 policy (not a published closed-form result):

$$r=m+\widehat{\Delta m}-\operatorname{clip}(\kappa_q q/Q_{soft},-c_q,c_q)\pi,$$
$$h_\star=\max(h_{min}, h_0+c_v\sigma\sqrt{H_{risk}}+f_{rt}/2),$$
$$h_b=h_\star+c_L L_b,\qquad h_a=h_\star+c_L L_a,$$
$$b^{raw}=r-h_b,\qquad a^{raw}=r+h_a.$$

Here $H_{risk}$ is holding/refresh-risk horizon in seconds, $f_{rt}$ is a conservative nonnegative round-trip fee/slippage estimate per unit. No double counting if $h_0$ already includes fee floor; document selected convention. Quantize bid down, ask up; clamp to passive limit relative to opposite quote, apply price bands, recheck spread and own outstanding orders. When post-only is unsupported, handle potential crossing as explicit taker action or cancel rather than assume passive execution. For empty, locked, crossed, stale or gapped market state: no new risk-increasing order; cancel outstanding orders and await reconciliation. Do not quote fictitious prices. If both sides valid, ensure final bid tick < ask tick.

### 4.9 Sizes and hard inventory capacity

Let $B$ = sum of remaining quantities of all possibly live buy orders, $A$ similarly for sells, including pending submissions and cancels not confirmed. For inventory limits $q_{min},q_{max}$:

$$q+B\le q_{max},\qquad q-A\ge q_{min}.$$

These are worst-case conditions across arbitrary fills, even if no other orders fill. A buy fill changes $q\gets q+v,B\gets B-v$; the upper bound remains unchanged, lower bound improves. A sell fill has symmetric property. Cancel ack reduces reservation, not cancel request. New order consumes capacity atomically. This proof applies only to accurate initial state, known outstanding orders and venue honoring submitted sizes; after unknown external fills/disconnect, halt until authoritative reconciliation.

Example: $q=70,q_{max}=100,B=20$ => at most 10 additional buys; cancel request for 20 does not restore capacity. Also reserve cash for pending buys and worst-case fees, including pending liquidation if any; short margin/gross limits are venue-specific. Use conservative cash reserve even if sell proceeds might arrive. Base sizes from inventory and toxicity:

$$v_b=v_0\operatorname{clip}(1-q/Q_{soft},0,1)\exp(-L_b/\ell),$$
$$v_a=v_0\operatorname{clip}(1+q/Q_{soft},0,1)\exp(-L_a/\ell).$$

This heuristic only shrinks risk-increasing size; reduce or increase risk-reducing size explicitly if permitted, then floor to lots and clip to available risk capacity. If below minimum lot, disable side. $\ell>0$ sets toxicity scale. Near limits, quote only reducing side, still respecting other outstanding orders. No negative or NaN quantities.

### 4.10 Event P&L attribution (derive and test)

Order events by actual processing sequence. For transition from mark $m$ to $m'$ with fill $z$ at $p$ and fee $f$ after the mark change:

$$\Delta W=q(m'-m)+z(m'-p)-f.$$

Sum across events: inventory revaluation + execution edge − fees. If fill precedes mark update, split events instead; the identity telescopes exactly. Test example: cash=10000, inventory=0, buy 2 at 99 with fee 0.1, mark=100 => cash 9801.9, inventory 2, equity 10001.9. Mark moves to 98 => equity 9997.9, inventory revaluation -4; initial +1.9 execution P&L. Sell 2 at 98 with fee 0.1 => final cash 9997.8, inventory 0. Sum=-2.2. Use exact cash quantum. Attribution sum must equal equity change; markouts do not add to attribution.

### 4.11 Optional candidate quote optimizer (tournament enhancement)

A–S assumes symmetric exponential arrival and does not model queue competition. Estimate side-specific fill probability for resting candidates at offset $\delta$, depth ahead $D$, time $h$: $\widehat{p}_s=1-\exp(-\widehat\lambda_s(\delta,D,features)h)$, a constant-hazard approximation. Calibrate via binned order exposure time and fill counts or Poisson regression with log exposure offset, separating partial fills, canceled/censored orders and side. Cancel selection is informative; estimates are not causal fill probabilities. Do not count an order with 10 partial fills as 10 independent order arrivals unless modeling unit fill intensity. Use per-lot fill probability or expected fill quantity with explicit semantics.

For a candidate one-lot buy/sell of size $v$, sign $d$, price $p$, expected post-fill fair mark $\hat m$, expected fee $f$, estimated adverse cost per unit $\ell_s$, compute marginal objective:

$$U(d,p,v)\approx \widehat p_s\left[dv(\hat m-p)-f-v\ell_s-\tfrac12\eta\sigma^2H((q+dv)^2-q^2)\right]-c_{msg}.$$

This is our single-fill, one-step heuristic inspired by the certainty-equivalent argument and [R2,R3], not a solved joint stochastic-control problem. When $\hat m$ already conditions on fills, avoid counting the same conditional loss in $\ell_s$. Evaluate a bounded tick grid (join, one-tick improve if allowed, 1–4 ticks behind, no quote); include current resting quote and retain queue value. Risk gate filters infeasible candidates; no quote is allowed. Optimizing sides independently ignores simultaneous fills; use combined capacity check, optionally pair candidates at bounded cost. A fill probability model must beat a constant baseline on calibration and improve held-out P&L before promotion. Keep simple fallback in hot path.

### 4.12 Putting the policy together (implementation pseudocode)

```python
def on_event(event):
    # Single owner of all mutable trading state.
    apply_event_once(event)  # reconcile fills and update observable book
    update_causal_features(event)  # mature markouts only when due
    if not state.is_reconciled or not market.is_fresh:
        request_safe_cancellations()
        return
    if risk.should_halt(state, market):
        enter_safe_mode()
        return
    desired = strategy.quote(market.view(), features.view(),
                             portfolio.view(), clock, capabilities)
    actions = order_manager.plan_changes(desired)  # preserve queue if possible
    for action in actions:
        approved = risk.validate_and_reserve(action, state)
        if approved is not None:
            adapter.send(approved)  # ambiguous failure => retain reservation
```

Cancellation and reconciliation must remain available when new quoting is blocked. Process critical events before computing a quote and do not use a previous inventory snapshot when validating the next action. Keep risk approval and reservation atomic. Unit-test the same event sequence through the simulation and tournament mock.

## 5. Domain contracts and exchange implementation

### 5.1 Data types

Use frozen dataclasses with validated constructors for transport events; mutable internal order records only inside exchange/order manager. IDs unique within session; sequence numbers scoped to stream. All timestamps integer, monotonic simulation clock. Define explicitly whether time is exchange occurrence or client receive time.

```python
from dataclasses import dataclass
from enum import Enum

class Side(Enum):
    BUY = 1
    SELL = -1

@dataclass(frozen=True, slots=True)
class Instrument:
    symbol: str
    tick_value_minor: int  # value of one tick for one lot in exact cash quanta
    lot_size: int          # underlying units per lot

@dataclass(frozen=True, slots=True)
class OrderRequest:
    client_id: str
    symbol: str
    side: Side
    price_ticks: int       # >0; or explicit market order variant
    quantity_lots: int     # >0
    tif: str               # GTC/IOC, only if supported
    post_only: bool

@dataclass(frozen=True, slots=True)
class Fill:
    execution_id: str
    client_id: str
    symbol: str
    side: Side
    price_ticks: int
    quantity_lots: int
    fee_minor: int
    exchange_ts: int
    exchange_seq: int

@dataclass(frozen=True, slots=True)
class Level:
    price_ticks: int
    quantity_lots: int

@dataclass(frozen=True, slots=True)
class MarketView:
    symbol: str
    bids: tuple[Level, ...]  # descending
    asks: tuple[Level, ...]  # ascending
    exchange_ts: int
    receive_ts: int
    sequence: int
```

Also define `OrderAck`, `Reject`, `CancelRequest`, `CancelAck`, `CancelReject`, `TradePrint`, `BookSnapshot`, `BookDelta`, `SessionStatus`, `Heartbeat`, `AccountSnapshot`, `TimerEvent`, `QuoteIntent`. Include session ID and event ID in transport envelope. Define `PortfolioView` with immutable inventory, cash, exposure, and reserved quantities. Strategy receives only market/features/portfolio/clock plus public rules; returns desired quotes, not raw exchange mutation. Use explicit optional fields for unavailable market depth and aggressor sign. Reject malformed numbers, booleans passed as integers, non-finite timestamps/features and inconsistent instrument units at boundary.

### 5.2 Order book data structures

Use price → FIFO ordered order IDs and an order ID → record index. Implement each side as dictionary of price levels plus heap for best price, lazy deletion for exhausted levels. `OrderedDict` per level allows O(1) cancellation and FIFO head access; optional deque plus tombstones, but compact when stale entries grow. For heap, push a price only when adding a newly active level, discard stale head entries; avoid duplicate active heap generations or compact when heap exceeds ~2× live levels. Maintain level volume incrementally. Initially, top N depth by sorting live prices is adequate; profile before replacing with sorted containers/tree. Use a slow reference book built from sorted lists for randomized differential tests.

| Operation | Expected implementation |
|---|---|
| Add resting order | O(1) within existing level, O(log P) new heap level |
| Best price | O(1) clean heap head, amortized heap cleanup |
| Cancel by ID | O(1) index lookup and level removal; lazy heap deletion |
| Match | O(number of filled orders + heap cleanup); never O(all resting orders) in hot path |
| Snapshot top N | initially O(P log P) if sorting all active prices; optimize only if measured |

### 5.3 Matching algorithm

Local venue uses continuous price-time priority, motivated by documented Nasdaq OUCH behavior [R8]; **not an assumption about Yubi**. Fill at resting order's price. A buy crosses ask when buy limit ≥ best ask; sell crosses bid when sell limit ≤ best bid. Same-price FIFO by acceptance sequence. Partial fill decrements both quantities and exact level volume. Post-only crossing => reject entire incoming order, no trade. IOC cancels unfilled residual; market order cannot rest. Self-trade prevention policy local default: cancel incoming residual when it would trade with same owner (prior fills with others remain); document official behavior separately. Replace = cancel-confirm-new, loses queue priority; no fictional atomicity. All checks before mutation; exchange emits one trade ID and one execution report per side. Maker/taker fees computed by venue config.

```python
# Pseudocode, not a replacement for unit tests.
def match(incoming):
    validate(incoming)
    if incoming.post_only and crosses(incoming, best_opposite()):
        return reject(incoming, 'POST_ONLY_CROSS')
    while incoming.remaining > 0 and crosses(incoming, best_opposite()):
        resting = best_opposite_fifo()
        if resting.owner == incoming.owner:
            cancel_residual(incoming, reason='SELF_TRADE_PREVENTION')
            return
        v = min(incoming.remaining, resting.remaining)
        execute_at_resting_price(incoming, resting, v)
        decrement_quantities_and_level_volume(incoming, resting, v)
        remove_if_filled(resting)
    if incoming.remaining > 0:
        if incoming.tif == 'GTC' and incoming.is_limit:
            rest(incoming)
        else:
            cancel_residual(incoming, reason='IOC_OR_MARKET')
```

Hand fixture: ask A=5 lots at 101, ask B=7 at 101 (later), ask C=8 at 102. Market buy 9 => fill A5, B4 at 101; B remains 3, C remains 8. Cancel B then market buy 10 => fill C8 at 102, residual canceled; no negative depth. Add case limit buy 100 vs ask 101 (rests). Add order at same tick after partial fill: remaining old order retains priority. Test conservation of asset quantity across accounts and cash including fee sink; exchange rejects disallowed balances/positions under chosen rules.

### 5.4 Order lifecycle and idempotency

States: `PENDING_NEW`, `LIVE`, `PARTIALLY_FILLED`, `PENDING_CANCEL`, terminal `FILLED`, `CANCELED`, `REJECTED`; `UNKNOWN` for ambiguity. Model cumulative filled quantity, remaining possible exposure, and confirmed terminal status independently (a partial fill while pending cancel must not switch back to plain LIVE and lose pending cancel). Pending new consumes risk capacity before sending. Fill may arrive before ack, after cancel request, or after cancel ack if network reorders. Deduplicate by session + execution ID, not by price/quantity. Same execution ID with changed payload => integrity fault; halt and reconcile. A reject cannot erase previously applied fills; handle conflicts. Never resubmit a timed-out new order under a different ID without resolving exposure. Cancel ack only frees quantity confirmed no longer executable; if report is cumulative, reconcile missing fills before releasing inventory capacity. Require authoritative snapshot with a sequence watermark; buffer newer events, discard snapshot-covered duplicates, apply newer events once. If protocol lacks ordering/snapshot guarantees, fail closed and require operator/session reset. No silent dropping execution events. Keep bounded memory only where safe: execution dedup set persists until session/venue watermark guarantees old IDs cannot recur.

Single-threaded state transitions serialize check-and-reserve-and-send. In asynchronous live transport, callbacks enqueue events; sole state owner updates ledger and order manager. If bounded queue fills, halt new quotes and request reconciliation rather than dropping fills. Persist event log for local replay; for live recovery use venue-supported durable order IDs and snapshots. A local journal is not authoritative when disconnected.

### 5.5 Protocol messages for local demo

JSON Lines input/output envelope (internal contract only, not official wire protocol):

```json
{"schema_version":1,"session":"demo-001","event_id":"evt-0001","seq":1,"type":"book_snapshot","exchange_ts_ns":0,"receive_ts_ns":2000000,"symbol":"SIM","bids":[[9999,25],[9998,30]],"asks":[[10001,25],[10002,30]]}
```

```json
{"schema_version":1,"session":"demo-001","action_id":"act-0001","type":"new_limit","client_id":"demo-001-1","symbol":"SIM","side":"BUY","price_ticks":9999,"qty_lots":2,"post_only":true,"tif":"GTC"}
```

Validation: reject unknown version and missing required keys; optional fields safely ignored only when documented. No credentials in logs. Same event log and config should replay identically; hash canonical event outputs excluding wall-clock timings. Define `VenueCapabilities` (order types, ticks/lots, fee formula, max orders, quote rate, bounds, clock, support for atomic replace, reconciliation) and validate config before session. Internal adapter boundary returns actions asynchronously rather than exposing an invented official endpoint.

## 6. Market simulator and adversarial design

### 6.1 Discrete-event kernel

Use heap entries `(time_ns, priority, insertion_seq, event)`; never compare arbitrary event payloads. Exchange, participant decision and agent receive events all distinct. Define tie ordering explicitly: e.g. exchange processing in submission-arrival order, data and execution delivery by scheduled timestamps and insertion sequence, timers after already scheduled deliveries at same time. Do not give candidate priority based on participant identity. Deterministic RNG via independent `numpy.random.SeedSequence` streams for latent market, noise, informed agents, competitors, latency, candidate; do not use Python randomized `hash()` for seeds. Pre-generate exogenous fundamentals and background wake-up schedules for paired comparisons, but match interactions endogenously. Same random seeds do not force identical books when the strategies differ.

Each event can schedule later events. No event can be inserted into the past; cap same-time work to prevent zero-delay loops. End session at configured T, stop submissions, drain outstanding acknowledgements according to modeled venue cutoff, apply terminal marking/liquidation rule, report unresolved orders explicitly. Simulated latency and wall-clock compute time are different: do not equate event clock with real runtime. Model configurable data, submit, cancel and fill-report delay, jitter and optional gaps. Use independent per-stream delay with sequence handling rather than impossible reorder semantics. Mark events and log receive timestamps. The offline demo may simplify delays, but fault suites must exercise delayed lifecycle.

### 6.2 Fundamental value model

Local hidden fundamental $F$ in price units, simple mean-reverting diffusion with jump component:

$$F_{i+1}=F_i+\kappa(\mu-F_i)\Delta+\nu\Delta+\sigma\sqrt{\Delta}\,Z_i+J_i,$$

$Z_i\sim N(0,1)$, jump occurrence Bernoulli with probability $1-e^{-\lambda_J\Delta}$ (or Poisson count if multiple jumps are modeled). For trend use nonzero drift $\nu$; normal use low mean-reversion and drift 0; shock changes volatility/jump magnitude. Choose step and parameters avoiding invalid prices; explicit positive floor if local model uses one, report boundary hits. This is a proposed stress generator, not empirical model fit. Order book midpoint emerges from actual matching/quotes, not forced equal to latent F. Background liquidity providers center quotes around noisy/current fundamental with realistic delays, orders are individually canceled/replaced; no magical recenter that deletes candidate orders. Candidate cannot access F. Avoid fake infinite liquidity: depth bounded, orders finite, no forced quote fills at midpoint.

### 6.3 Participant agents

| Agent | Behavior | Purpose |
|---|---|---|
| Noise taker | Poisson clock, random buy/sell, bounded geometric or lognormal rounded size | Benign flow baseline |
| Background liquidity provider | Passive bid/ask around noisy fundamental, random depth/offset, independent cancellation clock | Maintain finite depth |
| Informed value taker | Observes private noisy current F, buys if F−ask exceeds costs/threshold, sells if bid−F exceeds costs | Toxic selection without future leakage |
| Momentum taker | Uses lagged midpoint changes, thresholded taker flow | Directional regimes |
| Execution agent | Splits pre-sampled parent buy/sell into smaller orders over interval | Sustained directional pressure |
| Competing maker | Fixed, inventory-aware or adaptive maker, independent risk | Price and queue competition |
| Fast value taker | Same as informed but shorter market-data/submit delay | Stale-quote stress |

All participants have explicit local balances/position limits or documented unlimited background liquidity abstraction; for conservation prefer funded accounts with bounded inventory and fee sink. Noise takers consume actual best levels; limit submissions can improve/join/deepen book; cancellation picks only own active orders. Use randomization in behavior but keep seeded. No market manipulation tactics: test naturally adversarial flow and compliant competitors, not spoofing, wash trades, collusion or protocol exploitation. Test malformed events as reliability fault cases, not tournament strategies.

### 6.4 Scenario suite

| Scenario | Parameters to vary | Expected response (testable, not guaranteed profit) |
|---|---|---|
| Quiet / normal | Balanced flow, moderate volatility, depth | Active quoting; competitive execution edge |
| Bull / bear trend | Signed drift and directional orders | Inventory skew, reduce risky side |
| Volatility shock | abrupt higher sigma, jumps | Wider quotes and reduced sizes |
| Toxic flow | larger informed fraction, faster taker | Side-specific loss control, fewer negative markouts |
| Thin market | depth reduction, wider spread, sparse fills | Avoid overconfident fills; lower turnover |
| Competition | several makers, queue depth, tick compression | Respect queue priority and fees |
| Latency | delayed cancel/ack/fill, jitter | No oversubmission, conservative stale handling |
| Fee stress | zero, positive fees, rebates | Correct net P&L; avoid negative expected edge |
| Price jump / gap | sudden F and book repricing | Halt/reduce risk under configured thresholds |
| Market feed fault | missing sequence, duplicate events, stale/locked book | Cancel/reconcile; no new risk |
| Endgame | finite clock, residual inventory, limited depth | Graceful unwind with realistic execution |
| Mixed OOD | unseen combinations, stronger opponent | Report robustness, including losing runs |

Suggested illustrative starting parameters for local single-asset unit-lot simulation (not Yubi defaults): price 100, tick .01, 120s sessions, fundamental step 50ms, baseline volatility .03 price/sqrt(s), 20–100 background events/s, market taker rate 3–10/s, per-level depth 5–30 lots, quote size 1–3, max inventory ±30, soft limit 15, fees 0 or 1–2 ticks per fill unit as stress, feed/submit/cancel delay 1–20ms, quote refresh minimum 20–100ms. Scale these independently; ensure tick/vol/fees are economically meaningful. Configure normal, trend, shock, informed intensity and thin regimes separately. Do not tune the simulator to reward the final strategy. Report simulator limitations and stylized facts: spread distribution, depth, event rates, fill rates, price volatility, autocorrelation and adverse markouts. [R9] ABIDES motivates discrete-event multi-agent simulation; [R12] queue-reactive literature motivates state-dependent intensity (optional).

### 6.5 Simulator verification gates

- Market order that reaches a candidate only after consuming earlier queue orders; no fill on quote touch or snapshot movement alone.
- Full conservation for every trade and event; fees go to separate account.
- Book sorted, positive quantities, no crossed resting book after processing.
- Random operation sequence matches slow reference implementation exactly.
- Strategy cannot import or inspect simulator fundamentals via `MarketView`; test public-input invariance under different hidden state.
- Informed agent's private value is current, not future; candidate observations have realistic delay.
- Independent seeds reproduce same canonical log; opponent changes legitimately change outcomes.

## 7. Risk engine (independent of strategy)

### 7.1 Pre-trade gate sequence

1. Validate session state, instrument metadata, clock, market freshness and sequence continuity.
2. Validate order size, positive price, tick/lot conversion, price band, allowed order type, own crossing risk, max open orders.
3. Compute worst-case inventory and reserve cash/notional/short margin for all potentially live orders. Reject or shrink in deterministic lot increments.
4. Enforce rate budget (token bucket using monotonic time), quote refresh constraints, max outstanding requests. Keep capacity for cancellation if venue permits; obey official rate limits for all actions.
5. Check session drawdown, loss threshold, stale/missing market, reconciliation state, volatility shock and latency health. Block new risk-increasing orders; cancellations and controlled liquidation may have separate paths but cannot bypass exchange hard limits.
6. Reserve exposure before enqueueing action. Send or reconcile on ambiguous transport failure. Record reason, original request, approved quantity and state snapshot ID.

Never assume a kill switch limits realized losses to threshold; gaps, outstanding orders and latency can exceed it. Distinguish position invariant guaranteed within model assumptions from soft drawdown trigger. Circuit breaker enters `NORMAL`, `REDUCE_ONLY`, `HALT`, `RECONCILING`, `CLOSED`; require fresh market and consistent account plus configurable cooldown to return. Reduce-only means each potential fill cannot increase absolute exposure under all already-reserved fills; conservative implementation cancels other orders and waits before submitting bounded position-reducing order. Do not automatically resume after persistent reconciliation failures.

### 7.2 Quote refresh policy

Calculate desired quotes on relevant book/trade/fill/timer events, but submit only when desired tick or size changes enough, max quote age reached, or risk requires cancel. Keep same-price order to preserve queue priority. If cancel/replace is non-atomic, cancel old order and wait for ack before new order unless both orders safely fit risk and self-trade limits. Rate-limit cancellations and replacements per venue. For near-term adverse movement, cancel toxic side first when allowed; don't enter repeated cancel spam loop. Record quote lifetime, canceled-to-filled ratio, missed opportunities and rejects. At close, stop risk-increasing quotes with sufficient lead time and reconcile; if permitted, reduce inventory via bounded aggressive orders only if scoring benefits exceed cost, otherwise mark inventory according to rules.

### 7.3 Risk limits tests

Property generator creates arbitrary allowed order submissions, partial fills and cancellations, with duplicate/out-of-order reports. Assert worst-case limits after each accepted transition under valid sequence semantics. Exhaustively test small state space (q in -2..2, outstanding quantities 0..2) and all fill subsets. Test negative fees/rebates, exact cash conservation, large tick values and quantities, order ID collision, inconsistent snapshot. For official API data loss, assert no new orders until recovery; cannot claim mathematical guarantee when the venue state is unknown.

## 8. Experiments, tuning and performance evaluation

### 8.1 Fair comparison

Run all S0–S5 with same initial capital, risk caps, fee schedule, latency model, data availability, event budget and exogenous scenario stream. If S0 is risk-gated it is labeled fixed-spread-with-risk-gate. Compare inventory and toxicity changes independently. Include no-quote baseline (zero trades) to catch strategies that lose relative to inactivity; report activity and quote uptime so an inactive strategy is not presented as impressive. If official tournament requires uptime, incorporate that as a constraint only once known.

Use disjoint seed sets, e.g. train 0–39, validation 100–119, test 1000–1049 per regime. Predefine held-out regime combinations and config hashes before tuning. Use fewer seeds for demo (e.g. 3 × 4 scenarios × 3 strategies), more for `make research`. Do not reuse test performance to choose strategy, and if test-informed changes are made create a fresh untouched holdout and disclose. Time budget may require fewer episodes; report sample sizes and wide uncertainty honestly. Use paired seed comparisons but note market outcomes differ through agent interaction.

### 8.2 Objective

For episode P&L $P_j$, define proposed local selection score (all penalty terms currency):

$$J=\operatorname{mean}(P_j)-a\operatorname{sd}(P_j)-b\operatorname{ES}_{5\%}^{loss}-c\operatorname{mean}(D_j)-d\operatorname{mean}(|q_{T,j}|\pi L).$$

Here $D_j$ is max drawdown in currency, $ES^{loss}_{5\%}$ average of the worst 5% of episode losses, with loss $-P_j$ (use nonnegative tail penalty if desired and state definition). Coefficients dimensionless and chosen before test; terminal inventory penalty expressed in tick-notional currency scale, not a liquidation cost. Require zero modeled hard violations, nontrivial minimum trading participation if applicable. Also report unpenalized P&L and all metrics so selection is transparent. Optimize local score only; replace with exact official score after rules arrive, preserving risk filters. Avoid reward hacking, rule exploits or simulation artifacts.

### 8.3 Parameter search

Coarse grid or seeded random search first, ~20–50 candidates subject to budget. Search dimensionless parameters on training scenarios: inventory skew in ticks [1,2,4,8], half spread [1,2,3] ticks, vol multiplier [0,0.5,1], toxicity multiplier [0,0.5,1,2], alpha weight [0,0.25,0.5,1], base size [1,2,3], refresh threshold [1,2] ticks, holding horizon [0.1,0.5,1]s. Sample subsets rather than huge Cartesian product. Parameters and gamma/k should be scaled to units and meaningful economics. Select top 3–5 on training, validate stability across regimes, choose simplest competitive config, freeze config hash. No search over official hidden evaluation/test seeds. Never automatically switch models on leaderboard feedback unless rules permit and independent validation supports it.

### 8.4 Metrics with precise denominators

| Metric | Definition / report |
|---|---|
| Net P&L | final equity minus initial equity, net fees; mark and liquidation variants |
| Mean, median, std, quantiles | across independent episodes, report sample count |
| Win rate | fraction of episodes with P&L > 0 |
| Sharpe proxy | mean of fixed-clock normalized excess returns divided by sample std; no value when std=0 or insufficient observations |
| Session-level risk-adjusted score | mean episode P&L / std across comparable independent runs, clearly not annual Sharpe |
| Max drawdown | peak-to-trough equity decline, currency and % of initial capital |
| ES / CVaR | empirical mean of worst 5% losses, show tail sample size |
| Inventory risk | time-weighted mean abs(q), RMS(q), max abs(q), terminal q; include outstanding worst-case exposure |
| Execution edge / markout | quantity-weighted signed per-unit edge and adverse revaluation by side/horizon; report eligible/censored counts |
| Order fill rate | filled quantity / submitted accepted quantity (define replacement denominator); separate order-hit fraction |
| Quote uptime | time with valid bid/ask active / eligible session time, separate one/two-sided |
| Realized spread | signed maker execution edge against later mark, define factor if using twice markout |
| Fees / volume | actual fees, notional traded, maker/taker ratio, turnover |
| Risk | count violations, risk rejections by reason, reconciliation count, unknown state duration |
| Latency | p50/p95/p99 measured wall-clock per strategy decision and book event; modeled transport delay separately |
| Throughput | matching events/sec and end-to-end events/sec, peak memory, runtime |

Sharpe annualization requires defensible periodicity and dependence assumptions; see Lo [R13]. For this short synthetic game avoid annualizing. Compute paired differences of P&L on same seed/regime, bootstrap independent episode pairs (e.g. 2,000 resamples, fixed resample seed); percentile 95% CI. If regimes weighted, stratify resampling and report weights. For serially dependent within-session stats use block bootstrap or avoid naive IID significance claims. Show losing and zero-fill runs, not just best equity path. Report metrics by regime and pooled, plus per-side adverse selection. No guarantee the same ranking persists in real markets.

### 8.5 Ablation table template (fill only after running)

| Strategy | Mean net P&L | P&L std | Worst 5% loss | RMS inv | Avg markout | Quote uptime | Violations |
|---|---:|---:|---:|---:|---:|---:|---:|
| S0 | TBD | TBD | TBD | TBD | TBD | TBD | TBD |
| S1 | TBD | TBD | TBD | TBD | TBD | TBD | TBD |
| S2 | TBD | TBD | TBD | TBD | TBD | TBD | TBD |
| S3 | TBD | TBD | TBD | TBD | TBD | TBD | TBD |
| S4 | TBD | TBD | TBD | TBD | TBD | TBD | TBD |
| S5 | TBD | TBD | TBD | TBD | TBD | TBD | TBD |

Required plots: cumulative equity with regime annotation, inventory with risk bands, distribution of episode P&L, paired differences with confidence intervals, side-specific markouts by regime, quoting spread vs volatility, throughput scaling. Generate from results, not hand-drawn. Use small report for demo and detailed report for full research.

## 9. Data sources and validation options

Primary: generated event streams and independent exchange/reference fixtures. No dataset was supplied in challenge PDF. Market making is not necessarily bond-specific; do not assume Indian corporate bond trades contain a usable limit order book. NSE daily trade summaries cannot reconstruct queue position or intraday event ordering. If official tournament is CLOB, historical LOB samples are optional external validation.

| Source | URL | Use / limitation |
|---|---|---|
| LOBSTER sample files [R14] | https://php.lobsterdata.com/info/DataSamples.php | Small real order book + message samples; US equity data; check redistribution terms |
| LOBSTER schema | https://php.lobsterdata.com/info/DataStructure.php | Message types, orderbook format and scaling; validate units and timestamps |
| ABIDES [R9] | https://github.com/abides-sim/abides | Reference multi-agent architecture; heavy dependency, optional external cross-check |
| Nasdaq OUCH [R8] | https://www.nasdaqtrader.com/Trader.aspx?id=OUCH | Actual protocol/priority reference, not tournament contract |
| HftBacktest [R15] | https://hft.readthedocs.io/en/latest/order_fill.html | Queue replay modeling assumptions; historical replay lacks agent market impact |
| Queue models | https://hft.readthedocs.io/en/latest/reference/queue_models.html | Conservative vs probabilistic L2 fill assumptions |

Historical replay extension: normalize messages into internal `BookSnapshot/Delta` and `TradePrint`. Verify timestamps, price scales, missing levels and sequence gaps. With L2 data, choose a conservative queue model (orders ahead only decrease on actual same-price trades unless justified cancellation model). L3 can reconstruct individual queue IDs but inserting candidate orders into a recorded tape is still counterfactual; historical events will not react to our trades. Report replay as signal/robustness validation, not a faithful interactive P&L guarantee. Never imply LOBSTER data represents Indian debt or Yubi's environment. Cache optional external data; offline demo works without downloads. Record retrieval URLs/dates/checksums/licensing and avoid committing restricted files. Use independent samples to calibrate spread/depth/flow if time permits; not mandatory for synthetic evaluation.

## 10. Test plan and measurable acceptance criteria

### 10.1 Invariant matrix

| ID | Invariant | Test |
|---|---|---|
| I01 | positive tick/lot quantities | malformed input unit/property |
| I02 | best bid < best ask after match | randomized reference book comparison |
| I03 | FIFO within same price | hand fixture + randomized sequence |
| I04 | best-price priority | multi-level order sweep |
| I05 | remaining = accepted − cumulative filled − canceled | partial fill lifecycle |
| I06 | no overfill | competing aggressive orders / repeated fills |
| I07 | no self-trade | own order at opposing level |
| I08 | order ID uniqueness | duplicate new/retry handling |
| I09 | execution idempotency | duplicate execution report |
| I10 | cash conservation including fees | exact arithmetic across agents |
| I11 | asset conservation | trade-level and session-level |
| I12 | ledger matches exchange after delivery/reconcile | delayed fills + snapshot watermark |
| I13 | worst-case buy cap | pending new/cancel/fill sequences |
| I14 | worst-case sell cap | symmetric property |
| I15 | cash reserve and gross constraints | arbitrary pending orders |
| I16 | no new risk on stale/gap/unknown | fault injection |
| I17 | rate budget honored | clock/token bucket tests |
| I18 | no look-ahead | mutate future/hidden state, prefix equivalence |
| I19 | markout only matures after horizon | fake clock fixture |
| I20 | same seed/config identical outputs | canonical log hash |
| I21 | P&L attribution reconciles | telescoping identity property |
| I22 | price/quantity outputs finite | zero depth, zero vol, extreme features |
| I23 | bid floor / ask ceil and no invalid cross | boundary tick tests |
| I24 | stop/close state no unintended submission | termination tests |
| I25 | bounded queues and logs | overload stress; fail closed on critical backlog |

### 10.2 Test categories and examples

- Unit: exact fill ordering; exchange fees; tick conversion; A–S hand case; weighted midpoint; OFI changed/unchanged best quotes; signed trade flow; EWMA with constant returns and zero variance; adaptive side widening; inventory skew symmetry; no quote for invalid book.
- Property: generate random valid/invalid order sequences and compare reference vs optimized matcher. At each step compare depth, fills, live orders, ledger and invariants. Use Hypothesis shrinkable examples; save minimal failures to fixtures. Exhaustive small quantity risk enumeration. Validate identical input/seed outputs across repeated runs.
- Integration: full simulation, strategy callback, risk reservation, adapter, matching, execution delivery, ledger and report. Assert actual nonzero trade count on deterministic fixture, not profitability of all random runs. P&L exactly reconciles; no strategy reads hidden oracle. Cold process fresh seed and configuration.
- Adversarial: extreme toxic flow, severe loss, stale data, out-of-order execution, duplicate with different payload, cancel rejected, new timeout, fill before ack, partial fill after cancel request, disconnect/restart, queue flood, unexpected tick/lot metadata, clock anomalies, missing terminal state. Use injected public event stream to verify risk; no real-world exchange abuse.
- Contract: same `Strategy` runs via simulation and mock tournament adapter. Check action serialization, correlation IDs, unknown capabilities and fallback. Official adapter test suite added only after verified interface.
- Performance: book microbenchmark with 10^3/10^4/10^5 events, strategy on frozen observable streams, full run with increasing agents/events; do not compare different workloads as speedup. Use warmup, 3–5 repeat runs, report environment, median and range. Profile `cProfile` or sampling profiler; note allocation overhead and memory. Avoid asserting machine-specific latency in CI; enforce broad regression bounds only on stable benchmark runner.

### 10.3 Acceptance gates

Mandatory: `make run` succeeds offline after pinned dependencies are available; measured fresh container build + demo within 180s on documented machine; no secrets or external service in default path; all required tests pass; zero modeled invariant breaches; deterministic replay; at least 3 baseline/adaptive comparisons under multiple regimes; real measured outputs generated; documentation and AI audit complete. Targets (not guarantees): adaptive shows positive net P&L in benign test regime and reduced downside or adverse markout versus fixed baseline in at least one toxic regime without trivial inactivity; stable inventory control; report failures. If adaptive loses, submit the strongest independently validated safe variant and discuss limitations. Do not alter benchmark seeds to conceal failure. Tournament readiness requires actual protocol integration and sandbox verification; mock alone is not compatibility evidence.

## 11. Bonus tournament — detailed integration and strategy plan

### 11.1 Capability-based adapter

Core strategy should not know HTTP, WebSocket, SDK callback or stdin format. Define internal interface; names below are *our* contract, not Yubi API.

```python
from typing import Protocol, Iterable

class Strategy(Protocol):
    def quote(self, market, features, portfolio, clock, capabilities): ...

class ExecutionAdapter(Protocol):
    def capabilities(self): ...
    def send(self, actions): ...
    def events(self) -> Iterable: ...
    def request_reconcile(self): ...
    def close(self): ...
```

Implement `SimAdapter` first, `MockTournamentAdapter` second. `OfficialAdapter` must map actual fields after SDK release. Keep `tournament/adapter.py` as honest placeholder raising explicit `ProtocolNotConfigured` for real mode until supplied. Do not invent base URL, auth, SDK methods, event codes, scoring or exchange behavior. Config secrets via environment or official credential mechanism; never commit. Support `--dry-run` that validates local action intents but does not claim order acceptance. Mock venue should simulate different tick/lot sizes, missing fields, message caps, delayed acks, partial fills, cancel rejection and disconnect. Verify strategy portability using a second mock transport (batch step vs asynchronous events) if time permits.

### 11.2 If official environment is synchronous / discrete game

Some competitions provide `run(state)` returning a list of orders at every tick; orders may expire or be reconciled each turn. If so, implement pure function wrapper: decode state, reconstruct features from public history, reconcile authoritative position and own trades, compute intents, enforce limits, encode actions. If all prior orders automatically expire, reservations can reset only after explicit semantics. If no outstanding order IDs, do not assume cancellation is available. If multiple products, maintain independent states; use global capital/gross limits. Store small serializable state if permitted; otherwise use deterministic stateless fallback based on supplied state. Validate return shape, serialization size, timeout budget and warm start.

### 11.3 If official environment is asynchronous

Use one event loop, sole state owner, separate network read/write queues, monotonic timers. Heartbeat, timeouts, retry on safe idempotent requests, sequence checking, authenticated session, reconnect with authoritative account snapshot. Prioritize execution reports and control over optional diagnostics while maintaining stream ordering; never lose critical events. Measure p99 strategy+serialization under actual constraints. Reuse connections if rules permit; no polling faster than venue limits. If deadline missed or state unavailable, cancel/stop based on venue's supported mechanisms. Real tournament actions must occur only in authorized sandbox/game, not live financial account.

### 11.4 Competitive strategy modes

- `NORMAL`: inventory-neutral spread capture, join/improve quotes if expected edge after fees and depth justifies it.
- `TREND`: shift fair price using causal signals, reduce size of vulnerable side, manage inventory against trend.
- `TOXIC`: high side-specific loss or fast adverse flow, widen/disable vulnerable side; no attempt to deceive opponents.
- `SHOCK`: high vol or jump, lower size/refresh cautiously; stale data → halt.
- `INVENTORY`: when approaching limits, only risk-reducing quotes and bounded optional unwind.
- `ENDGAME`: actual terminal scoring determines inventory penalty/liquidation urgency. Do not let textbook A–S skew vanish unintentionally with risky residual holdings.

Use continuous controls with hysteresis: enter high toxicity above threshold for N observations; exit below lower threshold and cooldown. Avoid flip-flop on noisy signals. Risk status overrides all modes. Keep deterministic fixed/inventory fallback when optional features unavailable, but no quote if market invalid or state unreconciled. Any competitive improvement must be tested, not assumed.

### 11.5 Opponent and scoreboard research (within rules)

Evaluate against diverse compliant strategies: symmetric fixed, tight aggressive, conservative wide, inventory skew, volatility adaptive, predictive value taker, mixture. Randomize order of arrival and opponent parameters to avoid favorable tie-break artifacts. Monitor only public leaderboard and public market events allowed by rules. Measure spread compression, queue depth, fill rate, conditional adverse markout, own score and risk utilization. Do not infer private data, access competitor code/accounts without permission, collude, spoof, wash trade, exploit protocol bugs, overload servers or bypass restrictions. Do not optimize for bugs in scoring. Leaderboard rank alone is noisy: validate changes locally on new seeds; check whether resubmissions allowed after freeze. If rules forbid changes, use frozen build and preapproved configuration only.

### 11.6 Tournament scoring adaptation

Create `ScoreSpec` config only after rules are known. If pure terminal P&L, seek net profitable spread capture with hard position limits and tail risk control. If inventory penalty, increase terminal skew/unwind and penalize holding. If volume/uptime required, add minimum participation constraints while avoiding uneconomic orders. If drawdown penalty, optimize tail and peak-to-trough losses. If rank-based multiple rounds, prioritize robust median and lower tail instead of maximizing one lucky session. If fee/rebate model, include actual fees and compare candidate edge after execution. Never assume score uses Sharpe, a hidden risk penalty or cash starting values. Use official score implementation exactly if provided; keep local objective separate and labeled.

### 11.7 Official tournament readiness checklist

- [ ] Registration and submission eligibility confirmed by coordinator.
- [ ] Official SDK/rules version and checksum recorded; exact deadlines and code freeze clarified.
- [ ] Supported environment and packaging confirmed (Python entrypoint, container, zip or SDK as applicable).
- [ ] Correct symbol, ticks/lots, position/cash limits, fees, TIF and order lifecycle mapped.
- [ ] Actual score computed on sample transcript with documented official semantics.
- [ ] Sandbox smoke test: quote accepted, partial fill, cancel, reject and endgame handled; no invalid action.
- [ ] Restart/reconcile behavior verified against supported features.
- [ ] p99 wall-clock decision/serialization below official limit with safety margin; bounded logs/memory.
- [ ] No external downloads/inference unless explicitly permitted; dependency lock and artifact build reproducible.
- [ ] Conservative fallback validated; settings frozen before competition if required.
- [ ] Record artifact SHA256 and Git SHA, run command, version, config hash, SDK version; remove secrets.
- [ ] Final rehearsal: fresh session, no stale prior state, warm-up, active quoting, safe termination.

No official tournament protocol was located in the provided assignment or public research. Mock and adapter preparation can be completed; genuine tournament connectivity, scoring validation and packaging are blocked until official rules arrive. This is not a blocker to the normal submission.

### 11.8 If market is RFQ / corporate bond dealer instead of CLOB

Corporate bonds often trade through OTC/RFQ dealer mechanisms [R3,R16]. Do not construct fake L1/L2 depth if venue provides only requests. Use reference fair value from public marks/curves or supplied fair price; each RFQ gives side, instrument, requested size and response deadline. Interpret counterparty buys as dealer sells. Quote fair ± spread + inventory adjustment, estimate acceptance probability against offset/size and observed RFQ outcomes, handle expiry and confirmed trades. No book queue or OFI when absent. Extend risk reservation to live RFQ commitments and response validity windows, including correlated inventory. Multi-asset inventory risk uses covariance $\Sigma$ in price/lot units and marginal cost $\frac{\eta H}{2}[(q+dv e_i)^T\Sigma(q+dv e_i)-q^T\Sigma q]$; use PSD shrinkage/diagonal fallback, cap gross and per-asset exposure. Do not claim optimal multi-asset dealer strategy; [R3,R16] are research references. Only build this adapter if official market demands it; otherwise describe future extension.

## 12. CLI, demo, reproducibility and operational controls

Proposed CLI (implement exact names or document deviations):

```bash
make run          # one command: fresh build + small offline demo, <=180s target
make test         # full correctness suite
make verify       # tests + deterministic replay + tiny benchmark
make research     # longer multi-seed study, not default
make bench        # performance suite
make tournament-mock

python -m aegismm simulate --config configs/demo.toml --strategy adaptive --seed 42 --out results/demo
python -m aegismm compare --config configs/demo.toml --out results/compare
python -m aegismm tune --config configs/training.toml --out results/tuning
python -m aegismm evaluate --config configs/heldout.toml --strategy-config configs/strategies/adaptive.toml --out results/heldout
python -m aegismm replay --events results/demo/events.jsonl --config configs/demo.toml
python -m aegismm tournament --adapter mock --config configs/tournament.example.toml
```

`make run` should use documented Docker build/run or pinned local environment setup and execution. Distinguish offline data execution from fresh build requiring package registry/image access; if evaluator requires fully network-free build, package permitted wheels/base per their constraints. Avoid downloading large datasets or running full tuning by default. Set deterministic hash/random seed where relevant, use stable sort, explicit RNG streams and fixed configs. Wall-clock timings excluded from deterministic hash. One-command output: summary of scenarios and strategies, actual net P&L/risk checks, results file paths, failure exit code if invariant check fails. Do not use a nonzero exit simply because a trading strategy loses money; report loss truthfully.

Example config (local demo only):

```toml
[market]
symbol = "SIM"
tick_size = "0.01"
lot_size = 1
initial_price_ticks = 10000
session_seconds = 120

[risk]
max_long_lots = 30
max_short_lots = 30
soft_inventory_lots = 15
max_open_orders = 2
stale_ms = 300
max_messages_per_second = 20

[strategy]
name = "adaptive"
base_size_lots = 2
base_half_spread_ticks = 2
inventory_skew_ticks = 4.0
volatility_half_life_s = 2.0
holding_horizon_s = 0.5
min_refresh_ms = 50
alpha_cap_ticks = 3.0

[experiment]
seeds = [42, 43, 44]
scenarios = ["normal", "trend", "shock", "toxic"]
strategies = ["fixed", "inventory", "adaptive"]
```

Set example fees and initial capital in actual config after defining exact cash quantum and risk rules. Reject invalid config before starting. Produce `manifest.json` (git commit, config hash, dependency lock hash, seed list, platform, CPU, Python version, date, strategy variants, experiment split, units), `summary.json`, `metrics.csv`, `events.jsonl` (optional full log), `equity.csv`, `fills.csv`, `risk_events.csv`, `report.md` and plots if enabled. Use file-safe output path; no overwriting experiment without explicit option. Limit detailed event logs for large benchmarks; preserve invariant failure traces. CI runs unit/property/integration smoke on fresh environment, verifies formatting and type checks if configured. Run a fresh clone + build before freezing.

### 12.1 Performance bottlenecks at 10× scale

Potential bottleneck (hypothesis) is event processing and top-depth snapshot construction, followed by allocation/logging, not floating point strategy equations. Profile 1×/10× using same distribution of events. If sorting price levels dominates, maintain sorted price index or incremental top depth. If heap tombstones grow, compact. Use slots for hot event types, rolling O(1) feature updates, bounded deques, sample diagnostics, binary log if justified. Avoid full book scan on every tick. Parallelize independent scenario runs in separate processes, not order-book mutations. At 10× symbols, shard per instrument state and centralize atomic global risk reservation; document cross-symbol limits and latency. At 10× live rate, apply backpressure on optional analytics, prioritize critical execution stream and halt safely if unable to keep up. Only optimize measured bottlenecks. For benchmark fairness, compare reference vs optimized matcher on identical input operation trace and assert same fills and state.

## 13. Implementation milestones (handoff to Codex)

Estimates are planning scope, not guarantees. Maintain one runnable branch; do not build all optional modules first.

| Milestone | Tasks | Exit gate |
|---|---|---|
| M0 — skeleton | repo, CLI, config, pinned environment, Docker, test/CI, audit | fresh smoke command works |
| M1 — exchange | types, units, book, matcher, fees, slow reference | FIFO/partial/cancel/conservation/differential tests |
| M2 — agent accounting & risk | ledger, state machine, dedup, reservations, stale/limits | exhaustive small risk cases and lifecycle tests |
| M3 — simulator | clock, participant agents, latency, normal/trend/toxic/shock | deterministic nontrivial sessions, no hidden leakage |
| M4 — strategy baseline | S0/S1, A–S if time, features and adaptive S5 | unit hand checks and baseline comparisons |
| M5 — complete normal submission | metrics, ablation, holdout, report, reproducible run, AI audit | P0 acceptance gates, measured results; freeze-ready fallback |
| M6 — bonus mock | adapter protocol, mock venue, sync/async mapping, tournament checklist | same strategy under both adapters, fault tests |
| M7 — bonus official | inspect official rules/SDK, implement exact adapter, sandbox and scoring | **blocked until official interface supplied** |
| M8 — competitive research | tune, side-specific markouts, candidate optimizer optional, profiles | improvement on held-out runs without risk failures |
| M9 — final polish | defense, README, 800-word submission, fresh build, freeze | all official gates and actual evidence |

If constrained: M0–M5 and M6 first; skip S6/GLFT/replay/dashboard. M7 takes precedence over optional research as soon as official protocol is available. Suggested allocation if 18 focused hours: 1h M0, 3h exchange, 2h ledger/risk, 3h simulator, 3h strategies/features, 3h experiments/tests, 1h mock adapter, 2h docs/verification. This is aggressive; simplify scenario variety and optional analytics rather than weaken correctness. Official integration time is additional and unknown. Maintain a reliable bond-engine fallback separately; assignment allows only one final problem submission.

### 13.1 Codex prompts by milestone

**M0–M1:** Read PLAN.md, create minimal runnable Python package and exchange. Implement integer tick/lot/cash representation, FIFO matching and slow reference. Write tests including hand trace. Run tests and record actual results. No trading strategy until matching is correct.

**M2–M3:** Implement independent order manager/risk/ledger, then event scheduler and participant agents. Demonstrate reservation proof in docs and test delayed fills/cancels/duplicate reports. Verify deterministic log and conservation. Keep private simulator data inaccessible to strategies.

**M4–M5:** Implement fixed/inventory baseline and simple adaptive strategy, with A–S reference if time. Cite equations in MATH.md. Add online features, side markout maturity, comparative research pipeline and report. Predeclare splits. Run actual tests and benchmarks; do not fabricate evidence. Produce one-command sample and submission draft.

**M6–M7:** Implement internal adapter and mock. Inspect official tournament documents/SDK when supplied; write `docs/PROTOCOL.md` mapping every official field, lifecycle guarantee and constraint. Do not invent methods/endpoints. Add official contract and sandbox tests, then package exact required artifact. If not supplied, report blocker clearly.

**M8–M9:** Tune only on train/validation; run untouched test once per frozen candidate. Compare baseline and ablations, record uncertainty and failures. Profile, optimize only measured bottleneck, run fresh Docker build, finalize README/SUBMISSION/AI audit. Check code freeze. Avoid adding new features after evidence is stable.

## 14. Submission strategy and marking

Proposed internal target score, not official subrubric or expected grade: correctness 28–32/35, engineering 21–24/25, performance 16–19/20, defense 17–19/20. No marks awarded for unimplemented or unmeasured claims. Strongest use of time: invariant proof, deterministic matcher, adapter separation, honest adverse-flow comparison, reproducibility. Tournament upside is separate; weighting unknown. Do not claim guaranteed profits or external validation from synthetic results.

### 14.1 README structure

1. Problem and architecture diagram.
2. What is implemented, supported/unsupported assumptions, offline run command and expected output files.
3. Configuration and reproducibility instructions.
4. Strategy comparison with actual results and methodology; link detailed report.
5. Core invariants and tests; example event trace.
6. Tournament mock command and official status, packaging instructions only after verification.
7. Limitations, sources, third-party notices and AI audit.

### 14.2 SUBMISSION.md template (max 800 words)

Use exact eight headings in assignment, include candidate name, institution/roll, repo and commit information. Suggested word allocation: problem 60; approach 85; UI 25; architecture/math 155; invariants 125; empirical results 120; tradeoffs 95; AI audit 65; total 730 plus header. Use actual measured metrics, explicit environment and assumptions. Sections:

1. Problem Definition — inventory risk, adverse selection, profitable quoting subject to modeled constraints.
2. Solution Approach with usecase — ingest events, estimate fair value/risk, quote, verify, execute, reconcile, evaluate.
3. User Interface Design — CLI/config/results; mock/official interface distinction.
4. System Architecture & Technical Approach — event-driven book, risk reservation, baseline math, adaptive heuristics, citations.
5. Invariants, Concurrency & Edge Conditions — exact ledger, FIFO, exposure proof, delayed lifecycle, single writer, fail closed.
6. Empirical Benchmarks & Performance Metrics — actual runs, seeds, baseline, net P&L, markouts, inventory, risk violations, latency, environment.
7. Trade-Off Analysis & Scalability Limits — simplifications, 10× measured bottleneck and remediation, transfer uncertainty.
8. AI Assistance Audit Log — actual model/tool names, one real flaw, diagnosis, fix and regression test.

Commit-hash self-reference issue: exact final commit SHA cannot normally be embedded in content of that same commit because editing content changes SHA. Ask coordinator whether report may contain previous tested implementation commit plus final external SHA, or accepted placeholder pointing to external final SHA. Do not assert impossible self-hash. Freeze submitted branch by Sunday 5 PM IST; verify exact calendar date. Ensure repository accessible to designated reviewer; never push post-cutoff to submitted branch.

### 14.3 AI audit format

| Date/tool/model actually used | Generated proposal or code | Actual flaw detected | Diagnosis / evidence | Fix | Regression test / commit |
|---|---|---|---|---|---|
| TBD | TBD | TBD | TBD | TBD | TBD |

Potential bugs to look for (not claims they happened): cancel request releases risk reservation early; microprice weights reversed; markout uses future midpoint; fee applied twice; same-price queue filled out of order; volatility uses event count not time; A–S spread mistaken for half-width. Record actual incidents only. Include assistance in design, implementation and debugging; verify any reused code's license and attribution.

## 15. Defense preparation

| Question | Answer to prepare |
|---|---|
| Why market make? | capture spread net of fees and adverse selection; inventory revaluation may dominate |
| Derive A–S reservation price | CARA utility, Gaussian terminal price, certainty equivalent and indifference trade |
| Is A–S optimal here? | approximate model assumptions fail in queue/latency/toxic conditions; baseline only |
| How detect toxicity? | causal imbalance/flow and matured post-fill markouts; proxy not probability of informed trading |
| Why asymmetric widths? | conditional downside differs by buy/sell; test ablations |
| How prove inventory cap? | all possibly live quantities reserved, algebra under partial fills, cancel ack semantics |
| Why integer accounting? | exact tick/lot/cash and fee conservation; floats only in signal computations |
| Why event-driven? | causal timing, queue priority, partial fills, latency and realistic state transitions |
| Why not RL? | limited data/time, sim-to-real gap, reproducibility and interpretability; baseline may suffice |
| What if no order book data? | disable depth-dependent features, quote from supplied public fair value/RFQ adapter if supported |
| Why not mark P&L at latent value? | candidate cannot observe it; use public mark and separately report terminal executable value |
| How avoid lookahead? | receive clock, delayed label/markout, causal features, temporal split |
| What if adaptive loses? | report honestly, select safe validated baseline; investigate costs/queue/alpha |
| Is zero risk breach guaranteed? | only for modeled limits under explicit venue/state assumptions; unknown state halt |
| What changes at 10×? | profile, incremental depth, bounded logging, shard independent sessions; global risk remains coordinated |
| How tournament differs? | official capabilities mapped to adapter; local assumptions and score not official |
| Why not guarantee profits? | competition, informed flow, fees and price risk make arbitrary-market profit impossible |

Live coding practice: add new tick size and lot size, simulate partial fill after cancel request, alter fee model, add missing aggressor signal handling, adjust inventory bound, change endgame penalty, add scenario with increased informed rate, demonstrate matching parity. Explain every major function in selected strategy. Bring one failing test and its fix, actual performance table, and architecture diagram.

## 16. Mathematical sources and technical references

Source citations below are plain URLs so they survive handoff to Codex and GitHub. Read original papers before extending formulas; distinguish cited formulations from our engineering heuristics. The primary A–S paper was checked for equations (8), (29), (30), and the Cont–Kukanov–Stoikov paper was consulted in its arXiv HTML version. Other references were identified through abstracts, publisher pages and official documentation; not every full paper was reviewed. Do not claim that our proposed simulator or strategy replicates any paper in full.

- **[R1] Avellaneda, M., Stoikov, S. (2008).** *High-frequency trading in a limit order book.* Quantitative Finance 8(3), 217–224. DOI: [10.1080/14697680701381228](https://doi.org/10.1080/14697680701381228). [Author-hosted paper](https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf). Equations (3), (6)–(8), (29)–(30): CARA objective, reservation price, approximate spread. Main math source.
- **[R2] Guéant, O., Lehalle, C.-A., Fernandez-Tapia, J. (2013).** *Dealing with the inventory risk: a solution to the market making problem.* Mathematics and Financial Economics. [arXiv:1105.3115](https://arxiv.org/abs/1105.3115). Inventory-constrained HJB framework and extensions.
- **[R3] Guéant, O. (2017).** *Optimal market making.* [arXiv:1605.01862](https://arxiv.org/abs/1605.01862). General/multi-asset quoting models; inspiration for marginal risk-cost extension.
- **[R4] Gould, M. D., Bonart, J. (2016).** *Queue imbalance as a one-tick-ahead price predictor in a limit order book.* [arXiv:1512.03492](https://arxiv.org/abs/1512.03492). Motivation for queue imbalance predictive feature.
- **[R5] Stoikov, S. (2018).** *The micro-price: a high-frequency estimator of future prices.* Quantitative Finance. [DOI](https://doi.org/10.1080/14697688.2018.1489139), [working paper](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2970694). Weighted midpoint is a simpler related heuristic, not full micro-price.
- **[R6] Cont, R., Kukanov, A., Stoikov, S. (2014).** *The price impact of order book events.* Journal of Financial Econometrics 12(1), 47–88. [arXiv:1011.6402](https://arxiv.org/abs/1011.6402). Event OFI definition and depth-dependent price impact; not guarantee of predictive alpha.
- **[R7] Lehalle, C.-A., Mounjid, O. (2017).** *Limit order strategic placement with adverse selection risk and the role of latency.* [arXiv:1610.00261](https://arxiv.org/abs/1610.00261). Motivation for adverse-selection-sensitive quote/cancel control.
- **[R8] Nasdaq Trader.** [OUCH order entry protocol](https://www.nasdaqtrader.com/Trader.aspx?id=OUCH). Price-time matching reference; not official Yubi rules.
- **[R9] Byrd, D., Hybinette, M., Balch, T. (2019 preprint).** *ABIDES: Towards High-Fidelity Market Simulation for AI Research.* [arXiv:1904.12066](https://arxiv.org/abs/1904.12066), [repository](https://github.com/abides-sim/abides). Agent-based discrete-event exchange and latency design.
- **[R10] Easley, D., López de Prado, M., O'Hara, M. (2012).** *Flow toxicity and liquidity in a high-frequency world.* [SSRN working paper](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1695596). VPIN context, not implemented in P0.
- **[R11] Andersen, T., Bondarenko, O. (2014).** *Reflecting on the VPIN dispute.* [Publisher page](https://www.sciencedirect.com/science/article/pii/S1386418113000475). Caveats about interpreting toxicity indicators.
- **[R12] Huang, W., Lehalle, C.-A., Rosenbaum, M. (2015).** *Simulating and analyzing order book data: the queue-reactive model.* [arXiv:1312.0563](https://arxiv.org/abs/1312.0563). State-dependent order arrival modeling; optional alternative simulator.
- **[R13] Lo, A. W. (2002).** *The statistics of Sharpe ratios.* Financial Analysts Journal 58(4). [CFA Institute](https://rpc.cfainstitute.org/research/financial-analysts-journal/2002/the-statistics-of-sharpe-ratios). Serial dependence and annualization caution.
- **[R14] LOBSTER.** [Samples](https://php.lobsterdata.com/info/DataSamples.php), [data structure](https://php.lobsterdata.com/info/DataStructure.php). Optional historical data and schema.
- **[R15] HftBacktest.** [Order fill assumptions](https://hft.readthedocs.io/en/latest/order_fill.html), [queue models](https://hft.readthedocs.io/en/latest/reference/queue_models.html). Market replay limitations and queue modeling.
- **[R16] Guéant, O., Manziuk, I. (2019 preprint).** *Deep reinforcement learning for market making in corporate bonds: beating the curse of dimensionality.* [arXiv:1910.13205](https://arxiv.org/abs/1910.13205). Corporate-bond dealer context; RL is not necessary for first submission.

## 17. Final handoff checklist

- [ ] Read supplied assignment and this plan; confirm unknowns with coordinator.
- [ ] Build only required components before optional research.
- [ ] Unit/property/integration/adversarial tests pass; actual invariant and parity reports saved.
- [ ] Three or more strategy variants compared fairly; actual net P&L and adverse markouts, inventory and risk metrics reported across independent runs.
- [ ] No look-ahead, fictitious fills, fabricated benchmarks, or hidden-state access.
- [ ] Mock tournament runnable; official adapter explicitly blocked or tested against supplied interface.
- [ ] One command builds/runs sample within three minutes on documented environment; pinned dependencies, reproducible seed/config.
- [ ] README and 800-word SUBMISSION.md complete; actual AI audit and source attribution.
- [ ] Fresh clone verification, source access permissions, final external Git SHA, deadline confirmed.
- [ ] Submit exactly one challenge problem; keep alternative project separate.

**Final position:** AegisMM is a research-grade, event-driven market-making prototype with independent risk enforcement, not a production-certified exchange or guaranteed profitable trading system. Its strongest evidence will be exact accounting, correct lifecycle semantics, out-of-sample risk-adjusted results, clear mathematical derivation and portable strategy architecture. The bonus tournament is an additional opportunity, not a reason to compromise the normal submission.
