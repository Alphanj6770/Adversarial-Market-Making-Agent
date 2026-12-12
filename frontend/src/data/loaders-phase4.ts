import type { z } from 'zod';
import { fetchValidatedJson, type Phase3EpisodeBundle } from './loaders';
import {
  EpisodeBehaviourSchema,
  EpisodeDecisionsSchema,
  EpisodeFillsSchema,
  EpisodeMetaSchema,
  EpisodeQuotesSchema,
  EpisodeSeriesSchema,
} from './schemas';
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
} from './schemas-phase4';

const file =
  <S extends z.ZodTypeAny>(name: string, schema: S) =>
  (signal?: AbortSignal): Promise<z.output<S>> =>
    fetchValidatedJson<z.output<S>>(`phase4/${name}.json`, schema, signal);

export const loadPhase4Index = file('index', Phase4IndexSchema);
export const loadPhase4Overview = file('overview', Phase4OverviewSchema);
export const loadPhase4Studies = file('studies', Phase4StudiesSchema);
export const loadPhase4Risk = file('risk', Phase4RiskSchema);
export const loadPhase4Flow = file('flow', Phase4FlowSchema);
export const loadPhase4Estimators = file('estimators', Phase4EstimatorsSchema);
export const loadPhase4Competition = file('competition', Phase4CompetitionSchema);
export const loadPhase4Training = file('training', Phase4TrainingSchema);
export const loadPhase4Strategy = file('strategy', Phase4StrategySchema);
export const loadPhase4Provenance = file('provenance', Phase4ProvenanceSchema);

/** The replay files have the same shape as in Phase 3, so the episode explorer is shared. */
export async function loadPhase4EpisodeBundle(
  id: string,
  signal?: AbortSignal,
): Promise<Phase3EpisodeBundle> {
  const p = `phase4/episodes/${id}`;
  const [episode, series, fills, quotes, decisions, behaviour] = await Promise.all([
    fetchValidatedJson(`${p}/episode.json`, EpisodeMetaSchema, signal),
    fetchValidatedJson(`${p}/series.json`, EpisodeSeriesSchema, signal),
    fetchValidatedJson(`${p}/fills.json`, EpisodeFillsSchema, signal),
    fetchValidatedJson(`${p}/quotes.json`, EpisodeQuotesSchema, signal),
    fetchValidatedJson(`${p}/decisions.json`, EpisodeDecisionsSchema, signal),
    fetchValidatedJson(`${p}/behaviour.json`, EpisodeBehaviourSchema, signal),
  ]);
  return { episode, series, fills, quotes, decisions, behaviour };
}
