"""Read-only ML model registry router (ML-1..2)."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.enums import Estimator
from app.core.pagination import PageOut
from app.core.security import get_current_user
from app.modules.ml_registry.models import MLModelVersion
from app.modules.users.models import User

router = APIRouter(prefix="/api/v1", tags=["ml"])


class MLModelVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    model_name: str
    version: str
    algorithm: str
    feature_schema_version: str
    dataset_source: str
    training_rows: int
    metrics: dict[str, object]
    baseline_metrics: dict[str, object]
    is_active: bool
    promoted_at: datetime | None = None
    trained_at: datetime


class ActiveModelOut(BaseModel):
    active: MLModelVersionOut | None
    fallback_estimator: str = Estimator.BASELINE_BETA_DECAY_V1.value


@router.get("/ml/models", response_model=PageOut[MLModelVersionOut])
def list_models(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),  # noqa: B008
    _current_user: User = Depends(get_current_user),  # noqa: B008
) -> PageOut[MLModelVersionOut]:
    """List registered ML model versions (ML-1)."""
    base = select(MLModelVersion)
    total = int(db.execute(select(func.count()).select_from(base.subquery())).scalar_one() or 0)
    rows = (
        db.execute(base.order_by(MLModelVersion.trained_at.desc()).limit(limit).offset(offset))
        .scalars()
        .all()
    )
    return PageOut[MLModelVersionOut](
        items=[MLModelVersionOut.model_validate(m) for m in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/ml/models/active", response_model=ActiveModelOut)
def get_active_model(
    db: Session = Depends(get_db),  # noqa: B008
    _current_user: User = Depends(get_current_user),  # noqa: B008
) -> ActiveModelOut:
    """Return active promoted ML model version or baseline fallback info (ML-2)."""
    active = db.execute(
        select(MLModelVersion).where(MLModelVersion.is_active.is_(True))
    ).scalar_one_or_none()
    return ActiveModelOut(
        active=MLModelVersionOut.model_validate(active) if active is not None else None,
        fallback_estimator=Estimator.BASELINE_BETA_DECAY_V1.value,
    )
