from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QMenu, QMessageBox, QPushButton, QStackedWidget, QStatusBar, QSystemTrayIcon, QTextBrowser,
                               QVBoxLayout, QWidget)

from .. import APP_FULL_NAME, APP_NAME, DEVELOPER, __version__
from ..app_paths import resource_path
from ..core import demo, secure_store
from ..core.audit_log import log_event
from ..core.backup import backup_due, create_backup
from ..core.monitor import MonitorService, register_folder
from ..core.organiser import recover_interrupted
from ..util import current_user
from . import theme
from .pages.audit_page import AuditPage
from .pages.backup_page import BackupPage
from .pages.dashboard import DashboardPage
from .pages.exceptions_page import ExceptionsPage
from .pages.learning_page import LearningPage
from .pages.monitor_page import MonitorPage
from .pages.organise_page import OrganisePage
from .pages.register_page import RegisterPage
from .pages.reports_page import ReportsPage
from .pages.settings_page import SettingsPage
from .widgets import confirm, glyph_icon, muted, show_error
from .workers import TaskManager

NAV = [("dashboard", "Dashboard", DashboardPage), ("audit", "Audit", AuditPage), ("organise", "Organise", OrganisePage),
       ("monitor", "Continuous Monitor", MonitorPage), ("register", "Document Register", RegisterPage),
       ("exceptions", "Exception Centre", ExceptionsPage), ("learning", "Learning Centre", LearningPage),
       ("reports", "Reports", ReportsPage), ("backup", "Backup and Restore", BackupPage), ("settings", "Settings", SettingsPage)]


class _Bridge(QObject):
    event = Signal(dict)


class DemoDialog(QDialog):
    STEPS = ["Generate (or reset) the synthetic sample repository below.",
             "Audit → select the sample folder → Start Audit; review duplicates and exceptions.",
             "Exception Centre → Review queue: approve or correct proposed classifications.",
             "Organise → choose the sample destination → Generate Preview → Approve & Execute (Copy Mode).",
             "Continuous Monitor → Start Monitoring (the sample folder is registered for you).",
             "Click 'Simulate file changes' below (adds, modifies and renames sample files).",
             "Watch the Live activity register and Modification alerts; acknowledge an alert.",
             "Document Register → right-click a document → Correct classification.",
             "Learning Centre → view the training sample register → Train Candidate Model → review → Activate.",
             "Reports → export PDF/Excel/CSV reports."]

    def __init__(self, main):
        super().__init__(main)
        self.main, self.ctx = main, main.ctx
        self.setWindowTitle("Demonstration Mode")
        self.resize(760, 560)
        lay = QVBoxLayout(self)
        tb = QTextBrowser()
        root = demo.demo_root(self.ctx.paths)
        tb.setHtml("<h3>Demonstration Mode for reviewers</h3><p>Uses ~35 <b>synthetic</b> documents (fictional clients, "
                   "test identifiers beginning with ZZZ), each watermarked <b>SAMPLE – EDUCATIONAL PURPOSE ONLY</b>, stored "
                   f"in a sandboxed folder:<br><code>{root}</code></p><p>Reset and simulation affect only that sample "
                   "directory.</p><ol>" + "".join(f"<li>{s}</li>" for s in self.STEPS) + "</ol>")
        lay.addWidget(tb)
        self.status = muted("")
        lay.addWidget(self.status)
        row = QHBoxLayout()
        for lab, fn, primary in (("Generate / Reset Sample Data", self.generate, True),
                                 ("Simulate File Changes", self.simulate, False), ("Go to Audit", self.go_audit, False),
                                 ("Close", self.accept, False)):
            b = QPushButton(lab)
            if primary:
                b.setObjectName("Primary")
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)

    def generate(self):
        root = demo.demo_root(self.ctx.paths)
        if root.exists() and not confirm(self, "Reset sample data", "Regenerate the sample repository? Only the designated "
                                         "sample directory is affected.", "Reset"):
            return
        try:
            res = demo.reset_demo(self.ctx.paths, self.ctx.db) if root.exists() else demo.generate_demo(self.ctx.paths,
                                                                                                     db=self.ctx.db)
            demo.seed_demo_master(self.ctx.db)
            if not self.ctx.db.one("SELECT id FROM registered_folders WHERE path=?", (str(root),)):
                register_folder(self.ctx, str(root), "Demo repository (sample)")
            self.ctx.settings.set("demo_mode_seen", True, log=False)
            self.main.pages["audit"].source.setText(str(root))
            self.main.pages["organise"].dest.setText(str(self.ctx.paths.samples / demo.DEMO_DEST))
            self.status.setText(f"{res['files']} synthetic files ready in {res['root']}. Fictional clients and an example "
                                "checklist were added to the client master.")
        except Exception as exc:
            show_error(self, "Demonstration Mode", exc, self.ctx)

    def simulate(self):
        try:
            acts = demo.simulate_changes(self.ctx.paths, db=self.ctx.db)
            self.status.setText("Simulated: " + "; ".join(acts) + ". If monitoring is running, events appear within seconds.")
        except Exception as exc:
            show_error(self, "Simulation", exc, self.ctx)

    def go_audit(self):
        self.accept()
        self.main.go("audit")


class MainWindow(QMainWindow):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.tasks = TaskManager(self)
        self.bridge = _Bridge()
        self.bridge.event.connect(self._on_monitor_event)
        self._quitting = False
        self.setWindowTitle(f"{APP_NAME} – Intelligent Document Audit, Organisation & Continuous Monitoring")
        icon_path = resource_path("assets", "docvault.png")
        self.app_icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
        self.setWindowIcon(self.app_icon)
        self.resize(1440, 900)
        self.setMinimumSize(1100, 700)
        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(232)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(8, 16, 8, 12)
        brand = QLabel("DocVault AI")
        brand.setObjectName("Brand")
        sub = QLabel("Audit · Organise · Control · Learn")
        sub.setObjectName("BrandSub")
        sl.addWidget(brand)
        sl.addWidget(sub)
        sl.addSpacing(14)
        self.nav = QListWidget()
        self.nav.setIconSize(QSize(18, 18))
        sl.addWidget(self.nav, 1)
        foot = QLabel(f"v{__version__} · local & offline<br>{DEVELOPER}")
        foot.setObjectName("BrandSub")
        foot.setWordWrap(True)
        sl.addWidget(foot)
        about = QPushButton("About")
        about.clicked.connect(self.about)
        sl.addWidget(about)
        root.addWidget(side)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        header = QWidget()
        header.setObjectName("Header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 12, 20, 12)
        tbox = QVBoxLayout()
        self.page_title = QLabel()
        self.page_title.setObjectName("PageTitle")
        self.page_sub = QLabel()
        self.page_sub.setObjectName("PageSubtitle")
        tbox.addWidget(self.page_title)
        tbox.addWidget(self.page_sub)
        hl.addLayout(tbox, 1)
        self.pills = QLabel()
        self.pills.setTextFormat(Qt.RichText)
        hl.addWidget(self.pills)
        right.addWidget(header)
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        rw = QWidget()
        rw.setLayout(right)
        root.addWidget(rw, 1)
        self.setCentralWidget(central)
        self.pages = {}
        for key, label, cls in NAV:
            page = cls(self)
            self.pages[key] = page
            self.stack.addWidget(page)
            it = QListWidgetItem(glyph_icon(key), label)
            it.setData(Qt.UserRole, key)
            self.nav.addItem(it)
        self.nav.currentRowChanged.connect(self._nav_changed)
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage(f"Database: {ctx.paths.database}   ·   Windows account: {current_user()}")
        self._setup_tray()
        self.apply_theme()
        self.nav.setCurrentRow(0)
        self.pill_timer = QTimer(self)
        self.pill_timer.timeout.connect(self.update_status_pills)
        self.pill_timer.start(3000)
        self.backup_timer = QTimer(self)
        self.backup_timer.timeout.connect(self._auto_backup_tick)
        self.backup_timer.start(10 * 60 * 1000)
        QTimer.singleShot(400, self._startup)

    # ------------------------------------------------------------------ navigation & theme
    def go(self, key):
        for i in range(self.nav.count()):
            if self.nav.item(i).data(Qt.UserRole) == key:
                self.nav.setCurrentRow(i)

    def _nav_changed(self, row):
        key = self.nav.item(row).data(Qt.UserRole)
        page = self.pages[key]
        self.stack.setCurrentWidget(page)
        self.page_title.setText(page.title)
        self.page_sub.setText(page.subtitle)
        try:
            page.refresh()
        except Exception as exc:
            show_error(self, page.title, exc, self.ctx)
        self.update_status_pills()

    def apply_theme(self):
        QApplication.instance().setStyleSheet(theme.stylesheet(self.ctx.settings.get("theme") or "dark"))
        for i in range(self.nav.count()):
            self.nav.item(i).setIcon(glyph_icon(self.nav.item(i).data(Qt.UserRole)))
        self.update_status_pills()
        cur = self.stack.currentWidget()
        if cur is not None:
            cur.update()

    def update_status_pills(self):
        def pill(label, ok, warn=False):
            col = theme.color("success") if ok else (theme.color("warning") if warn else theme.color("danger"))
            return f"<span style='color:{col}'>●</span> {label}&nbsp;&nbsp;&nbsp;"
        ocr = self.ctx.ocr.available
        cls = self.ctx.classifier.available
        st = self.ctx.monitor.status()["state"] if self.ctx.monitor else "stopped"
        self.pills.setText(pill("OCR " + ("available" if ocr else "not installed"), ocr, True)
                           + pill(f"Classifier {self.ctx.classifier.active_version or 'rules only'}", cls, True)
                           + pill(f"Monitoring {st}", st == "running", st != "running")
                           + pill("Offline / local", True))
        self.pills.setToolTip(f"OCR: {self.ctx.ocr.status_text()}\nClassifier: {self.ctx.classifier.status_text()}")
        if hasattr(self, "tray"):
            self.tray.setToolTip(f"DocVault AI – monitoring {st}")
            self.act_pause.setEnabled(st == "running")
            self.act_resume.setEnabled(st == "paused")

    def notify(self, msg):
        self.statusBar().showMessage(msg, 8000)

    # ------------------------------------------------------------------ monitoring bridge & tray
    def monitor_event(self, ev: dict):  # called from monitoring thread
        self.bridge.event.emit(ev)

    def _on_monitor_event(self, ev):
        if ev.get("alert") and hasattr(self, "tray") and self.tray.isVisible():
            name = (ev.get("path") or "").split("\\")[-1]
            self.tray.showMessage("DocVault AI – change detected", f"{ev['type'].replace('_', ' ').title()}: {name}",
                                  QSystemTrayIcon.Information, 5000)

    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.app_icon, self)
        m = QMenu()
        show = QAction("Show DocVault AI", m)
        show.triggered.connect(self._restore)
        self.act_pause = QAction("Pause monitoring", m)
        self.act_pause.triggered.connect(lambda: self.ctx.monitor and self.ctx.monitor.pause())
        self.act_resume = QAction("Resume monitoring", m)
        self.act_resume.triggered.connect(lambda: self.ctx.monitor and self.ctx.monitor.resume())
        quit_ = QAction("Exit", m)
        quit_.triggered.connect(self.quit_from_tray)
        for a in (show, self.act_pause, self.act_resume):
            m.addAction(a)
        m.addSeparator()
        m.addAction(quit_)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self._restore() if r == QSystemTrayIcon.DoubleClick else None)
        self.tray.show()

    def _restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_from_tray(self):
        self._restore()
        self._quitting = True
        self.close()

    # ------------------------------------------------------------------ startup / background
    def _startup(self):
        n = recover_interrupted(self.ctx)
        if n:
            QMessageBox.warning(self, "Interrupted operations", f"{n} organisation operation(s) were interrupted when the "
                                "application last closed. Source files were not changed. Re-run the plan from the Organise "
                                "screen to retry.")
        if self.ctx.monitor is None:
            self.ctx.monitor = MonitorService(self.ctx, on_event=self.monitor_event)
        if self.ctx.settings.get("monitoring_was_active") and self.ctx.db.scalar(
                "SELECT COUNT(*) FROM registered_folders WHERE monitoring_enabled=1", default=0):
            try:
                self.ctx.monitor.start()  # start-up reconciliation detects changes made while closed
                self.notify("Monitoring resumed – reconciling changes made while DocVault AI was closed")
            except Exception as exc:
                show_error(self, "Monitoring", exc, self.ctx)
        if not self.ctx.settings.get("demo_mode_seen") and not self.ctx.db.scalar("SELECT COUNT(*) FROM documents", default=0):
            self.notify("Tip: open Demonstration Mode from the Dashboard to explore DocVault AI with synthetic sample data")
        self.update_status_pills()

    def _auto_backup_tick(self):
        s = self.ctx.settings
        if not s.get("auto_backup_enabled") or not s.get("auto_backup_secret") or self.tasks.critical_running():
            return
        last = self.ctx.db.scalar("SELECT MAX(created_at) FROM backup_history WHERE kind='auto'")
        hours = float(s.get("auto_backup_hours") or 24)
        if last and (dt.datetime.now().astimezone() - dt.datetime.fromisoformat(last)).total_seconds() < hours * 3600:
            return
        try:
            pwd = secure_store.unprotect(s.get("auto_backup_secret"))
        except Exception as exc:
            show_error(self, "Automatic backup", f"The protected automatic-backup password could not be read: {exc}")
            return
        dest = s.get("backup_destination") or str(self.ctx.paths.backups)
        self.tasks.run("Automatic backup", lambda c, p: create_backup(self.ctx, dest, pwd, True, kind="auto"),
                       lambda r: self.notify("Automatic backup created"),
                       lambda e: show_error(self, "Automatic backup", e, self.ctx))

    def after_restore(self):
        self.ctx.monitor = MonitorService(self.ctx, on_event=self.monitor_event)
        self.apply_theme()
        self._nav_changed(self.nav.currentRow())

    def open_demo(self):
        DemoDialog(self).exec()
        cur = self.stack.currentWidget()
        if cur is not None:
            cur.refresh()

    def about(self):
        QMessageBox.about(self, "About DocVault AI",
                          f"<h3>{APP_FULL_NAME}</h3><p>Version {__version__}<br>Developed by {DEVELOPER}<br>ICAI AICA Level 2 "
                          "Individual Capstone Project</p><p>An educational, functional capstone application – not a "
                          "production-certified document management or security system. All processing is local; no "
                          "document or personal information is sent to external services.</p><p>Python · PySide6 · SQLite "
                          "(FTS5) · Watchdog · scikit-learn · pypdf · Tesseract (optional) · ReportLab · OpenPyXL · "
                          "cryptography</p>")

    # ------------------------------------------------------------------ exit handling
    def closeEvent(self, ev):
        mon_active = self.ctx.monitor is not None and self.ctx.monitor.state != "stopped"
        if (not self._quitting and mon_active and self.ctx.settings.get("close_to_tray") and hasattr(self, "tray")
                and self.tray.isVisible()):
            ev.ignore()
            self.hide()
            self.tray.showMessage("DocVault AI is still monitoring",
                                  "The window was minimised to the system tray. Monitoring continues while DocVault AI runs. "
                                  "Use Exit from the tray menu to stop monitoring and close.", QSystemTrayIcon.Information, 6000)
            return
        self._quitting = False
        crit = self.tasks.critical_running()
        if crit:
            QMessageBox.warning(self, "Operation in progress", "These operations are still running and will not be "
                                "terminated silently:\n• " + "\n• ".join(crit) + "\n\nWait for them to finish or cancel them "
                                "first, then close DocVault AI.")
            ev.ignore()
            return
        if mon_active:
            if not confirm(self, "Stop monitoring?", "Closing DocVault AI stops continuous monitoring. Changes made while it "
                           "is closed will be identified by reconciliation the next time it starts (without real-time "
                           "timestamps). Close and stop monitoring?", "Close and stop monitoring"):
                ev.ignore()
                return
        info = backup_due(self.ctx)
        if info["overdue"]:
            box = QMessageBox(QMessageBox.Warning, "Backup reminder",
                              "Important application data has changed since the last successful backup ("
                              + (info["last"][:10] if info["last"] else "never backed up") + ").\n\nCreate a backup before "
                              "exiting?", parent=self)
            b_backup = box.addButton("Backup and Exit", QMessageBox.AcceptRole)
            b_exit = box.addButton("Exit Without Backup", QMessageBox.DestructiveRole)
            box.addButton("Cancel", QMessageBox.RejectRole)
            box.exec()
            clicked = box.clickedButton()
            if clicked is b_backup:
                ev.ignore()
                self.go("backup")
                QMessageBox.information(self, "Backup and Exit", "Enter a password (or choose an unencrypted backup) and "
                                        "click 'Create Backup Now'. DocVault AI will close after the backup is created.")
                page = self.pages["backup"]
                page.create_btn.clicked.disconnect()
                page.create_btn.clicked.connect(lambda: page.create(then=self._exit_after_backup))
                return
            if clicked is not b_exit:
                ev.ignore()
                return
            log_event(self.ctx.db, "exit_without_backup", "", details="User chose to exit without backup")
        self._shutdown()
        ev.accept()
        QTimer.singleShot(0, QApplication.instance().quit)

    def _exit_after_backup(self, ok):
        page = self.pages["backup"]
        page.create_btn.clicked.disconnect()
        page.create_btn.clicked.connect(lambda: page.create())
        if ok:
            self._shutdown()
            QApplication.instance().quit()

    def _shutdown(self):
        try:
            if self.ctx.monitor is not None and self.ctx.monitor.state != "stopped":
                self.ctx.monitor.stop()
                self.ctx.settings.set("monitoring_was_active", True, log=False)
            log_event(self.ctx.db, "application_closed", "")
        except Exception:
            pass
        if hasattr(self, "tray"):
            self.tray.hide()
        self.ctx.close()
