# Project 3 · Adversarial Market-Making Agent

Build a market maker that can explain each quote in ticks. Its bid earns money when the purchase discount covers fees, the price move following the fill, and the cost of carrying another lot. Its ask faces the same calculation with the opposite inventory effect. The experiment asks whether estimating those costs separately for each side improves net liquidation P&L against an inventory-aware baseline when informed traders and rival makers compete for the same liquidity.

The normal submission is a reproducible local exchange, agent and benchmark. The bonus track uses the same decision engine against other submissions. Yubi confirms automatic entry for Problem 3, a real-time leaderboard and a live head-to-head final. The supplied brief leaves market mechanism, feed, matching priority, fees, limits, scoring and SDK unspecified. A single instrument, a continuous price-time book and Python are local design choices. This document specifies future implementation and experiments. [Assignment](<IIT Delhi_Yubi Assignment.pdf>) · [Existing engineering plan and mathematical references](YUBI_MARKET_MAKING_PLAN.md)

## One decision from event to fill

1. The local exchange processes a background buy, consumes resting asks in FIFO order and schedules public trades, depth changes and private fill reports with separate delivery delays. Only a matched order changes ownership.
2. A single agent event loop consumes delivered events in sequence within each stream. A unique own fill updates cash, inventory and outstanding quantity together. The feature engine sees public prices, sizes, trades and its own acknowledged history. The simulator alone sees fundamental value and participant identities.
3. A decision takes an immutable market view, the portfolio, remaining time and venue capabilities. It returns desired bid and ask prices and sizes. The order manager compares them with live and pending orders. Keeping an unchanged quote preserves queue priority.
4. An independent gate reserves exposure **before** submission. The adapter sends approved actions. A cancel request leaves exposure reserved until the venue confirms the remaining quantity can no longer fill and earlier fills are accounted for.
5. The recorder stores event IDs, decision inputs, each edge component, gate reasons, fills and equity. A bad fill can then be traced back to the exact observation that justified quoting.

## Mathematical contract

### Money, inventory and execution quality

Use unit lots locally. Express analytical prices in currency per lot, time in seconds and inventory in lots. The exchange stores integer ticks and lots, with exact cash and fee arithmetic at the venue’s rounding boundary. If one lot contains multiple underlying units, convert price and tick value to currency per lot at ingress. Let the tick value be $u$, bid and ask be $b,a$, external midpoint $m=(a+b)/2$, and displayed quantities $B,A$. Use a fresh, two-sided external reference book in simulation. Record when only a consolidated reference is available in another venue.

For a fill at price $p$ of $v>0$ lots, let $d=+1$ for a maker buy and $d=-1$ for a maker sell. With total fee $f$ (a rebate is negative), cash $C$, inventory $q$ and marked wealth $W$ obey

$$
q'=q+dv,\qquad C'=C-dvp-f,\qquad W=C+qm.
$$

From pre-fill midpoint $m_0$ to next mark $m_1$, the exact change for one fill is $dv(m_0-p)-f+(q+dv)(m_1-m_0)$. This yields a replay invariant and distinguishes spread earned from inventory revaluation. At horizon $h$, define signed post-fill move $A_h=d(m_{t+h}-m_{t^-})$ and markout $M_h=d(m_{t+h}-p)$. An adverse move has $A_h<0$. A buy of one lot at 99.99 with midpoint 100.00, later midpoint 99.96 and fee 0.002 earns 0.01 at execution, loses 0.04 on the move and finishes down 0.032. Markout diagnoses the same economics already present in wealth.

### First executable strategies

Start with S0, one lot each side at $m\pm h_0$. S1 shifts both quotes to a reservation price $r=m-\eta q$, keeping the same width. A positive $q$ lowers the ask to encourage selling and lowers the bid to discourage buying. All strategies share the risk gate, fee schedule, latency and terminal treatment.

Use Avellaneda–Stoikov as the analytical reference S2. Under a diffusive midpoint with variance rate $V$, holding $q$ lots for $\tau$ seconds gives a quadratic certainty-equivalent inventory cost $R(q)=\gamma V\tau q^2/2$. Under the one-lot exponential arrival model $\lambda(\delta)=K e^{-k\delta}$, the approximate reservation price and half-spread are

$$
r=m-\gamma V\tau q,\qquad h_{AS}=\tfrac12\gamma V\tau+\frac{\log(1+\gamma/k)}{\gamma}.
$$

Here $\gamma$ is inverse currency, $k$ is inverse price and $K$ is arrivals per second. Use the $1/k$ limit for the log term at zero risk aversion. Estimate $V$ on equally spaced fresh observations, $V_i=\rho V_{i-1}+(1-\rho)(m_i-m_{i-1})^2/\Delta$, where $\rho=2^{-\Delta/H}$ and $H$ is the half-life. Freeze $k$ from training or declare it a scenario parameter. Queues, informed fills and latency enter the simulator explicitly and motivate testing this approximation. [Derivation and source references in the plan](YUBI_MARKET_MAKING_PLAN.md#42-risk-aware-valuation-derive-avellanedastoikov)

### What the adaptive maker learns

Use two distinct predictions. The first estimates the public price move over a fixed horizon $h$. The second estimates how much worse that move tends to be **conditional on our bid or ask filling**. This matters in a final where a faster rival can win the harmless fills and leave our stale quote exposed.

- **Public move.** Start with $\alpha_t=\beta(m_w-m)$, where $m_w=(aB+bA)/(B+A)$. Fit $\beta$ against the future midpoint change on chronological training data. Candidate extra inputs are past signed trade volume imbalance and normalized best-level order-flow imbalance from the existing plan. Enable each through ablation.
- **Fill-conditioned residual.** At fill time store the latest pre-fill observable midpoint and forecast. Once the horizon has elapsed and its reference mark has been delivered, accumulate $e_i=d_i[(m_{i+h}-m_{i^-})-\alpha_{i^-}]$. Estimate $L_d=\max(0,-\sum w_i e_i/(n_0+\sum w_i))$ on that side, with positive recency weights and zero-residual prior weight $n_0$. Fit on comparable quote distances when samples allow. Align the forecast and markout horizons, exclude stale observations, log censored counts and keep outstanding labels out of decisions. This estimates residual adverse drift after the public forecast. Quote selection changes the sample, so test calibration again under each policy.
- **Adaptive quote S3.** Let $r'=r+\alpha_t$. With per-lot maker fee $c$ and nonnegative validation-selected sensitivity $w$, set bid $r'-(h_{AS}+c+wL_+)$ and ask $r'+(h_{AS}+c+wL_-)$. Apply a minimum configured width even under rebates, round bid down and ask up, and enforce tick, price-band and passive placement rules. A burst of bad bid fills can widen just the bid. Begin with one lot. Lower size or withdraw a side when its capacity is exhausted. If the external book is stale or crossed, suspend new quotes and request cancellation where supported.

### Bonus experiment · When is joining the rival worth it?

At one tick of spread, a rival joining first can sharply change our fill probability without moving the midpoint. Test a small discrete action set per side consisting of keeping the live quote, joining best, improving one legal passive tick, quoting one tick deeper, or withdrawing. For side $d$, passive price $p$, one lot and estimated fill probability $P_d$ over the next decision interval, evaluate

$$
G_d(p)=P_d\left[d(m+\alpha_t-p)-L_d-c-\{R(q+d)-R(q)\}\right].
$$

This is an alternative to the S3 quote formula. Start candidate prices from the book, and count inventory cost once. Estimate $P_d$ from training quote exposures grouped by side, distance and observable depth ahead, using equal-duration exposure windows and a pooled prior for sparse buckets. Label the outcome “filled before expiry of the window” under a defined keep-order policy. Treat interrupted observations as censored and report their frequency. Compare predicted and observed probabilities on validation episodes. When queue position is unavailable, fit a depth-free version or use S3. Each action needs sufficient comparable observations before enabling the optimizer.

For a hand check, a join with conditional net value 0.6 ticks and fill probability 0.4 earns an estimated 0.24 ticks per decision. A deeper bid worth 1.4 ticks at probability 0.1 earns 0.14 ticks. If an informed burst adds 0.8 ticks of conditional loss to both, the join falls to −0.08 ticks and the deeper bid retains 0.06. Withdrawal has value zero when participation is optional. Score legal bid/ask pairs by summed one-lot scores as a short-horizon approximation. Enforce joint order constraints, retain the existing pair on ties and require a minimum estimated gain to replace it. The local exchange tests how often simultaneous fills, cancel latency and lost priority defeat this approximation. Ship it to a tournament only if it improves held-out performance and meets the venue’s time budget.

## Execution, risk and failure behavior

Use a seeded priority heap keyed by simulated arrival time and monotonic insertion sequence. Keep FIFO queues by price, an order-ID index for cancellation and a best-price index. A marketable order walks available depth and partially fills the last level if needed. A price change loses priority under local rules. Keep venue truth separate from the agent’s delayed ledger. Persist event IDs and sequence watermarks so duplicates are harmless and gaps trigger reconciliation.

Let $U_b,U_a$ be all still-executable buy/sell lots including sent, live and cancel-pending orders, reconciled with the current filled position. If the hard limit is $Q$, available new sizes are bounded by

$$
n_b\le \max(0,Q-q-U_b),\qquad n_a\le \max(0,Q+q-U_a).
$$

The reachable position interval before new orders is $[q-U_a,q+U_b]$. Checking both endpoints covers arbitrary fill order, even if only one side executes. At $Q=10,q=7,U_b=2$, one extra bid lot fits. Requesting cancellation of the two old lots still leaves just one free. A one-lot old bid fill raises $q$ to 8 and lowers $U_b$ to 1, preserving the same upper endpoint. Serialize the check and reservation, enforce available cash/credit and aggregate message limits separately, and charge outstanding replacements until venue semantics release them. On a feed gap, duplicate connection or ambiguous submit timeout, pause new risk and rebuild from an authoritative snapshot plus subsequent sequenced reports before resuming.

## Simulation and evidence

Drive a hidden fundamental by $F_{t+\Delta}=F_t+\mu_z\Delta+\sigma_z\sqrt{\Delta}\epsilon+J_z$, with seeded standard-normal $\epsilon$, regime $z$ and configurable jump $J_z$. Background makers post around noisy estimates of $F$, noise takers trade both ways, and an informed taker buys when $F-a$ exceeds its cost or sells when $b-F$ does. Generate the public midpoint through matching and quote updates. Give each participant and source of transport jitter a separate random stream. Hold exogenous shocks fixed across comparisons while letting each strategy’s actions change the resulting book.

| Experiment | Question and deciding observation |
|---|---|
| Balanced flow and trend | Do S0–S3 earn execution edge, and does inventory skew reduce time-weighted inventory without eliminating two-sided uptime? |
| Informed bursts, then recovery | Compare bid and ask signed moves, net P&L, fill count and uptime. Compare alpha-only, residual-only and combined policies to detect redundant signals or indefinite withdrawal. |
| Thin depth, jumps and slow cancels | Measure executable liquidation loss, drawdown, outstanding exposure and gate violations. Inject fill-before-cancel-ack, duplicate report and reconnect mid-fill. |
| Head-to-head | Play against tight, wide, inventory-aware and adaptive opponents. Swap arrival precedence/seat and repeat each seed. Report paired score differences and win/tie/loss by opponent. Hold out at least one opponent family during tuning. |
| Final seconds | For local forced liquidation, stop adding inventory, cancel and drain in-flight commitments, then walk remaining depth with taker fees. Report any unliquidated quantity and its predeclared stress valuation separately. |

Keep separate train, validation and untouched test seeds, with a held-out mixture of regimes. Purge labels crossing split boundaries. Select parameters on validation by mean terminal liquidation P&L subject to zero hard violations and predeclared participation and tail-loss limits. Record those limits, seed lists and configuration hashes before testing. Include an idle benchmark so inactivity is visible. Report paired episode P&L differences with a regime-stratified bootstrap interval, worst 5% mean episode loss with sample count, maximum drawdown, RMS inventory, fees, markout coverage and time with two live sides divided by eligible time. Retain losing and zero-fill episodes. Keep the rule-based policy if extra complexity fails to improve the baseline. Runtime evidence includes fresh build-plus-demo time, p50/p99 decision time, events/sec and a 10× event-load profile.

## Tournament integration

| What the official kit establishes | Implementation decision |
|---|---|
| Synchronous turns or asynchronous reports | Map each turn to a snapshot and action list, or stream ordered events through the same reducer. Carry outstanding orders until documented expiry or confirmed resolution. |
| Feed depth, trades and market type | Declare capabilities at startup. Use inventory-only quoting when optional predictors are unavailable. For an RFQ venue use the supplied reference, requested side, size and deadline, reserve binding responses until expiry, and replace queue-fill estimates with acceptance estimates. |
| Fees, limits, uptime and final inventory treatment | Implement the published score and constraints as versioned configuration plus code. Reproduce a scored official example when available. Choose terminal behavior from the actual scoring rule. |
| Runtime, packaging and failure semantics | Validate tick/lot conversions, serialization, deadlines, restart and rate limits against the sandbox. Package the accepted entry point, lock dependencies, record SDK/config/artifact hashes and rehearse a clean session. |

Local rehearsal runs two independent bots through the mock adapter on the same exchange, first in a balanced market and then with a tighter opponent and delayed cancels. Use only each bot’s delivered observations. Replay the same fixture through batch and stream mocks under equivalent event timing and compare decisions and ledger state. The leaderboard is an external outcome. Use local paired matches to decide changes permitted before freeze. Official connectivity and score parity require the organizer’s contract and sample messages.

## Proposed repository

The tree is the implementation target. The assignment PDF and original plan already sit at the root. The two runtime entry points are the offline CLI and the eventual official wrapper. Both call the same agent.

```text
yubi-challenge-market-making/
├── IIT Delhi_Yubi Assignment.pdf
├── YUBI_MARKET_MAKING_PLAN.md
├── idea.md
├── README.md                     # architecture, prerequisites, one-command demo
├── SUBMISSION.md                 # assignment header and eight sections, ≤800 words
├── Dockerfile                    # digest-pinned build/runtime
├── pyproject.toml
├── uv.lock                       # exact resolved dependencies
├── Makefile                      # run, verify, research, tournament-mock
├── .gitignore
├── .dockerignore
├── .github/workflows/ci.yml
├── configs/
│   ├── demo.toml                 # instrument, costs, timing, seeds, small scenarios
│   ├── research.toml             # split manifests, regimes, ablations, constraints
│   └── tournament-mock.toml      # capabilities, limits and head-to-head fixtures
├── src/aegismm/
│   ├── __init__.py
│   ├── __main__.py               # python -m aegismm
│   ├── cli.py                    # demo, verify/replay, benchmark and match commands
│   ├── config.py                 # validate units, capabilities and session limits
│   ├── domain.py                 # typed events, intents, reports and instrument
│   ├── agent/
│   │   ├── engine.py             # single writer, decision clock, state transitions
│   │   ├── ledger.py             # exact cash, positions and unique executions
│   │   ├── orders.py             # desired vs live, reservations, reconciliation
│   │   ├── risk.py               # independent pre-trade gates
│   │   ├── features.py           # causal estimators and delayed markout labels
│   │   └── policies.py           # fixed, inventory, A–S, adaptive, candidate scorer
│   ├── sim/
│   │   ├── kernel.py             # deterministic scheduler and RNG streams
│   │   ├── book.py               # price-time matching and venue ledger
│   │   ├── participants.py       # background makers, noise/informed takers, rivals
│   │   └── scenarios.py          # hidden regimes, timing faults and liquidation
│   ├── adapters/
│   │   ├── contract.py           # capabilities, normalized events, send/reconcile
│   │   ├── local.py              # exchange transport and simulated delay
│   │   ├── tournament_mock.py    # batch and stream fixtures
│   │   └── official.py           # implement on receipt of the official contract
│   └── evaluation/
│       ├── runner.py             # split control, paired episodes and seat swaps
│       ├── scoring.py            # local liquidation and versioned official score
│       ├── metrics.py            # attribution, uncertainty and timing
│       └── replay.py             # event log, manifest, ledger/hash verification
├── tests/
│   ├── fixtures/                 # tiny hand-priced event and adapter transcripts
│   ├── test_book.py              # FIFO, partial fills, conservation incl. fee account
│   ├── test_lifecycle.py         # duplicate fills, cancel races, lost acknowledgments
│   ├── test_risk_properties.py   # reachable endpoints under generated event sequences
│   ├── test_policy_math.py       # units, signs, rounding, estimator limits
│   ├── test_causality.py         # identical history gives identical decisions
│   ├── test_adapters.py          # parity, gaps, rejected actions, reconciliation
│   └── test_end_to_end.py        # deterministic demo, liquidation and replay
├── docs/
│   ├── decisions.md              # trade-offs, profiling evidence, known limitations
│   ├── tournament.md             # official mapping, sandbox evidence, final runbook
│   └── ai-audit.md               # actual tool use, diagnosed flaw, fix and regression
└── runs/                         # generated per run, ignored by Git
    └── <run-id>/{manifest.json,events.jsonl,episodes.csv,summary.json}
```

## Build order and definition of done

1. **Prove a fill.** Replay a tiny book with two makers at the same price, a partial taker sweep and a cancellation. Assert FIFO, exact transfers including fees and identical replay hashes. This fixture doubles as the defense walkthrough.
2. **Prove bounded exposure.** Add the delayed transport, ledger, order manager and S0/S1. Generate interleavings of submits, fills, rejects and cancellations. Assert cash and inventory reconciliation and both exposure bounds after each transition.
3. **Test the trading hypothesis.** Add the informed taker, S2/S3, delayed markouts and experiment runner. A future-event mutation must leave all earlier decisions identical. Publish baseline and ablation results with uncertainty, costs, participation and residual inventory.
4. **Rehearse the bonus.** Run the paired mock final, validate the candidate scorer and practice recovery mid-round. Once rules arrive, verify official mapping and terminal score on transcripts, then check the supported sandbox and runtime budget.
5. **Package evidence.** Target `make run` for a fresh pinned build and small offline sample within the required three minutes. Measure it on a documented machine. `make verify` runs invariants, `make research` runs the larger held-out benchmark and `make tournament-mock` runs the paired match. Each produces either test results or a manifest linking inputs, seed, code revision, configuration, runtime and outputs.

For submission, use the assignment’s eight report headings covering problem, approach/use case, UI, architecture/math, invariants/concurrency, empirical benchmarks, trade-offs at 10× scale and AI audit. Record a genuine observed AI error and its regression evidence during development. Give the coordinator the candidate name, roll number, Problem 3 title, accessible repository URL and exact frozen commit by Sunday 5 PM IST. Confirm the calendar date and report-SHA convention with the coordinator. The implementation order reflects the grading weights of 35% correctness, 25% engineering, 20% quantitative performance and 20% technical defense.
