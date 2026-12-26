import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { JobAIAnalysisResponse } from '../../types/api';

interface SkillCoverageChartProps {
  results: JobAIAnalysisResponse[];
}

export function SkillCoverageChart({ results }: SkillCoverageChartProps) {
  const chartData = results.map((item) => ({
    name: item.title.length > 22 ? `${item.title.slice(0, 20)}…` : item.title,
    similarity: Number(item.semantic_similarity_score.toFixed(2)),
    coverage: Number(item.skill_coverage_percentage.toFixed(2)),
  }));

  if (chartData.length === 0) return null;

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4">
        <h2 className="text-sm font-semibold text-slate-900">
          Resume Alignment vs. Skill Coverage
        </h2>
        <p className="text-xs text-slate-500">
          Compare how closely each role aligns with your resume alongside required skill overlap.
          Neither score predicts hiring outcomes.
        </p>
      </div>
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={chartData} margin={{ top: 8, right: 12, left: -12, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis
              dataKey="name"
              tick={{ fontSize: 11, fill: '#475569' }}
              angle={-15}
              textAnchor="end"
              height={55}
            />
            <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#475569' }} unit="%" />
            <Tooltip
              formatter={(value: number) => `${value.toFixed(2)}%`}
              contentStyle={{
                borderRadius: '12px',
                border: '1px solid #e2e8f0',
                fontSize: '12px',
              }}
            />
            <Legend wrapperStyle={{ fontSize: '12px' }} />
            <Bar
              dataKey="similarity"
              name="Resume Alignment (%)"
              fill="#1d4ed8"
              radius={[6, 6, 0, 0]}
            />
            <Bar
              dataKey="coverage"
              name="Skill Coverage (%)"
              fill="#0f766e"
              radius={[6, 6, 0, 0]}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
