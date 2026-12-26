"""Service combining Phase 6 semantic recommendations, skill-gap analysis, and Gemini explanations.

Privacy guarantees:
    Gemini receives ONLY minimized structured data (job title, company, short job excerpt,
    extracted skill names, matched/missing skill lists, and semantic similarity score).
    Raw resume PDFs, full resume text, candidate names, candidate emails, and embedding
    vectors are NEVER sent to Gemini or written to logs.

Fallback guarantee:
    When Gemini is unconfigured or fails, deterministic skill-gap results are still
    returned with an explicit `unavailable_*` explanation_status and `ai_explanation=None`.
    No fabricated AI explanations are ever generated.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models.resume import Resume
from app.schemas.ai_analysis import GeminiExplanationPayload
from app.services.gemini_service import (
    GeminiAPIError,
    GeminiNotConfiguredError,
    GeminiRateLimitError,
    GeminiResponseError,
    GeminiTimeoutError,
    generate_structured_json,
    is_gemini_configured,
    is_permanent_gemini_error,
)
from app.services.recommendation_service import (
    DEFAULT_TOP_K,
    get_recommendations_for_resume,
)
from app.services.skill_gap_service import analyze_skill_gap

logger = logging.getLogger(__name__)

MAX_DESCRIPTION_EXCERPT_CHARS = 300
_WHITESPACE_RE = re.compile(r"\s+")

SYSTEM_INSTRUCTION = (
    "You are an objective career-guidance assistant analyzing structured job-match data. "
    "Strictly follow these rules: "
    "1) Do NOT invent candidate experience, degrees, certifications, or skills not listed. "
    "2) Describe missing skills strictly as 'not detected in the uploaded resume', never as "
    "definitely absent. "
    "3) Treat semantic_similarity_score strictly as a semantic relevance indicator (0-100), "
    "NOT a probability of hiring, and never guarantee employment. "
    "4) Do NOT invent job requirements not present in required_skills or job_excerpt. "
    "5) Provide 2 to 3 concise, practical learning priorities. "
    "6) Respond concisely in valid JSON matching the requested schema."
)


def _truncate_excerpt(text: str, max_chars: int = MAX_DESCRIPTION_EXCERPT_CHARS) -> str:
    """Return a clean, whitespace-collapsed short job excerpt."""
    cleaned = _WHITESPACE_RE.sub(" ", (text or "").strip())
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max_chars - 3].rstrip() + "..."


def build_minimized_prompt(
    *,
    job_title: str,
    company_name: str,
    required_skills: list[str],
    candidate_skills: list[str],
    matched_skills: list[str],
    missing_skills: list[str],
    similarity_score: float,
    description_excerpt: str,
) -> str:
    """Construct a concise, PII-free prompt using only minimized structured fields."""
    excerpt = _truncate_excerpt(description_excerpt)
    return (
        "Analyze this job recommendation match using ONLY the structured fields below.\n"
        f"Job Title: {job_title}\n"
        f"Company: {company_name}\n"
        f"Semantic Similarity Score (0-100 relevance indicator, NOT hiring probability): {similarity_score:.2f}\n"
        f"Required Skills: {', '.join(required_skills) if required_skills else 'None listed'}\n"
        f"Extracted Candidate Skills: {', '.join(candidate_skills) if candidate_skills else 'None extracted'}\n"
        f"Matched Skills: {', '.join(matched_skills) if matched_skills else 'None'}\n"
        f"Required Skills Not Detected in Resume: {', '.join(missing_skills) if missing_skills else 'None'}\n"
        f"Job Excerpt: {excerpt}\n"
        "Return JSON with match_summary, strengths, skill_gap_summary, "
        "learning_priorities (2-3 items), and readiness_recommendation."
    )


def generate_job_explanation(
    *,
    job_title: str,
    company_name: str,
    required_skills: list[str],
    candidate_skills: list[str],
    matched_skills: list[str],
    missing_skills: list[str],
    similarity_score: float,
    description_excerpt: str,
) -> tuple[Optional[GeminiExplanationPayload], str, Optional[str]]:
    """Request a validated structured explanation from Gemini with safe failure mapping."""
    prompt = build_minimized_prompt(
        job_title=job_title,
        company_name=company_name,
        required_skills=required_skills,
        candidate_skills=candidate_skills,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        similarity_score=similarity_score,
        description_excerpt=description_excerpt,
    )

    try:
        payload = generate_structured_json(
            prompt=prompt,
            response_schema=GeminiExplanationPayload,
            system_instruction=SYSTEM_INSTRUCTION,
        )
        return payload, "available", None
    except GeminiNotConfiguredError as exc:
        return None, "unavailable_not_configured", str(exc)
    except GeminiTimeoutError as exc:
        return None, "unavailable_timeout", str(exc)
    except GeminiRateLimitError as exc:
        return None, "unavailable_rate_limited", str(exc)
    except GeminiResponseError as exc:
        return None, "unavailable_invalid_response", str(exc)
    except GeminiAPIError as exc:
        if is_permanent_gemini_error(exc):
            return None, "unavailable_permanent_error", str(exc)
        return None, "unavailable_error", str(exc)


def analyze_recommendations_for_resume(
    db: Session,
    *,
    resume_id: int,
    top_k: int = 5,
    location: Optional[str] = None,
    experience_level: Optional[str] = None,
    job_type: Optional[str] = None,
    company_name: Optional[str] = None,
) -> dict[str, Any]:
    """Retrieve Phase 6 top-K jobs, compute skill gaps, and enrich with Gemini explanations."""
    t_start = time.perf_counter()

    # Reuse existing Phase 6 PostgreSQL/pgvector ranking without altering it.
    rec_result = get_recommendations_for_resume(
        db,
        resume_id=resume_id,
        top_k=top_k,
        location=location,
        experience_level=experience_level,
        job_type=job_type,
        company_name=company_name,
    )

    resume = db.get(Resume, resume_id)
    resume_skills = resume.skills if resume is not None else {}

    gemini_configured = is_gemini_configured()
    recommendations = rec_result["recommendations"]
    results: list[dict[str, Any]] = []
    ai_succeeded = 0
    stop_calling_gemini = not gemini_configured
    cached_stop_status = "unavailable_not_configured"
    cached_stop_error = (
        "GEMINI_API_KEY is not configured. Returning deterministic skill-gap analysis only."
    )

    for job in recommendations:
        gap = analyze_skill_gap(resume_skills, job["required_skills"])

        explanation: Optional[GeminiExplanationPayload] = None
        if stop_calling_gemini:
            exp_status = cached_stop_status
            exp_error: Optional[str] = cached_stop_error
        else:
            explanation, exp_status, exp_error = generate_job_explanation(
                job_title=job["title"],
                company_name=job["company_name"],
                required_skills=gap["required_skills"],
                candidate_skills=gap["candidate_skills"],
                matched_skills=gap["matched_skills"],
                missing_skills=gap["missing_skills"],
                similarity_score=job["similarity_score"],
                description_excerpt=job["description"],
            )
            if explanation is not None:
                ai_succeeded += 1
            elif exp_status in (
                "unavailable_not_configured",
                "unavailable_permanent_error",
            ):
                stop_calling_gemini = True
                cached_stop_status = exp_status
                cached_stop_error = exp_error or cached_stop_error

        results.append(
            {
                "job_id": job["job_id"],
                "title": job["title"],
                "company_name": job["company_name"],
                "location": job["location"],
                "semantic_similarity_score": job["similarity_score"],
                "matched_skills": gap["matched_skills"],
                "missing_skills": gap["missing_skills"],
                "skill_coverage_percentage": gap["skill_coverage_percentage"],
                "skill_gap_note": gap["skill_gap_note"],
                "ai_explanation": explanation,
                "learning_priorities": (
                    list(explanation.learning_priorities) if explanation is not None else []
                ),
                "explanation_status": exp_status,
                "explanation_error": exp_error,
            }
        )

    total_jobs = len(results)
    if total_jobs == 0:
        analysis_status = "no_recommendations"
    elif ai_succeeded == total_jobs:
        analysis_status = "completed"
    elif ai_succeeded > 0:
        analysis_status = "partial"
    else:
        analysis_status = "skill_gap_only"

    processing_time_ms = (time.perf_counter() - t_start) * 1000.0
    logger.info(
        "AI recommendation analysis finished "
        "(resume_id=%d, jobs=%d, ai_succeeded=%d, status=%s, gemini_configured=%s, ms=%.2f).",
        resume_id,
        total_jobs,
        ai_succeeded,
        analysis_status,
        gemini_configured,
        processing_time_ms,
    )

    return {
        "resume_id": resume_id,
        "analysis_status": analysis_status,
        "total_jobs_analyzed": total_jobs,
        "requested_top_k": top_k,
        "applied_filters": rec_result["applied_filters"],
        "gemini_model": settings.GEMINI_MODEL_NAME,
        "gemini_configured": gemini_configured,
        "generated_at": datetime.now(timezone.utc),
        "processing_time_ms": round(processing_time_ms, 4),
        "results": results,
    }
