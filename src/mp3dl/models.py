from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TrackMeta:
    title: str
    artists: list[str] = field(default_factory=list)
    album: str = ""
    track_no: int | None = None
    year: str = ""
    duration_s: float | None = None
    cover_url: str = ""
    youtube_url: str = ""
    key: str = ""  # "yt:<id>" or "sp:<id>"

    @property
    def artist_str(self) -> str:
        return ", ".join(self.artists)

    @property
    def display(self) -> str:
        return f"{self.artist_str} — {self.title}" if self.artists else self.title


@dataclass
class Collection:
    name: str
    tracks: list[TrackMeta]
    is_single: bool
