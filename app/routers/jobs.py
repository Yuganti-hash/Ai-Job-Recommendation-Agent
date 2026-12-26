"""Job ingestion, search, filtering, and retrieval API router."""

from __future__ import annotations

import math
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.job import (
    JobBatchCreateRequest,
    JobCreate,
    JobIngestionSummary,
    JobListResponse,
    JobResponse,
)
from app.services.job_ingestion import (
    DuplicateJobError,
    InvalidCSVError,
    create_job,
    get_job_by_id,
    ingest_job_records,
    ingest_jobs_from_csv_bytes,
    list_jobs,
)

router = APIRouter(prefix="/api/v1/jobs", tags=["Jobs"])

MAX_CSV_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
CSV_CHUNK_SIZE = 1024 * 1024  # 1 MB


@router.post(
    "",
    response_model=JobResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a single job listing",
)
def create_single_job(
    payload: JobCreate,
    db: Session = Depends(get_db),
) -> JobResponse:
    """Insert a single job posting, rejecting duplicate entries."""
    try:
        job = create_job(db, payload)
    except DuplicateJobError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    return JobResponse.model_validate(job)


@router.post(
    "/batch",
    response_model=JobIngestionSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Batch insert job listings from JSON",
)
def batch_create_jobs(
    payload: JobBatchCreateRequest,
    db: Session = Depends(get_db),
) -> JobIngestionSummary:
    """Validate, deduplicate, and bulk-insert a batch of job listings."""
    return ingest_job_records(db, payload.jobs)


@router.post(
    "/ingest-csv",
    response_model=JobIngestionSummary,
    status_code=status.HTTP_200_OK,
    summary="Ingest job listings from a CSV file",
)
async def ingest_jobs_csv(
    file: UploadFile = File(..., description="UTF-8 CSV file of job listings (max 10 MB)."),
    db: Session = Depends(get_db),
) -> JobIngestionSummary:
    """Validate and ingest job records from a CSV upload."""
    filename = (file.filename or "").strip()
    if not filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only CSV files (.csv) are supported.",
        )

    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = await file.read(CSV_CHUNK_SIZE)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_CSV_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="CSV file exceeds the maximum allowed size of 10 MB.",
                )
            chunks.append(chunk)
    finally:
        await file.close()

    try:
        return ingest_jobs_from_csv_bytes(db, b"".join(chunks))
    except InvalidCSVError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=JobListResponse,
    summary="List, search, and filter jobs with pagination",
)
def get_jobs(
    q: Optional[str] = Query(default=None, description="Search term for title, company, or description."),
    company: Optional[str] = Query(default=None, description="Filter by company name (partial, case-insensitive)."),
    location: Optional[str] = Query(default=None, description="Filter by location (partial, case-insensitive)."),
    experience_level: Optional[str] = Query(default=None, description="Filter by experience level (case-insensitive)."),
    job_type: Optional[str] = Query(default=None, description="Filter by job type (case-insensitive)."),
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)."),
    page_size: int = Query(default=20, ge=1, le=100, description="Number of jobs per page."),
    db: Session = Depends(get_db),
) -> JobListResponse:
    """Return a paginated list of jobs matching optional search and filter criteria."""
    items, total = list_jobs(
        db,
        q=q,
        company=company,
        location=location,
        experience_level=experience_level,
        job_type=job_type,
        page=page,
        page_size=page_size,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return JobListResponse(
        items=[JobResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/{job_id}",
    response_model=JobResponse,
    summary="Retrieve a single job listing by ID",
)
def get_job(
    job_id: int,
    db: Session = Depends(get_db),
) -> JobResponse:
    """Return a single job listing by primary key ID, or 404 if not found."""
    job = get_job_by_id(db, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job with id {job_id} was not found.",
        )
    return JobResponse.model_validate(job)
