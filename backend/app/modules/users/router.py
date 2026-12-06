"""Users router (SYS-2)."""

from fastapi import APIRouter, Depends

from app.core.security import get_current_user
from app.modules.users.models import User
from app.modules.users.schemas import UserOut

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("/me", response_model=UserOut)
def read_current_user(
    current_user: User = Depends(get_current_user),  # noqa: B008
) -> UserOut:
    """Return the authenticated user's profile (SYS-2)."""
    return UserOut.model_validate(current_user)
