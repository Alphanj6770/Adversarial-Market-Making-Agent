import * as React from 'react';
import { CartesianGrid, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts';
import { LinePanel } from '@/components/phase4/charts';
import { plain, seriesColor, seriesDashed, signed } from '@/components/phase4/format';
import { Choice, Panel, PolicyName, Resource } from '@/components/phase4/kit';
import { useLabel } from '@/components/phase4/labels';
import { ChartContainer } from '@/components/ui/chart';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { niceLinearTicks } from '@/data/format';
import { loadPhase4Risk } from '@/data/loaders-phase4';
import type { Phase4Risk } from '@/data/schemas-phase4';
import { useDataResource } from '@/hooks/use-data';

type RiskPanel = Phase4Risk['panels'][number];

const RISKS = [
  { value: 'tail_loss', label: 'Loss in the worst 5%', unit: 'ticks' },
  { value: 'rms', label: 'RMS inventory', unit: 'lots' },
] as const;

function Frontier({ panel, risk }: { panel: RiskPanel; risk: (typeof RISKS)[number] }) {
  const label = useLabel();
  const pts = panel.points.map((p) => ({
    ...p,
    x: p[risk.value],
    efficient: risk.value === 'rms' ? p.efficient_rms : p.efficient_tail_loss,
  }));
  const xs = niceLinearTicks(Math.min(...pts.map((p) => p.x)), Math.max(...pts.map((p) => p.x)));
  const ys = niceLinearTicks(
    Math.min(...pts.map((p) => p.mean)),
    Math.max(...pts.map((p) => p.mean)),
  );
  return (
    <div>
      <div className="mb-1 text-[11px] text-muted-foreground">
        Mean P&L, ticks per episode. Better is up and to the left.
      </div>
      <ChartContainer
        config={{}}
        className="aspect-auto w-full"
        style={{ height: 300 }}
        initialDimension={{ width: 640, height: 300 }}
      >
        <ScatterChart margin={{ top: 12, right: 80, left: 0, bottom: 20 }}>
          <CartesianGrid stroke="var(--border)" />
          <XAxis
            type="number"
            dataKey="x"
            domain={xs.domain}
            ticks={xs.ticks}
            tickLine={false}
            label={{
              value: `${risk.label}, ${risk.unit}`,
              position: 'bottom',
              offset: 4,
              fontSize: 11,
              fill: 'var(--muted-foreground)',
            }}
          />
          <YAxis
            type="number"
            dataKey="mean"
            domain={ys.domain}
            ticks={ys.ticks}
            tickLine={false}
            axisLine={false}
            width={48}
          />
          <Tooltip
            cursor={false}
            content={({ active, payload }) => {
              const p = payload?.[0]?.payload as (typeof pts)[number] | undefined;
              return active && p ? (
                <div className="rounded-md border bg-popover p-2 text-xs shadow-md">
                  <div className="font-medium">{label(p.policy)}</div>
                  <div className="font-mono">
                    mean {plain(p.mean)} · {risk.label.toLowerCase()} {plain(p.x, 2)} · J{' '}
                    {plain(p.J)}
                  </div>
                </div>
              ) : null;
            }}
          />
          <Scatter
            data={pts}
            isAnimationActive={false}
            shape={(s: { cx?: number; cy?: number; payload?: (typeof pts)[number] }) => {
              const p = s.payload!;
              const c = seriesColor(p.policy);
              return (
                <g>
                  <circle cx={s.cx} cy={s.cy} r={14} fill="transparent" />
                  <circle
                    cx={s.cx}
                    cy={s.cy}
                    r={6}
                    fill={p.efficient ? c : 'var(--card)'}
                    stroke={p.efficient ? 'var(--card)' : c}
                    strokeWidth={2}
                  />
                  <text
                    x={(s.cx ?? 0) + 10}
                    y={(s.cy ?? 0) + 4}
                    fontSize={11}
                    fill="var(--foreground)"
                  >
                    {label(p.policy)}
                  </text>
                </g>
              );
            }}
          />
        </ScatterChart>
      </ChartContainer>
    </div>
  );
}

const DIST = [
  { value: 'pnl', label: 'P&L per episode', x: 'P&L, ticks (bin start)', d: 0 },
  { value: 'rms_inventory', label: 'RMS inventory per episode', x: 'RMS inventory, lots', d: 2 },
  {
    value: 'max_inventory',
    label: 'Largest position per episode',
    x: 'Largest position, lots',
    d: 0,
  },
] as const;

function Distribution({ panel, which }: { panel: RiskPanel; which: (typeof DIST)[number] }) {
  const label = useLabel();
  const h = panel.distribution[which.value];
  const names = Object.keys(h.counts);
  const total = h.counts[names[0]].reduce((a, b) => a + b, 0);
  const data = h.bin_start.map((x, i) => ({
    x,
    ...Object.fromEntries(names.map((n) => [n, h.counts[n][i] / total])),
  }));
  const qs = Object.keys(h.quantiles[names[0]]);
  return (
    <>
      <LinePanel
        testId="p4-distribution"
        data={data}
        xKey="x"
        xLabel={which.x}
        yLabel="Share of episodes per bin"
        format={(v) => `${(v * 100).toFixed(0)}%`}
        xFormat={(v) => plain(v, which.d)}
        zero
        series={names.map((n) => ({
          key: n,
          label: label(n),
          color: seriesColor(n),
          dashed: seriesDashed(n),
        }))}
      />
      <div className="mt-3 overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Policy</TableHead>
              {qs.map((q) => (
                <TableHead key={q} className="text-right">
                  {q === 'p50' ? 'median' : `${Number(q.slice(1))}%`}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody className="text-xs">
            {names.map((n) => (
              <TableRow key={n}>
                <TableCell>
                  <PolicyName policy={n} />
                </TableCell>
                {qs.map((q) => (
                  <TableCell key={q} className="text-right font-mono tabular-num">
                    {plain(h.quantiles[n][q], which.value === 'pnl' ? 1 : 2)}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </>
  );
}

export function Phase4RiskPage() {
  const state = useDataResource(loadPhase4Risk);
  const [sel, setSel] = React.useState('a-rand');
  const [risk, setRisk] = React.useState<string>('tail_loss');
  const [dist, setDist] = React.useState<string>('pnl');
  return (
    <Resource state={state} testId="p4-risk">
      {(d) => {
        const key = (p: RiskPanel) => `${p.study}-${p.panel}`;
        const panel = d.panels.find((p) => key(p) === sel) ?? d.panels[0];
        const deg = d.degradation[panel.study];
        const kind = panel.split.startsWith('locked') ? 'confirmatory' : 'validation';
        return (
          <>
            <div className="flex flex-wrap items-center gap-4" data-testid="p4-risk-filters">
              <Choice
                label="Data"
                value={sel}
                onChange={setSel}
                testId="p4-risk-panel"
                options={d.panels.map((p) => ({
                  value: key(p),
                  label: `Study ${p.study.toUpperCase()}, ${p.panel === 'rand' ? 'randomized' : 'nominal'} markets`,
                }))}
              />
              <Choice label="Risk" value={risk} onChange={setRisk} options={RISKS} />
              <Choice
                label="Distribution"
                value={dist}
                onChange={setDist}
                options={DIST}
                testId="p4-risk-dist"
              />
            </div>
            <Panel
              title="Return against risk"
              kind={kind}
              description={`Split ${panel.split}.`}
              footer="Filled dot: no other policy here has both a higher mean and a lower risk."
            >
              <Frontier panel={panel} risk={RISKS.find((r) => r.value === risk) ?? RISKS[0]} />
            </Panel>
            <Panel title={DIST.find((x) => x.value === dist)?.label} kind={kind}>
              <Distribution panel={panel} which={DIST.find((x) => x.value === dist) ?? DIST[0]} />
            </Panel>
            <Panel
              title="From nominal to randomized markets"
              kind={kind}
              description="How much each policy loses when market parameters move away from the nominal ones. Same seeds and regimes."
            >
              <div className="overflow-x-auto">
                <Table data-testid="p4-degradation">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Policy</TableHead>
                      <TableHead className="text-right">Nominal mean</TableHead>
                      <TableHead className="text-right">Randomized mean</TableHead>
                      <TableHead className="text-right">Change</TableHead>
                      <TableHead className="text-right">Nominal worst 5%</TableHead>
                      <TableHead className="text-right">Randomized worst 5%</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="text-xs">
                    {deg.rows.map((r) => (
                      <TableRow key={r.policy}>
                        <TableCell>
                          <PolicyName policy={r.policy} />
                        </TableCell>
                        {[
                          plain(r.nominal),
                          plain(r.randomized),
                          signed(r.change),
                          signed(r.nominal_es5),
                          signed(r.randomized_es5),
                        ].map((v, i) => (
                          <TableCell key={i} className="text-right font-mono tabular-num">
                            {v}
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </Panel>
          </>
        );
      }}
    </Resource>
  );
}
