"""Colours and the application style sheet."""
BLUE = "#1F3A68"
BLUE_LIGHT = "#E8EEF7"
RED = "#C62828"
GREEN = "#2E7D32"
AMBER = "#B26A00"
GREY = "#5F6B7A"

STYLE = f"""
QWidget {{ background: #FFFFFF; color: #1B2430; font-family: 'Segoe UI'; font-size: 10pt; }}
QFrame#Sidebar {{ background: {BLUE}; }}
QFrame#Sidebar QPushButton {{ background: transparent; color: #DCE5F2; text-align: left; padding: 9px 16px;
    border: none; font-size: 10pt; }}
QFrame#Sidebar QPushButton:hover {{ background: #2A4B82; color: white; }}
QFrame#Sidebar QPushButton:checked {{ background: #FFFFFF; color: {BLUE}; font-weight: 600; }}
QLabel#AppTitle {{ background: {BLUE}; color: white; font-size: 14pt; font-weight: 700; padding: 14px 16px 2px 16px; }}
QLabel#AppSub {{ background: {BLUE}; color: #AFC2E0; font-size: 8pt; padding: 0 16px 12px 16px; }}
QLabel#PageTitle {{ font-size: 16pt; font-weight: 600; color: {BLUE}; padding-bottom: 4px; }}
QLabel#Hint {{ color: {GREY}; }}
QLabel#Banner {{ background: #FFF4E5; color: {AMBER}; border: 1px solid #F3C98B; border-radius: 4px; padding: 8px; }}
QLabel#BannerRed {{ background: #FDECEA; color: {RED}; border: 1px solid #F5B5B0; border-radius: 4px; padding: 8px; }}
QFrame#Card {{ background: {BLUE_LIGHT}; border-radius: 6px; }}
QFrame#Card QLabel {{ background: transparent; }}
QLabel#CardValue {{ font-size: 18pt; font-weight: 700; color: {BLUE}; }}
QLabel#CardLabel {{ color: {GREY}; font-size: 9pt; }}
QPushButton {{ background: #FFFFFF; color: {BLUE}; border: 1px solid {BLUE}; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ background: {BLUE_LIGHT}; }}
QPushButton:disabled {{ color: #9AA5B4; border-color: #C9D1DC; }}
QPushButton#Primary {{ background: {BLUE}; color: white; font-weight: 600; padding: 10px 18px; }}
QPushButton#Primary:hover {{ background: #2A4B82; }}
QPushButton#Danger {{ color: {RED}; border-color: {RED}; }}
QLineEdit, QComboBox, QSpinBox, QDateEdit, QPlainTextEdit, QTextEdit {{ border: 1px solid #C9D1DC; border-radius: 4px; padding: 4px; }}
QTableWidget, QTableView {{ gridline-color: #E3E8EF; selection-background-color: {BLUE_LIGHT}; selection-color: #1B2430; }}
QHeaderView::section {{ background: {BLUE}; color: white; padding: 5px; border: none; border-right: 1px solid #2A4B82; }}
QProgressBar {{ border: 1px solid #C9D1DC; border-radius: 4px; text-align: center; height: 18px; }}
QProgressBar::chunk {{ background: {BLUE}; }}
QTabBar::tab {{ padding: 6px 14px; }}
QTabBar::tab:selected {{ color: {BLUE}; font-weight: 600; border-bottom: 2px solid {BLUE}; }}
QGroupBox {{ border: 1px solid #DCE3EC; border-radius: 6px; margin-top: 12px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {BLUE}; font-weight: 600; }}
"""

STATUS_COLORS = {
    "Moved": GREEN, "Preview - ready to file": GREEN, "Manual review": AMBER, "Duplicate": AMBER,
    "Error": RED, "Skipped": GREY, "Undone": GREY,
}
