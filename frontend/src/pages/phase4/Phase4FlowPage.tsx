import * as React from 'react';
import { LinePanel } from '@/components/phase4/charts';
import { percent, plain, seriesColor, seriesDashed, signed } from '@/components/phase4/format';
import {
  Choice,
  HeatTable,
  IntervalKey,
  IntervalPlot,
  Panel,
  PolicyName,
  Resource,
} from '@/components/phase4/kit';
import { useLabel } from '@/components/phase4/labels';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { loadPhase4Flow } from '@/data/loaders-phase4';
import type { P4FlowRow, Phase4Flow } from '@/data/schemas-phase4';
import { useDataResource } from '@/hooks/use-data';

interface Metric {
  value: string;
  label: string;
  hidden: boolean;
  get: (r: P4FlowRow) => number | null;
  format: (v: number | null) => string;
  mode: 'seq' | 'div';
}

const METRICS: readonly Metric[] = [
  {
    value: 'mean',
    label: 'Mean P&L, ticks',
    hidden: false,
    get: (r) => r.mean,
    format: (v) => signed(v),
    mode: 'div',
  },
  {
    value: 'es5',
    label: 'Mean of the worst 5%, ticks',
    hidden: false,
    get: (r) => r.es5,
    format: (v) => signed(v),
    mode: 'div',
  },
  {
    value: 'wealth',
    label: 'P&L per 100 attempted orders, ticks',
    hidden: true,
    get: (r) => r.wealth_per_100_attempts,
    format: (v) => signed(v),
    mode: 'div',
  },
  {
    value: 'informed',
    label: 'Edge per lot traded with informed traders, ticks',
    hidden: true,
    get: (r) => r.by_class.informed.edge_lot,
    format: (v) => signed(v, 2),
    mode: 'div',
  },
  {
    value: 'noise',
    label: 'Edge per lot traded with noise traders, ticks',
    hidden: true,
    get: (r) => r.by_class.noise.edge_lot,
    format: (v) => signed(v, 2),
    mode: 'div',
  },
  {
    value: 'share',
    label: 'Informed share of our volume',
    hidden: true,
    get: (r) => r.by_class.informed.share,
    format: (v) => percent(v),
    mode: 'seq',
  },
  {
    value: 'lots',
    label: 'Lots traded per episode',
    hidden: false,
    get: (r) => r.lots,
    format: (v) => plain(v),
    mode: 'seq',
  },
  {
    value: 'width',
    label: 'Quoted width, ticks',
    hidden: false,
    get: (r) => r.width,
    format: (v) => plain(v, 2),
    mode: 'seq',
  },
  {
    value: 'uptime',
    label: 'Time with both quotes live',
    hidden: false,
    get: (r) => r.uptime,
    format: (v) => percent(v),
    mode: 'seq',
  },
  {
    value: 'rms',
    label: 'RMS inventory, lots',
    hidden: false,
    get: (r) => r.rms,
    format: (v) => plain(v, 2),
    mode: 'seq',
  },
];

const PI_CELLS = ['pi0', 'pi05', 'pi20', 'pi50'];

function Response({ d, metric }: { d: Phase4Flow; metric: Metric }) {
  const label = useLabel();
  const cells = d.cells.filter((c) => PI_CELLS.includes(c.name)).sort((a, b) => a.pi - b.pi);
  const row = new Map(d.rows.map((r) => [`${r.cell}/${r.policy}`, r]));
  const data = cells.map((c) => ({
    pi: c.pi,
    ...Object.fromEntries(
      d.policies.map((p) => {
        const r = row.get(`${c.name}/${p}`);
        return [p, r ? metric.get(r) : null];
      }),
    ),
  }));
  return (
    <LinePanel
      testId="p4-flow-response"
      data={data}
      xKey="pi"
      xTicks={cells.map((c) => c.pi)}
      xFormat={(v) => percent(v)}
      xLabel="Informed share of attempted orders"
      yLabel={metric.label}
      format={metric.format}
      series={d.policies.map((p) => ({
        key: p,
        label: label(p),
        color: seriesColor(p),
        dashed: seriesDashed(p),
        dots: true,
      }))}
    />
  );
}

function Detail({ d, cell }: { d: Phase4Flow; cell: string }) {
  const rows = d.rows.filter((r) => r.cell === cell);
  const classes = (['informed', 'noise', 'background'] as const).filter((c) =>
    rows.some((r) => r.by_class[c].lots > 0 || r.by_class[c].attempts),
  );
  return (
    <div className="overflow-x-auto">
      <Table data-testid="p4-flow-detail">
        <TableHeader>
          <TableRow>
            <TableHead>Policy</TableHead>
            <TableHead>Trader</TableHead>
            <TableHead className="text-right">Attempts</TableHead>
            <TableHead className="text-right">Sent</TableHead>
            <TableHead className="text-right">Hit us</TableHead>
            <TableHead className="text-right">Our lots</TableHead>
            <TableHead className="text-right">Edge vs true value</TableHead>
            <TableHead className="text-right">Markout 0.25 s</TableHead>
            <TableHead className="text-right">1 s</TableHead>
            <TableHead className="text-right">5 s</TableHead>
            <TableHead className="text-right">5 s coverage</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody className="text-xs">
          {rows.flatMap((r) =>
            classes.map((c, i) => {
              const b = r.by_class[c];
              return (
                <TableRow key={`${r.policy}-${c}`}>
                  <TableCell>{i === 0 ? <PolicyName policy={r.policy} /> : null}</TableCell>
                  <TableCell>{c}</TableCell>
                  {[
                    b.attempts === undefined ? '—' : plain(b.attempts, 0),
                    percent(b.submitted_share),
                    percent(b.hits_per_attempt),
                    plain(b.lots),
                    signed(b.edge_lot, 2),
                    signed(b.m0_25_lot, 2),
                    signed(b.m1_lot, 2),
                    signed(b.m5_lot, 2),
                    percent(b.m5_coverage),
                  ].map((v, j) => (
                    <TableCell key={j} className="text-right font-mono tabular-num">
                      {v}
                    </TableCell>
                  ))}
                </TableRow>
              );
            }),
          )}
        </TableBody>
      </Table>
    </div>
  );
}

export function Phase4FlowPage() {
  const state = useDataResource(loadPhase4Flow);
  const [metric, setMetric] = React.useState('mean');
  const [cell, setCell] = React.useState('pi50');
  const label = useLabel();
  return (
    <Resource state={state} testId="p4-flow">
      {(d) => {
        const m = METRICS.find((x) => x.value === metric) ?? METRICS[0];
        const active = d.cells.find((c) => c.name === cell) ?? d.cells[0];
        const by = new Map(d.rows.map((r) => [`${r.cell}/${r.policy}`, r]));
        const effect = d.effects[active.name];
        const split = Object.entries(d.edge_change_pi0_to_pi50);
        const pnl = d.rows.filter((r) => r.cell === active.name);
        return (
          <>
            <div className="flex flex-wrap items-center gap-4">
              <Choice
                label="Measure"
                value={metric}
                onChange={setMetric}
                options={METRICS}
                testId="p4-flow-metric"
              />
              <Choice
                label="Condition"
                value={active.name}
                onChange={setCell}
                testId="p4-flow-cell"
                options={d.cells.map((c) => ({ value: c.name, label: c.label }))}
              />
            </div>
            <Panel
              title="Response to informed flow"
              kind="descriptive"
              hidden
              description="The number and timing of attempted orders stay the same. Only the share sent by informed traders changes, with the same random draws in every condition."
              footer={d.note}
            >
              <Response d={d} metric={m} />
            </Panel>
            <Panel
              title="Every condition"
              kind="descriptive"
              hidden={m.hidden}
              description={`${m.label}. One property of the market changes at a time.`}
            >
              <HeatTable
                testId="p4-flow-heat"
                corner="Condition"
                mode={m.mode}
                format={m.format}
                columns={d.policies.map((p) => ({ key: p, label: label(p) }))}
                rows={d.cells.map((c) => ({
                  key: c.name,
                  label: c.label,
                  title: `${c.regime}, informed ${percent(c.pi)}, size ${c.qty}, signal lag ${c.lag_ms} ms, extra cancel delay ${c.cancel_ms} ms`,
                  values: d.policies.map((p) => {
                    const r = by.get(`${c.name}/${p}`);
                    return r ? m.get(r) : null;
                  }),
                }))}
              />
            </Panel>
            {effect ? (
              <Panel
                title={`What "${active.label}" changes`}
                kind="descriptive"
                description={`Paired change in mean P&L against "${d.cells.find((c) => c.name === effect.reference_cell)?.label}".`}
                footer={<IntervalKey />}
              >
                <IntervalPlot
                  testId="p4-flow-effect"
                  unit="ticks per episode"
                  rows={Object.entries(effect.change).map(([p, v]) => ({
                    key: p,
                    label: <PolicyName policy={p} />,
                    value: v,
                    color: seriesColor(p),
                  }))}
                />
              </Panel>
            ) : null}
            <Panel
              title={`Who trades with us: ${active.label}`}
              kind="descriptive"
              hidden
              description="Attempts, sent orders and fills are different numbers: an informed trader looks at our price and often walks away. Edge compares the trade price with the hidden true value at the fill; markouts compare it with the public midpoint later. Both per lot, after fees."
              footer="Coverage below 100% means some fills had no midpoint at that horizon. They are left out, not filled in."
            >
              <Detail d={d} cell={active.name} />
            </Panel>
            <Panel
              title={`Where the P&L comes from: ${active.label}`}
              kind="descriptive"
              hidden
              description="Edge at the fill, plus the later change of the true value on the inventory, plus the cost of closing at the end. The three parts add up to P&L."
            >
              <HeatTable
                testId="p4-flow-parts"
                corner="Policy"
                mode="div"
                format={(v) => signed(v)}
                columns={[
                  { key: 'e', label: 'Edge at fills' },
                  { key: 'r', label: 'Inventory revaluation' },
                  { key: 'l', label: 'Closing' },
                  { key: 't', label: 'P&L' },
                ]}
                rows={pnl.map((r) => ({
                  key: r.policy,
                  label: <PolicyName policy={r.policy} />,
                  values: [r.f_edge, r.f_reval, r.f_liq, r.mean],
                }))}
              />
            </Panel>
            {split.length ? (
              <Panel
                title="Less edge, or fewer trades?"
                kind="descriptive"
                hidden
                description="Change in edge from no informed traders to 50%, split into the part from trading a different volume and the part from earning a different edge per lot."
              >
                <HeatTable
                  corner="Policy"
                  mode="div"
                  format={(v) => signed(v)}
                  columns={[
                    { key: 'v', label: 'From volume' },
                    { key: 'u', label: 'From edge per lot' },
                    { key: 't', label: 'Total' },
                  ]}
                  rows={split.map(([p, s]) => ({
                    key: p,
                    label: <PolicyName policy={p} />,
                    values: [s.volume, s.unit_edge, s.total],
                  }))}
                />
              </Panel>
            ) : null}
          </>
        );
      }}
    </Resource>
  );
}
