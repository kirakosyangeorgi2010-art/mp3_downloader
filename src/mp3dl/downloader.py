"""One track from metadata to a tagged MP3."""
from __future__ import annotations

import logging
import re
import shutil
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

import requests

from . import matcher, spotify, youtube
from .models import TrackMeta
from .naming import safe_filename
from .tagger import prepare_cover, write_tags
from .tools import find_tool, ytdlp_options
from .updater import wait_ready

log = logging.getLogger(__name__)
Progress = Callable[[float, str], None]  # (0..1, "searching" | "downloading" | "converting")


class DownloadError(Exception):
    pass


class NotFoundError(DownloadError):
    pass


class Cancelled(Exception):
    pass


def friendly_error(message: str) -> str:
    low = message.casefold()
    for needle, text in (
        ("confirm your age", "Видео с возрастным ограничением"),
        ("not a bot", "YouTube просит подтвердить, что вы не бот. Попробуйте позже"),
        ("private video", "Приватное видео"),
        ("video unavailable", "Видео недоступно"),
        ("video is unavailable", "Видео недоступно"),
        ("not available in your country", "Недоступно в вашей стране"),
        ("getaddrinfo", "Нет интернета"),
        ("timed out", "Нет интернета или сервер не отвечает"),
        ("connection", "Нет интернета или соединение оборвалось"),
        ("no space left", "На диске нет места"),
    ):
        if needle in low:
            return text
    # drop the "ERROR: [youtube] <id>:" prefix of yt-dlp
    return re.sub(r"^(ERROR: )?(\[[^\]]*\] [^ :]+: )?", "", message)[:200]


def _check(cancel: threading.Event) -> None:
    if cancel.is_set():
        raise Cancelled


def _refine(meta: TrackMeta, info: dict) -> None:
    """Replace quick playlist metadata with the full video metadata."""
    full = youtube.meta_from_info(info)
    meta.title, meta.artists = full.title, full.artists
    meta.album = meta.album or full.album
    meta.year = meta.year or full.year
    meta.cover_url = full.cover_url or meta.cover_url
    meta.duration_s = full.duration_s or meta.duration_s


def _fetch_cover(url: str) -> bytes | None:
    if not url:
        return None
    try:
        response = requests.get(url, headers={"User-Agent": spotify.USER_AGENT}, timeout=20)
        response.raise_for_status()
    except requests.RequestException as exc:
        log.warning("cover download failed: %r", exc)
        return None
    return prepare_cover(response.content)


def process(meta: TrackMeta, out_dir: Path, progress: Progress, cancel: threading.Event) -> Path:
    """Download one track; fills in meta along the way. Returns the MP3 path."""
    _check(cancel)
    try:
        return _process(meta, out_dir, progress, cancel)
    except (Cancelled, DownloadError):
        raise
    except Exception as exc:
        _check(cancel)  # yt-dlp wraps exceptions raised from its hooks
        log.exception("download failed: %s", meta.display)
        raise DownloadError(friendly_error(str(exc))) from exc


def _process(meta: TrackMeta, out_dir: Path, progress: Progress, cancel: threading.Event) -> Path:
    is_spotify = meta.key.startswith("sp:")
    if is_spotify:
        progress(0.0, "searching")
        spotify.enrich(meta)
        found = matcher.find_on_youtube(meta)
        if not found:
            raise NotFoundError("Не нашёл подходящую версию на YouTube")
        meta.youtube_url = youtube.video_url(found.video_id)
        meta.album = meta.album or found.album
        _check(cancel)
        target = out_dir / safe_filename(meta)
        if target.exists():
            return target

    def on_download(data: dict) -> None:
        _check(cancel)
        total = data.get("total_bytes") or data.get("total_bytes_estimate")
        if data["status"] == "downloading" and total:
            progress(0.9 * min(1.0, data.get("downloaded_bytes", 0) / total), "downloading")

    def on_postprocess(data: dict) -> None:
        _check(cancel)
        if data["status"] == "started":
            progress(0.92, "converting")

    progress(0.0, "downloading")
    wait_ready()
    import yt_dlp

    with tempfile.TemporaryDirectory(prefix="mp3dl-") as tmp:
        options = ytdlp_options(
            format="bestaudio/best",
            outtmpl=str(Path(tmp) / "%(id)s.%(ext)s"),
            noplaylist=True,
            ffmpeg_location=find_tool("ffmpeg"),
            progress_hooks=[on_download],
            postprocessor_hooks=[on_postprocess],
            postprocessors=[{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"}],
        )
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(meta.youtube_url, download=False)
            if info.get("is_live"):
                raise DownloadError("Это прямая трансляция — её нельзя скачать")
            if not is_spotify:
                _refine(meta, info)
                target = out_dir / safe_filename(meta)
                if target.exists():
                    return target
            _check(cancel)
            ydl.process_ie_result(info, download=True)
        produced = next(Path(tmp).glob("*.mp3"), None)
        if not produced:
            raise DownloadError("Не удалось получить MP3")
        write_tags(produced, meta, _fetch_cover(meta.cover_url))
        _check(cancel)
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(produced, target)
    progress(1.0, "converting")
    return target
