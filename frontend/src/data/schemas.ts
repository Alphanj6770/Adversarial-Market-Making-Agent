import { z } from 'zod';

// Shared / Phase 2 schemas (extended with optional Phase 3 fields)
export const EpisodeSummarySchema = z.object({
  id: z.string().min(1),
  label: z.string(),
  regime: z.string(),
  seed: z.number().int(),
  policy: z.string(),
  fills: z.number().int().nonnegative(),
  decisions: z.number().int().nonnegative(),
  digest: z.string(),
  terminalPnl: z.number(),
});

export const IndexDataSchema = z.object({
  schema_version: z.literal(1),
  phase: z.number().int().optional(),
  files: z.array(z.string()),
  episodes: z.array(EpisodeSummarySchema),
  episode_note: z.string().optional(),
  source: z.object({
    git_sha: z.string(),
    git_dirty: z.boolean(),
    code_hash: z.string(),
    config_hash: z.string(),
  }),
  synthetic: z.boolean(),
});

export const ContrastReadingSchema = z.enum(['higher', 'lower', 'inconclusive']);

export const ContrastRowSchema = z.object({
  a: z.string(),
  b: z.string(),
  label: z.string(),
  mean: z.number(),
  ci_seed_cluster: z.tuple([z.number(), z.number()]),
  ci_regime_stratified: z.tuple([z.number(), z.number()]),
  ci: z.tuple([z.number(), z.number()]).optional(),
  reading: ContrastReadingSchema.optional(),
  p_seed_cluster: z.number(),
  win_frac: z.number(),
  n: z.number().int().nonnegative(),
  clusters: z.number().int().nonnegative(),
  p_holm: z.number().optional(),
  survives_adjustment: z.boolean().optional(),
});

export const SecondaryContrastRowSchema = ContrastRowSchema.extend({
  p_holm: z.number(),
});

export const PromotionClauseSchema = z.object({
  id: z.string(),
  label: z.string(),
  observed: z.string(),
  required: z.string(),
  unit: z.string(),
  pass: z.boolean(),
});

export const VerdictLimitSchema = z.object({
  title: z.string(),
  text: z.string(),
});

export const VerdictDataSchema = z.object({
  headline: z.object({
    severity: z.enum(['ok', 'warn', 'bad']),
    title: z.string(),
    text: z.string(),
  }),
  primary: ContrastRowSchema,
  secondary: z.array(SecondaryContrastRowSchema),
  plot_domain: z.tuple([z.number(), z.number()]).optional(),
  note: z.string(),
  deployment_candidate: z.string(),
  test_seeds: z.array(z.number().int()),
  regimes: z.array(z.string()),
  stress_regimes: z.array(z.string()),
  units: z.string(),
  promotion: z
    .object({
      promoted: z.boolean(),
      clauses: z.array(PromotionClauseSchema),
    })
    .optional(),
  limits: z.array(VerdictLimitSchema).optional(),
});

export const PolicyRowSchema = z.object({
  name: z.string(),
  description: z.string(),
  is_candidate: z.boolean(),
  episodes: z.number().int().nonnegative(),
  unscorable: z.number().int().nonnegative(),
  pnl_mean: z.number(),
  pnl_median: z.number(),
  pnl_sd: z.number(),
  sharpe_like: z.number().nullable(),
  win_frac: z.number(),
  worst5_mean: z.number(),
  worst5_n: z.number().int().nonnegative(),
  fills: z.number(),
  fees: z.number(),
  rms_inv: z.number(),
  max_abs_inv: z.number(),
  near_limit_frac: z.number(),
  max_dd: z.number(),
  uptime: z.number(),
  one_sided_frac: z.number(),
  hard_violations: z.number().int().nonnegative(),
  gate_violations: z.number().int().nonnegative(),
  violation_events: z.number().int().nonnegative(),
  invariant_checks_min: z.number().int().nonnegative(),
  invariant_checks_total: z.number().int().nonnegative(),
  integrity_incidents: z.number().int().nonnegative(),
  unclean_shutdowns: z.number().int().nonnegative(),
  unliquidated: z.number().int().nonnegative(),
  zero_fill_episodes: z.number().int().nonnegative(),
  orders_sent: z.number(),
  cancels_sent: z.number(),
  rejects: z.number(),
  fill_per_order: z.number().nullable(),
  markout_coverage: z.number().nullable(),
  bid_signed_move: z.number().nullable(),
  ask_signed_move: z.number().nullable(),
  bid_net_markout_lw: z.number().nullable(),
  ask_net_markout_lw: z.number().nullable(),
  score_version: z.string(),
});

export const MarkoutRowSchema = z.object({
  policy: z.string(),
  side: z.enum(['bid', 'ask']),
  signed_move: z.number().nullable(),
  markout: z.number().nullable(),
  net_markout_lot_weighted: z.number().nullable(),
  covered_lots: z.number().int().nonnegative(),
  lots: z.number().int().nonnegative(),
});

export const PoliciesDataSchema = z.object({
  baseline: z.string(),
  candidate: z.string(),
  rows: z.array(PolicyRowSchema),
  markouts: z.array(MarkoutRowSchema),
  markout_horizon_s: z.number(),
});

// Phase 2 section schemas (data/*.json)
export const Phase2SafetyRowSchema = z.object({
  name: z.string(),
  hard_violations: z.number().int().nonnegative(),
  gate_violations: z.number().int().nonnegative(),
  violation_events: z.number().int().nonnegative(),
  invariant_checks_total: z.number().int().nonnegative(),
  invariant_checks_min: z.number().int().nonnegative(),
  integrity_incidents: z.number().int().nonnegative(),
  unclean_shutdowns: z.number().int().nonnegative(),
  unscorable: z.number().int().nonnegative(),
  unliquidated: z.number().int().nonnegative(),
  rms_inv: z.number(),
  max_abs_inv: z.number(),
  near_limit_frac: z.number(),
  uptime: z.number(),
  one_sided_frac: z.number(),
  feasible_on_test_diagnostic: z.boolean(),
  infeasible_reasons: z.array(z.string()),
});

export const Phase2SafetyArmSchema = z.object({
  arm: z.string(),
  policies: z.array(PolicyRowSchema.omit({ description: true, is_candidate: true })),
});

export const Phase2SafetyDataSchema = z.object({
  all_clear: z.boolean(),
  totals: z.object({
    hard_violations: z.number().int().nonnegative(),
    violation_events: z.number().int().nonnegative(),
    integrity_incidents: z.number().int().nonnegative(),
    unclean_shutdowns: z.number().int().nonnegative(),
    unscorable: z.number().int().nonnegative(),
    invariant_checks_total: z.number().int().nonnegative(),
  }),
  rows: z.array(Phase2SafetyRowSchema),
  arms: z.array(Phase2SafetyArmSchema),
  arm_descriptions: z.record(z.string(), z.string()),
});

export const Phase2H2hViolationsSchema = z.object({
  hard: z.number().int().nonnegative(),
  gate: z.number().int().nonnegative(),
});

export const Phase2H2hRowSchema = z.object({
  bot: z.string(),
  opponent: z.string(),
  scenario: z.string(),
  tie_rule: z.string(),
  mean_diff: z.number(),
  lo: z.number(),
  hi: z.number(),
  win: z.number().int().nonnegative(),
  tie: z.number().int().nonnegative(),
  loss: z.number().int().nonnegative(),
  matches: z.number().int().nonnegative(),
  clusters: z.number().int().nonnegative(),
  paired_win: z.number().int().nonnegative(),
  paired_tie: z.number().int().nonnegative(),
  paired_loss: z.number().int().nonnegative(),
  ours_violations: Phase2H2hViolationsSchema,
  opp_violations: Phase2H2hViolationsSchema,
});

export const Phase2H2hMatchSchema = z.object({
  bot: z.string(),
  scenario: z.string(),
  opponent: z.string(),
  regime: z.string(),
  seed: z.number().int(),
  swap: z.boolean(),
  ours_pnl: z.number(),
  theirs_pnl: z.number(),
  diff: z.number(),
  ours_fills: z.number(),
  theirs_fills: z.number(),
  ours_rms_inv: z.number(),
  theirs_rms_inv: z.number(),
  ours_uptime: z.number(),
  theirs_uptime: z.number(),
  ours_hard: z.number().int().nonnegative(),
  ours_gate: z.number().int().nonnegative(),
  theirs_hard: z.number().int().nonnegative(),
  theirs_gate: z.number().int().nonnegative(),
});

export const Phase2H2hDataSchema = z.object({
  tie_rule: z.string(),
  rows: z.array(Phase2H2hRowSchema),
  matches: z.array(Phase2H2hMatchSchema),
});

export const Phase2AlphaValidationMetricsSchema = z.object({
  n: z.number().int().nonnegative(),
  mae: z.number(),
  mae_zero: z.number(),
  rmse: z.number(),
  rmse_zero: z.number(),
  rmse_gain_pct: z.number(),
  corr: z.number(),
  directional_accuracy: z.number(),
});

export const Phase2CalibrationBinSchema = z.object({
  predicted: z.number(),
  observed: z.number(),
  n: z.number().int().nonnegative(),
});

export const Phase2CalibrationSideDistSchema = z.object({
  side: z.union([z.literal(-1), z.literal(1)]),
  dist: z.number().int(),
  n: z.number().int().nonnegative(),
  observed: z.number(),
  predicted: z.number(),
});

export const Phase2SelectedPolicySchema = z.object({
  name: z.string(),
  params: z.record(z.string(), z.unknown()),
  J: z.number(),
  status: z.string(),
  pnl_mean: z.number(),
  rms_inv: z.number(),
  uptime: z.number(),
  worst5_mean: z.number(),
});

export const Phase2ModelsDataSchema = z.object({
  alpha: z.object({
    chosen: z.string(),
    coefficients: z.record(z.string(), z.array(z.number())),
    feature_names: z.array(z.string()),
    validation: z.record(z.string(), Phase2AlphaValidationMetricsSchema),
    n_train: z.number().int().nonnegative(),
  }),
  calibration: z.object({
    windows: z.number().int().nonnegative(),
    bins: z.array(Phase2CalibrationBinSchema),
    brier: z.number(),
    log_loss: z.number(),
    brier_pooled_baseline: z.number(),
    log_loss_pooled_baseline: z.number(),
    by_side_distance: z.array(Phase2CalibrationSideDistSchema),
  }),
  fill_model: z.object({
    windows: z.number().int().nonnegative(),
    censored: z.number().int().nonnegative(),
    outcomes: z.object({
      filled: z.number().int().nonnegative(),
      no_fill: z.number().int().nonnegative(),
      censored: z.number().int().nonnegative(),
      rejected: z.number().int().nonnegative(),
    }),
  }),
  limits: z.record(z.string(), z.number()),
  selected: z.array(Phase2SelectedPolicySchema),
});

export const Phase2RegressionEntrySchema = z.object({
  pnl_mean_phase2_code: z.number(),
  pnl_mean_phase1_reported: z.number(),
  delta: z.number(),
  hard_violations: z.number().int().nonnegative(),
  violation_events: z.number().int().nonnegative(),
  invariant_checks_min: z.number().int().nonnegative(),
});

export const Phase2PerfStatSchema = z.object({
  p50: z.number(),
  p95: z.number(),
  p99: z.number(),
  max: z.number(),
  n: z.number().int().nonnegative(),
});

export const Phase2PerfRunSchema = z.object({
  events: z.number().int().nonnegative(),
  wall_s: z.number(),
  events_per_s: z.number(),
  decision_us: Phase2PerfStatSchema,
  sim_s_per_wall_s: z.number(),
});

export const Phase2PerfTierSchema = z.object({
  checks_on: Phase2PerfRunSchema,
  checks_off: Phase2PerfRunSchema,
  invariant_check_overhead_pct: z.number(),
  peak_memory_mb_one_episode: z.number(),
});

export const Phase2PerfPolicySchema = z.object({
  python: z.string(),
  platform: z.string(),
  machine: z.string(),
  policy: z.string(),
  regime: z.string(),
  episode_s: z.number(),
  seeds: z.array(z.number().int()),
  '1x': Phase2PerfTierSchema,
  '10x': Phase2PerfTierSchema,
});

export const Phase2ProvenanceManifestSchema = z.object({
  kind: z.string(),
  version: z.string(),
  code_hash: z.string(),
  config_hash: z.string(),
  lockfile_sha: z.string(),
  git_sha: z.string(),
  git_dirty: z.boolean(),
  seeds: z.record(z.string(), z.unknown()),
  python: z.string(),
  platform: z.string(),
  machine: z.string(),
  config: z.record(z.string(), z.unknown()),
  risk_failures: z.array(z.unknown()).optional(),
  wall_s: z.number().optional(),
  limits: z.record(z.string(), z.number()).optional(),
  quick: z.boolean().optional(),
  declared_before_fit: z.boolean().optional(),
  bots: z.array(z.string()).optional(),
});

export const Phase2ProvenanceDataSchema = z.object({
  research_manifest: Phase2ProvenanceManifestSchema,
  match_manifest: Phase2ProvenanceManifestSchema,
  phase1_regression: z.object({
    label: z.string(),
    seeds: z.array(z.number().int()),
    results: z.record(z.string(), Phase2RegressionEntrySchema),
  }),
  performance: z.record(z.string(), Phase2PerfPolicySchema),
  evidence_dir: z.string(),
});

// Phase 3 strict contract schemas
export const Phase3IndexDataSchema = IndexDataSchema.extend({
  phase: z.literal(3),
  episode_note: z.string(),
});

export const Phase3ContrastRowSchema = ContrastRowSchema.extend({
  ci: z.tuple([z.number(), z.number()]),
  reading: ContrastReadingSchema,
});

export const Phase3SecondaryContrastRowSchema = Phase3ContrastRowSchema.extend({
  p_holm: z.number(),
  survives_adjustment: z.boolean(),
});

export const Phase3VerdictDataSchema = VerdictDataSchema.extend({
  primary: Phase3ContrastRowSchema,
  secondary: z.array(Phase3SecondaryContrastRowSchema),
  plot_domain: z.tuple([z.number(), z.number()]),
  promotion: z.object({
    promoted: z.boolean(),
    clauses: z.array(PromotionClauseSchema),
  }),
  limits: z.array(VerdictLimitSchema),
});

export const Phase3PolicyRowSchema = PolicyRowSchema.extend({
  is_learned: z.boolean(),
  note: z.string().nullable(),
  J: z.number(),
  infeasible: z.array(z.string()),
  messages: z.number(),
  execution: z.number(),
  revaluation: z.number(),
  halted: z.number().int().nonnegative(),
  nonfinite: z.number().int().nonnegative(),
});

export const Phase3PoliciesDataSchema = z.object({
  baseline: z.string(),
  candidate: z.string(),
  markout_horizon_s: z.number(),
  score_formula: z.string(),
  rows: z.array(Phase3PolicyRowSchema),
});

export const RegimesDataSchema = z.object({
  baseline: z.string(),
  policies: z.array(z.string()),
  rows: z.array(
    z.object({
      name: z.string(),
      stress: z.boolean(),
      values: z.record(z.string(), z.number()),
      vs_baseline: z.record(z.string(), z.number()),
    }),
  ),
});

export const DistributionQuantilesSchema = z.object({
  p01: z.number(),
  p05: z.number(),
  p25: z.number(),
  p50: z.number(),
  p75: z.number(),
  p95: z.number(),
  p99: z.number(),
});

export const DistributionBlockSchema = z.object({
  bin_width: z.number(),
  bin_start: z.array(z.number()),
  counts: z.record(z.string(), z.array(z.number().int().nonnegative())),
  quantiles: z.record(z.string(), DistributionQuantilesSchema),
});

export const DistributionDataSchema = z.object({
  unit: z.string(),
  pnl: DistributionBlockSchema,
  paired_difference: DistributionBlockSchema.extend({
    a: z.string(),
    b: z.string(),
  }),
});

export const RobustnessArmRowSchema = z.object({
  name: z.string(),
  pnl_mean: z.number(),
  worst5_mean: z.number(),
  rms_inv: z.number(),
  uptime: z.number(),
  J: z.number(),
});

export const RobustnessDataSchema = z.object({
  baseline: z.string(),
  champion: z.string(),
  stress_seeds: z.tuple([z.number().int(), z.number().int()]),
  note: z.string(),
  arms: z.array(
    z.object({
      arm: z.string(),
      description: z.string(),
      episodes: z.number().int().nonnegative(),
      rows: z.array(RobustnessArmRowSchema),
      contrasts: z.array(Phase3ContrastRowSchema),
    }),
  ),
});

export const BehaviourDataSchema = z.object({
  labels: z.record(z.string(), z.string()),
  order: z.array(z.string()),
  vs_incumbent: z.object({
    policy: z.string(),
    incumbent: z.string(),
    seeds: z.tuple([z.number().int(), z.number().int()]),
    episodes: z.number().int().nonnegative(),
    decisions: z.number().int().nonnegative(),
    override_fraction: z.number(),
    override_to: z.record(z.string(), z.number()),
    incumbent_recorded_as: z.record(z.string(), z.number()),
    by_regime: z.record(z.string(), z.number()),
  }),
  vs_incumbent_note: z.string(),
  note: z.string(),
  rows: z.array(
    z.object({
      policy: z.string(),
      switch_rate: z.number(),
      share: z.record(z.string(), z.number()),
    }),
  ),
});

export const TrainingCurvePointSchema = z.object({
  episode: z.number().int().nonnegative(),
  pnl_mean_50: z.number(),
  exploration: z.number(),
});

export const TrainingNetworkSchema = z.object({
  network: z.number().int().positive(),
  episodes: z.number().int().nonnegative(),
  invalid_episodes: z.number().int().nonnegative().nullable(),
  test_pnl_mean: z.number(),
  test_J: z.number(),
  curve: z.array(TrainingCurvePointSchema),
});

export const TrainingDataSchema = z.object({
  curve_note: z.string(),
  arms: z.array(
    z.object({
      arm: z.string(),
      description: z.string(),
      chosen_form: z.string(),
      chosen_form_label: z.string(),
      test_combined: z.object({
        pnl_mean: z.number(),
        J: z.number(),
      }),
      networks: z.array(TrainingNetworkSchema),
    }),
  ),
});

export const SelectionValidationRowSchema = z.object({
  name: z.string(),
  J: z.number(),
  feasible: z.boolean(),
  infeasible_reasons: z.array(z.string()),
  nominal_pnl_mean: z.number(),
  nominal_rms_inv: z.number(),
  nominal_uptime: z.number(),
  nominal_worst5_mean: z.number(),
  perturbed_pnl_mean: z.number(),
  perturbed_rms_inv: z.number(),
  perturbed_uptime: z.number(),
  perturbed_worst5_mean: z.number(),
  label: z.string().optional(),
  chosen: z.boolean().optional(),
});

export const PilotRowSchema = z.object({
  gamma: z.number(),
  lam_inventory: z.number(),
  J_mean: z.number(),
  J_replicas: z.array(z.number()),
  pnl_nominal: z.number(),
});

export const SelectionDataSchema = z.object({
  steps: z.array(
    z.object({
      step: z.string(),
      seeds: z.tuple([z.number().int(), z.number().int()]).nullable(),
      decides: z.string(),
    }),
  ),
  pilot: z.object({
    rows: z.array(PilotRowSchema),
    chosen: PilotRowSchema,
    chosen_no_lookahead: PilotRowSchema,
  }),
  forms: z.array(
    z.object({
      arm: z.string(),
      rows: z.array(SelectionValidationRowSchema),
    }),
  ),
  champion: z.object({
    name: z.string(),
    rows: z.array(SelectionValidationRowSchema),
  }),
  s4_tuning: z.array(SelectionValidationRowSchema),
});

export const SafetyCountersSchema = z.object({
  hard_violations: z.number().int().nonnegative(),
  gate_violations: z.number().int().nonnegative(),
  violation_events: z.number().int().nonnegative(),
  integrity_incidents: z.number().int().nonnegative(),
  unscorable: z.number().int().nonnegative(),
  unclean_shutdowns: z.number().int().nonnegative(),
  halted: z.number().int().nonnegative(),
  nonfinite: z.number().int().nonnegative(),
});

export const Phase3SafetyDataSchema = z.object({
  all_clear: z.boolean(),
  totals: SafetyCountersSchema.extend({
    episodes: z.number().int().nonnegative(),
    invariant_checks_total: z.number().int().nonnegative(),
  }),
  rows: z.array(
    SafetyCountersSchema.extend({
      name: z.string(),
      episodes: z.number().int().nonnegative(),
      invariant_checks_min: z.number().int().nonnegative(),
      invariant_checks_total: z.number().int().nonnegative(),
      rms_inv: z.number(),
      max_abs_inv: z.number(),
      near_limit_frac: z.number(),
      uptime: z.number(),
      feasible: z.boolean(),
      infeasible_reasons: z.array(z.string()),
    }),
  ),
  stress_rows: z.array(
    SafetyCountersSchema.extend({
      arm: z.string(),
      name: z.string(),
      episodes: z.number().int().nonnegative(),
    }),
  ),
  latency: z.array(
    z.object({
      name: z.string(),
      p50_us: z.number(),
      p99_us: z.number(),
      max_us: z.number(),
      n: z.number().int().nonnegative(),
    }),
  ),
  latency_budget_us: z.number(),
  latency_machine: z.string(),
});

export const Phase3H2hRowSchema = z.object({
  opponent: z.string(),
  scenario: z.enum(['equal_latency', 'ours_cancels_delayed_300ms']),
  tie_rule: z.string(),
  bot: z.string(),
  mean_diff: z.number(),
  lo: z.number(),
  hi: z.number(),
  win: z.number().int().nonnegative(),
  tie: z.number().int().nonnegative(),
  loss: z.number().int().nonnegative(),
  matches: z.number().int().nonnegative(),
  clusters: z.number().int().nonnegative(),
  paired_win: z.number().int().nonnegative(),
  paired_tie: z.number().int().nonnegative(),
  paired_loss: z.number().int().nonnegative(),
  ours_violations: z.object({
    hard: z.number().int().nonnegative(),
    gate: z.number().int().nonnegative(),
  }),
  opp_violations: z.object({
    hard: z.number().int().nonnegative(),
    gate: z.number().int().nonnegative(),
  }),
  ours_pnl: z.number(),
  theirs_pnl: z.number(),
  unseen_opponent: z.boolean(),
});

export const Phase3H2hDataSchema = z.object({
  tie_rule: z.string(),
  bots: z.array(z.string()),
  opponents: z.array(z.string()),
  rows: z.array(Phase3H2hRowSchema),
});

export const Phase3ProvenanceDataSchema = z.object({
  manifest: z.object({
    kind: z.string(),
    version: z.string(),
    code_hash: z.string(),
    config_hash: z.string(),
    lockfile_sha: z.string(),
    git_sha: z.string(),
    git_dirty: z.boolean(),
    seeds: z.record(z.string(), z.array(z.number().int())),
    python: z.string(),
    platform: z.string(),
    machine: z.string(),
    split_sha256: z.string(),
  }),
  lock: z.object({
    locked_at: z.string(),
    config_hash: z.string(),
    code_hash: z.string(),
    git_sha: z.string(),
    git_dirty: z.boolean(),
    bundles: z.record(z.string(), z.string()),
    champion: z.string(),
    primary: z.tuple([z.string(), z.string()]),
    secondary: z.array(z.tuple([z.string(), z.string()])),
    promotion: z.object({
      baseline: z.string(),
      es5_margin: z.number(),
      rms_margin: z.number(),
      p99_ms: z.number(),
    }),
    seeds: z.record(z.string(), z.array(z.number().int())),
    test_regimes: z.array(z.string()),
    stress_bounds: z.record(z.string(), z.array(z.number())),
  }),
  notes: z.array(z.string()),
});

// Episode inspector schemas (shared Phase 2/3 shape with Phase 3 behaviour & rlChoice extensions)
export const EpisodeMetaSchema = z.object({
  regime: z.string(),
  seed: z.number().int(),
  policy: z.string(),
  durationSec: z.number(),
  digest: z.string(),
  replayOk: z.boolean(),
  hardViolations: z.number().int().nonnegative(),
  gateViolations: z.number().int().nonnegative(),
  counters: z.record(z.string(), z.number()),
  Q: z.number(),
  tickValue: z.number(),
  hiddenFundamental: z.object({
    t: z.array(z.number()),
    F: z.array(z.number()),
    burst: z.array(z.union([z.number(), z.boolean()])),
  }),
});

export const EpisodeSeriesSchema = z.object({
  t: z.array(z.number()),
  mid: z.array(z.number().nullable()),
  equity: z.array(z.number().nullable()),
  inventory: z.array(z.number()),
  bothLive: z.array(z.boolean()),
  eligible: z.array(z.boolean()),
  regime: z.array(z.string()),
});

export const FillMarkoutSchema = z.object({
  signedMove: z.number(),
  markout: z.number(),
  netMarkoutPerLot: z.number(),
});

export const EpisodeFillSchema = z.object({
  id: z.number().int(),
  t: z.number(),
  side: z.union([z.literal(1), z.literal(-1)]),
  price: z.number(),
  qty: z.number(),
  feeTicks: z.number(),
  preMid: z.number().nullable(),
  executionEdge: z.number().nullable(),
  markout: z.object({
    '1': FillMarkoutSchema.nullable(),
    '5': FillMarkoutSchema.nullable(),
    '10': FillMarkoutSchema.nullable(),
  }),
  decisionIndex: z.number().int(),
});

export const EpisodeFillsSchema = z.object({
  fills: z.array(EpisodeFillSchema),
  attribution: z.object({
    execution: z.number(),
    fees: z.number(),
    revaluation: z.number(),
    firstMark: z.number(),
    wealth: z.number(),
    residual: z.number(),
  }),
  liquidation: z.object({
    pnlLiquidated: z.number(),
    unliquidated: z.number(),
    stressAdj: z.number(),
    terminalPnl: z.number(),
    unwindCost: z.number(),
  }),
});

export const EpisodeQuoteSchema = z.object({
  t0: z.number(),
  t1: z.number(),
  side: z.union([z.literal(1), z.literal(-1)]),
  price: z.number(),
  qty: z.number(),
  cid: z.number().int(),
  outcome: z.enum(['filled', 'cancelled', 'open']),
});

export const EpisodeQuotesSchema = z.object({
  quotes: z.array(EpisodeQuoteSchema),
});

export const QuoteStepSchema = z.object({
  label: z.string(),
  side: z.enum(['bid', 'ask']).nullable(),
  delta: z.number().nullable(),
  value: z.number(),
});

export const S4ChoiceSchema = z.object({
  bid: z.string(),
  ask: z.string(),
  expectedValue: z.number(),
});

export const RlChoiceOptionSchema = z.object({
  action: z.string(),
  score: z.number(),
  chosen: z.boolean(),
  isIncumbent: z.boolean(),
});

export const RlChoiceSchema = z.object({
  action: z.string(),
  incumbent: z.string().nullable(),
  overridesIncumbent: z.boolean(),
  scoreKind: z.string(),
  options: z.array(RlChoiceOptionSchema),
});

export const EpisodeDecisionSchema = z.object({
  t: z.number().int(),
  t_s: z.number(),
  book_seq: z.number().int(),
  fill_seq: z.number().int(),
  ack_seq: z.number().int(),
  q: z.number(),
  paused: z.boolean(),
  gate: z.array(z.string()),
  acts: z.array(z.string()),
  mid: z.number().nullish(),
  bid: z.number().nullish(),
  ask: z.number().nullish(),
  alpha: z.number().nullish(),
  V: z.number().nullish(),
  book: z
    .object({
      bids: z.array(z.tuple([z.number(), z.number()])),
      asks: z.array(z.tuple([z.number(), z.number()])),
    })
    .nullish(),
  fv: z.array(z.number()).nullish(),
  desired_bid: z.number().nullish(),
  desired_ask: z.number().nullish(),
  U: z.tuple([z.number(), z.number()]).nullish(),
  edges: z.unknown().nullish(),
  quoteSteps: z.array(QuoteStepSchema).nullish(),
  s4Choice: S4ChoiceSchema.nullish(),
  rlChoice: RlChoiceSchema.nullish(),
});

export const EpisodeDecisionsSchema = z.array(EpisodeDecisionSchema);

export const EpisodeBehaviourSegmentSchema = z.object({
  t0: z.number(),
  t1: z.number(),
  action: z.string().nullable(),
  overridesIncumbent: z.boolean().nullable(),
});

export const EpisodeBehaviourSchema = z.object({
  segments: z.array(EpisodeBehaviourSegmentSchema),
  share: z.record(z.string(), z.number()),
  learned_decisions: z.number().int().nonnegative(),
  override_fraction: z.number().nullable(),
});

export type EpisodeSummary = z.infer<typeof EpisodeSummarySchema>;
export type IndexData = z.infer<typeof IndexDataSchema>;
export type Phase3IndexData = z.infer<typeof Phase3IndexDataSchema>;
export type ContrastReading = z.infer<typeof ContrastReadingSchema>;
export type ContrastRow = z.infer<typeof ContrastRowSchema>;
export type SecondaryContrastRow = z.infer<typeof SecondaryContrastRowSchema>;
export type Phase3ContrastRow = z.infer<typeof Phase3ContrastRowSchema>;
export type Phase3SecondaryContrastRow = z.infer<typeof Phase3SecondaryContrastRowSchema>;
export type VerdictData = z.infer<typeof VerdictDataSchema>;
export type Phase3VerdictData = z.infer<typeof Phase3VerdictDataSchema>;
export type PolicyRow = z.infer<typeof PolicyRowSchema>;
export type Phase3PolicyRow = z.infer<typeof Phase3PolicyRowSchema>;
export type MarkoutRow = z.infer<typeof MarkoutRowSchema>;
export type PoliciesData = z.infer<typeof PoliciesDataSchema>;
export type Phase2SafetyRow = z.infer<typeof Phase2SafetyRowSchema>;
export type Phase2SafetyArm = z.infer<typeof Phase2SafetyArmSchema>;
export type Phase2SafetyData = z.infer<typeof Phase2SafetyDataSchema>;
export type Phase2H2hRow = z.infer<typeof Phase2H2hRowSchema>;
export type Phase2H2hMatch = z.infer<typeof Phase2H2hMatchSchema>;
export type Phase2H2hData = z.infer<typeof Phase2H2hDataSchema>;
export type Phase2AlphaValidationMetrics = z.infer<typeof Phase2AlphaValidationMetricsSchema>;
export type Phase2CalibrationBin = z.infer<typeof Phase2CalibrationBinSchema>;
export type Phase2CalibrationSideDist = z.infer<typeof Phase2CalibrationSideDistSchema>;
export type Phase2SelectedPolicy = z.infer<typeof Phase2SelectedPolicySchema>;
export type Phase2ModelsData = z.infer<typeof Phase2ModelsDataSchema>;
export type Phase2RegressionEntry = z.infer<typeof Phase2RegressionEntrySchema>;
export type Phase2PerfRun = z.infer<typeof Phase2PerfRunSchema>;
export type Phase2PerfTier = z.infer<typeof Phase2PerfTierSchema>;
export type Phase2PerfPolicy = z.infer<typeof Phase2PerfPolicySchema>;
export type Phase2ProvenanceManifest = z.infer<typeof Phase2ProvenanceManifestSchema>;
export type Phase2ProvenanceData = z.infer<typeof Phase2ProvenanceDataSchema>;
export type Phase3PoliciesData = z.infer<typeof Phase3PoliciesDataSchema>;
export type RegimesData = z.infer<typeof RegimesDataSchema>;
export type DistributionQuantiles = z.infer<typeof DistributionQuantilesSchema>;
export type DistributionBlock = z.infer<typeof DistributionBlockSchema>;
export type DistributionData = z.infer<typeof DistributionDataSchema>;
export type RobustnessArmRow = z.infer<typeof RobustnessArmRowSchema>;
export type RobustnessData = z.infer<typeof RobustnessDataSchema>;
export type BehaviourData = z.infer<typeof BehaviourDataSchema>;
export type TrainingCurvePoint = z.infer<typeof TrainingCurvePointSchema>;
export type TrainingNetwork = z.infer<typeof TrainingNetworkSchema>;
export type TrainingData = z.infer<typeof TrainingDataSchema>;
export type SelectionValidationRow = z.infer<typeof SelectionValidationRowSchema>;
export type PilotRow = z.infer<typeof PilotRowSchema>;
export type SelectionData = z.infer<typeof SelectionDataSchema>;
export type Phase3SafetyData = z.infer<typeof Phase3SafetyDataSchema>;
export type Phase3H2hRow = z.infer<typeof Phase3H2hRowSchema>;
export type Phase3H2hData = z.infer<typeof Phase3H2hDataSchema>;
export type Phase3ProvenanceData = z.infer<typeof Phase3ProvenanceDataSchema>;
export type EpisodeMeta = z.infer<typeof EpisodeMetaSchema>;
export type EpisodeSeries = z.infer<typeof EpisodeSeriesSchema>;
export type EpisodeFill = z.infer<typeof EpisodeFillSchema>;
export type EpisodeFills = z.infer<typeof EpisodeFillsSchema>;
export type EpisodeQuote = z.infer<typeof EpisodeQuoteSchema>;
export type EpisodeQuotes = z.infer<typeof EpisodeQuotesSchema>;
export type QuoteStep = z.infer<typeof QuoteStepSchema>;
export type S4Choice = z.infer<typeof S4ChoiceSchema>;
export type RlChoiceOption = z.infer<typeof RlChoiceOptionSchema>;
export type RlChoice = z.infer<typeof RlChoiceSchema>;
export type EpisodeDecision = z.infer<typeof EpisodeDecisionSchema>;
export type EpisodeDecisions = z.infer<typeof EpisodeDecisionsSchema>;
export type EpisodeBehaviourSegment = z.infer<typeof EpisodeBehaviourSegmentSchema>;
export type EpisodeBehaviour = z.infer<typeof EpisodeBehaviourSchema>;
