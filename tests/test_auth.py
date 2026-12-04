"""Sign-in, sign-up, sessions and permissions (no database: repos are mocked)."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.user import InvalidInvitationError, UsernameTakenError
from app.security import (
    generate_invitation_code,
    hash_password,
    normalize_invitation_code,
    verify_password,
)

NOW = datetime(2026, 12, 4, tzinfo=timezone.utc)
ALICE = {"id": "u-alice", "username": "Alice", "role": "MEMBER",
         "is_active": True, "created_at": NOW}


# ---------------------------------------------------------------- security
def test_password_is_hashed_not_stored():
    hashed = hash_password("correct horse")

    assert "correct horse" not in hashed
    assert hashed.startswith("$argon2id$")
    assert hash_password("correct horse") != hashed  # Random salt each time.
    assert verify_password("correct horse", hashed)
    assert not verify_password("wrong", hashed)


def test_unknown_user_check_fails_safely():
    assert not verify_password("anything", None)
    assert not verify_password("anything", "not-a-hash")


def test_invitation_codes():
    code = generate_invitation_code()

    assert len(code) == 9 and code[4] == "-"
    assert not set(code) & set("01ILO")             # No ambiguous characters.
    assert generate_invitation_code() != code
    assert normalize_invitation_code(" k7p2xq9m ") == "K7P2-XQ9M"
    assert normalize_invitation_code("k7p2 xq9m") == "K7P2-XQ9M"


# ------------------------------------------------- real sessions (cookies)
@pytest.fixture
def real_client(monkeypatch):
    """No dependency override: the real session cookie is used."""
    app.dependency_overrides.clear()
    users = {"u-alice": ALICE}
    monkeypatch.setattr("app.auth.get_user", lambda user_id: users.get(user_id))
    monkeypatch.setattr(
        "app.api.auth.get_user_for_login",
        lambda username: {**ALICE, "password_hash": hash_password("secret123")}
        if username.lower() == "alice" else None,
    )
    return TestClient(app), users


def test_signed_out_is_refused_everywhere(real_client):
    client, _ = real_client

    assert client.get("/panels/?min_lon=3&min_lat=50&max_lon=3.1&max_lat=50.1").status_code == 401
    assert client.post("/panels/x/events/", json={"event_type": "COVERED"}).status_code == 401
    assert client.get("/communes/?lon=3&lat=50").status_code == 401
    assert client.get("/photos/abc.webp").status_code == 401
    assert client.get("/auth/me").status_code == 401
    assert client.get("/admin/users").status_code == 401


def test_map_page_redirects_to_login(real_client):
    client, _ = real_client

    response = client.get("/", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert client.get("/login").status_code == 200


def test_login_sets_a_session_then_logout_clears_it(real_client):
    client, _ = real_client

    response = client.post("/auth/login", json={"username": "ALICE", "password": "secret123"})
    assert response.status_code == 200
    assert "password_hash" not in response.json()
    cookie = response.headers["set-cookie"]
    assert "httponly" in cookie.lower() and "samesite=lax" in cookie.lower()

    assert client.get("/auth/me").json()["username"] == "Alice"
    assert client.get("/", follow_redirects=False).status_code == 200
    assert client.get("/login", follow_redirects=False).status_code == 303  # Already in.

    assert client.post("/auth/logout").status_code == 204
    assert client.get("/auth/me").status_code == 401


@pytest.mark.parametrize("username, password", [
    ("alice", "wrong-password"),
    ("nobody", "secret123"),
])
def test_bad_credentials_same_message(real_client, username, password):
    client, _ = real_client

    response = client.post("/auth/login", json={"username": username, "password": password})

    assert response.status_code == 401
    assert response.json()["detail"] == "Identifiant ou mot de passe incorrect"


def test_deactivated_account_loses_access_immediately(real_client):
    client, users = real_client
    client.post("/auth/login", json={"username": "alice", "password": "secret123"})
    assert client.get("/auth/me").status_code == 200

    users["u-alice"] = {**ALICE, "is_active": False}  # An admin deactivates her.

    assert client.get("/auth/me").status_code == 401


def test_tampered_cookie_is_ignored(real_client):
    client, _ = real_client
    client.cookies.set("libreaffiche_session", "eyJ1c2VyX2lkIjogInUtYWxpY2UifQ==.fake.signature")

    assert client.get("/auth/me").status_code == 401


# ------------------------------------------------------------- register
def test_register_with_valid_code(anonymous_client, monkeypatch):
    received = {}

    def fake_register(code, username, password_hash):
        received.update(code=code, username=username, password_hash=password_hash)
        return {**ALICE, "username": username}

    monkeypatch.setattr("app.api.auth.register_with_invitation", fake_register)

    response = anonymous_client.post(
        "/auth/register",
        json={"code": "k7p2 xq9m", "username": "Alice", "password": "secret123"},
    )

    assert response.status_code == 201
    assert received["code"] == "K7P2-XQ9M"              # Normalized.
    assert received["password_hash"].startswith("$argon2id$")


@pytest.mark.parametrize("error, status", [
    (InvalidInvitationError("x"), 400),
    (UsernameTakenError("x"), 409),
])
def test_register_errors(anonymous_client, monkeypatch, error, status):
    def fail(**kwargs):
        raise error

    monkeypatch.setattr("app.api.auth.register_with_invitation", fail)

    response = anonymous_client.post(
        "/auth/register",
        json={"code": "K7P2-XQ9M", "username": "Alice", "password": "secret123"},
    )
    assert response.status_code == status


@pytest.mark.parametrize("body", [
    {"code": "K7P2-XQ9M", "username": "Al", "password": "secret123"},          # Too short.
    {"code": "K7P2-XQ9M", "username": "Alice Smith", "password": "secret123"}, # Space.
    {"code": "K7P2-XQ9M", "username": "a@b.fr", "password": "secret123"},      # "@".
    {"code": "K7P2-XQ9M", "username": "Alice", "password": "short"},           # < 8.
    {"code": "K7P2-XQ9M", "username": "Alice", "password": "x" * 200},         # Huge.
])
def test_register_validation(anonymous_client, body):
    assert anonymous_client.post("/auth/register", json=body).status_code == 422


# ---------------------------------------------------------------- admin
def test_member_cannot_use_admin_routes(client):
    assert client.get("/admin/users").status_code == 403
    assert client.post("/admin/invitations").status_code == 403


def test_admin_creates_invitation(admin_client, monkeypatch):
    monkeypatch.setattr(
        "app.api.admin.create_invitation",
        lambda created_by: {"code": "K7P2-XQ9M", "created_at": NOW, "expires_at": NOW},
    )

    response = admin_client.post("/admin/invitations")

    assert response.status_code == 201
    assert response.json()["code"] == "K7P2-XQ9M"
    assert response.json()["created_by"] == "bob"


def test_last_admin_cannot_be_demoted(admin_client, monkeypatch):
    target = {**ALICE, "id": "u-admin", "role": "ADMIN"}
    monkeypatch.setattr("app.api.admin.get_user", lambda user_id: target)
    monkeypatch.setattr("app.api.admin.count_active_admins", lambda: 1)

    response = admin_client.patch("/admin/users/u-admin", json={"role": "MEMBER"})

    assert response.status_code == 409


def test_admin_promotes_a_member(admin_client, monkeypatch):
    monkeypatch.setattr("app.api.admin.get_user", lambda user_id: ALICE)
    monkeypatch.setattr(
        "app.api.admin.update_user",
        lambda user_id, changes: {**ALICE, **changes},
    )

    response = admin_client.patch("/admin/users/u-alice", json={"role": "ADMIN"})

    assert response.status_code == 200
    assert response.json()["role"] == "ADMIN"


def test_events_record_their_author(client, monkeypatch, fake_panel):
    received = {}
    monkeypatch.setattr("app.api.panel_event.get_panel", lambda panel_id: fake_panel)

    def fake_add(**kwargs):
        received.update(kwargs)
        return {"event_id": "e1", "panel_id": "p1", "created_at": NOW,
                "event_type": "COVERED", "comment": None, "purpose": None,
                "photo": None, "user_id": kwargs["user_id"],
                "source_id": None, "source": "user"}

    monkeypatch.setattr("app.api.panel_event.add_panel_event", fake_add)

    response = client.post("/panels/p1/events/", json={"event_type": "COVERED"})

    assert received["user_id"] == "00000000-0000-0000-0000-00000000000a"
    assert response.json()["author"] == "alice"
