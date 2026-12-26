import { Filter, RotateCcw } from 'lucide-react';

export interface FilterState {
  location: string;
  company_name: string;
  experience_level: string;
  job_type: string;
  top_k: number;
}

interface JobFiltersBarProps {
  filters: FilterState;
  maxTopK?: number;
  loading?: boolean;
  onChange: (next: FilterState) => void;
  onApply: () => void;
  onReset: () => void;
}

export function JobFiltersBar({
  filters,
  maxTopK = 50,
  loading = false,
  onChange,
  onApply,
  onReset,
}: JobFiltersBarProps) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onApply();
      }}
      className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Filter className="h-4 w-4 text-blue-700" aria-hidden="true" />
          Recommendation Filters
        </div>
        <button
          type="button"
          onClick={onReset}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          Reset
        </button>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <div>
          <label htmlFor="filter-location" className="mb-1 block text-xs font-medium text-slate-600">
            Location
          </label>
          <input
            id="filter-location"
            type="text"
            value={filters.location}
            onChange={(e) => onChange({ ...filters, location: e.target.value })}
            placeholder="e.g. Bengaluru"
            className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
          />
        </div>

        <div>
          <label htmlFor="filter-company" className="mb-1 block text-xs font-medium text-slate-600">
            Company
          </label>
          <input
            id="filter-company"
            type="text"
            value={filters.company_name}
            onChange={(e) => onChange({ ...filters, company_name: e.target.value })}
            placeholder="e.g. Kestrel"
            className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
          />
        </div>

        <div>
          <label htmlFor="filter-exp" className="mb-1 block text-xs font-medium text-slate-600">
            Experience Level
          </label>
          <select
            id="filter-exp"
            value={filters.experience_level}
            onChange={(e) => onChange({ ...filters, experience_level: e.target.value })}
            className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
          >
            <option value="">All levels</option>
            <option value="Entry">Entry</option>
            <option value="Mid">Mid</option>
            <option value="Senior">Senior</option>
            <option value="Lead">Lead</option>
          </select>
        </div>

        <div>
          <label htmlFor="filter-type" className="mb-1 block text-xs font-medium text-slate-600">
            Job Type
          </label>
          <select
            id="filter-type"
            value={filters.job_type}
            onChange={(e) => onChange({ ...filters, job_type: e.target.value })}
            className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
          >
            <option value="">All types</option>
            <option value="Full-time">Full-time</option>
            <option value="Contract">Contract</option>
            <option value="Hybrid">Hybrid</option>
            <option value="Remote">Remote</option>
          </select>
        </div>

        <div>
          <label htmlFor="filter-topk" className="mb-1 block text-xs font-medium text-slate-600">
            Results (1–{maxTopK})
          </label>
          <input
            id="filter-topk"
            type="number"
            min={1}
            max={maxTopK}
            value={filters.top_k}
            onChange={(e) => {
              const parsed = Number.parseInt(e.target.value, 10);
              onChange({
                ...filters,
                top_k: Number.isFinite(parsed) ? Math.min(maxTopK, Math.max(1, parsed)) : 1,
              });
            }}
            className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
          />
        </div>
      </div>

      <div className="mt-4 flex justify-end">
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center justify-center rounded-xl bg-blue-700 px-5 py-2 text-sm font-medium text-white shadow-sm transition-colors hover:bg-blue-800 disabled:opacity-60"
        >
          {loading ? 'Updating...' : 'Apply Filters'}
        </button>
      </div>
    </form>
  );
}
