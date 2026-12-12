import { CartesianGrid, Line, LineChart, ReferenceLine, Tooltip, XAxis, YAxis } from 'recharts';
import { ChartContainer } from '@/components/ui/chart';
import { niceLinearTicks } from '@/data/format';

export interface LineSeries {
  key: string;
  label: string;
  color: string;
  width?: number;
  opacity?: number;
  dashed?: boolean;
  dots?: boolean;
}

/** Lines on one shared y axis, with a legend above and a tooltip that lists every series at the hovered x. */
export function LinePanel({
  data,
  xKey,
  series,
  xLabel,
  yLabel,
  format,
  xFormat = (v) => String(v),
  zero = false,
  height = 280,
  xTicks,
  legend = true,
  testId,
}: {
  data: Record<string, number | null>[];
  xKey: string;
  series: LineSeries[];
  xLabel: string;
  yLabel: string;
  format: (v: number) => string;
  xFormat?: (v: number) => string;
  zero?: boolean;
  height?: number;
  xTicks?: number[];
  legend?: boolean;
  testId?: string;
}) {
  const ys = data.flatMap((d) =>
    series.map((s) => d[s.key]).filter((v): v is number => typeof v === 'number'),
  );
  const { domain, ticks } = niceLinearTicks(Math.min(...ys), Math.max(...ys), {
    includeZero: zero,
    maxTicks: 6,
  });
  const xs = data.map((d) => Number(d[xKey]));
  return (
    <div data-testid={testId}>
      <div className="mb-1 text-[11px] text-muted-foreground">{yLabel}</div>
      <ChartContainer
        config={{}}
        className="aspect-auto w-full"
        style={{ height }}
        initialDimension={{ width: 640, height }}
      >
        <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 20 }}>
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis
            dataKey={xKey}
            type="number"
            domain={[Math.min(...xs), Math.max(...xs)]}
            ticks={xTicks}
            tickFormatter={xFormat}
            tickLine={false}
            label={{
              value: xLabel,
              position: 'bottom',
              offset: 4,
              fontSize: 11,
              fill: 'var(--muted-foreground)',
            }}
          />
          <YAxis
            domain={domain}
            ticks={ticks}
            tickFormatter={format}
            tickLine={false}
            axisLine={false}
            width={52}
          />
          {domain[0] < 0 && domain[1] > 0 ? (
            <ReferenceLine y={0} stroke="var(--muted-foreground)" />
          ) : null}
          <Tooltip
            content={({ active, label, payload }) =>
              active && payload?.length ? (
                <div className="rounded-md border bg-popover p-2 text-xs shadow-md">
                  <div className="mb-1 font-medium">
                    {xLabel}: {xFormat(Number(label))}
                  </div>
                  {series
                    .map((s) => ({ s, v: payload.find((p) => p.dataKey === s.key)?.value }))
                    .filter((r) => typeof r.v === 'number')
                    .sort((a, b) => Number(b.v) - Number(a.v))
                    .map(({ s, v }) => (
                      <div key={s.key} className="flex items-center justify-between gap-4">
                        <span className="flex items-center gap-1.5">
                          <span className="h-0.5 w-3" style={{ background: s.color }} />
                          {s.label}
                        </span>
                        <span className="font-mono tabular-num">{format(Number(v))}</span>
                      </div>
                    ))}
                </div>
              ) : null
            }
          />
          {series.map((s) => (
            <Line
              key={s.key}
              dataKey={s.key}
              type="linear"
              stroke={s.color}
              strokeWidth={s.width ?? 2}
              strokeOpacity={s.opacity ?? 1}
              strokeDasharray={s.dashed ? '6 4' : undefined}
              dot={s.dots ? { r: 4, fill: s.color, stroke: 'var(--card)', strokeWidth: 2 } : false}
              activeDot={{ r: 5, stroke: 'var(--card)', strokeWidth: 2 }}
              isAnimationActive={false}
              connectNulls
            />
          ))}
        </LineChart>
      </ChartContainer>
      {legend && series.length > 1 ? (
        <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs">
          {series.map((s) => (
            <li key={s.key} className="flex items-center gap-1.5">
              <svg width="16" height="4" aria-hidden="true">
                <line
                  x1="0"
                  y1="2"
                  x2="16"
                  y2="2"
                  stroke={s.color}
                  strokeWidth="2"
                  strokeDasharray={s.dashed ? '5 3' : undefined}
                />
              </svg>
              {s.label}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
