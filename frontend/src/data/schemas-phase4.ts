import { z } from 'zod';
import { ContrastReadingSchema, IndexDataSchema } from './schemas';

const num = z.number();
const maybe = z.number().nullable();
const record = <T extends z.ZodTypeAny>(v: T) => z.record(z.string(), v);

export const EvidenceClassSchema = z.enum([
  'confirmatory',
  'validation',
  'exploratory',
  'descriptive',
]);

export const Phase4IndexSchema = IndexDataSchema.extend({
  phase: z.literal(4),
  episode_note: z.string(),
  labels: record(
    z.object({
      label: z.string(),
      description: z.string(),
      kind: z.enum(['learned', 'analytical', 'rule']),
    }),
  ),
  behaviour_labels: record(z.string()),
});

/** Interval over seeds (not over episodes). */
export const IntervalSchema = z.object({
  mean: num,
  lo: num,
  hi: num,
  level: num,
  p: num,
  n_seeds: z.number().int(),
  seeds_ahead: num,
  sd_paired: num,
  /** Mean divided by the paired standard deviation; null when that deviation is zero. */
  effect: maybe,
});

export const P4ContrastSchema = IntervalSchema.extend({
  a: z.string(),
  b: z.string(),
  label: z.string(),
  reading: ContrastReadingSchema,
  p_holm: num.optional(),
});

export const P4ClauseSchema = z.object({
  id: z.string(),
  label: z.string(),
  observed: z.string(),
  required: z.string(),
  unit: z.string(),
  pass: z.boolean(),
});

export const Phase4OverviewSchema = z.object({
  headline: z.object({
    severity: z.enum(['ok', 'warn', 'bad']),
    title: z.string(),
    text: z.string(),
  }),
  decision: z.object({
    deploy: z.string(),
    retained_incumbent: z.boolean(),
    passed: z.array(z.string()),
  }),
  answers: z.array(
    z.object({
      question: z.string(),
      answer: z.string(),
      text: z.string(),
      kind: EvidenceClassSchema,
      link: z.string(),
    }),
  ),
  episodes: record(z.number().int()),
  sample: z.object({
    pilot_sd: num,
    N: z.number().int(),
    half_width: num,
    note: z.string(),
  }),
  units: z.string(),
});

const metric = {
  mean: num,
  median: num,
  sd: num,
  es5: num,
  loss_frac: num,
  J: num,
  rms: num,
  max_q: num,
  int_q2: num,
  max_dd: num,
  uptime: num,
  fills: num,
  lots: num,
  fees: num,
  width: maybe,
  messages: num,
  messages_per_fill: maybe,
  fill_per_order: maybe,
  f_edge: num,
  f_reval: num,
  f_liq: num,
  pub_edge_lot: maybe,
  pm0_25_lot: maybe,
  pm1_lot: maybe,
  pm5_lot: maybe,
};

export const P4MetricRowSchema = z.object({
  policy: z.string(),
  panel: z.enum(['rand', 'nom']),
  episodes: z.number().int(),
  seeds: z.number().int(),
  unsafe: num,
  ...metric,
});

const GateBlock = z.object({
  split: z.string(),
  pass: z.boolean(),
  clauses: z.array(P4ClauseSchema),
  randomized: P4ContrastSchema,
  nominal: P4ContrastSchema,
});

const MetricDiff = z.object({
  diff: maybe,
  lo: maybe,
  hi: maybe,
  undefined_draws: num,
});

export const P4StudySchema = z.object({
  id: z.enum(['a', 'b']),
  title: z.string(),
  question: z.string(),
  candidate: z.string(),
  incumbent: z.string(),
  level: num,
  opened: z.boolean(),
  reason_closed: z.string().nullable(),
  promoted: z.boolean(),
  validation: GateBlock.extend({ others: z.array(P4ContrastSchema) }),
  locked: GateBlock.extend({
    secondary: z.array(P4ContrastSchema),
    tail_and_objective: record(z.object({ J: MetricDiff, es5: MetricDiff })),
    training_support: record(
      z.object({
        episodes_per_policy: num,
        mean: record(maybe),
        seed_mean_difference: IntervalSchema.nullable(),
      }),
    ),
  }).nullable(),
  summary_split: z.string(),
  rows: z.array(P4MetricRowSchema),
  by_regime: z
    .array(
      z.object({
        regime: z.string(),
        panel: z.enum(['rand', 'nom']),
        policy: z.string(),
        mean: num,
        es5: num,
        rms: num,
        uptime: num,
        lots: num,
      }),
    )
    .nullable(),
  worst_case: record(
    record(z.union([z.number(), z.object({ worst_mean: num, weights: record(num) })])),
  ).nullable(),
  worst_case_difference: record(z.object({ worst_difference: num, lo: num, hi: num })).nullable(),
});

export const Phase4StudiesSchema = z.object({
  regimes: z.array(z.string()),
  score_formula: z.string(),
  studies: z.array(P4StudySchema).length(2),
});

const HistogramSchema = z.object({
  bin_width: num,
  bin_start: z.array(num),
  counts: record(z.array(num)),
  quantiles: record(record(num)),
});

export const P4RiskPointSchema = z.object({
  policy: z.string(),
  mean: num,
  es5: num,
  sd: num,
  rms: num,
  max_dd: num,
  J: num,
  uptime: num,
  tail_loss: num,
  efficient_tail_loss: z.boolean(),
  efficient_rms: z.boolean(),
});

export const Phase4RiskSchema = z.object({
  panels: z.array(
    z.object({
      study: z.enum(['a', 'b']),
      split: z.string(),
      panel: z.enum(['rand', 'nom']),
      points: z.array(P4RiskPointSchema),
      distribution: z.object({
        pnl: HistogramSchema,
        rms_inventory: HistogramSchema,
        max_inventory: HistogramSchema,
      }),
    }),
  ),
  degradation: record(
    z.object({
      split: z.string(),
      rows: z.array(
        z.object({
          policy: z.string(),
          nominal: num,
          randomized: num,
          change: num,
          nominal_es5: num,
          randomized_es5: num,
        }),
      ),
    }),
  ),
});

export const P4ClassBlockSchema = z.object({
  fills: num,
  lots: num,
  share: maybe,
  edge: num,
  edge_lot: maybe,
  m0_25_lot: maybe,
  m0_25_coverage: maybe,
  m1_lot: maybe,
  m1_coverage: maybe,
  m5_lot: maybe,
  m5_coverage: maybe,
  attempts: num.optional(),
  submitted_share: maybe.optional(),
  hits_per_attempt: maybe.optional(),
  hits_per_submission: maybe.optional(),
  our_share_of_market: maybe.optional(),
});

export const P4FlowRowSchema = z.object({
  cell: z.string(),
  policy: z.string(),
  mean: num,
  es5: num,
  J: num,
  rms: num,
  uptime: num,
  width: maybe,
  lots: num,
  f_edge: num,
  f_reval: num,
  f_liq: num,
  wealth_per_100_attempts: num,
  by_class: z.object({
    informed: P4ClassBlockSchema,
    noise: P4ClassBlockSchema,
    background: P4ClassBlockSchema,
  }),
});

export const Phase4FlowSchema = z.object({
  cells: z.array(
    z.object({
      name: z.string(),
      label: z.string(),
      group: z.enum(['core', 'background', 'structural']),
      pi: num,
      rate: num,
      sd: num,
      qty: num,
      lag_ms: num,
      cancel_ms: num,
      regime: z.string(),
      vol: num,
      size: num,
    }),
  ),
  policies: z.array(z.string()),
  rows: z.array(P4FlowRowSchema),
  effects: record(
    z
      .object({
        reference_cell: z.string(),
        change: record(IntervalSchema),
        change_minus_s5h: record(IntervalSchema),
      })
      .strict(),
  ),
  edge_change_pi0_to_pi50: record(z.object({ total: num, volume: num, unit_edge: num })),
  note: z.string(),
});

const Reliability = z.object({ predicted: num, observed: num, n: num });

export const Phase4EstimatorsSchema = z.object({
  fit_seeds: z.tuple([num, num]),
  holdout_seeds: z.tuple([num, num]),
  window_s: num,
  fill: record(
    z.object({
      n: num,
      models: z.array(
        z.object({
          id: z.string(),
          label: z.string(),
          brier: num,
          log_loss: num,
          ece: num,
          mean_predicted: num,
          observed: num,
          deciles: z.array(Reliability),
          strata: record(Reliability),
          brier_difference: IntervalSchema.nullable(),
        }),
      ),
    }),
  ),
  queue: record(
    z.object({
      n: num,
      coverage: num,
      mean_true: num,
      tracked: z.object({ mae: num, bias: num, exact: num }),
      displayed: z.object({ mae: num, bias: num, exact: num }),
    }),
  ),
  incidence: record(
    z.object({
      grid_s: z.array(num),
      fill: z.array(num),
      cancel: z.array(num),
      naive_fill_share: z.array(maybe),
      orders: num,
    }),
  ),
  joint: record(
    z
      .object({
        n: num,
        bid: num,
        ask: num,
        both: num,
        bounds: z.tuple([num, num]),
        independent: num,
        covariance: IntervalSchema,
        overstated_cost_ticks: num,
      })
      .nullable(),
  ),
  sizes: z.array(
    z.object({
      policy: z.string(),
      order_lots: z.number().int(),
      orders: num,
      at_least: z.array(num),
      mean: num,
      second_moment: num,
      partial_share: maybe,
    }),
  ),
  toxicity: z.object({
    horizon_s: num,
    events_fit: num,
    events_holdout: num,
    prevalence: num,
    mean_loss: num,
    rho: num,
    models: z.array(
      z.object({
        id: z.string(),
        label: z.string(),
        pr_area: num,
        brier: num,
        log_loss: num,
        rank_corr_with_loss: maybe,
        brier_minus_constant: IntervalSchema.nullable(),
      }),
    ),
  }),
  intensity: record(
    z.object({
      A: num,
      k: num,
      fit: z.object({ se_logA: num, se_k: num, fills: num, exposure_s: num }),
      holdout: z.array(
        z.object({
          delta: num,
          live_s: num,
          fills: num,
          observed_rate: maybe,
          predicted_rate: num,
        }),
      ),
    }),
  ),
  economic: z.object({
    split: z.string(),
    panels: record(
      z.array(
        z.object({
          id: z.string(),
          reference: z.string(),
          group: z.enum(['s4_terms', 's5h_inputs', 's5h_actions', 'glft', 'size']),
          mean: num,
          es5: num,
          J: num,
          rms: num,
          uptime: num,
          lots: num,
          max_q: num,
          vs_reference: P4ContrastSchema.nullable(),
        }),
      ),
    ),
  }),
  labels: record(z.string()),
});

export const P4HeadToHeadSchema = IntervalSchema.extend({
  a: z.string(),
  b: z.string(),
  matches: num,
  win: num,
  tie: num,
  loss: num,
  win_frac: num,
  score: num,
  own: num,
  theirs: num,
  own_es5: num,
  seat_gap: num,
});

export const Phase4CompetitionSchema = z.object({
  names: z.array(z.string()),
  unseen: z.array(z.string()),
  regimes: z.array(z.string()),
  payoff: record(record(maybe)),
  head_to_head: z.array(P4HeadToHeadSchema),
  ranking: z.array(
    z.object({
      policy: z.string(),
      mean_wealth: num,
      worst_rival_wealth: num,
      mean_margin: num,
      points: num,
      rank_mean_wealth: num,
      rank_mean_margin: num,
      rank_points: num,
    }),
  ),
  rank_changes_with_rule: z.array(z.string()),
  dominated: z.array(z.string()),
  game: z.object({
    restricted_equilibrium: record(num),
    its_regret: num,
    longest_best_response_cycle: z.array(z.string()),
    regret_of_pure: record(num),
    note: z.string(),
  }),
  latency: record(
    record(
      P4HeadToHeadSchema.extend({
        baseline: z.object({ own: num, theirs: num, win_frac: num, mean: num }),
      }),
    ),
  ),
  three_way: record(record(z.object({ mean: num, es5: num, by_seat: z.array(num) }))),
  unsafe: record(num),
  note: z.string(),
});

export const Phase4TrainingSchema = z.object({
  arms: z.array(
    z.object({
      arm: z.string(),
      reference: z.string().nullable(),
      question: z.string(),
      learner: z.string(),
      winner: z.string().nullable(),
      is_champion: z.boolean(),
      best_J: maybe,
      J_minus_reference: maybe,
      single_J: z.array(num),
      cpu_hours: num,
      steps: num,
      invalid_episodes: num,
      replicas: z.array(
        z.object({
          replica: num,
          seed: num,
          wall_s: num,
          curve: z.array(z.object({ episode: num, pnl_mean_50: num })),
        }),
      ),
    }),
  ),
  champion: z.string(),
  champion_form: z.string(),
  select_seeds: z.tuple([num, num]),
  cpu_hours: num,
  curve_note: z.string(),
  table: z.array(
    z.object({
      name: z.string(),
      J: num,
      feasible: z.boolean(),
      nominal_mean: num,
      nominal_es5: num,
      nominal_rms: num,
      nominal_uptime: num,
      nominal_lots: num,
      randomized_mean: num,
      randomized_es5: num,
      randomized_rms: num,
      randomized_uptime: num,
      randomized_lots: num,
    }),
  ),
});

export const Phase4StrategySchema = z.object({
  observed: z.array(z.string()),
  hidden: z.array(z.string()),
  items: z.array(
    z.object({
      id: z.string(),
      title: z.string(),
      formula: z.string(),
      text: z.string(),
      parameters: z.array(z.object({ name: z.string(), value: z.union([z.string(), z.number()]) })),
    }),
  ),
});

export const Phase4ProvenanceSchema = z.object({
  lock: z
    .object({
      locked_at: z.string(),
      git_sha: z.string(),
      git_dirty: z.boolean(),
      code_hash: z.string(),
      config_hash: z.string(),
      N: num,
      opens: z.array(z.string()),
      stays_closed: z.array(z.string()),
      bundles: record(z.string()),
      tasks: record(z.object({ episodes: num, sha256: z.string() })),
      gate: record(num),
      inference: record(num),
    })
    .passthrough(),
  manifest: record(z.unknown()),
  timing: z.object({
    host: z.string(),
    python: z.string(),
    decision: record(z.object({ p50_us: num, p95_us: num, p99_us: num, max_us: num, n: num })),
  }),
  splits: z.array(
    z.object({
      name: z.string(),
      range: z.tuple([num, num]),
      class: z.string(),
      state: z.string(),
    }),
  ),
  spent: z.array(
    z
      .object({
        split: z.string(),
        range: z.tuple([num, num]),
        kind: z.enum(['validation', 'locked']),
        episodes: num,
        stamp: z.string(),
        opened_at: z.string(),
      })
      .passthrough(),
  ),
  sealed_files: num,
});

export type EvidenceClass = z.infer<typeof EvidenceClassSchema>;
export type Phase4Index = z.infer<typeof Phase4IndexSchema>;
export type P4Interval = z.infer<typeof IntervalSchema>;
export type P4Contrast = z.infer<typeof P4ContrastSchema>;
export type P4Clause = z.infer<typeof P4ClauseSchema>;
export type P4MetricRow = z.infer<typeof P4MetricRowSchema>;
export type P4Study = z.infer<typeof P4StudySchema>;
export type P4FlowRow = z.infer<typeof P4FlowRowSchema>;
export type P4HeadToHead = z.infer<typeof P4HeadToHeadSchema>;
export type Phase4Overview = z.infer<typeof Phase4OverviewSchema>;
export type Phase4Studies = z.infer<typeof Phase4StudiesSchema>;
export type Phase4Risk = z.infer<typeof Phase4RiskSchema>;
export type Phase4Flow = z.infer<typeof Phase4FlowSchema>;
export type Phase4Estimators = z.infer<typeof Phase4EstimatorsSchema>;
export type Phase4Competition = z.infer<typeof Phase4CompetitionSchema>;
export type Phase4Training = z.infer<typeof Phase4TrainingSchema>;
export type Phase4Strategy = z.infer<typeof Phase4StrategySchema>;
export type Phase4Provenance = z.infer<typeof Phase4ProvenanceSchema>;
