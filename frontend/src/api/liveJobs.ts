import { apiClient } from './client';
import type { LiveJobsResponse } from '../types/api';

export interface SearchLiveJobsParams {
  keyword: string;
  location?: string;
  page?: number;
  limit?: number;
}

export async function searchLiveJobs(params: SearchLiveJobsParams): Promise<LiveJobsResponse> {
  const { data } = await apiClient.get<LiveJobsResponse>('/api/v1/jobs/live', {
    params: {
      keyword: params.keyword.trim(),
      location: params.location?.trim() || 'India',
      page: params.page ?? 1,
      limit: params.limit ?? 20,
    },
  });
  return data;
}
