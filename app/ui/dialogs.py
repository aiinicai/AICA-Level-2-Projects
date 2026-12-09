"""Dialogs: password, patient identity question, missing date, settings, trend picker."""
from __future__ import annotations

import datetime as dt
from typing import Optional

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QCheckBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout)

from core.grouping import MERGE, SPLIT
from core.models import Report
from core.settings import Settings

from .common import disclaimer_label, hint


class PasswordDialog(QDialog):
    def __init__(self, file_name: str, wrong: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Password needed")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<b>{_esc(file_name)}</b> is password protected."))
        if wrong:
            lab = QLabel("That password did not work. Please try again.")
            lab.setObjectName("error")
            lay.addWidget(lab)
        lay.addWidget(hint("The password is used once to open the file. It is never saved."))
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        lay.addWidget(self.edit)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Skip this file")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        lay.addWidget(disclaimer_label())

    def password(self) -> str:
        return self.edit.text()


class IdentityDialog(QDialog):
    """Two reports whose patient details do not clearly match. The user decides; nothing merges silently."""

    def __init__(self, a: Report, b: Report, q: dict, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Are these the same person?")
        self.choice = SPLIT
        lay = QVBoxLayout(self)
        different = q["decision"] == "different"
        lay.addWidget(QLabel("<b>These reports may belong to different people.</b>" if different
                             else "<b>The patient details on these reports are similar but not identical.</b>"))
        for r in (a, b):
            p = r.patient
            bits = [p.name or "(name not found)", f"age {p.age_raw or p.age_years or '?'}", f"sex {p.sex or '?'}", f"ID {p.patient_id or '-'}",
                    f"date {r.dates.used_date or '?'}"]
            lay.addWidget(QLabel(f"<b>{_esc(r.file_name)}</b><br>{_esc(' | '.join(str(x) for x in bits))}"))
        lay.addWidget(hint(" ".join(q.get("reasons", []))))
        row = QHBoxLayout()
        yes = QPushButton("Compare anyway" if different else "Same person: compare together")
        no = QPushButton("Keep separate (split)" if different else "Different people: keep separate")
        no.setObjectName("primary")
        yes.clicked.connect(lambda: self._pick(MERGE))
        no.clicked.connect(lambda: self._pick(SPLIT))
        row.addWidget(yes)
        row.addWidget(no)
        lay.addLayout(row)
        lay.addWidget(disclaimer_label())

    def _pick(self, c: str) -> None:
        self.choice = c
        self.accept()


class DateDialog(QDialog):
    def __init__(self, report: Report, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Report date needed")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"No collection, report or registration date could be read from <b>{_esc(report.file_name)}</b>."))
        lay.addWidget(hint("The date decides the order in the comparison. Enter it, or skip to order this report by upload order."))
        self.edit = QDateEdit(QDate.currentDate())
        self.edit.setCalendarPopup(True)
        self.edit.setDisplayFormat("dd MMM yyyy")
        lay.addWidget(self.edit)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Skip")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        lay.addWidget(disclaimer_label())

    def iso(self) -> str:
        d = self.edit.date()
        return dt.date(d.year(), d.month(), d.day()).isoformat()


class SettingsDialog(QDialog):
    def __init__(self, s: Settings, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings and privacy")
        self.settings = s
        self.cleared = False
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.cache = QCheckBox("Keep a local cache of results so a file is not re-read (off by default)")
        self.cache.setChecked(s.cache_results)
        form.addRow(self.cache)
        self.conf = _spin(s.confidence_threshold, 0.5, 0.99, 0.01, 2)
        self.trend = _spin(s.trend_change_threshold_pct, 1, 100, 1, 0)
        self.mild = _spin(s.severity_mild_pct, 1, 100, 1, 0)
        self.mod = _spin(s.severity_moderate_pct, 1, 200, 1, 0)
        form.addRow("Confidence threshold for review", self.conf)
        form.addRow("Trend: change counted above (%)", self.trend)
        form.addRow("Severity wording: mild below (%)", self.mild)
        form.addRow("Severity wording: moderate below (%)", self.mod)
        lay.addLayout(form)
        lay.addWidget(hint("Severity words are descriptive cut-offs, not clinical grades."))
        self.clear_btn = QPushButton("Clear all local data")
        self.clear_btn.setToolTip("Deletes the cache, logs, learned name corrections, saved settings and this session's temporary page images.")
        self.clear_btn.clicked.connect(self._clear)
        lay.addWidget(self.clear_btn)
        lay.addWidget(hint("MedCompare never uses the network. Exported files are yours and are not touched."))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        lay.addWidget(disclaimer_label())

    def _clear(self) -> None:
        from core.privacy import clear_all_local_data

        if QMessageBox.question(self, "Clear all local data",
                                "Delete the cache, logs, learned name corrections, saved settings and temporary page images?\n"
                                "Files you exported are not deleted. This cannot be undone.") == QMessageBox.StandardButton.Yes:
            clear_all_local_data()
            self.cleared = True
            QMessageBox.information(self, "Done", "All local data was cleared.")

    def _ok(self) -> None:
        s = self.settings
        s.cache_results = self.cache.isChecked()
        s.confidence_threshold = self.conf.value()
        s.trend_change_threshold_pct = self.trend.value()
        s.severity_mild_pct = self.mild.value()
        s.severity_moderate_pct = max(self.mod.value(), self.mild.value())
        self.accept()


class TrendPickerDialog(QDialog):
    def __init__(self, names: list[str], chosen: list[str], max_n: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Choose parameters for the trend charts")
        self.max_n = max_n
        lay = QVBoxLayout(self)
        lay.addWidget(hint(f"Tick up to {max_n} parameters. By default the abnormal and changed ones are charted."))
        self.list = QListWidget()
        for n in names:
            it = QListWidgetItem(n)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if n in chosen else Qt.CheckState.Unchecked)
            self.list.addItem(it)
        lay.addWidget(self.list)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        lay.addWidget(disclaimer_label())

    def selected(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count()) if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def _ok(self) -> None:
        if len(self.selected()) > self.max_n:
            QMessageBox.information(self, "Too many", f"Please tick at most {self.max_n} parameters.")
            return
        self.accept()


def _spin(v: float, lo: float, hi: float, step: float, dec: int) -> QDoubleSpinBox:
    w = QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setSingleStep(step)
    w.setDecimals(dec)
    w.setValue(v)
    return w


def _esc(s: Optional[str]) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

