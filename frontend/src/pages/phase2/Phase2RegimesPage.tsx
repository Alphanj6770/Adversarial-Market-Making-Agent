import * as React from 'react';
import { AlertTriangle, BarChart2, Table2 } from 'lucide-react';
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
import { DataErrorAlert } from '@/components/data-error-alert';
import { RegimeHeatmapCard } from '@/components/regime-heatmap-card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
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
import { formatPnl, formatSignedPnl, niceLinearTicks } from '@/data/format';
import { loadRegimes } from '@/data/loaders';
import { useDataResource } from '@/hooks/use-data';

const regimeChartConfig: ChartConfig = {
  metric: { label: 'P&L (ticks)' },
};

interface RegimeBarPoint {
  policy: string;
  value: number;
  delta: number;
  metric: number;
  fill: string;
}

function RegimeBarTooltip({
  active,
  payload,
  baseline,
}: {
  active?: boolean;
  payload?: Array<{ payload: RegimeBarPoint }>;
  baseline: string;
}) {
  if (!active || !payload?.length) {
    return null;
  }
  const d = payload[0].payload;
  return (
    <div className="rounded-md border bg-popover px-3 py-2 text-xs shadow-md">
      <div className="font-mono font-semibold text-foreground">{d.policy}</div>
      <div className="mt-1 space-y-0.5 font-mono tabular-num">
        <div>Mean P&amp;L: {formatSignedPnl(d.value)} ticks</div>
        <div>
          vs {baseline}: {formatSignedPnl(d.delta)} ticks
        </div>
      </div>
    </div>
  );
}

export function Phase2RegimesPage() {
  const state = useDataResource(loadRegimes);
  const data = state.data;

  const [selectedRegime, setSelectedRegime] = React.useState<string>('balanced');
  const [barMode, setBarMode] = React.useState<'values' | 'delta'>('delta');

  if (state.status === 'error') {
    return <DataErrorAlert error={state.error} onRetry={state.reload} />;
  }

  if (!data) {
    return (
      <div className="space-y-5" data-testid="phase2-regimes-loading">
        <Skeleton className="h-96 w-full rounded-xl" />
        <Skeleton className="h-72 w-full rounded-xl" />
      </div>
    );
  }

  const activeRow = data.rows.find((r) => r.name === selectedRegime) ?? data.rows[0];
  const barRows: RegimeBarPoint[] = data.policies.map((pol) => {
    const value = activeRow.values[pol] ?? 0;
    const delta = activeRow.vs_baseline[pol] ?? 0;
    const fill =
      pol === 's4_joint'
        ? 'var(--incumbent)'
        : pol === data.baseline
          ? 'var(--analytical-alt)'
          : delta > 0.05
            ? 'var(--status-ok)'
            : delta < -0.05
              ? 'var(--status-bad)'
              : 'var(--muted-foreground)';
    return {
      policy: pol,
      value,
      delta,
      metric: barMode === 'values' ? value : delta,
      fill,
    };
  });

  let barMin = 0;
  let barMax = 0;
  for (const r of barRows) {
    barMin = Math.min(barMin, r.metric);
    barMax = Math.max(barMax, r.metric);
  }
  const barScale = niceLinearTicks(barMin, barMax, { includeZero: true });

  return (
    <div className="space-y-6">
      <RegimeHeatmapCard
        data={data}
        highlightPolicies={['s4_joint']}
        title={`Regime matrix across 11 policies (baseline: ${data.baseline})`}
        description={`10 market regimes (core + 3 holdout stress regimes). Cell shading shows P&L difference vs ${data.baseline}; stress regimes were never used for fitting or selection.`}
        testId="phase2-regime-heatmap-card"
      />

      <Tabs defaultValue="chart" className="gap-0">
        <Card data-testid="phase2-regime-detail-card">
          <CardHeader className="border-b">
            <div>
              <CardTitle className="flex flex-wrap items-center gap-2">
                <span>Regime drill-down: {activeRow.name}</span>
                {activeRow.stress ? (
                  <Badge
                    variant="outline"
                    className="border-status-warn/45 bg-status-warn-bg px-1.5 font-sans text-[10px] text-status-warn"
                  >
                    <AlertTriangle className="size-2.5" />
                    Stress holdout
                  </Badge>
                ) : null}
              </CardTitle>
              <CardDescription>
                Compare all 11 policies within the selected regime without averaging across regimes.
              </CardDescription>
            </div>
            <CardAction>
              <div className="flex flex-wrap items-center gap-2">
                <Select
                  value={activeRow.name}
                  onValueChange={(v) => {
                    if (v) {
                      setSelectedRegime(v);
                    }
                  }}
                >
                  <SelectTrigger className="h-8 w-44 text-xs" data-testid="phase2-regime-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {data.rows.map((r) => (
                      <SelectItem key={r.name} value={r.name}>
                        {r.name}
                        {r.stress ? ' (stress)' : ''}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <div className="flex items-center gap-1">
                  <Button
                    variant={barMode === 'delta' ? 'default' : 'outline'}
                    size="xs"
                    onClick={() => setBarMode('delta')}
                  >
                    vs {data.baseline}
                  </Button>
                  <Button
                    variant={barMode === 'values' ? 'default' : 'outline'}
                    size="xs"
                    onClick={() => setBarMode('values')}
                  >
                    Mean P&amp;L
                  </Button>
                </div>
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
                <ChartContainer
                  config={regimeChartConfig}
                  className="h-[320px] min-w-[600px] w-full"
                >
                  <BarChart data={barRows} margin={{ top: 12, right: 20, bottom: 28, left: 10 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="policy"
                      interval={0}
                      tick={{ fontSize: 11, fontFamily: 'var(--font-mono)' }}
                    />
                    <YAxis
                      domain={barScale.domain}
                      ticks={barScale.ticks}
                      tick={{ fontSize: 11 }}
                      tickFormatter={(v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(0)}`}
                      label={{
                        value:
                          barMode === 'delta'
                            ? `Delta vs ${data.baseline} (ticks)`
                            : 'Mean P&L (ticks)',
                        angle: -90,
                        position: 'insideLeft',
                        fontSize: 11,
                      }}
                    />
                    <ReferenceLine y={0} stroke="var(--foreground)" strokeDasharray="3 3" />
                    <RechartsTooltip content={<RegimeBarTooltip baseline={data.baseline} />} />
                    <Bar dataKey="metric" radius={[3, 3, 0, 0]} isAnimationActive={false}>
                      {barRows.map((entry) => (
                        <Cell key={entry.policy} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ChartContainer>
              </div>
            </TabsContent>

            <TabsContent value="table">
              <div className="w-full overflow-x-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Policy</TableHead>
                      <TableHead className="text-right">Mean P&amp;L (ticks)</TableHead>
                      <TableHead className="text-right">vs {data.baseline} (ticks)</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="font-mono text-xs tabular-num">
                    {barRows.map((row) => (
                      <TableRow key={row.policy}>
                        <TableCell className="font-semibold">{row.policy}</TableCell>
                        <TableCell className="text-right">{formatPnl(row.value)}</TableCell>
                        <TableCell className="text-right">{formatSignedPnl(row.delta)}</TableCell>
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
