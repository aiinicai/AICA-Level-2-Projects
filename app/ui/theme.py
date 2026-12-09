"""Light / Dark / System themes. Every colour is explicit (palette + stylesheet), so the look never depends on the Windows setting
in a way that can make text invisible."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QWidget

THEME_CHOICES = [("system", "System"), ("light", "Light"), ("dark", "Dark")]

TOKENS = {
    "light": dict(
        window="#f3f5f8", base="#ffffff", alt="#f4f7fa", text="#1b1f24", muted="#555e68", disabled="#8a929b",
        button="#f3f6f9", button_border="#9aa9b8", hover="#e4ecf4", pressed="#d3e0ee",
        primary="#1f4e79", primary_text="#ffffff", primary_disabled="#a9b9c9", heading="#1f4e79",
        accent="#1f4e79", header="#e6ecf2", grid="#d5dce4", selection="#cfe2f6", selection_text="#10243a",
        disc_fg="#7a1f1f", disc_bg="#fff3f3", disc_border="#e0b4b4",
        drop_bg="#f7fafd", drop_border="#7f9bb8", drop_hover="#e3effb",
        warn="#8a4b00", error="#b00020", progress="#1f4e79",
    ),
    "dark": dict(
        window="#1e2126", base="#272b31", alt="#2c3138", text="#e8ebef", muted="#a9b1bb", disabled="#7b838d",
        button="#343a42", button_border="#5a6674", hover="#424a55", pressed="#4d5662",
        primary="#2f6fae", primary_text="#ffffff", primary_disabled="#3a4756", heading="#8cc0ef",
        accent="#8cc0ef", header="#323841", grid="#3a414a", selection="#2f5d8c", selection_text="#ffffff",
        disc_fg="#f3b8b8", disc_bg="#3a2326", disc_border="#6b3a3f",
        drop_bg="#232f3b", drop_border="#5b84ad", drop_hover="#2b3f54",
        warn="#f0b35a", error="#ff8f8f", progress="#3b82c4",
    ),
}

_current = "light"


def resolve(name: str) -> str:
    """'system' -> 'light' or 'dark' according to the operating-system setting."""
    if name in ("light", "dark"):
        return name
    try:
        scheme = QGuiApplication.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return "dark"
    except Exception:
        pass
    return "light"


def current() -> str:
    return _current


def tokens() -> dict[str, str]:
    return TOKENS[_current]


def _palette(t: dict[str, str]) -> QPalette:
    p = QPalette()
    c = QColor
    roles = {
        QPalette.ColorRole.Window: t["window"], QPalette.ColorRole.WindowText: t["text"], QPalette.ColorRole.Base: t["base"],
        QPalette.ColorRole.AlternateBase: t["alt"], QPalette.ColorRole.Text: t["text"], QPalette.ColorRole.Button: t["button"],
        QPalette.ColorRole.ButtonText: t["text"], QPalette.ColorRole.ToolTipBase: t["base"], QPalette.ColorRole.ToolTipText: t["text"],
        QPalette.ColorRole.Highlight: t["selection"], QPalette.ColorRole.HighlightedText: t["selection_text"],
        QPalette.ColorRole.PlaceholderText: t["muted"], QPalette.ColorRole.Link: t["accent"], QPalette.ColorRole.BrightText: "#ffffff",
    }
    for role, col in roles.items():
        p.setColor(role, c(col))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, c(t["disabled"]))
    return p


def stylesheet(t: dict[str, str]) -> str:
    return f"""
QWidget {{ font-family: 'Segoe UI', 'DejaVu Sans', sans-serif; font-size: 10pt; color: {t['text']}; }}
QMainWindow, QDialog {{ background: {t['window']}; }}
QLabel {{ background: transparent; }}
QPushButton {{ padding: 6px 14px; border: 1px solid {t['button_border']}; border-radius: 4px; background: {t['button']}; color: {t['text']}; }}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:pressed {{ background: {t['pressed']}; }}
QPushButton:disabled {{ color: {t['disabled']}; background: {t['window']}; border-color: {t['grid']}; }}
QPushButton#primary {{ background: {t['primary']}; color: {t['primary_text']}; border-color: {t['primary']}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {t['primary']}; border-color: {t['heading']}; }}
QPushButton#primary:disabled {{ background: {t['primary_disabled']}; border-color: {t['primary_disabled']}; color: {t['disabled']}; }}
QLineEdit, QDateEdit, QDoubleSpinBox, QSpinBox, QComboBox {{ background: {t['base']}; color: {t['text']}; border: 1px solid {t['button_border']};
    border-radius: 3px; padding: 3px 6px; selection-background-color: {t['selection']}; selection-color: {t['selection_text']}; }}
QComboBox QAbstractItemView {{ background: {t['base']}; color: {t['text']}; selection-background-color: {t['selection']}; selection-color: {t['selection_text']}; }}
QTableWidget, QListWidget {{ background: {t['base']}; alternate-background-color: {t['alt']}; color: {t['text']}; gridline-color: {t['grid']};
    border: 1px solid {t['grid']}; selection-background-color: {t['selection']}; selection-color: {t['selection_text']}; }}
QHeaderView::section {{ background: {t['header']}; color: {t['text']}; padding: 4px 6px; border: 0; border-right: 1px solid {t['grid']}; border-bottom: 1px solid {t['grid']}; }}
QTableCornerButton::section {{ background: {t['header']}; border: 0; }}
QScrollArea {{ background: {t['base']}; border: 1px solid {t['grid']}; }}
QScrollArea > QWidget > QWidget {{ background: {t['base']}; }}
QScrollBar:vertical {{ background: {t['window']}; width: 12px; margin: 0; }}
QScrollBar:horizontal {{ background: {t['window']}; height: 12px; margin: 0; }}
QScrollBar::handle {{ background: {t['button_border']}; border-radius: 5px; min-height: 24px; min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QFrame[frameShape="6"] {{ border: 1px solid {t['grid']}; border-radius: 4px; }}
QSplitter::handle {{ background: {t['grid']}; }}
QToolTip {{ background: {t['base']}; color: {t['text']}; border: 1px solid {t['button_border']}; }}
QMessageBox {{ background: {t['window']}; }}
QLabel#disclaimer {{ color: {t['disc_fg']}; background: {t['disc_bg']}; border-top: 1px solid {t['disc_border']}; padding: 4px 8px; font-style: italic; }}
QLabel#h1 {{ font-size: 15pt; font-weight: 600; color: {t['heading']}; }}
QLabel#hint {{ color: {t['muted']}; }}
QLabel#warn {{ color: {t['warn']}; }}
QLabel#error {{ color: {t['error']}; }}
QLabel#dropLabel {{ font-size: 13pt; color: {t['heading']}; }}
QFrame#drop {{ border: 2px dashed {t['drop_border']}; border-radius: 8px; background: {t['drop_bg']}; }}
QFrame#drop[hover="true"] {{ background: {t['drop_hover']}; border-color: {t['heading']}; }}
QProgressBar {{ border: 1px solid {t['button_border']}; border-radius: 3px; text-align: center; height: 16px; background: {t['base']}; color: {t['text']}; }}
QProgressBar::chunk {{ background: {t['progress']}; }}
"""


def apply_theme(name: str) -> str:
    """Apply 'system' | 'light' | 'dark' to the whole application. Returns the resolved name."""
    global _current
    app = QApplication.instance()
    _current = resolve(name)
    if app is None:
        return _current
    t = TOKENS[_current]
    app.setStyle("Fusion")                     # Fusion honours the palette fully on every Windows version
    app.setPalette(_palette(t))
    app.setStyleSheet(stylesheet(t))
    return _current


def set_role(widget: QWidget, role: str) -> None:
    """Give a label a named colour role ('warn', 'error', 'hint' or '' for none) and re-polish it."""
    widget.setObjectName(role)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
