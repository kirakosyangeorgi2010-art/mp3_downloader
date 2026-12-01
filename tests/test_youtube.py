import pytest

from mp3dl.youtube import clean_title, meta_from_info


@pytest.mark.parametrize("raw,expected", [
    ("Rick Astley - Never Gonna Give You Up (Official Music Video)", "Rick Astley - Never Gonna Give You Up"),
    ("Song [Official Audio]", "Song"),
    ("Song (Lyrics) | Some Channel", "Song"),
    ("Song (HD) (Official Video)", "Song"),
    ("Песня (Официальный клип)", "Песня"),
    ("Song (Remix)", "Song (Remix)"),
    ("Song (feat. Someone)", "Song (feat. Someone)"),
    ("(Official Video)", "(Official Video)"),
])
def test_clean_title(raw, expected):
    assert clean_title(raw) == expected


def test_meta_from_info_music():
    m = meta_from_info({"id": "x", "title": "t", "track": "Song", "artists": ["A"], "album": "Al", "duration": 10})
    assert (m.title, m.artists, m.album, m.duration_s) == ("Song", ["A"], "Al", 10)
    assert m.key == "yt:x" and m.youtube_url.endswith("v=x")


def test_meta_from_info_plain():
    m = meta_from_info({"id": "x", "title": "Artist - Song (Official Video)", "uploader": "Chan"})
    assert (m.artists, m.title) == (["Artist"], "Song")


def test_meta_from_info_topic():
    m = meta_from_info({"id": "x", "title": "Song", "uploader": "Artist - Topic"})
    assert (m.artists, m.title) == (["Artist"], "Song")


def test_meta_from_info_cover_and_year():
    m = meta_from_info({"id": "x", "title": "t", "thumbnail": "https://i/x.jpg", "release_year": 1999})
    assert (m.cover_url, m.year) == ("https://i/x.jpg", "1999")
