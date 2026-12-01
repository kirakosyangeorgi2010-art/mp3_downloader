"""Colors and stylesheet that follow the Windows light/dark setting."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette

ACCENT = "#1fb866"

LIGHT = {
    "bg": "#f4f5f7", "card": "#ffffff", "text": "#17191d", "muted": "#6b7280",
    "border": "#e1e4e9", "hover": "#eceef2", "track": "#d5d9df", "error": "#c93434", "warn": "#a86a00",
}
DARK = {
    "bg": "#15171b", "card": "#1e2127", "text": "#eceef1", "muted": "#99a1ad",
    "border": "#2c3038", "hover": "#292d35", "track": "#3a3f49", "error": "#ff7070", "warn": "#f0b44c",
}


def colors() -> dict[str, str]:
    dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    return DARK if dark else LIGHT


def apply(app) -> None:
    c = colors()
    app.setStyle("Fusion")
    palette = QPalette()
    for role, key in (
        (QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.Base, "card"),
        (QPalette.ColorRole.Button, "card"), (QPalette.ColorRole.AlternateBase, "hover"),
        (QPalette.ColorRole.WindowText, "text"), (QPalette.ColorRole.Text, "text"),
        (QPalette.ColorRole.ButtonText, "text"), (QPalette.ColorRole.PlaceholderText, "muted"),
        (QPalette.ColorRole.ToolTipBase, "card"), (QPalette.ColorRole.ToolTipText, "text"),
    ):
        palette.setColor(role, QColor(c[key]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        * {{ font-family: "Segoe UI"; font-size: 10pt; }}
        QLabel#title {{ font-size: 16pt; font-weight: 600; }}
        QLabel#muted, QLabel#status {{ color: {c['muted']}; }}
        QLabel#status[kind="error"] {{ color: {c['error']}; }}
        QLabel#status[kind="warn"] {{ color: {c['warn']}; }}
        QLabel#empty {{ color: {c['muted']}; font-size: 11pt; }}
        QLineEdit {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 8px;
                     padding: 9px 12px; }}
        QLineEdit:focus {{ border-color: {ACCENT}; }}
        QPushButton {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 8px;
                       padding: 7px 14px; }}
        QPushButton:hover {{ background: {c['hover']}; }}
        QPushButton:focus {{ border-color: {ACCENT}; }}
        QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: #ffffff;
                               font-weight: 600; padding: 9px 22px; }}
        QPushButton#primary:hover {{ background: #19a058; }}
        QPushButton#small {{ padding: 3px 10px; font-size: 9pt; }}
        QListWidget {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 10px;
                       outline: none; }}
        QListWidget::item {{ border-bottom: 1px solid {c['border']}; }}
        QProgressBar {{ background: {c['track']}; border: none; border-radius: 2px; }}
        QProgressBar::chunk {{ background: {ACCENT}; border-radius: 2px; }}
    """)
