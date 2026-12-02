"""Trial Balance Template Generator & Importer Page (Section 6A & 6C)."""
import json
from pathlib import Path
import sys
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QGroupBox,
    QFileDialog, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QComboBox, QFormLayout, QInputDialog, QDialog, QLineEdit, QCheckBox, QTextEdit,
)
from app.io.tb_template import generate_tb_template, export_tb_for_grouping
from app.io.tb_importer import read_tb_file, auto_detect_columns, parse_and_validate_tb
from app.io.tally_odbc import (
    list_odbc_dsns,
    get_tally_odbc_diagnostics,
    test_tally_odbc_connection,
    fetch_trial_balance_from_tally_odbc,
)
from app.mcp.tally_mcp_server import TallyMCPServer
from app.engine.mapping_engine import auto_map_trial_balance
from app.utils.decimal_utils import ZERO, to_decimal, format_indian_number
from app.ui.context import AppContext
from app.ui.pages.ledger_editor_dialog import LedgerEditorDialog


class TallyImportDialog(QDialog):
    """Dialog for importing Trial Balance directly from Tally via ODBC or MCP Server."""

    def __init__(self, db_path: Path, repo=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import Trial Balance from Tally (ODBC & MCP Server)")
        self.resize(650, 520)
        self.db_path = db_path
        self.repo = repo
        self.fetched_result: dict | None = None
        self.source_label: str = "Tally ODBC"
        self._build_ui()
        self._load_saved_settings()

    def _build_ui(self):
        lay = QVBoxLayout(self)

        self.lbl_diag = QLabel("")
        self.lbl_diag.setWordWrap(True)
        self.lbl_diag.setStyleSheet("padding: 8px; border-radius: 4px; background: #F1F5F9; font-size: 9pt;")
        lay.addWidget(self.lbl_diag)

        grp_conn = QGroupBox("Tally ODBC Connection Settings")
        f = QFormLayout(grp_conn)

        dsn_row = QHBoxLayout()
        self.cb_dsn = QComboBox()
        self.cb_dsn.setEditable(True)
        self.cb_dsn.addItem("TallyODBC_9000")
        btn_dsns = QPushButton("Refresh DSNs")
        btn_dsns.clicked.connect(self._load_dsns)
        dsn_row.addWidget(self.cb_dsn, 1)
        dsn_row.addWidget(btn_dsns)

        hp_row = QHBoxLayout()
        self.ed_host = QLineEdit("localhost")
        self.ed_port = QLineEdit("9000")
        self.ed_port.setMaximumWidth(80)
        hp_row.addWidget(QLabel("Host:"))
        hp_row.addWidget(self.ed_host)
        hp_row.addWidget(QLabel("Port:"))
        hp_row.addWidget(self.ed_port)

        self.ed_driver = QLineEdit("Tally ODBC Driver64")
        self.ed_custom = QLineEdit()
        self.ed_custom.setPlaceholderText("Leave blank to use DSN; or enter ODBC string: Driver={Tally ODBC Driver64};Server=localhost;Port=9000;")
        self.ed_company = QLineEdit()
        self.ed_company.setPlaceholderText("Optional Company Name for audit remarks")
        self.chk_neg_dr = QCheckBox("Debit balances are negative in Tally ODBC (Default)")
        self.chk_neg_dr.setChecked(True)

        f.addRow("ODBC DSN:", dsn_row)
        f.addRow("Server & Port:", hp_row)
        f.addRow("ODBC Driver:", self.ed_driver)
        f.addRow("Custom Conn String:", self.ed_custom)
        f.addRow("Company Name:", self.ed_company)
        f.addRow("", self.chk_neg_dr)
        lay.addWidget(grp_conn)

        act_row = QHBoxLayout()
        btn_save_cfg = QPushButton("Save Settings")
        btn_save_cfg.clicked.connect(self._save_settings)
        btn_test = QPushButton("Test ODBC Connection")
        btn_test.clicked.connect(self._test_conn)
        btn_odbc = QPushButton("Fetch via Tally ODBC")
        btn_odbc.setProperty("primary", "true")
        btn_odbc.clicked.connect(self._fetch_odbc)
        btn_mcp = QPushButton("Fetch via MCP Tool")
        btn_mcp.setProperty("success", "true")
        btn_mcp.clicked.connect(self._fetch_mcp)
        act_row.addWidget(btn_save_cfg)
        act_row.addWidget(btn_test)
        act_row.addWidget(btn_odbc)
        act_row.addWidget(btn_mcp)
        lay.addLayout(act_row)

        grp_mcp = QGroupBox("MCP Server Configuration (stdio JSON-RPC 2.0)")
        ml = QVBoxLayout(grp_mcp)
        cfg = {
            "mcpServers": {
                "genius-tally-mcp": {
                    "command": sys.executable,
                    "args": ["-m", "app.mcp.tally_mcp_server"],
                    "cwd": str(Path.cwd()),
                }
            }
        }
        self.txt_mcp = QTextEdit()
        self.txt_mcp.setReadOnly(True)
        self.txt_mcp.setPlainText(json.dumps(cfg, indent=2))
        self.txt_mcp.setMaximumHeight(125)
        ml.addWidget(QLabel("Add this snippet to Claude Desktop / Cursor / Antigravity MCP settings to control Tally imports externally:"))
        ml.addWidget(self.txt_mcp)
        lay.addWidget(grp_mcp)

        self._load_dsns()
        self._refresh_diagnostics()

    def _refresh_diagnostics(self):
        diag = get_tally_odbc_diagnostics()
        installs = len(diag["tally_installations"])
        if diag["ready"]:
            self.lbl_diag.setText(
                f"Tally ODBC Ready | Drivers: {', '.join(diag['tally_drivers']) or 'None'} | "
                f"DSNs: {', '.join(diag['tally_dsns']) or 'None'} | Tally folders: {installs}"
            )
            self.lbl_diag.setStyleSheet("padding: 8px; border-radius: 4px; background: #DCFCE7; color: #166534; font-size: 9pt;")
        else:
            self.lbl_diag.setText(
                f"Tally ODBC Driver/DSN not yet registered in 64-bit Windows ODBC (TallyPrime folders found: {installs}). "
                "Enable ODBC (Port 9000) in TallyPrime → F1 Help → Settings → Connectivity → Client/Server."
            )
            self.lbl_diag.setStyleSheet("padding: 8px; border-radius: 4px; background: #FEF3C7; color: #92400E; font-size: 9pt;")

    def _load_saved_settings(self):
        diag = get_tally_odbc_diagnostics()
        default_dsn = diag["tally_dsns"][0] if diag["tally_dsns"] else "TallyODBC_9000"
        default_drv = diag["tally_drivers"][0] if diag["tally_drivers"] else "Tally ODBC Driver64"

        if not self.repo:
            self.cb_dsn.setCurrentText(default_dsn)
            self.ed_driver.setText(default_drv)
            return

        saved_dsn = self.repo.get_setting("tally_odbc_dsn", default_dsn)
        # If saved DSN is not registered but a live Tally DSN exists, auto-switch to live DSN
        if diag["tally_dsns"] and saved_dsn not in diag["tally_dsns"]:
            saved_dsn = diag["tally_dsns"][0]
        self.cb_dsn.setCurrentText(saved_dsn)

        self.ed_host.setText(self.repo.get_setting("tally_odbc_host", "localhost"))
        port = self.repo.get_setting("tally_odbc_port", "9000")
        if "_" in saved_dsn and saved_dsn.split("_")[-1].isdigit():
            port = saved_dsn.split("_")[-1]
        self.ed_port.setText(port)

        saved_drv = self.repo.get_setting("tally_odbc_driver", default_drv)
        if diag["tally_drivers"] and saved_drv not in diag["tally_drivers"]:
            saved_drv = diag["tally_drivers"][0]
        self.ed_driver.setText(saved_drv)

        saved_custom = self.repo.get_setting("tally_odbc_custom_conn", "")
        # Clear accidental folder path if previously saved
        if saved_custom and "=" not in saved_custom:
            saved_custom = ""
        self.ed_custom.setText(saved_custom)
        self.ed_company.setText(self.repo.get_setting("tally_odbc_company", ""))
        self.chk_neg_dr.setChecked(self.repo.get_setting("tally_odbc_neg_dr", "1") == "1")

    def _save_settings(self, silent: bool = False):
        if not self.repo:
            return
        self.repo.set_setting("tally_odbc_dsn", self.cb_dsn.currentText().strip())
        self.repo.set_setting("tally_odbc_host", self.ed_host.text().strip())
        self.repo.set_setting("tally_odbc_port", self.ed_port.text().strip())
        self.repo.set_setting("tally_odbc_driver", self.ed_driver.text().strip())
        self.repo.set_setting("tally_odbc_custom_conn", self.ed_custom.text().strip())
        self.repo.set_setting("tally_odbc_company", self.ed_company.text().strip())
        self.repo.set_setting("tally_odbc_neg_dr", "1" if self.chk_neg_dr.isChecked() else "0")
        if not silent:
            QMessageBox.information(self, "Saved", "Tally ODBC settings saved.")

    def _load_dsns(self):
        current = self.cb_dsn.currentText()
        dsns = list_odbc_dsns()
        self.cb_dsn.clear()
        for d in dsns:
            self.cb_dsn.addItem(d["dsn"])
        if self.cb_dsn.findText("TallyODBC_9000") < 0:
            self.cb_dsn.addItem("TallyODBC_9000")
        if current:
            self.cb_dsn.setCurrentText(current)

    def _test_conn(self):
        self._save_settings(silent=True)
        try:
            res = test_tally_odbc_connection(
                dsn=self.cb_dsn.currentText(),
                custom_conn_str=self.ed_custom.text(),
                host=self.ed_host.text(),
                port=self.ed_port.text(),
                driver=self.ed_driver.text(),
            )
            QMessageBox.information(
                self,
                "Tally ODBC Connected",
                f"Connected successfully!\nOpen Companies: {', '.join(res['companies']) or 'None detected'}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Connection Failed", str(exc))

    def _fetch_odbc(self):
        self._save_settings(silent=True)
        try:
            self.fetched_result = fetch_trial_balance_from_tally_odbc(
                dsn=self.cb_dsn.currentText(),
                custom_conn_str=self.ed_custom.text(),
                company_name=self.ed_company.text(),
                debit_is_negative=self.chk_neg_dr.isChecked(),
                host=self.ed_host.text(),
                port=self.ed_port.text(),
                driver=self.ed_driver.text(),
            )
            self.source_label = f"Tally ODBC ({self.cb_dsn.currentText()})"
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Tally ODBC Error", str(exc))

    def _fetch_mcp(self):
        self._save_settings(silent=True)
        try:
            server = TallyMCPServer(db_path=self.db_path)
            resp = server.handle_request({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "fetch_tally_trial_balance",
                    "arguments": {
                        "dsn": self.cb_dsn.currentText(),
                        "custom_conn_str": self.ed_custom.text(),
                        "company_name": self.ed_company.text(),
                        "debit_is_negative": self.chk_neg_dr.isChecked(),
                    },
                },
            })
            if not resp or "error" in resp:
                raise RuntimeError((resp or {}).get("error", {}).get("message", "Unknown MCP error"))
            payload_text = resp["result"]["content"][0]["text"]
            self.fetched_result = json.loads(payload_text)
            self.source_label = f"Tally MCP ({self.cb_dsn.currentText()})"
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Tally MCP Error", str(exc))


class TrialBalancePage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._df = None
        self._tally_res: dict | None = None
        self._file_path = ""
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        hdr = QLabel("Trial Balance Utility (Template, Import & Validation)")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        layout.addWidget(hdr)

        grp_actions = QGroupBox("Trial Balance Actions")
        grid = QGridLayout(grp_actions)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)

        btn_tpl = QPushButton("1. Download Blank Excel Template")
        btn_tpl.setMinimumHeight(34)
        btn_tpl.clicked.connect(self._download_template)

        btn_browse = QPushButton("2. Browse & Load TB (XLSX / XLS / CSV)")
        btn_browse.setMinimumHeight(34)
        btn_browse.setProperty("primary", "true")
        btn_browse.clicked.connect(self._browse_file)

        btn_tally = QPushButton("3. Import from Tally (ODBC / MCP)")
        btn_tally.setMinimumHeight(34)
        btn_tally.setProperty("success", "true")
        btn_tally.clicked.connect(self._open_tally_dialog)

        btn_export_grp = QPushButton("4. Export Imported TB for Grouping (.xlsx)")
        btn_export_grp.setMinimumHeight(34)
        btn_export_grp.clicked.connect(self._export_for_grouping)

        btn_import_regrouped = QPushButton("5. Import Regrouped TB (.xlsx)")
        btn_import_regrouped.setMinimumHeight(34)
        btn_import_regrouped.setProperty("primary", "true")
        btn_import_regrouped.clicked.connect(self._import_regrouped_tb)

        btn_del_tb = QPushButton("6. Delete Existing TB")
        btn_del_tb.setMinimumHeight(34)
        btn_del_tb.setProperty("danger", "true")
        btn_del_tb.clicked.connect(self._delete_existing_tb)

        grid.addWidget(btn_tpl, 0, 0)
        grid.addWidget(btn_browse, 0, 1)
        grid.addWidget(btn_tally, 0, 2)
        grid.addWidget(btn_export_grp, 1, 0)
        grid.addWidget(btn_import_regrouped, 1, 1)
        grid.addWidget(btn_del_tb, 1, 2)
        layout.addWidget(grp_actions)

        # Column Mapping Group
        self.grp_map = QGroupBox("Column Mapping (Auto-detected — adjust if needed)")
        fm = QHBoxLayout(self.grp_map)
        self.col_combos: dict[str, QComboBox] = {}
        for field, lbl in [
            ("ledger_name", "Name of Ledger *"),
            ("cy_amount", "CY Amount (+/-)"),
            ("imported_group", "Face Grouping (CY)"),
            ("note_grouping_cy", "Note Grouping (CY)"),
            ("cy_debit", "CY Debit (Alt)"),
            ("cy_credit", "CY Credit (Alt)"),
            ("py_amount", "PY Amount (+/-)"),
        ]:
            box = QVBoxLayout()
            box.addWidget(QLabel(lbl))
            cb = QComboBox()
            box.addWidget(cb)
            fm.addLayout(box)
            self.col_combos[field] = cb
        layout.addWidget(self.grp_map)

        # Preview & Totals
        self.lbl_totals = QLabel("CY Debit: 0.00 | CY Credit: 0.00 | Diff: 0.00")
        self.lbl_totals.setStyleSheet("font-weight: bold; padding: 6px; background: #F1F5F9; border-radius: 4px;")
        layout.addWidget(self.lbl_totals)

        ledger_bar = QHBoxLayout()
        self.btn_add_ledger = QPushButton("+ Add Ledger")
        self.btn_add_ledger.clicked.connect(self._add_ledger)
        self.btn_edit_ledger = QPushButton("Edit Selected Ledger")
        self.btn_edit_ledger.clicked.connect(self._edit_selected_ledger)
        self.btn_del_ledger = QPushButton("Delete Selected Ledger")
        self.btn_del_ledger.setProperty("danger", "true")
        self.btn_del_ledger.clicked.connect(self._delete_selected_ledger)
        ledger_bar.addWidget(self.btn_add_ledger)
        ledger_bar.addWidget(self.btn_edit_ledger)
        ledger_bar.addWidget(self.btn_del_ledger)
        ledger_bar.addStretch()
        layout.addLayout(ledger_bar)

        self.tbl_preview = QTableWidget(0, 8)
        self.tbl_preview.setHorizontalHeaderLabels([
            "Ledger Code", "Ledger Name", "Group", "CY Debit", "CY Credit", "PY Debit", "PY Credit", "MSME"
        ])
        self.tbl_preview.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_preview.setAlternatingRowColors(True)
        self.tbl_preview.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_preview.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        layout.addWidget(self.tbl_preview, 1)

        bot = QHBoxLayout()
        self.btn_auto_profit = QPushButton("Auto-Credit TB Diff (Net Profit) to Capital")
        self.btn_auto_profit.clicked.connect(self._auto_balance_profit_to_capital)
        self.btn_validate = QPushButton("Validate Preview")
        self.btn_validate.clicked.connect(self._validate_preview)
        self.btn_import = QPushButton("Import & Auto-Map Trial Balance")
        self.btn_import.setProperty("success", "true")
        self.btn_import.clicked.connect(self._commit_import)
        bot.addWidget(self.btn_auto_profit)
        bot.addStretch()
        bot.addWidget(self.btn_validate)
        bot.addWidget(self.btn_import)
        layout.addLayout(bot)

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        existing = self.ctx.repo.get_trial_balance(fy_id)
        if self._df is None and self._tally_res is None:
            self.tbl_preview.setRowCount(len(existing))
            cy_dr = ZERO
            cy_cr = ZERO
            for r, row in enumerate(existing):
                item0 = QTableWidgetItem(row["ledger_code"])
                item0.setData(Qt.ItemDataRole.UserRole, row["id"])
                self.tbl_preview.setItem(r, 0, item0)
                self.tbl_preview.setItem(r, 1, QTableWidgetItem(row["ledger_name"]))
                self.tbl_preview.setItem(r, 2, QTableWidgetItem(row["imported_group"]))
                self.tbl_preview.setItem(r, 3, QTableWidgetItem(format_indian_number(row["cy_debit"])))
                self.tbl_preview.setItem(r, 4, QTableWidgetItem(format_indian_number(row["cy_credit"])))
                self.tbl_preview.setItem(r, 5, QTableWidgetItem(format_indian_number(row["py_debit"])))
                self.tbl_preview.setItem(r, 6, QTableWidgetItem(format_indian_number(row["py_credit"])))
                self.tbl_preview.setItem(r, 7, QTableWidgetItem(row["msme_classification"]))
                cy_dr += to_decimal(row["cy_debit"])
                cy_cr += to_decimal(row["cy_credit"])
            diff = abs(cy_dr - cy_cr)
            self.lbl_totals.setText(
                f"Saved Ledgers: {len(existing)} | CY Debit: {format_indian_number(cy_dr)} | "
                f"CY Credit: {format_indian_number(cy_cr)} | Diff: {format_indian_number(diff)}"
            )

    def _add_ledger(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Please open or create a Financial Year project first.")
            return
        if self._df is not None and self._tally_res is None:
            QMessageBox.information(self, "Import Preview Active", "Please click 'Import & Auto-Map Trial Balance' first before adding ledgers.")
            return
        dlg = LedgerEditorDialog(parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        data = dlg.get_data()
        if self._tally_res is not None:
            self._tally_res["rows"].append(data)
            self._recompute_tally_preview()
            return
        self.ctx.repo.add_trial_balance_ledger(fy_id, data)
        self.ctx.compute_fs()
        self.refresh()
        QMessageBox.information(self, "Ledger Added", f"Ledger '{data['ledger_name']}' added and Financial Statements updated.")

    def _edit_selected_ledger(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Please open a Financial Year project first.")
            return
        row_idx = self.tbl_preview.currentRow()
        if row_idx < 0:
            QMessageBox.warning(self, "No Selection", "Please select a ledger row to edit.")
            return
        if self._df is not None and self._tally_res is None:
            QMessageBox.information(self, "Import Preview Active", "Please click 'Import & Auto-Map Trial Balance' first before editing ledgers.")
            return

        if self._tally_res is not None:
            rows = self._tally_res.get("rows", [])
            if row_idx >= len(rows):
                return
            dlg = LedgerEditorDialog(initial=rows[row_idx], parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                rows[row_idx] = {**rows[row_idx], **dlg.get_data()}
                self._recompute_tally_preview()
            return

        item0 = self.tbl_preview.item(row_idx, 0)
        tb_line_id = item0.data(Qt.ItemDataRole.UserRole) if item0 else None
        if not tb_line_id:
            return
        tb_rows = {r["id"]: r for r in self.ctx.repo.get_trial_balance(fy_id)}
        maps_by_tb = {m.get("tb_line_id"): m for m in self.ctx.repo.get_ledger_mappings(fy_id)}
        tb_row = tb_rows.get(tb_line_id)
        if not tb_row:
            return
        merged = dict(tb_row)
        if tb_line_id in maps_by_tb:
            m = maps_by_tb[tb_line_id]
            merged["final_classification"] = m.get("final_classification", "")
            merged["eff_note_grouping_cy"] = m.get("eff_note_grouping_cy", "")
            merged["eff_sub_note_grouping_cy"] = m.get("eff_sub_note_grouping_cy", "")
            merged["eff_annexure_grouping_cy"] = m.get("eff_annexure_grouping_cy", "")
            merged["reclassification_remarks"] = m.get("reclassification_remarks", "")
        dlg = LedgerEditorDialog(initial=merged, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        data = dlg.get_data()
        self.ctx.repo.update_trial_balance_ledger(tb_line_id, fy_id, data)
        self.ctx.compute_fs()
        self.refresh()
        QMessageBox.information(self, "Ledger Updated", f"Ledger '{data['ledger_name']}' updated and Financial Statements refreshed.")

    def _delete_selected_ledger(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Please open a Financial Year project first.")
            return
        row_idx = self.tbl_preview.currentRow()
        if row_idx < 0:
            QMessageBox.warning(self, "No Selection", "Please select a ledger row to delete.")
            return
        if self._df is not None and self._tally_res is None:
            QMessageBox.information(self, "Import Preview Active", "Please click 'Import & Auto-Map Trial Balance' first before deleting ledgers.")
            return

        name_item = self.tbl_preview.item(row_idx, 1)
        ledger_name = name_item.text() if name_item else "this ledger"
        ans = QMessageBox.question(
            self,
            "Delete Ledger",
            f"Delete ledger '{ledger_name}'?\nFinancial Statements will be updated automatically.",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        if self._tally_res is not None:
            rows = self._tally_res.get("rows", [])
            if row_idx < len(rows):
                rows.pop(row_idx)
                self._recompute_tally_preview()
            return

        item0 = self.tbl_preview.item(row_idx, 0)
        tb_line_id = item0.data(Qt.ItemDataRole.UserRole) if item0 else None
        if not tb_line_id:
            return
        self.ctx.repo.delete_trial_balance_ledger(tb_line_id, fy_id)
        self.ctx.compute_fs()
        self.refresh()

    def _recompute_tally_preview(self):
        if self._tally_res is None:
            return
        rows = self._tally_res.get("rows", [])
        cy_dr = sum((to_decimal(r.get("cy_debit", 0)) for r in rows), ZERO)
        cy_cr = sum((to_decimal(r.get("cy_credit", 0)) for r in rows), ZERO)
        self._tally_res["cy_debit_total"] = cy_dr
        self._tally_res["cy_credit_total"] = cy_cr
        self._tally_res["diff"] = abs(cy_dr - cy_cr)
        self._tally_res["is_balanced"] = self._tally_res["diff"] < to_decimal("0.01")
        self._validate_preview()

    def _download_template(self):
        default_dir = self.ctx.paths["templates_dir"]
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Trial Balance Template", str(default_dir / "Trial_Balance_Template.xlsx"), "Excel (*.xlsx)"
        )
        if path:
            generate_tb_template(Path(path))
            QMessageBox.information(self, "Template Saved", f"Template saved to:\n{path}")

    def _export_for_grouping(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Please open a Financial Year project first.")
            return
        tb_rows = self.ctx.repo.get_trial_balance(fy_id)
        mappings = self.ctx.repo.get_ledger_mappings(fy_id) if tb_rows else []

        # Also support exporting directly from fetched Tally preview or loaded Excel preview
        if not tb_rows and self._tally_res and self._tally_res.get("rows"):
            tb_rows = self._tally_res["rows"]
            mappings = auto_map_trial_balance(tb_rows)
        elif not tb_rows and self._df is not None:
            parsed = parse_and_validate_tb(self._df, self._get_col_map())
            tb_rows = parsed.get("rows", [])
            mappings = auto_map_trial_balance(tb_rows)

        if not tb_rows:
            QMessageBox.warning(self, "No Trial Balance", "Import or fetch a Trial Balance first (via Tally ODBC or Excel) before exporting for grouping.")
            return
        folders = self.ctx.get_active_fy_folders()
        default_dir = folders["Trial_Balance"] if folders else self.ctx.paths["templates_dir"]
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Imported TB for Grouping", str(default_dir / "TB_For_Grouping.xlsx"), "Excel (*.xlsx)"
        )
        if path:
            export_tb_for_grouping(Path(path), tb_rows, mappings)
            QMessageBox.information(
                self,
                "Exported for Grouping",
                f"Trial Balance exported with ICAI classification dropdowns:\n{path}\n\n"
                "After grouping in Excel, click 'Import Regrouped TB (.xlsx)' to override the existing TB and update all Financial Statements.",
            )

    def _import_regrouped_tb(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Please open a Financial Year project first.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Regrouped Trial Balance File", "", "Spreadsheets (*.xlsx *.xls *.csv)"
        )
        if not path:
            return
        try:
            df = read_tb_file(Path(path))
        except Exception as exc:
            QMessageBox.critical(self, "Read Error", f"Failed to read file:\n{exc}")
            return

        col_map = auto_detect_columns(list(df.columns))
        res = parse_and_validate_tb(df, col_map)
        if not res["rows"]:
            QMessageBox.critical(self, "Import Blocked", "\n".join(res["errors"]) or "No valid rows found.")
            return

        if res["errors"]:
            msg = "Validation Errors Found:\n• " + "\n• ".join(res["errors"]) + "\n\nOverride and replace existing Trial Balance anyway?"
            ans = QMessageBox.warning(self, "Trial Balance Validation Failed", msg, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                return
            reason, ok = QInputDialog.getText(self, "Documented Override", "Enter reason for overriding TB validation errors:")
            if not ok or not reason.strip():
                return
            self.ctx.repo.log_audit("Regrouped TB Override", reason.strip(), fy_id=fy_id)

        tb_ids = self.ctx.repo.replace_trial_balance(fy_id, res["rows"], source_file=f"Regrouped: {Path(path).name}")
        tb_saved = self.ctx.repo.get_trial_balance(fy_id)
        mappings = auto_map_trial_balance(tb_saved)
        self.ctx.repo.save_ledger_mappings(fy_id, mappings)
        # Automatically regenerate Balance Sheet, P&L, Notes, Cash Flow, and Annexures
        self.ctx.compute_fs()
        self._df = None
        self._tally_res = None
        self.refresh()
        unmapped_cnt = sum(1 for m in mappings if m["mapping_status"] == "Unmapped")
        QMessageBox.information(
            self,
            "Regrouped TB Imported & FS Updated",
            f"Replaced existing Trial Balance with {len(tb_ids)} ledgers.\n"
            f"Auto-mapped: {len(mappings) - unmapped_cnt} | Unmapped: {unmapped_cnt}\n\n"
            "Balance Sheet, Statement of P&L, Notes, Cash Flow, and Annexures have been automatically updated.",
        )

    def _delete_existing_tb(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Please open a Financial Year project first.")
            return
        existing = self.ctx.repo.get_trial_balance(fy_id)
        if not existing:
            QMessageBox.information(self, "Empty", "No existing Trial Balance found for this project.")
            return
        ans = QMessageBox.warning(
            self,
            "Delete Existing Trial Balance",
            f"Delete all {len(existing)} imported ledgers and their mappings for this project so you can re-import a new Trial Balance?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.ctx.repo.delete_trial_balance(fy_id)
        self._df = None
        self._tally_res = None
        self._file_path = ""
        self.tbl_preview.setRowCount(0)
        self.lbl_totals.setText("CY Debit: 0.00 | CY Credit: 0.00 | Diff: 0.00 (Existing TB deleted — ready to re-import)")
        QMessageBox.information(self, "Deleted", "Existing Trial Balance deleted. You can now import a new Trial Balance.")

    def _browse_file(self):
        if not self.ctx.active_fy_id:
            QMessageBox.warning(self, "No Project", "Please open or create a Financial Year project first.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Trial Balance File", "", "Spreadsheets (*.xlsx *.xls *.csv)"
        )
        if not path:
            return
        try:
            df = read_tb_file(Path(path))
        except Exception as exc:
            QMessageBox.critical(self, "Read Error", f"Failed to read file:\n{exc}")
            return

        self._df = df
        self._tally_res = None
        self._file_path = path
        cols = ["(None)"] + list(df.columns)
        detected = auto_detect_columns(list(df.columns))
        for field, cb in self.col_combos.items():
            cb.clear()
            cb.addItems(cols)
            if field in detected:
                cb.setCurrentText(detected[field])
        self._validate_preview()

    def _open_tally_dialog(self):
        if not self.ctx.active_fy_id:
            QMessageBox.warning(self, "No Project", "Please open or create a Financial Year project first.")
            return
        dlg = TallyImportDialog(self.ctx.paths["db_file"], repo=self.ctx.repo, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.fetched_result:
            self._df = None
            self._tally_res = dlg.fetched_result
            self._file_path = dlg.source_label
            self._validate_preview()

    def _get_col_map(self) -> dict[str, str]:
        cmap = {}
        for field, cb in self.col_combos.items():
            val = cb.currentText()
            if val and val != "(None)":
                cmap[field] = val
        return cmap

    def _validate_preview(self):
        if self._tally_res is not None:
            res = self._tally_res
        elif self._df is not None:
            res = parse_and_validate_tb(self._df, self._get_col_map())
        else:
            return None
        rows = res["rows"]
        preview = rows[:20]
        self.tbl_preview.setRowCount(len(preview))
        for r, row in enumerate(preview):
            self.tbl_preview.setItem(r, 0, QTableWidgetItem(row["ledger_code"]))
            self.tbl_preview.setItem(r, 1, QTableWidgetItem(row["ledger_name"]))
            self.tbl_preview.setItem(r, 2, QTableWidgetItem(row["imported_group"]))
            self.tbl_preview.setItem(r, 3, QTableWidgetItem(format_indian_number(row["cy_debit"])))
            self.tbl_preview.setItem(r, 4, QTableWidgetItem(format_indian_number(row["cy_credit"])))
            self.tbl_preview.setItem(r, 5, QTableWidgetItem(format_indian_number(row["py_debit"])))
            self.tbl_preview.setItem(r, 6, QTableWidgetItem(format_indian_number(row["py_credit"])))
            self.tbl_preview.setItem(r, 7, QTableWidgetItem(row["msme_classification"]))

        self.lbl_totals.setText(
            f"Rows: {len(rows)} (showing first {len(preview)}) | "
            f"CY Dr: {format_indian_number(res['cy_debit_total'])} | "
            f"CY Cr: {format_indian_number(res['cy_credit_total'])} | "
            f"CY Diff: {format_indian_number(res['cy_diff'])} | "
            f"PY Diff: {format_indian_number(res['py_diff'])}"
        )
        return res

    def _auto_balance_profit_to_capital(self):
        """Convert CY Trial Balance difference (Net Profit/Loss) into a Capital Account line so TB tallies."""
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Please open a Financial Year project first.")
            return
        res = self._validate_preview()
        if not res or not res["rows"]:
            QMessageBox.warning(self, "No Preview", "Load a Trial Balance (from Tally or Excel) first.")
            return
        from app.utils.decimal_utils import ZERO
        diff = res["cy_diff"]
        if diff == ZERO:
            QMessageBox.information(self, "Already Tallied", "Current Year Trial Balance already tallies (Diff = 0.00).")
            return

        ei = self.ctx.repo.get_entity_info(fy_id) or {}
        is_part = "Partnership" in ei.get("entity_type", "")
        cap_cls = "Partners' Capital Account" if is_part else "Owners' Capital Account"
        # diff = cy_debit_total - cy_credit_total; if diff < 0 (Cr > Dr), add Dr; if diff > 0 (Dr > Cr), add Cr
        cy_dr = abs(diff) if diff < ZERO else ZERO
        cy_cr = diff if diff > ZERO else ZERO
        new_row = {
            "ledger_code": "NP-CAP",
            "ledger_name": "Net Profit / (Loss) Credited to Owners'/Partners' Capital",
            "imported_group": cap_cls,
            "sub_group": "",
            "cy_debit": str(cy_dr),
            "cy_credit": str(cy_cr),
            "py_debit": "0.00",
            "py_credit": "0.00",
            "opening_balance": "0.00",
            "closing_balance": str(cy_cr - cy_dr),
            "current_non_current": "",
            "secured_unsecured": "",
            "related_party": "No",
            "msme_classification": "Non-MSME",
            "remarks": "Auto-balanced Net Profit/TB Diff to Owners'/Partners' Capital Account",
        }
        res["rows"].append(new_row)
        res["cy_debit_total"] += cy_dr
        res["cy_credit_total"] += cy_cr
        res["cy_diff"] = ZERO
        res["errors"] = [e for e in res["errors"] if "does not tally" not in e]
        self._tally_res = res
        self._df = None
        self.ctx.repo.log_audit(
            "Net Profit TB Auto-Balance",
            f"Auto-adjusted TB difference of Rs. {diff:,.2f} to {cap_cls}",
            fy_id=fy_id,
        )
        self._validate_preview()
        QMessageBox.information(
            self,
            "Trial Balance Tallied",
            f"Added balancing entry of Rs. {abs(diff):,.2f} to '{cap_cls}'.\n"
            "Current Year Trial Balance now tallies (Diff = 0.00). Click 'Import & Auto-Map Trial Balance' to save.",
        )

    def _commit_import(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id or (self._df is None and self._tally_res is None):
            QMessageBox.warning(self, "Nothing to Import", "Please select a Trial Balance file or fetch from Tally first.")
            return
        res = self._validate_preview()
        if not res["rows"]:
            QMessageBox.critical(self, "Import Blocked", "\n".join(res["errors"]) or "No valid rows found.")
            return

        if res["errors"]:
            msg = "Validation Errors Found:\n• " + "\n• ".join(res["errors"]) + "\n\nDo you want to override and import anyway?"
            ans = QMessageBox.warning(self, "Trial Balance Validation Failed", msg, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                return
            reason, ok = QInputDialog.getText(self, "Documented Override", "Enter reason for overriding TB validation errors:")
            if not ok or not reason.strip():
                return
            self.ctx.repo.log_audit("TB Import Override", reason.strip(), fy_id=fy_id)

        source_name = self._file_path if self._tally_res is not None else Path(self._file_path).name
        tb_ids = self.ctx.repo.replace_trial_balance(fy_id, res["rows"], source_file=source_name)
        tb_saved = self.ctx.repo.get_trial_balance(fy_id)
        mappings = auto_map_trial_balance(tb_saved)
        self.ctx.repo.save_ledger_mappings(fy_id, mappings)
        unmapped_cnt = sum(1 for m in mappings if m["mapping_status"] == "Unmapped")
        QMessageBox.information(
            self,
            "Import Successful",
            f"Imported {len(tb_ids)} ledgers.\nAuto-mapped: {len(mappings) - unmapped_cnt}\nUnmapped (needs review): {unmapped_cnt}",
        )
        if self.ctx.navigate_to:
            self.ctx.navigate_to("ledger_mapping")
