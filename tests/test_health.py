"""Unit tests for foundational API endpoints."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint() -> None:
    """Verify GET / returns service metadata."""
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["application"] == "AI Job Recommendation Agent"
    assert "message" in payload
    assert "version" in payload
    assert "environment" in payload


def test_health_endpoint() -> None:
    """Verify GET /health returns the expected health response."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "AI Job Recommendation Agent",
    }


def test_api_status_endpoint() -> None:
    """Verify GET /api/v1/status returns operational API status."""
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "operational"
    assert payload["application"] == "AI Job Recommendation Agent"
    assert "api_version" in payload
    assert "environment" in payload
    assert isinstance(payload["database_configured"], bool)


def test_not_found_error_handler() -> None:
    """Verify unknown routes return the structured JSON error response."""
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    payload = response.json()
    assert payload["error"] == "HTTP Error"
    assert payload["status_code"] == 404
    assert "detail" in payload
