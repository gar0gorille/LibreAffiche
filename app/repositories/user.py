"""SQL for users and invitations."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database import engine
from app.security import generate_invitation_code

INVITATION_VALIDITY = timedelta(days=7)

# Never return password_hash outside this module, except for the login check.
USER_COLUMNS = "id, username, role, is_active, created_at"


class UsernameTakenError(ValueError):
    pass


class InvalidInvitationError(ValueError):
    """Unknown, already used or expired code (deliberately not detailed)."""


def _create_user(conn, username: str, password_hash: str, role: str) -> dict:
    try:
        # SAVEPOINT: if the INSERT fails, only this step is cancelled and
        # we can raise a clear error instead of a broken transaction.
        with conn.begin_nested():
            row = conn.execute(
                text(f"""
                    INSERT INTO users (id, username, password_hash, role)
                    VALUES (:id, :username, :password_hash, :role)
                    RETURNING {USER_COLUMNS}
                """),
                {
                    "id": str(uuid4()),
                    "username": username,
                    "password_hash": password_hash,
                    "role": role,
                },
            ).mappings().one()
    except IntegrityError as exc:
        # The unique index on lower(username) refused it.
        raise UsernameTakenError(f"Username already taken: {username}") from exc
    return dict(row)


def create_user(username: str, password_hash: str, role: str = "MEMBER") -> dict:
    """Create an account directly (used by scripts/create_admin.py)."""
    with engine.begin() as conn:
        return _create_user(conn, username, password_hash, role)


def register_with_invitation(code: str, username: str, password_hash: str) -> dict:
    """Use an invitation code to create a MEMBER account, atomically.

    Everything happens in one transaction, and FOR UPDATE locks the
    invitation row: if two people submit the same code at the same moment,
    the second waits, then sees it as used. A code can't be used twice.
    """
    with engine.begin() as conn:
        invitation = conn.execute(
            text("""
                SELECT code FROM invitations
                WHERE code = :code
                  AND used_by IS NULL
                  AND expires_at > now()
                FOR UPDATE
            """),
            {"code": code},
        ).first()
        if invitation is None:
            raise InvalidInvitationError("Invalid invitation code")

        user = _create_user(conn, username, password_hash, "MEMBER")

        conn.execute(
            text("""
                UPDATE invitations SET used_by = :user_id, used_at = now()
                WHERE code = :code
            """),
            {"user_id": user["id"], "code": code},
        )
    return user


def get_user(user_id: str) -> dict | None:
    with engine.connect() as conn:
        row = conn.execute(
            text(f"SELECT {USER_COLUMNS} FROM users WHERE id = :id"),
            {"id": user_id},
        ).mappings().first()
    return dict(row) if row else None


def get_user_for_login(username: str) -> dict | None:
    """The only function returning password_hash. Case-insensitive."""
    with engine.connect() as conn:
        row = conn.execute(
            text(f"""
                SELECT {USER_COLUMNS}, password_hash FROM users
                WHERE lower(username) = lower(:username)
            """),
            {"username": username},
        ).mappings().first()
    return dict(row) if row else None


def list_users() -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(f"SELECT {USER_COLUMNS} FROM users ORDER BY lower(username)")
        ).mappings().all()
    return [dict(row) for row in rows]


def update_user(user_id: str, changes: dict) -> dict | None:
    """Change role and/or is_active. Same whitelist idea as update_panel()."""
    allowed = {"role", "is_active"}
    if set(changes) - allowed:
        raise ValueError(f"Columns not updatable: {sorted(set(changes) - allowed)}")
    if not changes:
        return get_user(user_id)

    set_clause = ", ".join(f"{column} = :{column}" for column in changes)
    with engine.begin() as conn:
        row = conn.execute(
            text(f"UPDATE users SET {set_clause} WHERE id = :id RETURNING {USER_COLUMNS}"),
            {**changes, "id": user_id},
        ).mappings().first()
    return dict(row) if row else None


def count_active_admins() -> int:
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT count(*) FROM users WHERE role = 'ADMIN' AND is_active")
        ).scalar_one()


def create_invitation(created_by: str) -> dict:
    expires_at = datetime.now(timezone.utc) + INVITATION_VALIDITY
    with engine.begin() as conn:
        row = conn.execute(
            text("""
                INSERT INTO invitations (code, created_by, expires_at)
                VALUES (:code, :created_by, :expires_at)
                RETURNING code, created_at, expires_at
            """),
            {
                "code": generate_invitation_code(),
                "created_by": created_by,
                "expires_at": expires_at,
            },
        ).mappings().one()
    return dict(row)


def list_pending_invitations() -> list[dict]:
    """Codes not used yet and not expired, newest first."""
    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT i.code, i.created_at, i.expires_at, u.username AS created_by
                FROM invitations AS i
                LEFT JOIN users AS u ON u.id = i.created_by
                WHERE i.used_by IS NULL AND i.expires_at > now()
                ORDER BY i.created_at DESC
            """)
        ).mappings().all()
    return [dict(row) for row in rows]
