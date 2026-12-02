"""Trial Balance Template Generator & Importer Page (Section 6A & 6C)."""
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGroupBox,
    QFileDialog, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QComboBox, QFormLayout, QInputDialog,
)
from app.io.tb_template import generate_tb_template
from app.io.tb_importer import read_tb_file, auto_detect_columns, parse_and_validate_tb
from app.engine.mapping_engine import auto_map_trial_balance
from app.utils.decimal_utils import format_indian_number
from app.ui.context import AppContext


class TrialBalancePage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._df = None
        self._file_path = ""
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        hdr = QLabel("Trial Balance Utility (Template, Import & Validation)")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        top.addWidget(hdr)
        top.addStretch()

        btn_tpl = QPushButton("Download Blank Excel Template")
        btn_tpl.clicked.connect(self._download_template)
        top.addWidget(btn_tpl)

        btn_browse = QPushButton("Browse & Load TB (XLSX / XLS / CSV)")
        btn_browse.setProperty("primary", "true")
        btn_browse.clicked.connect(self._browse_file)
        top.addWidget(btn_browse)
        layout.addLayout(top)

        # Column Mapping Group
        self.grp_map = QGroupBox("Column Mapping (Auto-detected — adjust if needed)")
        fm = QHBoxLayout(self.grp_map)
        self.col_combos: dict[str, QComboBox] = {}
        for field, lbl in [
            ("ledger_code", "Ledger Code"),
            ("ledger_name", "Ledger Name *"),
            ("imported_group", "Ledger Group"),
            ("cy_debit", "CY Debit *"),
            ("cy_credit", "CY Credit *"),
            ("py_debit", "PY Debit"),
            ("py_credit", "PY Credit"),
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

        self.tbl_preview = QTableWidget(0, 8)
        self.tbl_preview.setHorizontalHeaderLabels([
            "Ledger Code", "Ledger Name", "Group", "CY Debit", "CY Credit", "PY Debit", "PY Credit", "MSME"
        ])
        self.tbl_preview.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_preview.setAlternatingRowColors(True)
        layout.addWidget(self.tbl_preview, 1)

        bot = QHBoxLayout()
        self.btn_validate = QPushButton("Validate Preview")
        self.btn_validate.clicked.connect(self._validate_preview)
        self.btn_import = QPushButton("Import & Auto-Map Trial Balance")
        self.btn_import.setProperty("success", "true")
        self.btn_import.clicked.connect(self._commit_import)
        bot.addStretch()
        bot.addWidget(self.btn_validate)
        bot.addWidget(self.btn_import)
        layout.addLayout(bot)

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        existing = self.ctx.repo.get_trial_balance(fy_id)
        if existing and self._df is None:
            self.tbl_preview.setRowCount(len(existing))
            for r, row in enumerate(existing):
                self.tbl_preview.setItem(r, 0, QTableWidgetItem(row["ledger_code"]))
                self.tbl_preview.setItem(r, 1, QTableWidgetItem(row["ledger_name"]))
                self.tbl_preview.setItem(r, 2, QTableWidgetItem(row["imported_group"]))
                self.tbl_preview.setItem(r, 3, QTableWidgetItem(format_indian_number(row["cy_debit"])))
                self.tbl_preview.setItem(r, 4, QTableWidgetItem(format_indian_number(row["cy_credit"])))
                self.tbl_preview.setItem(r, 5, QTableWidgetItem(format_indian_number(row["py_debit"])))
                self.tbl_preview.setItem(r, 6, QTableWidgetItem(format_indian_number(row["py_credit"])))
                self.tbl_preview.setItem(r, 7, QTableWidgetItem(row["msme_classification"]))

    def _download_template(self):
        default_dir = self.ctx.paths["templates_dir"]
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Trial Balance Template", str(default_dir / "Trial_Balance_Template.xlsx"), "Excel (*.xlsx)"
        )
        if path:
            generate_tb_template(Path(path))
            QMessageBox.information(self, "Template Saved", f"Template saved to:\n{path}")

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
        self._file_path = path
        cols = ["(None)"] + list(df.columns)
        detected = auto_detect_columns(list(df.columns))
        for field, cb in self.col_combos.items():
            cb.clear()
            cb.addItems(cols)
            if field in detected:
                cb.setCurrentText(detected[field])
        self._validate_preview()

    def _get_col_map(self) -> dict[str, str]:
        cmap = {}
        for field, cb in self.col_combos.items():
            val = cb.currentText()
            if val and val != "(None)":
                cmap[field] = val
        return cmap

    def _validate_preview(self):
        if self._df is None:
            return None
        res = parse_and_validate_tb(self._df, self._get_col_map())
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

    def _commit_import(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id or self._df is None:
            QMessageBox.warning(self, "Nothing to Import", "Please select a Trial Balance file first.")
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

        tb_ids = self.ctx.repo.replace_trial_balance(fy_id, res["rows"], source_file=Path(self._file_path).name)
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
