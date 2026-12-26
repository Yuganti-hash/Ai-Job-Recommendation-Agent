"""Controlled database initialization module.

Run explicitly via:
    python -m app.init_db

This script is intentionally separate from `app/database.py` and FastAPI startup
so tables and extensions are never created implicitly on API requests.
"""

import logging
import sys
from typing import Any, Optional

from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError

import app.models  # noqa: F401 - register all ORM models on Base.metadata
from app.database import Base, check_pgvector_extension, engine

logger = logging.getLogger(__name__)

EXPECTED_TABLES = ("candidates", "resumes", "jobs")


def enable_pgvector_extension(target_engine: Engine) -> dict[str, Any]:
    """Verify pgvector is installed on PostgreSQL and enable it in this database.

    Raises RuntimeError with installation instructions instead of silently skipping
    when the PostgreSQL pgvector extension is not installed on the server.
    """
    info = check_pgvector_extension(target_engine)
    if not info["installed_on_server"]:
        raise RuntimeError(
            "PostgreSQL pgvector extension is NOT installed on the server. "
            "Installing the Python `pgvector` package alone does not install the "
            "PostgreSQL extension. Install pgvector for your PostgreSQL version "
            "(see README.md), then re-run `python -m app.init_db`."
        )

    with target_engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))

    updated = check_pgvector_extension(target_engine)
    if not updated["enabled_in_database"]:
        raise RuntimeError(
            "Executed CREATE EXTENSION IF NOT EXISTS vector, but verification failed."
        )
    return updated


def init_database(
    target_engine: Optional[Engine] = None,
    *,
    create_extension: bool = True,
) -> dict[str, Any]:
    """Register models, enable pgvector (on PostgreSQL), create tables, and verify them."""
    active_engine = engine if target_engine is None else target_engine
    if active_engine is None:
        raise RuntimeError(
            "Database is not configured. Set a valid DATABASE_URL in .env before running init_db."
        )

    # 1. Verify connectivity first
    try:
        with active_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise RuntimeError(
            f"Unable to connect to the database ({type(exc).__name__}). "
            "Verify PostgreSQL is running and DATABASE_URL is correct."
        ) from exc

    dialect_name = active_engine.dialect.name
    pgvector_result: Optional[dict[str, Any]] = None

    # 2. Ensure pgvector extension is available and enabled on PostgreSQL
    if create_extension and dialect_name == "postgresql":
        pgvector_result = enable_pgvector_extension(active_engine)

    # 3. Create tables registered on Base.metadata
    Base.metadata.create_all(bind=active_engine)

    # 4. Verify all expected tables exist
    existing_tables = set(inspect(active_engine).get_table_names())
    missing_tables = [t for t in EXPECTED_TABLES if t not in existing_tables]
    if missing_tables:
        raise RuntimeError(
            f"Database initialization completed but expected tables are missing: {missing_tables}"
        )

    return {
        "database": dialect_name,
        "pgvector": pgvector_result["status"] if pgvector_result else "skipped",
        "pgvector_version": pgvector_result["version"] if pgvector_result else None,
        "tables_expected": list(EXPECTED_TABLES),
        "tables_verified": sorted(t for t in EXPECTED_TABLES if t in existing_tables),
    }


def main() -> int:
    """CLI entry point for controlled database initialization."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    try:
        result = init_database()
    except RuntimeError as exc:
        logger.error("%s", exc)
        return 1
    except SQLAlchemyError as exc:
        logger.error(
            "Database initialization failed (%s). Verify PostgreSQL configuration.",
            type(exc).__name__,
        )
        return 1

    logger.info("Database initialized successfully: %s", result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
