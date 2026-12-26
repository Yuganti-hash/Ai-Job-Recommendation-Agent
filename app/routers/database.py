"""Database diagnostics API router."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.database import get_database_health

router = APIRouter(prefix="/api/v1/database", tags=["Database"])


@router.get("/health")
def database_health() -> JSONResponse:
    """Verify live PostgreSQL connectivity and pgvector extension availability."""
    health = get_database_health()

    if not health["connected"]:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": health["status"],
                "database": health["database"],
                "pgvector": health["pgvector"],
                "error": health["error"],
            },
        )

    payload = {
        "status": health["status"],
        "database": health["database"],
        "pgvector": health["pgvector"],
    }
    if "detail" in health:
        payload["detail"] = health["detail"]

    return JSONResponse(status_code=status.HTTP_200_OK, content=payload)
