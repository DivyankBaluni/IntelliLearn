"""User schemas (SYS-2)."""

import uuid

from pydantic import BaseModel, ConfigDict


class UserOut(BaseModel):
    """Public representation of the current user (never includes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    role: str
