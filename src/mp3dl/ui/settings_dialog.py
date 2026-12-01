from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout)

from ..settings import Settings


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, autostart_on: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.setMinimumWidth(480)

        self.folder = QLineEdit(settings.output_dir)
        self.folder.setReadOnly(True)
        browse = QPushButton("Выбрать…")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.folder, 1)
        row.addWidget(browse)

        self.autostart = QCheckBox("Запускать вместе с Windows (сразу в трей)")
        self.autostart.setChecked(autostart_on)
        self.tray = QCheckBox("При закрытии окна оставаться в трее")
        self.tray.setChecked(settings.minimize_to_tray)

        buttons = QDialogButtonBox()
        buttons.addButton("Сохранить", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Отмена", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addWidget(QLabel("Папка для музыки"))
        layout.addLayout(row)
        layout.addWidget(self.autostart)
        layout.addWidget(self.tray)
        layout.addWidget(buttons)

    def _browse(self):
        chosen = QFileDialog.getExistingDirectory(self, "Папка для музыки", self.folder.text())
        if chosen:
            self.folder.setText(chosen.replace("/", "\\"))
