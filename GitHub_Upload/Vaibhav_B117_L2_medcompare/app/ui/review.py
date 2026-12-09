"""Review screen: every extracted value can be checked against the page and corrected before export."""
from __future__ import annotations

import datetime as dt
import os
import re
from typing import Optional

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from core import ingest
from core.extract import recompute_derived
from core.models import Parameter, Report
from core.parameters import get_db, norm_name
from core.settings import Settings
from core.validate import needs_review

from .common import hint

COLS = ["Check", "Report", "Page", "Name as printed", "Matched to", "Value", "Unit", "Reference range", "Flag", "Confidence"]
C_CHECK, C_REPORT, C_PAGE, C_RAW, C_NAME, C_VALUE, C_UNIT, C_REF, C_FLAG, C_CONF = range(10)
EDITABLE = {C_NAME, C_VALUE, C_UNIT, C_REF}
AMBER = QColor("#fff0c2")
RED = QColor("#f8d7da")
BLUE = QColor("#d6e4ff")
INK = QBrush(QColor("#1b1b1b"))

_NUM = re.compile(r"^\s*([<>]=?)?\s*([-+]?\d+(?:[.,]\d+)?)\s*$")


def parse_value(text: str) -> tuple[str, Optional[float], Optional[str]]:
    """'<0.5' -> ('<', 0.5, None);  '12.3' -> ('', 12.3, None);  'Positive' -> ('', None, 'Positive')."""
    m = _NUM.match(text or "")
    if m:
        return (m.group(1) or "")[:1], float(m.group(2).replace(",", ".")), None
    return "", None, (text or "").strip()


class PagePreview(QScrollArea):
    """Shows the source page with a box around the selected value."""

    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.label = QLabel("Select a row to see where it was read from.")
        self.label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.label.setWordWrap(True)
        self.setWidget(self.label)
        self.setMinimumWidth(320)
        self._cache: dict[tuple[str, int], QPixmap] = {}

    def show_param(self, report: Report, p: Parameter, width: int = 440) -> None:
        pm = self._page_pixmap(report, p.page)
        if pm is None or pm.isNull():
            self.label.setPixmap(QPixmap())
            self.label.setText("A preview of this page is not available.")
            return
        pm = pm.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation)
        if p.bbox:
            painter = QPainter(pm)
            painter.setPen(QPen(QColor("#d62828"), 2))
            painter.setBrush(QBrush(QColor(214, 40, 40, 35)))
            x0, y0, x1, y1 = p.bbox
            painter.drawRect(int(x0 * pm.width()) - 2, int(y0 * pm.height()) - 2, int((x1 - x0) * pm.width()) + 4, int((y1 - y0) * pm.height()) + 4)
            painter.end()
        self.label.setPixmap(pm)

    def _page_pixmap(self, report: Report, page: int) -> Optional[QPixmap]:
        key = (report.source_file, page)
        if key in self._cache:
            return self._cache[key].copy()
        info = report.pages[page] if 0 <= page < len(report.pages) else None
        pm: Optional[QPixmap] = None
        if info is not None and info.image_path and os.path.exists(info.image_path):
            pm = QPixmap(info.image_path)
        else:
            try:
                h = ingest.open_pdf(report.source_file, None)
                try:
                    pil = ingest.render_page(h, page, 110)
                finally:
                    h.close()
                img = QImage(pil.tobytes(), pil.width, pil.height, 3 * pil.width, QImage.Format.Format_RGB888).copy()
                pm = QPixmap.fromImage(img)
            except Exception:
                pm = None
        if pm is not None and not pm.isNull():
            self._cache[key] = pm
            return pm.copy()
        return None

    def clear_cache(self) -> None:
        self._cache.clear()


class ReviewPanel(QWidget):
    """Editable table + page preview for ONE patient group."""

    edited = Signal()                      # any change: the caller must drop the 'confirmed' state

    def __init__(self, settings: Settings, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.reports: list[Report] = []
        self._rows: list[tuple[int, int]] = []             # table row -> (report index, parameter index)
        self._filling = False
        lay = QVBoxLayout(self)

        top = QHBoxLayout()
        top.addWidget(QLabel("Patient name:"))
        self.name_edit = QLineEdit()
        self.name_edit.setMinimumWidth(260)
        self.name_edit.editingFinished.connect(self._name_changed)
        top.addWidget(self.name_edit)
        self.patient_info = QLabel("")
        top.addWidget(self.patient_info)
        top.addStretch(1)
        lay.addLayout(top)

        dates = QHBoxLayout()
        dates.addWidget(QLabel("Report date:"))
        self.report_combo = QComboBox()
        self.report_combo.setMinimumWidth(280)
        self.report_combo.currentIndexChanged.connect(self._sync_date_edit)
        dates.addWidget(self.report_combo)
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd MMM yyyy")
        dates.addWidget(self.date_edit)
        self.set_date_btn = QPushButton("Set date")
        self.set_date_btn.clicked.connect(self._apply_date)
        dates.addWidget(self.set_date_btn)
        self.date_src = QLabel("")
        dates.addWidget(self.date_src)
        dates.addStretch(1)
        lay.addLayout(dates)

        bar = QHBoxLayout()
        self.counts = QLabel("")
        bar.addWidget(self.counts)
        bar.addStretch(1)
        self.only_review = QCheckBox("Show only values that need checking")
        self.only_review.toggled.connect(self._apply_filter)
        bar.addWidget(self.only_review)
        self.remember = QCheckBox("Remember my name corrections")
        self.remember.setChecked(True)
        self.remember.setToolTip("Saved on this computer as a name list only (no patient data).")
        bar.addWidget(self.remember)
        lay.addLayout(bar)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.itemChanged.connect(self._item_changed)
        split.addWidget(self.table)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.preview = PagePreview()
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        rl.addWidget(self.preview, 1)
        rl.addWidget(self.detail)
        split.addWidget(right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        lay.addWidget(split, 1)
        lay.addWidget(hint("Amber rows are below the confidence threshold: check them against the page on the right. "
                           "Double-click the name, value, unit or range to correct it."))

    # -- loading ----------------------------------------------------------------------------------
    def load(self, reports: list[Report], patient_name: str) -> None:
        self.reports = reports
        self.preview.clear_cache()
        self._filling = True
        self.name_edit.setText(patient_name)
        p = reports[0].patient
        bits = [x for x in (f"age {p.age_raw or format(p.age_years, 'g')}" if (p.age_raw or p.age_years is not None) else "",
                            f"sex {p.sex}" if p.sex else "", f"ID {p.patient_id}" if p.patient_id else "") if x]
        self.patient_info.setText("   " + " | ".join(bits))
        self.report_combo.clear()
        for r in sorted(reports, key=lambda r: r.sort_key):
            self.report_combo.addItem(f"{r.file_name}  ({r.dates.used_date or 'no date'})", r)
        self._filling = False
        self._sync_date_edit()
        self.refill()

    def patient_name(self) -> str:
        return self.name_edit.text().strip()

    def refill(self) -> None:
        self._filling = True
        self.table.setRowCount(0)
        items: list[tuple[int, int]] = []
        for ri, r in enumerate(self.reports):
            for pi in range(len(r.parameters)):
                items.append((ri, pi))
        # values that need checking come first (stable: otherwise report order, then page order)
        items.sort(key=lambda t: (0 if self._needs(t) else 1, t[0], self.reports[t[0]].parameters[t[1]].page, t[1]))
        self._rows = items
        self.table.setRowCount(len(items))
        for row, (ri, pi) in enumerate(items):
            self._fill_row(row, ri, pi)
        self._filling = False
        self.table.resizeColumnsToContents()
        self._apply_filter()
        self._update_counts()

    def _needs(self, t: tuple[int, int]) -> bool:
        p = self.reports[t[0]].parameters[t[1]]
        return needs_review(p, self.settings) or p.is_unmapped

    def _fill_row(self, row: int, ri: int, pi: int) -> None:
        r = self.reports[ri]
        p = r.parameters[pi]
        bad = self._needs((ri, pi))
        shown_val = (p.operator + p.value_text.lstrip("<>=")) if p.value is not None else (p.qualitative or p.value_text)
        cells = ["⚠ check" if bad else "", f"{r.dates.used_date or ''} {r.file_name}", str(p.page + 1), p.raw_name,
                 p.canonical or "(not matched)", shown_val, p.unit, p.ref_text, self._flag_text(p), f"{p.confidence:.2f}"]
        for c, text in enumerate(cells):
            it = QTableWidgetItem(text)
            flags = it.flags()
            it.setFlags((flags | Qt.ItemFlag.ItemIsEditable) if c in EDITABLE else (flags & ~Qt.ItemFlag.ItemIsEditable))
            if c == 0:
                it.setData(Qt.ItemDataRole.UserRole, (ri, pi))
            if bad:
                it.setBackground(AMBER)
                it.setForeground(INK)                 # dark text on the light highlight, whatever the theme
            elif c == C_FLAG and p.flag_computed in ("H", "L", "A"):
                it.setBackground(RED if p.flag_computed in ("H", "A") else BLUE)
                it.setForeground(INK)
            self.table.setItem(row, c, it)

    @staticmethod
    def _flag_text(p: Parameter) -> str:
        f = p.flag_computed or ""
        text = {"H": "High", "L": "Low", "N": "In range", "A": "Different", "": ""}.get(f, f)
        if p.flag_printed and p.flag_printed != f:
            text += f" (printed {p.flag_printed})"
        return text

    def _update_counts(self) -> None:
        n = len(self._rows)
        k = sum(1 for t in self._rows if self._needs(t))
        self.counts.setText(f"{n} values read, {k} need checking")

    def _apply_filter(self) -> None:
        only = self.only_review.isChecked()
        for row, t in enumerate(self._rows):
            self.table.setRowHidden(row, only and not self._needs(t))

    # -- selection / preview ----------------------------------------------------------------------
    def _current(self) -> Optional[tuple[int, int]]:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        return self._rows[rows[0].row()]

    def _selection_changed(self) -> None:
        t = self._current()
        if t is None:
            return
        r = self.reports[t[0]]
        p = r.parameters[t[1]]
        self.preview.show_param(r, p)
        notes = " ".join(dict.fromkeys(p.notes))
        extra = [f"Confidence {p.confidence:.2f} (match: {p.match_method or 'none'})"]
        if p.conversion_note:
            extra.append(p.conversion_note)
        if p.ref_note:
            extra.append(p.ref_note)
        if p.edited:
            extra.append("Edited by you.")
        self.detail.setText("\n".join(extra + ([notes] if notes else [])))

    def select_row(self, row: int) -> None:
        self.table.selectRow(row)

    # -- editing ----------------------------------------------------------------------------------
    def _item_changed(self, item: QTableWidgetItem) -> None:
        if self._filling or item.column() not in EDITABLE:
            return
        row = item.row()
        ri, pi = self._rows[row]
        r = self.reports[ri]
        p = r.parameters[pi]
        text = item.text().strip()
        c = item.column()
        if c == C_VALUE:
            op, val, qual = parse_value(text)
            p.operator, p.value, p.qualitative, p.value_text = op, val, qual, (text.lstrip("<>= ") if val is not None else text)
            p.suggested_value = None
        elif c == C_UNIT:
            p.unit = text
        elif c == C_REF:
            p.ref_text = text
            p.ref_low = p.ref_high = None
        elif c == C_NAME:
            db = get_db()
            name = db.index.get(norm_name(text))
            if name is None:
                name = next((n for n in db.defs if n.lower() == text.lower()), None)
            p.canonical = name
            p.canonical_panel = db.defs[name].panel if name else ""
            p.match_method = "user" if name else "none"
            p.match_score = 100.0 if name else 0.0
            if name and self.remember.isChecked():
                try:
                    db.add_user_alias(p.raw_name, name)
                except Exception:
                    pass
        p.edited = True
        p.confidence = 1.0 if (p.canonical is not None) else min(p.confidence, 0.5)
        p.notes = [n for n in p.notes if n != "Edited by the user."] + ["Edited by the user."]
        recompute_derived(p, r.patient)
        r.needs_review_count = sum(1 for q in r.parameters if needs_review(q, self.settings))
        self._filling = True
        self._fill_row(row, ri, pi)
        self._filling = False
        self._update_counts()
        self._selection_changed()
        self.edited.emit()

    def _name_changed(self) -> None:
        new = self.name_edit.text().strip()
        if not new:
            return
        for r in self.reports:
            if r.patient.name != new:
                r.patient.name = new
        self.edited.emit()

    def _sync_date_edit(self) -> None:
        r = self.report_combo.currentData()
        if r is None:
            return
        d = r.dates.used_date
        qd = QDate.fromString(d, "yyyy-MM-dd") if d else QDate.currentDate()
        self.date_edit.setDate(qd)
        self.date_src.setText(f"(from: {r.dates.used_source or 'unknown'})")

    def _apply_date(self) -> None:
        r = self.report_combo.currentData()
        if r is None:
            return
        d = self.date_edit.date()
        r.dates.used = dt.date(d.year(), d.month(), d.day()).isoformat()
        r.dates.used_source = "manual"
        idx = self.report_combo.currentIndex()
        self.report_combo.setItemText(idx, f"{r.file_name}  ({r.dates.used_date})")
        self.date_src.setText("(from: manual)")
        self.refill()
        self.edited.emit()
