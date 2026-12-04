from uuid import uuid4

from sqlalchemy import text

from app.database import engine
from app.repositories.commune import get_commune


DUPLICATE_DISTANCE_M = 5

# Columns returned for a panel, shared by every SELECT / RETURNING below so
# that all functions return the same dictionary keys.
# Use with the table alias "p": FROM panels AS p.
PANEL_COLUMNS = """
    p.id,
    p.address,
    p.address_complement,
    ST_X(p.location) AS longitude,
    ST_Y(p.location) AS latitude,
    p.surface_m2,
    p.poster_capacity,
    p.status,
    p.place_type,
    p.legality,
    p.access,
    p.source_id,
    p.source,
    p.commune_code,
    p.created_at
"""

# Columns a user may change with update_panel(). This whitelist is what makes
# the dynamic UPDATE safe: a column name can't be passed as an SQL parameter,
# so it is pasted into the query text, and therefore must never come from
# the client without being checked against this set.
UPDATABLE_COLUMNS = {
    "status",
    "place_type",
    "legality",
    "access",
    "poster_capacity",
}


def find_nearby_panel(
    lon: float,
    lat: float,
    distance_m: float = DUPLICATE_DISTANCE_M,
):
    """
    Return the closest existing panel within `distance_m`,
    or None if no panel is found.
    """

    query = text("""
        SELECT
            id,
            address,
            ST_Distance(
                location::geography,
                ST_SetSRID(
                    ST_Point(:lon, :lat),
                    4326
                )::geography
            ) AS distance_m
        FROM panels
        WHERE ST_DWithin(
            location::geography,
            ST_SetSRID(
                ST_Point(:lon, :lat),
                4326
            )::geography,
            :distance_m
        )
        ORDER BY distance_m
        LIMIT 1
    """)

    with engine.connect() as conn:
        return conn.execute(
            query,
            {
                "lon": lon,
                "lat": lat,
                "distance_m": distance_m,
            },
        ).first()


def add_panel(
    lon: float,
    lat: float,
    address: str | None = None,
    address_complement: str | None = None,
    surface_m2: float | None = None,
    poster_capacity: int | None = None,
    place_type: str = "PANEL",
    legality: str = "UNKNOWN",
    access: str = "UNKNOWN",
    user_id: str | None = None,
    source: str = "user",
    source_id: str | None = None,
):
    """
    Add a panel to the database.

    Minimum required information:
        - longitude
        - latitude

    The commune is automatically determined from the coordinates.
    A panel added by a user is on the ground, so its status is EXISTS.
    """

    # Basic coordinate validation
    if not -180 <= lon <= 180:
        raise ValueError(f"Invalid longitude: {lon}")

    if not -90 <= lat <= 90:
        raise ValueError(f"Invalid latitude: {lat}")

    # Prevent likely duplicate panels
    existing_panel = find_nearby_panel(lon, lat)

    if existing_panel is not None:
        raise ValueError(
            f"Panel already exists nearby "
            f"(id={existing_panel.id}, "
            f"distance={existing_panel.distance_m:.1f} m)"
        )

    # Determine the commune from the coordinates
    commune = get_commune(lon, lat)

    if commune is None:
        raise ValueError(f"No commune found for coordinates ({lon}, {lat})")

    query = text(f"""
        INSERT INTO panels AS p (
            id,
            address,
            address_complement,
            location,
            surface_m2,
            poster_capacity,
            status,
            place_type,
            legality,
            access,
            user_id,
            source_id,
            source,
            commune_code
        )
        VALUES (
            :id,
            :address,
            :address_complement,
            ST_SetSRID(
                ST_Point(:lon, :lat),
                4326
            ),
            :surface_m2,
            :poster_capacity,
            'EXISTS',
            :place_type,
            :legality,
            :access,
            :user_id,
            :source_id,
            :source,
            :commune_code
        )
        RETURNING {PANEL_COLUMNS}
    """)

    # begin() automatically commits if everything succeeds,
    # and rolls back if an exception occurs.
    with engine.begin() as conn:
        row = (
            conn.execute(
                query,
                {
                    "id": str(uuid4()),
                    "lon": lon,
                    "lat": lat,
                    "address": address,
                    "address_complement": address_complement,
                    "surface_m2": surface_m2,
                    "poster_capacity": poster_capacity,
                    "place_type": place_type,
                    "legality": legality,
                    "access": access,
                    "user_id": user_id,
                    "source_id": source_id,
                    "source": source,
                    "commune_code": commune["code"],
                },
            )
            .mappings()
            .one()
        )

    return {**row, "commune_name": commune["nom"]}


def get_panel(panel_id: str):
    """
    Return one panel from its ID, or None.
    """

    query = text(f"""
        SELECT {PANEL_COLUMNS}
        FROM panels AS p
        WHERE p.id = :panel_id
    """)

    with engine.connect() as conn:
        row = (
            conn.execute(
                query,
                {"panel_id": panel_id},
            )
            .mappings()
            .first()
        )

    if row is None:
        return None

    return dict(row)


def update_panel(panel_id: str, changes: dict):
    """
    Change some columns of a panel and return the updated panel,
    or None if no panel has this ID.

    `changes` maps column names to new values, e.g. {"status": "GONE"}.
    Only the given columns are modified.
    """

    unknown = set(changes) - UPDATABLE_COLUMNS
    if unknown:
        # A programming error (the API schema should prevent it), not a user
        # error: fail loudly instead of silently ignoring the fields.
        raise ValueError(f"Columns not updatable: {sorted(unknown)}")

    if not changes:
        # Nothing to change: an UPDATE with an empty SET is invalid SQL.
        return get_panel(panel_id)

    # {"status": "GONE", "access": "HARD"} -> "status = :status, access = :access"
    # Column names come from the whitelist above; the values stay parameters.
    set_clause = ", ".join(f"{column} = :{column}" for column in changes)

    # UPDATE ... RETURNING: modify and read back in a single query. If the ID
    # doesn't exist, no row is updated and nothing is returned (-> None).
    query = text(f"""
        UPDATE panels AS p
        SET {set_clause}
        WHERE p.id = :panel_id
        RETURNING {PANEL_COLUMNS}
    """)

    with engine.begin() as conn:
        row = (
            conn.execute(query, {**changes, "panel_id": panel_id})
            .mappings()
            .first()
        )

    if row is None:
        return None

    return dict(row)


def get_panels_in_bbox(
    min_lon: float,
    min_lat: float,
    max_lon: float,
    max_lat: float,
):
    """
    Return the panels inside a bounding box, each with its latest event.
    """

    query = text(f"""
        SELECT
            {PANEL_COLUMNS},
            latest_event.event_type AS latest_event_type,
            latest_event.created_at AS latest_event_created_at

        FROM panels AS p

        LEFT JOIN LATERAL (
            SELECT
                pe.event_type,
                pe.created_at
            FROM panel_events AS pe
            WHERE pe.panel_id = p.id
            ORDER BY pe.created_at DESC
            LIMIT 1
        ) AS latest_event ON TRUE

        WHERE ST_Intersects(
            p.location,
            ST_MakeEnvelope(
                :min_lon,
                :min_lat,
                :max_lon,
                :max_lat,
                4326
            )
        )
    """)

    with engine.connect() as conn:
        rows = (
            conn.execute(
                query,
                {
                    "min_lon": min_lon,
                    "min_lat": min_lat,
                    "max_lon": max_lon,
                    "max_lat": max_lat,
                },
            )
            .mappings()
            .all()
        )

    return [dict(row) for row in rows]
