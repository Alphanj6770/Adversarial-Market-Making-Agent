import { EpisodeExplorerView } from '@/components/episode/EpisodeExplorerView';
import { loadPhase2EpisodeBundle } from '@/data/loaders';
import type { IndexData } from '@/data/schemas';

interface Phase2EpisodePageProps {
  index: IndexData;
}

export function Phase2EpisodePage({ index }: Phase2EpisodePageProps) {
  return (
    <EpisodeExplorerView
      index={index}
      basePath="/episodes"
      indexFileLabel="data/index.json"
      baselinePolicy="s2_fee"
      behaviourLabels={{}}
      loadBundle={loadPhase2EpisodeBundle}
      fallbackNote="Re-run deterministically from frozen bundles (trend regime, seed 5001). Baseline policy is s2_fee; s2_fee and s3_alpha explain quotes with quoteSteps waterfalls, while s4_joint uses s4Choice."
    />
  );
}
