"""Embedding generation and status API router."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.job import Job
from app.models.resume import Resume
from app.schemas.embeddings import (
    EmbeddingGenerationRequest,
    EmbeddingGenerationResponse,
    EmbeddingStatusResponse,
)
from app.services.embedding_service import (
    EmbeddingModelLoadError,
    EmbeddingServiceError,
    get_model_metadata,
)
from app.services.job_embedding import generate_job_embeddings
from app.services.resume_embedding import generate_resume_embeddings

router = APIRouter(prefix="/api/v1/embeddings", tags=["Embeddings"])


@router.post(
    "/jobs",
    response_model=EmbeddingGenerationResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate and persist embeddings for jobs",
)
def embed_jobs(
    payload: Optional[EmbeddingGenerationRequest] = Body(default=None),
    db: Session = Depends(get_db),
) -> EmbeddingGenerationResponse:
    """Generate missing (or forced) 384-dimensional embeddings for job listings."""
    options = payload or EmbeddingGenerationRequest(
        batch_size=settings.EMBEDDING_BATCH_SIZE,
        force=False,
    )
    try:
        summary = generate_job_embeddings(
            db,
            batch_size=options.batch_size,
            force=options.force,
        )
    except EmbeddingModelLoadError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except EmbeddingServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    return EmbeddingGenerationResponse(**summary)


@router.post(
    "/resumes",
    response_model=EmbeddingGenerationResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate and persist embeddings for resumes",
)
def embed_resumes(
    payload: Optional[EmbeddingGenerationRequest] = Body(default=None),
    db: Session = Depends(get_db),
) -> EmbeddingGenerationResponse:
    """Generate missing (or forced) 384-dimensional embeddings for resumes with text."""
    options = payload or EmbeddingGenerationRequest(
        batch_size=settings.EMBEDDING_BATCH_SIZE,
        force=False,
    )
    try:
        summary = generate_resume_embeddings(
            db,
            batch_size=options.batch_size,
            force=options.force,
        )
    except EmbeddingModelLoadError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except EmbeddingServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    return EmbeddingGenerationResponse(**summary)


@router.get(
    "/status",
    response_model=EmbeddingStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get job and resume embedding coverage status",
)
def embeddings_status(
    db: Session = Depends(get_db),
) -> EmbeddingStatusResponse:
    """Return aggregate embedding counts and active model configuration metadata."""
    total_jobs = int(db.execute(select(func.count(Job.id))).scalar_one())
    jobs_with = int(
        db.execute(
            select(func.count(Job.id)).where(Job.embedding.is_not(None))
        ).scalar_one()
    )
    total_resumes = int(db.execute(select(func.count(Resume.id))).scalar_one())
    resumes_with = int(
        db.execute(
            select(func.count(Resume.id)).where(Resume.embedding.is_not(None))
        ).scalar_one()
    )

    meta = get_model_metadata()
    return EmbeddingStatusResponse(
        model_name=meta["model_name"],
        embedding_dimension=meta["embedding_dimension"],
        device=meta["active_device"],
        normalized=meta["normalized"],
        model_loaded=meta["model_loaded"],
        model_load_time_seconds=meta["model_load_time_seconds"],
        total_jobs=total_jobs,
        jobs_with_embeddings=jobs_with,
        jobs_without_embeddings=total_jobs - jobs_with,
        total_resumes=total_resumes,
        resumes_with_embeddings=resumes_with,
        resumes_without_embeddings=total_resumes - resumes_with,
    )
