"""Accounts of the people using the app, and the invitations to join."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.enums import UserRole, check_in


class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(check_in("role", UserRole), name="ck_users_role"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # Kept as typed ("Alice"), compared in lower case.
    username: Mapped[str] = mapped_column(String(30), nullable=False)
    # Argon2 hash, never the password itself (see app/security.py).
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=UserRole.MEMBER
    )
    # Deactivated accounts can't sign in, and lose access immediately.
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


# Unique *ignoring case*: "Alice" and "alice" can't both exist. It's a
# unique index on lower(username), not a plain UNIQUE constraint. Defined
# after the class because it needs the real column (User.username).
Index("uq_users_username_lower", func.lower(User.username), unique=True)


class Invitation(Base):
    """Single-use code that allows one person to create an account."""

    __tablename__ = "invitations"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    created_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    # Filled when the code is used. NULL = still available.
    used_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
