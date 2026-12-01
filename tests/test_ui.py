"""The window wired to a real manager and watcher, with a fake clipboard and no network."""
import pytest

from mp3dl import manager as manager_module
from mp3dl.clipboard import ClipboardWatcher
from mp3dl.manager import DownloadManager
from mp3dl.models import Collection, TrackMeta
from mp3dl.settings import History, Settings
from mp3dl.ui.main_window import MainWindow
from test_clipboard import URL, FakeClipboard


@pytest.fixture
def window(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(manager_module, "fetch_link",
                        lambda link: Collection("x", [TrackMeta("Song", ["A"], key="yt:1")], True))
    monkeypatch.setattr(manager_module.downloader, "process", lambda *a: tmp_path / "x.mp3")
    clipboard = FakeClipboard()
    manager = DownloadManager(Settings(output_dir=str(tmp_path)), History(tmp_path / "h.json"))
    view = MainWindow(manager, ClipboardWatcher(clipboard))
    qtbot.addWidget(view)
    view.clipboard = clipboard
    yield view
    view.tray.hide()
    manager.shutdown()


def test_switch_and_tray_stay_in_sync_and_persist(window):
    assert window.switch.isChecked() and window.tray_autodetect.isChecked()
    window.switch.click()
    assert not window.tray_autodetect.isChecked() and not window.watcher.enabled
    assert Settings.load().autodetect is False
    window.tray_autodetect.trigger()
    assert window.switch.isChecked() and window.watcher.enabled
    assert Settings.load().autodetect is True


def test_copied_link_is_downloaded_only_when_switched_on(window, qtbot):
    window.switch.click()
    window.clipboard.copy(URL)
    assert window.manager.jobs() == [] and window.list.count() == 0
    window.switch.click()
    window.clipboard.copy("https://youtu.be/jNQXAC9IVRw")
    qtbot.waitUntil(lambda: window.list.count() == 1)


def test_typed_link_and_clear(window, qtbot):
    window.input.setText(URL)
    window.input.returnPressed.emit()
    qtbot.waitUntil(lambda: window.list.count() == 1 and window.manager.active_count() == 0)
    window.clear_button.click()
    assert window.list.count() == 0 and window.stack.currentIndex() == 0


def test_garbage_input_shows_error(window):
    window.input.setText("привет")
    window.submit_input()
    assert "не похоже" in window.message.text()
    assert window.input.text() == "привет"


def test_error_survives_the_next_successful_link(window):
    window._failed("https://a", "Видео недоступно")
    window._resolving("https://b")
    window._resolved("https://b", "x", 1)
    assert "Видео недоступно" in window.message.text()
    assert not window.message.isHidden()
