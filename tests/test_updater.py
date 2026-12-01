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
