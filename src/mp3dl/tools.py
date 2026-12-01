"""Locate external programs and build common yt-dlp options."""
from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path


@lru_cache
def find_tool(name: str) -> str:
    """PATH first, then winget folders (PATH may be stale right after installation)."""
    found = shutil.which(name)
    if found:
        return found
    winget = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet"
    for pattern in (f"Links/{name}.exe", f"Packages/*/{name}.exe", f"Packages/*/*/bin/{name}.exe"):
        matches = sorted(winget.glob(pattern))
        if matches:
            return str(matches[-1])
    raise RuntimeError(f"{name} не найден — установите его через winget")


def ytdlp_options(**extra) -> dict:
    options = {"quiet": True, "no_warnings": True, "noprogress": True, "socket_timeout": 20}
    try:
        options["js_runtimes"] = {"deno": {"path": find_tool("deno")}}
    except RuntimeError:
        pass  # yt-dlp still works for many videos
    options.update(extra)
    return options
