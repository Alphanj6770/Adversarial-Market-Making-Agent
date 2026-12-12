import * as React from 'react';
import type { Phase4Index } from '@/data/schemas-phase4';

/** Display names come from data/phase4/index.json, never from the UI code. */
export const LabelsContext = React.createContext<Phase4Index['labels']>({});

export function useLabel(): (policy: string) => string {
  const labels = React.useContext(LabelsContext);
  return React.useCallback((p: string) => labels[p]?.label ?? p, [labels]);
}
