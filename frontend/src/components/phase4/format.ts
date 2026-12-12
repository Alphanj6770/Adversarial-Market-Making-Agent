const MINUS = '−';

/** Signed fixed-point number with a true minus sign; a missing value is a dash, never zero. */
export function signed(v: number | null | undefined, decimals = 1): string {
  if (v === null || v === undefined || !Number.isFinite(v)) {
    return '—';
  }
  const a = Math.abs(v).toFixed(decimals);
  return Number(a) === 0 ? a : `${v < 0 ? MINUS : '+'}${a}`;
}

export function plain(v: number | null | undefined, decimals = 1): string {
  if (v === null || v === undefined || !Number.isFinite(v)) {
    return '—';
  }
  const a = Math.abs(v).toFixed(decimals);
  return v < 0 && Number(a) !== 0 ? `${MINUS}${a}` : a;
}

export function percent(v: number | null | undefined, decimals = 0): string {
  return v === null || v === undefined || !Number.isFinite(v)
    ? '—'
    : `${plain(v * 100, decimals)}%`;
}

const SERIES: Record<string, string> = {
  s5h: 'var(--series-s5h)',
  p4: 'var(--series-p4)',
  s4_tuned: 'var(--series-s4t)',
  s6r: 'var(--series-s6r)',
};

/** Colour follows the policy on every Phase 4 chart; policies outside the four main ones are neutral. */
export function seriesColor(policy: string): string {
  return SERIES[policy.split('#')[0]] ?? 'var(--series-other)';
}

/** Second identity channel for the neutral policies, which share one grey. */
export function seriesDashed(policy: string): boolean {
  return policy === 's2_fee';
}

/** Sequential (one hue) or diverging (blue above zero, orange below) shading behind printed numbers. */
export function shade(v: number | null, max: number, mode: 'seq' | 'div'): string | undefined {
  if (v === null || !Number.isFinite(v) || max <= 0) {
    return undefined;
  }
  const k = Math.min(1, Math.abs(v) / max);
  const hue = mode === 'div' && v < 0 ? 'var(--analytical)' : 'var(--learned)';
  return `color-mix(in oklab, ${hue} ${(k * 42).toFixed(1)}%, transparent)`;
}
