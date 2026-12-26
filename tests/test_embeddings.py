"""Phase 5 tests for embedding service, job/resume pipelines, and embeddings API.

Unit tests use lightweight deterministic fakes so they run quickly without downloading
weights repeatedly. Live PostgreSQL + genuine Sentence Transformers integration tests
are gated on TEST_DATABASE_URL (ai_job_recommendation_test) and always roll back so
no test data lingers and the main database is never modified.
"""

from __future__ import annotations

import logging
import math
import os
import uuid
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.database import get_db
from app.init_db import init_database
from app.main import app
from app.models import Candidate, Job, Resume
from app.services import embedding_service as es
from app.services.job_embedding import build_job_embedding_text, generate_job_embeddings
from app.services.resume_embedding import (
    build_resume_embedding_text,
    generate_resume_embeddings,
)

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()
REQUIRES_TEST_POSTGRES = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason=(
        "TEST_DATABASE_URL is not configured. Set TEST_DATABASE_URL to "
        "ai_job_recommendation_test to run Phase 5 PostgreSQL integration tests."
    ),
)


def _fake_unit_vectors(texts, dim: int = 384, seed_offset: int = 0) -> np.ndarray:
    """Return deterministic unit-norm float32 vectors matching expected shape."""
    if isinstance(texts, str):
        base = np.arange(dim, dtype=np.float32) + seed_offset + len(texts)
        return base / np.linalg.norm(base)
    rows = []
    for idx, item in enumerate(texts):
        base = np.arange(dim, dtype=np.float32) + seed_offset + idx + len(item)
        rows.append(base / np.linalg.norm(base))
    return np.stack(rows)


def _make_fake_model(dim: int = 384, seed_offset: int = 0) -> MagicMock:
    """Create a mock SentenceTransformer with predictable encode behavior."""
    mock_model = MagicMock()

    def _encode(texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False):
        return _fake_unit_vectors(texts, dim=dim, seed_offset=seed_offset)

    mock_model.encode.side_effect = _encode
    return mock_model


@pytest.fixture()
def isolated_model_cache():
    """Reset the singleton model cache before and after unit tests that mutate it."""
    es.reset_model_cache()
    try:
        yield
    finally:
        es.reset_model_cache()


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
    """Run each DB integration test inside an outer transaction with savepoints."""
    connection = pg_engine.connect()
    transaction = connection.begin()
    session_factory = sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    session: Session = session_factory()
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
# 1. Embedding service unit tests (mocked model for determinism & error paths)
# ---------------------------------------------------------------------------


def test_lazy_loading_and_singleton_reuse(isolated_model_cache) -> None:
    """Verify model loads lazily once and is reused across calls."""
    assert es.is_model_loaded() is False
    fake_model = _make_fake_model()

    with patch("sentence_transformers.SentenceTransformer", return_value=fake_model) as ctor:
        m1 = es.get_embedding_model()
        m2 = es.get_embedding_model()

    assert es.is_model_loaded() is True
    assert m1 is m2
    assert ctor.call_count == 1


def test_single_and_batch_embedding_with_normalization(isolated_model_cache) -> None:
    """Verify single and batch outputs return 384 finite unit-norm floats."""
    fake_model = _make_fake_model()
    with patch("sentence_transformers.SentenceTransformer", return_value=fake_model):
        vec, single_metrics = es.generate_embedding_with_metrics("Python FastAPI Engineer")
        assert len(vec) == 384
        assert all(isinstance(v, float) and math.isfinite(v) for v in vec)
        norm = math.sqrt(sum(v * v for v in vec))
        assert abs(norm - 1.0) < 1e-5
        assert single_metrics["dimension"] == 384
        assert single_metrics["normalized"] is True

        vecs, batch_metrics = es.generate_embeddings_batch_with_metrics(
            ["Backend Engineer", "Data Engineer", "ML Engineer"],
            batch_size=2,
        )
        assert len(vecs) == 3
        assert all(len(v) == 384 for v in vecs)
        assert batch_metrics["count"] == 3
        assert batch_metrics["batch_size"] == 2
        assert batch_metrics["records_per_second"] >= 0


def test_dimension_validation_rejects_wrong_size(isolated_model_cache) -> None:
    """Verify non-384 output vectors raise EmbeddingDimensionError."""
    bad_model = _make_fake_model(dim=128)
    with patch("sentence_transformers.SentenceTransformer", return_value=bad_model):
        with pytest.raises(es.EmbeddingDimensionError, match="384"):
            es.generate_embedding("Valid input text")


def test_finite_value_validation_rejects_nan_and_inf(isolated_model_cache) -> None:
    """Verify NaN or Inf values in model output raise EmbeddingDimensionError."""
    bad_vec = np.zeros(384, dtype=np.float32)
    bad_vec[10] = np.nan
    nan_model = MagicMock()
    nan_model.encode.return_value = bad_vec

    with patch("sentence_transformers.SentenceTransformer", return_value=nan_model):
        with pytest.raises(es.EmbeddingDimensionError, match="non-finite"):
            es.generate_embedding("Valid text")

    inf_vec = np.zeros(384, dtype=np.float32)
    inf_vec[5] = np.inf
    nan_model.encode.return_value = inf_vec
    with patch("sentence_transformers.SentenceTransformer", return_value=nan_model):
        with pytest.raises(es.EmbeddingDimensionError, match="non-finite"):
            es.generate_embedding("Valid text")


def test_empty_invalid_input_and_batch_size_validation(isolated_model_cache) -> None:
    """Verify empty text, non-strings, empty batches, and invalid batch_size fail cleanly."""
    for bad in ("", "   ", None, 42):
        with pytest.raises(es.EmbeddingInputError):
            es.generate_embedding(bad)  # type: ignore[arg-type]

    with pytest.raises(es.EmbeddingInputError):
        es.generate_embeddings_batch([])

    with pytest.raises(es.EmbeddingInputError):
        es.generate_embeddings_batch("not a list")  # type: ignore[arg-type]

    with pytest.raises(es.EmbeddingInputError):
        es.generate_embeddings_batch(["Valid text"], batch_size=0)


def test_model_load_failure_and_inference_failure(isolated_model_cache) -> None:
    """Verify load and inference exceptions are wrapped cleanly."""
    with patch(
        "sentence_transformers.SentenceTransformer",
        side_effect=RuntimeError("offline hub error"),
    ):
        with pytest.raises(es.EmbeddingModelLoadError):
            es.get_embedding_model()

    broken_model = MagicMock()
    broken_model.encode.side_effect = RuntimeError("inference boom")
    with patch("sentence_transformers.SentenceTransformer", return_value=broken_model):
        with pytest.raises(es.EmbeddingServiceError, match="inference failed"):
            es.generate_embedding("Valid text")
        with pytest.raises(es.EmbeddingServiceError, match="Batch embedding inference failed"):
            es.generate_embeddings_batch(["Valid text"])


def test_device_resolution_falls_back_to_cpu() -> None:
    """Verify resolve_device safely selects cpu when GPU is unavailable."""
    assert es.resolve_device("cpu") == "cpu"
    assert es.resolve_device("unknown_device") == "cpu"
    with patch("torch.cuda.is_available", return_value=False):
        assert es.resolve_device("cuda") == "cpu"
        assert es.resolve_device("auto") == "cpu"


# ---------------------------------------------------------------------------
# 2. Job & resume pipeline tests on isolated PostgreSQL test DB
# ---------------------------------------------------------------------------


def _new_job(title: str, description: str, **kwargs) -> Job:
    uid = uuid.uuid4().hex[:8]
    return Job(
        title=title,
        company_name=kwargs.get("company_name", "Synthetic Corp"),
        location=kwargs.get("location", "Remote"),
        description=description,
        required_skills=kwargs.get("required_skills", ["Python", "PostgreSQL"]),
        experience_level=kwargs.get("experience_level", "Mid"),
        job_type=kwargs.get("job_type", "Full-time"),
        source_url=f"https://synthetic.example.com/jobs/emb-{uid}",
        embedding=None,
    )


@REQUIRES_TEST_POSTGRES
def test_job_embedding_pipeline_persist_skip_force_and_unusable(
    db_session: Session,
    isolated_model_cache,
) -> None:
    """Verify job embedding persistence, skipping, force regen, unusable text skip, and stats."""
    j1 = _new_job("Backend Engineer", "Build APIs with FastAPI and PostgreSQL.")
    j2 = _new_job("Data Engineer", "Build ETL pipelines with Python and SQL.")
    j_empty = _new_job("   ", "!!!   ")  # unusable (no alnum)
    db_session.add_all([j1, j2, j_empty])
    db_session.commit()

    assert build_job_embedding_text(j_empty) == ""

    with patch(
        "sentence_transformers.SentenceTransformer",
        return_value=_make_fake_model(seed_offset=1),
    ):
        stats1 = generate_job_embeddings(db_session, batch_size=1, force=False)

    assert stats1["total_records_considered"] == 3
    assert stats1["successful_embeddings"] == 2
    assert stats1["skipped_records"] == 1
    assert stats1["failed_records"] == 0
    assert stats1["embedding_dimension"] == 384

    db_session.refresh(j1)
    db_session.refresh(j2)
    db_session.refresh(j_empty)
    assert j1.embedding is not None and len(j1.embedding) == 384
    assert j2.embedding is not None and len(j2.embedding) == 384
    assert j_empty.embedding is None

    # Verify PostgreSQL vector_dims directly
    dims = db_session.execute(
        text("SELECT vector_dims(embedding) FROM jobs WHERE id = :jid"),
        {"jid": j1.id},
    ).scalar_one()
    assert dims == 384

    original_vec = [float(x) for x in j1.embedding]

    # Re-run without force: only the unusable row still has NULL embedding
    with patch(
        "sentence_transformers.SentenceTransformer",
        return_value=_make_fake_model(seed_offset=99),
    ):
        stats2 = generate_job_embeddings(db_session, batch_size=2, force=False)
    assert stats2["successful_embeddings"] == 0
    assert stats2["skipped_records"] == 1

    # Re-run with force=True replaces existing embeddings (reset cache to swap mock output)
    es.reset_model_cache()
    with patch(
        "sentence_transformers.SentenceTransformer",
        return_value=_make_fake_model(seed_offset=500),
    ):
        stats3 = generate_job_embeddings(db_session, batch_size=2, force=True)
    assert stats3["total_records_considered"] == 3
    assert stats3["successful_embeddings"] == 2
    assert stats3["skipped_records"] == 1

    db_session.refresh(j1)
    updated_vec = [float(x) for x in j1.embedding]
    assert updated_vec != original_vec


@REQUIRES_TEST_POSTGRES
def test_job_embedding_batch_rollback_on_failure(
    db_session: Session,
    isolated_model_cache,
) -> None:
    """Verify failed DB commit rolls back cleanly and increments failed_records."""
    j1 = _new_job("Platform Engineer", "Manage Kubernetes clusters on cloud.")
    db_session.add(j1)
    db_session.commit()

    with (
        patch(
            "sentence_transformers.SentenceTransformer",
            return_value=_make_fake_model(),
        ),
        patch.object(db_session, "commit", side_effect=SQLAlchemyError("simulated db error")),
    ):
        stats = generate_job_embeddings(db_session, batch_size=1, force=False)

    assert stats["successful_embeddings"] == 0
    assert stats["failed_records"] == 1


@REQUIRES_TEST_POSTGRES
def test_resume_embedding_pipeline_and_no_pii_logging(
    db_session: Session,
    isolated_model_cache,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify resume embedding persistence, skip, force regen, and zero private-text logs."""
    secret_marker = f"PRIVATE_RESUME_CONTENT_{uuid.uuid4().hex}"
    candidate = Candidate(
        full_name="Synthetic Candidate",
        email=f"synth-emb-{uuid.uuid4().hex}@example.com",
    )
    r_valid = Resume(
        candidate=candidate,
        filename="synth_1.pdf",
        extracted_text=f"{secret_marker} Experienced Python FastAPI PostgreSQL engineer.",
        skills={"programming_languages": ["Python"]},
        embedding=None,
    )
    r_empty = Resume(
        candidate=candidate,
        filename="synth_empty.pdf",
        extracted_text="   ",
        skills={},
        embedding=None,
    )
    db_session.add(candidate)
    db_session.commit()

    assert build_resume_embedding_text(r_empty) == ""

    with (
        caplog.at_level(logging.DEBUG),
        patch(
            "sentence_transformers.SentenceTransformer",
            return_value=_make_fake_model(seed_offset=10),
        ),
    ):
        stats1 = generate_resume_embeddings(db_session, batch_size=2, force=False)

    assert stats1["total_records_considered"] == 2
    assert stats1["successful_embeddings"] == 1
    assert stats1["skipped_records"] == 1
    assert stats1["failed_records"] == 0
    assert secret_marker not in caplog.text

    db_session.refresh(r_valid)
    db_session.refresh(r_empty)
    assert r_valid.embedding is not None and len(r_valid.embedding) == 384
    assert r_empty.embedding is None

    old_vec = [float(x) for x in r_valid.embedding]

    # Force regeneration replaces embedding (reset cache to swap mock output)
    es.reset_model_cache()
    with patch(
        "sentence_transformers.SentenceTransformer",
        return_value=_make_fake_model(seed_offset=200),
    ):
        stats2 = generate_resume_embeddings(db_session, batch_size=2, force=True)
    assert stats2["successful_embeddings"] == 1
    db_session.refresh(r_valid)
    assert [float(x) for x in r_valid.embedding] != old_vec


# ---------------------------------------------------------------------------
# 3. API endpoint tests (isolated test DB)
# ---------------------------------------------------------------------------


@REQUIRES_TEST_POSTGRES
def test_embeddings_api_endpoints_and_status(
    client_with_db,
    isolated_model_cache,
) -> None:
    """Verify POST jobs, POST resumes, GET status, schemas, and no raw vectors exposed."""
    client, db_session = client_with_db
    job = _new_job("ML Engineer", "Build PyTorch NLP services.")
    cand = Candidate(
        full_name="API Synth",
        email=f"api-emb-{uuid.uuid4().hex}@example.com",
    )
    resume = Resume(
        candidate=cand,
        filename="api_synth.pdf",
        extracted_text="Python ML engineer experienced with PyTorch and Docker.",
        skills={},
        embedding=None,
    )
    db_session.add_all([job, cand])
    db_session.commit()

    # Invalid batch_size -> 422
    bad_r = client.post("/api/v1/embeddings/jobs", json={"batch_size": 0, "force": False})
    assert bad_r.status_code == 422

    # Model load failure -> 503 (run before checking successful generation on committed rows)
    with patch(
        "sentence_transformers.SentenceTransformer",
        side_effect=RuntimeError("hub down"),
    ):
        err_r = client.post("/api/v1/embeddings/jobs", json={"batch_size": 8, "force": False})
        assert err_r.status_code == 503

    # Re-add records after the 503 path's rollback inside the savepoint fixture
    job2 = _new_job("ML Engineer", "Build PyTorch NLP services.")
    cand2 = Candidate(
        full_name="API Synth",
        email=f"api-emb-{uuid.uuid4().hex}@example.com",
    )
    Resume(
        candidate=cand2,
        filename="api_synth.pdf",
        extracted_text="Python ML engineer experienced with PyTorch and Docker.",
        skills={},
        embedding=None,
    )
    db_session.add_all([job2, cand2])
    db_session.commit()

    # Valid embedding generation
    es.reset_model_cache()
    with patch(
        "sentence_transformers.SentenceTransformer",
        return_value=_make_fake_model(),
    ):
        r_jobs = client.post("/api/v1/embeddings/jobs", json={"batch_size": 32, "force": False})
        assert r_jobs.status_code == 200
        j_data = r_jobs.json()
        assert j_data["successful_embeddings"] >= 1
        assert j_data["embedding_dimension"] == 384
        assert "embedding" not in j_data and "vectors" not in j_data

        r_res = client.post("/api/v1/embeddings/resumes", json={"batch_size": 32, "force": False})
        assert r_res.status_code == 200
        res_data = r_res.json()
        assert res_data["successful_embeddings"] >= 1
        assert "embedding" not in res_data and "vectors" not in res_data

    # Status endpoint
    r_status = client.get("/api/v1/embeddings/status")
    assert r_status.status_code == 200
    status_data = r_status.json()
    assert status_data["model_name"] == settings.EMBEDDING_MODEL_NAME
    assert status_data["embedding_dimension"] == 384
    assert status_data["jobs_with_embeddings"] >= 1
    assert status_data["resumes_with_embeddings"] >= 1
    assert "embedding" not in status_data


# ---------------------------------------------------------------------------
# 4. Genuine Sentence Transformers + pgvector round-trip integration test
# ---------------------------------------------------------------------------


@REQUIRES_TEST_POSTGRES
def test_genuine_model_embedding_pgvector_roundtrip(db_session: Session) -> None:
    """Run real all-MiniLM-L6-v2 CPU inference and verify pgvector persistence."""
    job = _new_job(
        "Applied AI Backend Engineer",
        "Build FastAPI backend services backed by PostgreSQL and pgvector embeddings.",
        required_skills=["Python", "FastAPI", "PostgreSQL", "pgvector"],
    )
    db_session.add(job)
    db_session.commit()

    stats = generate_job_embeddings(db_session, batch_size=8, force=False)
    assert stats["successful_embeddings"] == 1
    assert stats["device"] == "cpu"

    db_session.refresh(job)
    vec = [float(x) for x in job.embedding]
    assert len(vec) == 384
    assert all(math.isfinite(x) for x in vec)
    norm = math.sqrt(sum(x * x for x in vec))
    assert abs(norm - 1.0) < 1e-4

    pg_dims = db_session.execute(
        text("SELECT vector_dims(embedding) FROM jobs WHERE id = :jid"),
        {"jid": job.id},
    ).scalar_one()
    assert pg_dims == 384
