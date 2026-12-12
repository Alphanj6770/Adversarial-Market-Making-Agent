import { CheckCircle2, Cpu, GitCommitHorizontal, ShieldAlert } from 'lucide-react';
import { DataErrorAlert } from '@/components/data-error-alert';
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
import { formatFixed, formatInteger, formatSignedPnl } from '@/data/format';
import { loadProvenance } from '@/data/loaders';
import type { Phase2ProvenanceManifest } from '@/data/schemas';
import { useDataResource } from '@/hooks/use-data';

function summarizeSeedMap(seeds: Record<string, unknown>): string {
  return Object.entries(seeds)
    .map(([k, val]) => {
      if (Array.isArray(val)) {
        if (val.length === 0) {
          return `${k}: 0`;
        }
        return typeof val[0] === 'number' && typeof val[val.length - 1] === 'number'
          ? `${k}: ${val[0]}..${val[val.length - 1]} (${val.length})`
          : `${k}: ${val.join(', ')}`;
      }
      return `${k}: ${String(val)}`;
    })
    .join(' · ');
}

function ManifestCard({
  title,
  manifest,
  testId,
}: {
  title: string;
  manifest: Phase2ProvenanceManifest;
  testId: string;
}) {
  return (
    <Card data-testid={testId}>
      <CardHeader className="border-b pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <GitCommitHorizontal className="size-4 text-muted-foreground" />
              <span>{title}</span>
            </CardTitle>
            <CardDescription className="font-mono text-xs">
              {manifest.kind} v{manifest.version}
            </CardDescription>
          </div>
          <Badge
            variant="outline"
            className={
              manifest.git_dirty
                ? 'border-status-warn/45 bg-status-warn-bg font-mono text-[11px] text-status-warn'
                : 'border-status-ok/45 bg-status-ok-bg font-mono text-[11px] text-status-ok'
            }
          >
            {manifest.git_dirty ? 'git_dirty = true' : 'Clean tree'}
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-2.5 pt-3 font-mono text-xs">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div>
            <div className="text-[10px] font-sans uppercase text-muted-foreground">Git SHA</div>
            <div className="truncate font-semibold">{manifest.git_sha.slice(0, 12)}</div>
          </div>
          <div>
            <div className="text-[10px] font-sans uppercase text-muted-foreground">Environment</div>
            <div className="truncate">
              Python {manifest.python} · {manifest.platform}
            </div>
          </div>
          <div>
            <div className="text-[10px] font-sans uppercase text-muted-foreground">
              Code / Config / Lock hash
            </div>
            <div className="truncate">
              {manifest.code_hash} / {manifest.config_hash} / {manifest.lockfile_sha}
            </div>
          </div>
          {manifest.risk_failures !== undefined ? (
            <div>
              <div className="text-[10px] font-sans uppercase text-muted-foreground">
                Risk failures / Wall time
              </div>
              <div className="flex items-center gap-2">
                {manifest.risk_failures.length === 0 ? (
                  <span className="inline-flex items-center gap-1 text-status-ok">
                    <CheckCircle2 className="size-3.5" /> 0 failures
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-status-bad">
                    <ShieldAlert className="size-3.5" /> {manifest.risk_failures.length} failures
                  </span>
                )}
                {manifest.wall_s !== undefined ? (
                  <span className="text-muted-foreground">
                    · {formatFixed(manifest.wall_s, 1)} s
                  </span>
                ) : null}
              </div>
            </div>
          ) : null}
        </div>
        <div className="rounded-md border bg-muted/25 px-2.5 py-1.5 text-[11px]">
          <span className="font-sans font-medium text-muted-foreground">Seeds: </span>
          {summarizeSeedMap(manifest.seeds)}
        </div>
      </CardContent>
    </Card>
  );
}

export function Phase2ProvenancePage() {
  const state = useDataResource(loadProvenance);
  const data = state.data;

  if (state.status === 'error') {
    return <DataErrorAlert error={state.error} onRetry={state.reload} />;
  }

  if (!data) {
    return (
      <div className="space-y-5" data-testid="phase2-provenance-loading">
        <Skeleton className="h-48 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    );
  }

  const regEntries = Object.entries(data.phase1_regression.results);
  const perfEntries = Object.entries(data.performance);

  return (
    <div className="space-y-6">
      {/* 1. Run manifests */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <ManifestCard
          title="Research evidence manifest"
          manifest={data.research_manifest}
          testId="phase2-research-manifest-card"
        />
        <ManifestCard
          title="Head-to-head match manifest"
          manifest={data.match_manifest}
          testId="phase2-match-manifest-card"
        />
      </div>

      {/* 2. Phase 1 regression check */}
      <Card data-testid="phase2-regression-card">
        <CardHeader className="border-b">
          <div>
            <CardTitle>Phase 1 regression check (S0–S3)</CardTitle>
            <CardDescription>
              {data.phase1_regression.label}. Seeds:{' '}
              <span className="font-mono text-xs">
                {data.phase1_regression.seeds[0]}..
                {data.phase1_regression.seeds[data.phase1_regression.seeds.length - 1]} (
                {data.phase1_regression.seeds.length} seeds)
              </span>
              . Verification check only — not a holdout evaluation or separate verdict.
            </CardDescription>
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
                {regEntries.map(([pol, r]) => (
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

      {/* 3. Runtime performance benchmarks */}
      <Card data-testid="phase2-performance-card">
        <CardHeader className="border-b">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Cpu className="size-4 text-muted-foreground" />
              <span>Simulator throughput &amp; decision latency</span>
            </CardTitle>
            <CardDescription>
              Evidence path: <code className="font-mono text-xs">{data.evidence_dir}</code>
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="pt-2">
          <div className="w-full overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Policy</TableHead>
                  <TableHead>Load</TableHead>
                  <TableHead className="text-right">Events / s (on)</TableHead>
                  <TableHead className="text-right">Sim s / wall s</TableHead>
                  <TableHead className="text-right">Decision p50 (&mu;s)</TableHead>
                  <TableHead className="text-right">Decision p99 (&mu;s)</TableHead>
                  <TableHead className="text-right">Decision max (&mu;s)</TableHead>
                  <TableHead className="text-right">Check overhead</TableHead>
                  <TableHead className="text-right">Peak mem (MB)</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="font-mono text-xs tabular-num">
                {perfEntries.flatMap(([key, p]) =>
                  (['1x', '10x'] as const).map((tierKey) => {
                    const tier = p[tierKey];
                    return (
                      <TableRow key={`${key}-${tierKey}`}>
                        <TableCell className="font-semibold">{p.policy}</TableCell>
                        <TableCell>{tierKey}</TableCell>
                        <TableCell className="text-right">
                          {formatInteger(Math.round(tier.checks_on.events_per_s))}
                        </TableCell>
                        <TableCell className="text-right">
                          {formatFixed(tier.checks_on.sim_s_per_wall_s, 1)}×
                        </TableCell>
                        <TableCell className="text-right">
                          {formatFixed(tier.checks_on.decision_us.p50, 1)}
                        </TableCell>
                        <TableCell className="text-right">
                          {formatFixed(tier.checks_on.decision_us.p99, 1)}
                        </TableCell>
                        <TableCell className="text-right">
                          {formatFixed(tier.checks_on.decision_us.max, 1)}
                        </TableCell>
                        <TableCell className="text-right">
                          {formatFixed(tier.invariant_check_overhead_pct, 1)}%
                        </TableCell>
                        <TableCell className="text-right">
                          {formatFixed(tier.peak_memory_mb_one_episode, 1)}
                        </TableCell>
                      </TableRow>
                    );
                  }),
                )}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
