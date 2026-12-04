"""Pydantic schemas of panels: request bodies and responses (detail + GeoJSON).

Field names are a contract with the JavaScript frontend: renaming one means
updating the mapper and the frontend too.
"""

from datetime import datetime
from math import isfinite
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.enums import Access, Legality, PanelStatus, PlaceType
from app.schemas.panel_event import EventType


class PointGeometry(BaseModel):
    """GeoJSON Point, always [longitude, latitude]."""

    type: Literal["Point"] = "Point"
    coordinates: list[float] = Field(min_length=2, max_length=2)

    @field_validator("coordinates")
    @classmethod
    def validate_coordinates(cls, value: list[float]) -> list[float]:
        lon, lat = value
        if not (isfinite(lon) and isfinite(lat)):
            raise ValueError("Les coordonnées doivent être des nombres finis")
        if not (-180 <= lon <= 180):
            raise ValueError("La longitude doit être comprise entre -180 et 180")
        if not (-90 <= lat <= 90):
            raise ValueError("La latitude doit être comprise entre -90 et 90")
        return value


class PlaceInfo(BaseModel):
    """Description of the place, shared by both response formats."""

    status: PanelStatus
    place_type: PlaceType
    legality: Legality
    access: Access
    poster_capacity: int | None


class PanelProperties(PlaceInfo):
    """`Feature.properties` in the GeoJSON sent to the map."""

    id: str  # Also used by MapLibre (promoteId).
    address: str | None
    address_complement: str | None
    surface_m2: float | None

    # Latest poster event, null when the panel has none yet.
    latest_event_type: EventType | None = None
    latest_event_created_at: datetime | None = None

    commune_code: str


class PanelFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    geometry: PointGeometry
    properties: PanelProperties


class PanelFeatureCollection(BaseModel):
    """GET /panels/ response. An empty `features` list is valid."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[PanelFeature]


class PanelCreate(BaseModel):
    """POST /panels/ body.

    The commune is found from the coordinates; id, status, source and date
    are set by the backend. The place fields default to "unknown".
    """

    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)

    address: str | None = None
    address_complement: str | None = None
    surface_m2: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    poster_capacity: int | None = Field(default=None, gt=0)

    place_type: PlaceType = PlaceType.PANEL
    legality: Legality = Legality.UNKNOWN
    access: Access = Access.UNKNOWN


class PanelUpdate(BaseModel):
    """PATCH /panels/{id} body: send only the fields to change.

    The API uses `model_dump(exclude_unset=True)`, so a field that is absent
    is left untouched, while a field sent as null is set to NULL.
    """

    status: PanelStatus | None = None
    place_type: PlaceType | None = None
    legality: Legality | None = None
    access: Access | None = None
    poster_capacity: int | None = Field(default=None, gt=0)

    @field_validator("status", "place_type", "legality", "access")
    @classmethod
    def not_null(cls, value):
        """These columns are NOT NULL in SQL: refuse an explicit null.

        (The validator only runs on fields the client actually sent.)
        To "forget" a status, legality or access, send "UNKNOWN" instead.
        """
        if value is None:
            raise ValueError("ne peut pas être null")
        return value


class PanelResponse(PlaceInfo):
    """GET /panels/{id}, POST and PATCH response."""

    id: str

    address: str | None
    address_complement: str | None

    location: PointGeometry

    surface_m2: float | None

    source_id: str | None
    source: str

    commune_code: str
    created_at: datetime
