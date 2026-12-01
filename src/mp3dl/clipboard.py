"""Watch the clipboard for supported links. Can be switched on and off."""
from PySide6.QtCore import QObject, Signal

from .links import extract_links


class ClipboardWatcher(QObject):
    link_detected = Signal(str)

    def __init__(self, clipboard, parent: QObject | None = None):
        super().__init__(parent)
        self._clipboard = clipboard
        self._enabled = False
        self._last_text = ""
        self._seen: set[str] = set()
        clipboard.dataChanged.connect(self._on_change)

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        if value and not self._enabled:
            self._last_text = self._clipboard.text()  # what was copied earlier is not downloaded
        self._enabled = bool(value)

    def forget(self, url: str) -> None:
        """Let this link be caught again (it failed to open)."""
        self._seen.discard(url)
        self._last_text = ""

    def _on_change(self) -> None:
        if not self._enabled:
            return
        text = self._clipboard.text()
        if text == self._last_text:
            return
        self._last_text = text
        for link in extract_links(text):
            if link.url not in self._seen:
                self._seen.add(link.url)
                self.link_detected.emit(link.url)
