from __future__ import annotations

import os

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QPushButton, QVBoxLayout)

from ...core.reports import REPORT_TYPES, build_report, export_report, to_html
from ..widgets import PathPicker, banner, muted, show_error
from . import Page

DESCRIPTIONS = {
    "audit_summary": "Summary statistics and findings of an audit session.",
    "document_register": "Complete document inventory with classification, metadata and SHA-256.",
    "duplicates": "Exact-content duplicate groups and redundant storage.",
    "file_integrity": "SHA-256 baseline per document, version counts and activity-log chain check.",
    "classification": "Category distribution by method, model evaluation and correction history.",
    "integrity_exceptions": "Modifications, deletions, moves and corrupt files detected.",
    "unresolved_exceptions": "All open findings, exceptions and unacknowledged alerts.",
    "missing_expected": "Expected documents (from your checklist) not found.",
    "folder_storage": "Storage, duplicates and unclassified documents per folder.",
    "suggested_plan": "Suggested destination structure using current organisation settings (no files moved).",
    "organisation_summary": "Organisation plans, approvals and operation outcomes.",
    "monitoring_activity": "All monitoring events and alert acknowledgements.",
    "backup_history": "Backups created, verification status and encryption.",
}


class ReportsPage(Page):
    title = "Reports"
    subtitle = "Professional PDF, Excel and CSV reports for review"

    def __init__(self, main):
        super().__init__(main)
        self.lay.addWidget(banner("Every report includes the reporting period, generation timestamp, source reference, "
                                  "summary statistics, detailed observations, page numbering (PDF) and limitations. "
                                  "Excel/CSV exports neutralise spreadsheet formula injection."))
        row = QHBoxLayout()
        self.list = QListWidget()
        self.list.setMinimumWidth(330)
        for k, t in REPORT_TYPES.items():
            it = QListWidgetItem(t)
            it.setData(Qt.UserRole, k)
            it.setToolTip(DESCRIPTIONS.get(k, ""))
            self.list.addItem(it)
        self.list.currentItemChanged.connect(self._sel)
        row.addWidget(self.list, 1)
        right = QVBoxLayout()
        self.desc = QLabel()
        self.desc.setWordWrap(True)
        right.addWidget(self.desc)
        opts = QGroupBox("Report options")
        g = QGridLayout(opts)
        self.use_period = QCheckBox("Restrict to reporting period")
        self.d_from, self.d_to = QDateEdit(QDate.currentDate().addMonths(-1)), QDateEdit(QDate.currentDate())
        for d in (self.d_from, self.d_to):
            d.setCalendarPopup(True)
            d.setDisplayFormat("dd-MM-yyyy")
        g.addWidget(self.use_period, 0, 0)
        g.addWidget(QLabel("From"), 0, 1)
        g.addWidget(self.d_from, 0, 2)
        g.addWidget(QLabel("To"), 0, 3)
        g.addWidget(self.d_to, 0, 4)
        self.session = QComboBox()
        g.addWidget(QLabel("Audit session (audit-based reports)"), 1, 0)
        g.addWidget(self.session, 1, 1, 1, 4)
        self.mask = QCheckBox("Mask PAN/GSTIN/TAN identifiers in the report")
        g.addWidget(self.mask, 2, 0, 1, 3)
        self.out = PathPicker("Output folder")
        g.addWidget(QLabel("Output folder"), 3, 0)
        g.addWidget(self.out, 3, 1, 1, 4)
        right.addWidget(opts)
        btns = QHBoxLayout()
        for fmt, lab in (("pdf", "Export PDF"), ("xlsx", "Export Excel"), ("csv", "Export CSV")):
            b = QPushButton(lab)
            if fmt == "pdf":
                b.setObjectName("Primary")
            b.clicked.connect(lambda _=False, f=fmt: self.export(f))
            btns.addWidget(b)
        pv = QPushButton("Print Preview…")
        pv.clicked.connect(self.preview)
        op = QPushButton("Open Output Folder")
        op.clicked.connect(lambda: os.startfile(self.out.text() or str(self.ctx.paths.reports)))
        btns.addWidget(pv)
        btns.addWidget(op)
        right.addLayout(btns)
        self.status = muted("")
        right.addWidget(self.status)
        right.addWidget(QLabel("<b>Recently exported</b>"))
        self.recent = QListWidget()
        self.recent.itemDoubleClicked.connect(lambda it: os.startfile(it.text()))
        right.addWidget(self.recent, 1)
        row.addLayout(right, 2)
        self.lay.addLayout(row, 1)
        self.list.setCurrentRow(0)

    def select(self, key):
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == key:
                self.list.setCurrentRow(i)

    def _sel(self, it):
        if it:
            self.desc.setText(f"<b>{it.text()}</b><br>{DESCRIPTIONS.get(it.data(Qt.UserRole), '')}")

    def refresh(self):
        if not self.out.text():
            self.out.setText(str(self.ctx.paths.reports))
        self.mask.setChecked(bool(self.ctx.settings.get("mask_identifiers")))
        cur = self.session.currentData()
        self.session.clear()
        self.session.addItem("Latest completed audit", None)
        for s in self.ctx.db.query("SELECT * FROM audit_sessions ORDER BY id DESC LIMIT 50"):
            self.session.addItem(f"#{s['id']} {s['started_at'][:16].replace('T', ' ')} {s['source_folder']} [{s['status']}]", s["id"])
        i = self.session.findData(cur)
        self.session.setCurrentIndex(max(0, i))

    def _filters(self):
        f = {"session_id": self.session.currentData(), "mask": self.mask.isChecked()}
        if self.use_period.isChecked():
            f["date_from"] = self.d_from.date().toString("yyyy-MM-dd")
            f["date_to"] = self.d_to.date().toString("yyyy-MM-dd")
        return f

    def export(self, fmt):
        it = self.list.currentItem()
        if not it:
            return
        key, out_dir, filters = it.data(Qt.UserRole), self.out.text() or str(self.ctx.paths.reports), self._filters()
        self.status.setText(f"Generating {it.text()} ({fmt.upper()})…")

        def done(path):
            self.status.setText(f"Saved: {path}")
            self.recent.insertItem(0, str(path))
        self.tasks.run("Report", lambda c, p: export_report(self.ctx, key, fmt, out_dir, **filters), done,
                       lambda e: (self.status.setText("Report failed."), show_error(self, "Report", e, self.ctx)))

    def preview(self):
        it = self.list.currentItem()
        if not it:
            return
        try:
            from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
            rep = build_report(self.ctx, it.data(Qt.UserRole), **self._filters())
            doc = QTextDocument()
            doc.setHtml(to_html(rep))
            printer = QPrinter(QPrinter.HighResolution)
            dlg = QPrintPreviewDialog(printer, self)
            dlg.setWindowTitle(f"Print preview – {rep.title}")
            dlg.paintRequested.connect(doc.print_)
            dlg.resize(1100, 800)
            dlg.exec()
        except Exception as exc:
            show_error(self, "Print preview", exc, self.ctx)
