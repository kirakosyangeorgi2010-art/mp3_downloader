from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, urlparse

LinkKind = Literal["yt_video", "yt_playlist", "sp_track", "sp_album", "sp_playlist"]

_YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_LIST_ID = re.compile(r"^[A-Za-z0-9_-]+$")
_SP_ID = re.compile(r"^[A-Za-z0-9]{22}$")
_CANDIDATE = re.compile(
    r"(?:spotify:(?:track|album|playlist):[A-Za-z0-9]+)"
    r"|(?:(?:https?://)?(?:[\w-]+[.])*(?:youtube[.]com|youtu[.]be|spotify[.]com)/[^\s<>\"']*)"
)


@dataclass(frozen=True)
class Link:
    kind: LinkKind
    id: str
    url: str


def _video(video_id: str) -> Link | None:
    if not _VIDEO_ID.match(video_id):
        return None
    return Link("yt_video", video_id, f"https://www.youtube.com/watch?v={video_id}")


def _spotify(kind: str, sp_id: str) -> Link | None:
    if kind not in ("track", "album", "playlist") or not _SP_ID.match(sp_id):
        return None
    return Link(f"sp_{kind}", sp_id, f"https://open.spotify.com/{kind}/{sp_id}")


def classify(url: str) -> Link | None:
    url = url.strip()
    if url.startswith("spotify:"):
        parts = url.split(":")
        return _spotify(parts[1], parts[2]) if len(parts) == 3 else None
    if "://" not in url:
        url = "https://" + url
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return None
    parts = [p for p in parsed.path.split("/") if p]
    query = parse_qs(parsed.query)

    if host == "youtu.be":
        return _video(parts[0]) if parts else None
    if host in _YT_HOSTS:
        if parts == ["watch"]:
            return _video(query.get("v", [""])[0])
        if parts == ["playlist"]:
            list_id = query.get("list", [""])[0]
            if _LIST_ID.match(list_id):
                return Link("yt_playlist", list_id, f"https://www.youtube.com/playlist?list={list_id}")
            return None
        if len(parts) == 2 and parts[0] in ("shorts", "live", "embed"):
            return _video(parts[1])
        return None
    if host == "open.spotify.com":
        parts = [p for p in parts if not p.startswith("intl-") and p != "embed"]
        return _spotify(parts[0], parts[1]) if len(parts) == 2 else None
    return None


def extract_links(text: str) -> list[Link]:
    found: dict[str, Link] = {}
    for match in _CANDIDATE.finditer(text):
        link = classify(match.group(0).rstrip(".,;:!?)]}"))
        if link:
            found.setdefault(link.url, link)
    return list(found.values())
