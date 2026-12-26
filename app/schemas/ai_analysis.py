"""Pydantic schemas for Phase 7 AI explanations and skill-gap analysis."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.recommendation import RecommendationFilters


def _clean_optional_filter(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


class GeminiExplanationPayload(BaseModel):
    """Structured JSON schema validated against Gemini API output."""

    match_summary: str = Field(
        ...,
        min_length=1,
        description="Concise explanation of why the job matches based on provided data.",
    )
    strengths: list[str] = Field(
        default_factory=list,
        description="Evidence-based strengths grounded strictly in matched skills.",
    )
    skill_gap_summary: str = Field(
        ...,
        min_length=1,
        description="Explanation of required skills not detected in the uploaded resume.",
    )
    learning_priorities: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="Up to 3 practical learning priorities to strengthen readiness.",
    )
    readiness_recommendation: str = Field(
        ...,
        min_length=1,
        description="Realistic recommendation for improving job readiness without guaranteeing hiring.",
    )


class AIAnalysisRequest(BaseModel):
    """Request body for POST /api/v1/recommendations/{resume_id}/ai-analysis."""

    top_k: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Number of top semantic recommendations to analyze (1–10).",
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
        return _clean_optional_filter(value)


class JobAIAnalysisResponse(BaseModel):
    """Per-job deterministic skill-gap analysis and optional Gemini explanation."""

    job_id: int
    title: str
    company_name: str
    location: str
    semantic_similarity_score: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Semantic cosine similarity percentage (0–100), not hiring probability.",
    )
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(
        default_factory=list,
        description="Required skills not detected in the uploaded resume.",
    )
    skill_coverage_percentage: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="(matched required skills / total required skills) * 100.",
    )
    skill_gap_note: str
    ai_explanation: Optional[GeminiExplanationPayload] = Field(
        default=None,
        description="Validated Gemini structured explanation, or null if unavailable.",
    )
    learning_priorities: list[str] = Field(
        default_factory=list,
        description="Learning priorities from Gemini when available; empty otherwise.",
    )
    explanation_status: str = Field(
        ...,
        description=(
            "One of: available, unavailable_not_configured, unavailable_timeout, "
            "unavailable_rate_limited, unavailable_error, unavailable_permanent_error, "
            "unavailable_invalid_response."
        ),
    )
    explanation_error: Optional[str] = Field(
        default=None,
        description="Safe user-facing explanation when Gemini could not generate output.",
    )


class AIAnalysisResponse(BaseModel):
    """Aggregate response for POST /api/v1/recommendations/{resume_id}/ai-analysis."""

    resume_id: int
    analysis_status: str = Field(
        ...,
        description="One of: completed, partial, skill_gap_only, no_recommendations.",
    )
    total_jobs_analyzed: int
    requested_top_k: int
    applied_filters: RecommendationFilters
    gemini_model: str
    gemini_configured: bool
    generated_at: datetime
    processing_time_ms: float
    results: list[JobAIAnalysisResponse] = Field(default_factory=list)
    score_note: str = (
        "semantic_similarity_score reflects vector similarity (0–100) only; "
        "skill_coverage_percentage reflects rule-based required-skill overlap. "
        "Neither metric guarantees hiring or proves unlisted skills are absent."
    )
