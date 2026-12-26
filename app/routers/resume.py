"""Resume upload and processing API router."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path, PurePosixPath, PureWindowsPath

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import EmailStr
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.candidate import Candidate
from app.models.resume import Resume
from app.schemas.resume import (
    ExtractedSkillsSchema,
    ResumeSummaryItem,
    ResumeUploadResponse,
)
from app.services.skill_gap_service import extract_flat_resume_skills
from app.services.resume_parser import (
    InvalidPDFError,
    ResumeParsingError,
    ScannedPDFError,
    extract_text_from_pdf,
    is_pdf_signature,
)
from app.services.skill_extractor import extract_resume_info

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/resume", tags=["Resume"])

CHUNK_SIZE = 1024 * 1024  # 1 MB streaming read chunks


def _validate_pdf_filename(raw_filename: str | None) -> None:
    """Validate uploaded filename has a `.pdf` extension without trusting paths."""
    if not raw_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A PDF filename is required.",
        )

    # Strip any directory traversal or OS-specific path components safely.
    basename = PureWindowsPath(PurePosixPath(raw_filename).name).name
    if not basename or not basename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )


def _generate_safe_filename() -> str:
    """Generate a collision-free, traversal-safe PDF filename."""
    return f"{uuid.uuid4().hex}.pdf"


def _resolve_controlled_temp_path(safe_filename: str) -> Path:
    """Return a contained file path inside the configured upload directory."""
    upload_root = Path(settings.UPLOAD_DIR).resolve()
    upload_root.mkdir(parents=True, exist_ok=True)
    candidate_path = (upload_root / safe_filename).resolve()
    if candidate_path.parent != upload_root:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid upload destination.",
        )
    return candidate_path


async def _read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read uploaded bytes in chunks while enforcing the maximum size limit."""
    total = 0
    chunks: list[bytes] = []

    while True:
        chunk = await upload.read(CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=(
                    f"File exceeds the maximum allowed upload size of "
                    f"{settings.MAX_RESUME_UPLOAD_MB} MB."
                ),
            )
        chunks.append(chunk)

    data = b"".join(chunks)
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file is empty.",
        )
    return data


def _get_or_create_candidate(
    db: Session,
    full_name: str,
    email: str,
) -> Candidate:
    """Find an existing candidate by normalized email or create a new one."""
    normalized_email = email.strip().lower()
    cleaned_name = full_name.strip()

    existing = db.execute(
        select(Candidate).where(func.lower(Candidate.email) == normalized_email)
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    candidate = Candidate(full_name=cleaned_name, email=normalized_email)
    db.add(candidate)
    try:
        db.flush()
        return candidate
    except IntegrityError:
        db.rollback()
        existing = db.execute(
            select(Candidate).where(func.lower(Candidate.email) == normalized_email)
        ).scalar_one_or_none()
        if existing is not None:
            return existing
        raise


@router.get(
    "",
    response_model=list[ResumeSummaryItem],
    status_code=status.HTTP_200_OK,
    summary="List uploaded resume summaries for selection (privacy-safe)",
)
def list_resume_summaries(
    limit: int = 50,
    db: Session = Depends(get_db),
) -> list[ResumeSummaryItem]:
    """Return non-sensitive metadata for uploaded resumes (no PII, text, or vectors)."""
    bounded_limit = max(1, min(limit, 100))
    rows = db.execute(
        select(
            Resume.id,
            Resume.filename,
            Resume.skills,
            Resume.embedding.is_not(None).label("has_embedding"),
            Resume.created_at,
        )
        .order_by(Resume.id.desc())
        .limit(bounded_limit)
    ).all()

    return [
        ResumeSummaryItem(
            resume_id=row.id,
            filename=row.filename,
            skill_count=len(extract_flat_resume_skills(row.skills)),
            has_embedding=bool(row.has_embedding),
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post(
    "/upload",
    response_model=ResumeUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and process a PDF resume",
)
async def upload_resume(
    file: UploadFile = File(..., description="Text-based PDF resume file (max 5 MB)."),
    candidate_name: str = Form(
        ...,
        min_length=1,
        max_length=255,
        description="Candidate full name.",
    ),
    candidate_email: EmailStr = Form(
        ...,
        description="Candidate email address (used to reuse existing candidate records).",
    ),
    db: Session = Depends(get_db),
) -> ResumeUploadResponse:
    """Validate, parse, extract structured info from, and persist a PDF resume."""
    cleaned_name = candidate_name.strip()
    if not cleaned_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Candidate name cannot be blank.",
        )

    _validate_pdf_filename(file.filename)

    try:
        file_bytes = await _read_upload_limited(file, settings.max_resume_upload_bytes)
    finally:
        await file.close()

    if not is_pdf_signature(file_bytes):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded file does not contain a valid PDF header.",
        )

    safe_filename = _generate_safe_filename()
    temp_path = _resolve_controlled_temp_path(safe_filename)

    try:
        # Stage briefly inside the controlled gitignored directory and always remove afterward.
        temp_path.write_bytes(file_bytes)
        staged_bytes = temp_path.read_bytes()
        parsed = extract_text_from_pdf(staged_bytes)
    except ScannedPDFError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except InvalidPDFError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ResumeParsingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Failed to remove temporary staged upload file.")

    extracted = extract_resume_info(parsed.text)

    candidate = _get_or_create_candidate(
        db=db,
        full_name=cleaned_name,
        email=str(candidate_email),
    )

    resume = Resume(
        candidate_id=candidate.id,
        filename=safe_filename,
        extracted_text=parsed.text,
        skills=extracted,
        embedding=None,
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)

    logger.info(
        "Processed resume upload (resume_id=%d, candidate_id=%d, pages=%d, skills=%d).",
        resume.id,
        candidate.id,
        parsed.page_count,
        len(extracted["technical_skills"]),
    )

    return ResumeUploadResponse(
        resume_id=resume.id,
        candidate_id=candidate.id,
        filename=resume.filename,
        extracted_skills=ExtractedSkillsSchema(
            technical_skills=extracted["technical_skills"],
            programming_languages=extracted["programming_languages"],
            frameworks=extracted["frameworks"],
            databases=extracted["databases"],
            tools=extracted["tools"],
        ),
        education=extracted["education"],
        experience=extracted["experience"],
        projects=extracted["projects"],
        processing_status="processed",
    )
