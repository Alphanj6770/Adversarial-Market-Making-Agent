import { describe, expect, it } from 'vitest';
import {
  formatFixed,
  formatInteger,
  formatIntervalBrackets,
  formatIntervalText,
  formatPercent,
  formatPnl,
  formatProbability,
  formatSignedPnl,
  niceLinearTicks,
  niceTicksWithZero,
} from '@/data/format';

describe('format utilities', () => {
  it('formats P&L and contrasts to 1 decimal place with Unicode minus', () => {
    expect(formatSignedPnl(-0.19566)).toBe('\u22120.2');
    expect(formatSignedPnl(97.605)).toBe('+97.6');
    expect(formatSignedPnl(206.6)).toBe('+206.6');
    expect(formatPnl(-2.3374)).toBe('\u22122.3');
    expect(formatPnl(88.94)).toBe('88.9');
  });

  it('normalizes signed zero cleanly to 0.0', () => {
    expect(formatSignedPnl(0)).toBe('0.0');
    expect(formatSignedPnl(-0.0001)).toBe('0.0');
    expect(formatPnl(-0.04)).toBe('0.0');
  });

  it('formats confidence intervals cleanly', () => {
    expect(formatIntervalText([-2.3374, 2.0617])).toBe('\u22122.3 to +2.1');
    expect(formatIntervalBrackets([-2.3374, 2.0617])).toBe('[\u22122.3, +2.1]');
  });

  it('formats probabilities to 3 decimals, renders <0.001 near zero, and percentages/integers consistently', () => {
    expect(formatProbability(0.86028)).toBe('0.860');
    expect(formatProbability(0.03849)).toBe('0.038');
    expect(formatProbability(0.0002499)).toBe('<0.001');
    expect(formatProbability(0.00049)).toBe('<0.001');
    expect(formatProbability(0.0005)).toBe('0.001');
    expect(formatProbability(0)).toBe('<0.001');
    expect(formatFixed(1.68176, 2)).toBe('1.68');
    expect(formatPercent(0.69737, 1)).toBe('69.7%');
    expect(formatInteger(2741090)).toBe('2,741,090');
  });

  it('renders em dash for null or undefined inputs', () => {
    expect(formatPnl(null)).toBe('—');
    expect(formatSignedPnl(undefined)).toBe('—');
    expect(formatProbability(null)).toBe('—');
    expect(formatFixed(null)).toBe('—');
    expect(formatPercent(null)).toBe('—');
    expect(formatIntervalText(null)).toBe('—');
  });

  it('builds evenly spaced round axis ticks across linear ranges', () => {
    const negToPos = niceTicksWithZero(-3.39, 8.2);
    expect(negToPos.ticks).toContain(0);
    expect(negToPos.ticks).toEqual([-5, 0, 5, 10]);

    const small = niceTicksWithZero(-1.2, 3.8);
    expect(small.ticks).toContain(0);
    expect(small.ticks).toEqual([-2, -1, 0, 1, 2, 3, 4]);

    const price = niceLinearTicks(998, 1021);
    expect(price.ticks).toEqual([995, 1000, 1005, 1010, 1015, 1020, 1025]);

    const scatter = niceLinearTicks(-526, 318, { includeZero: true });
    expect(scatter.ticks).toEqual([-600, -400, -200, 0, 200, 400]);

    const networks = niceLinearTicks(-24, 108, { includeZero: true });
    expect(networks.ticks).toEqual([-50, 0, 50, 100, 150]);

    const probs = niceLinearTicks(0, 0.3, { includeZero: true, maxTicks: 5 });
    expect(probs.ticks).toEqual([0, 0.1, 0.2, 0.3]);

    for (const scale of [price, scatter, networks, probs]) {
      const diffs = scale.ticks.slice(1).map((t, i) => Number((t - scale.ticks[i]).toFixed(10)));
      expect(new Set(diffs).size).toBe(1);
    }
  });
});
