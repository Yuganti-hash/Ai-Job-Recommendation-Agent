"""Pydantic schemas for resume upload and extraction responses."""

from datetime import datetime

from pydantic import BaseModel, Field


class ExtractedSkillsSchema(BaseModel):
    """Categorized skills extracted from a resume."""

    technical_skills: list[str] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    databases: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)


class ResumeUploadResponse(BaseModel):
    """Structured response returned by POST /api/v1/resume/upload.

    Intentionally excludes raw extracted resume text by default.
    """

    resume_id: int
    candidate_id: int
    filename: str
    extracted_skills: ExtractedSkillsSchema
    education: list[str] = Field(default_factory=list)
    experience: list[str] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    processing_status: str


class ResumeSummaryItem(BaseModel):
    """Privacy-safe resume summary for UI selection (no PII, text, or vectors)."""

    resume_id: int
    filename: str
    skill_count: int = Field(..., ge=0)
    has_embedding: bool
    created_at: datetime
