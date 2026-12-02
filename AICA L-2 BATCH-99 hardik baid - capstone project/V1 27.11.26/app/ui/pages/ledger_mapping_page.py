"""Ledger Mapping Screen (Section 6D)."""
import json
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QInputDialog,
)
from app.models.enums import ICAI_CLASSIFICATIONS, LEDGER_GROUPS
from app.engine.mapping_engine import auto_map_trial_balance
from app.utils.decimal_utils import format_indian_number
from app.ui.context import AppContext


class LedgerMappingPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._mappings: list[dict] = []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        hdr = QLabel("Ledger Mapping & Reclassification")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        top.addWidget(hdr)
        top.addStretch()

        btn_auto = QPushButton("Run Auto-Mapper")
        btn_auto.clicked.connect(self._run_auto_map)
        btn_tpl_save = QPushButton("Save Mapping Template")
        btn_tpl_save.clicked.connect(self._save_template)
        btn_tpl_apply = QPushButton("Apply Template")
        btn_tpl_apply.clicked.connect(self._apply_template)
        btn_unmapped = QPushButton("Unmapped Report")
        btn_unmapped.clicked.connect(self._show_unmapped_report)
        top.addWidget(btn_auto)
        top.addWidget(btn_tpl_save)
        top.addWidget(btn_tpl_apply)
        top.addWidget(btn_unmapped)
        layout.addLayout(top)

        # Filter + Bulk Map bar
        bar = QHBoxLayout()
        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("Search ledger name...")
        self.ed_search.textChanged.connect(self._filter_table)
        self.cb_status_filter = QComboBox()
        self.cb_status_filter.addItems(["All", "Unmapped", "Auto-Mapped", "Mapped"])
        self.cb_status_filter.currentTextChanged.connect(self._filter_table)

        self.cb_bulk_cls = QComboBox()
        self.cb_bulk_cls.addItems(LEDGER_GROUPS)
        btn_bulk = QPushButton("Bulk Assign Selected")
        btn_bulk.setProperty("primary", "true")
        btn_bulk.clicked.connect(self._bulk_assign)

        bar.addWidget(QLabel("Search:"))
        bar.addWidget(self.ed_search, 1)
        bar.addWidget(QLabel("Status:"))
        bar.addWidget(self.cb_status_filter)
        bar.addWidget(QLabel("Bulk Classification:"))
        bar.addWidget(self.cb_bulk_cls)
        bar.addWidget(btn_bulk)
        layout.addLayout(bar)

        self.tbl = QTableWidget(0, 8)
        self.tbl.setHorizontalHeaderLabels([
            "Ledger Name", "CY Debit", "CY Credit", "Existing Group",
            "Suggested Group", "Note", "Final Classification", "Status"
        ])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl.setAlternatingRowColors(True)
        layout.addWidget(self.tbl, 1)

        self.lbl_summary = QLabel("")
        layout.addWidget(self.lbl_summary)

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        self._mappings = self.ctx.repo.get_ledger_mappings(fy_id)
        self._filter_table()

    def _filter_table(self):
        q = self.ed_search.text().strip().lower()
        st = self.cb_status_filter.currentText()
        filtered = [
            m for m in self._mappings
            if (not q or q in m["ledger_name"].lower())
            and (st == "All" or m["mapping_status"] == st)
        ]

        self.tbl.setRowCount(len(filtered))
        for r, m in enumerate(filtered):
            self.tbl.setItem(r, 0, QTableWidgetItem(m["ledger_name"]))
            self.tbl.setItem(r, 1, QTableWidgetItem(format_indian_number(m.get("cy_debit", 0))))
            self.tbl.setItem(r, 2, QTableWidgetItem(format_indian_number(m.get("cy_credit", 0))))
            self.tbl.setItem(r, 3, QTableWidgetItem(m.get("existing_group", "")))
            self.tbl.setItem(r, 4, QTableWidgetItem(m.get("suggested_group", "")))
            self.tbl.setItem(r, 5, QTableWidgetItem(m.get("note_number", "")))

            cb = QComboBox()
            cb.addItems(LEDGER_GROUPS)
            cb.setCurrentText(m.get("final_classification", "Unmapped"))
            mid = m["id"]
            cb.currentTextChanged.connect(lambda val, row_id=mid: self._on_cls_changed(row_id, val))
            self.tbl.setCellWidget(r, 6, cb)

            st_item = QTableWidgetItem(m["mapping_status"])
            if m["mapping_status"] == "Unmapped":
                st_item.setForeground(Qt.GlobalColor.red)
            elif m["mapping_status"] == "Mapped":
                st_item.setForeground(Qt.GlobalColor.darkGreen)
            self.tbl.setItem(r, 7, st_item)
            self.tbl.item(r, 0).setData(Qt.ItemDataRole.UserRole, m["id"])

        total = len(self._mappings)
        unmapped = sum(1 for m in self._mappings if m["mapping_status"] == "Unmapped")
        self.lbl_summary.setText(f"Total Ledgers: {total} | Mapped: {total - unmapped} | Unmapped: {unmapped}")

    def _on_cls_changed(self, mapping_id: int, new_cls: str):
        fs_sec, fs_line, note_no, _ = ICAI_CLASSIFICATIONS.get(new_cls, ("Unmapped", "Unmapped", "", "Dr"))
        self.ctx.repo.update_single_mapping(
            mapping_id=mapping_id,
            final_classification=new_cls,
            fs_section=fs_sec,
            fs_line_item=fs_line,
            note_number=note_no,
            fy_id=self.ctx.active_fy_id,
        )
        self.refresh()

    def _bulk_assign(self):
        selected_rows = sorted({idx.row() for idx in self.tbl.selectedIndexes()})
        if not selected_rows:
            QMessageBox.information(self, "Select Rows", "Select one or more rows in the table first.")
            return
        new_cls = self.cb_bulk_cls.currentText()
        fs_sec, fs_line, note_no, _ = ICAI_CLASSIFICATIONS.get(new_cls, ("Unmapped", "Unmapped", "", "Dr"))
        for r in selected_rows:
            mid = self.tbl.item(r, 0).data(Qt.ItemDataRole.UserRole)
            self.ctx.repo.update_single_mapping(mid, new_cls, fs_sec, fs_line, note_no, fy_id=self.ctx.active_fy_id)
        self.refresh()

    def _run_auto_map(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        tb = self.ctx.repo.get_trial_balance(fy_id)
        mappings = auto_map_trial_balance(tb)
        self.ctx.repo.save_ledger_mappings(fy_id, mappings)
        self.refresh()

    def _save_template(self):
        if not self._mappings:
            return
        name, ok = QInputDialog.getText(self, "Save Mapping Template", "Template Name:")
        if ok and name.strip():
            tmap = {m["ledger_name"]: m["final_classification"] for m in self._mappings if m["final_classification"] != "Unmapped"}
            self.ctx.repo.save_mapping_template(name.strip(), tmap)
            QMessageBox.information(self, "Saved", f"Mapping template '{name.strip()}' saved.")

    def _apply_template(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        tpls = self.ctx.repo.list_mapping_templates()
        if not tpls:
            QMessageBox.information(self, "No Templates", "No saved mapping templates found.")
            return
        names = [t["template_name"] for t in tpls]
        choice, ok = QInputDialog.getItem(self, "Apply Template", "Select Template:", names, 0, False)
        if ok and choice:
            tpl = next(t for t in tpls if t["template_name"] == choice)
            tmap = json.loads(tpl["mappings_json"])
            tb = self.ctx.repo.get_trial_balance(fy_id)
            mappings = auto_map_trial_balance(tb, template_map=tmap)
            self.ctx.repo.save_ledger_mappings(fy_id, mappings)
            self.refresh()

    def _show_unmapped_report(self):
        unmapped = [m["ledger_name"] for m in self._mappings if m["mapping_status"] == "Unmapped"]
        if not unmapped:
            QMessageBox.information(self, "Unmapped Report", "All ledgers are mapped!")
        else:
            QMessageBox.warning(self, "Unmapped Ledgers Report", f"{len(unmapped)} Unmapped Ledger(s):\n• " + "\n• ".join(unmapped[:40]))
