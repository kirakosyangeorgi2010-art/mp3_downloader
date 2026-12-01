from pathlib import Path

import pytest

from mp3dl import spotify
from mp3dl.models import TrackMeta
from mp3dl.spotify import SpotifyError, parse_embed

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return parse_embed((FIXTURES / name).read_text(encoding="utf-8"))


def test_parse_embed_track():
    c = load("sp_track.html")
    assert c.is_single and len(c.tracks) == 1
    t = c.tracks[0]
    assert t.title == "Never Gonna Give You Up"
    assert t.artists == ["Rick Astley"]
    assert 210 < t.duration_s < 216
    assert t.year == "1987"
    assert t.cover_url.startswith("https://") and "b273" in t.cover_url  # 640px
    assert t.key == "sp:4uLU6hMCjMI75M1A2tKUQC"


def test_parse_embed_playlist():
    c = load("sp_playlist.html")
    assert not c.is_single and len(c.tracks) == 50
    for t in c.tracks:
        assert t.title and t.artists and t.key.startswith("sp:")
        assert not any(chr(160) in a for a in t.artists)
        assert t.album == "" and t.cover_url == ""


def test_parse_embed_album():
    c = load("sp_album.html")
    assert c.name == "The Dark Side of the Moon"
    first = c.tracks[0]
    assert (first.title, first.track_no, first.album) == ("Speak to Me", 1, c.name)
    assert first.cover_url.startswith("https://")


def test_parse_embed_garbage():
    with pytest.raises(SpotifyError):
        parse_embed("<html>nothing</html>")


def test_parse_track_page():
    html = (FIXTURES / "sp_track_page.html").read_text(encoding="utf-8")
    assert spotify.parse_track_page(html) == ("Whenever You Need Somebody", 1, "1987")


def test_parse_track_page_garbage():
    assert spotify.parse_track_page("<html></html>") == ("", None, "")


def test_enrich_fills_album_even_with_cover(monkeypatch):
    monkeypatch.setattr(spotify, "_get_track_page", lambda sp_id: ("Album", 4, "2001"))
    monkeypatch.setattr(spotify, "_get_embed", lambda *a: pytest.fail("cover already known"))
    meta = spotify.enrich(TrackMeta("t", ["a"], cover_url="https://c", key="sp:1"))
    assert (meta.album, meta.track_no, meta.year) == ("Album", 4, "2001")
