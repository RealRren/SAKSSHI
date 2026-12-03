"""Read capture metadata at upload time.

Browsers usually strip EXIF, so `capture_time_missing` is common; that is an
honest result, not an error.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

EXIF_DATETIME_ORIGINAL = 36867  # DateTimeOriginal
EXIF_DATETIME = 306  # DateTime


def image_capture_time(path: str | Path) -> str | None:
    """EXIF DateTimeOriginal (or DateTime) as stored, or None when absent."""
    try:
        with Image.open(path) as image:
            exif = image.getexif()
    except (OSError, ValueError):
        return None
    for tag in (EXIF_DATETIME_ORIGINAL, EXIF_DATETIME):
        value = exif.get(tag)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None
