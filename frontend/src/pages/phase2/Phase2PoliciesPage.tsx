import * as React from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { BarChart2, CheckCircle2, ShieldAlert, Table2 } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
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
  CardFooter,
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
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import {
  formatFixed,
  formatInteger,
  formatPercent,
  formatSignedPnl,
  niceLinearTicks,
} from '@/data/format';
import { loadPolicies } from '@/data/loaders';
import type { MarkoutRow, PolicyRow } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

const markoutChartConfig: ChartConfig = {
  bidNetLw: { label: 'Bid net markout (lot-weighted)', color: 'var(--bid)' },
  askNetLw: { label: 'Ask net markout (lot-weighted)', color: 'var(--ask)' },
};

interface GroupedMarkoutRow {
  policy: string;
  bid: MarkoutRow | null;
  ask: MarkoutRow | null;
  bidNetLw: number | null;
  askNetLw: number | null;
}

function Phase2PolicyBadges({ row, baseline }: { row: PolicyRow; baseline: string }) {
  return (
    <div className="flex flex-wrap items-center gap-1">
      {row.is_candidate ? (
        <Badge className="h-5 bg-incumbent px-1.5 text-[10px] text-white dark:text-slate-950">
          Selected
        </Badge>
      ) : null}
      {row.name === baseline ? (
        <Badge variant="outline" className="h-5 border-incumbent/60 px-1.5 text-[10px]">
          Baseline
        </Badge>
      ) : null}
    </div>
  );
}

function MarkoutTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload: GroupedMarkoutRow }>;
}) {
  if (!active || !payload?.length) {
    return null;
  }
  const row = payload[0].payload;
  return (
    <div className="rounded-md border bg-popover px-3 py-2 text-xs shadow-md">
      <div className="font-mono font-semibold text-foreground">{row.policy}</div>
      <div className="mt-1 space-y-0.5 font-mono tabular-num">
        <div className="text-bid">
          Bid net LW: {formatSignedPnl(row.bid?.net_markout_lot_weighted, 3)} ticks · move{' '}
          {formatSignedPnl(row.bid?.signed_move, 3)}
        </div>
        <div className="text-ask">
          Ask net LW: {formatSignedPnl(row.ask?.net_markout_lot_weighted, 3)} ticks · move{' '}
          {formatSignedPnl(row.ask?.signed_move, 3)}
        </div>
      </div>
    </div>
  );
}

export function Phase2PoliciesPage() {
  const state = useDataResource(loadPolicies);
  const data = state.data;

  const columns = React.useMemo<ColumnDef<PolicyRow>[]>(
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
            <div className="flex flex-wrap items-center gap-2 py-0.5">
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
              <Phase2PolicyBadges row={item} baseline={data?.baseline ?? 's2_fee'} />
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
        accessorKey: 'pnl_median',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Median"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatSignedPnl(row.original.pnl_median)}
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
        accessorKey: 'one_sided_frac',
        header: ({ column }) => (
          <SortableColumnHeader
            label="One-sided"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatPercent(row.original.one_sided_frac, 1)}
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
        accessorKey: 'zero_fill_episodes',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Zero-fill"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatInteger(row.original.zero_fill_episodes)}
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
    [data?.baseline],
  );

  const groupedMarkouts = React.useMemo<GroupedMarkoutRow[]>(() => {
    if (!data) {
      return [];
    }
    const order: string[] = [];
    const byPolicy = new Map<string, { bid: MarkoutRow | null; ask: MarkoutRow | null }>();
    for (const m of data.markouts) {
      if (!byPolicy.has(m.policy)) {
        order.push(m.policy);
        byPolicy.set(m.policy, { bid: null, ask: null });
      }
      const slot = byPolicy.get(m.policy)!;
      if (m.side === 'bid') {
        slot.bid = m;
      } else {
        slot.ask = m;
      }
    }
    return order.map((policy) => {
      const slot = byPolicy.get(policy)!;
      return {
        policy,
        bid: slot.bid,
        ask: slot.ask,
        bidNetLw: slot.bid?.net_markout_lot_weighted ?? null,
        askNetLw: slot.ask?.net_markout_lot_weighted ?? null,
      };
    });
  }, [data]);

  if (state.status === 'error') {
    return <DataErrorAlert error={state.error} onRetry={state.reload} />;
  }

  if (!data) {
    return (
      <div className="space-y-5" data-testid="phase2-policies-loading">
        <Skeleton className="h-80 w-full rounded-xl" />
        <Skeleton className="h-72 w-full rounded-xl" />
      </div>
    );
  }

  const chartMarkoutRows = groupedMarkouts.filter(
    (r) => r.bidNetLw !== null || r.askNetLw !== null,
  );
  let markMin = 0;
  let markMax = 0;
  for (const r of chartMarkoutRows) {
    if (r.bidNetLw !== null) {
      markMin = Math.min(markMin, r.bidNetLw);
      markMax = Math.max(markMax, r.bidNetLw);
    }
    if (r.askNetLw !== null) {
      markMin = Math.min(markMin, r.askNetLw);
      markMax = Math.max(markMax, r.askNetLw);
    }
  }
  const markoutScale = niceLinearTicks(markMin, markMax, { includeZero: true });

  return (
    <div className="space-y-6">
      {/* 1. Policy comparison table */}
      <Card data-testid="phase2-policies-table-card">
        <CardHeader className="border-b">
          <div>
            <CardTitle>
              Phase 2 test policies (300 episodes each; baseline: {data.baseline})
            </CardTitle>
            <CardDescription>
              Raw P&amp;L is not a ranking — read alongside RMS inventory, uptime, one-sided
              quoting, zero-fill episodes, and worst-5% tail loss (sample count n shown). Units in
              ticks and lots.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="pt-2">
          <SortableTable
            data={data.rows}
            columns={columns}
            getRowClassName={(row) =>
              row.is_candidate
                ? 'bg-incumbent-muted/55'
                : row.name === data.baseline
                  ? 'bg-muted/35'
                  : undefined
            }
            testId="phase2-policies-table"
          />
        </CardContent>
      </Card>

      {/* 2. Side-specific markouts */}
      <Tabs defaultValue="chart" className="gap-0">
        <Card data-testid="phase2-markouts-card">
          <CardHeader className="border-b">
            <div>
              <CardTitle>
                Side-specific markouts at {formatInteger(data.markout_horizon_s)} s horizon
              </CardTitle>
              <CardDescription>
                Lot-weighted net markout after fees (<span className="text-bid">bid teal</span>,{' '}
                <span className="text-ask">ask violet</span>). Signed move shows mid move after fill
                where negative = adverse selection.
              </CardDescription>
            </div>
            <CardAction>
              <TabsList>
                <TabsTrigger value="chart" data-testid="markouts-tab-chart">
                  <BarChart2 className="size-3.5" />
                  <span>Chart</span>
                </TabsTrigger>
                <TabsTrigger value="table" data-testid="markouts-tab-table">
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
                  config={markoutChartConfig}
                  className="h-[340px] min-w-[600px] w-full"
                >
                  <BarChart
                    data={chartMarkoutRows}
                    margin={{ top: 12, right: 20, bottom: 28, left: 10 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="policy"
                      interval={0}
                      tick={{ fontSize: 11, fontFamily: 'var(--font-mono)' }}
                    />
                    <YAxis
                      domain={markoutScale.domain}
                      ticks={markoutScale.ticks}
                      tick={{ fontSize: 11 }}
                      tickFormatter={(v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(1)}`}
                      label={{
                        value: 'Net markout (ticks/lot)',
                        angle: -90,
                        position: 'insideLeft',
                        fontSize: 11,
                      }}
                    />
                    <ReferenceLine y={0} stroke="var(--foreground)" strokeDasharray="3 3" />
                    <RechartsTooltip content={<MarkoutTooltip />} />
                    <Bar
                      dataKey="bidNetLw"
                      name="Bid net markout"
                      fill="var(--bid)"
                      radius={[3, 3, 0, 0]}
                      isAnimationActive={false}
                    />
                    <Bar
                      dataKey="askNetLw"
                      name="Ask net markout"
                      fill="var(--ask)"
                      radius={[3, 3, 0, 0]}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ChartContainer>
              </div>
              <div className="mt-2 flex flex-wrap gap-4 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1.5">
                  <span className="size-2.5 rounded-sm bg-bid" /> Bid (teal)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="size-2.5 rounded-sm bg-ask" /> Ask (violet)
                </span>
                <span>idle has 0 fills and is omitted from the bar chart (shown in Table).</span>
              </div>
            </TabsContent>

            <TabsContent value="table" data-testid="phase2-markouts-table-panel">
              <div className="w-full overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Policy</TableHead>
                      <TableHead>Side</TableHead>
                      <TableHead className="text-right">Signed move</TableHead>
                      <TableHead className="text-right">Gross markout</TableHead>
                      <TableHead className="text-right">Net markout (LW)</TableHead>
                      <TableHead className="text-right">Covered / total lots</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="font-mono text-xs tabular-num">
                    {data.markouts.map((row) => (
                      <TableRow key={`${row.policy}-${row.side}`}>
                        <TableCell className="font-semibold">{row.policy}</TableCell>
                        <TableCell>
                          <Badge
                            variant="outline"
                            className={`h-5 px-1.5 font-sans text-[10px] ${
                              row.side === 'bid'
                                ? 'border-bid/40 bg-bid-muted text-bid'
                                : 'border-ask/40 bg-ask-muted text-ask'
                            }`}
                          >
                            {row.side}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-right">
                          {formatSignedPnl(row.signed_move, 3)}
                        </TableCell>
                        <TableCell className="text-right">
                          {formatSignedPnl(row.markout, 3)}
                        </TableCell>
                        <TableCell className="text-right font-semibold">
                          {formatSignedPnl(row.net_markout_lot_weighted, 3)}
                        </TableCell>
                        <TableCell className="text-right text-muted-foreground">
                          {formatInteger(row.covered_lots)} / {formatInteger(row.lots)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </TabsContent>
          </CardContent>
          <CardFooter className="border-t pt-3 text-xs text-muted-foreground">
            Candidate {data.candidate} achieves +97.6 ticks/episode mean P&amp;L across 300
            episodes, while baseline {data.baseline} achieves +95.3 ticks at lower inventory (1.03
            vs 1.95 lots).
          </CardFooter>
        </Card>
      </Tabs>
    </div>
  );
}
