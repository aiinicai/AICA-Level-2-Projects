from __future__ import annotations
import os, json, datetime
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit, QComboBox, QPlainTextEdit,
                               QDialog, QFormLayout, QDialogButtonBox, QCheckBox, QMessageBox, QFileDialog, QTabWidget,
                               QMenu, QApplication, QTableWidgetItem)
from .common import (Page, make_table, fill, selected_data, card, btn, hbox, confirm, open_path, reveal, pick_folder,
                     STATUS_COLORS, fmt_bytes)
from .. import clients as CL, compliance, routing
from ..classifier import Classifier
from ..db import jload, jdump, tx
from ..defaults import CLIENT_CATEGORIES, recent_fys
from ..fileops import FileOps, new_batch
from ..scanner import Scanner, reclassify_all
from ..duplicates import summary as dup_summary


def client_choices(conn):
    return [(r["id"], f"{r['name']}" + (f"  ({r['pan']})" if r["pan"] else ""))
            for r in conn.execute("SELECT id,name,pan FROM clients WHERE active=1 ORDER BY name")]


def fy_choices(conn, cfg):
    s = {r[0] for r in conn.execute("SELECT DISTINCT fy FROM files WHERE fy IS NOT NULL")}
    s |= set(recent_fys(4))
    for r in conn.execute("SELECT fys FROM clients"):
        s |= {x.strip() for x in (r[0] or "").split(",") if x.strip()}
    return sorted(s, reverse=True)


def doc_choices(cfg):
    return [(k, v["label"]) for k, v in cfg["doc_types"].items()]


def combo(items, any_text=None, editable=False):
    c = QComboBox()
    c.setEditable(editable)
    if any_text is not None:
        c.addItem(any_text, None)
    for k, v in items:
        c.addItem(v, k)
    return c


# ============================================================ Dashboard
class Dashboard(Page):
    title = "Dashboard"
    subtitle = "Overview of everything indexed across your source folders."

    def __init__(self, ctx):
        super().__init__(ctx)
        g = QGridLayout()
        g.setSpacing(12)
        self.cards = {}
        defs = [("files", "Total files indexed"), ("clients", "Total clients"), ("storage", "Storage indexed"),
                ("dups", "Duplicates identified"), ("recover", "Space recoverable"), ("uncls", "Unclassified documents"),
                ("missing", "Missing documents"), ("attn", "Files requiring attention")]
        for i, (k, t) in enumerate(defs):
            c = card(t)
            self.cards[k] = c
            g.addWidget(c, i // 4, i % 4)
        self.root.addLayout(g)
        row = QHBoxLayout()
        row.addWidget(btn("Scan source folders", self.scan, "primary"))
        row.addWidget(btn("Organise high-confidence files…", self.organise))
        row.addWidget(btn("Find duplicates", self.dups))
        row.addStretch(1)
        self.root.addLayout(row)
        self.hint = QLabel()
        self.hint.setObjectName("subtitle")
        self.hint.setWordWrap(True)
        self.root.addWidget(self.hint)
        self.root.addWidget(QLabel("Recent activity"))
        self.log = make_table(["When", "Action", "Detail"])
        self.root.addWidget(self.log, 1)

    def refresh(self):
        c = self.ctx.conn
        one = lambda q: c.execute(q).fetchone()[0] or 0
        live = "deleted=0 AND in_quarantine=0"
        self.cards["files"].value.setText(f"{one(f'SELECT COUNT(*) FROM files WHERE {live}'):,}")
        self.cards["clients"].value.setText(f"{one('SELECT COUNT(*) FROM clients WHERE active=1'):,}")
        self.cards["storage"].value.setText(fmt_bytes(one(f"SELECT SUM(size) FROM files WHERE {live}")))
        ds = dup_summary(c)
        self.cards["dups"].value.setText(f"{ds['duplicate_files']:,}")
        self.cards["dups"].hint.setText(f"in {ds['groups']:,} groups")
        self.cards["recover"].value.setText(fmt_bytes(ds["recoverable_bytes"]))
        unc = one(f"SELECT COUNT(*) FROM files WHERE {live} AND stage=2 AND status='unclassified'")
        self.cards["uncls"].value.setText(f"{unc:,}")
        miss = sum(1 for r in compliance.check(c, self.ctx.cfg) if r["status"] == "missing")
        self.cards["missing"].value.setText(f"{miss:,}")
        attn = one("SELECT COUNT(*) FROM review_queue WHERE status='pending'") + \
            one(f"SELECT COUNT(*) FROM files WHERE {live} AND (pwd=1 OR sec_flags<>'')")
        self.cards["attn"].value.setText(f"{attn:,}")
        self.cards["attn"].hint.setText("review queue + security flags")
        rows = [([r["ts"], r["action"], r["detail"]], None)
                for r in c.execute("SELECT ts,action,detail FROM audit ORDER BY id DESC LIMIT 15")]
        fill(self.log, rows, [150, 150, 0])
        cfg = self.ctx.cfg
        msgs = []
        if not cfg["source_folders"]:
            msgs.append("① Add a source folder in Settings (or just click Scan and pick one).")
        if not one("SELECT COUNT(*) FROM clients"):
            msgs.append("② Add clients (Client Master) so documents can be matched by PAN/GSTIN.")
        from ..ocr import find_tesseract
        if cfg["ocr"]["enabled"] and not find_tesseract(cfg["ocr"]):
            msgs.append("Tesseract OCR not found – scanned PDFs/images will go to the review queue (Settings ▸ Scanning).")
        self.hint.setText("   ".join(msgs))

    def scan(self):
        cfg = self.ctx.cfg
        roots = [r for r in cfg["source_folders"] if os.path.isdir(r)]
        if not roots:
            f = pick_folder(self, "Choose a folder to scan")
            if not f:
                return
            roots = [f]
            if confirm(self, "Remember folder", f"Add this folder to your source folders?\n{f}"):
                cfg["source_folders"].append(f)
                cfg.save()
        run_scan(self.ctx, roots, self)

    def organise(self):
        organise_dialog(self.ctx, self)

    def dups(self):
        run_dups(self.ctx, self)


def run_scan(ctx, roots, parent):
    def fn(prog, cancel):
        return Scanner(ctx.cfg, prog, cancel).run(roots)

    def done(st):
        ctx.toast.emit(f"Scan {'cancelled' if st['cancelled'] else 'complete'}: {st['seen']:,} files, "
                       f"{st['new']:,} new, {st['changed']:,} changed, {st['removed']:,} removed")
    ctx.run_task("Scanning", fn, done, parent)


def run_dups(ctx, parent):
    from ..duplicates import DuplicateEngine

    def fn(prog, cancel):
        return DuplicateEngine(ctx.cfg, prog, cancel).run_all()

    def done(r):
        s = r["summary"]
        ctx.toast.emit(f"Duplicate analysis finished: {s['duplicate_files']:,} duplicate files in {s['groups']:,} groups, "
                       f"{fmt_bytes(s['recoverable_bytes'])} recoverable")
    ctx.run_task("Duplicate detection", fn, done, parent)


def organise_dialog(ctx, parent):
    c = ctx.conn
    rows = c.execute("SELECT f.id,f.name,f.path,f.suggested_dest,f.confidence,cl.name AS client FROM files f JOIN clients cl ON cl.id=f.client_id "
                     "WHERE f.status='ready' AND f.deleted=0 AND f.in_quarantine=0 ORDER BY cl.name, f.name LIMIT 5000").fetchall()
    if not rows:
        QMessageBox.information(parent, "Organise", "No high-confidence files are waiting to be organised.")
        return
    dlg = QDialog(parent)
    dlg.setWindowTitle("Organise files – preview")
    dlg.resize(1000, 520)
    l = QVBoxLayout(dlg)
    l.addWidget(QLabel(f"{len(rows):,} files will be MOVED (never overwritten; every move is logged and can be undone). Untick files to skip."))
    t = make_table(["Move", "File", "Client", "Conf.", "From", "To"])
    t.setSelectionMode(t.SelectionMode.NoSelection)
    t.setSortingEnabled(False)
    t.setRowCount(len(rows))
    for i, r in enumerate(rows):
        it = QTableWidgetItem()
        it.setCheckState(Qt.Checked)
        it.setData(Qt.UserRole, r["id"])
        t.setItem(i, 0, it)
        for j, v in enumerate([r["name"], r["client"], f"{r['confidence']:.0%}", os.path.dirname(r["path"]), r["suggested_dest"]], 1):
            t.setItem(i, j, QTableWidgetItem(str(v)))
    for j, w in enumerate([50, 220, 160, 50, 260]):
        t.setColumnWidth(j, w)
    l.addWidget(t, 1)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText("Move files")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    l.addWidget(bb)
    if dlg.exec() != QDialog.Accepted:
        return
    ids = [t.item(i, 0).data(Qt.UserRole) for i in range(t.rowCount()) if t.item(i, 0).checkState() == Qt.Checked]

    def fn(prog, cancel):
        from ..db import connect
        conn = connect(ctx.cfg["database_path"])
        try:
            return routing.organise_ready(conn, ctx.cfg, prog, ids)
        finally:
            conn.close()

    def done(r):
        ctx.toast.emit(f"Organised: {r['moved']} moved, {r['skipped']} deferred to retry queue, {r['failed']} failed. "
                       f"Batch {r['batch']} (undo in Activity log)")
        if r["errors"]:
            QMessageBox.warning(parent, "Some files were not moved", "\n".join(r["errors"][:15]))
    ctx.run_task("Organising files", fn, done, parent)


# ============================================================ Client master
class ClientDialog(QDialog):
    def __init__(self, ctx, client=None, parent=None):
        super().__init__(parent)
        self.ctx, self.client = ctx, client
        self.setWindowTitle("Edit client" if client else "New client")
        self.resize(540, 580)
        f = QFormLayout(self)
        self.name = QLineEdit()
        self.pan = QLineEdit()
        self.pan.setMaxLength(10)
        self.cin = QLineEdit()
        self.gst = QPlainTextEdit()
        self.gst.setPlaceholderText("One GSTIN per line")
        self.gst.setFixedHeight(70)
        self.cat = QComboBox()
        self.cat.addItems(CLIENT_CATEGORIES)
        self.cat.setEditable(True)
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Blank = <destination root>/<client name>")
        fb = btn("Browse…", lambda: self.folder.setText(pick_folder(self, "Client folder") or self.folder.text()))
        self.fys = QLineEdit()
        self.fys.setPlaceholderText("e.g. 2023-24, 2024-25, 2025-26 (blank = last 3 FYs)")
        self.alias = QPlainTextEdit()
        self.alias.setPlaceholderText("Other known names, one per line")
        self.alias.setFixedHeight(60)
        self.f_audit = QCheckBox("Tax audit applicable")
        self.f_9c = QCheckBox("GSTR-9C applicable")
        self.f_books = QCheckBox("Maintains books / financial statements")
        self.notes = QLineEdit()
        for lbl, w in (("Client name *", self.name), ("PAN", self.pan), ("GSTIN(s)", self.gst), ("CIN", self.cin),
                       ("Category", self.cat), ("Default folder", hbox(self.folder, fb, stretch_after=False)),
                       ("Applicable FYs", self.fys), ("Aliases", self.alias),
                       ("Requirement flags", hbox(self.f_audit, self.f_9c, self.f_books, stretch_after=False)),
                       ("Notes", self.notes)):
            f.addRow(lbl, w)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        if client:
            self.name.setText(client["name"])
            self.pan.setText(client["pan"] or "")
            self.cin.setText(client["cin"] or "")
            self.gst.setPlainText("\n".join(client["gstins"]))
            self.cat.setCurrentText(client["category"])
            self.folder.setText(client["folder"] or "")
            self.fys.setText(client["fys"] or "")
            self.alias.setPlainText("\n".join(client["aliases"]))
            self.notes.setText(client["notes"] or "")
            fl = client["flags"]
            self.f_audit.setChecked(bool(fl.get("tax_audit")))
            self.f_9c.setChecked(bool(fl.get("gstr9c")))
            self.f_books.setChecked(bool(fl.get("books")))

    def save(self):
        d = {"name": self.name.text(), "pan": self.pan.text(), "cin": self.cin.text(), "category": self.cat.currentText(),
             "folder": self.folder.text(), "fys": ",".join(x.strip() for x in self.fys.text().split(",") if x.strip()),
             "gstins": [x for x in self.gst.toPlainText().replace(",", "\n").split("\n") if x.strip()],
             "aliases": [x for x in self.alias.toPlainText().split("\n") if x.strip()], "notes": self.notes.text(),
             "flags": {"tax_audit": self.f_audit.isChecked(), "gstr9c": self.f_9c.isChecked(), "books": self.f_books.isChecked()}}
        try:
            CL.save_client(self.ctx.conn, d, self.client["id"] if self.client else None)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Cannot save", str(e))
            return
        self.accept()


class ClientsPage(Page):
    title = "Client Master"
    subtitle = "Clients drive identification: exact PAN, GSTIN and CIN matches are trusted; names are only supporting evidence."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search name, PAN, GSTIN, client ID…")
        self.search.textChanged.connect(self.refresh)
        bar = hbox(self.search, btn("＋ Add client", self.add, "primary"), btn("Edit", self.edit),
                   btn("Delete", self.delete, "danger"), btn("Import Excel…", self.imp), btn("Export…", self.exp),
                   btn("Download template…", self.tpl), btn("Create folder structure", self.skeleton), stretch_after=False)
        bar.layout().setStretch(0, 1)
        self.root.addWidget(bar)
        self.t = make_table(["Client ID", "Client name", "PAN", "GSTIN(s)", "CIN", "Category", "FYs", "Files", "Folder"])
        self.t.doubleClicked.connect(lambda *_: self.edit())
        self.root.addWidget(self.t, 1)

    def refresh(self):
        rows = CL.list_clients(self.ctx.conn, self.search.text().strip())
        fill(self.t, [([r["client_code"], r["name"], r["pan"] or "", r["gstins"] or "", r["cin"] or "", r["category"], r["fys"],
                        (f"{r['file_count']:,}", r["file_count"]), r["folder"] or "(default)"], r["id"]) for r in rows],
             [80, 240, 110, 240, 170, 150, 150, 60, 0])

    def _sel(self):
        s = selected_data(self.t)
        return s[0] if s else None

    def add(self):
        if ClientDialog(self.ctx, None, self).exec():
            self.ctx.changed.emit()

    def edit(self):
        i = self._sel()
        if i and ClientDialog(self.ctx, CL.get_client(self.ctx.conn, i), self).exec():
            self.ctx.changed.emit()

    def delete(self):
        i = self._sel()
        if i and confirm(self, "Delete client", "Delete this client from the master?\nIndexed files stay on disk and in the index "
                         "(they become unassigned). Files are never deleted.", True):
            CL.delete_client(self.ctx.conn, i)
            self.ctx.changed.emit()

    def imp(self):
        p, _ = QFileDialog.getOpenFileName(self, "Import clients", "", "Excel (*.xlsx)")
        if not p:
            return
        r = CL.import_clients(self.ctx.conn, p)
        msg = f"Added {r['added']}, updated {r['updated']}."
        if r["errors"]:
            msg += "\n\nProblems:\n" + "\n".join(r["errors"][:20])
        QMessageBox.information(self, "Import finished", msg)
        self.ctx.changed.emit()

    def exp(self):
        p, _ = QFileDialog.getSaveFileName(self, "Export clients", "clients.xlsx", "Excel (*.xlsx)")
        if p:
            CL.export_clients(self.ctx.conn, p)
            open_path(os.path.dirname(p))

    def tpl(self):
        p, _ = QFileDialog.getSaveFileName(self, "Save template", "client_master_template.xlsx", "Excel (*.xlsx)")
        if p:
            CL.export_template(p)
            open_path(os.path.dirname(p))

    def skeleton(self):
        i = self._sel()
        if not i:
            QMessageBox.information(self, "Folder structure", "Select a client first.")
            return
        made = CL.create_skeleton(self.ctx.conn, self.ctx.cfg, i)
        QMessageBox.information(self, "Folder structure", f"Created / verified {len(made)} folders under:\n{os.path.dirname(made[0])}")


# ============================================================ File explorer
PAGE = 500


class ExplorerPage(Page):
    title = "File Explorer"
    subtitle = "Instant search over the SQLite index. Filters combine."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.offset = 0
        self.q = QLineEdit()
        self.q.setPlaceholderText("Name or path…")
        self.pangst = QLineEdit()
        self.pangst.setPlaceholderText("PAN / GSTIN")
        self.client, self.fy, self.doc = QComboBox(), QComboBox(), QComboBox()
        self.ext = QLineEdit()
        self.ext.setPlaceholderText(".pdf")
        self.ext.setFixedWidth(70)
        self.loc = QLineEdit()
        self.loc.setPlaceholderText("Location contains…")
        self.dup = QComboBox()
        for a, b in (("Any duplicate status", None), ("Duplicate", "duplicate"), ("Original", "original"), ("Not duplicate", "")):
            self.dup.addItem(a, b)
        self.status = QComboBox()
        for a, b in (("Any status", None), ("Ready to organise", "ready"), ("Organised", "organised"), ("Needs review", "review"),
                     ("Unclassified", "unclassified"), ("Manual", "manual")):
            self.status.addItem(a, b)
        self.missing = QCheckBox("Clients with missing docs")
        self._fill_combos()
        for w in (self.q, self.pangst, self.ext, self.loc):
            w.textChanged.connect(self._reset)
        for w in (self.client, self.fy, self.doc, self.dup, self.status):
            w.currentIndexChanged.connect(self._reset)
        self.missing.toggled.connect(self._reset)
        g = QGridLayout()
        g.setSpacing(8)
        g.addWidget(self.q, 0, 0, 1, 2)
        g.addWidget(self.pangst, 0, 2)
        g.addWidget(self.client, 0, 3)
        g.addWidget(self.fy, 0, 4)
        g.addWidget(self.missing, 0, 5)
        g.addWidget(self.doc, 1, 0)
        g.addWidget(self.ext, 1, 1)
        g.addWidget(self.loc, 1, 2)
        g.addWidget(self.dup, 1, 3)
        g.addWidget(self.status, 1, 4)
        self.root.addLayout(g)
        self.t = make_table(["Name", "Client", "FY", "Document", "Conf.", "Status", "Dup", "Ext", "Size", "Modified", "Location"])
        self.t.doubleClicked.connect(lambda *_: self.open_sel())
        self.t.setContextMenuPolicy(Qt.CustomContextMenu)
        self.t.customContextMenuRequested.connect(self.menu)
        self.root.addWidget(self.t, 1)
        self.prev = btn("◀ Prev", lambda: self.page(-1))
        self.next = btn("Next ▶", lambda: self.page(1))
        self.count = QLabel()
        self.root.addWidget(hbox(self.prev, self.next, self.count, btn("Assign client / type…", self.assign), btn("Export view…", self.export)))

    def _fill_combos(self):
        c = self.ctx.conn
        for cb, first, items in ((self.client, "All clients", client_choices(c)),
                                 (self.fy, "All FYs", [(x, x) for x in fy_choices(c, self.ctx.cfg)]),
                                 (self.doc, "All document types", doc_choices(self.ctx.cfg))):
            cur = cb.currentData()
            cb.blockSignals(True)
            cb.clear()
            cb.addItem(first, None)
            for k, v in items:
                cb.addItem(v, k)
            if cb is self.client:
                cb.addItem("— unassigned —", -1)
            cb.setCurrentIndex(max(cb.findData(cur), 0))
            cb.blockSignals(False)

    def _reset(self, *_):
        self.offset = 0
        self.refresh(reload_combos=False)

    def page(self, d):
        self.offset = max(0, self.offset + d * PAGE)
        self.refresh(reload_combos=False)

    def _where(self):
        w, a = ["f.deleted=0", "f.in_quarantine=0"], []
        if self.q.text().strip():
            w.append("(f.name LIKE ? OR f.path LIKE ?)")
            a += [f"%{self.q.text().strip()}%"] * 2
        if self.pangst.text().strip():
            w.append("(f.pan LIKE ? OR f.gstin LIKE ?)")
            a += [f"%{self.pangst.text().strip().upper()}%"] * 2
        cd = self.client.currentData()
        if cd == -1:
            w.append("f.client_id IS NULL")
        elif cd:
            w.append("f.client_id=?")
            a.append(cd)
        if self.fy.currentData():
            w.append("f.fy=?")
            a.append(self.fy.currentData())
        if self.doc.currentData():
            w.append("f.doc_type=?")
            a.append(self.doc.currentData())
        if self.ext.text().strip():
            e = self.ext.text().strip().lower()
            e = e if e.startswith(".") else "." + e
            w.append("f.ext=?")
            a.append(e)
        if self.loc.text().strip():
            w.append("f.dir LIKE ?")
            a.append(f"%{self.loc.text().strip()}%")
        if self.dup.currentData() is not None:
            w.append("f.dup_status=?")
            a.append(self.dup.currentData())
        if self.status.currentData():
            w.append("f.status=?")
            a.append(self.status.currentData())
        if self.missing.isChecked():
            ids = sorted({r["client_id"] for r in compliance.check(self.ctx.conn, self.ctx.cfg) if r["status"] == "missing"})
            w.append(f"f.client_id IN ({','.join(str(i) for i in ids) or '-1'})")
        return " AND ".join(w), a

    def refresh(self, reload_combos=True):
        if reload_combos:
            self._fill_combos()
        w, a = self._where()
        c = self.ctx.conn
        total = c.execute(f"SELECT COUNT(*) FROM files f WHERE {w}", a).fetchone()[0]
        rows = c.execute(f"SELECT f.*, cl.name AS client FROM files f LEFT JOIN clients cl ON cl.id=f.client_id WHERE {w} "
                         f"ORDER BY f.name COLLATE NOCASE LIMIT {PAGE} OFFSET {self.offset}", a).fetchall()
        labels = {k: v["label"] for k, v in self.ctx.cfg["doc_types"].items()}
        colors, out = {}, []
        for i, r in enumerate(rows):
            colors[(i, 5)] = STATUS_COLORS.get(r["status"])
            mt = datetime.datetime.fromtimestamp(r["mtime"] or 0).strftime("%Y-%m-%d %H:%M")
            out.append(([r["name"], r["client"] or "", r["fy"] or "", labels.get(r["doc_type"], r["doc_type"] or ""),
                         (f"{(r['confidence'] or 0):.0%}", r["confidence"] or 0), r["status"], r["dup_status"] or "", r["ext"],
                         (fmt_bytes(r["size"]), r["size"] or 0), mt, r["dir"]], r["id"]))
        fill(self.t, out, [260, 170, 70, 170, 55, 90, 80, 55, 80, 125, 0], colors)
        self.count.setText(f"{self.offset + 1 if total else 0:,}–{min(self.offset + PAGE, total):,} of {total:,}")
        self.prev.setEnabled(self.offset > 0)
        self.next.setEnabled(self.offset + PAGE < total)

    def _paths(self):
        return [self.ctx.conn.execute("SELECT path FROM files WHERE id=?", (i,)).fetchone()[0] for i in selected_data(self.t)]

    def open_sel(self):
        p = self._paths()
        if p:
            open_path(p[0])

    def menu(self, pos):
        m = QMenu(self)
        m.addAction("Open file", self.open_sel)
        m.addAction("Show in folder", lambda: [reveal(p) for p in self._paths()[:1]])
        m.addAction("Copy path", lambda: QApplication.clipboard().setText("\n".join(self._paths())))
        m.addAction("Assign client / document type…", self.assign)
        m.exec(self.t.viewport().mapToGlobal(pos))

    def assign(self):
        ids = selected_data(self.t)
        if ids:
            AssignDialog(self.ctx, ids, self).exec()
            self.ctx.changed.emit()

    def export(self):
        p, _ = QFileDialog.getSaveFileName(self, "Export current view", "file_index.xlsx", "Excel (*.xlsx)")
        if not p:
            return
        import pandas as pd
        w, a = self._where()
        df = pd.read_sql_query(f"SELECT f.path,f.name,cl.name AS client,f.pan,f.gstin,f.fy,f.doc_type,f.confidence,f.status,f.dup_status,"
                               f"f.size,f.sec_flags FROM files f LEFT JOIN clients cl ON cl.id=f.client_id WHERE {w} LIMIT 200000",
                               self.ctx.conn, params=a)
        df.to_excel(p, index=False)
        open_path(os.path.dirname(p))


class AssignDialog(QDialog):
    """Manual classification of selected files (also teaches a rule)."""

    def __init__(self, ctx, ids, parent=None):
        super().__init__(parent)
        self.ctx, self.ids = ctx, ids
        self.setWindowTitle(f"Assign {len(ids)} file(s)")
        self.resize(440, 260)
        f = QFormLayout(self)
        self.client = combo(client_choices(ctx.conn), "(keep current)")
        self.fy = combo([(x, x) for x in fy_choices(ctx.conn, ctx.cfg)], "(keep current)")
        self.doc = combo(doc_choices(ctx.cfg), "(keep current)")
        self.learn = QCheckBox("Learn a rule for similar file names")
        self.learn.setChecked(True)
        self.move = QCheckBox("Move to the client folder now")
        for a, b in (("Client", self.client), ("Financial year", self.fy), ("Document type", self.doc), ("", self.learn), ("", self.move)):
            f.addRow(a, b)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.apply)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def apply(self):
        from ..classifier import destination_dir, learn_from_correction
        c, cfg = self.ctx.conn, self.ctx.cfg
        moved = errs = 0
        ops, batch = FileOps(c, cfg), new_batch("manual")
        for fid in self.ids:
            r = c.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
            cid = self.client.currentData() or r["client_id"]
            fy = self.fy.currentData() or r["fy"]
            dt = self.doc.currentData() or r["doc_type"]
            cl = c.execute("SELECT * FROM clients WHERE id=?", (cid,)).fetchone() if cid else None
            dest = None
            if cl and dt:
                d = destination_dir(cfg, dict(cl), fy, dt)
                dest = str(d) if d else None
            with tx(c):
                c.execute("UPDATE files SET client_id=?,fy=?,doc_type=?,status='manual',classified_by='user',confidence=1.0,"
                          "suggested_dest=? WHERE id=?", (cid, fy, dt, dest, fid))
                c.execute("UPDATE review_queue SET status='resolved', resolved_at=CURRENT_TIMESTAMP WHERE file_id=?", (fid,))
            if self.learn.isChecked():
                learn_from_correction(c, r["name"], cid, dt, fy)
            if self.move.isChecked() and dest:
                try:
                    ops.move(fid, dest, batch, op_type="move")
                    moved += 1
                except Exception:  # noqa: BLE001
                    errs += 1
        if self.move.isChecked():
            QMessageBox.information(self, "Assigned", f"Moved {moved} file(s); {errs} could not be moved (see Activity log / retry queue).")
        self.accept()


# ============================================================ Smart classification
class ClassificationPage(Page):
    title = "Smart Classification"
    subtitle = "PAN/GSTIN/CIN, document text, filename rules and learned corrections combine into a confidence score."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.stats = QLabel()
        self.root.addWidget(self.stats)
        self.root.addWidget(hbox(btn("Re-run classification (stored text)", self.reclass, "primary"),
                                 btn("Organise high-confidence files…", lambda: organise_dialog(ctx, self)),
                                 btn("Test a file…", self.test_file),
                                 btn("Re-scan sources (re-read content)", self.rescan)))
        self.tabs = QTabWidget()
        self.root.addWidget(self.tabs, 1)
        self.ready = make_table(["File", "Client", "FY", "Document", "Conf.", "Destination"])
        self.tabs.addTab(self.ready, "Ready to organise")
        self.uncl = make_table(["File", "Location", "Reason"])
        self.tabs.addTab(self.uncl, "Unclassified")
        self.rules = make_table(["Filename pattern (digits → #)", "Client", "Document", "Times used"])
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("Rules learned from your manual corrections:"))
        l.addWidget(self.rules)
        l.addWidget(hbox(btn("Delete selected rule", self.del_rule, "danger")))
        self.tabs.addTab(w, "Learned rules")
        w2 = QWidget()
        l2 = QVBoxLayout(w2)
        l2.addWidget(QLabel("Document-type dictionary (JSON). Each type has weighted text and filename regexes. Add your own types or patterns."))
        self.ed = QPlainTextEdit()
        self.ed.setStyleSheet("font-family: Consolas, monospace;")
        l2.addWidget(self.ed, 1)
        self.fp = QPlainTextEdit()
        self.fp.setFixedHeight(90)
        self.fp.setStyleSheet("font-family: Consolas, monospace;")
        l2.addWidget(QLabel('Extra filename rules, e.g. [{"regex": "ledger", "field": "doc_type", "value": "BANK_STATEMENT"}]'))
        l2.addWidget(self.fp)
        l2.addWidget(hbox(btn("Save dictionary", self.save_dict, "primary"), btn("Reset to defaults", self.reset_dict)))
        self.tabs.addTab(w2, "Dictionary")

    def refresh(self):
        c, cfg = self.ctx.conn, self.ctx.cfg
        cnt = {r[0]: r[1] for r in c.execute("SELECT status, COUNT(*) FROM files WHERE deleted=0 AND in_quarantine=0 GROUP BY status")}
        self.stats.setText("  ·  ".join(f"<b>{cnt.get(k, 0):,}</b> {lbl}" for k, lbl in (
            ("ready", "ready to organise"), ("organised", "organised"), ("review", "need review"),
            ("unclassified", "unclassified"), ("manual", "manually classified"))))
        labels = {k: v["label"] for k, v in cfg["doc_types"].items()}
        rows = c.execute("SELECT f.id,f.name,f.fy,f.doc_type,f.confidence,f.suggested_dest,cl.name AS client FROM files f "
                         "JOIN clients cl ON cl.id=f.client_id WHERE f.status='ready' AND f.deleted=0 AND f.in_quarantine=0 "
                         "ORDER BY f.name LIMIT 3000").fetchall()
        fill(self.ready, [([r["name"], r["client"], r["fy"], labels.get(r["doc_type"], ""), (f"{r['confidence']:.0%}", r["confidence"]),
                            r["suggested_dest"]], r["id"]) for r in rows], [260, 180, 70, 170, 55, 0])
        rows = c.execute("SELECT id,name,dir,reason FROM files WHERE status='unclassified' AND stage=2 AND deleted=0 AND in_quarantine=0 "
                         "ORDER BY name LIMIT 3000").fetchall()
        fill(self.uncl, [([r["name"], r["dir"], r["reason"]], r["id"]) for r in rows], [260, 360, 0])
        rows = c.execute("SELECT r.id,r.pattern,r.doc_type,r.hits,cl.name AS cname FROM learned_rules r LEFT JOIN clients cl ON cl.id=r.client_id "
                         "ORDER BY r.id DESC").fetchall()
        fill(self.rules, [([r["pattern"], r["cname"] or "", labels.get(r["doc_type"], r["doc_type"] or ""), r["hits"]], r["id"]) for r in rows],
             [320, 220, 200, 80])
        self.ed.setPlainText(json.dumps(cfg["doc_types"], indent=1, ensure_ascii=False))
        self.fp.setPlainText(json.dumps(cfg["filename_patterns"], indent=1))

    def reclass(self):
        cfg = self.ctx.cfg
        self.ctx.run_task("Re-classifying", lambda p, ce: reclassify_all(cfg, p, ce),
                          lambda n: self.ctx.toast.emit(f"Re-classified {n:,} files"), self)

    def rescan(self):
        roots = [r for r in self.ctx.cfg["source_folders"] if os.path.isdir(r)]
        if not roots:
            QMessageBox.information(self, "Scan", "No source folders configured (Settings).")
            return
        if confirm(self, "Re-read content", "This marks all files for re-extraction (OCR/text) and re-classifies them. Continue?"):
            self.ctx.conn.execute("UPDATE files SET stage=0 WHERE deleted=0 AND in_quarantine=0 AND status NOT IN ('manual')")
            run_scan(self.ctx, roots, self)

    def del_rule(self):
        for i in selected_data(self.rules):
            self.ctx.conn.execute("DELETE FROM learned_rules WHERE id=?", (i,))
        self.ctx.changed.emit()

    def save_dict(self):
        try:
            import re
            dt = json.loads(self.ed.toPlainText())
            fp = json.loads(self.fp.toPlainText() or "[]")
            for code, d in dt.items():
                for k in ("text", "filename"):
                    for e in d.get(k, []):
                        re.compile(e if isinstance(e, str) else e[0])
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Invalid dictionary", str(e))
            return
        self.ctx.cfg["doc_types"] = dt
        self.ctx.cfg["filename_patterns"] = fp
        self.ctx.cfg.save()
        QMessageBox.information(self, "Saved", "Saved. Use 'Re-run classification' to apply to already-indexed files.")

    def reset_dict(self):
        from ..defaults import DOC_TYPES
        self.ed.setPlainText(json.dumps(DOC_TYPES, indent=1, ensure_ascii=False))
        self.fp.setPlainText("[]")

    def test_file(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose a file to test")
        if not p:
            return
        from ..extract import extract_file
        res = extract_file(p, dict(self.ctx.cfg), True)
        cr = Classifier(self.ctx.conn, self.ctx.cfg).classify(p, res["text"], res["meta"], res["ocr_conf"],
                                                              bool(res["is_scanned"]), bool(res["pwd"]))
        cl = self.ctx.conn.execute("SELECT name FROM clients WHERE id=?", (cr.client_id,)).fetchone() if cr.client_id else None
        ocr = "n/a" if res["ocr_conf"] is None else f"{res['ocr_conf']:.0f}%"
        QMessageBox.information(self, "Classification result", (
            f"Client: {cl[0] if cl else '—'}  ({cr.client_conf:.0%}; {cr.client_why or 'no evidence'})\n"
            f"Document type: {cr.doc_type or '—'}  ({cr.doc_conf:.0%})\nFinancial year: {cr.fy or '—'}  (AY {cr.ay or '—'})\n"
            f"PAN: {cr.pan or '—'}   GSTIN: {cr.gstin or '—'}   CIN: {cr.cin or '—'}\n"
            f"OCR confidence: {ocr}   Scanned: {bool(res['is_scanned'])}\n"
            f"Overall confidence: {cr.confidence:.0%}\nDestination: {cr.suggested_dest or '—'}\nNotes: {cr.uncertainty or 'none'}"))
