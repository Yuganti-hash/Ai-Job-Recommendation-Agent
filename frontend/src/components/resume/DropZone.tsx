import { FileText, UploadCloud, X } from 'lucide-react';
import { useRef, useState, type DragEvent } from 'react';
import { cn, formatFileSize } from '../../utils/format';

export const MAX_PDF_BYTES = 5 * 1024 * 1024; // 5 MB backend limit

interface DropZoneProps {
  selectedFile: File | null;
  onSelectFile: (file: File | null) => void;
  onValidationError: (message: string | null) => void;
  disabled?: boolean;
}

export function DropZone({
  selectedFile,
  onSelectFile,
  onValidationError,
  disabled = false,
}: DropZoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);

  const validateAndPick = (file: File | undefined) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      onValidationError('Only PDF files (.pdf) are supported.');
      onSelectFile(null);
      return;
    }
    if (file.size === 0) {
      onValidationError('The selected PDF file is empty.');
      onSelectFile(null);
      return;
    }
    if (file.size > MAX_PDF_BYTES) {
      onValidationError('File exceeds the 5 MB maximum upload limit.');
      onSelectFile(null);
      return;
    }
    onValidationError(null);
    onSelectFile(file);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    if (disabled) return;
    validateAndPick(event.dataTransfer.files[0]);
  };

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => !disabled && inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if ((e.key === 'Enter' || e.key === ' ') && !disabled) {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        aria-label="Upload PDF resume drop zone"
        className={cn(
          'flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors',
          dragging
            ? 'border-blue-600 bg-blue-50'
            : 'border-slate-300 bg-slate-50/70 hover:border-blue-500 hover:bg-blue-50/40',
          disabled && 'cursor-not-allowed opacity-60',
        )}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,application/pdf"
          className="hidden"
          disabled={disabled}
          onChange={(e) => validateAndPick(e.target.files?.[0])}
        />
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-blue-100 text-blue-700">
          <UploadCloud className="h-6 w-6" aria-hidden="true" />
        </div>
        <p className="text-sm font-semibold text-slate-900">
          Drag and drop your PDF resume here, or <span className="text-blue-700">browse files</span>
        </p>
        <p className="mt-1 text-xs text-slate-500">Text-based PDF only · Maximum file size 5 MB</p>
      </div>

      {selectedFile && (
        <div className="mt-3 flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-700">
              <FileText className="h-4 w-4" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-slate-900">{selectedFile.name}</p>
              <p className="text-xs text-slate-500">{formatFileSize(selectedFile.size)}</p>
            </div>
          </div>
          <button
            type="button"
            disabled={disabled}
            onClick={(e) => {
              e.stopPropagation();
              onSelectFile(null);
              if (inputRef.current) inputRef.current.value = '';
            }}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            aria-label="Remove selected file"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}
    </div>
  );
}
