"""Dark (default) and light themes."""
from __future__ import annotations

PALETTES = {
    "dark": {
        "bg": "#1B1D22", "panel": "#23262D", "panel2": "#2A2E37", "border": "#353A45", "text": "#E6E8EC",
        "muted": "#9AA3B2", "accent": "#3B82F6", "accent_hover": "#5B9BFF", "success": "#22C55E", "warning": "#F59E0B",
        "danger": "#EF4444", "sidebar": "#15171B", "selection": "#2F4B7C", "input": "#1F2228",
    },
    "light": {
        "bg": "#F3F5F8", "panel": "#FFFFFF", "panel2": "#EEF1F5", "border": "#D5DAE1", "text": "#1E2430",
        "muted": "#5D6778", "accent": "#2563EB", "accent_hover": "#3B82F6", "success": "#15803D", "warning": "#B45309",
        "danger": "#DC2626", "sidebar": "#E7EBF0", "selection": "#CFE0FF", "input": "#FFFFFF",
    },
}

CHART_COLORS = ["#3B82F6", "#22C55E", "#F59E0B", "#A855F7", "#06B6D4", "#EF4444", "#84CC16", "#EC4899", "#14B8A6",
                "#F97316", "#6366F1", "#94A3B8"]

current: dict = dict(PALETTES["dark"])


def stylesheet(name: str = "dark") -> str:
    p = PALETTES.get(name, PALETTES["dark"])
    current.clear()
    current.update(p)
    return f"""
    QWidget {{ background: {p['bg']}; color: {p['text']}; font-family: 'Segoe UI'; font-size: 10pt; }}
    QToolTip {{ background: {p['panel2']}; color: {p['text']}; border: 1px solid {p['border']}; padding: 4px; }}
    #Sidebar {{ background: {p['sidebar']}; border-right: 1px solid {p['border']}; }}
    #Sidebar QListWidget {{ background: transparent; border: none; outline: none; font-size: 10.5pt; }}
    #Sidebar QListWidget::item {{ padding: 9px 10px; border-radius: 6px; margin: 2px 8px; color: {p['muted']}; }}
    #Sidebar QListWidget::item:selected {{ background: {p['selection']}; color: {p['text']}; }}
    #Sidebar QListWidget::item:hover:!selected {{ background: {p['panel2']}; color: {p['text']}; }}
    #Brand {{ font-size: 15pt; font-weight: 600; color: {p['text']}; background: transparent; }}
    #BrandSub {{ font-size: 8.5pt; color: {p['muted']}; background: transparent; }}
    #Header {{ background: {p['panel']}; border-bottom: 1px solid {p['border']}; }}
    #PageTitle {{ font-size: 16pt; font-weight: 600; background: transparent; }}
    #PageSubtitle {{ color: {p['muted']}; background: transparent; }}
    #Card, QGroupBox {{ background: {p['panel']}; border: 1px solid {p['border']}; border-radius: 8px; }}
    QGroupBox {{ margin-top: 14px; padding: 12px 10px 10px 10px; font-weight: 600; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {p['muted']}; background: transparent; }}
    #Card QLabel, QGroupBox QLabel, QGroupBox QCheckBox, QGroupBox QRadioButton {{ background: transparent; }}
    #StatValue {{ font-size: 19pt; font-weight: 600; background: transparent; }}
    #StatLabel {{ color: {p['muted']}; font-size: 9pt; background: transparent; }}
    #Muted {{ color: {p['muted']}; background: transparent; }}
    #Banner {{ background: {p['panel2']}; border: 1px solid {p['border']}; border-left: 4px solid {p['accent']};
               border-radius: 6px; padding: 8px 10px; }}
    #BannerWarn {{ background: {p['panel2']}; border: 1px solid {p['border']}; border-left: 4px solid {p['warning']};
               border-radius: 6px; padding: 8px 10px; }}
    QPushButton {{ background: {p['panel2']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 6px 14px; }}
    QPushButton:hover {{ border-color: {p['accent']}; }}
    QPushButton:disabled {{ color: {p['muted']}; background: {p['panel']}; border-color: {p['panel2']}; }}
    QPushButton#Primary {{ background: {p['accent']}; border-color: {p['accent']}; color: white; font-weight: 600; }}
    QPushButton#Primary:hover {{ background: {p['accent_hover']}; }}
    QPushButton#Primary:disabled {{ background: {p['panel2']}; color: {p['muted']}; border-color: {p['border']}; }}
    QPushButton#Danger {{ border-color: {p['danger']}; color: {p['danger']}; }}
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QPlainTextEdit, QTextEdit, QTextBrowser {{
        background: {p['input']}; border: 1px solid {p['border']}; border-radius: 5px; padding: 5px;
        selection-background-color: {p['selection']}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {p['accent']}; }}
    QComboBox QAbstractItemView {{ background: {p['panel']}; selection-background-color: {p['selection']}; }}
    QTableView {{ background: {p['panel']}; alternate-background-color: {p['panel2']}; gridline-color: {p['border']};
                  border: 1px solid {p['border']}; border-radius: 6px; selection-background-color: {p['selection']};
                  selection-color: {p['text']}; }}
    QHeaderView::section {{ background: {p['panel2']}; color: {p['muted']}; border: none; border-right: 1px solid {p['border']};
                            border-bottom: 1px solid {p['border']}; padding: 5px; font-weight: 600; }}
    QTabWidget::pane {{ border: 1px solid {p['border']}; border-radius: 6px; top: -1px; background: {p['panel']}; }}
    QTabBar::tab {{ background: {p['panel2']}; padding: 7px 14px; border: 1px solid {p['border']}; border-bottom: none;
                    border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; color: {p['muted']}; }}
    QTabBar::tab:selected {{ background: {p['panel']}; color: {p['text']}; }}
    QProgressBar {{ background: {p['input']}; border: 1px solid {p['border']}; border-radius: 5px; text-align: center;
                    height: 16px; }}
    QProgressBar::chunk {{ background: {p['accent']}; border-radius: 4px; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; }}
    QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 4px; min-height: 30px; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; }}
    QScrollBar::handle:horizontal {{ background: {p['border']}; border-radius: 4px; min-width: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QListWidget {{ background: {p['panel']}; border: 1px solid {p['border']}; border-radius: 6px; }}
    QCheckBox, QRadioButton {{ background: transparent; spacing: 6px; }}
    QStatusBar {{ background: {p['sidebar']}; color: {p['muted']}; }}
    QMenu {{ background: {p['panel']}; border: 1px solid {p['border']}; }}
    QMenu::item:selected {{ background: {p['selection']}; }}
    QSplitter::handle {{ background: {p['border']}; }}
    QScrollArea {{ border: none; }}
    """


def color(name: str) -> str:
    return current.get(name, "#888888")
