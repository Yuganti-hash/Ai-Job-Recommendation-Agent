import { AlertCircle, FileUp, Sparkles, Target } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { runAIAnalysis } from '../api/analysis';
import { AnalysisCard } from '../components/analysis/AnalysisCard';
import { SkillCoverageChart } from '../components/analysis/SkillCoverageChart';
import { Badge } from '../components/common/Badge';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import { JobFiltersBar, type FilterState } from '../components/jobs/JobFiltersBar';
import { useWorkspace } from '../hooks/useWorkspace';
import type { AIAnalysisResponse } from '../types/api';

function humanizeAnalysisStatus(status: AIAnalysisResponse['analysis_status']): string {
  switch (status) {
    case 'completed':
      return 'Full Insights Ready';
    case 'partial':
      return 'Partial AI Insights';
    case 'skill_gap_only':
      return 'Skill Breakdown Only';
    default:
      return 'No Matches';
  }
}

const DEFAULT_FILTERS: FilterState = {
  location: '',
  company_name: '',
  experience_level: '',
  job_type: '',
  top_k: 5,
};

function statusBadgeVariant(status: AIAnalysisResponse['analysis_status']) {
  switch (status) {
    case 'completed':
      return 'success';
    case 'partial':
      return 'warning';
    case 'skill_gap_only':
      return 'primary';
    default:
      return 'neutral';
  }
}

export function SkillGapAnalysis() {
  const { activeResumeId, setLastAnalysis } = useWorkspace();
  const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS);
  const [data, setData] = useState<AIAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const executeAnalysis = useCallback(
    async (activeFilters: FilterState) => {
      if (!activeResumeId) return;
      setLoading(true);
      setError(null);
      try {
        const res = await runAIAnalysis(activeResumeId, {
          top_k: Math.min(10, Math.max(1, activeFilters.top_k)),
          location: activeFilters.location.trim() || null,
          company_name: activeFilters.company_name.trim() || null,
          experience_level: activeFilters.experience_level.trim() || null,
          job_type: activeFilters.job_type.trim() || null,
        });
        setData(res);
        setLastAnalysis(res);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to run skill-gap analysis.');
      } finally {
        setLoading(false);
      }
    },
    [activeResumeId, setLastAnalysis],
  );

  useEffect(() => {
    void executeAnalysis(DEFAULT_FILTERS);
  }, [executeAnalysis]);

  if (!activeResumeId) {
    return (
      <EmptyState
        icon={FileUp}
        title="No Resume Uploaded Yet"
        description="Upload your resume PDF first to see how your skills compare with target roles and get optional AI career insights."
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
        maxTopK={10}
        loading={loading}
        onChange={setFilters}
        onApply={() => void executeAnalysis(filters)}
        onReset={() => {
          setFilters(DEFAULT_FILTERS);
          void executeAnalysis(DEFAULT_FILTERS);
        }}
      />

      {error && (
        <ErrorBanner
          title="Analysis Failed"
          message={error}
          action={
            <button
              type="button"
              onClick={() => void executeAnalysis(filters)}
              className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
            >
              Retry
            </button>
          }
        />
      )}

      {data && !loading && (
        <>
          {/* Status summary banner */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-sm">
            <div className="flex flex-wrap items-center gap-2.5">
              <Sparkles className="h-4 w-4 text-blue-700" aria-hidden="true" />
              <Badge variant={statusBadgeVariant(data.analysis_status)}>
                {humanizeAnalysisStatus(data.analysis_status)}
              </Badge>
              <span className="text-xs text-slate-600">
                {data.total_jobs_analyzed} role{data.total_jobs_analyzed === 1 ? '' : 's'} analyzed
              </span>
            </div>
            <p className="text-xs text-slate-500">
              {data.gemini_configured ? 'AI insights enabled' : 'Skill breakdown mode'}
            </p>
          </div>

          {data.analysis_status === 'skill_gap_only' && (
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
              <p>
                AI career insights are currently unavailable. Showing your skill breakdown only —
                no generated advice has been fabricated.
              </p>
            </div>
          )}

          <p className="text-xs text-slate-500">
            Alignment scores show how closely each role matches your resume (0–100%), while skill
            coverage shows overlap with listed requirements. Neither predicts hiring outcomes.
          </p>

          {data.analysis_status === 'no_recommendations' || data.results.length === 0 ? (
            <EmptyState
              icon={Target}
              title="No Recommendations to Analyze"
              description="No roles matched your current filters. Try adjusting or resetting them."
            />
          ) : (
            <>
              <SkillCoverageChart results={data.results} />
              <div className="space-y-4">
                {data.results.map((item) => (
                  <AnalysisCard key={item.job_id} item={item} />
                ))}
              </div>
            </>
          )}
        </>
      )}

      {loading && (
        <LoadingSpinner label="Analyzing your skills against top job matches..." />
      )}
    </div>
  );
}
