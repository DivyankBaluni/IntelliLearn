"""T-101 smoke tests for runtime imports and minimal app creation."""

from fastapi.testclient import TestClient


def test_critical_packages_import() -> None:
    """Verify critical Python 3.12 Windows wheels import cleanly."""
    import faiss  # noqa: F401
    import joblib  # noqa: F401
    import numpy  # noqa: F401
    import pandas  # noqa: F401
    import pymupdf  # noqa: F401
    import sentence_transformers  # noqa: F401
    import sklearn  # noqa: F401
    import torch  # noqa: F401


def test_app_openapi_smoke(client: TestClient) -> None:
    """Verify the minimal FastAPI app serves its OpenAPI schema."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert response.json()["info"]["title"] == "IntelliLearn API"
