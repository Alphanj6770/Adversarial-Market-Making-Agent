import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DataLoadError, fetchValidatedJson, validateJson } from '@/data/loaders';
import {
  BehaviourDataSchema,
  DistributionDataSchema,
  EpisodeBehaviourSchema,
  EpisodeDecisionsSchema,
  EpisodeFillsSchema,
  EpisodeMetaSchema,
  EpisodeQuotesSchema,
  EpisodeSeriesSchema,
  IndexDataSchema,
  Phase3H2hDataSchema,
  Phase3IndexDataSchema,
  Phase3PoliciesDataSchema,
  Phase3ProvenanceDataSchema,
  Phase3SafetyDataSchema,
  Phase3VerdictDataSchema,
  RegimesDataSchema,
  RobustnessDataSchema,
  SelectionDataSchema,
  TrainingDataSchema,
  VerdictDataSchema,
} from '@/data/schemas';

const PHASE3_DIR = resolve(__dirname, '../../public/data/phase3');

function readPhase3Json(relPath: string): unknown {
  return JSON.parse(readFileSync(resolve(PHASE3_DIR, relPath), 'utf8'));
}

describe('Phase 3 Zod schemas and loaders', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('validates all 12 top-level Phase 3 JSON files without dropping new fields', () => {
    const index = validateJson(
      'phase3/index.json',
      readPhase3Json('index.json'),
      Phase3IndexDataSchema,
    );
    expect(index.schema_version).toBe(1);
    expect(index.phase).toBe(3);
    expect(index.episodes).toHaveLength(4);
    expect(index.episode_note).toContain('13001');

    // Existing Phase 2 schemas also retain Phase 3 fields when extended
    const compatIndex = validateJson(
      'phase3/index.json',
      readPhase3Json('index.json'),
      IndexDataSchema,
    );
    expect(compatIndex.phase).toBe(3);

    const verdict = validateJson(
      'phase3/verdict.json',
      readPhase3Json('verdict.json'),
      Phase3VerdictDataSchema,
    );
    expect(verdict.headline.title).toBe('Learned switching beats the frozen S4, modestly');
    expect(verdict.limits).toHaveLength(4);
    expect(verdict.promotion.clauses).toHaveLength(8);
    expect(verdict.plot_domain).toEqual([-20, 25]);
    expect(verdict.primary.n).toBe(1000);

    const compatVerdict = validateJson(
      'phase3/verdict.json',
      readPhase3Json('verdict.json'),
      VerdictDataSchema,
    );
    expect(compatVerdict.limits).toHaveLength(4);

    const policies = validateJson(
      'phase3/policies.json',
      readPhase3Json('policies.json'),
      Phase3PoliciesDataSchema,
    );
    expect(policies.candidate).toBe('s5h');
    expect(policies.baseline).toBe('s4_joint');
    expect(policies.rows).toHaveLength(13);

    const regimes = validateJson(
      'phase3/regimes.json',
      readPhase3Json('regimes.json'),
      RegimesDataSchema,
    );
    expect(regimes.rows).toHaveLength(10);

    const distribution = validateJson(
      'phase3/distribution.json',
      readPhase3Json('distribution.json'),
      DistributionDataSchema,
    );
    expect(distribution.paired_difference.a).toBe('s5h');
    expect(distribution.paired_difference.b).toBe('s4_joint');

    const behaviour = validateJson(
      'phase3/behaviour.json',
      readPhase3Json('behaviour.json'),
      BehaviourDataSchema,
    );
    expect(behaviour.order).toHaveLength(12);
    expect(behaviour.rows).toHaveLength(8);

    const robustness = validateJson(
      'phase3/robustness.json',
      readPhase3Json('robustness.json'),
      RobustnessDataSchema,
    );
    expect(robustness.arms).toHaveLength(7);

    const training = validateJson(
      'phase3/training.json',
      readPhase3Json('training.json'),
      TrainingDataSchema,
    );
    expect(training.arms).toHaveLength(6);

    const selection = validateJson(
      'phase3/selection.json',
      readPhase3Json('selection.json'),
      SelectionDataSchema,
    );
    expect(selection.steps).toHaveLength(5);
    expect(selection.s4_tuning).toHaveLength(36);

    const safety = validateJson(
      'phase3/safety.json',
      readPhase3Json('safety.json'),
      Phase3SafetyDataSchema,
    );
    expect(safety.all_clear).toBe(true);
    expect(safety.totals.episodes).toBe(13000);

    const h2h = validateJson('phase3/h2h.json', readPhase3Json('h2h.json'), Phase3H2hDataSchema);
    expect(h2h.rows).toHaveLength(37);

    const provenance = validateJson(
      'phase3/provenance.json',
      readPhase3Json('provenance.json'),
      Phase3ProvenanceDataSchema,
    );
    expect(provenance.notes).toHaveLength(4);
  });

  it('validates all four Phase 3 episode bundles completely', () => {
    const index = validateJson(
      'phase3/index.json',
      readPhase3Json('index.json'),
      Phase3IndexDataSchema,
    );

    for (const summary of index.episodes) {
      const prefix = `episodes/${summary.id}`;
      const ep = validateJson(
        `phase3/${prefix}/episode.json`,
        readPhase3Json(`${prefix}/episode.json`),
        EpisodeMetaSchema,
      );
      const series = validateJson(
        `phase3/${prefix}/series.json`,
        readPhase3Json(`${prefix}/series.json`),
        EpisodeSeriesSchema,
      );
      const fills = validateJson(
        `phase3/${prefix}/fills.json`,
        readPhase3Json(`${prefix}/fills.json`),
        EpisodeFillsSchema,
      );
      const quotes = validateJson(
        `phase3/${prefix}/quotes.json`,
        readPhase3Json(`${prefix}/quotes.json`),
        EpisodeQuotesSchema,
      );
      const decisions = validateJson(
        `phase3/${prefix}/decisions.json`,
        readPhase3Json(`${prefix}/decisions.json`),
        EpisodeDecisionsSchema,
      );
      const behaviour = validateJson(
        `phase3/${prefix}/behaviour.json`,
        readPhase3Json(`${prefix}/behaviour.json`),
        EpisodeBehaviourSchema,
      );

      expect(ep.replayOk).toBe(true);
      expect(series.t.length).toBeGreaterThan(0);
      expect(fills.fills).toHaveLength(summary.fills);
      expect(quotes.quotes.length).toBeGreaterThan(0);
      expect(decisions).toHaveLength(summary.decisions);
      expect(behaviour.segments.length).toBeGreaterThan(0);
    }
  });

  it('rejects bad schema_version on phase3/index.json and names file & field on bad Phase 3 payloads', () => {
    const validIdx = readPhase3Json('index.json') as Record<string, unknown>;
    expect(() =>
      validateJson('phase3/index.json', { ...validIdx, schema_version: 2 }, Phase3IndexDataSchema),
    ).toThrow(/data\/phase3\/index\.json.*schema_version/);

    const badRegimes = { ...(readPhase3Json('regimes.json') as Record<string, unknown>), rows: 42 };
    expect(() => validateJson('phase3/regimes.json', badRegimes, RegimesDataSchema)).toThrow(
      /data\/phase3\/regimes\.json.*rows/,
    );
  });

  it('fetchValidatedJson wraps HTTP errors and malformed JSON with the file name', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(new Response('not found', { status: 404, statusText: 'Not Found' })),
    );
    await expect(fetchValidatedJson('phase3/safety.json', Phase3SafetyDataSchema)).rejects.toThrow(
      DataLoadError,
    );

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValueOnce(
        new Response('{bad json', {
          status: 200,
          headers: { 'content-type': 'application/json' },
        }),
      ),
    );
    await expect(
      fetchValidatedJson('phase3/robustness.json', RobustnessDataSchema),
    ).rejects.toThrow(/data\/phase3\/robustness\.json.*Malformed JSON/);
  });
});
