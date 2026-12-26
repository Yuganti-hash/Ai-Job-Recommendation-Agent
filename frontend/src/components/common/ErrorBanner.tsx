import { AlertCircle } from 'lucide-react';
import type { ReactNode } from 'react';

interface ErrorBannerProps {
  title?: string;
  message: string;
  action?: ReactNode;
}

export function ErrorBanner({ title = 'Request Error', message, action }: ErrorBannerProps) {
  return (
    <div
      role="alert"
      className="flex flex-col gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3.5 text-sm text-red-800 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-2.5">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" aria-hidden="true" />
        <div>
          <p className="font-semibold text-red-900">{title}</p>
          <p className="mt-0.5 text-red-700">{message}</p>
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
