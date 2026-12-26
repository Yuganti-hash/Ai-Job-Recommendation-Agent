"""Deterministic skill-gap analysis comparing extracted resume skills to job requirements.

Important semantic distinction:
    Skills listed in `missing_skills` were **not detected in the uploaded resume** by
    rule-based extraction. This does NOT prove the candidate lacks those skills.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

_SPACE_RE = re.compile(r"\s+")

_RESUME_SKILL_CATEGORIES = (
    "technical_skills",
    "programming_languages",
    "frameworks",
    "databases",
    "tools",
)


def _normalize_token(skill: str) -> str:
    """Normalize a skill label for case- and whitespace-insensitive comparison."""
    return _SPACE_RE.sub(" ", skill.strip()).lower()


def _deduplicate_skills(values: Iterable[Any]) -> dict[str, str]:
    """Return mapping of normalized_skill -> clean display label preserving first casing."""
    result: dict[str, str] = {}
    for item in values:
        if not isinstance(item, str):
            continue
        display = _SPACE_RE.sub(" ", item.strip())
        if not display:
            continue
        key = display.lower()
        if key not in result:
            result[key] = display
    return result


def extract_flat_resume_skills(resume_skills: Any) -> list[str]:
    """Extract a flat deduplicated list of technical skills from `Resume.skills` JSON.

    Supports both:
      - Phase 3 structured dict (`technical_skills`, `programming_languages`, `frameworks`,
        `databases`, `tools`; excludes `education`, `experience`, `projects`)
      - Simple list of skill strings
    """
    raw_items: list[Any] = []
    if isinstance(resume_skills, dict):
        for category in _RESUME_SKILL_CATEGORIES:
            category_values = resume_skills.get(category)
            if isinstance(category_values, list):
                raw_items.extend(category_values)
    elif isinstance(resume_skills, list):
        raw_items.extend(resume_skills)

    deduped = _deduplicate_skills(raw_items)
    return sorted(deduped.values(), key=str.lower)


def analyze_skill_gap(
    resume_skills: Any,
    job_required_skills: Any,
) -> dict[str, Any]:
    """Compare extracted resume skills against a job's required skills deterministically.

    Formula:
        Skill Coverage (%) = (matched required skills / total required skills) * 100
        When a job lists no required skills, coverage is reported as 0.0 with an explicit note.
    """
    candidate_map = _deduplicate_skills(extract_flat_resume_skills(resume_skills))
    required_raw = job_required_skills if isinstance(job_required_skills, list) else []
    required_map = _deduplicate_skills(required_raw)

    matched_keys = sorted(set(required_map.keys()) & set(candidate_map.keys()))
    missing_keys = sorted(set(required_map.keys()) - set(candidate_map.keys()))

    matched_skills = [required_map[key] for key in matched_keys]
    missing_skills = [required_map[key] for key in missing_keys]

    total_required = len(required_map)
    if total_required == 0:
        coverage_pct = 0.0
        note = "No required skills were listed for this job; skill coverage cannot be computed."
    else:
        coverage_pct = round((len(matched_skills) / total_required) * 100.0, 2)
        if missing_skills:
            note = (
                "Missing skills listed here were not detected in the uploaded resume. "
                "This does not prove the candidate lacks those skills."
            )
        else:
            note = "All listed required skills were detected in the extracted resume skills."

    return {
        "candidate_skills": sorted(candidate_map.values(), key=str.lower),
        "required_skills": sorted(required_map.values(), key=str.lower),
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "total_required_skills": total_required,
        "skill_coverage_percentage": coverage_pct,
        "skill_gap_note": note,
    }
