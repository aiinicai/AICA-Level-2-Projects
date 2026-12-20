"""progress_ui.py - 'Filing progress' tab: every form's stage from approval to a complete folder."""
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import model, pipeline, theme

STEP_COLS = [("approved", "Approved"), ("json", "JSON"), ("uploaded", "Uploaded + signed"),
             ("f146", "146 PDF"), ("a146", "146 ARN"), ("filed145", "145 filed"), ("f145", "145 PDF/ARN"),
             ("udin", "UDIN page")]
STAGE_COLOURS = {"Complete": "#dcfce7", "UDIN downloaded": "#dcfce7", "145 downloaded": "#e0f2fe",
                 "145 filed": "#e0f2fe", "146 downloaded": "#fef9c3", "Uploaded and signed": "#fef9c3",
                 "JSON generated": "#ffedd5", "Approved": "#ffedd5"}


class ProgressTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.db = win, win.db
        lay = QVBoxLayout(self)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setObjectName("summary")
        lay.addWidget(self.summary)
        bar = QHBoxLayout()
        b_ref = QPushButton("Refresh")
        b_open = QPushButton("Open folder")
        self.b_run = QPushButton("Run selected...")
        self.b_all = QPushButton("Run all pending...")
        self.b_all.setObjectName("primary")
        for b in (self.b_run, self.b_all):
            b.setVisible(self.db.is_ca())
        bar.addStretch()
        for b in (b_ref, b_open, self.b_run, self.b_all):
            bar.addWidget(b)
        lay.addLayout(bar)
        cols = ["#", "Client", "Remittee", "Amount"] + [c for _, c in STEP_COLS] + ["Stage", "Next step"]
        self.table = QTableWidget(0, len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        h.setSectionResizeMode(len(cols) - 1, QHeaderView.Stretch)
        lay.addWidget(self.table)
        b_ref.clicked.connect(self.reload)
        b_open.clicked.connect(self.open_folder)
        self.b_run.clicked.connect(lambda: self.run(selected=True))
        self.b_all.clicked.connect(lambda: self.run(selected=False))
        self.table.doubleClicked.connect(self.open_folder)
        self.reload()

    def root(self):
        ca = self.db.ca_profile()
        return ca.get("download_root") or os.path.join(os.path.expanduser("~"), "Documents", "Form 146 filings")

    def reload(self):
        root = self.root()
        rows = [f for f in self.db.forms()]
        self.rows = rows
        self.table.setRowCount(len(rows))
        counts = {}
        for i, f in enumerate(rows):
            st, nxt, c = pipeline.stage(root, f)
            counts[st] = counts.get(st, 0) + 1
            r = f["data"]["remittance"]
            try:
                amt = f"{r.get('currency', '')} {float(r.get('amount_foreign') or 0):,.2f}"
            except ValueError:
                amt = str(r.get("amount_foreign", ""))
            vals = [f["id"], f["client_name"], f["remittee_name"], amt]
            vals += ["✓" if c[k] else "" for k, _ in STEP_COLS] + [st, nxt]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(str(v))
                if j == 0:
                    it.setData(Qt.UserRole, f["id"])
                if 4 <= j < 4 + len(STEP_COLS):
                    it.setTextAlignment(Qt.AlignCenter)
                    it.setBackground(QColor(theme.bg("#dcfce7" if v else "#f3f4f6")))
                if j == 4 + len(STEP_COLS):
                    it.setBackground(QColor(theme.bg(STAGE_COLOURS.get(st, "#ffffff"))))
                self.table.setItem(i, j, it)
        parts = [f"<b>{counts[s]}</b> {s}" for s in pipeline.STAGES if counts.get(s)]
        self.summary.setText("Forms by stage: " + (" &nbsp;|&nbsp; ".join(parts) if parts else "none yet"))

    def selected(self):
        ids = {self.table.item(i.row(), 0).data(Qt.UserRole) for i in self.table.selectedIndexes()}
        return [f for f in self.rows if f["id"] in ids]

    def open_folder(self, *_):
        sel = self.selected()
        root = self.root()
        path = pipeline.folder_path(root, sel[0]) if sel and sel[0].get("folder") else root
        if path and os.path.isdir(path) and hasattr(os, "startfile"):
            os.startfile(path)  # noqa: S606 - Windows Explorer
        else:
            QMessageBox.information(self, "Folder", path or "No folder yet.")

    def run(self, selected):
        root = self.root()
        pool = self.selected() if selected else self.rows
        forms = [f for f in pool if pipeline.needs(root, f)]
        if not forms:
            QMessageBox.information(self, "Run", "Nothing to run: forms must be Approved, and not yet complete.")
            return
        from .upload_ui import UploadDialog
        UploadDialog(self.db, forms, self).exec()
        self.reload()
