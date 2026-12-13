# Frontend build brief: AegisMM Inspector

Written for: the coding agent (Antigravity) that builds the UI. The backend is finished; this brief and
`docs/FRONTEND_DATA.md` are the whole contract.

## What it is

A read-only inspector for a synthetic market-making research project. Reviewers use it during a technical defense to
see (1) the honest verdict with uncertainty, (2) risk and safety evidence, and (3) how individual quotes and fills came
about, in ticks. It is not a trading app: no order entry, no live data, no accounts.

## The one rule

**The UI computes nothing.** Every number, interval, colour decision input and headline sentence is already in the JSON
(`make frontend-data` writes it to `frontend/public/data/`). Display values; never re-derive statistics, P&L, intervals,
markouts or quote steps. If a needed value is missing, stop and ask for a backend field instead of computing it.

## Data

Read `docs/FRONTEND_DATA.md` first. Start from `data/index.json` (refuse to render if `schema_version !== 1`); section files
are `verdict, policies, regimes, safety, h2h, models, provenance` (`.json`), and each episode lives in
`data/episodes/<id>/{episode,series,fills,quotes,decisions}.json`. Validate every file at load with zod schemas written from
that reference; on failure show which file and field failed, never a blank screen. Units: ticks, lots, seconds.

## Stack (use exactly this, nothing heavier)

* **Vite + React 19 + TypeScript** (strict mode), npm.
* **Tailwind CSS v4** and **shadcn/ui** (Radix primitives) for Card, Table, Tabs, Badge, Tooltip, Select, Slider, Switch,
  Alert, Separator, Skeleton and the sidebar/nav. **lucide-react** icons. Light and dark themes via shadcn's theme
  provider (class strategy, follows the system by default).
* **Recharts** through shadcn's `chart` components for every chart (bars, lines, scatter, error bars). Synchronize the
  episode charts with a shared `syncId` and a shared x-domain.
* **TanStack Table** via shadcn's data-table pattern for sortable tables.
* **React Router** with a **HashRouter** (static hosting, deep links like `#/episode/s4_joint?d=120`).
* **zod** for runtime validation of every JSON file.
* Plain `fetch` for data (no data-fetching library). No global state library; React context + URL params.
* **Vitest + Testing Library** for unit tests, **Playwright** for one smoke test per page. **ESLint + Prettier**.
* No CDN assets or web fonts from the network: system font stack, everything bundled. `vite build` with `base: "./"`;
  serve `dist/` with `npm run preview` (data copied into `dist/data/` by the build).

## Pages

1. **Overview / Verdict.** The `verdict.headline` card verbatim (colour by `severity`), with a persistent "Synthetic
   simulation, not market data" badge. Forest plot of `primary` + `secondary`: dot = mean, thick bar =
   `ci_seed_cluster`, thin bar = `ci_regime_stratified`, zero line, right-hand label `mean [lo, hi]` and `p_holm`. Below it,
   four stat cards comparing the candidate with the baseline (mean P&L, Sharpe-like, RMS inventory, uptime) from
   `policies.json`.
2. **Policies.** Sortable table of `policies.rows` (description in a tooltip, candidate row highlighted, `worst5_mean`
   always shown with `n=worst5_n`, violations column green when 0). Second table: markouts by policy and side.
   Caption: raw P&L is not a ranking; read it with inventory, uptime and Sharpe-like.
3. **Regimes.** Table regime × policy; cell text = `values`, colour from the sign of `vs_baseline` (|x| < 0.05 = neutral);
   a "stress" badge where `stress` is true.
4. **Safety.** Big green "all clear" or red alert from `all_clear` and `totals`; per-policy table; stress-arm table with
   `arm_descriptions`.
5. **Head-to-head.** Summary table of `h2h.rows` (W/T/L and paired W/T/L, own violations). Per-row drill-down: scatter of
   `matches` (x = theirs_pnl, y = ours_pnl, diagonal = tie, colour by `swap`).
6. **Models.** Forecast table (`alpha.validation`, chosen fit marked); reliability diagram from `calibration.bins`
   (diagonal = perfect, point size ~ n) with Brier and log loss beside their pooled baselines; fill outcomes; table of
   `selected` parameters with status badges; the declared `limits`.
7. **Episode explorer** (the centrepiece). Picker from `index.episodes`. Three stacked, x-synchronized charts over
   `durationSec`:
   * price: `decisions.mid` as a step line, resting quotes from `quotes` as short horizontal segments (bid teal, ask
     violet), fills as ▲ buy / ▼ sell markers; an off-by-default switch "reveal hidden fundamental F (simulator-only)" draws
     `hiddenFundamental`;
   * inventory `decisions.q` as a step line with the ±`Q` limit band;
   * marked wealth `series.equity` (gaps where null).
   A decision slider (and chart click) selects a decision; a vertical cursor marks it on all three charts. Side panels:
   * **Quote explained:** render `quoteSteps` as a waterfall (label, delta, running value; bid rows teal, ask rows violet,
     posted rows bold); for S4 show `s4Choice` (bid/ask action and expected value) instead. Show `gate` reasons, `q`, `U`.
   * **Order book:** `decision.book` as a 3-level ladder with our posted prices marked.
   * **Fill detail** (click a marker): side, qty, price, `preMid`, `executionEdge`, fee, markouts at 1/5/10 s
     (signedMove, markout, netMarkoutPerLot; "censored" when null), and a button that jumps to `decisionIndex`.
   * Episode header: terminal P&L, `attribution` line (execution + fees + revaluation + first mark = wealth, residual),
     `unwindCost`, replay verified badge, digest.
8. **Provenance.** Git SHA with clean/dirty badge, hashes, seed counts, python/platform; Phase 1 regression table;
   performance table (events/s and decision p50/p99 at 1× and 10×).

## Design

Dense, calm, instrument-panel. One colour pair with one meaning everywhere: bid/buy = teal, ask/sell = violet; status
colours separate (green ok, amber caution, red violation); never colour-only (▲/▼, signs, badges). Tabular numerals,
right-aligned numbers, explicit `+`/`−`, fixed decimals (P&L 1 dp, probabilities 3 dp). Every chart has axis labels with
units, a tooltip, and a table view one click away. Empty, loading and error states for every panel.

## Acceptance

* `npm run build` and `npm run preview` work offline; no network requests besides `./data/*` (checked in Playwright).
* Every page renders from the real data with no console errors; Playwright smoke per page; Vitest for formatters and zod
  schemas (a corrupted file shows a named error).
* Spot checks: verdict title is "Central hypothesis not supported"; the primary interval shows −2.3 to +2.1; episode
  `s4_joint` shows 82 fills and terminal P&L +206.6; the waterfall's posted bid equals `desired_bid`.
* No statistics computed in the UI (grep for reductions over episode rows in components should find none).
* Status: built in `frontend/`, together with the Phase 3 pages ([frontend_phase3.md](frontend_phase3.md)). `#/` is now the system overview and
  the Phase 2 verdict is at `#/phase2`.
