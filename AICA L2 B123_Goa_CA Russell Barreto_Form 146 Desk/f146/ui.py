"""ui.py - PySide6 desktop interface for the Form 146 filing app."""
import html
import os
import sys
from datetime import date as _date, datetime as _datetime

from PySide6.QtCore import Qt, QDate, QItemSelectionModel, QTimer, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSplitter,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from . import __version__, datalock, model, pinmaster, theme
from .db import DB, PermissionDenied, now
from .fields import CA_ADDRESS_FORM, CA_FORM, CLIENT_FORM, REMITTEE_DATES, REMITTEE_FORM, SECTIONS, get, put

STATUS_COLOURS = {"Draft": "#fff4ce", "Ready for review": "#dbeafe", "Approved": "#dcfce7",
                  "Uploaded": "#e9d5ff", "Filed": "#e5e7eb"}
STATUS_COLOURS[NEEDS_UDIN := "Approved – needs UDIN"] = "#fef3c7"
JSON_WRITTEN = "Approved – JSON written"        # v5.3: JSON or batch ZIP written for upload; no 146 ack yet
STATUS_COLOURS[JSON_WRITTEN] = "#ede9fe"


CLOSED_LABELS = {"not completed": "Closed – not completed", "rejected": "Closed – rejected"}
for _lab in CLOSED_LABELS.values():
    STATUS_COLOURS[_lab] = "#fee2e2"


def status_label(f):
    """v5: an approved form without a checked UDIN shows that it still needs one (it cannot be ticked for upload).
    v5.1: a closed filing shows how it was closed."""
    if (f or {}).get("closed_kind") in CLOSED_LABELS:
        return CLOSED_LABELS[f["closed_kind"]]
    st = (f or {}).get("status") or "Draft"
    if st == "Approved" and not (f or {}).get("udin_checked"):
        return NEEDS_UDIN
    if st == "Approved" and ((f or {}).get("batch_id") or (f or {}).get("ack_no")):
        return JSON_WRITTEN + (f" (batch {f['batch_id']})" if f.get("batch_id") else "")
    return st


def status_colour(label):
    return STATUS_COLOURS.get(JSON_WRITTEN if label.startswith(JSON_WRITTEN) else label, "#ffffff")


def group_of(f):
    """v5.3 (Russ): the Forms tab group follows from the status shown, so the two can never disagree."""
    lab = status_label(f)
    if lab in CLOSED_LABELS.values():
        return lab
    if lab == "Filed":
        return "Done"
    if lab == "Uploaded" or lab.startswith(JSON_WRITTEN):
        return "At the portal"
    return "To do"
LEVEL_COLOURS = {"error": "#b91c1c", "warn": "#b45309", "info": "#475569"}

STYLE = """
QWidget { font-family: 'Segoe UI', Arial; font-size: 10pt; }
QGroupBox { font-weight: 600; border: 1px solid #cbd5e1; border-radius: 6px; margin-top: 14px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; color: #1e3a5f; }
QPushButton { padding: 5px 12px; border: 1px solid #94a3b8; border-radius: 4px; background: #f8fafc; }
QPushButton:hover { background: #e2e8f0; }
QPushButton#primary { background: #1e3a5f; color: white; border-color: #1e3a5f; }
QPushButton#primary:disabled { background: #94a3b8; border-color: #94a3b8; }
QTableWidget { gridline-color: #e2e8f0; }
QHeaderView::section { background: #1e3a5f; color: white; padding: 4px; border: 0; }
QLabel#banner { background: #1e3a5f; color: white; padding: 8px 12px; font-size: 12pt; font-weight: 600; }
"""


def primary(text):
    b = QPushButton(text)
    b.setObjectName("primary")
    return b


def warn(parent, text):
    QMessageBox.warning(parent, "Form 146 Desk", text)


def info(parent, text):
    QMessageBox.information(parent, "Form 146 Desk", text)


def open_path(path):
    """Open a file or folder in Windows (Explorer / the PDF viewer)."""
    if path and os.path.exists(path) and hasattr(os, "startfile"):
        os.startfile(path)  # noqa: S606


def dmy(iso):
    d = QDate.fromString(str(iso or "")[:10], "yyyy-MM-dd")
    return d.toString("dd/MM/yyyy") if d.isValid() else (iso or "")


def iso(text):
    """dd/mm/yyyy (or yyyy-mm-dd) -> yyyy-mm-dd; '' stays ''; None if it is not a date."""
    t = (text or "").strip()
    if not t:
        return ""
    for fmt in ("dd/MM/yyyy", "d/M/yyyy", "dd-MM-yyyy", "yyyy-MM-dd"):
        d = QDate.fromString(t, fmt)
        if d.isValid():
            return d.toString("yyyy-MM-dd")
    return None


def open_editor(db, parent, fid=None, template=None):
    """Open the form editor; a Redo opens the new form straight after."""
    while True:
        ed = FormEditor(db, fid, parent, template=template)
        ed.exec()
        nxt = getattr(ed, "open_next", None)
        if not nxt:
            return ed.fid
        fid, template = nxt, None


# ============================================================ field widgets
class AgainstWidget(QWidget):
    """v5: what the remittance is against: invoices (number and date, as many as needed) or Other (free text,
    e.g. 'Transfer from NRO to NRE'). Office use only: it feeds the UDIN description and the billing particulars."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        self.kind = QComboBox()
        self.kind.addItems(["Invoices", "Other"])
        top.addWidget(self.kind)
        self.b_add, self.b_del = QPushButton("Add invoice"), QPushButton("Remove")
        top.addWidget(self.b_add)
        top.addWidget(self.b_del)
        top.addStretch()
        lay.addLayout(top)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Invoice number", "Invoice date (dd/mm/yyyy)"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setMinimumHeight(96)
        self.table.setMaximumHeight(150)
        lay.addWidget(self.table)
        self.other = QLineEdit()
        self.other.setPlaceholderText("For example: Transfer from NRO to NRE account")
        lay.addWidget(self.other)
        self.b_add.clicked.connect(self._add)
        self.b_del.clicked.connect(self._del)
        self.kind.currentTextChanged.connect(self._mode)
        self.table.itemChanged.connect(lambda *_: self.changed.emit())
        self.other.textChanged.connect(lambda *_: self.changed.emit())
        self._ro = False
        self._mode()

    def _mode(self, *_):
        inv = self.kind.currentText() == "Invoices"
        for w in (self.table, self.b_add, self.b_del):
            w.setVisible(inv)
        self.other.setVisible(not inv)
        self.b_add.setEnabled(not self._ro)
        self.b_del.setEnabled(not self._ro)
        self.changed.emit()

    def _add(self, number="", date=""):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(str(number or "")))
        self.table.setItem(r, 1, QTableWidgetItem(dmy(date) if date else ""))
        if not number:
            self.table.setCurrentCell(r, 0)
            self.table.editItem(self.table.item(r, 0))

    def _del(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)
            self.changed.emit()

    def value(self):
        rows = []
        for r in range(self.table.rowCount()):
            no = (self.table.item(r, 0).text() if self.table.item(r, 0) else "").strip()
            dt = (self.table.item(r, 1).text() if self.table.item(r, 1) else "").strip()
            if no:
                rows.append({"number": no, "date": iso(dt) or dt})
        return {"kind": self.kind.currentText(), "invoices": rows, "other": self.other.text().strip()}

    def set(self, v):
        v = v if isinstance(v, dict) else {}
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for i in v.get("invoices") or []:
            self._add(i.get("number", ""), i.get("date", ""))
        self.table.blockSignals(False)
        self.kind.setCurrentText(v.get("kind") or "Invoices")
        self.other.setText(v.get("other") or "")
        self._mode()

    def set_readonly(self, ro):
        self._ro = ro
        self.kind.setEnabled(not ro)
        self.other.setReadOnly(ro)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers if ro else QAbstractItemView.AllEditTriggers)
        self._mode()


class Field:
    """Wraps one input widget so the editor can read and write values by kind."""

    def __init__(self, kind, suggestions=()):
        self.kind = kind
        if kind == "against":
            self.w = AgainstWidget()
            return
        if kind == "yesno":
            w = QComboBox()
            w.addItems(["", "Yes", "No"])
        elif kind == "combo":
            w = QComboBox()
            w.setEditable(True)
            w.addItems([""] + sorted({s for s in suggestions if s}))
        elif kind == "long":
            w = QPlainTextEdit()
            w.setFixedHeight(54)
        elif kind == "date":
            w = QLineEdit()
            w.setPlaceholderText("dd/mm/yyyy")
        else:
            w = QLineEdit()
            if kind in ("num", "money"):
                w.setAlignment(Qt.AlignRight)
                w.setPlaceholderText("0" if kind == "money" else "0.00")
        self.w = w

    def value(self):
        w = self.w
        if self.kind == "against":
            return w.value()
        if isinstance(w, QComboBox):
            v = w.currentText().strip()
        elif isinstance(w, QPlainTextEdit):
            v = w.toPlainText().strip()
        else:
            v = w.text().strip()
        if self.kind == "date" and v:
            d = QDate.fromString(v, "dd/MM/yyyy")
            if d.isValid():
                return d.toString("yyyy-MM-dd")
        if self.kind in ("num", "money"):
            v = v.replace(",", "")
        return v

    def set(self, v):
        if self.kind == "against":
            return self.w.set(v)
        v = "" if v is None else str(v)
        if self.kind == "date" and v:
            d = QDate.fromString(v, "yyyy-MM-dd")
            if d.isValid():
                v = d.toString("dd/MM/yyyy")
        w = self.w
        if isinstance(w, QComboBox):
            if w.findText(v) < 0:
                w.addItem(v)
            w.setCurrentText(v)
        elif isinstance(w, QPlainTextEdit):
            w.setPlainText(v)
        else:
            w.setText(v)

    def set_readonly(self, ro):
        w = self.w
        if self.kind == "against":
            return w.set_readonly(ro)
        if isinstance(w, QComboBox):
            w.setEnabled(not ro)
        else:
            w.setReadOnly(ro)

    def on_change(self, slot):
        """v5.1: call slot whenever the value is edited (the editor re-runs its checks after a short pause)."""
        w = self.w
        if self.kind == "against":
            w.changed.connect(slot)
        elif isinstance(w, QComboBox):
            w.currentTextChanged.connect(slot)
        else:
            w.textChanged.connect(slot)


# ============================================================ login
class LoginDialog(QDialog):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.setWindowTitle(f"Form 146 Desk  -  {theme.FIRM}  -  sign in")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        first = not db.has_users()
        head = QLabel("Form 146 Desk")
        head.setObjectName("appTitle")
        lay.addWidget(head)
        sub = QLabel(f"{theme.FIRM}  ·  v{__version__}")
        sub.setObjectName("appSub")
        lay.addWidget(sub)
        lay.addSpacing(6)
        lay.addWidget(QLabel("<b>First run.</b> Create the CA's user. The CA can then add staff."
                             if first else "Sign in with your app user and PIN."))
        form = QFormLayout()
        self.name = QComboBox() if not first else QLineEdit()
        if not first:
            self.name.addItems([u["name"] for u in db.users() if u["active"]])
        self.pin = QLineEdit()
        self.pin.setEchoMode(QLineEdit.Password)
        form.addRow("User", self.name)
        form.addRow("PIN", self.pin)
        if first:
            self.pin2 = QLineEdit()
            self.pin2.setEchoMode(QLineEdit.Password)
            form.addRow("Repeat PIN", self.pin2)
        lay.addLayout(form)
        hint = QLabel("This PIN opens the app only. e-Filing and DSC passwords are never stored.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Sign in" if not first else "Create CA user")
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")
        bb.accepted.connect(self.go)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.first = first
        theme.polish(self, 28, 12)
        theme.fade_window(self)

    def go(self):
        if self.first:
            name, pin = self.name.text().strip(), self.pin.text()
            if not name or pin != self.pin2.text():
                return warn(self, "Enter a name and the same PIN twice.")
            try:
                self.db.add_user(name, "ca", pin)
            except ValueError as e:
                return warn(self, str(e))
            self.db.login(name, pin)
            return self.accept()
        if self.db.login(self.name.currentText(), self.pin.text()):
            return self.accept()
        warn(self, "Wrong user or PIN.")


# ============================================================ simple record dialog
class RecordDialog(QDialog):
    def __init__(self, title, spec, values=None, parent=None, multiline=("address", "notes")):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.widgets = {}
        for key, label in spec:
            w = QPlainTextEdit() if key in multiline else QLineEdit()
            if key in multiline:
                w.setFixedHeight(54)
            v = (values or {}).get(key, "") or ""
            w.setPlainText(v) if isinstance(w, QPlainTextEdit) else w.setText(v)
            self.widgets[key] = w
            form.addRow(label, w)
        self.form_layout = form
        # v2: scroll on a short laptop screen instead of squashing the boxes
        fs = QScrollArea()
        fs.setWidgetResizable(True)
        fs.setFrameShape(QScrollArea.NoFrame)
        fw = QWidget()
        fw.setLayout(form)
        fs.setWidget(fw)
        lay.addWidget(fs, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setObjectName("primary")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        theme.polish(self, 24, 12)

    def values(self):
        return {k: (w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()).strip()
                for k, w in self.widgets.items()}


class RemitteeDialog(RecordDialog):
    """v2: remittee master with TRC (date, valid from/to) and Form 41 (number, date), plus the two files.
    Valid-from fills itself from the TRC date and stays editable. Warnings only: nothing here blocks."""
    FILES = (("trc_file", "TRC file"), ("form41_file", "Form 41 file"))

    def __init__(self, title, values=None, parent=None):
        vals = dict(values or {})
        for k in REMITTEE_DATES:
            vals[k] = dmy(vals.get(k))
        super().__init__(title, REMITTEE_FORM, vals, parent)
        for k in REMITTEE_DATES:
            self.widgets[k].setPlaceholderText("dd/mm/yyyy")
        self.widgets["trc_date"].editingFinished.connect(self._trc_date)
        for k in ("trc_from", "trc_to"):
            self.widgets[k].editingFinished.connect(self._trc_state)
        self.files, self.picked, self.file_labels = {}, {}, {}
        for key, label in self.FILES:
            self.files[key] = (values or {}).get(key, "") or ""
            row = QHBoxLayout()
            lab = QLabel()
            lab.setObjectName("hint")
            lab.setWordWrap(True)
            b_pick, b_open = QPushButton("Choose..."), QPushButton("Open")
            b_pick.clicked.connect(lambda _=False, k=key: self._pick(k))
            b_open.clicked.connect(lambda _=False, k=key: open_path(self.picked.get(k) or self.files.get(k)))
            row.addWidget(lab, 1)
            row.addWidget(b_pick)
            row.addWidget(b_open)
            self.file_labels[key] = lab
            self.form_layout.addRow(label, row)
            self._show_file(key)
        self.trc_state = QLabel()
        self.trc_state.setWordWrap(True)
        self.form_layout.addRow("", self.trc_state)
        self._trc_state()

    def _show_file(self, key):
        p = self.picked.get(key) or self.files.get(key)
        self.file_labels[key].setText(os.path.basename(p) + ("  (new, copied on Save)" if key in self.picked else "")
                                      if p else "No file yet")

    def _pick(self, key):
        p, _ = QFileDialog.getOpenFileName(self, "Choose the file", "", "PDF or image (*.pdf *.png *.jpg *.jpeg);;All files (*)")
        if p:
            self.picked[key] = p
            self._show_file(key)

    def _trc_date(self):
        if self.widgets["trc_date"].text().strip() and not self.widgets["trc_from"].text().strip():
            self.widgets["trc_from"].setText(self.widgets["trc_date"].text().strip())
        self._trc_state()

    def _trc_state(self):
        to = iso(self.widgets["trc_to"].text())
        if not to:
            self.trc_state.setText("")
            return
        d = QDate.fromString(to, "yyyy-MM-dd")
        days = QDate.currentDate().daysTo(d)
        colour = theme.fg(LEVEL_COLOURS["warn"])
        if days < 0:
            self.trc_state.setText(f"<span style='color:{colour}'>TRC expired on {d.toString('dd MMM yyyy')}. "
                                   "Forms with a later remittance date will show a warning.</span>")
        elif days <= 30:
            self.trc_state.setText(f"<span style='color:{colour}'>TRC expires on {d.toString('dd MMM yyyy')}.</span>")
        else:
            self.trc_state.setText(f"TRC valid to {d.toString('dd MMM yyyy')}.")

    def accept(self):
        bad = [lab for k, lab in REMITTEE_FORM if k in REMITTEE_DATES and iso(self.widgets[k].text()) is None]
        if bad:
            return warn(self, "Enter these as dd/mm/yyyy: " + ", ".join(bad) + ".")
        super().accept()

    def values(self):
        v = super().values()
        for k in REMITTEE_DATES:
            v[k] = iso(v[k]) or ""
        return v


# ============================================================ v5 UDIN dialogs
class ProposedDateDialog(QDialog):
    """v5: before the UDIN is generated, show item 22 (proposed date of remittance). Amber alert if it has passed.
    The CA can set a new date here; the form stays Approved and the change is logged."""

    def __init__(self, parent, proposed_iso, passed, can_change):
        super().__init__(parent)
        self.new_date = None
        self.setWindowTitle("Proposed date of remittance")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.setSpacing(12)
        shown = dmy(proposed_iso) or "not entered"
        head = QLabel(f"<b>Item 22, proposed date of remittance: {shown}</b>")
        head.setWordWrap(True)
        lay.addWidget(head)
        msg = QLabel("This date has passed. The certificate would show a date in the past. Set the new proposed date "
                     "before you generate the UDIN." if passed else
                     "This form has waited more than a day for its UDIN. Check that the proposed date of remittance "
                     "is still right before you generate the UDIN.")
        msg.setWordWrap(True)
        msg.setObjectName("alertBox" if passed else "noteBox")
        msg.setMinimumHeight(msg.fontMetrics().lineSpacing() * 3 + 28)    # room for the padding when it wraps
        lay.addWidget(msg)
        row = QHBoxLayout()
        self.edit = QDateEdit()
        self.edit.setCalendarPopup(True)
        self.edit.setDisplayFormat("dd/MM/yyyy")
        d = QDate.fromString(str(proposed_iso)[:10], "yyyy-MM-dd")
        self.edit.setDate(d if d.isValid() and not passed else QDate.currentDate().addDays(1))
        self.edit.setVisible(False)
        row.addWidget(self.edit)
        row.addStretch()
        lay.addLayout(row)
        if not can_change:
            note = QLabel("Only the CA can change the date on an approved form.")
            note.setObjectName("hint")
            lay.addWidget(note)
        bb = QHBoxLayout()
        bb.addStretch()
        self.b_change = QPushButton("Change date")
        self.b_change.setVisible(can_change)
        self.b_go = primary("Continue")
        b_cancel = QPushButton("Cancel")
        for b in (b_cancel, self.b_change, self.b_go):
            bb.addWidget(b)
        lay.addStretch(1)
        lay.addLayout(bb)
        b_cancel.clicked.connect(self.reject)
        self.b_go.clicked.connect(self._go)
        self.b_change.clicked.connect(self._change)
        self.passed = passed

    def _change(self):
        if self.edit.isHidden():
            self.edit.setVisible(True)
            self.edit.setFocus()
            self.b_change.setVisible(False)
            self.b_go.setText("Save date and continue")
            self.adjustSize()

    def _go(self):
        if not self.edit.isHidden():
            nd = self.edit.date()
            if nd < QDate.currentDate():
                return warn(self, "The new proposed date is in the past. Pick today or a later date.")
            self.new_date = nd.toString("yyyy-MM-dd")
        elif self.passed and QMessageBox.question(
                self, "Proposed date has passed", "Continue to the UDIN with a proposed date that has passed?") \
                != QMessageBox.Yes:
            return
        self.accept()


class UdinDialog(QDialog):
    """v5: the ICAI UDIN page fields, one per line in the page's order, each with its own Copy button.
    Amounts are copied as plain digits."""

    def __init__(self, parent, rows):
        super().__init__(parent)
        self.setWindowTitle("Copy for UDIN portal")
        fit_screen(self, 760, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.setSpacing(10)
        t = QLabel("Fill the ICAI UDIN page from top to bottom. Press <b>Copy</b> on a line, then paste it in the same "
                   "field on the portal. Document type: Certificates, Form 146.")
        t.setWordWrap(True)
        lay.addWidget(t)
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(8)
        self.buttons = []
        for i, (label, shown, copied) in enumerate(rows):
            lab = QLabel(f"<b>{html.escape(label)}</b>")
            lab.setWordWrap(True)
            val = QLabel(html.escape(str(shown)) if shown != "" else "<i>(blank)</i>")
            val.setWordWrap(True)
            val.setTextInteractionFlags(Qt.TextSelectableByMouse)
            b = QPushButton("Copy")
            b.setEnabled(str(copied) != "")
            b.clicked.connect(lambda _=False, v=str(copied), btn=b: self._copy(v, btn))
            self.buttons.append((label, b, str(copied)))
            g.addWidget(lab, i, 0, Qt.AlignVCenter)
            g.addWidget(val, i, 1, Qt.AlignVCenter)
            g.addWidget(b, i, 2, Qt.AlignVCenter)
        g.setColumnStretch(1, 1)
        g.setColumnMinimumWidth(0, 220)
        box = QWidget()
        box.setLayout(g)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(box)
        lay.addWidget(sc, 1)
        self.state = QLabel("Then save the UDIN page as PDF and drop it in the UDIN box of this form.")
        self.state.setObjectName("hint")
        self.state.setWordWrap(True)
        lay.addWidget(self.state)
        bb = QHBoxLayout()
        bb.addStretch()
        close = primary("Done")
        close.clicked.connect(self.accept)
        bb.addWidget(close)
        lay.addLayout(bb)

    def _copy(self, value, btn):
        QApplication.clipboard().setText(value)
        for _, b, _v in self.buttons:
            b.setText("Copy")
        btn.setText("Copied ✓")
        self.state.setText(f"Copied: {value}")


# ============================================================ form editor
class FormEditor(QDialog):
    def __init__(self, db, fid=None, parent=None, template=None):
        super().__init__(parent)
        self.db, self.fid = db, fid
        self.form = db.form(fid) if fid else None
        self.template = template   # a filed/earlier form to copy from (new form)
        self.setWindowTitle(f"Form 146 #{fid}" if fid else "New Form 146")
        fit_screen(self, 1200, 820)
        outer = QVBoxLayout(self)

        # header: client / remittee
        top = QHBoxLayout()
        self.client = QComboBox()
        for c in db.clients():
            self.client.addItem(f"{c['name']}  ({c['pan']})", c["id"])
        self.remittee = QComboBox()
        self.btn_last = QPushButton("Fill from last filing for this remittee")
        self.btn_last.setToolTip("Copies what repeats from this remittee's last completed or filed Form 146. The "
                                 "amounts, dates, TDS, invoices and UDIN are left for you to enter.")
        top.addWidget(QLabel("Client (remitter)"))
        top.addWidget(self.client, 2)
        top.addWidget(QLabel("Remittee"))
        top.addWidget(self.remittee, 2)
        top.addWidget(self.btn_last)
        self.btn_last.setVisible(False)     # v5.3 (Russ): removed; Duplicate copies a form instead
        outer.addLayout(top)
        self.status = QLabel()
        self.status.setObjectName("statusPill")
        outer.addWidget(self.status)

        split = QSplitter()
        # left: fields
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        il = QVBoxLayout(inner)
        self.fields = {}
        sugg = self._suggestions()
        self.masters = QLabel()
        self.masters.setWordWrap(True)
        self.masters.setTextInteractionFlags(Qt.TextSelectableByMouse)
        gb = QGroupBox("Remitter and remittee (items 1 to 16, from the masters)")
        QVBoxLayout(gb).addWidget(self.masters)
        il.addWidget(gb)
        for title, items in SECTIONS:
            gb = QGroupBox(title)
            fl = QFormLayout(gb)
            for item, label, path, kind in items:
                f = Field(kind, sugg.get(path, ()))
                self.fields[path] = f
                fl.addRow(f"{item}  {label}" if item else label, f.w)
                if path == "remittance.amount_inr":      # v2: implied rate, display only
                    self.rate = QLabel()
                    self.rate.setObjectName("rateLabel")
                    self.rate.setWordWrap(True)     # must not widen the form (amounts are right-aligned)
                    fl.addRow("", self.rate)
                if path == "dtaa_relief.claimed":        # v5.1: 28 = No greys out 28a-28g (nothing is cleared)
                    self.relief_note = QLabel()
                    self.relief_note.setObjectName("hint")
                    self.relief_note.setWordWrap(True)
                    fl.addRow("", self.relief_note)
                if path == "dtaa_relief.nature":         # v5.1: 28e is free text on the portal (up to 100 characters)
                    f.w.lineEdit().setMaxLength(100)
                    f.w.lineEdit().setPlaceholderText("Type the nature as per the DTAA")
                    h = QLabel("Type the nature as per the DTAA. Earlier entries are suggested.")
                    h.setObjectName("hint")
                    h.setWordWrap(True)
                    fl.addRow("", h)
            il.addWidget(gb)
        scroll.setWidget(inner)
        split.addWidget(scroll)
        for f in self.fields.values():      # long list entries (RBI sub-codes) must not widen the form
            if isinstance(f.w, QComboBox):
                f.w.setMinimumWidth(180)
        # v2: RBI purpose group and sub-code lists as on the portal; sub-codes follow the group
        from . import rbi
        self._rbi = rbi
        pc = self.fields["remittance.purpose_code"].w
        pc.clear()
        pc.addItems([""] + rbi.groups())
        pc.currentTextChanged.connect(self._purpose_changed)
        self.fields["remittance.sub_code"].w.currentTextChanged.connect(self._sub_changed)
        self._purpose_changed(pc.currentText())
        for p in ("remittance.amount_foreign", "remittance.amount_inr"):
            self.fields[p].w.textChanged.connect(self._show_rate)
        self.fields["remittance.currency"].w.currentTextChanged.connect(self._show_rate)

        # right: checks + UDIN particulars + history
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.addWidget(QLabel("<b>Checks</b> (format and arithmetic only; no tax decisions)"))
        self.issues = QListWidget()
        self.issues.setWordWrap(True)
        rl.addWidget(self.issues, 3)
        rl.addWidget(QLabel("<b>Filing folder</b>"))
        self.folder = QLabel()
        self.folder.setWordWrap(True)
        rl.addWidget(self.folder)
        rl.addWidget(QLabel("<b>UDIN</b> (needed before upload)"))
        self.udin = QLabel()
        self.udin.setWordWrap(True)
        self.udin.setTextInteractionFlags(Qt.TextSelectableByMouse)
        rl.addWidget(self.udin)
        ub = QHBoxLayout()
        self.btn_udin_copy = QPushButton("Copy for UDIN portal...")
        self.btn_udin_copy.setToolTip("Shows each UDIN page field with its own Copy button, in the order of the ICAI UDIN page.")
        ub.addWidget(self.btn_udin_copy)
        ub.addStretch()
        rl.addLayout(ub)
        from .dropzone import DropZone
        self.udin_drop = DropZone("Drop the UDIN PDF here", "It is checked against this form, then filed in its folder.",
                                  filters="PDF (*.pdf)", multi=False)
        rl.addWidget(self.udin_drop)
        self.udin_state = QLabel()
        self.udin_state.setWordWrap(True)
        rl.addWidget(self.udin_state)
        rl.addWidget(QLabel("<b>History</b>"))
        self.hist = QListWidget()
        rl.addWidget(self.hist, 2)
        rs = QScrollArea()                    # v2: the checks panel scrolls on a short screen
        rs.setWidgetResizable(True)
        rs.setFrameShape(QScrollArea.NoFrame)
        rs.setWidget(right)
        split.addWidget(rs)
        split.setSizes([760, 440])
        outer.addWidget(split, 1)

        # buttons
        self.lock_note = QLabel()
        self.lock_note.setObjectName("lockNote")
        self.lock_note.setWordWrap(True)
        outer.addWidget(self.lock_note)
        bl = QHBoxLayout()
        self.btn_check = QPushButton("Run checks")
        self.btn_preview = QPushButton("Preview PDF")
        self.btn_json = QPushButton("Export JSON")
        self.btn_redo = QPushButton("Duplicate")
        self.btn_redo.setToolTip("Make a new form with the next number in To do: everything is copied except the "
                                 "amounts, TDS, invoices, proposed and certificate dates, UDIN and acks, which are "
                                 "left blank. This form stays as it is.")
        self.btn_delete = QPushButton("Delete form...")
        self.btn_save = QPushButton("Save draft")
        self.btn_review = QPushButton("Save and send for CA review")
        self.ca_entered = db.is_ca() and (not self.form or self._creator_is_ca())
        self.btn_approve = primary("Save as completed" if self.ca_entered else "Approve for upload")
        for b in (self.btn_check, self.btn_preview, self.btn_json, self.btn_redo, self.btn_delete):
            bl.addWidget(b)
        bl.addStretch()
        for b in (self.btn_save, self.btn_review, self.btn_approve):
            bl.addWidget(b)
        outer.addLayout(bl)

        self.client.currentIndexChanged.connect(self._client_changed)
        self.remittee.currentIndexChanged.connect(self._remittee_changed)
        self.btn_last.clicked.connect(self._fill_last)
        self.btn_check.clicked.connect(self.refresh_checks)
        self.btn_save.clicked.connect(lambda: self._save(None))
        self.btn_review.clicked.connect(self._send_review)
        self.btn_approve.clicked.connect(self._approve)
        self.btn_preview.clicked.connect(self._preview)
        self.btn_json.clicked.connect(self._export_json)
        self.btn_redo.clicked.connect(self._redo)
        self.btn_delete.clicked.connect(self._delete)
        self.btn_udin_copy.clicked.connect(self._copy_udin)
        self.udin_drop.files.connect(self._udin_pdf)
        self.btn_approve.setVisible(db.is_ca())
        self.btn_review.setVisible(not db.is_ca())     # spec 11: what the CA enters needs no separate approval

        self._locked = False
        if self.form:
            self.client.setCurrentIndex(self.client.findData(self.form["client_id"]))
            self._client_changed()
            self.remittee.setCurrentIndex(self.remittee.findData(self.form["remittee_id"]))
            self._remittee_changed()
            self._load(self.form["data"])
            locked = self._locked = not db.can_edit(fid)
            for f in self.fields.values():
                f.set_readonly(locked)
            for b in (self.btn_save, self.btn_review, self.btn_approve, self.btn_last):
                b.setEnabled(not locked)
            self.client.setEnabled(False)
            self.remittee.setEnabled(False)
            filed = self.form["status"] in ("Uploaded", "Filed")
            if filed:
                self.btn_approve.setVisible(False)
                self.btn_save.setText("Save changes")
                self.lock_note.setText(
                    "This form has been filed. You can correct it (for example after a portal rejection); every "
                    "change is logged. To file again with new dates or amounts, use Duplicate." if not locked
                    else "This form has been filed. Staff can view it or Duplicate it; only the CA can change it.")
            if self.form.get("closed_at"):           # v5.1: a closed filing is kept as it was
                self.btn_approve.setVisible(False)
                self.lock_note.setText(f"{status_label(self.form)} on {dmy(self.form['closed_at'][:10])}: "
                                       f"{self.form.get('closed_reason') or ''}. It cannot be changed. To file "
                                       "again, use Duplicate.")
            if self.form.get("redo_of"):
                src = self.db.form(self.form["redo_of"])
                kind = "Re-issue" if (src or {}).get("closed_at") or self.form.get("redo_reason") else "Duplicate"
                why = self.form.get("redo_reason") or ""
                self.lock_note.setText((self.lock_note.text() + "  " if self.lock_note.text() else "") +
                                       f"{kind} of form #{self.form['redo_of']}" + (f": {why}" if why else "."))
        else:
            if template:
                self.client.setCurrentIndex(self.client.findData(template["client_id"]))
            self._client_changed()
            if template:
                self.remittee.setCurrentIndex(self.remittee.findData(template["remittee_id"]))
            self._remittee_changed()
            if template:
                self._load(model.new_from_last(template["data"]))
                self.setWindowTitle(f"New Form 146 (template: #{template['id']})")
        self.btn_redo.setVisible(bool(self.form))            # v5.3: Duplicate works on any saved form
        self.btn_delete.setVisible(bool(self.form) and self.db.can_delete(self.fid))
        # v5.1: the checks follow the typing, after a short pause
        self._check_timer = QTimer(self)
        self._check_timer.setSingleShot(True)
        self._check_timer.setInterval(500)
        self._check_timer.timeout.connect(self.refresh_checks)
        for f in self.fields.values():
            f.on_change(self._schedule_checks)
        self.fields["dtaa_relief.claimed"].w.currentTextChanged.connect(self._relief_mode)
        self._relief_mode()
        self._show_status()
        self.refresh_checks()
        self._show_rate()
        self._show_udin_state()
        theme.polish(self, 20, 12)

    def _schedule_checks(self, *_):
        self._check_timer.start()

    def _relief_mode(self, *_):
        """v5.1: 28 = No greys out 28a-28g. Their values stay (and go in the JSON as before); a warning says so."""
        no = self.fields["dtaa_relief.claimed"].value().lower() in ("no", "n")
        for k in model.RELIEF_DETAIL:
            f = self.fields[f"dtaa_relief.{k}"]
            f.w.setEnabled(not no and not (self._locked and isinstance(f.w, QComboBox)))
        self.relief_note.setText("Relief is not claimed, so 28a to 28g are greyed out. Anything already in them is "
                                 "kept; the Checks list warns if they are filled." if no else "")
        self.relief_note.setVisible(no)

    # ---------------------------------------------------------------- v2 helpers
    def _creator_is_ca(self):
        r = self.db.con.execute("SELECT u.role FROM forms f LEFT JOIN users u ON u.id=f.created_by WHERE f.id=?",
                                (self.fid,)).fetchone()
        return bool(r and r[0] == "ca")

    def _purpose_changed(self, group):
        sc = self.fields["remittance.sub_code"].w
        cur = sc.currentText()
        sc.blockSignals(True)
        sc.clear()
        items = self._rbi.subcodes(group) if group else [f"{c} - {d}" for rows in self._rbi.SUBCODES.values()
                                                          for c, d in rows]
        sc.addItems([""] + items)
        hit = next((s for s in items if cur and s[:5].upper() == cur.strip()[:5].upper()), None)
        if hit:
            sc.setCurrentText(hit)
        elif cur:
            sc.addItem(cur)
            sc.setCurrentText(cur)
        sc.blockSignals(False)

    def _sub_changed(self, sub):
        pc = self.fields["remittance.purpose_code"].w
        if sub and not pc.currentText().strip():
            g = self._rbi.group_of(sub)
            if g:
                pc.setCurrentText(g)

    def _show_rate(self, *_):
        rate = model.implied_rate({"remittance": {"amount_foreign": self.fields["remittance.amount_foreign"].value(),
                                                  "amount_inr": self.fields["remittance.amount_inr"].value()}})
        ccy = self.fields["remittance.currency"].value() or "unit"
        self.rate.setText(f"Implied rate: Rs {rate:,.4f} per {ccy}  (19b / 19a; check for an extra 0 or swapped values)"
                          if rate else "Implied rate appears when 19a and 19b are filled.")

    def _root(self):
        from .upload_ui import filing_root
        return filing_root(self.db)

    def _folder(self, rec):
        """This form's filing folder (created if needed); recorded on the form when the CA is signed in."""
        name = (self.form or {}).get("folder") or model.folder_name(rec)
        path = os.path.join(self._root(), name)
        os.makedirs(path, exist_ok=True)
        if self.fid and self.db.is_ca() and not (self.form or {}).get("folder"):
            self.db.record_filing(self.fid, folder=name)
            self.form = self.db.form(self.fid)
        return path

    def _ensure_saved(self):
        if self.fid:
            return True
        self._save(None)
        return bool(self.fid)

    def _preview(self):
        rec = self.record()
        if not rec:
            return warn(self, "Pick a client and a remittee.")
        if not self._ensure_saved():
            return
        from . import preview
        path = preview.write_pdf(rec, self.data(), os.path.join(self._folder(rec), preview.file_name(rec)),
                                 f"Form #{self.fid}, status {self.form['status'] if self.form else 'New'}.")
        self.db.log("preview PDF", self.fid, os.path.basename(path))
        info(self, f"Preview saved in the form's folder:\n{path}")
        open_path(path)

    def _export_json(self):
        rec = self.record()
        if not rec:
            return warn(self, "Pick a client and a remittee.")
        if not self._ensure_saved():
            return
        from . import jsongen
        errs = [i for i in self.refresh_checks() if i["level"] == "error"]
        if errs and QMessageBox.question(self, "Export JSON", f"The form has {len(errs)} error(s). The portal will "
                                         "probably refuse it. Export anyway?") != QMessageBox.Yes:
            return
        folder = self._folder(rec)
        path, probs = jsongen.write(rec, os.path.join(folder, jsongen.file_name(rec["accountant"].get("portal_login"))))
        self.db.log("JSON exported", self.fid, os.path.basename(path))
        info(self, f"JSON saved:\n{path}" + ("\n\nFix before uploading:\n- " + "\n- ".join(probs) if probs else
                                            "\n\nUpload it from the portal: Form 146 > Upload Downloaded JSON File."))
        open_path(folder)

    def _redo(self):
        """v5.3 Duplicate: this form is kept as it is; the new one (next number, in To do) opens straight away."""
        new = new_146_from(self.db, self, self.fid)
        if new:
            self.open_next = new
            self.accept()

    def _delete(self):
        if delete_forms(self, self.db, [self.fid]):
            self.deleted = True
            self.accept()

    def _copy_udin(self):
        """v5: check item 22 first (when the form has waited a day for its UDIN, or the date has passed), then show
        the UDIN page fields one per line, each with its own Copy button."""
        rec = self.record()
        if not rec:
            return warn(self, "Pick a client and a remittee.")
        f = self.form or {}
        prop = rec["remittance"].get("proposed_date") or ""
        try:
            passed = bool(prop) and _date.fromisoformat(prop[:10]) < _date.today()
        except ValueError:
            passed = False
        waited = False
        if f.get("status") == "Approved" and f.get("approved_at") and not f.get("udin_checked"):
            try:
                waited = (_datetime.now() - _datetime.fromisoformat(f["approved_at"])).total_seconds() > 86400
            except ValueError:
                waited = False
        if self.fid and (waited or passed):
            dlg = ProposedDateDialog(self, prop, passed, can_change=self.db.is_ca() and f.get("status") in
                                     ("Approved", "Draft", "Ready for review"))
            if dlg.exec() != QDialog.Accepted:
                return
            if dlg.new_date and dlg.new_date != prop:
                try:
                    self.db.set_proposed_date(self.fid, dlg.new_date)
                except PermissionDenied as e:
                    return warn(self, str(e))
                self.form = self.db.form(self.fid)
                self.fields["remittance.proposed_date"].set(dlg.new_date)
                self.refresh_checks()
                rec = self.record()
        c = self.db.client(self.client.currentData())
        UdinDialog(self, model.udin_fields(rec, self.data(), c.get("name", ""))).exec()

    def _show_udin_state(self):
        f = self.form or {}
        if f.get("udin_checked"):
            self.udin_state.setText(f"<b>UDIN {f.get('udin') or ''}</b> checked on {f['udin_checked'][:16]}: "
                                    f"{os.path.basename(f.get('udin_pdf') or '')}")
        else:
            self.udin_state.setText("No UDIN PDF checked yet. The form cannot be uploaded without one.")

    def _udin_pdf(self, paths):
        from . import importers, udin
        if not paths:
            return
        rec = self.record()
        if not rec:
            return warn(self, "Pick a client and a remittee.")
        p = paths[0]
        kind = importers.detect(p)
        if kind != "UDIN":
            return warn(self, f"This is a {importers.KIND_LABELS.get(kind, 'file of an unknown kind')}, not a UDIN page. "
                        "Save the UDIN page from the ICAI portal as PDF and drop that.")
        if not self.db.is_ca():
            return warn(self, "Only the CA can attach the UDIN.")
        if not self._ensure_saved():
            return
        page = udin.read_page(p)
        issues = udin.check(page, rec, self.data())
        errs = [i for i in issues if i["level"] == "error"]
        text = "\n".join(f"{i['level'].upper()}  {i['field']}: {i['msg']}" for i in issues)
        if errs:
            return warn(self, f"The UDIN page does not match this form, so it was not attached:\n\n{text}")
        if issues and QMessageBox.question(self, "UDIN", f"Warnings:\n\n{text}\n\nAttach the UDIN page anyway?") != QMessageBox.Yes:
            return
        was = self.form["status"]
        if page["udin"] and self.fields["udin"].value().upper() != page["udin"]:
            self.fields["udin"].set(page["udin"])
            self._save(None)
            if was == "Approved":                       # filling the UDIN in is not a change to re-approve
                self.db.set_status(self.fid, "Approved", "UDIN attached")
        folder = self._folder(rec)
        dest = udin.store(p, self._root(), os.path.basename(folder), page["udin"])
        self.db.record_filing(self.fid, udin=page["udin"], udin_pdf=dest, udin_checked=now())
        self.form = self.db.form(self.fid)
        self._show_status()
        self._show_udin_state()
        self.refresh_checks()
        info(self, f"UDIN {page['udin']} matches the form and is filed in its folder.\n\nNext: upload the form from "
             "the Filing tab.")

    # ------------------------------------------------------------------
    def _suggestions(self):
        out = {}
        for f in self.db.forms():
            for _, items in SECTIONS:
                for _, _, path, kind in items:
                    if kind == "combo":
                        out.setdefault(path, set()).add(str(get(f["data"], path)))
        for r in self.db.con.execute("SELECT DISTINCT country FROM remittees"):
            out.setdefault("remittance.country", set()).add(r[0] or "")
        from . import jsongen
        for path, pf in (("remittance.currency", "form19bf8Currency"), ("remittance.country", "form19bf8RemittaceCntry"),
                         ("remittance.nature", "form19bf8RemittanceName"), ("remittance.purpose_code", "form19bf8Purposecode")):
            out.setdefault(path, set()).update(jsongen.labels(pf))
        out.setdefault("taxability_act.section", set()).add("Section 393")
        return out

    def _client_changed(self):
        cid = self.client.currentData()
        self.remittee.blockSignals(True)
        self.remittee.clear()
        if cid:
            for r in self.db.remittees(cid):
                self.remittee.addItem(f"{r['name']}  ({r['country']})", r["id"])
        self.remittee.blockSignals(False)
        if not self.form:
            self._remittee_changed()

    def _remittee_changed(self):
        cid, rid = self.client.currentData(), self.remittee.currentData()
        if not (cid and rid):
            self.masters.setText("<i>Pick a client and a remittee. Add them under Clients first.</i>")
            return
        c, r = self.db.client(cid), self.db.remittee(rid)
        self.masters.setText(
            f"<b>1</b> {c['name']} &nbsp; <b>3</b> {c['pan']} &nbsp; <b>4</b> {c['status']} &nbsp; <b>5</b> {c['residential_status']}"
            f" &nbsp; <b>6</b> {c['tan'] or '-'}<br><b>2</b> {c['address']}<br>"
            f"<b>9</b> {r['name']} &nbsp; <b>10</b> {r['pan'] or '-'} &nbsp; <b>11</b> {r['tin'] or '-'} &nbsp; <b>12</b> {r['country']}"
            f"<br><b>13</b> {r['address']}")
        if not self.form:
            last = self.db.last_form_for_remittee(rid, completed=True)
            self.btn_last.setEnabled(bool(last))
            self._load(model.defaults_for(c, r))
            if last:     # v2: nature and RBI codes usually repeat for a vendor
                ld = model.merge_defaults(last["data"])["remittance"]
                for k in ("nature", "purpose_code", "sub_code"):
                    if ld.get(k):
                        self.fields[f"remittance.{k}"].set(ld[k])
                self._purpose_changed(self.fields["remittance.purpose_code"].value())

    def _fill_last(self):
        """v5.1: copy from this remittee's last EARLIER completed or filed form (never this form, never a draft).
        Everything that repeats is copied; what changes with every remittance (amounts, dates, TDS, invoices, UDIN)
        is not touched, so anything already typed there stays. Asks before replacing other entries."""
        rid = self.remittee.currentData()
        last = self.db.last_form_for_remittee(rid, exclude=self.fid, completed=True) if rid else None
        if not last:
            return warn(self, "There is no earlier completed or filed Form 146 for this remittee to copy from.")
        per = {".".join(p) for p in model.PER_REMITTANCE}
        per |= {p for p in self.fields if any(p.startswith(x + ".") for x in per)}
        src = model.merge_defaults(last["data"])
        src["against"] = {"kind": "Invoices", "invoices": [], "other": ""}
        c, r = self.db.client(self.client.currentData()), self.db.remittee(rid)
        base = model.merge_defaults(model.defaults_for(c, r)) if c and r else model.merge_defaults({})
        replaced = []
        for path, f in self.fields.items():
            if path in per or path == "against" or path == "notes":
                continue
            cur, new = str(f.value() or ""), str(get(src, path) or "")
            if cur and cur != new and cur != str(get(base, path) or ""):
                replaced.append(path)
        if replaced:
            names = {p: (item or lab) for _, items in SECTIONS for item, lab, p, _ in items}
            if QMessageBox.question(
                    self, "Fill from last filing",
                    f"This form already has entries that the last filing (form #{last['id']}) would replace:\n\n"
                    + ", ".join(names.get(p, p) for p in replaced[:12]) + (" ..." if len(replaced) > 12 else "")
                    + "\n\nReplace them? Amounts, dates, TDS, invoices and the UDIN are not touched.") \
                    != QMessageBox.Yes:
                return
        for path, f in self.fields.items():
            if path in per or path in ("against", "notes"):
                continue
            f.set(get(src, path))
        self._purpose_changed(self.fields["remittance.purpose_code"].value())
        self.fields["remittance.sub_code"].set(get(src, "remittance.sub_code"))
        self.db.log("filled from last filing", self.fid, f"from form #{last['id']}") if self.fid else None
        self.refresh_checks()

    def _load(self, data):
        data = model.merge_defaults(data)
        kind, invs, other = model.against_of(data)          # v5: a v1-v4 single invoice shows in the list
        data["against"] = {"kind": kind, "invoices": [{"number": n, "date": d} for n, d in invs], "other": other}
        for path, f in self.fields.items():
            f.set(get(data, path))

    def data(self):
        d = model.merge_defaults(self.form["data"] if self.form else {})
        for path, f in self.fields.items():
            put(d, path, f.value())
        if "against" in self.fields:
            d["invoice"] = {"number": "", "date": ""}       # v5: the list replaces the single v1-v4 invoice
        return d

    def record(self):
        cid, rid = self.client.currentData(), self.remittee.currentData()
        if not (cid and rid):
            return None
        return model.assemble(self.db.client(cid), self.db.remittee(rid), self.data(), self.db.ca_profile())

    def refresh_checks(self):
        self.issues.clear()
        rec = self.record()
        if not rec:
            return []
        found = model.all_issues(rec, filed=bool(self.form) and self.form["status"] in ("Uploaded", "Filed"))
        if found:                    # v5.1: a count on top; errors, then warnings, then notes
            head = QListWidgetItem(model.issue_count_line(found))
            fnt = head.font()
            fnt.setBold(True)
            head.setFont(fnt)
            head.setFlags(Qt.ItemIsEnabled)
            self.issues.addItem(head)
        for it in found:
            li = QListWidgetItem(f"{it['level'].upper():5}  {it['field']}: {it['msg']}")
            li.setForeground(QColor(theme.fg(LEVEL_COLOURS.get(it["level"], "#000"))))
            self.issues.addItem(li)
        if not found:
            self.issues.addItem("No format or arithmetic problems found.")
        self.folder.setText(model.folder_name(rec))
        c = self.db.client(self.client.currentData())
        self.udin.setText("<br>".join(f"<b>{html.escape(k)}</b>: {html.escape(str(v))}" for k, v in
                                      model.udin_particulars(rec, self.data(), c.get("name", "")).items()))
        self.hist.clear()
        if self.fid:
            for h in self.db.history(self.fid):
                self.hist.addItem(f"{h['at']}  {h['user'] or ''}: {h['action']} {h['detail'] or ''}")
        return found

    def _show_status(self):
        s = status_label(self.form) if self.form else "New"
        self.status.setText(f"<b>Status:</b> {s}")
        self.status.setStyleSheet(f"background:{theme.bg(STATUS_COLOURS.get(s, '#fff'))};")

    def _save(self, status):
        cid, rid = self.client.currentData(), self.remittee.currentData()
        if not (cid and rid):
            return warn(self, "Pick a client and a remittee.")
        try:
            self.fid = self.db.save_form(cid, rid, self.data(), self.fid)
            if status:
                self.db.set_status(self.fid, status)
        except PermissionDenied as e:
            return warn(self, str(e))
        self.form = self.db.form(self.fid)
        self.setWindowTitle(f"Form 146 #{self.fid}")
        self._show_status()
        self.refresh_checks()
        if status:
            self.accept()

    def _send_review(self):
        """v5.1: staff cannot send a form with errors for CA review. It is saved, stays Draft, and the count shows."""
        found = self.refresh_checks()
        errs = [i for i in found if i["level"] == "error"]
        if errs:
            self._save(None)
            if self.fid and self.form and self.form["status"] == "Ready for review":
                self.db.set_status(self.fid, "Draft", "sent back: errors remain")
                self.form = self.db.form(self.fid)
                self._show_status()
            return warn(self, f"Saved as a draft. {len(errs)} error(s) must be cleared before it goes for CA review. "
                        "They are listed under Checks.")
        self._save("Ready for review")

    def _approve(self):
        found = self.refresh_checks()
        errs = [i for i in found if i["level"] == "error"]
        if errs:
            return warn(self, f"{len(errs)} error(s) must be cleared before "
                        f"{'it is completed' if self.ca_entered else 'approval'}.")
        if not self.ca_entered and QMessageBox.question(
                self, "Approve", "I have checked every field of this form against the documents. "
                "Approve it for upload?") != QMessageBox.Yes:
            return
        self._save(None)
        self.db.set_status(self.fid, "Approved", "entered by the CA" if self.ca_entered else "")
        self.form = self.db.form(self.fid)
        if not self.form.get("udin_checked"):
            info(self, f"Form #{self.fid} is completed.\n\nNext: get the UDIN. Press 'Copy for UDIN portal', generate "
                 "the UDIN, then drop the UDIN PDF in this form. After that, upload it from the Filing tab.")
            self._show_status()
            return
        self.accept()


# ============================================================ tabs
class FormsTab(QWidget):
    """v5.1 (Russ, 20 Dec 2026): one Forms tab for every form, in collapsible groups (this replaces the separate
    Forms and Tracker tabs of v5):
      To do                   Draft, Ready for review, Approved (not yet uploaded)
      At the portal           uploaded (in a batch, or with a 146 ack), waiting for the filed 146, the 145 and ARNs
      Done                    the UDIN page, the filed 146 and 145 and both ARNs are in the folder; billing here
      Closed – not completed  no Form 145 came; closed by the CA with a reason
      Closed – rejected       rejected on the portal; closed by the CA with a reason
    Double-click a form ALWAYS opens the form; double-click a group heading opens or folds it. Open folder is a
    button and on the right-click menu. Done and the Closed groups start folded."""
    PARTS = ["UDIN", "146 ack", "146 form", "146 ARN", "145 ack", "145 form", "145 ARN"]
    COLS = ["#", "Client", "Remittee", "Amount", "Proposed date", "Status", "Checks"] + PARTS + ["Done on", "Billing"]
    GROUPS = ("To do", "At the portal", "Done", "Closed – not completed", "Closed – rejected")
    FOLDED = ("Done", "Closed – not completed", "Closed – rejected")
    P0 = 7                                   # first column of PARTS

    def __init__(self, win):
        super().__init__()
        self.win, self.db = win, win.db
        self.folded = set(self.FOLDED)
        self.ids, self.row_group, self.group_row = [], [], {}
        lay = QVBoxLayout(self)
        self.summary = QLabel()
        self.summary.setObjectName("summary")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        # row 1: work on forms
        bar = QHBoxLayout()
        b_new, self.b_open = primary("New Form 146"), QPushButton("Open form")
        b_tpl = QPushButton("Duplicate")
        b_tpl.setToolTip("Make a copy of each selected form (any group) with the next number in To do. Everything is "
                         "copied except the amounts, TDS, invoices, proposed and certificate dates, UDIN and acks.")
        self.b_folder = QPushButton("Open folder")
        self.b_folder.setToolTip("Open the selected form's filing folder (made now if it does not exist yet).")
        b_prev = QPushButton("Preview PDFs")
        b_prev.setToolTip("Save a preview PDF of each selected form in its folder.")
        self.b_more = QPushButton("Filing actions")
        self.b_more.setToolTip("Duplicate, Close without completion, Rejected on portal, Reopen, Delete.")
        self.more_menu = QMenu(self)
        self.b_more.setMenu(self.more_menu)
        self.b_upload = QPushButton("Old run screen...")
        self.b_upload.setToolTip("v1 all-in-one run. The Filing tab now has separate upload and download.")
        self.b_upload.setVisible(False)     # v2: replaced by the Filing tab
        for b in (b_new, b_tpl, self.b_open, self.b_folder, b_prev, self.b_more, self.b_upload):
            bar.addWidget(b)
        bar.addStretch()
        lay.addLayout(bar)
        # row 2: filters and billing (two rows, so the tab fits a small screen at 175 % scaling)
        bar2 = QHBoxLayout()
        bar2.addWidget(QLabel("Show"))
        self.filter = QComboBox()
        self.filter.addItems(["All", "Draft", "Ready for review", NEEDS_UDIN, "Approved", "JSON written", "Uploaded",
                              "Filed", "Closed"])
        self.filter.setToolTip("Show only the forms with this status (in every group).")
        self.filter.currentIndexChanged.connect(self.reload)
        bar2.addWidget(self.filter)
        bar2.addSpacing(16)
        bar2.addWidget(QLabel("Done:"))
        self.bill_filter = QComboBox()
        self.bill_filter.addItems(["All", "Unbilled", "Billed"])
        self.bill_filter.currentIndexChanged.connect(self.reload)
        bar2.addWidget(self.bill_filter)
        self.b_billed, self.b_unbilled = QPushButton("Mark billed"), QPushButton("Mark unbilled")
        self.b_copy_bill = QPushButton("Copy billing particulars")
        self.b_copy_bill.setToolTip("Form 146 ARN, UDIN and the invoices, for your bill to the client.")
        for b in (self.b_billed, self.b_unbilled):
            b.setVisible(self.db.is_ca())
        for b in (self.b_billed, self.b_unbilled, self.b_copy_bill):
            bar2.addWidget(b)
        bar2.addStretch()
        b_ref = QPushButton("Refresh")
        bar2.addWidget(b_ref)
        lay.addLayout(bar2)
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.setWordWrap(False)       # one line per form; long names are cut, full text in the tooltip
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table, 1)
        lay.addStretch(0)                   # the list is only as tall as its rows, no empty block under it
        b_new.clicked.connect(self.new)
        b_tpl.clicked.connect(self.duplicate)
        self.b_open.clicked.connect(self.open)
        self.b_folder.clicked.connect(self.open_folder)
        b_prev.clicked.connect(self.previews)
        b_ref.clicked.connect(self.reload)
        self.b_billed.clicked.connect(lambda: self.mark_billed(True))
        self.b_unbilled.clicked.connect(lambda: self.mark_billed(False))
        self.b_copy_bill.clicked.connect(self.copy_billing)
        self.b_upload.clicked.connect(self.upload)
        self.table.doubleClicked.connect(self._double)
        self.table.customContextMenuRequested.connect(self._context)
        self.more_menu.aboutToShow.connect(lambda: self._fill_menu(self.more_menu))
        self.reload()

    # ---------------------------------------------------------------- grouping
    @staticmethod
    def group_of(f, is_done=None):
        return group_of(f)

    @staticmethod
    def _shown(f, st):
        lab = status_label(f)
        if st == "All":
            return True
        if st == "JSON written":
            return lab.startswith(JSON_WRITTEN)
        if st == "Closed":
            return bool(f.get("closed_kind"))
        return lab == st and not f.get("closed_kind")

    def reload(self):
        from . import pipeline
        from .upload_ui import filing_root
        root, ca = filing_root(self.db), self.db.ca_profile()
        keep = set(self.selected_ids()) if self.ids else set()
        st = self.filter.currentText()
        groups = {g: [] for g in self.GROUPS}
        for f in self.db.forms():
            parts = model.done_parts(f, pipeline.checks(root, f))
            is_done = all(parts.values()) and not f.get("closed_kind")
            if is_done and not f.get("done_at") and self.db.is_ca():
                self.db.record_filing(f["id"], done_at=now())
                f["done_at"] = now()
            if is_done and f["status"] != "Filed" and self.db.is_ca():   # v5.3: everything is in: the form is Filed
                self.db.set_status(f["id"], "Filed", "filing complete")
                f["status"] = "Filed"
            if not self._shown(f, st):
                continue
            g = group_of(f)
            groups[g].append((f, parts, g == "Done"))
        for g in ("To do", "At the portal"):
            groups[g].sort(key=lambda x: x[0]["id"])
        groups["Done"].sort(key=lambda x: x[0].get("done_at") or "", reverse=True)
        for g in self.GROUPS[3:]:
            groups[g].sort(key=lambda x: x[0].get("closed_at") or "", reverse=True)
        total_done = len(groups["Done"])
        flt = self.bill_filter.currentText()
        if flt != "All":
            groups["Done"] = [x for x in groups["Done"] if bool(x[0].get("billed_at")) == (flt == "Billed")]
        self.groups = groups
        rows = []
        for g in self.GROUPS:
            rows.append(g)
            rows += [(g, x) for x in groups[g]]
        t = self.table
        t.setUpdatesEnabled(False)
        t.clearSpans()
        t.clearSelection()
        t.setRowCount(len(rows))
        self.ids, self.row_group, self.group_row = [], [], {}
        muted = QColor(theme.current()["muted"])
        bold = QFont()
        bold.setBold(True)
        for i, row in enumerate(rows):
            if isinstance(row, str):
                n = len(groups[row])
                arrow = "▸" if row in self.folded else "▾"
                label = f"{arrow}  {row} ({n})" + (f"  ·  showing {flt.lower()} of {total_done}"
                                                   if row == "Done" and flt != "All" else "")
                if not n:
                    label += "  ·  nothing here"
                elif row in self.folded:
                    label += "  ·  double-click to show"
                it = QTableWidgetItem(label)
                it.setFlags(Qt.ItemIsEnabled)
                it.setFont(bold)
                it.setBackground(QColor(theme.current()["surface2"]))
                it.setToolTip("Double-click to show or hide this group.")
                t.setItem(i, 0, it)
                t.setSpan(i, 0, 1, len(self.COLS))
                t.setRowHidden(i, False)
                self.ids.append(None)
                self.row_group.append(row)
                self.group_row[row] = i
                continue
            g, (f, parts, is_done) = row
            self.ids.append(f["id"])
            self.row_group.append(g)
            rec = model.assemble(self.db.client(f["client_id"]), self.db.remittee(f["remittee_id"]), f["data"], ca)
            iss = model.all_issues(rec, filed=f["status"] in ("Uploaded", "Filed"))
            e = sum(1 for x in iss if x["level"] == "error")
            w = sum(1 for x in iss if x["level"] == "warn")
            r = f["data"]["remittance"]
            try:
                amt = f"{r.get('currency', '')} {float(r.get('amount_foreign') or 0):,.2f}"
            except ValueError:
                amt = str(r.get("amount_foreign", ""))
            pdt = QDate.fromString(r.get("proposed_date", ""), "yyyy-MM-dd")
            bill = ("Billed " + dmy(f["billed_at"][:10]) if f.get("billed_at") else "Unbilled") if is_done else ""
            closed = bool(f.get("closed_kind"))
            vals = [f["id"], f["client_name"], f["remittee_name"], amt,
                    pdt.toString("dd MMM yyyy") if pdt.isValid() else "", status_label(f),
                    f"{e} errors, {w} warnings" if (e or w) else "OK"]
            vals += [((f.get("ack_no") or "✓") if p == "146 ack" else "✓") if parts[p] else "" for p in self.PARTS]
            vals += [dmy((f.get("closed_at") if closed else f.get("done_at") or "")[:10]) if (closed or is_done)
                     else "", bill]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                if j == 0:
                    it.setData(Qt.UserRole, f["id"])
                if j == 3:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if self.P0 <= j < self.P0 + len(self.PARTS):
                    it.setTextAlignment(Qt.AlignCenter)
                    it.setBackground(QColor(theme.bg("#dcfce7" if v else "#f3f4f6")))
                if j == 5:
                    it.setBackground(QColor(theme.bg(status_colour(str(v)))))
                if j == 6 and e and not (is_done or closed):
                    it.setForeground(QColor(theme.fg(LEVEL_COLOURS["error"])))
                elif j == len(vals) - 1 and v:
                    it.setForeground(QColor(theme.fg("#15803d" if v.startswith("Billed") else "#b45309")))
                elif is_done or closed:
                    it.setForeground(muted)
                if closed and j == 5:
                    it.setToolTip(f.get("closed_reason") or "")
                elif j in (1, 2):
                    it.setToolTip(str(v))
                t.setItem(i, j, it)
            t.setRowHidden(i, g in self.folded)
        t.resizeColumnsToContents()          # the group headings span the row, so column 0 is sized by hand
        fm = t.fontMetrics()
        t.setColumnWidth(0, fm.horizontalAdvance("99999") + 18)
        for j in (1, 2):
            t.setColumnWidth(j, min(t.columnWidth(j), fm.horizontalAdvance("M") * 16 + 16))
        t.resizeRowsToContents()
        sm = t.selectionModel()
        for i, fid in enumerate(self.ids):         # keep the selection across a reload
            if fid in keep and not t.isRowHidden(i):
                sm.select(t.model().index(i, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        t.setUpdatesEnabled(True)
        self._fit()
        unb = sum(1 for f, _, _ in groups["Done"] if not f.get("billed_at")) if flt == "All" else None
        closed_n = len(groups["Closed – not completed"]) + len(groups["Closed – rejected"])
        self.summary.setText(
            f"<b>{len(groups['To do'])}</b> to do &nbsp;|&nbsp; <b>{len(groups['At the portal'])}</b> at the portal "
            f"&nbsp;|&nbsp; <b>{total_done}</b> done" + (f" (<b>{unb}</b> unbilled)" if unb else "")
            + (f" &nbsp;|&nbsp; <b>{closed_n}</b> closed" if closed_n else "")
            + ". Double-click a form to open it; double-click a group heading to show or hide it. A form is Filed "
              "and done once its UDIN page, the filed 146 and 145 and both ARNs are in its folder.")

    def _fit(self):
        """The list is only as tall as its visible rows (it still scrolls when they do not fit)."""
        t = self.table
        vis = sum(t.rowHeight(i) for i in range(t.rowCount()) if not t.isRowHidden(i))
        t.setMaximumHeight(t.horizontalHeader().height() + vis + 2 * t.frameWidth()
                           + (t.horizontalScrollBar().sizeHint().height() if t.rowCount() else 0) + 2)

    def toggle_group(self, g, show=None):
        show = (g in self.folded) if show is None else show
        (self.folded.discard if show else self.folded.add)(g)
        self.reload()

    # ---------------------------------------------------------------- selection
    def selected_ids(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return [self.ids[r] for r in rows if 0 <= r < len(self.ids) and self.ids[r] and not self.table.isRowHidden(r)]

    def _sel(self):
        ids = self.selected_ids()
        if ids:
            r = self.table.currentRow()
            cur = self.ids[r] if 0 <= r < len(self.ids) else None
            return cur if cur in ids else ids[0]
        return None

    def _double(self, index):
        r = index.row()
        if 0 <= r < len(self.ids) and self.ids[r] is None:
            return self.toggle_group(self.row_group[r])
        if 0 <= r < len(self.ids):
            self.table.selectRow(r)
            self.open()

    def _fill_menu(self, m, fid=None):
        m.clear()
        fid = fid or self._sel()
        f = self.db.form(fid) if fid else None
        ca = self.db.is_ca()
        uploaded = bool(f and (f.get("batch_id") or f.get("ack_no") or f["status"] in ("Uploaded", "Filed")))
        closed = bool(f and f.get("closed_at"))
        acts = [("Open form", self.open, bool(f)), ("Open folder", self.open_folder, bool(f)),
                ("Preview PDF", self.previews, bool(f)), None,
                ("Duplicate", self.duplicate, bool(f)), None,
                ("Close without completion...", lambda: self.close_selected("not completed"),
                 ca and bool(f) and not closed and uploaded),
                ("Rejected on portal...", lambda: self.close_selected("rejected"), ca and bool(f) and not closed
                 and uploaded),
                ("Reopen (undo close)...", self.reopen, ca and closed), None,
                ("Mark billed", lambda: self.mark_billed(True), ca and bool(f)),
                ("Mark unbilled", lambda: self.mark_billed(False), ca and bool(f)),
                ("Copy billing particulars", self.copy_billing, bool(f)), None,
                ("Delete form...", self.delete, bool(f) and all(self.db.can_delete(i) for i in
                                                                  (self.selected_ids() or [fid])))]
        for a in acts:
            if a is None:
                m.addSeparator()
                continue
            act = m.addAction(a[0])
            act.setEnabled(bool(a[2]))
            act.triggered.connect(lambda _=False, fn=a[1]: fn())
        return m

    def _context(self, pos):
        r = self.table.rowAt(pos.y())
        if r < 0 or r >= len(self.ids):
            return
        if self.ids[r] is None:
            m = QMenu(self)
            g = self.row_group[r]
            m.addAction("Hide this group" if g not in self.folded else "Show this group").triggered.connect(
                lambda: self.toggle_group(g))
            m.exec(self.table.viewport().mapToGlobal(pos))
            return
        if self.ids[r] not in self.selected_ids():
            self.table.selectRow(r)
        self._fill_menu(QMenu(self), self.ids[r]).exec(self.table.viewport().mapToGlobal(pos))

    # ---------------------------------------------------------------- actions
    def new(self):
        if not self.db.clients():
            return warn(self, "Add a client and its remittee under Clients first, or drop an earlier filing on "
                        "the Import tab.")
        open_editor(self.db, self)
        self.reload()

    def open(self, *_):
        fid = self._sel()
        if not fid:
            return info(self, "Select a form first.")
        open_editor(self.db, self, fid)
        self.reload()

    open_form = open

    def template(self):
        fid = self._sel()
        if not fid:
            return warn(self, "Select the form to copy from.")
        open_editor(self.db, self, None, template=self.db.form(fid))
        self.reload()

    def open_folder(self, *_):
        from . import pipeline
        from .upload_ui import filing_root
        fid, root = self._sel(), filing_root(self.db)
        f = self.db.form(fid) if fid else None
        if not f:
            return info(self, "Select a form first.")
        path = pipeline.folder_path(root, f)
        if not path:                        # v2: a pending form opens its own folder, made now if need be
            rec = model.assemble(self.db.client(f["client_id"]), self.db.remittee(f["remittee_id"]), f["data"],
                                 self.db.ca_profile())
            name = model.folder_name(rec)
            path = os.path.join(root, name)
            if self.db.is_ca():
                self.db.record_filing(fid, folder=name)
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as e:
            return warn(self, f"Could not make the folder:\n{path}\n\n{e}")
        open_path(path)

    def previews(self):
        """v2 spec 10: preview PDFs for one or many forms, each saved in its own folder."""
        from . import preview
        from .upload_ui import filing_root
        ids = self.selected_ids()
        if not ids:
            return warn(self, "Select one or more forms (Ctrl or Shift + click).")
        root, ca, done = filing_root(self.db), self.db.ca_profile(), []
        for fid in ids:
            f = self.db.form(fid)
            rec = model.assemble(self.db.client(f["client_id"]), self.db.remittee(f["remittee_id"]), f["data"], ca)
            name = f.get("folder") or model.folder_name(rec)
            if not f.get("folder") and self.db.is_ca():
                self.db.record_filing(fid, folder=name)
            path = preview.write_pdf(rec, f["data"], os.path.join(root, name, preview.file_name(rec)),
                                     f"Form #{fid}, status {f['status']}.")
            self.db.log("preview PDF", fid, os.path.basename(path))
            done.append(path)
        info(self, f"{len(done)} preview PDF(s) saved, each in its form's folder:\n\n" + "\n".join(done))
        if len(done) == 1:
            open_path(done[0])

    def duplicate(self):
        """v5.3 (Russ): Duplicate each selected form, in any group. Each copy is saved at once as a Draft with the
        next number, at the end of To do, and is selected there; the selected forms stay as they are."""
        ids = self.selected_ids()
        if not ids:
            return info(self, "Select the form to duplicate first.")
        if len(ids) > 1 and QMessageBox.question(
                self, "Duplicate", f"Make a copy of each of these {len(ids)} forms?\n\n"
                + "\n".join(_form_line(self.db, self.db.form(i)) for i in ids)) != QMessageBox.Yes:
            return
        news = [n for n in (new_146_from(self.db, self, i) for i in ids) if n]
        self.folded.discard("To do")
        self.reload()
        self.table.clearSelection()
        sm = self.table.selectionModel()
        for n in news:
            if n in self.ids:
                r = self.ids.index(n)
                sm.select(self.table.model().index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
                self.table.scrollToItem(self.table.item(r, 0))
        return news

    new_146 = duplicate

    def close_selected(self, kind):
        ids = self.selected_ids()
        if not ids:
            return info(self, "Select a form first.")
        new = close_forms(self.db, self, ids, kind)
        if new:
            open_editor(self.db, self, new)
        self.reload()

    def reopen(self):
        fid = self._sel()
        f = self.db.form(fid) if fid else None
        if not f or not f.get("closed_at"):
            return info(self, "Select a closed form first.")
        if QMessageBox.question(self, "Reopen", f"Reopen form #{fid} ({status_label(f)})? Use this only if it was "
                                "closed by mistake.") == QMessageBox.Yes:
            self.db.reopen_form(fid)
            self.reload()

    def delete(self):
        ids = self.selected_ids()
        if ids and delete_forms(self, self.db, ids):
            self.reload()

    def _done_selected(self):
        done = {f["id"] for f, _, _ in self.groups.get("Done", [])}
        return [self.db.form(i) for i in self.selected_ids() if i in done]

    def mark_billed(self, billed):
        forms = self._done_selected()
        if not forms:
            return info(self, "Select one or more forms in the Done group first.")
        for f in forms:
            self.db.set_billed(f["id"], billed)
        self.reload()

    def copy_billing(self):
        forms = self._done_selected()
        if not forms:
            return info(self, "Select one or more forms in the Done group first.")
        text = "\n".join(model.billing_text(f) for f in forms)
        QApplication.clipboard().setText(text)
        info(self, "Billing particulars copied:\n\n" + text)

    def upload(self):
        from . import pipeline
        root = self.db.ca_profile().get("download_root") or os.path.join(os.path.expanduser("~"), "Documents", "Form 146 filings")
        approved = [f for f in self.db.forms() if pipeline.needs(root, f)]
        if not approved:
            return warn(self, "Nothing to run. Approve forms first.")
        try:
            from .upload_ui import UploadDialog
        except ImportError:
            return warn(self, "The upload module is not installed in this build.")
        UploadDialog(self.db, approved, self).exec()
        self.reload()


class ClientsTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.db = win.db
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search name, PAN or code")
        self.search.textChanged.connect(self.reload)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self.show_client)
        bl = QHBoxLayout()
        b_add, b_edit = primary("Add client"), QPushButton("Edit client")
        self.b_cdel = QPushButton("Delete client...")
        self.b_cdel.setToolTip("CA only. Refused while the client has any forms.")
        self.b_cdel.setVisible(self.db.is_ca())
        bl.addWidget(b_add)
        bl.addWidget(b_edit)
        bl.addWidget(self.b_cdel)
        left.addWidget(self.search)
        left.addWidget(self.list)
        left.addLayout(bl)
        lay.addLayout(left, 1)

        right = QVBoxLayout()
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setAlignment(Qt.AlignTop)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        ds = QScrollArea()                    # v2: long client details scroll on a short screen
        ds.setWidgetResizable(True)
        ds.setFrameShape(QScrollArea.NoFrame)
        ds.setWidget(self.detail)
        right.addWidget(ds, 1)
        right.addWidget(QLabel("<b>Remittees of this client</b>"))
        self.rem = QTableWidget(0, 5)
        self.rem.setHorizontalHeaderLabels(["Name", "Country", "TIN", "TRC no.", "TRC valid to"])
        self.rem.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.rem.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.rem.verticalHeader().setVisible(False)
        self.rem.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        right.addWidget(self.rem, 1)
        rb = QHBoxLayout()
        b_radd, b_redit = QPushButton("Add remittee"), QPushButton("Edit remittee")
        self.b_rdel = QPushButton("Delete remittee...")
        self.b_rdel.setToolTip("CA only. Refused while the remittee has any forms.")
        self.b_rdel.setVisible(self.db.is_ca())
        rb.addWidget(b_radd)
        rb.addWidget(b_redit)
        rb.addWidget(self.b_rdel)
        rb.addStretch()
        right.addLayout(rb)
        lay.addLayout(right, 2)

        b_add.clicked.connect(lambda: self.edit_client(None))
        b_edit.clicked.connect(lambda: self.edit_client(self.cid()))
        b_radd.clicked.connect(lambda: self.edit_remittee(None))
        b_redit.clicked.connect(self._edit_sel_remittee)
        self.rem.doubleClicked.connect(self._edit_sel_remittee)
        self.b_cdel.clicked.connect(self.delete_client)
        self.b_rdel.clicked.connect(self.delete_remittee)
        self.reload()

    def _forms_of(self, col, key):
        return [f for f in self.db.forms() if f[col] == key]

    def delete_client(self):
        """v5.1: CA only. Confirm with the name and PAN; refused (saying which) while any form exists."""
        cid = self.cid()
        c = self.db.client(cid) if cid else None
        if not c:
            return info(self, "Select a client first.")
        forms = self._forms_of("client_id", cid)
        if forms:
            return warn(self, f"{c['name']} ({c['pan']}) has {len(forms)} form(s), so it cannot be deleted:\n\n"
                        + "\n".join(_form_line(self.db, f) for f in forms[:15]) + ("\n..." if len(forms) > 15 else "")
                        + "\n\nDelete those forms first (CA only), or keep the client.")
        rems = self.db.remittees(cid)
        if QMessageBox.question(self, "Delete client", f"Delete this client?\n\n{c['name']}\nPAN {c['pan']}"
                                + (f"\n\nIts {len(rems)} remittee(s) are deleted with it." if rems else "")
                                + "\n\nThis cannot be undone. It is kept in the log.") != QMessageBox.Yes:
            return
        try:
            self.db.delete_client(cid)
            self.db.log("client deleted (details)", detail=f"{c['name']} ({c['pan']}), {len(rems)} remittee(s)")
        except PermissionDenied as e:
            return warn(self, str(e))
        self.reload()
        self.show_client()

    def delete_remittee(self):
        row = self.rem.currentRow()
        if row < 0:
            return info(self, "Select a remittee first.")
        rid = self.rem.item(row, 0).data(Qt.UserRole)
        r = self.db.remittee(rid)
        c = self.db.client(self.cid()) or {}
        forms = self._forms_of("remittee_id", rid)
        if forms:
            return warn(self, f"{r['name']} has {len(forms)} form(s), so it cannot be deleted:\n\n"
                        + "\n".join(_form_line(self.db, f) for f in forms[:15]) + ("\n..." if len(forms) > 15 else "")
                        + "\n\nDelete those forms first (CA only), or keep the remittee.")
        if QMessageBox.question(self, "Delete remittee", f"Delete this remittee of {c.get('name', '')} "
                                f"(PAN {c.get('pan', '')})?\n\n{r['name']}\n{r.get('country') or ''}"
                                f"{'  TIN ' + r['tin'] if r.get('tin') else ''}\n\nThis cannot be undone. It is kept "
                                "in the log.") != QMessageBox.Yes:
            return
        try:
            self.db.delete_remittee(rid)
            self.db.log("remittee deleted (details)", detail=f"{r['name']} of {c.get('name', '')} ({c.get('pan', '')})")
        except PermissionDenied as e:
            return warn(self, str(e))
        self.show_client()

    def cid(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def reload(self):
        keep = self.cid()
        self.list.clear()
        for c in self.db.clients(self.search.text()):
            it = QListWidgetItem(f"{c['name']}\n{c['pan']}   {c['code'] or ''}")
            it.setData(Qt.UserRole, c["id"])
            self.list.addItem(it)
            if c["id"] == keep:
                self.list.setCurrentItem(it)
        if self.list.count() and not self.list.currentItem():
            self.list.setCurrentRow(0)

    def show_client(self, *_):
        cid = self.cid()
        self.rem.setRowCount(0)
        if not cid:
            self.detail.setText("")
            return
        c = self.db.client(cid)
        self.detail.setText("<table>" + "".join(
            f"<tr><td style='color:{theme.current()['muted']};padding:3px 16px 3px 0'>{lab}</td>"
            f"<td style='padding:3px 0'>{c.get(k) or '-'}</td></tr>"
            for k, lab in CLIENT_FORM) + "</table>")
        rows = self.db.remittees(cid)
        self.rem.setRowCount(len(rows))
        today = QDate.currentDate().toString("yyyy-MM-dd")
        for i, r in enumerate(rows):
            for j, k in enumerate(["name", "country", "tin", "trc_no", "trc_to"]):
                it = QTableWidgetItem(dmy(r[k]) if k == "trc_to" else (r[k] or ""))
                it.setData(Qt.UserRole, r["id"])
                if k == "trc_to" and r[k] and r[k] < today:
                    it.setForeground(QColor(theme.fg(LEVEL_COLOURS["warn"])))
                    it.setToolTip("TRC expired")
                self.rem.setItem(i, j, it)

    def edit_client(self, cid):
        d = RecordDialog("Client" if cid else "New client", CLIENT_FORM, self.db.client(cid) if cid else None, self)
        if d.exec():
            v = d.values()
            if not v["name"] or not v["pan"]:
                return warn(self, "Name and PAN are required.")
            try:
                self.db.save_client(v, cid)
            except Exception as e:  # noqa: BLE001 - show any DB error (e.g. duplicate PAN)
                return warn(self, str(e))
            self.reload()

    def _edit_sel_remittee(self):
        row = self.rem.currentRow()
        if row >= 0:
            self.edit_remittee(self.rem.item(row, 0).data(Qt.UserRole))

    def edit_remittee(self, rid):
        cid = self.cid()
        if not cid:
            return warn(self, "Pick a client first.")
        d = RemitteeDialog("Remittee" if rid else "New remittee", self.db.remittee(rid) if rid else None, self)
        if d.exec():
            v = d.values()
            if not v["name"]:
                return warn(self, "Name is required.")
            try:
                rid = self.db.save_remittee(cid, v, rid)
                files = {}
                for key, src in d.picked.items():     # TRC / Form 41 copied into the data folder
                    import shutil
                    c = self.db.client(cid)
                    dest_dir = os.path.join(data_dir(), "Remittee documents", model._clean(c["pan"], 12),
                                            model._clean(v["name"], 60))
                    os.makedirs(dest_dir, exist_ok=True)
                    label = "TRC" if key == "trc_file" else "Form 41"
                    dest = os.path.join(dest_dir, f"{label} - {model._clean(v['name'], 60)}{os.path.splitext(src)[1]}")
                    shutil.copy2(src, dest)
                    files[key] = dest
                if files:
                    self.db.save_remittee(cid, files, rid)
            except Exception as e:  # noqa: BLE001
                return warn(self, str(e))
            self.show_client()


class SettingsTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.db = win.db
        # v2: scroll instead of squashing the boxes on a short laptop screen
        outer = QVBoxLayout(self)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget()
        sc.setWidget(inner)
        outer.addWidget(sc)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 12, 0)
        gb = QGroupBox("Accountant (verification block and e-filing login)")
        fl = QFormLayout(gb)
        self.w = {}
        prof = self.db.ca_profile()
        for k, lab in CA_FORM:
            e = QLineEdit(prof.get(k, ""))
            self.w[k] = e
            if k == "download_root":
                row = QHBoxLayout()
                row.addWidget(e, 1)
                bb = QPushButton("Browse...")
                bb.clicked.connect(lambda _=False, e=e: self._browse_root(e))
                row.addWidget(bb)
                fl.addRow(lab, row)
            else:
                fl.addRow(lab, e)
        lay.addWidget(gb)
        # v2: the CA address as the portal's boxes, with the PIN-list codes the portal checks
        gba = QGroupBox("Accountant address, as the portal's boxes (section 7)")
        fa = QFormLayout(gba)
        for k, lab in CA_ADDRESS_FORM:
            e = QLineEdit(prof.get(k, ""))
            self.w[k] = e
            if k == "pin":
                row = QHBoxLayout()
                row.addWidget(e, 1)
                bl = QPushButton("Look up PIN")
                bl.clicked.connect(self.lookup_pin)
                row.addWidget(bl)
                fa.addRow(lab, row)
            else:
                fa.addRow(lab, e)
        b = primary("Save")
        b.clicked.connect(self.save)
        fa.addRow("", b)
        lay.addWidget(gba)
        gb2 = QGroupBox("App users")
        ul = QVBoxLayout(gb2)
        self.users = QListWidget()
        ul.addWidget(self.users)
        b2 = QPushButton("Add staff user")
        b2.clicked.connect(self.add_user)
        ul.addWidget(b2)
        lay.addWidget(gb2)
        gb3 = QGroupBox("Data folder")
        dl = QHBoxLayout(gb3)
        self.dfolder = QLabel(data_dir())
        self.dfolder.setTextInteractionFlags(Qt.TextSelectableByMouse)
        b3 = QPushButton("Change...")
        b3.clicked.connect(self.change_data_dir)
        b4 = QPushButton("Open")
        b4.clicked.connect(lambda: open_path(data_dir()))
        dl.addWidget(self.dfolder, 1)
        dl.addWidget(b4)
        dl.addWidget(b3)
        lay.addWidget(gb3)
        lay.addStretch()
        self.reload()

    def _browse_root(self, e):
        p = QFileDialog.getExistingDirectory(self, "Filing folders location", e.text())
        if p:
            e.setText(os.path.normpath(p))

    def change_data_dir(self):
        d = DataFolderDialog(data_dir(), self)
        if d.exec() == QDialog.Accepted:
            os.makedirs(d.chosen(), exist_ok=True)
            theme.settings().setValue("data_dir", d.chosen())
            self.dfolder.setText(d.chosen())
            info(self, "Saved. The app uses the new data folder the next time it starts. Copy form146.db there "
                 "first if you want to keep the current data.")

    def reload(self):
        self.users.clear()
        for u in self.db.users():
            self.users.addItem(f"{u['name']}  ({'CA' if u['role'] == 'ca' else 'Staff'})")

    def lookup_pin(self):
        path = pinmaster.find([data_dir()])
        if not path:
            info(self, f"The PIN list ({pinmaster.FILE}) is not next to the app or in the data folder. Type the "
                 "post office, locality, district and state codes instead.")
            return
        hits = pinmaster.lookup(self.w["pin"].text(), path)
        if not hits:
            info(self, "That PIN is not in the e-filing PIN list.")
            return
        hit = hits[0]
        if len(hits) > 1:
            names = [f"{h['post_office']} / {h['locality']}" for h in hits]
            pick, ok = QInputDialog.getItem(self, "Look up PIN", "Post office / locality", names, 0, False)
            if not ok:
                return
            hit = hits[names.index(pick)]
        for k, v in hit.items():
            self.w[k].setText(v)

    def save(self):
        self.db.save_ca_profile({k: e.text() for k, e in self.w.items()})
        QMessageBox.information(self, "Saved", "Accountant details saved.")

    def add_user(self):
        name, ok = QInputDialog.getText(self, "Staff user", "Name")
        if not ok or not name.strip():
            return
        pin, ok = QInputDialog.getText(self, "Staff user", "PIN (4+ characters)", QLineEdit.Password)
        if not ok:
            return
        try:
            self.db.add_user(name, "staff", pin)
        except (ValueError, PermissionDenied) as e:
            return warn(self, str(e))
        self.reload()


def delete_forms(parent, db, ids):
    """v2: CA only. Confirm, ask a reason (kept in the audit log), and confirm again for an uploaded/filed form.
    The form's folder and files are left on disk."""
    forms = [f for f in (db.form(i) for i in ids) if f]
    if not forms:
        return False
    refused = [f["id"] for f in forms if not db.can_delete(f["id"])]
    if refused:
        warn(parent, "Only the CA can delete " + ", ".join(f"#{i}" for i in refused) + ". Staff can delete only a "
             "form they made that was never approved.")
        return False
    names = {f["id"]: _form_line(db, f) for f in forms}
    if all(db.not_uploaded(f) for f in forms):     # v5.3 (Russ): one confirmation, no reason
        if QMessageBox.question(parent, "Delete form", "Delete these form(s)? This cannot be undone.\n\n"
                                + "\n".join(names.values()) + "\n\nNot yet uploaded. Their folders and files, if any, "
                                "stay on disk.") != QMessageBox.Yes:
            return False
        for f in forms:
            db.delete_form(f["id"], "not yet uploaded")
        return True
    if QMessageBox.question(parent, "Delete form", "Delete these form(s)? This cannot be undone.\n\n"
                            + "\n".join(names.values()) + "\n\nTheir folders and files stay on disk.") != QMessageBox.Yes:
        return False
    reason, ok = QInputDialog.getText(parent, "Delete form", "Reason for deleting (kept in the log):")
    if not ok or not reason.strip():
        warn(parent, "Nothing deleted: a reason is needed.")
        return False
    filed = [names[f["id"]] for f in forms if f["status"] in ("Uploaded", "Filed")]
    if filed and QMessageBox.warning(parent, "Delete filed form",
                                     "These were uploaded or filed on the portal:\n\n" + "\n".join(filed)
                                     + "\n\nDeleting removes them from the app only. Delete them anyway?",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return False
    for f in forms:
        try:
            db.delete_form(f["id"], reason.strip())
        except PermissionDenied as e:
            warn(parent, f"#{f['id']}: {e}")
    return True


def _form_line(db, f):
    return (f"#{f['id']} {(db.client(f['client_id']) or {}).get('name', '')} - "
            f"{(db.remittee(f['remittee_id']) or {}).get('name', '')} ({status_label(f)})")


def new_146_from(db, parent, fid, reason=None):
    """v5.1 "New 146 from this": a new Draft for the same transaction, linked to the old form. Returns the new id."""
    f = db.form(fid)
    if not f:
        return None
    try:
        return db.redo_form(fid, reason)     # v5.3 Duplicate: no question, no message; the new row shows in To do
    except (ValueError, PermissionDenied) as e:
        warn(parent, str(e))
        return None


def close_forms(db, parent, ids, kind):
    """v5.1: CA only. kind "not completed" (no Form 145 came) or "rejected" (rejected on the portal). Asks a reason,
    closes each form (kept with its folder), then offers New 146 from this. Returns the id of a new form to open,
    or None."""
    title = "Close without completion" if kind == "not completed" else "Rejected on portal"
    if not db.is_ca():
        warn(parent, f"Only the CA can use {title}.")
        return None
    forms = [f for f in (db.form(i) for i in ids) if f and not f.get("closed_at")]
    if not forms:
        warn(parent, "Select a form that is not closed yet.")
        return None
    if kind == "rejected":
        bad = [f for f in forms if not (f.get("batch_id") or f.get("ack_no") or f["status"] in ("Uploaded", "Filed"))]
        if bad:
            warn(parent, "Only a form that was uploaded can be marked rejected on the portal:\n\n"
                 + "\n".join(_form_line(db, f) for f in bad))
            return None
        if len(forms) == 1 and forms[0].get("batch_id"):       # a rejected ZIP: tick the forms that were rejected
            mates = [db.form(x) for x in db.batch_form_ids(forms[0]["batch_id"])]
            mates = [m for m in mates if m and not m.get("closed_at")]
            if len(mates) > 1:
                d = TickDialog(parent, title, f"Form #{forms[0]['id']} went up in batch {forms[0]['batch_id']}. Tick "
                               "every form the portal rejected:", [(m["id"], _form_line(db, m)) for m in mates],
                               {forms[0]["id"]})
                if d.exec() != QDialog.Accepted or not d.ticked():
                    return None
                forms = [m for m in mates if m["id"] in d.ticked()]
    what = ("No Form 145 came for these, so the filing is closed without completion. The forms, their folders and "
            "files are kept, shown under 'Closed – not completed'.") if kind == "not completed" else (
            "The portal rejected these. Their UDINs are spent, so each needs a new Form 146 and a new UDIN. The forms, "
            "their folders and files are kept, shown under 'Closed – rejected'.")
    if QMessageBox.question(parent, title, what + "\n\n" + "\n".join(_form_line(db, f) for f in forms)
                            + "\n\nClose them?") != QMessageBox.Yes:
        return None
    reason, ok = QInputDialog.getText(parent, title, "Reason (kept in the log):")
    if not ok or not reason.strip():
        warn(parent, "Nothing was closed: a reason is needed.")
        return None
    for f in forms:
        try:
            db.close_form(f["id"], kind, reason)
        except (ValueError, PermissionDenied) as e:
            warn(parent, f"#{f['id']}: {e}")
    closed = [f["id"] for f in forms]
    if QMessageBox.question(parent, title, f"Closed: {', '.join('#' + str(i) for i in closed)}.\n\nDuplicate "
                            f"{'it' if len(closed) == 1 else 'each of them'} now (a new form with the next number in "
                            "To do)?") != QMessageBox.Yes:
        return None
    news = [n for n in (new_146_from(db, parent, i, reason) for i in closed) if n]
    return news[0] if len(news) == 1 else None


class TickDialog(QDialog):
    """v5.1: tick some of a list (for example the forms of a rejected batch ZIP)."""

    def __init__(self, parent, title, text, items, ticked=()):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        t = QLabel(text)
        t.setWordWrap(True)
        lay.addWidget(t)
        self.boxes = []
        for key, label in items:
            cb = QCheckBox(label)
            cb.setChecked(key in ticked)
            self.boxes.append((key, cb))
            lay.addWidget(cb)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        theme.polish(self, 22, 10)

    def ticked(self):
        return {k for k, cb in self.boxes if cb.isChecked()}


class MainWindow(QMainWindow):
    def __init__(self, db):
        super().__init__()
        self.db = db
        u = db.user
        role = 'CA' if u['role'] == 'ca' else 'Staff'
        self.setWindowTitle(f"Form 146 Desk v{__version__}  -  {theme.FIRM}  -  {u['name']} ({role})")
        fit_screen(self, 1360, 820)
        geo = theme.settings().value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        header = QWidget()
        header.setObjectName("header")
        header.setAttribute(Qt.WA_StyledBackground, True)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(26, 14, 20, 14)
        hl.setSpacing(10)
        tb = QVBoxLayout()
        tb.setSpacing(0)
        t1 = QLabel("Form 146 Desk")
        t1.setObjectName("appTitle")
        t2 = QLabel(f"{theme.FIRM}  ·  Chartered Accountants  ·  v{__version__}")
        t2.setObjectName("appSub")
        tb.addWidget(t1)
        tb.addWidget(t2)
        hl.addLayout(tb)
        hl.addStretch()
        chip = QLabel(f"Signed in:  {u['name']}  ·  {role}")
        chip.setObjectName("userChip")
        hl.addWidget(chip)
        self.b_theme = QPushButton()
        self.b_theme.setObjectName("ghost")
        self.b_theme.setCursor(Qt.PointingHandCursor)
        self.b_theme.setToolTip("Switch between light and dark mode")
        self.b_theme.clicked.connect(self.toggle_theme)
        b_about = QPushButton("About")
        b_about.setObjectName("ghost")
        b_about.setCursor(Qt.PointingHandCursor)
        b_about.clicked.connect(self.about)
        hl.addWidget(self.b_theme)
        hl.addWidget(b_about)
        self._theme_label()
        lay.addWidget(header)
        sb = QLabel(f"{theme.FIRM}   ·   Form 146 Desk v{__version__}   ·   The app checks format and arithmetic "
                    "only. Section, rate, DTAA and taxability are the CA's entries.")
        self.statusBar().addWidget(sb, 1)
        self.statusBar().setSizeGripEnabled(False)
        self.tabs = QTabWidget()
        self.forms = FormsTab(self)
        self.clients = ClientsTab(self)
        self.tabs.addTab(self.forms, "Forms")
        self.tabs.addTab(self.clients, "Clients and remittees")
        try:
            from .import_ui import ImportTab
            self.tabs.addTab(ImportTab(self), "Import earlier filings")
        except ImportError:
            pass
        from .progress_ui import ProgressTab
        self.progress = ProgressTab(self)
        self.tabs.insertTab(1, self.progress, "Filing progress")
        self.tracker = self.forms          # v5.1: the Tracker is now part of the Forms tab (one list, in groups)
        if db.is_ca():
            from .upload_ui import FilingTab
            self.filing = FilingTab(self)
            self.tabs.insertTab(1, self.filing, "Filing")
            self.tabs.addTab(SettingsTab(self), "Settings")
        self.tabs.currentChanged.connect(self._tab_changed)
        self.tabs.setDocumentMode(True)
        for i in range(self.tabs.count()):
            theme.polish(self.tabs.widget(i), 24, 14)
        lay.addWidget(self.tabs)
        self.setCentralWidget(w)

    def _tab_changed(self, i):
        w = self.tabs.widget(i)
        if hasattr(w, "reload"):
            w.reload()
        theme.fade_in(w)

    # ---------------------------------------------------------------- look only
    def _theme_label(self):
        self.b_theme.setText("☀  Light mode" if theme.is_dark() else "☾  Dark mode")

    def toggle_theme(self):
        def change():
            theme.apply(QApplication.instance(), "light" if theme.is_dark() else "dark", save=True)
            self._theme_label()
            for i in range(self.tabs.count()):   # status colours are set per row, so redraw them
                t = self.tabs.widget(i)
                if hasattr(t, "reload"):
                    t.reload()
                if hasattr(t, "show_client"):
                    t.show_client()
        theme.crossfade(self, change)

    def about(self):
        box = QMessageBox(self)
        box.setWindowTitle("About Form 146 Desk")
        box.setTextFormat(Qt.RichText)
        box.setText(f"<h3 style='margin:0'>Form 146 Desk</h3><p>Version {__version__}<br>{theme.FIRM}, "
                    "Chartered Accountants</p>")
        box.setInformativeText("Bulk preparation, review and upload of Form 146 (CA certificate for payments to a "
                               "non-resident, s.393 Income-tax Act 2025).<br><br>The app checks format and "
                               "arithmetic only. Passwords, OTPs and the DSC password are never stored.")
        box.setStandardButtons(QMessageBox.Close)
        box.exec()

    def closeEvent(self, e):
        theme.settings().setValue("geometry", self.saveGeometry())
        super().closeEvent(e)


def fit_screen(w, width, height):
    """v2: open at the wanted size, but never larger than the screen (laptops at 125-150 % scaling)."""
    scr = QApplication.primaryScreen()
    if scr is not None:
        g = scr.availableGeometry()
        width, height = min(width, g.width() - 40), min(height, g.height() - 60)
    w.resize(width, height)


def default_data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "Form146Desk")


def data_dir():
    """v2: the data folder the user chose on first run (database, remittee documents)."""
    if os.environ.get("FORM146_DB"):            # demo launcher: keep everything beside the demo database
        return os.path.dirname(os.path.abspath(os.environ["FORM146_DB"]))
    return theme.settings().value("data_dir", "") or default_data_dir()


class DataFolderDialog(QDialog):
    """v2 spec 4: on first run the user picks where the app keeps its data."""

    def __init__(self, current=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Form 146 Desk  -  data folder")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        head = QLabel("Where should Form 146 Desk keep its data?")
        head.setObjectName("appTitle")
        lay.addWidget(head)
        t = QLabel("The database (clients, remittees, forms) and the TRC / Form 41 copies are kept in this folder. "
                   "Pick a folder that is backed up. You can change it later in Settings.")
        t.setWordWrap(True)
        t.setObjectName("hint")
        lay.addWidget(t)
        row = QHBoxLayout()
        self.path = QLineEdit(current or default_data_dir())
        b = QPushButton("Browse...")
        b.clicked.connect(self._browse)
        row.addWidget(self.path, 1)
        row.addWidget(b)
        lay.addLayout(row)
        self.found = QLabel()
        self.found.setObjectName("hint")
        lay.addWidget(self.found)
        self.path.textChanged.connect(self._show)
        self._show()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Use this folder")
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        theme.polish(self, 28, 12)

    def _browse(self):
        p = QFileDialog.getExistingDirectory(self, "Data folder", self.path.text())
        if p:
            self.path.setText(os.path.normpath(p))

    def _show(self):
        has = os.path.exists(os.path.join(self.path.text().strip(), "form146.db"))
        self.found.setText("An existing Form 146 Desk database is in this folder; it will be used." if has
                           else "A new database will be created here.")

    def chosen(self):
        return os.path.normpath(self.path.text().strip())


def main(db_path=None):
    app = QApplication(sys.argv)
    app.setApplicationName("Form 146 Desk")
    app.setApplicationVersion(__version__)
    app.setOrganizationName(theme.FIRM)
    theme.apply(app)
    # FORM146_DB lets the demo launcher open a separate dummy database
    if not (db_path or os.environ.get("FORM146_DB")) and not theme.settings().value("data_dir", ""):
        d = DataFolderDialog()
        if d.exec() != QDialog.Accepted:
            return 0
        os.makedirs(d.chosen(), exist_ok=True)
        theme.settings().setValue("data_dir", d.chosen())
    path = db_path or os.environ.get("FORM146_DB") or os.path.join(data_dir(), "form146.db")
    folder = os.path.dirname(os.path.abspath(path))
    # v2: the data folder may be synced by Google Drive between the server and a laptop; one place at a time
    warn = datalock.problems(folder, os.path.basename(path))
    if warn:
        mb = QMessageBox(QMessageBox.Warning, "Form 146 Desk  -  data in use",
                         "\n\n".join(warn) + "\n\nOpening it here as well can damage the data.")
        go = mb.addButton("Open anyway", QMessageBox.DestructiveRole)
        mb.addButton("Close", QMessageBox.RejectRole)
        mb.exec()
        if mb.clickedButton() is not go:
            return 0
    datalock.acquire(folder)
    try:
        db = DB(path)
        if LoginDialog(db).exec() != QDialog.Accepted:
            return 0
        win = MainWindow(db)
        theme.fade_window(win)
        win.show()
        return app.exec()
    finally:
        datalock.release(folder)
