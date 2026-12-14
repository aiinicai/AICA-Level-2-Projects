"""Professional QSS theme for ComplianceRadar."""

APP_QSS = """
QMainWindow, QDialog {
    background-color: #F4F6F9;
    color: #1E293B;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 10pt;
}

QToolBar {
    background-color: #1B365D;
    color: #FFFFFF;
    border: none;
    padding: 6px 10px;
    spacing: 8px;
}

QToolBar QToolButton {
    background-color: transparent;
    color: #FFFFFF;
    border: 1px solid rgba(255, 255, 255, 0.22);
    border-radius: 5px;
    padding: 6px 12px;
    font-weight: 600;
}

QToolBar QToolButton:hover {
    background-color: rgba(255, 255, 255, 0.16);
}

QToolBar QToolButton:pressed {
    background-color: rgba(255, 255, 255, 0.28);
}

QTabWidget::pane {
    border: 1px solid #CBD5E1;
    background: #FFFFFF;
    border-radius: 6px;
    top: -1px;
}

QTabBar::tab {
    background: #E2E8F0;
    color: #334155;
    padding: 8px 16px;
    margin-right: 3px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background: #FFFFFF;
    color: #1B365D;
    border: 1px solid #CBD5E1;
    border-bottom-color: #FFFFFF;
}

QGroupBox {
    font-weight: 600;
    color: #1B365D;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    margin-top: 10px;
    padding-top: 10px;
    background-color: #FFFFFF;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
}

QLineEdit, QComboBox, QSpinBox, QDateEdit, QTextEdit {
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    padding: 5px 8px;
    background-color: #FFFFFF;
    color: #0F172A;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus, QTextEdit:focus {
    border: 1.5px solid #2563EB;
}

QPushButton {
    background-color: #1B365D;
    color: #FFFFFF;
    border: none;
    border-radius: 5px;
    padding: 7px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #264B82;
}

QPushButton#secondaryBtn {
    background-color: #E2E8F0;
    color: #1E293B;
}

QPushButton#secondaryBtn:hover {
    background-color: #CBD5E1;
}

QPushButton#accentBtn {
    background-color: #0F766E;
    color: #FFFFFF;
}

QPushButton#accentBtn:hover {
    background-color: #0D9488;
}

QTableWidget {
    background-color: #FFFFFF;
    alternate-background-color: #F8FAFC;
    gridline-color: #E2E8F0;
    border: 1px solid #CBD5E1;
    border-radius: 4px;
    selection-background-color: #DBEAFE;
    selection-color: #0F172A;
}

QHeaderView::section {
    background-color: #F1F5F9;
    color: #1E293B;
    padding: 6px 8px;
    border: none;
    border-right: 1px solid #E2E8F0;
    border-bottom: 1px solid #CBD5E1;
    font-weight: 600;
}

QFrame#statCard {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 8px;
}

QLabel#staleBanner {
    background-color: #FEF3C7;
    color: #92400E;
    border: 1px solid #F59E0B;
    border-radius: 5px;
    padding: 8px 12px;
    font-weight: 600;
}
"""
