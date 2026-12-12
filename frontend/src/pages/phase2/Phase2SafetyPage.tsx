import * as React from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import { CheckCircle2, ShieldAlert, ShieldCheck } from 'lucide-react';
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
import { Skeleton } from '@/components/ui/skeleton';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { formatFixed, formatInteger, formatPercent, formatSignedPnl } from '@/data/format';
import { loadSafety } from '@/data/loaders';
import type { Phase2SafetyArm, Phase2SafetyRow } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

type ArmPolicyRow = Phase2SafetyArm['policies'][number];

function StatusZeroBadge({ count }: { count: number }) {
  if (count === 0) {
    return (
      <Badge
        variant="outline"
        className="border-status-ok/45 bg-status-ok-bg font-mono text-[11px] text-status-ok"
      >
        <CheckCircle2 className="size-3" />0
      </Badge>
    );
  }
  return (
    <Badge
      variant="outline"
      className="border-status-bad/45 bg-status-bad-bg font-mono text-[11px] text-status-bad"
    >
      <ShieldAlert className="size-3" />
      {formatInteger(count)}
    </Badge>
  );
}

export function Phase2SafetyPage() {
  const state = useDataResource(loadSafety);
  const data = state.data;

  const policyColumns = React.useMemo<ColumnDef<Phase2SafetyRow>[]>(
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
        accessorKey: 'hard_violations',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Hard viol."
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right">
            <StatusZeroBadge count={row.original.hard_violations} />
          </div>
        ),
      },
      {
        accessorKey: 'violation_events',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Events"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatInteger(row.original.violation_events)}
          </div>
        ),
      },
      {
        accessorKey: 'invariant_checks_total',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Checks total"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatInteger(row.original.invariant_checks_total)}
          </div>
        ),
      },
      {
        accessorKey: 'invariant_checks_min',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Min / ep"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatInteger(row.original.invariant_checks_min)}
          </div>
        ),
      },
      {
        accessorKey: 'unliquidated',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Unliq."
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatInteger(row.original.unliquidated)}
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
        accessorKey: 'max_abs_inv',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Max |q|"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatInteger(row.original.max_abs_inv)}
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
        accessorKey: 'feasible_on_test_diagnostic',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Test diagnostic"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) =>
          row.original.feasible_on_test_diagnostic ? (
            <Badge
              variant="outline"
              className="border-status-ok/45 bg-status-ok-bg text-[11px] text-status-ok"
            >
              Feasible
            </Badge>
          ) : (
            <Badge
              variant="outline"
              className="border-status-warn/45 bg-status-warn-bg text-[11px] text-status-warn"
            >
              Missed: {row.original.infeasible_reasons.join(', ') || 'diagnostic'}
            </Badge>
          ),
      },
    ],
    [],
  );

  const armColumns = React.useMemo<ColumnDef<ArmPolicyRow>[]>(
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
        accessorKey: 'episodes',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Ep"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatInteger(row.original.episodes)}
          </div>
        ),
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
        accessorKey: 'max_abs_inv',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Max |q|"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatInteger(row.original.max_abs_inv)}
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
        accessorKey: 'hard_violations',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Violations"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right">
            <StatusZeroBadge count={row.original.hard_violations + row.original.violation_events} />
          </div>
        ),
      },
      {
        accessorKey: 'invariant_checks_min',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Checks min"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatInteger(row.original.invariant_checks_min)}
          </div>
        ),
      },
    ],
    [],
  );

  if (state.status === 'error') {
    return <DataErrorAlert error={state.error} onRetry={state.reload} />;
  }

  if (!data) {
    return (
      <div className="space-y-5" data-testid="phase2-safety-loading">
        <Skeleton className="h-36 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  const allClear = data.all_clear;

  return (
    <div className="space-y-6">
      {/* 1. Safety banner */}
      <Card
        data-testid="phase2-safety-banner"
        className={
          allClear
            ? 'border-status-ok/40 bg-status-ok-bg/35'
            : 'border-status-bad/50 bg-status-bad-bg/45'
        }
      >
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-lg">
                {allClear ? (
                  <ShieldCheck className="size-5 text-status-ok" />
                ) : (
                  <ShieldAlert className="size-5 text-status-bad" />
                )}
                <span>
                  {allClear
                    ? 'Phase 2 safety & invariants: All clear'
                    : 'Phase 2 safety & invariants: Incidents recorded'}
                </span>
              </CardTitle>
              <CardDescription className="mt-1">
                Verified across {formatInteger(data.totals.invariant_checks_total)} live invariant
                checks across all 11 test policies.
              </CardDescription>
            </div>
            <Badge
              variant="outline"
              className={
                allClear
                  ? 'border-status-ok/45 bg-status-ok-bg font-mono text-status-ok'
                  : 'border-status-bad/45 bg-status-bad-bg font-mono text-status-bad'
              }
            >
              {allClear ? 'all_clear = true' : 'all_clear = false'}
            </Badge>
          </div>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-lg border bg-card/85 p-3">
              <div className="text-[11px] uppercase tracking-wider text-muted-foreground">
                Hard violations
              </div>
              <div className="mt-1 font-mono text-base font-bold tabular-num">
                {formatInteger(data.totals.hard_violations)}
              </div>
            </div>
            <div className="rounded-lg border bg-card/85 p-3">
              <div className="text-[11px] uppercase tracking-wider text-muted-foreground">
                Violation events
              </div>
              <div className="mt-1 font-mono text-base font-bold tabular-num">
                {formatInteger(data.totals.violation_events)}
              </div>
            </div>
            <div className="rounded-lg border bg-card/85 p-3">
              <div className="text-[11px] uppercase tracking-wider text-muted-foreground">
                Integrity incidents
              </div>
              <div className="mt-1 font-mono text-base font-bold tabular-num">
                {formatInteger(data.totals.integrity_incidents)}
              </div>
            </div>
            <div className="rounded-lg border bg-card/85 p-3">
              <div className="text-[11px] uppercase tracking-wider text-muted-foreground">
                Unclean shutdowns
              </div>
              <div className="mt-1 font-mono text-base font-bold tabular-num">
                {formatInteger(data.totals.unclean_shutdowns)}
              </div>
            </div>
            <div className="rounded-lg border bg-card/85 p-3">
              <div className="text-[11px] uppercase tracking-wider text-muted-foreground">
                Unscorable
              </div>
              <div className="mt-1 font-mono text-base font-bold tabular-num">
                {formatInteger(data.totals.unscorable)}
              </div>
            </div>
            <div className="rounded-lg border bg-card/85 p-3">
              <div className="text-[11px] uppercase tracking-wider text-muted-foreground">
                Invariant checks
              </div>
              <div className="mt-1 font-mono text-base font-bold tabular-num">
                {formatInteger(data.totals.invariant_checks_total)}
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* 2. Per-policy invariant & diagnostic audit */}
      <Card data-testid="phase2-safety-policies-card">
        <CardHeader className="border-b">
          <div>
            <CardTitle>Per-policy invariant checks &amp; diagnostic feasibility</CardTitle>
            <CardDescription>
              Test diagnostic feasibility checks operating targets (e.g., idle quotes nothing so
              uptime = 0%) and is not a safety violation.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="pt-2">
          <SortableTable
            data={data.rows}
            columns={policyColumns}
            testId="phase2-safety-policies-table"
          />
        </CardContent>
      </Card>

      {/* 3. Five operational / fee stress arms */}
      <Tabs defaultValue={data.arms[0]?.arm ?? 'fee_zero'} className="gap-0">
        <Card data-testid="phase2-safety-arms-card">
          <CardHeader className="border-b">
            <div>
              <CardTitle>
                Stress-test arms ({formatInteger(data.arms.length)} regimes/faults)
              </CardTitle>
              <CardDescription>
                Zero-fee, high-fee, maker-rebate, tight Q=4 position limit, and private-feed fault
                injection arms.
              </CardDescription>
            </div>
            <CardAction>
              <TabsList className="flex-wrap h-auto">
                {data.arms.map((arm) => (
                  <TabsTrigger key={arm.arm} value={arm.arm} className="font-mono text-xs">
                    {arm.arm}
                  </TabsTrigger>
                ))}
              </TabsList>
            </CardAction>
          </CardHeader>
          <CardContent className="pt-4">
            {data.arms.map((arm) => (
              <TabsContent key={arm.arm} value={arm.arm} className="space-y-3">
                <div className="rounded-md border bg-muted/30 px-3 py-2 text-xs text-muted-foreground">
                  <span className="font-mono font-semibold text-foreground">{arm.arm}:</span>{' '}
                  {data.arm_descriptions[arm.arm] ?? arm.arm}
                </div>
                <SortableTable
                  data={arm.policies}
                  columns={armColumns}
                  testId={`phase2-arm-table-${arm.arm}`}
                />
              </TabsContent>
            ))}
          </CardContent>
        </Card>
      </Tabs>
    </div>
  );
}
