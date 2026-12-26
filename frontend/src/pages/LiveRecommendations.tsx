import {
  AlertTriangle,
  Banknote,
  Building2,
  Calendar,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  ExternalLink,
  FileUp,
  Info,
  MapPin,
  Search,
  Sparkles,
} from 'lucide-react';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ApiRequestError } from '../api/client';
import { fetchLiveRecommendations } from '../api/liveRecommendations';
import { listUploadedResumes } from '../api/resumes';
import { Badge } from '../components/common/Badge';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import { useWorkspace } from '../hooks/useWorkspace';
import type {
  LiveJobRecommendationItem,
  LiveJobRecommendationsResponse,
  ResumeSummaryItem,
} from '../types/api';
import { formatPercentage, humanizeExplanationStatus } from '../utils/format';

const INDIA_LOCATION_SUGGESTIONS = [
  'India',
  'Bengaluru',
  'Pune',
  'Mumbai',
  'Hyderabad',
  'Delhi',
  'Chennai',
  'Remote India',
] as const;

const ROLE_SUGGESTIONS = [
  'Python Developer',
  'AI/ML Engineer',
  'Data Scientist',
  'Full Stack Developer',
  'Data Analyst',
  'Software Engineer',
] as const;

function formatPostedDate(iso: string | null): string | null {
  if (!iso) return null;
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso;
  }
  return parsed.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

function formatDisplayFilename(filename: string, maxLength = 22): string {
  if (filename.length <= maxLength) return filename;
  const dotIdx = filename.lastIndexOf('.');
  const ext = dotIdx > 0 ? filename.slice(dotIdx) : '';
  const stem = dotIdx > 0 ? filename.slice(0, dotIdx) : filename;
  if (stem.length <= 12) return filename;
  return `${stem.slice(0, 8)}...${stem.slice(-6)}${ext}`;
}

function classifyErrorTitle(statusCode: number | null): string {
  switch (statusCode) {
    case 404:
      return 'Resume Not Found';
    case 400:
      return 'Invalid Request or Location';
    case 429:
      return 'Rate Limit Reached';
    case 503:
      return 'Live Matching Unavailable';
    case 504:
      return 'Search Timed Out';
    case 502:
      return 'Job Board Temporarily Unavailable';
    default:
      return 'Unable to Generate Live Recommendations';
  }
}

function scoreBadgeVariant(score: number): 'success' | 'primary' | 'warning' {
  if (score >= 70) return 'success';
  if (score >= 45) return 'primary';
  return 'warning';
}

function LiveRecommendationCard({
  item,
  rank,
}: {
  item: LiveJobRecommendationItem;
  rank: number;
}) {
  const formattedDate = formatPostedDate(item.posted_at);

  return (
    <article className="flex flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-shadow hover:shadow-md">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-full bg-slate-900 px-2 text-xs font-bold text-white">
              #{rank}
            </span>
            <h3 className="text-base font-semibold text-slate-900">{item.title}</h3>
            <Badge variant="primary">Live External</Badge>
            <Badge variant={scoreBadgeVariant(item.match_score)}>
              {formatPercentage(item.match_score)} Match
            </Badge>
          </div>

          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1">
              <Building2 className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {item.company_name || 'Company not specified'}
            </span>
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {item.location}
            </span>
            {item.salary && (
              <span className="inline-flex items-center gap-1 font-medium text-emerald-700">
                <Banknote className="h-3.5 w-3.5" aria-hidden="true" />
                {item.salary}
              </span>
            )}
            {item.employment_type && (
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                {item.employment_type}
              </span>
            )}
            {formattedDate && (
              <span className="inline-flex items-center gap-1">
                <Calendar className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                Updated {formattedDate}
              </span>
            )}
          </div>
        </div>

        <div className="shrink-0">
          {item.apply_url ? (
            <a
              href={item.apply_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl bg-blue-700 px-4 py-2 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-blue-800"
            >
              Apply Now
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
            </a>
          ) : (
            <span className="inline-flex items-center rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-400">
              Link unavailable
            </span>
          )}
        </div>
      </div>

      {/* Score bar + description quality */}
      <div className="mt-4 space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="font-medium text-slate-700">
            Resume alignment score (not a hiring guarantee)
          </span>
          <span className="font-semibold text-slate-900">{formatPercentage(item.match_score)}</span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className="h-full rounded-full bg-blue-600 transition-all"
            style={{ width: `${Math.min(100, Math.max(0, item.match_score))}%` }}
            aria-hidden="true"
          />
        </div>
        <p className="text-xs text-slate-500">{item.match_note}</p>
        {item.description_quality !== 'sufficient' && (
          <div className="inline-flex items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] font-medium text-amber-800">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            {item.description_quality === 'missing'
              ? 'No job description provided — matched on title only'
              : 'Brief listing preview — verify full details before applying'}
          </div>
        )}
      </div>

      {item.description && (
        <p className="mt-3 line-clamp-3 text-sm leading-relaxed text-slate-600">
          {item.description}
        </p>
      )}

      {/* Deterministic skill-gap breakdown */}
      <div className="mt-4 grid gap-3 rounded-xl border border-slate-100 bg-slate-50/70 p-3.5 md:grid-cols-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            Matching Skills
          </p>
          {item.matching_skills.length > 0 ? (
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {item.matching_skills.map((skill) => (
                <Badge key={skill} variant="success">
                  {skill}
                </Badge>
              ))}
            </div>
          ) : (
            <p className="mt-1 text-xs text-slate-500">None detected in listing snippet.</p>
          )}
        </div>

        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            Missing (Not Detected in Resume)
          </p>
          {item.missing_skills.length > 0 ? (
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {item.missing_skills.map((skill) => (
                <Badge key={skill} variant="warning">
                  {skill}
                </Badge>
              ))}
            </div>
          ) : (
            <p className="mt-1 text-xs text-slate-500">
              {item.extracted_job_skills.length > 0
                ? 'All detected listing skills matched.'
                : 'No skills listed in snippet.'}
            </p>
          )}
        </div>

        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            Role Skill Coverage
          </p>
          {item.skill_coverage_percentage !== null ? (
            <p className="mt-1 text-lg font-bold text-slate-900">
              {formatPercentage(item.skill_coverage_percentage)}
            </p>
          ) : (
            <p className="mt-1 text-xs font-medium text-slate-500">Insufficient listing text</p>
          )}
          <p className="mt-0.5 text-[11px] leading-snug text-slate-500">{item.skill_gap_note}</p>
        </div>
      </div>

      {/* Optional Gemini AI explanation */}
      {item.explanation_status === 'available' && item.ai_explanation && (
        <div className="mt-3 rounded-xl border border-indigo-200 bg-indigo-50/60 p-3.5 text-xs text-indigo-950">
          <div className="flex items-center gap-1.5 font-semibold text-indigo-900">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            AI Career Insights
          </div>
          <p className="mt-1 leading-relaxed">{item.ai_explanation.match_summary}</p>
          <p className="mt-1 text-indigo-800">{item.ai_explanation.skill_gap_summary}</p>
          {item.learning_priorities.length > 0 && (
            <ul className="mt-2 list-inside list-disc space-y-0.5 text-indigo-900">
              {item.learning_priorities.map((priority) => (
                <li key={priority}>{priority}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {item.explanation_status !== 'skipped' && item.explanation_status !== 'available' && (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
          <span>
            <strong className="font-medium text-slate-700">
              {humanizeExplanationStatus(item.explanation_status)}:
            </strong>{' '}
            {item.explanation_error || 'Showing your skill breakdown and match score.'}
          </span>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
        <span>Source: {item.source}</span>
        <span>Live listing · Verify full details on employer site</span>
      </div>
    </article>
  );
}

export function LiveRecommendations() {
  const { activeResumeId, setActiveResumeIdManually } = useWorkspace();

  const [resumes, setResumes] = useState<ResumeSummaryItem[]>([]);
  const [resumesLoading, setResumesLoading] = useState(true);
  const [resumesError, setResumesError] = useState<string | null>(null);

  const [selectedResumeId, setSelectedResumeId] = useState<string>(
    activeResumeId ? String(activeResumeId) : '',
  );
  const [keyword, setKeyword] = useState('Python Developer');
  const [location, setLocation] = useState('Bengaluru');
  const [limit, setLimit] = useState(20);
  const [topK, setTopK] = useState(10);
  const [includeAi, setIncludeAi] = useState(false);

  const [data, setData] = useState<LiveJobRecommendationsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setResumesLoading(true);
      setResumesError(null);
      try {
        const list = await listUploadedResumes(50);
        if (!active) return;
        setResumes(list);
        if (!activeResumeId && list.length > 0) {
          setSelectedResumeId((prev) => prev || String(list[0].resume_id));
        }
      } catch (err) {
        if (!active) return;
        setResumesError(
          err instanceof Error ? err.message : 'Unable to load uploaded resume list.',
        );
      } finally {
        if (active) setResumesLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [activeResumeId]);

  const runMatching = useCallback(
    async (nextPage: number) => {
      const parsedId = Number.parseInt(selectedResumeId.trim(), 10);
      if (!Number.isInteger(parsedId) || parsedId < 1) {
        setValidationError('Please select an uploaded resume before requesting live matches.');
        return;
      }
      const cleanKeyword = keyword.trim();
      if (!cleanKeyword) {
        setValidationError('Please enter a job title or skill keyword.');
        return;
      }

      setValidationError(null);
      setErrorMessage(null);
      setErrorStatus(null);
      setLoading(true);
      try {
        const result = await fetchLiveRecommendations({
          resume_id: parsedId,
          keyword: cleanKeyword,
          location: location.trim() || 'India',
          page: nextPage,
          limit,
          top_k: topK,
          include_ai_explanation: includeAi,
        });
        setData(result);
        if (activeResumeId !== parsedId) {
          setActiveResumeIdManually(parsedId);
        }
      } catch (err) {
        setData(null);
        if (err instanceof ApiRequestError) {
          setErrorMessage(err.message);
          setErrorStatus(err.statusCode);
        } else {
          setErrorMessage(
            err instanceof Error ? err.message : 'Unable to generate live job recommendations.',
          );
          setErrorStatus(null);
        }
      } finally {
        setLoading(false);
      }
    },
    [
      selectedResumeId,
      keyword,
      location,
      limit,
      topK,
      includeAi,
      activeResumeId,
      setActiveResumeIdManually,
    ],
  );

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void runMatching(1);
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total_count / data.limit)) : 1;

  return (
    <div className="space-y-6">
      {/* Header banner distinguishing live AI matching from synthetic DB */}
      <div className="flex flex-col gap-3 rounded-2xl border border-blue-200 bg-blue-50/70 px-5 py-4 text-sm text-blue-950 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-2.5">
          <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-blue-700" aria-hidden="true" />
          <div>
            <p className="font-semibold">Personalized Matches for Live Indian Jobs</p>
            <p className="mt-0.5 text-xs text-blue-800">
              Compare live openings across India with your resume to find your best matches,
              highlight overlapping skills, and spot gaps before you apply.
            </p>
          </div>
        </div>
        <Link
          to="/live-jobs"
          className="inline-flex w-fit shrink-0 items-center gap-1 rounded-xl border border-blue-300 bg-white px-3 py-1.5 text-xs font-semibold text-blue-800 hover:bg-blue-100"
        >
          Browse All Live Jobs
        </Link>
      </div>

      {/* Controls form */}
      <form
        onSubmit={handleSubmit}
        className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
        noValidate
      >
        <div className="grid gap-4 md:grid-cols-12">
          {/* Resume selector */}
          <div className="md:col-span-4">
            <label
              htmlFor="live-rec-resume"
              className="mb-1.5 block text-xs font-medium text-slate-700"
            >
              Select Uploaded Resume
            </label>
            {resumesLoading ? (
              <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs text-slate-500">
                Loading uploaded resumes...
              </div>
            ) : resumes.length > 0 ? (
              <select
                id="live-rec-resume"
                value={selectedResumeId}
                onChange={(e) => setSelectedResumeId(e.target.value)}
                title={
                  resumes.find((r) => String(r.resume_id) === selectedResumeId)
                    ? `#${selectedResumeId} — ${resumes.find((r) => String(r.resume_id) === selectedResumeId)!.filename}`
                    : 'Select an uploaded resume'
                }
                className="h-[42px] w-full max-w-full truncate rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              >
                <option value="">Choose a resume...</option>
                {resumes.map((r) => (
                  <option
                    key={r.resume_id}
                    value={String(r.resume_id)}
                    title={`#${r.resume_id} — ${r.filename} (${r.skill_count} skills${r.has_embedding ? ', ready' : ''})`}
                  >
                    #{r.resume_id} — {formatDisplayFilename(r.filename)} ({r.skill_count} skills
                    {r.has_embedding ? ', ready' : ''})
                  </option>
                ))}
              </select>
            ) : (
              <div className="flex flex-wrap items-center gap-2">
                <input
                  id="live-rec-resume"
                  type="number"
                  min={1}
                  value={selectedResumeId}
                  onChange={(e) => setSelectedResumeId(e.target.value)}
                  placeholder="Resume ID"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
            )}
            {resumesError && (
              <p className="mt-1 text-[11px] text-amber-700">
                Could not list resumes ({resumesError}). You can enter a Resume ID directly.
              </p>
            )}
          </div>

          {/* Keyword */}
          <div className="md:col-span-4">
            <label
              htmlFor="live-rec-keyword"
              className="mb-1.5 block text-xs font-medium text-slate-700"
            >
              Job Title or Keyword
            </label>
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="live-rec-keyword"
                type="text"
                value={keyword}
                onChange={(e) => setKeyword(e.target.value)}
                placeholder="e.g., Python Developer"
                className="w-full rounded-xl border border-slate-300 py-2.5 pl-9 pr-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>

          {/* Location */}
          <div className="md:col-span-4">
            <label
              htmlFor="live-rec-location"
              className="mb-1.5 block text-xs font-medium text-slate-700"
            >
              Indian Location
            </label>
            <div className="relative">
              <MapPin
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="live-rec-location"
                type="text"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="Bengaluru, Pune, Remote India"
                className="w-full rounded-xl border border-slate-300 py-2.5 pl-9 pr-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-2 focus:ring-blue-600/20"
              />
            </div>
          </div>
        </div>

        {/* Secondary controls */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 pt-4">
          <div className="flex flex-wrap items-center gap-4">
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <span>Fetch per page</span>
              <select
                aria-label="Fetch per page"
                value={limit}
                onChange={(e) => setLimit(Number(e.target.value))}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs"
              >
                {[10, 20, 30, 50].map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-2 text-xs text-slate-700">
              <span>Top K ranked</span>
              <select
                aria-label="Top K ranked"
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs"
              >
                {[5, 10, 20, 30].map((v) => (
                  <option key={v} value={v}>
                    {v}
                  </option>
                ))}
              </select>
            </label>

            <label className="inline-flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={includeAi}
                onChange={(e) => setIncludeAi(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-blue-700 focus:ring-blue-600"
              />
              <span>Include AI career insights for top 5 matches (optional)</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-blue-700 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            {loading ? 'Matching Resume...' : 'Get Live Recommendations'}
          </button>
        </div>

        {/* Suggestion chips */}
        <div className="mt-4 flex flex-wrap gap-1.5">
          {ROLE_SUGGESTIONS.map((role) => (
            <button
              key={role}
              type="button"
              onClick={() => setKeyword(role)}
              className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700"
            >
              {role}
            </button>
          ))}
          {INDIA_LOCATION_SUGGESTIONS.map((city) => (
            <button
              key={city}
              type="button"
              onClick={() => setLocation(city)}
              className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700"
            >
              {city}
            </button>
          ))}
        </div>

        {validationError && (
          <p className="mt-3 text-xs font-medium text-red-600" role="alert">
            {validationError}
          </p>
        )}
      </form>

      {/* No resumes uploaded helper */}
      {!resumesLoading && resumes.length === 0 && !selectedResumeId && (
        <EmptyState
          icon={FileUp}
          title="No Resume Selected"
          description="Upload your PDF resume first to match it against live job openings and uncover skill gaps."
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
      )}

      {errorMessage && (
        <ErrorBanner
          title={classifyErrorTitle(errorStatus)}
          message={errorMessage}
          action={
            errorStatus === 404 ? (
              <Link
                to="/upload"
                className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
              >
                Upload Resume
              </Link>
            ) : (
              <button
                type="button"
                onClick={() => void runMatching(1)}
                className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
              >
                Retry
              </button>
            )
          }
        />
      )}

      {loading ? (
        <LoadingSpinner
          label="Finding your best live job matches..."
          className="py-16"
        />
      ) : data ? (
        data.recommendations.length === 0 ? (
          <EmptyState
            icon={CheckCircle2}
            title="No Matching Live Listings Found"
            description={`No live openings matched "${data.keyword}" in ${data.location}. Try a broader job title or location.`}
          />
        ) : (
          <div className="space-y-4">
            {/* Summary strip */}
            <div className="flex flex-col gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-900">
                  Top {data.returned_count} matches from {data.total_jobs_fetched} openings reviewed
                </span>
                <span>
                  ({data.total_count.toLocaleString('en-IN')} total in {data.location})
                </span>
              </div>
              {data.cached_provider_response && <Badge variant="neutral">Recently refreshed</Badge>}
            </div>

            <div className="flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-700" aria-hidden="true" />
              <span>
                Match scores show how closely each job preview aligns with your resume (0–100%),
                not your chances of getting hired.
              </span>
            </div>

            {/* Cards */}
            <div className="grid gap-4">
              {data.recommendations.map((item, index) => (
                <LiveRecommendationCard key={`${item.job_id}-${index}`} item={item} rank={index + 1} />
              ))}
            </div>

            {/* Pagination */}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
              <span>
                Page {data.page} of {totalPages.toLocaleString('en-IN')} ·{' '}
                {data.source_attribution}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={data.page <= 1 || loading}
                  onClick={() => void runMatching(data.page - 1)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                  Prev
                </button>
                <button
                  type="button"
                  disabled={data.page >= totalPages || data.page >= 50 || loading}
                  onClick={() => void runMatching(data.page + 1)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Next
                  <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
          </div>
        )
      ) : null}
    </div>
  );
}
