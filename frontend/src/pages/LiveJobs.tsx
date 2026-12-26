import {
  AlertCircle,
  Banknote,
  Building2,
  Calendar,
  ChevronLeft,
  ChevronRight,
  Clock,
  ExternalLink,
  Globe,
  MapPin,
  Search,
  Sparkles,
  Timer,
} from 'lucide-react';
import { useCallback, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ApiRequestError } from '../api/client';
import { searchLiveJobs } from '../api/liveJobs';
import { Badge } from '../components/common/Badge';
import { EmptyState } from '../components/common/EmptyState';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import type { LiveJobItem, LiveJobsResponse } from '../types/api';

const ROLE_SUGGESTIONS = [
  'Python Developer',
  'AI/ML Engineer',
  'Data Scientist',
  'Full Stack Developer',
  'Data Analyst',
  'Software Engineer',
] as const;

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

function classifyErrorTitle(statusCode: number | null): string {
  switch (statusCode) {
    case 400:
      return 'Invalid Search Location';
    case 429:
      return 'Rate Limit Reached';
    case 503:
      return 'Live Jobs Unavailable';
    case 504:
      return 'Search Timed Out';
    case 502:
      return 'Job Board Temporarily Unavailable';
    default:
      return 'Unable to Fetch Live Jobs';
  }
}

function LiveJobCard({ job }: { job: LiveJobItem }) {
  const formattedDate = formatPostedDate(job.posted_at);

  return (
    <article className="flex flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-shadow hover:shadow-md">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-slate-900">{job.title}</h3>
            <Badge variant="primary">Live External</Badge>
          </div>

          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1">
              <Building2 className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {job.company_name || 'Company not specified'}
            </span>
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {job.location}
            </span>
            {job.salary && (
              <span className="inline-flex items-center gap-1 font-medium text-emerald-700">
                <Banknote className="h-3.5 w-3.5" aria-hidden="true" />
                {job.salary}
              </span>
            )}
            {job.employment_type && (
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                {job.employment_type}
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
          {job.apply_url ? (
            <a
              href={job.apply_url}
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

      {job.description && (
        <p className="mt-3 line-clamp-3 text-sm leading-relaxed text-slate-600">
          {job.description}
        </p>
      )}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
        <span>Source: {job.source}</span>
        <span>External posting · Verify details on employer site</span>
      </div>
    </article>
  );
}

export function LiveJobs() {
  const [keyword, setKeyword] = useState('Python Developer');
  const [location, setLocation] = useState('Bengaluru');
  const [limit, setLimit] = useState(10);
  const [data, setData] = useState<LiveJobsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);

  const runSearch = useCallback(
    async (nextKeyword: string, nextLocation: string, nextPage: number, nextLimit: number) => {
      const cleanKeyword = nextKeyword.trim();
      if (!cleanKeyword) {
        setValidationError('Please enter a job title or skill keyword to search.');
        return;
      }

      setValidationError(null);
      setErrorMessage(null);
      setErrorStatus(null);
      setLoading(true);
      try {
        const result = await searchLiveJobs({
          keyword: cleanKeyword,
          location: nextLocation.trim() || 'India',
          page: nextPage,
          limit: nextLimit,
        });
        setData(result);
      } catch (err) {
        setData(null);
        if (err instanceof ApiRequestError) {
          setErrorMessage(err.message);
          setErrorStatus(err.statusCode);
        } else {
          setErrorMessage(err instanceof Error ? err.message : 'Unable to fetch live jobs.');
          setErrorStatus(null);
        }
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void runSearch(keyword, location, 1, limit);
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total_count / data.limit)) : 1;

  return (
    <div className="space-y-6">
      {/* Distinction banner */}
      <div className="flex flex-col gap-2 rounded-2xl border border-blue-200 bg-blue-50/70 px-5 py-4 text-sm text-blue-950 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-2.5">
          <Globe className="mt-0.5 h-5 w-5 shrink-0 text-blue-700" aria-hidden="true" />
          <div>
            <p className="font-semibold">Live Job Openings Across India</p>
            <p className="mt-0.5 text-xs text-blue-800">
              Browse current openings from employers across India and apply directly on the
              original job posting.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="primary" className="w-fit shrink-0">
            India Only
          </Badge>
          <Link
            to="/live-recommendations"
            className="inline-flex items-center gap-1.5 rounded-xl bg-blue-700 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-blue-800"
          >
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            Match with My Resume
          </Link>
        </div>
      </div>

      {/* Search card */}
      <form
        onSubmit={handleSubmit}
        className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
        noValidate
      >
        <div className="grid gap-4 md:grid-cols-12">
          <div className="md:col-span-5">
            <label
              htmlFor="live-job-keyword"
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
                id="live-job-keyword"
                type="text"
                value={keyword}
                onChange={(e) => setKeyword(e.target.value)}
                placeholder="e.g. Python Developer, AI/ML Engineer"
                className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2.5 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
              />
            </div>
          </div>

          <div className="md:col-span-4">
            <label
              htmlFor="live-job-location"
              className="mb-1.5 block text-xs font-medium text-slate-700"
            >
              Location (India)
            </label>
            <div className="relative">
              <MapPin
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="live-job-location"
                type="text"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="e.g. Bengaluru, Pune, Remote India"
                className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2.5 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
              />
            </div>
          </div>

          <div className="md:col-span-1">
            <label
              htmlFor="live-job-limit"
              className="mb-1.5 block text-xs font-medium text-slate-700"
            >
              Per Page
            </label>
            <select
              id="live-job-limit"
              value={limit}
              onChange={(e) => setLimit(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-2.5 text-sm text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
            >
              <option value={10}>10</option>
              <option value={20}>20</option>
              <option value={30}>30</option>
              <option value={50}>50</option>
            </select>
          </div>

          <div className="flex items-end md:col-span-2">
            <button
              type="submit"
              disabled={loading}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-blue-700 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-800 disabled:opacity-60"
            >
              <Search className="h-4 w-4" aria-hidden="true" />
              {loading ? 'Searching...' : 'Search'}
            </button>
          </div>
        </div>

        {/* Quick suggestions */}
        <div className="mt-4 space-y-2 border-t border-slate-100 pt-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[11px] font-medium uppercase tracking-wide text-slate-400">
              Roles:
            </span>
            {ROLE_SUGGESTIONS.map((role) => (
              <button
                key={role}
                type="button"
                onClick={() => setKeyword(role)}
                className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-600 transition-colors hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700"
              >
                {role}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[11px] font-medium uppercase tracking-wide text-slate-400">
              Cities:
            </span>
            {INDIA_LOCATION_SUGGESTIONS.map((city) => (
              <button
                key={city}
                type="button"
                onClick={() => setLocation(city)}
                className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-600 transition-colors hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700"
              >
                {city}
              </button>
            ))}
          </div>
        </div>
      </form>

      {validationError && <ErrorBanner title="Validation Error" message={validationError} />}

      {errorMessage && (
        <ErrorBanner
          title={classifyErrorTitle(errorStatus)}
          message={errorMessage}
          action={
            errorStatus === 429 ? (
              <span className="inline-flex items-center gap-1 text-xs font-medium text-red-700">
                <Timer className="h-3.5 w-3.5" aria-hidden="true" />
                Wait &amp; retry
              </span>
            ) : (
              <button
                type="button"
                onClick={() => void runSearch(keyword, location, 1, limit)}
                className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
              >
                Retry
              </button>
            )
          }
        />
      )}

      {loading && <LoadingSpinner label="Searching live job openings across India..." />}

      {!loading && !data && !errorMessage && (
        <EmptyState
          icon={Globe}
          title="Search Live Job Opportunities in India"
          description="Enter a job title and Indian city above, then click Search to discover current openings."
        />
      )}

      {!loading && data && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-slate-900">
                {data.total_count.toLocaleString()} live listing
                {data.total_count === 1 ? '' : 's'}
              </span>
              <span>
                for &ldquo;{data.keyword}&rdquo; in <span className="font-medium">{data.location}</span>
              </span>
              {data.cached && <Badge variant="neutral">Recently refreshed</Badge>}
            </div>
            <span className="inline-flex items-center gap-1 text-slate-500">
              <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
              {data.source_attribution}
            </span>
          </div>

          {data.jobs.length === 0 ? (
            <EmptyState
              icon={Search}
              title="No Live Jobs Found"
              description="No live listings matched this search. Try a broader job title or select 'India' as the location."
            />
          ) : (
            <div className="space-y-4">
              {data.jobs.map((job) => (
                <LiveJobCard key={job.id} job={job} />
              ))}

              {/* Pagination */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3">
                <p className="text-xs text-slate-600">
                  Page <span className="font-semibold text-slate-900">{data.page}</span> of{' '}
                  <span className="font-semibold text-slate-900">{totalPages}</span> (showing{' '}
                  {data.returned_count} listings)
                </p>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={data.page <= 1 || loading}
                    onClick={() => void runSearch(data.keyword, location, data.page - 1, data.limit)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={data.page >= totalPages || data.page >= 50 || loading}
                    onClick={() => void runSearch(data.keyword, location, data.page + 1, data.limit)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    Next
                    <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
