"""Main window and tray icon."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QMessageBox, QPushButton, QStackedWidget,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

from .. import autostart
from ..clipboard import ClipboardWatcher
from ..links import extract_links
from ..manager import DownloadManager, Job
from .icon import app_icon
from .settings_dialog import SettingsDialog
from .widgets import JobRow, Switch

log = logging.getLogger(__name__)
TITLE = "MP3 Downloader"


class MainWindow(QMainWindow):
    def __init__(self, manager: DownloadManager, watcher: ClipboardWatcher):
        super().__init__()
        self.manager = manager
        self.settings = manager.settings
        self.watcher = watcher
        self._rows: dict[int, tuple[QListWidgetItem, JobRow]] = {}
        self._pending: set[str] = set()
        self._auto: set[str] = set()
        self._told_about_tray = False
        self._scroll_to_next = False
        self.setWindowTitle(TITLE)
        self.setWindowIcon(app_icon())
        self.resize(720, 560)
        self.setMinimumSize(560, 400)
        self._build()
        self._build_tray()
        self._connect()
        self._set_autodetect(self.settings.autodetect)
        self._update_footer()

    # ---- layout ----

    def _build(self):
        title = QLabel(TITLE)
        title.setObjectName("title")
        switch_label = QLabel("Ловить скопированные ссылки")
        self.switch = Switch()
        self.switch.setAccessibleName(switch_label.text())
        self.switch.setToolTip("Скопированная ссылка YouTube или Spotify сразу начнёт скачиваться")
        header = QHBoxLayout()
        header.addWidget(title)
        header.addStretch()
        header.addWidget(switch_label)
        header.addWidget(self.switch)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Вставьте ссылку YouTube или Spotify")
        self.input.setClearButtonEnabled(True)
        self.download_button = QPushButton("Скачать")
        self.download_button.setObjectName("primary")
        entry = QHBoxLayout()
        entry.addWidget(self.input, 1)
        entry.addWidget(self.download_button)

        self.message = QLabel()
        self.message.setObjectName("status")
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)

        empty = QLabel("Здесь появятся загрузки.\nСкопируйте ссылку или вставьте её в поле выше.")
        empty.setObjectName("empty")
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.list = QListWidget()
        self.list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stack = QStackedWidget()
        self.stack.addWidget(empty)
        self.stack.addWidget(self.list)

        self.open_button = QPushButton("Открыть папку")
        self.clear_button = QPushButton("Очистить готовые")
        self.cancel_button = QPushButton("Отменить всё")
        self.settings_button = QPushButton("Настройки")
        self.counter = QLabel()
        self.counter.setObjectName("muted")
        footer = QHBoxLayout()
        footer.addWidget(self.open_button)
        footer.addWidget(self.clear_button)
        footer.addWidget(self.cancel_button)
        footer.addStretch()
        footer.addWidget(self.counter)
        footer.addWidget(self.settings_button)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        layout.addLayout(header)
        layout.addLayout(entry)
        layout.addWidget(self.message)
        layout.addWidget(self.stack, 1)
        layout.addLayout(footer)
        self.setCentralWidget(central)
        self.message.hide()
        self.input.setFocus()

    def _build_tray(self):
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(TITLE)
        menu = QMenu(self)
        menu.addAction("Показать", self.show_window)
        self.tray_autodetect = QAction("Ловить скопированные ссылки", menu, checkable=True)
        menu.addAction(self.tray_autodetect)
        menu.addAction("Открыть папку", self.open_folder)
        menu.addSeparator()
        menu.addAction("Выход", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.messageClicked.connect(self.show_window)
        self.tray.show()

    def _connect(self):
        self.download_button.clicked.connect(self.submit_input)
        self.input.returnPressed.connect(self.submit_input)
        self.switch.toggled.connect(self._set_autodetect)
        self.tray_autodetect.toggled.connect(self._set_autodetect)
        self.watcher.link_detected.connect(self._auto_link)
        self.open_button.clicked.connect(self.open_folder)
        self.clear_button.clicked.connect(self.manager.clear_finished)
        self.cancel_button.clicked.connect(self.manager.cancel_all)
        self.settings_button.clicked.connect(self.edit_settings)
        m = self.manager
        m.job_added.connect(self._add_row)
        m.job_updated.connect(self._update_row)
        m.job_removed.connect(self._remove_row)
        m.collection_resolving.connect(self._resolving)
        m.collection_resolved.connect(self._resolved)
        m.collection_failed.connect(self._failed)
        m.group_finished.connect(self._group_finished)
        m.notice.connect(lambda text: self.say(text, "warn"))

    # ---- actions ----

    def say(self, text: str, kind: str = "") -> None:
        self.message.setText(text)
        self.message.setProperty("kind", kind)
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)
        self.message.setVisible(bool(text))

    def submit_input(self):
        text = self.input.text().strip()
        if not text:
            return
        self.say("")
        links = extract_links(text)
        if not links:
            self.say("Это не похоже на ссылку на видео, трек, альбом или плейлист YouTube/Spotify", "error")
            return
        self.input.clear()
        started = [self.manager.submit_url(link.url) for link in links]
        if not any(started):
            self.say("Эта ссылка уже скачивается", "warn")

    def _auto_link(self, url: str):
        self._auto.add(url)
        self.manager.submit_url(url)

    def _set_autodetect(self, enabled: bool):
        # the window switch and the tray checkbox mirror each other
        for control in (self.switch, self.tray_autodetect):
            control.blockSignals(True)
            control.setChecked(enabled)
            control.blockSignals(False)
        self.switch.update()
        self.watcher.enabled = enabled
        if self.settings.autodetect != enabled:
            self.settings.autodetect = enabled
            self._save_settings()

    def _save_settings(self):
        try:
            self.settings.save()
        except OSError:
            log.exception("cannot save settings")

    def open_folder(self):
        try:
            folder = Path(self.settings.output_dir)
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(folder)
        except OSError as exc:
            self.show_window()
            self.say(f"Не могу открыть папку: {exc}", "error")

    def edit_settings(self):
        autostart_on = autostart.is_enabled()
        dialog = SettingsDialog(self.settings, autostart_on, self)
        if not dialog.exec():
            return
        self.settings.output_dir = dialog.folder.text()
        self.settings.minimize_to_tray = dialog.tray.isChecked()
        self.settings.autostart = dialog.autostart.isChecked()
        if self.settings.autostart != autostart_on:
            try:
                autostart.set_enabled(self.settings.autostart)
            except OSError as exc:
                self.say(f"Не удалось изменить автозапуск: {exc}", "error")
        self._save_settings()

    # ---- queue ----

    def _add_row(self, job: Job):
        row = JobRow(job)
        row.retry.connect(self.manager.retry)
        row.cancel.connect(self.manager.cancel)
        item = QListWidgetItem()
        item.setSizeHint(row.sizeHint())
        self.list.addItem(item)
        self.list.setItemWidget(item, row)
        self._rows[job.id] = (item, row)
        self.stack.setCurrentWidget(self.list)
        if self._scroll_to_next:
            self._scroll_to_next = False
            self.list.scrollToItem(item, QListWidget.ScrollHint.PositionAtTop)
        self._update_footer()

    def _update_row(self, job: Job):
        if job.id in self._rows:
            self._rows[job.id][1].update_job(job)
        self._update_footer()

    def _remove_row(self, job_id: int):
        item, _ = self._rows.pop(job_id)
        self.list.takeItem(self.list.row(item))
        if not self._rows:
            self.stack.setCurrentIndex(0)
        self._update_footer()

    def _update_footer(self):
        active = self.manager.active_count()
        self.counter.setText(f"В работе: {active}" if active else "")
        self.cancel_button.setVisible(active > 1)
        self.clear_button.setEnabled(len(self._rows) > active)
        self.tray.setToolTip(f"{TITLE} — в работе: {active}" if active else TITLE)

    def _resolving(self, url: str):
        self._pending.add(url)
        self._status_line()

    def _status_line(self):
        """Progress of reading links; never wipes an error or warning the user has not seen."""
        if self.message.property("kind") not in ("error", "warn"):
            self.say("Читаю ссылку…" if self._pending else "")

    def _resolved(self, url: str, name: str, count: int):
        self._pending.discard(url)
        self._status_line()
        self._scroll_to_next = True  # rows are added right after this signal
        if url in self._auto:
            self._auto.discard(url)
            if not self.isActiveWindow():
                detail = f"{name}\nТреков: {count}" if count > 1 else name
                self.tray.showMessage("Ссылка поймана, скачиваю", detail, app_icon(), 3000)

    def _failed(self, url: str, text: str):
        self._pending.discard(url)
        self._auto.discard(url)
        self.watcher.forget(url)
        self.say(f"Не удалось открыть ссылку: {text}", "error")
        if not self.isVisible():
            self.tray.showMessage("Не удалось открыть ссылку", text, QSystemTrayIcon.MessageIcon.Warning, 5000)

    def _group_finished(self, name: str, good: int, bad: int):
        if self.isActiveWindow():
            return
        if good + bad == 1:
            title = "Готово" if good else "Не получилось скачать"
            detail = name
        else:
            title = "Готово" if good else "Не получилось скачать"
            detail = f"{name}\nСкачано: {good}" + (f", с ошибкой: {bad}" if bad else "")
        self.tray.showMessage(title, detail, app_icon(), 4000)

    # ---- window life cycle ----

    def show_window(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_window()

    def closeEvent(self, event):
        if self.settings.minimize_to_tray and QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            if not self._told_about_tray:
                self._told_about_tray = True
                self.tray.showMessage(TITLE, "Я продолжаю работать в трее, у часов", app_icon(), 3000)
        else:
            event.ignore()
            self.quit()

    def quit(self):
        active = self.manager.active_count()
        if active:
            self.show_window()
            answer = QMessageBox.question(self, TITLE, f"Ещё не скачано треков: {active}. Всё равно выйти?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.watcher.enabled = False
        self.tray.hide()
        self.hide()
        self.manager.shutdown()
        QApplication.quit()
