"""Dashboard, Reports and About screens."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

from core import errors as E
from core.document_reader import SUPPORTED
from core.recovery_engine import RecoveryEngine
from ui.widgets import ask, card, fill_table, info, make_table, open_path, page_title, reveal_in_explorer, selected_data
from utils.paths import APP_NAME, APP_VERSION, data_dir


class DashboardPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.addWidget(page_title("Dashboard", "Open → Start Processing → review the exceptions. Everything stays on this computer."))
        self.banner = QLabel()
        self.banner.setObjectName("Banner")
        self.banner.setWordWrap(True)
        lay.addWidget(self.banner)
        self.paths = QLabel()
        self.paths.setObjectName("Hint")
        self.paths.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.paths)
        grid = QGridLayout()
        self.cards = {}
        for i, (k, label) in enumerate([("clients", "Registered clients"), ("available", "Files waiting in download folder"),
                                        ("moved", "Files filed (all time)"), ("pending", "Pending documents"),
                                        ("errors", "Errors (last batch)"), ("dups", "Duplicates (last batch)"),
                                        ("last", "Last processing"), ("engine", "Offline engine")]):
            f, v = card(label)
            self.cards[k] = v
            grid.addWidget(f, i // 4, i % 4)
        lay.addLayout(grid)
        row1 = QHBoxLayout()
        b_start = QPushButton("START PROCESSING")
        b_start.setObjectName("Primary")
        b_prev = QPushButton("PREVIEW DOCUMENTS")
        b_prev.setObjectName("Primary")
        b_start.clicked.connect(lambda: self._go_process("auto"))
        b_prev.clicked.connect(lambda: self._go_process("preview"))
        row1.addWidget(b_start)
        row1.addWidget(b_prev)
        lay.addLayout(row1)
        row2 = QHBoxLayout()
        for text, fn in (("RECONCILE CLIENT INDEX", lambda: ctx.navigate.emit("recon:run")),
                         ("VIEW EXCEPTIONS", lambda: ctx.navigate.emit("exceptions")),
                         ("OPEN LAST REPORT", self._open_last_report), ("UNDO LAST BATCH", self._undo_last)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row2.addWidget(b)
        lay.addLayout(row2)
        lay.addStretch(1)
        ctx.data_changed.connect(self.refresh)
        ctx.settings_changed.connect(self.refresh)
        ctx.index_status.connect(self._index_msg)
        self.refresh()

    def _index_msg(self, msg: str):
        self.banner.setText(msg)
        self.banner.show()

    def _go_process(self, mode):
        self.ctx.navigate.emit("processing:" + mode)

    def refresh(self):
        s, db = self.ctx.settings, self.ctx.db
        ok, why = self.ctx.is_configured()
        if not ok:
            self.banner.setText("Setup needed: " + why)
            self.banner.show()
        elif self.ctx.index_running:
            self.banner.setText("The client index is being built automatically in the background…")
            self.banner.show()
        elif not s.get("structure_template"):
            self.banner.setText("Tip: set a 'Sample folder structure (template)' in Settings so documents are filed into "
                                "exactly the folders your office already uses.")
            self.banner.show()
        else:
            self.banner.hide()
        self.paths.setText(f"Download folder: {s.get('download_folder') or '(not set)'}\n"
                           f"Client master directory: {s.get('client_root') or '(not set)'}")
        self.cards["clients"].setText(str(db.one("SELECT COUNT(*) c FROM clients WHERE status='Active'")["c"]))
        dl = Path(s.get("download_folder") or "")
        n = 0
        if dl.is_dir():
            n = sum(1 for p in dl.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED)
        self.cards["available"].setText(str(n))
        self.cards["moved"].setText(str(db.one("SELECT COUNT(*) c FROM file_records WHERE status=?", (E.ST_MOVED,))["c"]))
        self.cards["pending"].setText(str(len(self.ctx.engine().open_exceptions())) if ok else "–")
        last = db.one("SELECT * FROM batches WHERE status IN ('Completed','Cancelled') ORDER BY started_at DESC LIMIT 1")
        if last:
            errs = db.one("SELECT COUNT(*) c FROM file_records WHERE batch_id=? AND status=?", (last["batch_id"], E.ST_ERROR))["c"]
            dups = db.one("SELECT COUNT(*) c FROM file_records WHERE batch_id=? AND status=?", (last["batch_id"], E.ST_DUPLICATE))["c"]
            self.cards["errors"].setText(str(errs))
            self.cards["dups"].setText(str(dups))
            self.cards["last"].setText((last["finished_at"] or last["started_at"] or "")[:16].replace("T", " "))
        else:
            for k in ("errors", "dups"):
                self.cards[k].setText("0")
            self.cards["last"].setText("Never")
        self.cards["engine"].setText("OCR ready" if self.ctx.ocr.available() else "Text only")
        self.cards["engine"].setToolTip("Tesseract OCR found" if self.ctx.ocr.available() else
                                        "Tesseract OCR not installed: scanned documents will go to the Exception Centre")

    def _open_last_report(self):
        r = self.ctx.db.one("SELECT report_path FROM batches WHERE report_path IS NOT NULL AND report_path!='' ORDER BY started_at DESC LIMIT 1")
        if not r or not open_path(r["report_path"]):
            info(self, "No report found yet.")

    def _undo_last(self):
        rec = RecoveryEngine(self.ctx.db)
        b = rec.last_batch_id()
        if not b:
            info(self, "There is no filed batch to undo.")
            return
        n = self.ctx.db.one("SELECT COUNT(*) c FROM journal WHERE batch_id=? AND state='COMPLETED'", (b,))["c"]
        if not ask(self, f"Undo batch {b}? {n} file(s) will be moved back to their original names and locations.\n"
                         "Files that were changed after filing are left alone."):
            return
        res = rec.undo_batch(b)
        ok = sum(r.ok for r in res)
        bad = [r.reason for r in res if not r.ok]
        info(self, f"Restored {ok} of {len(res)} file(s)." + ("\n\nNot undone:\n" + "\n".join(bad[:10]) if bad else ""))
        self.ctx.data_changed.emit()


class ReportsPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.addWidget(page_title("Reports", "An Excel report is written after every batch."))
        self.table = make_table(["Report file", "Created", "Size (KB)"])
        self.table.doubleClicked.connect(self._open)
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        for t, fn in (("Open report", self._open), ("Open reports folder", lambda: open_path(self.ctx.report_dir())),
                      ("Refresh", self.refresh)):
            b = QPushButton(t)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        ctx.data_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        d = self.ctx.report_dir()
        files = sorted(d.glob("SmartFiling_Report_*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True) if d.exists() else []
        from datetime import datetime
        fill_table(self.table, [[f.name, datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                                 round(f.stat().st_size / 1024)] for f in files], data=[str(f) for f in files])

    def _open(self, *_):
        sel = selected_data(self.table)
        if sel:
            open_path(sel[0])


class AboutPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addWidget(page_title(APP_NAME, "Intelligent Offline Document Management System"))
        t = QLabel(
            f"<p><b>Version {APP_VERSION}</b></p>"
            "<p>Identifies, renames and files client documents for Chartered Accountancy offices.</p>"
            "<p><b>Privacy:</b> all processing happens on this computer. No document, extracted text or client identifier "
            "is ever sent over the internet. There is no telemetry and no online AI.</p>"
            "<p><b>Safety:</b> files are never overwritten or deleted. Uncertain documents stay in the download folder. "
            "Every move is journaled and can be undone.</p>"
            f"<p>Data folder: {data_dir()}</p>"
            "<p>Open-source components: PySide6 (LGPL), PyMuPDF (AGPL), Tesseract OCR (Apache-2.0), OpenCV (Apache-2.0), "
            "openpyxl, RapidFuzz, python-docx, xlrd, watchdog, Pillow. See documentation/LICENSES.md.</p>")
        t.setWordWrap(True)
        t.setTextFormat(Qt.RichText)
        lay.addWidget(t)
        lay.addStretch(1)
