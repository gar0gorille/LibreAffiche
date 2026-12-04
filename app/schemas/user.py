"""Pydantic schemas for sign-in, sign-up and team management."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.enums import UserRole
from app.security import normalize_invitation_code

# Letters (accents allowed), digits, "_" and "-". No spaces or "@": a
# username is shown in the history, it isn't an email address.
USERNAME_PATTERN = r"^[\w-]{3,30}$"


class LoginRequest(BaseModel):
    username: str = Field(max_length=30)
    # max_length: hashing a 10 MB "password" would be a cheap way to make
    # the server work hard. 128 is far more than any real password.
    password: str = Field(max_length=128)


class RegisterRequest(BaseModel):
    code: str = Field(max_length=20)
    username: str = Field(pattern=USERNAME_PATTERN)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return normalize_invitation_code(value)

    @field_validator("username")
    @classmethod
    def strip_username(cls, value: str) -> str:
        return value.strip()


class UserResponse(BaseModel):
    id: str
    username: str
    role: UserRole
    is_active: bool
    created_at: datetime


class UserUpdate(BaseModel):
    """PATCH /admin/users/{id}: send only what changes."""

    role: UserRole | None = None
    is_active: bool | None = None

    @field_validator("role", "is_active")
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError("ne peut pas être null")
        return value


class InvitationResponse(BaseModel):
    code: str
    created_at: datetime
    expires_at: datetime
    created_by: str | None = None  # Username of the admin who created it.
