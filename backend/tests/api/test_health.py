"""SYS-1 /api/v1/health, request ID, security headers, and error envelope tests."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.db import get_db
from app.main import create_app


def test_health_ok_against_postgres(client: TestClient) -> None:
    """SYS-1: /api/v1/health returns 200 with db=ok and required security headers."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert body["version"] == "0.1.0"
    assert body["vector_store"] in {"not_loaded", "ready"}
    assert body["embedder"] in {"not_loaded", "loaded"}
    assert isinstance(body["llm_configured"], bool)

    assert "X-Request-ID" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"


def test_health_returns_503_when_db_unavailable(test_settings: Settings) -> None:
    """SYS-1: /api/v1/health returns 503 degraded when DB is unreachable."""
    broken_settings = test_settings.model_copy(
        update={
            "database_url": "postgresql+psycopg://intellilearn:wrong@localhost:59999/nope",
        }
    )
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(broken_settings.database_url, connect_args={"connect_timeout": 1})
    factory = sessionmaker(bind=engine)

    def broken_db() -> Session:  # type: ignore[misc]
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app = create_app(test_settings)
    app.dependency_overrides[get_db] = broken_db

    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/api/v1/health")

    engine.dispose()
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["db"] == "unavailable"


def test_error_envelope_for_404_echoes_request_id(client: TestClient) -> None:
    """Unknown routes return the standard error envelope with echoed X-Request-ID."""
    response = client.get("/api/v1/does-not-exist", headers={"X-Request-ID": "req-t102-404"})
    assert response.status_code == 404
    assert response.headers["X-Request-ID"] == "req-t102-404"
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert body["error"]["request_id"] == "req-t102-404"
