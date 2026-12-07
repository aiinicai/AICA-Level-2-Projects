"""Reports & Export Page (PDF & Excel Export, Section 18 & 19)."""
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGroupBox,
    QFormLayout, QComboBox, QCheckBox, QSpinBox, QFileDialog, QMessageBox,
    QTableWidget, QTableWidgetItem, QHeaderView,
)
from app.models.enums import REPORTING_UNITS
from app.io.pdf_exporter import export_financial_statements_pdf
from app.io.excel_exporter import export_financial_statements_excel
from app.ui.context import AppContext


class ReportsExportPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        hdr = QLabel("Reports & Export (PDF & Formula-Driven Excel)")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        layout.addWidget(hdr)

        top = QHBoxLayout()

        # PDF Options
        grp_pdf = QGroupBox("PDF Export Settings (A4 ReportLab)")
        fp = QFormLayout(grp_pdf)
        self.cb_orient = QComboBox()
        self.cb_orient.addItems(["Portrait", "Landscape"])
        self.cb_layout = QComboBox()
        self.cb_layout.addItems(["Detailed", "Compact"])
        self.cb_unit = QComboBox()
        self.cb_unit.addItems(REPORTING_UNITS)
        self.sp_font = QSpinBox()
        self.sp_font.setRange(7, 12)
        self.sp_font.setValue(9)

        self.chk_bs = QCheckBox("Balance Sheet")
        self.chk_pl = QCheckBox("Statement of Profit & Loss")
        self.chk_notes = QCheckBox("Notes to Accounts (1–26)")
        self.chk_cf = QCheckBox("Cash Flow Statement")
        self.chk_disc = QCheckBox("Additional Disclosures")
        self.chk_anx = QCheckBox("Annexures (Ledger-wise Schedules)")
        for c in (self.chk_bs, self.chk_pl, self.chk_notes, self.chk_cf, self.chk_disc, self.chk_anx):
            c.setChecked(True)

        fp.addRow("Orientation:", self.cb_orient)
        fp.addRow("Layout:", self.cb_layout)
        fp.addRow("Reporting Unit:", self.cb_unit)
        fp.addRow("Font Size:", self.sp_font)
        fp.addRow("Include Sections:", self.chk_bs)
        fp.addRow("", self.chk_pl)
        fp.addRow("", self.chk_notes)
        fp.addRow("", self.chk_cf)
        fp.addRow("", self.chk_disc)
        fp.addRow("", self.chk_anx)

        btn_pdf = QPushButton("Export Financial Statements to PDF")
        btn_pdf.setProperty("primary", "true")
        btn_pdf.clicked.connect(self._export_pdf)
        fp.addRow("", btn_pdf)
        top.addWidget(grp_pdf)

        # Excel Export
        grp_xl = QGroupBox("Excel Export Settings (Formula-Driven OpenPyXL)")
        fx = QFormLayout(grp_xl)
        self.cb_xl_unit = QComboBox()
        self.cb_xl_unit.addItems(REPORTING_UNITS)
        fx.addRow("Reporting Unit:", self.cb_xl_unit)
        fx.addRow(QLabel("Worksheets included:\n• Balance Sheet\n• Statement of P&L\n• Note 1 to 3, 4 to 6, 7 to 10, 11, 12 to 18, 19 to 26\n• Cash Flow Statement & Validation Report"))
        btn_xl = QPushButton("Export Financial Statements to Excel (.xlsx)")
        btn_xl.setProperty("success", "true")
        btn_xl.clicked.connect(self._export_excel)
        fx.addRow("", btn_xl)
        top.addWidget(grp_xl)

        layout.addLayout(top)

        # Export History
        grp_hist = QGroupBox("Export History")
        hl = QVBoxLayout(grp_hist)
        self.tbl_hist = QTableWidget(0, 5)
        self.tbl_hist.setHorizontalHeaderLabels(["Type", "Unit", "Layout", "File Path", "Exported At"])
        self.tbl_hist.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        hl.addWidget(self.tbl_hist)
        layout.addWidget(grp_hist, 1)

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        ei = self.ctx.repo.get_entity_info(fy_id) or {}
        u = ei.get("reporting_unit", "Rupees")
        self.cb_unit.setCurrentText(u)
        self.cb_xl_unit.setCurrentText(u)

        cf = self.ctx.repo.get_cash_flow_inputs(fy_id) or {}
        cf_enabled = bool(cf.get("is_applicable", 1)) and not bool(cf.get("exemption_availed", 0))
        self.chk_cf.setChecked(cf_enabled)

        hist = self.ctx.repo.get_export_history(fy_id)
        self.tbl_hist.setRowCount(len(hist))
        for r, h in enumerate(hist):
            self.tbl_hist.setItem(r, 0, QTableWidgetItem(h["export_type"]))
            self.tbl_hist.setItem(r, 1, QTableWidgetItem(h["unit"]))
            self.tbl_hist.setItem(r, 2, QTableWidgetItem(h["layout"]))
            self.tbl_hist.setItem(r, 3, QTableWidgetItem(h["file_path"]))
            self.tbl_hist.setItem(r, 4, QTableWidgetItem(h["exported_at"]))

    def _export_pdf(self):
        bundle = self.ctx.compute_fs()
        if not bundle:
            QMessageBox.warning(self, "No Project", "Open a project first.")
            return
        folders = self.ctx.get_active_fy_folders()
        default_dir = folders["PDF"] if folders else self.ctx.paths["root"]
        fname = f"{bundle['entity_info'].get('entity_name', 'Entity')}_{bundle['fy']['fy_label']}.pdf".replace(" ", "_")
        path, _ = QFileDialog.getSaveFileName(self, "Save PDF", str(default_dir / fname), "PDF (*.pdf)")
        if not path:
            return
        secs = []
        if self.chk_bs.isChecked():
            secs.append("BS")
        if self.chk_pl.isChecked():
            secs.append("PL")
        if self.chk_notes.isChecked():
            secs.append("NOTES")
        if self.chk_cf.isChecked():
            secs.append("CF")
        if self.chk_disc.isChecked():
            secs.append("DISCLOSURES")
        if self.chk_anx.isChecked():
            secs.append("ANNEXURES")

        export_financial_statements_pdf(
            output_path=Path(path),
            entity_info=bundle["entity_info"],
            fy_info=bundle["fy"],
            fs_result=bundle["fs_result"],
            owners_partners=bundle["owners_partners"],
            auditor=bundle["auditor"],
            cash_flow=bundle["cash_flow"],
            disclosures=bundle["disclosures"],
            options={
                "orientation": self.cb_orient.currentText(),
                "layout": self.cb_layout.currentText(),
                "unit": self.cb_unit.currentText(),
                "font_size": self.sp_font.value(),
                "sections": secs,
            },
        )
        self.ctx.repo.log_export(self.ctx.active_fy_id, "PDF", path, self.cb_unit.currentText(), self.cb_layout.currentText())
        self.refresh()
        QMessageBox.information(self, "PDF Exported", f"PDF saved successfully to:\n{path}")

    def _export_excel(self):
        bundle = self.ctx.compute_fs()
        if not bundle:
            QMessageBox.warning(self, "No Project", "Open a project first.")
            return
        folders = self.ctx.get_active_fy_folders()
        default_dir = folders["Excel"] if folders else self.ctx.paths["root"]
        fname = f"{bundle['entity_info'].get('entity_name', 'Entity')}_{bundle['fy']['fy_label']}.xlsx".replace(" ", "_")
        path, _ = QFileDialog.getSaveFileName(self, "Save Excel Workbook", str(default_dir / fname), "Excel (*.xlsx)")
        if not path:
            return
        cf_arg = bundle["cash_flow"] if self.chk_cf.isChecked() else None
        export_financial_statements_excel(
            output_path=Path(path),
            entity_info=bundle["entity_info"],
            fy_info=bundle["fy"],
            fs_result=bundle["fs_result"],
            validation_issues=bundle["validation_issues"],
            cash_flow=cf_arg,
            unit=self.cb_xl_unit.currentText(),
            owners_partners=bundle["owners_partners"],
            auditor=bundle["auditor"],
        )
        self.ctx.repo.log_export(self.ctx.active_fy_id, "Excel", path, self.cb_xl_unit.currentText(), "Illustrative")
        self.refresh()
        QMessageBox.information(self, "Excel Exported", f"Excel workbook saved successfully to:\n{path}")
