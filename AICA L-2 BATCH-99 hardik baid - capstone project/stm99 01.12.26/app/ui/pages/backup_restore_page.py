"""Backup and Restore Page (Section 21)."""
from datetime import datetime
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QGroupBox,
    QHBoxLayout, QFileDialog, QMessageBox, QComboBox,
)
from app.io.backup_manager import BackupManager
from app.ui.context import AppContext


class BackupRestorePage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.mgr = BackupManager(ctx.db, ctx.paths["root"])
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        hdr = QLabel("Backup & Restore")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        layout.addWidget(hdr)

        self.lbl_last = QLabel("Last Backup: Never")
        self.lbl_last.setStyleSheet("font-weight: bold; padding: 8px; background: #F1F5F9; border-radius: 4px;")
        layout.addWidget(self.lbl_last)

        grp_full = QGroupBox("Complete Application Backup & Restore")
        fl = QHBoxLayout(grp_full)
        btn_full = QPushButton("Create Full Application Backup (.zip)")
        btn_full.setProperty("primary", "true")
        btn_full.clicked.connect(self._full_backup)
        btn_restore = QPushButton("Restore Full Backup (.zip)")
        btn_restore.setProperty("danger", "true")
        btn_restore.clicked.connect(self._restore_backup)
        fl.addWidget(btn_full)
        fl.addWidget(btn_restore)
        layout.addWidget(grp_full)

        grp_client = QGroupBox("Client-Wise Backup")
        cl = QHBoxLayout(grp_client)
        self.cb_client = QComboBox()
        btn_cb = QPushButton("Create Client Backup (.zip)")
        btn_cb.clicked.connect(self._client_backup)
        cl.addWidget(self.cb_client, 1)
        cl.addWidget(btn_cb)
        layout.addWidget(grp_client)
        layout.addStretch()

    def refresh(self):
        last = self.ctx.repo.get_setting("last_backup_at", "Never")
        self.lbl_last.setText(f"Last Backup: {last}")
        self.cb_client.clear()
        for c in self.ctx.repo.list_clients():
            self.cb_client.addItem(f"{c['client_code']} - {c['name']}", c["client_code"])

    def _full_backup(self):
        dest = QFileDialog.getExistingDirectory(self, "Select Backup Folder", str(self.ctx.paths["backups_dir"]))
        if not dest:
            return
        zip_path = self.mgr.create_full_backup(Path(dest))
        now_s = datetime.now().strftime("%d-%m-%Y %H:%M:%S")
        self.ctx.repo.set_setting("last_backup_at", now_s)
        self.ctx.repo.log_audit("Backup Created", f"Full backup created at {zip_path}")
        self.refresh()
        QMessageBox.information(self, "Backup Complete", f"Full backup saved to:\n{zip_path}")

    def _client_backup(self):
        code = self.cb_client.currentData()
        if not code:
            return
        dest = QFileDialog.getExistingDirectory(self, "Select Backup Folder", str(self.ctx.paths["backups_dir"]))
        if not dest:
            return
        zip_path = self.mgr.create_client_backup(code, Path(dest))
        QMessageBox.information(self, "Client Backup Complete", f"Client backup saved to:\n{zip_path}")

    def _restore_backup(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Backup Zip", str(self.ctx.paths["backups_dir"]), "Zip (*.zip)")
        if not path:
            return
        ans = QMessageBox.warning(
            self, "Confirm Restore",
            "Restoring a backup will overwrite current database records. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self.mgr.restore_full_backup(Path(path))
        self.ctx.repo.log_audit("Backup Restored", f"Restored from {path}")
        QMessageBox.information(self, "Restored", "Database and client folders restored successfully.")
