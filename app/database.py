"""SQLAlchemy 2.x database engine, session factory, dependencies, and health checks.

Table creation and extension setup are intentionally kept separate in `app.init_db`
so importing this module or serving API requests never mutates database schema.
"""

import logging
from collections.abc import Generator
from typing import Any, Optional

from fastapi import HTTPException, status
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, OperationalError, SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import mask_database_url, settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Declarative base class for all SQLAlchemy ORM models."""


def build_engine(database_url: str, *, echo: Optional[bool] = None) -> Optional[Engine]:
    """Create a SQLAlchemy engine for the provided URL, or return None if invalid/unset."""
    if not database_url:
        logger.warning(
            "DATABASE_URL is not configured. Database engine was not initialized."
        )
        return None

    try:
        parsed_url = make_url(database_url)
    except (ArgumentError, ValueError):
        logger.error("Failed to parse DATABASE_URL. Check your environment configuration.")
        return None

    engine_kwargs: dict[str, Any] = {
        "pool_pre_ping": True,
        "echo": settings.DB_ECHO if echo is None else echo,
    }

    if not parsed_url.drivername.startswith("sqlite"):
        engine_kwargs.update(
            {
                "pool_size": settings.DB_POOL_SIZE,
                "max_overflow": settings.DB_MAX_OVERFLOW,
                "pool_timeout": settings.DB_POOL_TIMEOUT,
            }
        )

    try:
        created_engine = create_engine(database_url, **engine_kwargs)
        logger.info(
            "Initialized SQLAlchemy engine for %s",
            mask_database_url(database_url),
        )
        return created_engine
    except (SQLAlchemyError, ValueError, ModuleNotFoundError) as exc:
        logger.error(
            "Failed to initialize database engine (%s).",
            type(exc).__name__,
        )
        return None


engine: Optional[Engine] = build_engine(settings.DATABASE_URL)

SessionLocal: Optional[sessionmaker[Session]] = (
    sessionmaker(autocommit=False, autoflush=False, bind=engine)
    if engine is not None
    else None
)


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session for FastAPI endpoints with safe error handling."""
    if SessionLocal is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is not configured. Set DATABASE_URL in your environment.",
        )

    db = SessionLocal()
    try:
        yield db
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database session error encountered; transaction rolled back.")
        raise
    finally:
        db.close()


def check_database_connection(target_engine: Optional[Engine] = None) -> bool:
    """Verify live database connectivity without modifying schema or data."""
    active_engine = engine if target_engine is None else target_engine
    if active_engine is None:
        return False

    try:
        with active_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as exc:
        logger.error("Database connectivity check failed (%s).", type(exc).__name__)
        return False


def check_pgvector_extension(
    target_engine: Optional[Engine] = None,
) -> dict[str, Any]:
    """Inspect whether pgvector is installed on PostgreSQL and enabled in this database.

    Does not install or create the extension.
    """
    active_engine = engine if target_engine is None else target_engine
    if active_engine is None:
        return {
            "installed_on_server": False,
            "enabled_in_database": False,
            "version": None,
            "status": "unavailable",
        }

    with active_engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT default_version, installed_version "
                "FROM pg_available_extensions "
                "WHERE name = 'vector'"
            )
        ).fetchone()

        if row is not None:
            default_version, installed_version = row[0], row[1]
            if installed_version is not None:
                return {
                    "installed_on_server": True,
                    "enabled_in_database": True,
                    "version": installed_version,
                    "status": "available",
                }
            return {
                "installed_on_server": True,
                "enabled_in_database": False,
                "version": default_version,
                "status": "not_enabled",
            }

        ext_row = connection.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).fetchone()
        if ext_row is not None:
            return {
                "installed_on_server": True,
                "enabled_in_database": True,
                "version": ext_row[0],
                "status": "available",
            }

        return {
            "installed_on_server": False,
            "enabled_in_database": False,
            "version": None,
            "status": "unavailable",
        }


def get_database_health(
    target_engine: Optional[Engine] = None,
) -> dict[str, Any]:
    """Perform a live PostgreSQL connectivity and pgvector extension health check.

    Never exposes raw credentials or connection strings in the returned payload.
    """
    active_engine = engine if target_engine is None else target_engine
    if active_engine is None:
        return {
            "connected": False,
            "status": "disconnected",
            "database": "PostgreSQL",
            "pgvector": "unknown",
            "error": "Database is not configured. Set DATABASE_URL in your environment.",
        }

    try:
        with active_engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        dialect_name = active_engine.dialect.name
        if dialect_name != "postgresql":
            return {
                "connected": True,
                "status": "connected",
                "database": dialect_name,
                "pgvector": "unsupported",
                "detail": "pgvector requires PostgreSQL.",
            }

        pgvector_info = check_pgvector_extension(active_engine)
        payload: dict[str, Any] = {
            "connected": True,
            "status": "connected",
            "database": "PostgreSQL",
            "pgvector": pgvector_info["status"],
        }
        if pgvector_info["status"] == "not_enabled":
            payload["detail"] = (
                "pgvector is installed on the PostgreSQL server but not enabled in this database. "
                "Run: CREATE EXTENSION IF NOT EXISTS vector;"
            )
        elif pgvector_info["status"] == "unavailable":
            payload["detail"] = (
                "pgvector extension is not installed on the PostgreSQL server. "
                "Install the pgvector PostgreSQL extension (not just the Python package)."
            )
        return payload
    except OperationalError as exc:
        logger.error("PostgreSQL connection failed (%s).", type(exc).__name__)
        return {
            "connected": False,
            "status": "disconnected",
            "database": "PostgreSQL",
            "pgvector": "unknown",
            "error": (
                "Could not connect to PostgreSQL. Verify the server is running and "
                "DATABASE_URL credentials, host, port, and database name are correct."
            ),
        }
    except SQLAlchemyError as exc:
        logger.error("PostgreSQL health check failed (%s).", type(exc).__name__)
        return {
            "connected": False,
            "status": "error",
            "database": "PostgreSQL",
            "pgvector": "unknown",
            "error": "Database health check failed due to an unexpected database error.",
        }
