"""FastAPI application entry point for the AI Job Recommendation Agent."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.routers.ai_analysis import router as ai_analysis_router
from app.routers.database import router as database_router
from app.routers.embeddings import router as embeddings_router
from app.routers.jobs import router as jobs_router
from app.routers.live_jobs import router as live_jobs_router
from app.routers.live_recommendations import router as live_recommendations_router
from app.routers.recommendations import router as recommendations_router
from app.routers.resume import router as resume_router

logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
# Prevent outbound HTTP clients from logging full request URLs (e.g., Jooble API key in path).
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# Allowed origins for local development and local Docker deployment
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in settings.CORS_ORIGINS.split(",")
    if origin.strip()
]

app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "Production-oriented backend API for the AI Job Recommendation Agent. "
        "Phase 1 provides the foundational FastAPI service, configuration, "
        "and PostgreSQL/SQLAlchemy database wiring."
    ),
    version=settings.API_VERSION,
    debug=settings.DEBUG,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Return a consistent JSON payload for HTTP errors."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": "HTTP Error",
            "detail": exc.detail,
            "status_code": exc.status_code,
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return a clear JSON payload for request validation failures."""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "error": "Validation Error",
            "detail": jsonable_encoder(exc.errors()),
            "status_code": status.HTTP_422_UNPROCESSABLE_CONTENT,
        },
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(
    request: Request, exc: SQLAlchemyError
) -> JSONResponse:
    """Handle unexpected database errors without exposing internal details."""
    logger.exception("Database error while handling %s %s", request.method, request.url)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "error": "Database Error",
            "detail": "A database error occurred. Please try again later.",
            "status_code": status.HTTP_503_SERVICE_UNAVAILABLE,
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Catch-all handler for unhandled exceptions."""
    logger.exception(
        "Unhandled exception while handling %s %s", request.method, request.url
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal Server Error",
            "detail": "An unexpected error occurred.",
            "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
        },
    )


app.include_router(database_router)
app.include_router(resume_router)
app.include_router(embeddings_router)
# Register live_jobs_router BEFORE jobs_router so /api/v1/jobs/live never collides with /{job_id}.
app.include_router(live_jobs_router)
app.include_router(jobs_router)
# Register live_recommendations_router BEFORE recommendations_router so /live/{resume_id}
# never collides with /{resume_id}.
app.include_router(live_recommendations_router)
app.include_router(recommendations_router)
app.include_router(ai_analysis_router)


@app.get("/", tags=["Root"])
def read_root() -> dict[str, str]:
    """Return basic service metadata."""
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "application": settings.APP_NAME,
        "version": settings.API_VERSION,
        "environment": settings.APP_ENV,
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Return application health status."""
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
    }


@app.get("/api/v1/status", tags=["Status"])
def api_status() -> dict[str, object]:
    """Return API version and runtime status metadata."""
    return {
        "status": "operational",
        "application": settings.APP_NAME,
        "api_version": settings.API_VERSION,
        "environment": settings.APP_ENV,
        "database_configured": bool(settings.DATABASE_URL),
    }
