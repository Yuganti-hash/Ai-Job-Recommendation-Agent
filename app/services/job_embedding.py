"""Job embedding generation and pgvector persistence pipeline."""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.models.job import Job
from app.services.embedding_service import (
    EmbeddingModelLoadError,
    EmbeddingServiceError,
    generate_embeddings_batch_with_metrics,
    get_model_metadata,
)

logger = logging.getLogger(__name__)

_HAS_ALNUM_RE = re.compile(r"[A-Za-z0-9]")


def build_job_embedding_text(job: Job) -> str:
    """Compose clean semantic input text from a Job record's title, skills, and description.

    Returns an empty string when neither a usable title nor description is present.
    """
    title = (job.title or "").strip()
    description = (job.description or "").strip()

    if not _HAS_ALNUM_RE.search(title) and not _HAS_ALNUM_RE.search(description):
        return ""

    parts: list[str] = []
    if title:
        parts.append(f"Job Title: {title}")
    if job.experience_level and job.experience_level.strip():
        parts.append(f"Experience Level: {job.experience_level.strip()}")
    if job.job_type and job.job_type.strip():
        parts.append(f"Job Type: {job.job_type.strip()}")
    if job.location and job.location.strip():
        parts.append(f"Location: {job.location.strip()}")

    if isinstance(job.required_skills, list):
        cleaned_skills = [
            str(s).strip() for s in job.required_skills if str(s).strip()
        ]
        if cleaned_skills:
            parts.append(f"Required Skills: {', '.join(cleaned_skills)}")

    if description:
        parts.append(f"Description: {description}")

    return "\n".join(parts)


def generate_job_embeddings(
    db: Session,
    *,
    batch_size: Optional[int] = None,
    force: bool = False,
) -> dict[str, Any]:
    """Generate and persist 384-dimensional pgvector embeddings for Job records.

    By default, only jobs with `embedding IS NULL` are processed. When `force=True`,
    all jobs are reconsidered and their embeddings regenerated.
    """
    effective_batch_size = (
        settings.EMBEDDING_BATCH_SIZE if batch_size is None else batch_size
    )
    if effective_batch_size < 1:
        raise ValueError("batch_size must be at least 1.")

    t_start = time.perf_counter()

    stmt = select(Job).order_by(Job.id.asc())
    if not force:
        stmt = stmt.where(Job.embedding.is_(None))
    jobs = list(db.execute(stmt).scalars().all())

    total_considered = len(jobs)
    usable_items: list[tuple[Job, str]] = []
    skipped_records = 0

    for job in jobs:
        composed_text = build_job_embedding_text(job)
        if not composed_text:
            skipped_records += 1
            continue
        usable_items.append((job, composed_text))

    successful_embeddings = 0
    failed_records = 0

    for offset in range(0, len(usable_items), effective_batch_size):
        batch = usable_items[offset : offset + effective_batch_size]
        batch_jobs = [item[0] for item in batch]
        batch_texts = [item[1] for item in batch]

        try:
            vectors, _ = generate_embeddings_batch_with_metrics(
                batch_texts,
                batch_size=effective_batch_size,
            )
            for job_entity, vector in zip(batch_jobs, vectors):
                job_entity.embedding = vector
            db.commit()
            successful_embeddings += len(batch_jobs)
        except EmbeddingModelLoadError:
            db.rollback()
            raise
        except (EmbeddingServiceError, SQLAlchemyError) as exc:
            db.rollback()
            failed_records += len(batch_jobs)
            logger.error(
                "Job embedding batch failed (offset=%d, size=%d, error=%s).",
                offset,
                len(batch_jobs),
                type(exc).__name__,
            )

    duration_seconds = time.perf_counter() - t_start
    avg_time_ms = (
        (duration_seconds * 1000.0) / successful_embeddings
        if successful_embeddings > 0
        else 0.0
    )
    records_per_second = (
        successful_embeddings / duration_seconds if duration_seconds > 0 else 0.0
    )

    meta = get_model_metadata()
    logger.info(
        "Job embedding pipeline finished "
        "(considered=%d, succeeded=%d, skipped=%d, failed=%d, duration=%.3fs, rps=%.2f).",
        total_considered,
        successful_embeddings,
        skipped_records,
        failed_records,
        duration_seconds,
        records_per_second,
    )

    return {
        "total_records_considered": total_considered,
        "successful_embeddings": successful_embeddings,
        "skipped_records": skipped_records,
        "failed_records": failed_records,
        "processing_duration_seconds": round(duration_seconds, 4),
        "avg_processing_time_ms": round(avg_time_ms, 4),
        "records_per_second": round(records_per_second, 2),
        "model_name": meta["model_name"],
        "embedding_dimension": meta["embedding_dimension"],
        "device": meta["active_device"],
        "batch_size": effective_batch_size,
        "normalized": meta["normalized"],
        "model_load_time_seconds": meta["model_load_time_seconds"],
    }
