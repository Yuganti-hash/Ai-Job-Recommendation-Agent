import { ArrowRight, Briefcase, FileUp, Sparkles, Target } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { fetchApiStatus, fetchDatabaseHealth, fetchEmbeddingStatus } from '../api/health';
import { listJobs } from '../api/jobs';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import { MetricCard } from '../components/common/MetricCard';
import { SystemHealthPanel } from '../components/dashboard/SystemHealthPanel';
import { useWorkspace } from '../hooks/useWorkspace';
import type {
  ApiStatusResponse,
  DatabaseHealthResponse,
  EmbeddingStatusResponse,
} from '../types/api';
import { formatDateTime, formatPercentage } from '../utils/format';

export function Dashboard() {
  const {
    activeResumeId,
    activeResumeFilename,
    activeSkillCount,
    activeUploadedAt,
    lastRecommendations,
    lastAnalysis,
  } = useWorkspace();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [totalJobs, setTotalJobs] = useState<number | null>(null);
  const [apiStatus, setApiStatus] = useState<ApiStatusResponse | null>(null);
  const [dbHealth, setDbHealth] = useState<DatabaseHealthResponse | null>(null);
  const [embeddingStatus, setEmbeddingStatus] = useState<EmbeddingStatusResponse | null>(null);

  useEffect(() => {
    let active = true;
    async function loadDashboard() {
      setLoading(true);
      setError(null);
      try {
        const [jobsRes, statusRes, dbRes, embRes] = await Promise.allSettled([
          listJobs({ page: 1, page_size: 1 }),
          fetchApiStatus(),
          fetchDatabaseHealth(),
          fetchEmbeddingStatus(),
        ]);

        if (!active) return;

        if (jobsRes.status === 'fulfilled') setTotalJobs(jobsRes.value.total);
        if (statusRes.status === 'fulfilled') setApiStatus(statusRes.value);
        if (dbRes.status === 'fulfilled') setDbHealth(dbRes.value);
        if (embRes.status === 'fulfilled') setEmbeddingStatus(embRes.value);

        const allFailed =
          jobsRes.status === 'rejected' &&
          statusRes.status === 'rejected' &&
          dbRes.status === 'rejected' &&
          embRes.status === 'rejected';
        if (allFailed) {
          setError(
            jobsRes.reason instanceof Error
              ? jobsRes.reason.message
              : 'Unable to reach CareerLens right now. Please try again shortly.',
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadDashboard();
    return () => {
      active = false;
    };
  }, []);

  const avgSkillCoverage =
    lastAnalysis && lastAnalysis.results.length > 0
      ? lastAnalysis.results.reduce((acc, item) => acc + item.skill_coverage_percentage, 0) /
        lastAnalysis.results.length
      : null;

  return (
    <div className="space-y-6">
      {/* Welcome hero */}
      <section className="rounded-2xl border border-slate-200 bg-gradient-to-br from-slate-900 via-slate-900 to-blue-950 p-6 text-white shadow-sm sm:p-8">
        <p className="text-xs font-medium uppercase tracking-wider text-blue-300">
          Your Career Copilot
        </p>
        <h2 className="mt-2 text-2xl font-bold tracking-tight sm:text-3xl">
          Welcome to CareerLens AI
        </h2>
        <p className="mt-2 max-w-2xl text-sm text-slate-300">
          Upload your resume to uncover your strengths, discover relevant roles across India, and
          see which skills will help you stand out before you apply.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            to="/upload"
            className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-blue-500"
          >
            <FileUp className="h-4 w-4" aria-hidden="true" />
            Upload Resume
          </Link>
          <Link
            to="/recommendations"
            className="inline-flex items-center gap-2 rounded-xl border border-slate-600 bg-slate-800/70 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-slate-800"
          >
            View Recommendations
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </section>

      {error && <ErrorBanner title="Connection Issue" message={error} />}

      {loading ? (
        <LoadingSpinner label="Loading your career workspace..." />
      ) : (
        <>
          {/* Real API KPI cards */}
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Resume Status"
              value={activeResumeId ? `Resume #${activeResumeId}` : 'Not Uploaded'}
              subtitle={
                activeResumeId && activeSkillCount !== null
                  ? `${activeSkillCount} skills detected`
                  : 'Upload a PDF to begin'
              }
              icon={FileUp}
              accent={activeResumeId ? 'emerald' : 'navy'}
            />
            <MetricCard
              label="Available Jobs"
              value={totalJobs !== null ? totalJobs.toLocaleString() : '—'}
              subtitle={
                embeddingStatus
                  ? `${embeddingStatus.jobs_with_embeddings.toLocaleString()} ready to match`
                  : 'Open roles catalog'
              }
              icon={Briefcase}
              accent="blue"
            />
            <MetricCard
              label="Latest Matches"
              value={
                lastRecommendations ? lastRecommendations.total_recommendations : 'No Run Yet'
              }
              subtitle={
                lastRecommendations
                  ? `From ${lastRecommendations.metrics.candidate_jobs_considered} candidates`
                  : 'Run recommendations first'
              }
              icon={Sparkles}
              accent="blue"
            />
            <MetricCard
              label="Avg Skill Coverage"
              value={avgSkillCoverage !== null ? formatPercentage(avgSkillCoverage) : 'No Run Yet'}
              subtitle={
                lastAnalysis
                  ? `${lastAnalysis.total_jobs_analyzed} jobs analyzed`
                  : 'Run skill-gap analysis'
              }
              icon={Target}
              accent={avgSkillCoverage !== null ? 'emerald' : 'amber'}
            />
          </section>

          {/* Lower grid */}
          <section className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-4 lg:col-span-2">
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h2 className="text-sm font-semibold text-slate-900">Recent Session Activity</h2>
                {lastRecommendations || activeResumeId ? (
                  <div className="mt-4 space-y-3 text-sm text-slate-700">
                    {activeResumeId && (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50/70 px-4 py-3">
                        <div>
                          <p className="font-medium text-slate-900">
                            Active Resume #{activeResumeId}
                          </p>
                          <p className="text-xs text-slate-500">
                            {activeResumeFilename ?? 'Selected manually'}
                            {activeUploadedAt ? ` · ${formatDateTime(activeUploadedAt)}` : ''}
                          </p>
                        </div>
                        <Link
                          to="/recommendations"
                          className="text-xs font-medium text-blue-700 hover:underline"
                        >
                          Open matches
                        </Link>
                      </div>
                    )}
                    {lastRecommendations && (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50/70 px-4 py-3">
                        <div>
                          <p className="font-medium text-slate-900">
                            {lastRecommendations.total_recommendations} job matches found
                          </p>
                          <p className="text-xs text-slate-500">
                            Top match:{' '}
                            {lastRecommendations.recommendations[0]
                              ? `${lastRecommendations.recommendations[0].title} (${formatPercentage(lastRecommendations.recommendations[0].similarity_score)})`
                              : 'None'}
                          </p>
                        </div>
                        <Link
                          to="/skill-gap"
                          className="text-xs font-medium text-blue-700 hover:underline"
                        >
                          Analyze gaps
                        </Link>
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="mt-3 text-sm text-slate-500">
                    No activity yet in this session. Upload your resume to discover matching roles
                    and personalized skill insights.
                  </p>
                )}
              </div>
            </div>

            <SystemHealthPanel
              apiStatus={apiStatus}
              dbHealth={dbHealth}
              embeddingStatus={embeddingStatus}
            />
          </section>
        </>
      )}
    </div>
  );
}
