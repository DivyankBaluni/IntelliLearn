"""Shared pytest fixtures for unit, API, and security tests."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Return Settings configured for the test environment and test database."""
    base = get_settings()
    return base.model_copy(
        update={
            "environment": "test",
            "auth_mode": "single_user",
            "database_url": base.test_database_url,
            "llm_provider": "fake",
        }
    )


@pytest.fixture
def db_session(test_settings: Settings) -> Generator[Session, None, None]:
    """Provide a SQLAlchemy session connected to TEST_DATABASE_URL."""
    engine = create_engine(test_settings.database_url, pool_pre_ping=True, future=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def db_tx(test_settings: Settings) -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy session rolled back after each test."""
    engine = create_engine(test_settings.database_url, pool_pre_ping=True, future=True)
    connection = engine.connect()
    transaction = connection.begin()
    factory = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = factory()
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()
        engine.dispose()


@pytest.fixture
def client(test_settings: Settings, db_session: Session) -> Generator[TestClient, None, None]:
    """Return a FastAPI TestClient wired to test_settings and db_session."""
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app, base_url="http://127.0.0.1") as test_client:
        yield test_client
