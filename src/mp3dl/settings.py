from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


def app_dir() -> Path:
    path = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "MP3Downloader"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _default_output() -> str:
    return str(Path.home() / "Music" / "MP3 Downloads")


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


_write_lock = threading.Lock()  # the updater thread saves settings too


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with _write_lock:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)


@dataclass
class Settings:
    output_dir: str = field(default_factory=_default_output)
    autodetect: bool = True
    autostart: bool = False
    minimize_to_tray: bool = True
    last_ytdlp_update: str = ""

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        data = _read_json(path or app_dir() / "settings.json")
        default = cls()
        values = {
            f.name: data[f.name]
            for f in fields(cls)
            if isinstance(data.get(f.name), type(getattr(default, f.name)))
        }
        return cls(**values)

    def save(self, path: Path | None = None) -> None:
        _write_json(path or app_dir() / "settings.json", asdict(self))


class History:
    """Already downloaded tracks: key -> file path."""

    def __init__(self, path: Path | None = None):
        self._path = path or app_dir() / "history.json"
        self._lock = threading.Lock()
        self._items = _read_json(self._path)

    def contains(self, key: str) -> bool:
        with self._lock:
            return key in self._items

    def path_of(self, key: str) -> str:
        with self._lock:
            return self._items.get(key, "")

    def add(self, key: str, file_path: str) -> None:
        with self._lock:
            self._items[key] = file_path
            _write_json(self._path, self._items)
