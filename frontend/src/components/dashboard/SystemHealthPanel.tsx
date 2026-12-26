import { CheckCircle2, Database, Server, Sparkles, XCircle } from 'lucide-react';
import type {
  ApiStatusResponse,
  DatabaseHealthResponse,
  EmbeddingStatusResponse,
} from '../../types/api';
import { Badge } from '../common/Badge';

interface SystemHealthPanelProps {
  apiStatus: ApiStatusResponse | null;
  dbHealth: DatabaseHealthResponse | null;
  embeddingStatus: EmbeddingStatusResponse | null;
}

export function SystemHealthPanel({
  apiStatus,
  dbHealth,
  embeddingStatus,
}: SystemHealthPanelProps) {
  const items = [
    {
      label: 'Matching Service',
      icon: Server,
      ok: apiStatus?.status === 'operational',
      detail: apiStatus?.status === 'operational' ? 'Operational' : 'Unavailable',
    },
    {
      label: 'Resume & Job Library',
      icon: Database,
      ok: dbHealth?.status === 'connected',
      detail: dbHealth?.status === 'connected' ? 'Connected' : 'Disconnected',
    },
    {
      label: 'Smart Matching Engine',
      icon: Sparkles,
      ok: embeddingStatus !== null,
      detail: embeddingStatus !== null ? 'Ready' : 'Unavailable',
    },
  ];

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-900">Service Status</h2>
        <Badge variant="neutral">Live</Badge>
      </div>
      <div className="space-y-3">
        {items.map(({ label, icon: Icon, ok, detail }) => (
          <div
            key={label}
            className="flex items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50/70 px-3.5 py-2.5"
          >
            <div className="flex items-center gap-2.5">
              <Icon className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <div>
                <p className="text-xs font-semibold text-slate-800">{label}</p>
                <p className="text-xs text-slate-500">{detail}</p>
              </div>
            </div>
            {ok ? (
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" aria-label="Healthy" />
            ) : (
              <XCircle className="h-4 w-4 shrink-0 text-amber-600" aria-label="Check required" />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
