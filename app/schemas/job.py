"""Pydantic schemas for job ingestion, retrieval, filtering, and pagination."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _normalize_skills(value: Any) -> list[str]:
    """Strip, clean, and deduplicate required skills preserving order."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("required_skills must be a list of strings.")
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            raise ValueError("Each skill must be a string.")
        text = item.strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


class JobCreate(BaseModel):
    """Schema for creating or ingesting a single job listing."""

    title: str = Field(..., min_length=1, max_length=255)
    company_name: str = Field(..., min_length=1, max_length=255)
    location: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., min_length=1)
    required_skills: list[str] = Field(default_factory=list)
    experience_level: str = Field(..., min_length=1, max_length=100)
    job_type: str = Field(..., min_length=1, max_length=100)
    source_url: str = Field(..., min_length=1, max_length=1024)

    @field_validator(
        "title",
        "company_name",
        "location",
        "description",
        "experience_level",
        "job_type",
        "source_url",
    )
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be blank.")
        return stripped

    @field_validator("source_url")
    @classmethod
    def _validate_url_scheme(cls, value: str) -> str:
        if not (value.startswith("http://") or value.startswith("https://")):
            raise ValueError("source_url must start with http:// or https://.")
        return value

    @field_validator("required_skills", mode="before")
    @classmethod
    def _clean_skills(cls, value: Any) -> list[str]:
        return _normalize_skills(value)


class JobResponse(BaseModel):
    """Public representation of a stored job listing (excludes raw embedding vector)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company_name: str
    location: str
    description: str
    required_skills: list[str]
    experience_level: str
    job_type: str
    source_url: str
    created_at: datetime


class JobListResponse(BaseModel):
    """Paginated response payload for GET /api/v1/jobs."""

    items: list[JobResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class JobBatchCreateRequest(BaseModel):
    """Request payload for batch JSON job ingestion."""

    jobs: list[JobCreate] = Field(..., min_length=1)


class JobIngestionSummary(BaseModel):
    """Summary returned after batch JSON or CSV job ingestion."""

    total_records: int
    inserted: int
    duplicates_skipped: int
    invalid_records: int
    errors: list[str] = Field(default_factory=list)
