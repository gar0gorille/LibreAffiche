"""SQLAlchemy/PostGIS model of a place where posters can be put up.

Two separate notions:
- the columns here describe the *place* (does it exist, is it legal,
  is it easy to reach). Users can edit them.
- ``panel_events`` describes the *posters* on it (added, covered...).

Any change to this file needs an Alembic migration.
"""

from datetime import datetime

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKBElement
from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.enums import Access, Legality, PanelStatus, PlaceType, check_in


class Panel(Base):
    __tablename__ = "panels"

    __table_args__ = (
        # (source, source_id) identifies a row of an imported dataset, so the
        # same import can't be loaded twice. Several NULL source_id are
        # allowed: panels added by users have none.
        UniqueConstraint("source", "source_id", name="uq_panels_source_source_id"),
        # The database refuses any value outside the enums, even if a script
        # bypasses the API.
        CheckConstraint(check_in("status", PanelStatus), name="ck_panels_status"),
        CheckConstraint(check_in("place_type", PlaceType), name="ck_panels_place_type"),
        CheckConstraint(check_in("legality", Legality), name="ck_panels_legality"),
        CheckConstraint(check_in("access", Access), name="ck_panels_access"),
        CheckConstraint("poster_capacity > 0", name="ck_panels_poster_capacity_positive"),
    )

    # UUID4 as text. Imported panels get one too (see scripts/).
    id: Mapped[str] = mapped_column(String(36), primary_key=True)

    address: Mapped[str | None] = mapped_column(Text)
    address_complement: Mapped[str | None] = mapped_column(Text)

    # (longitude, latitude) in WGS84. Spatial index for map bounding boxes.
    location: Mapped[WKBElement] = mapped_column(
        Geometry(geometry_type="POINT", srid=4326, spatial_index=True),
        nullable=False,
    )

    surface_m2: Mapped[float | None] = mapped_column(Float)
    # How many posters fit side by side. NULL = not known yet.
    poster_capacity: Mapped[int | None] = mapped_column(Integer)

    # Description of the place. Plain strings in SQL; allowed values come
    # from app.enums and are enforced by the CHECK constraints above.
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=PanelStatus.UNKNOWN
    )
    place_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=PlaceType.PANEL
    )
    legality: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=Legality.UNKNOWN
    )
    access: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=Access.UNKNOWN
    )

    # Who created it. NULL for rows created before sign-in existed, or by
    # imports. If the account is deleted, the row stays (SET NULL).
    user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    # Where the row comes from: "user" or the name of an imported dataset.
    source_id: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(100), nullable=False)

    commune_code: Mapped[str] = mapped_column(
        ForeignKey("communes.code"), nullable=False
    )

    # Set by PostgreSQL, never by the browser.
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )
