"""Resume embedding generation and pgvector persistence pipeline.

Never logs personal resume text, candidate names, emails, or raw embedding vectors.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.models.resume import Resume
from app.services.embedding_service import (
    EmbeddingModelLoadError,
    EmbeddingServiceError,
    generate_embeddings_batch_with_metrics,
    get_model_metadata,
)

logger = logging.getLogger(__name__)

_HAS_ALNUM_RE = re.compile(r"[A-Za-z0-9]")


def build_resume_embedding_text(resume: Resume) -> str:
    """Return usable normalized resume text, or empty string if missing/unusable."""
    text = (resume.extracted_text or "").strip()
    if not text or not _HAS_ALNUM_RE.search(text):
        return ""
    return text


def generate_resume_embeddings(
    db: Session,
    *,
    batch_size: Optional[int] = None,
    force: bool = False,
) -> dict[str, Any]:
    """Generate and persist 384-dimensional pgvector embeddings for Resume records.

    By default, only resumes with `embedding IS NULL` are considered, and any resume
    without usable `extracted_text` is counted in `skipped_records`. When `force=True`,
    all resumes are reconsidered and usable ones are re-embedded.
    """
    effective_batch_size = (
        settings.EMBEDDING_BATCH_SIZE if batch_size is None else batch_size
    )
    if effective_batch_size < 1:
        raise ValueError("batch_size must be at least 1.")

    t_start = time.perf_counter()

    stmt = select(Resume).order_by(Resume.id.asc())
    if not force:
        stmt = stmt.where(Resume.embedding.is_(None))
    resumes = list(db.execute(stmt).scalars().all())

    total_considered = len(resumes)
    usable_items: list[tuple[Resume, str]] = []
    skipped_records = 0

    for resume in resumes:
        text = build_resume_embedding_text(resume)
        if not text:
            skipped_records += 1
            continue
        usable_items.append((resume, text))

    successful_embeddings = 0
    failed_records = 0

    for offset in range(0, len(usable_items), effective_batch_size):
        batch = usable_items[offset : offset + effective_batch_size]
        batch_resumes = [item[0] for item in batch]
        batch_texts = [item[1] for item in batch]

        try:
            vectors, _ = generate_embeddings_batch_with_metrics(
                batch_texts,
                batch_size=effective_batch_size,
            )
            for resume_entity, vector in zip(batch_resumes, vectors):
                resume_entity.embedding = vector
            db.commit()
            successful_embeddings += len(batch_resumes)
        except EmbeddingModelLoadError:
            db.rollback()
            raise
        except (EmbeddingServiceError, SQLAlchemyError) as exc:
            db.rollback()
            failed_records += len(batch_resumes)
            logger.error(
                "Resume embedding batch failed (offset=%d, size=%d, error=%s).",
                offset,
                len(batch_resumes),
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
        "Resume embedding pipeline finished "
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
