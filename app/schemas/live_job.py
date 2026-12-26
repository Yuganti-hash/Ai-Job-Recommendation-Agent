"""Pydantic schemas for Jooble India live job search responses."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class LiveJobItem(BaseModel):
    """Normalized representation of a real external job listing from Jooble India."""

    id: str = Field(..., description="Stable provider or generated listing identifier.")
    title: str
    company_name: Optional[str] = Field(
        default=None,
        description="Hiring company name, if provided by the source.",
    )
    location: str = Field(
        default="India",
        description="Reported job location within India.",
    )
    salary: Optional[str] = Field(
        default=None,
        description="Salary text when provided by Jooble; null otherwise.",
    )
    employment_type: Optional[str] = Field(
        default=None,
        description="Employment type (e.g., Full-time, Part-time, Contract) when available.",
    )
    description: Optional[str] = Field(
        default=None,
        description="Plain-text short description snippet (HTML stripped).",
    )
    posted_at: Optional[str] = Field(
        default=None,
        description="ISO posting/update date when provided by Jooble.",
    )
    source: str = Field(
        default="Jooble India",
        description="Attribution for the external job board or aggregator source.",
    )
    provider: str = Field(
        default="jooble_india",
        description="Upstream provider identifier.",
    )
    apply_url: Optional[str] = Field(
        default=None,
        description="Validated external http(s) URL pointing to the original listing.",
    )
    is_external: bool = Field(
        default=True,
        description="Always true to distinguish real external listings from local synthetic data.",
    )


class LiveJobsResponse(BaseModel):
    """Paginated response returned by GET /api/v1/jobs/live."""

    provider: str = Field(default="jooble_india")
    source_attribution: str = Field(
        default="Live listings provided by Jooble India (in.jooble.org).",
    )
    country: str = Field(default="India")
    keyword: str
    location: str
    page: int
    limit: int
    total_count: int = Field(
        ...,
        ge=0,
        description="Total matching listings reported by Jooble India.",
    )
    returned_count: int = Field(..., ge=0)
    cached: bool = Field(
        default=False,
        description="True when served from the short-lived backend response cache.",
    )
    is_external_live_data: bool = Field(default=True)
    jobs: list[LiveJobItem] = Field(default_factory=list)
