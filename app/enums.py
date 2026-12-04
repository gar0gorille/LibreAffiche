"""Allowed values for the panel fields, defined once for the whole app.

A StrEnum member *is* a string: PanelStatus.GONE == "GONE" is True. So it can
be stored as text in PostgreSQL, sent as JSON, and used by Pydantic to reject
any other value with a 422, all from this single definition.

The database also enforces these values with CHECK constraints (see the
models and migrations). Adding a value here therefore needs a migration too.
"""

from enum import StrEnum


class PanelStatus(StrEnum):
    """Does the place still exist and can it be used?"""

    EXISTS = "EXISTS"
    GONE = "GONE"                  # Removed, destroyed, painted over...
    INACCESSIBLE = "INACCESSIBLE"  # Still there but can't be reached.
    UNKNOWN = "UNKNOWN"


class PlaceType(StrEnum):
    PANEL = "PANEL"  # Official "affichage libre" board.
    WALL = "WALL"
    OTHER = "OTHER"


class Legality(StrEnum):
    LEGAL = "LEGAL"
    TOLERATED = "TOLERATED"
    ILLEGAL = "ILLEGAL"
    UNKNOWN = "UNKNOWN"


class Access(StrEnum):
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"
    UNKNOWN = "UNKNOWN"


def check_in(column: str, enum: type[StrEnum]) -> str:
    """Build the SQL of a CHECK constraint: "status IN ('EXISTS', 'GONE', ...)"."""
    values = ", ".join(f"'{member.value}'" for member in enum)
    return f"{column} IN ({values})"


class UserRole(StrEnum):
    MEMBER = "MEMBER"  # Sees the map, reports, adds and edits panels.
    ADMIN = "ADMIN"    # Also invites people and manages the team.
