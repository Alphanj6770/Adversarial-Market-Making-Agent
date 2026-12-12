import * as React from 'react';
import { EyeOff } from 'lucide-react';
import { DataErrorAlert } from '@/components/data-error-alert';
import { Badge } from '@/components/ui/badge';
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Skeleton } from '@/components/ui/skeleton';
import { niceLinearTicks } from '@/data/format';
import type { EvidenceClass, P4Interval, Phase4Index } from '@/data/schemas-phase4';
import type { DataState } from '@/hooks/use-data';
import { seriesColor, shade, signed } from './format';
import { LabelsContext } from './labels';

// ------------------------------------------------------------------ policy names from the index file
const NO_LABELS: Phase4Index['labels'] = {};

export function LabelsProvider({
  labels,
  children,
}: {
  labels: Phase4Index['labels'] | null;
  children: React.ReactNode;
}) {
  return <LabelsContext.Provider value={labels ?? NO_LABELS}>{children}</LabelsContext.Provider>;
}

export function PolicyName({ policy }: { policy: string }) {
  const labels = React.useContext(LabelsContext);
  return (
    <span
      className="inline-flex items-center gap-1.5 whitespace-nowrap"
      title={labels[policy]?.description}
    >
      <span
        aria-hidden="true"
        className="size-2.5 shrink-0 rounded-full"
        style={{ background: seriesColor(policy) }}
      />
      <span className="font-medium">{labels[policy]?.label ?? policy}</span>
    </span>
  );
}

// ------------------------------------------------------------------ evidence class and hidden information
const CLASS_TEXT: Record<EvidenceClass, { label: string; help: string; cls: string }> = {
  confirmatory: {
    label: 'Confirmatory',
    help: 'Locked seeds, opened once, rule fixed before the run.',
    cls: 'border-learned/50 bg-learned-muted text-foreground',
  },
  validation: {
    label: 'Validation',
    help: 'Decides whether the locked seeds may be opened. Read once per study.',
    cls: 'border-border bg-muted text-foreground',
  },
  exploratory: {
    label: 'Exploratory',
    help: 'Many comparisons on pilot seeds. Suggests ideas; proves nothing.',
    cls: 'border-status-warn/45 bg-status-warn-bg text-foreground',
  },
  descriptive: {
    label: 'Descriptive',
    help: 'Opened once under the lock, but no decision rests on it.',
    cls: 'border-border bg-card text-muted-foreground',
  },
};

export function ClassBadge({ kind }: { kind: EvidenceClass }) {
  const c = CLASS_TEXT[kind];
  return (
    <Badge
      variant="outline"
      className={`text-[11px] ${c.cls}`}
      title={c.help}
      data-testid={`class-${kind}`}
    >
      {c.label}
    </Badge>
  );
}

/** Marks numbers that use simulator-only truth. Visually distinct on purpose: the deployed agent never has them. */
export function HiddenBadge() {
  return (
    <Badge
      variant="outline"
      className="border-dashed border-foreground/50 bg-transparent text-[11px] text-foreground"
      data-testid="hidden-info"
      title="Uses the hidden true value or the trader's type. Only the evaluation sees this."
    >
      <EyeOff className="size-3" />
      Hidden from the agent
    </Badge>
  );
}

export function Panel({
  title,
  description,
  kind,
  hidden = false,
  action,
  footer,
  testId,
  children,
}: {
  title: React.ReactNode;
  description?: React.ReactNode;
  kind?: EvidenceClass;
  hidden?: boolean;
  action?: React.ReactNode;
  footer?: React.ReactNode;
  testId?: string;
  children: React.ReactNode;
}) {
  return (
    <Card
      data-testid={testId}
      data-hidden-info={hidden || undefined}
      className={hidden ? 'border border-dashed border-foreground/35 ring-0' : undefined}
    >
      <CardHeader className="border-b">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>{title}</CardTitle>
            {kind ? <ClassBadge kind={kind} /> : null}
            {hidden ? <HiddenBadge /> : null}
          </div>
          {description ? <CardDescription>{description}</CardDescription> : null}
        </div>
        {action ? <CardAction>{action}</CardAction> : null}
      </CardHeader>
      <CardContent className="min-w-0 pt-2">{children}</CardContent>
      {footer ? (
        <CardFooter className="text-xs text-muted-foreground">
          <div>{footer}</div>
        </CardFooter>
      ) : null}
    </Card>
  );
}

// ------------------------------------------------------------------ loading and choice
export function Resource<T>({
  state,
  testId,
  children,
}: {
  state: DataState<T>;
  testId: string;
  children: (data: T) => React.ReactNode;
}) {
  if (state.status === 'error') {
    return <DataErrorAlert error={state.error} onRetry={state.reload} />;
  }
  if (state.status === 'loading') {
    return (
      <div className="space-y-5" data-testid={`${testId}-loading`}>
        <Skeleton className="h-28 w-full rounded-xl" />
        <Skeleton className="h-80 w-full rounded-xl" />
      </div>
    );
  }
  return (
    <div className="space-y-6" data-testid={testId}>
      {children(state.data)}
    </div>
  );
}

export function Choice({
  label,
  value,
  options,
  onChange,
  testId,
}: {
  label: string;
  value: string;
  options: readonly { value: string; label: string }[];
  onChange: (v: string) => void;
  testId?: string;
}) {
  return (
    <label className="flex items-center gap-2 text-xs">
      <span className="text-muted-foreground">{label}</span>
      <Select value={value} onValueChange={(v) => v && onChange(v)}>
        <SelectTrigger size="sm" className="text-xs" data-testid={testId} aria-label={label}>
          <SelectValue>{options.find((o) => o.value === value)?.label ?? value}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          {options.map((o) => (
            <SelectItem key={o.value} value={o.value} className="text-xs">
              {o.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </label>
  );
}

// ------------------------------------------------------------------ interval plot
export interface IntervalRow {
  key: string;
  label: React.ReactNode;
  value: Pick<P4Interval, 'mean' | 'lo' | 'hi'>;
  color?: string;
  note?: React.ReactNode;
}

/** Estimates with intervals on one shared axis. Every number is also printed, so nothing depends on the drawing. */
export function IntervalPlot({
  rows,
  unit,
  decimals = 1,
  testId,
}: {
  rows: IntervalRow[];
  unit: string;
  decimals?: number;
  testId?: string;
}) {
  const { domain, ticks } = niceLinearTicks(
    Math.min(...rows.map((r) => r.value.lo)),
    Math.max(...rows.map((r) => r.value.hi)),
    { includeZero: true },
  );
  const span = domain[1] - domain[0];
  const x = (v: number) => `${((v - domain[0]) / span) * 100}%`;
  const places = Math.max(0, Math.ceil(-Math.log10(ticks[1] - ticks[0])));
  return (
    <div
      className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 text-xs sm:grid-flow-row-dense sm:grid-cols-[minmax(8rem,auto)_minmax(9rem,1fr)_auto]"
      data-testid={testId}
    >
      {rows.map((r) => {
        const sure = r.value.lo > 0 || r.value.hi < 0;
        const color = r.color ?? 'var(--foreground)';
        return (
          <React.Fragment key={r.key}>
            <div className="flex flex-col justify-center pt-2 sm:col-start-1 sm:min-h-9 sm:border-b sm:border-border/60 sm:py-1">
              <div>{r.label}</div>
              {r.note ? <div className="text-[11px] text-muted-foreground">{r.note}</div> : null}
            </div>
            <div className="flex items-center justify-end pt-2 font-mono whitespace-nowrap tabular-num sm:col-start-3 sm:border-b sm:border-border/60 sm:pt-0">
              <span className="font-semibold">{signed(r.value.mean, decimals)}</span>
              <span className="ml-2 text-muted-foreground">
                [{signed(r.value.lo, decimals)}, {signed(r.value.hi, decimals)}]
              </span>
            </div>
            <div
              className="relative col-span-2 min-h-7 border-b border-border/60 sm:col-span-1 sm:col-start-2"
              title={`${signed(r.value.mean, decimals)} ${unit} (${signed(r.value.lo, decimals)} to ${signed(r.value.hi, decimals)})`}
            >
              {ticks.map((t) => (
                <span
                  key={t}
                  aria-hidden="true"
                  className={`absolute inset-y-0 w-px ${t === 0 ? 'bg-foreground/60' : 'bg-border/60'}`}
                  style={{ left: x(t) }}
                />
              ))}
              <span
                aria-hidden="true"
                className="absolute top-1/2 h-0.5 -translate-y-1/2 rounded-full"
                style={{
                  left: x(r.value.lo),
                  width: `max(2px, ${((r.value.hi - r.value.lo) / span) * 100}%)`,
                  background: color,
                  opacity: sure ? 1 : 0.55,
                }}
              />
              <span
                aria-hidden="true"
                className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-card"
                style={{
                  left: x(r.value.mean),
                  background: sure ? color : 'var(--card)',
                  border: sure ? undefined : `2px solid ${color}`,
                }}
              />
            </div>
          </React.Fragment>
        );
      })}
      <div
        className="relative col-span-2 h-5 font-mono text-[10px] text-muted-foreground sm:col-span-1 sm:col-start-2"
        aria-hidden="true"
      >
        {ticks.map((t) => (
          <span key={t} className="absolute top-1 -translate-x-1/2" style={{ left: x(t) }}>
            {t.toFixed(places)}
          </span>
        ))}
      </div>
      <div className="col-span-2 pt-1 text-right text-[11px] text-muted-foreground sm:col-span-1 sm:col-start-3">
        {unit}
      </div>
    </div>
  );
}

export function IntervalKey() {
  return (
    <span>
      Filled dot: the interval excludes zero. Open dot: it does not, so the sign is not established.
    </span>
  );
}

// ------------------------------------------------------------------ shaded table
export function HeatTable({
  corner,
  columns,
  rows,
  mode,
  format,
  testId,
}: {
  corner: string;
  columns: { key: string; label: React.ReactNode; title?: string }[];
  rows: { key: string; label: React.ReactNode; title?: string; values: (number | null)[] }[];
  mode: 'seq' | 'div';
  format: (v: number | null) => string;
  testId?: string;
}) {
  const all = rows.flatMap((r) => r.values.filter((v): v is number => v !== null));
  const max = Math.max(1e-12, ...all.map(Math.abs));
  return (
    <div className="overflow-x-auto" data-testid={testId}>
      <table className="w-full border-separate border-spacing-0.5 text-xs">
        <thead>
          <tr>
            <th className="px-2 py-1.5 text-left align-bottom font-medium text-muted-foreground">
              {corner}
            </th>
            {columns.map((c) => (
              <th
                key={c.key}
                title={c.title}
                className="min-w-16 px-2 py-1.5 text-right align-bottom font-medium"
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key}>
              <th title={r.title} className="px-2 py-1.5 text-left font-normal whitespace-nowrap">
                {r.label}
              </th>
              {r.values.map((v, i) => (
                <td
                  key={columns[i].key}
                  className="rounded-sm px-2 py-1.5 text-right font-mono tabular-num"
                  style={{ background: shade(v, max, mode) }}
                >
                  {format(v)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Stat({
  label,
  value,
  note,
  testId,
}: {
  label: string;
  value: React.ReactNode;
  note?: React.ReactNode;
  testId?: string;
}) {
  return (
    <div className="rounded-lg border bg-card p-3" data-testid={testId}>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-0.5 text-xl font-semibold tracking-tight">{value}</div>
      {note ? <div className="mt-0.5 text-[11px] text-muted-foreground">{note}</div> : null}
    </div>
  );
}
