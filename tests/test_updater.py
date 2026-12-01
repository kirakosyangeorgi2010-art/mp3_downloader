import subprocess
import sys
import threading

from mp3dl import updater
from mp3dl.settings import Settings


def test_updates_once_a_day(monkeypatch):
    calls = []
    monkeypatch.setattr(updater, "_run_pip", lambda: calls.append(1) or True)
    s = Settings()
    assert updater.maybe_update(s) is True
    assert updater.maybe_update(s) is False
    assert len(calls) == 1


def test_failed_update_is_retried_next_time(monkeypatch):
    monkeypatch.setattr(updater, "_run_pip", lambda: False)
    s = Settings()
    assert updater.maybe_update(s) is False
    assert s.last_ytdlp_update == ""


def test_downloads_wait_while_update_runs(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(updater, "_run_pip", lambda: release.wait(5))
    thread = updater.start_update(Settings())
    assert updater.wait_ready(0.05) is False
    release.set()
    thread.join(5)
    assert updater.wait_ready(0) is True


def test_ready_even_if_update_crashes(monkeypatch):
    def boom():
        raise RuntimeError("x")

    monkeypatch.setattr(updater, "_run_pip", boom)
    updater.start_update(Settings()).join(5)
    assert updater.wait_ready(0) is True


def test_app_start_does_not_import_the_updatable_libraries():
    code = "import sys, mp3dl.__main__; print([m for m in ('yt_dlp', 'ytmusicapi') if m in sys.modules])"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "[]"
