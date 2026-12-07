"""Modern professional light theme QSS for Genius Financial Statement Preparation Utility."""

LIGHT_THEME_QSS = """
QMainWindow, QWidget {
    background-color: #F8FAFC;
    color: #0F172A;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 10pt;
}

#Sidebar {
    background-color: #1B2A4A;
    border-right: 1px solid #0F172A;
}

#SidebarTitle {
    color: #FFFFFF;
    font-size: 11pt;
    font-weight: bold;
    padding: 14px 12px;
    border-bottom: 1px solid #2D436E;
}

#SidebarBtn {
    background-color: transparent;
    color: #CBD5E1;
    text-align: left;
    padding: 9px 14px;
    border: none;
    border-left: 3px solid transparent;
    font-size: 9.5pt;
}

#SidebarBtn:hover {
    background-color: #24365C;
    color: #FFFFFF;
}

#SidebarBtn[active="true"] {
    background-color: #2563EB;
    color: #FFFFFF;
    font-weight: bold;
    border-left: 3px solid #93C5FD;
}

#HeaderBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E2E8F0;
}

#AppHeaderTitle {
    font-size: 13pt;
    font-weight: bold;
    color: #1B2A4A;
}

#Card {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 6px;
}

#KpiValue {
    font-size: 18pt;
    font-weight: bold;
    color: #1B2A4A;
}

#KpiLabel {
    font-size: 9pt;
    color: #64748B;
}

QPushButton {
    background-color: #E2E8F0;
    color: #0F172A;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    padding: 6px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #CBD5E1;
}

QPushButton[primary="true"] {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #1D4ED8;
    font-weight: bold;
}

QPushButton[primary="true"]:hover {
    background-color: #1D4ED8;
}

QPushButton[danger="true"] {
    background-color: #DC2626;
    color: #FFFFFF;
    border: 1px solid #B91C1C;
}

QPushButton[success="true"] {
    background-color: #16A34A;
    color: #FFFFFF;
    border: 1px solid #15803D;
}

QLineEdit, QComboBox, QTextEdit, QPlainTextEdit, QSpinBox, QDateEdit {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    padding: 5px 8px;
    color: #0F172A;
}

QLineEdit:focus, QComboBox:focus, QTextEdit:focus {
    border: 1px solid #2563EB;
}

QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F8FAFC;
    gridline-color: #E2E8F0;
    border: 1px solid #CBD5E1;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}

QHeaderView::section {
    background-color: #F1F5F9;
    color: #1E293B;
    font-weight: bold;
    padding: 6px;
    border: none;
    border-right: 1px solid #CBD5E1;
    border-bottom: 1px solid #CBD5E1;
}

QTabWidget::pane {
    border: 1px solid #CBD5E1;
    background-color: #FFFFFF;
}

QTabBar::tab {
    background-color: #F1F5F9;
    color: #334155;
    padding: 7px 14px;
    border: 1px solid #CBD5E1;
    border-bottom: none;
    margin-right: 2px;
}

QTabBar::tab:selected {
    background-color: #FFFFFF;
    color: #1B2A4A;
    font-weight: bold;
    border-top: 2px solid #2563EB;
}

QGroupBox {
    font-weight: bold;
    border: 1px solid #CBD5E1;
    border-radius: 5px;
    margin-top: 10px;
    padding-top: 10px;
    background-color: #FFFFFF;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 5px;
    color: #1B2A4A;
}
"""
