# CHECK 4 · Final debugging and experiment addendum

Use with [the protocol](CHECK4_PROTOCOL.md) and [the recorded diagnostics](CHECK4_DIAGNOSTICS.json). This is a pre-freeze design review. The study has **three eligible challengers at most**. No new selector, learned parameters, gate changes or confirmation retries. The extra tests target failure modes that could change the result or the explanation.

## 1. First preserve the evidence

Before changing source, archive and hash the actual CHECK 3 workspace inputs, ignored evidence, original claims and reports. Keep a copy of the original Python source, including uncommitted files. The CHECK 3 source snapshot changes when new modules appear under the package. Preserve the original archive for historical reproduction. Do not edit its hashes.

Run from the repository root with the existing environment.

```bash
PYTHONPATH=src .venv/bin/python scripts/check4_probe.py --archive
```

[This probe](../scripts/check4_probe.py) uses fabricated private messages and the old row checker. It plays no episodes. Without `--archive` it works without the ignored study directory. Its output describes what happened. A zero process exit does **not** certify the engine. Convert the following examples to assertions in the CHECK 4 tests. The legacy row probes should continue to describe the legacy checker.

### Reproduced findings

On both sides, start with an acknowledged one-lot order at 100 ticks. The local post-only contract uses a 10-subtick maker fee. These are injected contradictions, with no evidence that the simulator emits them in normal play.

| Fixture | Current behavior | Required local behavior before evidence |
|---|---|---|
| Buy fill at 101 or sell at 99 | Ledger changes without incident | Reject worse-than-limit fills before booking. Local resting fills should match order price exactly |
| Fee 55 instead of 10 | Wrong cash booked | Validate signed total fee against local role and quantity, including rebates |
| Successful cancel, cumulative 0, then unseen fill | Books a lot after releasing exposure | Quarantine contradictory execution. Preserve cash and inventory, block new quotes and reconcile |
| Cancel reports cumulative 1 before its earlier fill arrives | Delayed fill books correctly | Preserve this case. Keep the reservation until the report is accounted for, apply it once and ignore an exact duplicate |
| Rejection after positive ack, or cancel response without a cancel request | Releases a live reservation | Detect contradictory transitions and retain conservative reservation pending reconciliation |
| Snapshot with known CID but price 110 | Records `audit_ok` | Check immutable price, side and quantity before audit or adoption, reject inconsistent rows atomically |
| Row with `hard=.9`, `clean="False"`, `checks=True`, negative lots, uptime 1.5 or inconsistent P&L | Each individually passes legacy structural and safety checks | Fail closed in the CHECK 4 reader before integer coercion, scoring or aggregation |

**Repair scope.** Add focused failing tests first. Inspect `agent/engine.py` private validation, `agent/orders.py` lifecycle, `agent/ledger.py` deduplication and the exact local exchange contract. Preserve documented cross-channel reordering, fill-before-ack, historical watermarks and snapshot adoption. A different official price or fee convention needs explicit adapter normalization. Do not impose local-only assumptions on an unknown venue. Snapshot rows with authoritative cumulative fills must be reconciled against their own watermark, not a later ledger. Never release a pending order on the strength of an inconsistent message. Use existing incident/recovery behavior, no blanket catch. Keep valid event behavior identical. Verify historical parity via existing fixtures without reopening previous test panels. If a repair changes valid actions, stop and report the divergence before making performance claims.

**Archive cross-check.** All 428 files matched the stored manifest. Across 9,760 episodes and 16,160 player rows, the additional type, safety, fee-total, volume, cash-score conversion and wealth decomposition checks passed. Aggregates cannot establish each individual execution price or ordering. Event-time peak inventory exceeded the sampled peak in 119/960 C and 99/960 H core matches. Mean per-episode exact RMS from √(∫q²dt/T) was 2.3545 vs 2.0262 lots. The +0.3283 difference still exceeds .25. Retain the original sampled RMS gate and show event-time exposure separately.

## 2. Mandatory debugging before development

**Evidence and evaluation**

- New row validator per player. Use exact `bool` flags, nonnegative integer counters excluding booleans, positive checks, integer subticks, finite required floats, bounded fractions and consistent units. Check every counter before summing. A negative value cannot offset another row's failure. Reject absent or empty evidence. Confirm one-lot maker-only accounting, fees, event-time peak ≤Q, ledger and terminal identity. Separate optional null markouts from missing required data.
- Exercise flow collisions all the way through task construction, resume, shard identity, row reader and reporting. Require 20,480 unique final tasks and **35,840 player rows**. Test swapped labels, a dropped reversal, a foreign row, a stale shard, duplicated seed draws and zero valid opponents. Use the full recorder digest in new evidence and pin role-specific hashes separately. A venue digest by itself cannot identify the policy.
- Record the exogenous plan digest before participants act. Within matched policy/seat comparisons compare plans and role latencies, never require identical endogenous fill paths. For the pi20/pi50 pair verify identical attempt timestamps and nested informed opportunities. Their transformed plans intentionally differ. Keep the two samples paired by seed when bootstrapping the flow interaction.
- Check actual latency objects. Base submit/cancel is 2 ms. The slow-cancel role adds 300 ms. Slow feed makes book and trade 25 ms. Scenario cancel delay and jitter come in addition. Local thin contributes 800 ms even without the extra role tag. Self-play symmetry applies only with equal latencies. Use standalone fresh instances, same inputs, swapped seats and a renamed deterministic policy as negative controls for identity leakage.
- `check3_evidence.run_tasks` checks deadlines when writing completed chunks. With chunk size 24 its 40-episode pilot would use only two chunks. Use small smoke chunks across the actual worker pool. Measure launch, slowest worker, tracing and statistics. Bound queued work, check monotonic time between episodes, leave drain time, and simulate an interrupted run. A partial stage cannot pass. Only a byte-identical resume may continue within the same budget.
- Treat stage labels, thresholds, release IDs and manifest parameters as immutable. Test each gate at equality and just outside. On 21 ordered profits beginning −10, −4 with all others higher, legacy ES5 is −7 and fractional ES5 is −10.2/1.05 ≈ −9.7143. Use each estimator consistently throughout its bootstrap. Reject adjusted statistics computed from old rows in a fresh decision.

**Supervisor and execution**

- M/MP need independent observation builders even with history=1. `ObservationBuilder` contains previous quotes, lagged moves, fill summaries and slow variance. Verify forced H and forced C against the actual parents across a full episode and an injected gap. Preserve each builder's epoch semantics. Count release clocks only when the policy receives an eligible view. Test both threshold edges, skipped clocks, repeated overlap, two pending orders on one side, opposing orders and the drain. Never pass a child action ID through the other child's menu.
- Compare effective quotes, actual commands and fills separately. A pre-decision handoff cannot prevent the first new overlap created by that very decision. Log trigger, pre- and post-reconciliation reachable intervals, new overlaps while still in C, H choices that still enlarge risk, and actual time above five lots. Compute the latter from event intervals. A high switch count alone proves nothing. Never claim MP enforces a cap.
- `check3_trace._Watch` counts reports arriving while a cancel is pending. Split by **venue execution time** before, equal to or after the cancel request using order and fill IDs. Count each execution once. Include cancelled requests that lost the race to a fill. Do not infer all cancel latency from the subset of acknowledgements received while still pending.
- Wrapper stats must surface `nonfinite_withdraw` under the exact key the runner checks. Inject a nonfinite active output and an invalid inactive observation. Force a withdrawal, with a visible failure. Keep shadow scoring passive, use no extra observations or RNG draws and benchmark the deployable path separately. Compare tracing on/off full actions and recorder hashes.
- The venue sweep and ledger reconciliation are different checks. Record resting and active counts before sweep, active after drain, post-cutoff attempts, residual inventory and liquidation stress adjustments. Verify the final cash and inventory reconciliation independently of the sweep. Never count the venue's sweep as a policy cancel. Keep the established treatment of accounted residuals.
- Verify that the exact selected artifact loads in the clean sample, match runner, event replay and offline container. Check that a changed child hash or missing asset aborts. Recorder replay validates the venue command stream. Also rerun policy inference from identical delivered events and verify the emitted commands. Leave H and old release paths intact until a separate release decision.

## 3. Extra experiments with a hard cap

**Do the analyses below from already planned rows.** They need no extra episodes, new eligibility tests or tuning.

1. **Does the gain survive different opponents?** Show the core and weak ΔX, ΔD, ΔW excluding each rival and each regime in turn. Show both seats and separate trend directions using evaluation-only metadata. Report weak results without the easy val_s1 opponent and without the H copy. Report leave-one-seed-out extrema for ΔX and ΔES5, plus the number of distinct seeds contributing to each tail. Never drop outliers from the gate.
2. **What paid for the gain?** Split ΔX into execution edge, inventory revaluation and liquidation residual. Break execution edge into volume and per-lot contributions with `attribution.volume_edge_split`. Show lots, informed edge, time beyond five lots, maximum drawdown and change in action count. Compare M−C and MP−M on complete shared paths. A risk benefit with lower absolute profit remains a tradeoff.
3. **How fragile is the ranking to costs?** Holding trades fixed, compute X′=X−f×maker_lots−m×(orders+cancels) in ticks for f∈{0,.05,.10} and m∈{0,.01,.05}. Apply the same charges to both participants before recalculating match points. Use integer subticks. Keep exact terminal liquidation and existing fees. Show changes in ranking only. These are accounting sensitivities, not reruns under new fees. CHECK 3 C sent about 112.51 more orders plus cancels than H per core match. An extra .05 tick/message would remove about 5.63 ticks from its 17.83-tick advantage on those paths.

### Optional paired diagnostics · maximum 1,024 episodes

Choose both, just D1, or neither **before development**, solely from supported paths and measured headroom. Freeze their task lists. Reserve separate proposed seeds 914001–914016 for D1 and 915001–915016 for D2, following the same collision checks. No change to the confirmation size or any performance gate. Run only after recording the development verdict, with enough time remaining for the full confirmation, verification and buffer. Do not revisit ranking using these outcomes. A real safety defect still blocks release. If time is inadequate, skip the optional block and record why. No partial economic interpretation.

**D1 — separate background size from cancel delay.** On balanced, use `p4_run.Task` with `flow=pi20` or `flow=thin_book`, `perturb=none`, each crossed with normal or focal-only `slow_cancel`. The existing flow transform holds attempt intensity and informed share fixed. The background maker's first-level order size changes from 5 to 2, and focal base cancel delay changes from 2 to 302 ms. All four cells run solo and vs Tight in both seats. Use H, C, M and MP if present. Maximum 16 × 4 policies × 4 cells × 3 contexts = 768. Verify plan inputs actually differ only on intended dimensions.

For policy i and each context let Y be a seed's realized profit, averaging seat twins in competition. Compute Iᵢ=(Y_small,slow−Y_small,normal)−(Y_normal,slow−Y_normal,normal). Report I_MP−I_M and paired changes in raced executions, overlap and RMS. Also inspect the direct MP−M difference in each cell. A negative interaction means the added latency hurts more at lower background size. A near-zero effect with rare overlap is inconclusive. These 16 seeds explain a mechanism, with limited precision.

**D2 — reversal and changing-market behavior.** Run existing `jump_reversal` and `shift`, nominal vs Improver in both seats, same four focals. Maximum 16 × 4 × 2 × 2 = 256. For each report drawdown, worst inventory, time spent in H, returns to C, profit and points. For shift report how many paths actually changed regime, since adjacent draws may repeat. Report intervals with the same seed as the resampling unit within each diagnostic panel. No regime labels in policy input. Use separate statistical RNGs derived deterministically from the development statistics seed and panel name, recorded before use.

Base full study is 32,384 episodes. Maximum with both diagnostics is **33,408**, excluding debug and parity. Neither optional panel earns promotion. Prioritize private-report validation, complete evidence, executable parity and confirmation. Drop diagnostics first if needed.

## 4. Prompt for Claude Code

> Read `check4.md`, `docs/CHECK4_PROTOCOL.md`, `docs/CHECK4_FINAL_AUDIT.md`, `docs/CHECK4_DIAGNOSTICS.json` and `CHECK3_RESULTS.md`. Use the protocol and audit as the final pre-freeze design. Check the actual deadline, working tree and seed registry first. Preserve concurrent changes and archive CHECK 3 before editing package source. If CHECK 4 already opened, honor its frozen protocol, skip amendments on spent splits and report any conflict.
>
> Run `PYTHONPATH=src .venv/bin/python scripts/check4_probe.py --archive`. Write regression tests first. Fix reproduced local private-report, evidence, task-key and timing defects narrowly. Prove valid-input parity. Build H/C and the two specified handoffs only if they pass deployment checks in time. Freeze the candidate set, role mappings, configuration, hashes, budgets and fresh seed claims before their respective runs. Keep one independent risk gate and all old artifacts intact.
>
> Execute development, seal at most one challenger and run one full confirmation only if every prerequisite passes. Do the row-only robustness analyses. D1/D2 are optional, predeclared and diagnostic only. Never tune from their outcomes or the confirmation. If a stage fails, close the dependent stages and complete independent checks and reporting. Verify the exact candidate in a clean offline sample and container. Write `CHECK4_RESULTS.md` with commands, hashes, paired intervals, every failure, unresolved risk, release eligibility and an explicit decision. Keep S5H as the default pending separate authorization. No publication, submission, retraining, additional search or deadline overrun.
