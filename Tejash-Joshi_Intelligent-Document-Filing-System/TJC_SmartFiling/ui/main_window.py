"""Main window with sidebar navigation."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from ui.app_context import AppContext
from ui.client_master_ui import ClientMasterPage, ReconciliationPage
from ui.dashboard import AboutPage, DashboardPage, ReportsPage
from ui.exception_centre import ExceptionCentrePage
from ui.folder_mapping_ui import FolderMappingPage, NamingPage
from ui.history_ui import HistoryPage
from ui.processing_ui import ProcessingPage
from ui.settings_ui import DiagnosticsPage, SettingsPage
from utils.paths import APP_NAME, APP_VERSION

PAGES = [
    ("dashboard", "Dashboard", DashboardPage), ("clients", "Client Master", ClientMasterPage),
    ("recon", "Client Index Reconciliation", ReconciliationPage), ("folders", "Folder Structure Master", FolderMappingPage),
    ("naming", "Naming Convention Master", NamingPage), ("processing", "Document Processing", ProcessingPage),
    ("exceptions", "Exception Centre", ExceptionCentrePage), ("history", "Processing History", HistoryPage),
    ("reports", "Reports", ReportsPage), ("settings", "Settings", SettingsPage),
    ("diagnostics", "Diagnostics", DiagnosticsPage), ("about", "About", AboutPage),
]


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(1360, 860)
        central = QWidget()
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(240)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 10)
        sv.setSpacing(0)
        t = QLabel("TJC SmartFiling")
        t.setObjectName("AppTitle")
        s = QLabel("Intelligent Offline Document Management")
        s.setObjectName("AppSub")
        sv.addWidget(t)
        sv.addWidget(s)
        self.stack = QStackedWidget()
        self.pages = {}
        self.buttons = {}
        grp = QButtonGroup(self)
        grp.setExclusive(True)
        for key, label, cls in PAGES:
            page = cls(ctx)
            wrap = QWidget()
            wl = QVBoxLayout(wrap)
            wl.setContentsMargins(22, 16, 22, 16)
            wl.addWidget(page)
            self.stack.addWidget(wrap)
            self.pages[key] = (page, wrap)
            b = QPushButton(label)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.show_page(k))
            grp.addButton(b)
            sv.addWidget(b)
            self.buttons[key] = b
        sv.addStretch(1)
        off = QLabel("  ● Offline — no data leaves this PC")
        off.setStyleSheet("background: transparent; color: #9FD8A8; font-size: 8pt; padding: 8px;")
        sv.addWidget(off)
        h.addWidget(side)
        h.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        ctx.navigate.connect(self._navigate)
        self.show_page("dashboard")
        if not ctx.is_configured()[0]:
            QTimer.singleShot(300, lambda: self.show_page("settings"))
        elif ctx.settings.get("auto_build_index_on_start", True):
            # picks up new client folders and reads identity documents of clients not scanned yet
            QTimer.singleShot(800, ctx.start_index_build)

    def show_page(self, key: str):
        page, wrap = self.pages[key]
        self.stack.setCurrentWidget(wrap)
        self.buttons[key].setChecked(True)
        if hasattr(page, "refresh") and key not in ("recon", "processing"):
            try:
                page.refresh()
            except Exception:
                pass

    def _navigate(self, target: str):
        key, _, arg = target.partition(":")
        self.show_page(key)
        page = self.pages[key][0]
        if key == "processing" and arg:
            page.start("Automatic" if arg == "auto" else "Preview")
        elif key == "recon" and arg == "run":
            page.run(True)

    def closeEvent(self, e):
        self.ctx.stop_index_build()
        for th, _w in getattr(self.ctx, "_threads", []):
            try:
                if th.isRunning():
                    th.wait(8000)   # index build stops after the current file
            except RuntimeError:
                pass                # thread object already deleted
        if self.ctx.monitor:
            self.ctx.monitor.stop()
        self.ctx.passwords.clear()
        super().closeEvent(e)
