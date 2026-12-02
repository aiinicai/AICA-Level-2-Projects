"""Main Application Window with Left Sidebar Navigation (Section 4 & 23)."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QPushButton, QStackedWidget, QFrame,
)
from app.config import APP_TITLE
from app.ui.context import AppContext
from app.ui.pages.dashboard_page import DashboardPage
from app.ui.pages.client_master_page import ClientMasterPage
from app.ui.pages.entity_info_page import EntityInfoPage
from app.ui.pages.trial_balance_page import TrialBalancePage
from app.ui.pages.ledger_mapping_page import LedgerMappingPage
from app.ui.pages.adjustments_page import AdjustmentsPage
from app.ui.pages.inventory_page import InventoryPage
from app.ui.pages.fixed_assets_page import FixedAssetsPage
from app.ui.pages.fs_preview_page import FSPreviewPage
from app.ui.pages.notes_disclosures_page import NotesDisclosuresPage
from app.ui.pages.as_disclosures_page import ASDisclosuresPage
from app.ui.pages.validation_page import ValidationPage
from app.ui.pages.reports_export_page import ReportsExportPage
from app.ui.pages.backup_restore_page import BackupRestorePage
from app.ui.pages.settings_page import SettingsPage


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.ctx.on_project_changed = self._on_project_changed
        self.ctx.navigate_to = self.navigate_to

        self.setWindowTitle(APP_TITLE)
        self.resize(1360, 840)

        root = QWidget()
        self.setCentralWidget(root)
        main_lay = QHBoxLayout(root)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        # Left Dark Navy Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(235)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(0, 0, 0, 12)
        sb_lay.setSpacing(2)

        sb_title = QLabel("GENIUS FS UTILITY")
        sb_title.setObjectName("SidebarTitle")
        sb_lay.addWidget(sb_title)

        self.stack = QStackedWidget()
        self.pages: dict[str, QWidget] = {
            "dashboard": DashboardPage(ctx),
            "client_master": ClientMasterPage(ctx),
            "entity_info": EntityInfoPage(ctx),
            "trial_balance": TrialBalancePage(ctx),
            "ledger_mapping": LedgerMappingPage(ctx),
            "adjustments": AdjustmentsPage(ctx),
            "inventory": InventoryPage(ctx),
            "fixed_assets": FixedAssetsPage(ctx),
            "fs_preview": FSPreviewPage(ctx),
            "notes_disclosures": NotesDisclosuresPage(ctx),
            "as_disclosures": ASDisclosuresPage(ctx),
            "validation": ValidationPage(ctx),
            "reports_export": ReportsExportPage(ctx),
            "backup_restore": BackupRestorePage(ctx),
            "settings": SettingsPage(ctx),
        }

        nav_items = [
            ("dashboard", "Dashboard"),
            ("client_master", "Client Master"),
            ("entity_info", "Create / Edit Entity Info"),
            ("trial_balance", "Import Trial Balance"),
            ("ledger_mapping", "Ledger Mapping"),
            ("adjustments", "Year-end Adjustments"),
            ("inventory", "Inventory"),
            ("fixed_assets", "Property, Plant and Equipments"),
            ("fs_preview", "Financial Statements"),
            ("notes_disclosures", "Notes to Accounts"),
            ("as_disclosures", "AS Disclosures (AS 1–29)"),
            ("validation", "Validation & Review"),
            ("reports_export", "Reports & Export"),
            ("backup_restore", "Backup & Restore"),
            ("settings", "Settings"),
        ]

        self.nav_buttons: dict[str, QPushButton] = {}
        for key, label in nav_items:
            self.stack.addWidget(self.pages[key])
            btn = QPushButton(label)
            btn.setObjectName("SidebarBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, k=key: self.navigate_to(k))
            sb_lay.addWidget(btn)
            self.nav_buttons[key] = btn

        sb_lay.addStretch()
        main_lay.addWidget(sidebar)

        # Right Content Area (Header + Stack)
        right = QWidget()
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(0)

        header = QFrame()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(54)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(18, 0, 18, 0)
        app_lbl = QLabel(APP_TITLE)
        app_lbl.setObjectName("AppHeaderTitle")
        hl.addWidget(app_lbl)
        hl.addStretch()
        self.lbl_active_proj = QLabel("Active Project: None Selected")
        self.lbl_active_proj.setStyleSheet("color: #2563EB; font-weight: bold;")
        hl.addWidget(self.lbl_active_proj)

        right_lay.addWidget(header)
        right_lay.addWidget(self.stack, 1)
        main_lay.addWidget(right, 1)

        self.navigate_to("dashboard")

    def navigate_to(self, key: str):
        if key not in self.pages:
            return
        for k, b in self.nav_buttons.items():
            b.setProperty("active", "true" if k == key else "false")
            b.style().unpolish(b)
            b.style().polish(b)
        page = self.pages[key]
        self.stack.setCurrentWidget(page)
        if hasattr(page, "refresh"):
            page.refresh()

    def _on_project_changed(self):
        if self.ctx.active_fy_id:
            fy = self.ctx.repo.get_fy(self.ctx.active_fy_id)
            if fy:
                self.lbl_active_proj.setText(f"Active Project: {fy['client_name']} | FY {fy['fy_label']}")
                return
        self.lbl_active_proj.setText("Active Project: None Selected")
