"""Unit and API tests for Phase 11 live Indian job recommendations.

All Jooble HTTP calls, embedding model inference, and Gemini calls are mocked so
automated pytest runs never consume API quota, download weights, or modify the
production database.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
from app.models.resume import Resume
from app.schemas.ai_analysis import GeminiExplanationPayload
from app.schemas.live_job import LiveJobItem, LiveJobsResponse
from app.services.jooble_service import (
    JoobleInvalidLocationError,
    JoobleNotConfiguredError,
    JoobleProviderError,
    JoobleTimeoutError,
)
from app.services.live_job_recommendation_service import (
    assess_description_quality,
    compute_cosine_similarity_score,
)


def _unit_vec(index: int, dim: int = 384) -> list[float]:
    vec = [0.0] * dim
    vec[index] = 1.0
    return vec


def _mixed_vec(a: float, b: float, dim: int = 384) -> list[float]:
    norm = math.sqrt(a * a + b * b)
    vec = [0.0] * dim
    vec[0] = a / norm
    vec[1] = b / norm
    return vec


def _make_resume(
    *,
    resume_id: int = 10,
    extracted_text: str = "Experienced Python and FastAPI backend engineer with PostgreSQL.",
    skills=None,
    embedding=None,
) -> Resume:
    return Resume(
        id=resume_id,
        candidate_id=1,
        filename="safe-uuid.pdf",
        extracted_text=extracted_text,
        skills=(
            skills
            if skills is not None
            else {
                "technical_skills": ["Python", "FastAPI", "PostgreSQL", "SQL"],
                "programming_languages": ["Python", "SQL"],
                "frameworks": ["FastAPI"],
                "databases": ["PostgreSQL"],
                "tools": [],
                "education": ["B.Tech Computer Science - Docker University"],
                "experience": ["Built Kubernetes demos"],
                "projects": [],
            }
        ),
        embedding=embedding,
        created_at=datetime.now(timezone.utc),
    )


def _make_live_response(jobs: list[LiveJobItem], *, cached: bool = False) -> LiveJobsResponse:
    return LiveJobsResponse(
        provider="jooble_india",
        source_attribution="Live listings provided by Jooble India (in.jooble.org).",
        country="India",
        keyword="Python Developer",
        location="Bengaluru, India",
        page=1,
        limit=20,
        total_count=len(jobs),
        returned_count=len(jobs),
        cached=cached,
        is_external_live_data=True,
        jobs=jobs,
    )


def _client_with_fake_db(resume_obj: Resume | None):
    fake_db = MagicMock()
    fake_db.get.return_value = resume_obj

    def _override():
        yield fake_db

    app.dependency_overrides[get_db] = _override
    return TestClient(app), fake_db


@pytest.fixture(autouse=True)
def clear_overrides():
    yield
    app.dependency_overrides.clear()


def test_cosine_similarity_score_and_incompatibilities() -> None:
    """Verify cosine similarity matches pgvector formula, clamps [0, 100], and checks dims."""
    v0 = _unit_vec(0)
    v1 = _unit_vec(1)
    v_neg = [-x for x in v0]

    assert compute_cosine_similarity_score(v0, v0) == 100.0
    assert compute_cosine_similarity_score(v0, v1) == 0.0
    assert compute_cosine_similarity_score(v0, v_neg) == 0.0
    assert compute_cosine_similarity_score(v0, _mixed_vec(0.8, 0.6)) == 80.0
    assert compute_cosine_similarity_score([0.0] * 384, v0) == 0.0
    assert compute_cosine_similarity_score([float("nan")] + [0.0] * 383, v0) == 0.0

    with pytest.raises(Exception):
        compute_cosine_similarity_score([1.0, 0.0], [1.0, 0.0, 0.0])


def test_assess_description_quality_levels() -> None:
    """Verify honest classification of missing, short, and sufficient descriptions."""
    assert assess_description_quality(None) == "missing"
    assert assess_description_quality("   ") == "missing"
    assert assess_description_quality("Python role") == "short"
    assert (
        assess_description_quality(
            "Build scalable FastAPI backend services using PostgreSQL and Docker in Bengaluru."
        )
        == "sufficient"
    )


def test_live_recommendations_ranking_skills_ties_and_no_db_writes() -> None:
    """Verify end-to-end matching, tie-breaking, skill gaps, malformed skip, and no PII/DB writes."""
    resume = _make_resume(embedding=_unit_vec(0))
    jobs = [
        LiveJobItem(
            id="j-low",
            title="Alpha Support Engineer",
            company_name="Ops Co",
            location="Bengaluru",
            description="Provide customer support and resolve hardware tickets across regional offices.",
            apply_url="javascript:alert(1)",  # unsafe URL must be stripped
            source="hirist.com (via Jooble India)",
        ),
        LiveJobItem(
            id="j-high-b",
            title="Senior Python Backend Engineer",
            company_name="Tech Corp",
            location="Bengaluru",
            description="Develop REST APIs using Python, FastAPI, PostgreSQL, Docker, and Kubernetes.",
            apply_url="https://in.jooble.org/jdp/101",
            source="hirist.com (via Jooble India)",
        ),
        LiveJobItem(
            id="j-high-a",
            title="Backend Python Developer",
            company_name="Cloud Inc",
            location="Bengaluru",
            description="Build microservices with Python, FastAPI, SQL, and Docker in an agile team.",
            apply_url="https://in.jooble.org/jdp/102",
            source="workable.com (via Jooble India)",
        ),
        LiveJobItem(
            id="j-nodesc",
            title="Junior Analyst",
            company_name=None,
            location="Bengaluru",
            description=None,  # missing description
            apply_url="https://in.jooble.org/jdp/103",
            source="Jooble India",
        ),
        LiveJobItem(
            id="j-malformed",
            title="   ",  # blank title -> skipped safely without crashing request
            company_name="Bad Co",
            location="Bengaluru",
            description="Invalid entry",
            apply_url=None,
            source="Jooble India",
        ),
    ]

    # Match vector order to non-malformed jobs: j-low, j-high-b, j-high-a, j-nodesc
    batch_vectors = [
        _mixed_vec(0.2, 0.98),  # low (~20%)
        _mixed_vec(0.9, 0.4359),  # high ~90.00%
        _mixed_vec(0.9, 0.4359),  # identical score tie -> sorted before j-high-b by title!
        _mixed_vec(0.5, 0.866),  # moderate ~50%
    ]

    client, fake_db = _client_with_fake_db(resume)
    with (
        patch(
            "app.services.live_job_recommendation_service.search_jooble_jobs",
            return_value=_make_live_response(jobs),
        ),
        patch(
            "app.services.live_job_recommendation_service.generate_embeddings_batch",
            return_value=batch_vectors,
        ) as mock_batch,
        patch(
            "app.services.live_job_recommendation_service.is_gemini_configured",
            return_value=False,
        ),
    ):
        resp = client.get(
            "/api/v1/recommendations/live/10",
            params={"keyword": "Python Developer", "location": "Bengaluru", "page": 1, "limit": 20, "top_k": 10},
        )

    assert resp.status_code == 200
    body = resp.json()

    assert body["resume_id"] == 10
    assert body["resume_embedding_source"] == "stored"
    assert body["total_jobs_fetched"] == 5
    assert body["skipped_malformed_count"] == 1
    assert body["returned_count"] == 4
    assert body["is_external_live_data"] is True
    assert mock_batch.call_count == 1

    # No external jobs or embeddings persisted to PostgreSQL.
    fake_db.add.assert_not_called()
    fake_db.commit.assert_not_called()

    # Raw resume text MUST NOT appear in API response.
    assert resume.extracted_text not in resp.text

    # Deterministic tie-breaking: j-high-a ("Backend...") precedes j-high-b ("Senior...").
    recs = body["recommendations"]
    assert [r["job_id"] for r in recs] == ["j-high-a", "j-high-b", "j-nodesc", "j-low"]
    assert all(0.0 <= r["match_score"] <= 100.0 for r in recs)
    assert recs[0]["match_score"] == recs[1]["match_score"]
    assert recs[0]["score_type"] == "semantic_similarity"

    # Skill-gap verification (Docker/Kubernetes from education/experience MUST NOT count as matched!)
    top = recs[1]  # Senior Python Backend Engineer
    assert set(top["matching_skills"]) == {"Python", "FastAPI", "PostgreSQL"}
    assert set(top["missing_skills"]) == {"Docker", "Kubernetes"}
    assert top["skill_coverage_percentage"] == 60.0
    assert "not detected" in top["skill_gap_note"].lower()

    # Missing description & missing skills handled honestly without inventing confidence/coverage.
    nodesc = recs[2]
    assert nodesc["description_quality"] == "missing"
    assert nodesc["skill_coverage_percentage"] is None
    assert "no job description" in nodesc["match_note"].lower()

    # Unsafe javascript: URL stripped cleanly.
    low = recs[3]
    assert low["apply_url"] is None


def test_live_recommendations_in_memory_resume_embedding_when_null() -> None:
    """When resume.embedding is NULL but extracted_text exists, embed in memory without DB write."""
    resume = _make_resume(embedding=None)
    job = LiveJobItem(
        id="j1",
        title="Python Developer",
        company_name="Acme",
        location="Pune",
        description="Build FastAPI microservices and PostgreSQL databases in Pune.",
        apply_url="https://in.jooble.org/jdp/201",
        source="Jooble India",
    )

    client, fake_db = _client_with_fake_db(resume)
    with (
        patch(
            "app.services.live_job_recommendation_service.search_jooble_jobs",
            return_value=_make_live_response([job]),
        ),
        patch(
            "app.services.live_job_recommendation_service.generate_embedding",
            return_value=_unit_vec(0),
        ) as mock_single,
        patch(
            "app.services.live_job_recommendation_service.generate_embeddings_batch",
            return_value=[_mixed_vec(0.85, 0.5268)],
        ),
    ):
        resp = client.get(
            "/api/v1/recommendations/live/10",
            params={"keyword": "Python Developer", "location": "Pune"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["resume_embedding_source"] == "generated_in_memory"
    assert body["recommendations"][0]["match_score"] == 85.0
    assert mock_single.call_count == 1
    fake_db.commit.assert_not_called()


def test_live_recommendations_resume_not_found_and_provider_errors() -> None:
    """Verify 404, 400, 502, 503, 504, and 422 mappings."""
    client_missing, _ = _client_with_fake_db(None)
    assert (
        client_missing.get(
            "/api/v1/recommendations/live/999",
            params={"keyword": "Python Developer"},
        ).status_code
        == 404
    )

    resume = _make_resume(embedding=_unit_vec(0))
    client, _ = _client_with_fake_db(resume)

    for exc, expected_status in (
        (JoobleInvalidLocationError("India only"), 400),
        (JoobleNotConfiguredError("missing key"), 503),
        (JoobleTimeoutError("timed out"), 504),
        (JoobleProviderError("provider error"), 502),
    ):
        with patch(
            "app.services.live_job_recommendation_service.search_jooble_jobs",
            side_effect=exc,
        ):
            r = client.get(
                "/api/v1/recommendations/live/10",
                params={"keyword": "Python Developer"},
            )
            assert r.status_code == expected_status

    assert (
        client.get("/api/v1/recommendations/live/0", params={"keyword": "Python"}).status_code
        == 422
    )
    assert (
        client.get("/api/v1/recommendations/live/10", params={"keyword": "Python", "top_k": 99}).status_code
        == 422
    )


def test_live_recommendations_gemini_optional_and_fallback() -> None:
    """Verify Gemini explanations stay optional, never alter scores, and fall back honestly."""
    resume = _make_resume(embedding=_unit_vec(0))
    job = LiveJobItem(
        id="j-ai",
        title="Python Backend Engineer",
        company_name="FinTech India",
        location="Mumbai",
        description="Work with Python, FastAPI, PostgreSQL, and Docker.",
        apply_url="https://in.jooble.org/jdp/301",
        source="Jooble India",
    )
    fake_ai = GeminiExplanationPayload(
        match_summary="Strong alignment on Python, FastAPI, and PostgreSQL.",
        strengths=["Python", "FastAPI"],
        skill_gap_summary="Docker was not detected in the uploaded resume.",
        learning_priorities=["Learn Docker containerization"],
        readiness_recommendation="Review container deployment fundamentals before applying.",
    )

    client, _ = _client_with_fake_db(resume)

    # Case 1: requested when unconfigured -> honest fallback, score intact
    with (
        patch(
            "app.services.live_job_recommendation_service.search_jooble_jobs",
            return_value=_make_live_response([job]),
        ),
        patch(
            "app.services.live_job_recommendation_service.generate_embeddings_batch",
            return_value=[_mixed_vec(0.75, 0.6614)],
        ),
        patch(
            "app.services.live_job_recommendation_service.is_gemini_configured",
            return_value=False,
        ),
    ):
        r_unconf = client.get(
            "/api/v1/recommendations/live/10",
            params={"keyword": "Python Developer", "include_ai_explanation": "true"},
        )
    assert r_unconf.status_code == 200
    rec_u = r_unconf.json()["recommendations"][0]
    assert rec_u["match_score"] == 75.0
    assert rec_u["explanation_status"] == "unavailable_not_configured"
    assert rec_u["ai_explanation"] is None

    # Case 2: configured -> explanation attached without altering numeric score
    with (
        patch(
            "app.services.live_job_recommendation_service.search_jooble_jobs",
            return_value=_make_live_response([job]),
        ),
        patch(
            "app.services.live_job_recommendation_service.generate_embeddings_batch",
            return_value=[_mixed_vec(0.75, 0.6614)],
        ),
        patch(
            "app.services.live_job_recommendation_service.is_gemini_configured",
            return_value=True,
        ),
        patch(
            "app.services.live_job_recommendation_service.generate_job_explanation",
            return_value=(fake_ai, "available", None),
        ),
    ):
        r_ok = client.get(
            "/api/v1/recommendations/live/10",
            params={"keyword": "Python Developer", "include_ai_explanation": "true"},
        )
    assert r_ok.status_code == 200
    rec_ok = r_ok.json()["recommendations"][0]
    assert rec_ok["match_score"] == 75.0
    assert rec_ok["explanation_status"] == "available"
    assert rec_ok["ai_explanation"]["match_summary"] == fake_ai.match_summary


def test_list_resumes_endpoint_excludes_pii_text_and_vectors() -> None:
    """Verify GET /api/v1/resume returns only privacy-safe selection metadata."""
    fake_row = MagicMock()
    fake_row.id = 7
    fake_row.filename = "uuid-abc.pdf"
    fake_row.skills = {"technical_skills": ["Python", "SQL"]}
    fake_row.has_embedding = True
    fake_row.created_at = datetime.now(timezone.utc)

    fake_db = MagicMock()
    fake_db.execute.return_value.all.return_value = [fake_row]

    def _override():
        yield fake_db

    app.dependency_overrides[get_db] = _override
    client = TestClient(app)
    resp = client.get("/api/v1/resume")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert set(data[0].keys()) == {"resume_id", "filename", "skill_count", "has_embedding", "created_at"}
    assert data[0]["skill_count"] == 2
    assert data[0]["has_embedding"] is True


def test_openapi_route_does_not_collide_with_existing_recommendations() -> None:
    """Verify /api/v1/recommendations/live/{resume_id} coexists cleanly with /{resume_id}."""
    paths = app.openapi()["paths"]
    assert "/api/v1/recommendations/live/{resume_id}" in paths
    assert "get" in paths["/api/v1/recommendations/live/{resume_id}"]
    assert "/api/v1/recommendations/{resume_id}" in paths
    assert "/api/v1/recommendations" in paths


def test_live_recommendations_stops_early_on_permanent_gemini_error() -> None:
    """A permanent Gemini error (e.g. 404 model retired) must abort further calls cleanly."""
    resume = _make_resume(embedding=_unit_vec(0))
    jobs = [
        LiveJobItem(
            id=f"j-perm-{i}",
            title=f"Python Developer {i}",
            company_name="Acme",
            location="Bengaluru",
            description="Develop Python and FastAPI backend services.",
            apply_url=f"https://in.jooble.org/jdp/{400 + i}",
            source="Jooble India",
        )
        for i in range(3)
    ]

    client, _ = _client_with_fake_db(resume)
    with (
        patch(
            "app.services.live_job_recommendation_service.search_jooble_jobs",
            return_value=_make_live_response(jobs),
        ),
        patch(
            "app.services.live_job_recommendation_service.generate_embeddings_batch",
            return_value=[_mixed_vec(0.8, 0.6) for _ in range(3)],
        ),
        patch(
            "app.services.live_job_recommendation_service.is_gemini_configured",
            return_value=True,
        ),
        patch(
            "app.services.live_job_recommendation_service.generate_job_explanation",
            return_value=(None, "unavailable_permanent_error", "Gemini model unavailable (HTTP 404)."),
        ) as mock_gen,
    ):
        resp = client.get(
            "/api/v1/recommendations/live/10",
            params={"keyword": "Python Developer", "include_ai_explanation": "true"},
        )

    assert resp.status_code == 200
    assert mock_gen.call_count == 1
    recs = resp.json()["recommendations"]
    assert len(recs) == 3
    assert all(r["explanation_status"] == "unavailable_permanent_error" for r in recs)
    assert all(r["ai_explanation"] is None for r in recs)
