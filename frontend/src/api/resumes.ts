import { apiClient } from './client';
import type { ResumeSummaryItem } from '../types/api';

export async function listUploadedResumes(limit = 50): Promise<ResumeSummaryItem[]> {
  const { data } = await apiClient.get<ResumeSummaryItem[]>('/api/v1/resume', {
    params: { limit },
  });
  return data;
}
