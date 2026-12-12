import { z } from 'zod';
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
  Phase2H2hDataSchema,
  Phase2ModelsDataSchema,
  Phase2ProvenanceDataSchema,
  Phase2SafetyDataSchema,
  Phase3H2hDataSchema,
  Phase3IndexDataSchema,
  Phase3PoliciesDataSchema,
  Phase3ProvenanceDataSchema,
  Phase3SafetyDataSchema,
  Phase3VerdictDataSchema,
  PoliciesDataSchema,
  RegimesDataSchema,
  RobustnessDataSchema,
  SelectionDataSchema,
  TrainingDataSchema,
  VerdictDataSchema,
  type BehaviourData,
  type DistributionData,
  type EpisodeBehaviour,
  type EpisodeDecisions,
  type EpisodeFills,
  type EpisodeMeta,
  type EpisodeQuotes,
  type EpisodeSeries,
  type IndexData,
  type Phase2H2hData,
  type Phase2ModelsData,
  type Phase2ProvenanceData,
  type Phase2SafetyData,
  type Phase3H2hData,
  type Phase3IndexData,
  type Phase3PoliciesData,
  type Phase3ProvenanceData,
  type Phase3SafetyData,
  type Phase3VerdictData,
  type PoliciesData,
  type RegimesData,
  type RobustnessData,
  type SelectionData,
  type TrainingData,
  type VerdictData,
} from './schemas';

export class DataLoadError extends Error {
  readonly fileName: string;
  readonly details: string;

  constructor(fileName: string, details: string) {
    super(`${fileName}: ${details}`);
    this.name = 'DataLoadError';
    this.fileName = fileName;
    this.details = details;
  }
}

export function validateJson<T>(fileName: string, raw: unknown, schema: z.ZodType<T>): T {
  const isIndexFile = ['index.json', 'phase3/index.json', 'phase4/index.json'].includes(fileName);
  if (
    isIndexFile &&
    typeof raw === 'object' &&
    raw !== null &&
    'schema_version' in raw &&
    (raw as { schema_version?: unknown }).schema_version !== 1
  ) {
    const version = (raw as { schema_version: unknown }).schema_version;
    throw new DataLoadError(
      `data/${fileName}`,
      `Unsupported schema_version ${String(version)} (expected 1). Refusing to render.`,
    );
  }

  const parsed = schema.safeParse(raw);
  if (!parsed.success) {
    const summary = parsed.error.issues
      .slice(0, 4)
      .map(
        (issue) => `${issue.path.length > 0 ? issue.path.join('.') : '<root>'}: ${issue.message}`,
      )
      .join('; ');
    throw new DataLoadError(`data/${fileName}`, `Schema validation failed (${summary})`);
  }
  return parsed.data;
}

export async function fetchValidatedJson<T>(
  fileName: string,
  schema: z.ZodType<T>,
  signal?: AbortSignal,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`./data/${fileName}`, { signal });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    const reason = err instanceof Error ? err.message : String(err);
    throw new DataLoadError(`data/${fileName}`, `Failed to fetch (${reason})`);
  }

  if (!response.ok) {
    throw new DataLoadError(
      `data/${fileName}`,
      `HTTP ${response.status} ${response.statusText || 'error'} while loading file`,
    );
  }

  let parsedJson: unknown;
  try {
    parsedJson = await response.json();
  } catch (err) {
    const reason = err instanceof Error ? err.message : String(err);
    throw new DataLoadError(`data/${fileName}`, `Malformed JSON (${reason})`);
  }

  return validateJson(fileName, parsedJson, schema);
}

// Phase 2 loaders (unchanged contract)
export function loadIndex(signal?: AbortSignal): Promise<IndexData> {
  return fetchValidatedJson('index.json', IndexDataSchema, signal);
}

export function loadVerdict(signal?: AbortSignal): Promise<VerdictData> {
  return fetchValidatedJson('verdict.json', VerdictDataSchema, signal);
}

export function loadPolicies(signal?: AbortSignal): Promise<PoliciesData> {
  return fetchValidatedJson('policies.json', PoliciesDataSchema, signal);
}

export function loadRegimes(signal?: AbortSignal): Promise<RegimesData> {
  return fetchValidatedJson('regimes.json', RegimesDataSchema, signal);
}

export function loadSafety(signal?: AbortSignal): Promise<Phase2SafetyData> {
  return fetchValidatedJson('safety.json', Phase2SafetyDataSchema, signal);
}

export function loadH2h(signal?: AbortSignal): Promise<Phase2H2hData> {
  return fetchValidatedJson('h2h.json', Phase2H2hDataSchema, signal);
}

export function loadModels(signal?: AbortSignal): Promise<Phase2ModelsData> {
  return fetchValidatedJson('models.json', Phase2ModelsDataSchema, signal);
}

export function loadProvenance(signal?: AbortSignal): Promise<Phase2ProvenanceData> {
  return fetchValidatedJson('provenance.json', Phase2ProvenanceDataSchema, signal);
}

export interface Phase2EpisodeBundle {
  episode: EpisodeMeta;
  series: EpisodeSeries;
  fills: EpisodeFills;
  quotes: EpisodeQuotes;
  decisions: EpisodeDecisions;
  behaviour: null;
}

export async function loadPhase2EpisodeBundle(
  episodeId: string,
  signal?: AbortSignal,
): Promise<Phase2EpisodeBundle> {
  const prefix = `episodes/${episodeId}`;
  const [episode, series, fills, quotes, decisions] = await Promise.all([
    fetchValidatedJson(`${prefix}/episode.json`, EpisodeMetaSchema, signal),
    fetchValidatedJson(`${prefix}/series.json`, EpisodeSeriesSchema, signal),
    fetchValidatedJson(`${prefix}/fills.json`, EpisodeFillsSchema, signal),
    fetchValidatedJson(`${prefix}/quotes.json`, EpisodeQuotesSchema, signal),
    fetchValidatedJson(`${prefix}/decisions.json`, EpisodeDecisionsSchema, signal),
  ]);
  return { episode, series, fills, quotes, decisions, behaviour: null };
}

// Phase 3 loaders (data/phase3/*)
export function loadPhase3Index(signal?: AbortSignal): Promise<Phase3IndexData> {
  return fetchValidatedJson('phase3/index.json', Phase3IndexDataSchema, signal);
}

export function loadPhase3Verdict(signal?: AbortSignal): Promise<Phase3VerdictData> {
  return fetchValidatedJson('phase3/verdict.json', Phase3VerdictDataSchema, signal);
}

export function loadPhase3Policies(signal?: AbortSignal): Promise<Phase3PoliciesData> {
  return fetchValidatedJson('phase3/policies.json', Phase3PoliciesDataSchema, signal);
}

export function loadPhase3Regimes(signal?: AbortSignal): Promise<RegimesData> {
  return fetchValidatedJson('phase3/regimes.json', RegimesDataSchema, signal);
}

export function loadPhase3Distribution(signal?: AbortSignal): Promise<DistributionData> {
  return fetchValidatedJson('phase3/distribution.json', DistributionDataSchema, signal);
}

export function loadPhase3Robustness(signal?: AbortSignal): Promise<RobustnessData> {
  return fetchValidatedJson('phase3/robustness.json', RobustnessDataSchema, signal);
}

export function loadPhase3Behaviour(signal?: AbortSignal): Promise<BehaviourData> {
  return fetchValidatedJson('phase3/behaviour.json', BehaviourDataSchema, signal);
}

export function loadPhase3Training(signal?: AbortSignal): Promise<TrainingData> {
  return fetchValidatedJson('phase3/training.json', TrainingDataSchema, signal);
}

export function loadPhase3Selection(signal?: AbortSignal): Promise<SelectionData> {
  return fetchValidatedJson('phase3/selection.json', SelectionDataSchema, signal);
}

export function loadPhase3Safety(signal?: AbortSignal): Promise<Phase3SafetyData> {
  return fetchValidatedJson('phase3/safety.json', Phase3SafetyDataSchema, signal);
}

export function loadPhase3H2h(signal?: AbortSignal): Promise<Phase3H2hData> {
  return fetchValidatedJson('phase3/h2h.json', Phase3H2hDataSchema, signal);
}

export function loadPhase3Provenance(signal?: AbortSignal): Promise<Phase3ProvenanceData> {
  return fetchValidatedJson('phase3/provenance.json', Phase3ProvenanceDataSchema, signal);
}

export interface Phase3EpisodeBundle {
  episode: EpisodeMeta;
  series: EpisodeSeries;
  fills: EpisodeFills;
  quotes: EpisodeQuotes;
  decisions: EpisodeDecisions;
  behaviour: EpisodeBehaviour;
}

export async function loadPhase3EpisodeBundle(
  episodeId: string,
  signal?: AbortSignal,
): Promise<Phase3EpisodeBundle> {
  const prefix = `phase3/episodes/${episodeId}`;
  const [episode, series, fills, quotes, decisions, behaviour] = await Promise.all([
    fetchValidatedJson(`${prefix}/episode.json`, EpisodeMetaSchema, signal),
    fetchValidatedJson(`${prefix}/series.json`, EpisodeSeriesSchema, signal),
    fetchValidatedJson(`${prefix}/fills.json`, EpisodeFillsSchema, signal),
    fetchValidatedJson(`${prefix}/quotes.json`, EpisodeQuotesSchema, signal),
    fetchValidatedJson(`${prefix}/decisions.json`, EpisodeDecisionsSchema, signal),
    fetchValidatedJson(`${prefix}/behaviour.json`, EpisodeBehaviourSchema, signal),
  ]);
  return { episode, series, fills, quotes, decisions, behaviour };
}
