import * as React from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router';
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Columns2,
  Layers,
  OctagonAlert,
  Square,
} from 'lucide-react';
import { DataErrorAlert } from '@/components/data-error-alert';
import { EpisodeCharts, type AnyEpisodeBundle } from '@/components/episode/EpisodeCharts';
import {
  DecisionDetailPanel,
  FillDetailPanel,
  OrderBookPanel,
} from '@/components/episode/EpisodeDecisionPanels';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import { Slider } from '@/components/ui/slider';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { formatFixed, formatInteger, formatSignedPnl } from '@/data/format';
import { DataLoadError } from '@/data/loaders';
import { getPolicyBadgeClass, getPolicyColor } from '@/data/policy-theme';
import type { IndexData, Phase3IndexData } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

type CompareMode = 'single' | 'overlay' | 'side-by-side';

interface EpisodeExplorerViewProps {
  index: IndexData | Phase3IndexData;
  basePath: string;
  indexFileLabel: string;
  baselinePolicy: string;
  behaviourLabels: Record<string, string>;
  loadBundle: (episodeId: string, signal: AbortSignal) => Promise<AnyEpisodeBundle>;
  fallbackNote?: string;
}

export function EpisodeExplorerView({
  index,
  basePath,
  indexFileLabel,
  baselinePolicy,
  behaviourLabels,
  loadBundle,
  fallbackNote,
}: EpisodeExplorerViewProps) {
  const { id } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const episodes = index.episodes;
  const activeSummary = episodes.find((ep) => ep.id === id) ?? episodes[0];

  const counterpartSummary = React.useMemo(() => {
    if (!activeSummary) {
      return null;
    }
    const candidates = episodes.filter(
      (ep) =>
        ep.regime === activeSummary.regime &&
        ep.seed === activeSummary.seed &&
        ep.id !== activeSummary.id,
    );
    return candidates.find((ep) => ep.policy === baselinePolicy) ?? candidates[0] ?? null;
  }, [episodes, activeSummary, baselinePolicy]);

  const regimes = React.useMemo(
    () => Array.from(new Set(episodes.map((ep) => ep.regime))),
    [episodes],
  );

  const [compareMode, setCompareMode] = React.useState<CompareMode>('single');
  const [selectedFillId, setSelectedFillId] = React.useState<number | null>(null);

  const loadMain = React.useCallback(
    (signal: AbortSignal) => {
      if (!activeSummary) {
        return Promise.reject(
          new DataLoadError(indexFileLabel, 'No episodes available in episodes[].'),
        );
      }
      return loadBundle(activeSummary.id, signal);
    },
    [activeSummary, indexFileLabel, loadBundle],
  );

  const loadCompare = React.useCallback(
    (signal: AbortSignal): Promise<AnyEpisodeBundle | null> => {
      if (!counterpartSummary) {
        return Promise.resolve(null);
      }
      return loadBundle(counterpartSummary.id, signal);
    },
    [counterpartSummary, loadBundle],
  );

  const mainState = useDataResource(loadMain);
  const compareState = useDataResource(loadCompare);

  const rawD = searchParams.get('d');
  const maxIdx =
    mainState.status === 'ready' ? Math.max(mainState.data.decisions.length - 1, 0) : 0;

  const defaultDecisionIndex = React.useMemo(() => {
    if (mainState.status !== 'ready') {
      return 0;
    }
    const decs = mainState.data.decisions;
    const firstOverride = decs.findIndex((d) => d.rlChoice?.overridesIncumbent === true);
    if (firstOverride >= 0) {
      return firstOverride;
    }
    const firstQuote = decs.findIndex(
      (d) =>
        d.desired_bid != null ||
        d.desired_ask != null ||
        d.s4Choice != null ||
        (d.quoteSteps != null && d.quoteSteps.length > 0),
    );
    return firstQuote >= 0 ? firstQuote : 0;
  }, [mainState]);

  const parsedD = rawD !== null ? Number(rawD) : defaultDecisionIndex;
  const decisionIndex = Number.isFinite(parsedD)
    ? Math.max(0, Math.min(Math.trunc(parsedD), maxIdx))
    : defaultDecisionIndex;

  const setDecisionIndex = React.useCallback(
    (nextIdx: number) => {
      const clamped = Math.max(0, Math.min(nextIdx, maxIdx));
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          next.set('d', String(clamped));
          return next;
        },
        { replace: true },
      );
    },
    [maxIdx, setSearchParams],
  );

  const overrideIndices = React.useMemo(() => {
    if (mainState.status !== 'ready') {
      return [];
    }
    const indices: number[] = [];
    for (let i = 0; i < mainState.data.decisions.length; i++) {
      if (mainState.data.decisions[i].rlChoice?.overridesIncumbent) {
        indices.push(i);
      }
    }
    return indices;
  }, [mainState]);

  const prevOverrideIdx = React.useMemo(() => {
    for (let i = overrideIndices.length - 1; i >= 0; i--) {
      if (overrideIndices[i] < decisionIndex) {
        return overrideIndices[i];
      }
    }
    return null;
  }, [overrideIndices, decisionIndex]);

  const nextOverrideIdx = React.useMemo(() => {
    for (let i = 0; i < overrideIndices.length; i++) {
      if (overrideIndices[i] > decisionIndex) {
        return overrideIndices[i];
      }
    }
    return null;
  }, [overrideIndices, decisionIndex]);

  if (!activeSummary) {
    return (
      <DataErrorAlert error={new DataLoadError(indexFileLabel, 'No episodes listed in index.')} />
    );
  }

  if (mainState.status === 'error') {
    return <DataErrorAlert error={mainState.error} onRetry={mainState.reload} />;
  }
  if (compareState.status === 'error') {
    return <DataErrorAlert error={compareState.error} onRetry={compareState.reload} />;
  }

  if (mainState.status === 'loading' || compareState.status === 'loading') {
    return (
      <div className="space-y-4" data-testid="episode-loading">
        <Skeleton className="h-24 w-full rounded-xl" />
        <Skeleton className="h-[520px] w-full rounded-xl" />
      </div>
    );
  }

  const bundle = mainState.data;
  const compareBundle = compareState.data;
  const { episode, fills, decisions } = bundle;
  const hasBehaviour = bundle.behaviour !== null;
  const activeDecision = decisions[decisionIndex] ?? decisions[0];
  const compareDecision = compareBundle?.decisions[decisionIndex] ?? compareBundle?.decisions[0];
  const sameRegimeEpisodes = episodes.filter((e) => e.regime === activeSummary.regime);

  const handleSelectRegime = (nextRegime: string | null) => {
    if (!nextRegime) {
      return;
    }
    const target =
      episodes.find((e) => e.regime === nextRegime && e.policy === activeSummary.policy) ??
      episodes.find((e) => e.regime === nextRegime);
    if (target) {
      setSelectedFillId(null);
      navigate(`${basePath}/${target.id}?d=${decisionIndex}`);
    }
  };

  const handleSelectPolicy = (nextEpId: string | null) => {
    if (!nextEpId) {
      return;
    }
    setSelectedFillId(null);
    navigate(`${basePath}/${nextEpId}?d=${decisionIndex}`);
  };

  const handleJumpToFillDecision = (decIdx: number) => {
    if (decIdx >= 0) {
      setDecisionIndex(decIdx);
    }
  };

  const overrideOrdinal = overrideIndices.indexOf(decisionIndex);

  return (
    <div className="space-y-5">
      {/* Regime / policy picker + note */}
      <Card size="sm" data-testid="episode-picker-card">
        <CardContent className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <div className="flex flex-wrap items-center gap-3">
            <div className="space-y-1">
              <div className="text-[11px] font-medium text-muted-foreground">Regime</div>
              <Select value={activeSummary.regime} onValueChange={handleSelectRegime}>
                <SelectTrigger size="sm" className="font-mono text-xs" data-testid="select-regime">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {regimes.map((r) => (
                    <SelectItem key={r} value={r} className="font-mono text-xs">
                      {r}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1">
              <div className="text-[11px] font-medium text-muted-foreground">Primary episode</div>
              <Select value={activeSummary.id} onValueChange={handleSelectPolicy}>
                <SelectTrigger size="sm" className="font-mono text-xs" data-testid="select-episode">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {sameRegimeEpisodes.map((ep) => (
                    <SelectItem key={ep.id} value={ep.id} className="font-mono text-xs">
                      {ep.id} ({ep.policy})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {counterpartSummary ? (
              <div className="space-y-1">
                <div className="text-[11px] font-medium text-muted-foreground">
                  Compare vs {counterpartSummary.policy}
                </div>
                <div className="flex items-center gap-1">
                  <Button
                    variant={compareMode === 'single' ? 'default' : 'outline'}
                    size="xs"
                    onClick={() => setCompareMode('single')}
                    data-testid="mode-single"
                  >
                    <Square className="size-3" />
                    Single
                  </Button>
                  <Button
                    variant={compareMode === 'overlay' ? 'default' : 'outline'}
                    size="xs"
                    onClick={() => setCompareMode('overlay')}
                    data-testid="mode-overlay"
                  >
                    <Layers className="size-3" />
                    Overlay
                  </Button>
                  <Button
                    variant={compareMode === 'side-by-side' ? 'default' : 'outline'}
                    size="xs"
                    onClick={() => setCompareMode('side-by-side')}
                    data-testid="mode-side-by-side"
                  >
                    <Columns2 className="size-3" />
                    Side by side
                  </Button>
                </div>
              </div>
            ) : null}
          </div>

          <p className="max-w-md text-xs text-muted-foreground">
            {index.episode_note ?? fallbackNote}
          </p>
        </CardContent>
      </Card>

      {/* Episode header + attribution / liquidation summary */}
      <Card data-testid="episode-summary-card">
        <CardHeader className="border-b pb-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge className={getPolicyBadgeClass(episode.policy)}>{episode.policy}</Badge>
                <Badge variant="outline" className="font-mono text-xs">
                  {episode.regime} · seed {episode.seed}
                </Badge>
                {episode.replayOk &&
                episode.hardViolations === 0 &&
                episode.gateViolations === 0 ? (
                  <Badge
                    variant="outline"
                    className="border-status-ok/50 bg-status-ok-bg font-mono text-xs text-status-ok"
                  >
                    <CheckCircle2 className="size-3" />
                    Replay verified · 0 violations
                  </Badge>
                ) : (
                  <Badge variant="destructive" className="font-mono text-xs">
                    <OctagonAlert className="size-3" />
                    Replay / safety issue
                  </Badge>
                )}
              </div>
              <CardTitle className="mt-1.5 text-base font-mono">{activeSummary.id}</CardTitle>
              <CardDescription className="text-xs">
                <Tooltip>
                  <TooltipTrigger
                    render={
                      <span className="cursor-help font-mono underline decoration-dotted underline-offset-4" />
                    }
                  >
                    digest {episode.digest.slice(0, 12)}
                  </TooltipTrigger>
                  <TooltipContent className="font-mono text-xs">{episode.digest}</TooltipContent>
                </Tooltip>{' '}
                · tick = {formatFixed(episode.tickValue, 2)} · Q = {formatInteger(episode.Q)} lots
              </CardDescription>
            </div>

            <div className="flex flex-wrap gap-5 font-mono text-xs tabular-num">
              <div>
                <div className="text-[10px] text-muted-foreground">Terminal P&amp;L</div>
                <div className="text-lg font-semibold" data-testid="episode-terminal-pnl">
                  {formatSignedPnl(fills.liquidation.terminalPnl)} ticks
                </div>
              </div>
              <div>
                <div className="text-[10px] text-muted-foreground">Fills</div>
                <div className="text-lg font-semibold" data-testid="episode-fills-count">
                  {formatInteger(fills.fills.length)}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-muted-foreground">Unwind cost</div>
                <div className="text-lg font-semibold">
                  {formatFixed(fills.liquidation.unwindCost, 1)} ticks
                </div>
              </div>
              {compareBundle && compareMode !== 'single' ? (
                <div className="border-l pl-4">
                  <div className="text-[10px] text-muted-foreground">
                    {compareBundle.episode.policy} terminal P&amp;L
                  </div>
                  <div
                    className="text-sm font-semibold"
                    style={{ color: getPolicyColor(compareBundle.episode.policy) }}
                  >
                    {formatSignedPnl(compareBundle.fills.liquidation.terminalPnl)} ticks (
                    {formatInteger(compareBundle.fills.fills.length)} fills)
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </CardHeader>

        <CardContent className="flex flex-wrap items-center justify-between gap-2 pt-3 text-xs">
          <div className="font-mono tabular-num">
            <span className="text-muted-foreground">Attribution: </span>
            execution ({formatSignedPnl(fills.attribution.execution)}) + fees (
            {formatSignedPnl(fills.attribution.fees)}) + revaluation (
            {formatSignedPnl(fills.attribution.revaluation)}) + firstMark (
            {formatSignedPnl(fills.attribution.firstMark)}) ={' '}
            <strong>wealth ({formatSignedPnl(fills.attribution.wealth)})</strong>
            <span className="ml-2 text-muted-foreground">
              (residual {fills.attribution.residual.toExponential(1)})
            </span>
          </div>

          <div className="flex flex-wrap gap-2 font-mono text-[11px] text-muted-foreground">
            {Object.entries(episode.counters).map(([k, v]) => (
              <span key={k}>
                {k}: <strong className="text-foreground">{formatInteger(v)}</strong>
              </span>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Decision scrubber (+ optional Phase 3 override jump controls) */}
      <Card size="sm" data-testid="episode-decision-controls">
        <CardContent className="space-y-3 pt-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-mono text-xs tabular-num" data-testid="decision-index-status">
              Decision <strong>#{decisionIndex}</strong> / {formatInteger(maxIdx)} · t ={' '}
              <strong>{formatFixed(activeDecision?.t_s ?? 0, 2)} s</strong>
              {hasBehaviour && bundle.behaviour?.override_fraction !== null ? (
                <span className="ml-2 text-muted-foreground">
                  ({formatInteger(overrideIndices.length)} overrides in episode
                  {overrideOrdinal >= 0 ? ` · #${overrideOrdinal + 1}` : ''})
                </span>
              ) : null}
            </div>

            {hasBehaviour ? (
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="outline"
                  size="xs"
                  disabled={prevOverrideIdx === null}
                  onClick={() => prevOverrideIdx !== null && setDecisionIndex(prevOverrideIdx)}
                  data-testid="prev-override-btn"
                >
                  <ChevronLeft className="size-3.5" />
                  Previous override
                </Button>
                <Button
                  variant="outline"
                  size="xs"
                  disabled={nextOverrideIdx === null}
                  onClick={() => nextOverrideIdx !== null && setDecisionIndex(nextOverrideIdx)}
                  data-testid="next-override-btn"
                >
                  Next override
                  <ChevronRight className="size-3.5" />
                </Button>
              </div>
            ) : null}
          </div>

          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="icon-xs"
              disabled={decisionIndex <= 0}
              aria-label="Previous decision"
              onClick={() => setDecisionIndex(decisionIndex - 1)}
            >
              <ChevronLeft className="size-4" />
            </Button>
            <Slider
              min={0}
              max={maxIdx}
              step={1}
              value={[decisionIndex]}
              onValueChange={(val) => {
                const next = Array.isArray(val) ? val[0] : val;
                if (typeof next === 'number') {
                  setDecisionIndex(next);
                }
              }}
              aria-label="Decision index"
              data-testid="decision-slider"
            />
            <Button
              variant="ghost"
              size="icon-xs"
              disabled={decisionIndex >= maxIdx}
              aria-label="Next decision"
              onClick={() => setDecisionIndex(decisionIndex + 1)}
            >
              <ChevronRight className="size-4" />
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Main layout: synchronized charts + inspector side panels */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <div className="min-w-0 xl:col-span-7">
          <EpisodeCharts
            bundle={bundle}
            compareBundle={compareBundle}
            overlayCompare={compareMode === 'overlay'}
            behaviourLabels={behaviourLabels}
            decisionIndex={decisionIndex}
            selectedFillId={selectedFillId}
            onSelectDecision={setDecisionIndex}
            onSelectFill={setSelectedFillId}
          />
        </div>

        <div className="space-y-4 xl:col-span-5">
          {activeDecision ? (
            <DecisionDetailPanel
              policyName={episode.policy}
              decision={activeDecision}
              decisionIndex={decisionIndex}
              behaviourLabels={behaviourLabels}
            />
          ) : null}

          {compareMode === 'side-by-side' && compareBundle && compareDecision ? (
            <DecisionDetailPanel
              title={`Paired counterpart (${compareBundle.episode.policy})`}
              policyName={compareBundle.episode.policy}
              decision={compareDecision}
              decisionIndex={decisionIndex}
              behaviourLabels={behaviourLabels}
            />
          ) : null}

          {activeDecision ? <OrderBookPanel decision={activeDecision} /> : null}

          <FillDetailPanel
            fills={fills.fills}
            selectedFillId={selectedFillId}
            onSelectFill={setSelectedFillId}
            onJumpToDecision={handleJumpToFillDecision}
          />
        </div>
      </div>
    </div>
  );
}
