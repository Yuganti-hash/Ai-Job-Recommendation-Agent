"""Semantic job recommendation API router."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.recommendation import RecommendationRequest, RecommendationResponse
from app.services.recommendation_service import (
    DEFAULT_TOP_K,
    MAX_TOP_K,
    MIN_TOP_K,
    InvalidResumeEmbeddingError,
    ResumeEmbeddingUnavailableError,
    ResumeNotFoundError,
    get_recommendations_for_resume,
)

router = APIRouter(prefix="/api/v1/recommendations", tags=["Recommendations"])


def _execute_recommendations(
    db: Session,
    *,
    resume_id: int,
    top_k: int,
    location: Optional[str],
    experience_level: Optional[str],
    job_type: Optional[str],
    company_name: Optional[str],
) -> RecommendationResponse:
    """Shared handler invoking the recommendation service with consistent error mapping."""
    try:
        result = get_recommendations_for_resume(
            db,
            resume_id=resume_id,
            top_k=top_k,
            location=location,
            experience_level=experience_level,
            job_type=job_type,
            company_name=company_name,
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (ResumeEmbeddingUnavailableError, InvalidResumeEmbeddingError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    return RecommendationResponse(**result)


@router.post(
    "",
    response_model=RecommendationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get semantic job recommendations for a resume",
)
def recommend_jobs_post(
    payload: RecommendationRequest,
    db: Session = Depends(get_db),
) -> RecommendationResponse:
    """Rank jobs by cosine similarity against the specified resume embedding."""
    return _execute_recommendations(
        db,
        resume_id=payload.resume_id,
        top_k=payload.top_k,
        location=payload.location,
        experience_level=payload.experience_level,
        job_type=payload.job_type,
        company_name=payload.company_name,
    )


@router.get(
    "/{resume_id}",
    response_model=RecommendationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get semantic job recommendations by resume ID",
)
def recommend_jobs_get(
    resume_id: int,
    top_k: int = Query(
        default=DEFAULT_TOP_K,
        ge=MIN_TOP_K,
        le=MAX_TOP_K,
        description="Maximum number of recommendations to return (1–50).",
    ),
    location: Optional[str] = Query(
        default=None,
        max_length=255,
        description="Optional case-insensitive partial location filter.",
    ),
    experience_level: Optional[str] = Query(
        default=None,
        max_length=100,
        description="Optional case-insensitive experience level filter.",
    ),
    job_type: Optional[str] = Query(
        default=None,
        max_length=100,
        description="Optional case-insensitive job type filter.",
    ),
    company_name: Optional[str] = Query(
        default=None,
        max_length=255,
        description="Optional case-insensitive partial company name filter.",
    ),
    db: Session = Depends(get_db),
) -> RecommendationResponse:
    """Rank jobs by cosine similarity using path and query parameters."""
    if resume_id < 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="resume_id must be a positive integer.",
        )
    return _execute_recommendations(
        db,
        resume_id=resume_id,
        top_k=top_k,
        location=location,
        experience_level=experience_level,
        job_type=job_type,
        company_name=company_name,
    )
