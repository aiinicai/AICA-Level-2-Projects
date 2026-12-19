"""Theme stylesheets, palette builder, and dark-mode detection for PyQt6 UI."""

from __future__ import annotations

import os
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication

LIGHT_QSS = """
QMainWindow, QDialog, QMessageBox {
    background-color: #F1F5F9;
    color: #0F172A;
}
QWidget {
    color: #0F172A;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 12px;
}
QLabel, QCheckBox {
    color: #0F172A;
    background-color: transparent;
}
QFrame#sidebar {
    background-color: #FFFFFF;
    border-right: 1px solid #CBD5E1;
}
QLabel#sidebarHeading {
    color: #475569;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    padding-top: 4px;
}
QPushButton#navBtn {
    text-align: left;
    background-color: transparent;
    color: #1E293B;
    border: none;
    border-radius: 5px;
    padding: 7px 10px;
    font-weight: 600;
}
QPushButton#navBtn:hover {
    background-color: #E2E8F0;
}
QPushButton#navBtn:checked {
    background-color: #DBEAFE;
    color: #1E40AF;
}
QGroupBox {
    font-weight: 600;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    margin-top: 10px;
    padding: 14px 10px 8px 10px;
    background-color: #FFFFFF;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 6px;
    color: #0F172A;
    background-color: #FFFFFF;
}
QPushButton {
    background-color: #1E40AF;
    color: #FFFFFF;
    border: none;
    border-radius: 5px;
    padding: 5px 10px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton:hover { background-color: #1D4ED8; }
QPushButton:disabled { background-color: #94A3B8; color: #F1F5F9; }
QPushButton#secondaryBtn { background-color: #E2E8F0; color: #0F172A; border: 1px solid #CBD5E1; }
QPushButton#secondaryBtn:hover { background-color: #CBD5E1; }
QPushButton#themeBtn {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #475569;
    border-radius: 5px;
    padding: 2px;
    font-size: 14px;
}
QPushButton#themeBtn:hover { background-color: #334155; }
QPushButton#dangerBtn { background-color: #DC2626; color: #FFFFFF; }
QPushButton#dangerBtn:hover { background-color: #B91C1C; }
QPushButton#successBtn { background-color: #047857; color: #FFFFFF; }
QPushButton#successBtn:hover { background-color: #065F46; }
QPushButton#warningBtn { background-color: #B45309; color: #FFFFFF; }
QPushButton#warningBtn:hover { background-color: #92400E; }
QTableWidget, QListWidget {
    background-color: #FFFFFF;
    color: #0F172A;
    gridline-color: #E2E8F0;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}
QHeaderView::section {
    background-color: #F1F5F9;
    color: #0F172A;
    font-weight: 600;
    padding: 5px 7px;
    border: none;
    border-bottom: 1px solid #CBD5E1;
    border-right: 1px solid #E2E8F0;
}
QLineEdit, QPlainTextEdit {
    border: 1px solid #94A3B8;
    border-radius: 4px;
    padding: 4px 6px;
    background-color: #FFFFFF;
    color: #0F172A;
}
QDoubleSpinBox {
    border: 1px solid #94A3B8;
    border-radius: 4px;
    padding: 3px 5px;
    background-color: #FFFFFF;
    color: #0F172A;
}
QComboBox {
    border: 1px solid #94A3B8;
    border-radius: 4px;
    padding: 4px 22px 4px 7px;
    background-color: #FFFFFF;
    color: #0F172A;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 18px;
    border-left: 1px solid #CBD5E1;
}
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}
QLineEdit[readOnly="true"] {
    background-color: #F1F5F9;
    color: #334155;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border: 1.5px solid #475569;
    border-radius: 3px;
    background-color: #FFFFFF;
}
QCheckBox::indicator:checked {
    background-color: #1E40AF;
    border-color: #1E40AF;
}
QTabWidget::pane {
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    background-color: #FFFFFF;
}
QTabWidget::tab-bar {
    alignment: left;
}
QTabBar::tab {
    background-color: #E2E8F0;
    color: #0F172A;
    padding: 6px 12px;
    margin-right: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    font-weight: 600;
    text-align: left;
}
QTabBar::tab:selected {
    background-color: #1E40AF;
    color: #FFFFFF;
}
QScrollArea {
    background-color: transparent;
    border: none;
}
"""


DARK_QSS = """
QMainWindow, QDialog, QMessageBox {
    background-color: #0B1120;
    color: #F8FAFC;
}
QWidget {
    color: #F8FAFC;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 12px;
}
QLabel, QCheckBox {
    color: #F8FAFC;
    background-color: transparent;
}
QFrame#sidebar {
    background-color: #111827;
    border-right: 1px solid #334155;
}
QLabel#sidebarHeading {
    color: #94A3B8;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    padding-top: 4px;
}
QPushButton#navBtn {
    text-align: left;
    background-color: transparent;
    color: #CBD5E1;
    border: none;
    border-radius: 5px;
    padding: 7px 10px;
    font-weight: 600;
}
QPushButton#navBtn:hover {
    background-color: #1E293B;
}
QPushButton#navBtn:checked {
    background-color: #1E3A8A;
    color: #FFFFFF;
}
QGroupBox {
    font-weight: 600;
    color: #F8FAFC;
    border: 1px solid #334155;
    border-radius: 6px;
    margin-top: 10px;
    padding: 14px 10px 8px 10px;
    background-color: #111827;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 6px;
    color: #93C5FD;
    background-color: #111827;
}
QPushButton {
    background-color: #2563EB;
    color: #FFFFFF;
    border: none;
    border-radius: 5px;
    padding: 5px 10px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton:hover { background-color: #3B82F6; }
QPushButton:disabled { background-color: #475569; color: #94A3B8; }
QPushButton#secondaryBtn { background-color: #1E293B; color: #F8FAFC; border: 1px solid #475569; }
QPushButton#secondaryBtn:hover { background-color: #334155; }
QPushButton#themeBtn {
    background-color: #1E293B;
    color: #FDE047;
    border: 1px solid #475569;
    border-radius: 5px;
    padding: 2px;
    font-size: 14px;
}
QPushButton#themeBtn:hover { background-color: #334155; }
QPushButton#dangerBtn { background-color: #DC2626; color: #FFFFFF; }
QPushButton#dangerBtn:hover { background-color: #EF4444; }
QPushButton#successBtn { background-color: #059669; color: #FFFFFF; }
QPushButton#successBtn:hover { background-color: #10B981; }
QPushButton#warningBtn { background-color: #D97706; color: #FFFFFF; }
QPushButton#warningBtn:hover { background-color: #F59E0B; }
QTableWidget, QListWidget {
    background-color: #0F172A;
    color: #F8FAFC;
    gridline-color: #334155;
    border: 1px solid #334155;
    border-radius: 4px;
    selection-background-color: #1D4ED8;
    selection-color: #FFFFFF;
}
QHeaderView::section {
    background-color: #1E293B;
    color: #F8FAFC;
    font-weight: 600;
    padding: 5px 7px;
    border: none;
    border-bottom: 1px solid #334155;
    border-right: 1px solid #334155;
}
QLineEdit, QPlainTextEdit {
    border: 1px solid #475569;
    border-radius: 4px;
    padding: 4px 6px;
    background-color: #1E293B;
    color: #F8FAFC;
}
QDoubleSpinBox {
    border: 1px solid #475569;
    border-radius: 4px;
    padding: 3px 5px;
    background-color: #1E293B;
    color: #F8FAFC;
}
QComboBox {
    border: 1px solid #475569;
    border-radius: 4px;
    padding: 4px 22px 4px 7px;
    background-color: #1E293B;
    color: #F8FAFC;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 18px;
    border-left: 1px solid #475569;
}
QComboBox QAbstractItemView {
    background-color: #1E293B;
    color: #F8FAFC;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
}
QLineEdit[readOnly="true"] {
    background-color: #0F172A;
    color: #94A3B8;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border: 1.5px solid #94A3B8;
    border-radius: 3px;
    background-color: #1E293B;
}
QCheckBox::indicator:checked {
    background-color: #2563EB;
    border-color: #60A5FA;
}
QTabWidget::pane {
    border: 1px solid #334155;
    border-radius: 4px;
    background-color: #111827;
}
QTabWidget::tab-bar {
    alignment: left;
}
QTabBar::tab {
    background-color: #1E293B;
    color: #CBD5E1;
    padding: 6px 12px;
    margin-right: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    font-weight: 600;
    text-align: left;
}
QTabBar::tab:selected {
    background-color: #2563EB;
    color: #FFFFFF;
}
QScrollArea {
    background-color: transparent;
    border: none;
}
"""


def build_palette(dark_mode: bool) -> QPalette:
    pal = QPalette()
    if dark_mode:
        pal.setColor(QPalette.ColorRole.Window, QColor("#0B1120"))
        pal.setColor(QPalette.ColorRole.WindowText, QColor("#F8FAFC"))
        pal.setColor(QPalette.ColorRole.Base, QColor("#0F172A"))
        pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#1E293B"))
        pal.setColor(QPalette.ColorRole.Text, QColor("#F8FAFC"))
        pal.setColor(QPalette.ColorRole.Button, QColor("#1E293B"))
        pal.setColor(QPalette.ColorRole.ButtonText, QColor("#F8FAFC"))
        pal.setColor(QPalette.ColorRole.Highlight, QColor("#2563EB"))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#94A3B8"))
    else:
        pal.setColor(QPalette.ColorRole.Window, QColor("#F1F5F9"))
        pal.setColor(QPalette.ColorRole.WindowText, QColor("#0F172A"))
        pal.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#F8FAFC"))
        pal.setColor(QPalette.ColorRole.Text, QColor("#0F172A"))
        pal.setColor(QPalette.ColorRole.Button, QColor("#E2E8F0"))
        pal.setColor(QPalette.ColorRole.ButtonText, QColor("#0F172A"))
        pal.setColor(QPalette.ColorRole.Highlight, QColor("#1E40AF"))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#64748B"))
    return pal


def _detect_system_dark_mode() -> bool:
    app = QApplication.instance()
    if isinstance(app, QApplication):
        try:
            return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
        except Exception:
            pass
    return False


