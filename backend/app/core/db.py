"""Synchronous SQLAlchemy 2.0 engine, session factory, and DB health check."""

from collections.abc import Generator
from functools import lru_cache
from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ALEMBIC_INI = _BACKEND_DIR / "alembic.ini"


class SchemaMismatchError(RuntimeError):
    """Raised when the connected database schema does not match the expected Alembic head."""


class Base(DeclarativeBase):
    """Shared SQLAlchemy declarative base for all ORM models."""


def get_expected_alembic_head() -> str | None:
    """Return the expected Alembic head revision from backend/alembic.ini."""
    if not _ALEMBIC_INI.exists():
        return None
    cfg = AlembicConfig(str(_ALEMBIC_INI))
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    return ScriptDirectory.from_config(cfg).get_current_head()


def validate_database_schema(engine: Engine) -> None:
    """Verify that the target database is migrated to the expected Alembic head.

    Raises SchemaMismatchError with an actionable message if `alembic_version`
    is missing, behind head, or lacks required multi-user schema objects.
    """
    expected_head = get_expected_alembic_head()
    with engine.connect() as conn:
        if engine.dialect.name == "postgresql":
            db_name = conn.execute(text("SELECT current_database()")).scalar_one()
        else:
            db_name = engine.url.database or "database"
        inspector = inspect(conn)
        tables = set(inspector.get_table_names())

        if "alembic_version" not in tables:
            raise SchemaMismatchError(
                f"Database '{db_name}' has no 'alembic_version' table. "
                "Initialize it with: alembic -c backend/alembic.ini upgrade head"
            )

        versions = [
            row[0] for row in conn.execute(text("SELECT version_num FROM alembic_version")).all()
        ]
        if not versions:
            raise SchemaMismatchError(
                f"Database '{db_name}' has an empty 'alembic_version' table. "
                "Run: alembic -c backend/alembic.ini upgrade head"
            )

        if expected_head and expected_head not in versions:
            current = ", ".join(versions)
            raise SchemaMismatchError(
                f"Database '{db_name}' is at Alembic revision '{current}', "
                f"but the application requires '{expected_head}'. "
                "Use .\\scripts\\run-local.ps1 for local multi-user dev (ENVIRONMENT=test), "
                "or migrate the target database with: alembic -c backend/alembic.ini upgrade head"
            )

        if "users" not in tables or "user_llm_keys" not in tables:
            raise SchemaMismatchError(
                f"Database '{db_name}' is missing required tables (users / user_llm_keys). "
                "Run: alembic -c backend/alembic.ini upgrade head"
            )
        user_cols = {col["name"] for col in inspector.get_columns("users")}
        if "email_verified" not in user_cols:
            raise SchemaMismatchError(
                f"Database '{db_name}' is missing required column 'users.email_verified'. "
                "Run: alembic -c backend/alembic.ini upgrade head"
            )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create and cache the synchronous PostgreSQL engine."""
    settings = get_settings()
    url = settings.test_database_url if settings.environment == "test" else settings.database_url
    return create_engine(url, pool_pre_ping=True, future=True)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return cached SessionLocal factory."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """Yield one SQLAlchemy session per request."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_db_health(db: Session) -> bool:
    """Return True if PostgreSQL responds to a lightweight SELECT 1."""
    try:
        db.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False
