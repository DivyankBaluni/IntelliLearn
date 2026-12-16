"""T-109 Frontend shell serving, CSP header, and static safety checks."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_frontend_shell_served_with_csp_and_no_innerhtml(test_settings: Settings) -> None:
    """SERVE_FRONTEND=true serves index.html with CSP; JS modules never use innerHTML."""
    cfg = test_settings.model_copy(update={"serve_frontend": True})
    app = create_app(cfg)

    with TestClient(app, base_url="http://127.0.0.1") as client:
        res = client.get("/")
        assert res.status_code == 200
        assert "text/html" in res.headers["content-type"]
        assert res.headers.get("Cache-Control") == "no-cache"
        assert "Content-Security-Policy" in res.headers
        assert "script-src 'self'" in res.headers["Content-Security-Policy"]
        assert "IntelliLearn" in res.text

        cfg_res = client.get("/js/config.js")
        assert cfg_res.status_code == 200
        assert cfg_res.headers.get("Cache-Control") == "no-cache"
        assert "API_BASE_URL" in cfg_res.text

        assert client.get("/css/tokens.css").status_code == 200
        assert client.get("/js/router.js").status_code == 200

    frontend_js = Path(__file__).resolve().parents[3] / "frontend" / "js"
    js_files = list(frontend_js.rglob("*.js"))
    assert len(js_files) >= 10
    for path in js_files:
        content = path.read_text(encoding="utf-8")
        assert ".innerHTML" not in content, f".innerHTML found in {path}"
