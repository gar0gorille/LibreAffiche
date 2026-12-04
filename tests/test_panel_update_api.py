"""PATCH /panels/{id}: partial update of the place description."""

import pytest

from app.repositories.panel import update_panel


@pytest.fixture
def fake_update(monkeypatch, fake_panel):
    """Replace the repository: record what the API asked to change.

    Returns the dict of received calls so each test can inspect it.
    """
    calls = {}

    def fake_update_panel(panel_id, changes):
        calls["panel_id"] = panel_id
        calls["changes"] = changes
        return {**fake_panel, **changes}

    monkeypatch.setattr("app.api.panel.update_panel", fake_update_panel)
    return calls


def test_patch_sends_only_the_given_fields(client, fake_panel, fake_update):
    response = client.patch(f"/panels/{fake_panel['id']}", json={"status": "GONE"})

    assert response.status_code == 200
    assert response.json()["status"] == "GONE"
    # legality, access... were not sent, so they must not be in the UPDATE.
    assert fake_update["changes"] == {"status": "GONE"}


def test_patch_several_fields(client, fake_panel, fake_update):
    body = {"legality": "TOLERATED", "access": "HARD", "poster_capacity": 6}

    response = client.patch(f"/panels/{fake_panel['id']}", json=body)

    assert response.status_code == 200
    assert fake_update["changes"] == body


def test_patch_enum_values_reach_repository_as_plain_strings(
    client, fake_panel, fake_update
):
    client.patch(f"/panels/{fake_panel['id']}", json={"status": "GONE"})

    assert type(fake_update["changes"]["status"]) is str


def test_patch_null_capacity_clears_it(client, fake_panel, fake_update):
    response = client.patch(
        f"/panels/{fake_panel['id']}", json={"poster_capacity": None}
    )

    assert response.status_code == 200
    assert fake_update["changes"] == {"poster_capacity": None}


def test_patch_empty_body_changes_nothing(client, fake_panel, fake_update):
    response = client.patch(f"/panels/{fake_panel['id']}", json={})

    assert response.status_code == 200
    assert fake_update["changes"] == {}


@pytest.mark.parametrize(
    "body",
    [
        {"status": "DESTROYED"},     # not in PanelStatus
        {"legality": "legal"},       # values are case-sensitive
        {"status": None},            # NOT NULL column
        {"access": None},
        {"poster_capacity": 0},      # must be > 0
        {"poster_capacity": -2},
    ],
)
def test_patch_invalid_values_return_422(client, fake_panel, fake_update, body):
    response = client.patch(f"/panels/{fake_panel['id']}", json=body)

    assert response.status_code == 422
    assert "changes" not in fake_update  # the repository was never called


def test_patch_unknown_panel_returns_404(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.panel.update_panel", lambda panel_id, changes: None
    )

    response = client.patch("/panels/does-not-exist", json={"status": "GONE"})

    assert response.status_code == 404


def test_repository_refuses_non_whitelisted_columns():
    # Raised before any SQL is built, so no database is needed.
    with pytest.raises(ValueError, match="not updatable"):
        update_panel("any-id", {"commune_code": "75056"})
