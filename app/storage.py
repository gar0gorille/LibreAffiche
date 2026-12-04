"""Photo files: check, shrink, clean and save them on disk.

Everything about *where* photos live is in this module. To move them to an
online storage later (S3-compatible), only this file needs to change.
"""

import io
import os
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

# Teach Pillow to read HEIC: the default photo format of iPhones.
register_heif_opener()

# Default: <project>/data/photos, whatever folder the server is started from.
PROJECT_DIR = Path(__file__).resolve().parent.parent
PHOTO_DIR = Path(os.getenv("PHOTO_DIR", PROJECT_DIR / "data" / "photos"))
PHOTO_URL_PREFIX = "/photos"

MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # Raw upload, before compression.
MAX_SIDE_PX = 512                    # Longest side of the stored photo.
WEBP_QUALITY = 55                    # 0-100: lower = smaller, blurrier.

# A tiny file can claim to be a 100000x100000 image and eat all the RAM
# when decoded ("decompression bomb"). Pillow refuses images above this.
Image.MAX_IMAGE_PIXELS = 50_000_000


class InvalidPhotoError(ValueError):
    """The uploaded file is not a usable image."""


def process_photo(data: bytes) -> bytes:
    """Turn any uploaded image into a small, clean WebP.

    1. open it with Pillow: fails if it's not really an image, whatever
       its name or the browser claims;
    2. apply the EXIF orientation: phones store photos sideways plus a
       "rotate me" tag. The tag is about to be removed, so rotate first;
    3. fit it in MAX_SIDE_PX x MAX_SIDE_PX, keeping its proportions;
    4. save as WebP *without* the metadata: no GPS position, date or phone
       model of the person who took it.
    """
    try:
        with Image.open(io.BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image)
            image = image.convert("RGB")  # Drops transparency / odd modes.
            image.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
            output = io.BytesIO()
            # No exif= argument: Pillow writes no metadata at all.
            image.save(output, format="WEBP", quality=WEBP_QUALITY, method=6)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise InvalidPhotoError("Ce fichier n'est pas une image valide") from exc

    return output.getvalue()


def save_photo(data: bytes) -> str:
    """Process and store a photo. Returns its file name."""
    webp = process_photo(data)
    PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    # Random name: can't be guessed, never collides, contains no user text.
    filename = f"{uuid4()}.webp"
    (PHOTO_DIR / filename).write_bytes(webp)
    return filename


def delete_photo(filename: str | None) -> None:
    """Remove a stored photo. Missing files are ignored."""
    if not filename:
        return
    # Path(filename).name keeps only the last part: a value like
    # "../../app/main.py" can never escape PHOTO_DIR.
    (PHOTO_DIR / Path(filename).name).unlink(missing_ok=True)


def photo_url(filename: str | None) -> str | None:
    return f"{PHOTO_URL_PREFIX}/{filename}" if filename else None
