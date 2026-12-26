"""PostgreSQL + pgvector semantic job recommendation service.

Similarity & ranking:
    Uses PostgreSQL pgvector's cosine distance operator (`<=>`) via SQLAlchemy's
    `Job.embedding.cosine_distance(query_vector)` directly inside PostgreSQL so job
    embeddings are never loaded en masse into Python memory.

    Raw similarity:
        similarity = 1 - cosine_distance

    Display percentage:
        Clamped to [0.0, 1.0] and multiplied by 100.0, rounded to two decimal places.
        This score measures vector-space semantic proximity only and is NOT a
        probability of hiring.

Privacy:
    Never logs private resume text or raw embedding vectors.
"""

from __future__ import annotations

import logging
import math
import time
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.job import Job
from app.models.resume import Resume

logger = logging.getLogger(__name__)

DEFAULT_TOP_K = 10
MIN_TOP_K = 1
MAX_TOP_K = 50


class RecommendationError(Exception):
    """Base error for semantic job recommendation failures."""


class ResumeNotFoundError(RecommendationError):
    """Raised when the requested resume ID does not exist."""


class ResumeEmbeddingUnavailableError(RecommendationError):
    """Raised when the requested resume exists but has no stored embedding."""


class InvalidResumeEmbeddingError(RecommendationError):
    """Raised when a stored resume embedding has wrong dimensions or non-finite values."""


def validate_resume_embedding(
    embedding: Any,
    expected_dim: Optional[int] = None,
) -> list[float]:
    """Validate that a stored resume embedding is finite and matches expected dimension."""
    dim = settings.EMBEDDING_DIMENSION if expected_dim is None else expected_dim
    if embedding is None:
        raise ResumeEmbeddingUnavailableError(
            "Embedding is not available for this resume. Generate resume embeddings first."
        )

    if hasattr(embedding, "tolist"):
        raw = embedding.tolist()
    else:
        try:
            raw = list(embedding)
        except TypeError as exc:
            raise InvalidResumeEmbeddingError(
                "Stored resume embedding is in an invalid format."
            ) from exc

    if len(raw) != dim:
        raise InvalidResumeEmbeddingError(
            f"Stored resume embedding has {len(raw)} dimensions; expected {dim}."
        )

    floats: list[float] = []
    for value in raw:
        fval = float(value)
        if not math.isfinite(fval):
            raise InvalidResumeEmbeddingError(
                "Stored resume embedding contains non-finite values."
            )
        floats.append(fval)
    return floats


def cosine_distance_to_percentage(cosine_distance: float) -> float:
    """Convert pgvector cosine distance (`<=>`) into a rounded 0–100 similarity score.

    Uses `similarity = 1 - cosine_distance`, clamped to [0.0, 1.0] before converting
    to percentage rounded to 2 decimal places.
    """
    raw_similarity = 1.0 - float(cosine_distance)
    clamped = max(0.0, min(1.0, raw_similarity))
    return round(clamped * 100.0, 2)


def build_deterministic_explanation(similarity_percentage: float) -> str:
    """Return a concise, transparent deterministic explanation for a semantic match.

    Avoids claiming guaranteed job suitability or hiring likelihood.
    """
    if similarity_percentage >= 70.0:
        return "High semantic similarity between the resume and the job description and requirements."
    if similarity_percentage >= 45.0:
        return "The resume content is semantically related to the job requirements."
    return "Limited semantic overlap detected between the resume content and this job listing."


def _clean_filter(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None


def get_recommendations_for_resume(
    db: Session,
    *,
    resume_id: int,
    top_k: int = DEFAULT_TOP_K,
    location: Optional[str] = None,
    experience_level: Optional[str] = None,
    job_type: Optional[str] = None,
    company_name: Optional[str] = None,
) -> dict[str, Any]:
    """Rank jobs semantically against a candidate resume inside PostgreSQL via pgvector."""
    if top_k < MIN_TOP_K or top_k > MAX_TOP_K:
        raise ValueError(f"top_k must be between {MIN_TOP_K} and {MAX_TOP_K}.")

    t_total_start = time.perf_counter()

    clean_location = _clean_filter(location)
    clean_experience = _clean_filter(experience_level)
    clean_job_type = _clean_filter(job_type)
    clean_company = _clean_filter(company_name)

    applied_filter_names = [
        name
        for name, val in (
            ("location", clean_location),
            ("experience_level", clean_experience),
            ("job_type", clean_job_type),
            ("company_name", clean_company),
        )
        if val is not None
    ]

    logger.info(
        "Recommendation request started (resume_id=%d, top_k=%d, filters=%s).",
        resume_id,
        top_k,
        applied_filter_names,
    )

    resume = db.get(Resume, resume_id)
    if resume is None:
        raise ResumeNotFoundError(f"Resume with id {resume_id} was not found.")

    query_vector = validate_resume_embedding(
        resume.embedding,
        settings.EMBEDDING_DIMENSION,
    )

    # Build database-side filters (always exclude jobs without stored embeddings).
    filters = [Job.embedding.is_not(None)]
    if clean_location is not None:
        filters.append(Job.location.ilike(f"%{clean_location}%"))
    if clean_experience is not None:
        filters.append(func.lower(Job.experience_level) == clean_experience.lower())
    if clean_job_type is not None:
        filters.append(func.lower(Job.job_type) == clean_job_type.lower())
    if clean_company is not None:
        filters.append(Job.company_name.ilike(f"%{clean_company}%"))

    distance_expr = Job.embedding.cosine_distance(query_vector).label("cosine_distance")

    # Select explicit non-vector columns so raw job embeddings are never fetched.
    ranked_stmt = (
        select(
            Job.id,
            Job.title,
            Job.company_name,
            Job.location,
            Job.description,
            Job.required_skills,
            Job.experience_level,
            Job.job_type,
            Job.source_url,
            distance_expr,
        )
        .where(*filters)
        .order_by(distance_expr.asc(), Job.id.asc())
        .limit(top_k)
    )
    count_stmt = select(func.count(Job.id)).where(*filters)

    t_db_start = time.perf_counter()
    candidate_jobs_considered = int(db.execute(count_stmt).scalar_one())
    rows = db.execute(ranked_stmt).all() if candidate_jobs_considered > 0 else []
    db_query_time_ms = (time.perf_counter() - t_db_start) * 1000.0

    recommendations: list[dict[str, Any]] = []
    for row in rows:
        score_pct = cosine_distance_to_percentage(row.cosine_distance)
        recommendations.append(
            {
                "job_id": row.id,
                "title": row.title,
                "company_name": row.company_name,
                "location": row.location,
                "description": row.description,
                "required_skills": list(row.required_skills or []),
                "experience_level": row.experience_level,
                "job_type": row.job_type,
                "source_url": row.source_url,
                "similarity_score": score_pct,
                "explanation": build_deterministic_explanation(score_pct),
            }
        )

    total_query_time_ms = (time.perf_counter() - t_total_start) * 1000.0
    logger.info(
        "Recommendation request completed "
        "(resume_id=%d, results=%d, candidates=%d, db_ms=%.2f, total_ms=%.2f, filters=%s).",
        resume_id,
        len(recommendations),
        candidate_jobs_considered,
        db_query_time_ms,
        total_query_time_ms,
        applied_filter_names,
    )

    return {
        "resume_id": resume_id,
        "total_recommendations": len(recommendations),
        "requested_top_k": top_k,
        "applied_filters": {
            "location": clean_location,
            "experience_level": clean_experience,
            "job_type": clean_job_type,
            "company_name": clean_company,
        },
        "recommendations": recommendations,
        "metrics": {
            "total_query_time_ms": round(total_query_time_ms, 4),
            "db_query_time_ms": round(db_query_time_ms, 4),
            "candidate_jobs_considered": candidate_jobs_considered,
            "results_returned": len(recommendations),
        },
    }
