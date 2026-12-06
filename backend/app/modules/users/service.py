"""Users service: single-user seeding and lookup."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import UserRole
from app.modules.users.models import User


def ensure_single_user(db: Session, settings: Settings) -> User:
    """Return the configured single-user account, creating it if absent."""
    email = settings.single_user_email.strip()
    existing = db.execute(
        select(User).where(func.lower(User.email) == email.lower())
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    user = User(
        email=email,
        display_name=settings.single_user_name.strip()[:100] or "Student",
        password_hash=None,
        role=UserRole.STUDENT.value,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
