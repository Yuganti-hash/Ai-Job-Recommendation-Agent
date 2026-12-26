import { RefreshCw, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { API_BASE_URL } from '../api/client';
import {
  fetchApiStatus,
  fetchDatabaseHealth,
  fetchEmbeddingStatus,
  triggerJobEmbeddings,
  triggerResumeEmbeddings,
} from '../api/health';
import { Badge } from '../components/common/Badge';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import { useWorkspace } from '../hooks/useWorkspace';
import type {
  ApiStatusResponse,
  DatabaseHealthResponse,
  EmbeddingStatusResponse,
} from '../types/api';

export function Settings() {
  const { activeResumeId, setActiveResumeIdManually, clearWorkspace } = useWorkspace();

  const [resumeIdInput, setResumeIdInput] = useState(activeResumeId ? String(activeResumeId) : '');
  const [loading, setLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [apiStatus, setApiStatus] = useState<ApiStatusResponse | null>(null);
  const [dbHealth, setDbHealth] = useState<DatabaseHealthResponse | null>(null);
  const [embeddingStatus, setEmbeddingStatus] = useState<EmbeddingStatusResponse | null>(null);

  const refreshStatus = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [statusRes, dbRes, embRes] = await Promise.allSettled([
        fetchApiStatus(),
        fetchDatabaseHealth(),
        fetchEmbeddingStatus(),
      ]);
      if (statusRes.status === 'fulfilled') setApiStatus(statusRes.value);
      if (dbRes.status === 'fulfilled') setDbHealth(dbRes.value);
      if (embRes.status === 'fulfilled') setEmbeddingStatus(embRes.value);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to fetch system status.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshStatus();
  }, [refreshStatus]);

  const handleSaveResumeId = () => {
    const trimmed = resumeIdInput.trim();
    if (!trimmed) {
      setActiveResumeIdManually(null);
      setMessage('Cleared active resume ID.');
      return;
    }
    const parsed = Number.parseInt(trimmed, 10);
    if (!Number.isInteger(parsed) || parsed < 1) {
      setError('Resume ID must be a positive integer.');
      return;
    }
    setError(null);
    setActiveResumeIdManually(parsed);
    setMessage(`Active resume ID set to #${parsed}.`);
  };

  const handleGenerateEmbeddings = async (target: 'jobs' | 'resumes') => {
    setActionBusy(true);
    setError(null);
    setMessage(null);
    try {
      const res =
        target === 'jobs'
          ? await triggerJobEmbeddings(32, false)
          : await triggerResumeEmbeddings(32, false);
      setMessage(
        `Prepared ${res.successful_embeddings} ${target === 'jobs' ? 'job' : 'resume'} record${res.successful_embeddings === 1 ? '' : 's'} for matching (${res.skipped_records} skipped).`,
      );
      await refreshStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to prepare records for matching.');
    } finally {
      setActionBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}
      {message && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {message}
        </div>
      )}

      {/* Service status summary */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-slate-900">Service Status</h2>
          <button
            type="button"
            onClick={() => void refreshStatus()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Refresh
          </button>
        </div>

        {loading ? (
          <LoadingSpinner label="Checking service status..." />
        ) : (
          <dl className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4">
              <dt className="text-xs font-medium text-slate-500">Service URL</dt>
              <dd className="mt-1 truncate font-mono text-sm text-slate-900">{API_BASE_URL}</dd>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4">
              <dt className="text-xs font-medium text-slate-500">App Status</dt>
              <dd className="mt-1">
                <Badge variant={apiStatus?.status === 'operational' ? 'success' : 'warning'}>
                  {apiStatus?.status === 'operational' ? 'Operational' : 'Unavailable'}
                </Badge>
              </dd>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4">
              <dt className="text-xs font-medium text-slate-500">Resume &amp; Job Library</dt>
              <dd className="mt-1">
                <Badge variant={dbHealth?.status === 'connected' ? 'success' : 'warning'}>
                  {dbHealth?.status === 'connected' ? 'Connected' : 'Disconnected'}
                </Badge>
              </dd>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4">
              <dt className="text-xs font-medium text-slate-500">Smart Matching</dt>
              <dd className="mt-1">
                <Badge variant={embeddingStatus !== null ? 'success' : 'warning'}>
                  {embeddingStatus !== null ? 'Ready' : 'Unavailable'}
                </Badge>
              </dd>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4">
              <dt className="text-xs font-medium text-slate-500">Jobs Ready</dt>
              <dd className="mt-1 text-sm font-semibold text-slate-900">
                {embeddingStatus
                  ? `${embeddingStatus.jobs_with_embeddings} / ${embeddingStatus.total_jobs}`
                  : '—'}
              </dd>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4">
              <dt className="text-xs font-medium text-slate-500">Resumes Ready</dt>
              <dd className="mt-1 text-sm font-semibold text-slate-900">
                {embeddingStatus
                  ? `${embeddingStatus.resumes_with_embeddings} / ${embeddingStatus.total_resumes}`
                  : '—'}
              </dd>
            </div>
          </dl>
        )}

        <div className="mt-5 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
          <button
            type="button"
            disabled={actionBusy}
            onClick={() => void handleGenerateEmbeddings('jobs')}
            className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            Prepare Missing Jobs
          </button>
          <button
            type="button"
            disabled={actionBusy}
            onClick={() => void handleGenerateEmbeddings('resumes')}
            className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            Prepare Missing Resumes
          </button>
        </div>
      </section>

      {/* Active Resume Session Management */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">Active Resume Session</h2>
        <p className="mt-1 text-xs text-slate-500">
          Only your resume ID, safe filename, and skill count are saved in this browser. Your
          name, email, and resume text are never stored here.
        </p>

        <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="w-full sm:max-w-xs">
            <label htmlFor="manual-resume-id" className="mb-1 block text-xs font-medium text-slate-600">
              Switch Active Resume ID
            </label>
            <input
              id="manual-resume-id"
              type="number"
              min={1}
              value={resumeIdInput}
              onChange={(e) => setResumeIdInput(e.target.value)}
              placeholder="e.g. 1"
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm text-slate-900 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
            />
          </div>
          <button
            type="button"
            onClick={handleSaveResumeId}
            className="rounded-xl bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
          >
            Set Resume ID
          </button>
          <button
            type="button"
            onClick={() => {
              clearWorkspace();
              setResumeIdInput('');
              setMessage('Cleared local workspace session.');
            }}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-100"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Clear Session
          </button>
        </div>
      </section>
    </div>
  );
}
