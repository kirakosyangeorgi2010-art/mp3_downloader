"""Keep yt-dlp fresh: YouTube changes break old versions."""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
from datetime import date

from .settings import Settings

log = logging.getLogger(__name__)
_ready = threading.Event()  # cleared only while pip is replacing library files
_ready.set()


def wait_ready(timeout: float | None = 240) -> bool:
    """Call before importing yt_dlp or ytmusicapi."""
    return _ready.wait(timeout)


def start_update(settings: Settings) -> threading.Thread:
    _ready.clear()

    def run():
        try:
            maybe_update(settings)
        except Exception:
            log.exception("update failed")
        finally:
            _ready.set()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread


def _run_pip() -> bool:
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "-U", "--retries", "1", "--timeout", "10", "yt-dlp[default]", "ytmusicapi"],
        capture_output=True,
        timeout=180,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        log.warning("yt-dlp update failed: %s", result.stderr.decode(errors="replace")[-500:])
    return result.returncode == 0


def maybe_update(settings: Settings) -> bool:
    """At most once a day. Runs before the libraries are first imported, so it applies at once."""
    today = date.today().isoformat()
    if settings.last_ytdlp_update == today:
        return False
    try:
        if not _run_pip():
            return False
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("yt-dlp update failed: %r", exc)
        return False
    settings.last_ytdlp_update = today
    settings.save()
    return True
