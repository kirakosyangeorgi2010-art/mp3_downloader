import pytest

from mp3dl.links import classify, extract_links

VID = "dQw4w9WgXcQ"
SP = "4uLU6hMCjMI75M1A2tKUQC"


@pytest.mark.parametrize("url", [
    f"https://www.youtube.com/watch?v={VID}&list=PLx&index=3",
    f"https://youtu.be/{VID}?si=abc",
    f"https://youtube.com/shorts/{VID}",
    f"https://music.youtube.com/watch?v={VID}",
    f"m.youtube.com/watch?v={VID}",
])
def test_youtube_video(url):
    link = classify(url)
    assert (link.kind, link.id) == ("yt_video", VID)
    assert link.url == f"https://www.youtube.com/watch?v={VID}"


@pytest.mark.parametrize("url,list_id", [
    ("https://www.youtube.com/playlist?list=PLabc", "PLabc"),
    ("https://music.youtube.com/playlist?list=OLAK5uy_x", "OLAK5uy_x"),
])
def test_youtube_playlist(url, list_id):
    link = classify(url)
    assert (link.kind, link.id) == ("yt_playlist", list_id)


@pytest.mark.parametrize("url,kind", [
    (f"https://open.spotify.com/track/{SP}?si=x", "sp_track"),
    (f"https://open.spotify.com/intl-ru/track/{SP}", "sp_track"),
    (f"https://open.spotify.com/album/{SP}", "sp_album"),
    (f"https://open.spotify.com/playlist/{SP}", "sp_playlist"),
    (f"spotify:track:{SP}", "sp_track"),
])
def test_spotify(url, kind):
    link = classify(url)
    assert (link.kind, link.id) == (kind, SP)


@pytest.mark.parametrize("url", [
    "https://example.com",
    "hello",
    "",
    f"https://open.spotify.com/artist/{SP}",
    f"https://notyoutube.com/watch?v={VID}",
    "https://www.youtube.com/watch?v=short",
    "https://www.youtube.com/@channel",
    "http://[broken",
])
def test_unsupported(url):
    assert classify(url) is None


def test_extract_links_dedups_and_keeps_order():
    text = f"смотри https://youtu.be/{VID}, и https://youtu.be/{VID}?si=1\nspotify:track:{SP}."
    assert [link.kind for link in extract_links(text)] == ["yt_video", "sp_track"]


def test_extract_links_plain_text():
    assert extract_links("просто текст без ссылок") == []
