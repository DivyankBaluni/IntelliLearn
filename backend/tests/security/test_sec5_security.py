"""SEC-5: TrustedHost, Origin, and X-IntelliLearn-Client guard tests."""

from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _app_with_post_route(settings: Settings) -> TestClient:
    app = create_app(settings.model_copy(update={"serve_frontend": False}))
    test_router = APIRouter(prefix="/api/v1")

    @test_router.post("/_sec5_echo")
    def echo() -> dict[str, bool]:
        return {"ok": True}

    app.include_router(test_router)
    return TestClient(app, base_url="http://127.0.0.1")


def test_sec5_wrong_host_returns_400(test_settings: Settings) -> None:
    """SEC-5: disallowed Host header is rejected with 400 by TrustedHostMiddleware."""
    client = _app_with_post_route(test_settings)
    res = client.get("/api/v1/health", headers={"Host": "evil.example.com"})
    assert res.status_code == 400


def test_sec5_configured_allowed_host_accepted(test_settings: Settings) -> None:
    """SEC-5: explicitly configured ALLOWED_HOSTS entry (e.g. Tailscale Funnel) is accepted."""
    cfg = test_settings.model_copy(update={"allowed_hosts": "demo.tailnet.ts.net"})
    client = _app_with_post_route(cfg)
    ok = client.post(
        "/api/v1/_sec5_echo",
        headers={
            "Host": "demo.tailnet.ts.net",
            "Origin": "https://demo.tailnet.ts.net",
            "X-IntelliLearn-Client": "web",
        },
    )
    assert ok.status_code == 200
    assert ok.json() == {"ok": True}
    bad = client.get("/api/v1/health", headers={"Host": "evil.example.com"})
    assert bad.status_code == 400


def test_sec5_cross_origin_post_rejected_403(test_settings: Settings) -> None:
    """SEC-5: cross-origin POST with disallowed Origin returns 403 origin_not_allowed."""
    client = _app_with_post_route(test_settings)
    res = client.post(
        "/api/v1/_sec5_echo",
        headers={
            "Origin": "https://evil.example.com",
            "X-IntelliLearn-Client": "web",
        },
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "origin_not_allowed"


def test_sec5_missing_client_header_rejected_403(test_settings: Settings) -> None:
    """SEC-5: state-changing request without X-IntelliLearn-Client: web returns 403."""
    client = _app_with_post_route(test_settings)
    res = client.post(
        "/api/v1/_sec5_echo",
        headers={"Origin": "http://127.0.0.1:5500"},
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "origin_not_allowed"


def test_sec5_allowed_origin_and_client_header_succeeds(test_settings: Settings) -> None:
    """SEC-5: allowed Origin + X-IntelliLearn-Client: web succeeds."""
    client = _app_with_post_route(test_settings)
    res = client.post(
        "/api/v1/_sec5_echo",
        headers={
            "Origin": "http://127.0.0.1:5500",
            "X-IntelliLearn-Client": "web",
        },
    )
    assert res.status_code == 200
    assert res.json() == {"ok": True}
