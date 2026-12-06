"""SEC-6: Secrets must never appear in logs, API responses, or error envelopes."""

import io
import json
from contextlib import redirect_stdout

from fastapi import APIRouter
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.core.logging import configure_logging, get_logger
from app.main import create_app

_SENTINEL = "SENTINEL_SECRET_DO_NOT_LEAK_998877"  # noqa: S105


def test_sec6_redaction_processor_masks_secrets_and_sentinel(
    test_settings: Settings,
) -> None:
    """SEC-6: structlog redacts sensitive keys and never leaks sentinel secrets."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        configure_logging("INFO")
        log = get_logger("sec6_test")
        log.info(
            "test_event",
            api_key=_SENTINEL,
            authorization=f"Bearer {_SENTINEL}",
            password=_SENTINEL,
            token=_SENTINEL,
            cookie=_SENTINEL,
            safe_field="visible",
        )

    output = buf.getvalue()
    assert _SENTINEL not in output
    parsed = json.loads(output.strip())
    assert parsed["api_key"] == "[REDACTED]"
    assert parsed["authorization"] == "[REDACTED]"
    assert parsed["password"] == "[REDACTED]"  # noqa: S105
    assert parsed["token"] == "[REDACTED]"  # noqa: S105
    assert parsed["cookie"] == "[REDACTED]"
    assert parsed["safe_field"] == "visible"


def test_sec6_health_and_errors_never_leak_sentinel(test_settings: Settings) -> None:
    """SEC-6: sentinel key in Settings never appears in /health or 500 error responses."""
    cfg = test_settings.model_copy(
        update={
            "serve_frontend": False,
            "llm_provider": "gemini",
            "llm_model": "gemini-2.5-flash",
            "llm_api_key": SecretStr(_SENTINEL),
            "jwt_secret_key": SecretStr(_SENTINEL),
        }
    )
    app = create_app(cfg)
    boom_router = APIRouter()

    @boom_router.get("/api/v1/_test_boom")
    def boom() -> None:
        raise RuntimeError(f"internal failure with {_SENTINEL}")

    app.include_router(boom_router)

    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        health_res = client.get("/api/v1/health")
        assert _SENTINEL not in health_res.text

        err_res = client.get("/api/v1/_test_boom")
        assert err_res.status_code == 500
        assert _SENTINEL not in err_res.text
        body = err_res.json()
        assert body["error"]["code"] == "internal_error"
        assert "request_id" in body["error"]
        assert cfg.llm_api_key.get_secret_value() == _SENTINEL
