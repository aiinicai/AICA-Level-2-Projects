"""Improved Ledger Mapping & Reclassification Page (Section 6D)."""
import json
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QInputDialog, QFrame, QGroupBox, QDialog,
)
from app.models.enums import ICAI_CLASSIFICATIONS, LEDGER_GROUPS
from app.engine.mapping_engine import auto_map_trial_balance
from app.utils.decimal_utils import ZERO, to_decimal, format_indian_number
from app.ui.context import AppContext
from app.ui.pages.ledger_editor_dialog import LedgerEditorDialog


class LedgerMappingPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._mappings: list[dict] = []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(10)

        # Header + Action Buttons
        top = QHBoxLayout()
        hdr = QLabel("Ledger Mapping & Grouping Workspace")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        top.addWidget(hdr)
        top.addStretch()

        btn_auto = QPushButton("Run Auto-Mapper")
        btn_auto.clicked.connect(self._run_auto_map)
        btn_tpl_save = QPushButton("Save Template")
        btn_tpl_save.clicked.connect(self._save_template)
        btn_tpl_apply = QPushButton("Apply Template")
        btn_tpl_apply.clicked.connect(self._apply_template)
        btn_unmapped = QPushButton("Unmapped Report")
        btn_unmapped.clicked.connect(self._show_unmapped_report)
        btn_refresh_fs = QPushButton("Refresh Financial Statements →")
        btn_refresh_fs.setProperty("success", "true")
        btn_refresh_fs.clicked.connect(self._refresh_fs)

        for b in (btn_auto, btn_tpl_save, btn_tpl_apply, btn_unmapped, btn_refresh_fs):
            top.addWidget(b)
        layout.addLayout(top)

        crud_bar = QHBoxLayout()
        self.btn_add_ledger = QPushButton("+ Add Ledger")
        self.btn_add_ledger.clicked.connect(self._add_ledger)
        self.btn_edit_ledger = QPushButton("Edit Selected Ledger")
        self.btn_edit_ledger.clicked.connect(self._edit_selected_ledger)
        self.btn_del_ledger = QPushButton("Delete Selected Ledger")
        self.btn_del_ledger.setProperty("danger", "true")
        self.btn_del_ledger.clicked.connect(self._delete_selected_ledger)
        crud_bar.addWidget(self.btn_add_ledger)
        crud_bar.addWidget(self.btn_edit_ledger)
        crud_bar.addWidget(self.btn_del_ledger)
        crud_bar.addStretch()
        layout.addLayout(crud_bar)

        # KPI Summary Strip
        kpi_frame = QFrame()
        kpi_frame.setObjectName("Card")
        kl = QHBoxLayout(kpi_frame)
        kl.setContentsMargins(12, 8, 12, 8)
        self.lbl_kpi_total = QLabel("Total: 0")
        self.lbl_kpi_mapped = QLabel("Mapped: 0")
        self.lbl_kpi_unmapped = QLabel("Unmapped: 0")
        self.lbl_kpi_dr = QLabel("Total CY Dr: 0.00")
        self.lbl_kpi_cr = QLabel("Total CY Cr: 0.00")
        for lbl, col in [
            (self.lbl_kpi_total, "#1B2A4A"),
            (self.lbl_kpi_mapped, "#16A34A"),
            (self.lbl_kpi_unmapped, "#DC2626"),
            (self.lbl_kpi_dr, "#1E293B"),
            (self.lbl_kpi_cr, "#1E293B"),
        ]:
            lbl.setStyleSheet(f"font-weight: bold; color: {col}; font-size: 10pt;")
            kl.addWidget(lbl)
            kl.addStretch()
        layout.addWidget(kpi_frame)

        # Search + Section/Status Filters
        filter_grp = QGroupBox("Search, Filter & Bulk Grouping")
        fl = QHBoxLayout(filter_grp)
        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("Search ledger name or existing group...")
        self.ed_search.textChanged.connect(self._filter_table)

        self.cb_sec_filter = QComboBox()
        self.cb_sec_filter.addItems([
            "All Sections", "Owners' Funds", "Non-current Liabilities", "Current Liabilities",
            "Non-current Assets", "Current Assets", "Income", "Expenses", "Special Items", "Tax Expense", "Unmapped",
        ])
        self.cb_sec_filter.currentTextChanged.connect(self._filter_table)

        self.cb_status_filter = QComboBox()
        self.cb_status_filter.addItems(["All", "Unmapped", "Auto-Mapped", "Mapped"])
        self.cb_status_filter.currentTextChanged.connect(self._filter_table)

        self.cb_bulk_cls = QComboBox()
        self.cb_bulk_cls.addItems(LEDGER_GROUPS)
        self.cb_bulk_cls.setMinimumWidth(210)
        btn_bulk = QPushButton("Bulk Assign Selected")
        btn_bulk.setProperty("primary", "true")
        btn_bulk.clicked.connect(self._bulk_assign)

        fl.addWidget(QLabel("Search:"))
        fl.addWidget(self.ed_search, 1)
        fl.addWidget(QLabel("Section:"))
        fl.addWidget(self.cb_sec_filter)
        fl.addWidget(QLabel("Status:"))
        fl.addWidget(self.cb_status_filter)
        fl.addWidget(QLabel("Assign:"))
        fl.addWidget(self.cb_bulk_cls)
        fl.addWidget(btn_bulk)
        layout.addWidget(filter_grp)

        # Main Mapping Table
        self.tbl = QTableWidget(0, 9)
        self.tbl.setHorizontalHeaderLabels([
            "Ledger Name", "CY Debit", "CY Credit", "Existing Tally/TB Group",
            "FS Section", "Note", "Final Classification", "Status", "Remarks"
        ])
        hdr_view = self.tbl.horizontalHeader()
        hdr_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr_view.setSectionResizeMode(6, QHeaderView.ResizeMode.Interactive)
        self.tbl.setColumnWidth(6, 230)
        self.tbl.setColumnWidth(5, 60)
        self.tbl.setColumnWidth(7, 100)
        self.tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.verticalHeader().setDefaultSectionSize(32)
        layout.addWidget(self.tbl, 1)

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        self._mappings = self.ctx.repo.get_ledger_mappings(fy_id)
        self._update_kpis()
        self._filter_table()

    def _update_kpis(self):
        total = len(self._mappings)
        unmapped = sum(1 for m in self._mappings if m["mapping_status"] == "Unmapped")
        tot_dr = sum((to_decimal(m.get("cy_debit")) for m in self._mappings), ZERO)
        tot_cr = sum((to_decimal(m.get("cy_credit")) for m in self._mappings), ZERO)
        self.lbl_kpi_total.setText(f"Total Ledgers: {total}")
        self.lbl_kpi_mapped.setText(f"Mapped: {total - unmapped}")
        self.lbl_kpi_unmapped.setText(f"Unmapped: {unmapped}")
        self.lbl_kpi_dr.setText(f"Total CY Dr: {format_indian_number(tot_dr)}")
        self.lbl_kpi_cr.setText(f"Total CY Cr: {format_indian_number(tot_cr)}")

    def _filter_table(self):
        q = self.ed_search.text().strip().lower()
        st = self.cb_status_filter.currentText()
        sec = self.cb_sec_filter.currentText()
        filtered = [
            m for m in self._mappings
            if (not q or q in m["ledger_name"].lower() or q in (m.get("existing_group") or "").lower())
            and (st == "All" or m["mapping_status"] == st)
            and (sec == "All Sections" or m.get("fs_section") == sec)
        ]

        self.tbl.blockSignals(True)
        self.tbl.setRowCount(len(filtered))
        bold_f = QFont("Segoe UI", 9, QFont.Weight.Bold)
        for r, m in enumerate(filtered):
            it_name = QTableWidgetItem(m["ledger_name"])
            it_name.setFont(bold_f)
            it_name.setData(Qt.ItemDataRole.UserRole, m["id"])
            self.tbl.setItem(r, 0, it_name)

            it_dr = QTableWidgetItem(format_indian_number(m.get("cy_debit", 0), show_zero_as_dash=True))
            it_dr.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tbl.setItem(r, 1, it_dr)

            it_cr = QTableWidgetItem(format_indian_number(m.get("cy_credit", 0), show_zero_as_dash=True))
            it_cr.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tbl.setItem(r, 2, it_cr)

            self.tbl.setItem(r, 3, QTableWidgetItem(m.get("existing_group", "")))
            self.tbl.setItem(r, 4, QTableWidgetItem(m.get("fs_section", "")))

            it_note = QTableWidgetItem(m.get("note_number", ""))
            it_note.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tbl.setItem(r, 5, it_note)

            cb = QComboBox()
            cb.addItems(LEDGER_GROUPS)
            cb.setCurrentText(m.get("final_classification", "Unmapped"))
            mid = m["id"]
            cb.currentTextChanged.connect(lambda val, row_id=mid, row_idx=r: self._on_cls_changed(row_id, row_idx, val))
            self.tbl.setCellWidget(r, 6, cb)

            st_item = QTableWidgetItem(m["mapping_status"])
            st_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if m["mapping_status"] == "Unmapped":
                st_item.setBackground(QColor("#FEE2E2"))
                st_item.setForeground(QColor("#991B1B"))
            elif m["mapping_status"] == "Mapped":
                st_item.setBackground(QColor("#DCFCE7"))
                st_item.setForeground(QColor("#166534"))
            else:
                st_item.setBackground(QColor("#DBEAFE"))
                st_item.setForeground(QColor("#1E40AF"))
            self.tbl.setItem(r, 7, st_item)
            self.tbl.setItem(r, 8, QTableWidgetItem(m.get("reclassification_remarks", "")))
        self.tbl.blockSignals(False)

    def _on_cls_changed(self, mapping_id: int, row_idx: int, new_cls: str):
        fs_sec, fs_line, note_no, _ = ICAI_CLASSIFICATIONS.get(new_cls, ("Unmapped", "Unmapped", "", "Dr"))
        self.ctx.repo.update_single_mapping(
            mapping_id=mapping_id,
            final_classification=new_cls,
            fs_section=fs_sec,
            fs_line_item=fs_line,
            note_number=note_no,
            fy_id=self.ctx.active_fy_id,
        )
        # Update in-memory & row UI in place without losing scroll position
        for m in self._mappings:
            if m["id"] == mapping_id:
                m["final_classification"] = new_cls
                m["fs_section"] = fs_sec
                m["fs_line_item"] = fs_line
                m["note_number"] = note_no
                m["mapping_status"] = "Unmapped" if new_cls == "Unmapped" else "Mapped"
                break
        if 0 <= row_idx < self.tbl.rowCount():
            self.tbl.item(row_idx, 4).setText(fs_sec)
            self.tbl.item(row_idx, 5).setText(note_no)
            st_text = "Unmapped" if new_cls == "Unmapped" else "Mapped"
            st_item = self.tbl.item(row_idx, 7)
            st_item.setText(st_text)
            if st_text == "Unmapped":
                st_item.setBackground(QColor("#FEE2E2"))
                st_item.setForeground(QColor("#991B1B"))
            else:
                st_item.setBackground(QColor("#DCFCE7"))
                st_item.setForeground(QColor("#166534"))
        self._update_kpis()
        self.ctx.compute_fs()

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
        self.ctx.compute_fs()
        self.refresh()

    def _add_ledger(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Please open or create a Financial Year project first.")
            return
        dlg = LedgerEditorDialog(parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        data = dlg.get_data()
        self.ctx.repo.add_trial_balance_ledger(fy_id, data)
        self.ctx.compute_fs()
        self.refresh()
        QMessageBox.information(self, "Ledger Added", f"Ledger '{data['ledger_name']}' added and Financial Statements updated.")

    def _edit_selected_ledger(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Please open a Financial Year project first.")
            return
        row_idx = self.tbl.currentRow()
        if row_idx < 0:
            QMessageBox.warning(self, "No Selection", "Please select a ledger row to edit.")
            return
        mid = self.tbl.item(row_idx, 0).data(Qt.ItemDataRole.UserRole)
        mapping = next((m for m in self._mappings if m["id"] == mid), None)
        if not mapping:
            return
        tb_line_id = mapping.get("tb_line_id")
        if not tb_line_id:
            QMessageBox.warning(self, "Unavailable", "This mapping row is not linked to a Trial Balance ledger.")
            return
        tb_rows = {r["id"]: r for r in self.ctx.repo.get_trial_balance(fy_id)}
        tb_row = tb_rows.get(tb_line_id, {})
        merged = {**tb_row, **mapping}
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
        row_idx = self.tbl.currentRow()
        if row_idx < 0:
            QMessageBox.warning(self, "No Selection", "Please select a ledger row to delete.")
            return
        mid = self.tbl.item(row_idx, 0).data(Qt.ItemDataRole.UserRole)
        mapping = next((m for m in self._mappings if m["id"] == mid), None)
        if not mapping or not mapping.get("tb_line_id"):
            return
        ans = QMessageBox.question(
            self,
            "Delete Ledger",
            f"Delete ledger '{mapping['ledger_name']}'?\nFinancial Statements will be updated automatically.",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.ctx.repo.delete_trial_balance_ledger(mapping["tb_line_id"], fy_id)
        self.ctx.compute_fs()
        self.refresh()

    def _run_auto_map(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        tb = self.ctx.repo.get_trial_balance(fy_id)
        mappings = auto_map_trial_balance(tb)
        self.ctx.repo.save_ledger_mappings(fy_id, mappings)
        self.ctx.compute_fs()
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
            self.ctx.compute_fs()
            self.refresh()

    def _show_unmapped_report(self):
        unmapped = [m["ledger_name"] for m in self._mappings if m["mapping_status"] == "Unmapped"]
        if not unmapped:
            QMessageBox.information(self, "Unmapped Report", "All ledgers are mapped!")
        else:
            QMessageBox.warning(self, "Unmapped Ledgers Report", f"{len(unmapped)} Unmapped Ledger(s):\n• " + "\n• ".join(unmapped[:40]))

    def _refresh_fs(self):
        if self.ctx.navigate_to:
            self.ctx.navigate_to("fs_preview")
