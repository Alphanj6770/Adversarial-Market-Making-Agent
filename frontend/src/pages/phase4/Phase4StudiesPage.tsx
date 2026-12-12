import * as React from 'react';
import { CheckCircle2, LockKeyhole, OctagonAlert } from 'lucide-react';
import { percent, plain, seriesColor, signed } from '@/components/phase4/format';
import {
  HeatTable,
  IntervalKey,
  IntervalPlot,
  Panel,
  PolicyName,
  Resource,
  type IntervalRow,
} from '@/components/phase4/kit';
import { useLabel } from '@/components/phase4/labels';
import { Badge } from '@/components/ui/badge';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { formatInteger, formatProbability } from '@/data/format';
import { loadPhase4Studies } from '@/data/loaders-phase4';
import type { P4Clause, P4Contrast, P4Study } from '@/data/schemas-phase4';
import { useDataResource } from '@/hooks/use-data';

function Pass({ ok }: { ok: boolean }) {
  return (
    <Badge
      variant="outline"
      className={
        ok
          ? 'border-status-ok/50 bg-status-ok-bg text-status-ok'
          : 'border-status-bad/50 bg-status-bad-bg text-status-bad'
      }
    >
      {ok ? <CheckCircle2 className="size-3" /> : <OctagonAlert className="size-3" />}
      {ok ? 'Pass' : 'Fail'}
    </Badge>
  );
}

function GateTable({ study }: { study: P4Study }) {
  const locked = new Map(study.locked?.clauses.map((c) => [c.id, c]));
  const cell = (c: P4Clause | undefined) =>
    c ? (
      <>
        <TableCell className="text-right font-mono tabular-num">{c.observed}</TableCell>
        <TableCell className="text-right font-mono text-muted-foreground tabular-num">
          {c.required} {c.unit}
        </TableCell>
        <TableCell className="text-right">
          <Pass ok={c.pass} />
        </TableCell>
      </>
    ) : null;
  return (
    <div className="overflow-x-auto">
      <Table data-testid="p4-gate-table">
        <TableHeader>
          <TableRow>
            <TableHead>Condition</TableHead>
            <TableHead className="text-right">Validation</TableHead>
            <TableHead className="text-right">Required</TableHead>
            <TableHead />
            {study.locked ? (
              <>
                <TableHead className="text-right">Locked</TableHead>
                <TableHead className="text-right">Required</TableHead>
                <TableHead />
              </>
            ) : null}
          </TableRow>
        </TableHeader>
        <TableBody className="text-xs">
          {study.validation.clauses.map((c) => (
            <TableRow key={c.id}>
              <TableCell className="font-medium">{c.label}</TableCell>
              {cell(c)}
              {study.locked ? cell(locked.get(c.id)) : null}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function contrastRow(c: P4Contrast, key: string, label: React.ReactNode): IntervalRow {
  const holm = c.p_holm === undefined ? '' : `, Holm-adjusted ${formatProbability(c.p_holm)}`;
  const size = c.effect === null ? '' : `, effect ${signed(c.effect, 2)} SD`;
  return {
    key,
    label,
    value: c,
    color: seriesColor(c.a),
    note: `${100 * c.level}% interval, ${formatInteger(c.n_seeds)} seeds, p ${formatProbability(c.p)}${holm}${size}, ahead in ${percent(c.seeds_ahead)} of seeds`,
  };
}

const COLUMNS = [
  ['mean', 'Mean', plain],
  ['median', 'Median', plain],
  ['sd', 'SD', plain],
  ['es5', 'Worst 5%', signed],
  ['loss_frac', 'Losing', percent],
  ['J', 'J', plain],
  ['rms', 'RMS inv.', (v: number) => plain(v, 2)],
  ['max_q', 'Max inv.', (v: number) => plain(v, 0)],
  ['max_dd', 'Drawdown', plain],
  ['uptime', 'Uptime', percent],
  ['lots', 'Lots', plain],
  ['fill_per_order', 'Fills/order', percent],
  ['messages', 'Messages', (v: number) => plain(v, 0)],
] as const;

function MetricsTable({ study, panel }: { study: P4Study; panel: 'rand' | 'nom' }) {
  return (
    <div className="overflow-x-auto">
      <Table data-testid={`p4-metrics-${panel}`}>
        <TableHeader>
          <TableRow>
            <TableHead>Policy</TableHead>
            {COLUMNS.map(([k, label]) => (
              <TableHead key={k} className="text-right">
                {label}
              </TableHead>
            ))}
            <TableHead className="text-right">Safety failures</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody className="text-xs">
          {study.rows
            .filter((r) => r.panel === panel)
            .map((r) => (
              <TableRow key={r.policy}>
                <TableCell>
                  <PolicyName policy={r.policy} />
                </TableCell>
                {COLUMNS.map(([k, , f]) => (
                  <TableCell key={k} className="text-right font-mono tabular-num">
                    {(f as (v: number | null) => string)(r[k])}
                  </TableCell>
                ))}
                <TableCell className="text-right font-mono tabular-num">{r.unsafe}</TableCell>
              </TableRow>
            ))}
        </TableBody>
      </Table>
    </div>
  );
}

function Study({ study, regimes }: { study: P4Study; regimes: string[] }) {
  const label = useLabel();
  const use = study.locked ?? study.validation;
  const kind = study.locked ? 'confirmatory' : 'validation';
  const rows: IntervalRow[] = [];
  if (study.locked) {
    rows.push(
      contrastRow(study.locked.randomized, 'lr', 'Locked, randomized markets (primary)'),
      contrastRow(study.locked.nominal, 'ln', 'Locked, nominal markets'),
    );
  }
  rows.push(
    contrastRow(study.validation.randomized, 'vr', 'Validation, randomized markets'),
    contrastRow(study.validation.nominal, 'vn', 'Validation, nominal markets'),
  );
  const extra = study.locked ? study.locked.secondary : study.validation.others;
  const policies = [...new Set(study.rows.map((r) => r.policy))];
  const worst = study.worst_case;
  const radii = worst ? Object.keys(Object.values(worst)[0]).filter((k) => k !== 'nominal') : [];
  return (
    <>
      <Panel
        title={study.title}
        kind={kind}
        description={study.question}
        testId="p4-study-main"
        footer={<IntervalKey />}
      >
        {study.opened ? null : (
          <p
            className="mb-3 flex items-start gap-2 rounded-md border border-status-warn/40 bg-status-warn-bg/50 p-2 text-xs"
            data-testid="p4-closed"
          >
            <LockKeyhole className="mt-0.5 size-3.5 shrink-0" />
            The locked seeds of this study were never opened: {study.reason_closed}.
          </p>
        )}
        <IntervalPlot
          rows={rows}
          unit={`${label(study.candidate)} minus ${label(study.incumbent)}, ticks per episode`}
          decimals={2}
        />
      </Panel>

      <Panel
        title="Promotion gate"
        description="Every condition was fixed before the validation seeds were opened. One failure is enough to keep the incumbent."
        action={<Pass ok={use.pass} />}
      >
        <GateTable study={study} />
      </Panel>

      {extra.length ? (
        <Panel
          title="Other paired differences, randomized markets"
          kind={study.locked ? 'descriptive' : 'validation'}
          footer={<IntervalKey />}
        >
          <IntervalPlot
            rows={extra.map((c) => contrastRow(c, c.label, c.label))}
            unit="ticks per episode"
            decimals={2}
          />
        </Panel>
      ) : null}

      <Panel
        title="Full results, randomized markets"
        kind={kind}
        description={`Split ${study.summary_split}. Same markets for every policy.`}
      >
        <MetricsTable study={study} panel="rand" />
      </Panel>
      <Panel title="Full results, nominal markets" kind={kind}>
        <MetricsTable study={study} panel="nom" />
      </Panel>

      {study.by_regime ? (
        <Panel
          title="Mean P&L by market regime, randomized"
          kind="descriptive"
          description="Ticks per episode. Darker means larger."
        >
          <HeatTable
            corner="Policy"
            mode="div"
            format={(v) => signed(v)}
            columns={regimes.map((g) => ({ key: g, label: g }))}
            rows={policies.map((p) => ({
              key: p,
              label: <PolicyName policy={p} />,
              values: regimes.map(
                (g) =>
                  study.by_regime?.find(
                    (r) => r.policy === p && r.regime === g && r.panel === 'rand',
                  )?.mean ?? null,
              ),
            }))}
          />
        </Panel>
      ) : null}

      {worst ? (
        <Panel
          title="If hard regimes were more common"
          kind="descriptive"
          description="Lowest possible mean when the seven regimes are reweighted within a given distance (KL radius) from equal weights. Reported only; nothing was tuned on it."
        >
          <HeatTable
            corner="Policy"
            mode="div"
            format={(v) => signed(v)}
            columns={[
              { key: 'nominal', label: 'Equal weights' },
              ...radii.map((r) => ({ key: r, label: `KL ${r}` })),
            ]}
            rows={Object.entries(worst).map(([p, v]) => ({
              key: p,
              label: <PolicyName policy={p} />,
              values: ['nominal', ...radii].map((k) => {
                const x = v[k];
                return typeof x === 'number' ? x : x.worst_mean;
              }),
            }))}
          />
          {study.worst_case_difference ? (
            <div className="mt-4 border-t pt-3" data-testid="p4-worst-difference">
              <p className="text-muted-foreground mb-2 text-xs">
                The same worst case for the paired difference to S5H, with intervals over seeds.
              </p>
              <IntervalPlot
                rows={Object.entries(study.worst_case_difference).map(([r, v]) => ({
                  key: r,
                  label: Number(r) === 0 ? 'Equal weights' : `KL ${r}`,
                  value: { mean: v.worst_difference, lo: v.lo, hi: v.hi },
                }))}
                unit="ticks per episode"
                decimals={2}
              />
            </div>
          ) : null}
        </Panel>
      ) : null}
    </>
  );
}

export function Phase4StudiesPage() {
  const state = useDataResource(loadPhase4Studies);
  const [id, setId] = React.useState('a');
  return (
    <Resource state={state} testId="p4-studies">
      {(d) => {
        const study = d.studies.find((s) => s.id === id) ?? d.studies[0];
        return (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Tabs
                value={id}
                onValueChange={(v) => setId(String(v))}
                className="max-w-full overflow-x-auto"
              >
                <TabsList>
                  {d.studies.map((s) => (
                    <TabsTrigger key={s.id} value={s.id} data-testid={`p4-study-${s.id}`}>
                      {s.title}
                    </TabsTrigger>
                  ))}
                </TabsList>
              </Tabs>
              <span className="text-xs text-muted-foreground">{d.score_formula}</span>
            </div>
            <Study key={study.id} study={study} regimes={d.regimes} />
          </>
        );
      }}
    </Resource>
  );
}
