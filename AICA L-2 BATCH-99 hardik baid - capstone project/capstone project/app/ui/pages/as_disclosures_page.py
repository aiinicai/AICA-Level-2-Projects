"""Accounting Standards Disclosures (AS 1 to AS 29) Tab for Both Years."""
from typing import Any
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QCheckBox, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QDialog, QFormLayout, QTextEdit,
)
from app.models.enums import ACCOUNTING_STANDARDS
from app.utils.decimal_utils import to_decimal
from app.ui.context import AppContext


class ASDisclosureDetailDialog(QDialog):
    """Multi-line editor dialog for a single Accounting Standard disclosure."""

    def __init__(self, row_data: dict[str, Any], parent=None):
        super().__init__(parent)
        self._data = dict(row_data)
        self.setWindowTitle(f"{row_data['as_code']} — {row_data['as_name']}")
        self.resize(620, 440)
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.chk_sel = QCheckBox("Include this Accounting Standard disclosure in Notes to Financial Statements")
        self.chk_sel.setChecked(bool(self._data.get("is_selected")))

        self.ed_cy_txt = QTextEdit()
        self.ed_cy_txt.setPlainText(str(self._data.get("disclosure_text_cy", "")))
        self.ed_cy_txt.setPlaceholderText("Enter Current Year disclosure details...")

        self.ed_py_txt = QTextEdit()
        self.ed_py_txt.setPlainText(str(self._data.get("disclosure_text_py", "")))
        self.ed_py_txt.setPlaceholderText("Enter Previous Year disclosure details...")

        self.ed_cy_amt = QLineEdit(str(self._data.get("cy_amount", "0.00")))
        self.ed_py_amt = QLineEdit(str(self._data.get("py_amount", "0.00")))

        form.addRow("", self.chk_sel)
        form.addRow("Current Year (CY) Disclosure:", self.ed_cy_txt)
        form.addRow("Previous Year (PY) Disclosure:", self.ed_py_txt)
        form.addRow("CY Amount (Rs.):", self.ed_cy_amt)
        form.addRow("PY Amount (Rs.):", self.ed_py_amt)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Apply")
        btn_ok.setProperty("success", "true")
        btn_ok.clicked.connect(self._on_ok)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        lay.addLayout(btns)

    def _on_ok(self):
        for lbl, field in (("CY Amount", self.ed_cy_amt), ("PY Amount", self.ed_py_amt)):
            try:
                to_decimal(field.text().strip() or "0")
            except Exception:
                QMessageBox.warning(self, "Validation", f"Invalid numeric amount for {lbl}.")
                return
        self.accept()

    def get_data(self) -> dict[str, Any]:
        return {
            **self._data,
            "is_selected": 1 if self.chk_sel.isChecked() else 0,
            "disclosure_text_cy": self.ed_cy_txt.toPlainText().strip(),
            "disclosure_text_py": self.ed_py_txt.toPlainText().strip(),
            "cy_amount": str(to_decimal(self.ed_cy_amt.text().strip() or "0")),
            "py_amount": str(to_decimal(self.ed_py_amt.text().strip() or "0")),
        }


class ASDisclosuresPage(QWidget):
    """Dedicated tab to select and fill AS 1 to AS 29 disclosures for both CY and PY."""

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(10)

        top = QHBoxLayout()
        hdr = QLabel("Accounting Standards Disclosures (AS 1 to AS 29)")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        top.addWidget(hdr)
        top.addStretch()

        btn_edit = QPushButton("Edit Selected AS Details...")
        btn_edit.clicked.connect(self._edit_selected_row)
        btn_save = QPushButton("Save AS Disclosures")
        btn_save.setProperty("primary", "true")
        btn_save.clicked.connect(self._save)
        top.addWidget(btn_edit)
        top.addWidget(btn_save)
        layout.addLayout(top)

        info = QLabel(
            "Select the applicable Accounting Standards (AS 1 to AS 29) and fill in disclosure details for "
            "Current Year (CY) and Previous Year (PY). Only selected disclosures with filled information will form "
            "part of the Notes to Financial Statements (placed after Notes and before Annexures) in Preview, PDF, and Excel exports."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #475569; font-size: 9pt; background: #F1F5F9; padding: 8px; border-radius: 4px;")
        layout.addWidget(info)

        flt = QHBoxLayout()
        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("Search AS code or standard name...")
        self.ed_search.textChanged.connect(self._apply_filter)
        self.chk_only_sel = QCheckBox("Show Selected Only")
        self.chk_only_sel.stateChanged.connect(self._apply_filter)
        self.lbl_count = QLabel("Selected & Filled: 0 / 27")
        self.lbl_count.setStyleSheet("font-weight: bold; color: #1B2A4A;")
        flt.addWidget(QLabel("Filter:"))
        flt.addWidget(self.ed_search, 1)
        flt.addWidget(self.chk_only_sel)
        flt.addWidget(self.lbl_count)
        layout.addLayout(flt)

        self.tbl = QTableWidget(len(ACCOUNTING_STANDARDS), 7)
        self.tbl.setHorizontalHeaderLabels([
            "Select", "AS Code", "Accounting Standard",
            "Current Year (CY) Disclosure", "Previous Year (PY) Disclosure",
            "CY Amount (Rs.)", "PY Amount (Rs.)",
        ])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tbl.cellDoubleClicked.connect(lambda r, c: self._edit_row(r))
        layout.addWidget(self.tbl, 1)

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        rows = self.ctx.repo.get_as_disclosures(fy_id) if fy_id else [
            {"as_code": c, "as_name": n, "is_selected": 0, "disclosure_text_cy": "", "disclosure_text_py": "", "cy_amount": "0.00", "py_amount": "0.00"}
            for c, n in ACCOUNTING_STANDARDS
        ]
        self.tbl.setRowCount(len(rows))
        for r, row in enumerate(rows):
            chk_wrap = QWidget()
            cl = QHBoxLayout(chk_wrap)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            chk = QCheckBox()
            chk.setChecked(bool(row.get("is_selected")))
            chk.stateChanged.connect(self._update_count)
            cl.addWidget(chk)
            self.tbl.setCellWidget(r, 0, chk_wrap)

            it_code = QTableWidgetItem(row["as_code"])
            it_code.setFlags(it_code.flags() & ~Qt.ItemFlag.ItemIsEditable)
            it_code.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tbl.setItem(r, 1, it_code)

            it_name = QTableWidgetItem(row["as_name"])
            it_name.setFlags(it_name.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tbl.setItem(r, 2, it_name)

            self.tbl.setItem(r, 3, QTableWidgetItem(str(row.get("disclosure_text_cy", ""))))
            self.tbl.setItem(r, 4, QTableWidgetItem(str(row.get("disclosure_text_py", ""))))

            it_cy = QTableWidgetItem(str(row.get("cy_amount", "0.00")))
            it_cy.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tbl.setItem(r, 5, it_cy)

            it_py = QTableWidgetItem(str(row.get("py_amount", "0.00")))
            it_py.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tbl.setItem(r, 6, it_py)
        self._update_count()
        self._apply_filter()

    def _row_checkbox(self, r: int) -> QCheckBox | None:
        w = self.tbl.cellWidget(r, 0)
        return w.findChild(QCheckBox) if w else None

    def _collect_rows(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for r in range(self.tbl.rowCount()):
            chk = self._row_checkbox(r)
            cy_amt_raw = self.tbl.item(r, 5).text().strip() if self.tbl.item(r, 5) else "0.00"
            py_amt_raw = self.tbl.item(r, 6).text().strip() if self.tbl.item(r, 6) else "0.00"
            out.append({
                "as_code": self.tbl.item(r, 1).text(),
                "as_name": self.tbl.item(r, 2).text(),
                "is_selected": 1 if (chk and chk.isChecked()) else 0,
                "disclosure_text_cy": self.tbl.item(r, 3).text().strip() if self.tbl.item(r, 3) else "",
                "disclosure_text_py": self.tbl.item(r, 4).text().strip() if self.tbl.item(r, 4) else "",
                "cy_amount": str(to_decimal(cy_amt_raw or "0")),
                "py_amount": str(to_decimal(py_amt_raw or "0")),
            })
        return out

    def _update_count(self):
        active = 0
        for r in range(self.tbl.rowCount()):
            chk = self._row_checkbox(r)
            if not (chk and chk.isChecked()):
                continue
            cy_t = self.tbl.item(r, 3).text().strip() if self.tbl.item(r, 3) else ""
            py_t = self.tbl.item(r, 4).text().strip() if self.tbl.item(r, 4) else ""
            try:
                cy_a = to_decimal(self.tbl.item(r, 5).text() if self.tbl.item(r, 5) else "0")
                py_a = to_decimal(self.tbl.item(r, 6).text() if self.tbl.item(r, 6) else "0")
            except Exception:
                cy_a = py_a = to_decimal("0")
            if cy_t or py_t or cy_a != 0 or py_a != 0:
                active += 1
        self.lbl_count.setText(f"Selected & Filled: {active} / {self.tbl.rowCount()}")

    def _apply_filter(self):
        q = self.ed_search.text().strip().lower()
        only_sel = self.chk_only_sel.isChecked()
        for r in range(self.tbl.rowCount()):
            code = self.tbl.item(r, 1).text().lower()
            name = self.tbl.item(r, 2).text().lower()
            chk = self._row_checkbox(r)
            sel = bool(chk and chk.isChecked())
            show = (not q or q in code or q in name) and (not only_sel or sel)
            self.tbl.setRowHidden(r, not show)

    def _edit_selected_row(self):
        r = self.tbl.currentRow()
        if r < 0:
            QMessageBox.warning(self, "No Selection", "Please select an Accounting Standard row to edit.")
            return
        self._edit_row(r)

    def _edit_row(self, r: int):
        chk = self._row_checkbox(r)
        row_data = {
            "as_code": self.tbl.item(r, 1).text(),
            "as_name": self.tbl.item(r, 2).text(),
            "is_selected": 1 if (chk and chk.isChecked()) else 0,
            "disclosure_text_cy": self.tbl.item(r, 3).text() if self.tbl.item(r, 3) else "",
            "disclosure_text_py": self.tbl.item(r, 4).text() if self.tbl.item(r, 4) else "",
            "cy_amount": self.tbl.item(r, 5).text() if self.tbl.item(r, 5) else "0.00",
            "py_amount": self.tbl.item(r, 6).text() if self.tbl.item(r, 6) else "0.00",
        }
        dlg = ASDisclosureDetailDialog(row_data, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            upd = dlg.get_data()
            if chk:
                chk.setChecked(bool(upd["is_selected"]))
            self.tbl.item(r, 3).setText(upd["disclosure_text_cy"])
            self.tbl.item(r, 4).setText(upd["disclosure_text_py"])
            self.tbl.item(r, 5).setText(upd["cy_amount"])
            self.tbl.item(r, 6).setText(upd["py_amount"])
            self._update_count()

    def _save(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Please open a Financial Year project first.")
            return
        try:
            items = self._collect_rows()
        except Exception as exc:
            QMessageBox.warning(self, "Validation Error", f"Invalid numeric amount:\n{exc}")
            return
        self.ctx.repo.save_as_disclosures(fy_id, items)
        self.ctx.compute_fs()
        self._update_count()
        active_cnt = len(self.ctx.repo.get_active_as_disclosures(fy_id))
        QMessageBox.information(
            self,
            "Saved",
            f"AS 1 to AS 29 disclosures saved ({active_cnt} selected & filled disclosure(s) included in Notes to Financial Statements).",
        )
