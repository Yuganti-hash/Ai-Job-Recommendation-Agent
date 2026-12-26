import { Briefcase, FileUp, Info } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { fetchRecommendations } from '../api/recommendations';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import { JobFiltersBar, type FilterState } from '../components/jobs/JobFiltersBar';
import { RecommendationCard } from '../components/jobs/RecommendationCard';
import { useWorkspace } from '../hooks/useWorkspace';
import type { RecommendationResponse } from '../types/api';

const DEFAULT_FILTERS: FilterState = {
  location: '',
  company_name: '',
  experience_level: '',
  job_type: '',
  top_k: 10,
};

export function Recommendations() {
  const { activeResumeId, setLastRecommendations } = useWorkspace();
  const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS);
  const [data, setData] = useState<RecommendationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRecommendations = useCallback(
    async (activeFilters: FilterState) => {
      if (!activeResumeId) return;
      setLoading(true);
      setError(null);
      try {
        const res = await fetchRecommendations({
          resume_id: activeResumeId,
          top_k: activeFilters.top_k,
          location: activeFilters.location.trim() || null,
          company_name: activeFilters.company_name.trim() || null,
          experience_level: activeFilters.experience_level.trim() || null,
          job_type: activeFilters.job_type.trim() || null,
        });
        setData(res);
        setLastRecommendations(res);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load recommendations.');
      } finally {
        setLoading(false);
      }
    },
    [activeResumeId, setLastRecommendations],
  );

  useEffect(() => {
    void loadRecommendations(DEFAULT_FILTERS);
  }, [loadRecommendations]);

  if (!activeResumeId) {
    return (
      <EmptyState
        icon={FileUp}
        title="No Resume Uploaded Yet"
        description="Upload your PDF resume first so CareerLens can match your experience with the most relevant roles."
        action={
          <Link
            to="/upload"
            className="inline-flex items-center gap-2 rounded-xl bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
          >
            <FileUp className="h-4 w-4" aria-hidden="true" />
            Upload Resume
          </Link>
        }
      />
    );
  }

  return (
    <div className="space-y-6">
      <JobFiltersBar
        filters={filters}
        maxTopK={50}
        loading={loading}
        onChange={setFilters}
        onApply={() => void loadRecommendations(filters)}
        onReset={() => {
          setFilters(DEFAULT_FILTERS);
          void loadRecommendations(DEFAULT_FILTERS);
        }}
      />

      {error && (
        <ErrorBanner
          title="Could Not Fetch Recommendations"
          message={error}
          action={
            <button
              type="button"
              onClick={() => void loadRecommendations(filters)}
              className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
            >
              Retry
            </button>
          }
        />
      )}

      {data && !loading && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 text-blue-700" aria-hidden="true" />
            <span>
              Match scores reflect how closely a role aligns with your resume (0–100%), not your
              chances of getting hired.
            </span>
          </div>
          <span className="font-medium text-slate-700">
            {data.total_recommendations} of {data.metrics.candidate_jobs_considered} jobs matched
          </span>
        </div>
      )}

      {loading ? (
        <LoadingSpinner label="Finding the best roles for your resume..." />
      ) : data && data.recommendations.length > 0 ? (
        <div className="grid gap-4">
          {data.recommendations.map((job, idx) => (
            <RecommendationCard key={job.job_id} job={job} rank={idx + 1} />
          ))}
        </div>
      ) : data ? (
        <EmptyState
          icon={Briefcase}
          title="No Matching Jobs Found"
          description="No jobs matched your current filters. Try loosening or resetting them."
        />
      ) : null}
    </div>
  );
}
