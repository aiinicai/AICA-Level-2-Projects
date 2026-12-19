from __future__ import annotations
import os, datetime
from PySide6.QtCore import Qt, Signal, QObject
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox, QCheckBox, QMessageBox,
                               QFileDialog, QTabWidget, QTreeWidget, QTreeWidgetItem, QSplitter, QListWidget, QInputDialog,
                               QDialog, QFormLayout, QDialogButtonBox, QPlainTextEdit, QHeaderView, QProgressBar)
from .common import (Page, make_table, fill, selected_data, card, btn, hbox, confirm, open_path, reveal, pick_folder,
                     STATUS_COLORS, fmt_bytes)
from .pages_a import run_dups, client_choices, fy_choices, doc_choices, combo
from .. import compliance, routing
from ..db import jload, connect
from ..fileops import FileOps, Skipped, new_batch
from ..watcher import DownloadsWatcher


# ============================================================ Duplicate finder
KIND_INFO = {
    "exact": ("Exact duplicates", "Byte-for-byte identical (size → partial hash → SHA-256)."),
    "content": ("Content duplicates", "Same document text with different bytes (re-saved, recompressed, new metadata)."),
    "version": ("Excel / Word versions", "Final, Final2, Final_new, Final_latest… — latest by modified date is recommended; older versions are optional to quarantine."),
    "image": ("Image duplicates", "Perceptual-hash matches: resized, compressed or re-saved copies."),
    "tally": ("Tally backups", "Grouped by company + FY; the latest valid backup is retained, others are suggestions only."),
}


class DupTab(QWidget):
    def __init__(self, ctx, kind):
        super().__init__()
        self.ctx, self.kind = ctx, kind
        l = QVBoxLayout(self)
        l.setContentsMargins(8, 8, 8, 8)
        info = QLabel(KIND_INFO[kind][1])
        info.setObjectName("subtitle")
        info.setWordWrap(True)
        l.addWidget(info)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Group / file", "Role", "Similarity", "Size", "Modified", "Location"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        for i, w in enumerate([420, 150, 80, 90, 130, 400]):
            self.tree.setColumnWidth(i, w)
        l.addWidget(self.tree, 1)
        self.sum = QLabel()
        l.addWidget(self.sum)
        label = "Quarantine checked older versions…" if kind in ("version", "tally") else "Quarantine checked duplicates…"
        l.addWidget(hbox(btn(label, self.quarantine, "primary"), btn("Open", self.open), btn("Show in folder", self.show),
                         btn("Check all suggested", lambda: self.setall(True)), btn("Uncheck all", lambda: self.setall(False))))

    def load(self):
        c = self.ctx.conn
        self.tree.clear()
        groups = c.execute("SELECT * FROM dup_groups WHERE kind=? ORDER BY id LIMIT 2000", (self.kind,)).fetchall()
        total = 0
        tot_bytes = 0
        for g in groups:
            mem = c.execute("SELECT m.role,m.score,f.* FROM dup_members m JOIN files f ON f.id=m.file_id WHERE m.group_id=? AND f.in_quarantine=0 "
                            "ORDER BY (m.role='keep') DESC, f.mtime DESC", (g["id"],)).fetchall()
            if len(mem) < 2:
                continue
            gi = QTreeWidgetItem([g["note"] or KIND_INFO[self.kind][0], f"{len(mem)} files", f"{(g['score'] or 0):.0%}", "", "", ""])
            gi.setFlags(gi.flags() & ~Qt.ItemIsUserCheckable)
            f = gi.font(0); f.setBold(True); gi.setFont(0, f)
            self.tree.addTopLevelItem(gi)
            for m in mem:
                keep = m["role"] == "keep"
                role = {"keep": "★ keep (recommended)", "duplicate": "duplicate", "older": "older version", "invalid": "invalid backup"}.get(m["role"], m["role"])
                it = QTreeWidgetItem([m["name"], role, f"{(m['score'] or 0):.0%}", fmt_bytes(m["size"]),
                                      datetime.datetime.fromtimestamp(m["mtime"] or 0).strftime("%Y-%m-%d %H:%M"), m["dir"]])
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                suggested = (not keep) and self.kind in ("exact", "content", "image")
                it.setCheckState(0, Qt.Checked if suggested else Qt.Unchecked)
                it.setData(0, Qt.UserRole, (m["id"], g["id"], keep))
                if keep:
                    it.setForeground(1, QBrush(QColor("#1E8E5A")))
                    it.setFlags(it.flags() & ~Qt.ItemIsUserCheckable)
                else:
                    total += 1
                    tot_bytes += m["size"] or 0
                gi.addChild(it)
            gi.setExpanded(len(groups) < 40)
        self.sum.setText(f"{len(groups):,} groups · {total:,} removable files · {fmt_bytes(tot_bytes)} potentially recoverable")

    def _items(self, checked_only=False):
        out = []
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            for j in range(g.childCount()):
                it = g.child(j)
                if not checked_only or it.checkState(0) == Qt.Checked:
                    out.append(it)
        return out

    def setall(self, on):
        for it in self._items():
            d = it.data(0, Qt.UserRole)
            if d and not d[2] and (it.flags() & Qt.ItemIsUserCheckable):
                it.setCheckState(0, Qt.Checked if on else Qt.Unchecked)

    def _path(self):
        s = self.tree.selectedItems()
        if s and s[0].data(0, Qt.UserRole):
            return self.ctx.conn.execute("SELECT path FROM files WHERE id=?", (s[0].data(0, Qt.UserRole)[0],)).fetchone()[0]

    def open(self):
        p = self._path()
        if p:
            open_path(p)

    def show(self):
        p = self._path()
        if p:
            reveal(p)

    def quarantine(self):
        items = [it for it in self._items(True) if it.data(0, Qt.UserRole) and not it.data(0, Qt.UserRole)[2]]
        if not items:
            QMessageBox.information(self, "Quarantine", "Tick the files you want to move to quarantine first.")
            return
        days = self.ctx.cfg["quarantine_days"]
        if not confirm(self, "Move to quarantine",
                       f"Move {len(items)} file(s) to the quarantine folder?\n\nNothing is deleted: files are kept for {days} days and can be restored "
                       f"from Activity ▸ Quarantine. Permanent deletion needs a separate explicit approval."):
            return
        ctx = self.ctx
        pairs = [(it.data(0, Qt.UserRole)[0], it.data(0, Qt.UserRole)[1]) for it in items]
        kind = self.kind

        def fn(prog, cancel):
            conn = connect(ctx.cfg["database_path"])
            ops, batch = FileOps(conn, ctx.cfg), new_batch("q")
            ok = sk = fail = 0
            errs = []
            for i, (fid, gid) in enumerate(pairs):
                try:
                    ops.quarantine(fid, reason=f"{kind} duplicate/version", group_id=gid, batch=batch)
                    ok += 1
                except Skipped:
                    sk += 1
                except Exception as e:  # noqa: BLE001
                    fail += 1
                    errs.append(str(e))
                prog("q", i + 1, len(pairs), f"Quarantined {ok}/{len(pairs)}")
            conn.close()
            return {"ok": ok, "skipped": sk, "failed": fail, "errors": errs, "batch": batch}

        def done(r):
            msg = f"Quarantined {r['ok']} file(s); {r['skipped']} busy/locked (queued for retry); {r['failed']} failed."
            ctx.toast.emit(msg + f" Batch {r['batch']}")
            if r["errors"]:
                QMessageBox.warning(self, "Some files were not moved", "\n".join(r["errors"][:10]))
        ctx.run_task("Quarantining", fn, done, self)


class DuplicatesPage(Page):
    title = "Duplicate Finder"
    subtitle = "Multi-stage detection. Nothing is ever deleted automatically – recommended copies are kept, the rest can go to quarantine."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.top = QLabel()
        self.root.addWidget(hbox(btn("Run duplicate detection", lambda: run_dups(ctx, self), "primary"), self.top))
        self.tabs = QTabWidget()
        self.tab = {}
        for k, (t, _) in KIND_INFO.items():
            self.tab[k] = DupTab(ctx, k)
            self.tabs.addTab(self.tab[k], t)
        self.root.addWidget(self.tabs, 1)

    def refresh(self):
        from ..duplicates import summary
        s = summary(self.ctx.conn)
        self.top.setText(f"<b>{s['duplicate_files']:,}</b> duplicate files in {s['groups']:,} groups · <b>{fmt_bytes(s['recoverable_bytes'])}</b> recoverable")
        for k, t in self.tab.items():
            t.load()
            n = self.ctx.conn.execute("SELECT COUNT(*) FROM dup_groups WHERE kind=?", (k,)).fetchone()[0]
            self.tabs.setTabText(list(KIND_INFO).index(k), f"{KIND_INFO[k][0]} ({n})")


# ============================================================ Missing documents
class OverrideDialog(QDialog):
    def __init__(self, parent, label):
        super().__init__(parent)
        self.setWindowTitle(f"Override – {label}")
        self.resize(420, 200)
        f = QFormLayout(self)
        self.st = QComboBox()
        self.st.addItem("Waive – not applicable / received elsewhere", "waived")
        self.st.addItem("Clear override", "clear")
        self.rem = QPlainTextEdit()
        self.rem.setPlaceholderText("Remarks (required for waivers)…")
        f.addRow("Action", self.st)
        f.addRow("Remarks", self.rem)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)


class MissingPage(Page):
    title = "Missing Document Checker"
    subtitle = "Required documents come from the configurable matrix (by client category, FY, GST applicability and client flags)."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.rows = []
        self.client = QComboBox()
        self.fy = QComboBox()
        self.only = QCheckBox("Only incomplete")
        self.only.setChecked(True)
        for w in (self.client, self.fy):
            w.currentIndexChanged.connect(self.render)
        self.only.toggled.connect(self.render)
        self.root.addWidget(hbox(self.client, self.fy, self.only, btn("Export pending list…", self.export, "primary"),
                                 btn("Set override…", self.override), btn("Export matrix…", self.exp_matrix), btn("Import matrix…", self.imp_matrix)))
        sp = QSplitter(Qt.Vertical)
        self.summary = make_table(["Client", "FY", "Completion", "Required", "Available", "Missing documents"])
        self.summary.itemSelectionChanged.connect(self.sel_changed)
        self.detail = make_table(["Client", "FY", "Document", "Status", "Files", "Remarks"])
        sp.addWidget(self.summary)
        sp.addWidget(self.detail)
        sp.setSizes([300, 300])
        self.root.addWidget(sp, 1)

    def refresh(self):
        c = self.ctx.conn
        self.rows = compliance.check(c, self.ctx.cfg)
        for cb, first, items in ((self.client, "All clients", [(r[1], r[1]) for r in client_choices(c)] if False else [(r["name"], r["name"]) for r in c.execute("SELECT name FROM clients WHERE active=1 ORDER BY name")]),
                                 (self.fy, "All FYs", [(x, x) for x in sorted({r["fy"] for r in self.rows}, reverse=True)])):
            cur = cb.currentData()
            cb.blockSignals(True)
            cb.clear()
            cb.addItem(first, None)
            for k, v in items:
                cb.addItem(v, k)
            cb.setCurrentIndex(max(cb.findData(cur), 0))
            cb.blockSignals(False)
        self.render()

    def _filtered(self):
        rows = self.rows
        if self.client.currentData():
            rows = [r for r in rows if r["client"] == self.client.currentData()]
        if self.fy.currentData():
            rows = [r for r in rows if r["fy"] == self.fy.currentData()]
        return rows

    def render(self, *_):
        rows = self._filtered()
        comp = compliance.completion(rows)
        data, colors = [], {}
        for i, a in enumerate(sorted(comp.values(), key=lambda a: (a["pct"], a["client"]))):
            if self.only.isChecked() and a["pct"] >= 100:
                continue
            colors[(len(data), 2)] = "#1E8E5A" if a["pct"] >= 100 else ("#C77700" if a["pct"] >= 50 else "#C62F3E")
            data.append(([a["client"], a["fy"], (f"{a['pct']:.0f}%", a["pct"]), a["required"], a["ok"], ", ".join(a["missing"]) or "—"],
                         (a["client_id"], a["fy"])))
        fill(self.summary, data, [220, 80, 90, 70, 70, 0], colors)
        self.sel_changed()

    def sel_changed(self):
        sel = selected_data(self.summary)
        rows = self._filtered()
        if sel:
            rows = [r for r in rows if (r["client_id"], r["fy"]) == sel[0]]
        elif self.only.isChecked():
            rows = [r for r in rows if r["status"] == "missing"]
        data, colors = [], {}
        for r in rows:
            colors[(len(data), 3)] = STATUS_COLORS.get(r["status"])
            data.append(([r["client"], r["fy"], r["doc_label"], r["status"], r["count"], r["remarks"]], (r["client_id"], r["fy"], r["doc_type"], r["doc_label"])))
        fill(self.detail, data, [220, 80, 220, 90, 50, 0], colors)

    def export(self):
        p, _ = QFileDialog.getSaveFileName(self, "Export pending documents", "pending_documents.xlsx", "Excel (*.xlsx)")
        if p:
            compliance.export_pending(self._filtered(), p)
            open_path(os.path.dirname(p))

    def override(self):
        s = selected_data(self.detail)
        if not s:
            QMessageBox.information(self, "Override", "Select a document row in the lower table first.")
            return
        cid, fy, dt, label = s[0]
        d = OverrideDialog(self, label)
        if d.exec():
            st, rem = d.st.currentData(), d.rem.toPlainText().strip()
            if st == "waived" and not rem:
                QMessageBox.warning(self, "Remarks required", "Please give a remark for the waiver (audit trail).")
                return
            compliance.set_override(self.ctx.conn, cid, fy, dt, st, rem)
            self.ctx.changed.emit()

    def exp_matrix(self):
        p, _ = QFileDialog.getSaveFileName(self, "Export requirement matrix", "document_requirement_matrix.xlsx", "Excel (*.xlsx)")
        if p:
            compliance.export_matrix(self.ctx.cfg, p)
            open_path(os.path.dirname(p))

    def imp_matrix(self):
        p, _ = QFileDialog.getOpenFileName(self, "Import requirement matrix", "", "Excel (*.xlsx)")
        if p:
            r = compliance.import_matrix(self.ctx.cfg, p)
            self.ctx.cfg.save()
            QMessageBox.information(self, "Imported", f"{r['rules']} rules loaded.")
            self.ctx.changed.emit()


# ============================================================ Review queue
class ReviewPage(Page):
    title = "Review Queue"
    subtitle = "Uncertain files wait here. Correct them once – the app learns a rule for similar file names."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.t = make_table(["Filename", "Suggested client", "Suggested FY", "Document type", "Confidence", "Suggested destination", "Reason for uncertainty"], multi=False)
        self.t.itemSelectionChanged.connect(self.sel)
        self.root.addWidget(self.t, 1)
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        self.client = QComboBox()
        self.client.setMinimumWidth(240)
        self.fy = QComboBox()
        self.fy.setEditable(True)
        self.doc = QComboBox()
        self.learn = QCheckBox("Learn rule")
        self.learn.setChecked(True)
        for lbl, w in (("Client", self.client), ("FY", self.fy), ("Document", self.doc)):
            h.addWidget(QLabel(lbl))
            h.addWidget(w)
        h.addWidget(self.learn)
        h.addWidget(btn("Apply && move", lambda: self.apply(True), "primary"))
        h.addWidget(btn("Apply only", lambda: self.apply(False)))
        h.addWidget(btn("Skip", self.skip))
        h.addWidget(btn("Open file", self.open))
        h.addStretch(1)
        self.root.addWidget(box)

    def refresh(self):
        c, cfg = self.ctx.conn, self.ctx.cfg
        for cb, items, any_ in ((self.client, client_choices(c), "(none)"), (self.doc, doc_choices(cfg), "(none)")):
            cur = cb.currentData()
            cb.blockSignals(True)
            cb.clear()
            cb.addItem(any_, None)
            for k, v in items:
                cb.addItem(v, k)
            cb.setCurrentIndex(max(cb.findData(cur), 0))
            cb.blockSignals(False)
        cur = self.fy.currentText()
        self.fy.clear()
        self.fy.addItem("")
        self.fy.addItems(fy_choices(c, cfg))
        self.fy.setCurrentText(cur)
        labels = {k: v["label"] for k, v in cfg["doc_types"].items()}
        rows = c.execute("SELECT r.*, f.name, f.path, cl.name AS client FROM review_queue r JOIN files f ON f.id=r.file_id "
                         "LEFT JOIN clients cl ON cl.id=r.suggested_client_id WHERE r.status='pending' AND f.deleted=0 "
                         "ORDER BY r.confidence DESC LIMIT 3000").fetchall()
        fill(self.t, [([r["name"], r["client"] or "—", r["fy"] or "—", labels.get(r["doc_type"], r["doc_type"] or "—"),
                        (f"{(r['confidence'] or 0):.0%}", r["confidence"] or 0), r["dest"] or "—", r["reason"] or ""], r["id"]) for r in rows],
             [200, 150, 80, 140, 80, 230, 0])
        self.subtitle_hint = len(rows)

    def _cur(self):
        s = selected_data(self.t)
        return s[0] if s else None

    def sel(self):
        rid = self._cur()
        if not rid:
            return
        r = self.ctx.conn.execute("SELECT * FROM review_queue WHERE id=?", (rid,)).fetchone()
        self.client.setCurrentIndex(max(self.client.findData(r["suggested_client_id"]), 0))
        self.doc.setCurrentIndex(max(self.doc.findData(r["doc_type"]), 0))
        self.fy.setCurrentText(r["fy"] or "")

    def apply(self, move):
        rid = self._cur()
        if not rid:
            return
        cid, dt, fy = self.client.currentData(), self.doc.currentData(), self.fy.currentText().strip() or None
        if not cid:
            QMessageBox.information(self, "Review", "Choose a client first.")
            return
        try:
            res = routing.resolve_review(self.ctx.conn, self.ctx.cfg, rid, cid, fy, dt, move=move, learn=self.learn.isChecked())
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Could not apply", str(e))
            return
        if move and not res:
            self.ctx.toast.emit("Saved. The file could not be moved yet (missing FY/type, or locked/syncing) – see retry queue.")
        self.ctx.changed.emit()

    def skip(self):
        rid = self._cur()
        if rid:
            routing.skip_review(self.ctx.conn, rid)
            self.ctx.changed.emit()

    def open(self):
        rid = self._cur()
        if rid:
            p = self.ctx.conn.execute("SELECT f.path FROM review_queue r JOIN files f ON f.id=r.file_id WHERE r.id=?", (rid,)).fetchone()
            if p:
                open_path(p[0])


# ============================================================ Downloads automation
class _Bridge(QObject):
    event = Signal(dict)


class DownloadsPage(Page):
    title = "Downloads Automation"
    subtitle = "Watches folders, waits until a download finishes, classifies it and either files it or sends it to the Review Queue."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.bridge = _Bridge()
        self.bridge.event.connect(self.on_event)
        self.status = QLabel()
        self.root.addWidget(hbox(self.status, btn("Start watching", self.start, "primary"), btn("Stop", self.stop),
                                 btn("Process existing files now", self.process_existing)))
        self.auto = QCheckBox("Automatically move high-confidence files (otherwise everything goes to the Review Queue)")
        self.auto.toggled.connect(self.save)
        self.root.addWidget(self.auto)
        self.root.addWidget(QLabel("Watched folders"))
        self.folders = QListWidget()
        self.folders.setMaximumHeight(110)
        self.root.addWidget(self.folders)
        self.root.addWidget(hbox(btn("Add folder…", self.add), btn("Remove selected", self.rem)))
        self.root.addWidget(QLabel("Live log"))
        self.log = make_table(["Time", "Event", "Detail"])
        self.root.addWidget(self.log, 1)
        self._rows = []

    def refresh(self):
        w = self.ctx.cfg["watcher"]
        self.auto.blockSignals(True)
        self.auto.setChecked(w["auto_move"])
        self.auto.blockSignals(False)
        self.folders.clear()
        self.folders.addItems(w["folders"])
        run = self.ctx.watcher is not None and self.ctx.watcher.running
        self.status.setText("<span style='color:#1E8E5A'>● Watching</span>" if run else "<span style='color:#C62F3E'>● Stopped</span>")

    def save(self, *_):
        self.ctx.cfg["watcher"]["auto_move"] = self.auto.isChecked()
        self.ctx.cfg["watcher"]["folders"] = [self.folders.item(i).text() for i in range(self.folders.count())]
        self.ctx.cfg.save()

    def add(self):
        f = pick_folder(self, "Folder to watch")
        if f:
            self.folders.addItem(f)
            self.save()

    def rem(self):
        for it in self.folders.selectedItems():
            self.folders.takeItem(self.folders.row(it))
        self.save()

    def start(self):
        self.save()
        if self.ctx.watcher and self.ctx.watcher.running:
            return
        self.ctx.watcher = DownloadsWatcher(self.ctx.cfg, lambda ev: self.bridge.event.emit(ev))
        try:
            self.ctx.watcher.start()
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Cannot start", str(e))
            self.ctx.watcher = None
        self.refresh()

    def stop(self):
        if self.ctx.watcher:
            self.ctx.watcher.stop()
            self.ctx.watcher = None
        self.refresh()

    def on_event(self, ev):
        t = datetime.datetime.now().strftime("%H:%M:%S")
        self._rows.insert(0, ([t, ev.get("action", ""), ev.get("detail", "")], None))
        self._rows = self._rows[:300]
        fill(self.log, self._rows, [80, 100, 0])
        if ev.get("action") in ("moved", "review"):
            self.ctx.changed.emit()

    def process_existing(self):
        if not confirm(self, "Process existing files", "Classify every file currently in the watched folders (files are moved only if confidence is high)?"):
            return
        ctx = self.ctx
        folders = [self.folders.item(i).text() for i in range(self.folders.count())]

        def fn(prog, cancel):
            conn = connect(ctx.cfg["database_path"])
            files = [os.path.join(f, n) for f in folders if os.path.isdir(f) for n in os.listdir(f) if os.path.isfile(os.path.join(f, n))]
            res = {"moved": 0, "review": 0, "other": 0}
            for i, p in enumerate(files):
                if cancel.is_set():
                    break
                r = routing.process_new_file(ctx.cfg, p, conn)
                res[r["action"] if r["action"] in ("moved", "review") else "other"] += 1
                self.bridge.event.emit(r)
                prog("watch", i + 1, len(files), p)
            conn.close()
            return res
        ctx.run_task("Processing downloads", fn, lambda r: ctx.toast.emit(f"Processed: {r['moved']} moved, {r['review']} to review, {r['other']} other"), self)
