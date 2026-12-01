"""YouTube metadata through yt-dlp."""
from __future__ import annotations

import re

from .links import Link
from .models import Collection, TrackMeta
from .tools import ytdlp_options
from .updater import wait_ready

_NOISE = re.compile(
    r"\s*[(\[【][^()\[\]【】]*\b(official|video|audio|lyrics?|visuali[sz]er|hd|hq|4k|mv|m/v|"
    r"официальн\w*|клип\w*|текст\w*|премьера)\b[^()\[\]【】]*[)\]】]",
    re.I,
)
_TAIL = re.compile(r"\s+[|｜].*$")
_DASH = re.compile(r"\s+[-–—]\s+")


def clean_title(title: str) -> str:
    cleaned = _TAIL.sub("", _NOISE.sub("", title)).strip()
    return cleaned or title.strip()


def video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def meta_from_info(info: dict) -> TrackMeta:
    channel = (info.get("channel") or info.get("uploader") or "").removesuffix(" - Topic").strip()
    artists = info.get("artists") or ([info["artist"]] if info.get("artist") else [])
    title = info.get("track") or ""
    if not title:
        cleaned = clean_title(info.get("title") or info.get("id", ""))
        parts = _DASH.split(cleaned, maxsplit=1)
        if len(parts) == 2:
            artists = artists or [parts[0].strip()]
            title = parts[1].strip()
        else:
            title = cleaned
    if not artists and channel:
        artists = [channel]
    return TrackMeta(
        title=title,
        artists=list(dict.fromkeys(artists)),
        album=info.get("album") or "",
        year=str(info.get("release_year") or ""),
        duration_s=info.get("duration"),
        cover_url=info.get("thumbnail") or "",
        youtube_url=video_url(info["id"]),
        key=f"yt:{info['id']}",
    )


def fetch(link: Link) -> Collection:
    """Single video: full metadata. Playlist: quick flat listing, details come at download time."""
    options = ytdlp_options(noplaylist=link.kind == "yt_video")
    if link.kind == "yt_playlist":
        options["extract_flat"] = "in_playlist"
    wait_ready()
    import yt_dlp

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(link.url, download=False)
    if link.kind == "yt_video":
        meta = meta_from_info(info)
        return Collection(meta.title, [meta], True)
    entries = [
        e for e in info.get("entries") or []
        if e and e.get("id") and e.get("title") not in ("[Private video]", "[Deleted video]")
    ]
    if not entries:
        raise ValueError("Плейлист пуст или закрыт")
    is_album = link.id.startswith("OLAK5uy_")  # YouTube Music album
    name = (info.get("title") or "Плейлист").removeprefix("Album - ")
    tracks = []
    for number, entry in enumerate(entries, 1):
        meta = meta_from_info(entry)
        if is_album:
            meta.album, meta.track_no = name, number
        tracks.append(meta)
    return Collection(name, tracks, False)
