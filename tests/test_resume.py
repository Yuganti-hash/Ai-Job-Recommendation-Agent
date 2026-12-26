"""Tests for Phase 3 resume upload, PDF parsing, skill extraction, and DB persistence.

Unit tests (parser, skill extractor, validation) always run without requiring PostgreSQL.
Database persistence tests run against TEST_DATABASE_URL (an isolated test database)
and are explicitly skipped if TEST_DATABASE_URL is not configured.
The main database is never modified during tests.
"""

from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.database import get_db
from app.init_db import init_database
from app.main import app
from app.models import Candidate, Resume
from app.services.resume_parser import (
    InvalidPDFError,
    ScannedPDFError,
    extract_text_from_pdf,
)
from app.services.skill_extractor import extract_resume_info

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()
REQUIRES_TEST_POSTGRES = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason=(
        "TEST_DATABASE_URL is not configured. Set TEST_DATABASE_URL to an isolated "
        "PostgreSQL test database to run Phase 3 persistence tests."
    ),
)

SAMPLE_RESUME_PAGE_1 = """Jane Doe
Software Engineer

Skills
Python, JavaScript, SQL, FastAPI, React, SQLAlchemy, PostgreSQL, Redis, Docker, Git, GitHub, Pytest
REST API, Microservices, CI/CD, Machine Learning

Education
B.S. in Computer Science, Example University, 2020
"""

SAMPLE_RESUME_PAGE_2 = """Work Experience
- Backend Engineer at Acme Corp (2021 - Present)
- Built REST APIs with FastAPI and PostgreSQL serving 1M requests/day.

Projects
- AI Job Matcher: Built a Python and Docker service for resume ingestion.
"""


def _build_pdf(pages: list[str]) -> bytes:
    """Create an in-memory text-based PDF containing the given page texts."""
    doc = pymupdf.open()
    try:
        for content in pages:
            page = doc.new_page()
            page.insert_text((72, 72), content)
        return doc.tobytes()
    finally:
        doc.close()


def _build_image_only_pdf() -> bytes:
    """Create an in-memory PDF containing a single solid image and no text."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), False)
    pix.clear_with(200)
    img_bytes = pix.tobytes("png")

    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_image(pymupdf.Rect(50, 50, 250, 250), stream=img_bytes)
        return doc.tobytes()
    finally:
        doc.close()


@pytest.fixture()
def api_client():
    """Return a TestClient without mutating global app overrides across tests."""
    return TestClient(app)


@pytest.fixture(scope="module")
def pg_engine():
    """Connect to the isolated PostgreSQL test database for Phase 3 persistence tests."""
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not configured.")
    test_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    init_database(target_engine=test_engine, create_extension=True)
    try:
        yield test_engine
    finally:
        test_engine.dispose()


@pytest.fixture()
def db_session(pg_engine):
    """Provide an isolated SQLAlchemy session rolled back after every test."""
    connection = pg_engine.connect()
    transaction = connection.begin()
    session_factory = sessionmaker(bind=connection, expire_on_commit=False)
    session: Session = session_factory()
    # Keep commits inside a nested SAVEPOINT so outer rollback discards everything cleanly.
    session.begin_nested()
    from sqlalchemy import event

    @event.listens_for(session, "after_transaction_end")
    def _restart_savepoint(sess, trans):
        if trans.nested and not trans._parent.nested:
            sess.begin_nested()

    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture()
def client_with_db(db_session: Session):
    """FastAPI TestClient wired to the isolated rolled-back PostgreSQL test session."""

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app), db_session
    finally:
        app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# Unit tests: resume parser
# ---------------------------------------------------------------------------


def test_parse_valid_single_page_pdf() -> None:
    """Verify PyMuPDF extracts normalized text from a single-page PDF."""
    pdf_bytes = _build_pdf([SAMPLE_RESUME_PAGE_1])
    parsed = extract_text_from_pdf(pdf_bytes)
    assert parsed.page_count == 1
    assert "FastAPI" in parsed.text
    assert "PostgreSQL" in parsed.text


def test_parse_multi_page_pdf() -> None:
    """Verify PyMuPDF extracts readable text across multiple pages."""
    pdf_bytes = _build_pdf([SAMPLE_RESUME_PAGE_1, SAMPLE_RESUME_PAGE_2])
    parsed = extract_text_from_pdf(pdf_bytes)
    assert parsed.page_count == 2
    assert "B.S. in Computer Science" in parsed.text
    assert "Acme Corp" in parsed.text
    assert "AI Job Matcher" in parsed.text


def test_parse_empty_bytes_raises_invalid_pdf() -> None:
    """Verify empty bytes are rejected clearly."""
    with pytest.raises(InvalidPDFError):
        extract_text_from_pdf(b"")


def test_parse_corrupted_pdf_raises_invalid_pdf() -> None:
    """Verify corrupted bytes starting with %PDF- are rejected."""
    with pytest.raises(InvalidPDFError):
        extract_text_from_pdf(b"%PDF-1.7\nnot-actually-valid-pdf-structure-%%%")


def test_parse_scanned_image_only_pdf_raises_scanned_error() -> None:
    """Verify image-only PDFs raise ScannedPDFError mentioning OCR is unsupported."""
    pdf_bytes = _build_image_only_pdf()
    with pytest.raises(ScannedPDFError, match="OCR"):
        extract_text_from_pdf(pdf_bytes)


# ---------------------------------------------------------------------------
# Unit tests: skill & section extractor
# ---------------------------------------------------------------------------


def test_skill_extraction_categories_and_sections() -> None:
    """Verify structured extraction of skills, education, experience, and projects."""
    combined = f"{SAMPLE_RESUME_PAGE_1}\n\n{SAMPLE_RESUME_PAGE_2}"
    info = extract_resume_info(combined)

    assert "Python" in info["programming_languages"]
    assert "JavaScript" in info["programming_languages"]
    assert "Java" not in info["programming_languages"]  # must not match JavaScript
    assert "SQL" in info["programming_languages"]
    assert "FastAPI" in info["frameworks"]
    assert "React" in info["frameworks"]
    assert "SQLAlchemy" in info["frameworks"]
    assert "PostgreSQL" in info["databases"]
    assert "Redis" in info["databases"]
    assert "Docker" in info["tools"]
    assert "Git" in info["tools"]
    assert "GitHub" in info["tools"]
    assert "REST API" in info["technical_skills"]
    assert "Machine Learning" in info["technical_skills"]
    assert any("Example University" in item for item in info["education"])
    assert any("Acme Corp" in item for item in info["experience"])
    assert any("AI Job Matcher" in item for item in info["projects"])


def test_skill_extraction_git_vs_github_no_false_positive() -> None:
    """Verify mentioning only GitHub does not falsely report standalone Git."""
    info = extract_resume_info("Tools: GitHub, Docker")
    assert "GitHub" in info["tools"]
    assert "Git" not in info["tools"]


def test_skill_extraction_returns_empty_lists_when_nothing_found() -> None:
    """Verify extractor never invents data when text contains no recognizable info."""
    info = extract_resume_info("Hello world. Nothing technical here.")
    for key in (
        "technical_skills",
        "programming_languages",
        "frameworks",
        "databases",
        "tools",
        "education",
        "experience",
        "projects",
    ):
        assert info[key] == []


# ---------------------------------------------------------------------------
# API validation tests (no DB writes required)
# ---------------------------------------------------------------------------


def test_upload_rejects_invalid_file_extension(api_client: TestClient) -> None:
    """Verify non-PDF file extensions are rejected with 400."""
    response = api_client.post(
        "/api/v1/resume/upload",
        data={"candidate_name": "Test User", "candidate_email": "test@example.com"},
        files={"file": ("resume.txt", b"plain text", "text/plain")},
    )
    assert response.status_code == 400
    assert "PDF" in response.json()["detail"]


def test_upload_rejects_empty_pdf(api_client: TestClient) -> None:
    """Verify 0-byte PDF uploads are rejected with 400."""
    response = api_client.post(
        "/api/v1/resume/upload",
        data={"candidate_name": "Test User", "candidate_email": "test@example.com"},
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


def test_upload_rejects_corrupted_pdf(api_client: TestClient) -> None:
    """Verify corrupted PDF uploads are rejected with 400."""
    response = api_client.post(
        "/api/v1/resume/upload",
        data={"candidate_name": "Test User", "candidate_email": "test@example.com"},
        files={"file": ("broken.pdf", b"%PDF-1.7\ngarbage-content", "application/pdf")},
    )
    assert response.status_code == 400


def test_upload_rejects_spoofed_non_pdf_bytes(api_client: TestClient) -> None:
    """Verify non-PDF bytes renamed to .pdf are rejected with 400."""
    response = api_client.post(
        "/api/v1/resume/upload",
        data={"candidate_name": "Test User", "candidate_email": "test@example.com"},
        files={"file": ("fake.pdf", b"not a real pdf", "application/pdf")},
    )
    assert response.status_code == 400


def test_upload_rejects_oversized_pdf(api_client: TestClient) -> None:
    """Verify PDF uploads larger than MAX_RESUME_UPLOAD_MB are rejected with 413."""
    oversized_bytes = b"%PDF-1.7\n" + (b"A" * (settings.max_resume_upload_bytes + 1024))
    response = api_client.post(
        "/api/v1/resume/upload",
        data={"candidate_name": "Test User", "candidate_email": "test@example.com"},
        files={"file": ("huge.pdf", oversized_bytes, "application/pdf")},
    )
    assert response.status_code == 413
    assert "maximum" in response.json()["detail"].lower()


def test_upload_rejects_scanned_pdf(api_client: TestClient) -> None:
    """Verify scanned image-only PDFs return 422 with clear OCR notice."""
    pdf_bytes = _build_image_only_pdf()
    response = api_client.post(
        "/api/v1/resume/upload",
        data={"candidate_name": "Test User", "candidate_email": "test@example.com"},
        files={"file": ("scanned.pdf", pdf_bytes, "application/pdf")},
    )
    assert response.status_code == 422
    assert "ocr" in response.json()["detail"].lower()


# ---------------------------------------------------------------------------
# PostgreSQL integration tests (isolated TEST_DATABASE_URL, rolled back)
# ---------------------------------------------------------------------------


@REQUIRES_TEST_POSTGRES
def test_upload_valid_multipage_pdf_creates_candidate_and_resume(
    client_with_db,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify valid multi-page upload persists Candidate and Resume safely."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    test_client, db_session = client_with_db
    email = f"jane-{uuid.uuid4().hex}@example.com"
    pdf_bytes = _build_pdf([SAMPLE_RESUME_PAGE_1, SAMPLE_RESUME_PAGE_2])

    response = test_client.post(
        "/api/v1/resume/upload",
        data={"candidate_name": "Jane Doe", "candidate_email": email},
        files={"file": ("../../unsafe path/my_resume.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["processing_status"] == "processed"
    assert isinstance(payload["resume_id"], int)
    assert isinstance(payload["candidate_id"], int)

    # Filename must be safely generated (UUID.pdf) and not expose user path
    assert re.fullmatch(r"[0-9a-f]{32}\.pdf", payload["filename"])
    assert "unsafe" not in payload["filename"]
    assert "extracted_text" not in payload
    assert str(tmp_path) not in response.text

    # Extracted fields present
    assert "Python" in payload["extracted_skills"]["programming_languages"]
    assert "FastAPI" in payload["extracted_skills"]["frameworks"]
    assert "PostgreSQL" in payload["extracted_skills"]["databases"]
    assert "Docker" in payload["extracted_skills"]["tools"]
    assert any("Example University" in item for item in payload["education"])
    assert any("Acme Corp" in item for item in payload["experience"])
    assert any("AI Job Matcher" in item for item in payload["projects"])

    # Temporary staged file must be removed after processing
    assert list(tmp_path.iterdir()) == []

    # Verify DB persistence & candidate-resume relationship
    stored_resume = db_session.get(Resume, payload["resume_id"])
    stored_candidate = db_session.get(Candidate, payload["candidate_id"])
    assert stored_resume is not None
    assert stored_candidate is not None
    assert stored_candidate.email == email
    assert stored_resume.candidate_id == stored_candidate.id
    assert stored_resume.filename == payload["filename"]
    assert "FastAPI" in stored_resume.extracted_text
    assert "Acme Corp" in stored_resume.extracted_text
    assert stored_resume.embedding is None
    assert "PostgreSQL" in stored_resume.skills["databases"]


@REQUIRES_TEST_POSTGRES
def test_upload_reuses_existing_candidate_by_email(
    client_with_db,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify uploading multiple resumes with the same email reuses one Candidate row."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    test_client, db_session = client_with_db
    email = f"repeat-{uuid.uuid4().hex}@example.com"
    pdf_bytes = _build_pdf([SAMPLE_RESUME_PAGE_1])

    r1 = test_client.post(
        "/api/v1/resume/upload",
        data={"candidate_name": "Repeat User", "candidate_email": email},
        files={"file": ("v1.pdf", pdf_bytes, "application/pdf")},
    )
    r2 = test_client.post(
        "/api/v1/resume/upload",
        data={"candidate_name": "Repeat User Updated", "candidate_email": email.upper()},
        files={"file": ("v2.pdf", pdf_bytes, "application/pdf")},
    )

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["candidate_id"] == r2.json()["candidate_id"]
    assert r1.json()["resume_id"] != r2.json()["resume_id"]
    assert r1.json()["filename"] != r2.json()["filename"]

    count = db_session.execute(
        select(func.count(Candidate.id)).where(Candidate.email == email)
    ).scalar_one()
    assert count == 1

    candidate = db_session.get(Candidate, r1.json()["candidate_id"])
    db_session.refresh(candidate)
    assert len(candidate.resumes) == 2
