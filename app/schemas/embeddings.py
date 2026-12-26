"""Pydantic schemas for embedding generation and status endpoints."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.config import settings


class EmbeddingGenerationRequest(BaseModel):
    """Request options for job or resume embedding generation."""

    batch_size: int = Field(
        default=settings.EMBEDDING_BATCH_SIZE,
        ge=1,
        le=256,
        description="Number of records processed per inference and database commit batch.",
    )
    force: bool = Field(
        default=False,
        description="When true, regenerate embeddings even for records that already have one.",
    )


class EmbeddingGenerationResponse(BaseModel):
    """Processing statistics returned after embedding generation (no raw vectors)."""

    total_records_considered: int
    successful_embeddings: int
    skipped_records: int
    failed_records: int
    processing_duration_seconds: float
    avg_processing_time_ms: float
    records_per_second: float
    model_name: str
    embedding_dimension: int
    device: str
    batch_size: int
    normalized: bool
    model_load_time_seconds: Optional[float] = None


class EmbeddingStatusResponse(BaseModel):
    """Aggregate embedding coverage and model metadata (no raw vectors)."""

    model_name: str
    embedding_dimension: int
    device: str
    normalized: bool
    model_loaded: bool
    model_load_time_seconds: Optional[float] = None
    total_jobs: int
    jobs_with_embeddings: int
    jobs_without_embeddings: int
    total_resumes: int
    resumes_with_embeddings: int
    resumes_without_embeddings: int
