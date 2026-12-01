import threading
from pathlib import Path

import pytest
from mutagen.mp3 import MP3

from mp3dl import downloader
from mp3dl.models import TrackMeta
from mp3dl.tools import find_tool


def noop(fraction, status):
    pass


def test_find_tools():
    assert Path(find_tool("ffmpeg")).exists()
    assert Path(find_tool("deno")).exists()


def test_find_missing_tool():
    with pytest.raises(RuntimeError):
        find_tool("definitely-not-a-tool")


def test_spotify_not_found(tmp_path, monkeypatch):
    monkeypatch.setattr(downloader.spotify, "enrich", lambda meta: meta)
    monkeypatch.setattr(downloader.matcher, "find_on_youtube", lambda meta: None)
    with pytest.raises(downloader.NotFoundError):
        downloader.process(TrackMeta("S", ["A"], key="sp:1"), tmp_path, noop, threading.Event())


def test_cancel_before_start(tmp_path):
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(downloader.Cancelled):
        downloader.process(TrackMeta("S", ["A"], key="sp:1"), tmp_path, noop, cancel)


@pytest.mark.parametrize("raw,part", [
    ("ERROR: Sign in to confirm your age", "возраст"),
    ("ERROR: Private video", "Приватное"),
    ("ERROR: Video unavailable", "недоступно"),
    ("ERROR: [youtube] aaaaaaaaaaa: This video is unavailable", "Видео недоступно"),
    ("ERROR: [youtube] abc: Something new", "Something new"),
    ("ERROR: <urlopen error [Errno 11001] getaddrinfo failed>", "интернет"),
])
def test_friendly_error(raw, part):
    assert part in downloader.friendly_error(raw)
    assert "[youtube]" not in downloader.friendly_error(raw)


@pytest.mark.network
def test_process_youtube_live(tmp_path):
    url = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
    meta = TrackMeta("x", youtube_url=url, key="yt:jNQXAC9IVRw")
    out = tmp_path / "out"
    seen = []
    path = downloader.process(meta, out, lambda f, s: seen.append(f), threading.Event())
    audio = MP3(path)
    assert audio.info.bitrate == 320000
    assert str(audio.tags["TIT2"]) == meta.title != "x"
    assert audio.tags.getall("APIC")
    assert seen[-1] == 1.0
    assert list(out.iterdir()) == [path]


@pytest.mark.network
def test_process_spotify_live(tmp_path):
    meta = TrackMeta("Never Gonna Give You Up", ["Rick Astley"], duration_s=213.5,
                     key="sp:4uLU6hMCjMI75M1A2tKUQC")
    path = downloader.process(meta, tmp_path / "out", noop, threading.Event())
    audio = MP3(path)
    assert abs(audio.info.length - 213.5) < 8
    assert path.name == "Rick Astley - Never Gonna Give You Up.mp3"
    assert audio.tags.getall("APIC")
