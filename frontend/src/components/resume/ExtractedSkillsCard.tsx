import { ArrowRight, CheckCircle2, Sparkles } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { ResumeUploadResponse } from '../../types/api';
import { Badge } from '../common/Badge';

interface ExtractedSkillsCardProps {
  result: ResumeUploadResponse;
}

const CATEGORIES = [
  { key: 'programming_languages', label: 'Programming Languages' },
  { key: 'frameworks', label: 'Frameworks & Libraries' },
  { key: 'databases', label: 'Databases' },
  { key: 'tools', label: 'Tools & Platforms' },
] as const;

export function ExtractedSkillsCard({ result }: ExtractedSkillsCardProps) {
  const { extracted_skills } = result;
  const totalSkills = extracted_skills.technical_skills.length;

  return (
    <div className="rounded-2xl border border-emerald-200 bg-white p-6 shadow-sm">
      <div className="flex flex-col gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700">
            <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Resume Processed Successfully
            </h2>
            <p className="text-xs text-slate-500">
              Resume <span className="font-semibold text-slate-700">#{result.resume_id}</span> ·
              Saved as <span className="font-mono text-slate-700">{result.filename}</span>
            </p>
          </div>
        </div>
        <Badge variant="success">{totalSkills} skills detected</Badge>
      </div>

      <div className="mt-5 grid gap-4 md:grid-cols-2">
        {CATEGORIES.map(({ key, label }) => {
          const items = extracted_skills[key];
          return (
            <div key={key} className="rounded-xl border border-slate-100 bg-slate-50/70 p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                {label}
              </p>
              {items.length > 0 ? (
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {items.map((skill) => (
                    <Badge key={skill} variant="primary">
                      {skill}
                    </Badge>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-xs text-slate-400">None detected in resume text.</p>
              )}
            </div>
          );
        })}
      </div>

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
        <p className="text-xs text-slate-500">
          Your full resume text stays private. You&apos;re ready to explore tailored job matches.
        </p>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/recommendations"
            className="inline-flex items-center gap-1.5 rounded-xl bg-blue-700 px-4 py-2 text-sm font-medium text-white shadow-sm transition-colors hover:bg-blue-800"
          >
            View Recommendations
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
          <Link
            to="/skill-gap"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
          >
            <Sparkles className="h-4 w-4 text-blue-700" aria-hidden="true" />
            Run Skill Gap Analysis
          </Link>
        </div>
      </div>
    </div>
  );
}
