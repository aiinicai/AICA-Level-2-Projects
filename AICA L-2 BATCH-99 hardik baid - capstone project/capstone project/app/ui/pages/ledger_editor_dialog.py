"""Shared dialog for adding or editing a single Trial Balance / Ledger Mapping entry."""
from typing import Any
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QHBoxLayout, QLineEdit, QComboBox,
    QPushButton, QMessageBox, QLabel,
)
from app.models.enums import LEDGER_GROUPS
from app.io.tb_template import get_clean_note_options_for_face
from app.utils.decimal_utils import to_decimal


class LedgerEditorDialog(QDialog):
    """Dialog to add or edit a ledger's name, amounts, and groupings."""

    def __init__(self, initial: dict[str, Any] | None = None, parent=None):
        super().__init__(parent)
        self._initial = initial or {}
        is_edit = bool(self._initial)
        self.setWindowTitle("Edit Ledger & Grouping" if is_edit else "Add New Ledger")
        self.resize(520, 480)
        self._build_ui()
        self._populate()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.ed_code = QLineEdit()
        self.ed_code.setPlaceholderText("Optional")
        self.ed_name = QLineEdit()
        self.ed_name.setPlaceholderText("Required ledger name")
        self.ed_group = QLineEdit()
        self.ed_group.setPlaceholderText("Original Tally / TB group (optional)")

        self.ed_cy_dr = QLineEdit("0.00")
        self.ed_cy_cr = QLineEdit("0.00")
        self.ed_py_dr = QLineEdit("0.00")
        self.ed_py_cr = QLineEdit("0.00")

        self.cb_face = QComboBox()
        self.cb_face.addItems(LEDGER_GROUPS)
        self.cb_face.currentTextChanged.connect(self._on_face_changed)

        self.cb_note = QComboBox()
        self.cb_note.setEditable(True)

        self.ed_sub_note = QLineEdit()
        self.ed_sub_note.setPlaceholderText("Optional sub-note grouping")
        self.ed_annex = QLineEdit()
        self.ed_annex.setPlaceholderText("Optional annexure grouping")

        self.cb_msme = QComboBox()
        self.cb_msme.addItems(["Non-MSME", "Micro", "Small", "Medium"])

        self.ed_remarks = QLineEdit()

        form.addRow("Ledger Code:", self.ed_code)
        form.addRow("Ledger Name *:", self.ed_name)
        form.addRow("Existing Tally / TB Group:", self.ed_group)
        form.addRow("CY Debit:", self.ed_cy_dr)
        form.addRow("CY Credit:", self.ed_cy_cr)
        form.addRow("PY Debit:", self.ed_py_dr)
        form.addRow("PY Credit:", self.ed_py_cr)
        form.addRow("Face Grouping / Classification:", self.cb_face)
        form.addRow("Note Grouping (CY):", self.cb_note)
        form.addRow("Sub-Note Grouping:", self.ed_sub_note)
        form.addRow("Annexure Grouping:", self.ed_annex)
        form.addRow("MSME Classification:", self.cb_msme)
        form.addRow("Remarks:", self.ed_remarks)
        layout.addLayout(form)

        info = QLabel("Saving changes will automatically update Ledger Mapping and Financial Statements.")
        info.setStyleSheet("color: #64748B; font-size: 8.5pt;")
        info.setWordWrap(True)
        layout.addWidget(info)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Save Ledger")
        btn_save.setProperty("success", "true")
        btn_save.clicked.connect(self._on_accept)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_save)
        layout.addLayout(btns)

    def _on_face_changed(self, face_group: str):
        current_note = self.cb_note.currentText().strip()
        options = get_clean_note_options_for_face(face_group)
        self.cb_note.blockSignals(True)
        self.cb_note.clear()
        self.cb_note.addItems(options)
        if current_note and current_note in options:
            self.cb_note.setCurrentText(current_note)
        elif options:
            self.cb_note.setCurrentIndex(0)
        self.cb_note.blockSignals(False)

    def _populate(self):
        d = self._initial
        self.ed_code.setText(str(d.get("ledger_code", "")))
        self.ed_name.setText(str(d.get("ledger_name", "")))
        self.ed_group.setText(str(d.get("imported_group") or d.get("existing_group") or ""))
        self.ed_cy_dr.setText(str(d.get("cy_debit", "0.00")))
        self.ed_cy_cr.setText(str(d.get("cy_credit", "0.00")))
        self.ed_py_dr.setText(str(d.get("py_debit", "0.00")))
        self.ed_py_cr.setText(str(d.get("py_credit", "0.00")))

        face = str(d.get("final_classification") or d.get("imported_group") or "Unmapped").strip()
        if face in LEDGER_GROUPS:
            self.cb_face.setCurrentText(face)
        else:
            self.cb_face.setCurrentText("Unmapped")
        self._on_face_changed(self.cb_face.currentText())

        note_val = str(d.get("eff_note_grouping_cy") or d.get("note_grouping_cy") or "").strip()
        if note_val:
            self.cb_note.setCurrentText(note_val)

        self.ed_sub_note.setText(str(d.get("eff_sub_note_grouping_cy") or d.get("sub_note_grouping_cy") or ""))
        self.ed_annex.setText(str(d.get("eff_annexure_grouping_cy") or d.get("annexure_grouping_cy") or ""))

        msme = str(d.get("msme_classification", "Non-MSME")).strip()
        if msme in ("Non-MSME", "Micro", "Small", "Medium"):
            self.cb_msme.setCurrentText(msme)
        self.ed_remarks.setText(str(d.get("reclassification_remarks") or d.get("remarks") or ""))

    def _on_accept(self):
        if not self.ed_name.text().strip():
            QMessageBox.warning(self, "Validation", "Ledger Name is required.")
            return
        for label, field in (
            ("CY Debit", self.ed_cy_dr),
            ("CY Credit", self.ed_cy_cr),
            ("PY Debit", self.ed_py_dr),
            ("PY Credit", self.ed_py_cr),
        ):
            raw = field.text().strip() or "0"
            try:
                val = to_decimal(raw)
                if val < 0:
                    raise ValueError("Negative amount not allowed")
            except Exception:
                QMessageBox.warning(self, "Validation", f"Invalid non-negative amount for {label}.")
                return
        self.accept()

    def get_data(self) -> dict[str, Any]:
        face = self.cb_face.currentText().strip() or "Unmapped"
        return {
            "ledger_code": self.ed_code.text().strip(),
            "ledger_name": self.ed_name.text().strip(),
            "imported_group": self.ed_group.text().strip() or ("" if face == "Unmapped" else face),
            "cy_debit": str(to_decimal(self.ed_cy_dr.text().strip() or "0")),
            "cy_credit": str(to_decimal(self.ed_cy_cr.text().strip() or "0")),
            "py_debit": str(to_decimal(self.ed_py_dr.text().strip() or "0")),
            "py_credit": str(to_decimal(self.ed_py_cr.text().strip() or "0")),
            "final_classification": face,
            "note_grouping_cy": self.cb_note.currentText().strip(),
            "sub_note_grouping_cy": self.ed_sub_note.text().strip(),
            "annexure_grouping_cy": self.ed_annex.text().strip(),
            "msme_classification": self.cb_msme.currentText(),
            "remarks": self.ed_remarks.text().strip(),
        }
