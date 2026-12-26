"""Phase 4 tests for dataset integrity, job ingestion, search, filtering, and API endpoints.

All database tests use TEST_DATABASE_URL (an isolated PostgreSQL test database) and
are explicitly skipped if TEST_DATABASE_URL is not configured. Every database test runs
inside a rolled-back transaction/savepoint so no test data leaks across runs and the
main database is never modified.
"""

from __future__ import annotations

import csv
import json
import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.init_db import init_database
from app.main import app
from app.models import Job
from app.services.job_ingestion import REQUIRED_CSV_COLUMNS

DATASET_PATH = Path("data/jobs_synthetic.csv")
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()
REQUIRES_TEST_POSTGRES = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason=(
        "TEST_DATABASE_URL is not configured. Set TEST_DATABASE_URL to an isolated "
        "PostgreSQL test database to run Phase 4 database tests."
    ),
)


def _sample_job(**overrides):
    """Build a valid unique job payload dict."""
    uid = uuid.uuid4().hex[:8]
    data = {
        "title": f"Backend Engineer {uid}",
        "company_name": "Northstar Analytics",
        "location": "Bengaluru, India",
        "description": "Build scalable FastAPI and PostgreSQL services.",
        "required_skills": ["Python", "FastAPI", "PostgreSQL"],
        "experience_level": "Mid",
        "job_type": "Full-time",
        "source_url": f"https://synthetic.example.com/jobs/test-{uid}",
    }
    data.update(overrides)
    return data


@pytest.fixture(scope="module")
def pg_engine():
    """Connect to the isolated PostgreSQL test database."""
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
    """Run each test in an outer transaction with nested savepoints, always rolled back."""
    connection = pg_engine.connect()
    transaction = connection.begin()
    session_factory = sessionmaker(bind=connection, expire_on_commit=False)
    session: Session = session_factory()
    session.begin_nested()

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
    """FastAPI TestClient wired to the isolated rolled-back test session."""

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app), db_session
    finally:
        app.dependency_overrides.pop(get_db, None)


# ---------------------------------------------------------------------------
# 1. Dataset verification (runs always, no DB required)
# ---------------------------------------------------------------------------


def test_synthetic_dataset_integrity() -> None:
    """Verify dataset has >= 500 distinct valid rows with synthetic markers."""
    assert DATASET_PATH.exists(), f"Missing dataset file: {DATASET_PATH}"

    with DATASET_PATH.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames is not None
        assert set(REQUIRED_CSV_COLUMNS).issubset(set(reader.fieldnames))
        rows = list(reader)

    assert len(rows) >= 500

    seen_urls: set[str] = set()
    seen_combos: set[tuple[str, str, str]] = set()
    for idx, row in enumerate(rows, start=1):
        for col in REQUIRED_CSV_COLUMNS:
            assert row[col].strip(), f"Row {idx} has empty column {col}"

        skills = json.loads(row["required_skills"])
        assert isinstance(skills, list) and len(skills) > 0

        url = row["source_url"].strip().lower()
        combo = (
            row["title"].strip().lower(),
            row["company_name"].strip().lower(),
            row["location"].strip().lower(),
        )
        assert "synthetic.example.com" in url, f"Row {idx} lacks synthetic marker URL"
        assert "[SYNTHETIC DATASET]" in row["description"]
        assert url not in seen_urls, f"Duplicate URL at row {idx}"
        assert combo not in seen_combos, f"Duplicate (title, company, location) at row {idx}"
        seen_urls.add(url)
        seen_combos.add(combo)


# ---------------------------------------------------------------------------
# 2. Validation error tests (no DB writes required)
# ---------------------------------------------------------------------------


def test_create_job_validation_errors() -> None:
    """Verify invalid payloads return 422 validation errors."""
    client = TestClient(app)
    bad = _sample_job(title="   ", source_url="ftp://not-http.example.com/1")
    response = client.post("/api/v1/jobs", json=bad)
    assert response.status_code == 422


def test_ingest_csv_rejects_non_csv_extension() -> None:
    """Verify non-CSV uploads are rejected with 400."""
    client = TestClient(app)
    response = client.post(
        "/api/v1/jobs/ingest-csv",
        files={"file": ("jobs.txt", b"title,company_name", "text/plain")},
    )
    assert response.status_code == 400
    assert "CSV" in response.json()["detail"]


def test_ingest_csv_rejects_empty_file() -> None:
    """Verify empty CSV uploads are rejected with 400."""
    client = TestClient(app)
    response = client.post(
        "/api/v1/jobs/ingest-csv",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert response.status_code == 400


def test_ingest_csv_rejects_missing_required_columns() -> None:
    """Verify CSV missing required columns returns 400 naming missing columns."""
    client = TestClient(app)
    csv_bytes = b"title,company_name\nEngineer,Acme\n"
    response = client.post(
        "/api/v1/jobs/ingest-csv",
        files={"file": ("missing_cols.csv", csv_bytes, "text/csv")},
    )
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "location" in detail
    assert "description" in detail
    assert "source_url" in detail


def test_ingest_csv_rejects_invalid_utf8() -> None:
    """Verify non-UTF-8 binary content renamed to .csv is rejected with 400."""
    client = TestClient(app)
    response = client.post(
        "/api/v1/jobs/ingest-csv",
        files={"file": ("binary.csv", b"\xff\xfe\x00\x01\x02", "text/csv")},
    )
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# 3. Database & API integration tests (isolated TEST_DATABASE_URL)
# ---------------------------------------------------------------------------


@REQUIRES_TEST_POSTGRES
def test_single_job_insert_duplicate_and_retrieve(client_with_db) -> None:
    """Verify single job insert (201), duplicate rejection (409), get by ID (200), and 404."""
    client, db_session = client_with_db
    payload = _sample_job()

    r1 = client.post("/api/v1/jobs", json=payload)
    assert r1.status_code == 201
    created = r1.json()
    assert created["title"] == payload["title"]
    assert created["required_skills"] == payload["required_skills"]
    assert "embedding" not in created

    # DB persistence check
    stored = db_session.get(Job, created["id"])
    assert stored is not None
    assert stored.embedding is None

    # Duplicate by same URL
    r_dup_url = client.post(
        "/api/v1/jobs",
        json=_sample_job(source_url=payload["source_url"]),
    )
    assert r_dup_url.status_code == 409

    # Duplicate by same (title, company, location) case-insensitive
    r_dup_combo = client.post(
        "/api/v1/jobs",
        json=_sample_job(
            title=payload["title"].upper(),
            company_name=payload["company_name"].lower(),
            location=payload["location"].upper(),
        ),
    )
    assert r_dup_combo.status_code == 409

    # Retrieve by ID
    r_get = client.get(f"/api/v1/jobs/{created['id']}")
    assert r_get.status_code == 200
    assert r_get.json()["id"] == created["id"]

    # Non-existent ID
    r_404 = client.get("/api/v1/jobs/99999999")
    assert r_404.status_code == 404


@REQUIRES_TEST_POSTGRES
def test_batch_job_insert_and_dedup(client_with_db) -> None:
    """Verify batch insertion inserts distinct records and skips duplicates."""
    client, db_session = client_with_db
    j1 = _sample_job()
    j2 = _sample_job()
    j1_dup = dict(j1)  # in-batch duplicate

    res = client.post("/api/v1/jobs/batch", json={"jobs": [j1, j2, j1_dup]})
    assert res.status_code == 201
    summary = res.json()
    assert summary["total_records"] == 3
    assert summary["inserted"] == 2
    assert summary["duplicates_skipped"] == 1
    assert summary["invalid_records"] == 0

    # Re-posting the same batch skips all as DB duplicates
    res2 = client.post("/api/v1/jobs/batch", json={"jobs": [j1, j2]})
    assert res2.status_code == 201
    assert res2.json()["inserted"] == 0
    assert res2.json()["duplicates_skipped"] == 2

    count = db_session.execute(
        select(func.count(Job.id)).where(
            Job.source_url.in_([j1["source_url"], j2["source_url"]])
        )
    ).scalar_one()
    assert count == 2


@REQUIRES_TEST_POSTGRES
def test_csv_ingest_handles_malformed_and_duplicate_rows(client_with_db) -> None:
    """Verify CSV ingestion accepts valid rows, skips duplicates, and reports malformed rows."""
    client, _ = client_with_db
    header = ",".join(REQUIRED_CSV_COLUMNS)
    uid = uuid.uuid4().hex[:8]
    csv_text = "\n".join(
        [
            header,
            f'Data Engineer {uid},Alpha Labs,Remote,"ETL with Python and SQL","Python, SQL",Mid,Full-time,https://synthetic.example.com/jobs/csv-1-{uid}',
            f'Data Engineer {uid},Alpha Labs,Remote,"Duplicate row","Python",Mid,Full-time,https://synthetic.example.com/jobs/csv-2-{uid}',
            f',Missing Title Co,Remote,"No title","[bad json",Entry,Full-time,https://synthetic.example.com/jobs/csv-3-{uid}',
            f'Bad URL Job,Beta Co,London,"Bad scheme","Go",Senior,Contract,ftp://invalid.example.com/4',
        ]
    )

    res = client.post(
        "/api/v1/jobs/ingest-csv",
        files={"file": ("mixed.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert res.status_code == 200
    summary = res.json()
    assert summary["total_records"] == 4
    assert summary["inserted"] == 1
    assert summary["duplicates_skipped"] == 1
    assert summary["invalid_records"] == 2
    assert len(summary["errors"]) == 2


@REQUIRES_TEST_POSTGRES
def test_search_filter_and_pagination(client_with_db) -> None:
    """Verify search (q), company filtering, location filtering, and pagination."""
    client, _ = client_with_db
    tag = f"uniqtag{uuid.uuid4().hex[:6]}"
    jobs = [
        _sample_job(
            title=f"Python Engineer {i} {tag}",
            company_name="AcmeCloud" if i < 3 else "BetaWorks",
            location="Hyderabad, India" if i % 2 == 0 else "Berlin, Germany",
            description=f"Specialized {tag} service development with PostgreSQL.",
            experience_level="Senior" if i < 2 else "Mid",
            job_type="Full-time",
        )
        for i in range(5)
    ]
    r_batch = client.post("/api/v1/jobs/batch", json={"jobs": jobs})
    assert r_batch.status_code == 201
    assert r_batch.json()["inserted"] == 5

    # Search with q
    r_search = client.get("/api/v1/jobs", params={"q": tag, "page": 1, "page_size": 2})
    assert r_search.status_code == 200
    page1 = r_search.json()
    assert page1["total"] == 5
    assert page1["page"] == 1
    assert page1["page_size"] == 2
    assert page1["total_pages"] == 3
    assert len(page1["items"]) == 2

    # Page 3 returns remaining 1 record
    r_page3 = client.get("/api/v1/jobs", params={"q": tag, "page": 3, "page_size": 2})
    assert r_page3.status_code == 200
    assert len(r_page3.json()["items"]) == 1

    # Company filter
    r_company = client.get("/api/v1/jobs", params={"q": tag, "company": "acmecloud"})
    assert r_company.status_code == 200
    assert r_company.json()["total"] == 3

    # Location filter
    r_loc = client.get("/api/v1/jobs", params={"q": tag, "location": "hyderabad"})
    assert r_loc.status_code == 200
    assert r_loc.json()["total"] == 3

    # Combined company + location + experience_level filter
    r_combo = client.get(
        "/api/v1/jobs",
        params={
            "q": tag,
            "company": "AcmeCloud",
            "location": "Berlin",
            "experience_level": "Senior",
        },
    )
    assert r_combo.status_code == 200
    assert r_combo.json()["total"] == 1
