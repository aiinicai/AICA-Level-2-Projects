"""Settings and Diagnostics screens."""
from __future__ import annotations

import importlib.metadata as md
import os
import platform
import sys
from pathlib import Path

from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea,
                               QSpinBox, QVBoxLayout, QWidget)
from PySide6.QtCore import Qt

from core.recovery_engine import RecoveryEngine
from database.database_manager import reset_user_rules
from utils.date_utils import month_label
from ui.folder_mapping_ui import _category_items
from ui.widgets import PathPicker, ask, fill_table, info, make_table, open_path, page_title
from utils.paths import data_dir, default_backup_dir, default_reports_dir, logs_dir, user_config_dir
from utils.security_utils import is_within


class SettingsPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        outer = QVBoxLayout(self)
        outer.addWidget(page_title("Settings", "Settings are remembered between sessions."))
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        body = QWidget()
        lay = QVBoxLayout(body)
        sc.setWidget(body)
        outer.addWidget(sc, 1)

        g = QGroupBox("Folders")
        f = QFormLayout(g)
        self.dl = PathPicker(r"D:\Common Downloads")
        self.root = PathPicker(r"D:\Office Data\Clients")
        self.template = PathPicker("(optional) picked automatically from the client folders")
        self.reports = PathPicker(str(default_reports_dir()))
        self.backups = PathPicker(str(default_backup_dir()))
        f.addRow("Common download folder", self.dl)
        f.addRow("Client master directory", self.root)
        f.addRow("Sample folder structure (template)", self.template)
        hint = QLabel("Optional: one client folder that is organised the way your office files documents "
                      "(e.g. 2026-27 → December → Purchase). Leave it empty and the best organised client folder is "
                      "picked from the client index automatically. The structure is learned and used automatically. "
                      "When the client master directory is set, the client index is built automatically: every client "
                      "folder is added and each client's GSTIN / PAN / bank accounts are read from its own GST "
                      "certificate, PAN card, ITR and bank statements.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        f.addRow("", hint)
        self.build_status = QLabel("")
        self.build_status.setWordWrap(True)
        f.addRow("", self.build_status)
        f.addRow("Report folder", self.reports)
        f.addRow("Database backup folder", self.backups)
        self.level = QSpinBox()
        self.level.setRange(1, 4)
        self.level.setToolTip("1 = immediate subfolders are clients; 2 = clients are grouped one level deeper, etc.")
        f.addRow("Client folder discovery level", self.level)
        self.excluded = QLineEdit()
        f.addRow("Excluded folders (comma separated)", self.excluded)
        self.subfolders = QCheckBox("Also read files inside subfolders of the download folder")
        f.addRow("", self.subfolders)
        lay.addWidget(g)

        g = QGroupBox("Recognition and safety")
        f = QFormLayout(g)
        self.threshold = QSpinBox()
        self.threshold.setRange(50, 100)
        f.addRow("Recognition score needed for automatic filing", self.threshold)
        self.req_ver = QCheckBox("Only file automatically for clients marked Verified")
        f.addRow("", self.req_ver)
        self.create = QCheckBox("Create missing destination folders automatically")
        f.addRow("", self.create)
        self.age = QSpinBox()
        self.age.setRange(0, 3600)
        self.age.setSuffix(" s")
        f.addRow("Treat a file as still downloading if changed within", self.age)
        self.multi = QComboBox()
        for k, lab in (("majority", "File under the month with most entries"), ("review", "Send to MANUAL CHECK"), ("end", "File under the last month"), ("start", "File under the first month")):
            self.multi.addItem(lab, k)
        f.addRow("Statements covering several months", self.multi)
        lay.addWidget(g)

        g = QGroupBox("OCR (offline)")
        f = QFormLayout(g)
        self.ocr_on = QCheckBox("Read scanned PDFs and images with OCR")
        self.hin = QCheckBox("Hindi")
        self.guj = QCheckBox("Gujarati")
        h = QHBoxLayout()
        h.addWidget(QLabel("English (always)"))
        h.addWidget(self.hin)
        h.addWidget(self.guj)
        h.addStretch(1)
        f.addRow("", self.ocr_on)
        f.addRow("Languages", h)
        lay.addWidget(g)

        g = QGroupBox("Database backup")
        f = QFormLayout(g)
        self.bk_start = QCheckBox("Back up the database every time the application starts")
        self.bk_keep = QSpinBox()
        self.bk_keep.setRange(1, 200)
        f.addRow("", self.bk_start)
        f.addRow("Backups to keep", self.bk_keep)
        h = QHBoxLayout()
        for t, fn in (("Back up now", self._backup), ("Restore from backup…", self._restore),
                      ("Reset rule files to defaults", self._reset_rules)):
            b = QPushButton(t)
            b.clicked.connect(fn)
            h.addWidget(b)
        h.addStretch(1)
        f.addRow("", h)
        lay.addWidget(g)
        lay.addStretch(1)

        b = QPushButton("Save settings")
        b.setObjectName("Primary")
        b.clicked.connect(self._save)
        outer.addWidget(b)
        ctx.index_status.connect(self._build_progress)
        self.root.changed.connect(self._root_chosen)
        self.template.changed.connect(self._template_chosen)
        self._pending_root = ""
        ctx.settings_changed.connect(lambda: self.template.setText(self.ctx.settings.get("structure_template", "")))
        self._load()

    def _load(self):
        s = self.ctx.settings
        self.dl.setText(s.get("download_folder", ""))
        self.root.setText(s.get("client_root", ""))
        self.reports.setText(s.get("report_dir", ""))
        self.backups.setText(s.get("backup_dir", ""))
        self.level.setValue(int(s.get("client_discovery_level", 1)))
        self.excluded.setText(", ".join(s.get("excluded_folders") or []))
        self.subfolders.setChecked(bool(s.get("scan_subfolders")))
        self.threshold.setValue(int(s.get("recognition_threshold", 80)))
        self.req_ver.setChecked(bool(s.get("require_verified_clients_for_auto", True)))
        self.create.setChecked(bool(s.get("auto_create_folders")))
        self.age.setValue(int(s.get("min_file_age_seconds", 10)))
        self.multi.setCurrentIndex(max(0, self.multi.findData(s.get("bank_statement_multi_month", "majority"))))
        self.template.setText(s.get("structure_template", ""))
        self.ocr_on.setChecked(bool(s.get("ocr_enabled", True)))
        langs = s.get("ocr_languages") or ["eng"]
        self.hin.setChecked("hin" in langs)
        self.guj.setChecked("guj" in langs)
        self.bk_start.setChecked(bool(s.get("backup_on_start", True)))
        self.bk_keep.setValue(int(s.get("backup_keep", 10)))

    def _save(self):
        dl, root, rep = self.dl.text(), self.root.text(), self.reports.text()
        problems = []
        if dl and not Path(dl).is_dir():
            problems.append("The download folder does not exist.")
        if root and not Path(root).is_dir():
            problems.append("The client master directory does not exist.")
        if dl and root and (is_within(Path(dl), Path(root)) or is_within(Path(root), Path(dl))):
            problems.append("The download folder and the client directory must not be inside each other.")
        if rep and dl and is_within(Path(rep), Path(dl)):
            problems.append("The report folder must be outside the download folder.")
        tpl = self.template.text()
        if tpl and not Path(tpl).is_dir():
            problems.append("The sample folder structure (template) does not exist.")
        if problems:
            info(self, "\n".join(problems), "Please check the folders")
            return
        langs = ["eng"] + (["hin"] if self.hin.isChecked() else []) + (["guj"] if self.guj.isChecked() else [])
        old = dict(self.ctx.settings)
        learned_msg = ""
        if tpl and (tpl != old.get("structure_template") or not old.get("structure_learned")):
            res = self.ctx.learn_structure(tpl)
            n = len(res["suggested_templates"])
            learned_msg = (f"\n\nFolder structure learned from the template: {n} document type(s) mapped "
                           f"(FY folders like '{res['fy_format']}', month folders like '{res['month_format']}'). "
                           "See Folder Structure Master." if n else
                           "\n\nNo Purchase / Sales / Bank / GST … folders were found in the template folder, so the "
                           "existing folder structure was kept.")
        self.ctx.save_many({
            "download_folder": dl, "client_root": root, "report_dir": rep, "backup_dir": self.backups.text(),
            "client_discovery_level": self.level.value(),
            "excluded_folders": [x.strip() for x in self.excluded.text().split(",") if x.strip()],
            "scan_subfolders": self.subfolders.isChecked(), "recognition_threshold": self.threshold.value(),
            "require_verified_clients_for_auto": self.req_ver.isChecked(), "auto_create_folders": self.create.isChecked(),
            "min_file_age_seconds": self.age.value(), "bank_statement_multi_month": self.multi.currentData(),
            "ocr_enabled": self.ocr_on.isChecked(), "ocr_languages": langs, "structure_template": tpl,
            "backup_on_start": self.bk_start.isChecked(), "backup_keep": self.bk_keep.value()})
        changed = {k: v for k, v in self.ctx.settings.items() if old.get(k) != v}
        self.ctx.db.audit("settings_saved", "settings", "", new=changed)
        missing = [l for l in langs if self.ctx.ocr.available() and self.ctx.ocr.installed_languages() and l not in self.ctx.ocr.installed_languages()]
        build = bool(root) and (root != old.get("client_root") or "client_discovery_level" in changed or "excluded_folders" in changed)
        info(self, "Settings saved." + learned_msg
             + ("\n\nThe client index is now being built automatically in the background." if build else "")
             + (f"\n\nOCR language data not installed: {', '.join(missing)}. See Diagnostics." if missing else ""))
        if build:
            self.ctx.start_index_build()

    def _root_chosen(self, path: str):
        """The client folder was chosen: save it at once and build the client index - no Save click needed."""
        path = (path or "").strip()
        if not path or path == self.ctx.settings.get("client_root"):
            return
        if not Path(path).is_dir():
            self.build_status.setText("This client folder does not exist. Choose the folder that contains all client folders.")
            return
        dl = self.dl.text()
        if dl and (is_within(Path(dl), Path(path)) or is_within(Path(path), Path(dl))):
            self.build_status.setText("The download folder and the client folder must not be inside each other.")
            return
        old = self.ctx.settings.get("client_root", "")
        self.ctx.save_many({"client_root": path, "client_discovery_level": self.level.value()})
        self.ctx.db.audit("settings_saved", "settings", "", old={"client_root": old}, new={"client_root": path})
        if self.ctx.index_running:          # a build for the previous folder is running: restart when it stops
            self._pending_root = path
            self.ctx.stop_index_build()
            self.ctx.index_done.connect(self._restart_build)
            self.build_status.setText("Switching to the new client folder…")
            return
        self.build_status.setText("Building the client index from " + path + " …")
        self.ctx.start_index_build()

    def _template_chosen(self, path: str):
        """The sample folder structure was chosen: learn it at once (no Save click needed)."""
        path = (path or "").strip()
        if not path or (path == self.ctx.settings.get("structure_template") and self.ctx.settings.get("structure_learned")):
            return
        if not Path(path).is_dir():
            self.build_status.setText("The sample folder structure does not exist.")
            return
        res = self.ctx.learn_structure(path)
        n = len(res["suggested_templates"])
        self.build_status.setText(
            f"Folder structure learned from {Path(res['source']).name}: {n} document types mapped "
            f"(year folders like {res['fy_format']}, month folders like "
            f"'{month_label(11, res['month_format'])}'). "
            "See Folder Structure Master." if n else
            "No PURCHASE / SALES / BANK / GST … folders were found in that folder; the folder structure was not changed.")

    def _restart_build(self, _res=None):
        try:
            self.ctx.index_done.disconnect(self._restart_build)
        except (RuntimeError, TypeError):
            pass
        if self._pending_root:
            self._pending_root = ""
            self.ctx.start_index_build()

    def _build_progress(self, msg: str):
        self.build_status.setText(msg)

    def _backup(self):
        p = self.ctx.db.backup(self.ctx.settings.get("backup_dir") or None, int(self.ctx.settings.get("backup_keep", 10)))
        info(self, f"Backup written:\n{p}")

    def _restore(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose a backup", str(self.ctx.settings.get("backup_dir") or default_backup_dir()),
                                           "Database (*.db)")
        if p and ask(self, "Replace the current database with this backup? A safety copy of the current database is kept."):
            try:
                self.ctx.db.restore(p)
            except ValueError as e:
                info(self, str(e))
                return
            info(self, "Database restored. Please restart the application.")

    def _reset_rules(self):
        if ask(self, "Reset document, folder and naming rule files to the defaults shipped with the software?"):
            for n in ("document_rules.json", "folder_rules.json", "naming_rules.json"):
                reset_user_rules(n)
            info(self, "Rule files reset.")


class DiagnosticsPage(QWidget):
    PKGS = ["PySide6-Essentials", "PyMuPDF", "openpyxl", "rapidfuzz", "python-docx", "xlrd", "watchdog", "pytesseract",
            "opencv-python-headless", "Pillow", "python-dateutil"]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.addWidget(page_title("Diagnostics and System Health"))
        row = QHBoxLayout()
        for t, fn in (("Run health check", self.refresh), ("Recover unfinished operations", self._recover),
                      ("Open log folder", lambda: open_path(logs_dir())), ("Open data folder", lambda: open_path(data_dir()))):
            b = QPushButton(t)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.table = make_table(["Check", "Result", "Detail"])
        lay.addWidget(self.table, 2)
        lay.addWidget(QLabel("Audit trail (latest 300 entries)"))
        self.audit = make_table(["Time", "Action", "Entity", "ID", "Detail"])
        lay.addWidget(self.audit, 1)
        self.refresh()

    def refresh(self):
        rows = []
        ok = lambda b: "OK" if b else "PROBLEM"
        rows.append(["Python", "OK", f"{sys.version.split()[0]} on {platform.platform()}"])
        for p in self.PKGS:
            try:
                rows.append([p, "OK", md.version(p)])
            except md.PackageNotFoundError:
                rows.append([p, "MISSING" if not getattr(sys, "frozen", False) else "bundled", ""])
        st = self.ctx.ocr.status()
        rows.append(["Tesseract OCR", ok(st["available"]), st["path"] or "Not installed — scanned documents go to the Exception Centre"])
        if st["available"]:
            for l in self.ctx.settings.get("ocr_languages") or ["eng"]:
                rows.append([f"OCR language '{l}'", ok(l in st["languages"]), ", ".join(st["languages"])])
        db = self.ctx.db
        rows.append(["Database integrity", ok(db.integrity_ok()), f"{db.path} (schema v{db.schema_version()})"])
        for key, lab in (("download_folder", "Download folder"), ("client_root", "Client master directory")):
            p = self.ctx.settings.get(key) or ""
            good = bool(p) and Path(p).is_dir() and os.access(p, os.W_OK)
            rows.append([lab, ok(good), p or "(not set)"])
        rep = self.ctx.report_dir()
        try:
            rep.mkdir(parents=True, exist_ok=True)
            rows.append(["Report folder", ok(os.access(rep, os.W_OK)), str(rep)])
        except OSError as e:
            rows.append(["Report folder", "PROBLEM", str(e)])
        pend = RecoveryEngine(db).pending()
        rows.append(["Unfinished file operations", "OK" if not pend else "ATTENTION", f"{len(pend)} pending journal entr(ies)"])
        rows.append(["User rule overrides", "INFO", ", ".join(p.name for p in user_config_dir().glob("*.json")) or "none (defaults in use)"])
        rows.append(["Network access", "OK", "The application makes no network connections."])
        fill_table(self.table, rows)
        a = db.query("SELECT ts, action, entity, entity_id, COALESCE(detail,'') || ' ' || COALESCE(new_value,'') d FROM audit_log ORDER BY id DESC LIMIT 300")
        fill_table(self.audit, [[r["ts"], r["action"], r["entity"], r["entity_id"], r["d"][:300]] for r in a])

    def _recover(self):
        rep = RecoveryEngine(self.ctx.db).recover()
        info(self, f"Examined {rep.examined}; completed {rep.completed}; rolled back {rep.rolled_back}."
                   + ("\nNeeds attention:\n" + "\n".join(rep.needs_attention) if rep.needs_attention else ""))
        self.refresh()
