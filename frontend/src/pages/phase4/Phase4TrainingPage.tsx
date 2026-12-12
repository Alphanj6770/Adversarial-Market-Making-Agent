import * as React from 'react';
import { LinePanel } from '@/components/phase4/charts';
import { percent, plain, signed } from '@/components/phase4/format';
import { Choice, Panel, Resource, Stat } from '@/components/phase4/kit';
import { Badge } from '@/components/ui/badge';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { formatInteger } from '@/data/format';
import { loadPhase4Training } from '@/data/loaders-phase4';
import { useDataResource } from '@/hooks/use-data';

export function Phase4TrainingPage() {
  const state = useDataResource(loadPhase4Training);
  const [arm, setArm] = React.useState('');
  return (
    <Resource state={state} testId="p4-training">
      {(d) => {
        const a =
          d.arms.find((x) => x.arm === arm) ?? d.arms.find((x) => x.is_champion) ?? d.arms[0];
        const n = a.replicas[0].curve.length;
        const curve = Array.from({ length: n }, (_, i) => ({
          episode: a.replicas[0].curve[i].episode,
          mean: a.replicas.reduce((s, r) => s + r.curve[i].pnl_mean_50, 0) / a.replicas.length,
          ...Object.fromEntries(a.replicas.map((r) => [`r${r.replica}`, r.curve[i].pnl_mean_50])),
        }));
        return (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat label="Training variants" value={formatInteger(d.arms.length)} />
              <Stat
                label="Networks trained"
                value={formatInteger(d.arms.reduce((s, x) => s + x.replicas.length, 0))}
              />
              <Stat
                label="Training time"
                value={`${plain(d.cpu_hours)} h`}
                note="core hours, all networks"
              />
              <Stat
                label="Chosen challenger"
                value={d.champion}
                note={d.champion_form.split(':')[1]}
                testId="p4-champion"
              />
            </div>
            <Panel
              title="One change at a time"
              kind="exploratory"
              description={`Each variant differs from its reference in one respect. J is the selection score: the average of the nominal and the randomized panel on seeds ${d.select_seeds.join('–')}.`}
              footer="Single networks show how much luck of the training seed matters. They could not be selected."
            >
              <div className="overflow-x-auto">
                <Table data-testid="p4-arms">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Variant</TableHead>
                      <TableHead>Question</TableHead>
                      <TableHead>Reference</TableHead>
                      <TableHead className="text-right">Best J</TableHead>
                      <TableHead className="text-right">Against reference</TableHead>
                      <TableHead className="text-right">Single networks, J</TableHead>
                      <TableHead className="text-right">Core hours</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="text-xs">
                    {d.arms.map((x) => (
                      <TableRow key={x.arm}>
                        <TableCell className="font-mono">
                          {x.arm}
                          {x.is_champion ? (
                            <Badge variant="outline" className="ml-1.5 text-[10px]">
                              chosen
                            </Badge>
                          ) : null}
                        </TableCell>
                        <TableCell className="min-w-64 whitespace-normal">{x.question}</TableCell>
                        <TableCell className="font-mono">{x.reference ?? '—'}</TableCell>
                        <TableCell className="text-right font-mono tabular-num">
                          {plain(x.best_J)}
                        </TableCell>
                        <TableCell className="text-right font-mono tabular-num">
                          {signed(x.J_minus_reference)}
                        </TableCell>
                        <TableCell className="text-right font-mono tabular-num">
                          {plain(Math.min(...x.single_J))} to {plain(Math.max(...x.single_J))}
                        </TableCell>
                        <TableCell className="text-right font-mono tabular-num">
                          {plain(x.cpu_hours)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </Panel>
            <Panel
              title={`Learning curve: ${a.arm}`}
              description={d.curve_note}
              action={
                <Choice
                  label="Variant"
                  value={a.arm}
                  onChange={setArm}
                  testId="p4-curve-arm"
                  options={d.arms.map((x) => ({ value: x.arm, label: x.arm }))}
                />
              }
            >
              <LinePanel
                testId="p4-curve"
                data={curve}
                xKey="episode"
                xLabel="Training episode"
                yLabel="Mean P&L of the last 50 training episodes, ticks"
                format={(v) => plain(v, 0)}
                series={[
                  ...a.replicas.map((r) => ({
                    key: `r${r.replica}`,
                    label: `Network ${r.replica + 1}`,
                    color: 'var(--series-other)',
                    width: 1,
                    opacity: 0.7,
                  })),
                  { key: 'mean', label: 'Mean of networks', color: 'var(--series-s5h)' },
                ]}
                legend={false}
              />
              <p className="mt-1 text-xs text-muted-foreground">
                Blue: mean of {a.replicas.length} networks. Grey: each network.
              </p>
            </Panel>
            <Panel
              title="Every form that was scored"
              kind="exploratory"
              description="Frozen policies were scored on the same seeds for comparison."
            >
              <div className="max-h-112 overflow-auto">
                <Table data-testid="p4-forms">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Form</TableHead>
                      <TableHead className="text-right">J</TableHead>
                      <TableHead className="text-right">Nominal mean</TableHead>
                      <TableHead className="text-right">Randomized mean</TableHead>
                      <TableHead className="text-right">Randomized worst 5%</TableHead>
                      <TableHead className="text-right">RMS inventory</TableHead>
                      <TableHead className="text-right">Uptime</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="text-xs">
                    {d.table.map((r) => (
                      <TableRow key={r.name}>
                        <TableCell className="font-mono">
                          {r.name}
                          {r.feasible ? null : (
                            <span className="ml-1.5 text-muted-foreground">outside limits</span>
                          )}
                        </TableCell>
                        {[
                          plain(r.J),
                          plain(r.nominal_mean),
                          plain(r.randomized_mean),
                          signed(r.randomized_es5),
                          plain(r.randomized_rms, 2),
                          percent(r.randomized_uptime),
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
