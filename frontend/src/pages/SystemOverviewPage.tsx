import { Link } from 'react-router';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  GitCompare,
  Info,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { DataErrorAlert } from '@/components/data-error-alert';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { Skeleton } from '@/components/ui/skeleton';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import {
  formatInteger,
  formatIntervalText,
  formatProbability,
  formatSignedPnl,
} from '@/data/format';
import {
  loadPhase3Safety,
  loadPhase3Verdict,
  loadProvenance,
  loadSafety,
  loadVerdict,
} from '@/data/loaders';
import { loadPhase4Overview } from '@/data/loaders-phase4';
import { useDataResource } from '@/hooks/use-data';

function SafetyAllClearBadge({ allClear, testId }: { allClear: boolean; testId: string }) {
  return (
    <Badge
      variant="outline"
      data-testid={testId}
      className={
        allClear
          ? 'border-status-ok/45 bg-status-ok-bg font-mono text-xs text-status-ok'
          : 'border-status-bad/45 bg-status-bad-bg font-mono text-xs text-status-bad'
      }
    >
      {allClear ? <ShieldCheck className="size-3.5" /> : <ShieldAlert className="size-3.5" />}
      <span>{allClear ? 'Safety: All clear' : 'Safety: Incidents'}</span>
    </Badge>
  );
}

export function SystemOverviewPage() {
  const p4State = useDataResource(loadPhase4Overview);
  const p3VerdictState = useDataResource(loadPhase3Verdict);
  const p3SafetyState = useDataResource(loadPhase3Safety);
  const p2VerdictState = useDataResource(loadVerdict);
  const p2SafetyState = useDataResource(loadSafety);
  const p2ProvenanceState = useDataResource(loadProvenance);

  const states = [
    p4State,
    p3VerdictState,
    p3SafetyState,
    p2VerdictState,
    p2SafetyState,
    p2ProvenanceState,
  ];
  const firstError = states.find((s) => s.status === 'error');
  if (firstError && firstError.status === 'error') {
    return <DataErrorAlert error={firstError.error} onRetry={firstError.reload} />;
  }

  if (
    p4State.status !== 'ready' ||
    p3VerdictState.status !== 'ready' ||
    p3SafetyState.status !== 'ready' ||
    p2VerdictState.status !== 'ready' ||
    p2SafetyState.status !== 'ready' ||
    p2ProvenanceState.status !== 'ready'
  ) {
    return (
      <div className="space-y-5" data-testid="overview-loading">
        <Skeleton className="h-16 w-full rounded-xl" />
        <Skeleton className="h-72 w-full rounded-xl" />
        <Skeleton className="h-56 w-full rounded-xl" />
      </div>
    );
  }

  const p4 = p4State.data;
  const p3Verdict = p3VerdictState.data;
  const p3Safety = p3SafetyState.data;
  const p2Verdict = p2VerdictState.data;
  const p2Safety = p2SafetyState.data;
  const provenance = p2ProvenanceState.data;

  const p3PassingClauses = p3Verdict.promotion.clauses.filter((c) => c.pass).length;
  const p3TotalClauses = p3Verdict.promotion.clauses.length;

  return (
    <div className="space-y-6">
      {/* Phase independence notice */}
      <Alert
        className="border-status-warn/45 bg-status-warn-bg/45"
        data-testid="overview-independence-banner"
      >
        <Info className="size-4 text-status-warn" />
        <AlertTitle className="text-sm font-semibold">Independent test suites per phase</AlertTitle>
        <AlertDescription className="text-xs text-foreground">
          Each phase used its own test markets. Compare policies within a phase, not across phases.
        </AlertDescription>
      </Alert>

      <Card data-testid="overview-phase4-card">
        <CardHeader className="border-b">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge className="bg-foreground font-mono text-background">
                  Phase 4 · Robustness and rivals
                </Badge>
                <Badge variant="outline" className="font-mono text-xs">
                  Deployed: {p4.decision.deploy}
                </Badge>
              </div>
              <CardDescription className="mt-2 text-xs text-foreground">
                Does any challenger beat S5H when markets are randomized, flow is informed and
                rivals compete?
              </CardDescription>
            </div>
            <Button
              size="sm"
              className="shrink-0 self-start"
              nativeButton={false}
              render={<Link to="/phase4" />}
              data-testid="overview-link-phase4"
            >
              <span>Open Phase 4 Findings</span>
              <ArrowRight className="size-3.5" />
            </Button>
          </div>
        </CardHeader>
        <CardContent className="pt-4">
          <CardTitle className="text-xl tracking-tight text-foreground">
            {p4.headline.title}
          </CardTitle>
          <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{p4.headline.text}</p>
          <dl className="mt-4 grid grid-cols-1 gap-x-6 gap-y-3 text-xs md:grid-cols-2 lg:grid-cols-3">
            {p4.answers.map((a) => (
              <div key={a.question}>
                <dt className="text-muted-foreground">{a.question}</dt>
                <dd className="mt-0.5 font-semibold">{a.answer}</dd>
              </div>
            ))}
          </dl>
        </CardContent>
      </Card>

      {/* Phase 3 overview + Limits beside headline */}
      <Card data-testid="overview-phase3-card">
        <CardHeader className="border-b">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge className="bg-learned font-mono text-white dark:text-slate-950">
                  Phase 3 · Learned policy
                </Badge>
                <SafetyAllClearBadge
                  allClear={p3Safety.all_clear}
                  testId="overview-phase3-safety-badge"
                />
                <Badge
                  variant="outline"
                  className="border-status-ok/45 bg-status-ok-bg font-mono text-xs text-status-ok"
                >
                  <CheckCircle2 className="size-3" />
                  Promotion: {formatInteger(p3PassingClauses)} / {formatInteger(p3TotalClauses)}{' '}
                  pass
                </Badge>
              </div>
              <CardDescription className="mt-2 text-xs text-foreground">
                Does learning when to switch quoting behaviour beat the frozen S4?
              </CardDescription>
            </div>
            <Button
              size="sm"
              className="shrink-0 self-start"
              nativeButton={false}
              render={<Link to="/phase3" />}
              data-testid="overview-link-phase3"
            >
              <span>Open Phase 3 Verdict</span>
              <ArrowRight className="size-3.5" />
            </Button>
          </div>
        </CardHeader>

        <CardContent className="grid grid-cols-1 gap-5 pt-4 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-7">
            <div>
              <CardTitle className="text-xl tracking-tight text-foreground">
                {p3Verdict.headline.title}
              </CardTitle>
              <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
                {p3Verdict.headline.text}
              </p>
            </div>

            <div className="grid grid-cols-1 gap-3 rounded-lg border bg-muted/25 p-3 font-mono text-xs tabular-num sm:grid-cols-3">
              <div>
                <div className="font-sans text-[10px] uppercase text-muted-foreground">
                  Mean diff ({p3Verdict.primary.a} − {p3Verdict.primary.b})
                </div>
                <div className="mt-0.5 text-base font-bold">
                  {formatSignedPnl(p3Verdict.primary.mean)} ticks
                </div>
              </div>
              <div>
                <div className="font-sans text-[10px] uppercase text-muted-foreground">
                  95% interval
                </div>
                <div className="mt-0.5 text-sm font-semibold">
                  {formatIntervalText(p3Verdict.primary.ci)} ticks
                </div>
              </div>
              <div>
                <div className="font-sans text-[10px] uppercase text-muted-foreground">
                  Test sample / p-value
                </div>
                <div className="mt-0.5 text-sm font-semibold">
                  {formatInteger(p3Verdict.primary.n)} ep (
                  {formatInteger(p3Verdict.primary.clusters)} seeds) · p{' '}
                  {formatProbability(p3Verdict.primary.p_seed_cluster)}
                </div>
              </div>
            </div>
          </div>

          <div
            className="rounded-lg border border-status-warn/45 bg-status-warn-bg/35 p-3.5 lg:col-span-5"
            data-testid="overview-phase3-limits"
          >
            <div className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
              <AlertTriangle className="size-4 text-status-warn" />
              <span>Phase 3 limits ({formatInteger(p3Verdict.limits.length)})</span>
            </div>
            <div className="mt-2.5 space-y-2">
              {p3Verdict.limits.map((lim, idx) => (
                <div key={idx} className="text-xs leading-snug">
                  <span className="font-semibold text-foreground">{lim.title}:</span>{' '}
                  <span className="text-muted-foreground">{lim.text}</span>
                </div>
              ))}
            </div>
          </div>
        </CardContent>

        <CardFooter className="flex flex-wrap gap-2 border-t pt-3">
          <Button
            variant="outline"
            size="xs"
            nativeButton={false}
            render={<Link to="/phase3/policies" />}
          >
            Policies &amp; regimes
          </Button>
          <Button
            variant="outline"
            size="xs"
            nativeButton={false}
            render={<Link to="/phase3/behaviour" />}
          >
            What it learned
          </Button>
          <Button
            variant="outline"
            size="xs"
            nativeButton={false}
            render={<Link to="/phase3/robustness" />}
          >
            Robustness
          </Button>
          <Button
            variant="outline"
            size="xs"
            nativeButton={false}
            render={<Link to="/phase3/training" />}
          >
            Training &amp; selection
          </Button>
          <Button
            variant="outline"
            size="xs"
            nativeButton={false}
            render={<Link to="/phase3/h2h" />}
          >
            Head-to-head
          </Button>
          <Button
            variant="outline"
            size="xs"
            nativeButton={false}
            render={<Link to="/phase3/episodes" />}
          >
            Episode explorer
          </Button>
          <Button
            variant="outline"
            size="xs"
            nativeButton={false}
            render={<Link to="/phase3/safety" />}
          >
            Safety &amp; provenance
          </Button>
        </CardFooter>
      </Card>

      {/* Phase 2 overview */}
      <Card data-testid="overview-phase2-card">
        <CardHeader className="border-b">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="outline" className="border-incumbent/60 font-mono text-xs">
                  Phase 2 · Analytical policies
                </Badge>
                <SafetyAllClearBadge
                  allClear={p2Safety.all_clear}
                  testId="overview-phase2-safety-badge"
                />
                <Badge variant="secondary" className="font-mono text-xs">
                  Selected policy: {p2Verdict.deployment_candidate}
                </Badge>
              </div>
              <CardDescription className="mt-2 text-xs text-foreground">
                Does estimating adverse-selection cost separately per side improve P&amp;L?
              </CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              className="shrink-0 self-start"
              nativeButton={false}
              render={<Link to="/phase2" />}
              data-testid="overview-link-phase2"
            >
              <span>Open Phase 2 Verdict</span>
              <ArrowRight className="size-3.5" />
            </Button>
          </div>
        </CardHeader>

        <CardContent className="space-y-3 pt-4">
          <div>
            <CardTitle className="text-xl tracking-tight text-foreground">
              {p2Verdict.headline.title}
            </CardTitle>
            <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
              {p2Verdict.headline.text}
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 rounded-lg border bg-muted/25 p-3 font-mono text-xs tabular-num sm:grid-cols-3">
            <div>
              <div className="font-sans text-[10px] uppercase text-muted-foreground">
                Mean diff ({p2Verdict.primary.a} − {p2Verdict.primary.b})
              </div>
              <div className="mt-0.5 text-base font-bold">
                {formatSignedPnl(p2Verdict.primary.mean)} ticks
              </div>
            </div>
            <div>
              <div className="font-sans text-[10px] uppercase text-muted-foreground">
                95% seed-cluster CI
              </div>
              <div className="mt-0.5 text-sm font-semibold">
                {formatIntervalText(p2Verdict.primary.ci_seed_cluster)} ticks
              </div>
            </div>
            <div>
              <div className="font-sans text-[10px] uppercase text-muted-foreground">
                Test sample / p-value
              </div>
              <div className="mt-0.5 text-sm font-semibold">
                {formatInteger(p2Verdict.primary.n)} ep ({formatInteger(p2Verdict.primary.clusters)}{' '}
                seeds) · p {formatProbability(p2Verdict.primary.p_seed_cluster)}
              </div>
            </div>
          </div>
        </CardContent>

        <CardFooter className="flex flex-wrap gap-2 border-t pt-3">
          <Button variant="outline" size="xs" nativeButton={false} render={<Link to="/policies" />}>
            Policies
          </Button>
          <Button variant="outline" size="xs" nativeButton={false} render={<Link to="/regimes" />}>
            Regimes
          </Button>
          <Button variant="outline" size="xs" nativeButton={false} render={<Link to="/safety" />}>
            Safety
          </Button>
          <Button variant="outline" size="xs" nativeButton={false} render={<Link to="/h2h" />}>
            Head-to-head
          </Button>
          <Button variant="outline" size="xs" nativeButton={false} render={<Link to="/models" />}>
            Models
          </Button>
          <Button variant="outline" size="xs" nativeButton={false} render={<Link to="/episodes" />}>
            Episode explorer
          </Button>
          <Button
            variant="outline"
            size="xs"
            nativeButton={false}
            render={<Link to="/provenance" />}
          >
            Provenance
          </Button>
        </CardFooter>
      </Card>

      {/* Phase 1 strictly as regression check */}
      <Card data-testid="overview-phase1-card">
        <CardHeader className="border-b">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="secondary" className="font-mono text-xs">
                  <GitCompare className="size-3" />
                  Phase 1 · Regression check only
                </Badge>
                <Badge variant="outline" className="font-mono text-[11px] text-muted-foreground">
                  No holdout verdict
                </Badge>
              </div>
              <CardTitle className="mt-2 text-base">{provenance.phase1_regression.label}</CardTitle>
              <CardDescription className="font-mono text-xs">
                Seeds {provenance.phase1_regression.seeds[0]}..
                {
                  provenance.phase1_regression.seeds[provenance.phase1_regression.seeds.length - 1]
                }{' '}
                ({formatInteger(provenance.phase1_regression.seeds.length)} seeds)
              </CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              className="shrink-0 self-start"
              nativeButton={false}
              render={<Link to="/provenance" />}
              data-testid="overview-link-provenance"
            >
              <span>Provenance details</span>
              <ArrowRight className="size-3.5" />
            </Button>
          </div>
        </CardHeader>

        <CardContent className="pt-2">
          <div className="w-full overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Policy</TableHead>
                  <TableHead className="text-right">Phase 1 reported</TableHead>
                  <TableHead className="text-right">Phase 2 code</TableHead>
                  <TableHead className="text-right">Delta</TableHead>
                  <TableHead className="text-right">Hard viol.</TableHead>
                  <TableHead className="text-right">Events</TableHead>
                  <TableHead className="text-right">Min checks / ep</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="font-mono text-xs tabular-num">
                {Object.entries(provenance.phase1_regression.results).map(([pol, r]) => (
                  <TableRow key={pol}>
                    <TableCell className="font-semibold">{pol}</TableCell>
                    <TableCell className="text-right">
                      {formatSignedPnl(r.pnl_mean_phase1_reported)}
                    </TableCell>
                    <TableCell className="text-right">
                      {formatSignedPnl(r.pnl_mean_phase2_code)}
                    </TableCell>
                    <TableCell className="text-right">{formatSignedPnl(r.delta, 2)}</TableCell>
                    <TableCell className="text-right">{formatInteger(r.hard_violations)}</TableCell>
                    <TableCell className="text-right">
                      {formatInteger(r.violation_events)}
                    </TableCell>
                    <TableCell className="text-right">
                      {formatInteger(r.invariant_checks_min)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
