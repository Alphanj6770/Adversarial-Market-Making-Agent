import * as React from 'react';
import { Link, useLocation } from 'react-router';
import {
  Activity,
  BrainCircuit,
  ChartScatter,
  Compass,
  FileCheck2,
  FlaskConical,
  GitBranch,
  GitCompare,
  Grid3x3,
  Layers,
  ListChecks,
  Microscope,
  Moon,
  Scale,
  ShieldAlert,
  ShieldCheck,
  Sigma,
  Sparkles,
  Sun,
  Swords,
  type LucideIcon,
} from 'lucide-react';
import { DataErrorAlert } from '@/components/data-error-alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Separator } from '@/components/ui/separator';
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarTrigger,
} from '@/components/ui/sidebar';
import { Skeleton } from '@/components/ui/skeleton';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { LabelsProvider } from '@/components/phase4/kit';
import { loadIndex, loadPhase3Index } from '@/data/loaders';
import { loadPhase4Index } from '@/data/loaders-phase4';
import type { IndexData, Phase3IndexData } from '@/data/schemas';
import type { Phase4Index } from '@/data/schemas-phase4';
import { useDataResource } from '@/hooks/use-data';
import { useTheme } from '@/hooks/use-theme';

interface NavItem {
  path: string;
  label: string;
  icon: LucideIcon;
  matchPrefix?: string;
}

const OVERVIEW_NAV_ITEMS: readonly NavItem[] = [
  { path: '/', label: 'System overview', icon: Compass },
];

const PHASE4_NAV_ITEMS: readonly NavItem[] = [
  { path: '/phase4', label: 'Findings', icon: ListChecks },
  { path: '/phase4/studies', label: 'Champion and challengers', icon: GitCompare },
  { path: '/phase4/risk', label: 'Risk and return', icon: ChartScatter },
  { path: '/phase4/flow', label: 'Informed flow', icon: Microscope },
  { path: '/phase4/estimators', label: 'Estimators and ablations', icon: BrainCircuit },
  { path: '/phase4/competition', label: 'Competition', icon: Swords },
  { path: '/phase4/training', label: 'Training runs', icon: GitBranch },
  { path: '/phase4/strategy', label: 'How it works', icon: Sigma },
  {
    path: '/phase4/episodes',
    matchPrefix: '/phase4/episodes',
    label: 'Decision replay',
    icon: Activity,
  },
  { path: '/phase4/provenance', label: 'Provenance', icon: FileCheck2 },
];

const PHASE3_NAV_ITEMS: readonly NavItem[] = [
  { path: '/phase3', label: 'Verdict', icon: Scale },
  { path: '/phase3/policies', label: 'Policies and regimes', icon: Layers },
  { path: '/phase3/behaviour', label: 'What it learned', icon: Sparkles },
  { path: '/phase3/robustness', label: 'Robustness', icon: ShieldAlert },
  {
    path: '/phase3/training',
    label: 'Training and selection',
    icon: GitBranch,
  },
  { path: '/phase3/h2h', label: 'Head-to-head', icon: Swords },
  {
    path: '/phase3/episodes',
    matchPrefix: '/phase3/episodes',
    label: 'Episode explorer',
    icon: Activity,
  },
  {
    path: '/phase3/safety',
    label: 'Safety and provenance',
    icon: ShieldCheck,
  },
];

const PHASE2_NAV_ITEMS: readonly NavItem[] = [
  { path: '/phase2', label: 'Overview / Verdict', icon: Scale },
  { path: '/policies', label: 'Policies', icon: Layers },
  { path: '/regimes', label: 'Regimes', icon: Grid3x3 },
  { path: '/safety', label: 'Safety', icon: ShieldCheck },
  { path: '/h2h', label: 'Head-to-head', icon: Swords },
  { path: '/models', label: 'Models', icon: BrainCircuit },
  {
    path: '/episodes',
    matchPrefix: '/episodes',
    label: 'Episode explorer',
    icon: Activity,
  },
  { path: '/provenance', label: 'Provenance', icon: FileCheck2 },
];

export interface AppShellRenderContext {
  isPhase3: boolean;
  phase2Index: IndexData | null;
  phase3Index: Phase3IndexData | null;
  phase4Index: Phase4Index | null;
}

interface AppShellProps {
  children: (ctx: AppShellRenderContext) => React.ReactNode;
}

function isNavActive(item: NavItem, pathname: string): boolean {
  if (item.matchPrefix) {
    return pathname === item.matchPrefix || pathname.startsWith(`${item.matchPrefix}/`);
  }
  return pathname === item.path;
}

export function AppShell({ children }: AppShellProps) {
  const location = useLocation();
  const { resolved, toggle } = useTheme();
  const isOverviewRoute = location.pathname === '/';
  const isPhase3Route = location.pathname === '/phase3' || location.pathname.startsWith('/phase3/');

  const isPhase4Route = location.pathname === '/phase4' || location.pathname.startsWith('/phase4/');
  const phaseName = isPhase4Route ? '4' : isPhase3Route ? '3' : '2';

  const phase2IndexState = useDataResource(loadIndex);
  const phase3IndexState = useDataResource(loadPhase3Index);
  const phase4IndexState = useDataResource(loadPhase4Index);

  // the overview needs every phase: show the first error, else the first that is still loading, else the newest phase
  const all = [phase4IndexState, phase3IndexState, phase2IndexState];
  const activeIndexState = isOverviewRoute
    ? (all.find((s) => s.status === 'error') ?? all.find((s) => s.status === 'loading') ?? all[0])
    : isPhase4Route
      ? phase4IndexState
      : isPhase3Route
        ? phase3IndexState
        : phase2IndexState;

  const currentNav =
    [...OVERVIEW_NAV_ITEMS, ...PHASE4_NAV_ITEMS, ...PHASE3_NAV_ITEMS, ...PHASE2_NAV_ITEMS].find(
      (item) => isNavActive(item, location.pathname),
    ) ?? OVERVIEW_NAV_ITEMS[0];

  const renderGroup = (label: string, items: readonly NavItem[]) => (
    <SidebarGroup>
      <SidebarGroupLabel>{label}</SidebarGroupLabel>
      <SidebarGroupContent>
        <SidebarMenu>
          {items.map((item) => {
            const Icon = item.icon;
            const active = isNavActive(item, location.pathname);
            return (
              <SidebarMenuItem key={item.path}>
                <SidebarMenuButton
                  isActive={active}
                  tooltip={item.label}
                  render={<Link to={item.path} />}
                >
                  <Icon />
                  <span>{item.label}</span>
                </SidebarMenuButton>
              </SidebarMenuItem>
            );
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  );

  return (
    <SidebarProvider>
      <Sidebar collapsible="icon">
        <SidebarHeader className="border-b border-sidebar-border px-3 py-3">
          <div className="flex items-center gap-2.5 group-data-[collapsible=icon]:justify-center">
            <div
              className="flex size-7 shrink-0 items-center justify-center rounded-md border border-border bg-card font-mono text-xs font-bold tracking-tight"
              aria-hidden="true"
            >
              <span className="text-bid">B</span>
              <span className="text-muted-foreground">/</span>
              <span className="text-ask">A</span>
            </div>
            <div className="min-w-0 group-data-[collapsible=icon]:hidden">
              <div className="truncate text-sm font-semibold tracking-tight">AegisMM</div>
              <div className="truncate text-[11px] text-muted-foreground">Research Inspector</div>
            </div>
          </div>
        </SidebarHeader>

        <SidebarContent>
          {renderGroup('System', OVERVIEW_NAV_ITEMS)}
          {renderGroup('Phase 4: robustness and rivals', PHASE4_NAV_ITEMS)}
          {renderGroup('Phase 3: learned policy', PHASE3_NAV_ITEMS)}
          {renderGroup('Phase 2: analytical policies', PHASE2_NAV_ITEMS)}
        </SidebarContent>

        <SidebarFooter className="border-t border-sidebar-border p-3 group-data-[collapsible=icon]:hidden">
          <div className="space-y-1.5 text-[11px] text-muted-foreground">
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5">
                <span className="inline-block size-2 rounded-full bg-bid" aria-hidden="true" />
                Bid / Buy
              </span>
              <span className="flex items-center gap-1.5">
                <span className="inline-block size-2 rounded-full bg-ask" aria-hidden="true" />
                Ask / Sell
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5">
                <span className="inline-block size-2 rounded-full bg-learned" aria-hidden="true" />
                Learned (S5H)
              </span>
              <span className="flex items-center gap-1.5">
                <span
                  className="inline-block size-2 rounded-full bg-incumbent"
                  aria-hidden="true"
                />
                S4 incumbent
              </span>
            </div>
            {activeIndexState.status === 'ready' ? (
              <div className="truncate font-mono text-[10px]">
                {isOverviewRoute ? 'Overview · ' : `Phase ${phaseName} · `}v
                {activeIndexState.data.schema_version} ·{' '}
                {activeIndexState.data.source.git_sha.slice(0, 8)}
                {activeIndexState.data.source.git_dirty ? ' (dirty)' : ''}
              </div>
            ) : null}
          </div>
        </SidebarFooter>
      </Sidebar>

      <SidebarInset className="min-w-0">
        <header className="sticky top-0 z-20 flex min-h-13 flex-wrap items-center justify-between gap-2 border-b bg-background/95 px-4 py-2 backdrop-blur-xs">
          <div className="flex min-w-0 items-center gap-2">
            <SidebarTrigger />
            <Separator orientation="vertical" className="h-4" />
            <div className="flex min-w-0 items-center gap-2">
              <Badge variant="outline" className="hidden font-mono text-[10px] sm:inline-flex">
                {isOverviewRoute ? 'Overview' : `Phase ${phaseName}`}
              </Badge>
              <h1 className="truncate text-sm font-semibold tracking-tight">{currentNav.label}</h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge
              variant="outline"
              className="border-status-warn/40 bg-status-warn-bg text-foreground"
              data-testid="synthetic-badge"
            >
              <FlaskConical className="size-3 text-status-warn" />
              <span>Synthetic simulation, not market data</span>
            </Badge>

            {activeIndexState.status === 'ready' ? (
              <Tooltip>
                <TooltipTrigger
                  render={
                    <Badge
                      variant="secondary"
                      className="hidden font-mono text-[11px] sm:inline-flex"
                    />
                  }
                >
                  schema v{activeIndexState.data.schema_version} ·{' '}
                  {activeIndexState.data.source.git_sha.slice(0, 7)}
                </TooltipTrigger>
                <TooltipContent side="bottom" className="font-mono text-[11px]">
                  <div className="space-y-0.5">
                    <div>phase: {isOverviewRoute ? 'all' : phaseName}</div>
                    <div>git: {activeIndexState.data.source.git_sha}</div>
                    <div>code: {activeIndexState.data.source.code_hash.slice(0, 12)}</div>
                    <div>config: {activeIndexState.data.source.config_hash.slice(0, 12)}</div>
                  </div>
                </TooltipContent>
              </Tooltip>
            ) : null}

            <Button
              variant="outline"
              size="icon-sm"
              onClick={toggle}
              aria-label={`Switch to ${resolved === 'dark' ? 'light' : 'dark'} theme`}
              title={`Theme: ${resolved}`}
            >
              {resolved === 'dark' ? <Sun className="size-4" /> : <Moon className="size-4" />}
            </Button>
          </div>
        </header>

        <div className="mx-auto w-full max-w-7xl min-w-0 flex-1 p-4 md:p-6">
          {activeIndexState.status === 'loading' ? (
            <div className="space-y-4" data-testid="index-loading">
              <Skeleton className="h-28 w-full rounded-xl" />
              <Skeleton className="h-72 w-full rounded-xl" />
            </div>
          ) : null}

          {activeIndexState.status === 'error' ? (
            <DataErrorAlert error={activeIndexState.error} onRetry={activeIndexState.reload} />
          ) : null}

          <LabelsProvider
            labels={phase4IndexState.status === 'ready' ? phase4IndexState.data.labels : null}
          >
            {activeIndexState.status === 'ready'
              ? children({
                  isPhase3: isPhase3Route,
                  phase2Index: phase2IndexState.status === 'ready' ? phase2IndexState.data : null,
                  phase3Index: phase3IndexState.status === 'ready' ? phase3IndexState.data : null,
                  phase4Index: phase4IndexState.status === 'ready' ? phase4IndexState.data : null,
                })
              : null}
          </LabelsProvider>
        </div>
      </SidebarInset>
    </SidebarProvider>
  );
}
