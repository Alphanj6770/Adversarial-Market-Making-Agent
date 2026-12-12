import { AlertTriangle, CheckCircle2, OctagonAlert, ShieldAlert, Sparkles } from 'lucide-react';
import { DataErrorAlert } from '@/components/data-error-alert';
import { ForestPlot } from '@/components/forest-plot';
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
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import {
  formatFixed,
  formatInteger,
  formatIntervalText,
  formatPercent,
  formatProbability,
  formatSignedPnl,
} from '@/data/format';
import { DataLoadError, loadPhase3Policies, loadPhase3Verdict } from '@/data/loaders';
import type { Phase3PolicyRow, Phase3VerdictData } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

function headlineStyle(severity: Phase3VerdictData['headline']['severity']) {
  if (severity === 'ok') {
    return {
      cardClass: 'border-status-ok/45 bg-status-ok-bg/35',
      badgeClass: 'border-status-ok/50 bg-status-ok-bg text-status-ok',
      icon: <CheckCircle2 className="size-5 shrink-0 text-status-ok" />,
    };
  }
  if (severity === 'bad') {
    return {
      cardClass: 'border-status-bad/45 bg-status-bad-bg/35',
      badgeClass: 'border-status-bad/50 bg-status-bad-bg text-status-bad',
      icon: <OctagonAlert className="size-5 shrink-0 text-status-bad" />,
    };
  }
  return {
    cardClass: 'border-status-warn/45 bg-status-warn-bg/35',
    badgeClass: 'border-status-warn/50 bg-status-warn-bg text-status-warn',
    icon: <AlertTriangle className="size-5 shrink-0 text-status-warn" />,
  };
}

interface ComparisonCardSpec {
  id: string;
  label: string;
  unitLabel: string;
  help: string;
  candidateValue: string;
  baselineValue: string;
  noteLine?: string;
}

function buildPhase3Cards(
  candidate: Phase3PolicyRow,
  baseline: Phase3PolicyRow,
  scoreFormula: string,
): ComparisonCardSpec[] {
  return [
    {
      id: 'pnl-mean',
      label: 'Mean P&L',
      unitLabel: 'ticks / ep',
      help: `policies.json field: pnl_mean across ${formatInteger(candidate.episodes)} episodes.`,
      candidateValue: formatSignedPnl(candidate.pnl_mean),
      baselineValue: formatSignedPnl(baseline.pnl_mean),
    },
    {
      id: 'score-j',
      label: 'Score J',
      unitLabel: 'ticks',
      help: scoreFormula,
      candidateValue: formatFixed(candidate.J, 1),
      baselineValue: formatFixed(baseline.J, 1),
    },
    {
      id: 'rms-inv',
      label: 'RMS inventory',
      unitLabel: 'lots',
      help: 'policies.json field: rms_inv across episode time steps.',
      candidateValue: formatFixed(candidate.rms_inv, 2),
      baselineValue: formatFixed(baseline.rms_inv, 2),
    },
    {
      id: 'worst5',
      label: 'Worst 5% tail',
      unitLabel: `n = ${formatInteger(candidate.worst5_n)}`,
      help: `Mean P&L of the worst ${formatInteger(candidate.worst5_n)} episodes per policy (worst5_mean).`,
      candidateValue: formatSignedPnl(candidate.worst5_mean),
      baselineValue: formatSignedPnl(baseline.worst5_mean),
      noteLine: `Tail sample: worst ${formatInteger(candidate.worst5_n)} of ${formatInteger(candidate.episodes)} episodes`,
    },
  ];
}

export function Phase3VerdictPage() {
  const verdictState = useDataResource(loadPhase3Verdict);
  const policiesState = useDataResource(loadPhase3Policies);

  if (verdictState.status === 'error') {
    return <DataErrorAlert error={verdictState.error} onRetry={verdictState.reload} />;
  }
  if (policiesState.status === 'error') {
    return <DataErrorAlert error={policiesState.error} onRetry={policiesState.reload} />;
  }

  if (verdictState.status === 'loading' || policiesState.status === 'loading') {
    return (
      <div className="space-y-6" data-testid="phase3-verdict-loading">
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          <Skeleton className="h-64 rounded-xl xl:col-span-7" />
          <Skeleton className="h-64 rounded-xl xl:col-span-5" />
        </div>
        <Skeleton className="h-32 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }

  const verdict = verdictState.data;
  const policies = policiesState.data;

  const candidateRow = policies.rows.find((r) => r.name === policies.candidate);
  const baselineRow = policies.rows.find((r) => r.name === policies.baseline);

  if (!candidateRow || !baselineRow) {
    return (
      <DataErrorAlert
        error={
          new DataLoadError(
            'data/phase3/policies.json',
            `Missing expected row (${!candidateRow ? policies.candidate : policies.baseline}) in rows[].`,
          )
        }
        onRetry={policiesState.reload}
      />
    );
  }

  const style = headlineStyle(verdict.headline.severity);
  const passCount = verdict.promotion.clauses.filter((c) => c.pass).length;
  const totalClauses = verdict.promotion.clauses.length;
  const cards = buildPhase3Cards(candidateRow, baselineRow, policies.score_formula);

  return (
    <div className="space-y-6">
      {/* Above-the-fold equal-prominence row: Headline result + Four limits */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <Card className={`${style.cardClass} xl:col-span-7`} data-testid="phase3-headline-card">
          <CardHeader>
            <div className="flex flex-wrap items-center gap-2">
              {style.icon}
              <Badge variant="outline" className={style.badgeClass}>
                {verdict.promotion.promoted
                  ? `Promoted · ${passCount} of ${totalClauses} clauses pass`
                  : `${passCount} of ${totalClauses} clauses pass`}
              </Badge>
              <Badge variant="secondary" className="font-mono text-xs">
                Champion: {verdict.deployment_candidate}
              </Badge>
              <Badge variant="outline" className="font-mono text-xs">
                Locked single test run
              </Badge>
            </div>
            <CardTitle className="mt-1 text-xl font-semibold tracking-tight">
              {verdict.headline.title}
            </CardTitle>
            <CardDescription className="text-sm leading-relaxed text-foreground/90">
              {verdict.headline.text}
            </CardDescription>
          </CardHeader>

          <CardContent>
            <div className="grid grid-cols-2 gap-3 rounded-lg border bg-card/90 p-3 sm:grid-cols-4">
              <div>
                <div className="text-[11px] font-medium text-muted-foreground">
                  Primary ({verdict.primary.a} &minus; {verdict.primary.b})
                </div>
                <div className="mt-0.5 font-mono text-lg font-semibold text-learned tabular-num">
                  {formatSignedPnl(verdict.primary.mean)} ticks
                </div>
                <div className="text-[11px] text-muted-foreground">
                  Win frac {formatPercent(verdict.primary.win_frac)}
                </div>
              </div>

              <div>
                <div className="text-[11px] font-medium text-muted-foreground">
                  Governing 95% CI
                </div>
                <div
                  className="mt-0.5 font-mono text-sm font-semibold tabular-num"
                  data-testid="phase3-primary-ci"
                >
                  {formatIntervalText(verdict.primary.ci)}
                </div>
                <div className="text-[11px] text-muted-foreground">
                  Reading: {verdict.primary.reading}
                </div>
              </div>

              <div>
                <div className="text-[11px] font-medium text-muted-foreground">Seed-cluster p</div>
                <div className="mt-0.5 font-mono text-sm font-semibold tabular-num">
                  <Tooltip>
                    <TooltipTrigger
                      render={
                        <span className="cursor-help underline decoration-dotted underline-offset-4" />
                      }
                    >
                      {formatProbability(verdict.primary.p_seed_cluster)}
                    </TooltipTrigger>
                    <TooltipContent className="font-mono text-xs">
                      p = {verdict.primary.p_seed_cluster}
                    </TooltipContent>
                  </Tooltip>
                </div>
                <div className="text-[11px] text-muted-foreground">
                  Regime CI {formatIntervalText(verdict.primary.ci_regime_stratified)}
                </div>
              </div>

              <div>
                <div className="text-[11px] font-medium text-muted-foreground">Locked sample</div>
                <div
                  className="mt-0.5 font-mono text-sm font-semibold tabular-num"
                  data-testid="phase3-sample-count"
                >
                  {formatInteger(verdict.primary.n)} episodes
                </div>
                <div className="text-[11px] text-muted-foreground">
                  {formatInteger(verdict.primary.clusters)} seeds &times;{' '}
                  {formatInteger(verdict.regimes.length)} regimes
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card
          className="border-status-warn/50 bg-status-warn-bg/35 xl:col-span-5"
          data-testid="phase3-limits-card"
        >
          <CardHeader className="pb-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldAlert className="size-5 shrink-0 text-status-warn" />
                <CardTitle className="text-base font-semibold">Four limits</CardTitle>
              </div>
              <Badge
                variant="outline"
                className="border-status-warn/50 bg-status-warn-bg font-mono text-[11px] text-status-warn"
              >
                {formatInteger(verdict.limits.length)} limits
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-1">
            {verdict.limits.map((limit, idx) => (
              <div
                key={limit.title}
                className="rounded-md border border-status-warn/25 bg-card/85 px-2.5 py-2"
                data-testid={`phase3-limit-${idx}`}
              >
                <div className="text-xs font-semibold text-foreground">
                  {idx + 1}. {limit.title}
                </div>
                <div className="mt-0.5 text-[11px] leading-snug text-muted-foreground">
                  {limit.text}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      {/* Four comparison cards: s5h vs s4_joint */}
      <section aria-labelledby="p3-comparison-heading" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 id="p3-comparison-heading" className="text-base font-semibold tracking-tight">
              Champion vs frozen incumbent
            </h2>
            <p className="text-xs text-muted-foreground">
              Direct side-by-side metrics from{' '}
              <code className="font-mono">phase3/policies.json</code> across{' '}
              {formatInteger(candidateRow.episodes)} test episodes.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 font-mono text-xs">
            <Badge className="bg-learned text-white dark:text-slate-950">
              <Sparkles className="size-3" />
              Learned: {policies.candidate}
            </Badge>
            <Badge variant="outline" className="border-incumbent/50 text-foreground">
              Incumbent: {policies.baseline}
            </Badge>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {cards.map((card) => (
            <Card key={card.id} size="sm" data-testid={`p3-stat-${card.id}`}>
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
                    <TooltipContent className="max-w-xs">{card.help}</TooltipContent>
                  </Tooltip>
                  <span className="font-mono text-[11px]">{card.unitLabel}</span>
                </CardDescription>
                <CardTitle className="font-mono text-2xl font-semibold text-learned tabular-num">
                  {card.candidateValue}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-1 border-t pt-2.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">{policies.baseline} incumbent</span>
                  <span className="font-mono font-medium text-incumbent tabular-num">
                    {card.baselineValue}
                  </span>
                </div>
                {card.noteLine ? (
                  <div className="text-[11px] text-muted-foreground">{card.noteLine}</div>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      {/* Promotion checklist */}
      <Card data-testid="phase3-promotion-card">
        <CardHeader className="border-b">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Promotion checklist</CardTitle>
              <CardDescription>
                Pre-registered promotion criteria evaluated once on the locked test suite (
                {passCount} of {totalClauses} pass).
              </CardDescription>
            </div>
            <Badge
              variant="outline"
              className={
                verdict.promotion.promoted
                  ? 'border-status-ok/50 bg-status-ok-bg font-mono text-status-ok'
                  : 'border-status-bad/50 bg-status-bad-bg font-mono text-status-bad'
              }
            >
              {passCount} of {totalClauses} pass
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="pt-2">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Clause</TableHead>
                  <TableHead className="text-right">Observed</TableHead>
                  <TableHead className="text-right">Required</TableHead>
                  <TableHead className="text-right">Unit</TableHead>
                  <TableHead className="text-right">Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="text-xs">
                {verdict.promotion.clauses.map((clause) => (
                  <TableRow key={clause.id}>
                    <TableCell>
                      <div className="font-medium text-foreground">{clause.label}</div>
                      <div className="font-mono text-[11px] text-muted-foreground">{clause.id}</div>
                    </TableCell>
                    <TableCell className="text-right font-mono font-semibold tabular-num">
                      {clause.observed}
                    </TableCell>
                    <TableCell className="text-right font-mono text-muted-foreground tabular-num">
                      {clause.required}
                    </TableCell>
                    <TableCell className="text-right font-mono text-muted-foreground">
                      {clause.unit || '—'}
                    </TableCell>
                    <TableCell className="text-right">
                      {clause.pass ? (
                        <Badge
                          variant="outline"
                          className="border-status-ok/50 bg-status-ok-bg font-mono text-status-ok"
                        >
                          <CheckCircle2 className="size-3" />
                          Pass
                        </Badge>
                      ) : (
                        <Badge
                          variant="outline"
                          className="border-status-bad/50 bg-status-bad-bg font-mono text-status-bad"
                        >
                          <OctagonAlert className="size-3" />
                          Fail
                        </Badge>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      {/* Forest plot */}
      <ForestPlot
        primary={verdict.primary}
        secondary={verdict.secondary}
        units={verdict.units}
        note={verdict.note}
        mode="phase3"
        plotDomain={verdict.plot_domain}
      />
    </div>
  );
}
