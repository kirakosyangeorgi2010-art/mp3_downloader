from PySide6.QtCore import QObject, Signal

from mp3dl.clipboard import ClipboardWatcher

URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
OTHER = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


class FakeClipboard(QObject):
    """Stands in for QClipboard so tests never touch the real one."""

    dataChanged = Signal()

    def __init__(self):
        super().__init__()
        self._text = ""

    def text(self):
        return self._text

    def copy(self, text):
        self._text = text
        self.dataChanged.emit()


def make(enabled=True):
    clipboard = FakeClipboard()
    watcher = ClipboardWatcher(clipboard)
    watcher.enabled = enabled
    seen = []
    watcher.link_detected.connect(seen.append)
    return clipboard, watcher, seen


def test_watcher_dedup(qapp):
    clipboard, _, seen = make()
    clipboard.copy(URL)
    clipboard.copy(URL)
    clipboard.copy("https://youtu.be/dQw4w9WgXcQ?si=zzz")
    assert seen == [URL]


def test_watcher_disabled(qapp):
    clipboard, watcher, seen = make(enabled=False)
    clipboard.copy(URL)
    assert seen == []
    watcher.enabled = True
    clipboard.dataChanged.emit()  # same content re-announced
    assert seen == []
    clipboard.copy(OTHER)
    assert seen == [OTHER]


def test_watcher_turned_off_again(qapp):
    clipboard, watcher, seen = make()
    watcher.enabled = False
    clipboard.copy(URL)
    assert seen == []


def test_watcher_ignores_non_links(qapp):
    clipboard, _, seen = make()
    clipboard.copy("привет")
    clipboard.copy("")
    assert seen == []
