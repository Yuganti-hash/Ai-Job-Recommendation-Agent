import { AlertTriangle, Building2, CheckCircle2, Info, MapPin, Sparkles } from 'lucide-react';
import type { JobAIAnalysisResponse } from '../../types/api';
import { formatPercentage, humanizeExplanationStatus } from '../../utils/format';
import { Badge } from '../common/Badge';

interface AnalysisCardProps {
  item: JobAIAnalysisResponse;
}

export function AnalysisCard({ item }: AnalysisCardProps) {
  const aiAvailable = item.explanation_status === 'available' && item.ai_explanation !== null;

  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      {/* Header */}
      <div className="flex flex-col gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h3 className="text-base font-semibold text-slate-900">{item.title}</h3>
          <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
            <span className="inline-flex items-center gap-1">
              <Building2 className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {item.company_name}
            </span>
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              {item.location}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <Badge variant="primary">
            Alignment: {formatPercentage(item.semantic_similarity_score)}
          </Badge>
          <Badge variant={item.skill_coverage_percentage >= 70 ? 'success' : 'warning'}>
            Skill Coverage: {formatPercentage(item.skill_coverage_percentage)}
          </Badge>
        </div>
      </div>

      {/* Deterministic Skill Gap */}
      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-emerald-100 bg-emerald-50/50 p-4">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-emerald-800">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            Matched Skills ({item.matched_skills.length})
          </div>
          {item.matched_skills.length > 0 ? (
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {item.matched_skills.map((skill) => (
                <Badge key={skill} variant="success">
                  {skill}
                </Badge>
              ))}
            </div>
          ) : (
            <p className="mt-2 text-xs text-slate-600">No required skills matched extracted skills.</p>
          )}
        </div>

        <div className="rounded-xl border border-amber-100 bg-amber-50/50 p-4">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-amber-800">
            <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
            Not Detected in Resume ({item.missing_skills.length})
          </div>
          {item.missing_skills.length > 0 ? (
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {item.missing_skills.map((skill) => (
                <Badge key={skill} variant="warning">
                  {skill}
                </Badge>
              ))}
            </div>
          ) : (
            <p className="mt-2 text-xs text-slate-600">
              All listed required skills were detected in the uploaded resume.
            </p>
          )}
        </div>
      </div>

      <p className="mt-2.5 flex items-start gap-1.5 text-xs text-slate-500">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
        <span>{item.skill_gap_note}</span>
      </p>

      {/* AI Explanation Section */}
      <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-700">
            <Sparkles className="h-3.5 w-3.5 text-blue-700" aria-hidden="true" />
            AI Career Insights
          </div>
          <Badge variant={aiAvailable ? 'success' : 'neutral'}>
            {humanizeExplanationStatus(item.explanation_status)}
          </Badge>
        </div>

        {aiAvailable && item.ai_explanation ? (
          <div className="space-y-3 text-sm text-slate-700">
            <p>{item.ai_explanation.match_summary}</p>
            <p className="text-xs text-slate-600">{item.ai_explanation.skill_gap_summary}</p>

            {item.learning_priorities.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-slate-800">Learning Priorities</p>
                <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-slate-700">
                  {item.learning_priorities.map((priority) => (
                    <li key={priority}>{priority}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="rounded-lg border border-blue-100 bg-blue-50/60 px-3 py-2 text-xs text-blue-900">
              <span className="font-semibold">Readiness note: </span>
              {item.ai_explanation.readiness_recommendation}
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-600">
            {item.explanation_error ??
              'AI insights are currently unavailable. Your matched and missing skills are shown above.'}
          </p>
        )}
      </div>
    </article>
  );
}
