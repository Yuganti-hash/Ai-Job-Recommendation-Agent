import { apiClient } from './client';
import type { LiveJobRecommendationsResponse } from '../types/api';

export interface FetchLiveRecommendationsParams {
  resume_id: number;
  keyword: string;
  location?: string;
  page?: number;
  limit?: number;
  top_k?: number;
  include_ai_explanation?: boolean;
}

export async function fetchLiveRecommendations(
  params: FetchLiveRecommendationsParams,
): Promise<LiveJobRecommendationsResponse> {
  const { data } = await apiClient.get<LiveJobRecommendationsResponse>(
    `/api/v1/recommendations/live/${params.resume_id}`,
    {
      params: {
        keyword: params.keyword.trim(),
        location: params.location?.trim() || 'India',
        page: params.page ?? 1,
        limit: params.limit ?? 20,
        top_k: params.top_k ?? 10,
        include_ai_explanation: params.include_ai_explanation ?? false,
      },
    },
  );
  return data;
}
