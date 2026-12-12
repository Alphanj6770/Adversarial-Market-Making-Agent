import * as React from 'react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Customized,
  ReferenceLine,
  Tooltip as RechartsTooltip,
  useXAxisScale,
  useYAxisTicks,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowDownRight, ArrowUpRight, BarChart2, Info, Minus, Table2 } from 'lucide-react';
import { DataErrorAlert } from '@/components/data-error-alert';
import { Badge } from '@/components/ui/badge';
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { ChartContainer, type ChartConfig } from '@/components/ui/chart';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import {
  formatInteger,
  formatIntervalBrackets,
  formatProbability,
  formatSignedPnl,
  niceTicksWithZero,
} from '@/data/format';
import { loadPhase3Robustness } from '@/data/loaders';
import type { ContrastReading, Phase3ContrastRow, RobustnessArmRow } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

const chartConfig: ChartConfig = {
  mean: { label: 'Mean paired difference' },
  ci: { label: 'Governing 95% CI' },
};

interface ArmVisualRow {
  arm: string;
  description: string;
  episodes: number;
  selectedRow: RobustnessArmRow | null;
  baselineRow: RobustnessArmRow | null;
  contrast: Phase3ContrastRow | null;
  span: [number, number];
}

function readingBadge(reading: ContrastReading) {
  if (reading === 'higher') {
    return {
      label: 'higher',
      cls: 'border-status-ok/45 bg-status-ok-bg text-status-ok',
      color: 'var(--status-ok)',
      icon: <ArrowUpRight className="size-3" />,
    };
  }
  if (reading === 'lower') {
    return {
      label: 'lower',
      cls: 'border-status-bad/45 bg-status-bad-bg text-status-bad',
      color: 'var(--status-bad)',
      icon: <ArrowDownRight className="size-3" />,
    };
  }
  return {
    label: 'inconclusive',
    cls: 'border-border bg-muted text-muted-foreground',
    color: 'var(--muted-foreground)',
    icon: <Minus className="size-3" />,
  };
}

function RobustnessIntervalsLayer({ rowByArm }: { rowByArm: Map<string, ArmVisualRow> }) {
  const xScale = useXAxisScale();
  const yTicks = useYAxisTicks('arm');
  if (!xScale || !yTicks) {
    return null;
  }

  return (
    <g data-testid="robustness-intervals-layer">
      {yTicks.map((tick) => {
        const item = rowByArm.get(String(tick.value));
        if (!item?.contrast) {
          return null;
        }
        const c = item.contrast;
        const cy = tick.coordinate;
        const loPx = xScale(c.ci[0]);
        const hiPx = xScale(c.ci[1]);
        const meanPx = xScale(c.mean);
        if (loPx === undefined || hiPx === undefined || meanPx === undefined) {
          return null;
        }
        const meta = readingBadge(c.reading);
        const left = Math.min(loPx, hiPx);
        const width = Math.max(Math.abs(hiPx - loPx), 2);
        return (
          <g key={item.arm}>
            <rect
              x={left}
              y={cy - 4.5}
              width={width}
              height={9}
              rx={4.5}
              fill={meta.color}
              fillOpacity={0.35}
            />
            <line x1={left} y1={cy} x2={left + width} y2={cy} stroke={meta.color} strokeWidth={2} />
            <circle
              cx={meanPx}
              cy={cy}
              r={5}
              fill={meta.color}
              stroke="var(--card)"
              strokeWidth={1.75}
            />
          </g>
        );
      })}
    </g>
  );
}

export function Phase3RobustnessPage() {
  const state = useDataResource(loadPhase3Robustness);
  const [selectedPolicy, setSelectedPolicy] = React.useState<string>('s5h');

  if (state.status === 'error') {
    return <DataErrorAlert error={state.error} onRetry={state.reload} />;
  }
  if (state.status === 'loading') {
    return (
      <div className="space-y-5" data-testid="robustness-loading">
        <Skeleton className="h-28 w-full rounded-xl" />
        <Skeleton className="h-96 w-full rounded-xl" />
      </div>
    );
  }

  const data = state.data;
  const candidateOptions = Array.from(
    new Set(data.arms.flatMap((arm) => arm.contrasts.map((c) => c.a))),
  );

  const activePolicy = candidateOptions.includes(selectedPolicy) ? selectedPolicy : data.champion;

  const armRows: ArmVisualRow[] = data.arms.map((arm) => {
    const baselineRow = arm.rows.find((r) => r.name === data.baseline) ?? null;
    const selectedRow = arm.rows.find((r) => r.name === activePolicy) ?? null;
    const contrast =
      arm.contrasts.find((c) => c.a === activePolicy && c.b === data.baseline) ?? null;
    return {
      arm: arm.arm,
      description: arm.description,
      episodes: arm.episodes,
      selectedRow,
      baselineRow,
      contrast,
      span: contrast ? contrast.ci : [0, 0],
    };
  });

  const sharedBounds = armRows.reduce<[number, number]>(
    (acc, item) => {
      if (!item.contrast) {
        return acc;
      }
      return [
        Math.min(acc[0], item.contrast.ci[0], item.contrast.mean),
        Math.max(acc[1], item.contrast.ci[1], item.contrast.mean),
      ];
    },
    [-5, 5],
  );
  const { domain: axisDomain, ticks: axisTicks } = niceTicksWithZero(
    sharedBounds[0],
    sharedBounds[1],
  );
  const rowByArm = new Map(armRows.map((r) => [r.arm, r]));

  return (
    <div className="space-y-6">
      <Card data-testid="robustness-header-card">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>Stress &amp; robustness checks ({data.arms.length} arms)</CardTitle>
              <CardDescription>
                Paired differences vs frozen incumbent{' '}
                <code className="font-mono">{data.baseline}</code> on stress seeds{' '}
                {data.stress_seeds[0]}–{data.stress_seeds[1]}.
              </CardDescription>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <span className="text-muted-foreground">Evaluated policy:</span>
              <Select value={activePolicy} onValueChange={(v) => v && setSelectedPolicy(v)}>
                <SelectTrigger
                  size="sm"
                  className="font-mono text-xs"
                  data-testid="robustness-policy-select"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {candidateOptions.map((pol) => (
                    <SelectItem key={pol} value={pol} className="font-mono text-xs">
                      {pol}
                      {pol === data.champion ? ' (champion)' : ''}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
        </CardHeader>
        <CardFooter className="flex items-start gap-2 text-xs text-muted-foreground">
          <Info className="mt-0.5 size-3.5 shrink-0" />
          <span>{data.note}</span>
        </CardFooter>
      </Card>

      {/* Shared axis interval plot */}
      <Tabs defaultValue="chart" className="gap-0">
        <Card data-testid="robustness-axis-card">
          <CardHeader className="border-b">
            <div>
              <CardTitle>
                Shared-axis interval: {activePolicy} &minus; {data.baseline}
              </CardTitle>
              <CardDescription>
                Governing 95% confidence interval in ticks per episode across all stress arms.
              </CardDescription>
            </div>
            <CardAction>
              <TabsList>
                <TabsTrigger value="chart">
                  <BarChart2 className="size-3.5" />
                  <span>Chart</span>
                </TabsTrigger>
                <TabsTrigger value="table">
                  <Table2 className="size-3.5" />
                  <span>Table</span>
                </TabsTrigger>
              </TabsList>
            </CardAction>
          </CardHeader>

          <CardContent className="pt-4">
            <TabsContent value="chart">
              <div className="w-full overflow-x-auto">
                <div style={{ minWidth: 780 }}>
                  <ChartContainer
                    config={chartConfig}
                    className="aspect-auto h-80 w-full"
                    initialDimension={{ width: 820, height: 320 }}
                  >
                    <ComposedChart
                      data={armRows}
                      layout="vertical"
                      margin={{ top: 10, right: 24, left: 16, bottom: 24 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis
                        type="number"
                        domain={axisDomain}
                        ticks={axisTicks}
                        tickLine={false}
                        label={{
                          value: `Paired P&L difference: ${activePolicy} − ${data.baseline} (ticks)`,
                          position: 'bottom',
                          offset: 8,
                          fontSize: 12,
                          fill: 'var(--muted-foreground)',
                        }}
                      />
                      <YAxis
                        yAxisId="arm"
                        type="category"
                        dataKey="arm"
                        width={245}
                        tick={(tp: {
                          x?: string | number;
                          y?: string | number;
                          payload?: { value?: string };
                        }) => {
                          const item = tp.payload?.value
                            ? rowByArm.get(String(tp.payload.value))
                            : undefined;
                          const desc = item?.description ?? String(tp.payload?.value ?? '');
                          let line1 = desc;
                          let line2: string | null = null;
                          if (desc.length > 34) {
                            const splitAt = desc.lastIndexOf(' ', 34);
                            if (splitAt > 12) {
                              line1 = desc.slice(0, splitAt);
                              line2 = desc.slice(splitAt + 1);
                            }
                          }
                          return (
                            <g transform={`translate(${Number(tp.x ?? 0)},${Number(tp.y ?? 0)})`}>
                              <title>{item ? `${item.arm}: ${item.description}` : desc}</title>
                              {line2 ? (
                                <text
                                  x={-8}
                                  y={0}
                                  textAnchor="end"
                                  fontSize={11}
                                  fill="var(--foreground)"
                                >
                                  <tspan x={-8} dy={-2}>
                                    {line1}
                                  </tspan>
                                  <tspan x={-8} dy={13}>
                                    {line2}
                                  </tspan>
                                </text>
                              ) : (
                                <text
                                  x={-8}
                                  y={0}
                                  dy={4}
                                  textAnchor="end"
                                  fontSize={11}
                                  fill="var(--foreground)"
                                >
                                  {line1}
                                </text>
                              )}
                            </g>
                          );
                        }}
                      />
                      <YAxis
                        yAxisId="stats"
                        type="category"
                        dataKey="arm"
                        orientation="right"
                        width={185}
                        tickLine={false}
                        axisLine={false}
                        tick={(tp: {
                          x?: string | number;
                          y?: string | number;
                          payload?: { value?: string };
                        }) => {
                          const item = tp.payload?.value
                            ? rowByArm.get(String(tp.payload.value))
                            : undefined;
                          const label = item?.contrast
                            ? `${formatSignedPnl(item.contrast.mean)} ${formatIntervalBrackets(item.contrast.ci)}`
                            : 'Not evaluated';
                          return (
                            <text
                              x={Number(tp.x ?? 0) + 8}
                              y={Number(tp.y ?? 0)}
                              dy={4}
                              fontSize={11.5}
                              fontFamily="var(--font-mono)"
                              fill="var(--muted-foreground)"
                            >
                              {label}
                            </text>
                          );
                        }}
                      />
                      <ReferenceLine
                        yAxisId="arm"
                        x={0}
                        stroke="var(--foreground)"
                        strokeOpacity={0.6}
                        strokeDasharray="4 4"
                      />
                      <RechartsTooltip
                        content={({ active, payload }) => {
                          const item = payload?.[0]?.payload as ArmVisualRow | undefined;
                          if (!active || !item) {
                            return null;
                          }
                          return (
                            <div className="min-w-60 space-y-1 rounded-lg border bg-popover p-2.5 text-xs text-popover-foreground shadow-md">
                              <div className="font-mono font-semibold">{item.arm}</div>
                              <div className="text-[11px] text-muted-foreground">
                                {item.description} ({formatInteger(item.episodes)} ep)
                              </div>
                              {item.contrast ? (
                                <div className="space-y-0.5 pt-1 font-mono text-[11px] tabular-num">
                                  <div>Mean diff: {formatSignedPnl(item.contrast.mean)} ticks</div>
                                  <div>95% CI: {formatIntervalBrackets(item.contrast.ci)}</div>
                                  <div>Reading: {item.contrast.reading}</div>
                                </div>
                              ) : (
                                <div className="pt-1 text-muted-foreground">
                                  {activePolicy} not evaluated in this arm.
                                </div>
                              )}
                            </div>
                          );
                        }}
                      />
                      <Bar
                        yAxisId="arm"
                        dataKey="span"
                        fill="transparent"
                        stroke="none"
                        isAnimationActive={false}
                      />
                      <Bar
                        yAxisId="stats"
                        dataKey="span"
                        fill="transparent"
                        barSize={0}
                        tooltipType="none"
                        isAnimationActive={false}
                      />
                      <Customized component={<RobustnessIntervalsLayer rowByArm={rowByArm} />} />
                    </ComposedChart>
                  </ChartContainer>
                </div>
              </div>
            </TabsContent>

            <TabsContent value="table" data-testid="robustness-arm-table-tab">
              <ArmBreakdownTable
                armRows={armRows}
                activePolicy={activePolicy}
                baseline={data.baseline}
              />
            </TabsContent>
          </CardContent>
        </Card>
      </Tabs>

      {/* Always-visible one-row-per-arm summary table */}
      <Card data-testid="robustness-arms-table-card">
        <CardHeader className="border-b">
          <CardTitle>Arm-by-arm summary</CardTitle>
          <CardDescription>
            Mean P&amp;L for {activePolicy} and {data.baseline}, plus the governing 95% interval
            reading.
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-2">
          <ArmBreakdownTable
            armRows={armRows}
            activePolicy={activePolicy}
            baseline={data.baseline}
          />
        </CardContent>
      </Card>
    </div>
  );
}

function ArmBreakdownTable({
  armRows,
  activePolicy,
  baseline,
}: {
  armRows: ArmVisualRow[];
  activePolicy: string;
  baseline: string;
}) {
  return (
    <div className="overflow-x-auto">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Stress arm</TableHead>
            <TableHead>Description</TableHead>
            <TableHead className="text-right">Ep</TableHead>
            <TableHead className="text-right font-mono">{activePolicy} P&amp;L</TableHead>
            <TableHead className="text-right font-mono">{baseline} P&amp;L</TableHead>
            <TableHead className="text-right">Diff &amp; 95% CI</TableHead>
            <TableHead className="text-right">p (seed cluster)</TableHead>
            <TableHead className="text-right">Reading</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody className="text-xs">
          {armRows.map((item) => {
            const c = item.contrast;
            const badge = c ? readingBadge(c.reading) : null;
            return (
              <TableRow key={item.arm} data-testid={`robustness-row-${item.arm}`}>
                <TableCell className="font-mono font-semibold">{item.arm}</TableCell>
                <TableCell className="whitespace-normal text-muted-foreground">
                  {item.description}
                </TableCell>
                <TableCell className="text-right font-mono tabular-num">
                  {formatInteger(item.episodes)}
                </TableCell>
                <TableCell className="text-right font-mono font-semibold text-learned tabular-num">
                  {item.selectedRow ? formatSignedPnl(item.selectedRow.pnl_mean) : '—'}
                </TableCell>
                <TableCell className="text-right font-mono text-incumbent tabular-num">
                  {item.baselineRow ? formatSignedPnl(item.baselineRow.pnl_mean) : '—'}
                </TableCell>
                <TableCell className="text-right font-mono tabular-num">
                  {c ? `${formatSignedPnl(c.mean)} ${formatIntervalBrackets(c.ci)}` : '—'}
                </TableCell>
                <TableCell className="text-right font-mono tabular-num">
                  {c ? formatProbability(c.p_seed_cluster) : '—'}
                </TableCell>
                <TableCell className="text-right">
                  {badge ? (
                    <Badge variant="outline" className={badge.cls}>
                      {badge.icon}
                      <span>{badge.label}</span>
                    </Badge>
                  ) : (
                    <Badge variant="outline" className="text-muted-foreground">
                      Not run
                    </Badge>
                  )}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}
