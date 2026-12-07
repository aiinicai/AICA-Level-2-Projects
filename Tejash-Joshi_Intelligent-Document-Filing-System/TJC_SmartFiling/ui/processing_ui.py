"""Document Processing screen: preview, automatic processing, monitoring."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (QHBoxLayout, QInputDialog, QLabel, QLineEdit, QPlainTextEdit, QProgressBar,
                               QPushButton, QSplitter, QVBoxLayout, QWidget)
from PySide6.QtCore import Qt

from core import errors as E
from core.folder_monitor import FolderMonitor
from core.processing_engine import MODE_AUTO, MODE_MONITOR, MODE_PREVIEW
from ui.widgets import ask, fill_table, info, make_table, open_path, page_title, run_in_thread, selected_data

COLS = ["#", "Original file", "Status", "Client", "Document type", "Date", "FY", "Proposed filename",
        "Proposed destination", "Score", "Method", "Error", "Warnings / evidence"]


class ProcessingPage(QWidget):
    monitor_batch_done = Signal(object)

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.engine = None
        self.results = []
        lay = QVBoxLayout(self)
        lay.addWidget(page_title("Document Processing",
                                 "The document type, client, date and destination are recognised automatically. Preview "
                                 "changes nothing. Start Processing files every reliably identified document; anything "
                                 "uncertain stays in the download folder for the Exception Centre."))
        row = QHBoxLayout()
        self.b_prev = QPushButton("PREVIEW DOCUMENTS")
        self.b_prev.setObjectName("Primary")
        self.b_start = QPushButton("START PROCESSING")
        self.b_start.setObjectName("Primary")
        self.b_cancel = QPushButton("Cancel")
        self.b_cancel.setObjectName("Danger")
        self.b_cancel.setEnabled(False)
        self.b_prev.clicked.connect(lambda: self.start(MODE_PREVIEW))
        self.b_start.clicked.connect(lambda: self.start(MODE_AUTO))
        self.b_cancel.clicked.connect(self.cancel)
        for b in (self.b_prev, self.b_start, self.b_cancel):
            row.addWidget(b)
        row.addSpacing(20)
        self.b_mon = QPushButton("Start folder monitoring")
        self.b_mon.clicked.connect(self.toggle_monitor)
        self.b_pause = QPushButton("Pause monitoring")
        self.b_pause.setEnabled(False)
        self.b_pause.clicked.connect(self.pause_monitor)
        row.addWidget(self.b_mon)
        row.addWidget(self.b_pause)
        row.addStretch(1)
        lay.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.status = QLabel("Ready.")
        lay.addWidget(self.progress)
        lay.addWidget(self.status)
        split = QSplitter(Qt.Vertical)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter results…")
        self.filter.textChanged.connect(self._apply_filter)
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.filter)
        self.table = make_table(COLS)
        tl.addWidget(self.table)
        split.addWidget(top)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        split.addWidget(self.log)
        split.setSizes([500, 140])
        lay.addWidget(split, 1)
        row2 = QHBoxLayout()
        for t, fn in (("File selected (ready) documents now", self._file_selected), ("Enter password for selected…", self._password),
                      ("Open selected file", self._open), ("Open report", self._open_report), ("Go to Exception Centre",
                                                                                               lambda: ctx.navigate.emit("exceptions"))):
            b = QPushButton(t)
            b.clicked.connect(fn)
            row2.addWidget(b)
        row2.addStretch(1)
        lay.addLayout(row2)
        self.monitor_batch_done.connect(self._monitor_done)
        self.summary = None

    # ---- batch -----------------------------------------------------------------
    def start(self, mode):
        ok, why = self.ctx.is_configured()
        if not ok:
            info(self, why)
            return
        self._busy(True)
        self.log.clear()
        self.log.appendPlainText(f"{mode} started…")
        self.engine = self.ctx.engine()
        run_in_thread(self, self.engine.run_batch, mode, on_done=self._done, on_fail=self._fail, on_progress=self._prog)

    def cancel(self):
        if self.engine:
            self.engine.cancel_event.set()
            self.status.setText("Cancelling after the current file…")

    def _busy(self, b):
        self.b_prev.setEnabled(not b)
        self.b_start.setEnabled(not b)
        self.b_cancel.setEnabled(b)

    def _prog(self, i, n, msg):
        if n:
            self.progress.setMaximum(n)
            self.progress.setValue(i)
        self.status.setText(msg)
        self.log.appendPlainText(msg)

    def _fail(self, msg):
        self._busy(False)
        self.status.setText("Stopped: " + msg)
        self.log.appendPlainText("ERROR: " + msg)
        info(self, msg, "Processing stopped")

    def _done(self, res):
        summary, results, recon = res
        self._busy(False)
        self.summary = summary
        self.results = results
        self.ctx.last_results = results
        self._show(results)
        s = summary
        msg = (f"{s.mode} finished: {s.total_files} file(s) | moved {s.moved} | ready {s.preview_ready} | review {s.review} | "
               f"duplicates {s.duplicates} | errors {s.errors} | skipped {s.skipped} | {s.duration_s}s"
               + (" | CANCELLED" if s.cancelled else ""))
        self.status.setText(msg)
        self.log.appendPlainText(msg)
        if s.report_path:
            self.log.appendPlainText(f"Report: {s.report_path}")
        if recon.count("New folder") or recon.discrepancies:
            self.log.appendPlainText(f"Client index: {recon.count('New folder')} new folder(s), {recon.discrepancies} discrepancy item(s).")
        self.progress.setValue(self.progress.maximum())
        self.ctx.data_changed.emit()

    def _show(self, results):
        rows = []
        for r in results:
            rows.append([r.serial, r.original_name, r.status, r.client_name, r.category_label, r.doc_date or r.period, r.fy,
                         r.new_name, r.dest_dir, f"{r.score:.0f}" if r.score else "", r.method,
                         f"{r.error_code} {r.error_desc}".strip(), "; ".join(r.warnings + r.evidence[:3])])
        fill_table(self.table, rows, status_col=2, data=results)
        self._apply_filter()

    def _apply_filter(self):
        t = self.filter.text().lower()
        for r in range(self.table.rowCount()):
            txt = " ".join((self.table.item(r, c).text() if self.table.item(r, c) else "") for c in range(self.table.columnCount()))
            self.table.setRowHidden(r, bool(t) and t not in txt.lower())

    # ---- actions -----------------------------------------------------------------
    def _file_selected(self):
        sel = [r for r in selected_data(self.table) if r and r.status == E.ST_PREVIEW and r.ready]
        if not sel:
            info(self, "Select one or more rows with status 'Preview - ready to file'.")
            return
        if not ask(self, f"File {len(sel)} document(s) now as shown (destination folders will be created if needed)?"):
            return
        eng = self.ctx.engine()
        bid = self.summary.batch_id if self.summary else "manual"
        done = 0
        for r in sel:
            if not Path(r.path).exists():
                continue
            eng.execute(r, bid, manual=True)
            eng._update_record(r)
            done += r.status == E.ST_MOVED
        self._show(self.results)
        self.ctx.data_changed.emit()
        info(self, f"Filed {done} of {len(sel)} document(s).")

    def _password(self):
        sel = [r for r in selected_data(self.table) if r and r.error_code == "E005"]
        if not sel:
            info(self, "Select a row with error E005 (password-protected).")
            return
        for r in sel:
            pw, ok = QInputDialog.getText(self, "Password", f"Password for {r.original_name}\n(kept in memory only, never saved):",
                                          QLineEdit.Password)
            if ok and pw:
                self.ctx.passwords[r.path] = pw
        info(self, "Passwords stored for this session. Run Preview or Start Processing again.")

    def _open(self):
        for r in selected_data(self.table)[:1]:
            p = r.dest_path if r.status == E.ST_MOVED else r.path
            open_path(p)

    def _open_report(self):
        if self.summary and self.summary.report_path:
            open_path(self.summary.report_path)

    # ---- monitoring --------------------------------------------------------------
    def toggle_monitor(self):
        if self.ctx.monitor and self.ctx.monitor.running:
            self.ctx.monitor.stop()
            self.ctx.monitor = None
            self.b_mon.setText("Start folder monitoring")
            self.b_pause.setEnabled(False)
            self.log.appendPlainText("Folder monitoring stopped.")
            self.ctx.save("monitor_enabled", False)
            return
        ok, why = self.ctx.is_configured()
        if not ok:
            info(self, why)
            return
        folder = Path(self.ctx.settings["download_folder"])

        def on_batch(paths):
            eng = self.ctx.engine()
            res = eng.run_batch(MODE_MONITOR, files=paths)
            self.monitor_batch_done.emit(res)
        settle = max(10.0, float(self.ctx.settings.get("min_file_age_seconds", 10)))
        self.ctx.monitor = FolderMonitor(folder, on_batch, settle_seconds=settle)
        self.ctx.monitor.start()
        self.b_mon.setText("Stop folder monitoring")
        self.b_pause.setEnabled(True)
        self.b_pause.setText("Pause monitoring")
        self.ctx.save("monitor_enabled", True)
        self.log.appendPlainText(f"Monitoring {folder} — new files are processed once they have been unchanged for {settle:.0f}s.")

    def pause_monitor(self):
        m = self.ctx.monitor
        if not m:
            return
        if m.paused:
            m.resume()
            self.b_pause.setText("Pause monitoring")
            self.log.appendPlainText("Monitoring resumed.")
        else:
            m.pause()
            self.b_pause.setText("Resume monitoring")
            self.log.appendPlainText("Monitoring paused.")

    def _monitor_done(self, res):
        summary, results, recon = res
        self.results = results
        self.summary = summary
        self._show(results)
        self.log.appendPlainText(f"[monitor] {summary.total_files} new file(s): moved {summary.moved}, review {summary.review}, "
                                 f"errors {summary.errors}.")
        self.ctx.data_changed.emit()
