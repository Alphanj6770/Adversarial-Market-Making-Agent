# Frontend data contract (schema_version 1)

Produced by `make frontend-data` (= `python -m aegismm frontend-data`), by default into `frontend/public/data/`.
It is built only from the committed evidence in `results/phase2/` plus three episodes re-run deterministically with
frozen bundles. **A frontend must not compute statistics**: every number below is final. All money is in **ticks**
(1 tick = 0.01 currency per lot), quantities in **lots**, times in **seconds** unless the field says `_us`.
Everything is synthetic simulation output; show that on every page.

Phase 3 is a separate set of files in `data/phase3/`, written by the same command: see
[FRONTEND_DATA_PHASE3.md](FRONTEND_DATA_PHASE3.md). Nothing below changed.

## index.json
`schema_version` (refuse to render if not 1), `files` (the section files below), `episodes[]`
(`id, label, regime, seed, policy, fills, decisions, digest, terminalPnl`), `source` (`git_sha, git_dirty, code_hash,
config_hash` of the evidence run), `synthetic: true`.

## verdict.json
* `headline`: `{severity: "ok"|"warn"|"bad", title, text}`. Show it verbatim; the rule is applied in Python.
* `primary`: the one predeclared contrast. `a, b, label, mean, ci_seed_cluster[lo,hi], ci_regime_stratified[lo,hi],
  p_seed_cluster, win_frac, n, clusters`.
* `secondary[]`: same fields plus `p_holm` (multiplicity-adjusted). Draw as a forest plot: dot = `mean`, thick bar =
  `ci_seed_cluster`, thin bar = `ci_regime_stratified`, vertical line at 0.
* `note`, `deployment_candidate`, `test_seeds[]`, `regimes[]`, `stress_regimes[]`, `units`.

## policies.json
`baseline` (matched baseline id), `candidate`, `rows[]` in display order with `name, description, is_candidate` and:
`pnl_mean, pnl_median, pnl_sd, win_frac, worst5_mean, worst5_n` (always show n next to the tail), `sharpe_like`
(mean/sd of episode P&L, not annualized), `fills, fees, rms_inv, max_abs_inv, near_limit_frac, uptime, one_sided_frac,
max_dd, hard_violations, violation_events, integrity_incidents, unscorable, unclean_shutdowns, episodes, score_version`.
`markouts[]`: `policy, side ("bid"|"ask"), signed_move` (negative = adverse), `markout, net_markout_lot_weighted,
covered_lots, lots`; horizon `markout_horizon_s`.

## regimes.json
`baseline, policies[]`, `rows[]`: `name, stress` (true = never used for fitting or selection), `values{policy: mean P&L}`,
`vs_baseline{policy: difference to the baseline in the same regime}` (use this to colour cells; treat |x| < 0.05 as 0).

## safety.json
`all_clear` (bool), `totals{hard_violations, violation_events, integrity_incidents, unclean_shutdowns, unscorable,
invariant_checks_total}`, `rows[]` per policy (same keys + `unliquidated, rms_inv, max_abs_inv, near_limit_frac, uptime,
feasible_on_test_diagnostic, infeasible_reasons[]`), `arms[]` (`arm`, `policies[]` with the policies.json row fields),
`arm_descriptions{arm: text}`.

## h2h.json
`tie_rule`; `rows[]` (one per bot × opponent × latency scenario): `bot, opponent, scenario, mean_diff, lo, hi, win, tie,
loss, matches, clusters, paired_win, paired_tie, paired_loss, ours_violations{hard,gate}, opp_violations{hard,gate}`;
`matches[]` (every match): `bot, scenario, opponent, regime, seed, swap, ours_pnl, theirs_pnl, diff, ours_fills, theirs_fills,
ours_rms_inv, theirs_rms_inv, ours_uptime, theirs_uptime, ...` (use for an ours-vs-theirs scatter; diagonal = tie).

## models.json
* `alpha`: `chosen` fit id, `coefficients{fit: [b_wmid, b_flow, b_ofi]}`, `feature_names[3]`, `validation{fit: {n, mae,
  mae_zero, rmse, rmse_zero, rmse_gain_pct, corr, directional_accuracy}}`, `n_train`.
* `calibration`: `windows, bins[{predicted, observed, n}]` (reliability diagram; diagonal = calibrated), `brier,
  brier_pooled_baseline, log_loss, log_loss_pooled_baseline, by_side_distance[{side, dist, n, observed, predicted}]`.
* `fill_model`: `windows, censored, outcomes{filled, no_fill, rejected, censored}`.
* `limits`: the feasibility limits and objective weights declared before fitting.
* `selected[]`: `name, params{...}, J` (validation objective), `status, pnl_mean, rms_inv, uptime, worst5_mean`.

## provenance.json
`research_manifest` (git sha, dirty flag, hashes, seeds, python, platform, risk_failures), `match_manifest`,
`phase1_regression{label, seeds, results{S0..S3: {pnl_mean_phase1_reported, pnl_mean_phase2_code, delta, ...}}}`,
`performance{policy: {"1x"|"10x": {checks_on: {events_per_s, decision_us{p50,p95,p99,max}}, invariant_check_overhead_pct,
peak_memory_mb_one_episode}}}`.

## episodes/&lt;id&gt;/
* `episode.json`: `regime, seed, policy, durationSec, digest, replayOk, hardViolations, gateViolations, counters, Q`
  (position limit), `tickValue`, `hiddenFundamental{t[], F[], burst[]}` (simulator truth the agent never sees: show only
  behind an explicit toggle).
* `series.json` (1 s samples, venue truth): arrays `t, mid, equity, inventory, bothLive, eligible, regime`.
  `mid`/`equity` may be `null` while the book has no valid two-sided mark.
* `fills.json`: `fills[]` with `id, t, side (+1 buy, -1 sell), price, qty, feeTicks, preMid, executionEdge`
  (= side·qty·(preMid − price)), `markout{"1"|"5"|"10": null | {signedMove, markout, netMarkoutPerLot}}` (null = censored),
  `decisionIndex` (index into decisions.json of the decision that sent the order; −1 = none);
  `attribution{execution, fees, revaluation, firstMark, wealth, residual}` (exact: execution + fees + revaluation +
  firstMark = wealth); `liquidation{pnlLiquidated, unliquidated, stressAdj, terminalPnl, unwindCost}`
  (terminalPnl = wealth − unwindCost).
* `quotes.json`: `quotes[]` with `t0, t1, side, price, qty, cid, outcome ("filled"|"cancelled"|"open")`.
* `decisions.json` (one per 250 ms): `t` (µs), `t_s`, `q` (inventory), `mid, bid, ask`, `book{bids[[price,size]×3],
  asks[...]}`, `alpha, V, desired_bid, desired_ask` (posted prices or null), `gate[]` (reasons), `acts[]`, `paused`,
  `U[buy, sell]` (executable exposure), `edges` (raw policy components), and:
  * `quoteSteps`: null, or rows `{label, side (null|"bid"|"ask"), delta, value}` from the midpoint to the posted price.
    Draw as a waterfall; do not recompute.
  * `s4Choice`: null, or `{bid, ask, expectedValue}`, where bid/ask is one of keep, join, improve, deeper, withdraw.
