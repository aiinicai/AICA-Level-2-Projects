from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtSvg import QSvgRenderer

PALETTES = {
    "light": dict(bg="#F4F6FA", panel="#FFFFFF", side="#14263D", side_text="#C9D6E8", side_hover="#1E3A5F",
                  text="#1B2430", muted="#6B7788", border="#DCE2EB", accent="#1F6FEB", accent_text="#FFFFFF",
                  ok="#1E8E5A", warn="#C77700", bad="#C62F3E", row_alt="#F7F9FC", sel="#DCE9FF", input="#FFFFFF"),
    "dark": dict(bg="#0F1722", panel="#172233", side="#0A111B", side_text="#9FB1C8", side_hover="#16263B",
                 text="#E6ECF5", muted="#8DA0B8", border="#2A3A52", accent="#4C8DFF", accent_text="#FFFFFF",
                 ok="#3CC283", warn="#E0A030", bad="#F0606E", row_alt="#1B283B", sel="#23406E", input="#111B2A"),
}

_ICONS = {
    "dashboard": '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/>',
    "clients": '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    "explorer": '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
    "classify": '<path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/>',
    "duplicates": '<rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "missing": '<polyline points="9 11 12 14 22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>',
    "review": '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
    "downloads": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    "security": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "reports": '<line x1="12" y1="20" x2="12" y2="10"/><line x1="18" y1="20" x2="18" y2="4"/><line x1="6" y1="20" x2="6" y2="16"/>',
    "settings": '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
    "activity": '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
}


def icon(name: str, color: str, size: int = 22) -> QIcon:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{_ICONS[name]}</svg>')
    r = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    r.render(p)
    p.end()
    return QIcon(pm)


def stylesheet(mode: str) -> str:
    c = PALETTES.get(mode, PALETTES["light"])
    return f"""
* {{ font-family: 'Segoe UI', 'Inter', sans-serif; font-size: 13px; }}
QMainWindow, QWidget#page, QDialog {{ background: {c['bg']}; color: {c['text']}; }}
QWidget {{ color: {c['text']}; }}
QWidget#sideWrap {{ background: {c['side']}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QLabel#title {{ font-size: 22px; font-weight: 600; }}
QLabel#subtitle, QLabel#muted {{ color: {c['muted']}; }}
QLabel#cardValue {{ font-size: 26px; font-weight: 700; }}
QLabel#cardTitle {{ color: {c['muted']}; font-size: 12px; }}
QFrame#card, QGroupBox {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 10px; }}
QGroupBox {{ margin-top: 14px; padding: 14px 10px 10px 10px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {c['muted']}; }}
QListWidget#sidebar {{ background: {c['side']}; border: none; outline: 0; padding: 8px 6px; }}
QListWidget#sidebar::item {{ color: {c['side_text']}; padding: 10px 12px; border-radius: 8px; margin: 1px 0; }}
QListWidget#sidebar::item:hover {{ background: {c['side_hover']}; }}
QListWidget#sidebar::item:selected {{ background: {c['accent']}; color: white; }}
QLabel#brand {{ background: {c['side']}; color: white; font-size: 15px; font-weight: 700; padding: 16px 16px 6px 16px; }}
QLabel#brandSub {{ background: {c['side']}; color: {c['side_text']}; font-size: 11px; padding: 0 16px 8px 16px; }}
QPushButton {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: {c['accent']}; }}
QPushButton:disabled {{ color: {c['muted']}; background: {c['bg']}; }}
QPushButton#primary {{ background: {c['accent']}; color: {c['accent_text']}; border: 1px solid {c['accent']}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {c['accent']}; opacity: .9; }}
QPushButton#danger {{ color: {c['bad']}; border-color: {c['bad']}; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit, QDateEdit, QTimeEdit {{
  background: {c['input']}; border: 1px solid {c['border']}; border-radius: 6px; padding: 5px 8px; selection-background-color: {c['accent']}; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {c['accent']}; }}
QTableWidget, QTreeWidget, QListWidget {{ background: {c['panel']}; alternate-background-color: {c['row_alt']};
  border: 1px solid {c['border']}; border-radius: 8px; gridline-color: {c['border']}; selection-background-color: {c['sel']}; selection-color: {c['text']}; }}
QHeaderView::section {{ background: {c['bg']}; color: {c['muted']}; border: none; border-bottom: 1px solid {c['border']}; padding: 7px 8px; font-weight: 600; }}
QTabWidget::pane {{ border: 1px solid {c['border']}; border-radius: 8px; background: {c['panel']}; top: -1px; }}
QTabBar::tab {{ background: transparent; padding: 8px 16px; color: {c['muted']}; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {c['accent']}; border-bottom: 2px solid {c['accent']}; font-weight: 600; }}
QProgressBar {{ background: {c['border']}; border: none; border-radius: 5px; height: 10px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 5px; }}
QStatusBar {{ background: {c['panel']}; border-top: 1px solid {c['border']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 5px; min-height: 24px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 5px; min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QToolTip {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['border']}; }}
QMenu {{ background: {c['panel']}; border: 1px solid {c['border']}; padding: 4px; }}
QMenu::item {{ padding: 6px 20px; border-radius: 4px; }}
QMenu::item:selected {{ background: {c['sel']}; }}
QCheckBox {{ spacing: 6px; }}
"""
