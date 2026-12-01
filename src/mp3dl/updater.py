"""Keep yt-dlp fresh: YouTube changes break old versions."""
from __future__ import annotations

import logging
import subprocess
import sys
from datetime import date

from .settings import Settings

log = logging.getLogger(__name__)


def _run_pip() -> bool:
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "-U", "yt-dlp[default]", "ytmusicapi"],
        capture_output=True,
        timeout=180,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        log.warning("yt-dlp update failed: %s", result.stderr.decode(errors="replace")[-500:])
    return result.returncode == 0


def maybe_update(settings: Settings) -> bool:
    """At most once a day. The new version is used from the next start."""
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
