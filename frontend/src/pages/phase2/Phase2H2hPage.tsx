import * as React from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { BarChart2, Table2 } from 'lucide-react';
import {
  CartesianGrid,
  ReferenceLine,
  Scatter,
  ScatterChart,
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
import { formatFixed, formatInteger, formatSignedPnl, niceLinearTicks } from '@/data/format';
import { loadH2h } from '@/data/loaders';
import type { Phase2H2hMatch, Phase2H2hRow } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

const scatterConfig: ChartConfig = {
  normal: { label: 'Normal seat (swap = false)', color: 'var(--analytical)' },
  swapped: { label: 'Swapped seat (swap = true)', color: 'var(--incumbent)' },
};

function MatchScatterTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload: Phase2H2hMatch }>;
}) {
  if (!active || !payload?.length) {
    return null;
  }
  const m = payload[0].payload;
  return (
    <div className="rounded-md border bg-popover px-3 py-2 text-xs shadow-md">
      <div className="font-mono font-semibold text-foreground">
        {m.bot} vs {m.opponent} · {m.regime} · seed {m.seed}
      </div>
      <div className="text-[11px] text-muted-foreground">
        {m.scenario} ({m.swap ? 'swap = true' : 'swap = false'})
      </div>
      <div className="mt-1 space-y-0.5 font-mono tabular-num">
        <div>
          Ours: <span className="font-semibold">{formatSignedPnl(m.ours_pnl)}</span> (fills{' '}
          {formatInteger(m.ours_fills)}, RMS {formatFixed(m.ours_rms_inv, 2)})
        </div>
        <div>
          Theirs: <span className="font-semibold">{formatSignedPnl(m.theirs_pnl)}</span> (fills{' '}
          {formatInteger(m.theirs_fills)}, RMS {formatFixed(m.theirs_rms_inv, 2)})
        </div>
        <div>Diff (ours − theirs): {formatSignedPnl(m.diff)}</div>
      </div>
    </div>
  );
}

export function Phase2H2hPage() {
  const state = useDataResource(loadH2h);
  const data = state.data;

  const [botFilter, setBotFilter] = React.useState<string>('s4_joint');
  const [scenarioFilter, setScenarioFilter] = React.useState<string>('equal_latency');
  const [opponentFilter, setOpponentFilter] = React.useState<string>('tight');
  const [regimeFilter, setRegimeFilter] = React.useState<string>('all');

  const columns = React.useMemo<ColumnDef<Phase2H2hRow>[]>(
    () => [
      {
        accessorKey: 'bot',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Bot"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <span className="font-mono text-xs font-semibold">{row.original.bot}</span>
        ),
      },
      {
        accessorKey: 'opponent',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Opponent"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => <span className="font-mono text-xs">{row.original.opponent}</span>,
      },
      {
        accessorKey: 'scenario',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Latency scenario"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <button
            type="button"
            className="cursor-pointer font-mono text-xs text-primary underline decoration-dotted underline-offset-4 hover:text-foreground"
            onClick={(e) => {
              e.stopPropagation();
              setBotFilter(row.original.bot);
              setOpponentFilter(row.original.opponent);
              setScenarioFilter(row.original.scenario);
            }}
          >
            {row.original.scenario}
          </button>
        ),
      },
      {
        accessorKey: 'mean_diff',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Mean diff [lo, hi]"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs font-semibold tabular-num">
            {formatSignedPnl(row.original.mean_diff)}{' '}
            <span className="font-normal text-muted-foreground">
              [{formatSignedPnl(row.original.lo)}, {formatSignedPnl(row.original.hi)}]
            </span>
          </div>
        ),
      },
      {
        accessorKey: 'win',
        header: ({ column }) => (
          <SortableColumnHeader
            label="W / T / L (matches)"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {row.original.win}W / {row.original.tie}T / {row.original.loss}L ({row.original.matches}
            )
          </div>
        ),
      },
      {
        accessorKey: 'paired_win',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Paired W / T / L (clusters)"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {row.original.paired_win}W / {row.original.paired_tie}T / {row.original.paired_loss}L (
            {row.original.clusters})
          </div>
        ),
      },
      {
        id: 'violations',
        header: () => <div className="text-right text-xs font-medium">Violations (ours / opp)</div>,
        cell: ({ row }) => {
          const ov = row.original.ours_violations;
          const pv = row.original.opp_violations;
          return (
            <div className="text-right font-mono text-xs tabular-num">
              {ov.hard + ov.gate} / {pv.hard + pv.gate}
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
      <div className="space-y-5" data-testid="phase2-h2h-loading">
        <Skeleton className="h-80 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  const bots = [...new Set(data.rows.map((r) => r.bot))];
  const scenarios = [...new Set(data.rows.map((r) => r.scenario))];
  const opponents = [...new Set(data.matches.map((m) => m.opponent))];
  const regimes = [...new Set(data.matches.map((m) => m.regime))];

  const filteredMatches = data.matches.filter(
    (m) =>
      m.bot === botFilter &&
      m.scenario === scenarioFilter &&
      m.opponent === opponentFilter &&
      (regimeFilter === 'all' || m.regime === regimeFilter),
  );

  const normalMatches = filteredMatches.filter((m) => !m.swap);
  const swappedMatches = filteredMatches.filter((m) => m.swap);

  let loRaw = 0;
  let hiRaw = 100;
  if (filteredMatches.length > 0) {
    let lo = Infinity;
    let hi = -Infinity;
    for (const m of filteredMatches) {
      lo = Math.min(lo, m.ours_pnl, m.theirs_pnl);
      hi = Math.max(hi, m.ours_pnl, m.theirs_pnl);
    }
    loRaw = lo;
    hiRaw = hi;
  }
  const scatterScale = niceLinearTicks(loRaw, hiRaw, { includeZero: true });
  const [minCoord, maxCoord] = scatterScale.domain;

  return (
    <div className="space-y-6">
      {/* 1. Summary matchups table */}
      <Card data-testid="phase2-h2h-table-card">
        <CardHeader className="border-b">
          <div>
            <CardTitle className="flex flex-wrap items-center gap-2">
              <span>
                Head-to-head shared-book matches ({formatInteger(data.rows.length)} matchups)
              </span>
              <Badge variant="outline" className="font-mono text-[11px]">
                tie_rule: {data.tie_rule}
              </Badge>
            </CardTitle>
            <CardDescription>
              Three bots (<code className="font-mono">s4_joint</code>,{' '}
              <code className="font-mono">s3_guarded</code>,{' '}
              <code className="font-mono">s3_alpha</code>) paired across 5 latency settings and 4
              opponent styles. Click any row to load its matches into the scatter below.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="pt-2">
          <SortableTable
            data={data.rows}
            columns={columns}
            getRowClassName={(row) =>
              row.bot === botFilter &&
              row.opponent === opponentFilter &&
              row.scenario === scenarioFilter
                ? 'bg-muted/60'
                : undefined
            }
            onRowClick={(row) => {
              setBotFilter(row.bot);
              setOpponentFilter(row.opponent);
              setScenarioFilter(row.scenario);
            }}
            testId="phase2-h2h-table"
          />
        </CardContent>
      </Card>

      {/* 2. Per-match ours vs theirs scatter */}
      <Tabs defaultValue="chart" className="gap-0">
        <Card data-testid="phase2-h2h-scatter-card">
          <CardHeader className="border-b">
            <div>
              <CardTitle>
                Ours vs theirs scatter ({formatInteger(filteredMatches.length)} matches)
              </CardTitle>
              <CardDescription>
                {botFilter} vs {opponentFilter} ({scenarioFilter}). Diagonal line y = x marks a tie;
                points above diagonal indicate ours &gt; theirs.
              </CardDescription>
            </div>
            <CardAction>
              <div className="flex flex-wrap items-center gap-2">
                <Select
                  value={botFilter}
                  onValueChange={(v) => {
                    if (v) {
                      setBotFilter(v);
                    }
                  }}
                >
                  <SelectTrigger className="h-8 w-32 text-xs" data-testid="phase2-h2h-bot-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {bots.map((b) => (
                      <SelectItem key={b} value={b}>
                        {b}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Select
                  value={scenarioFilter}
                  onValueChange={(v) => {
                    if (v) {
                      setScenarioFilter(v);
                    }
                  }}
                >
                  <SelectTrigger
                    className="h-8 w-52 text-xs"
                    data-testid="phase2-h2h-scenario-select"
                  >
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {scenarios.map((s) => (
                      <SelectItem key={s} value={s}>
                        {s}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Select
                  value={opponentFilter}
                  onValueChange={(v) => {
                    if (v) {
                      setOpponentFilter(v);
                    }
                  }}
                >
                  <SelectTrigger
                    className="h-8 w-32 text-xs"
                    data-testid="phase2-h2h-opponent-select"
                  >
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {opponents.map((o) => (
                      <SelectItem key={o} value={o}>
                        vs {o}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Select
                  value={regimeFilter}
                  onValueChange={(v) => {
                    if (v) {
                      setRegimeFilter(v);
                    }
                  }}
                >
                  <SelectTrigger className="h-8 w-32 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All regimes</SelectItem>
                    {regimes.map((r) => (
                      <SelectItem key={r} value={r}>
                        {r}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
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
              </div>
            </CardAction>
          </CardHeader>

          <CardContent className="pt-4">
            <TabsContent value="chart">
              <div className="w-full overflow-x-auto">
                <ChartContainer config={scatterConfig} className="h-[360px] min-w-[540px] w-full">
                  <ScatterChart margin={{ top: 14, right: 24, bottom: 28, left: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis
                      type="number"
                      dataKey="theirs_pnl"
                      name="Theirs P&L"
                      domain={scatterScale.domain}
                      ticks={scatterScale.ticks}
                      tick={{ fontSize: 11 }}
                      label={{
                        value: 'Opponent P&L (ticks)',
                        position: 'insideBottom',
                        offset: -10,
                        fontSize: 11,
                      }}
                    />
                    <YAxis
                      type="number"
                      dataKey="ours_pnl"
                      name="Ours P&L"
                      domain={scatterScale.domain}
                      ticks={scatterScale.ticks}
                      tick={{ fontSize: 11 }}
                      label={{
                        value: 'Our P&L (ticks)',
                        angle: -90,
                        position: 'insideLeft',
                        fontSize: 11,
                      }}
                    />
                    <ReferenceLine
                      segment={[
                        { x: minCoord, y: minCoord },
                        { x: maxCoord, y: maxCoord },
                      ]}
                      stroke="var(--foreground)"
                      strokeDasharray="4 4"
                      strokeOpacity={0.7}
                    />
                    <RechartsTooltip content={<MatchScatterTooltip />} />
                    <Scatter
                      name="swap = false"
                      data={normalMatches}
                      fill="var(--analytical)"
                      isAnimationActive={false}
                    />
                    <Scatter
                      name="swap = true"
                      data={swappedMatches}
                      fill="var(--incumbent)"
                      isAnimationActive={false}
                    />
                  </ScatterChart>
                </ChartContainer>
              </div>
              <div className="mt-2 flex flex-wrap gap-4 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1.5">
                  <span className="size-2.5 rounded-full bg-analytical" /> swap = false
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="size-2.5 rounded-full bg-incumbent" /> swap = true
                </span>
                <span>Dashed diagonal: y = x (tie).</span>
              </div>
            </TabsContent>

            <TabsContent value="table">
              <div className="max-h-96 w-full overflow-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Regime</TableHead>
                      <TableHead className="text-right">Seed</TableHead>
                      <TableHead>Swap</TableHead>
                      <TableHead className="text-right">Ours P&amp;L</TableHead>
                      <TableHead className="text-right">Theirs P&amp;L</TableHead>
                      <TableHead className="text-right">Diff</TableHead>
                      <TableHead className="text-right">Fills (O/T)</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="font-mono text-xs tabular-num">
                    {filteredMatches.map((m, idx) => (
                      <TableRow
                        key={`${m.scenario}-${m.opponent}-${m.regime}-${m.seed}-${m.swap}-${idx}`}
                      >
                        <TableCell>{m.regime}</TableCell>
                        <TableCell className="text-right">{m.seed}</TableCell>
                        <TableCell>{m.swap ? 'true' : 'false'}</TableCell>
                        <TableCell className="text-right">{formatSignedPnl(m.ours_pnl)}</TableCell>
                        <TableCell className="text-right">
                          {formatSignedPnl(m.theirs_pnl)}
                        </TableCell>
                        <TableCell className="text-right font-semibold">
                          {formatSignedPnl(m.diff)}
                        </TableCell>
                        <TableCell className="text-right">
                          {formatInteger(m.ours_fills)} / {formatInteger(m.theirs_fills)}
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
    </div>
  );
}
