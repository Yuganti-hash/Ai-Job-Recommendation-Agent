"""Phase 7 AI explanations and skill-gap analysis API router."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.ai_analysis import AIAnalysisRequest, AIAnalysisResponse
from app.services.ai_explanation_service import analyze_recommendations_for_resume
from app.services.recommendation_service import (
    InvalidResumeEmbeddingError,
    ResumeEmbeddingUnavailableError,
    ResumeNotFoundError,
)

router = APIRouter(prefix="/api/v1/recommendations", tags=["AI Analysis"])


@router.post(
    "/{resume_id}/ai-analysis",
    response_model=AIAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze top-K recommended jobs with skill gaps and Gemini explanations",
)
def ai_analysis_for_resume(
    resume_id: int,
    payload: Optional[AIAnalysisRequest] = Body(default=None),
    db: Session = Depends(get_db),
) -> AIAnalysisResponse:
    """Retrieve Phase 6 top-K recommendations, compute skill gaps, and add Gemini explanations."""
    if resume_id < 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="resume_id must be a positive integer.",
        )

    options = payload or AIAnalysisRequest()
    try:
        result = analyze_recommendations_for_resume(
            db,
            resume_id=resume_id,
            top_k=options.top_k,
            location=options.location,
            experience_level=options.experience_level,
            job_type=options.job_type,
            company_name=options.company_name,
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

    return AIAnalysisResponse(**result)
