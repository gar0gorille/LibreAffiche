"""PUT /panels/{panel_id}/events/{event_id}/photo"""

import io
from datetime import datetime, timezone

import pytest
from PIL import Image

from app import storage

PANEL_ID = "e7abc4fe-02ac-41c2-89bf-a94eaabbcfb5"
EVENT_ID = "e2da61be-cd79-45c0-a776-fbd66fb2911c"
URL = f"/panels/{PANEL_ID}/events/{EVENT_ID}/photo"


@pytest.fixture(autouse=True)
def photo_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "PHOTO_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def fake_set_photo(monkeypatch):
    """Replace the database part; record the file name it received."""
    calls = {}

    def fake(panel_id, event_id, filename):
        calls.update(panel_id=panel_id, event_id=event_id, filename=filename)
        return {
            "event_id": event_id,
            "panel_id": panel_id,
            "created_at": datetime(2026, 12, 4, tzinfo=timezone.utc),
            "event_type": "POSTER_ADDED",
            "comment": None,
            "purpose": "Meeting",
            "photo": filename,
            "source_id": None,
            "source": "user",
        }

    monkeypatch.setattr("app.api.panel_event.set_event_photo", fake)
    return calls


def jpeg_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1200, 900), "purple").save(buffer, format="JPEG")
    return buffer.getvalue()


def upload(client, data: bytes, filename="photo.jpg", content_type="image/jpeg"):
    # files= makes TestClient send multipart/form-data, like a browser form.
    return client.put(URL, files={"photo": (filename, data, content_type)})


def test_upload_stores_a_webp_and_returns_its_url(client, photo_dir, fake_set_photo):
    response = upload(client, jpeg_bytes())

    assert response.status_code == 200
    body = response.json()
    filename = fake_set_photo["filename"]
    assert body["photo_url"] == f"/photos/{filename}"
    assert "photo" not in body  # The raw file name stays internal.
    assert (photo_dir / filename).exists()
    assert fake_set_photo["event_id"] == EVENT_ID


def test_not_an_image_returns_422_and_writes_nothing(client, photo_dir, fake_set_photo):
    response = upload(client, b"MZ\x90\x00 malware.exe", filename="photo.jpg")

    assert response.status_code == 422
    assert list(photo_dir.iterdir()) == []
    assert fake_set_photo == {}  # The database was never touched.


def test_too_large_returns_413(client, monkeypatch, fake_set_photo):
    monkeypatch.setattr("app.api.panel_event.MAX_UPLOAD_BYTES", 100)

    response = upload(client, jpeg_bytes())

    assert response.status_code == 413
    assert fake_set_photo == {}


def test_unknown_event_returns_404_and_removes_the_file(client, photo_dir, monkeypatch):
    monkeypatch.setattr(
        "app.api.panel_event.set_event_photo",
        lambda panel_id, event_id, filename: None,
    )

    response = upload(client, jpeg_bytes())

    assert response.status_code == 404
    assert list(photo_dir.iterdir()) == []  # No orphan file left behind.


def test_missing_file_field_returns_422(client, fake_set_photo):
    response = client.put(URL, data={"something": "else"})

    assert response.status_code == 422


def test_history_exposes_photo_url(client, monkeypatch, fake_panel):
    monkeypatch.setattr("app.api.panel_event.get_panel", lambda panel_id: fake_panel)
    monkeypatch.setattr(
        "app.api.panel_event.get_panel_history",
        lambda panel_id: [{
            "event_id": EVENT_ID,
            "panel_id": PANEL_ID,
            "created_at": datetime(2026, 12, 4, tzinfo=timezone.utc),
            "event_type": "COVERED",
            "comment": None,
            "purpose": None,
            "photo": "abc.webp",
            "source_id": None,
            "source": "user",
        }],
    )

    response = client.get(f"/panels/{PANEL_ID}/events/")

    assert response.json()[0]["photo_url"] == "/photos/abc.webp"
