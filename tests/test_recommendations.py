"""Phase 6 tests for semantic recommendations, evaluation metrics, filters, and pgvector API.

Unit tests run without PostgreSQL. Live PostgreSQL + pgvector `<=>` integration tests
are gated on TEST_DATABASE_URL (ai_job_recommendation_test) and run inside rolled-back
transactions using SQLAlchemy 2.x `join_transaction_mode="create_savepoint"` so zero
test data leaks and the main database is never modified.
"""

from __future__ import annotations

import math
import os
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.database import get_db
from app.init_db import init_database
from app.main import app
from app.models import Candidate, Job, Resume
from app.services.embedding_service import generate_embeddings_batch
from app.services.recommendation_evaluation import (
    evaluate_recommendations,
    load_relevance_labels_csv,
    mean_reciprocal_rank,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.services.recommendation_service import (
    InvalidResumeEmbeddingError,
    ResumeEmbeddingUnavailableError,
    ResumeNotFoundError,
    build_deterministic_explanation,
    cosine_distance_to_percentage,
    get_recommendations_for_resume,
    validate_resume_embedding,
)

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()
REQUIRES_TEST_POSTGRES = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason=(
        "TEST_DATABASE_URL is not configured. Set TEST_DATABASE_URL to "
        "ai_job_recommendation_test to run Phase 6 PostgreSQL/pgvector tests."
    ),
)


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
    """Provide an isolated SQLAlchemy session rolled back after every test."""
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
# 1. Unit tests: similarity math, validation, explanations, error handling
# ---------------------------------------------------------------------------


def test_cosine_distance_to_percentage_clamping_and_rounding() -> None:
    """Verify similarity = 1 - cosine_distance, clamping [0, 100], and 2-decimal rounding."""
    assert cosine_distance_to_percentage(0.0) == 100.0
    assert cosine_distance_to_percentage(0.25) == 75.0
    assert cosine_distance_to_percentage(0.123456) == 87.65
    assert cosine_distance_to_percentage(1.0) == 0.0
    assert cosine_distance_to_percentage(1.45) == 0.0  # negative similarity clamped to 0
    assert cosine_distance_to_percentage(-0.0001) == 100.0  # float overshoot clamped to 100


def test_validate_resume_embedding_cases() -> None:
    """Verify missing, wrong-dimension, and non-finite embeddings are rejected."""
    with pytest.raises(ResumeEmbeddingUnavailableError):
        validate_resume_embedding(None, 384)

    with pytest.raises(InvalidResumeEmbeddingError, match="dimensions"):
        validate_resume_embedding([0.1] * 128, 384)

    bad = [0.1] * 384
    bad[0] = float("nan")
    with pytest.raises(InvalidResumeEmbeddingError, match="non-finite"):
        validate_resume_embedding(bad, 384)

    bad_inf = [0.1] * 384
    bad_inf[3] = float("inf")
    with pytest.raises(InvalidResumeEmbeddingError, match="non-finite"):
        validate_resume_embedding(bad_inf, 384)

    valid = validate_resume_embedding([0.0] * 384, 384)
    assert len(valid) == 384


def test_deterministic_explanation_tiers() -> None:
    """Verify deterministic match explanations across similarity tiers."""
    high = build_deterministic_explanation(82.5)
    moderate = build_deterministic_explanation(55.0)
    low = build_deterministic_explanation(22.1)
    assert "High semantic similarity" in high
    assert "semantically related" in moderate
    assert "Limited semantic overlap" in low
    assert high != moderate != low


def test_service_top_k_validation_and_missing_resume_mocked() -> None:
    """Verify top_k bounds and ResumeNotFoundError without hitting PostgreSQL."""
    mock_db = MagicMock()
    with pytest.raises(ValueError, match="top_k"):
        get_recommendations_for_resume(mock_db, resume_id=1, top_k=0)
    with pytest.raises(ValueError, match="top_k"):
        get_recommendations_for_resume(mock_db, resume_id=1, top_k=51)

    mock_db.get.return_value = None
    with pytest.raises(ResumeNotFoundError):
        get_recommendations_for_resume(mock_db, resume_id=999, top_k=10)


def test_service_db_error_returns_503_without_secrets() -> None:
    """Verify SQLAlchemyError is caught by global handler with safe 503 JSON."""
    mock_db = MagicMock()
    mock_db.get.side_effect = SQLAlchemyError("internal db failure password=hidden_secret")

    def _override():
        yield mock_db

    app.dependency_overrides[get_db] = _override
    try:
        resp = TestClient(app).get("/api/v1/recommendations/1")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 503
    assert "hidden_secret" not in resp.text
    assert resp.json()["error"] == "Database Error"


# ---------------------------------------------------------------------------
# 2. Evaluation metrics unit tests (manual ground-truth fixture)
# ---------------------------------------------------------------------------


def test_evaluation_metrics_against_hand_calculated_fixture() -> None:
    """Verify Precision@K, Recall@K, RR, and MRR match independent hand calculations.

    Manual fixture (NOT derived from cosine similarity):
      Resume 1: recommended = [10, 20, 30, 40], relevant = {20, 40, 50}
        P@2 = 1/2 = 0.50,  R@2 = 1/3 ≈ 0.3333, RR = 1/2 = 0.50
        P@4 = 2/4 = 0.50,  R@4 = 2/3 ≈ 0.6667
      Resume 2: recommended = [60, 70, 80, 90], relevant = {60}
        P@2 = 1/2 = 0.50,  R@2 = 1/1 = 1.00,   RR = 1/1 = 1.00
      Resume 3: recommended = [1, 2, 3],        relevant = {99}
        P@2 = 0/2 = 0.00,  R@2 = 0/1 = 0.00,   RR = 0.00
      Macro averages (K=2):
        Precision@2 = (0.5 + 0.5 + 0.0) / 3 = 0.3333
        Recall@2    = (1/3 + 1.0 + 0.0) / 3 = 0.4444
        MRR         = (0.5 + 1.0 + 0.0) / 3 = 0.5000
    """
    recs = {
        1: [10, 20, 30, 40],
        2: [60, 70, 80, 90],
        3: [1, 2, 3],
    }
    relevant = {
        1: {20, 40, 50},
        2: {60},
        3: {99},
    }

    assert precision_at_k(recs[1], relevant[1], 2) == pytest.approx(0.5)
    assert recall_at_k(recs[1], relevant[1], 2) == pytest.approx(1 / 3)
    assert precision_at_k(recs[1], relevant[1], 4) == pytest.approx(0.5)
    assert recall_at_k(recs[1], relevant[1], 4) == pytest.approx(2 / 3)
    assert reciprocal_rank(recs[1], relevant[1]) == pytest.approx(0.5)
    assert reciprocal_rank(recs[2], relevant[2]) == pytest.approx(1.0)
    assert reciprocal_rank(recs[3], relevant[3]) == pytest.approx(0.0)
    assert mean_reciprocal_rank(recs, relevant) == pytest.approx(0.5)

    summary = evaluate_recommendations(recs, relevant, k=2)
    assert summary["resumes_evaluated"] == 3
    assert summary["k"] == 2
    assert summary["precision_at_k"] == 0.3333
    assert summary["recall_at_k"] == 0.4444
    assert summary["mrr"] == 0.5


def test_evaluation_edge_cases_and_csv_loading(tmp_path: Path) -> None:
    """Verify empty sets, missing resume IDs, CSV loading, duplicate labels, and bad CSV."""
    assert precision_at_k([], {1, 2}, 5) == 0.0
    assert recall_at_k([1, 2], set(), 5) == 0.0
    assert evaluate_recommendations({}, {}, k=5)["resumes_evaluated"] == 0
    # Resume 99 missing from recs -> contributes 0.0
    assert evaluate_recommendations({}, {99: {1, 2}}, k=2)["mrr"] == 0.0

    with pytest.raises(ValueError):
        precision_at_k([1], {1}, 0)

    csv_file = tmp_path / "labels.csv"
    csv_file.write_text(
        "resume_id,job_id,relevance_label\n"
        "1,10,1\n"
        "1,10,1\n"  # duplicate relevant row handled via set
        "1,11,0\n"
        "2,20,1\n",
        encoding="utf-8",
    )
    loaded = load_relevance_labels_csv(csv_file)
    assert loaded == {1: {10}, 2: {20}}

    bad_cols = tmp_path / "bad_cols.csv"
    bad_cols.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="columns"):
        load_relevance_labels_csv(bad_cols)

    bad_label = tmp_path / "bad_label.csv"
    bad_label.write_text("resume_id,job_id,relevance_label\n1,10,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="0 or 1"):
        load_relevance_labels_csv(bad_label)


def test_evaluation_template_csv_is_valid_format() -> None:
    """Verify the shipped template CSV parses cleanly."""
    template_path = Path("data/recommendation_evaluation_template.csv")
    assert template_path.exists()
    loaded = load_relevance_labels_csv(template_path)
    assert len(loaded) >= 1


# ---------------------------------------------------------------------------
# 3. Live PostgreSQL + pgvector `<=>` integration & API tests
# ---------------------------------------------------------------------------


def _make_job(
    title: str,
    description: str,
    embedding,
    *,
    company_name: str = "Northstar Tech",
    location: str = "Bengaluru, India",
    experience_level: str = "Mid",
    job_type: str = "Full-time",
    skills: list[str] | None = None,
) -> Job:
    uid = uuid.uuid4().hex[:8]
    return Job(
        title=title,
        company_name=company_name,
        location=location,
        description=description,
        required_skills=skills or ["Python"],
        experience_level=experience_level,
        job_type=job_type,
        source_url=f"https://synthetic.example.com/jobs/rec-{uid}",
        embedding=embedding,
    )


@REQUIRES_TEST_POSTGRES
def test_live_pgvector_semantic_ranking_filters_and_api(client_with_db) -> None:
    """Verify real all-MiniLM-L6-v2 embeddings ranked via PostgreSQL `<=>` operator."""
    client, db_session = client_with_db
    private_marker = f"PRIVATE_RESUME_TOKEN_{uuid.uuid4().hex}"

    resume_text = (
        f"{private_marker} Senior Python Backend Engineer with 6 years of experience "
        "building FastAPI REST microservices, PostgreSQL databases, pgvector embeddings, "
        "SQLAlchemy ORM, Docker containers, and CI/CD pipelines."
    )
    job_texts = [
        # Strongly relevant
        "Python Backend Engineer building FastAPI APIs, PostgreSQL, SQLAlchemy, pgvector, and Docker microservices.",
        # Moderately relevant
        "Data Engineer working with Python ETL pipelines, SQL analytics, Airflow, and cloud data warehouses.",
        # Clearly unrelated
        "Hospitality Pastry Chef preparing French desserts, wedding cakes, sourdough bread, and kitchen inventory.",
    ]

    vectors = generate_embeddings_batch([resume_text] + job_texts, batch_size=8)
    resume_vec, strong_vec, moderate_vec, unrelated_vec = vectors

    cand = Candidate(
        full_name="Synthetic Rec User",
        email=f"rec-test-{uuid.uuid4().hex}@example.com",
    )
    r_valid = Resume(
        candidate=cand,
        filename="rec_valid.pdf",
        extracted_text=resume_text,
        skills={"programming_languages": ["Python"]},
        embedding=resume_vec,
    )
    r_no_emb = Resume(
        candidate=cand,
        filename="rec_no_emb.pdf",
        extracted_text="Some text without embedding.",
        skills={},
        embedding=None,
    )
    j_strong = _make_job(
        "Senior Python FastAPI Engineer",
        job_texts[0],
        strong_vec,
        company_name="Apex Cloud Systems",
        location="Bengaluru, India",
        experience_level="Senior",
        job_type="Remote",
        skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
    )
    j_moderate = _make_job(
        "Data Engineer",
        job_texts[1],
        moderate_vec,
        company_name="Crestline Analytics",
        location="Hyderabad, India",
        experience_level="Mid",
        job_type="Hybrid",
        skills=["Python", "SQL", "Airflow"],
    )
    j_unrelated = _make_job(
        "Executive Pastry Chef",
        job_texts[2],
        unrelated_vec,
        company_name="Golden Oven Bakery",
        location="Mumbai, India",
        experience_level="Senior",
        job_type="Full-time",
        skills=["Baking", "Pastry"],
    )
    j_null = _make_job(
        "Unembedded Python Job",
        "Must be excluded because embedding is NULL.",
        None,
    )
    db_session.add_all([cand, j_strong, j_moderate, j_unrelated, j_null])
    db_session.commit()

    # POST endpoint: semantic ranking
    r_post = client.post(
        "/api/v1/recommendations",
        json={"resume_id": r_valid.id, "top_k": 10},
    )
    assert r_post.status_code == 200
    body = r_post.json()
    assert body["resume_id"] == r_valid.id
    assert body["requested_top_k"] == 10
    assert body["total_recommendations"] == 3  # j_null excluded!
    assert private_marker not in r_post.text
    assert "embedding" not in r_post.text.lower() or "score_note" in body

    titles = [item["title"] for item in body["recommendations"]]
    scores = [item["similarity_score"] for item in body["recommendations"]]
    assert titles == [
        "Senior Python FastAPI Engineer",
        "Data Engineer",
        "Executive Pastry Chef",
    ]
    assert scores[0] > scores[1] > scores[2]
    assert all(round(s, 2) == s for s in scores)
    assert all(0.0 <= s <= 100.0 for s in scores)
    assert j_null.id not in [item["job_id"] for item in body["recommendations"]]

    # Verify PostgreSQL `<=>` distance ordering matches API scores directly
    pg_rows = db_session.execute(
        text(
            "SELECT id, 1 - (embedding <=> CAST(:qvec AS vector)) AS sim "
            "FROM jobs WHERE id = ANY(:ids) ORDER BY (embedding <=> CAST(:qvec AS vector)) ASC, id ASC"
        ),
        {
            "qvec": "[" + ",".join(f"{x:.8f}" for x in resume_vec) + "]",
            "ids": [j_strong.id, j_moderate.id, j_unrelated.id],
        },
    ).all()
    assert [r[0] for r in pg_rows] == [item["job_id"] for item in body["recommendations"]]

    # GET endpoint: top_k limiting
    r_get = client.get(f"/api/v1/recommendations/{r_valid.id}", params={"top_k": 2})
    assert r_get.status_code == 200
    assert r_get.json()["total_recommendations"] == 2
    assert r_get.json()["recommendations"][0]["job_id"] == j_strong.id

    # Individual filters (case-insensitive)
    assert client.get(
        f"/api/v1/recommendations/{r_valid.id}", params={"location": "bengaluru"}
    ).json()["recommendations"][0]["job_id"] == j_strong.id
    assert client.get(
        f"/api/v1/recommendations/{r_valid.id}", params={"company_name": "crestline"}
    ).json()["recommendations"][0]["job_id"] == j_moderate.id
    assert client.get(
        f"/api/v1/recommendations/{r_valid.id}", params={"experience_level": "mid"}
    ).json()["recommendations"][0]["job_id"] == j_moderate.id
    assert client.get(
        f"/api/v1/recommendations/{r_valid.id}", params={"job_type": "remote"}
    ).json()["recommendations"][0]["job_id"] == j_strong.id

    # Multiple filters combined + whitespace-only filter normalized to None
    r_combo = client.post(
        "/api/v1/recommendations",
        json={
            "resume_id": r_valid.id,
            "top_k": 10,
            "location": "hyderabad",
            "experience_level": "MID",
            "job_type": "hybrid",
            "company_name": "   ",
        },
    )
    assert r_combo.status_code == 200
    combo_data = r_combo.json()
    assert combo_data["total_recommendations"] == 1
    assert combo_data["recommendations"][0]["job_id"] == j_moderate.id
    assert combo_data["applied_filters"]["company_name"] is None

    # No matching jobs -> 200 with empty list
    r_empty = client.get(
        f"/api/v1/recommendations/{r_valid.id}",
        params={"location": "NonexistentAtlantisCity"},
    )
    assert r_empty.status_code == 200
    assert r_empty.json()["recommendations"] == []
    assert r_empty.json()["total_recommendations"] == 0

    # 404 nonexistent resume
    assert client.get("/api/v1/recommendations/99999999").status_code == 404
    assert client.post(
        "/api/v1/recommendations", json={"resume_id": 99999999, "top_k": 10}
    ).status_code == 404

    # 400 missing resume embedding
    assert client.get(f"/api/v1/recommendations/{r_no_emb.id}").status_code == 400

    # 422 invalid top_k values
    assert client.get(f"/api/v1/recommendations/{r_valid.id}", params={"top_k": 0}).status_code == 422
    assert client.get(f"/api/v1/recommendations/{r_valid.id}", params={"top_k": 51}).status_code == 422
    assert client.post(
        "/api/v1/recommendations", json={"resume_id": r_valid.id, "top_k": 100}
    ).status_code == 422


@REQUIRES_TEST_POSTGRES
def test_deterministic_tie_breaking_for_equal_distances(db_session: Session) -> None:
    """Verify equal cosine distances are ordered deterministically by ascending Job.id."""
    vec = [0.0] * 384
    vec[0] = 1.0  # unit vector

    cand = Candidate(
        full_name="Tie Breaker",
        email=f"tie-{uuid.uuid4().hex}@example.com",
    )
    resume = Resume(
        candidate=cand,
        filename="tie.pdf",
        extracted_text="Tie break test.",
        skills={},
        embedding=vec,
    )
    j1 = _make_job("Tie Job A", "Identical vector A", vec, company_name="TieOnlyCo")
    j2 = _make_job("Tie Job B", "Identical vector B", vec, company_name="TieOnlyCo")
    j3 = _make_job("Tie Job C", "Identical vector C", vec, company_name="TieOnlyCo")
    db_session.add_all([cand, j1, j2, j3])
    db_session.commit()

    res = get_recommendations_for_resume(
        db_session,
        resume_id=resume.id,
        top_k=10,
        company_name="TieOnlyCo",
    )
    returned_ids = [item["job_id"] for item in res["recommendations"]]
    expected_ids = sorted([j1.id, j2.id, j3.id])
    assert returned_ids == expected_ids
    assert all(item["similarity_score"] == 100.0 for item in res["recommendations"])
