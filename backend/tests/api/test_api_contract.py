"""55-route API contract test against docs/04_API_SPECIFICATION.md §6 (T-501)."""

from app.core.config import Settings
from app.main import create_app

EXPECTED_55_ROUTES: set[tuple[str, str]] = {
    # SYS (2)
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/users/me"),
    # CRS (6)
    ("GET", "/api/v1/courses"),
    ("POST", "/api/v1/courses"),
    ("GET", "/api/v1/courses/{course_id}"),
    ("PATCH", "/api/v1/courses/{course_id}"),
    ("DELETE", "/api/v1/courses/{course_id}"),
    ("GET", "/api/v1/courses/{course_id}/progress"),
    # TOP (6)
    ("GET", "/api/v1/courses/{course_id}/topics"),
    ("POST", "/api/v1/courses/{course_id}/topics"),
    ("PATCH", "/api/v1/topics/{topic_id}"),
    ("DELETE", "/api/v1/topics/{topic_id}"),
    ("PUT", "/api/v1/topics/{topic_id}/prerequisites"),
    ("GET", "/api/v1/topics/{topic_id}/prerequisites"),
    # MAT (8)
    ("POST", "/api/v1/courses/{course_id}/materials"),
    ("GET", "/api/v1/courses/{course_id}/materials"),
    ("GET", "/api/v1/materials/{material_id}"),
    ("PATCH", "/api/v1/materials/{material_id}"),
    ("DELETE", "/api/v1/materials/{material_id}"),
    ("GET", "/api/v1/materials/{material_id}/file"),
    ("POST", "/api/v1/materials/{material_id}/reprocess"),
    ("GET", "/api/v1/materials/{material_id}/chunks"),
    # SP (6)
    ("POST", "/api/v1/courses/{course_id}/conversations"),
    ("GET", "/api/v1/courses/{course_id}/conversations"),
    ("GET", "/api/v1/conversations/{conversation_id}"),
    ("PATCH", "/api/v1/conversations/{conversation_id}"),
    ("DELETE", "/api/v1/conversations/{conversation_id}"),
    ("POST", "/api/v1/conversations/{conversation_id}/messages"),
    # QZ (8)
    ("POST", "/api/v1/courses/{course_id}/quizzes"),
    ("GET", "/api/v1/courses/{course_id}/quizzes"),
    ("GET", "/api/v1/quizzes/{quiz_id}"),
    ("DELETE", "/api/v1/quizzes/{quiz_id}"),
    ("POST", "/api/v1/quizzes/{quiz_id}/attempts"),
    ("GET", "/api/v1/quizzes/{quiz_id}/attempts"),
    ("GET", "/api/v1/attempts/{attempt_id}"),
    ("POST", "/api/v1/attempts/{attempt_id}/submit"),
    # AN (5)
    ("GET", "/api/v1/courses/{course_id}/analytics/overview"),
    ("GET", "/api/v1/courses/{course_id}/analytics/topics"),
    ("GET", "/api/v1/courses/{course_id}/analytics/history"),
    ("GET", "/api/v1/courses/{course_id}/analytics/activity"),
    ("POST", "/api/v1/courses/{course_id}/analytics/recompute"),
    # REC (3)
    ("GET", "/api/v1/courses/{course_id}/recommendations"),
    ("POST", "/api/v1/courses/{course_id}/recommendations/refresh"),
    ("PATCH", "/api/v1/recommendations/{recommendation_id}"),
    # PLN (9)
    ("POST", "/api/v1/courses/{course_id}/study-plans"),
    ("GET", "/api/v1/courses/{course_id}/study-plans"),
    ("GET", "/api/v1/study-plans/{plan_id}"),
    ("PATCH", "/api/v1/study-plans/{plan_id}"),
    ("DELETE", "/api/v1/study-plans/{plan_id}"),
    ("POST", "/api/v1/study-plans/{plan_id}/adjust"),
    ("POST", "/api/v1/study-plans/{plan_id}/tasks"),
    ("PATCH", "/api/v1/study-tasks/{task_id}"),
    ("DELETE", "/api/v1/study-tasks/{task_id}"),
    # ML (2)
    ("GET", "/api/v1/ml/models"),
    ("GET", "/api/v1/ml/models/active"),
}


def test_api_contract_contains_all_55_mvp_routes(test_settings: Settings) -> None:
    assert len(EXPECTED_55_ROUTES) == 55
    app = create_app(test_settings)
    schema = app.openapi()
    registered: set[tuple[str, str]] = set()
    for path, path_item in schema.get("paths", {}).items():
        if not path.startswith("/api/v1"):
            continue
        for method in path_item:
            upper = method.upper()
            if upper in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                registered.add((upper, path))

    missing = EXPECTED_55_ROUTES - registered
    assert not missing, f"Missing API routes from contract: {sorted(missing)}"
