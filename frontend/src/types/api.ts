export interface RootStatusResponse {
  message: string;
  application: string;
  version: string;
  environment: string;
  docs: string;
}

export interface HealthResponse {
  status: string;
  application: string;
}

export interface ApiStatusResponse {
  status: string;
  application: string;
  api_version: string;
  environment: string;
  database_configured: boolean;
}

export interface DatabaseHealthResponse {
  status: string;
  database: string;
  pgvector: string;
  detail?: string;
  error?: string;
}

export interface ExtractedSkillsSchema {
  technical_skills: string[];
  programming_languages: string[];
  frameworks: string[];
  databases: string[];
  tools: string[];
}

export interface ResumeUploadResponse {
  resume_id: number;
  candidate_id: number;
  filename: string;
  extracted_skills: ExtractedSkillsSchema;
  education: string[];
  experience: string[];
  projects: string[];
  processing_status: string;
}

export interface JobResponse {
  id: number;
  title: string;
  company_name: string;
  location: string;
  description: string;
  required_skills: string[];
  experience_level: string;
  job_type: string;
  source_url: string;
  created_at: string;
}

export interface JobListResponse {
  items: JobResponse[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface RecommendationFilters {
  location: string | null;
  experience_level: string | null;
  job_type: string | null;
  company_name: string | null;
}

export interface RecommendationRequest {
  resume_id: number;
  top_k?: number;
  location?: string | null;
  experience_level?: string | null;
  job_type?: string | null;
  company_name?: string | null;
}

export interface RecommendedJobResponse {
  job_id: number;
  title: string;
  company_name: string;
  location: string;
  description: string;
  required_skills: string[];
  experience_level: string;
  job_type: string;
  source_url: string;
  similarity_score: number;
  explanation: string;
}

export interface RecommendationMetrics {
  total_query_time_ms: number;
  db_query_time_ms: number;
  candidate_jobs_considered: number;
  results_returned: number;
}

export interface RecommendationResponse {
  resume_id: number;
  total_recommendations: number;
  requested_top_k: number;
  applied_filters: RecommendationFilters;
  recommendations: RecommendedJobResponse[];
  score_note: string;
  metrics: RecommendationMetrics;
}

export interface GeminiExplanationPayload {
  match_summary: string;
  strengths: string[];
  skill_gap_summary: string;
  learning_priorities: string[];
  readiness_recommendation: string;
}

export type ExplanationStatus =
  | 'available'
  | 'unavailable_not_configured'
  | 'unavailable_timeout'
  | 'unavailable_rate_limited'
  | 'unavailable_error'
  | 'unavailable_permanent_error'
  | 'unavailable_invalid_response';

export type AnalysisStatus =
  | 'completed'
  | 'partial'
  | 'skill_gap_only'
  | 'no_recommendations';

export interface AIAnalysisRequest {
  top_k?: number;
  location?: string | null;
  experience_level?: string | null;
  job_type?: string | null;
  company_name?: string | null;
}

export interface JobAIAnalysisResponse {
  job_id: number;
  title: string;
  company_name: string;
  location: string;
  semantic_similarity_score: number;
  matched_skills: string[];
  missing_skills: string[];
  skill_coverage_percentage: number;
  skill_gap_note: string;
  ai_explanation: GeminiExplanationPayload | null;
  learning_priorities: string[];
  explanation_status: ExplanationStatus;
  explanation_error: string | null;
}

export interface AIAnalysisResponse {
  resume_id: number;
  analysis_status: AnalysisStatus;
  total_jobs_analyzed: number;
  requested_top_k: number;
  applied_filters: RecommendationFilters;
  gemini_model: string;
  gemini_configured: boolean;
  generated_at: string;
  processing_time_ms: number;
  results: JobAIAnalysisResponse[];
  score_note: string;
}

export interface EmbeddingStatusResponse {
  model_name: string;
  embedding_dimension: number;
  device: string;
  normalized: boolean;
  model_loaded: boolean;
  model_load_time_seconds: number | null;
  total_jobs: number;
  jobs_with_embeddings: number;
  jobs_without_embeddings: number;
  total_resumes: number;
  resumes_with_embeddings: number;
  resumes_without_embeddings: number;
}

export interface EmbeddingGenerationResponse {
  total_records_considered: number;
  successful_embeddings: number;
  skipped_records: number;
  failed_records: number;
  processing_duration_seconds: number;
  avg_processing_time_ms: number;
  records_per_second: number;
  model_name: string;
  embedding_dimension: number;
  device: string;
  batch_size: number;
  normalized: boolean;
  model_load_time_seconds: number | null;
}

export interface ApiErrorDetail {
  msg?: string;
  loc?: Array<string | number>;
}

export interface LiveJobItem {
  id: string;
  title: string;
  company_name: string | null;
  location: string;
  salary: string | null;
  employment_type: string | null;
  description: string | null;
  posted_at: string | null;
  source: string;
  provider: string;
  apply_url: string | null;
  is_external: boolean;
}

export interface LiveJobsResponse {
  provider: string;
  source_attribution: string;
  country: string;
  keyword: string;
  location: string;
  page: number;
  limit: number;
  total_count: number;
  returned_count: number;
  cached: boolean;
  is_external_live_data: boolean;
  jobs: LiveJobItem[];
}

export interface ResumeSummaryItem {
  resume_id: number;
  filename: string;
  skill_count: number;
  has_embedding: boolean;
  created_at: string;
}

export type DescriptionQuality = 'sufficient' | 'short' | 'missing';

export interface LiveJobRecommendationItem {
  job_id: string;
  title: string;
  company_name: string | null;
  location: string;
  salary: string | null;
  employment_type: string | null;
  description: string | null;
  description_quality: DescriptionQuality;
  posted_at: string | null;
  match_score: number;
  score_type: string;
  match_note: string;
  extracted_job_skills: string[];
  matching_skills: string[];
  missing_skills: string[];
  skill_coverage_percentage: number | null;
  skill_gap_note: string;
  ai_explanation: GeminiExplanationPayload | null;
  learning_priorities: string[];
  explanation_status: string;
  explanation_error: string | null;
  apply_url: string | null;
  source: string;
  provider: string;
  is_external: boolean;
}

export interface LiveJobRecommendationsResponse {
  resume_id: number;
  resume_embedding_source: 'stored' | 'generated_in_memory';
  provider: string;
  source_attribution: string;
  country: string;
  keyword: string;
  location: string;
  page: number;
  limit: number;
  top_k: number;
  total_count: number;
  total_jobs_fetched: number;
  skipped_malformed_count: number;
  returned_count: number;
  cached_provider_response: boolean;
  is_external_live_data: boolean;
  embedding_model: string;
  embedding_dimension: number;
  score_type: string;
  score_note: string;
  gemini_configured: boolean;
  ai_explanation_requested: boolean;
  recommendations: LiveJobRecommendationItem[];
  processing_time_ms: number;
}
