"""Application icon drawn in code."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

from .theme import ACCENT


def pixmap(size: int = 256) -> QPixmap:
    image = QPixmap(size, size)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 256, size / 256)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(ACCENT))
    painter.drawRoundedRect(QRectF(8, 8, 240, 240), 56, 56)
    # download arrow with a tray line
    painter.setBrush(QColor("white"))
    painter.drawRoundedRect(QRectF(108, 48, 40, 86), 10, 10)
    painter.drawPolygon(QPolygonF([QPointF(66, 114), QPointF(190, 114), QPointF(128, 176)]))
    painter.setPen(QPen(QColor("white"), 22, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawLine(QPointF(70, 204), QPointF(186, 204))
    painter.end()
    return image


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 256):
        icon.addPixmap(pixmap(size))
    return icon


def save_ico(path: Path) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    return pixmap(256).save(str(path), "ICO")
