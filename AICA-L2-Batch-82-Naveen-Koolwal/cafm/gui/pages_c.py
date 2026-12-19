from __future__ import annotations
import os, datetime, json, shutil
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox, QCheckBox, QMessageBox,
                               QFileDialog, QTabWidget, QListWidget, QInputDialog, QFormLayout, QPlainTextEdit, QSpinBox,
                               QDoubleSpinBox, QTimeEdit, QGroupBox, QScrollArea)
from PySide6.QtCore import QTime
from .common import (Page, make_table, fill, selected_data, btn, hbox, confirm, open_path, reveal, pick_folder, STATUS_COLORS, fmt_bytes)
from .. import reports, security, compliance
from ..db import connect, integrity_report
from ..fileops import FileOps, Skipped, new_batch
from ..cloud import detect_sync_roots, in_sync_root


# ============================================================ Security centre
class SecurityPage(Page):
    title = "Security Centre"
    subtitle = "Hygiene checks only – files are never executed and macros are never run."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.top = QLabel()
        self.root.addWidget(self.top)
        self.tabs = QTabWidget()
        self.flag = make_table(["File", "Warning", "Location", "Size", "Modified"])
        self.pwd = make_table(["File", "Type", "Location", "Size", "Modified"])
        self.cloud = make_table(["Folder", "Provider"])
        self.tabs.addTab(self.flag, "Warnings")
        self.tabs.addTab(self.pwd, "Password-protected")
        self.tabs.addTab(self.cloud, "Cloud-sync folders")
        self.root.addWidget(self.tabs, 1)
        self.root.addWidget(hbox(btn("Open", self.open), btn("Show in folder", self.show),
                                 btn("Quarantine selected warning files…", self.quarantine, "danger")))

    def _cur(self):
        t = self.flag if self.tabs.currentIndex() == 0 else self.pwd
        return t, selected_data(t)

    def refresh(self):
        c = self.ctx.conn
        rows = c.execute("SELECT * FROM files WHERE deleted=0 AND in_quarantine=0 AND sec_flags<>'' AND sec_flags NOT IN ('password_protected') ORDER BY name LIMIT 5000").fetchall()
        fill(self.flag, [([r["name"], "; ".join(security.describe(f) for f in r["sec_flags"].split(",") if f), r["dir"], (fmt_bytes(r["size"]), r["size"] or 0),
                           datetime.datetime.fromtimestamp(r["mtime"] or 0).strftime("%Y-%m-%d %H:%M")], r["id"]) for r in rows],
             [260, 380, 380, 80, 130], {(i, 1): "#C62F3E" for i in range(len(rows))})
        rows2 = c.execute("SELECT * FROM files WHERE deleted=0 AND in_quarantine=0 AND pwd=1 ORDER BY name LIMIT 5000").fetchall()
        fill(self.pwd, [([r["name"], r["ext"], r["dir"], (fmt_bytes(r["size"]), r["size"] or 0),
                          datetime.datetime.fromtimestamp(r["mtime"] or 0).strftime("%Y-%m-%d %H:%M")], r["id"]) for r in rows2], [300, 70, 480, 80, 130])
        roots = detect_sync_roots(self.ctx.cfg["cloud"]["extra_sync_roots"])
        fill(self.cloud, [([r, "OneDrive" if "onedrive" in r else ("Google Drive" if "google" in r or "my drive" in r else "Custom")], None) for r in roots], [600, 0])
        self.top.setText(f"<b>{len(rows):,}</b> files with warnings · <b>{len(rows2):,}</b> password-protected · {len(roots)} cloud-sync folder(s) detected (files being synced are skipped and queued for retry)")

    def _path(self):
        t, ids = self._cur()
        return self.ctx.conn.execute("SELECT path FROM files WHERE id=?", (ids[0],)).fetchone()[0] if ids else None

    def open(self):
        if self._path():
            open_path(self._path())

    def show(self):
        if self._path():
            reveal(self._path())

    def quarantine(self):
        ids = selected_data(self.flag)
        if not ids:
            QMessageBox.information(self, "Quarantine", "Select files on the Warnings tab.")
            return
        if not confirm(self, "Quarantine", f"Move {len(ids)} flagged file(s) to quarantine? They are not deleted and can be restored.", True):
            return
        ops = FileOps(self.ctx.conn, self.ctx.cfg)
        ok = fail = 0
        b = new_batch("sec")
        for i in ids:
            try:
                ops.quarantine(i, "security warning", batch=b)
                ok += 1
            except Exception:  # noqa: BLE001
                fail += 1
        self.ctx.toast.emit(f"Quarantined {ok}, failed/deferred {fail}")
        self.ctx.changed.emit()


# ============================================================ Reports
class ReportsPage(Page):
    title = "Reports"
    subtitle = "Weekly summary: scanned, classified, duplicates, space saved, pending review, missing documents, security."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.root.addWidget(hbox(btn("Generate weekly report now", self.gen, "primary"), btn("Open reports folder", lambda: open_path(self._dir())),
                                 btn("Export pending-documents list…", self.pending)))
        self.kp = QLabel()
        self.kp.setWordWrap(True)
        self.root.addWidget(self.kp)
        self.t = make_table(["Generated", "Period", "Excel", "PDF"])
        self.t.doubleClicked.connect(lambda *_: self.open_sel())
        self.root.addWidget(self.t, 1)
        self.root.addWidget(hbox(btn("Open Excel", lambda: self.open_sel(2)), btn("Open PDF", lambda: self.open_sel(3))))

    def _dir(self):
        d = self.ctx.cfg["reports"]["output_dir"]
        os.makedirs(d, exist_ok=True)
        return d

    def refresh(self):
        rows = self.ctx.conn.execute("SELECT * FROM reports ORDER BY id DESC LIMIT 200").fetchall()
        fill(self.t, [([r["ts"], f"{r['period_start'][:10]} → {r['period_end'][:10]}", r["path_xlsx"], r["path_pdf"]], r["id"]) for r in rows], [150, 190, 380, 0])
        r = self.ctx.cfg["reports"]
        self.kp.setText(f"Schedule: {'every ' + r['weekly_day'] + ' at ' + r['weekly_time'] if r['auto'] else 'manual (enable in Settings)'}  ·  Output folder: {r['output_dir']}")

    def gen(self):
        cfg = self.ctx.cfg
        self.ctx.run_task("Generating report", lambda p, c: reports.generate(cfg),
                          lambda r: (self.ctx.toast.emit("Report generated"), open_path(os.path.dirname(r["pdf"]))), self)

    def open_sel(self, col=3):
        r = self.t.currentRow()
        if r >= 0:
            open_path(self.t.item(r, col).text())

    def pending(self):
        p, _ = QFileDialog.getSaveFileName(self, "Export pending documents", "pending_documents.xlsx", "Excel (*.xlsx)")
        if p:
            compliance.export_pending(compliance.check(self.ctx.conn, self.ctx.cfg), p)
            open_path(os.path.dirname(p))


# ============================================================ Settings
def _lines(w):
    return [x.strip() for x in w.toPlainText().splitlines() if x.strip()]


class FolderList(QWidget):
    def __init__(self, items):
        super().__init__()
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        self.lw = QListWidget()
        self.lw.setMaximumHeight(100)
        self.lw.addItems(items)
        l.addWidget(self.lw)
        l.addWidget(hbox(btn("Add…", self.add), btn("Remove", self.rem)))

    def add(self):
        f = pick_folder(self)
        if f:
            self.lw.addItem(f)

    def rem(self):
        for i in self.lw.selectedItems():
            self.lw.takeItem(self.lw.row(i))

    def values(self):
        return [self.lw.item(i).text() for i in range(self.lw.count())]


class PathEdit(QWidget):
    def __init__(self, text, folder=True, filt=""):
        super().__init__()
        l = QHBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        self.e = QLineEdit(text)
        self.folder, self.filt = folder, filt
        l.addWidget(self.e, 1)
        l.addWidget(btn("Browse…", self.pick))

    def pick(self):
        if self.folder:
            p = pick_folder(self, "Select folder", self.e.text())
        else:
            p, _ = QFileDialog.getOpenFileName(self, "Select file", self.e.text(), self.filt)
        if p:
            self.e.setText(p)

    def text(self):
        return self.e.text().strip()


class SettingsPage(Page):
    title = "Settings"
    subtitle = "All business rules are configurable. Changes are saved to config.json."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.tabs = QTabWidget()
        self.root.addWidget(self.tabs, 1)
        self.root.addWidget(hbox(btn("Save settings", self.save, "primary"), btn("Reload", self.refresh)))
        self.built = False

    def _tab(self, name):
        w = QWidget()
        outer = QVBoxLayout(w)
        f = QFormLayout()
        f.setLabelAlignment(Qt.AlignRight)
        outer.addLayout(f)
        outer.addStretch(1)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(w)
        sa.setFrameShape(QScrollArea.NoFrame)
        self.tabs.addTab(sa, name)
        return f

    def refresh(self):
        c = self.ctx.cfg
        self.tabs.clear()
        f = self._tab("Folders")
        self.src = FolderList(c["source_folders"])
        self.dest = PathEdit(c["destination_root"])
        self.quar = PathEdit(c["quarantine_path"])
        self.qdays = QSpinBox(); self.qdays.setRange(1, 3650); self.qdays.setValue(c["quarantine_days"])
        self.db = PathEdit(c["database_path"], False, "SQLite (*.db)")
        for a, b in (("Source folders to scan", self.src), ("Destination root (client folders)", self.dest), ("Quarantine location", self.quar),
                     ("Quarantine retention (days)", self.qdays), ("Database location (restart required)", self.db)):
            f.addRow(a, b)
        f = self._tab("Scanning && OCR")
        self.ex_dirs = QPlainTextEdit("\n".join(c["exclusions"]["dir_names"])); self.ex_dirs.setFixedHeight(90)
        self.ex_path = QPlainTextEdit("\n".join(c["exclusions"]["path_contains"])); self.ex_path.setFixedHeight(60)
        self.ex_glob = QPlainTextEdit("\n".join(c["exclusions"]["file_globs"])); self.ex_glob.setFixedHeight(90)
        self.extract = QCheckBox("Read file content (PDF/Word/Excel/email) during scan"); self.extract.setChecked(c["scan"]["extract_content"])
        self.maxmb = QSpinBox(); self.maxmb.setRange(1, 5000); self.maxmb.setValue(c["scan"]["max_extract_mb"])
        self.proc = QCheckBox("Use multiple processes for extraction"); self.proc.setChecked(c["scan"]["use_processes"])
        self.workers = QSpinBox(); self.workers.setRange(0, 64); self.workers.setValue(c["scan"]["workers"]); self.workers.setToolTip("0 = automatic (CPU cores)")
        self.ocr_on = QCheckBox("Enable OCR for scanned PDFs and images"); self.ocr_on.setChecked(c["ocr"]["enabled"])
        self.tess = PathEdit(c["ocr"]["tesseract_cmd"], False, "tesseract.exe (tesseract.exe)")
        self.lang = QLineEdit(c["ocr"]["lang"])
        self.ocr_min = QSpinBox(); self.ocr_min.setRange(0, 100); self.ocr_min.setValue(c["ocr"]["min_confidence"])
        self.ocr_pages = QSpinBox(); self.ocr_pages.setRange(1, 20); self.ocr_pages.setValue(c["ocr"]["max_pages"])
        self.partial = QSpinBox(); self.partial.setRange(4096, 8_000_000); self.partial.setSingleStep(4096); self.partial.setValue(c["hashing"]["partial_bytes"])
        self.hworkers = QSpinBox(); self.hworkers.setRange(0, 64); self.hworkers.setValue(c["hashing"]["workers"])
        for a, b in (("Excluded folder names", self.ex_dirs), ("Excluded if path contains", self.ex_path), ("Excluded file patterns", self.ex_glob),
                     ("", self.extract), ("Max size to read (MB)", self.maxmb), ("", self.proc), ("Worker count (0 = auto)", self.workers),
                     ("", self.ocr_on), ("Tesseract path (blank = auto-detect)", self.tess), ("OCR language", self.lang),
                     ("Low OCR confidence below (%)", self.ocr_min), ("OCR pages per document", self.ocr_pages),
                     ("Partial-hash bytes (head/middle/tail)", self.partial), ("Hashing threads (0 = auto)", self.hworkers)):
            f.addRow(a, b)
        f = self._tab("Classification && duplicates")
        cl = c["classification"]
        self.auto_thr = QDoubleSpinBox(); self.auto_thr.setRange(.5, 1); self.auto_thr.setSingleStep(.01); self.auto_thr.setValue(cl["auto_move_threshold"])
        self.rev_thr = QDoubleSpinBox(); self.rev_thr.setRange(0, 1); self.rev_thr.setSingleStep(.01); self.rev_thr.setValue(cl["review_threshold"])
        self.fuzzy = QDoubleSpinBox(); self.fuzzy.setRange(.5, 1); self.fuzzy.setSingleStep(.01); self.fuzzy.setValue(cl["fuzzy_cutoff"])
        d = c["duplicates"]
        self.csim = QDoubleSpinBox(); self.csim.setRange(.5, 1); self.csim.setSingleStep(.01); self.csim.setValue(d["content_similarity"])
        self.vsim = QDoubleSpinBox(); self.vsim.setRange(0, 1); self.vsim.setSingleStep(.05); self.vsim.setValue(d["version_similarity"])
        self.ham = QSpinBox(); self.ham.setRange(0, 16); self.ham.setValue(d["image_hamming"])
        for a, b in (("Auto-move confidence threshold", self.auto_thr), ("Review-queue minimum confidence", self.rev_thr),
                     ("Fuzzy-name suggestion cutoff (never auto-assigns)", self.fuzzy), ("Content duplicate similarity", self.csim),
                     ("Version family minimum similarity", self.vsim), ("Image pHash max Hamming distance", self.ham)):
            f.addRow(a, b)
        f = self._tab("Folder naming")
        fo = c["folders"]
        self.f_client = QLineEdit(fo["client_root"]); self.f_fy = QLineEdit(fo["fy_folder"]); self.f_cat = QLineEdit(fo["category_template"])
        rn = c["rename"]
        self.rn_on = QCheckBox("Rename files when organising (original name is kept in the undo log)"); self.rn_on.setChecked(rn["enabled"])
        self.rn_pat = QLineEdit(rn["pattern"]); self.rn_keep = QCheckBox("Append the original name"); self.rn_keep.setChecked(rn["keep_original"])
        self.f_pan = QLineEdit(fo["pan_folder_name"]); self.f_cats = QPlainTextEdit("\n".join(fo["categories"])); self.f_cats.setFixedHeight(130)
        f.addRow("Client folder", self.f_client)
        f.addRow("FY folder", self.f_fy)
        f.addRow("Category path ({fy_folder}, {category}, {fy})", self.f_cat)
        f.addRow("PAN folder name", self.f_pan)
        f.addRow("Category folder names", self.f_cats)
        f.addRow("", self.rn_on)
        f.addRow("Rename pattern", self.rn_pat)
        f.addRow("", self.rn_keep)
        f.addRow("", QLabel("Tokens: {client} {doc} {doc_code} {fy} {pan} {original}   e.g. Alpha Demo Traders_ITR-V_2024_25.pdf"))
        f.addRow("", QLabel("Example: Client Documents / Client Name / FY 2025-26 / Income Tax / file.pdf"))
        f = self._tab("Watcher && reports")
        w, r = c["watcher"], c["reports"]
        self.w_stable = QSpinBox(); self.w_stable.setRange(1, 120); self.w_stable.setValue(w["stable_seconds"])
        self.r_auto = QCheckBox("Generate the weekly report automatically while the app is open"); self.r_auto.setChecked(r["auto"])
        self.r_day = QComboBox(); self.r_day.addItems(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]); self.r_day.setCurrentText(r["weekly_day"])
        self.r_time = QTimeEdit(QTime.fromString(r["weekly_time"], "HH:mm"))
        self.r_dir = PathEdit(r["output_dir"])
        self.cloud_extra = QPlainTextEdit("\n".join(c["cloud"]["extra_sync_roots"])); self.cloud_extra.setFixedHeight(60)
        self.skip_s = QSpinBox(); self.skip_s.setRange(0, 3600); self.skip_s.setValue(c["cloud"]["skip_recent_seconds"])
        for a, b in (("File must be unchanged for (seconds)", self.w_stable), ("", self.r_auto), ("Weekly report day", self.r_day),
                     ("Weekly report time", self.r_time), ("Report output folder", self.r_dir),
                     ("Extra cloud-sync folders", self.cloud_extra), ("Skip files modified within (s) in synced folders", self.skip_s)):
            f.addRow(a, b)
        f = self._tab("Appearance")
        self.theme = QComboBox(); self.theme.addItems(["light", "dark"]); self.theme.setCurrentText(c["theme"])
        f.addRow("Theme", self.theme)
        f = self._tab("Backup && restore")
        f.addRow("", QLabel("A backup contains config.json and a consistent copy of the SQLite database."))
        f.addRow("", btn("Back up now…", self.backup))
        f.addRow("", btn("Restore from backup…", self.restore))
        f.addRow("", btn("Check database integrity", self.integrity))
        f.addRow("", btn("Open data folder", lambda: open_path(str(Path(c["database_path"]).parent))))
        f.addRow("", btn("Download Excel requirement matrix…", self.matrix))

    def save(self):
        c = self.ctx.cfg
        old_db = c["database_path"]
        c["source_folders"] = self.src.values()
        c["destination_root"], c["quarantine_path"], c["database_path"] = self.dest.text(), self.quar.text(), self.db.text()
        c["quarantine_days"] = self.qdays.value()
        c["exclusions"].update(dir_names=_lines(self.ex_dirs), path_contains=_lines(self.ex_path), file_globs=_lines(self.ex_glob))
        c["scan"].update(extract_content=self.extract.isChecked(), max_extract_mb=self.maxmb.value(), use_processes=self.proc.isChecked(), workers=self.workers.value())
        c["ocr"].update(enabled=self.ocr_on.isChecked(), tesseract_cmd=self.tess.text(), lang=self.lang.text() or "eng",
                        min_confidence=self.ocr_min.value(), max_pages=self.ocr_pages.value())
        c["hashing"].update(partial_bytes=self.partial.value(), workers=self.hworkers.value())
        c["classification"].update(auto_move_threshold=self.auto_thr.value(), review_threshold=self.rev_thr.value(), fuzzy_cutoff=self.fuzzy.value())
        c["duplicates"].update(content_similarity=self.csim.value(), version_similarity=self.vsim.value(), image_hamming=self.ham.value())
        c["folders"].update(client_root=self.f_client.text(), fy_folder=self.f_fy.text(), category_template=self.f_cat.text(),
                            pan_folder_name=self.f_pan.text(), categories=_lines(self.f_cats))
        c["rename"].update(enabled=self.rn_on.isChecked(), pattern=self.rn_pat.text() or "{client}_{doc}_{fy}", keep_original=self.rn_keep.isChecked())
        c["watcher"]["stable_seconds"] = self.w_stable.value()
        c["reports"].update(auto=self.r_auto.isChecked(), weekly_day=self.r_day.currentText(),
                            weekly_time=self.r_time.time().toString("HH:mm"), output_dir=self.r_dir.text())
        c["cloud"]["extra_sync_roots"] = _lines(self.cloud_extra)
        c["cloud"]["skip_recent_seconds"] = self.skip_s.value()
        theme_changed = c["theme"] != self.theme.currentText()
        c["theme"] = self.theme.currentText()
        c.save()
        from ..ocr import _cache
        _cache.clear()
        msg = "Settings saved."
        if old_db != c["database_path"]:
            msg += "\nThe database location changed – restart the application to use the new database."
        QMessageBox.information(self, "Settings", msg)
        if theme_changed:
            self.ctx.toast.emit("theme:" + c["theme"])

    def backup(self):
        d = pick_folder(self, "Where should the backup be stored?")
        if d:
            out = self.ctx.cfg.backup(Path(d))
            QMessageBox.information(self, "Backup complete", f"Backup written to:\n{out}")

    def restore(self):
        d = pick_folder(self, "Select a cafm_backup_… folder")
        if not d:
            return
        src_db, src_cfg = Path(d, "cafm.db"), Path(d, "config.json")
        if not src_db.exists():
            QMessageBox.warning(self, "Restore", "That folder does not contain cafm.db.")
            return
        if not confirm(self, "Restore backup", "This REPLACES the current database (a safety copy is kept as cafm.db.before-restore). Continue?", True):
            return
        dbp = Path(self.ctx.cfg["database_path"])
        self.ctx.conn.close()
        if dbp.exists():
            shutil.copy2(dbp, str(dbp) + ".before-restore")
        for ext in ("-wal", "-shm"):
            try:
                os.remove(str(dbp) + ext)
            except OSError:
                pass
        shutil.copy2(src_db, dbp)
        if src_cfg.exists() and confirm(self, "Restore settings", "Also restore config.json from the backup?"):
            shutil.copy2(src_cfg, self.ctx.cfg.path)
        QMessageBox.information(self, "Restore", "Restored. Please restart the application.")

    def integrity(self):
        r = integrity_report(self.ctx.conn)
        QMessageBox.information(self, "Database check", "Database is consistent." if r["ok"] else "\n".join(r["problems"]))

    def matrix(self):
        p, _ = QFileDialog.getSaveFileName(self, "Save requirement matrix", "document_requirement_matrix.xlsx", "Excel (*.xlsx)")
        if p:
            compliance.export_matrix(self.ctx.cfg, p)
            open_path(os.path.dirname(p))


# ============================================================ Activity & undo
class ActivityPage(Page):
    title = "Activity & Undo Log"
    subtitle = "Every file operation is journalled. Undo single operations or whole batches; quarantine is reversible for the retention period."

    def __init__(self, ctx):
        super().__init__(ctx)
        self.tabs = QTabWidget()
        self.root.addWidget(self.tabs, 1)
        self.ops = make_table(["#", "Time", "Batch", "Operation", "From", "To", "Status", "Error"])
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(self.ops)
        l.addWidget(hbox(btn("Undo selected operation", self.undo_op, "primary"), btn("Undo entire batch of selected", self.undo_batch)))
        self.tabs.addTab(w, "Operations")
        self.q = make_table(["#", "Quarantined", "Expires", "Original location", "Size", "Reason", "Status"])
        w = QWidget()
        l = QVBoxLayout(w)
        self.qinfo = QLabel()
        l.addWidget(self.qinfo)
        l.addWidget(self.q)
        l.addWidget(hbox(btn("Restore selected", self.restore, "primary"), btn("Permanently delete selected…", self.purge, "danger"),
                         btn("Open quarantine folder", lambda: open_path(self.ctx.cfg["quarantine_path"]))))
        self.tabs.addTab(w, "Quarantine")
        self.audit = make_table(["Time", "Actor", "Action", "Detail"])
        self.tabs.addTab(self.audit, "Audit trail")
        self.retry = make_table(["#", "Created", "Operation", "File", "Reason", "Attempts", "Status"])
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(QLabel("Files skipped because they were locked, still syncing (OneDrive / Google Drive) or cloud-only."))
        l.addWidget(self.retry)
        l.addWidget(hbox(btn("Retry now", self.retry_now, "primary")))
        self.tabs.addTab(w, "Retry queue")
        self.scans = make_table(["Started", "Finished", "Status", "Roots", "Files seen", "New", "Changed", "Removed"])
        self.tabs.addTab(self.scans, "Scan history")

    def refresh(self):
        c = self.ctx.conn
        rows = c.execute("SELECT * FROM ops_log ORDER BY id DESC LIMIT 3000").fetchall()
        colors = {}
        data = []
        for i, r in enumerate(rows):
            colors[(i, 6)] = {"done": "#1E8E5A", "failed": "#C62F3E", "skipped": "#C77700", "pending": "#C77700"}.get(r["status"])
            st = r["status"] + (" (undone)" if r["undone"] else "")
            data.append(([(str(r["id"]), r["id"]), r["ts"], r["batch_id"], r["op_type"], r["src"] or "", r["dst"] or "", st, r["error"] or ""], r["id"]))
        fill(self.ops, data, [50, 140, 190, 100, 300, 300, 100, 0], colors)
        rows = c.execute("SELECT * FROM quarantine ORDER BY id DESC LIMIT 3000").fetchall()
        today = datetime.date.today().isoformat()
        fill(self.q, [([(str(r["id"]), r["id"]), r["ts"], r["expires"] + (" (expired)" if r["status"] == "held" and r["expires"] <= today else ""),
                        r["orig_path"], (fmt_bytes(r["size"]), r["size"] or 0), r["reason"] or "", r["status"]], r["id"]) for r in rows],
             [50, 140, 130, 420, 80, 180, 80])
        held = [r for r in rows if r["status"] == "held"]
        exp = sum(1 for r in held if r["expires"] <= today)
        self.qinfo.setText(f"{len(held)} held ({fmt_bytes(sum(r['size'] or 0 for r in held))}) · {exp} past the {self.ctx.cfg['quarantine_days']}-day retention – "
                           f"expired items are only listed here; nothing is deleted without your explicit approval.")
        fill(self.audit, [([r["ts"], r["actor"], r["action"], r["detail"]], None) for r in c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 3000")], [140, 70, 150, 0])
        rows = c.execute("SELECT r.*, f.name FROM retry_queue r LEFT JOIN files f ON f.id=r.file_id ORDER BY r.id DESC LIMIT 500").fetchall()
        fill(self.retry, [([r["id"], r["created_at"], r["op_type"], r["name"] or r["src"], r["reason"], r["attempts"], r["status"]], r["id"]) for r in rows], [50, 140, 100, 260, 380, 70, 0])
        fill(self.scans, [([r["started"], r["finished"] or "", r["status"], r["root"], r["total"], r["new_count"], r["changed"], r["removed"]], r["id"])
                          for r in c.execute("SELECT * FROM scans ORDER BY id DESC LIMIT 200")], [140, 140, 90, 360, 80, 70, 70, 0])

    def _ops(self):
        return FileOps(self.ctx.conn, self.ctx.cfg)

    def undo_op(self):
        ids = selected_data(self.ops)
        if not ids or not confirm(self, "Undo", f"Undo {len(ids)} operation(s)? Files are moved back to their original locations (never overwriting)."):
            return
        ok, errs = 0, []
        nb = new_batch("undo")
        for i in ids:
            try:
                self._ops().undo_op(i, nb)
                ok += 1
            except Exception as e:  # noqa: BLE001
                errs.append(f"#{i}: {e}")
        self.ctx.toast.emit(f"Undone {ok}; {len(errs)} could not be undone")
        if errs:
            QMessageBox.warning(self, "Undo", "\n".join(errs[:12]))
        self.ctx.changed.emit()

    def undo_batch(self):
        ids = selected_data(self.ops)
        if not ids:
            return
        b = self.ctx.conn.execute("SELECT batch_id FROM ops_log WHERE id=?", (ids[0],)).fetchone()[0]
        n = self.ctx.conn.execute("SELECT COUNT(*) FROM ops_log WHERE batch_id=? AND status='done' AND undone=0", (b,)).fetchone()[0]
        if confirm(self, "Undo batch", f"Roll back batch {b} ({n} operations)?"):
            r = self._ops().undo_batch(b)
            QMessageBox.information(self, "Rollback", f"Undone: {r['undone']}   Failed: {r['failed']}\n" + "\n".join(r["errors"][:8]))
            self.ctx.changed.emit()

    def restore(self):
        ok, errs = 0, []
        for i in selected_data(self.q):
            try:
                self._ops().restore(i)
                ok += 1
            except Exception as e:  # noqa: BLE001
                errs.append(str(e))
        self.ctx.toast.emit(f"Restored {ok}" + (f"; {len(errs)} failed" if errs else ""))
        if errs:
            QMessageBox.warning(self, "Restore", "\n".join(errs[:10]))
        self.ctx.changed.emit()

    def purge(self):
        ids = selected_data(self.q)
        if not ids:
            return
        if not confirm(self, "Permanent deletion",
                       f"PERMANENTLY delete {len(ids)} quarantined file(s)?\n\nThis cannot be undone and bypasses the Recycle Bin.", True):
            return
        word, ok = QInputDialog.getText(self, "Confirm permanent deletion", "Type DELETE to confirm:")
        if not ok or word.strip() != "DELETE":
            return
        n, errs = 0, []
        for i in ids:
            try:
                self._ops().purge(i, approved=True)
                n += 1
            except Exception as e:  # noqa: BLE001
                errs.append(str(e))
        self.ctx.toast.emit(f"Permanently deleted {n} file(s) (logged in audit trail)")
        if errs:
            QMessageBox.warning(self, "Delete", "\n".join(errs[:8]))
        self.ctx.changed.emit()

    def retry_now(self):
        ctx = self.ctx

        def fn(prog, cancel):
            conn = connect(ctx.cfg["database_path"])
            try:
                return FileOps(conn, ctx.cfg).process_retries()
            finally:
                conn.close()
        ctx.run_task("Retrying queued operations", fn, lambda r: ctx.toast.emit(f"Retry: {r['done']} done, {r['still_busy']} still busy, {r['failed']} failed"), self)
