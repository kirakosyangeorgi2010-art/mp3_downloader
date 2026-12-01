"""Start with Windows via the current user's Run key."""
from __future__ import annotations

import sys
import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "MP3Downloader"


def command() -> str:
    exe = Path(sys.executable).with_name("pythonw.exe")
    return f'"{exe}" -m mp3dl --minimized'


def set_enabled(enabled: bool) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if enabled:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())
            return
        try:
            winreg.DeleteValue(key, NAME)
        except FileNotFoundError:
            pass


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, NAME)
        return True
    except OSError:
        return False
