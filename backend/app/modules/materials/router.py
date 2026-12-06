"""Materials router (MAT-1..5, 7)."""

import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Header,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.enums import MaterialStatus
from app.core.pagination import PageOut
from app.core.security import get_current_user
from app.modules.materials import service
from app.modules.materials.schemas import DocumentChunkOut, MaterialOut, MaterialUpdate
from app.modules.users.models import User

router = APIRouter(prefix="/api/v1", tags=["materials"])


@router.post(
    "/courses/{course_id}/materials",
    response_model=MaterialOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def upload_material(
    course_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),  # noqa: B008
    topic_id: uuid.UUID | None = Form(default=None),  # noqa: B008
    title: str | None = Form(default=None, max_length=255),  # noqa: B008
    content_length: int | None = Header(default=None, alias="Content-Length"),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> MaterialOut:
    """Upload and validate a PDF material into a course topic (MAT-1)."""
    material = service.register_upload(
        db,
        current_user,
        course_id,
        file=file,
        topic_id=topic_id,
        title=title,
        declared_content_length=content_length,
        settings=settings,
    )
    background_tasks.add_task(service.run_material_ingestion, material.id, settings)
    return material


@router.get("/courses/{course_id}/materials", response_model=PageOut[MaterialOut])
def list_materials(
    course_id: uuid.UUID,
    topic_id: uuid.UUID | None = Query(default=None),  # noqa: B008
    status_filter: MaterialStatus | None = Query(default=None, alias="status"),  # noqa: B008
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> PageOut[MaterialOut]:
    """List materials in an owned course (MAT-2)."""
    return service.list_materials(
        db,
        current_user,
        course_id,
        topic_id=topic_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get("/materials/{material_id}", response_model=MaterialOut)
def get_material(
    material_id: uuid.UUID,
    track: bool = Query(default=False),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> MaterialOut:
    """Get a single owned material (MAT-3)."""
    return service.get_material(db, current_user, material_id, track=track)


@router.patch("/materials/{material_id}", response_model=MaterialOut)
def update_material(
    material_id: uuid.UUID,
    payload: MaterialUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> MaterialOut:
    """Update material title or topic (MAT-4)."""
    return service.update_material(db, current_user, material_id, payload)


@router.delete("/materials/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_material(
    material_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> Response:
    """Delete an owned material and its stored file (MAT-5)."""
    service.delete_material(db, current_user, material_id, settings)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/materials/{material_id}/file")
def download_material_file(
    material_id: uuid.UUID,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> FileResponse:
    """Download original PDF with attachment disposition and nosniff (MAT-7)."""
    file_path, filename = service.get_material_file_info(db, current_user, material_id, settings)
    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=filename,
        content_disposition_type="attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post(
    "/materials/{material_id}/reprocess",
    response_model=MaterialOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def reprocess_material(
    material_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> MaterialOut:
    """Re-run ingestion for a failed or ready material (MAT-6)."""
    material = service.reprocess_material(db, current_user, material_id)
    background_tasks.add_task(service.run_material_ingestion, material.id, settings)
    return material


@router.get("/materials/{material_id}/chunks", response_model=PageOut[DocumentChunkOut])
def list_material_chunks(
    material_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> PageOut[DocumentChunkOut]:
    """Inspect paginated chunks for an owned material (MAT-8)."""
    return service.list_material_chunks(
        db,
        current_user,
        material_id,
        limit=limit,
        offset=offset,
    )
