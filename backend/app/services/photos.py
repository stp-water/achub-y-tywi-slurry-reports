"""Photo checks and storage.

- The real file contents are checked (not the file name).
- Every photo is re-saved as JPEG. This removes ALL metadata, including GPS
  location (team decision T8: location is sent separately).
"""
import hashlib
import io
import secrets
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from ..errors import ApiError

register_heif_opener()  # lets Pillow read iPhone HEIC photos

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "HEIF", "HEIC"}
Image.MAX_IMAGE_PIXELS = 60_000_000  # protects against "decompression bomb" files


@dataclass
class SavedPhoto:
    file_name: str
    width: int
    height: int
    size_bytes: int
    sha256: str


def process_and_save(raw: bytes, photo_dir: Path, max_edge_px: int, max_bytes: int) -> SavedPhoto:
    if len(raw) > max_bytes:
        raise ApiError(413, "PHOTO_TOO_LARGE", field="photos")
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = (probe.format or "").upper()
            too_many_pixels = probe.width * probe.height > Image.MAX_IMAGE_PIXELS
            probe.verify()
        if too_many_pixels:
            # Pillow only warns between 1x and 2x this limit, so refuse it here
            raise ApiError(413, "PHOTO_TOO_LARGE", field="photos")
        if fmt not in ALLOWED_FORMATS:
            raise ApiError(400, "PHOTO_TYPE_NOT_ALLOWED", field="photos")
        img = Image.open(io.BytesIO(raw))
        img.load()
    except ApiError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ApiError(400, "PHOTO_TYPE_NOT_ALLOWED", field="photos")

    img = ImageOps.exif_transpose(img)  # keep the picture the right way up
    img = img.convert("RGB")
    img.thumbnail((max_edge_px, max_edge_px))

    out = io.BytesIO()
    img.save(out, "JPEG", quality=85, optimize=True)  # no exif= argument, so no metadata is written
    data = out.getvalue()

    photo_dir.mkdir(parents=True, exist_ok=True)
    file_name = f"{secrets.token_hex(16)}.jpg"
    (photo_dir / file_name).write_bytes(data)
    return SavedPhoto(file_name, img.width, img.height, len(data), hashlib.sha256(data).hexdigest())
