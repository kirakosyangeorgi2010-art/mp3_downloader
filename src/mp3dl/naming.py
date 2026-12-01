import re

from .models import TrackMeta

MAX_NAME = 150
_ILLEGAL = re.compile("[" + re.escape(chr(92) + '/:*?"<>|') + r"\x00-\x1f]")
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def _clean(text: str, limit: int) -> str:
    text = _ILLEGAL.sub("_", text).strip()
    text = text[:limit].rstrip(" .")  # Windows drops trailing dots and spaces
    if text.split(".")[0].upper() in _RESERVED:
        text = "_" + text
    return text


def safe_filename(meta: TrackMeta) -> str:
    stem = f"{meta.artist_str} - {meta.title}" if meta.artists else meta.title
    return (_clean(stem, MAX_NAME - 4) or "track") + ".mp3"


def safe_dirname(name: str) -> str:
    return _clean(name, 100) or "Без названия"
