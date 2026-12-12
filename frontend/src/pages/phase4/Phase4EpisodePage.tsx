import { EpisodeExplorerView } from '@/components/episode/EpisodeExplorerView';
import { loadPhase4EpisodeBundle } from '@/data/loaders-phase4';
import type { Phase4Index } from '@/data/schemas-phase4';

export function Phase4EpisodePage({ index }: { index: Phase4Index }) {
  return (
    <EpisodeExplorerView
      index={index}
      basePath="/phase4/episodes"
      indexFileLabel="data/phase4/index.json"
      baselinePolicy="s5h"
      behaviourLabels={index.behaviour_labels}
      loadBundle={loadPhase4EpisodeBundle}
    />
  );
}
