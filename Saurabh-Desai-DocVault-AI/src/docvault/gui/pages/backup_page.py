from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSpinBox, QTextBrowser, QVBoxLayout)

from ...core import secure_store
from ...core.backup import backup_due, create_backup, mark_verified, restore_backup, verify_backup
from ...util import human_size
from ..widgets import DataTable, PathPicker, banner, confirm, muted, show_error
from . import Page


def ask_password(parent, title, label="Backup password:") -> str | None:
    pwd, ok = QInputDialog.getText(parent, title, label, QLineEdit.Password)
    return pwd if ok else None


class BackupPage(Page):
    title = "Backup and Restore"
    subtitle = "Encrypted backups of database, configuration, models and training samples"

    def __init__(self, main):
        super().__init__(main)
        self.lay.addWidget(banner(
            "Backups contain the DocVault database (document register, audit trail, training samples, organisation rules), "
            "settings and model files – <b>not</b> your original source documents. Encryption uses AES-256-GCM with a scrypt "
            "password-derived key. <b>If you lose the password, the backup cannot be recovered.</b> Passwords are never "
            "stored in plaintext.", warn=True))
        box = QGroupBox("Create backup")
        g = QGridLayout(box)
        self.dest = PathPicker("Backup destination folder (preferably external or another drive)")
        g.addWidget(QLabel("Destination"), 0, 0)
        g.addWidget(self.dest, 0, 1, 1, 3)
        self.encrypt = QCheckBox("Encrypt backup (recommended)")
        self.encrypt.setChecked(True)
        self.encrypt.toggled.connect(lambda on: (self.pw1.setEnabled(on), self.pw2.setEnabled(on)))
        self.pw1, self.pw2 = QLineEdit(), QLineEdit()
        for w, ph in ((self.pw1, "Password (min. 8 characters)"), (self.pw2, "Confirm password")):
            w.setEchoMode(QLineEdit.Password)
            w.setPlaceholderText(ph)
        g.addWidget(self.encrypt, 1, 0)
        g.addWidget(self.pw1, 1, 1)
        g.addWidget(self.pw2, 1, 2)
        self.create_btn = QPushButton("Create Backup Now")
        self.create_btn.setObjectName("Primary")
        self.create_btn.clicked.connect(lambda: self.create())
        g.addWidget(self.create_btn, 1, 3)
        self.due = muted("")
        g.addWidget(self.due, 2, 0, 1, 4)
        self.lay.addWidget(box)
        auto = QGroupBox("Automatic backup")
        a = QGridLayout(auto)
        self.auto_on = QCheckBox("Create automatic encrypted backups while DocVault AI is running")
        self.auto_hours = QSpinBox()
        self.auto_hours.setRange(1, 24 * 30)
        self.auto_hours.setSuffix(" hours")
        self.remind = QSpinBox()
        self.remind.setRange(1, 365)
        self.remind.setSuffix(" days")
        setpw = QPushButton("Set automatic-backup password…")
        setpw.clicked.connect(self.set_auto_password)
        save = QPushButton("Save automatic backup settings")
        save.clicked.connect(self.save_auto)
        a.addWidget(self.auto_on, 0, 0, 1, 2)
        a.addWidget(QLabel("Interval"), 1, 0)
        a.addWidget(self.auto_hours, 1, 1)
        a.addWidget(setpw, 1, 2)
        a.addWidget(QLabel("Exit reminder when last backup older than"), 2, 0)
        a.addWidget(self.remind, 2, 1)
        a.addWidget(save, 2, 2)
        self.auto_note = muted("")
        a.addWidget(self.auto_note, 3, 0, 1, 3)
        self.lay.addWidget(auto)
        hist = QGroupBox("Backup history (right-click for verification and restore)")
        v = QVBoxLayout(hist)
        self.table = DataTable("Backup history", "No backups yet.", show_search=False)
        self.table.add_action("Verify backup…", lambda k: self.verify(self._path(k)))
        self.table.add_action("Restore preview…", lambda k: self.preview(self._path(k)))
        self.table.add_action("Restore from this backup…", lambda k: self.restore(self._path(k)))
        v.addWidget(self.table)
        bar = QHBoxLayout()
        for lab, fn in (("Verify Other Backup File…", lambda: self.verify(self._pick())),
                        ("Restore Preview of File…", lambda: self.preview(self._pick())),
                        ("Restore From File…", lambda: self.restore(self._pick()))):
            b = QPushButton(lab)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch(1)
        v.addLayout(bar)
        self.lay.addWidget(hist, 1)

    def refresh(self):
        s = self.ctx.settings
        if not self.dest.text():
            self.dest.setText(s.get("backup_destination") or str(self.ctx.paths.backups))
        self.auto_on.setChecked(bool(s.get("auto_backup_enabled")))
        self.auto_hours.setValue(int(s.get("auto_backup_hours") or 24))
        self.remind.setValue(int(s.get("backup_reminder_days") or 7))
        has_pw = bool(s.get("auto_backup_secret"))
        self.auto_note.setText("Automatic-backup password: " + ("set (protected with Windows DPAPI for this user account)"
                                                                if has_pw else "not set – automatic backups cannot run")
                               + ("" if secure_store.available() else " · DPAPI unavailable on this system"))
        info = backup_due(self.ctx)
        self.due.setText(("Last successful backup: " + (info["last"][:19].replace("T", " ") if info["last"] else "never"))
                         + (" · data changed since then" if info["changed"] else " · no changes since then")
                         + (" · BACKUP OVERDUE" if info["overdue"] else ""))
        rows = self.ctx.db.query("SELECT * FROM backup_history ORDER BY id DESC")
        self._paths = {r["id"]: r["path"] for r in rows}
        self.table.set_rows(["Created", "Kind", "Encrypted", "Size", "Status", "Verified", "Path"],
                            [[r["created_at"][:19].replace("T", " "), r["kind"], "yes" if r["encrypted"] else "NO",
                              human_size(r["size"]), r["status"], (r["verified_at"] or "not verified")[:19].replace("T", " "),
                              r["path"]] for r in rows], keys=[r["id"] for r in rows], status_cols=["Status", "Verified"])

    def _path(self, keys):
        return self._paths.get(keys[0]) if keys else None

    def _pick(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select backup", str(self.ctx.paths.backups),
                                           "DocVault backups (*.dvbak *.zip)")
        return p or None

    def create(self, then=None):
        enc = self.encrypt.isChecked()
        if enc:
            if len(self.pw1.text()) < 8:
                show_error(self, "Backup", "Use a password of at least 8 characters.")
                return
            if self.pw1.text() != self.pw2.text():
                show_error(self, "Backup", "The passwords do not match.")
                return
        elif not confirm(self, "Unencrypted backup", "An unencrypted backup can be read by anyone with access to the file. "
                         "Create it anyway?", "Create unencrypted"):
            return
        dest, pwd = self.dest.text() or str(self.ctx.paths.backups), self.pw1.text() if enc else None
        self.ctx.settings.set("backup_destination", dest)
        self.create_btn.setEnabled(False)

        def done(res):
            self.create_btn.setEnabled(True)
            self.pw1.clear()
            self.pw2.clear()
            self.refresh()
            self.main.notify(f"Backup created: {Path(res['path']).name}")
            if then:
                then(True)

        def fail(e):
            self.create_btn.setEnabled(True)
            show_error(self, "Backup", e, self.ctx)
            if then:
                then(False)
        self.tasks.run("Backup", lambda c, p: create_backup(self.ctx, dest, pwd, enc), done, fail, critical=True)

    def verify(self, path):
        if not path:
            return
        pwd = ask_password(self, "Verify backup") if path.endswith(".dvbak") else ""
        if pwd is None:
            return
        try:
            rep = verify_backup(path, pwd, self.ctx.paths.temp)
            mark_verified(self.ctx.db, path)
            QMessageBox.information(self, "Backup verified", "Backup verified successfully:\n\n• " + "\n• ".join(rep["checks"]))
        except Exception as exc:
            show_error(self, "Verification failed", exc)
        self.refresh()

    def preview(self, path):
        if not path:
            return
        pwd = ask_password(self, "Restore preview") if path.endswith(".dvbak") else ""
        if pwd is None:
            return
        try:
            rep = verify_backup(path, pwd, self.ctx.paths.temp)
        except Exception as exc:
            show_error(self, "Restore preview", exc)
            return
        m = rep["manifest"]
        d = QDialog(self)
        d.setWindowTitle("Restore preview")
        d.resize(620, 480)
        lay = QVBoxLayout(d)
        tb = QTextBrowser()
        counts = "".join(f"<li>{k}: {v}</li>" for k, v in m.get("record_counts", {}).items())
        files = "".join(f"<li>{k} ({human_size(v['size'])})</li>" for k, v in m.get("files", {}).items())
        tb.setHtml(f"<h3>Backup contents</h3><p>Created: {m.get('created_at')}<br>Application version: {m.get('app_version')}"
                   f"<br>Schema version: {m.get('schema_version')}<br>Kind: {m.get('kind')}<br>Encrypted: {m.get('encrypted')}"
                   f"<br>Includes source documents: {m.get('includes_source_documents')}</p><b>Records</b><ul>{counts}</ul>"
                   f"<b>Files</b><ul>{files}</ul><b>Checks passed</b><ul>" + "".join(f"<li>{c}</li>" for c in rep["checks"]) +
                   "</ul><p>Restoring replaces the current database, settings and models with this backup. A pre-restore "
                   "recovery backup of the current state is created first.</p>")
        lay.addWidget(tb)
        close = QPushButton("Close")
        close.clicked.connect(d.accept)
        lay.addWidget(close)
        d.exec()

    def restore(self, path):
        if not path:
            return
        if self.tasks.critical_running():
            show_error(self, "Restore", "Wait for running operations to finish: " + ", ".join(self.tasks.critical_running()))
            return
        pwd = ask_password(self, "Restore backup") if path.endswith(".dvbak") else ""
        if pwd is None:
            return
        try:
            rep = verify_backup(path, pwd, self.ctx.paths.temp)
        except Exception as exc:
            show_error(self, "Restore", exc)
            return
        m = rep["manifest"]
        if not confirm(self, "Confirm restore", f"Restore the backup created {m.get('created_at')}?\n\nThe current database, "
                       "settings and models will be replaced. Monitoring will stop. A pre-restore recovery backup of the "
                       "current state will be created first (encrypted with the same password).", "Restore"):
            return
        try:
            res = restore_backup(self.ctx, path, pwd or None)
        except Exception as exc:
            show_error(self, "Restore failed", exc, self.ctx)
            return
        self.main.after_restore()
        QMessageBox.information(self, "Restore completed", f"Restore completed.\n\nPre-restore recovery backup:\n"
                                f"{res['pre_restore_backup']}")

    def set_auto_password(self):
        if not secure_store.available():
            show_error(self, "Automatic backup", "Windows DPAPI is not available; automatic encrypted backups are disabled.")
            return
        p1 = ask_password(self, "Automatic backup password", "Password for automatic backups (min. 8 characters):")
        if p1 is None:
            return
        p2 = ask_password(self, "Automatic backup password", "Confirm password:")
        if p1 != p2 or len(p1) < 8:
            show_error(self, "Automatic backup", "Passwords must match and contain at least 8 characters.")
            return
        self.ctx.settings.set("auto_backup_secret", secure_store.protect(p1))
        self.refresh()

    def save_auto(self):
        s = self.ctx.settings
        if self.auto_on.isChecked() and not s.get("auto_backup_secret"):
            show_error(self, "Automatic backup", "Set the automatic-backup password first.")
            self.auto_on.setChecked(False)
        s.set("auto_backup_enabled", self.auto_on.isChecked())
        s.set("auto_backup_hours", self.auto_hours.value())
        s.set("backup_reminder_days", self.remind.value())
        s.set("backup_destination", self.dest.text())
        self.main.notify("Backup settings saved")
        self.refresh()
