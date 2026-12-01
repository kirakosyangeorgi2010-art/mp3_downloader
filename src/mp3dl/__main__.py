"""Entry point: python -m mp3dl [--minimized] [--write-icon PATH]"""
from __future__ import annotations

import ctypes
import getpass
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from .clipboard import ClipboardWatcher
from .manager import DownloadManager
from .settings import History, Settings, app_dir
from .ui import theme
from .ui.icon import app_icon, save_ico
from .ui.main_window import MainWindow
from .updater import maybe_update

SERVER_NAME = f"MP3Downloader-{getpass.getuser()}"


def setup_logging() -> None:
    # pythonw has no console: libraries writing to stderr would crash on None
    for stream in ("stdout", "stderr"):
        if getattr(sys, stream) is None:
            setattr(sys, stream, open(os.devnull, "w", encoding="utf-8"))
    handler = RotatingFileHandler(app_dir() / "app.log", maxBytes=500_000, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.excepthook = lambda *info: logging.critical("unhandled error", exc_info=info)


def already_running() -> bool:
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if not socket.waitForConnected(500):
        return False
    socket.write(b"show")
    socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


def main() -> int:
    app = QApplication(sys.argv)
    if "--write-icon" in sys.argv:
        return 0 if save_ico(Path(sys.argv[sys.argv.index("--write-icon") + 1])) else 1
    if already_running():
        return 0

    setup_logging()
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MP3Downloader")
    app.setApplicationName("MP3 Downloader")
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)
    theme.apply(app)
    app.styleHints().colorSchemeChanged.connect(lambda _: theme.apply(app))

    settings = Settings.load()
    manager = DownloadManager(settings, History())
    watcher = ClipboardWatcher(app.clipboard())
    window = MainWindow(manager, watcher)

    server = QLocalServer()
    QLocalServer.removeServer(SERVER_NAME)
    server.listen(SERVER_NAME)

    def on_second_start():
        connection = server.nextPendingConnection()
        if connection:
            connection.disconnected.connect(connection.deleteLater)
        window.show_window()

    server.newConnection.connect(on_second_start)
    threading.Thread(target=maybe_update, args=(settings,), daemon=True).start()

    if "--minimized" not in sys.argv:
        window.show_window()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
