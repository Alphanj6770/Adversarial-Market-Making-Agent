export type BehaviourGroup = 'cautious' | 'forecast' | 'aggressive' | 'withdraw' | 'keep';

export interface BehaviourGroupMeta {
  group: BehaviourGroup;
  label: string;
  colorVar: string;
}

export const BEHAVIOUR_GROUPS: readonly BehaviourGroupMeta[] = [
  { group: 'cautious', label: 'Cautious (S2 family)', colorVar: 'var(--beh-cautious)' },
  { group: 'forecast', label: 'Forecast (S3 family)', colorVar: 'var(--beh-forecast)' },
  { group: 'aggressive', label: 'Aggressive (S4 family)', colorVar: 'var(--beh-aggressive)' },
  { group: 'withdraw', label: 'Withdraw', colorVar: 'var(--beh-withdraw)' },
  { group: 'keep', label: 'Keep current quotes', colorVar: 'var(--beh-keep)' },
];

export function getBehaviourGroup(action: string | null | undefined): BehaviourGroup {
  if (!action || action === 'withdraw') {
    return 'withdraw';
  }
  if (action === 'keep') {
    return 'keep';
  }
  if (action.startsWith('s2_fee')) {
    return 'cautious';
  }
  if (action.startsWith('s3_')) {
    return 'forecast';
  }
  if (action.startsWith('s4_')) {
    return 'aggressive';
  }
  return 'keep';
}

export function getBehaviourColor(action: string | null | undefined): string {
  if (!action) {
    return 'var(--muted)';
  }
  const group = getBehaviourGroup(action);
  return BEHAVIOUR_GROUPS.find((g) => g.group === group)?.colorVar ?? 'var(--muted-foreground)';
}
