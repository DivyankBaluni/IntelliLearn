"""FastAPI application factory, middleware, lifespan, and system routes."""

import os
import threading
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import APIRouter, Depends, FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import (
    check_db_health,
    get_db,
    get_engine,
    get_session_factory,
    validate_database_schema,
)
from app.core.enums import MaterialStatus
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.security import register_security_middleware
from app.modules.analytics.router import router as analytics_router
from app.modules.courses.models import Course
from app.modules.courses.router import router as courses_router
from app.modules.materials.models import DocumentChunk, Material
from app.modules.materials.router import router as materials_router
from app.modules.materials.service import run_material_ingestion
from app.modules.ml_registry.router import router as ml_registry_router
from app.modules.planner.global_router import router as global_planner_router
from app.modules.planner.router import router as planner_router
from app.modules.quizzes.router import router as quizzes_router
from app.modules.recommendations.router import router as recommendations_router
from app.modules.study_partner.router import router as study_partner_router
from app.modules.topics.router import router as topics_router
from app.modules.users.router import auth_router
from app.modules.users.router import router as users_router
from app.modules.users.service import ensure_single_user
from app.rag.ingestion import sweep_stuck_materials
from app.rag.runtime import get_runtime_health_status, get_vector_store

APP_VERSION = "0.1.0"
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Validate configuration, configure logging, and prepare data directories."""
    settings: Settings = getattr(app.state, "settings", None) or get_settings()
    settings.validate_runtime()
    configure_logging(settings.log_level)
    settings.ensure_data_dirs()
    if not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            validate_database_schema(get_engine())
        except OperationalError:
            logger.warning("startup_db_schema_check_skipped_db_unavailable")
    if settings.environment != "test" and not os.environ.get("PYTEST_CURRENT_TEST"):
        try:
            with get_session_factory()() as db:
                if settings.auth_mode == "single_user":
                    ensure_single_user(db, settings)
                requeued_ids = sweep_stuck_materials(db)
                _log_index_consistency_mismatches(db, settings)
            if requeued_ids:
                threading.Thread(
                    target=_run_requeued_materials,
                    args=(requeued_ids, settings),
                    daemon=True,
                ).start()
        except OperationalError:
            logger.warning("startup_db_tasks_skipped_db_unavailable")
    logger.info(
        "app_startup",
        environment=settings.environment,
        auth_mode=settings.auth_mode,
        llm_provider=settings.llm_provider,
    )
    yield


def _run_requeued_materials(material_ids: list[uuid.UUID], settings: Settings) -> None:
    for mid in material_ids:
        run_material_ingestion(mid, settings)


def _log_index_consistency_mismatches(db: Session, settings: Settings) -> None:
    vector_store = get_vector_store(settings)
    rows = db.execute(
        select(Course.id, Course.owner_id, func.count(DocumentChunk.id))
        .outerjoin(
            DocumentChunk,
            DocumentChunk.course_id == Course.id,
        )
        .outerjoin(
            Material,
            (Material.id == DocumentChunk.material_id)
            & (Material.status == MaterialStatus.READY.value),
        )
        .group_by(Course.id, Course.owner_id)
    ).all()
    for course_id, owner_id, db_count in rows:
        try:
            faiss_count = vector_store.count((owner_id, course_id))
            if int(db_count or 0) != faiss_count:
                logger.warning(
                    "startup_index_count_mismatch",
                    course_id=str(course_id),
                    db_count=int(db_count or 0),
                    faiss_count=faiss_count,
                )
        except Exception:
            logger.warning("startup_index_load_failed", course_id=str(course_id))


def _build_system_router() -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["system"])

    @router.get("/health")
    def health_check(
        db: Session = Depends(get_db),  # noqa: B008
        settings: Settings = Depends(get_settings),  # noqa: B008
    ) -> JSONResponse:
        """Liveness and dependency status (SYS-1)."""
        db_ok = check_db_health(db)
        vs_status, emb_status = get_runtime_health_status(settings)
        payload = {
            "status": "ok" if db_ok else "degraded",
            "version": APP_VERSION,
            "db": "ok" if db_ok else "unavailable",
            "vector_store": vs_status,
            "embedder": emb_status,
            "llm_configured": settings.llm_configured,
        }
        http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(status_code=http_status, content=payload)

    return router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = settings or get_settings()
    app = FastAPI(
        title="IntelliLearn API",
        version=APP_VERSION,
        docs_url="/docs-api",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings

    register_security_middleware(app, settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=(settings.auth_mode == "jwt"),
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-IntelliLearn-Client"],
    )

    @app.middleware("http")
    async def request_context_and_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        raw_req_id = request.headers.get("X-Request-ID", "").strip()
        req_id = raw_req_id[:64] if raw_req_id else str(uuid.uuid4())
        request.state.request_id = req_id

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=req_id)

        start = time.perf_counter()
        response = await call_next(request)
        latency_ms = round((time.perf_counter() - start) * 1000, 2)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        else:
            response.headers["Cache-Control"] = "no-cache"
            cors_connect = " ".join(settings.cors_origins_list)
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                f"img-src 'self' data:; connect-src 'self' {cors_connect}; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
            )

        logger.info(
            "http_request",
            route=request.url.path,
            method=request.method,
            status=response.status_code,
            latency_ms=latency_ms,
        )
        return response

    register_exception_handlers(app)
    app.include_router(_build_system_router())
    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(courses_router)
    app.include_router(topics_router)
    app.include_router(materials_router)
    app.include_router(study_partner_router)
    app.include_router(quizzes_router)
    app.include_router(analytics_router)
    app.include_router(recommendations_router)
    app.include_router(planner_router)
    app.include_router(global_planner_router)
    app.include_router(ml_registry_router)

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    if settings.serve_frontend and frontend_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    return app


app = create_app()
