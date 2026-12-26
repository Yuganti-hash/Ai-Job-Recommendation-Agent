"""Pydantic schemas for Phase 11 live Indian job recommendations."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.ai_analysis import GeminiExplanationPayload


class LiveJobRecommendationItem(BaseModel):
    """Ranked live external job recommendation matched against a candidate resume."""

    job_id: str = Field(..., description="External provider listing identifier.")
    title: str
    company_name: Optional[str] = None
    location: str = Field(default="India")
    salary: Optional[str] = None
    employment_type: Optional[str] = None
    description: Optional[str] = None
    description_quality: Literal["sufficient", "short", "missing"] = Field(
        default="sufficient",
        description="Honest indicator of snippet completeness used during semantic scoring.",
    )
    posted_at: Optional[str] = None
    match_score: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description=(
            "Semantic similarity percentage (0-100) derived from cosine distance between "
            "normalized 384-dimensional embeddings. Not a probability of hiring."
        ),
    )
    score_type: str = Field(default="semantic_similarity")
    match_note: str
    extracted_job_skills: list[str] = Field(default_factory=list)
    matching_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    skill_coverage_percentage: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description=(
            "Percentage of recognizable job-snippet skills detected in the resume. "
            "Null when the external listing does not contain recognizable technical skills."
        ),
    )
    skill_gap_note: str
    ai_explanation: Optional[GeminiExplanationPayload] = None
    learning_priorities: list[str] = Field(default_factory=list)
    explanation_status: str = Field(
        default="skipped",
        description="skipped, available, or unavailable_* status.",
    )
    explanation_error: Optional[str] = None
    apply_url: Optional[str] = Field(
        default=None,
        description="Validated external http(s) URL pointing to the original listing.",
    )
    source: str = Field(default="Jooble India")
    provider: str = Field(default="jooble_india")
    is_external: bool = Field(default=True)


class LiveJobRecommendationsResponse(BaseModel):
    """Response returned by GET /api/v1/recommendations/live/{resume_id}."""

    resume_id: int
    resume_embedding_source: Literal["stored", "generated_in_memory"] = Field(
        ...,
        description=(
            "Indicates whether the stored pgvector resume embedding was reused or computed "
            "in memory from extracted text without persisting to PostgreSQL."
        ),
    )
    provider: str = Field(default="jooble_india")
    source_attribution: str = Field(
        default="Live listings provided by Jooble India (in.jooble.org)."
    )
    country: str = Field(default="India")
    keyword: str
    location: str
    page: int
    limit: int
    top_k: int
    total_count: int = Field(
        ...,
        ge=0,
        description="Total matching listings reported by Jooble India.",
    )
    total_jobs_fetched: int = Field(
        ...,
        ge=0,
        description="Number of external listings fetched on this page before ranking.",
    )
    skipped_malformed_count: int = Field(default=0, ge=0)
    returned_count: int = Field(..., ge=0)
    cached_provider_response: bool = Field(default=False)
    is_external_live_data: bool = Field(default=True)
    embedding_model: str
    embedding_dimension: int
    score_type: str = Field(default="semantic_similarity")
    score_note: str = Field(
        default=(
            "Match scores represent cosine-based semantic similarity (0-100) between the "
            "uploaded resume and each live job listing snippet. They are NOT probabilities "
            "of getting hired."
        )
    )
    gemini_configured: bool = Field(default=False)
    ai_explanation_requested: bool = Field(default=False)
    recommendations: list[LiveJobRecommendationItem] = Field(default_factory=list)
    processing_time_ms: float = Field(..., ge=0.0)
