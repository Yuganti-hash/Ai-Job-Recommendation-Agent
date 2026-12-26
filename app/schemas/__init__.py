"""Pydantic request and response schemas package."""

from app.schemas.ai_analysis import (
    AIAnalysisRequest,
    AIAnalysisResponse,
    GeminiExplanationPayload,
    JobAIAnalysisResponse,
)
from app.schemas.embeddings import (
    EmbeddingGenerationRequest,
    EmbeddingGenerationResponse,
    EmbeddingStatusResponse,
)
from app.schemas.job import (
    JobBatchCreateRequest,
    JobCreate,
    JobIngestionSummary,
    JobListResponse,
    JobResponse,
)
from app.schemas.live_job import LiveJobItem, LiveJobsResponse
from app.schemas.live_recommendation import (
    LiveJobRecommendationItem,
    LiveJobRecommendationsResponse,
)
from app.schemas.recommendation import (
    RecommendationFilters,
    RecommendationMetrics,
    RecommendationRequest,
    RecommendationResponse,
    RecommendedJobResponse,
)
from app.schemas.resume import (
    ExtractedSkillsSchema,
    ResumeSummaryItem,
    ResumeUploadResponse,
)

__all__ = [
    "AIAnalysisRequest",
    "AIAnalysisResponse",
    "EmbeddingGenerationRequest",
    "EmbeddingGenerationResponse",
    "EmbeddingStatusResponse",
    "ExtractedSkillsSchema",
    "GeminiExplanationPayload",
    "JobAIAnalysisResponse",
    "JobBatchCreateRequest",
    "JobCreate",
    "JobIngestionSummary",
    "JobListResponse",
    "JobResponse",
    "LiveJobItem",
    "LiveJobRecommendationItem",
    "LiveJobRecommendationsResponse",
    "LiveJobsResponse",
    "RecommendationFilters",
    "RecommendationMetrics",
    "RecommendationRequest",
    "RecommendationResponse",
    "RecommendedJobResponse",
    "ResumeSummaryItem",
    "ResumeUploadResponse",
]
