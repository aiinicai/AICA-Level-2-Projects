from __future__ import annotations
import datetime
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem, QStackedWidget, QLabel,
                               QProgressBar, QPushButton, QApplication, QMessageBox)
from .. import APP_NAME, __version__, reports
from ..db import connect
from ..fileops import FileOps
from .common import AppCtx
from .theme import stylesheet, icon, PALETTES
from .pages_a import Dashboard, ClientsPage, ExplorerPage, ClassificationPage
from .pages_b import DuplicatesPage, MissingPage, ReviewPage, DownloadsPage
from .pages_c import SecurityPage, ReportsPage, SettingsPage, ActivityPage

NAV = [("dashboard", "Dashboard", Dashboard), ("clients", "Client Master", ClientsPage), ("explorer", "File Explorer", ExplorerPage),
       ("classify", "Smart Classification", ClassificationPage), ("duplicates", "Duplicate Finder", DuplicatesPage),
       ("missing", "Missing Documents", MissingPage), ("review", "Review Queue", ReviewPage),
       ("downloads", "Downloads Automation", DownloadsPage), ("security", "Security Centre", SecurityPage),
       ("reports", "Reports", ReportsPage), ("settings", "Settings", SettingsPage), ("activity", "Activity & Undo Log", ActivityPage)]


class MainWindow(QMainWindow):
    def __init__(self, cfg):
        super().__init__()
        self.ctx = AppCtx(cfg)
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.resize(1400, 860)
        self.setMinimumSize(1000, 640)
        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QWidget()
        side.setFixedWidth(224)
        side.setObjectName("sideWrap")
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        b = QLabel("CA File Manager"); b.setObjectName("brand")
        bs = QLabel("Document intelligence for CA firms"); bs.setObjectName("brandSub")
        sl.addWidget(b); sl.addWidget(bs)
        self.nav = QListWidget(); self.nav.setObjectName("sidebar"); self.nav.setIconSize(QSize(20, 20))
        sl.addWidget(self.nav, 1)
        self.theme_btn = QPushButton("Switch theme"); self.theme_btn.clicked.connect(self.toggle_theme)
        sl.addWidget(self.theme_btn)
        h.addWidget(side)
        self.stack = QStackedWidget()
        h.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.pages = []
        for key, label, cls in NAV:
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, key)
            self.nav.addItem(it)
            p = cls(self.ctx)
            self.pages.append(p)
            self.stack.addWidget(p)
        self.nav.currentRowChanged.connect(self.switch)
        # status bar
        sb = self.statusBar()
        self.msg = QLabel("Ready")
        self.bar = QProgressBar(); self.bar.setFixedWidth(260); self.bar.setRange(0, 100); self.bar.hide()
        self.cancel_btn = QPushButton("Cancel"); self.cancel_btn.hide(); self.cancel_btn.clicked.connect(self.ctx.cancel_task)
        sb.addWidget(self.msg, 1); sb.addPermanentWidget(self.bar); sb.addPermanentWidget(self.cancel_btn)
        c = self.ctx
        c.busy.connect(self.on_busy); c.progress.connect(self.on_progress); c.toast.connect(self.on_toast); c.changed.connect(self.on_changed)
        self.apply_theme(cfg["theme"])
        self.nav.setCurrentRow(0)
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(60_000)
        QTimer.singleShot(1500, self.tick)

    # -- theme ---------------------------------------------------------------
    def apply_theme(self, mode):
        self.ctx.cfg["theme"] = mode
        QApplication.instance().setStyleSheet(stylesheet(mode))
        col = PALETTES[mode]["side_text"]
        for i, (key, *_r) in enumerate(NAV):
            self.nav.item(i).setIcon(icon(key, col))
        self.theme_btn.setStyleSheet(f"margin: 8px 12px 14px 12px; background: transparent; color: {col}; border: 1px solid {PALETTES[mode]['side_hover']};")
        self.theme_btn.setText("Switch to dark theme" if mode == "light" else "Switch to light theme")

    def toggle_theme(self):
        self.apply_theme("dark" if self.ctx.cfg["theme"] == "light" else "light")
        self.ctx.cfg.save()

    # -- navigation ------------------------------------------------------------
    def switch(self, i):
        if i < 0:
            return
        self.stack.setCurrentIndex(i)
        self.safe_refresh(self.pages[i])

    def safe_refresh(self, page):
        try:
            page.refresh()
        except Exception as e:  # noqa: BLE001
            import logging
            logging.getLogger("cafm.gui").exception("refresh failed")
            self.msg.setText(f"Could not refresh {page.title}: {e}")

    def on_changed(self):
        self.safe_refresh(self.stack.currentWidget())

    # -- status ------------------------------------------------------------------
    def on_busy(self, busy, title):
        self.bar.setVisible(busy); self.cancel_btn.setVisible(busy)
        if busy:
            self.bar.setRange(0, 0)
            self.msg.setText(f"{title}…")
        else:
            self.bar.setRange(0, 100)

    def on_progress(self, stage, done, total, text):
        if total:
            self.bar.setRange(0, 100); self.bar.setValue(int(100 * done / max(total, 1)))
        else:
            self.bar.setRange(0, 0)
        self.msg.setText(text)

    def on_toast(self, text):
        if text.startswith("theme:"):
            self.apply_theme(text[6:]); return
        self.msg.setText(text)
        self.statusBar().showMessage("", 1)

    # -- background chores ---------------------------------------------------------
    def tick(self):
        """Every minute: scheduled weekly report + retry queue for locked/syncing files."""
        ctx = self.ctx
        if ctx.is_busy:
            return
        try:
            if reports.weekly_due(ctx.conn, ctx.cfg):
                ctx.run_task("Weekly report", lambda p, c: reports.generate(ctx.cfg),
                             lambda r: ctx.toast.emit(f"Weekly report generated: {r['pdf']}"), self)
                return
            now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            due = ctx.conn.execute("SELECT COUNT(*) FROM retry_queue WHERE status='pending' AND next_try<=?", (now,)).fetchone()[0]
            if due:
                def fn(prog, cancel):
                    conn = connect(ctx.cfg["database_path"])
                    try:
                        return FileOps(conn, ctx.cfg).process_retries()
                    finally:
                        conn.close()
                ctx.run_task("Retry queue", fn, lambda r: ctx.toast.emit(f"Retry queue: {r['done']} done, {r['still_busy']} still busy"), self)
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger("cafm.gui").exception("tick failed")

    def closeEvent(self, e):
        if self.ctx.is_busy:
            if QMessageBox.question(self, "Job running", "A background job is running. Cancel it and quit?") != QMessageBox.Yes:
                e.ignore(); return
            self.ctx.cancel_task(); self.ctx.task.wait(8000)
        if self.ctx.watcher:
            self.ctx.watcher.stop()
        self.ctx.cfg.save()
        e.accept()
