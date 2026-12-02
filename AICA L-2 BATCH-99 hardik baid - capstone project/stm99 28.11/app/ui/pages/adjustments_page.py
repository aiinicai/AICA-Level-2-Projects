"""Year-end Adjustments Module (Section 9)."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox, QFormLayout,
    QLineEdit, QComboBox, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox,
)
from app.models.enums import ADJUSTMENT_CATEGORIES, LEDGER_GROUPS
from app.utils.decimal_utils import ZERO, to_decimal, format_indian_number
from app.ui.context import AppContext


class AdjustmentsPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        hdr = QLabel("Year-End Adjustment Entries")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        layout.addWidget(hdr)

        grp_new = QGroupBox("Create Multi-Line Adjustment Voucher")
        gl = QVBoxLayout(grp_new)

        top_f = QHBoxLayout()
        self.ed_vno = QLineEdit("ADJ-001")
        self.ed_date = QLineEdit("2026-03-31")
        self.cb_cat = QComboBox()
        self.cb_cat.addItems(ADJUSTMENT_CATEGORIES)
        self.cb_period = QComboBox()
        self.cb_period.addItems(["Current Year", "Previous Year"])
        self.ed_desc = QLineEdit()
        self.ed_desc.setPlaceholderText("Narration / Description")
        self.ed_ref = QLineEdit()
        self.ed_ref.setPlaceholderText("Supporting Ref")
        for lbl, w in [
            ("Voucher No:", self.ed_vno), ("Date:", self.ed_date),
            ("Category:", self.cb_cat), ("Period:", self.cb_period),
            ("Description:", self.ed_desc), ("Ref:", self.ed_ref),
        ]:
            top_f.addWidget(QLabel(lbl))
            top_f.addWidget(w)
        gl.addLayout(top_f)

        self.tbl_lines = QTableWidget(2, 5)
        self.tbl_lines.setHorizontalHeaderLabels(["Ledger Name", "ICAI Classification", "Debit", "Credit", "Line Narration"])
        self.tbl_lines.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_lines.setMaximumHeight(160)
        for r in range(2):
            self._init_line_row(r)
        gl.addWidget(self.tbl_lines)

        btn_row = QHBoxLayout()
        btn_add_ln = QPushButton("+ Add Line")
        btn_add_ln.clicked.connect(self._add_line)
        btn_post = QPushButton("Post Balanced Voucher")
        btn_post.setProperty("primary", "true")
        btn_post.clicked.connect(self._post_voucher)
        btn_row.addWidget(btn_add_ln)
        btn_row.addStretch()
        btn_row.addWidget(btn_post)
        gl.addLayout(btn_row)
        layout.addWidget(grp_new)

        grp_reg = QGroupBox("Adjustment Register")
        rl = QVBoxLayout(grp_reg)
        self.tbl_reg = QTableWidget(0, 7)
        self.tbl_reg.setHorizontalHeaderLabels([
            "Voucher", "Date", "Category", "Period", "Description", "Status", "Actions"
        ])
        self.tbl_reg.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl_reg.setAlternatingRowColors(True)
        rl.addWidget(self.tbl_reg)
        layout.addWidget(grp_reg, 1)

    def _init_line_row(self, r: int):
        self.tbl_lines.setItem(r, 0, QTableWidgetItem(""))
        cb = QComboBox()
        cb.addItems([g for g in LEDGER_GROUPS if g != "Unmapped"])
        self.tbl_lines.setCellWidget(r, 1, cb)
        self.tbl_lines.setItem(r, 2, QTableWidgetItem("0.00"))
        self.tbl_lines.setItem(r, 3, QTableWidgetItem("0.00"))
        self.tbl_lines.setItem(r, 4, QTableWidgetItem(""))

    def _add_line(self):
        r = self.tbl_lines.rowCount()
        self.tbl_lines.insertRow(r)
        self._init_line_row(r)

    def _post_voucher(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Open a project first.")
            return
        lines = []
        tot_dr = ZERO
        tot_cr = ZERO
        for r in range(self.tbl_lines.rowCount()):
            lname = (self.tbl_lines.item(r, 0).text() if self.tbl_lines.item(r, 0) else "").strip()
            cb = self.tbl_lines.cellWidget(r, 1)
            cls = cb.currentText() if cb else "Other Expenses"
            dr = to_decimal(self.tbl_lines.item(r, 2).text() if self.tbl_lines.item(r, 2) else 0)
            cr = to_decimal(self.tbl_lines.item(r, 3).text() if self.tbl_lines.item(r, 3) else 0)
            narr = (self.tbl_lines.item(r, 4).text() if self.tbl_lines.item(r, 4) else "").strip()
            if lname and (dr > ZERO or cr > ZERO):
                tot_dr += dr
                tot_cr += cr
                lines.append({
                    "ledger_name": lname,
                    "classification": cls,
                    "debit_amount": str(dr),
                    "credit_amount": str(cr),
                    "line_narration": narr,
                })

        if not lines:
            QMessageBox.warning(self, "Empty Voucher", "Enter at least two lines with amounts.")
            return
        if tot_dr != tot_cr:
            QMessageBox.critical(self, "Unbalanced Voucher", f"Total Debit ({tot_dr:,.2f}) must equal Total Credit ({tot_cr:,.2f}).")
            return

        self.ctx.repo.create_adjustment(
            fy_id=fy_id,
            voucher_no=self.ed_vno.text().strip() or "ADJ",
            adj_date=self.ed_date.text().strip(),
            category=self.cb_cat.currentText(),
            period=self.cb_period.currentText(),
            description=self.ed_desc.text().strip(),
            supporting_ref=self.ed_ref.text().strip(),
            approval_status="Approved",
            lines=lines,
        )
        self.refresh()
        QMessageBox.information(self, "Posted", "Adjustment voucher posted and linked to FS Engine.")

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        adjs = self.ctx.repo.list_adjustments(fy_id)
        self.tbl_reg.setRowCount(len(adjs))
        for r, a in enumerate(adjs):
            self.tbl_reg.setItem(r, 0, QTableWidgetItem(a["voucher_no"]))
            self.tbl_reg.setItem(r, 1, QTableWidgetItem(a["adj_date"]))
            self.tbl_reg.setItem(r, 2, QTableWidgetItem(a["category"]))
            self.tbl_reg.setItem(r, 3, QTableWidgetItem(a["period"]))
            self.tbl_reg.setItem(r, 4, QTableWidgetItem(a["description"]))
            self.tbl_reg.setItem(r, 5, QTableWidgetItem(a["approval_status"]))

            w = QWidget()
            hl = QHBoxLayout(w)
            hl.setContentsMargins(2, 2, 2, 2)
            btn_rev = QPushButton("Reverse")
            btn_del = QPushButton("Delete")
            aid = a["id"]
            btn_rev.clicked.connect(lambda _, x=aid: self._rev_del(x, True))
            btn_del.clicked.connect(lambda _, x=aid: self._rev_del(x, False))
            hl.addWidget(btn_rev)
            hl.addWidget(btn_del)
            self.tbl_reg.setCellWidget(r, 6, w)

    def _rev_del(self, adj_id: int, reverse_only: bool):
        if self.ctx.active_fy_id:
            self.ctx.repo.reverse_or_delete_adjustment(adj_id, self.ctx.active_fy_id, reverse_only=reverse_only)
            self.refresh()
