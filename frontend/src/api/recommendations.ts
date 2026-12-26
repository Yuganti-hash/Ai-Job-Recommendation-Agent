import { apiClient } from './client';
import type { RecommendationRequest, RecommendationResponse } from '../types/api';

export async function fetchRecommendations(
  payload: RecommendationRequest,
): Promise<RecommendationResponse> {
  const { data } = await apiClient.post<RecommendationResponse>(
    '/api/v1/recommendations',
    payload,
  );
  return data;
}

export async function fetchRecommendationsByResumeId(
  resumeId: number,
  params: Omit<RecommendationRequest, 'resume_id'> = {},
): Promise<RecommendationResponse> {
  const cleanParams: Record<string, string | number> = {};
  if (params.top_k !== undefined) cleanParams.top_k = params.top_k;
  if (params.location?.trim()) cleanParams.location = params.location.trim();
  if (params.experience_level?.trim()) cleanParams.experience_level = params.experience_level.trim();
  if (params.job_type?.trim()) cleanParams.job_type = params.job_type.trim();
  if (params.company_name?.trim()) cleanParams.company_name = params.company_name.trim();

  const { data } = await apiClient.get<RecommendationResponse>(
    `/api/v1/recommendations/${resumeId}`,
    { params: cleanParams },
  );
  return data;
}
