"""ID3 tags and cover art."""
from __future__ import annotations

import io
from pathlib import Path

from mutagen.id3 import APIC, ID3, TALB, TDRC, TIT2, TPE1, TRCK, ID3NoHeaderError
from PIL import Image

from .models import TrackMeta

MAX_COVER = 1000


def prepare_cover(data: bytes) -> bytes | None:
    """Square JPEG: center-crop 16:9 thumbnails, convert webp. None for unreadable data."""
    try:
        image = Image.open(io.BytesIO(data)).convert("RGB")
    except (OSError, ValueError):
        return None
    side = min(image.size)
    left, top = (image.width - side) // 2, (image.height - side) // 2
    image = image.crop((left, top, left + side, top + side))
    image.thumbnail((MAX_COVER, MAX_COVER))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=92)
    return out.getvalue()


def write_tags(path: Path, meta: TrackMeta, cover: bytes | None) -> None:
    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()
    tags.clear()
    tags.add(TIT2(encoding=1, text=meta.title))
    if meta.artists:
        tags.add(TPE1(encoding=1, text=meta.artist_str))
    if meta.album:
        tags.add(TALB(encoding=1, text=meta.album))
    if meta.track_no:
        tags.add(TRCK(encoding=1, text=str(meta.track_no)))
    if meta.year:
        tags.add(TDRC(encoding=1, text=meta.year))
    if cover:
        tags.add(APIC(encoding=1, mime="image/jpeg", type=3, desc="Cover", data=cover))
    tags.save(path, v2_version=3)
