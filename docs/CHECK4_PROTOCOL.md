# CHECK 4 · One final selection study

**Recommendation — keep S5H as the default.** Give unchanged c4 and one narrowly defined inventory handoff a chance to displace it. Test whether switching sooner when pending cancels overlap other same-side exposure adds value. Neither wrapper waits for cancels or prevents new quotes. Spend the remaining budget on a fair confirmation and a reproducible executable. End the research here, including on a negative result.

**Status — proposed protocol for Claude Code.** The [brief](design-history/check4.md) supplies a five-hour planning envelope. The actual cutoff and organizer ruling remain unverified. No CHECK 4 simulation, reservation, release or submission has occurred. The numbers below are historical or explicitly proposed. Freeze an implementation manifest before opening any new evaluation seed.

**Final review before implementation.** Read [the debugging and experiment addendum](CHECK4_FINAL_AUDIT.md) alongside this protocol. It specifies mandatory correctness tests, two optional diagnostic panels and the Claude Code prompt. It leaves the candidate rules, selection criteria and confirmation sample unchanged. Use it only before a new study is frozen. If any split has opened, protect its original protocol and claims.

## 1. Why these are the last experiments

I checked all 428 files against the CHECK 3 manifest, the local source stamp, task digest, 9,760 stored episodes, 16,160 bot rows and seat/safety checks. [Machine-readable diagnostics](CHECK4_DIAGNOSTICS.json) include exact raw and canonical hashes, figures by regime and the 40-seed paired bootstrap. These are exploratory comparisons on already examined development data.

| c4 minus S5H | Estimate | Descriptive 95% interval |
|---|---:|---:|
| Core profit, ticks per match | +17.83 | +14.65 to +20.93 |
| Core margin, ticks | +21.24 | +16.77 to +25.73 |
| Core points, percentage points | +3.80 | +0.73 to +6.88 |
| Core RMS inventory, lots | **+0.333** | **+0.274 to +0.392** |
| Core profit excluding trend, ticks | +7.11 | +4.44 to +9.77 |
| Weak points excluding val_s1, percentage points | +0.94 | −5.31 to +7.50 |
| Solo stress ES5, ticks | −4.58 | −24.24 to +15.42 |

**The biggest constraint the headline table misses is competitive inventory.** C breaches the proposed +0.25 RMS limit on this panel. In trend it earns +49.99 ticks, comprising −5.75 execution edge, +55.29 inventory revaluation and +0.46 liquidation residual. Trend contributes 1.109/4 = 0.277 lots of the total 0.333 RMS increase. Holding other regimes fixed would require cutting the trend difference by about 0.33 lots. Removing trend entirely still leaves a positive mean gain. Test whether a partial handoff can keep that gain while shortening large inventory excursions.

**Thin markets have two distinct outcomes.** In competitive thin, C earns +13.61 ticks and trades 22.38 extra lots. In stressed solo thin, C trades 35.70 extra lots but loses 18.24 ticks, including 12.94 ticks of additional loss on informed fills. Pending-cancel fill reports average 67.9 versus 59.1. Nominal thin already adds 800 ms to cancels, and both thin and trend include informed flow. Thin is a bundle of conditions. A blanket switch on low depth could discard C's competitive edge. Use observable exposure and overlapping commitments instead. These associations do not establish that switching helps.

[Phase 4](PHASE_4_REPORT.md) still rejects C on solo tail risk. [CHECK 3](design-history/CHECK3_RESULTS.md) still rejects both one-tick arms. No recycling either gate or its seeds. Skip new training, count refits, queue tracking, static Q cuts, VWAP penalties and threshold searches.

## 2. Freeze these candidates

Use [the Phase 4 instrument and simulator](../configs/research-phase4.toml), per-bundle engine parameters, 150 s, 250 ms clocks, one lot, Q=10, 100 subticks per tick, fees 10/20 subticks, exact `local_v2` liquidation. Pin both hash types in [the JSON](CHECK4_DIAGNOSTICS.json) under `bundles`. Verify with `load_bundle(path, cfg.instrument)` and reject discrepancies.

| ID | Role | Canonical SHA-256 |
|---|---|---|
| H | S5H, incumbent | `9375a0843abcd3f62c8b8f7e94d15ad7dd9abe6adc43f11ebdebd1a69108f6a0` |
| C | c4_quantile, selectable unchanged | `114ee0b2282af606abf40b878e56febdc3334875b2f1a297c5129af8b0ae463e` |
| A | S4_tuned, development control | `20ab692327ec748f117809605c834e54179d12a66fefdd6dc45004889859e5ba` |
| B | S2_fee, development control | `bc476a8ad2cbb822b91d865e706c398c7a1d53f52df01e6df6a34e3875b06343` |
| M | Inventory handoff, selectable if packaged | H + C + fixed rule below |
| MP | Same handoff plus overlapping cancel trigger | M + one Boolean condition |

H and C have identical outer AgentCfg, V1 schema, history=1, 12 actions and fill counts. Both use five networks, no competition tracker and require depth 3, trades, fills and snapshots. Their S4 child (γ,min_gain) differs, H (.008,.02) versus C (.006,0). H uses an ensemble advantage gate with c=1 and zero margin. C selects by mean. Network scales and means differ. **A shared engine is justified. A shared menu, feature vector or action index is unsafe.**

### Exact policy for M and MP

Use two fresh `CatalogPolicy` instances in one policy with `needs_context=True`. Each receives the same delivered `View`. Compute from the **pre-decision** ledger and Context only, including SENT, LIVE and CANCEL_PENDING lots.

```text
lo = q − ctx.ua                       hi = q + ctx.ub
r  = max(abs(lo), abs(hi))
overlap = (ctx.pend_b > 0 and ctx.ub >= 2) or
          (ctx.pend_a > 0 and ctx.ua >= 2)
danger = r >= 5 or (variant == MP and overlap)

initial mode = C, clear = 0
on epoch change reset mode and clear before applying the rule
if danger: mode = H, clear = 0
else if mode == H:
    clear = clear + 1 if r <= 3 and (variant == M or not overlap) else 0
    if clear >= 2: mode = C, clear = 0
otherwise stay in C
```

Five lots is half the hard limit. The two-lot release gap and two consecutive eligible clocks limit rapid switches. These are fixed design choices. The bound follows from all outstanding sells filling at one extreme and buys at the other. At q=3 with two executable buys the upper endpoint is 5 even if one cancellation has been requested. At q=0 with one live and one pending bid only MP enters H. The handoff imposes no hard limit at five. H can still add risk. Never release reservations, submit extra cancels or assume H makes the position safe.

Call each child's `observe(v)` exactly once per eligible clock to keep both histories current. Run `selector.choose` and `act` only on the selected child's own choice. Both network modes are deterministic. No second `quote` call. Pass the resulting whole quote through the original `AgentEngine.finish` once. Preserve drain, post-only, gate, credit, sequencing and recovery. A required nonfinite input or numeric fault yields counted withdrawal and disqualifies the run. Missing resources or unsupported schemas abort startup. No hidden labels, actual latency parameters, identity, seed, opponent ledger or future fills enter the policy.

On development, shadow-score the other child on its already built menu in a passive observer. Verify tracing preserves the digest. Count different effective quotes after caps and aliasing, H-mode occupancy, switches, time with |q|≥5, overlap, raced fills and messages. Require ≥100 different effective quotes vs C across ≥10 seeds for either wrapper. MP must also make ≥50 different effective choices vs a shadow M mode on the **same MP history** across ≥5 seeds. This measures activation. Estimate actual benefit from whole-policy paired runs M−C and MP−M. Never splice trajectories.

## 3. One fixed experiment

Use market seeds as clusters. Proposed inclusive reservations under `check4-v1` are debug 910001–910040, development 911001–911032, confirmation 912001–912160, statistics 913001–913002. Locally the last CHECK 3 reserve ends at 818005. Its pilot, validation and final stay sealed. Recheck all histories and register before use. No assumption of freshness from a large number.

| Panel per focal per seed | Exact cells | Episodes |
|---|---|---:|
| Core | balanced, trend, thin, queue_pressure × four rivals × both seats | 32 |
| Solo nominal and randomized | each of all seven `TUNE_REGIMES` once with `perturb=none`, once with `stress` | 14 |
| Competition stress | thin with focal slow_feed and queue_pressure with focal slow_cancel, both with stress perturbation × four rivals × both seats | 16 |
| Confirmation-only flow | solo balanced, `flow=pi20` and `pi50` at the same 2.1 attempts/s | 2 |

Rivals are `phase4.rule_bots` Tight, Improver, val_s1 and a separate H instance named `opp_h` for **every** focal. Use independent policy state and owner IDs. Include H versus itself with both seat orders. On nominal core self-play only, validate zero mean self-margin and .5 points over each pair of seat swaps for deterministic identical copies. The asymmetric stress panel gives the focal a different latency, so this identity need not hold there. Keep latency attached to focal role. Never pool stress or solo into core. Weight seeds and cells equally within panel. Weak means thin and queue_pressure. Report results without trend and without val_s1 to reveal concentration.

Six focals × 32 × 62 = **11,904** development episodes. If M and MP cannot both clear the integration time box, omit both before development and run H/C/A/B (7,936). If only H/C fit, run 3,968. Lock the slate before any development result. Exactly one challenger vs H × 160 × 64 = **20,480** confirmation episodes. Fixed N. No resizing, second finalist or fresh tuning after opening.

### Decision rules

For matched cell k and seed s, X is own terminal ticks, Y opponent ticks, D=X−Y, W=1 for positive integer subtick margin, ½ for zero, else 0. Δ always means challenger minus H. Compute ΔD with each policy's actual rival result. Lower ES5 is the average of the worst ceil(.05n) episode X values per panel, consistent with Phase 4. Also report fractional ES5. All three main final panels have integer tail sizes. Compute ES separately before subtraction. RMS is the mean of episode RMS values.

1. **Evidence first.** Require complete expected cells and twins, exact hashes and integer outcomes, all participants safe, checked, conserved, clean, finite and scorable, no invalid orders, unaccounted terminal exposure or integrity incident. Count post-only would-cross rejections separately. Any failure invalidates the stage. If H misses an absolute requirement, stop for diagnosis.
2. **Feasibility in core, solo nominal and solo stress separately.** Mean X>0, ES5≥−200 and ΔES5≥−5 ticks, RMS≤3 and ΔRMS≤.25 lots, uptime≥max(.50,.90×H), mean lots≥.90×H with positive denominator. Each solo ΔX≥−2. Report uncertainty on each. These are point gates. An interval crossing a risk limit leaves residual uncertainty and cannot establish risk equivalence.
3. **Competitive safeguards.** Core ΔX≥2, ΔD≥−2, ΔW and weak ΔW each ≥−.02. Require ΔD≥2 or ΔW≥.02 as descriptive corroboration. Require core excluding trend ΔX≥0. For competition stress require ΔX≥−5 and ΔW≥−.05. In confirmation require ΔX≥−5 at pi50 and (ΔX_pi50−ΔX_pi20)≥−5. Stress cells remain separate diagnostics with these vetoes.
4. **Development only.** Include H at zero in the feasible comparison set. Exclude controls A/B. Scale core improvements as u=(ΔX/10, ΔD/10, ΔW/.05, ΔES5/5, weak ΔW/.05). Drop dominated challengers. Minimize Rᵢ=maxₖ(maxⱼ uⱼₖ−uᵢₖ). This is maximum regret for linear weights on the simplex because an extreme weight concentrates on one axis. Require R_H−Rᵢ≥.20. Ties within 1e−12 favor larger worst ΔES5 across the three main panels, then C, M, MP. No qualifier ends the study.
5. **Confirmation only.** Reapply all point gates and require the lower end of the paired two-sided 95% interval for core ΔX>0. Require one-sided 95% lower bounds ≥−2 for ΔD and ≥−.02 for both point differences. No reranking. Report any missed condition even when the profit test passes.

Use 10,000 common whole-seed bootstrap draws with replacement per stage, statistics seeds in order, empirical quantiles by linear interpolation. Recompute nonlinear metrics preserving duplicate clusters. With historical paired SD 10.12 ticks, 160 seeds give approximate 80%-power detectable profit difference 2.24 ticks versus zero (2.802σ/√N). At equal true weak points, historical SD .172 suggests roughly 457 seeds for 80% power against −.02 using a one-sided test. The budget can reject useful policies through uncertainty. Keep the guardrails. There is one superiority claim. Never describe these gates as proof of tournament dominance.

## 4. Claude Code execution order

**Minute 0–25.** Verify the actual deadline and freeze status. Stop simulations by the earlier of minute 210 or cutoff minus 90 minutes. Finish packaging by minute 240 or cutoff minus 60 minutes. Leave the last hour untouched. Archive ignored `runs/check3/v1`, its source snapshot, raw shards, registry and reports locally before adding package files. HEAD is `7ccddba7c3f3c7bd3810c2bd9f7e4b22be838bd2` plus uncommitted CHECK 3. The verified CHECK 3 input stamp is in the JSON. A commit ID alone cannot recreate this tree.

**Minute 25–75.** Build a small `evaluation/check4.py`, versioned config, row-only decision function and tests. Reuse `p4_run.Task`, `check3_trace.play`, `check3_rows`, `check3_stats.Draws` and `check3_evidence.Claims` selectively. Three specific traps need tests.

- CHECK 3's Cell omits flow. Enumerating this final panel with its old keys collapses 320 of 20,480 tasks. Include flow in task hash, identity and stored row validation for pi20 vs pi50. Verify `row.cell`, regime and expected task agree. Replace hardcoded three-rival filtering. CHECK 3 Draws.es uses fractional tail mass. Implement a separate ceiling-count bootstrap for the legacy gate and test both on 21 episodes. Test missing/duplicate twins, swapped focal IDs, mixed panels, ties, invalid rival, all-invalid, mismatched digests and resampled ES multiplicities.
- The inventory scanner records CSV maxima and some interval endpoints. Scan actual distinct seeds and full declared ranges, including other registries. Exclude only the current proposal from its own conflict scan. Reserve under one lock. Verify returned blocks are complete, disjoint and exactly expected before opening. On collision stop and reissue the protocol before play. Spend each split before its first episode. Bind source including untracked files, dependencies, config, factories, resources, thresholds and task order. Reject partial claims, mutation or nonidentical resume.
- `evaluation/submission.load_bots` expects a learned first bundle, Docker currently copies H only, and `BotSpec.factory` alone does not support release. Build a separate pinned composite manifest/loader for M/MP with rules, H/C hashes and schema checks. Prove the same policy path works in sample, match, replay and offline container. Keep old loaders strict. Test forced H/C parity, epoch reset, overlapping orders on both sides, nonfinite handling, identical observable prefixes with changed hidden truth, malformed resources and one failing fixture per gate.

Use 40 debug episodes in parallel. For each of the first five debug seeds run C and the costliest available wrapper (H if omitted) against opp_h on trend and delayed thin in both seat orders. Time stress solo and benchmark checks separately on remaining debug seeds. Verify deterministic replay. Measure full checks-on decision p99 ≤1,000 μs over five separate debug runs per selectable policy and record maxima, RSS, throughput and cold sample time. Forecast 2× measured wall seconds per episode × planned episodes plus measured statistics and packaging time. Shrink only by the preset development slates. If confirmation cannot fit, stop. Freeze a new source hash after implementation. Never substitute the historical hash.

**Minute 75–135.** Run development, save every result and seal the selected policy once. **Minute 135–210.** Run confirmation only after a pass and time check. **Minute 210–240.** Recompute from rows without simulator imports, verify the exact candidate in a clean offline runtime without Torch, cold one-command build and run under 180 s. Recheck the H demo and rollback. Archive artifacts and report `CHECK4_RESULTS.md` with full manifest, tests, all intervals, activity, attribution, latency, coverage, failures and remaining uncertainties. Interrupted evidence stays spent and incomplete.

**Release boundary.** H, C, M, MP and A depend on fitted counts. B has no fill table, zero β and zero loss weight, but its policy still needs eligibility review and a separate executable path. It is not an automatic substitute. Resolve allowed estimators, actual adapter and submission freeze separately. Report research disposition and eligibility on separate lines. Keep the current default unless the one finalist passes every gate and a release is authorized. No coordinator message, publication or default change is part of this research plan.

### Research basis

[Glasserman and Yao](https://doi.org/10.1287/mnsc.38.6.884) motivate common random streams and measuring paired variance. [Cameron and Miller](https://cameron.econ.ucdavis.edu/research/Cameron_Miller_JHR_2015_February.pdf) explain resampling intact clusters. [Acerbi and Tasche](https://arxiv.org/abs/cond-mat/0104295) explain why tail conventions matter for discrete outcomes. [Cawley and Talbot](https://jmlr.org/papers/v11/cawley10a.html) motivate separating selection from evaluation. The handoff triggers, margins, time boxes and panel weights are local proposals. None of these sources validates those choices.
