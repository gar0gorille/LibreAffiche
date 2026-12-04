from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.auth import get_optional_user
from app.main import app

FAKE_MEMBER = {
    "id": "00000000-0000-0000-0000-00000000000a",
    "username": "alice",
    "role": "MEMBER",
    "is_active": True,
    "created_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
}
FAKE_ADMIN = {**FAKE_MEMBER, "id": "00000000-0000-0000-0000-00000000000b",
              "username": "bob", "role": "ADMIN"}


def _client_as(user):
    """TestClient where the signed-in user is `user` (None = signed out).

    dependency_overrides replaces a dependency for the whole app: every
    Depends(get_optional_user) receives `user`, without any real session.
    get_current_user and require_admin build on it, so they follow.
    """
    app.dependency_overrides[get_optional_user] = lambda: user
    return TestClient(app)


@pytest.fixture
def client():
    """Signed in as a regular member (most tests)."""
    yield _client_as(FAKE_MEMBER)
    app.dependency_overrides.clear()


@pytest.fixture
def admin_client():
    yield _client_as(FAKE_ADMIN)
    app.dependency_overrides.clear()


@pytest.fixture
def anonymous_client():
    yield _client_as(None)
    app.dependency_overrides.clear()


@pytest.fixture
def fake_panel():
    return {
        "id": "e7abc4fe-02ac-41c2-89bf-a94eaabbcfb5",
        "address": "2 Rue Pierre Loti",
        "address_complement": None,
        "longitude": 2.428689,
        "latitude": 48.728042,
        "surface_m2": 2.0,
        "status": "EXISTS",
        "place_type": "PANEL",
        "legality": "LEGAL",
        "access": "EASY",
        "poster_capacity": 4,
        "source_id": None,
        "source": "user",
        "commune_code": "94003",
        "created_at": datetime(
            2026,
            10,
            2,
            18,
            0,
            tzinfo=timezone.utc,
        ),
        "latest_event_type": "COVERED",
        "latest_event_created_at": datetime(
            2026,
            10,
            2,
            19,
            30,
            tzinfo=timezone.utc,
        ),
    }


@pytest.fixture
def fake_panel_without_event(fake_panel):
    panel = fake_panel.copy()

    panel["id"] = "11111111-1111-1111-1111-111111111111"
    panel["latest_event_type"] = None
    panel["latest_event_created_at"] = None

    return panel
