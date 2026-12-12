import { Eye, EyeOff } from 'lucide-react';
import { Panel, Resource } from '@/components/phase4/kit';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { loadPhase4Strategy } from '@/data/loaders-phase4';
import { useDataResource } from '@/hooks/use-data';

export function Phase4StrategyPage() {
  const state = useDataResource(loadPhase4Strategy);
  return (
    <Resource state={state} testId="p4-strategy">
      {(d) => (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Card data-testid="p4-observed">
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Eye className="size-4" /> What the agent sees
                </CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="list-disc space-y-1 pl-4 text-xs">
                  {d.observed.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </CardContent>
            </Card>
            <Card
              data-testid="p4-hidden"
              data-hidden-info
              className="border border-dashed border-foreground/35 ring-0"
            >
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <EyeOff className="size-4" /> What only the evaluation sees
                </CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="list-disc space-y-1 pl-4 text-xs">
                  {d.hidden.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          </div>
          {d.items.map((i) => (
            <Panel key={i.id} title={i.title} testId={`p4-math-${i.id}`}>
              <pre className="overflow-x-auto rounded-md bg-muted px-3 py-2 font-mono text-xs">
                {i.formula}
              </pre>
              <p className="mt-2 max-w-prose text-sm">{i.text}</p>
              {i.parameters.length ? (
                <dl className="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-xs">
                  {i.parameters.map((p) => (
                    <div key={p.name} className="flex gap-1.5">
                      <dt className="text-muted-foreground">{p.name}</dt>
                      <dd className="font-mono">
                        {typeof p.value === 'number' ? Number(p.value.toPrecision(4)) : p.value}
                      </dd>
                    </div>
                  ))}
                </dl>
              ) : null}
            </Panel>
          ))}
        </>
      )}
    </Resource>
  );
}
