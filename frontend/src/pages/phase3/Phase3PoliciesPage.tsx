import * as React from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { BarChart2, CheckCircle2, Info, ShieldAlert, Table2 } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Customized,
  LabelList,
  ReferenceLine,
  Scatter,
  ScatterChart,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { DataErrorAlert } from '@/components/data-error-alert';
import { RegimeHeatmapCard } from '@/components/regime-heatmap-card';
import { SortableColumnHeader, SortableTable } from '@/components/sortable-table';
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
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import {
  formatFixed,
  formatInteger,
  formatPercent,
  formatSignedPnl,
  niceLinearTicks,
} from '@/data/format';
import { loadPhase3Distribution, loadPhase3Policies, loadPhase3Regimes } from '@/data/loaders';
import type { DistributionBlock, DistributionQuantiles, Phase3PolicyRow } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

const scatterChartConfig: ChartConfig = {
  pnl_mean: { label: 'Mean P&L (ticks)' },
  rms_inv: { label: 'RMS inventory (lots)' },
};

const histChartConfig: ChartConfig = {
  primary: { label: 'Primary series' },
  overlay: { label: 'Comparison series' },
};

function PolicyBadges({ row, baseline }: { row: Phase3PolicyRow; baseline: string }) {
  return (
    <div className="flex flex-wrap items-center gap-1">
      {row.is_candidate ? (
        <Badge className="h-5 bg-learned px-1.5 text-[10px] text-white dark:text-slate-950">
          Promoted
        </Badge>
      ) : null}
      {row.name === baseline ? (
        <Badge variant="outline" className="h-5 border-incumbent/60 px-1.5 text-[10px]">
          Incumbent
        </Badge>
      ) : null}
      {row.is_learned ? (
        <Badge variant="secondary" className="h-5 px-1.5 text-[10px]">
          Learned
        </Badge>
      ) : null}
      {row.infeasible.length > 0 ? (
        <Tooltip>
          <TooltipTrigger
            render={
              <Badge
                variant="outline"
                className="h-5 cursor-help border-status-bad/45 bg-status-bad-bg px-1.5 text-[10px] text-status-bad"
              />
            }
          >
            Infeasible
          </TooltipTrigger>
          <TooltipContent className="font-mono text-xs">
            Missed limits: {row.infeasible.join(', ')} (not a safety violation)
          </TooltipContent>
        </Tooltip>
      ) : null}
    </div>
  );
}

function QuantilesStrip({
  label,
  q,
  unit,
}: {
  label: string;
  q: DistributionQuantiles;
  unit: string;
}) {
  return (
    <div className="rounded-md border bg-muted/25 px-3 py-2 text-[11px]">
      <div className="mb-1 flex items-center justify-between gap-2 font-medium">
        <span className="font-mono text-foreground">{label}</span>
        <span className="text-muted-foreground">{unit}</span>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 font-mono tabular-num">
        <span className="whitespace-nowrap">p01 {formatSignedPnl(q.p01)}</span>
        <span className="whitespace-nowrap">p05 {formatSignedPnl(q.p05)}</span>
        <span className="whitespace-nowrap">p25 {formatSignedPnl(q.p25)}</span>
        <span className="whitespace-nowrap font-semibold text-foreground">
          p50 {formatSignedPnl(q.p50)}
        </span>
        <span className="whitespace-nowrap">p75 {formatSignedPnl(q.p75)}</span>
        <span className="whitespace-nowrap">p95 {formatSignedPnl(q.p95)}</span>
        <span className="whitespace-nowrap">p99 {formatSignedPnl(q.p99)}</span>
      </div>
    </div>
  );
}

const SCATTER_LABEL_OFFSETS: Record<
  string,
  { dx: number; dy: number; anchor: 'start' | 'end' | 'middle' }
> = {
  s5h: { dx: -8, dy: -8, anchor: 'end' },
  s7: { dx: 8, dy: -8, anchor: 'start' },
  s6r: { dx: 0, dy: -9, anchor: 'middle' },
  heuristic: { dx: -6, dy: 14, anchor: 'end' },
  s5d: { dx: -6, dy: -10, anchor: 'end' },
  s6a: { dx: 4, dy: -14, anchor: 'start' },
  s4_joint: { dx: 8, dy: 14, anchor: 'start' },
  s4_tuned: { dx: 0, dy: -9, anchor: 'middle' },
  s2_fee: { dx: 0, dy: -9, anchor: 'middle' },
  s3_alpha: { dx: 0, dy: 14, anchor: 'middle' },
  s5m: { dx: 0, dy: -9, anchor: 'middle' },
  random: { dx: 0, dy: -9, anchor: 'middle' },
};

function ScatterPointLabel(props: {
  x?: number | string;
  y?: number | string;
  value?: string | number | boolean | null;
}) {
  const name = props.value !== undefined && props.value !== null ? String(props.value) : '';
  const off = SCATTER_LABEL_OFFSETS[name] ?? { dx: 0, dy: -8, anchor: 'middle' };
  const x = Number(props.x ?? 0) + off.dx;
  const y = Number(props.y ?? 0) + off.dy;
  return (
    <text
      x={x}
      y={y}
      textAnchor={off.anchor}
      fontSize={11}
      fontFamily="var(--font-mono)"
      fill="var(--foreground)"
    >
      {name}
    </text>
  );
}

function buildHistogramRows(block: DistributionBlock, seriesA: string, seriesB?: string) {
  const countsA = block.counts[seriesA] ?? [];
  const countsB = seriesB ? (block.counts[seriesB] ?? []) : [];
  return block.bin_start.map((start, i) => ({
    start,
    end: start + block.bin_width,
    binLabel: `${start}..${start + block.bin_width}`,
    a: countsA[i] ?? 0,
    b: seriesB ? (countsB[i] ?? 0) : 0,
  }));
}

export function Phase3PoliciesPage() {
  const policiesState = useDataResource(loadPhase3Policies);
  const regimesState = useDataResource(loadPhase3Regimes);
  const distState = useDataResource(loadPhase3Distribution);

  const [histPolicyA, setHistPolicyA] = React.useState<string>('s5h');
  const [histPolicyB, setHistPolicyB] = React.useState<string>('s4_joint');

  const policiesData = policiesState.data;
  const regimesData = regimesState.data;
  const distData = distState.data;

  const columns = React.useMemo<ColumnDef<Phase3PolicyRow>[]>(
    () => [
      {
        accessorKey: 'name',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Policy"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => {
          const item = row.original;
          return (
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Tooltip>
                  <TooltipTrigger
                    render={
                      <span className="cursor-help font-mono text-xs font-semibold underline decoration-dotted underline-offset-4" />
                    }
                  >
                    {item.name}
                  </TooltipTrigger>
                  <TooltipContent className="max-w-xs text-xs">{item.description}</TooltipContent>
                </Tooltip>
                <PolicyBadges row={item} baseline={policiesData?.baseline ?? 's4_joint'} />
              </div>
            </div>
          );
        },
      },
      {
        accessorKey: 'pnl_mean',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Mean P&L"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs font-semibold tabular-num">
            {formatSignedPnl(row.original.pnl_mean)}
          </div>
        ),
      },
      {
        accessorKey: 'J',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Score J"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatFixed(row.original.J, 1)}
          </div>
        ),
      },
      {
        accessorKey: 'sharpe_like',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Sharpe-like"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatFixed(row.original.sharpe_like, 2)}
          </div>
        ),
      },
      {
        accessorKey: 'rms_inv',
        header: ({ column }) => (
          <SortableColumnHeader
            label="RMS inv"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatFixed(row.original.rms_inv, 2)}
          </div>
        ),
      },
      {
        accessorKey: 'worst5_mean',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Worst 5%"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatSignedPnl(row.original.worst5_mean)}{' '}
            <span className="text-[10px] text-muted-foreground">
              (n={formatInteger(row.original.worst5_n)})
            </span>
          </div>
        ),
      },
      {
        accessorKey: 'uptime',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Uptime"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatPercent(row.original.uptime, 1)}
          </div>
        ),
      },
      {
        accessorKey: 'fills',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Fills"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatFixed(row.original.fills, 1)}
          </div>
        ),
      },
      {
        accessorKey: 'hard_violations',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Violations"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => {
          const total = row.original.hard_violations + row.original.violation_events;
          return (
            <div className="text-right">
              {total === 0 ? (
                <Badge
                  variant="outline"
                  className="border-status-ok/45 bg-status-ok-bg font-mono text-[11px] text-status-ok"
                >
                  <CheckCircle2 className="size-3" />0
                </Badge>
              ) : (
                <Badge
                  variant="outline"
                  className="border-status-bad/45 bg-status-bad-bg font-mono text-[11px] text-status-bad"
                >
                  <ShieldAlert className="size-3" />
                  {total}
                </Badge>
              )}
            </div>
          );
        },
      },
    ],
    [policiesData?.baseline],
  );

  if (policiesState.status === 'error') {
    return <DataErrorAlert error={policiesState.error} onRetry={policiesState.reload} />;
  }
  if (regimesState.status === 'error') {
    return <DataErrorAlert error={regimesState.error} onRetry={regimesState.reload} />;
  }
  if (distState.status === 'error') {
    return <DataErrorAlert error={distState.error} onRetry={distState.reload} />;
  }

  if (!policiesData || !regimesData || !distData) {
    return (
      <div className="space-y-5" data-testid="policies-loading">
        <Skeleton className="h-80 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  const scatterRows = policiesData.rows
    .filter((r) => r.name !== 'bandit')
    .map((r) => ({
      ...r,
      fillColor: r.is_candidate
        ? 'var(--learned)'
        : r.name === policiesData.baseline
          ? 'var(--incumbent)'
          : r.infeasible.length > 0
            ? 'var(--status-bad)'
            : 'var(--foreground)',
    }));

  const pnlPolicies = Object.keys(distData.pnl.counts);
  const pnlHistRows = buildHistogramRows(
    distData.pnl,
    histPolicyA,
    histPolicyB !== 'none' && histPolicyB !== histPolicyA ? histPolicyB : undefined,
  );
  const diffHistRows = buildHistogramRows(distData.paired_difference, 'difference');

  const rmsScale = niceLinearTicks(
    Math.min(...scatterRows.map((r) => r.rms_inv)),
    Math.max(...scatterRows.map((r) => r.rms_inv)),
  );
  const pnlScatterScale = niceLinearTicks(
    Math.min(...scatterRows.map((r) => r.pnl_mean)),
    Math.max(...scatterRows.map((r) => r.pnl_mean)),
  );
  const pnlHistScale = niceLinearTicks(
    0,
    Math.max(1, ...pnlHistRows.map((r) => Math.max(r.a, r.b))),
    { includeZero: true },
  );
  const diffHistScale = niceLinearTicks(0, Math.max(1, ...diffHistRows.map((r) => r.a)), {
    includeZero: true,
  });

  return (
    <div className="space-y-6">
      {/* 1. Sortable Policy Table */}
      <Card data-testid="phase3-policies-table-card">
        <CardHeader className="border-b">
          <div>
            <CardTitle>All test policies (1,000 episodes each)</CardTitle>
            <CardDescription>
              Raw P&amp;L is not a ranking — read alongside RMS inventory, uptime, Sharpe-like, and
              tail loss. <span className="font-mono text-[11px]">{policiesData.score_formula}</span>
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="pt-2">
          <SortableTable
            data={policiesData.rows}
            columns={columns}
            getRowClassName={(row) =>
              row.is_candidate
                ? 'bg-learned-muted/35'
                : row.name === policiesData.baseline
                  ? 'bg-muted/35'
                  : undefined
            }
            renderSubRow={(row) =>
              row.note ? (
                <div
                  className="flex items-start gap-2 rounded border border-status-warn/40 bg-status-warn-bg/50 px-2.5 py-1.5 text-xs text-foreground"
                  data-testid={`policy-note-${row.name}`}
                >
                  <Info className="mt-0.5 size-3.5 shrink-0 text-status-warn" />
                  <span>
                    <strong>Note on {row.name}:</strong> {row.note}
                  </span>
                </div>
              ) : null
            }
            testId="policies-sortable-table"
          />
        </CardContent>
      </Card>

      {/* 2. Mean P&L vs RMS inventory scatter (bandit omitted) */}
      <Tabs defaultValue="chart" className="gap-0">
        <Card data-testid="pnl-rms-scatter-card">
          <CardHeader className="border-b">
            <div>
              <CardTitle>Mean P&amp;L vs RMS inventory</CardTitle>
              <CardDescription>
                Shows why <code className="font-mono">s4_tuned</code> (+98.7 ticks) is not simply
                better than <code className="font-mono">s5h</code> (+96.1 ticks): it carries higher
                inventory (2.40 vs 1.64 lots) and worse worst-5% tail. <strong>Omits</strong>{' '}
                <code className="font-mono">bandit</code> (RMS 5.20 lots, mean +2.5 ticks) so the
                other 12 policies remain legible.
              </CardDescription>
            </div>
            <CardAction>
              <TabsList>
                <TabsTrigger value="chart" data-testid="scatter-tab-chart">
                  <BarChart2 className="size-3.5" />
                  <span>Chart</span>
                </TabsTrigger>
                <TabsTrigger value="table" data-testid="scatter-tab-table">
                  <Table2 className="size-3.5" />
                  <span>Table</span>
                </TabsTrigger>
              </TabsList>
            </CardAction>
          </CardHeader>
          <CardContent className="pt-4">
            <TabsContent value="chart">
              <ChartContainer
                config={scatterChartConfig}
                className="aspect-auto h-80 w-full"
                initialDimension={{ width: 820, height: 320 }}
              >
                <ScatterChart margin={{ top: 18, right: 32, left: 8, bottom: 26 }}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis
                    type="number"
                    dataKey="rms_inv"
                    name="RMS inventory"
                    domain={rmsScale.domain}
                    ticks={rmsScale.ticks}
                    label={{
                      value: 'RMS inventory (lots)',
                      position: 'bottom',
                      offset: 8,
                      fontSize: 12,
                      fill: 'var(--muted-foreground)',
                    }}
                  />
                  <YAxis
                    type="number"
                    dataKey="pnl_mean"
                    name="Mean P&L"
                    domain={pnlScatterScale.domain}
                    ticks={pnlScatterScale.ticks}
                    label={{
                      value: 'Mean P&L (ticks)',
                      angle: -90,
                      position: 'insideLeft',
                      fontSize: 12,
                      fill: 'var(--muted-foreground)',
                    }}
                  />
                  <RechartsTooltip
                    cursor={{ strokeDasharray: '3 3' }}
                    content={({ active, payload }) => {
                      const pt = payload?.[0]?.payload as Phase3PolicyRow | undefined;
                      if (!active || !pt) {
                        return null;
                      }
                      return (
                        <div className="rounded-lg border bg-popover p-2.5 text-xs text-popover-foreground shadow-md">
                          <div className="font-mono font-semibold">{pt.name}</div>
                          <div className="mt-1 space-y-0.5 font-mono text-[11px] tabular-num">
                            <div>Mean P&amp;L: {formatSignedPnl(pt.pnl_mean)} ticks</div>
                            <div>RMS inv: {formatFixed(pt.rms_inv, 2)} lots</div>
                            <div>Score J: {formatFixed(pt.J, 1)}</div>
                            <div>Worst 5%: {formatSignedPnl(pt.worst5_mean)} ticks</div>
                          </div>
                        </div>
                      );
                    }}
                  />
                  <Scatter data={scatterRows} isAnimationActive={false}>
                    {scatterRows.map((entry) => (
                      <Cell key={entry.name} fill={entry.fillColor} />
                    ))}
                    <LabelList
                      dataKey="name"
                      content={(labelProps) => (
                        <ScatterPointLabel
                          x={labelProps.x}
                          y={labelProps.y}
                          value={labelProps.value}
                        />
                      )}
                    />
                  </Scatter>
                </ScatterChart>
              </ChartContainer>
            </TabsContent>

            <TabsContent value="table">
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Policy</TableHead>
                      <TableHead className="text-right">RMS inventory (lots)</TableHead>
                      <TableHead className="text-right">Mean P&amp;L (ticks)</TableHead>
                      <TableHead className="text-right">Score J</TableHead>
                      <TableHead>Note</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="font-mono text-xs tabular-num">
                    {policiesData.rows.map((r) => (
                      <TableRow key={r.name}>
                        <TableCell className="font-semibold">{r.name}</TableCell>
                        <TableCell className="text-right">{formatFixed(r.rms_inv, 2)}</TableCell>
                        <TableCell className="text-right">{formatSignedPnl(r.pnl_mean)}</TableCell>
                        <TableCell className="text-right">{formatFixed(r.J, 1)}</TableCell>
                        <TableCell className="font-sans text-[11px] text-muted-foreground">
                          {r.name === 'bandit' ? 'Omitted from scatter axis' : (r.note ?? '—')}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </TabsContent>
          </CardContent>
        </Card>
      </Tabs>

      {/* 3. Regime heatmap of vs_baseline */}
      <RegimeHeatmapCard data={regimesData} />

      {/* 4. Distribution histograms */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <Tabs defaultValue="chart" className="gap-0">
          <Card data-testid="distribution-pnl-card">
            <CardHeader className="border-b">
              <div>
                <CardTitle>Episode P&amp;L distribution</CardTitle>
                <CardDescription>
                  Select up to two policies to compare across {distData.unit}.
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

            <CardContent className="space-y-3 pt-4">
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex items-center gap-2 text-xs">
                  <span className="text-muted-foreground">Primary:</span>
                  <Select value={histPolicyA} onValueChange={(v) => v && setHistPolicyA(v)}>
                    <SelectTrigger size="sm" className="font-mono text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {pnlPolicies.map((p) => (
                        <SelectItem key={p} value={p} className="font-mono text-xs">
                          {p}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>

                <div className="flex items-center gap-2 text-xs">
                  <span className="text-muted-foreground">Overlay:</span>
                  <Select value={histPolicyB} onValueChange={(v) => v && setHistPolicyB(v)}>
                    <SelectTrigger size="sm" className="font-mono text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none" className="text-xs">
                        None
                      </SelectItem>
                      {pnlPolicies.map((p) => (
                        <SelectItem key={p} value={p} className="font-mono text-xs">
                          {p}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>

              <TabsContent value="chart">
                <ChartContainer
                  config={histChartConfig}
                  className="aspect-auto h-64 w-full"
                  initialDimension={{ width: 520, height: 256 }}
                >
                  <BarChart data={pnlHistRows} margin={{ top: 8, right: 12, left: 0, bottom: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="start"
                      tick={{ fontSize: 10 }}
                      label={{
                        value: `Bin start (${distData.unit}, width ${distData.pnl.bin_width})`,
                        position: 'bottom',
                        offset: 6,
                        fontSize: 11,
                        fill: 'var(--muted-foreground)',
                      }}
                    />
                    <YAxis
                      width={36}
                      domain={pnlHistScale.domain}
                      ticks={pnlHistScale.ticks}
                      tick={{ fontSize: 11 }}
                    />
                    <RechartsTooltip
                      formatter={(val, name) => [
                        `${String(val)} ep`,
                        name === 'a' ? histPolicyA : histPolicyB,
                      ]}
                      labelFormatter={(lbl) =>
                        `[${String(lbl)}, ${Number(lbl) + distData.pnl.bin_width}) ticks`
                      }
                    />
                    <Bar
                      dataKey="a"
                      fill="var(--learned)"
                      fillOpacity={0.78}
                      isAnimationActive={false}
                    />
                    {histPolicyB !== 'none' && histPolicyB !== histPolicyA ? (
                      <Bar
                        dataKey="b"
                        fill="var(--incumbent)"
                        fillOpacity={0.55}
                        isAnimationActive={false}
                      />
                    ) : null}
                  </BarChart>
                </ChartContainer>
              </TabsContent>

              <TabsContent value="table">
                <div className="max-h-64 overflow-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Bin ({distData.unit})</TableHead>
                        <TableHead className="text-right font-mono">{histPolicyA}</TableHead>
                        {histPolicyB !== 'none' && histPolicyB !== histPolicyA ? (
                          <TableHead className="text-right font-mono">{histPolicyB}</TableHead>
                        ) : null}
                      </TableRow>
                    </TableHeader>
                    <TableBody className="font-mono text-xs tabular-num">
                      {pnlHistRows.map((r) => (
                        <TableRow key={r.start}>
                          <TableCell>
                            [{r.start}, {r.end})
                          </TableCell>
                          <TableCell className="text-right">{r.a}</TableCell>
                          {histPolicyB !== 'none' && histPolicyB !== histPolicyA ? (
                            <TableCell className="text-right">{r.b}</TableCell>
                          ) : null}
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </TabsContent>
            </CardContent>

            <CardFooter className="flex-col items-stretch gap-2">
              {distData.pnl.quantiles[histPolicyA] ? (
                <QuantilesStrip
                  label={histPolicyA}
                  q={distData.pnl.quantiles[histPolicyA]}
                  unit={distData.unit}
                />
              ) : null}
              {histPolicyB !== 'none' &&
              histPolicyB !== histPolicyA &&
              distData.pnl.quantiles[histPolicyB] ? (
                <QuantilesStrip
                  label={histPolicyB}
                  q={distData.pnl.quantiles[histPolicyB]}
                  unit={distData.unit}
                />
              ) : null}
            </CardFooter>
          </Card>
        </Tabs>

        <Tabs defaultValue="chart" className="gap-0">
          <Card data-testid="distribution-diff-card">
            <CardHeader className="border-b">
              <div>
                <CardTitle>
                  Paired difference ({distData.paired_difference.a} &minus;{' '}
                  {distData.paired_difference.b})
                </CardTitle>
                <CardDescription>
                  1,000 paired episode differences with bin boundary marked at 0.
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
                <ChartContainer
                  config={histChartConfig}
                  className="aspect-auto h-64 w-full"
                  initialDimension={{ width: 520, height: 256 }}
                >
                  <BarChart data={diffHistRows} margin={{ top: 8, right: 12, left: 0, bottom: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="start"
                      tick={{ fontSize: 10 }}
                      label={{
                        value: `Difference bin start (${distData.unit}, width ${distData.paired_difference.bin_width})`,
                        position: 'bottom',
                        offset: 6,
                        fontSize: 11,
                        fill: 'var(--muted-foreground)',
                      }}
                    />
                    <YAxis
                      width={36}
                      domain={diffHistScale.domain}
                      ticks={diffHistScale.ticks}
                      tick={{ fontSize: 11 }}
                    />
                    <ReferenceLine
                      x={0}
                      stroke="var(--foreground)"
                      strokeDasharray="4 4"
                      label={{
                        value: '0',
                        position: 'top',
                        fill: 'var(--foreground)',
                        fontSize: 11,
                      }}
                    />
                    <RechartsTooltip
                      formatter={(val) => [`${String(val)} episodes`, 'Count']}
                      labelFormatter={(lbl) =>
                        `[${String(lbl)}, ${Number(lbl) + distData.paired_difference.bin_width}) ticks`
                      }
                    />
                    <Bar dataKey="a" isAnimationActive={false}>
                      {diffHistRows.map((entry) => (
                        <Cell
                          key={entry.start}
                          fill={entry.start >= 0 ? 'var(--status-ok)' : 'var(--status-bad)'}
                          fillOpacity={0.78}
                        />
                      ))}
                    </Bar>
                    <Customized component={() => null} />
                  </BarChart>
                </ChartContainer>
              </TabsContent>

              <TabsContent value="table">
                <div className="max-h-64 overflow-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Bin ({distData.unit})</TableHead>
                        <TableHead className="text-right">Episodes</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody className="font-mono text-xs tabular-num">
                      {diffHistRows.map((r) => (
                        <TableRow key={r.start}>
                          <TableCell>
                            [{r.start}, {r.end})
                          </TableCell>
                          <TableCell className="text-right">{r.a}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </TabsContent>
            </CardContent>

            <CardFooter>
              {distData.paired_difference.quantiles.difference ? (
                <div className="w-full">
                  <QuantilesStrip
                    label="difference"
                    q={distData.paired_difference.quantiles.difference}
                    unit={distData.unit}
                  />
                </div>
              ) : null}
            </CardFooter>
          </Card>
        </Tabs>
      </div>
    </div>
  );
}
