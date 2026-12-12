import { AlertTriangle, CheckCircle2, OctagonAlert, Sparkles } from 'lucide-react';
import { DataErrorAlert } from '@/components/data-error-alert';
import { ForestPlot } from '@/components/forest-plot';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import {
  formatFixed,
  formatInteger,
  formatIntervalText,
  formatPercent,
  formatProbability,
  formatSignedPnl,
} from '@/data/format';
import { DataLoadError, loadPolicies, loadVerdict } from '@/data/loaders';
import type { PolicyRow, VerdictData } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

function headlinePresentation(severity: VerdictData['headline']['severity']) {
  if (severity === 'ok') {
    return {
      cardClass: 'border-status-ok/45 bg-status-ok-bg/45',
      badgeClass: 'border-status-ok/50 bg-status-ok-bg text-status-ok',
      badgeLabel: 'Hypothesis supported',
      icon: <CheckCircle2 className="size-5 shrink-0 text-status-ok" />,
    };
  }
  if (severity === 'bad') {
    return {
      cardClass: 'border-status-bad/45 bg-status-bad-bg/45',
      badgeClass: 'border-status-bad/50 bg-status-bad-bg text-status-bad',
      badgeLabel: 'Adverse finding',
      icon: <OctagonAlert className="size-5 shrink-0 text-status-bad" />,
    };
  }
  return {
    cardClass: 'border-status-warn/45 bg-status-warn-bg/45',
    badgeClass: 'border-status-warn/50 bg-status-warn-bg text-status-warn',
    badgeLabel: 'Null / unsupported',
    icon: <AlertTriangle className="size-5 shrink-0 text-status-warn" />,
  };
}

interface StatCardSpec {
  id: string;
  label: string;
  unitLabel: string;
  fieldHelp: string;
  candidateValue: string;
  baselineValue: string;
}

function buildComparisonCards(
  candidate: PolicyRow,
  baseline: PolicyRow,
  units: string,
): StatCardSpec[] {
  return [
    {
      id: 'pnl-mean',
      label: 'Mean P&L',
      unitLabel: `${units} / ep`,
      fieldHelp: 'policies.json field: pnl_mean across test episodes.',
      candidateValue: formatSignedPnl(candidate.pnl_mean),
      baselineValue: formatSignedPnl(baseline.pnl_mean),
    },
    {
      id: 'sharpe-like',
      label: 'Sharpe-like',
      unitLabel: 'mean / sd',
      fieldHelp: `policies.json field: sharpe_like across ${formatInteger(candidate.episodes)} episodes.`,
      candidateValue: formatFixed(candidate.sharpe_like, 2),
      baselineValue: formatFixed(baseline.sharpe_like, 2),
    },
    {
      id: 'rms-inv',
      label: 'RMS inventory',
      unitLabel: 'lots',
      fieldHelp: 'policies.json field: rms_inv across episode time steps.',
      candidateValue: formatFixed(candidate.rms_inv, 2),
      baselineValue: formatFixed(baseline.rms_inv, 2),
    },
    {
      id: 'uptime',
      label: 'Quote uptime',
      unitLabel: 'quoted steps',
      fieldHelp: 'policies.json field: two-sided/active uptime across episode decision steps.',
      candidateValue: formatPercent(candidate.uptime, 1),
      baselineValue: formatPercent(baseline.uptime, 1),
    },
  ];
}

export function VerdictPage() {
  const verdictState = useDataResource(loadVerdict);
  const policiesState = useDataResource(loadPolicies);

  if (verdictState.status === 'error') {
    return <DataErrorAlert error={verdictState.error} onRetry={verdictState.reload} />;
  }

  if (policiesState.status === 'error') {
    return <DataErrorAlert error={policiesState.error} onRetry={policiesState.reload} />;
  }

  if (verdictState.status === 'loading' || policiesState.status === 'loading') {
    return (
      <div className="space-y-6" data-testid="verdict-loading">
        <Skeleton className="h-44 w-full rounded-xl" />
        <Skeleton className="h-96 w-full rounded-xl" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Skeleton className="h-28 w-full rounded-xl" />
          <Skeleton className="h-28 w-full rounded-xl" />
          <Skeleton className="h-28 w-full rounded-xl" />
          <Skeleton className="h-28 w-full rounded-xl" />
        </div>
      </div>
    );
  }

  const verdict = verdictState.data;
  const policies = policiesState.data;

  const candidateRow = policies.rows.find((row) => row.name === policies.candidate);
  const baselineRow = policies.rows.find((row) => row.name === policies.baseline);

  if (!candidateRow || !baselineRow) {
    return (
      <DataErrorAlert
        error={
          new DataLoadError(
            'data/policies.json',
            `Missing expected policy row (${!candidateRow ? policies.candidate : policies.baseline}) in rows[].`,
          )
        }
        onRetry={policiesState.reload}
      />
    );
  }

  const style = headlinePresentation(verdict.headline.severity);
  const stressSet = new Set(verdict.stress_regimes);
  const shortUnits = verdict.units.split(' ')[0] || verdict.units;
  const statCards = buildComparisonCards(candidateRow, baselineRow, shortUnits);

  return (
    <div className="space-y-6">
      <Card className={style.cardClass} data-testid="verdict-headline-card">
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2.5">
            {style.icon}
            <Badge variant="outline" className={style.badgeClass}>
              {style.badgeLabel}
            </Badge>
            <Badge variant="secondary" className="font-mono text-xs">
              Deployment candidate: {verdict.deployment_candidate}
            </Badge>
            <Tooltip>
              <TooltipTrigger
                render={<Badge variant="outline" className="cursor-help font-mono text-xs" />}
              >
                Units: {shortUnits}
              </TooltipTrigger>
              <TooltipContent>{verdict.units}</TooltipContent>
            </Tooltip>
          </div>
          <CardTitle className="mt-1 text-xl font-semibold tracking-tight">
            {verdict.headline.title}
          </CardTitle>
          <CardDescription className="max-w-4xl text-sm leading-relaxed text-foreground/90">
            {verdict.headline.text}
          </CardDescription>
        </CardHeader>

        <CardContent>
          <div className="grid grid-cols-1 gap-3 rounded-lg border bg-card/85 p-3 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <div className="text-[11px] font-medium text-muted-foreground">Primary contrast</div>
              <div className="mt-0.5 font-mono text-sm font-semibold">
                {verdict.primary.a} &minus; {verdict.primary.b}
              </div>
              <div className="text-[11px] text-muted-foreground">{verdict.primary.label}</div>
            </div>

            <div>
              <div className="text-[11px] font-medium text-muted-foreground">
                Mean paired diff ({shortUnits})
              </div>
              <div className="mt-0.5 font-mono text-lg font-semibold tabular-num">
                {formatSignedPnl(verdict.primary.mean)}
              </div>
              <div className="text-[11px] text-muted-foreground">
                Win fraction {formatPercent(verdict.primary.win_frac)}
              </div>
            </div>

            <div>
              <div className="text-[11px] font-medium text-muted-foreground">
                95% seed-cluster CI
              </div>
              <div
                className="mt-0.5 font-mono text-base font-semibold tabular-num"
                data-testid="primary-seed-ci"
              >
                {formatIntervalText(verdict.primary.ci_seed_cluster)}
              </div>
              <div className="text-[11px] text-muted-foreground">
                p = {formatProbability(verdict.primary.p_seed_cluster)}
              </div>
            </div>

            <div>
              <div className="text-[11px] font-medium text-muted-foreground">
                95% regime-stratified CI
              </div>
              <div className="mt-0.5 font-mono text-base font-medium tabular-num">
                {formatIntervalText(verdict.primary.ci_regime_stratified)}
              </div>
              <div className="text-[11px] text-muted-foreground">Stratified bootstrap</div>
            </div>

            <div>
              <div className="text-[11px] font-medium text-muted-foreground">Test sample</div>
              <div className="mt-0.5 font-mono text-base font-medium tabular-num">
                {formatInteger(verdict.primary.n)} episodes
              </div>
              <div className="text-[11px] text-muted-foreground">
                {formatInteger(verdict.primary.clusters)} seed clusters &times;{' '}
                {formatInteger(verdict.regimes.length)} regimes
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      <ForestPlot
        primary={verdict.primary}
        secondary={verdict.secondary}
        units={verdict.units}
        note={verdict.note}
      />

      <section aria-labelledby="candidate-vs-baseline-heading" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2
              id="candidate-vs-baseline-heading"
              className="text-base font-semibold tracking-tight"
            >
              Deployment candidate vs matched baseline
            </h2>
            <p className="text-xs text-muted-foreground">
              Reported side-by-side from <code className="font-mono">policies.json</code> across{' '}
              {formatInteger(candidateRow.episodes)} test episodes.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
            <Badge variant="default">
              <Sparkles className="size-3" />
              Candidate: {policies.candidate}
            </Badge>
            <Badge variant="outline">Matched baseline: {policies.baseline}</Badge>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {statCards.map((card) => (
            <Card key={card.id} size="sm" data-testid={`stat-card-${card.id}`}>
              <CardHeader>
                <CardDescription className="flex items-center justify-between gap-2 text-xs font-medium">
                  <Tooltip>
                    <TooltipTrigger
                      render={
                        <span className="cursor-help underline decoration-dotted underline-offset-4" />
                      }
                    >
                      {card.label}
                    </TooltipTrigger>
                    <TooltipContent>{card.fieldHelp}</TooltipContent>
                  </Tooltip>
                  <span className="font-mono text-[11px]">{card.unitLabel}</span>
                </CardDescription>
                <CardTitle className="font-mono text-2xl font-semibold tabular-num">
                  {card.candidateValue}
                </CardTitle>
              </CardHeader>
              <CardContent className="flex items-center justify-between border-t pt-2.5 text-xs">
                <span className="text-muted-foreground">{policies.baseline} baseline</span>
                <span className="font-mono font-medium tabular-num">{card.baselineValue}</span>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      <Card size="sm">
        <CardHeader>
          <CardTitle className="text-sm">Evaluation scope</CardTitle>
          <CardDescription>
            {formatInteger(verdict.test_seeds.length)} held-out test seeds evaluated across{' '}
            {formatInteger(verdict.regimes.length)} regimes (
            {formatInteger(verdict.stress_regimes.length)} stress regimes tagged). Units:{' '}
            {verdict.units}.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-1.5">
          {verdict.regimes.map((regime) => {
            const isStress = stressSet.has(regime);
            return (
              <Badge
                key={regime}
                variant="outline"
                className={
                  isStress
                    ? 'border-status-warn/45 bg-status-warn-bg font-mono text-[11px] text-foreground'
                    : 'font-mono text-[11px]'
                }
              >
                {isStress ? <AlertTriangle className="size-3 text-status-warn" /> : null}
                <span>{regime}</span>
                {isStress ? <span className="font-sans text-status-warn">(stress)</span> : null}
              </Badge>
            );
          })}
        </CardContent>
      </Card>
    </div>
  );
}
