import { apiClient } from './client';
import type { ResumeUploadResponse } from '../types/api';

export interface UploadResumePayload {
  file: File;
  candidateName: string;
  candidateEmail: string;
  onProgress?: (percent: number) => void;
}

export async function uploadResume({
  file,
  candidateName,
  candidateEmail,
  onProgress,
}: UploadResumePayload): Promise<ResumeUploadResponse> {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('candidate_name', candidateName.trim());
  formData.append('candidate_email', candidateEmail.trim());

  const { data } = await apiClient.post<ResumeUploadResponse>(
    '/api/v1/resume/upload',
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      onUploadProgress: (event) => {
        if (onProgress && event.total) {
          onProgress(Math.round((event.loaded * 100) / event.total));
        }
      },
    },
  );
  return data;
}
