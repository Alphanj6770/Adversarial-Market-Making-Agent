import * as React from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { BarChart2, CheckCircle2, Table2 } from 'lucide-react';
import {
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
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
  formatFixed,
  formatInteger,
  formatPercent,
  formatSignedPnl,
  niceLinearTicks,
} from '@/data/format';
import { loadModels } from '@/data/loaders';
import type { Phase2CalibrationBin, Phase2SelectedPolicy } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

const reliabilityConfig: ChartConfig = {
  observed: { label: 'Observed fill rate', color: 'var(--analytical)' },
};

function formatParamValue(value: unknown): string {
  if (Array.isArray(value)) {
    return `[${value.map((x) => (typeof x === 'number' ? x.toFixed(3) : String(x))).join(', ')}]`;
  }
  if (typeof value === 'number') {
    return Number.isInteger(value) ? String(value) : value.toFixed(3);
  }
  return String(value);
}

function ReliabilityTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload: Phase2CalibrationBin }>;
}) {
  if (!active || !payload?.length) {
    return null;
  }
  const bin = payload[0].payload;
  return (
    <div className="rounded-md border bg-popover px-3 py-2 text-xs shadow-md">
      <div className="font-semibold text-foreground">Calibration bin</div>
      <div className="mt-1 space-y-0.5 font-mono tabular-num">
        <div>Predicted: {formatPercent(bin.predicted, 2)}</div>
        <div>Observed: {formatPercent(bin.observed, 2)}</div>
        <div>Samples: n = {formatInteger(bin.n)}</div>
      </div>
    </div>
  );
}

export function Phase2ModelsPage() {
  const state = useDataResource(loadModels);
  const data = state.data;

  const selectedColumns = React.useMemo<ColumnDef<Phase2SelectedPolicy>[]>(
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
        cell: ({ row }) => (
          <span className="font-mono text-xs font-semibold">{row.original.name}</span>
        ),
      },
      {
        accessorKey: 'status',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Status"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <Badge
            variant="outline"
            className="border-status-ok/45 bg-status-ok-bg font-mono text-[10px] text-status-ok"
          >
            {row.original.status}
          </Badge>
        ),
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
        accessorKey: 'pnl_mean',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Val mean P&L"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatSignedPnl(row.original.pnl_mean)}
          </div>
        ),
      },
      {
        accessorKey: 'rms_inv',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Val RMS inv"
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
        accessorKey: 'uptime',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Val uptime"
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
        accessorKey: 'worst5_mean',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Val worst 5%"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatSignedPnl(row.original.worst5_mean)}
          </div>
        ),
      },
      {
        id: 'params',
        header: () => <div className="text-xs font-medium">Selected parameters</div>,
        cell: ({ row }) => {
          const entries = Object.entries(row.original.params).filter(([k]) => k !== 'policy');
          return (
            <div className="flex flex-wrap gap-1 font-mono text-[10px] text-muted-foreground">
              {entries.map(([k, v]) => (
                <span key={k} className="rounded bg-muted px-1.5 py-0.5">
                  {k}={formatParamValue(v)}
                </span>
              ))}
            </div>
          );
        },
      },
    ],
    [],
  );

  if (state.status === 'error') {
    return <DataErrorAlert error={state.error} onRetry={state.reload} />;
  }

  if (!data) {
    return (
      <div className="space-y-5" data-testid="phase2-models-loading">
        <Skeleton className="h-64 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  const fitIds = Object.keys(data.alpha.validation);
  const bins = data.calibration.bins;
  const maxProb = Math.max(0.25, ...bins.map((b) => Math.max(b.predicted, b.observed)));
  const reliabilityScale = niceLinearTicks(0, maxProb, { includeZero: true, maxTicks: 5 });
  const maxBinAxis = reliabilityScale.domain[1];

  return (
    <div className="space-y-6">
      {/* 1. Alpha model */}
      <Card data-testid="phase2-models-alpha-card">
        <CardHeader className="border-b">
          <div>
            <CardTitle className="flex flex-wrap items-center gap-2">
              <span>Short-horizon alpha model</span>
              <Badge variant="secondary" className="font-mono">
                Chosen: {data.alpha.chosen}
              </Badge>
            </CardTitle>
            <CardDescription>
              Trained on {formatInteger(data.alpha.n_train)} windows across features:{' '}
              {data.alpha.feature_names.join(', ')}.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="pt-3">
          <div className="w-full overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Fit</TableHead>
                  <TableHead className="text-right">Val n</TableHead>
                  <TableHead className="text-right">MAE (zero)</TableHead>
                  <TableHead className="text-right">RMSE (zero)</TableHead>
                  <TableHead className="text-right">RMSE gain</TableHead>
                  <TableHead className="text-right">Corr</TableHead>
                  <TableHead className="text-right">Dir. acc.</TableHead>
                  <TableHead>Coefficients [wmid, flow, ofi]</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="font-mono text-xs tabular-num">
                {fitIds.map((fit) => {
                  const val = data.alpha.validation[fit];
                  const coef = data.alpha.coefficients[fit] ?? [];
                  const isChosen = fit === data.alpha.chosen;
                  return (
                    <TableRow key={fit} className={isChosen ? 'bg-muted/55' : undefined}>
                      <TableCell className="font-semibold">
                        <div className="flex items-center gap-1.5">
                          <span>{fit}</span>
                          {isChosen ? <CheckCircle2 className="size-3.5 text-status-ok" /> : null}
                        </div>
                      </TableCell>
                      <TableCell className="text-right">{formatInteger(val.n)}</TableCell>
                      <TableCell className="text-right">
                        {formatFixed(val.mae, 4)}{' '}
                        <span className="text-muted-foreground">
                          ({formatFixed(val.mae_zero, 4)})
                        </span>
                      </TableCell>
                      <TableCell className="text-right">
                        {formatFixed(val.rmse, 4)}{' '}
                        <span className="text-muted-foreground">
                          ({formatFixed(val.rmse_zero, 4)})
                        </span>
                      </TableCell>
                      <TableCell className="text-right font-semibold">
                        {formatFixed(val.rmse_gain_pct, 2)}%
                      </TableCell>
                      <TableCell className="text-right">{formatFixed(val.corr, 3)}</TableCell>
                      <TableCell className="text-right">
                        {formatPercent(val.directional_accuracy, 1)}
                      </TableCell>
                      <TableCell className="text-[11px] text-muted-foreground">
                        [{coef.map((c) => formatFixed(c, 3)).join(', ')}]
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      {/* 2. Fill calibration reliability & censoring */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Tabs defaultValue="chart" className="gap-0 xl:col-span-7">
          <Card data-testid="phase2-models-calibration-card" className="h-full">
            <CardHeader className="border-b">
              <div>
                <CardTitle>Fill model calibration reliability</CardTitle>
                <CardDescription>
                  {formatInteger(data.calibration.windows)} calibration windows · Brier{' '}
                  {formatFixed(data.calibration.brier, 4)} (pooled{' '}
                  {formatFixed(data.calibration.brier_pooled_baseline, 4)}) · Log-loss{' '}
                  {formatFixed(data.calibration.log_loss, 4)} (pooled{' '}
                  {formatFixed(data.calibration.log_loss_pooled_baseline, 4)}).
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
                  <ChartContainer
                    config={reliabilityConfig}
                    className="h-[300px] min-w-[440px] w-full"
                  >
                    <ComposedChart
                      data={bins}
                      margin={{ top: 16, right: 20, bottom: 24, left: 10 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis
                        type="number"
                        dataKey="predicted"
                        domain={reliabilityScale.domain}
                        ticks={reliabilityScale.ticks}
                        tick={{ fontSize: 11 }}
                        tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
                        label={{
                          value: 'Predicted fill probability',
                          position: 'insideBottom',
                          offset: -10,
                          fontSize: 11,
                        }}
                      />
                      <YAxis
                        type="number"
                        domain={reliabilityScale.domain}
                        ticks={reliabilityScale.ticks}
                        tick={{ fontSize: 11 }}
                        tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
                        label={{
                          value: 'Observed fill fraction',
                          angle: -90,
                          position: 'insideLeft',
                          fontSize: 11,
                        }}
                      />
                      <ReferenceLine
                        segment={[
                          { x: 0, y: 0 },
                          { x: maxBinAxis, y: maxBinAxis },
                        ]}
                        stroke="var(--foreground)"
                        strokeDasharray="4 4"
                        strokeOpacity={0.7}
                      />
                      <RechartsTooltip content={<ReliabilityTooltip />} />
                      <Line
                        type="linear"
                        dataKey="observed"
                        stroke="var(--analytical)"
                        strokeWidth={2}
                        dot={{ r: 5, fill: 'var(--analytical)', strokeWidth: 0 }}
                        isAnimationActive={false}
                      />
                    </ComposedChart>
                  </ChartContainer>
                </div>
              </TabsContent>

              <TabsContent value="table">
                <div className="w-full overflow-x-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Bin #</TableHead>
                        <TableHead className="text-right">Predicted</TableHead>
                        <TableHead className="text-right">Observed</TableHead>
                        <TableHead className="text-right">n windows</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody className="font-mono text-xs tabular-num">
                      {bins.map((b, idx) => (
                        <TableRow key={idx}>
                          <TableCell>{idx + 1}</TableCell>
                          <TableCell className="text-right">
                            {formatPercent(b.predicted, 2)}
                          </TableCell>
                          <TableCell className="text-right">
                            {formatPercent(b.observed, 2)}
                          </TableCell>
                          <TableCell className="text-right">{formatInteger(b.n)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </TabsContent>
            </CardContent>
          </Card>
        </Tabs>

        {/* Fill outcomes & by side / distance */}
        <div className="space-y-5 xl:col-span-5">
          <Card data-testid="phase2-fill-outcomes-card">
            <CardHeader className="border-b pb-3">
              <CardTitle className="text-sm">Fill model dataset &amp; censoring</CardTitle>
              <CardDescription className="font-mono text-xs">
                {formatInteger(data.fill_model.windows)} total windows ·{' '}
                {formatInteger(data.fill_model.censored)} censored
              </CardDescription>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 pt-3 font-mono text-xs tabular-num sm:grid-cols-4">
              {Object.entries(data.fill_model.outcomes).map(([k, v]) => (
                <div key={k} className="rounded-md border bg-muted/25 p-2.5">
                  <div className="text-[10px] uppercase text-muted-foreground">{k}</div>
                  <div className="mt-0.5 text-sm font-semibold">{formatInteger(v)}</div>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card data-testid="phase2-side-distance-card">
            <CardHeader className="border-b pb-3">
              <CardTitle className="text-sm">By side &amp; queue distance</CardTitle>
              <CardDescription>
                Side +1 = <span className="text-bid">bid/buy (teal)</span>, side −1 ={' '}
                <span className="text-ask">ask/sell (violet)</span>.
              </CardDescription>
            </CardHeader>
            <CardContent className="pt-2">
              <div className="w-full overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Side</TableHead>
                      <TableHead className="text-right">Dist</TableHead>
                      <TableHead className="text-right">Predicted</TableHead>
                      <TableHead className="text-right">Observed</TableHead>
                      <TableHead className="text-right">n</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="font-mono text-xs tabular-num">
                    {data.calibration.by_side_distance.map((row, idx) => (
                      <TableRow key={idx}>
                        <TableCell>
                          <Badge
                            variant="outline"
                            className={`h-5 px-1.5 font-sans text-[10px] ${
                              row.side === 1
                                ? 'border-bid/40 bg-bid-muted text-bid'
                                : 'border-ask/40 bg-ask-muted text-ask'
                            }`}
                          >
                            {row.side === 1 ? 'bid (+1)' : 'ask (−1)'}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-right">{row.dist}</TableCell>
                        <TableCell className="text-right">
                          {formatPercent(row.predicted, 2)}
                        </TableCell>
                        <TableCell className="text-right">
                          {formatPercent(row.observed, 2)}
                        </TableCell>
                        <TableCell className="text-right">{formatInteger(row.n)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      {/* 3. Declared validation limits & selected parameters */}
      <Card data-testid="phase2-models-selected-card">
        <CardHeader className="border-b">
          <div>
            <CardTitle>Selected parameters &amp; validation objective J</CardTitle>
            <CardDescription>
              Limits and penalty weights declared before fitting:{' '}
              <span className="font-mono text-[11px]">
                {Object.entries(data.limits)
                  .map(([k, v]) => `${k}=${v}`)
                  .join(' · ')}
              </span>
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="pt-2">
          <SortableTable
            data={data.selected}
            columns={selectedColumns}
            testId="phase2-models-selected-table"
          />
        </CardContent>
      </Card>
    </div>
  );
}
