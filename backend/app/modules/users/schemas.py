"""User and authentication Pydantic schemas (SYS-2, AUTH-*)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class UserOut(BaseModel):
    """Public representation of the current user (never includes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    role: str
    email_verified: bool = False


class UserUpdate(BaseModel):
    """Profile update payload for PATCH /users/me."""

    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=100)


class AuthModeOut(BaseModel):
    """Public auth configuration exposed to the SPA."""

    auth_mode: str
    allow_registration: bool
    email_verification_required: bool
    email_delivery_mode: str = "smtp"


class RegisterRequest(BaseModel):
    """Email registration payload."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=12, max_length=128)


class RegisterOut(BaseModel):
    """Registration response."""

    user: UserOut
    message: str
    verification_required: bool
    email_delivery_mode: str = "smtp"


class DevOutboxItemOut(BaseModel):
    """Non-production local verification outbox item (404 in production)."""

    to_email: str
    subject: str
    token: str | None = None
    verification_link: str | None = None
    created_at: str


class DevOutboxOut(BaseModel):
    """List of recent non-production local outbox entries."""

    items: list[DevOutboxItemOut]


class VerifyEmailRequest(BaseModel):
    """Email verification token payload."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=10, max_length=256)


class EmailActionRequest(BaseModel):
    """Email-only payload for resend verification or forgot password."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)


class LoginRequest(BaseModel):
    """Email + password login payload."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class AuthSessionOut(BaseModel):
    """Access token + user profile returned by login and refresh."""

    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    user: UserOut


class ResetPasswordRequest(BaseModel):
    """Password reset completion payload."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=10, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)


class MessageOut(BaseModel):
    """Generic confirmation message."""

    message: str


class UserLLMKeyStatusOut(BaseModel):
    """Safe metadata for a user's configured LLM API key (never exposes key material)."""

    configured: bool
    provider: Literal["groq"] = "groq"
    key_hint: str | None = None
    updated_at: datetime | None = None


class UserLLMKeySaveRequest(BaseModel):
    """Payload for saving or replacing a user's Groq API key."""

    model_config = ConfigDict(extra="forbid")

    api_key: str = Field(min_length=16, max_length=512)


class UserLLMKeyTestRequest(BaseModel):
    """Optional unsaved key to test against Groq (if omitted, tests saved key)."""

    model_config = ConfigDict(extra="forbid")

    api_key: str | None = Field(default=None, max_length=512)


class UserLLMKeyTestOut(BaseModel):
    """Safe connection test result for a user's Groq API key."""

    valid: bool
    provider: Literal["groq"] = "groq"
    message: str
