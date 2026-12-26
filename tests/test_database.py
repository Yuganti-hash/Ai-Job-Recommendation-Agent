"""Tests for database configuration, ORM models, health endpoint, and PostgreSQL integration.

Unit / schema / mocked-endpoint tests run always without requiring a live database.
Live PostgreSQL integration tests ONLY run when TEST_DATABASE_URL is explicitly set
in the environment so existing user databases are never modified.
"""

from __future__ import annotations

import os
import uuid
from contextlib import nullcontext
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401 - ensure models are registered on Base.metadata
from app.config import mask_database_url
from app.database import Base
from app.init_db import EXPECTED_TABLES, init_database
from app.main import app
from app.models import Candidate, Job, Resume

client = TestClient(app)

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()
REQUIRES_TEST_POSTGRES = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason=(
        "TEST_DATABASE_URL is not configured. Set TEST_DATABASE_URL to an isolated "
        "PostgreSQL test database with pgvector installed to run integration tests."
    ),
)


# ---------------------------------------------------------------------------
# Unit tests: configuration & metadata (always run, no PostgreSQL required)
# ---------------------------------------------------------------------------


def test_mask_database_url_hides_password() -> None:
    """Verify database URLs have credentials redacted before logging."""
    masked = mask_database_url(
        "postgresql+psycopg2://demo_user:super_secret_pw@localhost:5432/demo_db"
    )
    assert "super_secret_pw" not in masked
    assert "demo_user" in masked
    assert "localhost:5432/demo_db" in masked


def test_all_tables_registered_on_metadata() -> None:
    """Verify Candidate, Resume, and Job tables are registered on Base.metadata."""
    table_names = set(Base.metadata.tables.keys())
    assert set(EXPECTED_TABLES).issubset(table_names)


def test_candidate_table_schema() -> None:
    """Verify Candidate table columns, unique constraint, and indexes."""
    table = Candidate.__table__
    expected_columns = {"id", "full_name", "email", "created_at", "updated_at"}
    assert expected_columns.issubset(table.columns.keys())
    assert table.c.id.primary_key is True
    assert table.c.full_name.nullable is False
    assert table.c.email.nullable is False
    assert table.c.email.unique is True
    assert table.c.email.index is True


def test_resume_table_schema_and_vector_column() -> None:
    """Verify Resume table foreign key, JSON skills, and Vector(384) configuration."""
    table = Resume.__table__
    expected_columns = {
        "id",
        "candidate_id",
        "filename",
        "extracted_text",
        "skills",
        "embedding",
        "created_at",
    }
    assert expected_columns.issubset(table.columns.keys())
    assert table.c.id.primary_key is True
    assert table.c.extracted_text.nullable is True
    assert table.c.embedding.nullable is True
    assert isinstance(table.c.skills.type, JSON)
    assert isinstance(table.c.embedding.type, Vector)
    assert table.c.embedding.type.dim == 384

    fks = list(table.c.candidate_id.foreign_keys)
    assert len(fks) == 1
    assert fks[0].target_fullname == "candidates.id"
    assert fks[0].ondelete == "CASCADE"


def test_job_table_schema_and_vector_column() -> None:
    """Verify Job table columns, JSON required_skills, Vector(384), and indexes."""
    table = Job.__table__
    expected_columns = {
        "id",
        "title",
        "company_name",
        "location",
        "description",
        "required_skills",
        "experience_level",
        "job_type",
        "source_url",
        "embedding",
        "created_at",
    }
    assert expected_columns.issubset(table.columns.keys())
    assert table.c.id.primary_key is True
    assert table.c.embedding.nullable is True
    assert isinstance(table.c.required_skills.type, JSON)
    assert isinstance(table.c.embedding.type, Vector)
    assert table.c.embedding.type.dim == 384

    index_names = {idx.name for idx in table.indexes}
    assert "ix_jobs_title_company" in index_names


def test_candidate_resume_orm_relationship_in_memory() -> None:
    """Verify Candidate <-> Resume SQLAlchemy relationship wiring in memory."""
    candidate = Candidate(full_name="Ada Lovelace", email="ada@example.com")
    resume = Resume(filename="ada_cv.pdf", skills=["python", "postgresql"])
    candidate.resumes.append(resume)

    assert resume.candidate is candidate
    assert candidate.resumes == [resume]
    assert resume.extracted_text is None
    assert resume.embedding is None


def test_job_orm_instantiation_in_memory() -> None:
    """Verify Job ORM model instantiation with JSON skills and nullable embedding."""
    job = Job(
        title="Backend Engineer",
        company_name="Acme Corp",
        location="Remote",
        description="Build FastAPI and PostgreSQL services.",
        required_skills=["Python", "FastAPI", "PostgreSQL"],
        experience_level="Mid",
        job_type="Full-time",
        source_url="https://example.com/jobs/1",
    )
    assert job.title == "Backend Engineer"
    assert job.required_skills == ["Python", "FastAPI", "PostgreSQL"]
    assert job.embedding is None


# ---------------------------------------------------------------------------
# Database health endpoint tests (unit / mocked)
# ---------------------------------------------------------------------------


def test_database_health_unconfigured_returns_503() -> None:
    """Verify endpoint returns 503 with safe error when DATABASE_URL is unset."""
    with patch("app.database.engine", None):
        response = client.get("/api/v1/database/health")
    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "disconnected"
    assert payload["database"] == "PostgreSQL"
    assert "error" in payload
    assert "password" not in str(payload).lower()


def test_database_health_connection_failure_hides_credentials() -> None:
    """Verify failed PostgreSQL connection returns 503 without leaking secrets."""
    mock_engine = MagicMock()
    mock_engine.connect.side_effect = OperationalError(
        "SELECT 1",
        {},
        Exception("connection failed for password=my_top_secret"),
    )
    with patch("app.database.engine", mock_engine):
        response = client.get("/api/v1/database/health")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "disconnected"
    assert payload["database"] == "PostgreSQL"
    assert "my_top_secret" not in response.text


def test_database_health_connected_with_pgvector_available() -> None:
    """Verify exact 200 payload when PostgreSQL connects and pgvector is available."""
    mock_engine = MagicMock()
    mock_engine.dialect.name = "postgresql"
    mock_conn = MagicMock()
    mock_engine.connect.return_value = nullcontext(mock_conn)

    with (
        patch("app.database.engine", mock_engine),
        patch(
            "app.database.check_pgvector_extension",
            return_value={
                "installed_on_server": True,
                "enabled_in_database": True,
                "version": "0.8.0",
                "status": "available",
            },
        ),
    ):
        response = client.get("/api/v1/database/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "connected",
        "database": "PostgreSQL",
        "pgvector": "available",
    }


def test_database_health_connected_with_pgvector_unavailable() -> None:
    """Verify 200 payload accurately reports pgvector unavailable when missing."""
    mock_engine = MagicMock()
    mock_engine.dialect.name = "postgresql"
    mock_conn = MagicMock()
    mock_engine.connect.return_value = nullcontext(mock_conn)

    with (
        patch("app.database.engine", mock_engine),
        patch(
            "app.database.check_pgvector_extension",
            return_value={
                "installed_on_server": False,
                "enabled_in_database": False,
                "version": None,
                "status": "unavailable",
            },
        ),
    ):
        response = client.get("/api/v1/database/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "connected"
    assert payload["database"] == "PostgreSQL"
    assert payload["pgvector"] == "unavailable"
    assert "detail" in payload


# ---------------------------------------------------------------------------
# Live PostgreSQL integration tests (skipped unless TEST_DATABASE_URL is set)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_engine():
    """Create an engine for an isolated PostgreSQL test database."""
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not configured.")
    test_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    init_database(target_engine=test_engine, create_extension=True)
    try:
        yield test_engine
    finally:
        test_engine.dispose()


@pytest.fixture()
def pg_session(pg_engine):
    """Run each integration test inside a rolled-back transaction."""
    connection = pg_engine.connect()
    transaction = connection.begin()
    session_factory = sessionmaker(bind=connection, expire_on_commit=False)
    session: Session = session_factory()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@REQUIRES_TEST_POSTGRES
def test_pg_connection_and_tables(pg_engine) -> None:
    """Verify PostgreSQL connectivity, pgvector extension, and created tables."""
    with pg_engine.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar_one() == 1
        ext = conn.execute(
            text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one_or_none()
        assert ext == "vector"

    tables = set(inspect(pg_engine).get_table_names())
    assert set(EXPECTED_TABLES).issubset(tables)


@REQUIRES_TEST_POSTGRES
def test_pg_candidate_creation_and_unique_email(pg_session: Session) -> None:
    """Verify Candidate persistence and unique email constraint on PostgreSQL."""
    email = f"candidate-{uuid.uuid4().hex}@example.com"
    candidate = Candidate(full_name="Grace Hopper", email=email)
    pg_session.add(candidate)
    pg_session.flush()

    assert candidate.id is not None
    assert candidate.created_at is not None
    assert candidate.updated_at is not None

    duplicate = Candidate(full_name="Duplicate User", email=email)
    pg_session.add(duplicate)
    with pytest.raises(IntegrityError):
        pg_session.flush()


@REQUIRES_TEST_POSTGRES
def test_pg_resume_creation_and_relationship(pg_session: Session) -> None:
    """Verify Resume persistence, JSON skills, nullable Vector(384), and FK relationship."""
    email = f"resume-{uuid.uuid4().hex}@example.com"
    candidate = Candidate(full_name="Alan Turing", email=email)
    resume = Resume(
        candidate=candidate,
        filename="alan_resume.pdf",
        extracted_text=None,
        skills=["Python", "Algorithms"],
        embedding=[0.0] * 384,
    )
    pg_session.add(candidate)
    pg_session.flush()
    pg_session.refresh(candidate)

    assert resume.id is not None
    assert resume.candidate_id == candidate.id
    assert len(candidate.resumes) == 1
    assert candidate.resumes[0].filename == "alan_resume.pdf"
    assert len(candidate.resumes[0].embedding) == 384


@REQUIRES_TEST_POSTGRES
def test_pg_job_creation(pg_session: Session) -> None:
    """Verify Job persistence with JSON required_skills and Vector(384) on PostgreSQL."""
    job = Job(
        title="AI Backend Engineer",
        company_name="Example Labs",
        location="Remote",
        description="Develop job matching APIs.",
        required_skills=["Python", "FastAPI", "pgvector"],
        experience_level="Senior",
        job_type="Full-time",
        source_url=f"https://example.com/jobs/{uuid.uuid4().hex}",
        embedding=[0.0] * 384,
    )
    pg_session.add(job)
    pg_session.flush()

    assert job.id is not None
    assert job.created_at is not None
    assert job.required_skills == ["Python", "FastAPI", "pgvector"]
    assert len(job.embedding) == 384
