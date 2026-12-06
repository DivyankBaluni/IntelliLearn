"""SYS-2 GET /api/v1/users/me tests."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.db import get_db
from app.core.enums import UserRole
from app.main import create_app


def test_sys2_users_me_seeds_and_returns_single_user(
    test_settings: Settings, db_tx: Session
) -> None:
    """SYS-2: /api/v1/users/me returns seeded single user without password_hash."""
    app = create_app(test_settings)
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = lambda: db_tx

    with TestClient(app, base_url="http://127.0.0.1") as client:
        res1 = client.get("/api/v1/users/me")
        res2 = client.get("/api/v1/users/me")

    assert res1.status_code == 200
    body = res1.json()
    assert body["email"] == test_settings.single_user_email
    assert body["display_name"] == test_settings.single_user_name
    assert body["role"] == UserRole.STUDENT.value
    assert "password_hash" not in body
    assert res2.json()["id"] == body["id"]
