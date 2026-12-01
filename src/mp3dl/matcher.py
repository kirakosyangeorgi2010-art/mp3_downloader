"""Pick the YouTube Music result that matches a Spotify track."""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from .models import TrackMeta
from .tools import ytdlp_options
from .updater import wait_ready

log = logging.getLogger(__name__)
MAX_DURATION_DIFF = 7
THRESHOLD = 0.55
_VERSION_WORDS = ("live", "remix", "cover", "karaoke", "instrumental", "sped up", "slowed", "8d",
                  "nightcore", "acoustic", "reverb")
_BRACKETS = re.compile(r"[(\[][^()\[\]]*[)\]]")
_DASH = re.compile(r"\s+[-–—]\s+")
_FEAT = re.compile(r"\b(feat|ft)[.]?\s.*$")


@dataclass
class Candidate:
    video_id: str
    title: str
    artists: list[str]
    duration_s: float | None
    album: str
    is_song: bool


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold().replace("ё", "е")
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def _base_title(text: str) -> str:
    """Title without brackets, "feat." and " - Remastered 2011" style suffixes."""
    text = _BRACKETS.sub(" ", text.casefold())
    text = _FEAT.sub("", _DASH.split(text)[0])
    return _norm(text)


def _has_word(text: str, word: str) -> bool:
    return f" {word} " in f" {_norm(text)} "


def score(meta: TrackMeta, c: Candidate) -> float:
    if meta.duration_s and c.duration_s and abs(meta.duration_s - c.duration_s) > MAX_DURATION_DIFF:
        return 0.0

    wanted = _base_title(meta.title) or _norm(meta.title)
    got_title = c.title
    parts = _DASH.split(c.title, maxsplit=1)
    wanted_artists = [_norm(a) for a in meta.artists]
    # videos are often titled "Artist - Song"
    if len(parts) == 2 and any(a and a in _norm(parts[0]) for a in wanted_artists):
        got_title = parts[1]
    title_score = SequenceMatcher(None, wanted, _base_title(got_title) or _norm(got_title)).ratio()

    haystack = _norm(" ".join(c.artists) + " " + c.title)
    hits = [a for a in wanted_artists if a and a in haystack]
    artist_score = 0.0
    if hits:
        artist_score = 1.0 if wanted_artists[0] in hits else 0.7
    elif wanted_artists and c.artists:
        artist_score = max(SequenceMatcher(None, wanted_artists[0], _norm(a)).ratio() for a in c.artists)
        artist_score = artist_score if artist_score > 0.8 else 0.0

    if title_score < 0.5:
        return 0.0
    total = 0.55 * title_score + 0.35 * artist_score + (0.1 if c.is_song else 0.0)
    if meta.duration_s and c.duration_s:
        total -= 0.01 * abs(meta.duration_s - c.duration_s)
    for word in _VERSION_WORDS:
        if _has_word(c.title, word) != _has_word(meta.title, word):
            total -= 0.3
    # a title match alone is not enough when the artist is clearly someone else
    if not artist_score:
        total -= 0.15
    return max(0.0, min(1.0, total))


def pick_best(meta: TrackMeta, cands: list[Candidate]) -> Candidate | None:
    scored = [(score(meta, c), -i, c) for i, c in enumerate(cands)]
    if not scored:
        return None
    best_score, _, best = max(scored, key=lambda item: item[:2])
    return best if best_score >= THRESHOLD else None


def _to_candidates(results: list[dict], is_song: bool) -> list[Candidate]:
    return [
        Candidate(
            video_id=r["videoId"],
            title=r.get("title") or "",
            artists=[a["name"] for a in r.get("artists") or [] if a.get("name")],
            duration_s=r.get("duration_seconds"),
            album=(r.get("album") or {}).get("name", ""),
            is_song=is_song,
        )
        for r in results
        if r.get("videoId")
    ]


def _search_music(query: str, kind: str) -> list[dict]:
    wait_ready()
    from ytmusicapi import YTMusic

    return YTMusic().search(query, filter=kind, limit=10)


def _search_youtube(query: str) -> list[dict]:
    wait_ready()
    import yt_dlp

    with yt_dlp.YoutubeDL(ytdlp_options(extract_flat=True)) as ydl:
        return ydl.extract_info(f"ytsearch10:{query}", download=False).get("entries") or []


def _from_youtube(entries: list[dict]) -> list[Candidate]:
    cands = []
    for e in entries:
        if not e or not e.get("id"):
            continue
        channel = e.get("channel") or e.get("uploader") or ""
        title = e.get("title") or ""
        # "- Topic" channels and "Official Audio" uploads carry the studio version
        is_song = channel.endswith(" - Topic") or "official audio" in title.casefold()
        cands.append(Candidate(e["id"], title, [channel.removesuffix(" - Topic")], e.get("duration"), "", is_song))
    return cands


def find_on_youtube(meta: TrackMeta) -> Candidate | None:
    """YouTube Music first; plain YouTube search when it has nothing (it is unavailable in some regions)."""
    query = f"{meta.artist_str} {meta.title}"
    for kind, is_song in (("songs", True), ("videos", False)):
        try:
            results = _search_music(query, kind)
        except Exception as exc:  # unofficial API: any layout change surfaces here
            log.warning("YouTube Music search failed: %r", exc)
            break
        best = pick_best(meta, _to_candidates(results, is_song))
        if best:
            return best
    for text in (query, f"{query} audio"):
        best = pick_best(meta, _from_youtube(_search_youtube(text)))
        if best:
            return best
    return None
