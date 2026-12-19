from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel,
                               QProgressBar, QPushButton, QVBoxLayout)

from ...core.audit import AuditOptions, run_audit
from ...core.pipeline import FINDING_LABELS
from ...util import human_size, now_iso
from ..widgets import DataTable, PathPicker, banner, muted, reveal_in_explorer, show_error
from . import Page


class AuditPage(Page):
    title = "Document Audit"
    subtitle = "Read-only information-systems audit of a document repository"

    def __init__(self, main):
        super().__init__(main)
        self.task = None
        self.lay.addWidget(banner("<b>Audit Mode is read-only.</b> Files are opened for reading only; no file or folder "
                                  "is created, renamed, moved or deleted in the source. Results are stored in the local "
                                  "database."))
        cfg = QGroupBox("Audit configuration")
        g = QGridLayout(cfg)
        self.source = PathPicker("Source folder, e.g. D:\\Clients")
        g.addWidget(QLabel("Source folder"), 0, 0)
        g.addWidget(self.source, 0, 1, 1, 3)
        self.opts = {}
        labels = [("include_subfolders", "Include subfolders", True), ("extract_content", "Enable content extraction", True),
                  ("ocr", "Enable OCR (local Tesseract)", True), ("duplicates", "Enable duplicate detection", True),
                  ("classify", "Enable AI classification", True), ("detect_fy", "Enable financial-year detection", True),
                  ("identify_client", "Enable client identification", True),
                  ("full_text_index", "Enable full-text indexing (stores extracted text locally)", False),
                  ("checklist", "Enable expected-document checklist verification", True)]
        for i, (k, lab, default) in enumerate(labels):
            cb = QCheckBox(lab)
            cb.setChecked(default)
            self.opts[k] = cb
            g.addWidget(cb, 1 + i // 3, i % 3)
        self.ocr_note = muted("")
        g.addWidget(self.ocr_note, 4, 0, 1, 3)
        g.addWidget(muted("Scan filters (maximum file size, extension filters, hidden/temporary file exclusion, excluded "
                          "paths) are configured in Settings. Links, junctions and shortcuts are never followed."), 5, 0, 1, 3)
        self.lay.addWidget(cfg)
        bar = QHBoxLayout()
        self.start_btn = QPushButton("Start Audit")
        self.start_btn.setObjectName("Primary")
        self.start_btn.clicked.connect(self.start)
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setToolTip("Available while an audit is running")
        self.cancel_btn.clicked.connect(self.cancel)
        self.progress = QProgressBar()
        self.status = muted("Ready.")
        bar.addWidget(self.start_btn)
        bar.addWidget(self.cancel_btn)
        bar.addWidget(self.progress, 1)
        self.lay.addLayout(bar)
        self.lay.addWidget(self.status)
        res = QGroupBox("Audit findings")
        v = QVBoxLayout(res)
        top = QHBoxLayout()
        top.addWidget(QLabel("Session:"))
        self.session_box = QComboBox()
        self.session_box.setMinimumWidth(420)
        self.session_box.currentIndexChanged.connect(self.load_findings)
        top.addWidget(self.session_box, 1)
        rep = QPushButton("Open Reports…")
        rep.clicked.connect(lambda: main.go("reports"))
        top.addWidget(rep)
        v.addLayout(top)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        v.addWidget(self.summary)
        self.table = DataTable("Audit findings", "No findings for this session.", filter_column="Finding")
        self.table.add_action("Open containing folder", lambda keys: self._reveal(keys))
        self.table.add_action("Acknowledge (add note)…", lambda keys: self._resolve(keys, "acknowledged"))
        self.table.add_action("Mark resolved (add note)…", lambda keys: self._resolve(keys, "resolved"))
        self.table.activated.connect(lambda k: self._reveal([k]))
        v.addWidget(self.table)
        self.lay.addWidget(res, 1)

    def refresh(self):
        self.ocr_note.setText(f"OCR status: {self.ctx.ocr.status_text()}   ·   Classifier: {self.ctx.classifier.status_text()}")
        if not self.ctx.ocr.available:
            self.opts["ocr"].setChecked(False)
            self.opts["ocr"].setEnabled(False)
            self.opts["ocr"].setToolTip("Install Tesseract OCR to enable (see README)")
        cur = self.session_box.currentData()
        self.session_box.blockSignals(True)
        self.session_box.clear()
        for s in self.ctx.db.query("SELECT * FROM audit_sessions ORDER BY id DESC LIMIT 50"):
            self.session_box.addItem(f"#{s['id']}  {s['started_at'][:16].replace('T', ' ')}  {s['source_folder']}  [{s['status']}]",
                                     s["id"])
        i = self.session_box.findData(cur)
        self.session_box.setCurrentIndex(max(0, i))
        self.session_box.blockSignals(False)
        self.load_findings()

    def load_findings(self):
        sid = self.session_box.currentData()
        if sid is None:
            self.table.set_rows(["Severity", "Finding", "Path", "Details", "Status"], [])
            self.summary.setText("No audit has been run yet.")
            return
        s = self.ctx.db.one("SELECT * FROM audit_sessions WHERE id=?", (sid,))
        self.summary.setText(f"<b>{s['files_scanned']}</b> files · <b>{human_size(s['total_size'])}</b> · "
                             f"<b>{s['duplicates']}</b> duplicates · <b>{s['findings']}</b> findings · status "
                             f"<b>{s['status']}</b> · performed by {s['user']}")
        rows = self.ctx.db.query("SELECT * FROM audit_findings WHERE session_id=? ORDER BY CASE severity WHEN 'exception' "
                                 "THEN 0 WHEN 'review' THEN 1 ELSE 2 END, finding_type, path", (sid,))
        self.table.set_rows(["Severity", "Finding", "Path", "Details", "Status"],
                            [[r["severity"], FINDING_LABELS.get(r["finding_type"], (r["finding_type"],))[0], r["path"] or "",
                              r["details"] or "", r["status"]] for r in rows],
                            keys=[r["id"] for r in rows], status_cols=["Severity", "Status"], widths=[80, 260, 380, 380, 90])
        self._paths = {r["id"]: r["path"] for r in rows}

    def _reveal(self, keys):
        for k in keys[:1]:
            p = getattr(self, "_paths", {}).get(k)
            if p:
                reveal_in_explorer(p)

    def _resolve(self, keys, status):
        note, ok = QInputDialog.getText(self, "Finding review", f"Note for {len(keys)} finding(s) ({status}):")
        if not ok:
            return
        from ...core.audit_log import log_event
        for k in keys:
            self.ctx.db.execute("UPDATE audit_findings SET status=?, resolution_note=?, resolved_at=? WHERE id=?",
                                (status, note, now_iso(), k))
        log_event(self.ctx.db, "finding_" + status, f"{len(keys)} findings", None, note)
        self.load_findings()

    def start(self):
        opts = AuditOptions(**{k: cb.isChecked() for k, cb in self.opts.items()})
        src = self.source.text()
        self.start_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.progress.setRange(0, 0)
        self.status.setText("Starting audit…")

        def work(cancel, progress):
            return run_audit(self.ctx, src, opts, cancel=cancel, progress=progress)
        self.task = self.tasks.run("Audit", work, self._done, self._failed, self._progress)

    def cancel(self):
        if self.task:
            self.task.cancel.set()
            self.status.setText("Cancelling…")

    def _progress(self, i, n, msg):
        if n:
            self.progress.setRange(0, n)
            self.progress.setValue(i)
        self.status.setText(msg)

    def _done(self, res):
        self.task = None
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        self.status.setText(f"Audit {res['status']}: {res['files']} files, {res['duplicates']} duplicates, "
                            f"{res['findings']} findings, {res['review']} classifications awaiting review.")
        self.refresh()
        self.main.notify(f"Audit {res['status']} – {res['files']} files processed")

    def _failed(self, exc):
        self.task = None
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status.setText("Audit could not be started.")
        show_error(self, "Audit", exc, self.ctx)
