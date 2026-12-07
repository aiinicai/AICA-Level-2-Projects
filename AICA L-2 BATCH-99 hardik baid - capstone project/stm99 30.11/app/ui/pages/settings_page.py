"""Application Settings & Audit Trail Page (Section 22 & 26)."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget, QFormLayout,
    QLineEdit, QComboBox, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox,
)
from app.models.enums import REPORTING_UNITS
from app.ui.context import AppContext


class SettingsPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        hdr = QLabel("Application Settings & Audit Trail")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        layout.addWidget(hdr)

        tabs = QTabWidget()

        # Tab 1: Settings
        t1 = QWidget()
        f = QFormLayout(t1)
        self.ed_firm = QLineEdit()
        self.cb_unit = QComboBox()
        self.cb_unit.addItems(REPORTING_UNITS)
        self.ed_fy = QLineEdit("2025-26")
        self.ed_tally_dsn = QLineEdit("TallyODBC_9000")
        self.ed_tally_host = QLineEdit("localhost")
        self.ed_tally_port = QLineEdit("9000")
        self.ed_tally_driver = QLineEdit("Tally ODBC Driver")
        self.ed_pass = QLineEdit()
        self.ed_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.ed_pass.setPlaceholderText("Leave blank to disable password lock")
        btn_save = QPushButton("Save Settings")
        btn_save.setProperty("primary", "true")
        btn_save.clicked.connect(self._save_settings)

        f.addRow("CA Firm Name (for Working Papers):", self.ed_firm)
        f.addRow("Default Reporting Unit:", self.cb_unit)
        f.addRow("Default Financial Year:", self.ed_fy)
        f.addRow("Tally ODBC DSN:", self.ed_tally_dsn)
        f.addRow("Tally ODBC Host:", self.ed_tally_host)
        f.addRow("Tally ODBC Port:", self.ed_tally_port)
        f.addRow("Tally ODBC Driver:", self.ed_tally_driver)
        f.addRow("Data Folder:", QLabel(str(self.ctx.paths["root"])))
        f.addRow("Application Password (Optional):", self.ed_pass)
        f.addRow("", btn_save)
        tabs.addTab(t1, "General Settings")

        # Tab 2: Audit Trail
        t2 = QWidget()
        tl = QVBoxLayout(t2)
        btn_ref = QPushButton("Refresh Audit Logs")
        btn_ref.clicked.connect(self.refresh)
        tl.addWidget(btn_ref)
        self.tbl_audit = QTableWidget(0, 7)
        self.tbl_audit.setHorizontalHeaderLabels(["Timestamp", "User", "Client", "FY", "Activity", "Description", "New Value"])
        self.tbl_audit.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_audit.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tl.addWidget(self.tbl_audit)
        tabs.addTab(t2, "Audit Trail")

        layout.addWidget(tabs, 1)

    def refresh(self):
        self.ed_firm.setText(self.ctx.repo.get_setting("firm_name", ""))
        self.cb_unit.setCurrentText(self.ctx.repo.get_setting("default_unit", "Rupees"))
        self.ed_fy.setText(self.ctx.repo.get_setting("default_fy", "2025-26"))
        self.ed_tally_dsn.setText(self.ctx.repo.get_setting("tally_odbc_dsn", "TallyODBC_9000"))
        self.ed_tally_host.setText(self.ctx.repo.get_setting("tally_odbc_host", "localhost"))
        self.ed_tally_port.setText(self.ctx.repo.get_setting("tally_odbc_port", "9000"))
        self.ed_tally_driver.setText(self.ctx.repo.get_setting("tally_odbc_driver", "Tally ODBC Driver"))
        self.ed_pass.setText(self.ctx.repo.get_setting("app_password", ""))

        logs = self.ctx.repo.get_audit_logs(limit=300)
        self.tbl_audit.setRowCount(len(logs))
        for r, l in enumerate(logs):
            self.tbl_audit.setItem(r, 0, QTableWidgetItem(l["created_at"]))
            self.tbl_audit.setItem(r, 1, QTableWidgetItem(l["user_name"]))
            self.tbl_audit.setItem(r, 2, QTableWidgetItem(l.get("client_name") or ""))
            self.tbl_audit.setItem(r, 3, QTableWidgetItem(l.get("fy_label") or ""))
            self.tbl_audit.setItem(r, 4, QTableWidgetItem(l["activity"]))
            self.tbl_audit.setItem(r, 5, QTableWidgetItem(l["description"]))
            self.tbl_audit.setItem(r, 6, QTableWidgetItem(l["new_value"]))

    def _save_settings(self):
        self.ctx.repo.set_setting("firm_name", self.ed_firm.text().strip())
        self.ctx.repo.set_setting("default_unit", self.cb_unit.currentText())
        self.ctx.repo.set_setting("default_fy", self.ed_fy.text().strip())
        self.ctx.repo.set_setting("tally_odbc_dsn", self.ed_tally_dsn.text().strip())
        self.ctx.repo.set_setting("tally_odbc_host", self.ed_tally_host.text().strip())
        self.ctx.repo.set_setting("tally_odbc_port", self.ed_tally_port.text().strip())
        self.ctx.repo.set_setting("tally_odbc_driver", self.ed_tally_driver.text().strip())
        self.ctx.repo.set_setting("app_password", self.ed_pass.text())
        QMessageBox.information(self, "Saved", "Application settings saved.")
