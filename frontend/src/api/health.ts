import { apiClient } from './client';
import type {
  ApiStatusResponse,
  DatabaseHealthResponse,
  EmbeddingGenerationResponse,
  EmbeddingStatusResponse,
  HealthResponse,
} from '../types/api';

export async function fetchHealth(): Promise<HealthResponse> {
  const { data } = await apiClient.get<HealthResponse>('/health');
  return data;
}

export async function fetchApiStatus(): Promise<ApiStatusResponse> {
  const { data } = await apiClient.get<ApiStatusResponse>('/api/v1/status');
  return data;
}

export async function fetchDatabaseHealth(): Promise<DatabaseHealthResponse> {
  const { data } = await apiClient.get<DatabaseHealthResponse>('/api/v1/database/health');
  return data;
}

export async function fetchEmbeddingStatus(): Promise<EmbeddingStatusResponse> {
  const { data } = await apiClient.get<EmbeddingStatusResponse>('/api/v1/embeddings/status');
  return data;
}

export async function triggerResumeEmbeddings(
  batchSize = 32,
  force = false,
): Promise<EmbeddingGenerationResponse> {
  const { data } = await apiClient.post<EmbeddingGenerationResponse>(
    '/api/v1/embeddings/resumes',
    { batch_size: batchSize, force },
    { timeout: 120000 },
  );
  return data;
}

export async function triggerJobEmbeddings(
  batchSize = 32,
  force = false,
): Promise<EmbeddingGenerationResponse> {
  const { data } = await apiClient.post<EmbeddingGenerationResponse>(
    '/api/v1/embeddings/jobs',
    { batch_size: batchSize, force },
    { timeout: 300000 },
  );
  return data;
}
