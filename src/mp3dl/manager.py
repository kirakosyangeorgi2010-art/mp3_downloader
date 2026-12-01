"""Download queue. All job state lives in the GUI thread; workers only post messages to it."""
from __future__ import annotations

import itertools
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThreadPool, Signal

from . import downloader, spotify, youtube
from .links import Link, classify
from .models import Collection, TrackMeta
from .naming import safe_dirname
from .settings import History, Settings

log = logging.getLogger(__name__)
PARALLEL = 3
ACTIVE = ("queued", "searching", "downloading", "converting")
FINISHED = ("done", "skipped", "not_found", "error", "cancelled")
RETRYABLE = ("not_found", "error", "cancelled")


@dataclass
class Job:
    id: int
    meta: TrackMeta
    out_dir: Path
    group: str
    group_id: int
    url: str
    status: str = "queued"
    progress: float = 0.0
    message: str = ""
    path: Path | None = None
    cancel: threading.Event = field(default_factory=threading.Event)


def fetch_link(link: Link) -> Collection:
    return (spotify if link.kind.startswith("sp_") else youtube).fetch(link)


def _copy(meta: TrackMeta) -> TrackMeta:
    return replace(meta, artists=list(meta.artists))


class DownloadManager(QObject):
    job_added = Signal(object)
    job_updated = Signal(object)
    job_removed = Signal(int)
    collection_resolving = Signal(str)
    collection_resolved = Signal(str, str, int)
    collection_failed = Signal(str, str)
    group_finished = Signal(str, int, int)  # name, ok, failed
    notice = Signal(str)
    _post = Signal(object)

    def __init__(self, settings: Settings, history: History, parent: QObject | None = None):
        super().__init__(parent)
        self.settings = settings
        self.history = history
        self._jobs: dict[int, Job] = {}
        self._ids = itertools.count(1)
        self._resolving: set[str] = set()
        self._open_groups: dict[int, str] = {}
        self._closed = False
        self._resolve_pool = QThreadPool(self)
        self._resolve_pool.setMaxThreadCount(2)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(PARALLEL)
        self._post.connect(self._run_posted, Qt.ConnectionType.QueuedConnection)

    def jobs(self) -> list[Job]:
        return list(self._jobs.values())

    def active_count(self) -> int:
        return sum(job.status in ACTIVE for job in self._jobs.values())

    # ---- commands (GUI thread) ----

    def submit_url(self, url: str) -> bool:
        link = classify(url)
        if not link or link.url in self._resolving:
            return False
        if any(job.url == link.url and job.status in ACTIVE for job in self._jobs.values()):
            return False
        self._resolving.add(link.url)
        self.collection_resolving.emit(link.url)

        def resolve():
            try:
                collection = fetch_link(link)
            except Exception as exc:
                log.exception("cannot read %s", link.url)
                text = downloader.friendly_error(str(exc))
                self._send(lambda: self._resolve_failed(link, text))
            else:
                self._send(lambda: self._resolved(link, collection))

        self._resolve_pool.start(resolve)
        return True

    def retry(self, job_id: int) -> None:
        job = self._jobs.get(job_id)
        if job and job.status in RETRYABLE:
            job.cancel = threading.Event()
            job.status, job.progress, job.message = "queued", 0.0, ""
            self._open_groups[job.group_id] = job.group
            self.job_updated.emit(job)
            self._start(job)

    def cancel(self, job_id: int) -> None:
        job = self._jobs.get(job_id)
        if job and job.status in ACTIVE:
            job.cancel.set()
            self._finish(job, "cancelled")

    def cancel_all(self) -> None:
        for job_id in list(self._jobs):
            self.cancel(job_id)

    def clear_finished(self) -> None:
        for job_id, job in list(self._jobs.items()):
            if job.status in FINISHED:
                del self._jobs[job_id]
                self.job_removed.emit(job_id)

    def shutdown(self) -> None:
        self._closed = True
        for job in self._jobs.values():
            job.cancel.set()
        self._resolve_pool.clear()
        self._pool.clear()
        self._pool.waitForDone(10_000)
        self._resolve_pool.waitForDone(3_000)

    # ---- worker -> GUI thread ----

    def _send(self, action: Callable[[], None]) -> None:
        if not self._closed:
            self._post.emit(action)

    def _run_posted(self, action: Callable[[], None]) -> None:
        if not self._closed:
            action()

    # ---- state changes (GUI thread) ----

    def _resolve_failed(self, link: Link, text: str) -> None:
        self._resolving.discard(link.url)
        self.collection_failed.emit(link.url, text)

    def _resolved(self, link: Link, collection: Collection) -> None:
        self._resolving.discard(link.url)
        out_dir = Path(self.settings.output_dir)
        if not collection.is_single:
            out_dir = out_dir / safe_dirname(collection.name)
        self.collection_resolved.emit(link.url, collection.name, len(collection.tracks))
        if link.kind in ("sp_playlist", "sp_album") and len(collection.tracks) >= spotify.EMBED_LIMIT:
            self.notice.emit(
                f"Spotify отдаёт не больше {spotify.EMBED_LIMIT} треков из ссылки — остальные не попали в очередь"
            )

        group_id = next(self._ids)
        self._open_groups[group_id] = collection.name
        busy = {(j.meta.key, j.out_dir) for j in self._jobs.values() if j.status in ACTIVE}
        added = []
        for meta in collection.tracks:
            if meta.key and (meta.key, out_dir) in busy:
                continue
            busy.add((meta.key, out_dir))
            job = Job(next(self._ids), meta, out_dir, collection.name, group_id, link.url)
            existing = self.history.path_of(meta.key)
            if existing and Path(existing).is_file():
                job.status, job.progress, job.path = "skipped", 1.0, Path(existing)
            self._jobs[job.id] = job
            added.append(job)
            self.job_added.emit(job)
        for job in added:
            if job.status == "queued":
                self._start(job)
        self._check_group(group_id)

    def _start(self, job: Job) -> None:
        meta, out_dir, cancel, job_id = _copy(job.meta), job.out_dir, job.cancel, job.id

        def work():
            last = ["", -1.0]

            def progress(fraction: float, status: str) -> None:
                if status != last[0] or fraction - last[1] >= 0.01:
                    last[:] = status, fraction
                    snapshot = _copy(meta)
                    self._send(lambda: self._progress(job_id, cancel, snapshot, fraction, status))

            try:
                path = downloader.process(meta, out_dir, progress, cancel)
            except downloader.Cancelled:
                return  # cancel() has already updated the job
            except downloader.NotFoundError as exc:
                outcome = ("not_found", str(exc), None)
            except Exception as exc:
                if not isinstance(exc, downloader.DownloadError):
                    log.exception("unexpected failure: %s", meta.display)
                outcome = ("error", str(exc) or type(exc).__name__, None)
            else:
                outcome = ("done", "", path)
            self._send(lambda: self._completed(job_id, cancel, meta, *outcome))

        self._pool.start(work)

    def _current(self, job_id: int, cancel: threading.Event) -> Job | None:
        """The job, unless this message comes from a cancelled or superseded attempt."""
        job = self._jobs.get(job_id)
        return job if job and job.cancel is cancel and not cancel.is_set() else None

    def _progress(self, job_id, cancel, meta, fraction, status) -> None:
        job = self._current(job_id, cancel)
        if job and job.status in ACTIVE:
            job.meta, job.progress, job.status = meta, fraction, status
            self.job_updated.emit(job)

    def _completed(self, job_id, cancel, meta, status, message, path) -> None:
        job = self._current(job_id, cancel)
        if not job:
            return
        job.meta = meta
        if path:
            job.path = Path(path)
            try:
                self.history.add(meta.key, str(path))
            except OSError:
                log.exception("cannot save history")
        self._finish(job, status, message)

    def _finish(self, job: Job, status: str, message: str = "") -> None:
        job.status, job.message = status, message
        if status in ("done", "skipped"):
            job.progress = 1.0
        self.job_updated.emit(job)
        self._check_group(job.group_id)

    def _check_group(self, group_id: int) -> None:
        if group_id not in self._open_groups:
            return
        jobs = [j for j in self._jobs.values() if j.group_id == group_id]
        if any(j.status in ACTIVE for j in jobs):
            return
        name = self._open_groups.pop(group_id)
        good = sum(j.status in ("done", "skipped") for j in jobs)
        bad = sum(j.status in ("error", "not_found") for j in jobs)
        if good or bad:
            self.group_finished.emit(name, good, bad)
