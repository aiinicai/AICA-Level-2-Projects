"""Explicit light palette and styled scroll surfaces, independent of OS theme."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QWidget


def apply_theme(app: QApplication):
    app.setStyle('Fusion')
    # Qt 6.8 supports an application-level colour scheme override. The explicit
    # palette and named QSS surfaces below also cover older supported bindings.
    hints = app.styleHints()
    if hasattr(hints, 'setColorScheme') and hasattr(Qt, 'ColorScheme'):
        hints.setColorScheme(Qt.ColorScheme.Light)
    palette = QPalette()
    roles = {
        'Window': '#f4f7fb', 'WindowText': '#26364c',
        'Base': '#ffffff', 'AlternateBase': '#f7f9fc',
        'Text': '#26364c', 'Button': '#f8fafc', 'ButtonText': '#26364c',
        'BrightText': '#ffffff', 'Highlight': '#d5ecea',
        'HighlightedText': '#173352', 'ToolTipBase': '#ffffff',
        'ToolTipText': '#26364c', 'PlaceholderText': '#65758a',
        'Light': '#ffffff', 'Midlight': '#edf2f7', 'Mid': '#b8c6d6',
        'Dark': '#8394a8', 'Shadow': '#51657e', 'Link': '#176a91',
        'LinkVisited': '#65528c', 'Accent': '#16848a',
    }
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive, QPalette.ColorGroup.Disabled):
        for name, value in roles.items():
            if hasattr(QPalette.ColorRole, name):
                palette.setColor(group, getattr(QPalette.ColorRole, name), QColor(value))
    for name in ('WindowText', 'Text', 'ButtonText', 'PlaceholderText'):
        palette.setColor(QPalette.ColorGroup.Disabled, getattr(QPalette.ColorRole, name), QColor('#778397'))
    app.setPalette(palette)
    app.setStyleSheet((Path(__file__).resolve().parent.parent / 'resources' / 'theme.qss').read_text(encoding='utf-8'))


def light_surface(widget: QWidget, name: str):
    """Ensure plain QWidget and QScrollArea viewport backgrounds are painted."""
    widget.setObjectName(name)
    widget.setAutoFillBackground(True)
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    return widget
