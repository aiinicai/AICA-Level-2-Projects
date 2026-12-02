"""Notes, Accounting Policies, Disclosures, AS Applicability & Cash Flow Page (Sections 12–15)."""
import json
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QTabWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QTextEdit,
    QFormLayout, QLineEdit, QCheckBox, QGroupBox, QComboBox,
)
from app.models.enums import DISCLOSURE_CATEGORIES, ACCOUNTING_STANDARDS
from app.engine.as_applicability_engine import assess_msme_status, get_as_exemptions_info
from app.utils.decimal_utils import format_indian_number
from app.ui.context import AppContext


class NotesDisclosuresPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        hdr = QLabel("Notes, Accounting Policies, Disclosures, AS Applicability & Cash Flow")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        top.addWidget(hdr)
        top.addStretch()
        btn_save = QPushButton("Save All Notes & Disclosures")
        btn_save.setProperty("primary", "true")
        btn_save.clicked.connect(self._save_all)
        top.addWidget(btn_save)
        layout.addLayout(top)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # Tab 1: Note 1 & Note 2 Policies
        t1 = QWidget()
        t1l = QVBoxLayout(t1)
        t1l.addWidget(QLabel("<b>Note 1 – Brief About the Entity (Editable Narrative)</b>"))
        self.ed_note1 = QTextEdit()
        self.ed_note1.setMaximumHeight(90)
        t1l.addWidget(self.ed_note1)

        t1l.addWidget(QLabel("<b>Note 2 – Significant Accounting Policies</b>"))
        self.tbl_pol = QTableWidget(0, 3)
        self.tbl_pol.setHorizontalHeaderLabels(["Applicable", "Policy Heading", "Policy Text"])
        self.tbl_pol.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        t1l.addWidget(self.tbl_pol)
        self.tabs.addTab(t1, "Note 1 & Note 2 Policies")

        # Tab 2: Additional Disclosures & Materiality Review
        t2 = QWidget()
        t2l = QVBoxLayout(t2)
        d_top = QHBoxLayout()
        btn_add_d = QPushButton("+ Add Disclosure / Custom Note")
        btn_add_d.clicked.connect(self._add_disclosure_row)
        d_top.addWidget(QLabel("<b>Additional Disclosures, Contingent Liabilities & Custom Notes</b>"))
        d_top.addStretch()
        d_top.addWidget(btn_add_d)
        t2l.addLayout(d_top)

        self.tbl_disc = QTableWidget(0, 5)
        self.tbl_disc.setHorizontalHeaderLabels(["Category", "Title", "Details", "CY Amount", "PY Amount"])
        self.tbl_disc.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        t2l.addWidget(self.tbl_disc, 1)

        t2l.addWidget(QLabel("<b>Materiality Review (>1% of Revenue from Operations or Rs. 1,00,000)</b>"))
        self.tbl_mat = QTableWidget(0, 4)
        self.tbl_mat.setHorizontalHeaderLabels(["Ledger Name", "Classification", "Note", "Amount (Rs.)"])
        self.tbl_mat.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_mat.setMaximumHeight(160)
        t2l.addWidget(self.tbl_mat)
        self.tabs.addTab(t2, "Disclosures & Materiality")

        # Tab 3: AS Applicability (ICAI 1 April 2024 Criteria)
        t3 = QWidget()
        t3l = QVBoxLayout(t3)
        grp_as = QGroupBox("MSME vs Large Entity Assessment (Effective 1 April 2024)")
        fas = QFormLayout(grp_as)
        self.chk_listed = QCheckBox("Securities listed or in process of listing")
        self.chk_bank = QCheckBox("Bank / Financial Institution / Insurance Company")
        self.ed_prev_turn = QLineEdit("0.00")
        self.ed_max_borr = QLineEdit("0.00")
        self.chk_hold = QCheckBox("Holding or Subsidiary of a Non-MSME entity")
        btn_assess = QPushButton("Evaluate MSME Eligibility")
        btn_assess.clicked.connect(self._evaluate_msme)
        self.lbl_msme_res = QLabel("Classification: Pending Evaluation")
        self.lbl_msme_res.setStyleSheet("font-weight: bold; color: #1B2A4A;")
        fas.addRow("", self.chk_listed)
        fas.addRow("", self.chk_bank)
        fas.addRow("Previous Year Turnover (excl. Other Income, Rs.):", self.ed_prev_turn)
        fas.addRow("Maximum Borrowings in Previous Year (Rs.):", self.ed_max_borr)
        fas.addRow("", self.chk_hold)
        fas.addRow(btn_assess, self.lbl_msme_res)
        t3l.addWidget(grp_as)

        self.tbl_as = QTableWidget(len(ACCOUNTING_STANDARDS), 4)
        self.tbl_as.setHorizontalHeaderLabels(["AS Code", "Standard Name", "Applicability / Relaxation", "Exemption Availed"])
        self.tbl_as.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        t3l.addWidget(self.tbl_as, 1)
        self.tabs.addTab(t3, "AS Applicability (1 Apr 2024)")

        # Tab 4: Cash Flow Inputs (CY & PY)
        t4 = QWidget()
        t4l = QVBoxLayout(t4)
        self.chk_cf_app = QCheckBox("Cash Flow Statement Applicable")
        self.chk_cf_app.setChecked(True)
        self.chk_cf_ex = QCheckBox("AS 3 MSME Exemption Availed (Skip Cash Flow)")
        t4l.addWidget(self.chk_cf_app)
        t4l.addWidget(self.chk_cf_ex)

        cf_grid = QGridLayout()
        cf_grid.setSpacing(8)
        lbl_p = QLabel("<b>Particulars</b>")
        lbl_cy = QLabel("<b>Current Year (CY)</b>")
        lbl_py = QLabel("<b>Previous Year (PY)</b>")
        cf_grid.addWidget(lbl_p, 0, 0)
        cf_grid.addWidget(lbl_cy, 0, 1)
        cf_grid.addWidget(lbl_py, 0, 2)

        self.ed_cf_tax_cy = QLineEdit("0.00")
        self.ed_cf_tax_py = QLineEdit("0.00")
        self.ed_cf_noncash_cy = QLineEdit("0.00")
        self.ed_cf_noncash_py = QLineEdit("0.00")
        self.ed_cf_inv_cy = QLineEdit("0.00")
        self.ed_cf_inv_py = QLineEdit("0.00")
        self.ed_cf_fin_cy = QLineEdit("0.00")
        self.ed_cf_fin_py = QLineEdit("0.00")
        self.ed_cf_open_cash = QLineEdit("0.00")
        self.ed_cf_open_cash_py = QLineEdit("0.00")

        cf_rows = [
            ("Direct Taxes Paid:", self.ed_cf_tax_cy, self.ed_cf_tax_py),
            ("Other Non-cash Items:", self.ed_cf_noncash_cy, self.ed_cf_noncash_py),
            ("Other Investing Cash Flows:", self.ed_cf_inv_cy, self.ed_cf_inv_py),
            ("Other Financing Cash Flows:", self.ed_cf_fin_cy, self.ed_cf_fin_py),
            ("Opening Cash & Cash Equivalents:", self.ed_cf_open_cash, self.ed_cf_open_cash_py),
        ]
        for row_i, (lbl_txt, ed_cy, ed_py) in enumerate(cf_rows, start=1):
            cf_grid.addWidget(QLabel(lbl_txt), row_i, 0)
            cf_grid.addWidget(ed_cy, row_i, 1)
            cf_grid.addWidget(ed_py, row_i, 2)
        cf_grid.setColumnStretch(0, 2)
        cf_grid.setColumnStretch(1, 1)
        cf_grid.setColumnStretch(2, 1)
        t4l.addLayout(cf_grid)
        t4l.addStretch()
        self.tabs.addTab(t4, "Cash Flow Inputs (AS 3)")

    def _add_disclosure_row(self, item: dict | None = None):
        r = self.tbl_disc.rowCount()
        self.tbl_disc.insertRow(r)
        d = item or {}
        cb = QComboBox()
        cb.addItems(DISCLOSURE_CATEGORIES + ["Custom Note"])
        if d.get("category"):
            cb.setCurrentText(d["category"])
        self.tbl_disc.setCellWidget(r, 0, cb)
        self.tbl_disc.setItem(r, 1, QTableWidgetItem(d.get("title", "")))
        self.tbl_disc.setItem(r, 2, QTableWidgetItem(d.get("details", "")))
        self.tbl_disc.setItem(r, 3, QTableWidgetItem(str(d.get("cy_amount", "0.00"))))
        self.tbl_disc.setItem(r, 4, QTableWidgetItem(str(d.get("py_amount", "0.00"))))

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        ei = self.ctx.repo.get_entity_info(fy_id) or {}
        self.ed_note1.setPlainText(ei.get("note1_narrative", ""))

        pols = self.ctx.repo.get_accounting_policies(fy_id)
        self.tbl_pol.setRowCount(len(pols))
        for r, p in enumerate(pols):
            chk = QTableWidgetItem()
            chk.setCheckState(
                self.tbl_pol.item(0, 0).checkState() if False else (
                    __import__("PyQt6.QtCore").QtCore.Qt.CheckState.Checked if p.get("is_applicable", 1) else __import__("PyQt6.QtCore").QtCore.Qt.CheckState.Unchecked
                )
            )
            self.tbl_pol.setItem(r, 0, chk)
            self.tbl_pol.setItem(r, 1, QTableWidgetItem(p["heading"]))
            self.tbl_pol.setItem(r, 2, QTableWidgetItem(p["policy_text"]))

        discs = self.ctx.repo.get_disclosures(fy_id)
        self.tbl_disc.setRowCount(0)
        for d in discs:
            self._add_disclosure_row(d)

        bundle = self.ctx.compute_fs()
        if bundle:
            mats = bundle["fs_result"]["material_items"]
            self.tbl_mat.setRowCount(len(mats))
            for r, m in enumerate(mats):
                self.tbl_mat.setItem(r, 0, QTableWidgetItem(m["ledger_name"]))
                self.tbl_mat.setItem(r, 1, QTableWidgetItem(m["classification"]))
                self.tbl_mat.setItem(r, 2, QTableWidgetItem(m["note_number"]))
                self.tbl_mat.setItem(r, 3, QTableWidgetItem(format_indian_number(m["amount"])))

        as_app = self.ctx.repo.get_as_applicability(fy_id) or {}
        self.chk_listed.setChecked(bool(as_app.get("is_listed")))
        self.chk_bank.setChecked(bool(as_app.get("is_bank_fi_insurance")))
        self.ed_prev_turn.setText(str(as_app.get("prev_year_turnover", "0.00")))
        self.ed_max_borr.setText(str(as_app.get("max_prev_year_borrowings", "0.00")))
        self.chk_hold.setChecked(bool(as_app.get("is_holding_or_subsidiary_non_msme")))
        self._evaluate_msme()

        cf = self.ctx.repo.get_cash_flow_inputs(fy_id) or {}
        self.chk_cf_app.setChecked(bool(cf.get("is_applicable", 1)))
        self.chk_cf_ex.setChecked(bool(cf.get("exemption_availed", 0)))
        self.ed_cf_tax_cy.setText(str(cf.get("taxes_paid_cy", "0.00")))
        self.ed_cf_tax_py.setText(str(cf.get("taxes_paid_py", "0.00")))
        self.ed_cf_noncash_cy.setText(str(cf.get("non_cash_other_cy", "0.00")))
        self.ed_cf_noncash_py.setText(str(cf.get("non_cash_other_py", "0.00")))
        self.ed_cf_inv_cy.setText(str(cf.get("investing_other_cy", "0.00")))
        self.ed_cf_inv_py.setText(str(cf.get("investing_other_py", "0.00")))
        self.ed_cf_fin_cy.setText(str(cf.get("financing_other_cy", "0.00")))
        self.ed_cf_fin_py.setText(str(cf.get("financing_other_py", "0.00")))
        self.ed_cf_open_cash.setText(str(cf.get("opening_cash_cy", "0.00")))
        self.ed_cf_open_cash_py.setText(str(cf.get("opening_cash_py", "0.00")))

    def _evaluate_msme(self):
        res = assess_msme_status(
            self.chk_listed.isChecked(),
            self.chk_bank.isChecked(),
            self.ed_prev_turn.text(),
            self.ed_max_borr.text(),
            self.chk_hold.isChecked(),
        )
        self.lbl_msme_res.setText(f"Classification: {res['classification_result']}")
        rows = get_as_exemptions_info(res["is_msme"], res["lower_threshold_eligible"])
        from PyQt6.QtCore import Qt
        for r, row in enumerate(rows):
            self.tbl_as.setItem(r, 0, QTableWidgetItem(row["code"]))
            self.tbl_as.setItem(r, 1, QTableWidgetItem(row["name"]))
            self.tbl_as.setItem(r, 2, QTableWidgetItem(row["exemption_info"]))
            chk = QTableWidgetItem("Availed" if "Exempted" in row["exemption_info"] else "No")
            chk.setCheckState(Qt.CheckState.Unchecked)
            self.tbl_as.setItem(r, 3, chk)
        return res

    def _save_all(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        ei = self.ctx.repo.get_entity_info(fy_id) or {}
        ei["note1_narrative"] = self.ed_note1.toPlainText()
        self.ctx.repo.save_entity_info(fy_id, ei)

        from PyQt6.QtCore import Qt
        pols = []
        for r in range(self.tbl_pol.rowCount()):
            pols.append({
                "is_applicable": self.tbl_pol.item(r, 0).checkState() == Qt.CheckState.Checked,
                "heading": self.tbl_pol.item(r, 1).text(),
                "policy_text": self.tbl_pol.item(r, 2).text(),
            })
        self.ctx.repo.replace_accounting_policies(fy_id, pols)

        discs = []
        for r in range(self.tbl_disc.rowCount()):
            cat = self.tbl_disc.cellWidget(r, 0).currentText()
            title = self.tbl_disc.item(r, 1).text().strip()
            if title:
                discs.append({
                    "category": cat,
                    "title": title,
                    "details": self.tbl_disc.item(r, 2).text(),
                    "cy_amount": self.tbl_disc.item(r, 3).text(),
                    "py_amount": self.tbl_disc.item(r, 4).text(),
                    "is_custom_note": cat == "Custom Note",
                })
        self.ctx.repo.replace_disclosures(fy_id, discs)

        msme_res = self._evaluate_msme()
        self.ctx.repo.save_as_applicability(fy_id, {
            "is_listed": self.chk_listed.isChecked(),
            "is_bank_fi_insurance": self.chk_bank.isChecked(),
            "prev_year_turnover": self.ed_prev_turn.text(),
            "max_prev_year_borrowings": self.ed_max_borr.text(),
            "is_holding_or_subsidiary_non_msme": self.chk_hold.isChecked(),
            "classification_result": msme_res["classification_result"],
            "lower_threshold_eligible": msme_res["lower_threshold_eligible"],
            "msme_note_text": msme_res["msme_note_text"],
        })

        self.ctx.repo.save_cash_flow_inputs(fy_id, {
            "is_applicable": self.chk_cf_app.isChecked(),
            "exemption_availed": self.chk_cf_ex.isChecked(),
            "taxes_paid_cy": self.ed_cf_tax_cy.text(),
            "taxes_paid_py": self.ed_cf_tax_py.text(),
            "non_cash_other_cy": self.ed_cf_noncash_cy.text(),
            "non_cash_other_py": self.ed_cf_noncash_py.text(),
            "investing_other_cy": self.ed_cf_inv_cy.text(),
            "investing_other_py": self.ed_cf_inv_py.text(),
            "financing_other_cy": self.ed_cf_fin_cy.text(),
            "financing_other_py": self.ed_cf_fin_py.text(),
            "opening_cash_cy": self.ed_cf_open_cash.text(),
            "opening_cash_py": self.ed_cf_open_cash_py.text(),
        })
        self.ctx.compute_fs()
        QMessageBox.information(self, "Saved", "Notes, Policies, Disclosures, AS Applicability & Cash Flow inputs saved.")
