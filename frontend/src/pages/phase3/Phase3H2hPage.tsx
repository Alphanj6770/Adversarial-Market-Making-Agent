import * as React from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { AlertTriangle, CheckCircle2, Eye, ShieldAlert, Timer } from 'lucide-react';
import { DataErrorAlert } from '@/components/data-error-alert';
import { SortableColumnHeader, SortableTable } from '@/components/sortable-table';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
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
import { formatInteger, formatIntervalBrackets, formatSignedPnl } from '@/data/format';
import { loadPhase3H2h } from '@/data/loaders';
import type { Phase3H2hRow } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

function hasLossExcessWarning(row: Phase3H2hRow): boolean {
  return row.mean_diff > 0 && row.loss > row.win;
}

function MatchupCell({ row }: { row: Phase3H2hRow | undefined }) {
  if (!row) {
    return <span className="font-mono text-xs text-muted-foreground">—</span>;
  }

  const lossWarn = hasLossExcessWarning(row);
  const violTotal = row.ours_violations.hard + row.ours_violations.gate;

  return (
    <div
      className={`min-w-44 space-y-1 rounded-md border p-2 text-xs ${
        lossWarn ? 'border-status-warn/55 bg-status-warn-bg/45' : 'bg-card/80'
      }`}
      data-testid={`h2h-cell-${row.bot}-${row.opponent}`}
    >
      <div className="flex items-center justify-between gap-2 font-mono tabular-num">
        <span className="font-semibold">{formatSignedPnl(row.mean_diff)}</span>
        <span className="text-[11px] text-muted-foreground">
          {formatIntervalBrackets([row.lo, row.hi])}
        </span>
      </div>
      <div className="flex items-center justify-between gap-2 font-mono text-[11px] tabular-num">
        <span>
          {row.win}W / {row.tie}T / {row.loss}L
        </span>
        <span className="text-muted-foreground">
          paired {row.paired_win}/{row.paired_tie}/{row.paired_loss}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-1 pt-0.5">
        {lossWarn ? (
          <Badge
            variant="outline"
            className="h-4 border-status-warn/50 bg-status-warn-bg px-1 text-[10px] text-status-warn"
          >
            <AlertTriangle className="size-2.5" />
            Mean &gt; 0, more losses
          </Badge>
        ) : null}
        {violTotal === 0 ? (
          <Badge
            variant="outline"
            className="h-4 border-status-ok/40 bg-status-ok-bg px-1 font-mono text-[10px] text-status-ok"
          >
            0 viol
          </Badge>
        ) : (
          <Badge
            variant="outline"
            className="h-4 border-status-bad/50 bg-status-bad-bg px-1 font-mono text-[10px] text-status-bad"
          >
            <ShieldAlert className="size-2.5" />
            {violTotal} viol
          </Badge>
        )}
      </div>
    </div>
  );
}

export function Phase3H2hPage() {
  const state = useDataResource(loadPhase3H2h);

  const tableColumns = React.useMemo<ColumnDef<Phase3H2hRow>[]>(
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
        cell: ({ row }) => (
          <div className="flex items-center gap-1.5 font-mono text-xs">
            <span>{row.original.opponent}</span>
            {row.original.unseen_opponent ? (
              <Badge variant="outline" className="h-4 px-1 text-[10px]">
                <Eye className="size-2.5" />
                Unseen
              </Badge>
            ) : null}
          </div>
        ),
      },
      {
        accessorKey: 'mean_diff',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Mean diff"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs font-semibold tabular-num">
            {formatSignedPnl(row.original.mean_diff)}{' '}
            <span className="font-normal text-muted-foreground">
              {formatIntervalBrackets([row.original.lo, row.original.hi])}
            </span>
          </div>
        ),
      },
      {
        id: 'wtl',
        header: 'W / T / L',
        cell: ({ row }) => {
          const r = row.original;
          return (
            <div className="flex items-center gap-1.5 font-mono text-xs tabular-num">
              <span>
                {r.win} / {r.tie} / {r.loss}
              </span>
              {hasLossExcessWarning(r) ? (
                <Badge
                  variant="outline"
                  className="h-4 border-status-warn/50 bg-status-warn-bg px-1 text-[10px] text-status-warn"
                >
                  losses &gt; wins
                </Badge>
              ) : null}
            </div>
          );
        },
      },
      {
        accessorKey: 'ours_pnl',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Ours / Theirs"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatSignedPnl(row.original.ours_pnl)} / {formatSignedPnl(row.original.theirs_pnl)}
          </div>
        ),
      },
      {
        id: 'violations',
        header: 'Violations (ours/opp)',
        cell: ({ row }) => {
          const r = row.original;
          const oV = r.ours_violations.hard + r.ours_violations.gate;
          const pV = r.opp_violations.hard + r.opp_violations.gate;
          return (
            <div className="flex items-center gap-1 font-mono text-xs">
              <Badge
                variant="outline"
                className={
                  oV === 0
                    ? 'border-status-ok/40 bg-status-ok-bg text-status-ok'
                    : 'border-status-bad/50 bg-status-bad-bg text-status-bad'
                }
              >
                {oV === 0 ? <CheckCircle2 className="size-3" /> : null}
                {oV} / {pV}
              </Badge>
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
  if (state.status === 'loading') {
    return (
      <div className="space-y-5" data-testid="h2h-loading">
        <Skeleton className="h-96 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    );
  }

  const data = state.data;
  const equalRows = data.rows.filter((r) => r.scenario === 'equal_latency');
  const delayedRows = data.rows.filter((r) => r.scenario === 'ours_cancels_delayed_300ms');

  const cellLookup = new Map(equalRows.map((r) => [`${r.bot}::${r.opponent}`, r]));
  const unseenOpponents = new Set(
    data.rows.filter((r) => r.unseen_opponent).map((r) => r.opponent),
  );

  return (
    <div className="space-y-6">
      {/* Equal-latency matrix + table switch */}
      <Tabs defaultValue="matrix" className="gap-3">
        <Card data-testid="h2h-equal-card">
          <CardHeader className="border-b">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Head-to-head symmetric tournament (equal latency)</CardTitle>
                <CardDescription>
                  Tie rule: <code className="font-mono">{data.tie_rule}</code> · Amber cells
                  highlight matchups where mean difference is positive yet individual match losses
                  exceed wins.
                </CardDescription>
              </div>
              <TabsList>
                <TabsTrigger value="matrix">Matrix</TabsTrigger>
                <TabsTrigger value="table">Sortable table</TabsTrigger>
              </TabsList>
            </div>
          </CardHeader>

          <CardContent className="pt-3">
            <TabsContent value="matrix">
              <div className="w-full overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Bot \ Opponent</TableHead>
                      {data.opponents.map((opp) => (
                        <TableHead key={opp} className="font-mono text-xs">
                          <div className="flex items-center gap-1.5">
                            <span>{opp}</span>
                            {unseenOpponents.has(opp) ? (
                              <Badge variant="outline" className="h-4 px-1 font-sans text-[10px]">
                                <Eye className="size-2.5" />
                                Unseen
                              </Badge>
                            ) : null}
                          </div>
                        </TableHead>
                      ))}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.bots.map((bot) => (
                      <TableRow key={bot}>
                        <TableCell className="font-mono text-xs font-semibold">{bot}</TableCell>
                        {data.opponents.map((opp) => (
                          <TableCell key={opp}>
                            <MatchupCell row={cellLookup.get(`${bot}::${opp}`)} />
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </TabsContent>

            <TabsContent value="table">
              <SortableTable data={equalRows} columns={tableColumns} />
            </TabsContent>
          </CardContent>
        </Card>
      </Tabs>

      {/* Delayed-cancel separate table */}
      <Card data-testid="h2h-delayed-card">
        <CardHeader className="border-b">
          <div className="flex flex-wrap items-center gap-2">
            <Timer className="size-4 text-status-warn" />
            <CardTitle>Delayed-cancel scenario (ours_cancels_delayed_300ms)</CardTitle>
          </div>
          <CardDescription>
            Separate robustness check against <code className="font-mono">tight</code> with our
            cancellation messages delayed by 300 ms ({formatInteger(delayedRows[0]?.matches ?? 140)}{' '}
            matches per bot).
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-2">
          <SortableTable data={delayedRows} columns={tableColumns} />
        </CardContent>
      </Card>
    </div>
  );
}
