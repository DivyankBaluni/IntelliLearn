"""Unit tests for startup database schema validation (SchemaMismatchError)."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text

from app.core.db import (
    SchemaMismatchError,
    get_expected_alembic_head,
    validate_database_schema,
)


def test_validate_database_schema_rejects_missing_alembic_version() -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    try:
        with pytest.raises(SchemaMismatchError, match="alembic_version"):
            validate_database_schema(engine)
    finally:
        engine.dispose()


def test_validate_database_schema_rejects_outdated_revision() -> None:
    engine = create_engine("sqlite:///:memory:", future=True)
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
            conn.execute(text("INSERT INTO alembic_version (version_num) VALUES ('0001_initial')"))
        with pytest.raises(SchemaMismatchError, match="0001_initial"):
            validate_database_schema(engine)
    finally:
        engine.dispose()


def test_validate_database_schema_rejects_missing_email_verified_column() -> None:
    head = get_expected_alembic_head()
    assert head is not None
    engine = create_engine("sqlite:///:memory:", future=True)
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
            conn.execute(
                text("INSERT INTO alembic_version (version_num) VALUES (:head)"),
                {"head": head},
            )
            conn.execute(text("CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT NOT NULL)"))
            conn.execute(
                text("CREATE TABLE user_llm_keys (id TEXT PRIMARY KEY, user_id TEXT NOT NULL)")
            )
        with pytest.raises(SchemaMismatchError, match="email_verified"):
            validate_database_schema(engine)
    finally:
        engine.dispose()


def test_validate_database_schema_accepts_current_head() -> None:
    head = get_expected_alembic_head()
    assert head is not None
    engine = create_engine("sqlite:///:memory:", future=True)
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
            conn.execute(
                text("INSERT INTO alembic_version (version_num) VALUES (:head)"),
                {"head": head},
            )
            conn.execute(
                text(
                    "CREATE TABLE users ("
                    "id TEXT PRIMARY KEY, email TEXT NOT NULL, email_verified INTEGER NOT NULL"
                    ")"
                )
            )
            conn.execute(
                text("CREATE TABLE user_llm_keys (id TEXT PRIMARY KEY, user_id TEXT NOT NULL)")
            )
        validate_database_schema(engine)
    finally:
        engine.dispose()
