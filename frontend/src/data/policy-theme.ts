const LEARNED_POLICIES = new Set(['s5h', 's5d', 's5m', 's6r', 's6a', 's7', 'heuristic', 'bandit']);

export function getPolicyColor(policy: string): string {
  if (policy === 's4_joint') {
    return 'var(--incumbent)';
  }
  if (policy === 'p4') {
    return 'var(--series-p4)';
  }
  if (LEARNED_POLICIES.has(policy)) {
    return 'var(--learned)';
  }
  if (policy === 's2_fee' || policy === 's2') {
    return 'var(--analytical-alt)';
  }
  return 'var(--analytical)';
}

export function getPolicyBadgeClass(policy: string): string {
  if (policy === 's4_joint') {
    return 'bg-incumbent font-mono text-white dark:text-slate-950';
  }
  if (policy === 'p4') {
    return 'bg-series-p4 font-mono text-white dark:text-slate-950';
  }
  if (LEARNED_POLICIES.has(policy)) {
    return 'bg-learned font-mono text-white dark:text-slate-950';
  }
  if (policy === 's2_fee' || policy === 's2') {
    return 'bg-analytical-alt font-mono text-white dark:text-slate-950';
  }
  return 'bg-analytical font-mono text-white dark:text-slate-950';
}
