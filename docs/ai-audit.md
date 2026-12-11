# AI assistance audit log

Only incidents that actually happened are recorded. Add your own review findings below before
submission; the assignment asks for a genuine observed AI error with regression evidence, and
this log must not be padded.

**Tool used:** Claude Code (model `claude-sonnet-5-5`) wrote the first implementation of the design in
`idea.md` / `YUBI_MARKET_MAKING_PLAN.md`: simulator, agent, evaluation, tests, packaging and docs.
The design (what to build and what to test) came from those two documents.

| Date | Generated proposal or code | Actual flaw detected | Diagnosis / evidence | Fix | Regression test |
|---|---|---|---|---|---|
| 2026-12-11 | `test_vol_estimator_uses_time_not_event_count`: synthetic midpoints built with `int(mid * 2) // 2` | The helper truncated 100.5 to 100, so the series was constant and the estimator correctly returned 0 while the test expected 0.25. The *test*, not the estimator, was wrong | First `pytest` run failed with `Obtained: 0.0, Expected: 0.25`; printing the generated bids showed a constant series | Build bid/ask directly from integer ticks (midpoint alternates by one tick) and assert the analytical value 1 tick²/s plus "no update when called too soon" | `tests/test_policy_math.py::test_vol_estimator_uses_time_not_event_count` |
| 2026-12-11 | Generated shell command that created the Makefile | A `clean` target containing a recursive delete tripped the harness safety check and the whole command (including unrelated file writes) was refused | Tool error message; no files were created by that call | Removed the `clean` target and re-ran | none (build tooling) |

## Review checklist applied to generated code

Items from the plan's "bugs to look for": cancel releases reservation early (guarded by
`final_cum` + `test_cancel_request_keeps_exposure_until_fills_accounted`); microprice weights
reversed (`wmid = (a B + b A)/(B + A)`, signs covered in `test_policy_math.py`); markout uses
future mid at decision time (`test_future_mutation_leaves_earlier_decisions_identical`); fee
applied twice (`test_fifo_partial_sweep_and_cancel`, fee account conservation); same-price queue
out of order (`test_fifo_partial_sweep_and_cancel`); volatility by event count; A–S spread mistaken
for half-width (`test_as_half_spread_is_half_width_and_zero_risk_limit`). None of these was found
to be present; they are listed as what was checked, not as incidents.
