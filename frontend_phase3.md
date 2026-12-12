# Frontend build brief, Phase 3: the learned policy

The backend is finished and the data is already in `frontend/public/data/phase3/`. This brief and
[docs/FRONTEND_DATA_PHASE3.md](docs/FRONTEND_DATA_PHASE3.md) are the whole contract. The Phase 2 brief is [frontend.md](frontend.md): its one rule, stack, design
and unit conventions still apply.

## What the new section must tell a reviewer

Phase 3 trained a policy, S5H, that picks one of 12 quoting behaviours every 250 ms. In order of importance:

1. It earned **+6.8 ticks** per episode over the frozen S4 (95 % interval +4.8 to +8.8) and passed all eight promotion clauses.
2. That result has **four limits**, and they get the same prominence as the headline.
3. It mostly does what S4 does. It changes S4's quote in **19 %** of decisions, nearly always to something more cautious.
4. The test was run once, after everything was locked.

A reviewer who reads only the first screen should come away with both 1 and 2.

## Starting point in `frontend/`

This describes the code before the Phase 3 work; all pages below are now built.

Built at the time: app shell, theme, data loader with zod errors, forest plot, Verdict page, one Playwright spec. All other Phase 2 pages are
placeholders. Keep this code and extend it. (`frontend.md` says to replace old contents; that refers to an earlier attempt.)

* The existing `IndexDataSchema` and `VerdictDataSchema` accept the Phase 3 files, but zod drops the new fields. Extend them.
* `PoliciesDataSchema` rejects the Phase 3 file, because it has no `markouts`. Write a Phase 3 schema.
* `forest-plot.tsx` colours rows from `ci_seed_cluster`. For Phase 3 use `reading` and `survives_adjustment`, and set the axis from `plot_domain`.
* `VerdictPage` says "300 episodes" in a tooltip. Phase 3 has 1,000; take it from `n`.

## Navigation

Two labelled sidebar groups: **Phase 3: learned policy** first, then **Phase 2: analytical policies**. Phase 2 routes and `#/` stay as they are. New routes:

| Route | Page | Files |
|---|---|---|
| `#/phase3` | Verdict | verdict, policies |
| `#/phase3/policies` | Policies and regimes | policies, regimes, distribution |
| `#/phase3/behaviour` | What it learned | behaviour |
| `#/phase3/robustness` | Robustness | robustness |
| `#/phase3/training` | Training and selection | training, selection |
| `#/phase3/h2h` | Head-to-head | h2h |
| `#/phase3/episodes/:id?d=` | Episode explorer | episodes/* |
| `#/phase3/safety` | Safety and provenance | safety, provenance |

## Pages

1. **Verdict.**
   * Headline card, with the four `limits` in the same card or directly beside it, visible without scrolling at 1440 x 900.
   * Promotion checklist: clause, observed, required, pass.
   * Forest plot of `primary` and `secondary`. Print `mean [ci]` and `p_holm` for each row. Grey out rows that do not survive adjustment.
   * Four comparison cards for `s5h` against `s4_joint`: mean P&L, J, RMS inventory, worst 5 %.
2. **Policies and regimes.**
   * Sortable table. Badges: promoted, incumbent, learned, infeasible. Show `note` on the `s6r` row: it scored higher than the champion and readers will ask why it
     was not chosen.
   * Scatter of mean P&L (y) against RMS inventory (x), one labelled point per policy. It shows why S4_tuned is not simply better.
     Leave out `bandit` and say so.
   * Regime heatmap of `vs_baseline`, with stress badges.
   * Histograms: P&L by policy (choose up to two to overlay) and the paired difference with a line at zero.
3. **What it learned.**
   * Lead with `vs_incumbent`: a 19 / 81 split bar, where the overrides go, and the override rate by regime.
   * Below it, a stacked bar of recorded behaviours per policy with its `note`.
4. **Robustness.** One row per arm: description, P&L of both policies, and the interval of champion minus baseline on a shared axis.
   A selector switches the champion for another learned policy. Show `note`.
5. **Training and selection.**
   * Step diagram from `selection.steps`.
   * Learning curves: five thin lines per arm, as small multiples on a shared y-axis, with `curve_note`.
   * Per arm: the five networks' test P&L as dots and the combined policy as a larger mark.
   * Tables: pilot, forms per arm, champion choice, S4 tuning. Title each one "validation scores".
6. **Head-to-head.** Matrix of bot by opponent: mean difference with interval, and W/T/L. Mark cells where the mean is positive but losses exceed wins
   (S5H against `tight`). Badge unseen opponents. The delayed-cancel scenario is a separate table.
7. **Episode explorer** (the centrepiece; build it so Phase 2 episodes can use it later).
   * Regime picker, then S5H and S4 side by side or overlaid: same market, different policy.
   * Synchronized charts: price with resting quotes and fills; inventory with the position limit; marked wealth. Hidden fundamental off by default.
   * **Behaviour strip** for S5H under the price chart, from `behaviour.segments`. Mark override segments strongly and the rest faintly.
   * Decision slider and chart click. The panel for a decision lists `rlChoice.options` as horizontal bars (score in ticks), with the chosen one and S4's marked, and a
     sentence from the flags: "Kept S4's quote" or "Changed S4's quote to: Cautious (S2)".
   * "Next override" and "previous override" buttons.
   * Order book and fill detail panels as in `frontend.md`, page 7.
8. **Safety and provenance.** All-clear banner, counters by policy and by stress arm, latency against the budget, the lock record, and `provenance.notes` verbatim.

## Design additions

* Teal and violet stay reserved for bid and ask. Use one further accent for "learned policy" and neutral grey for S4, everywhere.
* Twelve behaviours do not need twelve colours: group them as cautious (the `s2_fee*` ids), forecast (`s3_*`), aggressive (`s4_*`), withdraw and keep. Give the exact name in the tooltip.
* Use `behaviour.labels` for names. First use of an id on each page carries its description in a tooltip.
* Interval crosses zero: write "inconclusive", never "no effect" or "equal".

## Acceptance

* `npm run lint`, `npm run build`, `npm run test:unit` and `npm run test:e2e` pass, including the existing Phase 2 spec unchanged.
* One Playwright smoke test per new page: no console errors, no requests outside the app, no failed responses. Screenshot each page in light and dark and look at them.
* A corrupted Phase 3 file shows the file and field name; Phase 2 pages still work.
* Usable at 1440 px and 390 px wide; tables scroll inside their own container.
* No statistics computed in components. Looking up, sorting, filtering and formatting are fine.

Values to check in tests:

| Where | Expected |
|---|---|
| Verdict title | Learned switching beats the frozen S4, modestly |
| Primary contrast | +6.8, interval +4.8 to +8.8, 1,000 episodes |
| Limits | four shown |
| Promotion clauses | 8 of 8 pass |
| `s5h` / `s4_joint` / `s4_tuned` mean P&L | +96.1 / +89.3 / +98.7 |
| `s5h − s4_tuned` | −2.7 [−5.1, −0.4], Holm p 0.165, shown as not surviving adjustment |
| Overrides | 19.0 % overall, 42.3 % in `thin` |
| Robustness, randomized markets | −0.9 [−3.4, +1.7], inconclusive |
| `s5h` against `tight` | 62 wins, 78 losses |
| Episode `balanced-s5h` | 118 fills, terminal P&L +123.2 |
| Episode `trend-s4_joint` | 79 fills, terminal P&L +171.5 |
