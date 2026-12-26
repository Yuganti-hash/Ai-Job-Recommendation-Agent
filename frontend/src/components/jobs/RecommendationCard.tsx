import { Building2, ExternalLink, Layers, MapPin } from 'lucide-react';
import type { RecommendedJobResponse } from '../../types/api';
import { formatPercentage } from '../../utils/format';
import { Badge } from '../common/Badge';

interface RecommendationCardProps {
  job: RecommendedJobResponse;
  rank: number;
}

export function RecommendationCard({ job, rank }: RecommendationCardProps) {
  const scoreVariant =
    job.similarity_score >= 70
      ? 'success'
      : job.similarity_score >= 45
        ? 'primary'
        : 'neutral';

  return (
    <article className="flex flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-shadow hover:shadow-md">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-slate-900 text-xs font-semibold text-white">
              {rank}
            </span>
            <h3 className="truncate text-base font-semibold text-slate-900">{job.title}</h3>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1">
              <Building2 className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {job.company_name}
            </span>
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {job.location}
            </span>
            <span className="inline-flex items-center gap-1">
              <Layers className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {job.experience_level} · {job.job_type}
            </span>
          </div>
        </div>

        <div className="shrink-0 text-left sm:text-right">
          <Badge variant={scoreVariant} className="text-xs font-semibold">
            {formatPercentage(job.similarity_score)} match
          </Badge>
          <p className="mt-1 text-[11px] text-slate-400">Resume alignment</p>
        </div>
      </div>

      {/* Subtle similarity bar */}
      <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
        <div
          className="h-full rounded-full bg-blue-600 transition-all"
          style={{ width: `${Math.min(100, Math.max(0, job.similarity_score))}%` }}
        />
      </div>

      <p className="mt-3 line-clamp-2 text-sm text-slate-600">{job.description}</p>

      <div className="mt-4 flex flex-wrap gap-1.5">
        {job.required_skills.map((skill) => (
          <Badge key={skill} variant="neutral">
            {skill}
          </Badge>
        ))}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
        <p className="text-xs text-slate-500">{job.explanation}</p>
        <a
          href={job.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:text-blue-800"
        >
          Job link
          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
        </a>
      </div>
    </article>
  );
}
