import { apiClient } from './client';
import type { AIAnalysisRequest, AIAnalysisResponse } from '../types/api';

export async function runAIAnalysis(
  resumeId: number,
  payload: AIAnalysisRequest = {},
): Promise<AIAnalysisResponse> {
  const { data } = await apiClient.post<AIAnalysisResponse>(
    `/api/v1/recommendations/${resumeId}/ai-analysis`,
    payload,
    { timeout: 120000 },
  );
  return data;
}
