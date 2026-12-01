"""Shared Pillow HEIF decoder registration."""

from threading import Lock

from PIL import Image

_HEIF_LOCK = Lock()


def ensure_heif_support() -> bool:
    """Register the Pillow plugin once when requested, if available."""
    with _HEIF_LOCK:
        if "HEIF" not in Image.OPEN:
            try:
                from pillow_heif import register_heif_opener

                register_heif_opener()
            except (ImportError, OSError):
                return False
        return "HEIF" in Image.OPEN
