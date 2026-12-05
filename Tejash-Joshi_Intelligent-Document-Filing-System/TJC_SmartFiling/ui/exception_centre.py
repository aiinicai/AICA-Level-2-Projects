"""Exception Centre: review unresolved documents, correct, reprocess."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QPushButton, QScrollArea, QSpinBox, QSplitter,
                               QVBoxLayout, QWidget)

from core.client_master import ClientMaster
from core.errors import ERRORS
from core.processing_engine import Overrides
from ui.folder_mapping_ui import _category_items
from ui.widgets import fill_table, info, make_table, open_path, page_title, selected_data


class ExceptionCentrePage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.current = None
        lay = QVBoxLayout(self)
        lay.addWidget(page_title("Exception Centre",
                                 "Documents that could not be filed safely, unchanged: duplicates are in the DUPLICATE folder, documents that need a check in a MANUAL CHECK folder. "
                                 "The document type is always recognised automatically; correct the client, date or destination if needed and click Reprocess."))
        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.table = make_table(["Original file", "Now in", "Error", "Suggested client", "Suggested type", "Date", "Score", "Batch"])
        self.table.itemSelectionChanged.connect(self._select)
        ll.addWidget(self.table, 1)
        b = QPushButton("Refresh")
        b.clicked.connect(self.refresh)
        ll.addWidget(b)
        split.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        self.preview = QLabel("Select a document")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(260)
        sc = QScrollArea()
        sc.setWidget(self.preview)
        sc.setWidgetResizable(True)
        rl.addWidget(sc, 2)
        self.reason = QLabel("")
        self.reason.setWordWrap(True)
        self.reason.setObjectName("BannerRed")
        rl.addWidget(self.reason)
        g = QGroupBox("Corrections")
        f = QFormLayout(g)
        self.client = QComboBox()
        self.use_date = QCheckBox("Set document date")
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd-MM-yyyy")
        dh = QHBoxLayout()
        dh.addWidget(self.use_date)
        dh.addWidget(self.date)
        self.use_fy = QCheckBox("Set financial year starting")
        self.fy = QSpinBox()
        self.fy.setRange(2000, 2100)
        self.fy.setValue(date.today().year if date.today().month >= 4 else date.today().year - 1)
        fh = QHBoxLayout()
        fh.addWidget(self.use_fy)
        fh.addWidget(self.fy)
        self.fname = QLineEdit()
        self.fname.setPlaceholderText("(automatic)")
        self.dest = QLineEdit()
        self.dest.setPlaceholderText("(automatic from folder templates)")
        bd = QPushButton("…")
        bd.clicked.connect(self._pick_dest)
        dsh = QHBoxLayout()
        dsh.addWidget(self.dest, 1)
        dsh.addWidget(bd)
        self.remember_alias = QCheckBox("Remember this name as an alternative name of the client:")
        self.alias = QLineEdit()
        f.addRow("Client", self.client)
        self.detected = QLabel("")
        self.detected.setWordWrap(True)
        f.addRow("Document type", self.detected)
        f.addRow("Date", dh)
        f.addRow("Financial year", fh)
        f.addRow("Filename", self.fname)
        f.addRow("Destination", dsh)
        f.addRow(self.remember_alias)
        f.addRow("", self.alias)
        rl.addWidget(g)
        row = QHBoxLayout()
        for t, fn, prim in (("Reprocess", self._reprocess, True), ("Enter password…", self._password, False),
                            ("Open file", lambda: self.current and open_path(self.current["current_path"]), False)):
            b = QPushButton(t)
            if prim:
                b.setObjectName("Primary")
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        rl.addLayout(row)
        split.addWidget(right)
        split.setSizes([620, 520])
        lay.addWidget(split, 1)
        ctx.data_changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.client.clear()
        self.client.addItem("(keep suggested)", None)
        for c in ClientMaster(self.ctx.db).list_clients(status="Active"):
            self.client.addItem(f"{c['folder_name']}  [{c['verification_status']}]", c["id"])
        rows = self.ctx.engine().open_exceptions() if self.ctx.is_configured()[0] else []
        labels = dict((cid, lab) for cid, lab, _ in _category_items())
        labels["invoice"] = "Tax Invoice (purchase/sales undecided)"
        out = []
        for r in rows:
            where = {"duplicate": "DUPLICATE folder", "manual": "MANUAL CHECK folder"}.get(r.get("parked") or "", "Download folder")
            out.append([r["original_name"], where, f"{r['error_code'] or ''} {r['error_desc'] or ''}".strip() or r["status"],
                        r["client_name"], labels.get(r["category"], r["category"] or ""), r["doc_date"],
                        f"{r['score']:.0f}" if r["score"] else "", r["batch_id"]])
        fill_table(self.table, out, data=[dict(r) for r in rows])

    def _select(self):
        sel = selected_data(self.table)
        if not sel:
            return
        r = self.current = sel[0]
        code = r["error_code"] or ""
        e = ERRORS.get(code)
        extra = json.loads(r["extra_json"] or "{}")
        sugg = extra.get("suggestions") or []
        stext = ", ".join(f"{s['client']} ({s['score']:.0f}, {s['method']})" for s in sugg[:4])
        self.reason.setText(f"<b>{code} {e[1] if e else r['status']}</b><br>{r['error_desc'] or ''}<br>"
                            f"<i>Suggested action:</i> {e[3] if e else '-'}" + (f"<br><i>Possible clients:</i> {stext}" if stext else ""))
        i = self.client.findData(r["client_id"]) if r["client_id"] else 0
        self.client.setCurrentIndex(max(0, i))
        lab = extra.get("category_label") or ""
        if r["category"]:
            self.detected.setText(f"<b>{lab}</b> (recognised automatically)")
        elif r["client_id"] and extra.get("dest_dir"):
            self.detected.setText("<i>Not recognised.</i> Client and destination were selected automatically from the "
                                  "client index — check them and click Reprocess to file it as an other document.")
        else:
            self.detected.setText("<i>Not recognised.</i> To file it anyway, choose the client, the destination folder and a filename.")
        self.use_date.setChecked(False)
        if r["doc_date"]:
            y, m, d = map(int, r["doc_date"].split("-"))
            self.date.setDate(QDate(y, m, d))
        self.use_fy.setChecked(False)
        # unrecognised type: pre-fill the proposal (client from the client index, folder inside its client folder)
        proposal = not r["category"] and r["client_id"] and extra.get("dest_dir")
        self.fname.setText(r["new_name"] or "" if proposal else "")
        self.dest.setText(extra.get("dest_dir") or "" if proposal else "")
        self.alias.setText("")
        self.remember_alias.setChecked(False)
        self._render(Path(r["current_path"]))

    def _render(self, p: Path):
        self.preview.setPixmap(QPixmap())
        try:
            ext = p.suffix.lower()
            if ext == ".pdf":
                import fitz
                doc = fitz.open(str(p))
                if doc.needs_pass and self.ctx.passwords.get(str(p)):
                    doc.authenticate(self.ctx.passwords[str(p)])
                if doc.needs_pass:
                    self.preview.setText("Password-protected PDF")
                    return
                pix = doc[0].get_pixmap(dpi=70)
                img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
                doc.close()
                self.preview.setPixmap(QPixmap.fromImage(img))
            elif ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
                pm = QPixmap(str(p))
                self.preview.setPixmap(pm.scaledToWidth(min(500, pm.width() or 500), Qt.SmoothTransformation))
            else:
                self.preview.setText(f"No preview for {ext} files — use 'Open file'.")
        except Exception as e:
            self.preview.setText(f"Preview not available ({e.__class__.__name__})")

    def _pick_dest(self):
        start = ""
        cid = self.client.currentData() or (self.current or {}).get("client_id")
        if cid:
            start = ClientMaster(self.ctx.db).get(cid)["folder_path"] or ""
        p = QFileDialog.getExistingDirectory(self, "Destination folder (inside the client's folder)", start)
        if p:
            self.dest.setText(p)

    def _password(self):
        if not self.current:
            return
        pw, ok = QInputDialog.getText(self, "Password", "Password (kept in memory only, never saved):", QLineEdit.Password)
        if ok and pw:
            self.ctx.passwords[self.current["current_path"]] = pw
            self._reprocess()

    def _reprocess(self):
        r = self.current
        if not r:
            info(self, "Select a document first.")
            return
        p = Path(r["current_path"])
        if not p.exists():
            info(self, "The file is no longer in the download folder.")
            self.refresh()
            return
        qd = self.date.date()
        ov = Overrides(
            client_id=self.client.currentData() or None,
            doc_date=date(qd.year(), qd.month(), qd.day()) if self.use_date.isChecked() else None,
            fy_start=self.fy.value() if self.use_fy.isChecked() else None,
            filename=self.fname.text().strip() or None,
            dest_dir=self.dest.text().strip() or None)
        res = self.ctx.engine().reprocess(
            p, ov, remember_alias=self.alias.text().strip() if self.remember_alias.isChecked() else "")
        if res.status == "Moved":
            info(self, f"Filed as:\n{res.dest_path}")
        else:
            info(self, f"Still not filed: {res.error_code} {res.error_desc}\n\nProposed: {res.dest_path or '-'}")
        self.ctx.data_changed.emit()
