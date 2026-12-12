const MINUS = '\u2212';

function formatFixedSigned(value: number, decimals: number, alwaysShowPlus: boolean): string {
  const fixedAbs = Math.abs(value).toFixed(decimals);
  const isZero = Number(fixedAbs) === 0;
  if (isZero) {
    return fixedAbs;
  }
  if (value < 0) {
    return `${MINUS}${fixedAbs}`;
  }
  return alwaysShowPlus ? `+${fixedAbs}` : fixedAbs;
}

export function formatPnl(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  return formatFixedSigned(value, 1, false);
}

export function formatSignedPnl(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  return formatFixedSigned(value, decimals, true);
}

export function formatIntervalText(ci: readonly [number, number] | null | undefined): string {
  if (!ci) {
    return '—';
  }
  return `${formatSignedPnl(ci[0])} to ${formatSignedPnl(ci[1])}`;
}

export function formatIntervalBrackets(ci: readonly [number, number] | null | undefined): string {
  if (!ci) {
    return '—';
  }
  return `[${formatSignedPnl(ci[0])}, ${formatSignedPnl(ci[1])}]`;
}

export function formatProbability(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  if (value >= 0 && value < 0.0005) {
    return '<0.001';
  }
  return value.toFixed(3);
}

export interface NiceScaleOptions {
  includeZero?: boolean;
  maxTicks?: number;
}

export function niceLinearTicks(
  minVal: number,
  maxVal: number,
  options: NiceScaleOptions = {},
): { domain: [number, number]; ticks: number[] } {
  const includeZero = options.includeZero ?? false;
  const maxTicks = options.maxTicks ?? 7;

  let lo = includeZero ? Math.min(minVal, 0) : minVal;
  let hi = includeZero ? Math.max(maxVal, 0) : maxVal;

  if (!Number.isFinite(lo) || !Number.isFinite(hi)) {
    return { domain: [0, 1], ticks: [0, 1] };
  }
  if (hi === lo) {
    lo -= 1;
    hi += 1;
  }

  const span = hi - lo;
  const minExp = Math.floor(Math.log10(span / maxTicks)) - 1;
  const mults = [1, 2, 5];

  for (let exp = minExp; exp <= minExp + 6; exp++) {
    const scale = Math.pow(10, exp);
    for (const m of mults) {
      const step = Number((m * scale).toPrecision(10));
      const tLo = Math.floor(lo / step + 1e-9) * step;
      const tHi = Math.ceil(hi / step - 1e-9) * step;
      const count = Math.round((tHi - tLo) / step) + 1;
      if (count <= maxTicks && count >= 3) {
        const ticks: number[] = [];
        for (let k = 0; k < count; k++) {
          ticks.push(Number((tLo + k * step).toFixed(10)));
        }
        return { domain: [ticks[0], ticks[ticks.length - 1]], ticks };
      }
    }
  }

  const step = Math.pow(10, Math.ceil(Math.log10(span / maxTicks)));
  const tLo = Math.floor(lo / step + 1e-9) * step;
  const tHi = Math.ceil(hi / step - 1e-9) * step;
  const count = Math.max(Math.round((tHi - tLo) / step) + 1, 2);
  const ticks: number[] = [];
  for (let k = 0; k < count; k++) {
    ticks.push(Number((tLo + k * step).toFixed(10)));
  }
  return { domain: [ticks[0], ticks[ticks.length - 1]], ticks };
}

export function niceTicksWithZero(
  minVal: number,
  maxVal: number,
): { domain: [number, number]; ticks: number[] } {
  return niceLinearTicks(minVal, maxVal, { includeZero: true });
}

export function formatFixed(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  return formatFixedSigned(value, decimals, false);
}

export function formatPercent(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  return `${(value * 100).toFixed(decimals)}%`;
}

export function formatInteger(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '—';
  }
  return Math.trunc(value).toLocaleString('en-US');
}
