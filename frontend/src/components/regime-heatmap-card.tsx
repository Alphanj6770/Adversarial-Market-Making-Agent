import * as React from 'react';
import { AlertTriangle, Minus, TrendingDown, TrendingUp } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { formatPnl, formatSignedPnl } from '@/data/format';
import type { RegimesData } from '@/data/schemas';

function regimeCellAppearance(delta: number) {
  if (Math.abs(delta) < 0.05) {
    return {
      cellClass: 'bg-muted/25 text-foreground',
      icon: <Minus className="size-3 text-muted-foreground" />,
    };
  }
  if (delta > 0) {
    return {
      cellClass: 'bg-status-ok-bg/75 text-foreground',
      icon: <TrendingUp className="size-3 text-status-ok" />,
    };
  }
  return {
    cellClass: 'bg-status-bad-bg/65 text-foreground',
    icon: <TrendingDown className="size-3 text-status-bad" />,
  };
}

interface RegimeHeatmapCardProps {
  data: RegimesData;
  highlightPolicies?: string[];
  title?: string;
  description?: string;
  testId?: string;
}

export function RegimeHeatmapCard({
  data,
  highlightPolicies = [],
  title,
  description,
  testId = 'regime-heatmap-card',
}: RegimeHeatmapCardProps) {
  const [display, setDisplay] = React.useState<'values' | 'delta'>('values');

  return (
    <Card data-testid={testId}>
      <CardHeader className="border-b">
        <div>
          <CardTitle>{title ?? `Regime breakdown (baseline: ${data.baseline})`}</CardTitle>
          <CardDescription>
            {description ?? (
              <>
                Cell shading reflects difference vs{' '}
                <code className="font-mono">{data.baseline}</code> (|delta| &lt; 0.05 ticks shown
                neutral). Stress regimes were excluded from model selection.
              </>
            )}
          </CardDescription>
        </div>
        <CardAction>
          <div className="flex items-center gap-1">
            <Button
              variant={display === 'values' ? 'default' : 'outline'}
              size="xs"
              data-testid={`${testId}-mode-values`}
              onClick={() => setDisplay('values')}
            >
              Mean P&amp;L
            </Button>
            <Button
              variant={display === 'delta' ? 'default' : 'outline'}
              size="xs"
              data-testid={`${testId}-mode-delta`}
              onClick={() => setDisplay('delta')}
            >
              vs {data.baseline}
            </Button>
          </div>
        </CardAction>
      </CardHeader>
      <CardContent className="pt-2">
        <div className="w-full overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Regime</TableHead>
                {data.policies.map((pol) => {
                  const isHighlighted = highlightPolicies.includes(pol) || pol === data.baseline;
                  return (
                    <TableHead
                      key={pol}
                      className={`text-right font-mono text-xs ${
                        isHighlighted ? 'font-bold text-foreground' : ''
                      }`}
                    >
                      {pol}
                    </TableHead>
                  );
                })}
              </TableRow>
            </TableHeader>
            <TableBody className="font-mono text-xs tabular-num">
              {data.rows.map((row) => (
                <TableRow key={row.name}>
                  <TableCell className="font-medium">
                    <div className="flex items-center gap-1.5">
                      <span>{row.name}</span>
                      {row.stress ? (
                        <Badge
                          variant="outline"
                          className="border-status-warn/45 bg-status-warn-bg px-1.5 font-sans text-[10px] text-status-warn"
                        >
                          <AlertTriangle className="size-2.5" />
                          Stress
                        </Badge>
                      ) : null}
                    </div>
                  </TableCell>
                  {data.policies.map((pol) => {
                    const val = row.values[pol];
                    const delta = row.vs_baseline[pol] ?? 0;
                    const vis = regimeCellAppearance(delta);
                    return (
                      <TableCell key={pol} className={`text-right ${vis.cellClass}`}>
                        <Tooltip>
                          <TooltipTrigger
                            render={
                              <span className="inline-flex cursor-default items-center justify-end gap-1" />
                            }
                          >
                            {vis.icon}
                            <span>
                              {display === 'values' ? formatPnl(val) : formatSignedPnl(delta)}
                            </span>
                          </TooltipTrigger>
                          <TooltipContent className="font-mono text-[11px] tabular-num">
                            <div>
                              {row.name} · {pol}
                            </div>
                            <div>Mean: {formatSignedPnl(val)} ticks</div>
                            <div>
                              vs {data.baseline}: {formatSignedPnl(delta)} ticks
                            </div>
                          </TooltipContent>
                        </Tooltip>
                      </TableCell>
                    );
                  })}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  );
}
