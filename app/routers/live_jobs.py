"""Live Indian job search API router backed by Jooble India."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from app.schemas.live_job import LiveJobsResponse
from app.services.jooble_service import (
    JoobleInvalidLocationError,
    JoobleNotConfiguredError,
    JoobleProviderError,
    JoobleRateLimitError,
    JoobleTimeoutError,
    search_jooble_jobs,
)

router = APIRouter(prefix="/api/v1/jobs", tags=["Live Jobs"])


@router.get(
    "/live",
    response_model=LiveJobsResponse,
    status_code=status.HTTP_200_OK,
    summary="Search real-time Indian job listings via Jooble India",
)
def search_live_jobs(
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
        description="Result page number (1–50).",
    ),
    limit: int = Query(
        default=20,
        ge=1,
        le=50,
        description="Maximum number of listings to return per page (1–50).",
    ),
) -> LiveJobsResponse:
    """Fetch, validate, and normalize live job opportunities in India from Jooble."""
    try:
        return search_jooble_jobs(
            keyword=keyword,
            location=location,
            page=page,
            limit=limit,
        )
    except JoobleInvalidLocationError as exc:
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
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
