import * as React from 'react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Customized,
  ReferenceLine,
  Tooltip,
  usePlotArea,
  useXAxisScale,
  useYAxisTicks,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowDownRight, ArrowUpRight, BarChart2, Minus, Table2 } from 'lucide-react';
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
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import {
  formatInteger,
  formatIntervalBrackets,
  formatPercent,
  formatProbability,
  formatSignedPnl,
  niceLinearTicks,
} from '@/data/format';
import type { ContrastReading, ContrastRow } from '@/data/schemas';

export interface ForestPlotRow extends ContrastRow {
  id: string;
  isPrimary: boolean;
  displayName: string;
  governingCi: [number, number];
  span: [number, number];
}

interface ForestPlotProps {
  primary: ContrastRow;
  secondary: ContrastRow[];
  units: string;
  note: string;
  mode?: 'phase2' | 'phase3';
  plotDomain?: readonly [number, number];
}

const chartConfig: ChartConfig = {
  mean: { label: 'Mean paired difference' },
  ci_seed_cluster: { label: '95% seed-cluster CI' },
  ci_regime_stratified: { label: '95% regime-stratified CI' },
};

interface RowTone {
  stroke: string;
  fill: string;
  dotFill: string;
  badgeText: string;
  badgeClass: string;
  mutedRow: boolean;
  icon: React.ReactNode;
}

function phase2RowTone(row: ForestPlotRow): RowTone {
  const lo = row.ci_seed_cluster[0];
  const hi = row.ci_seed_cluster[1];
  const crossesZero = lo <= 0 && hi >= 0;

  if (row.isPrimary && crossesZero) {
    return {
      stroke: 'var(--status-warn)',
      fill: 'var(--status-warn)',
      dotFill: 'var(--status-warn)',
      badgeText: 'Primary · inconclusive',
      badgeClass: 'border-status-warn/40 bg-status-warn-bg text-status-warn',
      mutedRow: false,
      icon: <Minus className="size-3" />,
    };
  }
  if (crossesZero) {
    return {
      stroke: 'var(--muted-foreground)',
      fill: 'var(--muted-foreground)',
      dotFill: 'var(--foreground)',
      badgeText: 'Inconclusive',
      badgeClass: 'border-border bg-muted text-muted-foreground',
      mutedRow: true,
      icon: <Minus className="size-3" />,
    };
  }
  if (lo > 0) {
    return {
      stroke: 'var(--status-ok)',
      fill: 'var(--status-ok)',
      dotFill: 'var(--status-ok)',
      badgeText: 'Above 0',
      badgeClass: 'border-status-ok/40 bg-status-ok-bg text-status-ok',
      mutedRow: false,
      icon: <ArrowUpRight className="size-3" />,
    };
  }
  return {
    stroke: 'var(--status-bad)',
    fill: 'var(--status-bad)',
    dotFill: 'var(--status-bad)',
    badgeText: 'Below 0',
    badgeClass: 'border-status-bad/40 bg-status-bad-bg text-status-bad',
    mutedRow: false,
    icon: <ArrowDownRight className="size-3" />,
  };
}

function phase3RowTone(row: ForestPlotRow): RowTone {
  const reading: ContrastReading = row.reading ?? 'inconclusive';
  const survives = row.isPrimary ? reading !== 'inconclusive' : row.survives_adjustment === true;

  if (!survives || reading === 'inconclusive') {
    const label =
      reading !== 'inconclusive' && !row.isPrimary ? 'Does not survive Holm' : 'Inconclusive';
    return {
      stroke: 'var(--muted-foreground)',
      fill: 'var(--muted-foreground)',
      dotFill: 'var(--muted-foreground)',
      badgeText: label,
      badgeClass: 'border-border bg-muted text-muted-foreground',
      mutedRow: true,
      icon: <Minus className="size-3" />,
    };
  }

  if (reading === 'higher') {
    return {
      stroke: 'var(--status-ok)',
      fill: 'var(--status-ok)',
      dotFill: 'var(--status-ok)',
      badgeText: row.isPrimary ? 'Primary · higher' : 'Higher',
      badgeClass: 'border-status-ok/40 bg-status-ok-bg text-status-ok',
      mutedRow: false,
      icon: <ArrowUpRight className="size-3" />,
    };
  }

  return {
    stroke: 'var(--status-bad)',
    fill: 'var(--status-bad)',
    dotFill: 'var(--status-bad)',
    badgeText: row.isPrimary ? 'Primary · lower' : 'Lower',
    badgeClass: 'border-status-bad/40 bg-status-bad-bg text-status-bad',
    mutedRow: false,
    icon: <ArrowDownRight className="size-3" />,
  };
}

function getRowTone(row: ForestPlotRow, mode: 'phase2' | 'phase3'): RowTone {
  return mode === 'phase3' ? phase3RowTone(row) : phase2RowTone(row);
}

interface ForestMarksLayerProps {
  rowById: Map<string, ForestPlotRow>;
  mode: 'phase2' | 'phase3';
  plotDomain?: readonly [number, number];
}

function clampToRange(val: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, val));
}

function ForestMarksLayer({ rowById, mode, plotDomain }: ForestMarksLayerProps) {
  const xScale = useXAxisScale();
  const yTicks = useYAxisTicks('row');
  const plotArea = usePlotArea();

  if (!xScale || !yTicks || yTicks.length === 0 || !plotArea) {
    return null;
  }

  const domLo = plotDomain ? plotDomain[0] : -Infinity;
  const domHi = plotDomain ? plotDomain[1] : Infinity;

  return (
    <g data-testid="forest-marks-layer">
      {yTicks.map((tick) => {
        const row = rowById.get(String(tick.value));
        if (!row) {
          return null;
        }
        const cy = tick.coordinate;
        const primaryInterval = mode === 'phase3' ? row.governingCi : row.ci_seed_cluster;
        const thinInterval = row.ci_regime_stratified;

        const clippedLeft = primaryInterval[0] < domLo || row.mean < domLo;
        const clippedRight = primaryInterval[1] > domHi || row.mean > domHi;

        const loVal = clampToRange(primaryInterval[0], domLo, domHi);
        const hiVal = clampToRange(primaryInterval[1], domLo, domHi);
        const thinLoVal = clampToRange(thinInterval[0], domLo, domHi);
        const thinHiVal = clampToRange(thinInterval[1], domLo, domHi);

        const barLeftPx = xScale(loVal);
        const barRightPx = xScale(hiVal);
        const thinLoPx = xScale(thinLoVal);
        const thinHiPx = xScale(thinHiVal);
        const meanVisible = row.mean >= domLo && row.mean <= domHi;
        const meanX = meanVisible ? xScale(row.mean) : undefined;
        const edgeLeftPx = xScale(domLo);
        const edgeRightPx = xScale(domHi);

        if (barLeftPx === undefined || barRightPx === undefined) {
          return null;
        }

        const tone = getRowTone(row, mode);
        const opacityScale = tone.mutedRow && mode === 'phase3' ? 0.55 : 1;

        const fullyOutLeft = clippedLeft && primaryInterval[1] < domLo;
        const fullyOutRight = clippedRight && primaryInterval[0] > domHi;

        const thickLeft = Math.min(barLeftPx, barRightPx);
        const thickWidth =
          fullyOutLeft || fullyOutRight ? 0 : Math.max(Math.abs(barRightPx - barLeftPx), 2);
        const thinLeft =
          thinLoPx !== undefined && thinHiPx !== undefined ? Math.min(thinLoPx, thinHiPx) : 0;
        const thinRight =
          thinLoPx !== undefined && thinHiPx !== undefined ? Math.max(thinLoPx, thinHiPx) : 0;

        const highlightFill = row.isPrimary
          ? mode === 'phase3'
            ? 'var(--status-ok)'
            : 'var(--status-warn)'
          : 'transparent';

        return (
          <g
            key={row.id}
            data-testid={`forest-mark-${row.isPrimary ? 'primary' : 'secondary'}`}
            data-clipped={clippedLeft || clippedRight ? 'true' : 'false'}
            opacity={opacityScale}
          >
            {row.isPrimary ? (
              <rect
                x={plotArea.x}
                y={cy - 15}
                width={plotArea.width}
                height={30}
                rx={4}
                fill={highlightFill}
                fillOpacity={0.11}
              />
            ) : null}

            {!fullyOutLeft && !fullyOutRight ? (
              <>
                <rect
                  x={thickLeft}
                  y={cy - 4}
                  width={thickWidth}
                  height={8}
                  rx={4}
                  fill={tone.fill}
                  fillOpacity={row.isPrimary ? 0.38 : 0.32}
                />

                {thinLoPx !== undefined && thinHiPx !== undefined ? (
                  <>
                    <line
                      x1={thinLeft}
                      y1={cy}
                      x2={thinRight}
                      y2={cy}
                      stroke={tone.stroke}
                      strokeOpacity={0.95}
                      strokeWidth={2}
                    />
                    <line
                      x1={thinLeft}
                      y1={cy - 5}
                      x2={thinLeft}
                      y2={cy + 5}
                      stroke={tone.stroke}
                      strokeOpacity={0.95}
                      strokeWidth={1.75}
                    />
                    <line
                      x1={thinRight}
                      y1={cy - 5}
                      x2={thinRight}
                      y2={cy + 5}
                      stroke={tone.stroke}
                      strokeOpacity={0.95}
                      strokeWidth={1.75}
                    />
                  </>
                ) : null}
              </>
            ) : null}

            {/* Edge clipping arrows when CI exceeds plot_domain */}
            {clippedLeft && edgeLeftPx !== undefined ? (
              <g data-testid="forest-clip-left">
                <line
                  x1={edgeLeftPx + 2}
                  y1={cy}
                  x2={edgeLeftPx + 18}
                  y2={cy}
                  stroke={tone.stroke}
                  strokeWidth={2}
                />
                <polygon
                  points={`${edgeLeftPx},${cy} ${edgeLeftPx + 7},${cy - 4.5} ${edgeLeftPx + 7},${cy + 4.5}`}
                  fill={tone.fill}
                />
              </g>
            ) : null}

            {clippedRight && edgeRightPx !== undefined ? (
              <g data-testid="forest-clip-right">
                <line
                  x1={edgeRightPx - 18}
                  y1={cy}
                  x2={edgeRightPx - 2}
                  y2={cy}
                  stroke={tone.stroke}
                  strokeWidth={2}
                />
                <polygon
                  points={`${edgeRightPx},${cy} ${edgeRightPx - 7},${cy - 4.5} ${edgeRightPx - 7},${cy + 4.5}`}
                  fill={tone.fill}
                />
              </g>
            ) : null}

            {/* Mean dot */}
            {meanX !== undefined ? (
              <circle
                cx={meanX}
                cy={cy}
                r={row.isPrimary ? 5.25 : 4.25}
                fill={tone.dotFill}
                stroke="var(--card)"
                strokeWidth={1.75}
              />
            ) : null}
          </g>
        );
      })}
    </g>
  );
}

interface CustomTickProps {
  x?: string | number;
  y?: string | number;
  payload?: { value?: string };
  rowById: Map<string, ForestPlotRow>;
  mode: 'phase2' | 'phase3';
}

function LeftContrastTick({ x = 0, y = 0, payload, rowById, mode }: CustomTickProps) {
  const row = payload?.value ? rowById.get(payload.value) : undefined;
  if (!row) {
    return null;
  }
  const tone = getRowTone(row, mode);
  const muted = mode === 'phase3' && tone.mutedRow;

  return (
    <g transform={`translate(${Number(x)},${Number(y)})`}>
      <text
        x={-8}
        y={0}
        dy={4}
        textAnchor="end"
        fill={
          row.isPrimary
            ? 'var(--foreground)'
            : muted
              ? 'var(--muted-foreground)'
              : 'var(--foreground)'
        }
        opacity={muted ? 0.68 : 1}
        fontSize={12}
        fontWeight={row.isPrimary ? 600 : 500}
        className="font-mono"
      >
        {row.displayName}
        {row.isPrimary ? ' (primary)' : ''}
      </text>
    </g>
  );
}

function RightStatsTick({ x = 0, y = 0, payload, rowById, mode }: CustomTickProps) {
  const row = payload?.value ? rowById.get(payload.value) : undefined;
  if (!row) {
    return null;
  }
  const tone = getRowTone(row, mode);
  const muted = mode === 'phase3' && tone.mutedRow;
  const ci = mode === 'phase3' ? row.governingCi : row.ci_seed_cluster;
  const pHolmText =
    row.p_holm !== undefined ? `p_holm=${formatProbability(row.p_holm)}` : 'primary';

  return (
    <g transform={`translate(${Number(x)},${Number(y)})`}>
      <text
        x={10}
        y={0}
        dy={4}
        textAnchor="start"
        fill={
          row.isPrimary
            ? 'var(--foreground)'
            : muted
              ? 'var(--muted-foreground)'
              : 'var(--foreground)'
        }
        opacity={muted ? 0.68 : 1}
        fontSize={11.5}
        fontWeight={row.isPrimary ? 600 : 400}
        className="font-mono tabular-num"
      >
        {`${formatSignedPnl(row.mean).padStart(6, ' ')}  ${formatIntervalBrackets(ci)}  ${pHolmText}`}
      </text>
    </g>
  );
}

interface ForestTooltipProps {
  active?: boolean;
  payload?: Array<{ payload?: ForestPlotRow }>;
  units: string;
  mode: 'phase2' | 'phase3';
}

function ForestTooltipContent({ active, payload, units, mode }: ForestTooltipProps) {
  const row = payload?.[0]?.payload;
  if (!active || !row) {
    return null;
  }
  const tone = getRowTone(row, mode);
  return (
    <div className="min-w-68 space-y-2 rounded-lg border bg-popover p-3 text-xs text-popover-foreground shadow-lg">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="font-mono font-semibold">{row.displayName}</div>
          <div className="text-[11px] text-muted-foreground">{row.label}</div>
        </div>
        <Badge variant="outline" className={tone.badgeClass}>
          {tone.icon}
          <span>{tone.badgeText}</span>
        </Badge>
      </div>
      <div className="grid grid-cols-2 gap-x-4 gap-y-1 font-mono text-[11px] tabular-num">
        <span className="text-muted-foreground">Mean diff ({units})</span>
        <span className="text-right font-semibold">{formatSignedPnl(row.mean)}</span>

        {mode === 'phase3' ? (
          <>
            <span className="text-muted-foreground">Governing 95% CI</span>
            <span className="text-right font-semibold">
              {formatIntervalBrackets(row.governingCi)}
            </span>
          </>
        ) : null}

        <span className="text-muted-foreground">Seed-cluster 95% CI</span>
        <span className="text-right">{formatIntervalBrackets(row.ci_seed_cluster)}</span>

        <span className="text-muted-foreground">Regime-stratified CI</span>
        <span className="text-right">{formatIntervalBrackets(row.ci_regime_stratified)}</span>

        <span className="text-muted-foreground">p (seed cluster)</span>
        <span className="text-right">{formatProbability(row.p_seed_cluster)}</span>

        <span className="text-muted-foreground">p (Holm-adjusted)</span>
        <span className="text-right">
          {row.p_holm !== undefined ? formatProbability(row.p_holm) : 'Primary (unadjusted)'}
        </span>

        <span className="text-muted-foreground">Win fraction</span>
        <span className="text-right">{formatPercent(row.win_frac)}</span>

        <span className="text-muted-foreground">Paired sample</span>
        <span className="text-right">
          {formatInteger(row.n)} ep / {formatInteger(row.clusters)} clusters
        </span>
      </div>
    </div>
  );
}

export function ForestPlot({
  primary,
  secondary,
  units,
  note,
  mode = 'phase2',
  plotDomain,
}: ForestPlotProps) {
  const rows: ForestPlotRow[] = React.useMemo(() => {
    const all: Array<{ row: ContrastRow; isPrimary: boolean }> = [
      { row: primary, isPrimary: true },
      ...secondary.map((row) => ({ row, isPrimary: false })),
    ];
    return all.map(({ row, isPrimary }, index) => {
      const governingCi: [number, number] = row.ci ?? row.ci_seed_cluster;
      const lo = plotDomain
        ? plotDomain[0]
        : Math.min(governingCi[0], row.ci_regime_stratified[0], row.mean);
      const hi = plotDomain
        ? plotDomain[1]
        : Math.max(governingCi[1], row.ci_regime_stratified[1], row.mean);
      return {
        ...row,
        id: `${index}:${row.a}-${row.b}`,
        isPrimary,
        displayName: `${row.a} \u2212 ${row.b}`,
        governingCi,
        span: [lo, hi],
      };
    });
  }, [primary, secondary, plotDomain]);

  const rowById = React.useMemo(() => new Map(rows.map((r) => [r.id, r])), [rows]);
  const xScaleSpec = React.useMemo(() => {
    if (plotDomain) {
      const nice = niceLinearTicks(plotDomain[0], plotDomain[1], {
        includeZero: true,
        maxTicks: 10,
      });
      return { domain: plotDomain, ticks: nice.ticks };
    }
    let minVal = 0;
    let maxVal = 0;
    for (const r of rows) {
      minVal = Math.min(minVal, r.governingCi[0], r.ci_regime_stratified[0], r.mean);
      maxVal = Math.max(maxVal, r.governingCi[1], r.ci_regime_stratified[1], r.mean);
    }
    return niceLinearTicks(minVal, maxVal, { includeZero: true });
  }, [plotDomain, rows]);
  const shortUnits = units.split(' ')[0] || units;
  const chartHeight = Math.max(rows.length * 36 + 56, 340);

  return (
    <Tabs defaultValue="chart" className="gap-0">
      <Card data-testid="forest-plot-card">
        <CardHeader className="border-b">
          <CardTitle>Paired policy contrasts</CardTitle>
          <CardDescription>
            {mode === 'phase3'
              ? `Governing 95% intervals in ${shortUnits} (axis clipped to [${plotDomain?.[0] ?? ''}, ${plotDomain?.[1] ?? ''}], out-of-range bandit contrasts marked with arrows; ${formatInteger(primary.n)} paired episodes across ${formatInteger(primary.clusters)} test seeds).`
              : `Seed-clustered and regime-stratified 95% intervals in ${shortUnits} (${formatInteger(primary.n)} paired episodes across ${formatInteger(primary.clusters)} test seeds).`}
          </CardDescription>
          <CardAction>
            <TabsList>
              <TabsTrigger value="chart" data-testid="forest-tab-chart">
                <BarChart2 className="size-3.5" />
                <span>Chart</span>
              </TabsTrigger>
              <TabsTrigger value="table" data-testid="forest-tab-table">
                <Table2 className="size-3.5" />
                <span>Table</span>
              </TabsTrigger>
            </TabsList>
          </CardAction>
        </CardHeader>

        <CardContent className="pt-4">
          <TabsContent value="chart" className="space-y-3">
            <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted-foreground">
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block size-2.5 rounded-full bg-foreground" />
                Mean paired diff
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-2.5 w-5 rounded-full bg-foreground/30" />
                {mode === 'phase3'
                  ? 'Governing 95% CI (thick band)'
                  : '95% seed-cluster CI (thick band)'}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-0.5 w-5 bg-foreground/85" />
                95% regime-stratified CI (line + caps)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-3.5 w-px border-l border-dashed border-foreground/60" />
                Zero line (no difference)
              </span>
              {mode === 'phase3' ? (
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block h-2.5 w-5 rounded-full bg-muted-foreground/45" />
                  Greyed = inconclusive or does not survive Holm adjustment
                </span>
              ) : null}
            </div>

            <div className="w-full overflow-x-auto">
              <div style={{ minWidth: 780 }}>
                <ChartContainer
                  config={chartConfig}
                  className="aspect-auto w-full"
                  style={{ height: chartHeight }}
                  initialDimension={{ width: 960, height: chartHeight }}
                >
                  <ComposedChart
                    data={rows}
                    layout="vertical"
                    margin={{ top: 10, right: 20, left: 12, bottom: 28 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" vertical={true} horizontal={true} />
                    <XAxis
                      type="number"
                      domain={xScaleSpec.domain}
                      ticks={xScaleSpec.ticks}
                      allowDataOverflow={Boolean(plotDomain)}
                      padding={{ left: 16, right: 16 }}
                      tickLine={false}
                      axisLine={true}
                      label={{
                        value: `Mean paired P&L difference (${shortUnits})`,
                        position: 'bottom',
                        offset: 12,
                        fontSize: 12,
                        fill: 'var(--muted-foreground)',
                      }}
                    />
                    <YAxis
                      yAxisId="row"
                      type="category"
                      dataKey="id"
                      width={195}
                      tickLine={false}
                      axisLine={false}
                      tick={(tickProps) => (
                        <LeftContrastTick {...tickProps} rowById={rowById} mode={mode} />
                      )}
                    />
                    <YAxis
                      yAxisId="stats"
                      type="category"
                      dataKey="id"
                      orientation="right"
                      width={275}
                      tickLine={false}
                      axisLine={false}
                      tick={(tickProps) => (
                        <RightStatsTick {...tickProps} rowById={rowById} mode={mode} />
                      )}
                    />
                    <ReferenceLine
                      yAxisId="row"
                      x={0}
                      ifOverflow="extendDomain"
                      stroke="var(--foreground)"
                      strokeOpacity={0.6}
                      strokeDasharray="4 4"
                    />
                    <Tooltip
                      cursor={{ fill: 'var(--muted)', fillOpacity: 0.45 }}
                      content={<ForestTooltipContent units={shortUnits} mode={mode} />}
                    />
                    <Bar
                      yAxisId="row"
                      dataKey="span"
                      fill="transparent"
                      stroke="none"
                      isAnimationActive={false}
                      legendType="none"
                    />
                    <Bar
                      yAxisId="stats"
                      dataKey="span"
                      fill="transparent"
                      barSize={0}
                      tooltipType="none"
                      isAnimationActive={false}
                    />
                    <Customized
                      component={
                        <ForestMarksLayer rowById={rowById} mode={mode} plotDomain={plotDomain} />
                      }
                    />
                  </ComposedChart>
                </ChartContainer>
              </div>
            </div>
          </TabsContent>

          <TabsContent value="table" data-testid="forest-table-panel">
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Contrast</TableHead>
                    <TableHead>Reading</TableHead>
                    <TableHead className="text-right">Mean ({shortUnits})</TableHead>
                    <TableHead className="text-right">
                      {mode === 'phase3' ? 'Governing 95% CI' : '95% seed-cluster CI'}
                    </TableHead>
                    <TableHead className="text-right">95% regime-stratified CI</TableHead>
                    <TableHead className="text-right">p (seed cluster)</TableHead>
                    <TableHead className="text-right">p (Holm)</TableHead>
                    <TableHead className="text-right">Win frac</TableHead>
                    <TableHead className="text-right">Sample</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody className="font-mono text-xs tabular-num">
                  {rows.map((row) => {
                    const tone = getRowTone(row, mode);
                    const ci = mode === 'phase3' ? row.governingCi : row.ci_seed_cluster;
                    return (
                      <TableRow
                        key={row.id}
                        className={
                          row.isPrimary
                            ? mode === 'phase3'
                              ? 'bg-status-ok-bg/45'
                              : 'bg-status-warn-bg/60'
                            : tone.mutedRow && mode === 'phase3'
                              ? 'text-muted-foreground opacity-75'
                              : undefined
                        }
                      >
                        <TableCell>
                          <div className="font-semibold text-foreground">{row.displayName}</div>
                          <div className="font-sans text-[11px] text-muted-foreground">
                            {row.label}
                          </div>
                        </TableCell>
                        <TableCell className="font-sans">
                          <Badge variant="outline" className={tone.badgeClass}>
                            {tone.icon}
                            <span>{tone.badgeText}</span>
                          </Badge>
                        </TableCell>
                        <TableCell className="text-right font-semibold">
                          {formatSignedPnl(row.mean)}
                        </TableCell>
                        <TableCell className="text-right">{formatIntervalBrackets(ci)}</TableCell>
                        <TableCell className="text-right">
                          {formatIntervalBrackets(row.ci_regime_stratified)}
                        </TableCell>
                        <TableCell className="text-right">
                          {formatProbability(row.p_seed_cluster)}
                        </TableCell>
                        <TableCell className="text-right">
                          {row.p_holm !== undefined ? formatProbability(row.p_holm) : '—'}
                        </TableCell>
                        <TableCell className="text-right">{formatPercent(row.win_frac)}</TableCell>
                        <TableCell className="text-right text-muted-foreground">
                          {formatInteger(row.n)} / {formatInteger(row.clusters)}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          </TabsContent>
        </CardContent>

        <CardFooter className="text-xs leading-relaxed text-muted-foreground">{note}</CardFooter>
      </Card>
    </Tabs>
  );
}
