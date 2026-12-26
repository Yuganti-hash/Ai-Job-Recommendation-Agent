"""Job ingestion, validation, deduplication, and querying service."""

from __future__ import annotations

import csv
import io
import json
import logging
from collections.abc import Sequence
from typing import Any, Optional

from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.job import Job
from app.schemas.job import JobCreate, JobIngestionSummary

logger = logging.getLogger(__name__)

REQUIRED_CSV_COLUMNS: tuple[str, ...] = (
    "title",
    "company_name",
    "location",
    "description",
    "required_skills",
    "experience_level",
    "job_type",
    "source_url",
)

MAX_REPORTED_ERRORS = 25


class JobIngestionError(Exception):
    """Base error for job ingestion failures."""


class InvalidCSVError(JobIngestionError):
    """Raised when an uploaded CSV file is empty, unreadable, malformed, or missing columns."""


class DuplicateJobError(JobIngestionError):
    """Raised when attempting to insert a single job that already exists."""


def _tuple_key(title: str, company_name: str, location: str) -> tuple[str, str, str]:
    """Return a normalized deduplication key for (title, company, location)."""
    return (title.strip().lower(), company_name.strip().lower(), location.strip().lower())


def _url_key(source_url: str) -> str:
    """Return a normalized deduplication key for source_url."""
    return source_url.strip().lower()


def parse_skills_field(raw: Any) -> list[str]:
    """Parse required_skills from a list, JSON array string, or delimited string."""
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    if not isinstance(raw, str):
        raise ValueError("required_skills must be a list or string.")

    text = raw.strip()
    if not text:
        return []

    if text.startswith("["):
        parsed = json.loads(text)
        if not isinstance(parsed, list):
            raise ValueError("JSON required_skills value must be a list.")
        return [str(item).strip() for item in parsed if str(item).strip()]

    delimiter = ";" if ";" in text and "," not in text else ","
    return [part.strip() for part in text.split(delimiter) if part.strip()]


def _load_existing_dedup_keys(
    db: Session,
) -> tuple[set[str], set[tuple[str, str, str]]]:
    """Load existing URL and (title, company, location) keys for O(1) dedup checks."""
    rows = db.execute(
        select(Job.source_url, Job.title, Job.company_name, Job.location)
    ).all()
    urls: set[str] = set()
    combos: set[tuple[str, str, str]] = set()
    for source_url, title, company_name, location in rows:
        urls.add(_url_key(source_url))
        combos.add(_tuple_key(title, company_name, location))
    return urls, combos


def _is_duplicate_in_db(db: Session, job_in: JobCreate) -> bool:
    """Check whether a job already exists in the database by URL or title/company/location."""
    existing = db.execute(
        select(Job.id).where(
            or_(
                func.lower(Job.source_url) == _url_key(job_in.source_url),
                (
                    (func.lower(Job.title) == job_in.title.lower())
                    & (func.lower(Job.company_name) == job_in.company_name.lower())
                    & (func.lower(Job.location) == job_in.location.lower())
                ),
            )
        ).limit(1)
    ).scalar_one_or_none()
    return existing is not None


def _build_job_entity(job_in: JobCreate) -> Job:
    """Convert a validated JobCreate schema into an ORM Job instance."""
    return Job(
        title=job_in.title,
        company_name=job_in.company_name,
        location=job_in.location,
        description=job_in.description,
        required_skills=job_in.required_skills,
        experience_level=job_in.experience_level,
        job_type=job_in.job_type,
        source_url=job_in.source_url,
        embedding=None,
    )


def create_job(db: Session, job_in: JobCreate) -> Job:
    """Insert a single validated job, rejecting duplicates with DuplicateJobError."""
    if _is_duplicate_in_db(db, job_in):
        raise DuplicateJobError(
            "A job with the same source_url or (title, company_name, location) already exists."
        )

    job = _build_job_entity(job_in)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def ingest_job_records(
    db: Session,
    records: Sequence[dict[str, Any] | JobCreate],
) -> JobIngestionSummary:
    """Validate, deduplicate, and bulk-insert a sequence of job records."""
    existing_urls, existing_combos = _load_existing_dedup_keys(db)
    jobs_to_insert: list[Job] = []
    duplicates_skipped = 0
    invalid_records = 0
    errors: list[str] = []

    for idx, record in enumerate(records, start=1):
        try:
            if isinstance(record, JobCreate):
                job_in = record
            else:
                normalized = dict(record)
                normalized["required_skills"] = parse_skills_field(
                    normalized.get("required_skills")
                )
                job_in = JobCreate.model_validate(normalized)
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            invalid_records += 1
            if len(errors) < MAX_REPORTED_ERRORS:
                errors.append(f"Row {idx}: invalid record ({type(exc).__name__})")
            continue

        u_key = _url_key(job_in.source_url)
        c_key = _tuple_key(job_in.title, job_in.company_name, job_in.location)
        if u_key in existing_urls or c_key in existing_combos:
            duplicates_skipped += 1
            continue

        existing_urls.add(u_key)
        existing_combos.add(c_key)
        jobs_to_insert.append(_build_job_entity(job_in))

    if jobs_to_insert:
        db.add_all(jobs_to_insert)
        db.commit()

    logger.info(
        "Job ingestion complete (total=%d, inserted=%d, duplicates=%d, invalid=%d).",
        len(records),
        len(jobs_to_insert),
        duplicates_skipped,
        invalid_records,
    )
    return JobIngestionSummary(
        total_records=len(records),
        inserted=len(jobs_to_insert),
        duplicates_skipped=duplicates_skipped,
        invalid_records=invalid_records,
        errors=errors,
    )


def ingest_jobs_from_csv_bytes(db: Session, csv_bytes: bytes) -> JobIngestionSummary:
    """Validate and ingest job records from UTF-8 CSV bytes."""
    if not csv_bytes or not csv_bytes.strip():
        raise InvalidCSVError("The uploaded CSV file is empty.")

    try:
        decoded = csv_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidCSVError("CSV file must be valid UTF-8 text.") from exc

    reader = csv.DictReader(io.StringIO(decoded, newline=""))
    try:
        fieldnames = reader.fieldnames
        if not fieldnames:
            raise InvalidCSVError("CSV file is missing a header row.")

        normalized_headers = {h.strip() for h in fieldnames if h is not None}
        missing = [col for col in REQUIRED_CSV_COLUMNS if col not in normalized_headers]
        if missing:
            raise InvalidCSVError(
                f"CSV file is missing required column(s): {', '.join(missing)}"
            )

        records: list[dict[str, Any]] = []
        for row in reader:
            # Skip completely empty trailing lines.
            if not any((val or "").strip() for val in row.values() if isinstance(val, str)):
                continue
            cleaned_row = {
                (k.strip() if isinstance(k, str) else k): (
                    v.strip() if isinstance(v, str) else v
                )
                for k, v in row.items()
                if k is not None
            }
            records.append(cleaned_row)
    except csv.Error as exc:
        raise InvalidCSVError(f"Malformed CSV content: {exc}") from exc

    if not records:
        raise InvalidCSVError("CSV file contains headers but no job records.")

    return ingest_job_records(db, records)


def list_jobs(
    db: Session,
    *,
    q: Optional[str] = None,
    company: Optional[str] = None,
    location: Optional[str] = None,
    experience_level: Optional[str] = None,
    job_type: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Job], int]:
    """Query jobs with optional search, filters, and pagination."""
    stmt = select(Job)
    count_stmt = select(func.count(Job.id))
    filters = []

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        filters.append(
            or_(
                Job.title.ilike(pattern),
                Job.company_name.ilike(pattern),
                Job.description.ilike(pattern),
            )
        )
    if company and company.strip():
        filters.append(Job.company_name.ilike(f"%{company.strip()}%"))
    if location and location.strip():
        filters.append(Job.location.ilike(f"%{location.strip()}%"))
    if experience_level and experience_level.strip():
        filters.append(func.lower(Job.experience_level) == experience_level.strip().lower())
    if job_type and job_type.strip():
        filters.append(func.lower(Job.job_type) == job_type.strip().lower())

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int(db.execute(count_stmt).scalar_one())
    offset = (page - 1) * page_size
    items = list(
        db.execute(stmt.order_by(Job.id.asc()).offset(offset).limit(page_size))
        .scalars()
        .all()
    )
    return items, total


def get_job_by_id(db: Session, job_id: int) -> Optional[Job]:
    """Retrieve a single job by primary key ID."""
    return db.get(Job, job_id)
