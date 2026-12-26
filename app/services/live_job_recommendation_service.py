"""Semantic matching engine connecting uploaded resumes to live Jooble India job listings.

Architecture & guarantees:
    - Reuses the existing Resume model (stored embedding if valid; otherwise computes
      an in-memory 384-dim embedding from extracted_text without modifying PostgreSQL).
    - Reuses `search_jooble_jobs` (India restriction, URL validation, secret protection,
      TTL caching, timeouts, bounded retries).
    - Reuses the lazily loaded singleton Sentence Transformers model (`all-MiniLM-L6-v2`)
      via `generate_embeddings_batch`.
    - Reuses `cosine_distance_to_percentage` so scores (0-100) match the pgvector
      recommendation engine's cosine similarity definition exactly.
    - Reuses `extract_resume_info` + `analyze_skill_gap` for deterministic skill matching
      with zero duplicated logic.
    - Optionally reuses `generate_job_explanation` (Gemini) for the top 5 ranked items
      when explicitly requested; never alters numerical match scores or ranking.
    - Never persists external Jooble listings or their embeddings to PostgreSQL.
    - Never logs or returns raw resume text, candidate names, emails, vectors, or secrets.
"""

from __future__ import annotations

import logging
import math
import re
import time
from collections.abc import Sequence
from typing import Any, Literal, Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models.resume import Resume
from app.schemas.ai_analysis import GeminiExplanationPayload
from app.schemas.live_job import LiveJobItem
from app.schemas.live_recommendation import (
    LiveJobRecommendationItem,
    LiveJobRecommendationsResponse,
)
from app.services.ai_explanation_service import generate_job_explanation
from app.services.embedding_service import generate_embedding, generate_embeddings_batch
from app.services.gemini_service import is_gemini_configured
from app.services.jooble_service import search_jooble_jobs, validate_outbound_url
from app.services.recommendation_service import (
    InvalidResumeEmbeddingError,
    ResumeEmbeddingUnavailableError,
    ResumeNotFoundError,
    build_deterministic_explanation,
    cosine_distance_to_percentage,
    validate_resume_embedding,
)
from app.services.skill_extractor import extract_resume_info
from app.services.skill_gap_service import analyze_skill_gap

logger = logging.getLogger(__name__)

_HAS_ALNUM_RE = re.compile(r"[A-Za-z0-9]")
_WHITESPACE_RE = re.compile(r"\s+")

SHORT_DESCRIPTION_THRESHOLD = 40
MAX_LIVE_AI_EXPLANATIONS = 5


def assess_description_quality(
    description: Optional[str],
) -> Literal["sufficient", "short", "missing"]:
    """Classify external job snippet completeness honestly."""
    if not description or not _HAS_ALNUM_RE.search(description):
        return "missing"
    compact = _WHITESPACE_RE.sub(" ", description.strip())
    if len(compact) < SHORT_DESCRIPTION_THRESHOLD:
        return "short"
    return "sufficient"


def compute_cosine_similarity_score(
    vec_a: Sequence[float],
    vec_b: Sequence[float],
) -> float:
    """Compute a 0-100 cosine similarity score matching pgvector `<=>` semantics.

    Uses `cosine_distance = 1 - (dot(a, b) / (||a|| * ||b||))` followed by the shared
    `cosine_distance_to_percentage` helper (clamped to [0, 1], rounded to 2 decimals).
    """
    if len(vec_a) != len(vec_b) or len(vec_a) == 0:
        raise InvalidResumeEmbeddingError(
            f"Incompatible embedding dimensions: {len(vec_a)} vs {len(vec_b)}."
        )

    dot = 0.0
    norm_a_sq = 0.0
    norm_b_sq = 0.0

    for raw_a, raw_b in zip(vec_a, vec_b):
        fa = float(raw_a)
        fb = float(raw_b)
        if not (math.isfinite(fa) and math.isfinite(fb)):
            return 0.0
        dot += fa * fb
        norm_a_sq += fa * fa
        norm_b_sq += fb * fb

    if norm_a_sq <= 0.0 or norm_b_sq <= 0.0:
        return 0.0

    raw_cosine_sim = dot / (math.sqrt(norm_a_sq) * math.sqrt(norm_b_sq))
    raw_cosine_sim = max(-1.0, min(1.0, raw_cosine_sim))
    cosine_distance = 1.0 - raw_cosine_sim
    return cosine_distance_to_percentage(cosine_distance)


def build_live_job_embedding_text(
    job: LiveJobItem,
    extracted_skills: list[str],
) -> str:
    """Compose semantic text for a live Jooble listing matching Job embedding format."""
    parts: list[str] = []
    title = (job.title or "").strip()
    if title:
        parts.append(f"Job Title: {title}")
    if job.employment_type and job.employment_type.strip():
        parts.append(f"Job Type: {job.employment_type.strip()}")
    if job.location and job.location.strip():
        parts.append(f"Location: {job.location.strip()}")
    if extracted_skills:
        parts.append(f"Required Skills: {', '.join(extracted_skills)}")
    if job.description and job.description.strip():
        parts.append(f"Description: {job.description.strip()}")
    return "\n".join(parts)


def _resolve_resume_vector(
    resume: Resume,
) -> tuple[list[float], Literal["stored", "generated_in_memory"]]:
    """Reuse stored pgvector resume embedding when valid, or embed text in memory."""
    if resume.embedding is not None:
        return (
            validate_resume_embedding(resume.embedding, settings.EMBEDDING_DIMENSION),
            "stored",
        )

    raw_text = (resume.extracted_text or "").strip()
    if not raw_text or not _HAS_ALNUM_RE.search(raw_text):
        raise ResumeEmbeddingUnavailableError(
            "This resume has neither a stored embedding nor usable extracted text. "
            "Upload a readable text-based PDF resume first."
        )

    vector = generate_embedding(raw_text, normalize=settings.EMBEDDING_NORMALIZE)
    return vector, "generated_in_memory"


def _build_match_note(
    score: float,
    quality: Literal["sufficient", "short", "missing"],
) -> str:
    """Produce a transparent deterministic match note respecting snippet completeness."""
    base = build_deterministic_explanation(score)
    if quality == "missing":
        return (
            "No job description snippet was provided by the external source. "
            "Score is based only on the listing title and metadata — verify full details "
            "on the employer site."
        )
    if quality == "short":
        return (
            f"{base} Note: only a short description snippet was provided by the external "
            "source, so confidence is limited."
        )
    return base


def _safe_extract_skills_from_listing(job: LiveJobItem) -> list[str]:
    """Extract recognizable technical skills strictly present in title/description."""
    combined = "\n".join(
        part for part in (job.title or "", job.description or "") if part.strip()
    )
    if not combined:
        return []
    extracted = extract_resume_info(combined)
    return list(extracted.get("technical_skills", []))


def recommend_live_jobs_for_resume(
    db: Session,
    *,
    resume_id: int,
    keyword: str,
    location: str = "India",
    page: int = 1,
    limit: int = 20,
    top_k: int = 10,
    include_ai_explanation: bool = False,
) -> LiveJobRecommendationsResponse:
    """Fetch live Indian jobs from Jooble and rank them semantically against a resume."""
    if resume_id < 1:
        raise ValueError("resume_id must be a positive integer.")
    if page < 1 or page > 50:
        raise ValueError("page must be between 1 and 50.")
    if limit < 1 or limit > 50:
        raise ValueError("limit must be between 1 and 50.")
    if top_k < 1 or top_k > 50:
        raise ValueError("top_k must be between 1 and 50.")

    t_start = time.perf_counter()

    # 1. Verify resume exists and resolve its 384-dim normalized vector.
    resume = db.get(Resume, resume_id)
    if resume is None:
        raise ResumeNotFoundError(f"Resume with id {resume_id} was not found.")

    resume_vector, embedding_source = _resolve_resume_vector(resume)
    resume_skills = resume.skills if resume.skills is not None else {}

    # 2. Fetch live Indian listings through the existing Jooble service (cached + validated).
    live_response = search_jooble_jobs(
        keyword=keyword,
        location=location,
        page=page,
        limit=limit,
    )

    total_fetched = len(live_response.jobs)
    gemini_configured = is_gemini_configured()

    # 3. Validate listings, extract skills, and prepare bounded batch embedding inputs.
    prepared: list[tuple[LiveJobItem, Literal["sufficient", "short", "missing"], list[str], str]] = []
    skipped_malformed = 0

    for job in live_response.jobs:
        try:
            title = (getattr(job, "title", None) or "").strip()
            if not title or not _HAS_ALNUM_RE.search(title):
                skipped_malformed += 1
                continue
            quality = assess_description_quality(job.description)
            extracted_job_skills = _safe_extract_skills_from_listing(job)
            embedding_text = build_live_job_embedding_text(job, extracted_job_skills)
            if not embedding_text or not _HAS_ALNUM_RE.search(embedding_text):
                skipped_malformed += 1
                continue
            prepared.append((job, quality, extracted_job_skills, embedding_text))
        except Exception:
            skipped_malformed += 1
            continue

    # 4. Generate 384-dim embeddings in one bounded batch (no DB writes, no model reloads).
    recommendations: list[LiveJobRecommendationItem] = []
    if prepared:
        texts = [item[3] for item in prepared]
        effective_batch = max(1, min(len(texts), settings.EMBEDDING_BATCH_SIZE))
        job_vectors = generate_embeddings_batch(
            texts,
            batch_size=effective_batch,
            normalize=settings.EMBEDDING_NORMALIZE,
        )

        # 5. Compute cosine similarity and deterministic skill gaps.
        for (job, quality, extracted_job_skills, _), job_vector in zip(
            prepared, job_vectors
        ):
            match_score = compute_cosine_similarity_score(resume_vector, job_vector)
            gap = analyze_skill_gap(resume_skills, extracted_job_skills)

            if gap["total_required_skills"] == 0:
                coverage_pct: Optional[float] = None
                gap_note = (
                    "No recognizable technical skills were detected in this external listing "
                    "snippet; skill coverage cannot be computed reliably."
                )
            else:
                coverage_pct = gap["skill_coverage_percentage"]
                gap_note = gap["skill_gap_note"]

            safe_url = validate_outbound_url(job.apply_url)

            recommendations.append(
                LiveJobRecommendationItem(
                    job_id=str(job.id),
                    title=job.title,
                    company_name=job.company_name,
                    location=job.location or "India",
                    salary=job.salary,
                    employment_type=job.employment_type,
                    description=job.description,
                    description_quality=quality,
                    posted_at=job.posted_at,
                    match_score=match_score,
                    score_type="semantic_similarity",
                    match_note=_build_match_note(match_score, quality),
                    extracted_job_skills=gap["required_skills"],
                    matching_skills=gap["matched_skills"],
                    missing_skills=gap["missing_skills"],
                    skill_coverage_percentage=coverage_pct,
                    skill_gap_note=gap_note,
                    ai_explanation=None,
                    learning_priorities=[],
                    explanation_status="skipped",
                    explanation_error=None,
                    apply_url=safe_url,
                    source=job.source or "Jooble India",
                    provider=job.provider or "jooble_india",
                    is_external=True,
                )
            )

        # Deterministic ranking: highest similarity first, then title, then external job ID.
        recommendations.sort(
            key=lambda item: (-item.match_score, item.title.lower(), item.job_id)
        )
        recommendations = recommendations[:top_k]

        # 6. Optional Gemini explanations for top ranked items (strictly PII-free).
        if include_ai_explanation:
            stop_calling_gemini = not gemini_configured
            cached_stop_status = "unavailable_not_configured"
            cached_stop_error = (
                "GEMINI_API_KEY is not configured. Returning deterministic semantic "
                "similarity and skill-gap analysis only."
            )
            for idx, rec in enumerate(recommendations):
                if idx >= MAX_LIVE_AI_EXPLANATIONS:
                    rec.explanation_status = "skipped"
                    rec.explanation_error = (
                        f"AI explanations are limited to the top {MAX_LIVE_AI_EXPLANATIONS} "
                        "live recommendations per request."
                    )
                    continue
                if stop_calling_gemini:
                    rec.explanation_status = cached_stop_status
                    rec.explanation_error = cached_stop_error
                    continue

                gap_for_prompt = analyze_skill_gap(resume_skills, rec.extracted_job_skills)
                explanation: Optional[GeminiExplanationPayload]
                explanation, exp_status, exp_error = generate_job_explanation(
                    job_title=rec.title,
                    company_name=rec.company_name or "Company not specified",
                    required_skills=gap_for_prompt["required_skills"],
                    candidate_skills=gap_for_prompt["candidate_skills"],
                    matched_skills=gap_for_prompt["matched_skills"],
                    missing_skills=gap_for_prompt["missing_skills"],
                    similarity_score=rec.match_score,
                    description_excerpt=rec.description or "",
                )
                rec.ai_explanation = explanation
                rec.learning_priorities = (
                    list(explanation.learning_priorities) if explanation is not None else []
                )
                rec.explanation_status = exp_status
                rec.explanation_error = exp_error
                if exp_status in (
                    "unavailable_not_configured",
                    "unavailable_permanent_error",
                ):
                    stop_calling_gemini = True
                    cached_stop_status = exp_status
                    cached_stop_error = exp_error or cached_stop_error

    elapsed_ms = (time.perf_counter() - t_start) * 1000.0
    logger.info(
        "Live job recommendations finished "
        "(resume_id=%d, embed_src=%s, location=%s, page=%d, fetched=%d, skipped=%d, "
        "returned=%d, cached_provider=%s, ai_req=%s, ms=%.2f).",
        resume_id,
        embedding_source,
        live_response.location,
        live_response.page,
        total_fetched,
        skipped_malformed,
        len(recommendations),
        live_response.cached,
        include_ai_explanation,
        elapsed_ms,
    )

    return LiveJobRecommendationsResponse(
        resume_id=resume_id,
        resume_embedding_source=embedding_source,
        provider=live_response.provider,
        source_attribution=live_response.source_attribution,
        country=live_response.country,
        keyword=live_response.keyword,
        location=live_response.location,
        page=live_response.page,
        limit=live_response.limit,
        top_k=top_k,
        total_count=live_response.total_count,
        total_jobs_fetched=total_fetched,
        skipped_malformed_count=skipped_malformed,
        returned_count=len(recommendations),
        cached_provider_response=live_response.cached,
        is_external_live_data=True,
        embedding_model=settings.EMBEDDING_MODEL_NAME,
        embedding_dimension=settings.EMBEDDING_DIMENSION,
        gemini_configured=gemini_configured,
        ai_explanation_requested=include_ai_explanation,
        recommendations=recommendations,
        processing_time_ms=round(elapsed_ms, 2),
    )
