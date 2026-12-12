import { HashRouter, Route, Routes } from 'react-router';
import { AppShell } from '@/components/app-shell';
import { ThemeProvider } from '@/components/theme-provider';
import { TooltipProvider } from '@/components/ui/tooltip';
import { Phase2EpisodePage } from '@/pages/phase2/Phase2EpisodePage';
import { Phase2H2hPage } from '@/pages/phase2/Phase2H2hPage';
import { Phase2ModelsPage } from '@/pages/phase2/Phase2ModelsPage';
import { Phase2PoliciesPage } from '@/pages/phase2/Phase2PoliciesPage';
import { Phase2ProvenancePage } from '@/pages/phase2/Phase2ProvenancePage';
import { Phase2RegimesPage } from '@/pages/phase2/Phase2RegimesPage';
import { Phase2SafetyPage } from '@/pages/phase2/Phase2SafetyPage';
import { Phase3BehaviourPage } from '@/pages/phase3/Phase3BehaviourPage';
import { Phase3EpisodePage } from '@/pages/phase3/Phase3EpisodePage';
import { Phase3H2hPage } from '@/pages/phase3/Phase3H2hPage';
import { Phase3PoliciesPage } from '@/pages/phase3/Phase3PoliciesPage';
import { Phase3RobustnessPage } from '@/pages/phase3/Phase3RobustnessPage';
import { Phase3SafetyPage } from '@/pages/phase3/Phase3SafetyPage';
import { Phase3TrainingPage } from '@/pages/phase3/Phase3TrainingPage';
import { Phase3VerdictPage } from '@/pages/phase3/Phase3VerdictPage';
import { SystemOverviewPage } from '@/pages/SystemOverviewPage';
import { VerdictPage } from '@/pages/VerdictPage';

export function App() {
  return (
    <ThemeProvider>
      <TooltipProvider>
        <HashRouter>
          <AppShell>
            {({ phase2Index, phase3Index }) => (
              <Routes>
                {/* System Overview */}
                <Route path="/" element={<SystemOverviewPage />} />

                {/* Phase 3: learned policy */}
                <Route path="/phase3" element={<Phase3VerdictPage />} />
                <Route path="/phase3/policies" element={<Phase3PoliciesPage />} />
                <Route path="/phase3/behaviour" element={<Phase3BehaviourPage />} />
                <Route path="/phase3/robustness" element={<Phase3RobustnessPage />} />
                <Route path="/phase3/training" element={<Phase3TrainingPage />} />
                <Route path="/phase3/h2h" element={<Phase3H2hPage />} />
                <Route
                  path="/phase3/episodes"
                  element={phase3Index ? <Phase3EpisodePage index={phase3Index} /> : null}
                />
                <Route
                  path="/phase3/episodes/:id"
                  element={phase3Index ? <Phase3EpisodePage index={phase3Index} /> : null}
                />
                <Route path="/phase3/safety" element={<Phase3SafetyPage />} />

                {/* Phase 2: analytical policies */}
                <Route path="/phase2" element={<VerdictPage />} />
                <Route path="/policies" element={<Phase2PoliciesPage />} />
                <Route path="/regimes" element={<Phase2RegimesPage />} />
                <Route path="/safety" element={<Phase2SafetyPage />} />
                <Route path="/h2h" element={<Phase2H2hPage />} />
                <Route path="/models" element={<Phase2ModelsPage />} />
                <Route
                  path="/episodes"
                  element={phase2Index ? <Phase2EpisodePage index={phase2Index} /> : null}
                />
                <Route
                  path="/episodes/:id"
                  element={phase2Index ? <Phase2EpisodePage index={phase2Index} /> : null}
                />
                <Route path="/provenance" element={<Phase2ProvenancePage />} />

                <Route path="*" element={<SystemOverviewPage />} />
              </Routes>
            )}
          </AppShell>
        </HashRouter>
      </TooltipProvider>
    </ThemeProvider>
  );
}

export default App;
