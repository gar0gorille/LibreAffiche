"""Photo processing (app/storage.py), with real images built in memory."""

import io

import pytest
from PIL import Image

from app import storage

ORIENTATION = 0x0112  # EXIF tag: how the phone was held.
GPS_IFD = 0x8825      # EXIF block holding the GPS position.


@pytest.fixture(autouse=True)
def photo_dir(tmp_path, monkeypatch):
    """Write photos in a temporary folder, deleted after each test."""
    monkeypatch.setattr(storage, "PHOTO_DIR", tmp_path)
    return tmp_path


def phone_photo(width=2000, height=1000, orientation=6) -> bytes:
    """A JPEG like a phone makes: big, rotation tag and GPS position.

    orientation=6 means "rotate 90° clockwise to display".
    """
    image = Image.new("RGB", (width, height), "red")
    exif = Image.Exif()
    exif[ORIENTATION] = orientation
    gps = exif.get_ifd(GPS_IFD)
    gps[1] = "N"                    # GPSLatitudeRef
    gps[2] = (50.0, 41.0, 24.0)     # GPSLatitude: 50°41'24"
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()


def test_fixture_photo_really_contains_gps():
    # Sanity check: otherwise the "GPS removed" test would prove nothing.
    with Image.open(io.BytesIO(phone_photo())) as image:
        assert image.getexif().get_ifd(GPS_IFD)


def test_photo_is_small_webp_without_metadata():
    result = storage.process_photo(phone_photo())

    with Image.open(io.BytesIO(result)) as image:
        assert image.format == "WEBP"
        assert max(image.size) == storage.MAX_SIDE_PX
        assert not image.getexif()            # No GPS, no orientation...
        assert "exif" not in image.info
    assert len(result) < 50_000                # Well compressed.


def test_rotation_is_applied_before_metadata_is_removed():
    # 2000x1000 stored sideways (orientation 6): displayed as 1000x2000.
    result = storage.process_photo(phone_photo(2000, 1000, orientation=6))

    with Image.open(io.BytesIO(result)) as image:
        assert image.size == (256, 512)        # Portrait, as on the phone.


def test_small_photo_is_not_enlarged():
    image = Image.new("RGB", (300, 200), "blue")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    with Image.open(io.BytesIO(storage.process_photo(buffer.getvalue()))) as result:
        assert result.size == (300, 200)


def test_png_with_transparency_is_accepted():
    image = Image.new("RGBA", (100, 100), (255, 0, 0, 0))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    assert storage.process_photo(buffer.getvalue())


@pytest.mark.parametrize("data", [b"", b"not an image", b"%PDF-1.4 fake pdf"])
def test_not_an_image_is_refused(data):
    with pytest.raises(storage.InvalidPhotoError):
        storage.process_photo(data)


def test_save_then_delete(photo_dir):
    filename = storage.save_photo(phone_photo())

    assert filename.endswith(".webp")
    assert (photo_dir / filename).exists()

    storage.delete_photo(filename)
    assert not (photo_dir / filename).exists()


def test_delete_cannot_escape_the_photo_folder(tmp_path, monkeypatch):
    photos = tmp_path / "photos"
    photos.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("keep me")
    monkeypatch.setattr(storage, "PHOTO_DIR", photos)

    storage.delete_photo("../secret.txt")

    assert secret.exists()


def test_photo_url():
    assert storage.photo_url("abc.webp") == "/photos/abc.webp"
    assert storage.photo_url(None) is None
