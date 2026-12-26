"""Pydantic schemas for semantic job recommendation requests and responses."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator


def _normalize_optional_filter(value: Optional[str]) -> Optional[str]:
    """Strip optional filter strings and convert blank values to None."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


class RecommendationFilters(BaseModel):
    """Optional filters applied to a recommendation query."""

    location: Optional[str] = None
    experience_level: Optional[str] = None
    job_type: Optional[str] = None
    company_name: Optional[str] = None


class RecommendationRequest(BaseModel):
    """Request body for POST /api/v1/recommendations."""

    resume_id: int = Field(..., ge=1, description="ID of the candidate resume.")
    top_k: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum number of job recommendations to return (1–50).",
    )
    location: Optional[str] = Field(
        default=None,
        max_length=255,
        description="Optional case-insensitive partial location filter.",
    )
    experience_level: Optional[str] = Field(
        default=None,
        max_length=100,
        description="Optional case-insensitive experience level filter.",
    )
    job_type: Optional[str] = Field(
        default=None,
        max_length=100,
        description="Optional case-insensitive job type filter.",
    )
    company_name: Optional[str] = Field(
        default=None,
        max_length=255,
        description="Optional case-insensitive partial company name filter.",
    )

    @field_validator("location", "experience_level", "job_type", "company_name")
    @classmethod
    def _clean_filter(cls, value: Optional[str]) -> Optional[str]:
        return _normalize_optional_filter(value)


class RecommendedJobResponse(BaseModel):
    """Single recommended job listing with semantic similarity score (no raw vector)."""

    job_id: int
    title: str
    company_name: str
    location: str
    description: str
    required_skills: list[str]
    experience_level: str
    job_type: str
    source_url: str
    similarity_score: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description=(
            "Semantic cosine similarity expressed as a percentage (0–100, rounded "
            "to 2 decimal places). Not a probability of hiring."
        ),
    )
    explanation: str = Field(
        ...,
        description="Concise deterministic explanation of the semantic match.",
    )


class RecommendationMetrics(BaseModel):
    """Measured per-request recommendation query instrumentation."""

    total_query_time_ms: float
    db_query_time_ms: float
    candidate_jobs_considered: int
    results_returned: int


class RecommendationResponse(BaseModel):
    """Response payload returned by recommendation endpoints."""

    resume_id: int
    total_recommendations: int
    requested_top_k: int
    applied_filters: RecommendationFilters
    recommendations: list[RecommendedJobResponse]
    score_note: str = (
        "similarity_score is a semantic cosine-similarity percentage (0–100), "
        "not a probability of hiring or guarantee of role suitability."
    )
    metrics: RecommendationMetrics
