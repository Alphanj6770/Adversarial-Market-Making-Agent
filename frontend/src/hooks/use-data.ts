import * as React from 'react';
import { DataLoadError } from '@/data/loaders';

export type DataState<T> =
  | { status: 'loading'; data: null; error: null; reload: () => void }
  | { status: 'error'; data: null; error: DataLoadError; reload: () => void }
  | { status: 'ready'; data: T; error: null; reload: () => void };

export function useDataResource<T>(loader: (signal: AbortSignal) => Promise<T>): DataState<T> {
  const [attempt, setAttempt] = React.useState(0);
  const [data, setData] = React.useState<T | null>(null);
  const [error, setError] = React.useState<DataLoadError | null>(null);
  const [status, setStatus] = React.useState<'loading' | 'error' | 'ready'>('loading');

  const reload = React.useCallback(() => {
    setAttempt((prev) => prev + 1);
  }, []);

  React.useEffect(() => {
    const controller = new AbortController();
    setStatus('loading');
    setError(null);

    loader(controller.signal)
      .then((loaded) => {
        if (controller.signal.aborted) {
          return;
        }
        setData(loaded);
        setStatus('ready');
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) {
          return;
        }
        if (err instanceof DataLoadError) {
          setError(err);
        } else {
          const message = err instanceof Error ? err.message : String(err);
          setError(new DataLoadError('unknown', message));
        }
        setStatus('error');
      });

    return () => controller.abort();
  }, [loader, attempt]);

  return React.useMemo(() => {
    if (status === 'ready' && data !== null) {
      return { status: 'ready', data, error: null, reload };
    }
    if (status === 'error' && error !== null) {
      return { status: 'error', data: null, error, reload };
    }
    return { status: 'loading', data: null, error: null, reload };
  }, [status, data, error, reload]);
}
