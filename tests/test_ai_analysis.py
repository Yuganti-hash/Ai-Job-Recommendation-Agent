"""Phase 7 tests for skill-gap analysis, mocked Gemini service, AI explanations, and API.

All Gemini tests use mocks so the regular test suite never triggers paid or external
API calls and passes cleanly even when GEMINI_API_KEY is not configured.
Database integration tests run exclusively against TEST_DATABASE_URL
(ai_job_recommendation_test) inside savepoint-rolled-back transactions.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.database import get_db
from app.init_db import init_database
from app.main import app
from app.models import Candidate, Job, Resume
from app.schemas.ai_analysis import GeminiExplanationPayload
from app.services import gemini_service as gs
from app.services.ai_explanation_service import (
    MAX_DESCRIPTION_EXCERPT_CHARS,
    analyze_recommendations_for_resume,
    build_minimized_prompt,
    generate_job_explanation,
)
from app.services.skill_gap_service import analyze_skill_gap, extract_flat_resume_skills

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()
REQUIRES_TEST_POSTGRES = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason=(
        "TEST_DATABASE_URL is not configured. Set TEST_DATABASE_URL to "
        "ai_job_recommendation_test to run Phase 7 API integration tests."
    ),
)

VALID_GEMINI_JSON = json.dumps(
    {
        "match_summary": "The job aligns with the candidate's listed Python and FastAPI skills.",
        "strengths": ["Python", "FastAPI"],
        "skill_gap_summary": "Kubernetes was not detected in the uploaded resume.",
        "learning_priorities": [
            "Review Kubernetes deployment basics",
            "Practice container orchestration labs",
        ],
        "readiness_recommendation": "Consider adding hands-on Kubernetes projects to highlight readiness.",
    }
)


class _DummyAPIError(Exception):
    """Minimal exception exposing an HTTP status code attribute like google-genai errors."""

    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


@pytest.fixture()
def isolated_gemini_client():
    """Reset the Gemini singleton client before and after tests."""
    gs.reset_gemini_client()
    try:
        yield
    finally:
        gs.reset_gemini_client()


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
# 1. Deterministic skill-gap service tests (all 12 required cases)
# ---------------------------------------------------------------------------


def test_skill_gap_exact_case_whitespace_and_duplicates() -> None:
    """Verify exact, case-insensitive, whitespace-normalized, and deduplicated matching."""
    resume_skills = {
        "programming_languages": ["Python", "  python  ", "SQL"],
        "frameworks": ["FastAPI", "fastapi"],
        "databases": ["Postgre   SQL", "PostgreSQL"],
        "tools": ["Docker", "docker"],
    }
    job_required = ["python", "FASTAPI", "  docker ", "Docker", "Kubernetes", "Redis"]

    gap = analyze_skill_gap(resume_skills, job_required)
    assert gap["matched_skills"] == ["docker", "FASTAPI", "python"]
    assert gap["missing_skills"] == ["Kubernetes", "Redis"]
    assert gap["total_required_skills"] == 5
    assert gap["skill_coverage_percentage"] == 60.0  # 3 / 5 * 100
    assert "not detected in the uploaded resume" in gap["skill_gap_note"]
    assert "does not prove" in gap["skill_gap_note"]


def test_skill_gap_ignores_education_experience_and_projects() -> None:
    """Verify non-skill sections inside Resume.skills dict are never counted as skills."""
    resume_skills = {
        "programming_languages": ["Python"],
        "education": ["B.S. Computer Science with Kubernetes course"],
        "experience": ["Built AWS and Terraform pipelines"],
        "projects": ["Used React and Redis"],
    }
    flat = extract_flat_resume_skills(resume_skills)
    assert flat == ["Python"]

    gap = analyze_skill_gap(resume_skills, ["Python", "Kubernetes", "AWS", "React"])
    assert gap["matched_skills"] == ["Python"]
    assert gap["missing_skills"] == ["AWS", "Kubernetes", "React"]
    assert gap["skill_coverage_percentage"] == 25.0


def test_skill_gap_flat_list_empty_null_and_rounding() -> None:
    """Verify flat lists, empty/null inputs, zero-required behavior, and rounding."""
    # Flat list with rounding (1/3 = 33.33%)
    gap_list = analyze_skill_gap(["Python", "Git"], ["Python", "Docker", "Kafka"])
    assert gap_list["matched_skills"] == ["Python"]
    assert gap_list["missing_skills"] == ["Docker", "Kafka"]
    assert gap_list["skill_coverage_percentage"] == 33.33

    # Empty resume skills
    gap_empty_res = analyze_skill_gap({}, ["Python", "SQL"])
    assert gap_empty_res["matched_skills"] == []
    assert gap_empty_res["missing_skills"] == ["Python", "SQL"]
    assert gap_empty_res["skill_coverage_percentage"] == 0.0

    # Empty required skills
    gap_empty_req = analyze_skill_gap(["Python"], [])
    assert gap_empty_req["total_required_skills"] == 0
    assert gap_empty_req["skill_coverage_percentage"] == 0.0
    assert "cannot be computed" in gap_empty_req["skill_gap_note"]

    # Null/None inputs
    gap_null = analyze_skill_gap(None, None)
    assert gap_null["candidate_skills"] == []
    assert gap_null["required_skills"] == []
    assert gap_null["skill_coverage_percentage"] == 0.0

    # All matched
    gap_full = analyze_skill_gap(["Python", "FastAPI"], ["python", "fastapi"])
    assert gap_full["missing_skills"] == []
    assert gap_full["skill_coverage_percentage"] == 100.0


# ---------------------------------------------------------------------------
# 2. Gemini service unit tests (mocked SDK, no external network calls)
# ---------------------------------------------------------------------------


def test_gemini_missing_api_key_raises_not_configured(
    isolated_gemini_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify missing or blank API key raises GeminiNotConfiguredError cleanly."""
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    assert gs.is_gemini_configured() is False
    with pytest.raises(gs.GeminiNotConfiguredError):
        gs.get_gemini_client()


def test_gemini_lazy_singleton_and_key_change_recreation(
    isolated_gemini_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify lazy init, singleton reuse, millisecond timeout, and recreation on key change."""
    c1_mock = MagicMock()
    c2_mock = MagicMock()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake_key_one_do_not_log")
    monkeypatch.setattr(settings, "GEMINI_TIMEOUT_SECONDS", 12.5)

    with patch("google.genai.Client", side_effect=[c1_mock, c2_mock]) as ctor:
        got1 = gs.get_gemini_client()
        got2 = gs.get_gemini_client()
        assert got1 is c1_mock and got2 is c1_mock
        assert ctor.call_count == 1
        # Verify timeout supplied in milliseconds!
        kwargs = ctor.call_args.kwargs
        assert kwargs["http_options"].timeout == 12500

        # Changing key recreates client
        monkeypatch.setattr(settings, "GEMINI_API_KEY", "fake_key_two_do_not_log")
        got3 = gs.get_gemini_client()
        assert got3 is c2_mock
        assert ctor.call_count == 2


def test_gemini_structured_json_valid_invalid_and_empty(
    isolated_gemini_client,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify valid JSON validation and rejection of empty/malformed/incomplete output."""
    secret_key = "SUPER_SECRET_TEST_GEMINI_KEY_XYZ"
    monkeypatch.setattr(settings, "GEMINI_API_KEY", secret_key)

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.text = VALID_GEMINI_JSON
    mock_client.models.generate_content.return_value = mock_resp

    with (
        caplog.at_level(logging.DEBUG),
        patch("google.genai.Client", return_value=mock_client),
    ):
        parsed = gs.generate_structured_json("prompt", GeminiExplanationPayload)
        assert isinstance(parsed, GeminiExplanationPayload)
        assert len(parsed.learning_priorities) == 2

        # Verify request timeout passed in milliseconds on GenerateContentConfig
        cfg = mock_client.models.generate_content.call_args.kwargs["config"]
        assert cfg.http_options.timeout == int(settings.GEMINI_TIMEOUT_SECONDS * 1000)

        # Empty response
        mock_resp.text = "   "
        with pytest.raises(gs.GeminiResponseError, match="empty"):
            gs.generate_structured_json("prompt", GeminiExplanationPayload)

        # Malformed JSON
        mock_resp.text = "{not valid json"
        with pytest.raises(gs.GeminiResponseError, match="malformed"):
            gs.generate_structured_json("prompt", GeminiExplanationPayload)

        # Incomplete JSON missing required fields (Pydantic validation failure)
        mock_resp.text = json.dumps({"match_summary": "Only one field"})
        with pytest.raises(gs.GeminiResponseError):
            gs.generate_structured_json("prompt", GeminiExplanationPayload)

    assert secret_key not in caplog.text


def test_gemini_retries_timeout_429_5xx_and_no_retry_on_400(
    isolated_gemini_client,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify bounded retries for transient errors and no retries for permanent errors."""
    secret_key = "ANOTHER_SECRET_KEY_ABC_999"
    monkeypatch.setattr(settings, "GEMINI_API_KEY", secret_key)
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 1)

    mock_client = MagicMock()
    with (
        caplog.at_level(logging.DEBUG),
        patch("google.genai.Client", return_value=mock_client),
        patch("app.services.gemini_service.time.sleep") as sleep_mock,
    ):
        # Timeout -> retries once then raises GeminiTimeoutError
        mock_client.models.generate_content.side_effect = TimeoutError("timed out")
        with pytest.raises(gs.GeminiTimeoutError) as exc_to:
            gs.generate_structured_json("p", GeminiExplanationPayload)
        assert mock_client.models.generate_content.call_count == 2
        assert sleep_mock.call_count == 1
        assert secret_key not in str(exc_to.value)

        # Rate limit (429) -> retries once then raises GeminiRateLimitError
        mock_client.models.generate_content.reset_mock()
        sleep_mock.reset_mock()
        mock_client.models.generate_content.side_effect = _DummyAPIError(
            f"quota exceeded key={secret_key}", 429
        )
        with pytest.raises(gs.GeminiRateLimitError) as exc_rl:
            gs.generate_structured_json("p", GeminiExplanationPayload)
        assert mock_client.models.generate_content.call_count == 2
        assert secret_key not in str(exc_rl.value)

        # Server error (503) -> retries once then raises GeminiAPIError
        mock_client.models.generate_content.reset_mock()
        mock_client.models.generate_content.side_effect = _DummyAPIError("unavailable", 503)
        with pytest.raises(gs.GeminiAPIError, match="503"):
            gs.generate_structured_json("p", GeminiExplanationPayload)
        assert mock_client.models.generate_content.call_count == 2

        # Permanent error (400) -> does NOT retry
        mock_client.models.generate_content.reset_mock()
        mock_client.models.generate_content.side_effect = _DummyAPIError(
            f"bad request key={secret_key}", 400
        )
        with pytest.raises(gs.GeminiAPIError) as exc_perm:
            gs.generate_structured_json("p", GeminiExplanationPayload)
        assert mock_client.models.generate_content.call_count == 1
        assert secret_key not in str(exc_perm.value)

        # Unexpected SDK error -> mapped safely, no retry
        mock_client.models.generate_content.reset_mock()
        mock_client.models.generate_content.side_effect = RuntimeError(
            f"sdk crash key={secret_key}"
        )
        with pytest.raises(gs.GeminiAPIError) as exc_unk:
            gs.generate_structured_json("p", GeminiExplanationPayload)
        assert mock_client.models.generate_content.call_count == 1
        assert secret_key not in str(exc_unk.value)

    assert secret_key not in caplog.text


# ---------------------------------------------------------------------------
# 3. AI explanation service & prompt minimization tests
# ---------------------------------------------------------------------------


def test_minimized_prompt_excludes_pii_and_truncates_excerpt() -> None:
    """Verify prompt builder uses only minimized structured job/skill data."""
    long_desc = "Build reliable Python APIs. " * 40
    prompt = build_minimized_prompt(
        job_title="Backend Engineer",
        company_name="Kestrel AI",
        required_skills=["Python", "FastAPI", "Kubernetes"],
        candidate_skills=["Python", "FastAPI"],
        matched_skills=["Python", "FastAPI"],
        missing_skills=["Kubernetes"],
        similarity_score=74.5,
        description_excerpt=long_desc,
    )
    assert "Backend Engineer" in prompt
    assert "Kestrel AI" in prompt
    assert "74.50" in prompt
    assert "NOT hiring probability" in prompt
    assert "Kubernetes" in prompt
    assert "..." in prompt
    # Ensure excerpt stayed bounded
    excerpt_line = [ln for ln in prompt.splitlines() if ln.startswith("Job Excerpt:")][0]
    assert len(excerpt_line) <= len("Job Excerpt: ") + MAX_DESCRIPTION_EXCERPT_CHARS


def test_generate_job_explanation_maps_errors_honestly() -> None:
    """Verify unavailable Gemini statuses return None explanation without fabrication."""
    cases = [
        (gs.GeminiNotConfiguredError("no key"), "unavailable_not_configured"),
        (gs.GeminiTimeoutError("timeout"), "unavailable_timeout"),
        (gs.GeminiRateLimitError("429"), "unavailable_rate_limited"),
        (gs.GeminiResponseError("bad json"), "unavailable_invalid_response"),
        (gs.GeminiAPIError("500"), "unavailable_error"),
    ]
    for exc, expected_status in cases:
        with patch(
            "app.services.ai_explanation_service.generate_structured_json",
            side_effect=exc,
        ):
            payload, status_str, err_msg = generate_job_explanation(
                job_title="Engineer",
                company_name="Acme",
                required_skills=["Python"],
                candidate_skills=["Python"],
                matched_skills=["Python"],
                missing_skills=[],
                similarity_score=80.0,
                description_excerpt="Short desc",
            )
            assert payload is None
            assert status_str == expected_status
            assert err_msg


# ---------------------------------------------------------------------------
# 4. API integration tests on isolated PostgreSQL test DB
# ---------------------------------------------------------------------------


def _unit_vec(index: int = 0) -> list[float]:
    v = [0.0] * 384
    v[index] = 1.0
    return v


def _make_job(title: str, req_skills: list[str], vec: list[float], **kwargs) -> Job:
    uid = uuid.uuid4().hex[:8]
    return Job(
        title=title,
        company_name=kwargs.get("company_name", "Northstar Tech"),
        location=kwargs.get("location", "Bengaluru, India"),
        description=kwargs.get("description", "Build FastAPI and PostgreSQL services."),
        required_skills=req_skills,
        experience_level=kwargs.get("experience_level", "Senior"),
        job_type=kwargs.get("job_type", "Remote"),
        source_url=f"https://synthetic.example.com/jobs/ai-{uid}",
        embedding=vec,
    )


@REQUIRES_TEST_POSTGRES
def test_ai_analysis_api_fallback_success_partial_filters_and_privacy(
    client_with_db,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify endpoint behavior across validation, fallback, success, partial, filters, and privacy."""
    client, db_session = client_with_db
    private_name = "Confidential Candidate Alice"
    private_email = f"secret-{uuid.uuid4().hex[:8]}@example.com"
    private_text = f"TOP_SECRET_RESUME_TEXT_{uuid.uuid4().hex}"
    fake_api_key = "GEMINI_FAKE_SECRET_KEY_CHECK_12345"

    cand = Candidate(full_name=private_name, email=private_email)
    r_valid = Resume(
        candidate=cand,
        filename="alice.pdf",
        extracted_text=private_text,
        skills={
            "programming_languages": ["Python", "SQL"],
            "frameworks": ["FastAPI"],
            "databases": ["PostgreSQL"],
            "education": ["Kubernetes elective course"],  # must NOT match
        },
        embedding=_unit_vec(0),
    )
    r_no_emb = Resume(
        candidate=cand,
        filename="noemb.pdf",
        extracted_text="Missing vector",
        skills={},
        embedding=None,
    )
    j1 = _make_job(
        "Senior Backend Engineer",
        ["Python", "FastAPI", "PostgreSQL", "Kubernetes"],
        _unit_vec(0),  # similarity 100.0
        company_name="Kestrel AI",
        location="Bengaluru, India",
        experience_level="Senior",
        job_type="Remote",
    )
    j2 = _make_job(
        "Data Engineer",
        ["Python", "SQL", "Airflow"],
        _unit_vec(1),  # orthogonal -> similarity 0.0
        company_name="Crestline Data",
        location="Hyderabad, India",
        experience_level="Mid",
        job_type="Hybrid",
    )
    db_session.add_all([cand, j1, j2])
    db_session.commit()

    # 404 nonexistent resume & 400 missing embedding & 422 invalid params
    assert client.post("/api/v1/recommendations/99999999/ai-analysis").status_code == 404
    assert client.post(f"/api/v1/recommendations/{r_no_emb.id}/ai-analysis").status_code == 400
    assert client.post("/api/v1/recommendations/0/ai-analysis").status_code == 422
    assert client.post(
        f"/api/v1/recommendations/{r_valid.id}/ai-analysis", json={"top_k": 0}
    ).status_code == 422
    assert client.post(
        f"/api/v1/recommendations/{r_valid.id}/ai-analysis", json={"top_k": 11}
    ).status_code == 422

    # 1) Gemini unconfigured -> skill_gap_only fallback (no fabricated AI text)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    with caplog.at_level(logging.DEBUG):
        r_fb = client.post(
            f"/api/v1/recommendations/{r_valid.id}/ai-analysis",
            json={"top_k": 5},
        )
    assert r_fb.status_code == 200
    fb = r_fb.json()
    assert fb["analysis_status"] == "skill_gap_only"
    assert fb["gemini_configured"] is False
    assert fb["total_jobs_analyzed"] == 2
    assert fb["results"][0]["job_id"] == j1.id  # preserves Phase 6 ranking
    assert fb["results"][0]["semantic_similarity_score"] == 100.0
    assert fb["results"][0]["matched_skills"] == ["FastAPI", "PostgreSQL", "Python"]
    assert fb["results"][0]["missing_skills"] == ["Kubernetes"]
    assert fb["results"][0]["skill_coverage_percentage"] == 75.0
    assert fb["results"][0]["ai_explanation"] is None
    assert fb["results"][0]["learning_priorities"] == []
    assert fb["results"][0]["explanation_status"] == "unavailable_not_configured"
    assert private_name not in r_fb.text
    assert private_email not in r_fb.text
    assert private_text not in r_fb.text
    assert private_text not in caplog.text

    # 2) Valid filters + top_k=1 + mocked Gemini success -> completed
    monkeypatch.setattr(settings, "GEMINI_API_KEY", fake_api_key)
    valid_payload = GeminiExplanationPayload.model_validate_json(VALID_GEMINI_JSON)
    captured_prompts: list[str] = []

    def _capture_gemini(*, prompt, response_schema, system_instruction):
        captured_prompts.append(prompt)
        return valid_payload

    with patch(
        "app.services.ai_explanation_service.generate_structured_json",
        side_effect=_capture_gemini,
    ):
        r_ok = client.post(
            f"/api/v1/recommendations/{r_valid.id}/ai-analysis",
            json={
                "top_k": 1,
                "location": "bengaluru",
                "company_name": "kestrel",
                "experience_level": "senior",
                "job_type": "remote",
            },
        )
    assert r_ok.status_code == 200
    ok_body = r_ok.json()
    assert ok_body["analysis_status"] == "completed"
    assert ok_body["total_jobs_analyzed"] == 1
    assert ok_body["results"][0]["explanation_status"] == "available"
    assert ok_body["results"][0]["ai_explanation"]["match_summary"]
    assert len(ok_body["results"][0]["learning_priorities"]) == 2
    assert len(captured_prompts) == 1
    assert private_name not in captured_prompts[0]
    assert private_email not in captured_prompts[0]
    assert private_text not in captured_prompts[0]
    assert fake_api_key not in r_ok.text

    # 3) Partial failure: first succeeds, second times out -> partial, zero fabrication
    with patch(
        "app.services.ai_explanation_service.generate_structured_json",
        side_effect=[valid_payload, gs.GeminiTimeoutError("timeout")],
    ):
        r_partial = client.post(
            f"/api/v1/recommendations/{r_valid.id}/ai-analysis",
            json={"top_k": 10},
        )
    assert r_partial.status_code == 200
    part = r_partial.json()
    assert part["analysis_status"] == "partial"
    assert part["results"][0]["explanation_status"] == "available"
    assert part["results"][1]["explanation_status"] == "unavailable_timeout"
    assert part["results"][1]["ai_explanation"] is None
    assert part["results"][1]["learning_priorities"] == []

    # 4) No matching jobs -> valid no_recommendations response
    r_empty = client.post(
        f"/api/v1/recommendations/{r_valid.id}/ai-analysis",
        json={"top_k": 5, "location": "NoSuchCityXYZ"},
    )
    assert r_empty.status_code == 200
    assert r_empty.json()["analysis_status"] == "no_recommendations"
    assert r_empty.json()["total_jobs_analyzed"] == 0
    assert r_empty.json()["results"] == []


@REQUIRES_TEST_POSTGRES
def test_ai_analysis_openapi_schema_registered() -> None:
    """Verify POST /api/v1/recommendations/{resume_id}/ai-analysis is in OpenAPI."""
    openapi = app.openapi()
    assert "/api/v1/recommendations/{resume_id}/ai-analysis" in openapi["paths"]
    op = openapi["paths"]["/api/v1/recommendations/{resume_id}/ai-analysis"]["post"]
    assert "200" in op["responses"]
