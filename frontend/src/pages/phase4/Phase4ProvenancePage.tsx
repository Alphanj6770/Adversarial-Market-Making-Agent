import { plain } from '@/components/phase4/format';
import { Panel, PolicyName, Resource, Stat } from '@/components/phase4/kit';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { formatInteger } from '@/data/format';
import { loadPhase4Provenance } from '@/data/loaders-phase4';
import { useDataResource } from '@/hooks/use-data';

export function Phase4ProvenancePage() {
  const state = useDataResource(loadPhase4Provenance);
  return (
    <Resource state={state} testId="p4-provenance">
      {(d) => (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Locked at" value={<span className="text-sm">{d.lock.locked_at}</span>} />
            <Stat
              label="Commit"
              value={<span className="font-mono text-sm">{d.lock.git_sha.slice(0, 12)}</span>}
              note={d.lock.git_dirty ? 'uncommitted changes' : 'clean working tree'}
            />
            <Stat label="Sealed files" value={formatInteger(d.sealed_files)} note="SHA-256 each" />
            <Stat
              label="Never opened"
              value={d.lock.stays_closed.length ? d.lock.stays_closed.join(', ') : 'none'}
              note="locked splits"
            />
          </div>
          <Panel
            title="Which seeds were used for what"
            description="No range overlaps another one or any earlier phase."
          >
            <Table data-testid="p4-splits">
              <TableHeader>
                <TableRow>
                  <TableHead>Split</TableHead>
                  <TableHead>Seeds</TableHead>
                  <TableHead>Use</TableHead>
                  <TableHead>State</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="text-xs">
                {d.splits.map((s) => (
                  <TableRow key={s.name}>
                    <TableCell className="font-mono">{s.name}</TableCell>
                    <TableCell className="font-mono tabular-num">{s.range.join('–')}</TableCell>
                    <TableCell>{s.class}</TableCell>
                    <TableCell>{s.state}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Panel>
          <Panel
            title="Openings of validation and locked seeds"
            description="Append-only record. A validation split belongs to the code and policies named by its stamp, and a locked split to one lock. Neither can be opened again for anything else."
          >
            <Table data-testid="p4-spent">
              <TableHeader>
                <TableRow>
                  <TableHead>Split</TableHead>
                  <TableHead>Kind</TableHead>
                  <TableHead>Opened at</TableHead>
                  <TableHead className="text-right">Episodes</TableHead>
                  <TableHead>Stamp</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="text-xs">
                {d.spent.map((s) => (
                  <TableRow key={`${s.split}-${s.stamp}`}>
                    <TableCell className="font-mono">{s.split}</TableCell>
                    <TableCell>{s.kind}</TableCell>
                    <TableCell className="font-mono">{s.opened_at}</TableCell>
                    <TableCell className="text-right font-mono tabular-num">
                      {formatInteger(s.episodes)}
                    </TableCell>
                    <TableCell className="font-mono">{s.stamp.slice(0, 12)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Panel>
          <Panel
            title="Decision time"
            description={`Microseconds per decision on ${d.timing.host}. The limit is ${formatInteger(d.lock.gate.p99_us)} at the 99th percentile.`}
          >
            <Table data-testid="p4-timing">
              <TableHeader>
                <TableRow>
                  <TableHead>Policy</TableHead>
                  <TableHead className="text-right">Median</TableHead>
                  <TableHead className="text-right">95%</TableHead>
                  <TableHead className="text-right">99%</TableHead>
                  <TableHead className="text-right">Largest</TableHead>
                  <TableHead className="text-right">Decisions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody className="text-xs">
                {Object.entries(d.timing.decision).map(([n, t]) => (
                  <TableRow key={n}>
                    <TableCell>
                      <PolicyName policy={n} />
                    </TableCell>
                    {[t.p50_us, t.p95_us, t.p99_us, t.max_us].map((v, i) => (
                      <TableCell key={i} className="text-right font-mono tabular-num">
                        {plain(v, 0)}
                      </TableCell>
                    ))}
                    <TableCell className="text-right font-mono tabular-num">
                      {formatInteger(t.n)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Panel>
          <Panel title="Hashes" description="Pinned before the locked seeds were opened.">
            <dl className="grid grid-cols-1 gap-2 text-xs md:grid-cols-2">
              {[
                ['code', d.lock.code_hash],
                ['configuration', d.lock.config_hash],
                ...Object.entries(d.lock.bundles).map(([k, v]) => [`policy ${k}`, v]),
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3 border-b border-border/60 py-1">
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd className="truncate font-mono" title={v}>
                    {v.slice(0, 24)}
                  </dd>
                </div>
              ))}
            </dl>
          </Panel>
        </>
      )}
    </Resource>
  );
}
