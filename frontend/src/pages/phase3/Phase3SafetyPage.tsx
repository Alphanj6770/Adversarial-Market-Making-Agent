import * as React from 'react';
import type { ColumnDef } from '@tanstack/react-table';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  BarChart2,
  CheckCircle2,
  Cpu,
  Lock,
  OctagonAlert,
  ShieldCheck,
  Table2,
} from 'lucide-react';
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
import { formatFixed, formatInteger, formatPercent, niceLinearTicks } from '@/data/format';
import { loadPhase3Provenance, loadPhase3Safety } from '@/data/loaders';
import type { Phase3SafetyData } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

const chartConfig: ChartConfig = {
  p99_us: { label: 'p99 decision latency (µs)' },
};

type SafetyRow = Phase3SafetyData['rows'][number];
type StressSafetyRow = Phase3SafetyData['stress_rows'][number];

export function Phase3SafetyPage() {
  const safetyState = useDataResource(loadPhase3Safety);
  const provState = useDataResource(loadPhase3Provenance);

  const policyColumns = React.useMemo<ColumnDef<SafetyRow>[]>(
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
        header: 'Episodes',
        cell: ({ row }) => (
          <span className="font-mono text-xs tabular-num">
            {formatInteger(row.original.episodes)}
          </span>
        ),
      },
      {
        accessorKey: 'hard_violations',
        header: 'Hard / Gate / Events',
        cell: ({ row }) => {
          const r = row.original;
          const sum =
            r.hard_violations + r.gate_violations + r.violation_events + r.integrity_incidents;
          return (
            <Badge
              variant="outline"
              className={
                sum === 0
                  ? 'border-status-ok/40 bg-status-ok-bg font-mono text-[11px] text-status-ok'
                  : 'border-status-bad/50 bg-status-bad-bg font-mono text-[11px] text-status-bad'
              }
            >
              {sum === 0 ? <CheckCircle2 className="size-3" /> : null}
              {r.hard_violations} / {r.gate_violations} / {r.violation_events}
            </Badge>
          );
        },
      },
      {
        accessorKey: 'unclean_shutdowns',
        header: 'Unclean / Halted / Nonfinite',
        cell: ({ row }) => {
          const r = row.original;
          return (
            <span className="font-mono text-xs tabular-num">
              {r.unclean_shutdowns} / {r.halted} / {r.nonfinite}
            </span>
          );
        },
      },
      {
        accessorKey: 'invariant_checks_total',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Invariant checks"
            align="right"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <div className="text-right font-mono text-xs tabular-num">
            {formatInteger(row.original.invariant_checks_total)}{' '}
            <span className="text-[10px] text-muted-foreground">
              (min {formatInteger(row.original.invariant_checks_min)})
            </span>
          </div>
        ),
      },
      {
        accessorKey: 'rms_inv',
        header: 'RMS / Max |q|',
        cell: ({ row }) => (
          <span className="font-mono text-xs tabular-num">
            {formatFixed(row.original.rms_inv, 2)} / {row.original.max_abs_inv}
          </span>
        ),
      },
      {
        accessorKey: 'uptime',
        header: 'Uptime',
        cell: ({ row }) => (
          <span className="font-mono text-xs tabular-num">
            {formatPercent(row.original.uptime, 1)}
          </span>
        ),
      },
      {
        accessorKey: 'feasible',
        header: 'Performance limit',
        cell: ({ row }) =>
          row.original.feasible ? (
            <Badge
              variant="outline"
              className="border-status-ok/40 bg-status-ok-bg text-[11px] text-status-ok"
            >
              Feasible
            </Badge>
          ) : (
            <Badge
              variant="outline"
              className="border-status-warn/45 bg-status-warn-bg text-[11px] text-status-warn"
            >
              Missed ({row.original.infeasible_reasons.join(', ')})
            </Badge>
          ),
      },
    ],
    [],
  );

  const stressColumns = React.useMemo<ColumnDef<StressSafetyRow>[]>(
    () => [
      {
        accessorKey: 'arm',
        header: ({ column }) => (
          <SortableColumnHeader
            label="Stress arm"
            isSorted={column.getIsSorted()}
            onToggle={() => column.toggleSorting(column.getIsSorted() === 'asc')}
          />
        ),
        cell: ({ row }) => (
          <span className="font-mono text-xs font-semibold">{row.original.arm}</span>
        ),
      },
      {
        accessorKey: 'name',
        header: 'Policy',
        cell: ({ row }) => <span className="font-mono text-xs">{row.original.name}</span>,
      },
      {
        accessorKey: 'episodes',
        header: 'Episodes',
        cell: ({ row }) => (
          <span className="font-mono text-xs tabular-num">
            {formatInteger(row.original.episodes)}
          </span>
        ),
      },
      {
        id: 'counters',
        header: 'Hard / Gate / Events / Integrity / Halted / Nonfinite',
        cell: ({ row }) => {
          const r = row.original;
          const total =
            r.hard_violations +
            r.gate_violations +
            r.violation_events +
            r.integrity_incidents +
            r.halted +
            r.nonfinite;
          return (
            <Badge
              variant="outline"
              className={
                total === 0
                  ? 'border-status-ok/40 bg-status-ok-bg font-mono text-[11px] text-status-ok'
                  : 'border-status-bad/50 bg-status-bad-bg font-mono text-[11px] text-status-bad'
              }
            >
              {r.hard_violations} / {r.gate_violations} / {r.violation_events} /{' '}
              {r.integrity_incidents} / {r.halted} / {r.nonfinite}
            </Badge>
          );
        },
      },
    ],
    [],
  );

  if (safetyState.status === 'error') {
    return <DataErrorAlert error={safetyState.error} onRetry={safetyState.reload} />;
  }
  if (provState.status === 'error') {
    return <DataErrorAlert error={provState.error} onRetry={provState.reload} />;
  }

  if (safetyState.status === 'loading' || provState.status === 'loading') {
    return (
      <div className="space-y-5" data-testid="safety-loading">
        <Skeleton className="h-32 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  const safety = safetyState.data;
  const prov = provState.data;
  const t = safety.totals;

  return (
    <div className="space-y-6">
      {/* 1. All-clear banner */}
      <Card
        className={
          safety.all_clear
            ? 'border-status-ok/45 bg-status-ok-bg/40'
            : 'border-status-bad/50 bg-status-bad-bg/40'
        }
        data-testid="safety-all-clear-card"
      >
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2.5">
            {safety.all_clear ? (
              <ShieldCheck className="size-6 text-status-ok" />
            ) : (
              <OctagonAlert className="size-6 text-status-bad" />
            )}
            <CardTitle className="text-lg">
              {safety.all_clear
                ? `All clear across ${formatInteger(t.episodes)} test episodes`
                : 'Safety alert: violations or halts recorded'}
            </CardTitle>
            <Badge
              variant="outline"
              className={
                safety.all_clear
                  ? 'border-status-ok/50 bg-status-ok-bg font-mono text-status-ok'
                  : 'border-status-bad/50 bg-status-bad-bg font-mono text-status-bad'
              }
            >
              {formatInteger(t.invariant_checks_total)} invariant checks
            </Badge>
          </div>
          <CardDescription className="text-foreground/85">
            Hard violations: {t.hard_violations} · Gate violations: {t.gate_violations} · Events:{' '}
            {t.violation_events} · Integrity incidents: {t.integrity_incidents} · Unscorable:{' '}
            {t.unscorable} · Unclean shutdowns: {t.unclean_shutdowns} · Halted: {t.halted} ·
            Nonfinite: {t.nonfinite}.
          </CardDescription>
        </CardHeader>
      </Card>

      {/* 2. Policy safety counters + feasibility */}
      <Card data-testid="safety-policies-card">
        <CardHeader className="border-b">
          <CardTitle>Counters by test policy</CardTitle>
          <CardDescription>
            Note: <code className="font-mono">feasible: false</code> (
            <code className="font-mono">bandit</code>, <code className="font-mono">random</code>)
            indicates a performance limit miss (uptime / RMS / tail), not a safety failure.
          </CardDescription>
        </CardHeader>
        <CardContent className="pt-2">
          <SortableTable data={safety.rows} columns={policyColumns} />
        </CardContent>
      </Card>

      {/* 3. Latency vs budget */}
      <Tabs defaultValue="chart" className="gap-0">
        <Card data-testid="safety-latency-card">
          <CardHeader className="border-b">
            <div className="flex items-center gap-2">
              <Cpu className="size-4 text-muted-foreground" />
              <div>
                <CardTitle>
                  Decision latency against {formatInteger(safety.latency_budget_us)} &micro;s budget
                </CardTitle>
                <CardDescription>
                  Measured on <code className="font-mono">{safety.latency_machine}</code> (budget =
                  1,000 &micro;s = 1.00 ms).
                </CardDescription>
              </div>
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
                config={chartConfig}
                className="aspect-auto h-96 w-full"
                initialDimension={{ width: 760, height: 384 }}
              >
                <BarChart
                  data={safety.latency}
                  layout="vertical"
                  margin={{ top: 24, right: 32, left: 10, bottom: 20 }}
                >
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis
                    type="number"
                    domain={
                      niceLinearTicks(
                        0,
                        Math.max(
                          safety.latency_budget_us + 100,
                          ...safety.latency.map((r) => r.p99_us),
                        ),
                        { includeZero: true },
                      ).domain
                    }
                    ticks={
                      niceLinearTicks(
                        0,
                        Math.max(
                          safety.latency_budget_us + 100,
                          ...safety.latency.map((r) => r.p99_us),
                        ),
                        { includeZero: true },
                      ).ticks
                    }
                    unit=" µs"
                    label={{
                      value: 'p99 decision latency (µs)',
                      position: 'bottom',
                      offset: 6,
                      fontSize: 11,
                      fill: 'var(--muted-foreground)',
                    }}
                  />
                  <YAxis
                    type="category"
                    dataKey="name"
                    width={95}
                    interval={0}
                    tick={{ fontSize: 12, fontFamily: 'var(--font-mono)' }}
                  />
                  <ReferenceLine
                    x={safety.latency_budget_us}
                    stroke="var(--status-bad)"
                    strokeDasharray="4 4"
                    label={{
                      value: 'Budget 1,000 µs',
                      position: 'top',
                      fill: 'var(--status-bad)',
                      fontSize: 11,
                      fontWeight: 600,
                    }}
                  />
                  <RechartsTooltip
                    formatter={(val) => [`${formatFixed(Number(val), 1)} µs`, 'p99 latency']}
                  />
                  <Bar dataKey="p99_us" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                    {safety.latency.map((entry) => (
                      <Cell
                        key={entry.name}
                        fill={
                          entry.p99_us <= safety.latency_budget_us
                            ? entry.name === 's5h'
                              ? 'var(--learned)'
                              : 'var(--status-ok)'
                            : 'var(--status-bad)'
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ChartContainer>
            </TabsContent>
            <TabsContent value="table">
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Policy</TableHead>
                      <TableHead className="text-right">p50 (&micro;s)</TableHead>
                      <TableHead className="text-right">p99 (&micro;s)</TableHead>
                      <TableHead className="text-right">Max (&micro;s)</TableHead>
                      <TableHead className="text-right">Calls (n)</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="font-mono text-xs tabular-num">
                    {safety.latency.map((row) => (
                      <TableRow key={row.name}>
                        <TableCell className="font-semibold">{row.name}</TableCell>
                        <TableCell className="text-right">{formatFixed(row.p50_us, 1)}</TableCell>
                        <TableCell className="text-right font-semibold">
                          {formatFixed(row.p99_us, 1)}
                        </TableCell>
                        <TableCell className="text-right">{formatFixed(row.max_us, 1)}</TableCell>
                        <TableCell className="text-right">{formatInteger(row.n)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </TabsContent>
          </CardContent>
        </Card>
      </Tabs>

      {/* 4. Counters by stress arm */}
      <Card data-testid="safety-stress-card">
        <CardHeader className="border-b">
          <CardTitle>
            Counters by stress arm ({safety.stress_rows.length} arm-policy runs)
          </CardTitle>
        </CardHeader>
        <CardContent className="pt-2">
          <SortableTable data={safety.stress_rows} columns={stressColumns} />
        </CardContent>
      </Card>

      {/* 5. Provenance: Lock record, Manifest, and verbatim Notes */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <Card data-testid="provenance-lock-card">
          <CardHeader className="border-b">
            <div className="flex items-center gap-2">
              <Lock className="size-4 text-muted-foreground" />
              <CardTitle>Lock record</CardTitle>
            </div>
            <CardDescription>
              Frozen configuration, bundles, and promotion margins recorded before running the test
              suite.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-4 font-mono text-xs">
            <div className="grid grid-cols-2 gap-y-1.5">
              <span className="text-muted-foreground">Locked at</span>
              <span className="text-right">{prov.lock.locked_at}</span>

              <span className="text-muted-foreground">Champion</span>
              <span className="text-right font-semibold">{prov.lock.champion}</span>

              <span className="text-muted-foreground">Primary contrast</span>
              <span className="text-right">
                {prov.lock.primary[0]} vs {prov.lock.primary[1]}
              </span>

              <span className="text-muted-foreground">Lock code hash</span>
              <span className="text-right">{prov.lock.code_hash}</span>

              <span className="text-muted-foreground">Config hash</span>
              <span className="text-right">{prov.lock.config_hash}</span>

              <span className="text-muted-foreground">Git SHA</span>
              <span className="text-right">
                {prov.lock.git_sha.slice(0, 12)}
                {prov.lock.git_dirty ? ' (dirty)' : ' (clean)'}
              </span>

              <span className="text-muted-foreground">Promotion bounds</span>
              <span className="text-right">
                ES5 &le; {prov.lock.promotion.es5_margin} · RMS &le;{' '}
                {prov.lock.promotion.rms_margin} · p99 &le; {prov.lock.promotion.p99_ms} ms
              </span>
            </div>

            <div>
              <div className="mb-1 text-[11px] font-sans font-medium text-muted-foreground">
                Locked policy bundle SHA-256 ({Object.keys(prov.lock.bundles).length} bundles)
              </div>
              <div className="max-h-40 overflow-y-auto rounded-md border bg-muted/25 p-2 text-[11px] space-y-0.5">
                {Object.entries(prov.lock.bundles).map(([pol, sha]) => (
                  <div key={pol} className="flex justify-between gap-3">
                    <span className="font-semibold">{pol}</span>
                    <span className="truncate text-muted-foreground">{sha}</span>
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>

        <Card data-testid="provenance-manifest-card">
          <CardHeader className="border-b">
            <CardTitle>Run manifest &amp; provenance notes</CardTitle>
            <CardDescription>
              {prov.manifest.kind} v{prov.manifest.version} · Python {prov.manifest.python} ·{' '}
              {prov.manifest.platform}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 pt-4 text-xs">
            <div className="grid grid-cols-2 gap-y-1.5 font-mono">
              <span className="text-muted-foreground">Manifest code hash</span>
              <span className="text-right">{prov.manifest.code_hash}</span>

              <span className="text-muted-foreground">Lockfile SHA</span>
              <span className="text-right">{prov.manifest.lockfile_sha}</span>

              <span className="text-muted-foreground">Split SHA-256</span>
              <span className="truncate text-right">{prov.manifest.split_sha256.slice(0, 16)}</span>

              <span className="text-muted-foreground">Seeds split ranges</span>
              <span className="text-right">
                {Object.entries(prov.manifest.seeds)
                  .map(([k, rng]) => `${k}: ${rng[0]}–${rng[rng.length - 1]}`)
                  .join(' · ')}
              </span>
            </div>

            <div className="space-y-2" data-testid="provenance-notes-list">
              <div className="font-medium text-foreground">
                Notes (verbatim from provenance.json)
              </div>
              <div className="space-y-2">
                {prov.notes.map((note, idx) => (
                  <div
                    key={idx}
                    className="flex items-start gap-2 rounded-md border border-status-warn/35 bg-status-warn-bg/35 p-2.5 text-xs text-foreground"
                  >
                    <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-status-warn" />
                    <span>{note}</span>
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
