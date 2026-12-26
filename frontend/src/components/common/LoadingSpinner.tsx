import { Loader2 } from 'lucide-react';
import { cn } from '../../utils/format';

interface LoadingSpinnerProps {
  label?: string;
  className?: string;
}

export function LoadingSpinner({ label = 'Loading...', className }: LoadingSpinnerProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cn('flex items-center justify-center gap-2.5 py-8 text-sm text-slate-600', className)}
    >
      <Loader2 className="h-5 w-5 animate-spin text-blue-700" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}
