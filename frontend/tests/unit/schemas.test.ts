import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { DataLoadError, validateJson } from '@/data/loaders';
import {
  EpisodeDecisionsSchema,
  EpisodeFillsSchema,
  EpisodeMetaSchema,
  EpisodeQuotesSchema,
  EpisodeSeriesSchema,
  IndexDataSchema,
  Phase2H2hDataSchema,
  Phase2ModelsDataSchema,
  Phase2ProvenanceDataSchema,
  Phase2SafetyDataSchema,
  PoliciesDataSchema,
  RegimesDataSchema,
  VerdictDataSchema,
} from '@/data/schemas';

const DATA_DIR = resolve(__dirname, '../../public/data');

function readJson(fileName: string): unknown {
  return JSON.parse(readFileSync(resolve(DATA_DIR, fileName), 'utf8'));
}

describe('Phase 2 JSON data validation', () => {
  it('validates all top-level Phase 2 files including index, verdict, policies, regimes, safety, h2h, models, provenance', () => {
    const index = validateJson('index.json', readJson('index.json'), IndexDataSchema);
    const verdict = validateJson('verdict.json', readJson('verdict.json'), VerdictDataSchema);
    const policies = validateJson('policies.json', readJson('policies.json'), PoliciesDataSchema);
    const regimes = validateJson('regimes.json', readJson('regimes.json'), RegimesDataSchema);
    const safety = validateJson('safety.json', readJson('safety.json'), Phase2SafetyDataSchema);
    const h2h = validateJson('h2h.json', readJson('h2h.json'), Phase2H2hDataSchema);
    const models = validateJson('models.json', readJson('models.json'), Phase2ModelsDataSchema);
    const provenance = validateJson(
      'provenance.json',
      readJson('provenance.json'),
      Phase2ProvenanceDataSchema,
    );

    expect(index.schema_version).toBe(1);
    expect(index.synthetic).toBe(true);
    expect(index.episodes.map((e) => e.id)).toEqual(['s4_joint', 's3_alpha', 's2_fee']);

    expect(verdict.headline.title).toBe('Central hypothesis not supported');
    expect(verdict.primary.ci_seed_cluster[0]).toBeCloseTo(-2.3, 1);
    expect(verdict.primary.ci_seed_cluster[1]).toBeCloseTo(2.1, 1);

    expect(policies.candidate).toBe('s4_joint');
    expect(policies.baseline).toBe('s2_fee');
    expect(policies.rows).toHaveLength(11);
    expect(policies.markouts).toHaveLength(22);

    expect(regimes.baseline).toBe('s2_fee');
    expect(regimes.rows).toHaveLength(10);

    expect(safety.all_clear).toBe(true);
    expect(safety.totals.invariant_checks_total).toBe(31582575);
    expect(safety.arms).toHaveLength(5);

    expect(h2h.rows).toHaveLength(24);
    expect(h2h.matches).toHaveLength(864);
    expect(h2h.matches.every((m) => typeof m.bot === 'string' && m.bot.length > 0)).toBe(true);
    expect(
      h2h.matches.filter(
        (m) => m.bot === 's4_joint' && m.scenario === 'equal_latency' && m.opponent === 'tight',
      ),
    ).toHaveLength(36);

    expect(models.alpha.chosen).toBe('policy_all');
    expect(models.selected).toHaveLength(10);

    expect(Object.keys(provenance.phase1_regression.results)).toEqual(['S0', 'S1', 'S2', 'S3']);
  });

  it('validates all three Phase 2 episodes and checks documented spot values', () => {
    const index = validateJson('index.json', readJson('index.json'), IndexDataSchema);
    for (const ep of index.episodes) {
      const prefix = `episodes/${ep.id}`;
      const meta = validateJson(
        `${prefix}/episode.json`,
        readJson(`${prefix}/episode.json`),
        EpisodeMetaSchema,
      );
      validateJson(`${prefix}/series.json`, readJson(`${prefix}/series.json`), EpisodeSeriesSchema);
      const fills = validateJson(
        `${prefix}/fills.json`,
        readJson(`${prefix}/fills.json`),
        EpisodeFillsSchema,
      );
      validateJson(`${prefix}/quotes.json`, readJson(`${prefix}/quotes.json`), EpisodeQuotesSchema);
      const decisions = validateJson(
        `${prefix}/decisions.json`,
        readJson(`${prefix}/decisions.json`),
        EpisodeDecisionsSchema,
      );

      expect(meta.replayOk).toBe(true);
      expect(fills.fills.length).toBe(ep.fills);
      expect(fills.liquidation.terminalPnl).toBe(ep.terminalPnl);
      expect(decisions.length).toBe(ep.decisions);

      if (ep.id === 's4_joint') {
        expect(fills.fills.length).toBe(82);
        expect(fills.liquidation.terminalPnl).toBeCloseTo(206.6, 1);
      } else {
        const quoted = decisions.find(
          (d) => d.quoteSteps && d.quoteSteps.length > 0 && d.desired_bid != null,
        );
        expect(quoted).toBeDefined();
        const postedBid = quoted?.quoteSteps?.find((s) => s.label === 'posted' && s.side === 'bid');
        expect(postedBid?.value).toBe(quoted?.desired_bid);
      }
    }
  });

  it('refuses index.json with schema_version !== 1 and names the file', () => {
    const valid = readJson('index.json') as Record<string, unknown>;
    const bad = { ...valid, schema_version: 2 };

    expect(() => validateJson('index.json', bad, IndexDataSchema)).toThrow(DataLoadError);
    try {
      validateJson('index.json', bad, IndexDataSchema);
    } catch (err) {
      expect(err).toBeInstanceOf(DataLoadError);
      expect((err as DataLoadError).fileName).toBe('data/index.json');
      expect((err as DataLoadError).details).toContain('schema_version');
    }
  });

  it('names the offending file when verdict, policies, safety, h2h, models, or provenance fail validation', () => {
    const badVerdict = { ...(readJson('verdict.json') as Record<string, unknown>), note: 123 };
    expect(() => validateJson('verdict.json', badVerdict, VerdictDataSchema)).toThrow(
      /data\/verdict\.json/,
    );

    const invalidPolicies = {
      ...(readJson('policies.json') as Record<string, unknown>),
      candidate: null,
    };
    expect(() => validateJson('policies.json', invalidPolicies, PoliciesDataSchema)).toThrow(
      /data\/policies\.json/,
    );

    expect(() => validateJson('safety.json', { bad: true }, Phase2SafetyDataSchema)).toThrow(
      /data\/safety\.json/,
    );
    expect(() => validateJson('h2h.json', { bad: true }, Phase2H2hDataSchema)).toThrow(
      /data\/h2h\.json/,
    );
    expect(() => validateJson('models.json', { bad: true }, Phase2ModelsDataSchema)).toThrow(
      /data\/models\.json/,
    );
    expect(() =>
      validateJson('provenance.json', { bad: true }, Phase2ProvenanceDataSchema),
    ).toThrow(/data\/provenance\.json/);
  });
});
