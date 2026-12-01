"""Spotify metadata from the public embed pages (no API keys, no audio)."""
from __future__ import annotations

import json
import re

import requests

from .links import Link
from .models import Collection, TrackMeta

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
EMBED_LIMIT = 100  # the embed page lists at most this many tracks
_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


class SpotifyError(Exception):
    pass


def _largest_image(entity: dict) -> str:
    images = (entity.get("visualIdentity") or {}).get("image") or (entity.get("coverArt") or {}).get("sources") or []
    if not images:
        return ""
    best = max(images, key=lambda i: i.get("maxWidth") or i.get("width") or 0)
    return best.get("url", "")


def _split_artists(subtitle: str) -> list[str]:
    # Spotify joins artists with comma + non-breaking space
    return [a.strip() for a in (subtitle or "").split("," + chr(160)) if a.strip()]


def _sp_id(uri: str) -> str:
    return uri.rsplit(":", 1)[-1]


def parse_embed(html: str) -> Collection:
    match = _DATA.search(html)
    try:
        entity = json.loads(match.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
        kind = entity["type"]
        name = entity.get("name") or entity.get("title") or ""
        cover = _largest_image(entity)
        year = ((entity.get("releaseDate") or {}).get("isoString") or "")[:4]
        if kind == "track":
            track = TrackMeta(
                title=name,
                artists=[a["name"] for a in entity.get("artists") or []],
                year=year,
                duration_s=(entity.get("duration") or 0) / 1000 or None,
                cover_url=cover,
                key=f"sp:{_sp_id(entity['uri'])}",
            )
            return Collection(name, [track], True)

        is_album = kind == "album"
        tracks = []
        for item in entity.get("trackList") or []:
            if item.get("entityType", "track") != "track":
                continue  # podcast episodes
            tracks.append(TrackMeta(
                title=item["title"],
                artists=_split_artists(item.get("subtitle", "")),
                album=name if is_album else "",
                track_no=len(tracks) + 1 if is_album else None,
                year=year if is_album else "",
                duration_s=(item.get("duration") or 0) / 1000 or None,
                cover_url=cover if is_album else "",
                key=f"sp:{_sp_id(item['uri'])}",
            ))
        return Collection(name, tracks, False)
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise SpotifyError("Spotify не отдал данные по этой ссылке (приватный плейлист или удалено)") from exc


def _get_embed(kind: str, sp_id: str) -> Collection:
    response = requests.get(
        f"https://open.spotify.com/embed/{kind}/{sp_id}",
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    response.raise_for_status()
    response.encoding = "utf-8"
    return parse_embed(response.text)


def fetch(link: Link) -> Collection:
    collection = _get_embed(link.kind.removeprefix("sp_"), link.id)
    if not collection.tracks:
        raise SpotifyError("В этой ссылке Spotify нет треков")
    return collection


def enrich(meta: TrackMeta) -> TrackMeta:
    """Fill cover and year for playlist tracks. Best effort: never raises."""
    if meta.cover_url or not meta.key.startswith("sp:"):
        return meta
    try:
        full = _get_embed("track", meta.key[3:]).tracks[0]
    except (requests.RequestException, SpotifyError, IndexError):
        return meta
    meta.cover_url = full.cover_url
    meta.year = meta.year or full.year
    meta.artists = full.artists or meta.artists
    return meta
