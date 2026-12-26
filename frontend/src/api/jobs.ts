import { apiClient } from './client';
import type { JobListResponse, JobResponse } from '../types/api';

export interface ListJobsParams {
  q?: string;
  company?: string;
  location?: string;
  experience_level?: string;
  job_type?: string;
  page?: number;
  page_size?: number;
}

export async function listJobs(params: ListJobsParams = {}): Promise<JobListResponse> {
  const { data } = await apiClient.get<JobListResponse>('/api/v1/jobs', { params });
  return data;
}

export async function fetchJobById(jobId: number): Promise<JobResponse> {
  const { data } = await apiClient.get<JobResponse>(`/api/v1/jobs/${jobId}`);
  return data;
}
