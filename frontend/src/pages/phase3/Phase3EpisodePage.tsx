import { DataErrorAlert } from '@/components/data-error-alert';
import { EpisodeExplorerView } from '@/components/episode/EpisodeExplorerView';
import { Skeleton } from '@/components/ui/skeleton';
import { loadPhase3Behaviour, loadPhase3EpisodeBundle } from '@/data/loaders';
import type { Phase3IndexData } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

interface Phase3EpisodePageProps {
  index: Phase3IndexData;
}

export function Phase3EpisodePage({ index }: Phase3EpisodePageProps) {
  const behaviourMetaState = useDataResource(loadPhase3Behaviour);

  if (behaviourMetaState.status === 'error') {
    return <DataErrorAlert error={behaviourMetaState.error} onRetry={behaviourMetaState.reload} />;
  }

  if (behaviourMetaState.status === 'loading') {
    return (
      <div className="space-y-4" data-testid="episode-loading">
        <Skeleton className="h-24 w-full rounded-xl" />
        <Skeleton className="h-[520px] w-full rounded-xl" />
      </div>
    );
  }

  return (
    <EpisodeExplorerView
      index={index}
      basePath="/phase3/episodes"
      indexFileLabel="data/phase3/index.json"
      baselinePolicy="s4_joint"
      behaviourLabels={behaviourMetaState.data.labels}
      loadBundle={loadPhase3EpisodeBundle}
    />
  );
}
