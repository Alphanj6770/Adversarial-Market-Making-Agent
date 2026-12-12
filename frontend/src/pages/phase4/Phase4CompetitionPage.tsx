import * as React from 'react';
import { percent, plain, seriesColor, signed } from '@/components/phase4/format';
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
import { formatInteger } from '@/data/format';
import { loadPhase4Competition } from '@/data/loaders-phase4';
import { useDataResource } from '@/hooks/use-data';

const RULES = [
  ['mean_wealth', 'Average own P&L', plain],
  ['worst_rival_wealth', 'Own P&L, worst rival', plain],
  ['mean_margin', 'Average lead over the rival', signed],
  ['points', 'Points (win 1, tie ½)', (v: number) => percent(v, 1)],
] as const;

export function Phase4CompetitionPage() {
  const state = useDataResource(loadPhase4Competition);
  const [who, setWho] = React.useState('s5h');
  const [matchup, setMatchup] = React.useState('');
  const label = useLabel();
  return (
    <Resource state={state} testId="p4-competition">
      {(d) => {
        const me = d.names.includes(who) ? who : d.names[0];
        const mine = d.head_to_head.filter((h) => h.a === me);
        const pairs = Object.keys(d.latency);
        const pair = pairs.includes(matchup) ? matchup : pairs[0];
        const [f, r] = pair.split(' vs ');
        const mix = Object.entries(d.game.restricted_equilibrium).filter(([, w]) => w > 0.005);
        const cycle = d.game.longest_best_response_cycle;
        return (
          <>
            <Panel
              title="Own P&L of the row policy against the column policy"
              kind="descriptive"
              description={`Average over both seats in ${d.regimes.length} regimes, ticks per match. The diagonal is self-play.`}
              footer={d.note}
            >
              <HeatTable
                testId="p4-payoff"
                corner="Policy"
                mode="div"
                format={(v) => signed(v)}
                columns={d.names.map((n) => ({ key: n, label: label(n) }))}
                rows={d.names.map((n) => ({
                  key: n,
                  label: (
                    <>
                      <PolicyName policy={n} />
                      {d.unseen.includes(n) ? (
                        <span className="ml-1.5 text-[11px] text-muted-foreground">new rival</span>
                      ) : null}
                    </>
                  ),
                  values: d.names.map((m) => d.payoff[n][m]),
                }))}
              />
            </Panel>

            <Panel
              title="Ranking under three scoring rules"
              kind="descriptive"
              description={
                d.rank_changes_with_rule.length
                  ? `The order depends on the rule for ${d.rank_changes_with_rule.map(label).join(', ')}. The official rule is unknown.`
                  : 'All three rules give the same order.'
              }
            >
              <div className="overflow-x-auto">
                <Table data-testid="p4-ranking">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Policy</TableHead>
                      {RULES.map(([k, l]) => (
                        <TableHead key={k} className="text-right">
                          {l}
                        </TableHead>
                      ))}
                      <TableHead className="text-right">Rank by P&L / lead / points</TableHead>
                      <TableHead className="text-right">Safety failures</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="text-xs">
                    {[...d.ranking]
                      .sort((a, b) => a.rank_mean_wealth - b.rank_mean_wealth)
                      .map((x) => (
                        <TableRow key={x.policy}>
                          <TableCell>
                            <PolicyName policy={x.policy} />
                          </TableCell>
                          {RULES.map(([k, , fmt]) => (
                            <TableCell key={k} className="text-right font-mono tabular-num">
                              {fmt(x[k])}
                            </TableCell>
                          ))}
                          <TableCell className="text-right font-mono tabular-num">
                            {x.rank_mean_wealth} / {x.rank_mean_margin} / {x.rank_points}
                          </TableCell>
                          <TableCell className="text-right font-mono tabular-num">
                            {d.unsafe[x.policy]}
                          </TableCell>
                        </TableRow>
                      ))}
                  </TableBody>
                </Table>
              </div>
            </Panel>

            <Panel
              title={`${label(me)} against each rival`}
              kind="descriptive"
              description="Average lead over the rival in the same match."
              action={
                <Choice
                  label="Policy"
                  value={me}
                  onChange={setWho}
                  testId="p4-h2h-policy"
                  options={d.names.map((n) => ({ value: n, label: label(n) }))}
                />
              }
              footer={<IntervalKey />}
            >
              <IntervalPlot
                testId="p4-h2h"
                unit="ticks per match"
                rows={mine.map((h) => ({
                  key: h.b,
                  label: <PolicyName policy={h.b} />,
                  value: h,
                  color: seriesColor(me),
                  note: `${formatInteger(h.win)} wins, ${formatInteger(h.tie)} ties, ${formatInteger(h.loss)} losses. Own ${signed(h.own)}, rival ${signed(h.theirs)}, own worst 5% ${signed(h.own_es5)}`,
                }))}
              />
            </Panel>

            <Panel
              title="Slower messages"
              kind="descriptive"
              description="Either our bot or the rival gets cancels that arrive 300 ms later, or market data that arrives 20 ms later. Everything else is unchanged."
              action={
                <Choice
                  label="Match"
                  value={pair}
                  onChange={setMatchup}
                  options={pairs.map((p) => ({
                    value: p,
                    label: p.split(' vs ').map(label).join(' against '),
                  }))}
                />
              }
            >
              <div className="overflow-x-auto">
                <Table data-testid="p4-latency">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Who is slower</TableHead>
                      <TableHead className="text-right">{label(f)} P&L</TableHead>
                      <TableHead className="text-right">{label(r)} P&L</TableHead>
                      <TableHead className="text-right">Lead (95% interval)</TableHead>
                      <TableHead className="text-right">{label(f)} wins</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="text-xs">
                    {Object.entries(d.latency[pair]).map(([k, v], i) => (
                      <React.Fragment key={k}>
                        {i === 0 ? (
                          <TableRow>
                            <TableCell className="font-medium">Nobody (reference)</TableCell>
                            <LatencyCells
                              own={v.baseline.own}
                              theirs={v.baseline.theirs}
                              lead={signed(v.baseline.mean)}
                              win={v.baseline.win_frac}
                            />
                          </TableRow>
                        ) : null}
                        <TableRow>
                          <TableCell className="font-medium">
                            {k.endsWith('self') ? label(f) : label(r)},{' '}
                            {k.startsWith('slow_cancel') ? 'cancels' : 'market data'}
                          </TableCell>
                          <LatencyCells
                            own={v.own}
                            theirs={v.theirs}
                            lead={`${signed(v.mean)} [${signed(v.lo)}, ${signed(v.hi)}]`}
                            win={v.win_frac}
                          />
                        </TableRow>
                      </React.Fragment>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </Panel>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <Panel
                title="Three market makers at once"
                kind="descriptive"
                description="Our bot with the tight rival and the improver, in every seat order. Mean own P&L per match."
              >
                <HeatTable
                  testId="p4-three"
                  corner="Our bot"
                  mode="div"
                  format={(v) => signed(v)}
                  columns={[
                    { key: 'me', label: 'Our bot' },
                    { key: 'tight', label: label('tight') },
                    { key: 'improver', label: label('improver') },
                  ]}
                  rows={Object.entries(d.three_way).map(([p, v]) => ({
                    key: p,
                    label: <PolicyName policy={p} />,
                    values: [v[p].mean, v.tight.mean, v.improver.mean],
                  }))}
                />
              </Panel>
              <Panel
                title="Is there a stable choice?"
                kind="descriptive"
                description="Treats this table as a game in which each side picks one of the listed policies."
                footer={d.game.note}
              >
                <ul className="space-y-2 text-xs" data-testid="p4-game">
                  <li>
                    Approximate equilibrium:{' '}
                    {mix.map(([n, w]) => `${label(n)} ${percent(w)}`).join(', ')}. Best gain from
                    deviating: {plain(d.game.its_regret, 2)} ticks.
                  </li>
                  <li>
                    {cycle.length > 1
                      ? `Best responses form a cycle: ${[...cycle, cycle[0]].map(label).join(' → ')}.`
                      : `No cycle of best responses. They end at ${cycle.map(label).join(', ')}.`}
                  </li>
                  <li>
                    {d.dominated.length
                      ? `Never better than some other listed policy: ${d.dominated.map(label).join(', ')}.`
                      : 'No listed policy is dominated.'}
                  </li>
                  <li>
                    If everyone uses {label('s5h')}, the best single switch gains{' '}
                    {plain(d.game.regret_of_pure.s5h, 1)} ticks.
                  </li>
                </ul>
              </Panel>
            </div>
          </>
        );
      }}
    </Resource>
  );
}

function LatencyCells(p: { own: number; theirs: number; lead: string; win: number }) {
  return (
    <>
      <TableCell className="text-right font-mono tabular-num">{signed(p.own)}</TableCell>
      <TableCell className="text-right font-mono tabular-num">{signed(p.theirs)}</TableCell>
      <TableCell className="text-right font-mono tabular-num">{p.lead}</TableCell>
      <TableCell className="text-right font-mono tabular-num">{percent(p.win)}</TableCell>
    </>
  );
}
