"""Phase 11 live Indian job recommendations API router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.live_recommendation import LiveJobRecommendationsResponse
from app.services.embedding_service import EmbeddingModelLoadError, EmbeddingServiceError
from app.services.jooble_service import (
    JoobleInvalidLocationError,
    JoobleNotConfiguredError,
    JoobleProviderError,
    JoobleRateLimitError,
    JoobleTimeoutError,
)
from app.services.live_job_recommendation_service import recommend_live_jobs_for_resume
from app.services.recommendation_service import (
    DEFAULT_TOP_K,
    MAX_TOP_K,
    MIN_TOP_K,
    InvalidResumeEmbeddingError,
    ResumeEmbeddingUnavailableError,
    ResumeNotFoundError,
)

router = APIRouter(prefix="/api/v1/recommendations", tags=["Live Recommendations"])


@router.get(
    "/live/{resume_id}",
    response_model=LiveJobRecommendationsResponse,
    status_code=status.HTTP_200_OK,
    summary="Recommend and rank live Indian jobs (Jooble) for an uploaded resume",
)
def get_live_job_recommendations(
    resume_id: int,
    keyword: str = Query(
        ...,
        min_length=1,
        max_length=150,
        description="Job title, role, or skill keyword (e.g., Python Developer).",
    ),
    location: str = Query(
        default="India",
        max_length=120,
        description="Indian city, state, 'Remote India', or 'India'.",
    ),
    page: int = Query(
        default=1,
        ge=1,
        le=50,
        description="Jooble result page number (1-50).",
    ),
    limit: int = Query(
        default=20,
        ge=1,
        le=50,
        description="Number of live Jooble listings to fetch and score on this page (1-50).",
    ),
    top_k: int = Query(
        default=DEFAULT_TOP_K,
        ge=MIN_TOP_K,
        le=MAX_TOP_K,
        description="Maximum number of top-ranked live recommendations to return (1-50).",
    ),
    include_ai_explanation: bool = Query(
        default=False,
        description=(
            "When true and GEMINI_API_KEY is configured, adds concise AI explanations "
            "for the top 5 ranked live recommendations."
        ),
    ),
    db: Session = Depends(get_db),
) -> LiveJobRecommendationsResponse:
    """Match live Jooble India job listings against an existing resume semantically."""
    if resume_id < 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="resume_id must be a positive integer.",
        )

    try:
        return recommend_live_jobs_for_resume(
            db,
            resume_id=resume_id,
            keyword=keyword,
            location=location,
            page=page,
            limit=limit,
            top_k=top_k,
            include_ai_explanation=include_ai_explanation,
        )
    except ResumeNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (
        ResumeEmbeddingUnavailableError,
        InvalidResumeEmbeddingError,
        JoobleInvalidLocationError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except JoobleNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except JoobleRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except JoobleTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=str(exc),
        ) from exc
    except JoobleProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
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
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
