"""add place info to panels and purpose to events

Revision ID: c32827bd533b
Revises: a41ab10b1e4e
Create Date: 2026-12-04

Written by hand: autogenerate does not detect CHECK constraints, and it
cannot know how to convert existing data (AVAILABLE -> EXISTS).

Order matters in upgrade():
1. add the new columns (existing rows get the server_default);
2. fix existing data so that it satisfies the new rules;
3. only then add the CHECK constraints, which would fail on bad data.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c32827bd533b"
down_revision: Union[str, Sequence[str], None] = "a41ab10b1e4e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Values copied from app/enums.py *as they are today*. A migration must not
# import app code: if the enums change later, this old migration must still
# produce the same schema when replayed on a fresh database.
CHECKS = {
    "ck_panels_status": "status IN ('EXISTS', 'GONE', 'INACCESSIBLE', 'UNKNOWN')",
    "ck_panels_place_type": "place_type IN ('PANEL', 'WALL', 'OTHER')",
    "ck_panels_legality": "legality IN ('LEGAL', 'TOLERATED', 'ILLEGAL', 'UNKNOWN')",
    "ck_panels_access": "access IN ('EASY', 'MEDIUM', 'HARD', 'UNKNOWN')",
    "ck_panels_poster_capacity_positive": "poster_capacity > 0",
}


def upgrade() -> None:
    # 1. New columns. NOT NULL + server_default fills existing rows.
    op.add_column("panels", sa.Column("poster_capacity", sa.Integer(), nullable=True))
    op.add_column(
        "panels",
        sa.Column("place_type", sa.String(20), server_default="PANEL", nullable=False),
    )
    op.add_column(
        "panels",
        sa.Column("legality", sa.String(20), server_default="UNKNOWN", nullable=False),
    )
    op.add_column(
        "panels",
        sa.Column("access", sa.String(20), server_default="UNKNOWN", nullable=False),
    )
    op.add_column("panel_events", sa.Column("purpose", sa.Text(), nullable=True))

    # 2. Existing data. Old add_panel() wrote 'AVAILABLE' ("the panel is
    # there"), which is now 'EXISTS'. Anything else unexpected -> 'UNKNOWN'.
    op.execute("UPDATE panels SET status = 'EXISTS' WHERE status = 'AVAILABLE'")
    op.execute(
        "UPDATE panels SET status = 'UNKNOWN' "
        "WHERE status NOT IN ('EXISTS', 'GONE', 'INACCESSIBLE', 'UNKNOWN')"
    )

    # 3. Constraints, now that every row is valid.
    for name, condition in CHECKS.items():
        op.create_check_constraint(name, "panels", condition)


def downgrade() -> None:
    for name in CHECKS:
        op.drop_constraint(name, "panels", type_="check")

    op.execute("UPDATE panels SET status = 'AVAILABLE' WHERE status = 'EXISTS'")
    # GONE / INACCESSIBLE did not exist before: the closest old value.
    op.execute(
        "UPDATE panels SET status = 'UNKNOWN' WHERE status IN ('GONE', 'INACCESSIBLE')"
    )

    op.drop_column("panel_events", "purpose")
    op.drop_column("panels", "access")
    op.drop_column("panels", "legality")
    op.drop_column("panels", "place_type")
    op.drop_column("panels", "poster_capacity")
