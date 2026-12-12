import { AlertTriangle, ArrowRight, CheckCircle2 } from 'lucide-react';
import { Link } from 'react-router';
import { plain } from '@/components/phase4/format';
import { ClassBadge, Panel, PolicyName, Resource, Stat } from '@/components/phase4/kit';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { formatInteger } from '@/data/format';
import { loadPhase4Overview } from '@/data/loaders-phase4';
import { useDataResource } from '@/hooks/use-data';

const PANEL_NAMES: Record<string, string> = {
  locked: 'Study A, locked',
  locked_b: 'Study B, locked',
  flow: 'Controlled flow',
  match: 'Matches against rivals',
};

export function Phase4OverviewPage() {
  const state = useDataResource(loadPhase4Overview);
  return (
    <Resource state={state} testId="p4-overview">
      {(d) => {
        const ok = d.headline.severity === 'ok';
        return (
          <>
            <Card
              data-testid="p4-headline"
              className={
                ok
                  ? 'border-status-ok/45 bg-status-ok-bg/35'
                  : 'border-status-warn/45 bg-status-warn-bg/35'
              }
            >
              <CardHeader>
                <div className="flex flex-wrap items-center gap-2">
                  {ok ? (
                    <CheckCircle2 className="size-5 text-status-ok" />
                  ) : (
                    <AlertTriangle className="size-5 text-status-warn" />
                  )}
                  <Badge variant="outline">
                    Deployed: <PolicyName policy={d.decision.deploy} />
                  </Badge>
                </div>
                <CardTitle className="mt-1 text-xl font-semibold tracking-tight">
                  {d.headline.title}
                </CardTitle>
                <CardDescription className="text-sm leading-relaxed text-foreground/90">
                  {d.headline.text}
                </CardDescription>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground">Units: {d.units}</CardContent>
            </Card>

            <section aria-labelledby="p4-answers" className="space-y-3">
              <h2 id="p4-answers" className="text-base font-semibold tracking-tight">
                What Phase 4 asked and found
              </h2>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {d.answers.map((a) => (
                  <Card key={a.question} size="sm" data-testid="p4-answer">
                    <CardHeader>
                      <div className="flex items-start justify-between gap-2">
                        <CardDescription>{a.question}</CardDescription>
                        <ClassBadge kind={a.kind} />
                      </div>
                      <CardTitle className="text-lg">{a.answer}</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2 text-xs leading-relaxed">
                      <p>{a.text}</p>
                      <Link
                        to={a.link}
                        className="inline-flex items-center gap-1 underline underline-offset-4"
                      >
                        See the evidence <ArrowRight className="size-3" />
                      </Link>
                    </CardContent>
                  </Card>
                ))}
              </div>
            </section>

            <Panel
              title="How much was run"
              description="Episodes behind the locked and descriptive panels, and how the sample size was fixed."
              footer={d.sample.note}
              testId="p4-sample"
            >
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                {Object.entries(d.episodes).map(([k, n]) => (
                  <Stat
                    key={k}
                    label={PANEL_NAMES[k] ?? k}
                    value={formatInteger(n)}
                    note="episodes or matches"
                  />
                ))}
                <Stat
                  label="Seeds planned for Study A"
                  value={formatInteger(d.sample.N)}
                  note={`from a paired SD of ${plain(d.sample.pilot_sd, 2)} ticks on pilot seeds`}
                />
                <Stat
                  label="Expected precision"
                  value={`±${plain(d.sample.half_width, 2)} ticks`}
                  note="half-width of the 95% interval"
                />
              </div>
            </Panel>
          </>
        );
      }}
    </Resource>
  );
}
