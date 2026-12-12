import * as React from 'react';
import { LinePanel } from '@/components/phase4/charts';
import { percent, plain, signed } from '@/components/phase4/format';
import { Choice, IntervalKey, IntervalPlot, Panel, Resource } from '@/components/phase4/kit';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { formatInteger } from '@/data/format';
import { loadPhase4Estimators } from '@/data/loaders-phase4';
import { useDataResource } from '@/hooks/use-data';

const SETS: Record<string, string> = {
  random: 'Random behaviour, no rival',
  random_vs_rival: 'Random behaviour, with a rival',
  s4_tuned: 'S4 tuned, no rival',
};
const GROUPS: Record<string, { title: string; text: string }> = {
  s4_terms: {
    title: 'One term of S4 changed at a time',
    text: 'Each row replaces one estimate inside the tuned S4 and keeps everything else.',
  },
  s5h_inputs: {
    title: 'What the learned policy relies on',
    text: 'One group of inputs of the frozen S5H is replaced by its training average. This shows what this network uses, not what a network trained without the group would earn.',
  },
  s5h_actions: {
    title: 'Choices the learned policy needs',
    text: 'One group of choices is taken away from the frozen S5H. A later audit found that in this run the policy could still return to a removed choice when S4 asked for it. With that corrected, in normal markets, removing the width choices costs 2.3 ticks instead of 0.9, the forecast choices cost 1.4 instead of gaining 0.4, and the S2 family costs 6.8 instead of 5.6. The table shows the published values.',
  },
  glft: {
    title: 'Closed-form quotes and risk aversion',
    text: 'The textbook inventory solution against S4, at three levels of risk aversion.',
  },
  size: {
    title: 'Quoting more than one lot',
    text: 'S2 with larger orders on the side that adds risk, the side that reduces it, or both.',
  },
};
const MODEL_COLORS = ['var(--series-s5h)', 'var(--series-p4)', 'var(--series-s4t)'];

function Cells({ values }: { values: string[] }) {
  return values.map((v, i) => (
    <TableCell key={i} className="text-right font-mono tabular-num">
      {v}
    </TableCell>
  ));
}

export function Phase4EstimatorsPage() {
  const state = useDataResource(loadPhase4Estimators);
  const [set, setSet] = React.useState('random');
  const [market, setMarket] = React.useState('stress');
  return (
    <Resource state={state} testId="p4-estimators">
      {(d) => {
        const key = set in d.fill ? set : Object.keys(d.fill)[0];
        const fill = d.fill[key];
        const shown = fill.models.filter((m) => !m.id.startsWith('refill'));
        const queue = d.queue[key];
        const joint = d.joint[key];
        const inc = d.incidence[key];
        const fit = d.intensity[key] ?? d.intensity.random;
        const econ = d.economic.panels[market];
        return (
          <>
            <div className="flex flex-wrap items-center gap-4">
              <Choice
                label="Held-out episodes"
                value={key}
                onChange={setSet}
                testId="p4-est-set"
                options={Object.keys(d.fill).map((k) => ({ value: k, label: SETS[k] ?? k }))}
              />
              <Choice
                label="Markets for the P&L tests"
                value={market}
                onChange={setMarket}
                options={[
                  { value: 'stress', label: 'Randomized' },
                  { value: 'none', label: 'Nominal' },
                ]}
              />
            </div>
            <Panel
              title="Are predicted fill chances right?"
              kind="exploratory"
              description={`Each point is a tenth of ${formatInteger(fill.n)} quote windows of ${d.window_s} s. On the dashed line the prediction equals what happened. Fitted on seeds ${d.fit_seeds.join('–')}, judged on ${d.holdout_seeds.join('–')}.`}
            >
              <LinePanel
                testId="p4-calibration"
                data={mergeDeciles(shown)}
                xKey="x"
                xLabel="Predicted chance of a fill"
                yLabel="Observed share of windows with a fill"
                format={(v) => percent(v)}
                xFormat={(v) => percent(v, 1)}
                zero
                series={[
                  {
                    key: 'ideal',
                    label: 'Perfect calibration',
                    color: 'var(--muted-foreground)',
                    width: 1.5,
                    dashed: true,
                  },
                  ...shown.map((m, i) => ({
                    key: m.id,
                    label: m.label,
                    color: MODEL_COLORS[i] ?? 'var(--series-other)',
                    dots: true,
                  })),
                ]}
              />
              <div className="mt-3 overflow-x-auto">
                <Table data-testid="p4-fill-table">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Model</TableHead>
                      <TableHead className="text-right">Brier score</TableHead>
                      <TableHead className="text-right">Difference (95% interval)</TableHead>
                      <TableHead className="text-right">Log loss</TableHead>
                      <TableHead className="text-right">Calibration error</TableHead>
                      <TableHead className="text-right">Predicted / observed</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="text-xs">
                    {fill.models.map((m) => (
                      <TableRow key={m.id}>
                        <TableCell className="font-medium">{m.label}</TableCell>
                        <Cells
                          values={[
                            plain(m.brier, 5),
                            m.brier_difference
                              ? `${signed(m.brier_difference.mean, 5)} [${signed(m.brier_difference.lo, 5)}, ${signed(m.brier_difference.hi, 5)}]`
                              : 'reference',
                            plain(m.log_loss, 4),
                            percent(m.ece, 2),
                            `${percent(m.mean_predicted, 1)} / ${percent(m.observed, 1)}`,
                          ]}
                        />
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </Panel>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <Panel
                title="Queue position"
                kind="exploratory"
                hidden
                description="Estimated lots ahead of our order against the exact number at the venue."
              >
                <Table data-testid="p4-queue">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Estimate</TableHead>
                      <TableHead className="text-right">Mean error, lots</TableHead>
                      <TableHead className="text-right">Bias</TableHead>
                      <TableHead className="text-right">Within half a lot</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="text-xs">
                    {(
                      [
                        ['Tracked from public messages', queue.tracked],
                        ['Displayed size only', queue.displayed],
                      ] as const
                    ).map(([n, q]) => (
                      <TableRow key={n}>
                        <TableCell className="font-medium">{n}</TableCell>
                        <Cells values={[plain(q.mae, 2), signed(q.bias, 2), percent(q.exact)]} />
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
                <p className="mt-2 text-xs text-muted-foreground">
                  Average true queue {plain(queue.mean_true, 1)} lots. The tracker has an estimate
                  for {percent(queue.coverage)} of kept orders.
                </p>
              </Panel>
              <Panel
                title="Filled or cancelled first?"
                kind="exploratory"
                description="Share of orders with each outcome by age. Ignoring cancels overstates the chance of a fill."
              >
                <LinePanel
                  data={inc.grid_s.map((t, i) => ({
                    t,
                    fill: inc.fill[i],
                    cancel: inc.cancel[i],
                    naive: inc.naive_fill_share[i],
                  }))}
                  xKey="t"
                  xLabel="Order age, seconds"
                  yLabel={`Share of ${formatInteger(inc.orders)} orders`}
                  format={(v) => percent(v)}
                  zero
                  height={220}
                  series={[
                    { key: 'fill', label: 'Filled', color: 'var(--series-s5h)', dots: true },
                    { key: 'cancel', label: 'Cancelled', color: 'var(--series-s4t)', dots: true },
                    {
                      key: 'naive',
                      label: 'Filled, cancels ignored',
                      color: 'var(--series-other)',
                      dashed: true,
                    },
                  ]}
                />
              </Panel>
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <Panel
                title="Do bid and ask fill together?"
                kind="exploratory"
                description="Windows with both quotes working. S4 assumes they never fill together, which overstates its inventory cost."
              >
                {joint ? (
                  <Table data-testid="p4-joint">
                    <TableBody className="text-xs">
                      {(
                        [
                          ['Windows with both quotes', formatInteger(joint.n)],
                          [
                            'Bid filled / ask filled',
                            `${percent(joint.bid, 2)} / ${percent(joint.ask, 2)}`,
                          ],
                          ['Both filled', percent(joint.both, 3)],
                          [
                            'Both, if the sides were independent',
                            `${percent(joint.independent, 3)}`,
                          ],
                          [
                            'Covariance given the model (95% interval)',
                            `${signed(joint.covariance.mean, 5)} [${signed(joint.covariance.lo, 5)}, ${signed(joint.covariance.hi, 5)}]`,
                          ],
                          [
                            "S4's cost overstated by, ticks per window",
                            plain(joint.overstated_cost_ticks, 5),
                          ],
                        ] as const
                      ).map(([n, v]) => (
                        <TableRow key={n}>
                          <TableCell className="font-medium whitespace-normal">{n}</TableCell>
                          <Cells values={[v]} />
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    No window had both quotes working in two or more seeds.
                  </p>
                )}
              </Panel>
              <Panel
                title="How much of a larger order trades?"
                kind="exploratory"
                description="S2 with more than one lot. Share of orders that traded at least 1, 2 or 3 lots before they ended."
              >
                <div className="overflow-x-auto">
                  <Table data-testid="p4-sizes">
                    <TableHeader>
                      <TableRow>
                        <TableHead>Lots to add / reduce</TableHead>
                        <TableHead className="text-right">Order</TableHead>
                        <TableHead className="text-right">≥1</TableHead>
                        <TableHead className="text-right">≥2</TableHead>
                        <TableHead className="text-right">≥3</TableHead>
                        <TableHead className="text-right">Cut short</TableHead>
                        <TableHead className="text-right">Orders</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody className="text-xs">
                      {d.sizes.map((r) => (
                        <TableRow key={`${r.policy}-${r.order_lots}`}>
                          <TableCell className="font-medium">
                            {r.policy.replace('size:', '').replace('-', ' / ')}
                          </TableCell>
                          <Cells
                            values={[
                              `${r.order_lots} ${r.order_lots === 1 ? 'lot' : 'lots'}`,
                              ...[0, 1, 2].map((i) => percent(r.at_least[i])),
                              percent(r.partial_share),
                              formatInteger(r.orders),
                            ]}
                          />
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
                <p className="mt-2 text-xs text-muted-foreground">
                  Cut short: the order traded, but not completely.
                </p>
              </Panel>
            </div>

            <Panel
              title="Can public data predict a losing fill?"
              kind="exploratory"
              description={`A fill loses when the midpoint ${d.toxicity.horizon_s} seconds later moves against it by more than the forecast said. ${percent(d.toxicity.prevalence, 1)} of ${formatInteger(d.toxicity.events_holdout)} held-out fills did.`}
              footer="A precision-recall area equal to the base rate means no information. A negative Brier difference is an improvement over always predicting the base rate."
            >
              <div className="overflow-x-auto">
                <Table data-testid="p4-toxicity">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Score</TableHead>
                      <TableHead className="text-right">Precision-recall area</TableHead>
                      <TableHead className="text-right">Brier difference (95% interval)</TableHead>
                      <TableHead className="text-right">Log loss</TableHead>
                      <TableHead className="text-right">Rank correlation with the loss</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="text-xs">
                    {d.toxicity.models.map((m) => (
                      <TableRow key={m.id}>
                        <TableCell className="font-medium">{m.label}</TableCell>
                        <Cells
                          values={[
                            plain(m.pr_area, 3),
                            m.brier_minus_constant
                              ? `${signed(m.brier_minus_constant.mean, 4)} [${signed(m.brier_minus_constant.lo, 4)}, ${signed(m.brier_minus_constant.hi, 4)}]`
                              : 'reference',
                            plain(m.log_loss, 4),
                            signed(m.rank_corr_with_loss, 3),
                          ]}
                        />
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </Panel>

            {Object.entries(GROUPS).map(([g, t]) => {
              const rows = econ.filter((r) => r.group === g && r.vs_reference);
              const ref = rows[0]?.reference;
              return (
                <Panel
                  key={g}
                  title={t.title}
                  kind="exploratory"
                  description={`${t.text} Change in mean P&L against "${d.labels[ref] ?? ref}".`}
                  footer={<IntervalKey />}
                >
                  <IntervalPlot
                    testId={`p4-econ-${g}`}
                    unit="ticks per episode"
                    rows={rows.map((r) => ({
                      key: r.id,
                      label: d.labels[r.id] ?? r.id,
                      value: r.vs_reference!,
                      note: `mean ${plain(r.mean)}, J ${plain(r.J)}, RMS inventory ${plain(r.rms, 2)}, uptime ${percent(r.uptime)}`,
                    }))}
                  />
                </Panel>
              );
            })}

            <Panel
              title="Fill rate by distance"
              kind="exploratory"
              description={`The closed-form benchmark assumes fills arrive at rate A·exp(−k·distance). Fitted A = ${plain(fit.A, 2)} per second, k = ${plain(fit.k, 2)} per tick (standard error ${plain(fit.fit.se_k, 2)}, ${formatInteger(fit.fit.fills)} fills).`}
            >
              <LinePanel
                data={fit.holdout.map((r) => ({
                  delta: r.delta,
                  observed: r.observed_rate,
                  predicted: r.predicted_rate,
                }))}
                xKey="delta"
                xLabel="Distance from the midpoint, ticks"
                yLabel="Fills per second of exposure, held-out episodes"
                format={(v) => plain(v, 2)}
                zero
                height={220}
                series={[
                  { key: 'observed', label: 'Observed', color: 'var(--series-s5h)', dots: true },
                  {
                    key: 'predicted',
                    label: 'Fitted curve',
                    color: 'var(--series-other)',
                    dashed: true,
                  },
                ]}
              />
            </Panel>
          </>
        );
      }}
    </Resource>
  );
}

/** Rows for one chart of several curves: a model has a value only at its own ten predictions; nothing is interpolated. */
function mergeDeciles(
  models: { id: string; deciles: { predicted: number; observed: number }[] }[],
): Record<string, number | null>[] {
  const xs = new Set([0, ...models.flatMap((m) => m.deciles.map((p) => p.predicted))]);
  return [...xs]
    .sort((a, b) => a - b)
    .map((x) => ({
      x,
      ideal: x,
      ...Object.fromEntries(
        models.map((m) => [m.id, m.deciles.find((p) => p.predicted === x)?.observed ?? null]),
      ),
    }));
}
