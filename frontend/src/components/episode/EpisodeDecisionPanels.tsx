import { ArrowDown, ArrowRight, ArrowUp, Check, ShieldCheck, ShieldX } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { getBehaviourColor } from '@/data/behaviour-groups';
import { formatFixed, formatInteger, formatPnl, formatSignedPnl } from '@/data/format';
import type { EpisodeDecision, EpisodeFill } from '@/data/schemas';

interface DecisionPanelProps {
  title?: string;
  policyName: string;
  decision: EpisodeDecision;
  decisionIndex: number;
  behaviourLabels: Record<string, string>;
}

export function DecisionDetailPanel({
  title = 'Decision & quote explanation',
  policyName,
  decision,
  decisionIndex,
  behaviourLabels,
}: DecisionPanelProps) {
  const rl = decision.rlChoice;
  const s4 = decision.s4Choice;
  const steps = decision.quoteSteps;

  const maxAbsScore = rl ? Math.max(...rl.options.map((o) => Math.abs(o.score)), 0.05) : 1;

  return (
    <Card data-testid={`decision-panel-${policyName}`}>
      <CardHeader className="border-b pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="text-sm">{title}</CardTitle>
            <CardDescription className="font-mono text-[11px]">
              {policyName} · decision #{decisionIndex} · t = {formatFixed(decision.t_s, 2)} s (
              {formatInteger(decision.t)} &micro;s)
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 font-mono text-[11px]">
            <Badge variant="outline">q = {decision.q} lots</Badge>
            <Badge variant="outline">
              U = [{decision.U ? `${decision.U[0]}, ${decision.U[1]}` : '—'}]
            </Badge>
            {decision.paused ? <Badge variant="destructive">Paused</Badge> : null}
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-4 pt-3 text-xs">
        {/* Gate & actions */}
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border bg-muted/35 px-2.5 py-1.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-medium text-muted-foreground">Gate:</span>
            {decision.gate.length === 0 ? (
              <Badge
                variant="outline"
                className="border-status-ok/40 bg-status-ok-bg text-status-ok"
              >
                <ShieldCheck className="size-3" />
                Clear
              </Badge>
            ) : (
              decision.gate.map((reason) => (
                <Badge
                  key={reason}
                  variant="outline"
                  className="border-status-warn/45 bg-status-warn-bg font-mono text-status-warn"
                >
                  <ShieldX className="size-3" />
                  {reason}
                </Badge>
              ))
            )}
          </div>
          <div className="font-mono text-[11px] text-muted-foreground">
            acts: {decision.acts.length > 0 ? decision.acts.join(', ') : 'none'}
          </div>
        </div>

        {/* Phase 3 RL options */}
        {rl ? (
          <div className="space-y-3" data-testid="rl-choice-section">
            <div
              className={`rounded-md border px-3 py-2 text-xs font-medium ${
                rl.overridesIncumbent
                  ? 'border-learned/50 bg-learned-muted/60 text-foreground'
                  : 'border-border bg-muted/40 text-muted-foreground'
              }`}
              data-testid="rl-override-sentence"
            >
              {rl.overridesIncumbent ? (
                <span>
                  Changed S4&apos;s quote to:{' '}
                  <strong className="text-foreground">
                    {behaviourLabels[rl.action] ?? rl.action}
                  </strong>
                </span>
              ) : (
                <span>Kept S4&apos;s quote ({behaviourLabels[rl.action] ?? rl.action})</span>
              )}
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                <span>Legal behaviour options</span>
                <span className="font-mono">{rl.scoreKind.replace(/_/g, ' ')} (ticks)</span>
              </div>

              <div className="space-y-1.5">
                {rl.options.map((opt) => {
                  const pct = Math.min((Math.abs(opt.score) / maxAbsScore) * 100, 100);
                  const neg = opt.score < 0;
                  const humanLabel = behaviourLabels[opt.action] ?? opt.action;
                  const barColor = opt.chosen
                    ? getBehaviourColor(opt.action)
                    : 'var(--muted-foreground)';

                  return (
                    <div
                      key={opt.action}
                      className={`rounded-md border px-2 py-1.5 ${
                        opt.chosen ? 'border-learned/60 bg-learned-muted/35' : 'border-border/70'
                      }`}
                      data-testid={`rl-option-${opt.action}`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                          <Tooltip>
                            <TooltipTrigger
                              render={
                                <span className="cursor-help truncate font-medium text-foreground underline decoration-dotted underline-offset-4" />
                              }
                            >
                              {humanLabel}
                            </TooltipTrigger>
                            <TooltipContent className="font-mono text-xs">
                              {opt.action}
                            </TooltipContent>
                          </Tooltip>
                          {opt.chosen ? (
                            <Badge className="h-4 bg-learned px-1.5 text-[10px] text-white dark:text-slate-950">
                              <Check className="size-2.5" />
                              Chosen
                            </Badge>
                          ) : null}
                          {opt.isIncumbent ? (
                            <Badge variant="outline" className="h-4 px-1.5 font-mono text-[10px]">
                              S4
                            </Badge>
                          ) : null}
                        </div>
                        <span className="shrink-0 font-mono text-[11px] font-semibold tabular-num">
                          {formatFixed(opt.score, 3)}
                        </span>
                      </div>

                      {/* Signed horizontal bar anchored around center 0 */}
                      <div className="relative mt-1.5 h-2 w-full overflow-hidden rounded-full bg-muted">
                        <div className="absolute inset-y-0 left-1/2 w-px bg-foreground/30" />
                        <div
                          className="absolute inset-y-0 rounded-full"
                          style={{
                            left: neg ? `${50 - pct / 2}%` : '50%',
                            width: `${Math.max(pct / 2, opt.score === 0 ? 1 : 2)}%`,
                            backgroundColor: barColor,
                            opacity: opt.chosen ? 0.95 : 0.45,
                          }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        ) : null}

        {/* S4 incumbent action choice */}
        {s4 ? (
          <div
            className="space-y-2 rounded-md border bg-muted/25 p-3"
            data-testid="s4-choice-section"
          >
            <div className="text-[11px] font-medium text-muted-foreground">
              Frozen S4 joint quote choice
            </div>
            <div className="grid grid-cols-3 gap-2 font-mono text-xs tabular-num">
              <div>
                <div className="text-[10px] text-muted-foreground">Bid action</div>
                <div className="font-semibold text-bid">{s4.bid}</div>
              </div>
              <div>
                <div className="text-[10px] text-muted-foreground">Ask action</div>
                <div className="font-semibold text-ask">{s4.ask}</div>
              </div>
              <div>
                <div className="text-[10px] text-muted-foreground">Expected value</div>
                <div className="font-semibold">{formatFixed(s4.expectedValue, 3)} ticks</div>
              </div>
            </div>
          </div>
        ) : null}

        {/* Phase 2 quoteSteps waterfall compatibility */}
        {steps && steps.length > 0 ? (
          <div className="space-y-1.5" data-testid="quote-steps-waterfall">
            <div className="text-[11px] font-medium text-muted-foreground">
              Quote waterfall (midpoint to posted)
            </div>
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Step</TableHead>
                    <TableHead>Side</TableHead>
                    <TableHead className="text-right">Delta</TableHead>
                    <TableHead className="text-right">Value</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody className="font-mono text-xs tabular-num">
                  {steps.map((step, i) => (
                    <TableRow
                      key={`${step.label}-${i}`}
                      className={step.label.includes('posted') ? 'font-semibold' : undefined}
                    >
                      <TableCell className="font-sans">{step.label}</TableCell>
                      <TableCell>
                        {step.side === 'bid' ? (
                          <span className="text-bid">bid</span>
                        ) : step.side === 'ask' ? (
                          <span className="text-ask">ask</span>
                        ) : (
                          '—'
                        )}
                      </TableCell>
                      <TableCell className="text-right">{formatSignedPnl(step.delta)}</TableCell>
                      <TableCell
                        className="text-right"
                        data-testid={
                          step.label.includes('posted') && step.side
                            ? `waterfall-posted-${step.side}`
                            : undefined
                        }
                      >
                        {formatPnl(step.value)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>
        ) : null}

        {!rl && !s4 && (!steps || steps.length === 0) ? (
          <div className="rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground">
            Policy was not asked at this decision step ({decision.gate.join(', ') || 'idle'}).
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function OrderBookPanel({ decision }: { decision: EpisodeDecision }) {
  const book = decision.book;
  return (
    <Card size="sm" data-testid="episode-orderbook-card">
      <CardHeader className="border-b">
        <CardTitle className="text-sm">Order book &amp; posted quotes</CardTitle>
        <CardDescription className="font-mono text-[11px] tabular-num">
          Mid:{' '}
          {decision.mid !== undefined && decision.mid !== null ? formatFixed(decision.mid, 1) : '—'}{' '}
          · α ={' '}
          {decision.alpha !== undefined && decision.alpha !== null
            ? formatFixed(decision.alpha, 3)
            : '—'}{' '}
          · V = {decision.V !== undefined && decision.V !== null ? formatFixed(decision.V, 2) : '—'}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 pt-3">
        <div className="grid grid-cols-2 gap-2 font-mono text-xs tabular-num">
          <div className="rounded-md border border-bid/40 bg-bid-muted/40 px-2.5 py-1.5">
            <div className="text-[10px] text-muted-foreground">Our posted bid</div>
            <div className="text-sm font-semibold text-bid" data-testid="orderbook-posted-bid">
              {decision.desired_bid !== undefined && decision.desired_bid !== null
                ? formatPnl(decision.desired_bid)
                : 'Withdrawn'}
            </div>
          </div>
          <div className="rounded-md border border-ask/40 bg-ask-muted/40 px-2.5 py-1.5">
            <div className="text-[10px] text-muted-foreground">Our posted ask</div>
            <div className="text-sm font-semibold text-ask" data-testid="orderbook-posted-ask">
              {decision.desired_ask !== undefined && decision.desired_ask !== null
                ? formatPnl(decision.desired_ask)
                : 'Withdrawn'}
            </div>
          </div>
        </div>

        {book ? (
          <div className="grid grid-cols-2 gap-3 font-mono text-xs tabular-num">
            <div>
              <div className="mb-1 text-[11px] font-medium text-bid">Bids (price × size)</div>
              <div className="space-y-1">
                {book.bids.map(([px, sz], i) => {
                  const isOurs = decision.desired_bid === px;
                  const rowEl = (
                    <div
                      className={`flex items-center justify-between rounded px-2 py-1 ${
                        isOurs
                          ? 'cursor-help border border-bid/50 bg-bid-muted/50 font-semibold'
                          : 'bg-muted/35'
                      }`}
                    >
                      <span className="text-bid">
                        {formatPnl(px)}
                        {isOurs ? ' · our price' : ''}
                      </span>
                      <span>{sz}</span>
                    </div>
                  );
                  return isOurs ? (
                    <Tooltip key={`b-${px}-${i}`}>
                      <TooltipTrigger render={rowEl} />
                      <TooltipContent className="max-w-xs text-xs">
                        Our bid matches this price level. Displayed size ({sz} lots) is the whole
                        resting level on the book across all participants, not only our order.
                      </TooltipContent>
                    </Tooltip>
                  ) : (
                    <div key={`b-${px}-${i}`} className="contents">
                      {rowEl}
                    </div>
                  );
                })}
              </div>
            </div>

            <div>
              <div className="mb-1 text-[11px] font-medium text-ask">Asks (price × size)</div>
              <div className="space-y-1">
                {book.asks.map(([px, sz], i) => {
                  const isOurs = decision.desired_ask === px;
                  const rowEl = (
                    <div
                      className={`flex items-center justify-between rounded px-2 py-1 ${
                        isOurs
                          ? 'cursor-help border border-ask/50 bg-ask-muted/50 font-semibold'
                          : 'bg-muted/35'
                      }`}
                    >
                      <span className="text-ask">
                        {formatPnl(px)}
                        {isOurs ? ' · our price' : ''}
                      </span>
                      <span>{sz}</span>
                    </div>
                  );
                  return isOurs ? (
                    <Tooltip key={`a-${px}-${i}`}>
                      <TooltipTrigger render={rowEl} />
                      <TooltipContent className="max-w-xs text-xs">
                        Our ask matches this price level. Displayed size ({sz} lots) is the whole
                        resting level on the book across all participants, not only our order.
                      </TooltipContent>
                    </Tooltip>
                  ) : (
                    <div key={`a-${px}-${i}`} className="contents">
                      {rowEl}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        ) : (
          <div className="rounded-md border border-dashed px-3 py-2 text-xs text-muted-foreground">
            Book snapshot unavailable on gated / paused step.
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function FillDetailPanel({
  fills,
  selectedFillId,
  onSelectFill,
  onJumpToDecision,
}: {
  fills: EpisodeFill[];
  selectedFillId: number | null;
  onSelectFill: (id: number) => void;
  onJumpToDecision: (decIdx: number) => void;
}) {
  const selected = fills.find((f) => f.id === selectedFillId) ?? fills[0] ?? null;

  return (
    <Card size="sm" data-testid="episode-fill-detail-card">
      <CardHeader className="border-b">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="text-sm">Fill detail &amp; markouts</CardTitle>
            <CardDescription className="text-xs">
              Click any ▲ / ▼ marker on the price chart or pick a fill ID below.
            </CardDescription>
          </div>
          {selected ? (
            <Badge
              variant="outline"
              className={
                selected.side === 1
                  ? 'border-bid/50 bg-bid-muted/40 font-mono text-bid'
                  : 'border-ask/50 bg-ask-muted/40 font-mono text-ask'
              }
            >
              {selected.side === 1 ? (
                <ArrowUp className="size-3" />
              ) : (
                <ArrowDown className="size-3" />
              )}
              Fill #{selected.id} ({selected.side === 1 ? 'Buy' : 'Sell'})
            </Badge>
          ) : null}
        </div>
      </CardHeader>

      <CardContent className="space-y-3 pt-3 text-xs">
        {fills.length === 0 || !selected ? (
          <div className="rounded-md border border-dashed px-3 py-2 text-muted-foreground">
            Zero fills recorded in this episode.
          </div>
        ) : (
          <>
            <div className="flex flex-wrap gap-1 max-h-20 overflow-y-auto">
              {fills.slice(0, 16).map((f) => (
                <Button
                  key={f.id}
                  variant={f.id === selected.id ? 'default' : 'outline'}
                  size="xs"
                  className="font-mono text-[11px]"
                  onClick={() => onSelectFill(f.id)}
                >
                  #{f.id}
                </Button>
              ))}
              {fills.length > 16 ? (
                <span className="self-center font-mono text-[11px] text-muted-foreground">
                  +{fills.length - 16} more on chart
                </span>
              ) : null}
            </div>

            <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 rounded-md border bg-muted/25 p-2.5 font-mono text-xs tabular-num">
              <span className="text-muted-foreground">Timestamp</span>
              <span className="text-right">{formatFixed(selected.t, 3)} s</span>

              <span className="text-muted-foreground">Qty &amp; price</span>
              <span className="text-right">
                {selected.qty} @ {formatPnl(selected.price)}
              </span>

              <span className="text-muted-foreground">Pre-trade mid</span>
              <span className="text-right">
                {selected.preMid !== null ? formatFixed(selected.preMid, 1) : '—'}
              </span>

              <span className="text-muted-foreground">Execution edge</span>
              <span className="text-right">
                {selected.executionEdge !== null
                  ? `${formatSignedPnl(selected.executionEdge)} ticks`
                  : '—'}
              </span>

              <span className="text-muted-foreground">Fee</span>
              <span className="text-right">{formatFixed(selected.feeTicks, 2)} ticks</span>
            </div>

            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Horizon</TableHead>
                    <TableHead className="text-right">Signed move</TableHead>
                    <TableHead className="text-right">Markout</TableHead>
                    <TableHead className="text-right">Net / lot</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody className="font-mono text-xs tabular-num">
                  {(['1', '5', '10'] as const).map((h) => {
                    const m = selected.markout[h];
                    return (
                      <TableRow key={h}>
                        <TableCell>{h} s</TableCell>
                        {m ? (
                          <>
                            <TableCell className="text-right">
                              {formatSignedPnl(m.signedMove)}
                            </TableCell>
                            <TableCell className="text-right">
                              {formatSignedPnl(m.markout)}
                            </TableCell>
                            <TableCell className="text-right">
                              {formatSignedPnl(m.netMarkoutPerLot)}
                            </TableCell>
                          </>
                        ) : (
                          <TableCell colSpan={3} className="text-right font-sans">
                            <Badge variant="outline" className="text-[10px]">
                              censored
                            </Badge>
                          </TableCell>
                        )}
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>

            <div className="flex items-center justify-between gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={selected.decisionIndex < 0}
                onClick={() => onJumpToDecision(selected.decisionIndex)}
                data-testid="jump-to-fill-decision"
              >
                <ArrowRight className="size-3.5" />
                {selected.decisionIndex >= 0
                  ? `Jump to decision #${selected.decisionIndex}`
                  : 'No originating decision'}
              </Button>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
