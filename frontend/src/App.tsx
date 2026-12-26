import { lazy, Suspense } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { LoadingSpinner } from './components/common/LoadingSpinner';
import { AppLayout } from './components/layout/AppLayout';
import { WorkspaceProvider } from './context/WorkspaceContext';

// Route-level code splitting keeps the initial bundle small (defers Recharts to /skill-gap).
const Dashboard = lazy(() =>
  import('./pages/Dashboard').then((m) => ({ default: m.Dashboard })),
);
const UploadResume = lazy(() =>
  import('./pages/UploadResume').then((m) => ({ default: m.UploadResume })),
);
const Recommendations = lazy(() =>
  import('./pages/Recommendations').then((m) => ({ default: m.Recommendations })),
);
const LiveJobs = lazy(() =>
  import('./pages/LiveJobs').then((m) => ({ default: m.LiveJobs })),
);
const LiveRecommendations = lazy(() =>
  import('./pages/LiveRecommendations').then((m) => ({ default: m.LiveRecommendations })),
);
const SkillGapAnalysis = lazy(() =>
  import('./pages/SkillGapAnalysis').then((m) => ({ default: m.SkillGapAnalysis })),
);
const Settings = lazy(() =>
  import('./pages/Settings').then((m) => ({ default: m.Settings })),
);

function RouteFallback() {
  return <LoadingSpinner label="Loading page..." className="py-16" />;
}

export function App() {
  return (
    <WorkspaceProvider>
      <BrowserRouter>
        <Routes>
          <Route
            path="/"
            element={
              <AppLayout title="Dashboard">
                <Suspense fallback={<RouteFallback />}>
                  <Dashboard />
                </Suspense>
              </AppLayout>
            }
          />
          <Route
            path="/upload"
            element={
              <AppLayout title="Upload Resume">
                <Suspense fallback={<RouteFallback />}>
                  <UploadResume />
                </Suspense>
              </AppLayout>
            }
          />
          <Route
            path="/recommendations"
            element={
              <AppLayout title="Job Recommendations">
                <Suspense fallback={<RouteFallback />}>
                  <Recommendations />
                </Suspense>
              </AppLayout>
            }
          />
          <Route
            path="/live-jobs"
            element={
              <AppLayout title="Live Jobs (India)">
                <Suspense fallback={<RouteFallback />}>
                  <LiveJobs />
                </Suspense>
              </AppLayout>
            }
          />
          <Route
            path="/live-recommendations"
            element={
              <AppLayout title="Live Job Matches">
                <Suspense fallback={<RouteFallback />}>
                  <LiveRecommendations />
                </Suspense>
              </AppLayout>
            }
          />
          <Route
            path="/skill-gap"
            element={
              <AppLayout title="Skill Gap Analysis">
                <Suspense fallback={<RouteFallback />}>
                  <SkillGapAnalysis />
                </Suspense>
              </AppLayout>
            }
          />
          <Route
            path="/settings"
            element={
              <AppLayout title="Settings">
                <Suspense fallback={<RouteFallback />}>
                  <Settings />
                </Suspense>
              </AppLayout>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </WorkspaceProvider>
  );
}

export default App;
