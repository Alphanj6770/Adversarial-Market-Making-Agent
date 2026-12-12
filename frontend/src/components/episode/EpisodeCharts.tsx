import * as React from 'react';
import {
  CartesianGrid,
  ComposedChart,
  Customized,
  Line,
  ReferenceArea,
  ReferenceLine,
  Tooltip,
  usePlotArea,
  useXAxisScale,
  useYAxisScale,
  XAxis,
  YAxis,
} from 'recharts';
import { BarChart2, Eye, EyeOff, Table2 } from 'lucide-react';
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { ChartContainer, type ChartConfig } from '@/components/ui/chart';
import { Switch } from '@/components/ui/switch';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { BEHAVIOUR_GROUPS, getBehaviourColor } from '@/data/behaviour-groups';
import {
  formatFixed,
  formatInteger,
  formatPnl,
  formatSignedPnl,
  niceLinearTicks,
} from '@/data/format';
import type { Phase2EpisodeBundle, Phase3EpisodeBundle } from '@/data/loaders';
import { getPolicyColor } from '@/data/policy-theme';
import type {
  EpisodeBehaviourSegment,
  EpisodeDecision,
  EpisodeFill,
  EpisodeQuote,
} from '@/data/schemas';

export type AnyEpisodeBundle = Phase2EpisodeBundle | Phase3EpisodeBundle;

interface EpisodeChartsProps {
  bundle: AnyEpisodeBundle;
  compareBundle?: AnyEpisodeBundle | null;
  overlayCompare: boolean;
  behaviourLabels: Record<string, string>;
  decisionIndex: number;
  selectedFillId: number | null;
  onSelectDecision: (idx: number) => void;
  onSelectFill: (fillId: number) => void;
}

const chartConfig: ChartConfig = {
  mid: { label: 'Mid price' },
  q: { label: 'Inventory' },
  equity: { label: 'Marked wealth' },
};

function QuotesOverlayLayer({ quotes }: { quotes: EpisodeQuote[] }) {
  const xScale = useXAxisScale();
  const yScale = useYAxisScale();
  if (!xScale || !yScale) {
    return null;
  }

  return (
    <g data-testid="episode-quotes-layer">
      {quotes.map((q) => {
        const x1 = xScale(q.t0);
        const x2 = xScale(q.t1);
        const y = yScale(q.price);
        if (x1 === undefined || x2 === undefined || y === undefined) {
          return null;
        }
        const stroke = q.side === 1 ? 'var(--bid)' : 'var(--ask)';
        const isCancelled = q.outcome === 'cancelled';
        return (
          <line
            key={q.cid}
            x1={x1}
            y1={y}
            x2={Math.max(x2, x1 + 2)}
            y2={y}
            stroke={stroke}
            strokeWidth={q.outcome === 'filled' ? 2.4 : 1.5}
            strokeOpacity={isCancelled ? 0.48 : 0.9}
            strokeDasharray={q.outcome === 'open' ? '3 2' : undefined}
          />
        );
      })}
    </g>
  );
}

function HiddenFundamentalLayer({ t, F }: { t: number[]; F: number[] }) {
  const xScale = useXAxisScale();
  const yScale = useYAxisScale();
  if (!xScale || !yScale || t.length === 0) {
    return null;
  }

  const points: string[] = [];
  for (let i = 0; i < t.length; i++) {
    const px = xScale(t[i]);
    const py = yScale(F[i]);
    if (px !== undefined && py !== undefined) {
      points.push(`${px.toFixed(1)},${py.toFixed(1)}`);
    }
  }
  if (points.length === 0) {
    return null;
  }

  return (
    <g data-testid="episode-hidden-fundamental-layer">
      <polyline
        fill="none"
        stroke="var(--status-warn)"
        strokeWidth={1.75}
        strokeDasharray="4 3"
        points={points.join(' ')}
      />
    </g>
  );
}

function FillsOverlayLayer({
  fills,
  selectedFillId,
  onSelectFill,
}: {
  fills: EpisodeFill[];
  selectedFillId: number | null;
  onSelectFill: (id: number) => void;
}) {
  const xScale = useXAxisScale();
  const yScale = useYAxisScale();
  if (!xScale || !yScale) {
    return null;
  }

  return (
    <g data-testid="episode-fills-layer">
      {fills.map((fill) => {
        const cx = xScale(fill.t);
        const cy = yScale(fill.price);
        if (cx === undefined || cy === undefined) {
          return null;
        }
        const isBuy = fill.side === 1;
        const color = isBuy ? 'var(--bid)' : 'var(--ask)';
        const isSelected = fill.id === selectedFillId;
        const size = isSelected ? 6 : 4.5;
        const points = isBuy
          ? `${cx},${cy - size} ${cx - size},${cy + size * 0.8} ${cx + size},${cy + size * 0.8}`
          : `${cx},${cy + size} ${cx - size},${cy - size * 0.8} ${cx + size},${cy - size * 0.8}`;

        return (
          <g
            key={fill.id}
            role="button"
            tabIndex={0}
            aria-label={`Fill ${fill.id}: ${isBuy ? 'Buy' : 'Sell'} ${fill.qty} at ${fill.price}`}
            className="cursor-pointer focus:outline-none"
            data-testid={`fill-marker-${fill.id}`}
            onClick={(e) => {
              e.stopPropagation();
              onSelectFill(fill.id);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onSelectFill(fill.id);
              }
            }}
          >
            {isSelected ? (
              <circle cx={cx} cy={cy} r={9} fill="none" stroke={color} strokeWidth={2} />
            ) : null}
            <polygon points={points} fill={color} stroke="var(--card)" strokeWidth={1.1} />
          </g>
        );
      })}
    </g>
  );
}

function BehaviourStripLayer({
  segments,
  behaviourLabels,
  onSelectTime,
}: {
  segments: EpisodeBehaviourSegment[];
  behaviourLabels: Record<string, string>;
  onSelectTime: (tSec: number) => void;
}) {
  const xScale = useXAxisScale();
  const plotArea = usePlotArea();
  if (!xScale || !plotArea) {
    return null;
  }

  return (
    <g data-testid="episode-behaviour-strip-layer">
      {segments.map((seg, i) => {
        const x0 = xScale(seg.t0);
        const x1 = xScale(seg.t1);
        if (x0 === undefined || x1 === undefined) {
          return null;
        }
        const width = Math.max(x1 - x0, 1);
        const isOverride = seg.overridesIncumbent === true;
        const isSameAsS4 = seg.overridesIncumbent === false && seg.action !== null;
        const isUnasked = seg.action === null;
        const fill = isOverride
          ? getBehaviourColor(seg.action)
          : isSameAsS4
            ? 'var(--incumbent)'
            : 'transparent';
        const opacity = isOverride ? 0.92 : isSameAsS4 ? 0.34 : 0;
        const label = isOverride
          ? (behaviourLabels[seg.action ?? ''] ?? seg.action ?? 'Override')
          : isSameAsS4
            ? 'Same quote as S4'
            : 'Not asked / gated';

        return (
          <g
            key={`${seg.t0}-${i}`}
            className="cursor-pointer"
            data-testid={
              isOverride
                ? 'behaviour-segment-override'
                : isSameAsS4
                  ? 'behaviour-segment-same'
                  : 'behaviour-segment-unasked'
            }
            onClick={(e) => {
              e.stopPropagation();
              onSelectTime((seg.t0 + seg.t1) / 2);
            }}
          >
            <title>
              {`${formatFixed(seg.t0, 2)}s – ${formatFixed(seg.t1, 2)}s · ${label}${isOverride ? ' (Override)' : ''}`}
            </title>
            {!isUnasked ? (
              <rect
                x={x0}
                y={plotArea.y + 4}
                width={width}
                height={Math.max(plotArea.height - 8, 12)}
                fill={fill}
                fillOpacity={opacity}
              />
            ) : (
              <rect
                x={x0}
                y={plotArea.y + 4}
                width={width}
                height={Math.max(plotArea.height - 8, 12)}
                fill="transparent"
              />
            )}
            {isOverride ? (
              <rect x={x0} y={plotArea.y + 1} width={width} height={3} fill={fill} />
            ) : null}
          </g>
        );
      })}
    </g>
  );
}

interface ChartPointRow {
  t_s: number;
  mid: number | null;
  q: number;
  compareQ?: number;
}

interface WealthPointRow {
  t: number;
  equity: number | null;
  compareEquity?: number | null;
}

export function EpisodeCharts({
  bundle,
  compareBundle,
  overlayCompare,
  behaviourLabels,
  decisionIndex,
  selectedFillId,
  onSelectDecision,
  onSelectFill,
}: EpisodeChartsProps) {
  const [revealFundamental, setRevealFundamental] = React.useState(false);

  const { episode, series, fills, quotes, decisions } = bundle;
  const behaviour = 'behaviour' in bundle ? bundle.behaviour : null;
  const activeDecision = decisions[decisionIndex] ?? decisions[0];
  const cursorTime = activeDecision?.t_s ?? 0;

  const decisionRows: ChartPointRow[] = React.useMemo(() => {
    const compareDecisions = overlayCompare ? compareBundle?.decisions : undefined;
    return decisions.map((d, idx) => ({
      t_s: d.t_s,
      mid: d.mid ?? null,
      q: d.q,
      compareQ: compareDecisions?.[idx]?.q,
    }));
  }, [decisions, compareBundle, overlayCompare]);

  const wealthRows: WealthPointRow[] = React.useMemo(() => {
    const compareSeries = overlayCompare ? compareBundle?.series : undefined;
    return series.t.map((tVal, idx) => ({
      t: tVal,
      equity: series.equity[idx] ?? null,
      compareEquity: compareSeries?.equity[idx] ?? undefined,
    }));
  }, [series, compareBundle, overlayCompare]);

  const priceScale = React.useMemo(() => {
    let minP = Infinity;
    let maxP = -Infinity;
    for (const d of decisions) {
      if (d.mid !== null && d.mid !== undefined) {
        minP = Math.min(minP, d.mid);
        maxP = Math.max(maxP, d.mid);
      }
    }
    for (const q of quotes.quotes) {
      minP = Math.min(minP, q.price);
      maxP = Math.max(maxP, q.price);
    }
    for (const f of fills.fills) {
      minP = Math.min(minP, f.price);
      maxP = Math.max(maxP, f.price);
    }
    if (revealFundamental) {
      for (const fVal of episode.hiddenFundamental.F) {
        minP = Math.min(minP, fVal);
        maxP = Math.max(maxP, fVal);
      }
    }
    if (!Number.isFinite(minP) || !Number.isFinite(maxP)) {
      return niceLinearTicks(995, 1005);
    }
    return niceLinearTicks(minP - 1, maxP + 1);
  }, [decisions, quotes.quotes, fills.fills, revealFundamental, episode.hiddenFundamental.F]);

  const wealthScale = React.useMemo(() => {
    let minE = 0;
    let maxE = 0;
    for (const w of wealthRows) {
      if (w.equity !== null && Number.isFinite(w.equity)) {
        minE = Math.min(minE, w.equity);
        maxE = Math.max(maxE, w.equity);
      }
      if (
        w.compareEquity !== undefined &&
        w.compareEquity !== null &&
        Number.isFinite(w.compareEquity)
      ) {
        minE = Math.min(minE, w.compareEquity);
        maxE = Math.max(maxE, w.compareEquity);
      }
    }
    return niceLinearTicks(minE, maxE, { includeZero: true });
  }, [wealthRows]);

  const timeScale = React.useMemo(
    () => niceLinearTicks(0, episode.durationSec, { includeZero: true }),
    [episode.durationSec],
  );

  const policyColor = getPolicyColor(episode.policy);
  const comparePolicyColor = compareBundle
    ? getPolicyColor(compareBundle.episode.policy)
    : 'var(--incumbent)';
  const cursorStrokeColor = behaviour ? 'var(--learned)' : 'var(--foreground)';

  const handleSelectTime = React.useCallback(
    (tSec: number) => {
      if (decisions.length === 0) {
        return;
      }
      let bestIdx = 0;
      let bestDist = Infinity;
      for (let i = 0; i < decisions.length; i++) {
        const dist = Math.abs(decisions[i].t_s - tSec);
        if (dist < bestDist) {
          bestDist = dist;
          bestIdx = i;
        }
      }
      onSelectDecision(bestIdx);
    },
    [decisions, onSelectDecision],
  );

  const handleChartClick = React.useCallback(
    (state: unknown) => {
      const activeLabel = (state as { activeLabel?: unknown } | undefined)?.activeLabel;
      if (typeof activeLabel === 'number' && Number.isFinite(activeLabel)) {
        handleSelectTime(activeLabel);
      }
    },
    [handleSelectTime],
  );

  const invBound = episode.Q + 1;
  const chartMargin = { top: 8, right: 16, left: 4, bottom: 4 };

  const activeSegment = React.useMemo(() => {
    if (!activeDecision || !behaviour) {
      return null;
    }
    return (
      behaviour.segments.find((s) => activeDecision.t_s >= s.t0 && activeDecision.t_s < s.t1) ??
      null
    );
  }, [behaviour, activeDecision]);

  return (
    <Tabs defaultValue="charts" className="gap-0">
      <Card data-testid="episode-charts-card">
        <CardHeader className="border-b">
          <div>
            <CardTitle>Synchronized timeline</CardTitle>
            <CardDescription>
              Price, resting quotes (<span className="font-medium text-bid">bid teal</span> /{' '}
              <span className="font-medium text-ask">ask violet</span>), fills,{' '}
              {behaviour ? 'behaviour strip, ' : ''}inventory limit (&plusmn;
              {formatInteger(episode.Q)} lots), and marked wealth across{' '}
              {formatInteger(episode.durationSec)} s.
            </CardDescription>
          </div>
          <CardAction>
            <TabsList>
              <TabsTrigger value="charts" data-testid="episode-tab-charts">
                <BarChart2 className="size-3.5" />
                <span>Charts</span>
              </TabsTrigger>
              <TabsTrigger value="table" data-testid="episode-tab-table">
                <Table2 className="size-3.5" />
                <span>Table</span>
              </TabsTrigger>
            </TabsList>
          </CardAction>
        </CardHeader>

        <CardContent className="pt-4">
          <TabsContent value="charts" className="space-y-3">
            {/* 1. Price, quotes & fills */}
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-medium text-foreground">
                    Price, resting quotes &amp; fills (ticks)
                  </span>
                  <span className="inline-flex items-center gap-1 text-[11px] text-bid">
                    ▲ Buy / bid
                  </span>
                  <span className="inline-flex items-center gap-1 text-[11px] text-ask">
                    ▼ Sell / ask
                  </span>
                  {revealFundamental ? (
                    <span className="inline-flex items-center gap-1 text-[11px] text-status-warn">
                      ┈ Hidden F
                    </span>
                  ) : null}
                </div>
                <label className="flex cursor-pointer items-center gap-2 text-[11px] text-muted-foreground select-none">
                  <Switch
                    checked={revealFundamental}
                    onCheckedChange={setRevealFundamental}
                    data-testid="toggle-hidden-fundamental"
                  />
                  {revealFundamental ? (
                    <Eye className="size-3.5 text-status-warn" />
                  ) : (
                    <EyeOff className="size-3.5" />
                  )}
                  <span>Reveal hidden fundamental F (simulator-only)</span>
                </label>
              </div>

              <ChartContainer
                config={chartConfig}
                className="aspect-auto h-56 w-full"
                initialDimension={{ width: 760, height: 224 }}
              >
                <ComposedChart
                  data={decisionRows}
                  syncId="ep-sync"
                  margin={chartMargin}
                  onClick={handleChartClick}
                >
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis
                    type="number"
                    dataKey="t_s"
                    domain={[0, episode.durationSec]}
                    ticks={timeScale.ticks}
                    hide
                  />
                  <YAxis
                    width={54}
                    domain={priceScale.domain}
                    ticks={priceScale.ticks}
                    tickFormatter={(v) => String(v)}
                  />
                  <Tooltip
                    formatter={(val, name) => [
                      typeof val === 'number' ? formatFixed(val, 1) : '—',
                      name === 'mid' ? 'Mid (ticks)' : String(name),
                    ]}
                    labelFormatter={(lbl) => `t = ${formatFixed(Number(lbl), 2)} s`}
                  />
                  <Line
                    type="stepAfter"
                    dataKey="mid"
                    stroke="var(--foreground)"
                    strokeOpacity={0.75}
                    strokeWidth={1.5}
                    dot={false}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                  <ReferenceLine
                    x={cursorTime}
                    stroke={cursorStrokeColor}
                    strokeWidth={1.5}
                    strokeDasharray="3 3"
                  />
                  <Customized component={<QuotesOverlayLayer quotes={quotes.quotes} />} />
                  {revealFundamental ? (
                    <Customized
                      component={
                        <HiddenFundamentalLayer
                          t={episode.hiddenFundamental.t}
                          F={episode.hiddenFundamental.F}
                        />
                      }
                    />
                  ) : null}
                  <Customized
                    component={
                      <FillsOverlayLayer
                        fills={fills.fills}
                        selectedFillId={selectedFillId}
                        onSelectFill={onSelectFill}
                      />
                    }
                  />
                </ComposedChart>
              </ChartContainer>
            </div>

            {/* 2. Behaviour strip for S5H (or S4 null track; omitted for Phase 2) */}
            {behaviour ? (
              <div className="space-y-1" data-testid="episode-behaviour-strip">
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
                  <span className="font-medium text-foreground">
                    Behaviour strip ({episode.policy})
                  </span>
                  <div className="flex flex-wrap items-center gap-2.5">
                    {activeSegment ? (
                      <span className="font-mono text-foreground">
                        {activeSegment.overridesIncumbent === true && activeSegment.action
                          ? `${behaviourLabels[activeSegment.action] ?? activeSegment.action} · OVERRIDE`
                          : activeSegment.overridesIncumbent === false &&
                              activeSegment.action !== null
                            ? 'Same quote as S4'
                            : 'Not asked / gated'}
                      </span>
                    ) : null}
                    <span className="hidden sm:inline">
                      Behaviour colour = overrides S4 · Grey = same quote as S4 · Empty = not asked
                    </span>
                  </div>
                </div>

                <ChartContainer
                  config={chartConfig}
                  className="aspect-auto h-10 w-full"
                  initialDimension={{ width: 760, height: 40 }}
                >
                  <ComposedChart
                    data={decisionRows}
                    syncId="ep-sync"
                    margin={{ top: 0, right: 16, left: 4, bottom: 0 }}
                    onClick={handleChartClick}
                  >
                    <XAxis
                      type="number"
                      dataKey="t_s"
                      domain={[0, episode.durationSec]}
                      ticks={timeScale.ticks}
                      hide
                    />
                    <YAxis width={54} domain={[0, 1]} hide />
                    <ReferenceLine x={cursorTime} stroke={cursorStrokeColor} strokeWidth={1.5} />
                    <Customized
                      component={
                        <BehaviourStripLayer
                          segments={behaviour.segments}
                          behaviourLabels={behaviourLabels}
                          onSelectTime={handleSelectTime}
                        />
                      }
                    />
                  </ComposedChart>
                </ChartContainer>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-muted-foreground">
                  <span className="inline-flex items-center gap-1.5">
                    <span
                      className="inline-block size-2.5 rounded-xs opacity-50"
                      style={{ backgroundColor: 'var(--incumbent)' }}
                    />
                    Same quote as S4
                  </span>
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
              </div>
            ) : null}

            {/* 3. Inventory chart with +-Q limit band */}
            <div className="space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                <span className="font-medium text-foreground">
                  Inventory q (lots, limit &plusmn;{formatInteger(episode.Q)})
                </span>
                {overlayCompare && compareBundle ? (
                  <span className="font-mono text-[11px]">
                    <span style={{ color: policyColor }}>― {episode.policy}</span> ·{' '}
                    <span style={{ color: comparePolicyColor }}>
                      ┄ {compareBundle.episode.policy}
                    </span>
                  </span>
                ) : null}
              </div>

              <ChartContainer
                config={chartConfig}
                className="aspect-auto h-36 w-full"
                initialDimension={{ width: 760, height: 144 }}
              >
                <ComposedChart
                  data={decisionRows}
                  syncId="ep-sync"
                  margin={chartMargin}
                  onClick={handleChartClick}
                >
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis
                    type="number"
                    dataKey="t_s"
                    domain={[0, episode.durationSec]}
                    ticks={timeScale.ticks}
                    hide
                  />
                  <YAxis
                    width={54}
                    domain={[-invBound, invBound]}
                    ticks={[-episode.Q, -episode.Q / 2, 0, episode.Q / 2, episode.Q]}
                  />
                  <ReferenceArea
                    y1={-episode.Q}
                    y2={episode.Q}
                    fill="var(--muted)"
                    fillOpacity={0.28}
                  />
                  <ReferenceLine y={episode.Q} stroke="var(--status-bad)" strokeDasharray="3 3" />
                  <ReferenceLine y={-episode.Q} stroke="var(--status-bad)" strokeDasharray="3 3" />
                  <ReferenceLine y={0} stroke="var(--border)" />
                  <Tooltip
                    formatter={(val, name) => [
                      typeof val === 'number' ? `${val} lots` : '—',
                      name === 'q' ? episode.policy : (compareBundle?.episode.policy ?? 'compare'),
                    ]}
                    labelFormatter={(lbl) => `t = ${formatFixed(Number(lbl), 2)} s`}
                  />
                  {overlayCompare && compareBundle ? (
                    <Line
                      type="stepAfter"
                      dataKey="compareQ"
                      stroke={comparePolicyColor}
                      strokeWidth={1.5}
                      strokeDasharray="4 3"
                      dot={false}
                      isAnimationActive={false}
                    />
                  ) : null}
                  <Line
                    type="stepAfter"
                    dataKey="q"
                    stroke={policyColor}
                    strokeWidth={2}
                    dot={false}
                    isAnimationActive={false}
                  />
                  <ReferenceLine
                    x={cursorTime}
                    stroke={cursorStrokeColor}
                    strokeWidth={1.5}
                    strokeDasharray="3 3"
                  />
                </ComposedChart>
              </ChartContainer>
            </div>

            {/* 4. Marked wealth / Equity chart */}
            <div className="space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                <span className="font-medium text-foreground">Marked wealth (ticks)</span>
                {overlayCompare && compareBundle ? (
                  <span className="font-mono text-[11px]">
                    <span style={{ color: policyColor }}>― {episode.policy}</span> ·{' '}
                    <span style={{ color: comparePolicyColor }}>
                      ┄ {compareBundle.episode.policy}
                    </span>
                  </span>
                ) : null}
              </div>

              <ChartContainer
                config={chartConfig}
                className="aspect-auto h-40 w-full"
                initialDimension={{ width: 760, height: 160 }}
              >
                <ComposedChart
                  data={wealthRows}
                  syncId="ep-sync"
                  margin={{ top: 8, right: 16, left: 4, bottom: 20 }}
                  onClick={handleChartClick}
                >
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis
                    type="number"
                    dataKey="t"
                    domain={[0, episode.durationSec]}
                    ticks={timeScale.ticks}
                    label={{
                      value: 'Elapsed simulation time (s)',
                      position: 'bottom',
                      offset: 4,
                      fontSize: 11,
                      fill: 'var(--muted-foreground)',
                    }}
                  />
                  <YAxis width={54} domain={wealthScale.domain} ticks={wealthScale.ticks} />
                  <ReferenceLine y={0} stroke="var(--border)" />
                  <Tooltip
                    formatter={(val, name) => [
                      typeof val === 'number' ? `${formatSignedPnl(val)} ticks` : '—',
                      name === 'equity'
                        ? episode.policy
                        : (compareBundle?.episode.policy ?? 'compare'),
                    ]}
                    labelFormatter={(lbl) => `t = ${formatFixed(Number(lbl), 1)} s`}
                  />
                  {overlayCompare && compareBundle ? (
                    <Line
                      type="linear"
                      dataKey="compareEquity"
                      stroke={comparePolicyColor}
                      strokeWidth={1.5}
                      strokeDasharray="4 3"
                      dot={false}
                      connectNulls={false}
                      isAnimationActive={false}
                    />
                  ) : null}
                  <Line
                    type="linear"
                    dataKey="equity"
                    stroke={policyColor}
                    strokeWidth={2}
                    dot={false}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                  <ReferenceLine
                    x={cursorTime}
                    stroke={cursorStrokeColor}
                    strokeWidth={1.5}
                    strokeDasharray="3 3"
                  />
                </ComposedChart>
              </ChartContainer>
            </div>
          </TabsContent>

          <TabsContent value="table" data-testid="episode-table-panel">
            <div className="max-h-96 overflow-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="text-right">Dec #</TableHead>
                    <TableHead className="text-right">t (s)</TableHead>
                    <TableHead className="text-right">q</TableHead>
                    <TableHead className="text-right">Mid</TableHead>
                    <TableHead className="text-right">Desired bid</TableHead>
                    <TableHead className="text-right">Desired ask</TableHead>
                    <TableHead>Choice / Gate</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody className="font-mono text-xs tabular-num">
                  {decisions.map((dec: EpisodeDecision, idx: number) => {
                    const isSelected = idx === decisionIndex;
                    const choiceText = dec.rlChoice
                      ? `${behaviourLabels[dec.rlChoice.action] ?? dec.rlChoice.action}${dec.rlChoice.overridesIncumbent ? ' (override)' : ''}`
                      : dec.s4Choice
                        ? `${dec.s4Choice.bid} / ${dec.s4Choice.ask}`
                        : dec.quoteSteps && dec.quoteSteps.length > 0
                          ? 'Quote waterfall'
                          : dec.gate.length > 0
                            ? dec.gate.join(', ')
                            : '—';

                    return (
                      <TableRow
                        key={dec.t}
                        className={`cursor-pointer ${isSelected ? 'bg-learned-muted/60' : ''}`}
                        onClick={() => onSelectDecision(idx)}
                      >
                        <TableCell className="text-right">{idx}</TableCell>
                        <TableCell className="text-right">{formatFixed(dec.t_s, 2)}</TableCell>
                        <TableCell className="text-right">{dec.q}</TableCell>
                        <TableCell className="text-right">
                          {dec.mid !== undefined && dec.mid !== null
                            ? formatFixed(dec.mid, 1)
                            : '—'}
                        </TableCell>
                        <TableCell className="text-right text-bid">
                          {dec.desired_bid !== undefined && dec.desired_bid !== null
                            ? formatPnl(dec.desired_bid)
                            : '—'}
                        </TableCell>
                        <TableCell className="text-right text-ask">
                          {dec.desired_ask !== undefined && dec.desired_ask !== null
                            ? formatPnl(dec.desired_ask)
                            : '—'}
                        </TableCell>
                        <TableCell className="font-sans text-[11px]">{choiceText}</TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          </TabsContent>
        </CardContent>
      </Card>
    </Tabs>
  );
}
