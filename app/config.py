"""Application configuration managed via Pydantic Settings."""

from functools import lru_cache

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

# Load variables from a local .env file if present (never overrides existing env vars).
load_dotenv()


def mask_database_url(database_url: str) -> str:
    """Return a database URL with any password redacted for safe logging."""
    if not database_url:
        return ""
    try:
        return make_url(database_url).render_as_string(hide_password=True)
    except (ArgumentError, ValueError):
        return "<invalid-database-url>"


class Settings(BaseSettings):
    """Runtime settings for the AI Job Recommendation Agent API."""

    APP_NAME: str = Field(
        default="AI Job Recommendation Agent",
        description="Display name of the FastAPI application.",
    )
    APP_ENV: str = Field(
        default="development",
        description="Deployment environment (e.g., development, staging, production).",
    )
    DEBUG: bool = Field(
        default=True,
        description="Enable debug mode and verbose diagnostics.",
    )
    API_VERSION: str = Field(
        default="0.1.0",
        description="Semantic version of the API.",
    )
    CORS_ORIGINS: str = Field(
        default=(
            "http://localhost:3000,http://127.0.0.1:3000,"
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:8080,http://127.0.0.1:8080"
        ),
        description="Comma-separated list of allowed CORS origins.",
    )

    # Database settings
    DATABASE_URL: str = Field(
        default="",
        description="SQLAlchemy PostgreSQL connection string loaded from environment.",
    )
    DB_ECHO: bool = Field(
        default=False,
        description="Enable SQLAlchemy SQL statement logging.",
    )
    DB_POOL_SIZE: int = Field(
        default=5,
        ge=1,
        description="SQLAlchemy connection pool size for PostgreSQL.",
    )
    DB_MAX_OVERFLOW: int = Field(
        default=10,
        ge=0,
        description="Maximum overflow connections above DB_POOL_SIZE.",
    )
    DB_POOL_TIMEOUT: int = Field(
        default=30,
        ge=1,
        description="Seconds to wait before timing out on acquiring a pooled connection.",
    )
    TEST_DATABASE_URL: str = Field(
        default="",
        description="Optional isolated PostgreSQL connection string for integration tests.",
    )

    # Resume upload settings
    MAX_RESUME_UPLOAD_MB: int = Field(
        default=5,
        ge=1,
        description="Maximum allowed PDF resume upload size in megabytes.",
    )
    UPLOAD_DIR: str = Field(
        default="uploads",
        description="Controlled directory for temporary resume processing files.",
    )

    # Embedding generation settings
    EMBEDDING_MODEL_NAME: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        description="Pretrained Sentence Transformers model identifier.",
    )
    EMBEDDING_DIMENSION: int = Field(
        default=384,
        ge=1,
        description="Expected output vector dimension matching pgvector columns.",
    )
    EMBEDDING_BATCH_SIZE: int = Field(
        default=32,
        ge=1,
        le=256,
        description="Default batch size for embedding generation.",
    )
    EMBEDDING_DEVICE: str = Field(
        default="cpu",
        description="Inference device selection: 'cpu', 'cuda', 'mps', or 'auto'.",
    )
    EMBEDDING_NORMALIZE: bool = Field(
        default=True,
        description="Whether to L2-normalize output embeddings for consistent vector storage.",
    )

    # Gemini AI explanation settings (Phase 7)
    GEMINI_API_KEY: str = Field(
        default="",
        description="Google Gemini API key loaded from environment (never hardcoded).",
    )
    GEMINI_MODEL_NAME: str = Field(
        default="gemini-3.1-flash-lite",
        description="Configurable Gemini model name for structured explanations.",
    )
    GEMINI_TIMEOUT_SECONDS: float = Field(
        default=15.0,
        ge=1.0,
        le=120.0,
        description="Timeout in seconds for Gemini API requests.",
    )
    GEMINI_MAX_RETRIES: int = Field(
        default=1,
        ge=0,
        le=3,
        description="Maximum bounded retries for transient Gemini API failures.",
    )

    # Jooble India live job search settings (Phase 10)
    JOOBLE_API_KEY: str = Field(
        default="",
        description="Jooble India API key loaded from environment (backend-only, never logged).",
    )
    JOOBLE_API_BASE_URL: str = Field(
        default="https://in.jooble.org/api",
        description="Base URL for the Jooble India REST API (without trailing slash or key).",
    )
    JOOBLE_TIMEOUT_SECONDS: float = Field(
        default=10.0,
        ge=1.0,
        le=60.0,
        description="Timeout in seconds for outbound Jooble API requests.",
    )
    JOOBLE_MAX_RETRIES: int = Field(
        default=1,
        ge=0,
        le=3,
        description="Maximum bounded retries for transient Jooble timeouts/5xx errors.",
    )
    JOOBLE_CACHE_TTL_SECONDS: int = Field(
        default=300,
        ge=0,
        le=3600,
        description="In-memory cache TTL in seconds for live Jooble search responses (0 disables).",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def sanitized_database_url(self) -> str:
        """Return DATABASE_URL with credentials redacted."""
        return mask_database_url(self.DATABASE_URL)

    @property
    def max_resume_upload_bytes(self) -> int:
        """Return maximum allowed PDF resume upload size in bytes."""
        return self.MAX_RESUME_UPLOAD_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings = get_settings()
