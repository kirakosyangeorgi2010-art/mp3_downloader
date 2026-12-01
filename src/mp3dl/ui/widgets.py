"""Small reusable widgets: on/off switch and one row of the queue."""
from __future__ import annotations

import subprocess

from mutagen.id3 import ID3
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from ..manager import ACTIVE, RETRYABLE, Job
from .theme import ACCENT, colors

COVER = 46


class Switch(QAbstractButton):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(QSize(44, 24))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(ACCENT if self.isChecked() else colors()["track"]))
        painter.drawRoundedRect(QRectF(0, 1, 44, 22), 11, 11)
        painter.setBrush(QColor("white"))
        painter.drawEllipse(QRectF(24 if self.isChecked() else 3, 3.5, 17, 17))
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QColor(colors()["text"]))
            painter.drawRoundedRect(QRectF(0.5, 1.5, 43, 21), 10.5, 10.5)


class ElidedLabel(QLabel):
    """A label that shortens long text with "…" instead of widening the window."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setTextFormat(Qt.TextFormat.PlainText)

    def set_full_text(self, text: str) -> None:
        self._full = text
        self.setToolTip(text)
        self._elide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        self.setText(self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(0, self.width())))


def _cover_from_file(path) -> QPixmap | None:
    try:
        frames = ID3(path).getall("APIC")
    except Exception:  # a missing or foreign file just has no cover
        return None
    image = QPixmap()
    if not frames or not image.loadFromData(frames[0].data):
        return None
    return image.scaled(COVER, COVER, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


def reveal(path) -> None:
    subprocess.Popen(f'explorer /select,"{path}"')


def status_text(job: Job) -> str:
    return {
        "queued": "В очереди",
        "searching": "Ищу на YouTube…",
        "downloading": f"Скачивание {int(job.progress / 0.9 * 100)}%",
        "converting": "Конвертирую в MP3…",
        "done": "Готово",
        "skipped": "Уже скачано",
        "not_found": job.message,
        "error": job.message,
        "cancelled": "Отменено",
    }[job.status]


class JobRow(QWidget):
    retry = Signal(int)
    cancel = Signal(int)

    def __init__(self, job: Job):
        super().__init__()
        self.job_id = job.id
        self._path = None
        self._has_cover = False

        self.cover = QLabel("♪")
        self.cover.setFixedSize(COVER, COVER)
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = ElidedLabel()
        self.status = ElidedLabel()
        self.status.setObjectName("status")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        keep = self.bar.sizePolicy()
        keep.setRetainSizeWhenHidden(True)  # rows are sized once, with the bar's space
        self.bar.setSizePolicy(keep)

        self.action = QPushButton()
        self.action.setObjectName("small")
        self.action.clicked.connect(self._on_action)

        middle = QVBoxLayout()
        middle.setSpacing(3)
        middle.addWidget(self.title)
        middle.addWidget(self.status)
        middle.addWidget(self.bar)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(12)
        layout.addWidget(self.cover)
        layout.addLayout(middle, 1)
        layout.addWidget(self.action)
        self.update_job(job)

    def update_job(self, job: Job) -> None:
        self._status, self._path = job.status, job.path
        self.title.set_full_text(job.meta.display)
        self.status.set_full_text(status_text(job))
        kind = {"error": "error", "not_found": "warn"}.get(job.status, "")
        if self.status.property("kind") != kind:
            self.status.setProperty("kind", kind)
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
        self.bar.setVisible(job.status in ("downloading", "converting", "searching"))
        self.bar.setValue(int(job.progress * 1000))

        if job.status in ACTIVE:
            self.action.setText("Отмена")
        elif job.status in RETRYABLE:
            self.action.setText("Повторить")
        else:
            self.action.setText("Показать")

        if job.path and not self._has_cover:
            image = _cover_from_file(job.path)
            if image:
                self.cover.setPixmap(image)
                self._has_cover = True

    def _on_action(self) -> None:
        if self._status in ACTIVE:
            self.cancel.emit(self.job_id)
        elif self._status in RETRYABLE:
            self.retry.emit(self.job_id)
        elif self._path:
            reveal(self._path)
