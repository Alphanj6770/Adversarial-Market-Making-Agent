import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChart2, Info, Sparkles, Table2 } from 'lucide-react';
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
import { BEHAVIOUR_GROUPS, getBehaviourColor } from '@/data/behaviour-groups';
import { formatInteger, formatPercent, niceLinearTicks } from '@/data/format';
import { loadPhase3Behaviour } from '@/data/loaders';
import { useDataResource } from '@/hooks/use-data';

const chartConfig: ChartConfig = {
  share: { label: 'Fraction' },
};

export function Phase3BehaviourPage() {
  const state = useDataResource(loadPhase3Behaviour);

  if (state.status === 'error') {
    return <DataErrorAlert error={state.error} onRetry={state.reload} />;
  }
  if (state.status === 'loading') {
    return (
      <div className="space-y-5" data-testid="behaviour-loading">
        <Skeleton className="h-48 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  const data = state.data;
  const vs = data.vs_incumbent;
  const overridePct = Math.min(Math.max(vs.override_fraction * 100, 0), 100);

  const overrideTargets = data.order.map((id) => ({
    id,
    label: data.labels[id] ?? id,
    share: vs.override_to[id] ?? 0,
    pct: (vs.override_to[id] ?? 0) * 100,
    color: getBehaviourColor(id),
  }));

  const byRegimeRows = Object.entries(vs.by_regime).map(([regime, frac]) => ({
    regime,
    frac,
    pct: frac * 100,
  }));

  const policyShareRows = data.rows.map((row) => {
    const entry: Record<string, number | string> = {
      policy: row.policy,
      switch_rate: row.switch_rate,
    };
    for (const id of data.order) {
      entry[id] = (row.share[id] ?? 0) * 100;
    }
    return entry;
  });

  return (
    <div className="space-y-6">
      {/* Headline: vs_incumbent */}
      <Card className="border-learned/40 bg-learned-muted/20" data-testid="behaviour-headline-card">
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <Badge className="bg-learned text-white dark:text-slate-950">
              <Sparkles className="size-3" />
              Headline finding
            </Badge>
            <Badge variant="outline" className="font-mono text-xs">
              {vs.policy} vs {vs.incumbent} · {formatInteger(vs.episodes)} episodes (
              {formatInteger(vs.decisions)} decisions)
            </Badge>
          </div>
          <CardTitle className="mt-1 flex flex-wrap items-baseline gap-2 text-2xl font-semibold">
            <span
              className="font-mono text-learned tabular-num"
              data-testid="override-rate-overall"
            >
              {formatPercent(vs.override_fraction, 1)}
            </span>
            <span className="text-base font-medium text-foreground">
              of decisions change {vs.incumbent}&apos;s quote
            </span>
          </CardTitle>
          <CardDescription className="text-sm text-foreground/85">
            {data.vs_incumbent_note} Seeds {vs.seeds[0]}–{vs.seeds[1]}.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-3">
          {/* Proportional 19 / 81 split bar directly driven by vs.override_fraction */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-xs font-medium">
              <span className="text-learned">
                Overrides {vs.incumbent}: {formatPercent(vs.override_fraction, 1)}
              </span>
              <span className="text-muted-foreground">Matches {vs.incumbent}&apos;s quote</span>
            </div>
            <div
              className="flex h-6 w-full overflow-hidden rounded-lg border bg-muted"
              role="img"
              aria-label={`Split bar showing ${formatPercent(vs.override_fraction, 1)} overrides vs remaining matching S4 quotes`}
              data-testid="vs-incumbent-split-bar"
            >
              <div
                className="flex items-center justify-center bg-learned font-mono text-[11px] font-semibold text-white dark:text-slate-950"
                style={{ width: `${overridePct.toFixed(1)}%` }}
              >
                {formatPercent(vs.override_fraction, 0)}
              </div>
              <div className="flex flex-1 items-center justify-center text-[11px] text-muted-foreground">
                Kept S4 quote
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Where overrides go + Override rate by regime */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <Tabs defaultValue="chart" className="gap-0">
          <Card data-testid="override-targets-card">
            <CardHeader className="border-b">
              <div>
                <CardTitle>Where the overrides go</CardTitle>
                <CardDescription>
                  Share of override decisions (
                  <code className="font-mono">vs_incumbent.override_to</code>).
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
                <ChartContainer
                  config={chartConfig}
                  className="aspect-auto h-80 w-full"
                  initialDimension={{ width: 520, height: 320 }}
                >
                  <BarChart
                    data={overrideTargets}
                    layout="vertical"
                    margin={{ top: 4, right: 24, left: 12, bottom: 20 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                    <XAxis
                      type="number"
                      domain={niceLinearTicks(0, 85, { includeZero: true }).domain}
                      ticks={niceLinearTicks(0, 85, { includeZero: true }).ticks}
                      unit="%"
                      tick={{ fontSize: 11 }}
                      label={{
                        value: 'Share of overrides (%)',
                        position: 'bottom',
                        offset: 6,
                        fontSize: 11,
                        fill: 'var(--muted-foreground)',
                      }}
                    />
                    <YAxis type="category" dataKey="label" width={165} tick={{ fontSize: 11 }} />
                    <RechartsTooltip
                      formatter={(val, _name, item) => [
                        formatPercent(
                          (item?.payload as { share?: number } | undefined)?.share ??
                            Number(val) / 100,
                          1,
                        ),
                        (item?.payload as { id?: string } | undefined)?.id ?? 'behaviour',
                      ]}
                    />
                    <Bar dataKey="pct" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                      {overrideTargets.map((t) => (
                        <Cell key={t.id} fill={t.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ChartContainer>
              </TabsContent>

              <TabsContent value="table">
                <div className="max-h-80 overflow-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Behaviour</TableHead>
                        <TableHead>ID</TableHead>
                        <TableHead className="text-right">Share of overrides</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody className="text-xs">
                      {overrideTargets.map((t) => (
                        <TableRow key={t.id}>
                          <TableCell className="font-medium">{t.label}</TableCell>
                          <TableCell className="font-mono text-muted-foreground">{t.id}</TableCell>
                          <TableCell className="text-right font-mono tabular-num">
                            {formatPercent(t.share, 1)}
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

        <Tabs defaultValue="chart" className="gap-0">
          <Card data-testid="override-by-regime-card">
            <CardHeader className="border-b">
              <div>
                <CardTitle>Override rate by regime</CardTitle>
                <CardDescription>
                  Fraction of decisions where <code className="font-mono">{vs.policy}</code>{' '}
                  diverges from <code className="font-mono">{vs.incumbent}</code>.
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
                  config={chartConfig}
                  className="aspect-auto h-80 w-full"
                  initialDimension={{ width: 520, height: 320 }}
                >
                  <BarChart
                    data={byRegimeRows}
                    layout="vertical"
                    margin={{ top: 4, right: 24, left: 12, bottom: 20 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                    <XAxis
                      type="number"
                      domain={[0, 50]}
                      ticks={[0, 10, 20, 30, 40, 50]}
                      unit="%"
                      tick={{ fontSize: 11 }}
                      label={{
                        value: 'Override rate (%)',
                        position: 'bottom',
                        offset: 6,
                        fontSize: 11,
                        fill: 'var(--muted-foreground)',
                      }}
                    />
                    <YAxis type="category" dataKey="regime" width={120} tick={{ fontSize: 11 }} />
                    <RechartsTooltip
                      formatter={(val, _name, item) => [
                        formatPercent(
                          (item?.payload as { frac?: number } | undefined)?.frac ??
                            Number(val) / 100,
                          1,
                        ),
                        'Override rate',
                      ]}
                    />
                    <Bar dataKey="pct" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                      {byRegimeRows.map((r) => (
                        <Cell
                          key={r.regime}
                          fill={r.regime === 'thin' ? 'var(--status-warn)' : 'var(--learned)'}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ChartContainer>
              </TabsContent>

              <TabsContent value="table">
                <div className="max-h-80 overflow-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Regime</TableHead>
                        <TableHead className="text-right">Override rate</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody className="font-mono text-xs tabular-num">
                      {byRegimeRows.map((r) => (
                        <TableRow key={r.regime}>
                          <TableCell className="font-medium">{r.regime}</TableCell>
                          <TableCell className="text-right">{formatPercent(r.frac, 1)}</TableCell>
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

      {/* Recorded behaviours stacked bar */}
      <Tabs defaultValue="chart" className="gap-0">
        <Card data-testid="recorded-behaviours-card">
          <CardHeader className="border-b">
            <div>
              <CardTitle>Recorded behaviours per policy</CardTitle>
              <CardDescription className="flex items-start gap-1.5">
                <Info className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
                <span>{data.note}</span>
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
            <TabsContent value="chart" className="space-y-3">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
                {BEHAVIOUR_GROUPS.map((g) => (
                  <span key={g.group} className="inline-flex items-center gap-1.5">
                    <span
                      className="inline-block size-2.5 rounded-xs"
                      style={{ backgroundColor: g.colorVar }}
                    />
                    {g.label}
                  </span>
                ))}
              </div>

              <ChartContainer
                config={chartConfig}
                className="aspect-auto h-80 w-full"
                initialDimension={{ width: 820, height: 320 }}
              >
                <BarChart
                  data={policyShareRows}
                  layout="vertical"
                  margin={{ top: 4, right: 20, left: 10, bottom: 20 }}
                >
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                  <XAxis
                    type="number"
                    domain={[0, 100]}
                    ticks={[0, 25, 50, 75, 100]}
                    tickFormatter={(v) => `${v}%`}
                    label={{
                      value: 'Recorded share (%)',
                      position: 'bottom',
                      offset: 6,
                      fontSize: 11,
                      fill: 'var(--muted-foreground)',
                    }}
                  />
                  <YAxis
                    type="category"
                    dataKey="policy"
                    width={90}
                    tick={{ fontSize: 12, fontFamily: 'var(--font-mono)' }}
                  />
                  <RechartsTooltip
                    formatter={(val, name) => [
                      `${Number(val).toFixed(1)}%`,
                      data.labels[String(name)] ?? String(name),
                    ]}
                  />
                  {data.order.map((id) => (
                    <Bar
                      key={id}
                      dataKey={id}
                      stackId="share"
                      fill={getBehaviourColor(id)}
                      isAnimationActive={false}
                    />
                  ))}
                </BarChart>
              </ChartContainer>
            </TabsContent>

            <TabsContent value="table">
              <div className="overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Policy</TableHead>
                      <TableHead className="text-right">Switch rate</TableHead>
                      {data.order.map((id) => (
                        <TableHead key={id} className="text-right font-mono text-[11px]">
                          <Tooltip>
                            <TooltipTrigger
                              render={
                                <span className="cursor-help underline decoration-dotted underline-offset-4" />
                              }
                            >
                              {id}
                            </TooltipTrigger>
                            <TooltipContent>{data.labels[id] ?? id}</TooltipContent>
                          </Tooltip>
                        </TableHead>
                      ))}
                    </TableRow>
                  </TableHeader>
                  <TableBody className="font-mono text-xs tabular-num">
                    {data.rows.map((row) => (
                      <TableRow key={row.policy}>
                        <TableCell className="font-semibold">{row.policy}</TableCell>
                        <TableCell className="text-right">
                          {formatPercent(row.switch_rate, 1)}
                        </TableCell>
                        {data.order.map((id) => (
                          <TableCell key={id} className="text-right">
                            {formatPercent(row.share[id] ?? 0, 1)}
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </TabsContent>
          </CardContent>

          <CardFooter className="text-xs text-muted-foreground">
            Switch rate shows how often the chosen behaviour changes between adjacent eligible
            steps.
          </CardFooter>
        </Card>
      </Tabs>
    </div>
  );
}
