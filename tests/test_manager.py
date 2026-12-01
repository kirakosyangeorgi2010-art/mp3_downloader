import threading
from pathlib import Path

import pytest

from mp3dl import downloader, manager as manager_module
from mp3dl.manager import FINISHED, DownloadManager
from mp3dl.models import Collection, TrackMeta
from mp3dl.settings import History, Settings

URL = "https://www.youtube.com/playlist?list=PLabc"
ONE = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def tracks(n=3):
    return [TrackMeta(f"t{i}", ["A"], key=f"yt:{i}") for i in range(n)]


@pytest.fixture
def make(tmp_path, monkeypatch, qapp):
    created = []

    def factory(process, collection=None, fetch=None):
        collection = collection or Collection("My: list", tracks(), False)
        monkeypatch.setattr(manager_module, "fetch_link", fetch or (lambda link: collection))
        monkeypatch.setattr(downloader, "process", process)
        m = DownloadManager(Settings(output_dir=str(tmp_path / "out")), History(tmp_path / "h.json"))
        created.append(m)
        return m

    yield factory
    for m in created:
        m.shutdown()


def ok(meta, out_dir, progress, cancel):
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{meta.title}.mp3"
    path.write_bytes(b"x")
    progress(0.5, "downloading")
    return path


def statuses(m):
    return [job.status for job in m.jobs()]


def wait_done(qtbot, m, count):
    qtbot.waitUntil(lambda: len(m.jobs()) == count and all(j.status in FINISHED for j in m.jobs()), timeout=5000)


def test_manager_isolates_failures(qtbot, make, tmp_path):
    def process(meta, out_dir, progress, cancel):
        if meta.title == "t1":
            raise downloader.DownloadError("Видео недоступно")
        return ok(meta, out_dir, progress, cancel)

    m = make(process)
    summary = []
    m.group_finished.connect(lambda name, good, bad: summary.append((name, good, bad)))
    assert m.submit_url(URL)
    wait_done(qtbot, m, 3)
    assert statuses(m) == ["done", "error", "done"]
    assert m.jobs()[1].message == "Видео недоступно"
    assert m.jobs()[0].out_dir == tmp_path / "out" / "My_ list"
    assert summary == [("My: list", 2, 1)]


def test_retry_after_error(qtbot, make):
    fails = [True]

    def process(meta, out_dir, progress, cancel):
        if fails:
            fails.pop()
            raise downloader.NotFoundError("нет")
        return ok(meta, out_dir, progress, cancel)

    m = make(process, Collection("one", tracks(1), True))
    m.submit_url(ONE)
    wait_done(qtbot, m, 1)
    assert statuses(m) == ["not_found"]
    m.retry(m.jobs()[0].id)
    wait_done(qtbot, m, 1)
    assert statuses(m) == ["done"]


def test_manager_submit_duplicate(qtbot, make):
    release = threading.Event()

    def process(meta, out_dir, progress, cancel):
        release.wait(5)
        return ok(meta, out_dir, progress, cancel)

    m = make(process)
    assert m.submit_url(URL) is True
    assert m.submit_url(URL) is False
    qtbot.waitUntil(lambda: len(m.jobs()) == 3)
    assert m.submit_url(URL) is False  # still downloading
    release.set()
    wait_done(qtbot, m, 3)
    assert m.submit_url(URL) is True  # finished links may be sent again


def test_second_time_is_skipped_from_history(qtbot, make, tmp_path):
    m = make(ok, Collection("one", tracks(1), True))
    m.submit_url(ONE)
    wait_done(qtbot, m, 1)
    assert m.jobs()[0].out_dir == tmp_path / "out"  # single track: no subfolder
    m.submit_url(ONE)
    wait_done(qtbot, m, 2)
    assert statuses(m) == ["done", "skipped"]
    Path(m.jobs()[0].path).unlink()
    m.submit_url(ONE)
    wait_done(qtbot, m, 3)
    assert statuses(m)[-1] == "done"  # deleted file is downloaded again


def test_cancel_running_job(qtbot, make):
    def process(meta, out_dir, progress, cancel):
        cancel.wait(5)
        raise downloader.Cancelled

    m = make(process, Collection("one", tracks(1), True))
    m.submit_url(ONE)
    qtbot.waitUntil(lambda: len(m.jobs()) == 1)
    m.cancel(m.jobs()[0].id)
    assert statuses(m) == ["cancelled"]
    m.clear_finished()
    assert m.jobs() == []


def test_failed_resolve_can_be_resubmitted(qtbot, make):
    def fetch(link):
        raise ConnectionError("connection refused")

    m = make(ok, fetch=fetch)
    errors = []
    m.collection_failed.connect(lambda url, text: errors.append(text))
    assert m.submit_url(ONE)
    qtbot.waitUntil(lambda: bool(errors))
    assert "интернет" in errors[0]
    assert m.submit_url(ONE)


def test_unsupported_link(make):
    assert make(ok).submit_url("https://example.com") is False
