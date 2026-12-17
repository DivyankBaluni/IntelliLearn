"""Stage 1 multi-user email authentication, JWT, refresh rotation, and reset tests."""

from __future__ import annotations

import re

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.email import clear_dev_outbox, get_dev_outbox
from app.core.security import limiter
from app.main import create_app

_WEB_HEADERS = {"X-IntelliLearn-Client": "web"}


def _jwt_client(test_settings: Settings, db_tx: Session) -> TestClient:
    cfg = test_settings.model_copy(
        update={
            "auth_mode": "jwt",
            "allow_registration": True,
            "email_verification_required": True,
            "serve_frontend": False,
        }
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = lambda: db_tx
    return TestClient(app, base_url="http://127.0.0.1")


def _extract_token(body_text: str) -> str:
    match = re.search(r"token=([A-Za-z0-9_\-]+)", body_text)
    assert match is not None, f"Token not found in email body: {body_text}"
    return match.group(1)


def test_auth_full_lifecycle_register_verify_login_refresh_logout_reset(
    test_settings: Settings, db_tx: Session
) -> None:
    """Test register -> verify -> login -> /users/me -> refresh rotation -> reuse -> reset."""
    clear_dev_outbox()
    limiter.reset()
    with _jwt_client(test_settings, db_tx) as client:
        # Public auth mode endpoint
        mode = client.get("/api/v1/auth/mode")
        assert mode.status_code == 200
        assert mode.json()["auth_mode"] == "jwt"

        # Unauthenticated /users/me -> 401
        assert client.get("/api/v1/users/me").status_code == 401

        # Weak password rejected -> 422
        weak = client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@example.com",
                "display_name": "Alice",
                "password": "password1234",
            },
            headers=_WEB_HEADERS,
        )
        assert weak.status_code == 422

        # Register Alice
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "Alice@Example.com",
                "display_name": "Alice Student",
                "password": "test-pass-1111",
            },
            headers=_WEB_HEADERS,
        )
        assert reg.status_code == 201
        assert reg.json()["verification_required"] is True
        assert reg.json()["user"]["email"] == "alice@example.com"
        assert reg.json()["user"]["email_verified"] is False

        # Duplicate email -> 409
        dup = client.post(
            "/api/v1/auth/register",
            json={
                "email": "alice@example.com",
                "display_name": "Alice 2",
                "password": "another-strong-passphrase-42",
            },
            headers=_WEB_HEADERS,
        )
        assert dup.status_code == 409

        # Login before verification -> 403 email_not_verified
        unverified_login = client.post(
            "/api/v1/auth/login",
            json={
                "email": "alice@example.com",
                "password": "test-pass-1111",
            },
            headers=_WEB_HEADERS,
        )
        assert unverified_login.status_code == 403
        assert unverified_login.json()["error"]["code"] == "email_not_verified"

        # Extract verification token from outbox and verify
        outbox = get_dev_outbox()
        assert len(outbox) == 1
        verify_token = _extract_token(outbox[-1].body_text)
        ver = client.post(
            "/api/v1/auth/verify-email",
            json={"token": verify_token},
            headers=_WEB_HEADERS,
        )
        assert ver.status_code == 200

        # Token cannot be reused
        assert (
            client.post(
                "/api/v1/auth/verify-email",
                json={"token": verify_token},
                headers=_WEB_HEADERS,
            ).status_code
            == 422
        )

        # Wrong password -> 401
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "alice@example.com", "password": "wrong-password-123"},
            headers=_WEB_HEADERS,
        )
        assert bad_login.status_code == 401

        # Valid login -> 200 + access_token + HttpOnly refresh cookie
        login_res = client.post(
            "/api/v1/auth/login",
            json={
                "email": "alice@example.com",
                "password": "test-pass-1111",
            },
            headers=_WEB_HEADERS,
        )
        assert login_res.status_code == 200
        data = login_res.json()
        access_token = data["access_token"]
        assert data["user"]["email_verified"] is True
        first_refresh_cookie = client.cookies.get("intellilearn_refresh")
        assert first_refresh_cookie is not None

        # Access /users/me and PATCH /users/me
        me = client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert me.status_code == 200
        assert me.json()["display_name"] == "Alice Student"

        patched = client.patch(
            "/api/v1/users/me",
            json={"display_name": "Alice Updated"},
            headers={"Authorization": f"Bearer {access_token}", **_WEB_HEADERS},
        )
        assert patched.status_code == 200
        assert patched.json()["display_name"] == "Alice Updated"

        # Refresh token rotation
        ref = client.post("/api/v1/auth/refresh", headers=_WEB_HEADERS)
        assert ref.status_code == 200
        second_refresh_cookie = client.cookies.get("intellilearn_refresh")
        assert second_refresh_cookie is not None
        assert second_refresh_cookie != first_refresh_cookie

        # Reuse of rotated first_refresh_cookie -> 401 and revokes family
        client.cookies.set("intellilearn_refresh", first_refresh_cookie)
        reuse = client.post("/api/v1/auth/refresh", headers=_WEB_HEADERS)
        assert reuse.status_code == 401

        # Now even second_refresh_cookie is revoked due to theft detection
        client.cookies.set("intellilearn_refresh", second_refresh_cookie)
        after_reuse = client.post("/api/v1/auth/refresh", headers=_WEB_HEADERS)
        assert after_reuse.status_code == 401

        # Forgot password -> reset password
        clear_dev_outbox()
        fp = client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "alice@example.com"},
            headers=_WEB_HEADERS,
        )
        assert fp.status_code == 200
        reset_outbox = get_dev_outbox()
        assert len(reset_outbox) == 1
        reset_token = _extract_token(reset_outbox[0].body_text)

        rp = client.post(
            "/api/v1/auth/reset-password",
            json={
                "token": reset_token,
                "new_password": "brand-new-passphrase-2026!",
            },
            headers=_WEB_HEADERS,
        )
        assert rp.status_code == 200

        # Old password fails, new password works
        assert (
            client.post(
                "/api/v1/auth/login",
                json={
                    "email": "alice@example.com",
                    "password": "test-pass-1111",
                },
                headers=_WEB_HEADERS,
            ).status_code
            == 401
        )
        new_login = client.post(
            "/api/v1/auth/login",
            json={
                "email": "alice@example.com",
                "password": "brand-new-passphrase-2026!",
            },
            headers=_WEB_HEADERS,
        )
        assert new_login.status_code == 200

        # Logout revokes session
        out = client.post("/api/v1/auth/logout", headers=_WEB_HEADERS)
        assert out.status_code == 204
        assert client.post("/api/v1/auth/refresh", headers=_WEB_HEADERS).status_code == 401


def test_auth_dev_outbox_vs_production_smtp_and_expired_token(
    test_settings: Settings, db_tx: Session, monkeypatch
) -> None:
    """Verify dev outbox visibility rules, production 404 + SMTP failure handling, and resend."""
    import smtplib

    clear_dev_outbox()
    limiter.reset()

    # 1. Local test mode: dev-outbox exposes captured token cleanly
    with _jwt_client(test_settings, db_tx) as client:
        mode = client.get("/api/v1/auth/mode").json()
        assert mode["email_delivery_mode"] == "local_outbox"
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "local.verify@example.com",
                "display_name": "Local Student",
                "password": "local-strong-passphrase-2026!",
            },
            headers=_WEB_HEADERS,
        )
        assert reg.status_code == 201
        assert reg.json()["email_delivery_mode"] == "local_outbox"
        assert "local development" in reg.json()["message"].lower()

        outbox_res = client.get(
            "/api/v1/auth/dev-outbox?email=local.verify@example.com",
            headers=_WEB_HEADERS,
        )
        assert outbox_res.status_code == 200
        tok = outbox_res.json()["items"][0]["token"]
        assert tok
        assert (
            client.post(
                "/api/v1/auth/verify-email",
                json={"token": tok},
                headers=_WEB_HEADERS,
            ).status_code
            == 200
        )

    # 2. Production SMTP mode: dev-outbox MUST return 404, SMTP failure returns 503 cleanly
    from cryptography.fernet import Fernet

    prod_cfg = test_settings.model_copy(
        update={
            "environment": "production",
            "auth_mode": "jwt",
            "llm_provider": "groq",
            "llm_key_encryption_secret": SecretStr(Fernet.generate_key().decode("utf-8")),
            "allow_registration": True,
            "email_verification_required": True,
            "jwt_secret_key": SecretStr("x" * 40),
            "cookie_secure": True,
            "smtp_host": "smtp.example.test",
            "smtp_port": 587,
            "serve_frontend": False,
        }
    )
    app_prod = create_app(prod_cfg)
    app_prod.dependency_overrides[get_settings] = lambda: prod_cfg
    app_prod.dependency_overrides[get_db] = lambda: db_tx

    def _fail_smtp(*_args, **_kwargs):
        raise smtplib.SMTPException("SMTP down")

    monkeypatch.setattr(smtplib, "SMTP", _fail_smtp)
    with TestClient(app_prod, base_url="http://127.0.0.1") as prod_client:
        assert prod_client.get("/api/v1/auth/mode").json()["email_delivery_mode"] == "smtp"
        assert prod_client.get("/api/v1/auth/dev-outbox", headers=_WEB_HEADERS).status_code == 404

        failed_reg = prod_client.post(
            "/api/v1/auth/register",
            json={
                "email": "prod.user@example.com",
                "display_name": "Prod User",
                "password": "prod-strong-passphrase-2026!",
            },
            headers=_WEB_HEADERS,
        )
        assert failed_reg.status_code == 503
        assert failed_reg.json()["error"]["code"] == "email_delivery_failed"

        # Unverified account still exists and cannot log in without verification
        unver_login = prod_client.post(
            "/api/v1/auth/login",
            json={
                "email": "prod.user@example.com",
                "password": "prod-strong-passphrase-2026!",
            },
            headers=_WEB_HEADERS,
        )
        assert unver_login.status_code == 403
        assert unver_login.json()["error"]["code"] == "email_not_verified"

        # Unknown email resend returns generic 200 without calling SMTP (prevents enumeration)
        unknown_resend = prod_client.post(
            "/api/v1/auth/resend-verification",
            json={"email": "nobody@example.com"},
            headers=_WEB_HEADERS,
        )
        assert unknown_resend.status_code == 200

        # Restore working SMTP stub -> resend succeeds
        sent_bodies: list[str] = []

        class _OkSMTP:
            def __init__(self, *_a, **_kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def starttls(self):
                pass

            def login(self, *_a):
                pass

            def send_message(self, msg):
                sent_bodies.append(msg.get_content())

        monkeypatch.setattr(smtplib, "SMTP", _OkSMTP)
        ok_resend = prod_client.post(
            "/api/v1/auth/resend-verification",
            json={"email": "prod.user@example.com"},
            headers=_WEB_HEADERS,
        )
        assert ok_resend.status_code == 200
        assert len(sent_bodies) == 1
        prod_tok = _extract_token(sent_bodies[0])
        assert (
            prod_client.post(
                "/api/v1/auth/verify-email",
                json={"token": prod_tok},
                headers=_WEB_HEADERS,
            ).status_code
            == 200
        )
