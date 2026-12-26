import { FileUp, Loader2 } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { triggerResumeEmbeddings } from '../api/health';
import { uploadResume } from '../api/resume';
import { ErrorBanner } from '../components/common/ErrorBanner';
import { DropZone } from '../components/resume/DropZone';
import { ExtractedSkillsCard } from '../components/resume/ExtractedSkillsCard';
import { useWorkspace } from '../hooks/useWorkspace';

interface UploadFormValues {
  candidateName: string;
  candidateEmail: string;
}

export function UploadResume() {
  const { lastUploadResult, setActiveResumeFromUpload } = useWorkspace();
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [embeddingNote, setEmbeddingNote] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<UploadFormValues>({
    defaultValues: { candidateName: '', candidateEmail: '' },
  });

  const onSubmit = async (values: UploadFormValues) => {
    if (!selectedFile) {
      setFileError('Please select a PDF resume file before uploading.');
      return;
    }
    setFileError(null);
    setApiError(null);
    setEmbeddingNote(null);
    setUploading(true);
    setProgress(0);

    try {
      const result = await uploadResume({
        file: selectedFile,
        candidateName: values.candidateName,
        candidateEmail: values.candidateEmail,
        onProgress: setProgress,
      });
      setActiveResumeFromUpload(result);
      setSelectedFile(null);

      // Automatically trigger resume embedding generation so recommendations work right away.
      try {
        await triggerResumeEmbeddings(32, false);
        setEmbeddingNote('Your resume is ready for personalized job recommendations.');
      } catch {
        setEmbeddingNote(
          'Your resume was uploaded, though match preparation could not finish automatically. You can retry from Settings.',
        );
      }
    } catch (err) {
      setApiError(err instanceof Error ? err.message : 'Failed to upload resume.');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-5">
          <h2 className="text-base font-semibold text-slate-900">Upload Your Resume</h2>
          <p className="mt-1 text-sm text-slate-600">
            Upload a text-based PDF resume to extract your skills and unlock personalized job
            matches. Your name and email are kept private and are never saved in your browser.
          </p>
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-5" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="candidate-name"
                className="mb-1.5 block text-xs font-medium text-slate-700"
              >
                Candidate Full Name <span className="text-red-600">*</span>
              </label>
              <input
                id="candidate-name"
                type="text"
                autoComplete="name"
                disabled={uploading}
                placeholder="Jane Doe"
                {...register('candidateName', {
                  required: 'Candidate full name is required.',
                  validate: (v) => v.trim().length > 0 || 'Candidate full name cannot be blank.',
                })}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
              />
              {errors.candidateName && (
                <p className="mt-1 text-xs text-red-600">{errors.candidateName.message}</p>
              )}
            </div>

            <div>
              <label
                htmlFor="candidate-email"
                className="mb-1.5 block text-xs font-medium text-slate-700"
              >
                Candidate Email <span className="text-red-600">*</span>
              </label>
              <input
                id="candidate-email"
                type="email"
                autoComplete="email"
                disabled={uploading}
                placeholder="jane.doe@example.com"
                {...register('candidateEmail', {
                  required: 'Candidate email is required.',
                  pattern: {
                    value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
                    message: 'Enter a valid email address.',
                  },
                })}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
              />
              {errors.candidateEmail && (
                <p className="mt-1 text-xs text-red-600">{errors.candidateEmail.message}</p>
              )}
            </div>
          </div>

          <DropZone
            selectedFile={selectedFile}
            onSelectFile={setSelectedFile}
            onValidationError={setFileError}
            disabled={uploading}
          />

          {fileError && <ErrorBanner title="Invalid File" message={fileError} />}
          {apiError && <ErrorBanner title="Upload Failed" message={apiError} />}

          {uploading && (
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs text-slate-600">
                <span>Uploading and extracting text...</span>
                <span>{progress}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className="h-full rounded-full bg-blue-600 transition-all duration-200"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={uploading}
              className="inline-flex items-center gap-2 rounded-xl bg-blue-700 px-5 py-2.5 text-sm font-medium text-white shadow-sm transition-colors hover:bg-blue-800 disabled:opacity-60"
            >
              {uploading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Processing Resume...
                </>
              ) : (
                <>
                  <FileUp className="h-4 w-4" aria-hidden="true" />
                  Upload &amp; Extract Skills
                </>
              )}
            </button>
          </div>
        </form>
      </div>

      {embeddingNote && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-xs text-blue-900">
          {embeddingNote}
        </div>
      )}

      {lastUploadResult && <ExtractedSkillsCard result={lastUploadResult} />}
    </div>
  );
}
