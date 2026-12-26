"""Unit and API tests for Phase 10 Jooble India live job search integration.

All HTTP calls to Jooble are mocked so regular pytest runs never consume API quota
or require internet access.
"""

from __future__ import annotations

import logging
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services.jooble_service import (
    clear_jooble_cache,
    normalize_indian_location,
    normalize_jooble_job,
    validate_outbound_url,
    JoobleInvalidLocationError,
)

client = TestClient(app)

SAMPLE_JOOBLE_PAYLOAD = {
    "totalCount": 42,
    "jobs": [
        {
            "id": 9001,
            "title": "<b>Python Developer</b>",
            "location": "Bengaluru, Karnataka",
            "company": "Acme India Pvt Ltd",
            "source": "example-jobs.in",
            "snippet": "<p>Build APIs with &amp; FastAPI &nbsp;and PostgreSQL.</p>",
            "salary": "₹12,00,000 - ₹18,00,000",
            "type": "Full-time",
            "updated": "2026-12-20T09:00:00Z",
            "link": "https://in.jooble.org/desc/9001?ckey=sample",
        },
        {
            "id": 9002,
            "title": "Data Analyst",
            "location": "",
            "company": "",
            "source": "",
            "snippet": "",
            "salary": "",
            "type": "",
            "updated": "",
            "link": "javascript:alert(1)",
        },
    ],
}


@pytest.fixture(autouse=True)
def reset_jooble_cache():
    """Keep cache completely isolated per test."""
    clear_jooble_cache()
    yield
    clear_jooble_cache()


def _mock_httpx_response(status_code: int, json_data=None, text: str = "") -> MagicMock:
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("Invalid JSON")
    resp.text = text
    return resp


def test_normalize_indian_location_and_reject_non_india() -> None:
    """Verify Indian cities normalize cleanly and foreign locations are rejected."""
    assert normalize_indian_location("") == "India"
    assert normalize_indian_location("Pune") == "Pune, India"
    assert normalize_indian_location("Remote India") == "Remote India"
    assert normalize_indian_location("Remote") == "Remote, India"
    assert normalize_indian_location("Lucknow") == "Lucknow, India"  # 'uk' substring safe!

    for foreign in ("London", "New York", "USA", "Singapore", "Berlin", "Dubai"):
        with pytest.raises(JoobleInvalidLocationError):
            normalize_indian_location(foreign)


def test_validate_outbound_url() -> None:
    """Verify only safe http(s) URLs without embedded credentials pass."""
    assert validate_outbound_url("https://in.jooble.org/desc/123") == "https://in.jooble.org/desc/123"
    assert validate_outbound_url("http://careers.example.in/job/1") == "http://careers.example.in/job/1"
    assert validate_outbound_url("javascript:alert(1)") is None
    assert validate_outbound_url("data:text/html,<h1>hi</h1>") is None
    assert validate_outbound_url("file:///etc/passwd") is None
    assert validate_outbound_url("https://user:pass@example.com/job") is None
    assert validate_outbound_url("") is None
    assert validate_outbound_url(None) is None


def test_normalize_jooble_job_strips_html_and_handles_missing_fields() -> None:
    """Verify HTML stripping, fallback defaults, and unsafe URL rejection."""
    job1 = normalize_jooble_job(SAMPLE_JOOBLE_PAYLOAD["jobs"][0])
    assert job1 is not None
    assert job1.id == "9001"
    assert job1.title == "Python Developer"
    assert job1.description == "Build APIs with & FastAPI and PostgreSQL."
    assert job1.company_name == "Acme India Pvt Ltd"
    assert job1.salary == "₹12,00,000 - ₹18,00,000"
    assert job1.employment_type == "Full-time"
    assert job1.apply_url == "https://in.jooble.org/desc/9001?ckey=sample"
    assert job1.source == "example-jobs.in (via Jooble India)"
    assert job1.is_external is True

    job2 = normalize_jooble_job(SAMPLE_JOOBLE_PAYLOAD["jobs"][1])
    assert job2 is not None
    assert job2.location == "India"
    assert job2.company_name is None
    assert job2.salary is None
    assert job2.employment_type is None
    assert job2.description is None
    assert job2.apply_url is None  # javascript: stripped safely
    assert job2.source == "Jooble India"


def test_live_jobs_success_caching_pagination_and_no_secret_leak(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify GET /api/v1/jobs/live returns normalized results, caches, and never leaks key."""
    secret_key = "JOOBLE_SUPER_SECRET_TEST_KEY_987654"
    monkeypatch.setattr(settings, "JOOBLE_API_KEY", secret_key)
    monkeypatch.setattr(settings, "JOOBLE_CACHE_TTL_SECONDS", 300)

    mock_resp = _mock_httpx_response(200, SAMPLE_JOOBLE_PAYLOAD)
    mock_client_instance = MagicMock()
    mock_client_instance.__enter__.return_value = mock_client_instance
    mock_client_instance.post.return_value = mock_resp

    with (
        caplog.at_level(logging.DEBUG),
        patch("app.services.jooble_service.httpx.Client", return_value=mock_client_instance),
    ):
        r1 = client.get(
            "/api/v1/jobs/live",
            params={"keyword": "Python Developer", "location": "Bengaluru", "page": 2, "limit": 10},
        )
        r2 = client.get(
            "/api/v1/jobs/live",
            params={"keyword": "Python Developer", "location": "Bengaluru", "page": 2, "limit": 10},
        )

    assert r1.status_code == 200
    assert r2.status_code == 200
    body1 = r1.json()
    body2 = r2.json()

    assert body1["cached"] is False
    assert body2["cached"] is True
    assert mock_client_instance.post.call_count == 1  # second call served from cache

    assert body1["country"] == "India"
    assert body1["location"] == "Bengaluru, India"
    assert body1["page"] == 2
    assert body1["limit"] == 10
    assert body1["total_count"] == 42
    assert body1["returned_count"] == 2
    assert body1["is_external_live_data"] is True
    assert body1["jobs"][0]["apply_url"] == "https://in.jooble.org/desc/9001?ckey=sample"
    assert body1["jobs"][1]["apply_url"] is None

    # Verify outbound payload sent to Jooble used ResultOnPage & page correctly
    call_kwargs = mock_client_instance.post.call_args.kwargs
    assert call_kwargs["json"] == {
        "keywords": "Python Developer",
        "location": "Bengaluru, India",
        "page": 2,
        "ResultOnPage": 10,
    }

    assert secret_key not in r1.text
    assert secret_key not in r2.text
    assert secret_key not in caplog.text


def test_live_jobs_missing_api_key_returns_503(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify missing JOOBLE_API_KEY returns 503 with clear error and no fake jobs."""
    monkeypatch.setattr(settings, "JOOBLE_API_KEY", "")
    resp = client.get("/api/v1/jobs/live", params={"keyword": "Python Developer"})
    assert resp.status_code == 503
    assert "JOOBLE_API_KEY" in resp.json()["detail"]


def test_live_jobs_rejects_foreign_location_and_invalid_params(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify non-Indian location returns 400 and invalid bounds return 422."""
    monkeypatch.setattr(settings, "JOOBLE_API_KEY", "dummy_key")
    resp = client.get("/api/v1/jobs/live", params={"keyword": "Developer", "location": "London"})
    assert resp.status_code == 400
    assert "India" in resp.json()["detail"]

    assert client.get("/api/v1/jobs/live", params={"keyword": ""}).status_code == 422
    assert client.get("/api/v1/jobs/live", params={"keyword": "Python", "page": 0}).status_code == 422
    assert client.get("/api/v1/jobs/live", params={"keyword": "Python", "limit": 51}).status_code == 422


def test_live_jobs_error_handling_429_500_timeout_invalid_json(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify 429, 500 (with bounded retry), timeout, and invalid JSON map safely without leaking key."""
    secret_key = "JOOBLE_ERR_SECRET_112233"
    monkeypatch.setattr(settings, "JOOBLE_API_KEY", secret_key)
    monkeypatch.setattr(settings, "JOOBLE_MAX_RETRIES", 1)

    mock_client_instance = MagicMock()
    mock_client_instance.__enter__.return_value = mock_client_instance

    with (
        caplog.at_level(logging.DEBUG),
        patch("app.services.jooble_service.httpx.Client", return_value=mock_client_instance),
        patch("app.services.jooble_service.time.sleep") as sleep_mock,
    ):
        # HTTP 429 -> no retry, return 429
        mock_client_instance.post.return_value = _mock_httpx_response(429, text=f"limit {secret_key}")
        r429 = client.get("/api/v1/jobs/live", params={"keyword": "Python"})
        assert r429.status_code == 429
        assert mock_client_instance.post.call_count == 1
        assert secret_key not in r429.text

        # HTTP 500 -> bounded retry once, return 502
        mock_client_instance.post.reset_mock()
        sleep_mock.reset_mock()
        mock_client_instance.post.return_value = _mock_httpx_response(500, text=f"err {secret_key}")
        r500 = client.get("/api/v1/jobs/live", params={"keyword": "Python"})
        assert r500.status_code == 502
        assert mock_client_instance.post.call_count == 2
        assert sleep_mock.call_count == 1
        assert secret_key not in r500.text

        # Timeout -> bounded retry once, return 504
        mock_client_instance.post.reset_mock()
        sleep_mock.reset_mock()
        mock_client_instance.post.side_effect = httpx.ReadTimeout(f"timeout https://in.jooble.org/api/{secret_key}")
        rto = client.get("/api/v1/jobs/live", params={"keyword": "Python"})
        assert rto.status_code == 504
        assert mock_client_instance.post.call_count == 2
        assert secret_key not in rto.text

        # Invalid JSON -> return 502
        mock_client_instance.post.reset_mock()
        mock_client_instance.post.side_effect = None
        mock_client_instance.post.return_value = _mock_httpx_response(200, json_data=None)
        rbad = client.get("/api/v1/jobs/live", params={"keyword": "Python"})
        assert rbad.status_code == 502
        assert secret_key not in rbad.text

    assert secret_key not in caplog.text


def test_live_jobs_openapi_route_does_not_collide_with_job_id() -> None:
    """Verify GET /api/v1/jobs/live is registered distinctly from /api/v1/jobs/{job_id}."""
    paths = app.openapi()["paths"]
    assert "/api/v1/jobs/live" in paths
    assert "get" in paths["/api/v1/jobs/live"]
    assert "/api/v1/jobs/{job_id}" in paths


def test_httpx_and_httpcore_do_not_log_jooble_secret_url(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Regression test: outbound HTTP client loggers must not emit Jooble API keys in URLs."""
    assert logging.getLogger("httpx").level >= logging.WARNING
    assert logging.getLogger("httpcore").level >= logging.WARNING

    secret_key = "JOOBLE_LOG_LEAK_CANARY_445566"
    monkeypatch.setattr(settings, "JOOBLE_API_KEY", secret_key)

    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=SAMPLE_JOOBLE_PAYLOAD)

    transport = httpx.MockTransport(_handler)
    real_client = httpx.Client

    def _client_factory(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    with (
        caplog.at_level(logging.INFO),
        patch("app.services.jooble_service.httpx.Client", side_effect=_client_factory),
    ):
        resp = client.get(
            "/api/v1/jobs/live",
            params={"keyword": "Python Developer", "location": "Pune", "page": 1, "limit": 5},
        )

    assert resp.status_code == 200
    assert secret_key not in resp.text
    assert secret_key not in caplog.text
    assert "in.jooble.org/api/" not in caplog.text
