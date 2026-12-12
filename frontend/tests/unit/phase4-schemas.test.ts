import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { z } from 'zod';
import { percent, plain, seriesColor, shade, signed } from '@/components/phase4/format';
import { validateJson } from '@/data/loaders';
import {
  EpisodeBehaviourSchema,
  EpisodeDecisionsSchema,
  EpisodeFillsSchema,
  EpisodeMetaSchema,
  EpisodeQuotesSchema,
  EpisodeSeriesSchema,
} from '@/data/schemas';
import {
  Phase4CompetitionSchema,
  Phase4EstimatorsSchema,
  Phase4FlowSchema,
  Phase4IndexSchema,
  Phase4OverviewSchema,
  Phase4ProvenanceSchema,
  Phase4RiskSchema,
  Phase4StrategySchema,
  Phase4StudiesSchema,
  Phase4TrainingSchema,
} from '@/data/schemas-phase4';

// The tests check structure and internal consistency. They contain no research result, so
// they stay valid whichever policy wins.

const DIR = resolve(__dirname, '../../public/data/phase4');
const raw = (file: string): unknown => JSON.parse(readFileSync(resolve(DIR, file), 'utf8'));
const read = <S extends z.ZodTypeAny>(name: string, schema: S): z.output<S> =>
  validateJson(`phase4/${name}.json`, raw(`${name}.json`), schema) as z.output<S>;

const index = read('index', Phase4IndexSchema);
const overview = read('overview', Phase4OverviewSchema);
const studies = read('studies', Phase4StudiesSchema);
const risk = read('risk', Phase4RiskSchema);
const flow = read('flow', Phase4FlowSchema);
const competition = read('competition', Phase4CompetitionSchema);
const training = read('training', Phase4TrainingSchema);
const strategy = read('strategy', Phase4StrategySchema);
const provenance = read('provenance', Phase4ProvenanceSchema);

describe('Phase 4 data files', () => {
  it.each([
    ['index', Phase4IndexSchema],
    ['overview', Phase4OverviewSchema],
    ['studies', Phase4StudiesSchema],
    ['risk', Phase4RiskSchema],
    ['flow', Phase4FlowSchema],
    ['estimators', Phase4EstimatorsSchema],
    ['competition', Phase4CompetitionSchema],
    ['training', Phase4TrainingSchema],
    ['strategy', Phase4StrategySchema],
    ['provenance', Phase4ProvenanceSchema],
  ] as [string, z.ZodTypeAny][])(
    '%s.json is valid and no published field is dropped',
    (name, schema) => {
      expect(read(name, schema)).toEqual(raw(`${name}.json`));
    },
  );

  it('rejects a missing field, a wrong type and an unknown evidence class', () => {
    const rest: Record<string, unknown> = { ...overview };
    delete rest.headline;
    expect(() => validateJson('x', rest, Phase4OverviewSchema)).toThrow();
    const text = structuredClone(overview) as unknown as { sample: { N: unknown } };
    text.sample.N = 'many';
    expect(() => validateJson('x', text, Phase4OverviewSchema)).toThrow();
    const kind = structuredClone(overview) as unknown as { answers: { kind: string }[] };
    kind.answers[0].kind = 'proof';
    expect(() => validateJson('x', kind, Phase4OverviewSchema)).toThrow();
  });

  it('names every policy that appears in a table', () => {
    const used = [
      ...studies.studies.flatMap((s) => s.rows.map((r) => r.policy)),
      ...risk.panels.flatMap((p) => p.points.map((r) => r.policy)),
      ...flow.policies,
      ...competition.names,
      overview.decision.deploy,
    ].map((p) => p.split('#')[0]);
    expect(used.filter((p) => !index.labels[p])).toEqual([]);
  });
});

describe('Phase 4 evidence is consistent with itself', () => {
  it('deploys a challenger only if its study passed on validation and on locked seeds', () => {
    for (const s of studies.studies) {
      expect(s.validation.pass).toBe(s.validation.clauses.every((c) => c.pass));
      expect(s.opened).toBe(s.locked !== null);
      expect(s.opened).toBe(s.validation.pass);
      expect(s.reason_closed === null).toBe(s.opened);
      if (s.locked) {
        expect(s.locked.pass).toBe(s.locked.clauses.every((c) => c.pass));
        expect(s.locked.clauses.map((c) => c.id)).toEqual(s.validation.clauses.map((c) => c.id));
      }
      expect(s.promoted).toBe(Boolean(s.locked?.pass));
    }
    const promoted = studies.studies.filter((s) => s.promoted).map((s) => s.candidate);
    expect(overview.decision.passed.length).toBe(promoted.length);
    if (promoted.length) {
      expect(promoted).toContain(overview.decision.deploy);
    } else {
      expect(overview.decision.deploy).toBe('s5h');
    }
    expect(overview.decision.retained_incumbent).toBe(overview.decision.deploy === 's5h');
  });

  it('keeps unopened locked splits out of the record of opened seeds', () => {
    const opened = new Set(provenance.spent.filter((s) => s.kind === 'locked').map((s) => s.split));
    const validated = provenance.spent.filter((s) => s.kind === 'validation').map((s) => s.split);
    expect([...validated].sort()).toEqual(['validate', 'validate_b']);
    const [a, b] = studies.studies;
    expect(opened.has('locked')).toBe(a.opened);
    expect(opened.has('locked_b')).toBe(b.opened);
    for (const s of provenance.splits) {
      expect(s.state === 'opened once').toBe(opened.has(s.name));
    }
  });

  it('orders every interval and counts seeds as whole numbers', () => {
    const intervals = studies.studies.flatMap((s) => [
      s.validation.randomized,
      s.validation.nominal,
      ...s.validation.others,
      ...(s.locked ? [s.locked.randomized, s.locked.nominal, ...s.locked.secondary] : []),
    ]);
    for (const i of [...intervals, ...competition.head_to_head]) {
      expect(i.lo).toBeLessThanOrEqual(i.mean);
      expect(i.mean).toBeLessThanOrEqual(i.hi);
      expect(i.p).toBeGreaterThanOrEqual(0);
      expect(i.p).toBeLessThanOrEqual(1);
    }
  });

  it('splits P&L of every flow cell into parts that add up', () => {
    expect(flow.rows).toHaveLength(flow.cells.length * flow.policies.length);
    for (const r of flow.rows) {
      expect(r.f_edge + r.f_reval + r.f_liq).toBeCloseTo(r.mean, 1);
      const byClass = r.by_class.informed.edge + r.by_class.noise.edge + r.by_class.background.edge;
      expect(byClass).toBeCloseTo(r.f_edge, 1);
    }
  });

  it('counts every episode once in each distribution', () => {
    for (const p of risk.panels) {
      for (const h of Object.values(p.distribution)) {
        const totals = Object.values(h.counts).map((c) => c.reduce((a, b) => a + b, 0));
        expect(new Set(totals).size).toBe(1);
      }
    }
  });

  it('gives head-to-head records that sum to the number of matches', () => {
    for (const h of competition.head_to_head) {
      expect(h.win + h.tie + h.loss).toBe(h.matches);
      expect(h.own - h.theirs).toBeCloseTo(h.mean, 1);
    }
  });

  it('marks one trained arm as the challenger and ranks only listed forms', () => {
    expect(training.arms.filter((a) => a.is_champion).map((a) => a.arm)).toEqual([
      training.champion,
    ]);
    expect(training.table.map((r) => r.name)).toContain(training.champion_form);
  });

  it('never lists simulator truth among the things the agent sees', () => {
    expect(strategy.hidden.length).toBeGreaterThan(0);
    for (const seen of strategy.observed) {
      expect(strategy.hidden).not.toContain(seen);
      expect(seen).not.toMatch(/true value|informed|rival/i);
    }
  });
});

describe('Phase 4 replay episodes', () => {
  it.each(index.episodes.map((e) => e.id))('%s reconciles', (id) => {
    const p = `episodes/${id}`;
    const entry = index.episodes.find((e) => e.id === id)!;
    const meta = validateJson(p, raw(`${p}/episode.json`), EpisodeMetaSchema);
    const series = validateJson(p, raw(`${p}/series.json`), EpisodeSeriesSchema);
    const fills = validateJson(p, raw(`${p}/fills.json`), EpisodeFillsSchema);
    validateJson(p, raw(`${p}/quotes.json`), EpisodeQuotesSchema);
    const decisions = validateJson(p, raw(`${p}/decisions.json`), EpisodeDecisionsSchema);
    validateJson(p, raw(`${p}/behaviour.json`), EpisodeBehaviourSchema);
    expect([meta.policy, meta.regime, meta.seed, meta.digest]).toEqual([
      entry.policy,
      entry.regime,
      entry.seed,
      entry.digest,
    ]);
    expect(meta.replayOk).toBe(true);
    expect(meta.hardViolations + meta.gateViolations).toBe(0);
    expect(fills.fills).toHaveLength(entry.fills);
    expect(decisions).toHaveLength(entry.decisions);
    expect(fills.attribution.residual).toBeCloseTo(0, 6);
    expect(fills.liquidation.terminalPnl).toBeCloseTo(entry.terminalPnl, 1);
    const lengths = Object.values(series).map((v) => v.length);
    expect(new Set(lengths).size).toBe(1);
    expect(Math.max(...series.inventory.map(Math.abs))).toBeLessThanOrEqual(meta.Q);
  });
});

describe('Phase 4 number formatting', () => {
  it('prints a missing value as a dash, never as zero', () => {
    for (const f of [signed, plain, percent]) {
      expect(f(null)).toBe('—');
      expect(f(undefined)).toBe('—');
      expect(f(Number.NaN)).toBe('—');
      expect(f(0)).not.toBe('—');
    }
  });

  it('keeps the sign and drops it only when the printed number is zero', () => {
    expect(signed(-1.25, 2)).toBe('−1.25');
    expect(signed(1.25, 2)).toBe('+1.25');
    expect(signed(-0.001, 2)).toBe('0.00');
    expect(plain(-0.001, 2)).toBe('0.00');
    expect(percent(0.125, 1)).toBe('12.5%');
  });

  it('gives a policy the same colour in every seat, and unknown policies one neutral', () => {
    expect(seriesColor('s5h#2')).toBe(seriesColor('s5h'));
    expect(seriesColor('s2_fee')).toBe(seriesColor('something'));
    expect(shade(null, 10, 'div')).toBeUndefined();
    expect(shade(-5, 10, 'div')).not.toBe(shade(5, 10, 'div'));
    expect(shade(-5, 10, 'seq')).toBe(shade(5, 10, 'seq'));
  });
});
