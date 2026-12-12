import * as React from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import {
  CartesianGrid,
  ComposedChart,
  Customized,
  Line,
  LineChart,
  Tooltip as RechartsTooltip,
  useXAxisScale,
  useYAxisScale,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowRight, BarChart2, CheckCircle2, Info, Lock, Table2 } from 'lucide-react';
import { DataErrorAlert } from '@/components/data-error-alert';
import { SortableColumnHeader, SortableTable } from '@/components/sortable-table';
import { Badge } from '@/components/ui/badge';
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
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
import { loadPhase3Selection, loadPhase3Training } from '@/data/loaders';
import type { PilotRow, SelectionValidationRow, TrainingData } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

const chartConfig: ChartConfig = {
  pnl: { label: 'Mean P&L (ticks)' },
};

const NETWORK_COLORS = [
  'var(--beh-cautious)',
  'var(--beh-forecast)',
  'var(--beh-aggressive)',
  'var(--status-ok)',
  'var(--learned)',
];

function buildArmChartSeries(arm: TrainingData['arms'][number]) {
  const byEpisode = new Map<number, Record<string, number>>();
  for (const net of arm.networks) {
    for (const pt of net.curve) {
      const existing = byEpisode.get(pt.episode) ?? { episode: pt.episode };
      existing[`net${net.network}`] = pt.pnl_mean_50;
      byEpisode.set(pt.episode, existing);
    }
  }
  return Array.from(byEpisode.values()).sort((a, b) => a.episode - b.episode);
}

function EnsembleDotsLayer({ arms }: { arms: TrainingData['arms'] }) {
  const xScale = useXAxisScale();
  const yScale = useYAxisScale();
  if (!xScale || !yScale) {
    return null;
  }

  return (
    <g data-testid="training-ensemble-dots-layer">
      {arms.map((arm) => {
        const cx = xScale(arm.arm);
        const combY = yScale(arm.test_combined.pnl_mean);
        if (cx === undefined || combY === undefined) {
          return null;
        }
        return (
          <g key={arm.arm}>
            {arm.networks.map((net) => {
              const ny = yScale(net.test_pnl_mean);
              if (ny === undefined) {
                return null;
              }
              return (
                <circle
                  key={`${arm.arm}-${net.network}`}
                  cx={cx + (net.network - 3) * 5}
                  cy={ny}
                  r={3.5}
                  fill="var(--muted-foreground)"
                  fillOpacity={0.7}
                  stroke="var(--card)"
                  strokeWidth={1}
                >
                  <title>{`${arm.arm} network ${net.network}: ${formatSignedPnl(net.test_pnl_mean)} ticks (J ${formatFixed(net.test_J, 1)})`}</title>
                </circle>
              );
            })}
            <circle
              cx={cx}
              cy={combY}
              r={7}
              fill="var(--learned)"
              stroke="var(--card)"
              strokeWidth={2}
            >
              <title>{`${arm.arm} combined (${arm.chosen_form}): ${formatSignedPnl(arm.test_combined.pnl_mean)} ticks`}</title>
            </circle>
            <text
              x={cx + 10}
              y={combY + 4}
              fontSize={11}
              fontFamily="var(--font-mono)"
              fontWeight={600}
              fill="var(--foreground)"
            >
              {formatSignedPnl(arm.test_combined.pnl_mean)}
            </text>
          </g>
        );
      })}
    </g>
  );
}

function buildValidationColumns(showLabel: boolean): ColumnDef<SelectionValidationRow>[] {
  const cols: ColumnDef<SelectionValidationRow>[] = [
    {
      accessorKey: 'name',
      header: ({ column }) => (
        <SortableColumnHeader
          label="Setting / candidate"
          isSorted={column.getIsSorted()}
          onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
        />
      ),
      cell: ({ row }) => {
        const r = row.original;
        return (
          <div className="space-y-0.5">
            <div className="flex flex-wrap items-center gap-1.5 font-mono text-xs font-semibold">
              <span>{r.name}</span>
              {r.chosen ? (
                <Badge className="h-4 bg-learned px-1.5 text-[10px] text-white dark:text-slate-950">
                  <CheckCircle2 className="size-2.5" />
                  Chosen
                </Badge>
              ) : null}
              {!r.feasible ? (
                <Badge
                  variant="outline"
                  className="h-4 border-status-bad/45 bg-status-bad-bg px-1.5 text-[10px] text-status-bad"
                >
                  Infeasible ({r.infeasible_reasons.join(', ')})
                </Badge>
              ) : null}
            </div>
            {showLabel && r.label ? (
              <div className="font-sans text-[11px] text-muted-foreground">{r.label}</div>
            ) : null}
          </div>
        );
      },
    },
    {
      accessorKey: 'J',
      header: ({ column }) => (
        <SortableColumnHeader
          label="Val J"
          align="right"
          isSorted={column.getIsSorted()}
          onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
        />
      ),
      cell: ({ row }) => (
        <div className="text-right font-mono text-xs font-semibold tabular-num">
          {formatFixed(row.original.J, 1)}
        </div>
      ),
    },
    {
      accessorKey: 'nominal_pnl_mean',
      header: ({ column }) => (
        <SortableColumnHeader
          label="Nom P&L"
          align="right"
          isSorted={column.getIsSorted()}
          onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
        />
      ),
      cell: ({ row }) => (
        <div className="text-right font-mono text-xs tabular-num">
          {formatSignedPnl(row.original.nominal_pnl_mean)}
        </div>
      ),
    },
    {
      accessorKey: 'nominal_rms_inv',
      header: ({ column }) => (
        <SortableColumnHeader
          label="Nom RMS"
          align="right"
          isSorted={column.getIsSorted()}
          onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
        />
      ),
      cell: ({ row }) => (
        <div className="text-right font-mono text-xs tabular-num">
          {formatFixed(row.original.nominal_rms_inv, 2)}
        </div>
      ),
    },
    {
      accessorKey: 'nominal_worst5_mean',
      header: ({ column }) => (
        <SortableColumnHeader
          label="Nom W5%"
          align="right"
          isSorted={column.getIsSorted()}
          onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
        />
      ),
      cell: ({ row }) => (
        <div className="text-right font-mono text-xs tabular-num">
          {formatSignedPnl(row.original.nominal_worst5_mean)}
        </div>
      ),
    },
    {
      accessorKey: 'perturbed_pnl_mean',
      header: ({ column }) => (
        <SortableColumnHeader
          label="Pert P&L"
          align="right"
          isSorted={column.getIsSorted()}
          onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
        />
      ),
      cell: ({ row }) => (
        <div className="text-right font-mono text-xs tabular-num">
          {formatSignedPnl(row.original.perturbed_pnl_mean)}
        </div>
      ),
    },
    {
      accessorKey: 'nominal_uptime',
      header: ({ column }) => (
        <SortableColumnHeader
          label="Nom uptime"
          align="right"
          isSorted={column.getIsSorted()}
          onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
        />
      ),
      cell: ({ row }) => (
        <div className="text-right font-mono text-xs tabular-num">
          {formatPercent(row.original.nominal_uptime, 1)}
        </div>
      ),
    },
  ];
  return cols;
}

export function Phase3TrainingPage() {
  const trainingState = useDataResource(loadPhase3Training);
  const selectionState = useDataResource(loadPhase3Selection);
  const [selectedFormArm, setSelectedFormArm] = React.useState<string>('s5h');

  const formColumns = React.useMemo(() => buildValidationColumns(true), []);
  const champColumns = React.useMemo(() => buildValidationColumns(false), []);
  const s4Columns = React.useMemo(() => buildValidationColumns(false), []);
  const pilotColumns = React.useMemo<ColumnDef<PilotRow>[]>(
    () => [
      {
        accessorKey: 'gamma',
        header: 'gamma',
        cell: ({ row }) => (
          <span className="font-mono text-xs">{formatFixed(row.original.gamma, 2)}</span>
        ),
      },
      {
        accessorKey: 'lam_inventory',
        header: 'lam_inventory',
        cell: ({ row }) => (
          <span className="font-mono text-xs">{formatFixed(row.original.lam_inventory, 2)}</span>
        ),
      },
      {
        accessorKey: 'J_mean',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Val J mean"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs font-semibold tabular-num">
            {formatFixed(row.original.J_mean, 1)}
          </div>
        ),
      },
      {
        accessorKey: 'pnl_nominal',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Val Nom P&L"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatSignedPnl(row.original.pnl_nominal)}
          </div>
        ),
      },
      {
        id: 'replicas',
        header: 'Replicas J',
        cell: ({ row }) => (
          <span className="font-mono text-[11px] text-muted-foreground tabular-num">
            [{row.original.J_replicas.map((v) => formatFixed(v, 1)).join(', ')}]
          </span>
        ),
      },
    ],
    [],
  );

  if (trainingState.status === 'error') {
    return <DataErrorAlert error={trainingState.error} onRetry={trainingState.reload} />;
  }
  if (selectionState.status === 'error') {
    return <DataErrorAlert error={selectionState.error} onRetry={selectionState.reload} />;
  }

  if (trainingState.status === 'loading' || selectionState.status === 'loading') {
    return (
      <div className="space-y-5" data-testid="training-loading">
        <Skeleton className="h-28 w-full rounded-xl" />
        <Skeleton className="h-96 w-full rounded-xl" />
      </div>
    );
  }

  const training = trainingState.data;
  const selection = selectionState.data;

  // Shared Y domain across all 6 learning curves
  let minY = Infinity;
  let maxY = -Infinity;
  for (const arm of training.arms) {
    for (const net of arm.networks) {
      for (const pt of net.curve) {
        minY = Math.min(minY, pt.pnl_mean_50);
        maxY = Math.max(maxY, pt.pnl_mean_50);
      }
    }
  }
  const curveScale = niceLinearTicks(
    Number.isFinite(minY) ? minY : -60,
    Number.isFinite(maxY) ? maxY : 120,
    { includeZero: true },
  );

  let dotMin = Infinity;
  let dotMax = -Infinity;
  for (const arm of training.arms) {
    dotMin = Math.min(dotMin, arm.test_combined.pnl_mean);
    dotMax = Math.max(dotMax, arm.test_combined.pnl_mean);
    for (const n of arm.networks) {
      dotMin = Math.min(dotMin, n.test_pnl_mean);
      dotMax = Math.max(dotMax, n.test_pnl_mean);
    }
  }
  const dotScale = niceLinearTicks(
    Number.isFinite(dotMin) ? dotMin : -20,
    Number.isFinite(dotMax) ? dotMax : 105,
    { includeZero: true },
  );

  const activeFormEntry =
    selection.forms.find((f) => f.arm === selectedFormArm) ?? selection.forms[0];

  const dotChartRows = training.arms.map((a) => ({
    arm: a.arm,
    test_combined_pnl: a.test_combined.pnl_mean,
  }));

  return (
    <div className="space-y-6">
      {/* 1. Step diagram */}
      <Card data-testid="selection-steps-card">
        <CardHeader className="border-b">
          <CardTitle>Decision pipeline (pre-registered order)</CardTitle>
          <CardDescription>
            Each stage decides from disjoint seeds before the single locked test evaluation.
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
            {selection.steps.map((s, idx) => {
              const isLock = s.step.toLowerCase() === 'lock';
              return (
                <div
                  key={s.step}
                  className={`relative rounded-lg border p-3 ${
                    isLock ? 'border-status-warn/50 bg-status-warn-bg/35' : 'bg-muted/25'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <Badge
                      variant={isLock ? 'outline' : 'secondary'}
                      className={`font-mono text-[11px] ${isLock ? 'border-status-warn/60 text-status-warn' : ''}`}
                    >
                      {isLock ? <Lock className="size-3" /> : null}
                      {idx + 1}. {s.step}
                    </Badge>
                    {idx < selection.steps.length - 1 ? (
                      <ArrowRight className="hidden size-3.5 text-muted-foreground md:block" />
                    ) : null}
                  </div>
                  <div className="mt-2 text-xs font-medium text-foreground">{s.decides}</div>
                  <div className="mt-1 font-mono text-[11px] text-muted-foreground">
                    {s.seeds ? `Seeds ${s.seeds[0]}–${s.seeds[1]}` : 'No evaluation · freeze'}
                  </div>
                </div>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* 2. Learning curves (small multiples with shared Y axis) */}
      <Card data-testid="training-curves-card">
        <CardHeader className="border-b">
          <div>
            <CardTitle>Training learning curves (5 networks per arm)</CardTitle>
            <CardDescription className="flex items-start gap-1.5">
              <Info className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
              <span>{training.curve_note}</span>
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="pt-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {training.arms.map((arm) => {
              const rows = buildArmChartSeries(arm);
              const unrecorded = arm.networks.some((n) => n.invalid_episodes === null);
              return (
                <div key={arm.arm} className="rounded-lg border p-3">
                  <div className="mb-1.5 flex items-start justify-between gap-2">
                    <span className="font-mono text-sm font-semibold">{arm.arm}</span>
                    <Tooltip>
                      <TooltipTrigger
                        render={
                          <Badge
                            variant="outline"
                            className="h-auto max-w-[230px] cursor-help py-0.5 text-left font-sans text-[10px] leading-tight whitespace-normal underline decoration-dotted underline-offset-2"
                          />
                        }
                      >
                        {arm.chosen_form_label}
                      </TooltipTrigger>
                      <TooltipContent className="font-mono text-xs">
                        {arm.chosen_form}
                      </TooltipContent>
                    </Tooltip>
                  </div>
                  <p className="mb-2 min-h-8 text-[11px] text-muted-foreground">
                    {arm.description}
                    {unrecorded ? ' · invalid episodes not recorded' : ''}
                  </p>
                  <ChartContainer
                    config={chartConfig}
                    className="aspect-auto h-44 w-full"
                    initialDimension={{ width: 320, height: 176 }}
                  >
                    <LineChart data={rows} margin={{ top: 6, right: 8, left: 0, bottom: 16 }}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis
                        type="number"
                        dataKey="episode"
                        domain={[0, 2000]}
                        ticks={[0, 500, 1000, 1500, 2000]}
                        tick={{ fontSize: 10 }}
                        label={{
                          value: 'Training episode',
                          position: 'bottom',
                          offset: 2,
                          fontSize: 10,
                          fill: 'var(--muted-foreground)',
                        }}
                      />
                      <YAxis
                        width={36}
                        domain={curveScale.domain}
                        ticks={curveScale.ticks}
                        tick={{ fontSize: 10 }}
                      />
                      <RechartsTooltip
                        labelFormatter={(lbl) => `Episode ${String(lbl)}`}
                        formatter={(v, name) => [
                          `${formatSignedPnl(Number(v))} ticks`,
                          String(name),
                        ]}
                      />
                      {[1, 2, 3, 4, 5].map((n, i) => (
                        <Line
                          key={n}
                          type="linear"
                          dataKey={`net${n}`}
                          stroke={NETWORK_COLORS[i]}
                          strokeWidth={1.35}
                          strokeOpacity={0.85}
                          dot={false}
                          isAnimationActive={false}
                        />
                      ))}
                    </LineChart>
                  </ChartContainer>
                </div>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* 3. Test P&L: 5 individual networks vs combined policy */}
      <Tabs defaultValue="chart" className="gap-0">
        <Card data-testid="training-dots-card">
          <CardHeader className="border-b">
            <div>
              <CardTitle>Single networks vs combined policy (test P&amp;L)</CardTitle>
              <CardDescription>
                Shows why single networks alone scored 87.4–90.4 ticks on{' '}
                <code className="font-mono">s5h</code> while the gated combination reached +96.1
                ticks.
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
            <TabsContent value="chart" className="space-y-2">
              <div className="flex flex-wrap items-center gap-5 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block size-2 rounded-full bg-muted-foreground" />
                  Individual network (1–5)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block size-3.5 rounded-full bg-learned" />
                  Combined policy (chosen form)
                </span>
              </div>
              <ChartContainer
                config={chartConfig}
                className="aspect-auto h-72 w-full"
                initialDimension={{ width: 820, height: 288 }}
              >
                <ComposedChart
                  data={dotChartRows}
                  margin={{ top: 14, right: 64, left: 10, bottom: 24 }}
                >
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis
                    type="category"
                    dataKey="arm"
                    padding={{ left: 26, right: 34 }}
                    tick={{ fontSize: 12, fontFamily: 'var(--font-mono)' }}
                    label={{
                      value: 'Trained arm',
                      position: 'bottom',
                      offset: 8,
                      fontSize: 11,
                      fill: 'var(--muted-foreground)',
                    }}
                  />
                  <YAxis
                    type="number"
                    domain={dotScale.domain}
                    ticks={dotScale.ticks}
                    width={46}
                    label={{
                      value: 'Test mean P&L (ticks)',
                      angle: -90,
                      position: 'insideLeft',
                      fontSize: 11,
                      fill: 'var(--muted-foreground)',
                    }}
                  />
                  <Line
                    dataKey="test_combined_pnl"
                    stroke="transparent"
                    dot={false}
                    isAnimationActive={false}
                  />
                  <Customized component={<EnsembleDotsLayer arms={training.arms} />} />
                </ComposedChart>
              </ChartContainer>
            </TabsContent>

            <TabsContent value="table">
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Arm</TableHead>
                      <TableHead>Chosen form</TableHead>
                      <TableHead className="text-right">Combined P&amp;L</TableHead>
                      <TableHead className="text-right">Combined J</TableHead>
                      <TableHead className="text-right">
                        Individual networks (test P&amp;L)
                      </TableHead>
                      <TableHead className="text-right">Invalid ep</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="font-mono text-xs tabular-num">
                    {training.arms.map((arm) => (
                      <TableRow key={arm.arm}>
                        <TableCell className="font-semibold">{arm.arm}</TableCell>
                        <TableCell className="font-sans text-xs">{arm.chosen_form_label}</TableCell>
                        <TableCell className="text-right font-semibold text-learned">
                          {formatSignedPnl(arm.test_combined.pnl_mean)}
                        </TableCell>
                        <TableCell className="text-right">
                          {formatFixed(arm.test_combined.J, 1)}
                        </TableCell>
                        <TableCell className="text-right">
                          {arm.networks.map((n) => formatSignedPnl(n.test_pnl_mean)).join(' / ')}
                        </TableCell>
                        <TableCell className="text-right text-muted-foreground">
                          {arm.networks.every((n) => n.invalid_episodes === null)
                            ? 'not recorded'
                            : arm.networks.map((n) => formatInteger(n.invalid_episodes)).join('/')}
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

      {/* 4. Validation scores tables (strictly labelled Validation scores) */}
      <div className="space-y-4">
        <div className="rounded-lg border border-status-warn/40 bg-status-warn-bg/35 px-3.5 py-2.5 text-xs text-foreground">
          <strong>Validation scores:</strong> The four tables below come strictly from held-out
          validation seeds evaluated before lock. Never treat validation numbers as test outcomes.
        </div>

        <Tabs defaultValue="champion" className="gap-3" data-testid="validation-tables-tabs">
          <TabsList className="flex-wrap">
            <TabsTrigger value="champion">Champion choice</TabsTrigger>
            <TabsTrigger value="forms">Forms per arm</TabsTrigger>
            <TabsTrigger value="pilot">Pilot</TabsTrigger>
            <TabsTrigger value="s4">S4 tuning</TabsTrigger>
          </TabsList>

          <TabsContent value="champion">
            <Card>
              <CardHeader className="border-b">
                <CardTitle>Validation scores: Champion choice</CardTitle>
                <CardDescription>
                  Selected champion: <code className="font-mono">{selection.champion.name}</code> (J
                  = {formatFixed(selection.champion.rows[0]?.J, 1)} vs s6r J ={' '}
                  {formatFixed(selection.champion.rows[1]?.J, 1)} on validation).
                </CardDescription>
              </CardHeader>
              <CardContent className="pt-2">
                <SortableTable data={selection.champion.rows} columns={champColumns} />
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="forms">
            <Card>
              <CardHeader className="border-b">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle>Validation scores: Forms per arm</CardTitle>
                    <CardDescription>
                      Single networks, ensemble averages, and gated combinations sorted by
                      validation J.
                    </CardDescription>
                  </div>
                  <Select
                    value={activeFormEntry?.arm ?? 's5h'}
                    onValueChange={(v) => v && setSelectedFormArm(v)}
                  >
                    <SelectTrigger size="sm" className="font-mono text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {selection.forms.map((f) => (
                        <SelectItem key={f.arm} value={f.arm} className="font-mono text-xs">
                          {f.arm}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </CardHeader>
              <CardContent className="pt-2">
                {activeFormEntry ? (
                  <SortableTable data={activeFormEntry.rows} columns={formColumns} />
                ) : null}
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="pilot">
            <Card>
              <CardHeader className="border-b">
                <CardTitle>Validation scores: Pilot grid</CardTitle>
                <CardDescription>
                  Chosen: gamma = {formatFixed(selection.pilot.chosen.gamma, 2)}, lam_inventory ={' '}
                  {formatFixed(selection.pilot.chosen.lam_inventory, 2)} (no-lookahead baseline
                  gamma = {formatFixed(selection.pilot.chosen_no_lookahead.gamma, 2)}).
                </CardDescription>
              </CardHeader>
              <CardContent className="pt-2">
                <SortableTable data={selection.pilot.rows} columns={pilotColumns} />
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="s4">
            <Card>
              <CardHeader className="border-b">
                <CardTitle>Validation scores: S4 tuning</CardTitle>
                <CardDescription>
                  36 S4 parameter settings sorted descending by validation J.
                </CardDescription>
              </CardHeader>
              <CardContent className="pt-2">
                <SortableTable data={selection.s4_tuning} columns={s4Columns} />
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
