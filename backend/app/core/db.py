"""Synchronous SQLAlchemy 2.0 engine, session factory, and DB health check."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Shared SQLAlchemy declarative base for all ORM models."""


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
