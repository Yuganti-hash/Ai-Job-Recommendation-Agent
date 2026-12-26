import { FileText, Menu, User } from 'lucide-react';
import { useWorkspace } from '../../hooks/useWorkspace';
import { Badge } from '../common/Badge';

interface TopHeaderProps {
  title: string;
  onOpenMenu: () => void;
}

export function TopHeader({ title, onOpenMenu }: TopHeaderProps) {
  const { activeResumeId } = useWorkspace();

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-6 lg:px-8">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMenu}
          className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 hover:text-slate-900 lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <h1 className="text-lg font-semibold text-slate-900 sm:text-xl">{title}</h1>
      </div>

      <div className="flex items-center gap-3">
        {activeResumeId ? (
          <Badge variant="primary" className="hidden sm:inline-flex">
            <FileText className="h-3.5 w-3.5" aria-hidden="true" />
            Resume #{activeResumeId}
          </Badge>
        ) : (
          <Badge variant="neutral" className="hidden sm:inline-flex">
            No resume selected
          </Badge>
        )}

        {/* Neutral workspace placeholder — no fabricated user profile */}
        <div
          className="flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 py-1 pl-1.5 pr-3"
          aria-label="Guest workspace placeholder"
        >
          <div className="flex h-7 w-7 items-center justify-center rounded-full bg-slate-200 text-slate-600">
            <User className="h-4 w-4" aria-hidden="true" />
          </div>
          <span className="hidden text-xs font-medium text-slate-700 sm:inline">
            Candidate Workspace
          </span>
        </div>
      </div>
    </header>
  );
}
