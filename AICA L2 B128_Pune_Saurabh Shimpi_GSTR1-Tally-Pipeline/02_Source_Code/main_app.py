"""PyQt6 Desktop GUI (Presentation Layer) for GSTR-1 & Tally Automated Pipeline.

5-Step Sequential CA Workbench:
  1. Collect Invoices   - Extract PDFs/Images/Folder into Staging + Month-wise filtering
  2. Map Tally (>90%)   - Pull Tally company/ledgers (names only) & auto-map >90% fuzzy
  3. Verify Batch       - Inspect, filter, resolve duplicates & edit BEFORE saving to DB
  4. Saved Database     - Persist verified deduplicated invoices in SQLite + manage DB
  5. Send Tally / GSTR1 - Month-wise Live Tally HTTP Push, GSTR-1 JSON & Excel Workbook

Plus compact utilities: Parser & Visual Preview, Company Formats & Settings.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from bootstrap import ensure_required_libraries

ensure_required_libraries()

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPalette, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStyledItemDelegate,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import (
    DEFAULT_APP_NAME,
    DEFAULT_APP_TAGLINE,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    EXPORTS_DIR,
    SAMPLE_INVOICES_DIR,
    extract_state_code,
    format_state_code_name,
    get_asset_path,
    state_code_choices,
)
from database import DatabaseManager
from logic import InvoiceRecord, PipelineService, mask_license_key
from logic.gst_validator import extract_invoice_month_key, format_month_label, month_key_to_gstr1_fp, validate_invoice


from ui_dialogs import (
    ClientDialog,
    ComboBoxDelegate,
    DuplicateReviewDialog,
    EditableComboBox,
    ExcelColumnFilterDialog,
    IngestionWorker,
    LoginDialog,
    SortableTableItem,
    _configure_adjustable_table,
)
from ui_theme import DARK_QSS, LIGHT_QSS, _detect_system_dark_mode, build_palette


INVOICE_GRID_HEADERS = [
    "OK",
    "Status",
    "Duplicate",
    "Table",
    "Source",
    "Format",
    "Inv No",
    "Date",
    "Party",
    "GSTIN",
    "POS (State)",
    "Type",
    "Taxable (₹)",
    "CGST (₹)",
    "SGST (₹)",
    "IGST (₹)",
    "Total (₹)",
    "Sales Ledger",
    "Error / Note",
]
DEFAULT_INVOICE_VISUAL_ORDER: list[int] = [0, 1, 18, 2, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 4, 5]


class MainWindow(QMainWindow):
    """5-Step Sequential CA Workbench."""

    def __init__(
        self,
        db_path: Path | str | None = None,
        service: PipelineService | None = None,
        current_user: dict[str, Any] | None = None,
    ) -> None:
        super().__init__()
        if service is not None:
            self.service = service
        elif db_path:
            self.service = PipelineService(DatabaseManager(db_path))
        else:
            self.service = PipelineService()
        self.current_user: dict[str, Any] = current_user or {
            "username": "admin",
            "display_name": "CA Administrator",
            "role": "CA_ADMIN",
        }
        self.current_client_id: int = self.service.default_client_id
        self.staged_invoices: list[InvoiceRecord] = []
        self._staged_by_id: dict[int, InvoiceRecord] = {}
        self.invoices_cache: list[InvoiceRecord] = []
        self._invoice_by_id: dict[int, InvoiceRecord] = {}
        self.formats_cache: list[dict] = []
        self._tally_ledger_names_cache: list[str] = []
        self._dirty_pages: set[int] = set()
        self._parser_details_dirty: bool = True
        self._parser_return_page: int = 2
        self.selected_invoice: InvoiceRecord | None = None
        self.selected_format_id: int | None = None
        self.tagged_rule_hints: dict[str, str] = {}
        self.preview_zoom: float = 1.6
        self.preview_page_num: int = 1
        self.preview_total_pages: int = 1
        self.preview_png_cache: dict[tuple[str, int, float], bytes] = {}
        self.sidebar_collapsed: bool = False
        self.column_filters: dict[int, set[str]] = {}
        self.db_column_filters: dict[int, set[str]] = {}
        self.quick_search_text: str = ""
        self.db_search_text: str = ""
        self.worker: IngestionWorker | None = None
        self.dark_mode: bool = _detect_system_dark_mode()
        self.kpi_cards: list[tuple[QFrame, QLabel, QLabel, str, str]] = []
        self.nav_buttons: list[QPushButton] = []
        self.nav_meta: list[tuple[str, str]] = []
        self.sidebar_hide_when_collapsed: list[QWidget] = []

        self.setWindowTitle("GSTR-1 & TallyPrime Pipeline")
        ico_path = get_asset_path("app_icon.png")
        if ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        if avail is not None and avail.width() >= 960 and avail.height() >= 580:
            target_w = min(1366, avail.width() - 16)
            target_h = min(820, avail.height() - 24)
            self.setMinimumSize(min(900, avail.width() - 24), min(580, avail.height() - 28))
            self.resize(target_w, target_h)
            self.move(
                avail.x() + max(0, (avail.width() - target_w) // 2),
                avail.y() + max(0, (avail.height() - target_h) // 2),
            )
        else:
            self.resize(1366, 820)
            self.setMinimumSize(900, 580)

        self._build_ui()
        self._apply_software_branding()
        self._apply_theme(dark_mode=self.dark_mode)
        self._load_clients()
        self._refresh_all()

    def _apply_theme(self, dark_mode: bool) -> None:
        self.dark_mode = dark_mode
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setStyle("Fusion")
            app.setPalette(build_palette(dark_mode))
            app.setStyleSheet(DARK_QSS if dark_mode else LIGHT_QSS)

        if dark_mode:
            self.theme_btn.setText("☀")
            self.theme_btn.setToolTip("Normal (Light) Mode")
        else:
            self.theme_btn.setText("🌙")
            self.theme_btn.setToolTip("Dark Mode")

        card_bg = "#111827" if dark_mode else "#FFFFFF"
        card_border = "#334155" if dark_mode else "#CBD5E1"
        title_fg = "#94A3B8" if dark_mode else "#64748B"
        for card, t_lbl, v_lbl, light_c, dark_c in self.kpi_cards:
            card.setStyleSheet(
                f"background-color: {card_bg}; border: 1px solid {card_border}; border-radius: 6px; padding: 4px;"
            )
            t_lbl.setStyleSheet(f"color: {title_fg}; font-size: 10px; font-weight: 600; border: none;")
            v_lbl.setStyleSheet(
                f"color: {dark_c if dark_mode else light_c}; font-size: 14px; font-weight: 700; border: none;"
            )
        self._refresh_page_if_dirty(self.pages.currentIndex(), force=True)

    def _toggle_theme(self) -> None:
        self._apply_theme(not self.dark_mode)

    def _switch_page(self, idx: int) -> None:
        self.pages.setCurrentIndex(idx)
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == idx)
        self._refresh_page_if_dirty(idx)
        self._update_kpi_for_current_stage()

    def _refresh_page_if_dirty(self, idx: int, force: bool = False) -> None:
        if idx == 5:
            if force or self._parser_details_dirty:
                if self.selected_invoice is not None:
                    self._populate_parser_details(self.selected_invoice)
                elif self.staged_invoices:
                    self.selected_invoice = self.staged_invoices[0]
                    self._populate_parser_details(self.selected_invoice)
                elif self.invoices_cache:
                    self.selected_invoice = self.invoices_cache[0]
                    self._populate_parser_details(self.selected_invoice)
                self._parser_details_dirty = False
            return
        if not force and idx not in self._dirty_pages:
            return
        self._dirty_pages.discard(idx)
        if idx == 0:
            self._refresh_step1_collect()
        elif idx == 1:
            self._refresh_step2_mapping()
        elif idx == 2:
            self._refresh_step3_verify()
        elif idx == 3:
            self._refresh_step4_database()
        elif idx == 4:
            self._refresh_step5_export()
        elif idx == 6:
            self._refresh_company_formats()

    # --- UI Construction ---

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        shell = QHBoxLayout(central)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)

        # ==================== LEFT SIDEBAR ====================
        self.sidebar_scroll = QScrollArea()
        self.sidebar_scroll.setWidgetResizable(True)
        self.sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar_scroll.setFixedWidth(214)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sb = QVBoxLayout(sidebar)
        sb.setContentsMargins(8, 8, 8, 8)
        sb.setSpacing(5)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(4)
        self.brand_lbl = QLabel("GSTR-1 & Tally")
        self.brand_lbl.setWordWrap(True)
        self.brand_lbl.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        self.theme_btn = QPushButton("🌙")
        self.theme_btn.setObjectName("themeBtn")
        self.theme_btn.setFixedSize(28, 26)
        self.theme_btn.clicked.connect(self._toggle_theme)
        self.sidebar_toggle_btn = QPushButton("◀")
        self.sidebar_toggle_btn.setObjectName("secondaryBtn")
        self.sidebar_toggle_btn.setFixedSize(28, 26)
        self.sidebar_toggle_btn.setToolTip("Shrink / Expand sidebar")
        self.sidebar_toggle_btn.clicked.connect(self._toggle_sidebar)
        brand_row.addWidget(self.brand_lbl, 1)
        brand_row.addWidget(self.theme_btn)
        brand_row.addWidget(self.sidebar_toggle_btn)
        sb.addLayout(brand_row)

        self.co_hdr = QLabel("Company")
        self.co_hdr.setObjectName("sidebarHeading")
        sb.addWidget(self.co_hdr)

        self.client_combo = QComboBox()
        self.client_combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.client_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.client_combo.setMinimumContentsLength(8)
        self.client_combo.currentIndexChanged.connect(self._on_client_changed)
        sb.addWidget(self.client_combo)

        self.co_btn_host = QWidget()
        co_btn_row = QHBoxLayout(self.co_btn_host)
        co_btn_row.setContentsMargins(0, 0, 0, 0)
        co_btn_row.setSpacing(3)
        self.edit_client_btn = QPushButton("Edit")
        self.edit_client_btn.setObjectName("secondaryBtn")
        self.edit_client_btn.clicked.connect(self._edit_current_client)
        self.new_client_btn = QPushButton("+ Co.")
        self.new_client_btn.setObjectName("secondaryBtn")
        self.new_client_btn.clicked.connect(self._add_new_client)
        self.check_live_tally_btn = QPushButton("Live")
        self.check_live_tally_btn.setObjectName("successBtn")
        self.check_live_tally_btn.setToolTip("Check live open company in TallyPrime")
        self.check_live_tally_btn.clicked.connect(self._check_live_tally_status)
        co_btn_row.addWidget(self.edit_client_btn, 1)
        co_btn_row.addWidget(self.new_client_btn, 1)
        co_btn_row.addWidget(self.check_live_tally_btn, 1)
        sb.addWidget(self.co_btn_host)

        self.tally_live_badge = QLabel("Tally: ?")
        self.tally_live_badge.setWordWrap(True)
        self.tally_live_badge.setStyleSheet(
            "background-color: #1E293B; color: #CBD5E1; border: 1px solid #475569; "
            "border-radius: 4px; padding: 3px 6px; font-size: 10px; font-weight: 600;"
        )
        sb.addWidget(self.tally_live_badge)

        self.nav_hdr = QLabel("5-Step Pipeline")
        self.nav_hdr.setObjectName("sidebarHeading")
        sb.addWidget(self.nav_hdr)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_meta = [
            ("1️⃣", "Collect Invoices"),
            ("2️⃣", "Map Tally (>90%)"),
            ("3️⃣", "Verify Batch"),
            ("4️⃣", "Saved Database"),
            ("5️⃣", "Send Tally/GSTR1"),
            ("👁", "Parser & Preview"),
            ("⚙", "Formats & Settings"),
        ]
        for idx, (icon_txt, label) in enumerate(self.nav_meta):
            if idx == 5:
                sep = QFrame()
                sep.setFrameShape(QFrame.Shape.HLine)
                sep.setStyleSheet("color: #475569; margin: 4px 0;")
                sb.addWidget(sep)
            btn = QPushButton(f"{icon_txt}  {label}")
            btn.setObjectName("navBtn")
            btn.setToolTip(label)
            btn.setCheckable(True)
            btn.setChecked(idx == 0)
            btn.clicked.connect(lambda _checked, i=idx: self._switch_page(i))
            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)
            sb.addWidget(btn)

        self.ing_hdr = QLabel("Quick Batch")
        self.ing_hdr.setObjectName("sidebarHeading")
        sb.addWidget(self.ing_hdr)

        self.ing_grid = QGridLayout()
        self.ing_grid.setSpacing(4)
        self.ingest_files_btn = QPushButton("+ PDF/Img")
        self.ingest_files_btn.setToolTip("Step 1: Collect PDFs / invoice images")
        self.ingest_files_btn.clicked.connect(self._pick_pdf_files)
        self.ingest_folder_btn = QPushButton("+ Folder")
        self.ingest_folder_btn.setToolTip("Step 1: Collect folder of PDFs / images")
        self.ingest_folder_btn.clicked.connect(self._pick_pdf_folder)
        self.refresh_btn = QPushButton("↻ Map >90%")
        self.refresh_btn.setToolTip("Step 2: Run Formats & >90% Tally Auto-Map")
        self.refresh_btn.clicked.connect(self._run_step2_auto_map)
        self.scan_dups_btn = QPushButton("Duplicates")
        self.scan_dups_btn.setObjectName("warningBtn")
        self.scan_dups_btn.setToolTip("Step 3: Review duplicate invoices")
        self.scan_dups_btn.clicked.connect(self._review_duplicates_dialog)
        self.approve_all_valid_btn = QPushButton("Approve")
        self.approve_all_valid_btn.setObjectName("secondaryBtn")
        self.approve_all_valid_btn.setToolTip("Approve valid non-duplicate invoices")
        self.approve_all_valid_btn.clicked.connect(self._approve_all_non_error)
        self.clear_btn = QPushButton("Clear Stage")
        self.clear_btn.setObjectName("dangerBtn")
        self.clear_btn.setToolTip("Clear current staged batch")
        self.clear_btn.clicked.connect(self._clear_staged_batch)

        self.ing_grid.addWidget(self.ingest_files_btn, 0, 0)
        self.ing_grid.addWidget(self.ingest_folder_btn, 0, 1)
        self.ing_grid.addWidget(self.refresh_btn, 1, 0)
        self.ing_grid.addWidget(self.scan_dups_btn, 1, 1)
        self.ing_grid.addWidget(self.approve_all_valid_btn, 2, 0)
        self.ing_grid.addWidget(self.clear_btn, 2, 1)
        sb.addLayout(self.ing_grid)

        self.exp_hdr = QLabel("Step 5 Export")
        self.exp_hdr.setObjectName("sidebarHeading")
        sb.addWidget(self.exp_hdr)

        self.exp_grid = QGridLayout()
        self.exp_grid.setSpacing(4)
        self.push_tally_btn = QPushButton("Push Live Tally")
        self.push_tally_btn.setObjectName("warningBtn")
        self.push_tally_btn.clicked.connect(self._push_to_tally)
        self.export_gstr1_btn = QPushButton("GSTR-1")
        self.export_gstr1_btn.setObjectName("successBtn")
        self.export_gstr1_btn.clicked.connect(self._export_gstr1_json)
        self.sb_excel_btn = QPushButton("Excel")
        self.sb_excel_btn.setObjectName("successBtn")
        self.sb_excel_btn.clicked.connect(self._export_current_excel)
        self.exp_grid.addWidget(self.push_tally_btn, 0, 0, 1, 2)
        self.exp_grid.addWidget(self.export_gstr1_btn, 1, 0)
        self.exp_grid.addWidget(self.sb_excel_btn, 1, 1)
        sb.addLayout(self.exp_grid)

        self.auto_apply_remaining_chk = QCheckBox("Auto-Apply ↓ Remaining")
        self.auto_apply_remaining_chk.setToolTip("Apply edits to rows below")
        sb.addWidget(self.auto_apply_remaining_chk)

        self.user_footer_host = QWidget()
        uf_row = QHBoxLayout(self.user_footer_host)
        uf_row.setContentsMargins(0, 4, 0, 0)
        uf_row.setSpacing(4)
        self.user_badge_lbl = QLabel(f"👤 {self.current_user.get('username', 'admin')}")
        self.user_badge_lbl.setStyleSheet("font-size: 10px; font-weight: 600;")
        self.switch_user_btn = QPushButton("Switch")
        self.switch_user_btn.setObjectName("secondaryBtn")
        self.switch_user_btn.setToolTip("Lock / Switch User or Manage License")
        self.switch_user_btn.clicked.connect(self._switch_user_session)
        uf_row.addWidget(self.user_badge_lbl, 1)
        uf_row.addWidget(self.switch_user_btn)
        sb.addWidget(self.user_footer_host)

        sb.addStretch(1)
        self.sidebar_hide_when_collapsed = [
            self.brand_lbl,
            self.theme_btn,
            self.co_hdr,
            self.client_combo,
            self.co_btn_host,
            self.tally_live_badge,
            self.nav_hdr,
            self.ing_hdr,
            self.exp_hdr,
            self.auto_apply_remaining_chk,
            self.user_footer_host,
        ]
        self.sidebar_scroll.setWidget(sidebar)
        shell.addWidget(self.sidebar_scroll)

        # ==================== MAIN RIGHT WORKSPACE ====================
        main_pane = QWidget()
        main_lay = QVBoxLayout(main_pane)
        main_lay.setContentsMargins(10, 8, 10, 8)
        main_lay.setSpacing(6)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setVisible(False)
        main_lay.addWidget(self.progress_bar)

        kpi_layout = QHBoxLayout()
        kpi_layout.setSpacing(6)
        self.kpi_total = self._make_kpi_card("Staging Rows", "0", "#1E293B", "#F8FAFC")
        self.kpi_valid = self._make_kpi_card("Ready", "0", "#047857", "#34D399")
        self.kpi_dups = self._make_kpi_card("Duplicates", "0", "#7C3AED", "#C4B5FD")
        self.kpi_warn = self._make_kpi_card("Warnings", "0", "#B45309", "#FBBF24")
        self.kpi_err = self._make_kpi_card("Errors", "0", "#DC2626", "#F87171")
        self.kpi_taxable = self._make_kpi_card("Taxable", "₹0.00", "#1E40AF", "#60A5FA")
        self.kpi_tax = self._make_kpi_card("GST Tax", "₹0.00", "#6D28D9", "#A78BFA")
        self.kpi_buckets = self._make_kpi_card("B2B / B2CL / B2CS", "0 / 0 / 0", "#0F766E", "#2DD4BF")
        for card in (
            self.kpi_total,
            self.kpi_valid,
            self.kpi_dups,
            self.kpi_warn,
            self.kpi_err,
            self.kpi_taxable,
            self.kpi_tax,
            self.kpi_buckets,
        ):
            kpi_layout.addWidget(card)
        main_lay.addLayout(kpi_layout)

        self.pages = QStackedWidget()
        self.tabs = self.pages
        main_lay.addWidget(self.pages, 1)

        self._build_step1_collect_page()
        self._build_step2_map_page()
        self._build_step3_verify_page()
        self._build_step4_database_page()
        self._build_step5_export_page()
        self._build_parser_details_page()
        self._build_formats_and_settings_page()

        shell.addWidget(main_pane, 1)

    def _toggle_sidebar(self) -> None:
        self.sidebar_collapsed = not self.sidebar_collapsed
        for w in self.sidebar_hide_when_collapsed:
            w.setVisible(not self.sidebar_collapsed)

        action_pairs = [
            (self.ingest_files_btn, "📄+", "+ PDF/Img"),
            (self.ingest_folder_btn, "📁+", "+ Folder"),
            (self.refresh_btn, "↻", "↻ Map >90%"),
            (self.scan_dups_btn, "♊", "Duplicates"),
            (self.approve_all_valid_btn, "✔", "Approve"),
            (self.clear_btn, "🗑", "Clear Stage"),
            (self.push_tally_btn, "⬆", "Push Live Tally"),
            (self.export_gstr1_btn, "{}", "GSTR-1"),
            (self.sb_excel_btn, "XLS", "Excel"),
        ]
        if self.sidebar_collapsed:
            self.sidebar_scroll.setFixedWidth(54)
            self.sidebar_toggle_btn.setText("▶")
            for btn, (icon_txt, _label) in zip(self.nav_buttons, self.nav_meta):
                btn.setText(icon_txt)
                btn.setStyleSheet("text-align: center; padding: 7px 2px;")
            for btn, icon_txt, _ in action_pairs:
                btn.setText(icon_txt)
            for idx, (btn, _, _) in enumerate(action_pairs[:6]):
                self.ing_grid.addWidget(btn, idx, 0, 1, 2)
            for idx, (btn, _, _) in enumerate(action_pairs[6:]):
                self.exp_grid.addWidget(btn, idx, 0, 1, 2)
        else:
            self.sidebar_scroll.setFixedWidth(214)
            self.sidebar_toggle_btn.setText("◀")
            for btn, (icon_txt, label) in zip(self.nav_buttons, self.nav_meta):
                btn.setText(f"{icon_txt}  {label}")
                btn.setStyleSheet("")
            for btn, _, full_txt in action_pairs:
                btn.setText(full_txt)
            for idx, (btn, _, _) in enumerate(action_pairs[:6]):
                self.ing_grid.addWidget(btn, idx // 2, idx % 2, 1, 1)
            self.exp_grid.addWidget(self.push_tally_btn, 0, 0, 1, 2)
            self.exp_grid.addWidget(self.export_gstr1_btn, 1, 0)
            self.exp_grid.addWidget(self.sb_excel_btn, 1, 1)

    # --- Step 1: Collect Invoices (+ Month Filter) ---

    def _build_step1_collect_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        b1 = QPushButton("+ Add PDFs / Images")
        b1.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        b1.clicked.connect(self._pick_pdf_files)
        b2 = QPushButton("+ Add Folder")
        b2.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        b2.clicked.connect(self._pick_pdf_folder)
        b3 = QPushButton("Load Samples")
        b3.setObjectName("secondaryBtn")
        b3.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        b3.clicked.connect(self._load_sample_dataset)

        prev_btn = QPushButton("👁 Preview")
        prev_btn.setObjectName("secondaryBtn")
        prev_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        prev_btn.clicked.connect(lambda: self._open_preview_from_table(self.collect_table, self._staged_by_id, 0))

        self.s1_fill_btn = QPushButton("Apply -> Remaining ▾")
        self.s1_fill_btn.setObjectName("secondaryBtn")
        self.s1_fill_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        reset_cols_btn = QPushButton("↺ Cols")
        reset_cols_btn.setObjectName("secondaryBtn")
        reset_cols_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        reset_cols_btn.setToolTip("Reset column order")
        reset_cols_btn.clicked.connect(lambda: self._reset_grid_column_order(self.collect_table, "collect"))

        clr_btn = QPushButton("Clear")
        clr_btn.setObjectName("dangerBtn")
        clr_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        clr_btn.clicked.connect(self._clear_staged_batch)

        next_btn = QPushButton("Next: 2. Map Tally (>90%) →")
        next_btn.setObjectName("successBtn")
        next_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        next_btn.clicked.connect(self._go_step1_to_step2)

        bar.addWidget(b1)
        bar.addWidget(b2)
        bar.addWidget(b3)
        bar.addStretch(1)
        bar.addWidget(prev_btn)
        bar.addWidget(self.s1_fill_btn)
        bar.addWidget(reset_cols_btn)
        bar.addWidget(clr_btn)
        bar.addWidget(next_btn)
        lay.addLayout(bar)

        flt_bar = QHBoxLayout()
        flt_bar.setSpacing(6)
        flt_bar.addWidget(QLabel("Collect Month:"))
        self.s1_collect_month_edit = EditableComboBox()
        self.s1_collect_month_edit.setMaximumWidth(135)
        now = datetime.now()
        collect_months = ["All Months"]
        for m_offset in range(0, 12):
            mm = ((now.month - 1 - m_offset) % 12) + 1
            yy = now.year - ((12 - now.month + m_offset) // 12)
            collect_months.append(f"{mm:02d}-{yy}")
        self.s1_collect_month_edit.set_choices(collect_months)
        self.s1_collect_month_edit.setCurrentText("All Months")
        self.s1_collect_month_edit.setToolTip("Filter collection month (MM-YYYY)")
        flt_bar.addWidget(self.s1_collect_month_edit)

        flt_bar.addWidget(QLabel("View Month:"))
        self.s1_month_combo = QComboBox()
        self.s1_month_combo.setMinimumWidth(115)
        self.s1_month_combo.currentIndexChanged.connect(self._apply_step1_filters)
        flt_bar.addWidget(self.s1_month_combo)

        self.s1_search_edit = QLineEdit()
        self.s1_search_edit.setPlaceholderText("Search collected...")
        self.s1_search_edit.textChanged.connect(self._apply_step1_filters)
        flt_bar.addWidget(self.s1_search_edit, 1)

        self.s1_count_lbl = QLabel("0 / 0")
        flt_bar.addWidget(self.s1_count_lbl)
        lay.addLayout(flt_bar)

        self.collect_table = QTableWidget(0, len(INVOICE_GRID_HEADERS))
        self.collect_table.setHorizontalHeaderLabels(INVOICE_GRID_HEADERS)
        self.collect_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.collect_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.collect_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.collect_table.setSortingEnabled(True)
        self.collect_table.setColumnHidden(0, True)
        _configure_adjustable_table(self.collect_table, stretch_col=None)
        self._setup_movable_grid_columns(self.collect_table, "collect")
        self._attach_invoice_grid_fill_menu(self.collect_table, is_db=False)
        self.s1_fill_btn.setMenu(self._build_invoice_apply_menu(self.collect_table, False, self.s1_fill_btn))
        lay.addWidget(self.collect_table, 1)

        info_lbl = QLabel("Staging batch: drag column headers to rearrange & auto-save.")
        info_lbl.setWordWrap(True)
        lay.addWidget(info_lbl)
        self.pages.addWidget(page)

    # --- Step 2: Process & Map with Tally (>90% Fuzzy Lookup) ---

    def _build_step2_map_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(QLabel("Tally URL:"))
        self.tp_url_edit = QLineEdit("http://localhost:9000")
        self.tp_url_edit.setMaximumWidth(155)
        top.addWidget(self.tp_url_edit)

        top.addWidget(QLabel("Bound Co.:"))
        self.tp_bound_company_edit = QLineEdit()
        self.tp_bound_company_edit.setReadOnly(True)
        self.tp_bound_company_edit.setMinimumWidth(180)
        self.tp_bound_company_edit.setPlaceholderText("Pull Tally & bind company...")
        top.addWidget(self.tp_bound_company_edit, 1)

        self.tp_pull_btn = QPushButton("Pull Tally Companies")
        self.tp_pull_btn.clicked.connect(self._pull_live_tally_table)
        top.addWidget(self.tp_pull_btn)

        self.tm_pull_ledgers_btn = QPushButton("Pull Tally Ledgers (Names Only)")
        self.tm_pull_ledgers_btn.setObjectName("successBtn")
        self.tm_pull_ledgers_btn.clicked.connect(self._pull_tally_ledger_names_only)
        top.addWidget(self.tm_pull_ledgers_btn)

        map_btn = QPushButton("↻ Map Batch (>90% Fuzzy)")
        map_btn.setObjectName("warningBtn")
        map_btn.clicked.connect(self._run_step2_auto_map)
        top.addWidget(map_btn)

        next_btn = QPushButton("Next: 3. Verify Batch →")
        next_btn.setObjectName("successBtn")
        next_btn.clicked.connect(lambda: self._switch_page(2))
        top.addWidget(next_btn)
        lay.addLayout(top)

        self.tp_live_banner = QLabel("Pull live Tally companies & ledgers.")
        self.tp_live_banner.setStyleSheet(
            "background-color: #1E293B; color: #E2E8F0; padding: 5px 8px; border-radius: 4px; font-weight: 600;"
        )
        lay.addWidget(self.tp_live_banner)

        self.s2_tabs = QTabWidget()

        # Sub-tab 0: Staged Batch >90% Fuzzy Tally Preview
        batch_w = QWidget()
        batch_l = QVBoxLayout(batch_w)
        bbar = QHBoxLayout()
        bbar.addWidget(QLabel("Batch Parties vs Pulled Tally Ledgers (>90% Fuzzy Lookup):"))
        bbar.addStretch(1)
        apply_fuzzy_btn = QPushButton("Use All >90% Tally Matches")
        apply_fuzzy_btn.setObjectName("warningBtn")
        apply_fuzzy_btn.clicked.connect(self._apply_batch_fuzzy_to_s2_table)
        self.s2_fill_btn = QPushButton("Apply Sel -> Remaining ↓")
        self.s2_fill_btn.setObjectName("secondaryBtn")
        self.s2_fill_btn.clicked.connect(
            lambda: self._fill_table_selection_to_remaining(self.s2_batch_table, {3, 4, 5, 6, 7, 8, 9, 10})
        )
        save_batch_rules_btn = QPushButton("Save Batch Rules && Apply")
        save_batch_rules_btn.setObjectName("successBtn")
        save_batch_rules_btn.clicked.connect(self._save_s2_batch_rules)
        bbar.addWidget(apply_fuzzy_btn)
        bbar.addWidget(self.s2_fill_btn)
        bbar.addWidget(save_batch_rules_btn)
        batch_l.addLayout(bbar)

        self.s2_batch_table = QTableWidget(0, 12)
        self.s2_batch_table.setHorizontalHeaderLabels(
            [
                "Invoice Party",
                "Matched Tally Ledger (>90%)",
                "Match %",
                "GSTIN",
                "Type",
                "Rate %",
                "Mapped Party Ledger",
                "Sales Ledger",
                "CGST Ledger",
                "SGST Ledger",
                "IGST Ledger",
                "Status",
            ]
        )
        _configure_adjustable_table(self.s2_batch_table, stretch_col=None)
        self.s2_batch_table.setItemDelegateForColumn(
            4,
            ComboBoxDelegate(
                lambda: ["INTRA", "INTER"],
                editable=False,
                on_committed=lambda r, c, v: self._maybe_auto_fill_remaining(self.s2_batch_table, r, c, v),
                parent=self.s2_batch_table,
            ),
        )
        for _c in (6, 7, 8, 9, 10):
            self.s2_batch_table.setItemDelegateForColumn(
                _c,
                ComboBoxDelegate(
                    lambda: self._tally_ledger_names_cache,
                    editable=True,
                    on_committed=lambda r, c, v: self._maybe_auto_fill_remaining(self.s2_batch_table, r, c, v),
                    parent=self.s2_batch_table,
                ),
            )
        self._attach_cell_fill_menu(self.s2_batch_table, {3, 4, 5, 6, 7, 8, 9, 10})
        batch_l.addWidget(self.s2_batch_table, 1)
        self.s2_tabs.addTab(batch_w, "Batch Mapping (>90% Fuzzy)")

        # Sub-tab 1: Saved Ledger Rules in Memory
        rules_w = QWidget()
        rules_lay = QVBoxLayout(rules_w)
        rbar = QHBoxLayout()
        rbar.setSpacing(6)
        rbar.addWidget(QLabel("All matching rules are editable and saved in app memory."), 1)
        self.rules_add_btn = QPushButton("+ Add Rule")
        self.rules_add_btn.setObjectName("secondaryBtn")
        self.rules_add_btn.clicked.connect(self._add_blank_ledger_rule)
        self.rules_use_fuzzy_btn = QPushButton("Apply >90% Tally Matches")
        self.rules_use_fuzzy_btn.setObjectName("warningBtn")
        self.rules_use_fuzzy_btn.clicked.connect(self._apply_tally_fuzzy_matches_to_rules)
        self.rules_fill_btn = QPushButton("Apply Sel -> Remaining ↓")
        self.rules_fill_btn.setObjectName("secondaryBtn")
        self.rules_fill_btn.clicked.connect(
            lambda: self._fill_table_selection_to_remaining(self.rules_table, {3, 4, 5, 6, 7, 8, 9, 10})
        )
        self.rules_save_btn = QPushButton("Save Rules && Apply")
        self.rules_save_btn.setObjectName("successBtn")
        self.rules_save_btn.clicked.connect(self._save_edited_ledger_rules)
        self.rules_del_btn = QPushButton("Delete")
        self.rules_del_btn.setObjectName("dangerBtn")
        self.rules_del_btn.clicked.connect(self._delete_selected_ledger_rule)
        rbar.addWidget(self.rules_add_btn)
        rbar.addWidget(self.rules_use_fuzzy_btn)
        rbar.addWidget(self.rules_fill_btn)
        rbar.addWidget(self.rules_save_btn)
        rbar.addWidget(self.rules_del_btn)
        rules_lay.addLayout(rbar)

        self.rules_table = QTableWidget(0, 12)
        self.rules_table.setHorizontalHeaderLabels(
            [
                "Invoice Ledger / Party",
                "Similar Tally Ledger (>90%)",
                "Match %",
                "GSTIN",
                "Type",
                "Rate %",
                "Mapped Party Ledger",
                "Sales Ledger",
                "CGST Ledger",
                "SGST Ledger",
                "IGST Ledger",
                "Source / Hits",
            ]
        )
        _configure_adjustable_table(self.rules_table, stretch_col=None)
        self.rules_table.setItemDelegateForColumn(
            4,
            ComboBoxDelegate(
                lambda: ["INTRA", "INTER"],
                editable=False,
                on_committed=lambda r, c, v: self._maybe_auto_fill_remaining(self.rules_table, r, c, v),
                parent=self.rules_table,
            ),
        )
        for _ldg_col in (6, 7, 8, 9, 10):
            self.rules_table.setItemDelegateForColumn(
                _ldg_col,
                ComboBoxDelegate(
                    lambda: self._tally_ledger_names_cache,
                    editable=True,
                    on_committed=lambda r, c, v: self._maybe_auto_fill_remaining(self.rules_table, r, c, v),
                    parent=self.rules_table,
                ),
            )
        self._attach_cell_fill_menu(self.rules_table, {3, 4, 5, 6, 7, 8, 9, 10})
        rules_lay.addWidget(self.rules_table, 1)
        self.s2_tabs.addTab(rules_w, "Saved Rules Memory (>90%)")

        # Sub-tab 2: Tally Companies, Pulled Ledgers & Column Mapping
        tm_w = QWidget()
        tm_split = QSplitter(Qt.Orientation.Horizontal)

        left_pane = QSplitter(Qt.Orientation.Vertical)
        live_box = QGroupBox("Live Open Tally Companies (Bind One)")
        live_lay = QVBoxLayout(live_box)
        self.tp_live_table = QTableWidget(0, 4)
        self.tp_live_table.setHorizontalHeaderLabels(["Tally Company", "Status", "GSTIN", "Bound"])
        self.tp_live_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tp_live_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        _configure_adjustable_table(self.tp_live_table, stretch_col=0)
        live_lay.addWidget(self.tp_live_table)
        tp_bind_btn = QPushButton("Bind Selected Company")
        tp_bind_btn.clicked.connect(self._bind_selected_live_tally_company)
        live_lay.addWidget(tp_bind_btn)
        left_pane.addWidget(live_box)

        col_box = QGroupBox("Invoice Column -> Tally Column & Default Ledger")
        col_lay = QVBoxLayout(col_box)
        self.tm_col_table = QTableWidget(0, 4)
        self.tm_col_table.setHorizontalHeaderLabels(
            ["Tally Column", "Imported Invoice Column / Text", "Tally Ledger (Pulled)", "Notes"]
        )
        _configure_adjustable_table(self.tm_col_table, stretch_col=3)
        self._tm_source_options = [
            "(None)",
            "recipient_name",
            "recipient_gstin",
            "invoice_number",
            "invoice_date",
            "place_of_supply_name",
            "place_of_supply_code",
            "taxable_value",
            "cgst_amount",
            "sgst_amount",
            "igst_amount",
            "round_off",
            "invoice_total",
            "source_file",
            "line_items.description",
            "line_items.hsn_sac",
        ]
        self.tm_col_table.setItemDelegateForColumn(
            1,
            ComboBoxDelegate(
                lambda: self._tm_source_options,
                editable=False,
                on_committed=lambda r, c, v: self._maybe_auto_fill_remaining(self.tm_col_table, r, c, v),
                parent=self.tm_col_table,
            ),
        )
        self.tm_col_table.setItemDelegateForColumn(
            2,
            ComboBoxDelegate(
                lambda: ["(Use Smart Rule)"] + self._tally_ledger_names_cache,
                editable=True,
                on_committed=lambda r, c, v: self._maybe_auto_fill_remaining(self.tm_col_table, r, c, v),
                parent=self.tm_col_table,
            ),
        )
        self._attach_cell_fill_menu(self.tm_col_table, {1, 2, 3})
        col_lay.addWidget(self.tm_col_table, 1)
        tm_btn_row = QHBoxLayout()
        self.tm_fill_btn = QPushButton("Apply Sel -> Remaining ↓")
        self.tm_fill_btn.setObjectName("secondaryBtn")
        self.tm_fill_btn.clicked.connect(lambda: self._fill_table_selection_to_remaining(self.tm_col_table, {1, 2, 3}))
        self.tm_save_btn = QPushButton("Save Column Mapping")
        self.tm_save_btn.clicked.connect(self._save_tally_mappings)
        self.tm_apply_btn = QPushButton("Save && Apply to Batch")
        self.tm_apply_btn.setObjectName("warningBtn")
        self.tm_apply_btn.clicked.connect(self._save_and_apply_tally_mappings)
        tm_btn_row.addWidget(self.tm_fill_btn)
        tm_btn_row.addStretch(1)
        tm_btn_row.addWidget(self.tm_save_btn)
        tm_btn_row.addWidget(self.tm_apply_btn)
        col_lay.addLayout(tm_btn_row)
        left_pane.addWidget(col_box)
        tm_split.addWidget(left_pane)

        ldg_box = QGroupBox("Pulled Tally Ledger Names (Names Only, Zero Balances)")
        ldg_lay = QVBoxLayout(ldg_box)
        self.tm_status_lbl = QLabel("Pull Tally Ledger Names Only.")
        ldg_lay.addWidget(self.tm_status_lbl)
        self.tm_ledgers_table = QTableWidget(0, 3)
        self.tm_ledgers_table.setHorizontalHeaderLabels(["Ledger Name", "Parent Group", "Pulled At"])
        self.tm_ledgers_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        _configure_adjustable_table(self.tm_ledgers_table, stretch_col=0)
        ldg_lay.addWidget(self.tm_ledgers_table, 1)
        tm_split.addWidget(ldg_box)

        tm_split.setStretchFactor(0, 3)
        tm_split.setStretchFactor(1, 2)
        tm_l = QVBoxLayout(tm_w)
        tm_l.setContentsMargins(0, 0, 0, 0)
        tm_l.addWidget(tm_split)
        self.s2_tabs.addTab(tm_w, "Tally Pull & Column Defaults")

        lay.addWidget(self.s2_tabs, 1)
        self.pages.addWidget(page)

    # --- Step 3: Verify Batch BEFORE Saving to Database ---

    def _build_step3_verify_page(self) -> None:
        page = QWidget()
        page_lay = QVBoxLayout(page)
        page_lay.setContentsMargins(0, 0, 0, 0)
        splitter = QSplitter(Qt.Orientation.Vertical)

        top_widget = QWidget()
        top_lay = QVBoxLayout(top_widget)
        top_lay.setContentsMargins(0, 0, 0, 0)
        top_lay.setSpacing(4)

        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(5)
        filter_bar.addWidget(QLabel("Month:"))
        self.s3_month_combo = QComboBox()
        self.s3_month_combo.setMinimumWidth(105)
        self.s3_month_combo.currentIndexChanged.connect(self._apply_review_filters)
        filter_bar.addWidget(self.s3_month_combo)

        self.rg_search_edit = QLineEdit()
        self.rg_search_edit.setPlaceholderText("Filter search (Inv No, Party, GSTIN, Source, Ledger)...")
        self.rg_search_edit.textChanged.connect(self._on_quick_search_changed)
        filter_bar.addWidget(self.rg_search_edit, 1)

        self.rg_filter_btn = QPushButton("Filter Col ▾")
        self.rg_filter_btn.setObjectName("secondaryBtn")
        self.rg_filter_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.rg_filter_btn.clicked.connect(
            lambda: self._open_column_filter_dialog(max(1, self.rg_sort_col_combo.currentData() or 8))
        )
        self.rg_sort_col_combo = QComboBox()
        for col_idx, name in enumerate(INVOICE_GRID_HEADERS[1:], start=1):
            self.rg_sort_col_combo.addItem(f"Col: {name}", col_idx)
        self.rg_sort_col_combo.setCurrentIndex(6)
        self.rg_sort_asc_btn = QPushButton("A->Z")
        self.rg_sort_asc_btn.setObjectName("secondaryBtn")
        self.rg_sort_asc_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.rg_sort_asc_btn.clicked.connect(lambda: self._sort_review_by_toolbar(Qt.SortOrder.AscendingOrder))
        self.rg_sort_desc_btn = QPushButton("Z->A")
        self.rg_sort_desc_btn.setObjectName("secondaryBtn")
        self.rg_sort_desc_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.rg_sort_desc_btn.clicked.connect(lambda: self._sort_review_by_toolbar(Qt.SortOrder.DescendingOrder))
        self.rg_clear_filter_btn = QPushButton("Reset")
        self.rg_clear_filter_btn.setObjectName("secondaryBtn")
        self.rg_clear_filter_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.rg_clear_filter_btn.clicked.connect(self._clear_review_filters)
        self.rg_count_lbl = QLabel("0 / 0")
        self.export_excel_btn = QPushButton("Excel")
        self.export_excel_btn.setObjectName("secondaryBtn")
        self.export_excel_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.export_excel_btn.clicked.connect(self._export_review_excel)

        self.save_to_db_btn = QPushButton("4. Save to DB (Unique) →")
        self.save_to_db_btn.setObjectName("successBtn")
        self.save_to_db_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.save_to_db_btn.setToolTip("Save verified unique rows to DB")
        self.save_to_db_btn.clicked.connect(self._commit_staged_to_database)

        filter_bar.addWidget(self.rg_filter_btn)
        filter_bar.addWidget(self.rg_sort_col_combo)
        filter_bar.addWidget(self.rg_sort_asc_btn)
        filter_bar.addWidget(self.rg_sort_desc_btn)
        filter_bar.addWidget(self.rg_clear_filter_btn)
        filter_bar.addWidget(self.rg_count_lbl)
        filter_bar.addWidget(self.export_excel_btn)
        filter_bar.addWidget(self.save_to_db_btn)
        top_lay.addLayout(filter_bar)

        self.inv_table = QTableWidget(0, len(INVOICE_GRID_HEADERS))
        self.inv_table.setHorizontalHeaderLabels(INVOICE_GRID_HEADERS)
        self.inv_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.inv_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.inv_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.inv_table.setSortingEnabled(True)
        _configure_adjustable_table(self.inv_table, stretch_col=None)
        self._setup_movable_grid_columns(self.inv_table, "verify")
        hdr = self.inv_table.horizontalHeader()
        hdr.setSortIndicatorShown(True)
        hdr.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        hdr.customContextMenuRequested.connect(self._on_review_header_right_click)
        self.inv_table.itemSelectionChanged.connect(self._on_invoice_selected)
        self.inv_table.cellChanged.connect(self._on_table_cell_changed)
        self._attach_invoice_grid_fill_menu(self.inv_table, is_db=False)
        top_lay.addWidget(self.inv_table)
        splitter.addWidget(top_widget)

        # Bottom Inspector
        inspector = QGroupBox("Verify & Edit Before Save to Database")
        insp_outer = QVBoxLayout(inspector)
        insp_outer.setContentsMargins(10, 10, 10, 8)
        insp_outer.setSpacing(6)

        insp_splitter = QSplitter(Qt.Orientation.Horizontal)
        insp_splitter.setChildrenCollapsible(False)

        fields_grid = QGridLayout()
        fields_grid.setHorizontalSpacing(8)
        fields_grid.setVerticalSpacing(6)

        self.ed_inv_no = QLineEdit()
        self.ed_inv_no.setMinimumWidth(80)
        self.ed_inv_date = QLineEdit()
        self.ed_inv_date.setMinimumWidth(80)
        self.ed_rec_name = QLineEdit()
        self.ed_rec_name.setMinimumWidth(120)
        self.ed_rec_gstin = QLineEdit()
        self.ed_rec_gstin.setMinimumWidth(110)
        self.ed_pos = EditableComboBox()
        self.ed_pos.set_choices(state_code_choices())
        self.ed_pos.setMinimumWidth(110)

        def _make_spin() -> QDoubleSpinBox:
            sp = QDoubleSpinBox()
            sp.setMaximum(999_999_999.99)
            sp.setDecimals(2)
            sp.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
            sp.setMinimumWidth(75)
            return sp

        self.ed_taxable = _make_spin()
        self.ed_cgst = _make_spin()
        self.ed_sgst = _make_spin()
        self.ed_igst = _make_spin()
        self.ed_round_off = _make_spin()
        self.ed_round_off.setRange(-1000.0, 1000.0)
        self.ed_total = _make_spin()

        self.ed_party_ledger = EditableComboBox()
        self.ed_sales_ledger = EditableComboBox()
        self.ed_cgst_ledger = EditableComboBox()
        self.ed_sgst_ledger = EditableComboBox()
        self.ed_igst_ledger = EditableComboBox()

        self.ed_dup_decision = QComboBox()
        self.ed_dup_decision.setMinimumWidth(90)
        self.ed_dup_decision.addItem("Unique", "NONE")
        self.ed_dup_decision.addItem("Pending", "PENDING_REVIEW")
        self.ed_dup_decision.addItem("Consider", "CONSIDER")
        self.ed_dup_decision.addItem("Exclude", "DO_NOT_CONSIDER")

        def _lbl(txt: str) -> QLabel:
            lb = QLabel(txt)
            lb.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            lb.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return lb

        fields_grid.addWidget(_lbl("Inv No:"), 0, 0)
        fields_grid.addWidget(self.ed_inv_no, 0, 1)
        fields_grid.addWidget(_lbl("Date:"), 0, 2)
        fields_grid.addWidget(self.ed_inv_date, 0, 3)
        fields_grid.addWidget(_lbl("POS:"), 0, 4)
        fields_grid.addWidget(self.ed_pos, 0, 5)
        fields_grid.addWidget(_lbl("Dup:"), 0, 6)
        fields_grid.addWidget(self.ed_dup_decision, 0, 7)

        fields_grid.addWidget(_lbl("Party:"), 1, 0)
        fields_grid.addWidget(self.ed_rec_name, 1, 1, 1, 3)
        fields_grid.addWidget(_lbl("GSTIN:"), 1, 4)
        fields_grid.addWidget(self.ed_rec_gstin, 1, 5)
        fields_grid.addWidget(_lbl("Party Ldg:"), 1, 6)
        fields_grid.addWidget(self.ed_party_ledger, 1, 7)

        fields_grid.addWidget(_lbl("Taxable:"), 2, 0)
        fields_grid.addWidget(self.ed_taxable, 2, 1)
        fields_grid.addWidget(_lbl("CGST:"), 2, 2)
        fields_grid.addWidget(self.ed_cgst, 2, 3)
        fields_grid.addWidget(_lbl("SGST:"), 2, 4)
        fields_grid.addWidget(self.ed_sgst, 2, 5)
        fields_grid.addWidget(_lbl("IGST:"), 2, 6)
        fields_grid.addWidget(self.ed_igst, 2, 7)

        fields_grid.addWidget(_lbl("Round Off:"), 3, 0)
        fields_grid.addWidget(self.ed_round_off, 3, 1)
        fields_grid.addWidget(_lbl("Total:"), 3, 2)
        fields_grid.addWidget(self.ed_total, 3, 3)
        fields_grid.addWidget(_lbl("Sales Ldg:"), 3, 4)
        fields_grid.addWidget(self.ed_sales_ledger, 3, 5, 1, 3)

        fields_grid.addWidget(_lbl("CGST Ldg:"), 4, 0)
        fields_grid.addWidget(self.ed_cgst_ledger, 4, 1)
        fields_grid.addWidget(_lbl("SGST Ldg:"), 4, 2)
        fields_grid.addWidget(self.ed_sgst_ledger, 4, 3)
        fields_grid.addWidget(_lbl("IGST Ldg:"), 4, 4)
        fields_grid.addWidget(self.ed_igst_ledger, 4, 5, 1, 3)

        for col_idx in (1, 3, 5, 7):
            fields_grid.setColumnStretch(col_idx, 1)

        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        self.chk_approve = QCheckBox("Approve")
        self.chk_save_rule = QCheckBox("Save Rule")
        self.chk_save_rule.setChecked(True)
        self.save_reval_btn = QPushButton("Update Row")
        self.save_reval_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.save_reval_btn.clicked.connect(self._save_selected_invoice)
        self.insp_fill_btn = QPushButton("Apply ↓ ▾")
        self.insp_fill_btn.setObjectName("warningBtn")
        self.insp_fill_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.insp_fill_btn.setToolTip("Apply selection to remaining rows below")
        self.insp_fill_btn.setMenu(self._build_invoice_apply_menu(self.inv_table, False, self.insp_fill_btn, from_inspector=True))
        self.delete_inv_btn = QPushButton("Remove")
        self.delete_inv_btn.setObjectName("dangerBtn")
        self.delete_inv_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.delete_inv_btn.clicked.connect(self._delete_selected_invoice)
        self.open_parser_btn = QPushButton("👁 Preview")
        self.open_parser_btn.setObjectName("secondaryBtn")
        self.open_parser_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.open_parser_btn.clicked.connect(self._open_visual_preview_page)
        act_row.addWidget(self.chk_approve)
        act_row.addWidget(self.chk_save_rule)
        act_row.addStretch(1)
        act_row.addWidget(self.open_parser_btn)
        act_row.addWidget(self.delete_inv_btn)
        act_row.addWidget(self.insp_fill_btn)
        act_row.addWidget(self.save_reval_btn)

        insp_left = QWidget()
        insp_left.setMinimumWidth(480)
        insp_left_lay = QVBoxLayout(insp_left)
        insp_left_lay.setContentsMargins(2, 2, 4, 2)
        insp_left_lay.setSpacing(4)
        insp_left_lay.addLayout(fields_grid)
        insp_left_lay.addStretch(1)
        insp_splitter.addWidget(insp_left)

        insp_right = QWidget()
        insp_right.setMinimumWidth(260)
        insp_right_lay = QVBoxLayout(insp_right)
        insp_right_lay.setContentsMargins(4, 2, 2, 2)
        insp_right_lay.setSpacing(6)
        self.issues_box = QPlainTextEdit()
        self.issues_box.setReadOnly(True)
        self.issues_box.setMinimumHeight(48)
        self.issues_box.setMaximumHeight(68)
        self.issues_box.setPlaceholderText("Select a staged row to verify...")
        insp_right_lay.addWidget(self.issues_box)

        self.items_table = QTableWidget(0, 8)
        self.items_table.setHorizontalHeaderLabels(
            ["HSN", "Description", "UQC", "Qty", "Rate", "Taxable", "CGST", "SGST"]
        )
        _configure_adjustable_table(self.items_table, stretch_col=1)
        self.items_table.setMinimumHeight(76)
        insp_right_lay.addWidget(self.items_table, 1)
        insp_splitter.addWidget(insp_right)

        insp_splitter.setStretchFactor(0, 3)
        insp_splitter.setStretchFactor(1, 2)
        insp_splitter.setSizes([640, 380])
        insp_outer.addWidget(insp_splitter, 1)
        insp_outer.addLayout(act_row)

        splitter.addWidget(inspector)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([420, 265])
        page_lay.addWidget(splitter)
        self.pages.addWidget(page)

    # --- Step 4: Saved Database (Deduplicated SQLite Storage) ---

    def _build_step4_database_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        bar.setSpacing(5)
        bar.addWidget(QLabel("DB Month:"))
        self.s4_month_combo = QComboBox()
        self.s4_month_combo.setMinimumWidth(115)
        self.s4_month_combo.currentIndexChanged.connect(self._apply_db_filters)
        bar.addWidget(self.s4_month_combo)

        self.db_search_edit = QLineEdit()
        self.db_search_edit.setPlaceholderText("Search saved database (Inv No, Party, GSTIN, Ledger)...")
        self.db_search_edit.textChanged.connect(self._on_db_search_changed)
        bar.addWidget(self.db_search_edit, 1)

        self.db_count_lbl = QLabel("0 / 0")
        bar.addWidget(self.db_count_lbl)

        self.db_dedup_btn = QPushButton("Clean Dups")
        self.db_dedup_btn.setObjectName("warningBtn")
        self.db_dedup_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.db_dedup_btn.clicked.connect(self._clean_db_duplicates)
        bar.addWidget(self.db_dedup_btn)

        db_prev_btn = QPushButton("👁 Preview")
        db_prev_btn.setObjectName("secondaryBtn")
        db_prev_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        db_prev_btn.clicked.connect(lambda: self._open_preview_from_table(self.db_table, self._invoice_by_id, 3))
        bar.addWidget(db_prev_btn)

        self.db_fill_btn = QPushButton("Apply -> Remaining ▾")
        self.db_fill_btn.setObjectName("secondaryBtn")
        self.db_fill_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        bar.addWidget(self.db_fill_btn)

        db_del_btn = QPushButton("Delete")
        db_del_btn.setObjectName("dangerBtn")
        db_del_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        db_del_btn.clicked.connect(self._delete_selected_db_invoice)
        bar.addWidget(db_del_btn)

        db_xls_btn = QPushButton("Excel")
        db_xls_btn.setObjectName("secondaryBtn")
        db_xls_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        db_xls_btn.clicked.connect(self._export_db_excel)
        bar.addWidget(db_xls_btn)

        db_clr_btn = QPushButton("Clear DB")
        db_clr_btn.setObjectName("dangerBtn")
        db_clr_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        db_clr_btn.clicked.connect(self._clear_db_invoices)
        bar.addWidget(db_clr_btn)

        next_btn = QPushButton("Next: 5. Export →")
        next_btn.setObjectName("successBtn")
        next_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        next_btn.clicked.connect(lambda: self._switch_page(4))
        bar.addWidget(next_btn)
        lay.addLayout(bar)

        self.db_table = QTableWidget(0, len(INVOICE_GRID_HEADERS))
        self.db_table.setHorizontalHeaderLabels(INVOICE_GRID_HEADERS)
        self.db_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.db_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.db_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.db_table.setSortingEnabled(True)
        _configure_adjustable_table(self.db_table, stretch_col=None)
        self._setup_movable_grid_columns(self.db_table, "database")
        hdr = self.db_table.horizontalHeader()
        hdr.setSortIndicatorShown(True)
        hdr.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        hdr.customContextMenuRequested.connect(self._on_db_header_right_click)
        self.db_table.cellChanged.connect(self._on_db_table_cell_changed)
        self._attach_invoice_grid_fill_menu(self.db_table, is_db=True)
        self.db_fill_btn.setMenu(self._build_invoice_apply_menu(self.db_table, True, self.db_fill_btn))
        lay.addWidget(self.db_table, 1)

        self.pages.addWidget(page)

    # --- Step 5: Send to Tally or GSTR-1 ---

    def _build_step5_export_page(self) -> None:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        ctrl_box = QGroupBox("Step 5: Push Verified Records Live to TallyPrime or Export GSTR-1")
        ctrl_lay = QHBoxLayout(ctrl_box)
        ctrl_lay.setSpacing(8)

        ctrl_lay.addWidget(QLabel("Month Filter:"))
        self.s5_month_combo = QComboBox()
        self.s5_month_combo.setMinimumWidth(130)
        self.s5_month_combo.currentIndexChanged.connect(self._on_step5_month_changed)
        ctrl_lay.addWidget(self.s5_month_combo)

        ctrl_lay.addWidget(QLabel("GSTR-1 Period (MMYYYY):"))
        self.fp_edit = QLineEdit("112026")
        self.fp_edit.setMaximumWidth(90)
        ctrl_lay.addWidget(self.fp_edit)

        self.s5_summary_lbl = QLabel("Ready DB Invoices: 0")
        self.s5_summary_lbl.setStyleSheet("font-weight: 600;")
        ctrl_lay.addWidget(self.s5_summary_lbl, 1)

        btn_push = QPushButton("Push Live to Tally")
        btn_push.setObjectName("warningBtn")
        btn_push.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        btn_push.clicked.connect(self._push_to_tally)
        btn_json = QPushButton("GSTR-1 JSON")
        btn_json.setObjectName("successBtn")
        btn_json.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        btn_json.clicked.connect(self._export_gstr1_json)
        btn_xls = QPushButton("Excel Workbook")
        btn_xls.setObjectName("secondaryBtn")
        btn_xls.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        btn_xls.clicked.connect(self._export_db_excel)
        ctrl_lay.addWidget(btn_push)
        ctrl_lay.addWidget(btn_json)
        ctrl_lay.addWidget(btn_xls)
        lay.addWidget(ctrl_box)

        export_splitter = QSplitter(Qt.Orientation.Vertical)
        self.preview_box = QPlainTextEdit()
        self.preview_box.setReadOnly(True)
        self.preview_box.setFont(QFont("Consolas", 9))
        self.preview_box.setPlaceholderText("Generated GSTR-1 JSON preview will appear here...")
        export_splitter.addWidget(self.preview_box)

        log_group = QGroupBox("Export & Push Audit Log")
        log_layout = QVBoxLayout(log_group)
        self.logs_table = QTableWidget(0, 6)
        self.logs_table.setHorizontalHeaderLabels(["Time", "Type", "Count", "Status", "Target", "Summary"])
        _configure_adjustable_table(self.logs_table, stretch_col=5)
        log_layout.addWidget(self.logs_table)
        export_splitter.addWidget(log_group)

        lay.addWidget(export_splitter, 1)
        self.pages.addWidget(page)

    # --- Utility Page 5: Parser Details & Visual Preview ---

    def _build_parser_details_page(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        top_bar = QHBoxLayout()
        back_btn = QPushButton("← Back")
        back_btn.setObjectName("secondaryBtn")
        back_btn.clicked.connect(lambda: self._switch_page(self._parser_return_page))
        self.parser_header_lbl = QLabel("Select an invoice row to inspect, visually preview & edit parsed data.")
        self.parser_header_lbl.setStyleSheet("font-weight: 600;")
        self.parser_save_btn = QPushButton("Save Edits")
        self.parser_save_btn.setObjectName("successBtn")
        self.parser_save_btn.clicked.connect(self._save_parser_details_edits)
        self.parser_save_rule_btn = QPushButton("Save as Format Rule")
        self.parser_save_rule_btn.setObjectName("warningBtn")
        self.parser_save_rule_btn.clicked.connect(self._save_parser_as_format_rule)
        top_bar.addWidget(back_btn)
        top_bar.addWidget(self.parser_header_lbl, 1)
        top_bar.addWidget(self.parser_save_btn)
        top_bar.addWidget(self.parser_save_rule_btn)
        layout.addLayout(top_bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        left_box = QGroupBox("Parsed Fields (Editable)")
        left_lay = QVBoxLayout(left_box)
        self.parser_issue_banner = QLabel("Valid invoice")
        self.parser_issue_banner.setWordWrap(True)
        self.parser_issue_banner.setStyleSheet("padding: 6px 8px; border-radius: 4px; font-weight: 600;")
        left_lay.addWidget(self.parser_issue_banner)
        self.parser_fields_table = QTableWidget(0, 3)
        self.parser_fields_table.setHorizontalHeaderLabels(["Field", "Key", "Imported Value (Editable)"])
        self.parser_fields_table.setColumnHidden(1, True)
        _configure_adjustable_table(self.parser_fields_table, stretch_col=2)
        left_lay.addWidget(self.parser_fields_table, 1)
        splitter.addWidget(left_box)

        self.parser_right_tabs = QTabWidget()
        prev_tab = QWidget()
        prev_lay = QVBoxLayout(prev_tab)
        prev_lay.setContentsMargins(6, 6, 6, 6)
        prev_ctrl = QHBoxLayout()
        self.prev_zoom_out_btn = QPushButton("−")
        self.prev_zoom_out_btn.setFixedWidth(30)
        self.prev_zoom_out_btn.setObjectName("secondaryBtn")
        self.prev_zoom_out_btn.clicked.connect(lambda: self._change_preview_zoom(-0.3))
        self.prev_zoom_in_btn = QPushButton("+")
        self.prev_zoom_in_btn.setFixedWidth(30)
        self.prev_zoom_in_btn.setObjectName("secondaryBtn")
        self.prev_zoom_in_btn.clicked.connect(lambda: self._change_preview_zoom(0.3))
        self.prev_fit_btn = QPushButton("Fit")
        self.prev_fit_btn.setObjectName("secondaryBtn")
        self.prev_fit_btn.clicked.connect(lambda: self._set_preview_zoom(1.5))
        self.prev_page_prev_btn = QPushButton("◀")
        self.prev_page_prev_btn.setFixedWidth(28)
        self.prev_page_prev_btn.setObjectName("secondaryBtn")
        self.prev_page_prev_btn.clicked.connect(lambda: self._step_preview_page(-1))
        self.prev_page_next_btn = QPushButton("▶")
        self.prev_page_next_btn.setFixedWidth(28)
        self.prev_page_next_btn.setObjectName("secondaryBtn")
        self.prev_page_next_btn.clicked.connect(lambda: self._step_preview_page(1))
        self.preview_status_lbl = QLabel("Select a PDF or image row to preview.")
        prev_ctrl.addWidget(self.prev_zoom_out_btn)
        prev_ctrl.addWidget(self.prev_zoom_in_btn)
        prev_ctrl.addWidget(self.prev_fit_btn)
        prev_ctrl.addWidget(self.prev_page_prev_btn)
        prev_ctrl.addWidget(self.prev_page_next_btn)
        prev_ctrl.addWidget(self.preview_status_lbl, 1)
        prev_lay.addLayout(prev_ctrl)

        self.preview_scroll = QScrollArea()
        self.preview_scroll.setWidgetResizable(True)
        self.preview_img_lbl = QLabel("PDF / Image page preview will appear here.")
        self.preview_img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_scroll.setWidget(self.preview_img_lbl)
        prev_lay.addWidget(self.preview_scroll, 1)
        self.parser_right_tabs.addTab(prev_tab, "Visual Preview (PDF / Image)")

        raw_tab = QWidget()
        right_lay = QVBoxLayout(raw_tab)
        right_lay.setContentsMargins(6, 6, 6, 6)
        tag_bar = QHBoxLayout()
        self.tag_field_combo = QComboBox()
        for label, key in (
            ("Invoice Number", "invoice_number"),
            ("Invoice Date", "invoice_date"),
            ("Recipient Name", "recipient_name"),
            ("Recipient GSTIN", "recipient_gstin"),
            ("Place of Supply Code", "place_of_supply_code"),
            ("Supplier Name", "supplier_name"),
            ("Supplier GSTIN", "supplier_gstin"),
            ("Taxable Value", "taxable_value"),
            ("CGST Amount", "cgst_amount"),
            ("SGST Amount", "sgst_amount"),
            ("IGST Amount", "igst_amount"),
            ("Round Off", "round_off"),
            ("Invoice Total", "invoice_total"),
            ("Line 1 Description", "line_description"),
            ("Line 1 HSN/SAC", "line_hsn"),
        ):
            self.tag_field_combo.addItem(label, key)
        self.tag_apply_btn = QPushButton("Tag -> Field")
        self.tag_apply_btn.clicked.connect(self._tag_raw_text_to_field)
        tag_bar.addWidget(self.tag_field_combo, 1)
        tag_bar.addWidget(self.tag_apply_btn)
        right_lay.addLayout(tag_bar)

        self.parser_raw_text = QPlainTextEdit()
        self.parser_raw_text.setReadOnly(True)
        self.parser_raw_text.setFont(QFont("Consolas", 9))
        self.parser_raw_text.setPlaceholderText("Raw extracted text will appear here...")
        right_lay.addWidget(self.parser_raw_text)
        self.parser_right_tabs.addTab(raw_tab, "Raw Text (Tag -> Field)")

        splitter.addWidget(self.parser_right_tabs)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)
        self.pages.addWidget(page)

    # --- Utility Page 6: Formats & Settings ---

    def _build_formats_and_settings_page(self) -> None:
        page = QWidget()
        root_lay = QVBoxLayout(page)
        root_lay.setContentsMargins(0, 0, 0, 0)
        tabs = QTabWidget()

        # Tab 0: Invoice Formats
        fmt_page = QWidget()
        split = QSplitter(Qt.Orientation.Horizontal)

        left_box = QGroupBox("Saved Formats")
        left_lay = QVBoxLayout(left_box)
        self.formats_list = QListWidget()
        self.formats_list.currentRowChanged.connect(self._on_format_selected)
        left_lay.addWidget(self.formats_list)
        fmt_btns = QHBoxLayout()
        new_fmt_btn = QPushButton("+ New")
        new_fmt_btn.clicked.connect(self._new_company_format)
        del_fmt_btn = QPushButton("Delete")
        del_fmt_btn.setObjectName("dangerBtn")
        del_fmt_btn.clicked.connect(self._delete_company_format)
        fmt_btns.addWidget(new_fmt_btn)
        fmt_btns.addWidget(del_fmt_btn)
        left_lay.addLayout(fmt_btns)
        split.addWidget(left_box)

        right_box = QGroupBox("Format Rules (>90% Auto-Classification)")
        right_lay = QVBoxLayout(right_box)
        action_row = QHBoxLayout()
        self.save_fmt_btn = QPushButton("Save Format")
        self.save_fmt_btn.clicked.connect(self._save_company_format)
        self.save_apply_fmt_btn = QPushButton("Save && Map Batch")
        self.save_apply_fmt_btn.setObjectName("successBtn")
        self.save_apply_fmt_btn.clicked.connect(self._save_and_apply_format)
        self.test_fmt_btn = QPushButton("Test PDF")
        self.test_fmt_btn.setObjectName("secondaryBtn")
        self.test_fmt_btn.clicked.connect(self._test_company_format_pdf)
        self.fmt_general_chk = QCheckBox("Save for ALL Companies")
        action_row.addWidget(self.save_fmt_btn)
        action_row.addWidget(self.save_apply_fmt_btn)
        action_row.addWidget(self.test_fmt_btn)
        action_row.addWidget(self.fmt_general_chk)
        action_row.addStretch(1)
        right_lay.addLayout(action_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        form_host = QWidget()
        form = QFormLayout(form_host)
        form.setSpacing(6)
        self.fmt_name_edit = QLineEdit()
        self.fmt_desc_edit = QLineEdit()
        self.fmt_mode_combo = QComboBox()
        self.fmt_mode_combo.addItems(["AUTO", "OFFLINE_HEURISTIC", "GEMINI", "OLLAMA"])
        self.fmt_default_chk = QCheckBox("Default Format")
        self.fmt_split_pages_chk = QCheckBox("Split Pages (1 invoice/page)")
        self.fmt_force_defaults_chk = QCheckBox("Override extracted HSN/UQC/Rate on Map")
        self.fmt_inv_no_rx = QLineEdit()
        self.fmt_inv_date_rx = QLineEdit()
        self.fmt_rec_name_rx = QLineEdit()
        self.fmt_rec_gstin_rx = QLineEdit()
        self.fmt_pos_rx = QLineEdit()
        self.fmt_taxable_rx = QLineEdit()
        self.fmt_cgst_rx = QLineEdit()
        self.fmt_sgst_rx = QLineEdit()
        self.fmt_igst_rx = QLineEdit()
        self.fmt_total_rx = QLineEdit()
        self.fmt_line_rx = QLineEdit()
        self.fmt_default_hsn = QLineEdit()
        self.fmt_default_uqc = QLineEdit()
        self.fmt_default_rate = QLineEdit()
        self.fmt_llm_hint = QPlainTextEdit()
        self.fmt_llm_hint.setMaximumHeight(60)
        for lbl, w in (
            ("Name:", self.fmt_name_edit),
            ("Note:", self.fmt_desc_edit),
            ("Engine:", self.fmt_mode_combo),
            ("", self.fmt_default_chk),
            ("", self.fmt_split_pages_chk),
            ("", self.fmt_force_defaults_chk),
            ("Inv No Regex:", self.fmt_inv_no_rx),
            ("Date Regex:", self.fmt_inv_date_rx),
            ("Party Regex:", self.fmt_rec_name_rx),
            ("GSTIN Regex:", self.fmt_rec_gstin_rx),
            ("POS Regex:", self.fmt_pos_rx),
            ("Taxable Regex:", self.fmt_taxable_rx),
            ("CGST Regex:", self.fmt_cgst_rx),
            ("SGST Regex:", self.fmt_sgst_rx),
            ("IGST Regex:", self.fmt_igst_rx),
            ("Total Regex:", self.fmt_total_rx),
            ("Line Regex:", self.fmt_line_rx),
            ("Default HSN:", self.fmt_default_hsn),
            ("Default UQC:", self.fmt_default_uqc),
            ("Default Rate %:", self.fmt_default_rate),
            ("LLM Hint:", self.fmt_llm_hint),
        ):
            form.addRow(lbl, w)
        scroll.setWidget(form_host)
        right_lay.addWidget(scroll, 2)

        self.fmt_test_preview = QPlainTextEdit()
        self.fmt_test_preview.setReadOnly(True)
        self.fmt_test_preview.setMaximumHeight(120)
        self.fmt_test_preview.setFont(QFont("Consolas", 9))
        right_lay.addWidget(self.fmt_test_preview, 1)
        split.addWidget(right_box)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 3)
        fmt_l = QVBoxLayout(fmt_page)
        fmt_l.setContentsMargins(0, 0, 0, 0)
        fmt_l.addWidget(split)
        tabs.addTab(fmt_page, "Invoice Formats")

        # Tab 1: Engine & App Settings
        set_page = QWidget()
        set_lay = QVBoxLayout(set_page)

        brand_box = QGroupBox("Software Name & White-Label Branding")
        bform = QFormLayout(brand_box)
        cur_brand = self.service.get_software_branding()
        self.brand_name_edit = QLineEdit(cur_brand["name"])
        self.brand_name_edit.setPlaceholderText("Enter your firm or software name")
        self.brand_tagline_edit = QLineEdit(cur_brand["tagline"])
        self.brand_tagline_edit.setPlaceholderText("Subtitle shown on Login screen")
        b_btn_row = QHBoxLayout()
        save_brand_btn = QPushButton("Save && Apply Software Name")
        save_brand_btn.setObjectName("successBtn")
        save_brand_btn.clicked.connect(self._save_software_branding)
        reset_brand_btn = QPushButton("Reset Default")
        reset_brand_btn.setObjectName("secondaryBtn")
        reset_brand_btn.clicked.connect(self._reset_software_branding)
        b_btn_row.addWidget(save_brand_btn)
        b_btn_row.addWidget(reset_brand_btn)
        b_btn_row.addStretch(1)
        bform.addRow("Software Name:", self.brand_name_edit)
        bform.addRow("Subtitle / Tagline:", self.brand_tagline_edit)
        bform.addRow("", b_btn_row)
        set_lay.addWidget(brand_box)

        ext_box = QGroupBox("Extraction Engine, Return Period & Samples")
        sform = QFormLayout(ext_box)
        self.format_combo = QComboBox()
        self.format_combo.setMinimumWidth(340)
        self.backend_combo = QComboBox()
        self.backend_combo.addItems(["COMPANY_FORMAT", "AUTO", "OFFLINE_HEURISTIC", "GEMINI", "OLLAMA"])
        self.ollama_model_edit = QLineEdit(DEFAULT_OLLAMA_MODEL)
        self.gemini_key_edit = QLineEdit(os.environ.get("GEMINI_API_KEY", ""))
        self.gemini_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        theme_switch_btn = QPushButton("Toggle Light / Dark Theme")
        theme_switch_btn.setObjectName("secondaryBtn")
        theme_switch_btn.clicked.connect(self._toggle_theme)
        self.load_samples_btn = QPushButton("Collect Built-In Sample PDFs into Step 1")
        self.load_samples_btn.setObjectName("successBtn")
        self.load_samples_btn.clicked.connect(self._load_sample_dataset)
        sform.addRow("Default Format:", self.format_combo)
        sform.addRow("Extraction Engine:", self.backend_combo)
        sform.addRow("Ollama Model:", self.ollama_model_edit)
        sform.addRow("Gemini API Key (opt.):", self.gemini_key_edit)
        sform.addRow("Theme:", theme_switch_btn)
        sform.addRow("Sample Data:", self.load_samples_btn)
        set_lay.addWidget(ext_box)
        set_lay.addStretch(1)
        tabs.addTab(set_page, "Engine & Settings")

        # Tab 2: License & Account
        auth_page = QWidget()
        auth_lay = QVBoxLayout(auth_page)
        lic_box = QGroupBox("Software License Key")
        lic_form = QFormLayout(lic_box)
        self.settings_lic_status_lbl = QLabel("")
        self.settings_lic_status_lbl.setWordWrap(True)
        self.settings_lic_status_lbl.setStyleSheet("font-weight: 600;")
        self.settings_lic_key_edit = QLineEdit()
        self.settings_lic_key_edit.setPlaceholderText("GSTR-XXXXXX-XXXXXX-XXXXXX-XXXXXX")
        self.settings_lic_key_edit.setFont(QFont("Consolas", 10))
        self.settings_lic_firm_edit = QLineEdit()
        self.settings_lic_firm_edit.setPlaceholderText("Firm / Client Name (optional)")
        act_lic_btn = QPushButton("Activate / Update License Key")
        act_lic_btn.setObjectName("successBtn")
        act_lic_btn.clicked.connect(self._activate_license_from_settings)
        lic_form.addRow("Active Status:", self.settings_lic_status_lbl)
        lic_form.addRow("Insert New Key:", self.settings_lic_key_edit)
        lic_form.addRow("Licensed Firm:", self.settings_lic_firm_edit)
        lic_form.addRow("", act_lic_btn)
        auth_lay.addWidget(lic_box)

        acct_box = QGroupBox("User Account & Password")
        acct_form = QFormLayout(acct_box)
        self.settings_user_lbl = QLabel(
            f"{self.current_user.get('display_name', '')} ({self.current_user.get('username', 'admin')} • {self.current_user.get('role', 'CA_ADMIN')})"
        )
        self.settings_old_pw_edit = QLineEdit()
        self.settings_old_pw_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.settings_new_pw_edit = QLineEdit()
        self.settings_new_pw_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.settings_confirm_pw_edit = QLineEdit()
        self.settings_confirm_pw_edit.setEchoMode(QLineEdit.EchoMode.Password)
        pw_btn_row = QHBoxLayout()
        upd_pw_btn = QPushButton("Change Password")
        upd_pw_btn.clicked.connect(self._change_password_from_settings)
        switch_btn = QPushButton("Sign Out / Switch User")
        switch_btn.setObjectName("warningBtn")
        switch_btn.clicked.connect(self._switch_user_session)
        pw_btn_row.addWidget(upd_pw_btn)
        pw_btn_row.addWidget(switch_btn)
        pw_btn_row.addStretch(1)
        acct_form.addRow("Signed-In User:", self.settings_user_lbl)
        acct_form.addRow("Current Password:", self.settings_old_pw_edit)
        acct_form.addRow("New Password:", self.settings_new_pw_edit)
        acct_form.addRow("Confirm Password:", self.settings_confirm_pw_edit)
        acct_form.addRow("", pw_btn_row)
        auth_lay.addWidget(acct_box)
        auth_lay.addStretch(1)
        tabs.addTab(auth_page, "License & Account")
        self._refresh_settings_license_info()

        root_lay.addWidget(tabs)
        self.pages.addWidget(page)

    # --- Shared Helpers (No Duplication) ---

    def _make_kpi_card(self, title: str, value: str, light_color: str, dark_color: str) -> QFrame:
        card = QFrame()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(6, 3, 6, 3)
        lay.setSpacing(1)
        t_lbl = QLabel(title)
        v_lbl = QLabel(value)
        card.title_label = t_lbl  # type: ignore[attr-defined]
        card.value_label = v_lbl  # type: ignore[attr-defined]
        lay.addWidget(t_lbl)
        lay.addWidget(v_lbl)
        self.kpi_cards.append((card, t_lbl, v_lbl, light_color, dark_color))
        return card

    def _row_colors(self, inv: InvoiceRecord) -> tuple[QColor, QColor, QColor]:
        if self.dark_mode:
            if inv.duplicate_decision == "DO_NOT_CONSIDER":
                return QColor("#1F2937"), QColor("#9CA3AF"), QColor("#9CA3AF")
            if inv.is_duplicate and inv.duplicate_decision == "PENDING_REVIEW":
                return QColor("#2E1065"), QColor("#DDD6FE"), QColor("#C4B5FD")
            if inv.validation_status == "ERROR":
                return QColor("#450A0A"), QColor("#FCA5A5"), QColor("#F87171")
            if inv.validation_status == "WARNING":
                return QColor("#451A03"), QColor("#FDE68A"), QColor("#FBBF24")
            return QColor("#0F172A"), QColor("#F8FAFC"), QColor("#34D399")
        if inv.duplicate_decision == "DO_NOT_CONSIDER":
            return QColor("#E2E8F0"), QColor("#475569"), QColor("#475569")
        if inv.is_duplicate and inv.duplicate_decision == "PENDING_REVIEW":
            return QColor("#EDE9FE"), QColor("#5B21B6"), QColor("#6D28D9")
        if inv.validation_status == "ERROR":
            return QColor("#FEE2E2"), QColor("#0F172A"), QColor("#B91C1C")
        if inv.validation_status == "WARNING":
            return QColor("#FEF3C7"), QColor("#0F172A"), QColor("#B45309")
        return QColor("#FFFFFF"), QColor("#0F172A"), QColor("#047857")

    @staticmethod
    def _dup_label(inv: InvoiceRecord) -> str:
        if not inv.is_duplicate and inv.duplicate_decision == "NONE":
            return "Unique"
        return {
            "PENDING_REVIEW": "Dup: Pending",
            "CONSIDER": "Dup: Include",
            "DO_NOT_CONSIDER": "Dup: Exclude",
        }.get(inv.duplicate_decision, "Duplicate")

    @staticmethod
    def _refresh_month_combo(combo: QComboBox, invoices: list[InvoiceRecord]) -> None:
        cur_val = str(combo.currentData() or "")
        months = sorted({k for k in (extract_invoice_month_key(i.invoice_date) for i in invoices) if k})
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("All Months", "")
        for mk in months:
            combo.addItem(f"{format_month_label(mk)} ({mk})", mk)
        idx = combo.findData(cur_val)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)

    def _populate_invoice_grid(
        self,
        table: QTableWidget,
        invoices: list[InvoiceRecord],
        checkable: bool = True,
    ) -> dict[int, InvoiceRecord]:
        id_map = {inv.id: inv for inv in invoices if inv.id is not None}
        was_sorting = table.isSortingEnabled()
        table.setUpdatesEnabled(False)
        table.setSortingEnabled(False)
        table.blockSignals(True)
        try:
            table.setRowCount(len(invoices))
            for row_idx, inv in enumerate(invoices):
                row_bg, text_fg, status_fg = self._row_colors(inv)
                chk_item = SortableTableItem("", 1 if inv.approved_for_export else 0)
                flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                if checkable:
                    flags |= Qt.ItemFlag.ItemIsUserCheckable
                    chk_item.setCheckState(Qt.CheckState.Checked if inv.approved_for_export else Qt.CheckState.Unchecked)
                chk_item.setFlags(flags)
                chk_item.setData(Qt.ItemDataRole.UserRole, inv.id)
                chk_item.setData(Qt.ItemDataRole.UserRole + 1, extract_invoice_month_key(inv.invoice_date))
                chk_item.setBackground(row_bg)
                table.setItem(row_idx, 0, chk_item)

                try:
                    date_sort_key = datetime.strptime(inv.invoice_date.strip(), "%d-%m-%Y").strftime("%Y-%m-%d")
                except ValueError:
                    date_sort_key = inv.invoice_date or ""

                cells = [
                    (inv.validation_status, inv.validation_status),
                    (self._dup_label(inv), self._dup_label(inv)),
                    (inv.gstr1_table, inv.gstr1_table),
                    (inv.source_file, inv.source_file.lower()),
                    (inv.format_name or "-", (inv.format_name or "-").lower()),
                    (inv.invoice_number, inv.invoice_number.lower()),
                    (inv.invoice_date, date_sort_key),
                    (inv.recipient_name, inv.recipient_name.lower()),
                    (inv.recipient_gstin or "Unregistered", (inv.recipient_gstin or "Unregistered").lower()),
                    (format_state_code_name(inv.place_of_supply_code), inv.place_of_supply_code),
                    (inv.supply_type, inv.supply_type),
                    (f"{inv.taxable_value:,.2f}", float(inv.taxable_value)),
                    (f"{inv.cgst_amount:,.2f}", float(inv.cgst_amount)),
                    (f"{inv.sgst_amount:,.2f}", float(inv.sgst_amount)),
                    (f"{inv.igst_amount:,.2f}", float(inv.igst_amount)),
                    (f"{inv.invoice_total:,.2f}", float(inv.invoice_total)),
                    (inv.sales_ledger, (inv.sales_ledger or "").lower()),
                    (self._error_summary_for_invoice(inv), self._error_summary_for_invoice(inv).lower()),
                ]
                for col_offset, (text, sort_val) in enumerate(cells, start=1):
                    item = SortableTableItem(str(text), sort_val)
                    item.setBackground(row_bg)
                    item.setForeground(status_fg if col_offset in (1, 2, 18) else text_fg)
                    if col_offset in (1, 2):
                        f = item.font()
                        f.setBold(True)
                        item.setFont(f)
                    if col_offset in (12, 13, 14, 15, 16):
                        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    table.setItem(row_idx, col_offset, item)
            table.resizeColumnsToContents()
            table.setColumnWidth(0, 34)
        finally:
            table.blockSignals(False)
            table.setSortingEnabled(True if was_sorting or table.rowCount() >= 0 else False)
            table.setUpdatesEnabled(True)
        return id_map

    # --- Shared Apply-Selection-to-Remaining Controls Across All Sections ---

    def _attach_cell_fill_menu(self, table: QTableWidget, allowed_cols: set[int]) -> None:
        table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        table.customContextMenuRequested.connect(
            lambda pos: self._show_cell_fill_context_menu(table, allowed_cols, pos)
        )

    def _show_cell_fill_context_menu(self, table: QTableWidget, allowed_cols: set[int], pos) -> None:
        idx = table.indexAt(pos)
        if not idx.isValid():
            return
        row, col = idx.row(), idx.column()
        if col not in allowed_cols:
            return
        it = table.item(row, col)
        val = it.text().strip() if it else ""
        menu = QMenu(table)
        act_below = menu.addAction(f"Apply '{val}' to Remaining Rows Below ↓")
        act_all = menu.addAction(f"Apply '{val}' to ALL Visible Rows")
        chosen = menu.exec(table.viewport().mapToGlobal(pos))
        if chosen == act_below:
            self._fill_table_selection_to_remaining(table, allowed_cols, all_rows=False, row=row, col=col)
        elif chosen == act_all:
            self._fill_table_selection_to_remaining(table, allowed_cols, all_rows=True, row=row, col=col)

    def _maybe_auto_fill_remaining(self, table: QTableWidget, row: int, col: int, val: str) -> None:
        if hasattr(self, "auto_apply_remaining_chk") and self.auto_apply_remaining_chk.isChecked():
            self._fill_table_selection_to_remaining(
                table, allowed_cols={col}, all_rows=False, row=row, col=col, silent=True, override_val=val
            )

    def _fill_table_selection_to_remaining(
        self,
        table: QTableWidget,
        allowed_cols: set[int] | None = None,
        all_rows: bool = False,
        row: int | None = None,
        col: int | None = None,
        silent: bool = False,
        override_val: str | None = None,
    ) -> int:
        r = table.currentRow() if row is None else row
        c = table.currentColumn() if col is None else col
        if r < 0 or c < 0 or table.rowCount() == 0:
            if not silent:
                QMessageBox.information(self, "Select Cell", "Click the cell whose selection you want to apply.")
            return 0
        if allowed_cols is not None and c not in allowed_cols:
            if not silent:
                QMessageBox.information(self, "Read-Only Column", "Select an editable column cell first.")
            return 0
        src_it = table.item(r, c)
        val = override_val if override_val is not None else (src_it.text() if src_it is not None else "")
        start_r = 0 if all_rows else (r + 1)
        updated = 0
        table.setUpdatesEnabled(False)
        table.blockSignals(True)
        try:
            for target_r in range(start_r, table.rowCount()):
                if table.isRowHidden(target_r) or target_r == r:
                    continue
                tgt_it = table.item(target_r, c)
                if tgt_it is None:
                    tgt_it = QTableWidgetItem(val)
                    table.setItem(target_r, c, tgt_it)
                else:
                    tgt_it.setText(val)
                updated += 1
        finally:
            table.blockSignals(False)
            table.setUpdatesEnabled(True)
        if not silent:
            QMessageBox.information(
                self,
                "Applied to Remaining Rows",
                f"Applied '{val or '(blank)'}' across {updated} remaining row(s).",
            )
        return updated

    @staticmethod
    def _error_summary_for_invoice(inv: InvoiceRecord) -> str:
        if inv.validation_errors:
            msgs = [f"[{e.get('severity', 'ERR')}] {e.get('message', '')}" for e in inv.validation_errors[:2]]
            more = f" (+{len(inv.validation_errors) - 2})" if len(inv.validation_errors) > 2 else ""
            return "; ".join(msgs) + more
        if (inv.extraction_method or "").endswith("_FAILED"):
            return "Extraction failed"
        if inv.extraction_method == "IMAGE_PREVIEW_NEEDED" and inv.invoice_total <= 0:
            return "Scanned/non-text PDF; edit via Preview"
        if inv.is_duplicate and inv.duplicate_reason:
            return inv.duplicate_reason
        return ""

    def _grid_layout_path(self) -> Path:
        return Path(self.service.db.db_path).resolve().parent / "grid_columns.json"

    def _load_saved_grid_layouts(self) -> dict[str, list[int]]:
        p = self._grid_layout_path()
        if not p.exists():
            return {}
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _apply_column_visual_order(self, table: QTableWidget, order: list[int]) -> None:
        hdr = table.horizontalHeader()
        n = hdr.count()
        valid = [c for c in order if isinstance(c, int) and 0 <= c < n]
        for c in range(n):
            if c not in valid:
                valid.append(c)
        hdr.blockSignals(True)
        try:
            for target_vis, logical_col in enumerate(valid):
                cur_vis = hdr.visualIndex(logical_col)
                if cur_vis >= 0 and cur_vis != target_vis:
                    hdr.moveSection(cur_vis, target_vis)
        finally:
            hdr.blockSignals(False)

    def _setup_movable_grid_columns(self, table: QTableWidget, grid_key: str) -> None:
        hdr = table.horizontalHeader()
        hdr.setSectionsMovable(True)
        hdr.setFirstSectionMovable(False)
        table.setProperty("grid_key", grid_key)
        saved = self._load_saved_grid_layouts().get(grid_key)
        if isinstance(saved, list) and len(saved) == len(INVOICE_GRID_HEADERS):
            order = saved
        elif isinstance(saved, list) and len(saved) == len(INVOICE_GRID_HEADERS) - 1:
            # Migrate prior 18-col saved layout to include Error/Note right after Status (1)
            order = list(saved)
            pos = (order.index(1) + 1) if 1 in order else 2
            order.insert(pos, len(INVOICE_GRID_HEADERS) - 1)
        else:
            order = DEFAULT_INVOICE_VISUAL_ORDER
        self._apply_column_visual_order(table, order)
        hdr.sectionMoved.connect(lambda *_args, t=table, k=grid_key: self._save_grid_column_order(t, k))

    def _save_grid_column_order(self, table: QTableWidget, grid_key: str) -> None:
        hdr = table.horizontalHeader()
        order = [hdr.logicalIndex(v) for v in range(hdr.count())]
        data = self._load_saved_grid_layouts()
        data[grid_key] = order
        p = self._grid_layout_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _reset_grid_column_order(self, table: QTableWidget, grid_key: str) -> None:
        self._apply_column_visual_order(table, DEFAULT_INVOICE_VISUAL_ORDER)
        data = self._load_saved_grid_layouts()
        data[grid_key] = list(DEFAULT_INVOICE_VISUAL_ORDER)
        p = self._grid_layout_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _attach_invoice_grid_fill_menu(self, table: QTableWidget, is_db: bool = False) -> None:
        table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        table.customContextMenuRequested.connect(
            lambda pos: self._show_invoice_grid_context_menu(table, is_db, pos)
        )

    def _show_invoice_grid_context_menu(self, table: QTableWidget, is_db: bool, pos) -> None:
        idx = table.indexAt(pos)
        if not idx.isValid():
            return
        table.selectRow(idx.row())
        menu = self._build_invoice_apply_menu(table, is_db, table, from_inspector=False)
        menu.exec(table.viewport().mapToGlobal(pos))

    def _build_invoice_apply_menu(
        self, table: QTableWidget, is_db: bool, parent_w: QWidget, from_inspector: bool = False
    ) -> QMenu:
        menu = QMenu(parent_w)
        specs = [
            ("Apply Sales & Tax Ledgers -> Remaining ↓", "SALES_TAX_LEDGERS", True),
            ("Apply Party Ledger -> Remaining ↓", "PARTY_LEDGER", True),
            ("Apply POS Code -> Remaining ↓", "POS", True),
            ("Apply Duplicate Decision -> Remaining ↓", "DUP_DECISION", True),
            ("Apply Approval Status (OK) -> Remaining ↓", "APPROVE", True),
            ("Apply ALL Ledgers/POS/Dup/OK -> Remaining ↓", "ALL", True),
            ("Apply Sales & Tax Ledgers -> ALL Visible Rows", "SALES_TAX_LEDGERS", False),
        ]
        for label, mode, below_only in specs:
            act = menu.addAction(label)
            act.triggered.connect(
                lambda _chk, m=mode, b=below_only: self._apply_invoice_selection_to_remaining(
                    table=table,
                    is_db=is_db,
                    mode=m,
                    from_inspector=from_inspector,
                    only_below=b,
                )
            )
        if not from_inspector:
            grid_key = str(table.property("grid_key") or "verify")
            menu.addSeparator()
            act_reset = menu.addAction("Reset Columns (Source & Format to End)")
            act_reset.triggered.connect(lambda _chk, t=table, k=grid_key: self._reset_grid_column_order(t, k))
        return menu

    def _apply_invoice_selection_to_remaining(
        self,
        table: QTableWidget,
        is_db: bool,
        mode: str,
        from_inspector: bool = False,
        only_below: bool = True,
    ) -> int:
        id_map = self._invoice_by_id if is_db else self._staged_by_id
        sel_rows = table.selectionModel().selectedRows() if table.selectionModel() else []
        anchor_row = sel_rows[0].row() if sel_rows else -1
        ref_inv = self._get_invoice_at_table_row(anchor_row, id_map, table) if anchor_row >= 0 else self.selected_invoice
        if ref_inv is None:
            QMessageBox.information(self, "Select Row", "Select a source row first.")
            return 0

        if from_inspector:
            src_party_ldg = self.ed_party_ledger.text().strip()
            src_sales_ldg = self.ed_sales_ledger.text().strip()
            src_cgst_ldg = self.ed_cgst_ledger.text().strip() or None
            src_sgst_ldg = self.ed_sgst_ledger.text().strip() or None
            src_igst_ldg = self.ed_igst_ledger.text().strip() or None
            src_pos = extract_state_code(self.ed_pos.text())
            src_dup = str(self.ed_dup_decision.currentData())
            src_ok = self.chk_approve.isChecked()
        else:
            src_party_ldg = ref_inv.party_ledger
            src_sales_ldg = ref_inv.sales_ledger
            src_cgst_ldg = ref_inv.cgst_ledger
            src_sgst_ldg = ref_inv.sgst_ledger
            src_igst_ldg = ref_inv.igst_ledger
            src_pos = ref_inv.place_of_supply_code
            src_dup = ref_inv.duplicate_decision
            src_ok = ref_inv.approved_for_export

        start_r = (anchor_row + 1) if (only_below and anchor_row >= 0) else 0
        client = self.service.get_client(self.current_client_id)
        changed: list[InvoiceRecord] = []
        for r_idx in range(start_r, table.rowCount()):
            if table.isRowHidden(r_idx):
                continue
            tgt = self._get_invoice_at_table_row(r_idx, id_map, table)
            if tgt is None or (not only_below and tgt is ref_inv and from_inspector is False):
                continue
            if mode in ("SALES_TAX_LEDGERS", "ALL"):
                tgt.sales_ledger = src_sales_ldg
                tgt.cgst_ledger = src_cgst_ldg
                tgt.sgst_ledger = src_sgst_ldg
                tgt.igst_ledger = src_igst_ldg
            if mode in ("PARTY_LEDGER", "ALL"):
                tgt.party_ledger = src_party_ldg
            if mode in ("POS", "ALL"):
                tgt.place_of_supply_code = src_pos
            if mode in ("DUP_DECISION", "ALL"):
                tgt.duplicate_decision = src_dup
                if src_dup in ("DO_NOT_CONSIDER", "PENDING_REVIEW"):
                    tgt.approved_for_export = False
            if mode in ("APPROVE", "ALL"):
                if src_ok and tgt.validation_status != "ERROR" and tgt.duplicate_decision not in ("PENDING_REVIEW", "DO_NOT_CONSIDER"):
                    tgt.approved_for_export = True
                elif not src_ok:
                    tgt.approved_for_export = False
            validate_invoice(tgt, client_state_code=client["state_code"])
            if tgt.validation_status == "ERROR" or tgt.duplicate_decision in ("PENDING_REVIEW", "DO_NOT_CONSIDER"):
                tgt.approved_for_export = False
            changed.append(tgt)

        if not changed:
            QMessageBox.information(self, "No Remaining Rows", "No remaining visible rows below selection.")
            return 0

        if is_db:
            with self.service.db.transaction():
                for tgt in changed:
                    self.service.invoices.save_invoice(self.current_client_id, tgt.to_dict())
        self._refresh_all()
        if anchor_row >= 0 and anchor_row < table.rowCount():
            table.selectRow(anchor_row)
        QMessageBox.information(
            self,
            "Applied to Remaining Rows",
            f"Updated {len(changed)} remaining row(s).",
        )
        return len(changed)

    def _apply_grid_filters(
        self,
        table: QTableWidget,
        col_filters: dict[int, set[str]],
        search_text: str,
        month_key: str,
        count_lbl: QLabel,
    ) -> None:
        total_rows = table.rowCount()
        visible = 0
        needle = search_text.strip().lower()
        table.setUpdatesEnabled(False)
        try:
            for r in range(total_rows):
                show = True
                if month_key:
                    chk = table.item(r, 0)
                    row_mk = str(chk.data(Qt.ItemDataRole.UserRole + 1) or "") if chk else ""
                    if row_mk != month_key:
                        show = False
                if show and col_filters:
                    for col, allowed in col_filters.items():
                        it = table.item(r, col)
                        val = it.text() if it is not None else ""
                        if val not in allowed:
                            show = False
                            break
                if show and needle:
                    row_blob = " ".join(
                        (table.item(r, c).text() if table.item(r, c) else "")
                        for c in range(1, table.columnCount())
                    ).lower()
                    if needle not in row_blob:
                        show = False
                table.setRowHidden(r, not show)
                if show:
                    visible += 1

            for col in range(1, len(INVOICE_GRID_HEADERS)):
                base = INVOICE_GRID_HEADERS[col]
                lbl = f"{base} ▾" if col in col_filters else base
                hdr_it = table.horizontalHeaderItem(col)
                if hdr_it is not None:
                    hdr_it.setText(lbl)
        finally:
            table.setUpdatesEnabled(True)
        count_lbl.setText(f"{visible} / {total_rows}")

    def _update_kpi_for_current_stage(self) -> None:
        cur = self.pages.currentIndex() if hasattr(self, "pages") else 0
        is_db_view = cur in (3, 4)
        source_list = self.invoices_cache if is_db_view else self.staged_invoices
        self.kpi_total.title_label.setText("DB Rows" if is_db_view else "Staging Rows")  # type: ignore[attr-defined]

        valid_cnt = warn_cnt = err_cnt = dup_cnt = approved_cnt = 0
        b2b = b2cl = b2cs = 0
        ready_taxable = ready_tax = 0.0
        for inv in source_list:
            if inv.is_duplicate or inv.duplicate_decision in ("PENDING_REVIEW", "CONSIDER", "DO_NOT_CONSIDER"):
                dup_cnt += 1
            is_excluded = inv.duplicate_decision in ("PENDING_REVIEW", "DO_NOT_CONSIDER")
            if inv.approved_for_export and inv.validation_status != "ERROR" and not is_excluded:
                approved_cnt += 1
            if not is_excluded and inv.validation_status != "ERROR":
                ready_taxable += inv.taxable_value
                ready_tax += inv.cgst_amount + inv.sgst_amount + inv.igst_amount + inv.cess_amount
                if inv.gstr1_table == "4A_B2B":
                    b2b += 1
                elif inv.gstr1_table == "5_B2CL":
                    b2cl += 1
                elif inv.gstr1_table == "7_B2CS":
                    b2cs += 1
            if inv.validation_status == "ERROR":
                err_cnt += 1
            elif inv.validation_status == "WARNING":
                warn_cnt += 1
            else:
                valid_cnt += 1

        self.kpi_total.value_label.setText(str(len(source_list)))
        self.kpi_valid.value_label.setText(f"{approved_cnt} / {valid_cnt + warn_cnt}")
        self.kpi_dups.value_label.setText(str(dup_cnt))
        self.kpi_warn.value_label.setText(str(warn_cnt))
        self.kpi_err.value_label.setText(str(err_cnt))
        self.kpi_taxable.value_label.setText(f"₹{ready_taxable:,.2f}")
        self.kpi_tax.value_label.setText(f"₹{ready_tax:,.2f}")
        self.kpi_buckets.value_label.setText(f"{b2b} / {b2cl} / {b2cs}")

    # --- Client & Global Refresh ---

    def _load_clients(self) -> None:
        self.client_combo.blockSignals(True)
        self.client_combo.clear()
        clients = self.service.get_clients()
        selected_idx = 0
        for idx, c in enumerate(clients):
            self.client_combo.addItem(
                f"{c['legal_name']} ({c['gstin']} • {format_state_code_name(c['state_code'])})",
                c["id"],
            )
            if c["id"] == self.current_client_id:
                selected_idx = idx
        self.client_combo.setCurrentIndex(selected_idx)
        self.client_combo.blockSignals(False)

    def _on_client_changed(self, idx: int) -> None:
        if idx < 0:
            return
        self.current_client_id = int(self.client_combo.currentData())
        self.staged_invoices = []
        self._staged_by_id = {}
        self.selected_invoice = None
        self.selected_format_id = None
        self._refresh_all()

    def _edit_current_client(self) -> None:
        client = self.service.get_client(self.current_client_id)
        dlg = ClientDialog(self.service, self, client)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            if not vals["gstin"] or not vals["legal_name"]:
                QMessageBox.warning(self, "Invalid Input", "GSTIN and Legal Name are required.")
                return
            self.current_client_id = self.service.save_client(**vals)
            self._load_clients()
            self._refresh_all()

    def _add_new_client(self) -> None:
        dlg = ClientDialog(self.service, self, None)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            vals = dlg.get_values()
            if not vals["gstin"] or not vals["legal_name"]:
                QMessageBox.warning(self, "Invalid Input", "GSTIN and Legal Name are required.")
                return
            self.current_client_id = self.service.save_client(**vals)
            self._load_clients()
            self._refresh_all()

    def _refresh_all(self) -> None:
        self._refresh_format_combo_only()
        self.invoices_cache = self.service.get_invoices(self.current_client_id)
        self._invoice_by_id = {inv.id: inv for inv in self.invoices_cache if inv.id is not None}
        client = self.service.get_client(self.current_client_id)
        self.tp_url_edit.setText(client.get("tally_url") or "http://localhost:9000")
        self.tp_bound_company_edit.setText(client.get("tally_company_name") or "")
        self._tally_ledger_names_cache = [
            l["ledger_name"] for l in self.service.get_tally_ledgers(self.current_client_id)
        ]
        self._populate_inspector_ledger_combos()

        self._dirty_pages = {0, 1, 2, 3, 4, 6}
        self._parser_details_dirty = True
        cur_idx = self.pages.currentIndex() if hasattr(self, "pages") else 0
        self._refresh_page_if_dirty(cur_idx)
        self._update_kpi_for_current_stage()

    def _refresh_format_combo_only(self) -> None:
        self.formats_cache = self.service.get_company_formats(self.current_client_id)
        cur_id = self.format_combo.currentData()
        self.format_combo.blockSignals(True)
        self.format_combo.clear()
        for fmt in self.formats_cache:
            label = f"{fmt['format_name']} {'[Default]' if fmt['is_default'] else ''}".strip()
            self.format_combo.addItem(label, fmt["id"])
        if cur_id is not None:
            idx = self.format_combo.findData(cur_id)
            if idx >= 0:
                self.format_combo.setCurrentIndex(idx)
        self.format_combo.blockSignals(False)

    # --- Step 1 Handlers ---

    @staticmethod
    def _parse_collect_month_filter(raw: str) -> str:
        s = (raw or "").strip()
        if not s or s.lower() in ("all", "all months"):
            return ""
        m = re.match(r"^(\d{2})[-/](\d{4})$", s)
        if m:
            return f"{m.group(2)}-{m.group(1)}"
        m2 = re.match(r"^(\d{4})[-/](\d{2})$", s)
        if m2:
            return f"{m2.group(1)}-{m2.group(2)}"
        return ""

    def _populate_inspector_ledger_combos(self) -> None:
        choices = ["", *self._tally_ledger_names_cache]
        for cb in (
            self.ed_party_ledger,
            self.ed_sales_ledger,
            self.ed_cgst_ledger,
            self.ed_sgst_ledger,
            self.ed_igst_ledger,
        ):
            cb.set_choices(choices)

    def _refresh_step1_collect(self) -> None:
        self._refresh_month_combo(self.s1_month_combo, self.staged_invoices)
        self._staged_by_id = self._populate_invoice_grid(self.collect_table, self.staged_invoices, checkable=False)
        self._apply_step1_filters()

    def _apply_step1_filters(self) -> None:
        mk = str(self.s1_month_combo.currentData() or "")
        self._apply_grid_filters(self.collect_table, {}, self.s1_search_edit.text(), mk, self.s1_count_lbl)

    def _go_step1_to_step2(self) -> None:
        if not self.staged_invoices:
            QMessageBox.information(self, "Empty Batch", "Collect at least one PDF or sample invoice first.")
            return
        self._switch_page(1)
        # Formats were already classified during Step 1 collection; skip redundant format reclassification
        self._run_step2_auto_map(silent=True, reclassify=False)

    def _clear_staged_batch(self) -> None:
        self.staged_invoices = []
        self._staged_by_id = {}
        self.selected_invoice = None
        self.issues_box.clear()
        self.items_table.setRowCount(0)
        self._refresh_all()

    # --- Step 2 Handlers (Tally Pull, >90% Fuzzy Lookup, Saved Rules) ---

    def _refresh_step2_mapping(self) -> None:
        ledgers = self.service.get_tally_ledgers(self.current_client_id)
        ledger_names = [l["ledger_name"] for l in ledgers]
        self._tally_ledger_names_cache = ledger_names
        self._populate_inspector_ledger_combos()

        # Batch >90% preview
        batch_rows = self.service.get_staged_tally_fuzzy_preview(self.current_client_id, self.staged_invoices)
        self.s2_batch_table.setUpdatesEnabled(False)
        self.s2_batch_table.blockSignals(True)
        try:
            self.s2_batch_table.setRowCount(len(batch_rows))
            for r_idx, r in enumerate(batch_rows):
                it0 = QTableWidgetItem(str(r["invoice_ledger_name"]))
                it0.setData(Qt.ItemDataRole.UserRole, r.get("id"))
                it0.setFlags(it0.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.s2_batch_table.setItem(r_idx, 0, it0)

                sim = str(r.get("tally_similar_ledger") or "-")
                it1 = QTableWidgetItem(sim)
                it1.setFlags(it1.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if sim != "-":
                    it1.setForeground(QColor("#10B981" if self.dark_mode else "#047857"))
                self.s2_batch_table.setItem(r_idx, 1, it1)

                pct_it = QTableWidgetItem(str(r.get("tally_match_pct") or "-"))
                pct_it.setFlags(pct_it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                pct_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.s2_batch_table.setItem(r_idx, 2, pct_it)

                self.s2_batch_table.setItem(r_idx, 3, QTableWidgetItem(str(r.get("party_gstin") or "")))
                self.s2_batch_table.setItem(r_idx, 4, QTableWidgetItem(str(r.get("supply_type") or "INTRA")))
                self.s2_batch_table.setItem(r_idx, 5, QTableWidgetItem(f"{float(r.get('gst_rate') or 18.0):g}"))
                self.s2_batch_table.setItem(r_idx, 6, QTableWidgetItem(str(r.get("party_ledger") or "")))
                self.s2_batch_table.setItem(r_idx, 7, QTableWidgetItem(str(r.get("sales_ledger") or "")))
                self.s2_batch_table.setItem(r_idx, 8, QTableWidgetItem(str(r.get("cgst_ledger") or "")))
                self.s2_batch_table.setItem(r_idx, 9, QTableWidgetItem(str(r.get("sgst_ledger") or "")))
                self.s2_batch_table.setItem(r_idx, 10, QTableWidgetItem(str(r.get("igst_ledger") or "")))
                st_it = QTableWidgetItem(str(r.get("status") or ""))
                st_it.setFlags(st_it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.s2_batch_table.setItem(r_idx, 11, st_it)
            self.s2_batch_table.resizeColumnsToContents()
        finally:
            self.s2_batch_table.blockSignals(False)
            self.s2_batch_table.setUpdatesEnabled(True)

        self._refresh_rules_table()
        self._refresh_tally_column_mapping_tab(ledgers, ledger_names)

    def _refresh_tally_column_mapping_tab(self, ledgers: list[dict], ledger_names: list[str]) -> None:
        self.tm_ledgers_table.setUpdatesEnabled(False)
        try:
            self.tm_ledgers_table.setRowCount(len(ledgers))
            for r_idx, ldg in enumerate(ledgers):
                self.tm_ledgers_table.setItem(r_idx, 0, QTableWidgetItem(ldg["ledger_name"]))
                self.tm_ledgers_table.setItem(r_idx, 1, QTableWidgetItem(ldg.get("parent_group") or "-"))
                self.tm_ledgers_table.setItem(r_idx, 2, QTableWidgetItem(ldg.get("pulled_at") or "-"))
            self.tm_ledgers_table.resizeColumnsToContents()
        finally:
            self.tm_ledgers_table.setUpdatesEnabled(True)

        self.tm_status_lbl.setText(
            f"{len(ledgers)} Tally ledger name(s) cached (names only, zero balances)."
            if ledgers
            else "Pull Tally Ledger Names Only (no balances/transactions) to map columns."
        )

        mappings = self.service.get_tally_column_mappings(self.current_client_id)
        self.tm_col_table.setUpdatesEnabled(False)
        try:
            self.tm_col_table.setRowCount(len(mappings))
            for r_idx, m in enumerate(mappings):
                tf_item = QTableWidgetItem(m["tally_field"])
                tf_item.setFlags(tf_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.tm_col_table.setItem(r_idx, 0, tf_item)
                self.tm_col_table.setItem(
                    r_idx, 1, QTableWidgetItem((m.get("invoice_source_col") or "").strip() or "(None)")
                )
                self.tm_col_table.setItem(
                    r_idx, 2, QTableWidgetItem((m.get("default_tally_ledger") or "").strip() or "(Use Smart Rule)")
                )
                self.tm_col_table.setItem(r_idx, 3, QTableWidgetItem(m.get("notes") or ""))
            self.tm_col_table.resizeColumnsToContents()
            self.tm_col_table.setColumnWidth(1, 175)
            self.tm_col_table.setColumnWidth(2, 210)
        finally:
            self.tm_col_table.setUpdatesEnabled(True)

    def _run_step2_auto_map(self, silent: bool = False, reclassify: bool = True) -> None:
        if not self.staged_invoices and not self.invoices_cache:
            if not silent:
                QMessageBox.information(self, "Empty", "Collect invoices in Step 1 first.")
            return
        fmt_id = self.format_combo.currentData()
        if self.staged_invoices:
            self.staged_invoices = self.service.map_staged_invoices_with_tally(
                self.current_client_id,
                self.staged_invoices,
                gemini_api_key=self.gemini_key_edit.text(),
                reclassify_formats=reclassify,
                format_id=int(fmt_id) if fmt_id is not None else None,
            )
            self._staged_by_id = {inv.id: inv for inv in self.staged_invoices if inv.id is not None}
        else:
            self.service.apply_tally_mappings_to_working_invoices(self.current_client_id)
        self._refresh_all()
        if not silent:
            mapped_cnt = sum(1 for r in self.staged_invoices if r.party_ledger and r.sales_ledger)
            QMessageBox.information(
                self,
                "Step 2 Complete (>90% Tally Map)",
                f"Mapped {mapped_cnt}/{len(self.staged_invoices)} staged invoice(s) using saved Formats & >90% Tally fuzzy rules.",
            )

    def _apply_batch_fuzzy_to_s2_table(self) -> None:
        applied = 0
        for r_idx in range(self.s2_batch_table.rowCount()):
            sim_it = self.s2_batch_table.item(r_idx, 1)
            sim_txt = (sim_it.text() if sim_it else "").strip()
            if sim_txt and sim_txt != "-":
                p_it = self.s2_batch_table.item(r_idx, 6)
                if p_it is not None:
                    p_it.setText(sim_txt)
                    applied += 1
        QMessageBox.information(
            self,
            "Applied >90% Matches",
            f"Copied {applied} >90% Tally ledger match(es). Click 'Save Batch Rules && Apply' to apply.",
        )

    def _save_s2_batch_rules(self) -> None:
        cnt = self._persist_rules_from_table(self.s2_batch_table, is_batch_table=True)
        self._run_step2_auto_map(silent=True)
        QMessageBox.information(
            self, "Batch Rules Saved & Applied", f"Saved {cnt} rule(s) in app memory and updated staged batch."
        )

    def _persist_rules_from_table(self, table: QTableWidget, is_batch_table: bool = False) -> int:
        payload: list[dict] = []
        for r_idx in range(table.rowCount()):
            inv_it = table.item(r_idx, 0)
            rule_id = inv_it.data(Qt.ItemDataRole.UserRole) if inv_it else None
            inv_name = (inv_it.text() if inv_it else "").strip()
            gstin = (table.item(r_idx, 3).text() if table.item(r_idx, 3) else "").strip().upper()
            st = (table.item(r_idx, 4).text() if table.item(r_idx, 4) else "INTRA").strip().upper()
            if st not in ("INTRA", "INTER"):
                st = "INTRA"
            rate_raw = (table.item(r_idx, 5).text() if table.item(r_idx, 5) else "18").replace("%", "").strip()
            party_ldg = (table.item(r_idx, 6).text() if table.item(r_idx, 6) else "").strip()
            sales_ldg = (table.item(r_idx, 7).text() if table.item(r_idx, 7) else "").strip()
            if not party_ldg or not sales_ldg:
                continue
            payload.append(
                {
                    "id": rule_id,
                    "invoice_ledger_name": inv_name,
                    "party_gstin": gstin,
                    "supply_type": st,
                    "gst_rate": rate_raw or "18",
                    "party_ledger": party_ldg,
                    "sales_ledger": sales_ldg,
                    "cgst_ledger": (table.item(r_idx, 8).text() if table.item(r_idx, 8) else "").strip(),
                    "sgst_ledger": (table.item(r_idx, 9).text() if table.item(r_idx, 9) else "").strip(),
                    "igst_ledger": (table.item(r_idx, 10).text() if table.item(r_idx, 10) else "").strip(),
                }
            )
        return self.service.save_edited_ledger_rules(self.current_client_id, payload)

    def _populate_ledger_rule_row(self, row_idx: int, r: dict) -> None:
        inv_it = QTableWidgetItem(str(r.get("invoice_ledger_name") or ""))
        inv_it.setData(Qt.ItemDataRole.UserRole, r.get("id"))
        self.rules_table.setItem(row_idx, 0, inv_it)
        sim_name = str(r.get("tally_similar_ledger") or "-")
        sim_it = QTableWidgetItem(sim_name)
        sim_it.setFlags(sim_it.flags() & ~Qt.ItemFlag.ItemIsEditable)
        if sim_name != "-":
            sim_it.setForeground(QColor("#10B981" if self.dark_mode else "#047857"))
        self.rules_table.setItem(row_idx, 1, sim_it)
        pct_it = QTableWidgetItem(str(r.get("tally_match_pct") or "-"))
        pct_it.setFlags(pct_it.flags() & ~Qt.ItemFlag.ItemIsEditable)
        pct_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rules_table.setItem(row_idx, 2, pct_it)
        self.rules_table.setItem(row_idx, 3, QTableWidgetItem(str(r.get("party_gstin") or "")))
        self.rules_table.setItem(row_idx, 4, QTableWidgetItem(str(r.get("supply_type") or "INTRA")))
        self.rules_table.setItem(row_idx, 5, QTableWidgetItem(f"{float(r.get('gst_rate') or 18.0):g}"))
        self.rules_table.setItem(row_idx, 6, QTableWidgetItem(str(r.get("party_ledger") or "")))
        self.rules_table.setItem(row_idx, 7, QTableWidgetItem(str(r.get("sales_ledger") or "")))
        self.rules_table.setItem(row_idx, 8, QTableWidgetItem(str(r.get("cgst_ledger") or "")))
        self.rules_table.setItem(row_idx, 9, QTableWidgetItem(str(r.get("sgst_ledger") or "")))
        self.rules_table.setItem(row_idx, 10, QTableWidgetItem(str(r.get("igst_ledger") or "")))
        src_it = QTableWidgetItem(f"{r.get('source', 'RULE')} ({r.get('usage_count', 0)})")
        src_it.setFlags(src_it.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.rules_table.setItem(row_idx, 11, src_it)

    def _refresh_rules_table(self) -> None:
        self._tally_ledger_names_cache = [l["ledger_name"] for l in self.service.get_tally_ledgers(self.current_client_id)]
        rules = self.service.get_ledger_rules_with_tally_fuzzy(self.current_client_id)
        self.rules_table.setUpdatesEnabled(False)
        self.rules_table.blockSignals(True)
        try:
            self.rules_table.setRowCount(len(rules))
            for row_idx, r in enumerate(rules):
                self._populate_ledger_rule_row(row_idx, r)
            self.rules_table.resizeColumnsToContents()
            for c_idx in (6, 7, 8, 9, 10):
                if self.rules_table.columnWidth(c_idx) < 160:
                    self.rules_table.setColumnWidth(c_idx, 160)
        finally:
            self.rules_table.blockSignals(False)
            self.rules_table.setUpdatesEnabled(True)

    def _add_blank_ledger_rule(self) -> None:
        self._tally_ledger_names_cache = [l["ledger_name"] for l in self.service.get_tally_ledgers(self.current_client_id)]
        r_idx = self.rules_table.rowCount()
        self.rules_table.insertRow(r_idx)
        self._populate_ledger_rule_row(
            r_idx,
            {
                "id": None,
                "invoice_ledger_name": "",
                "tally_similar_ledger": "-",
                "tally_match_pct": "-",
                "party_gstin": "",
                "supply_type": "INTRA",
                "gst_rate": 18.0,
                "party_ledger": "",
                "sales_ledger": "Local GST Sales @ 18%",
                "cgst_ledger": "Output CGST @ 9%",
                "sgst_ledger": "Output SGST @ 9%",
                "igst_ledger": "",
                "source": "NEW_RULE",
                "usage_count": 0,
            },
        )
        self.rules_table.selectRow(r_idx)

    def _apply_tally_fuzzy_matches_to_rules(self) -> None:
        applied = 0
        for row_idx in range(self.rules_table.rowCount()):
            sim_it = self.rules_table.item(row_idx, 1)
            sim_txt = (sim_it.text() if sim_it else "").strip()
            if sim_txt and sim_txt != "-":
                p_it = self.rules_table.item(row_idx, 6)
                if p_it is not None:
                    p_it.setText(sim_txt)
                    applied += 1
        QMessageBox.information(
            self,
            "Applied Fuzzy Matches",
            f"Copied {applied} >90% Tally ledger match(es) into Mapped Party Ledger.\n"
            "Click 'Save Rules && Apply' to persist in app memory.",
        )

    def _save_edited_ledger_rules(self) -> None:
        cnt = self._persist_rules_from_table(self.rules_table)
        if self.staged_invoices:
            self.staged_invoices = self.service.map_staged_invoices_with_tally(
                self.current_client_id, self.staged_invoices, reclassify_formats=False
            )
        self._refresh_all()
        QMessageBox.information(
            self, "Rules Saved & Applied", f"Saved {cnt} ledger rule(s) in app memory & updated batch."
        )

    def _delete_selected_ledger_rule(self) -> None:
        rows = self.rules_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, "Select Row", "Select a rule row to delete.")
            return
        r_idx = rows[0].row()
        inv_it = self.rules_table.item(r_idx, 0)
        rule_id = inv_it.data(Qt.ItemDataRole.UserRole) if inv_it else None
        if rule_id:
            self.service.delete_ledger_rule(int(rule_id))
            self._refresh_all()
        else:
            self.rules_table.removeRow(r_idx)

    def _check_live_tally_status(self) -> None:
        self._pull_live_tally_table()
        self._switch_page(1)
        self.s2_tabs.setCurrentIndex(2)

    def _pull_live_tally_table(self) -> None:
        client = self.service.get_client(self.current_client_id)
        url = self.tp_url_edit.text().strip() or client.get("tally_url") or "http://localhost:9000"
        status = self.service.check_live_tally_companies(tally_url=url)
        bound = (client.get("tally_company_name") or "").strip()

        self.tp_live_table.setRowCount(0)
        if not status["online"]:
            self.tally_live_badge.setText("Tally: Offline")
            self.tally_live_badge.setStyleSheet(
                "background-color: #7F1D1D; color: #FECACA; border: 1px solid #EF4444; "
                "border-radius: 4px; padding: 3px 6px; font-size: 11px; font-weight: 600;"
            )
            self.tp_live_banner.setStyleSheet(
                "background-color: #FEE2E2; color: #991B1B; padding: 6px 10px; border-radius: 5px; font-weight: 600;"
            )
            self.tp_live_banner.setText(status["message"])
            return

        companies = status["company_details"]
        active = status["active_company"]
        for row_idx, c in enumerate(companies):
            self.tp_live_table.insertRow(row_idx)
            is_act = bool(c.get("is_active"))
            matches_bound = bool(bound and c["name"].lower() == bound.lower())
            vals = [c["name"], "LIVE" if is_act else "OPEN", c.get("gstin") or "-", "Bound" if matches_bound else "No"]
            for col_idx, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if is_act:
                    item.setBackground(QColor("#DCFCE7"))
                    item.setForeground(QColor("#166534"))
                self.tp_live_table.setItem(row_idx, col_idx, item)
        self.tp_live_table.resizeColumnsToContents()
        is_bound_live = bool(bound and any(c["name"].lower() == bound.lower() for c in companies))
        if is_bound_live:
            self.tally_live_badge.setText(f"Tally: {active or bound}")
            self.tally_live_badge.setStyleSheet(
                "background-color: #064E3B; color: #A7F3D0; border: 1px solid #10B981; "
                "border-radius: 4px; padding: 3px 6px; font-size: 11px; font-weight: 600;"
            )
            self.tp_live_banner.setStyleSheet(
                "background-color: #DCFCE7; color: #166534; padding: 6px 10px; border-radius: 5px; font-weight: 600;"
            )
            self.tp_live_banner.setText(f"{status['message']} | '{bound}' is LIVE.")
        else:
            self.tally_live_badge.setText(f"Tally: {active or 'Select'}")
            self.tally_live_badge.setStyleSheet(
                "background-color: #78350F; color: #FDE68A; border: 1px solid #F59E0B; "
                "border-radius: 4px; padding: 3px 6px; font-size: 11px; font-weight: 600;"
            )
            self.tp_live_banner.setStyleSheet(
                "background-color: #FEF3C7; color: #92400E; padding: 6px 10px; border-radius: 5px; font-weight: 600;"
            )
            self.tp_live_banner.setText(f"{status['message']} | Select a pulled row and click Bind Selected Company.")

    def _bind_selected_live_tally_company(self) -> None:
        rows = self.tp_live_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, "Select Row", "Pull live companies and select one row first.")
            return
        name = self.tp_live_table.item(rows[0].row(), 0).text().strip()
        url = self.tp_url_edit.text().strip() or "http://localhost:9000"
        self.service.bind_pulled_tally_company(self.current_client_id, name, tally_url=url)
        self.tp_bound_company_edit.setText(name)
        self._pull_live_tally_table()
        QMessageBox.information(self, "Bound", f"Bound '{name}'.")

    def _pull_tally_ledger_names_only(self) -> None:
        res = self.service.pull_tally_ledger_names_only(self.current_client_id)
        if res["online"] and self.staged_invoices:
            self._run_step2_auto_map(silent=True)
        self._refresh_all()
        if res["online"]:
            QMessageBox.information(
                self,
                "Tally Ledgers Pulled & Auto-Mapped",
                f"{res['message']}\nAutomatically mapped Tally column defaults and staged batch (>90% fuzzy).",
            )
        else:
            QMessageBox.warning(self, "Tally Offline", res["message"])

    def _collect_tally_mappings(self) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        for r_idx in range(self.tm_col_table.rowCount()):
            t_field = self.tm_col_table.item(r_idx, 0).text().strip()
            src_val = (self.tm_col_table.item(r_idx, 1).text() if self.tm_col_table.item(r_idx, 1) else "").strip()
            if src_val == "(None)":
                src_val = ""
            ldg_val = (self.tm_col_table.item(r_idx, 2).text() if self.tm_col_table.item(r_idx, 2) else "").strip()
            if ldg_val == "(Use Smart Rule)":
                ldg_val = ""
            notes = self.tm_col_table.item(r_idx, 3).text().strip() if self.tm_col_table.item(r_idx, 3) else ""
            out.append(
                {
                    "tally_field": t_field,
                    "invoice_source_col": src_val,
                    "default_tally_ledger": ldg_val,
                    "notes": notes,
                }
            )
        return out

    def _save_tally_mappings(self) -> None:
        self.service.save_tally_column_mappings(self.current_client_id, self._collect_tally_mappings())
        self._refresh_all()
        QMessageBox.information(self, "Saved", "Tally column mappings saved.")

    def _save_and_apply_tally_mappings(self) -> None:
        self.service.save_tally_column_mappings(self.current_client_id, self._collect_tally_mappings())
        if self.staged_invoices:
            self._run_step2_auto_map(silent=True)
            cnt = len(self.staged_invoices)
        else:
            cnt = self.service.apply_tally_mappings_to_working_invoices(self.current_client_id)
        self._refresh_all()
        QMessageBox.information(self, "Applied", f"Saved & applied Tally mappings to {cnt} invoice(s).")

    # --- Step 3 Handlers (Verify Batch Before Save) ---

    def _refresh_step3_verify(self) -> None:
        self._refresh_month_combo(self.s3_month_combo, self.staged_invoices)
        self._staged_by_id = self._populate_invoice_grid(self.inv_table, self.staged_invoices, checkable=True)
        self._apply_review_filters()

    def _get_invoice_at_table_row(
        self, row: int, id_map: dict[int, InvoiceRecord] | None = None, table: QTableWidget | None = None
    ) -> InvoiceRecord | None:
        tbl = table or self.inv_table
        lookup = id_map if id_map is not None else self._staged_by_id
        if row < 0 or row >= tbl.rowCount():
            return None
        chk = tbl.item(row, 0)
        inv_id = chk.data(Qt.ItemDataRole.UserRole) if chk is not None else None
        if inv_id is not None and inv_id in lookup:
            return lookup[inv_id]
        return None

    def _on_quick_search_changed(self, text: str) -> None:
        self.quick_search_text = text.strip().lower()
        self._apply_review_filters()

    def _apply_review_filters(self) -> None:
        mk = str(self.s3_month_combo.currentData() or "")
        self._apply_grid_filters(self.inv_table, self.column_filters, self.quick_search_text, mk, self.rg_count_lbl)

    def _on_review_header_right_click(self, pos) -> None:
        col = self.inv_table.horizontalHeader().logicalIndexAt(pos)
        if 1 <= col < len(INVOICE_GRID_HEADERS):
            self._open_column_filter_dialog(col)

    def _open_column_filter_dialog(self, col: int, db_mode: bool = False) -> None:
        table = self.db_table if db_mode else self.inv_table
        filters = self.db_column_filters if db_mode else self.column_filters
        if col <= 0 or col >= table.columnCount():
            return
        counts: dict[str, int] = {}
        for r in range(table.rowCount()):
            it = table.item(r, col)
            txt = it.text() if it is not None else ""
            counts[txt] = counts.get(txt, 0) + 1
        dlg = ExcelColumnFilterDialog(INVOICE_GRID_HEADERS[col], counts, filters.get(col), self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            if dlg.sort_order is not None:
                table.sortItems(col, dlg.sort_order)
                table.horizontalHeader().setSortIndicator(col, dlg.sort_order)
                return
            if dlg.clear_column:
                filters.pop(col, None)
            else:
                sel = dlg.selected_values()
                if len(sel) == len(counts):
                    filters.pop(col, None)
                else:
                    filters[col] = sel
            self._apply_db_filters() if db_mode else self._apply_review_filters()

    def _sort_review_by_toolbar(self, order: Qt.SortOrder) -> None:
        col = int(self.rg_sort_col_combo.currentData())
        self.inv_table.sortItems(col, order)
        self.inv_table.horizontalHeader().setSortIndicator(col, order)

    def _clear_review_filters(self) -> None:
        self.column_filters.clear()
        self.quick_search_text = ""
        self.rg_search_edit.blockSignals(True)
        self.rg_search_edit.clear()
        self.rg_search_edit.blockSignals(False)
        self.s3_month_combo.setCurrentIndex(0)
        self._apply_review_filters()

    def _propagate_approval_to_remaining(
        self,
        table: QTableWidget,
        id_map: dict[int, InvoiceRecord],
        start_row: int,
        want_approved: bool,
        is_db: bool,
    ) -> None:
        table.blockSignals(True)
        try:
            changed_db: list[int] = []
            for r_idx in range(start_row + 1, table.rowCount()):
                if table.isRowHidden(r_idx):
                    continue
                tgt = self._get_invoice_at_table_row(r_idx, id_map, table)
                chk_it = table.item(r_idx, 0)
                if tgt is None or chk_it is None:
                    continue
                if want_approved and (
                    tgt.validation_status == "ERROR"
                    or tgt.duplicate_decision in ("PENDING_REVIEW", "DO_NOT_CONSIDER")
                ):
                    continue
                tgt.approved_for_export = want_approved
                chk_it.setCheckState(Qt.CheckState.Checked if want_approved else Qt.CheckState.Unchecked)
                if isinstance(chk_it, SortableTableItem):
                    chk_it.setData(SortableTableItem.SORT_ROLE, 1 if want_approved else 0)
                if is_db and tgt.id is not None and tgt.id > 0:
                    changed_db.append(int(tgt.id))
            if is_db and changed_db:
                with self.service.db.transaction():
                    for iid in changed_db:
                        self.service.set_invoice_approved(iid, want_approved)
        finally:
            table.blockSignals(False)

    def _on_table_cell_changed(self, row: int, col: int) -> None:
        if col != 0:
            return
        inv = self._get_invoice_at_table_row(row, self._staged_by_id, self.inv_table)
        item = self.inv_table.item(row, 0)
        if inv is None or item is None:
            return
        want_approved = item.checkState() == Qt.CheckState.Checked
        if want_approved and inv.validation_status == "ERROR":
            QMessageBox.warning(self, "Blocked", "Fix GST errors and click Update Row first.")
            self.inv_table.blockSignals(True)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.inv_table.blockSignals(False)
            return
        if want_approved and inv.duplicate_decision in ("PENDING_REVIEW", "DO_NOT_CONSIDER"):
            QMessageBox.warning(self, "Duplicate", "Set Duplicate decision to Consider first.")
            self.inv_table.blockSignals(True)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.inv_table.blockSignals(False)
            return
        inv.approved_for_export = want_approved
        if isinstance(item, SortableTableItem):
            item.setData(SortableTableItem.SORT_ROLE, 1 if want_approved else 0)
        if self.selected_invoice is inv:
            self.chk_approve.setChecked(want_approved)
        if hasattr(self, "auto_apply_remaining_chk") and self.auto_apply_remaining_chk.isChecked():
            self._propagate_approval_to_remaining(
                self.inv_table, self._staged_by_id, row, want_approved, is_db=False
            )
        self._update_kpi_for_current_stage()

    def _on_invoice_selected(self) -> None:
        rows = self.inv_table.selectionModel().selectedRows()
        if not rows:
            return
        inv = self._get_invoice_at_table_row(rows[0].row(), self._staged_by_id, self.inv_table)
        if inv is None:
            return
        self.selected_invoice = inv
        self._populate_inspector_from_invoice(inv)
        self._parser_details_dirty = True

    def _populate_inspector_from_invoice(self, inv: InvoiceRecord) -> None:
        diag_lines: list[str] = []
        if inv.is_duplicate or inv.duplicate_decision != "NONE":
            diag_lines.append(f"[DUPLICATE - {inv.duplicate_decision}] {inv.duplicate_reason}")
        if inv.validation_errors:
            diag_lines.extend(f"[{e['severity']}] {e['code']}: {e['message']}" for e in inv.validation_errors)
        if not diag_lines:
            diag_lines.append(
                f"[VALID] POS {inv.place_of_supply_code} ({inv.place_of_supply_name}) | "
                f"{inv.extraction_method} ({inv.extraction_confidence:.0%})"
            )
        self.issues_box.setPlainText("\n".join(diag_lines))

        self.ed_inv_no.setText(inv.invoice_number)
        self.ed_inv_date.setText(inv.invoice_date)
        self.ed_rec_name.setText(inv.recipient_name)
        self.ed_rec_gstin.setText(inv.recipient_gstin or "")
        self.ed_pos.setText(format_state_code_name(inv.place_of_supply_code))
        self.ed_taxable.setValue(inv.taxable_value)
        self.ed_cgst.setValue(inv.cgst_amount)
        self.ed_sgst.setValue(inv.sgst_amount)
        self.ed_igst.setValue(inv.igst_amount)
        self.ed_round_off.setValue(inv.round_off)
        self.ed_total.setValue(inv.invoice_total)
        dec_idx = self.ed_dup_decision.findData(inv.duplicate_decision)
        self.ed_dup_decision.setCurrentIndex(dec_idx if dec_idx >= 0 else 0)
        self.ed_party_ledger.setText(inv.party_ledger)
        self.ed_sales_ledger.setText(inv.sales_ledger)
        self.ed_cgst_ledger.setText(inv.cgst_ledger or "")
        self.ed_sgst_ledger.setText(inv.sgst_ledger or "")
        self.ed_igst_ledger.setText(inv.igst_ledger or "")
        self.chk_approve.setChecked(inv.approved_for_export)

        self.items_table.setUpdatesEnabled(False)
        try:
            self.items_table.setRowCount(len(inv.line_items))
            for idx, it in enumerate(inv.line_items):
                vals = [
                    it.hsn_sac,
                    it.description,
                    it.uqc,
                    f"{it.quantity:g}",
                    f"{it.gst_rate:g}%",
                    f"{it.taxable_value:,.2f}",
                    f"{it.cgst_amount:,.2f}",
                    f"{it.sgst_amount:,.2f}",
                ]
                for c_idx, val in enumerate(vals):
                    self.items_table.setItem(idx, c_idx, QTableWidgetItem(val))
            self.items_table.resizeColumnsToContents()
        finally:
            self.items_table.setUpdatesEnabled(True)

    def _save_selected_invoice(self) -> None:
        if not self.selected_invoice:
            return
        inv = self.selected_invoice
        inv.invoice_number = self.ed_inv_no.text().strip()
        inv.invoice_date = self.ed_inv_date.text().strip()
        inv.recipient_name = self.ed_rec_name.text().strip()
        inv.recipient_gstin = self.ed_rec_gstin.text().strip().upper() or None
        inv.place_of_supply_code = extract_state_code(self.ed_pos.text())
        inv.taxable_value = self.ed_taxable.value()
        inv.cgst_amount = self.ed_cgst.value()
        inv.sgst_amount = self.ed_sgst.value()
        inv.igst_amount = self.ed_igst.value()
        inv.round_off = self.ed_round_off.value()
        inv.invoice_total = self.ed_total.value()
        inv.duplicate_decision = str(self.ed_dup_decision.currentData())
        inv.party_ledger = self.ed_party_ledger.text().strip()
        inv.sales_ledger = self.ed_sales_ledger.text().strip()
        inv.cgst_ledger = self.ed_cgst_ledger.text().strip() or None
        inv.sgst_ledger = self.ed_sgst_ledger.text().strip() or None
        inv.igst_ledger = self.ed_igst_ledger.text().strip() or None
        inv.approved_for_export = self.chk_approve.isChecked()
        inv.extraction_method = "MANUAL_EDITED"
        if len(inv.line_items) <= 1:
            from logic.models import InvoiceLineItem

            li0 = inv.line_items[0] if inv.line_items else InvoiceLineItem()
            li0.taxable_value = inv.taxable_value
            li0.cgst_amount = inv.cgst_amount
            li0.sgst_amount = inv.sgst_amount
            li0.igst_amount = inv.igst_amount
            inv.line_items = [li0]

        if inv.id is not None and inv.id > 0:
            updated = self.service.update_and_revalidate(
                self.current_client_id, inv, save_ledger_rule=self.chk_save_rule.isChecked()
            )
            self._refresh_all()
            self.selected_invoice = self._invoice_by_id.get(updated.id, updated)
        else:
            updated = self.service.revalidate_staged_invoice(
                self.current_client_id,
                inv,
                self.staged_invoices,
                save_ledger_rule=self.chk_save_rule.isChecked(),
            )
            self.selected_invoice = updated
            self._refresh_step3_verify()
            self._update_kpi_for_current_stage()
            for r_idx in range(self.inv_table.rowCount()):
                row_inv = self._get_invoice_at_table_row(r_idx, self._staged_by_id, self.inv_table)
                if row_inv is updated:
                    self.inv_table.selectRow(r_idx)
                    break

    def _delete_selected_invoice(self) -> None:
        if not self.selected_invoice:
            return
        inv = self.selected_invoice
        if inv.id is not None and inv.id > 0:
            self.service.delete_invoice(inv.id)
        else:
            self.staged_invoices = [r for r in self.staged_invoices if r is not inv and r.id != inv.id]
        self.selected_invoice = None
        self.issues_box.clear()
        self.items_table.setRowCount(0)
        self._refresh_all()

    def _review_duplicates_dialog(self) -> None:
        if self.pages.currentIndex() in (3, 4):
            self.service.scan_existing_duplicates(self.current_client_id)
            dups = [i for i in self.service.get_invoices(self.current_client_id) if i.is_duplicate or i.duplicate_decision != "NONE"]
            is_db = True
        else:
            self.service.scan_staged_duplicates(self.current_client_id, self.staged_invoices)
            dups = [i for i in self.staged_invoices if i.is_duplicate or i.duplicate_decision != "NONE"]
            is_db = False
        if not dups:
            QMessageBox.information(self, "Duplicates", "No duplicates found.")
            return
        dlg = DuplicateReviewDialog(dups, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            dec_map = dict(dlg.get_decisions())
            if is_db:
                for inv_id, decision in dec_map.items():
                    self.service.set_duplicate_decision(self.current_client_id, inv_id, decision)
            else:
                for inv in self.staged_invoices:
                    if inv.id in dec_map:
                        decision = dec_map[inv.id]
                        inv.duplicate_decision = decision
                        if decision == "DO_NOT_CONSIDER":
                            inv.approved_for_export = False
                        elif decision == "CONSIDER":
                            inv.approved_for_export = inv.validation_status != "ERROR"
            self._refresh_all()

    def _approve_all_non_error(self) -> None:
        changed = 0
        if self.pages.currentIndex() in (3, 4):
            for inv in self.invoices_cache:
                if (
                    inv.validation_status != "ERROR"
                    and inv.duplicate_decision not in ("PENDING_REVIEW", "DO_NOT_CONSIDER")
                    and not inv.approved_for_export
                ):
                    inv.approved_for_export = True
                    if inv.id is not None:
                        self.service.set_invoice_approved(inv.id, True)
                    changed += 1
        else:
            for inv in self.staged_invoices:
                if (
                    inv.validation_status != "ERROR"
                    and inv.duplicate_decision not in ("PENDING_REVIEW", "DO_NOT_CONSIDER")
                    and not inv.approved_for_export
                ):
                    inv.approved_for_export = True
                    changed += 1
        self._refresh_all()
        QMessageBox.information(self, "Approved", f"Approved {changed} invoice(s).")

    # --- Step 4 Handlers (Save Verified Staged Batch to Database Without Duplicates) ---

    def _commit_staged_to_database(self) -> None:
        if not self.staged_invoices:
            QMessageBox.information(self, "No Staging Data", "Collect & verify invoices in Steps 1–3 first.")
            return
        dups_pending = [r for r in self.staged_invoices if r.duplicate_decision == "PENDING_REVIEW"]
        if dups_pending:
            self._open_duplicate_review_staged(dups_pending)

        res = self.service.commit_staged_to_database(self.current_client_id, self.staged_invoices)
        self.staged_invoices = []
        self._staged_by_id = {}
        self.selected_invoice = None
        self._refresh_all()
        self._switch_page(3)
        QMessageBox.information(
            self,
            "Step 4 Complete: Saved to Database",
            f"Saved: {res['saved']} invoice(s) into Database.\n"
            f"Skipped duplicates: {res['skipped_duplicates']} | Excluded: {res['excluded']}.",
        )

    def _open_duplicate_review_staged(self, dups: list[InvoiceRecord]) -> None:
        dlg = DuplicateReviewDialog(dups, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            dec_map = dict(dlg.get_decisions())
            for inv in self.staged_invoices:
                if inv.id in dec_map:
                    inv.duplicate_decision = dec_map[inv.id]
                    if inv.duplicate_decision == "DO_NOT_CONSIDER":
                        inv.approved_for_export = False

    def _refresh_step4_database(self) -> None:
        self._refresh_month_combo(self.s4_month_combo, self.invoices_cache)
        self._invoice_by_id = self._populate_invoice_grid(self.db_table, self.invoices_cache, checkable=True)
        self._apply_db_filters()

    def _on_db_search_changed(self, text: str) -> None:
        self.db_search_text = text.strip().lower()
        self._apply_db_filters()

    def _apply_db_filters(self) -> None:
        mk = str(self.s4_month_combo.currentData() or "")
        self._apply_grid_filters(self.db_table, self.db_column_filters, self.db_search_text, mk, self.db_count_lbl)

    def _on_db_header_right_click(self, pos) -> None:
        col = self.db_table.horizontalHeader().logicalIndexAt(pos)
        if 1 <= col < len(INVOICE_GRID_HEADERS):
            self._open_column_filter_dialog(col, db_mode=True)

    def _on_db_table_cell_changed(self, row: int, col: int) -> None:
        if col != 0:
            return
        inv = self._get_invoice_at_table_row(row, self._invoice_by_id, self.db_table)
        item = self.db_table.item(row, 0)
        if inv is None or item is None:
            return
        want_approved = item.checkState() == Qt.CheckState.Checked
        if want_approved and inv.validation_status == "ERROR":
            QMessageBox.warning(self, "Blocked", "Cannot approve an invoice with GST errors.")
            self.db_table.blockSignals(True)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.db_table.blockSignals(False)
            return
        inv.approved_for_export = want_approved
        if isinstance(item, SortableTableItem):
            item.setData(SortableTableItem.SORT_ROLE, 1 if want_approved else 0)
        if inv.id is not None:
            self.service.set_invoice_approved(inv.id, want_approved)
        if hasattr(self, "auto_apply_remaining_chk") and self.auto_apply_remaining_chk.isChecked():
            self._propagate_approval_to_remaining(
                self.db_table, self._invoice_by_id, row, want_approved, is_db=True
            )
        self._update_kpi_for_current_stage()

    def _clean_db_duplicates(self) -> None:
        removed = self.service.deduplicate_database_invoices(self.current_client_id)
        self._refresh_all()
        QMessageBox.information(self, "Database Deduplicated", f"Removed {removed} duplicate row(s) from database.")

    def _delete_selected_db_invoice(self) -> None:
        rows = self.db_table.selectionModel().selectedRows()
        if not rows:
            return
        inv = self._get_invoice_at_table_row(rows[0].row(), self._invoice_by_id, self.db_table)
        if inv and inv.id is not None:
            self.service.delete_invoice(inv.id)
            self._refresh_all()

    def _clear_db_invoices(self) -> None:
        self.service.clear_client_invoices(self.current_client_id)
        self._refresh_all()

    # --- Step 5 Handlers (Export to Tally / GSTR-1) ---

    def _refresh_step5_export(self) -> None:
        self._refresh_month_combo(self.s5_month_combo, self.invoices_cache)
        self._update_step5_summary()
        self._refresh_logs_table()

    def _on_step5_month_changed(self) -> None:
        mk = str(self.s5_month_combo.currentData() or "")
        if mk:
            fp = month_key_to_gstr1_fp(mk)
            if fp:
                self.fp_edit.setText(fp)
        self._update_step5_summary()

    def _update_step5_summary(self) -> None:
        mk = str(self.s5_month_combo.currentData() or "")
        exportable = self.service.get_exportable_invoices(self.current_client_id, month_key=mk)
        taxable = sum(i.taxable_value for i in exportable)
        tax = sum(i.cgst_amount + i.sgst_amount + i.igst_amount + i.cess_amount for i in exportable)
        scope = format_month_label(mk) if mk else "All Saved Months"
        self.s5_summary_lbl.setText(
            f"{scope}: {len(exportable)} approved DB invoice(s) | Taxable ₹{taxable:,.2f} | Tax ₹{tax:,.2f}"
        )

    def _refresh_logs_table(self) -> None:
        logs = self.service.get_export_logs(self.current_client_id)
        self.logs_table.setUpdatesEnabled(False)
        try:
            self.logs_table.setRowCount(len(logs))
            for row_idx, lg in enumerate(logs):
                vals = [
                    lg["created_at"],
                    lg["export_type"],
                    str(lg["invoice_count"]),
                    lg["status"],
                    lg["target_path_or_url"],
                    lg["response_summary"].replace("\n", " ")[:120],
                ]
                for col_idx, v in enumerate(vals):
                    self.logs_table.setItem(row_idx, col_idx, QTableWidgetItem(v))
            self.logs_table.resizeColumnsToContents()
        finally:
            self.logs_table.setUpdatesEnabled(True)

    # --- Parser Details & Visual Preview (Page 5) ---

    def _open_preview_from_table(
        self, table: QTableWidget, id_map: dict[int, InvoiceRecord], return_page: int
    ) -> None:
        rows = table.selectionModel().selectedRows()
        if not rows:
            if table.rowCount() == 0:
                QMessageBox.information(self, "Empty", "No invoice row selected.")
                return
            table.selectRow(0)
            row_idx = 0
        else:
            row_idx = rows[0].row()
        inv = self._get_invoice_at_table_row(row_idx, id_map, table)
        if inv is None:
            return
        self.selected_invoice = inv
        self._parser_return_page = return_page
        self._parser_details_dirty = True
        self._switch_page(5)
        self.parser_right_tabs.setCurrentIndex(0)

    def _open_visual_preview_page(self) -> None:
        self._parser_return_page = 2
        self._parser_details_dirty = True
        self._switch_page(5)
        self.parser_right_tabs.setCurrentIndex(0)

    def _populate_parser_details(self, inv: InvoiceRecord) -> None:
        self.parser_header_lbl.setText(
            f"Source: {inv.source_file} | Page: {inv.page_number or '-'} | "
            f"Format: {inv.format_name or 'Default'} | Engine: {inv.extraction_method} "
            f"({inv.extraction_confidence:.0%})"
        )
        err_text = self._error_summary_for_invoice(inv)
        if inv.validation_status == "ERROR" or (inv.extraction_method or "").endswith("_FAILED"):
            self.parser_issue_banner.setText(f"Processing Error: {err_text or 'Invalid GST fields'}")
            self.parser_issue_banner.setStyleSheet(
                "background-color: #991B1B; color: #FFFFFF; padding: 6px 8px; border-radius: 4px; font-weight: 600;"
            )
        elif inv.validation_status == "WARNING" or err_text:
            self.parser_issue_banner.setText(f"Notice: {err_text}")
            self.parser_issue_banner.setStyleSheet(
                "background-color: #92400E; color: #FFFFFF; padding: 6px 8px; border-radius: 4px; font-weight: 600;"
            )
        else:
            self.parser_issue_banner.setText(f"Processed Cleanly ({inv.validation_status} | {inv.gstr1_table})")
            self.parser_issue_banner.setStyleSheet(
                "background-color: #065F46; color: #FFFFFF; padding: 6px 8px; border-radius: 4px; font-weight: 600;"
            )

        li0 = inv.line_items[0] if inv.line_items else None
        hsn_val = li0.hsn_sac if li0 else ""
        desc_val = li0.description if li0 else ""
        uqc_val = li0.uqc if li0 else "NOS"
        qty_val = f"{li0.quantity:g}" if li0 else "1"
        rate_val = f"{li0.gst_rate:g}" if li0 else "18"

        rows = [
            ("Source File", "source_file", inv.source_file, False),
            ("Page Number", "page_number", str(inv.page_number or 1), False),
            ("Format Used", "format_name", inv.format_name or "Default", False),
            ("Error / Note", "error_note", err_text or "OK", False),
            ("Supplier Name", "supplier_name", inv.supplier_name, True),
            ("Supplier GSTIN", "supplier_gstin", inv.supplier_gstin or "", True),
            ("Recipient Name", "recipient_name", inv.recipient_name, True),
            ("Recipient GSTIN", "recipient_gstin", inv.recipient_gstin or "", True),
            ("Invoice Number", "invoice_number", inv.invoice_number, True),
            ("Invoice Date", "invoice_date", inv.invoice_date, True),
            ("Place of Supply (Code - State)", "place_of_supply_code", format_state_code_name(inv.place_of_supply_code), True),
            ("Reverse Charge (Yes/No)", "reverse_charge", "Yes" if inv.reverse_charge else "No", True),
            ("HSN / SAC", "line_hsn", hsn_val, True),
            ("Item Description", "line_description", desc_val, True),
            ("UQC", "line_uqc", uqc_val, True),
            ("Quantity", "line_qty", qty_val, True),
            ("GST Rate (%)", "line_rate", rate_val, True),
            ("Taxable Value", "taxable_value", f"{inv.taxable_value:.2f}", True),
            ("CGST Amount", "cgst_amount", f"{inv.cgst_amount:.2f}", True),
            ("SGST Amount", "sgst_amount", f"{inv.sgst_amount:.2f}", True),
            ("IGST Amount", "igst_amount", f"{inv.igst_amount:.2f}", True),
            ("Round Off", "round_off", f"{inv.round_off:.2f}", True),
            ("Invoice Total", "invoice_total", f"{inv.invoice_total:.2f}", True),
            ("Party Ledger (Tally)", "party_ledger", inv.party_ledger, True),
            ("Sales Ledger (Tally)", "sales_ledger", inv.sales_ledger, True),
            ("GSTR-1 Table", "gstr1_table", inv.gstr1_table, False),
            ("Validation Status", "validation_status", inv.validation_status, False),
        ]
        self.parser_fields_table.blockSignals(True)
        self.parser_fields_table.setRowCount(len(rows))
        for r_idx, (lbl, key, val, editable) in enumerate(rows):
            lbl_item = QTableWidgetItem(lbl)
            lbl_item.setFlags(lbl_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            key_item = QTableWidgetItem(key)
            val_item = QTableWidgetItem(str(val))
            if not editable:
                val_item.setFlags(val_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.parser_fields_table.setItem(r_idx, 0, lbl_item)
            self.parser_fields_table.setItem(r_idx, 1, key_item)
            self.parser_fields_table.setItem(r_idx, 2, val_item)
        self.parser_fields_table.resizeColumnsToContents()
        self.parser_fields_table.blockSignals(False)

        self.parser_raw_text.setPlainText(inv.raw_text or "(No embedded text found; use Visual Preview to enter manually)")
        self.preview_total_pages = max(1, self.service.get_invoice_preview_page_count(inv))
        self.preview_page_num = max(1, min(self.preview_total_pages, int(inv.page_number or 1)))
        self._render_selected_invoice_preview(inv)
        if inv.extraction_method == "IMAGE_PREVIEW_NEEDED" or not (inv.raw_text or "").strip():
            self.parser_right_tabs.setCurrentIndex(0)

    def _step_preview_page(self, delta: int) -> None:
        if not self.selected_invoice:
            return
        new_pg = max(1, min(self.preview_total_pages, self.preview_page_num + delta))
        if new_pg != self.preview_page_num:
            self.preview_page_num = new_pg
            self._render_selected_invoice_preview(self.selected_invoice)

    def _change_preview_zoom(self, delta: float) -> None:
        self._set_preview_zoom(max(0.6, min(3.5, round(self.preview_zoom + delta, 2))))

    def _set_preview_zoom(self, zoom: float) -> None:
        self.preview_zoom = zoom
        if self.selected_invoice:
            self._render_selected_invoice_preview(self.selected_invoice)

    def _render_selected_invoice_preview(self, inv: InvoiceRecord) -> None:
        pg = max(1, min(self.preview_total_pages, self.preview_page_num))
        key = (inv.source_path or inv.source_file, pg, self.preview_zoom)
        png_bytes = self.preview_png_cache.get(key)
        if png_bytes is None:
            try:
                png_bytes = self.service.render_invoice_preview_png(inv, zoom=self.preview_zoom, page_override=pg)
            except Exception:
                png_bytes = b""
            if png_bytes:
                if len(self.preview_png_cache) >= 24:
                    self.preview_png_cache.pop(next(iter(self.preview_png_cache)))
                self.preview_png_cache[key] = png_bytes
        self.prev_page_prev_btn.setEnabled(pg > 1)
        self.prev_page_next_btn.setEnabled(pg < self.preview_total_pages)
        if not png_bytes:
            self.preview_img_lbl.clear()
            self.preview_img_lbl.setText(
                f"Preview unavailable for '{inv.source_file}'.\nEnsure the original PDF or image file exists on disk."
            )
            self.preview_status_lbl.setText(f"{inv.source_file} (file missing)")
            return
        pix = QPixmap()
        pix.loadFromData(png_bytes, "PNG")
        self.preview_img_lbl.setText("")
        self.preview_img_lbl.setPixmap(pix)
        self.preview_status_lbl.setText(
            f"{inv.source_file} | Page {pg}/{self.preview_total_pages} | Zoom {int(self.preview_zoom * 100)}%"
        )

    def _tag_raw_text_to_field(self) -> None:
        if not self.selected_invoice:
            QMessageBox.information(self, "No Row", "Select an invoice row first.")
            return
        cursor = self.parser_raw_text.textCursor()
        picked = cursor.selectedText().replace("\u2029", "\n").strip()
        block_text = cursor.block().text().strip()
        if not picked:
            QMessageBox.information(self, "Select Text", "Highlight the value in Raw Text first.")
            return
        key = str(self.tag_field_combo.currentData())
        for r_idx in range(self.parser_fields_table.rowCount()):
            if self.parser_fields_table.item(r_idx, 1).text() == key:
                self.parser_fields_table.item(r_idx, 2).setText(picked)
                break

        rx_map = {
            "invoice_number": "invoice_number_regex",
            "invoice_date": "invoice_date_regex",
            "recipient_name": "recipient_name_regex",
            "recipient_gstin": "recipient_gstin_regex",
            "place_of_supply_code": "place_of_supply_regex",
            "taxable_value": "taxable_value_regex",
            "cgst_amount": "cgst_regex",
            "sgst_amount": "sgst_regex",
            "igst_amount": "igst_regex",
            "invoice_total": "invoice_total_regex",
        }
        if key in rx_map and block_text and picked in block_text:
            prefix = block_text.split(picked, 1)[0].strip()
            if prefix:
                pattern = re.escape(prefix) + r"\s*([^\r\n]+)"
                self.tagged_rule_hints[rx_map[key]] = pattern

    def _save_parser_as_format_rule(self) -> None:
        if not self.selected_invoice:
            return
        inv = self.selected_invoice
        fmt_name, ok = QInputDialog.getText(
            self,
            "Save Parsing Format Rule",
            "Format Name (saved in software memory for >90% classification):",
            text=inv.format_name or f"General - {Path(inv.source_file).stem[:24]}",
        )
        if not ok or not fmt_name.strip():
            return
        clean_name = fmt_name.strip()
        field_rules: dict = dict(self.tagged_rule_hints)
        if inv.line_items:
            li0 = inv.line_items[0]
            if li0.hsn_sac:
                field_rules["default_hsn"] = li0.hsn_sac
            if li0.uqc:
                field_rules["default_uqc"] = li0.uqc
            if li0.gst_rate:
                field_rules["default_gst_rate"] = f"{li0.gst_rate:g}"

        fmt_id = self.service.save_company_format(
            client_id=self.current_client_id,
            format_name=clean_name,
            description=f"Learned from {inv.source_file}",
            extraction_mode="AUTO",
            is_default=True,
            field_rules=field_rules,
            llm_format_hint=f"Source {inv.source_file}; recipient {inv.recipient_name}",
            sample_pdf_name=inv.source_file.split(" [Page ")[0].strip(),
            save_as_general=True,
        )
        self.tagged_rule_hints.clear()
        self._refresh_format_combo_only()
        idx = self.format_combo.findData(fmt_id)
        if idx >= 0:
            self.format_combo.setCurrentIndex(idx)
        self._run_step2_auto_map(silent=True)
        QMessageBox.information(self, "Format Rule Saved", f"Saved '{clean_name}' & re-evaluated batch (>90%).")

    def _save_parser_details_edits(self) -> None:
        if not self.selected_invoice:
            return
        # Commit any active in-cell editor before reading table values
        cur_focus = QApplication.focusWidget()
        if cur_focus is not None and self.parser_fields_table.isAncestorOf(cur_focus):
            cur_focus.clearFocus()
        self.parser_fields_table.setCurrentItem(None)
        QApplication.processEvents()

        inv = self.selected_invoice

        def _num(s: str) -> float:
            cleaned = "".join(ch for ch in (s or "") if ch.isdigit() or ch in ".-")
            try:
                return float(cleaned) if cleaned else 0.0
            except ValueError:
                return 0.0

        line_fields: dict[str, str] = {}
        for r_idx in range(self.parser_fields_table.rowCount()):
            key = self.parser_fields_table.item(r_idx, 1).text()
            val = self.parser_fields_table.item(r_idx, 2).text().strip()
            if key == "supplier_name":
                inv.supplier_name = val
            elif key == "supplier_gstin":
                inv.supplier_gstin = val.upper() or None
            elif key == "recipient_name":
                inv.recipient_name = val
            elif key == "recipient_gstin":
                inv.recipient_gstin = val.upper() or None
            elif key == "invoice_number":
                inv.invoice_number = val
            elif key == "invoice_date":
                inv.invoice_date = val
            elif key == "place_of_supply_code":
                inv.place_of_supply_code = extract_state_code(val)
            elif key == "reverse_charge":
                inv.reverse_charge = val.lower() in ("yes", "y", "true", "1")
            elif key == "taxable_value":
                inv.taxable_value = _num(val)
            elif key == "cgst_amount":
                inv.cgst_amount = _num(val)
            elif key == "sgst_amount":
                inv.sgst_amount = _num(val)
            elif key == "igst_amount":
                inv.igst_amount = _num(val)
            elif key == "round_off":
                inv.round_off = _num(val)
            elif key == "invoice_total":
                inv.invoice_total = _num(val)
            elif key == "party_ledger":
                inv.party_ledger = val
            elif key == "sales_ledger":
                inv.sales_ledger = val
            elif key in ("line_hsn", "line_description", "line_uqc", "line_qty", "line_rate"):
                line_fields[key] = val

        from logic.models import InvoiceLineItem

        li0 = inv.line_items[0] if inv.line_items else InvoiceLineItem()
        if "line_hsn" in line_fields:
            li0.hsn_sac = line_fields["line_hsn"]
        if "line_description" in line_fields:
            li0.description = line_fields["line_description"] or "Goods / Services"
        if "line_uqc" in line_fields:
            li0.uqc = line_fields["line_uqc"].upper() or "NOS"
        if "line_qty" in line_fields:
            li0.quantity = _num(line_fields["line_qty"]) or 1.0
        if "line_rate" in line_fields:
            li0.gst_rate = _num(line_fields["line_rate"])
        if len(inv.line_items) <= 1:
            li0.taxable_value = inv.taxable_value
            li0.cgst_amount = inv.cgst_amount
            li0.sgst_amount = inv.sgst_amount
            li0.igst_amount = inv.igst_amount
            li0.unit_price = round(inv.taxable_value / li0.quantity, 2) if li0.quantity else inv.taxable_value
            inv.line_items = [li0]
        else:
            inv.line_items[0] = li0

        inv.extraction_method = "MANUAL_EDITED"
        inv.extraction_confidence = max(float(inv.extraction_confidence or 0.0), 0.99)

        if inv.id is not None and inv.id > 0:
            updated = self.service.update_and_revalidate(self.current_client_id, inv, save_ledger_rule=False)
            self._refresh_all()
            updated = self._invoice_by_id.get(updated.id, updated)
        else:
            updated = self.service.revalidate_staged_invoice(
                self.current_client_id, inv, self.staged_invoices, save_ledger_rule=False
            )
            self._refresh_all()
            updated = self._staged_by_id.get(updated.id, updated)

        self.selected_invoice = updated
        self._populate_inspector_from_invoice(updated)
        self._populate_parser_details(updated)
        QMessageBox.information(self, "Saved", f"Updated & saved ({updated.validation_status}).")

    # --- Formats & Settings Handlers (Page 6) ---

    def _refresh_company_formats(self) -> None:
        self._refresh_format_combo_only()
        self.formats_list.blockSignals(True)
        self.formats_list.clear()
        sel_row = 0
        for idx, fmt in enumerate(self.formats_cache):
            label = f"{fmt['format_name']}{' ★' if fmt['is_default'] else ''}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, fmt["id"])
            self.formats_list.addItem(item)
            if fmt["id"] == self.selected_format_id:
                sel_row = idx
        self.formats_list.blockSignals(False)
        if self.formats_cache:
            self.formats_list.setCurrentRow(sel_row)
            self._populate_format_editor(self.formats_cache[sel_row])
        else:
            self._new_company_format()

    def _on_format_selected(self, row: int) -> None:
        if 0 <= row < len(self.formats_cache):
            fmt = self.formats_cache[row]
            self._populate_format_editor(fmt)
            idx = self.format_combo.findData(fmt["id"])
            if idx >= 0:
                self.format_combo.setCurrentIndex(idx)

    def _populate_format_editor(self, fmt: dict) -> None:
        self.selected_format_id = fmt["id"]
        rules = fmt.get("field_rules") or {}
        self.fmt_name_edit.setText(fmt.get("format_name", ""))
        self.fmt_desc_edit.setText(fmt.get("description", ""))
        mode = fmt.get("extraction_mode", "AUTO")
        idx = self.fmt_mode_combo.findText(mode)
        self.fmt_mode_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.fmt_default_chk.setChecked(bool(fmt.get("is_default", False)))
        self.fmt_split_pages_chk.setChecked(bool(rules.get("split_pages_as_invoices", False)))
        self.fmt_force_defaults_chk.setChecked(bool(rules.get("force_defaults", False)))
        self.fmt_general_chk.setChecked(fmt.get("format_name", "").startswith("General -"))
        self.fmt_inv_no_rx.setText(str(rules.get("invoice_number_regex", "")))
        self.fmt_inv_date_rx.setText(str(rules.get("invoice_date_regex", "")))
        self.fmt_rec_name_rx.setText(str(rules.get("recipient_name_regex", "")))
        self.fmt_rec_gstin_rx.setText(str(rules.get("recipient_gstin_regex", "")))
        self.fmt_pos_rx.setText(str(rules.get("place_of_supply_regex", "")))
        self.fmt_taxable_rx.setText(str(rules.get("taxable_value_regex", "")))
        self.fmt_cgst_rx.setText(str(rules.get("cgst_regex", "")))
        self.fmt_sgst_rx.setText(str(rules.get("sgst_regex", "")))
        self.fmt_igst_rx.setText(str(rules.get("igst_regex", "")))
        self.fmt_total_rx.setText(str(rules.get("invoice_total_regex", "")))
        self.fmt_line_rx.setText(fmt.get("line_item_regex", ""))
        self.fmt_default_hsn.setText(str(rules.get("default_hsn", "")))
        self.fmt_default_uqc.setText(str(rules.get("default_uqc", "")))
        self.fmt_default_rate.setText(str(rules.get("default_gst_rate", "")))
        self.fmt_llm_hint.setPlainText(fmt.get("llm_format_hint", ""))

    def _new_company_format(self) -> None:
        self.selected_format_id = None
        self.formats_list.clearSelection()
        for ed in (
            self.fmt_name_edit,
            self.fmt_desc_edit,
            self.fmt_inv_no_rx,
            self.fmt_inv_date_rx,
            self.fmt_rec_name_rx,
            self.fmt_rec_gstin_rx,
            self.fmt_pos_rx,
            self.fmt_taxable_rx,
            self.fmt_cgst_rx,
            self.fmt_sgst_rx,
            self.fmt_igst_rx,
            self.fmt_total_rx,
            self.fmt_line_rx,
            self.fmt_default_hsn,
            self.fmt_default_uqc,
            self.fmt_default_rate,
        ):
            ed.clear()
        self.fmt_llm_hint.clear()
        self.fmt_default_chk.setChecked(len(self.formats_cache) == 0)
        self.fmt_split_pages_chk.setChecked(False)
        self.fmt_force_defaults_chk.setChecked(False)
        self.fmt_general_chk.setChecked(False)
        self.fmt_mode_combo.setCurrentIndex(0)

    def _collect_format_dict(self) -> dict:
        field_rules: dict = {
            "split_pages_as_invoices": self.fmt_split_pages_chk.isChecked(),
            "force_defaults": self.fmt_force_defaults_chk.isChecked(),
            "invoice_number_regex": self.fmt_inv_no_rx.text().strip(),
            "invoice_date_regex": self.fmt_inv_date_rx.text().strip(),
            "recipient_name_regex": self.fmt_rec_name_rx.text().strip(),
            "recipient_gstin_regex": self.fmt_rec_gstin_rx.text().strip(),
            "place_of_supply_regex": self.fmt_pos_rx.text().strip(),
            "taxable_value_regex": self.fmt_taxable_rx.text().strip(),
            "cgst_regex": self.fmt_cgst_rx.text().strip(),
            "sgst_regex": self.fmt_sgst_rx.text().strip(),
            "igst_regex": self.fmt_igst_rx.text().strip(),
            "invoice_total_regex": self.fmt_total_rx.text().strip(),
            "default_hsn": self.fmt_default_hsn.text().strip(),
            "default_uqc": self.fmt_default_uqc.text().strip(),
            "default_gst_rate": self.fmt_default_rate.text().strip(),
        }
        field_rules = {k: v for k, v in field_rules.items() if v not in ("", None, False)}
        return {
            "format_name": self.fmt_name_edit.text().strip(),
            "description": self.fmt_desc_edit.text().strip(),
            "extraction_mode": self.fmt_mode_combo.currentText(),
            "is_default": self.fmt_default_chk.isChecked(),
            "field_rules": field_rules,
            "line_item_regex": self.fmt_line_rx.text().strip(),
            "llm_format_hint": self.fmt_llm_hint.toPlainText().strip(),
        }

    def _save_company_format(self) -> None:
        data = self._collect_format_dict()
        if not data["format_name"]:
            QMessageBox.warning(self, "Format Name", "Enter a Format Name first.")
            return
        fmt_id = self.service.save_company_format(
            client_id=self.current_client_id,
            format_name=data["format_name"],
            description=data["description"],
            extraction_mode=data["extraction_mode"],
            is_default=data["is_default"],
            field_rules=data["field_rules"],
            line_item_regex=data["line_item_regex"],
            llm_format_hint=data["llm_format_hint"],
            format_id=self.selected_format_id,
            save_as_general=self.fmt_general_chk.isChecked(),
        )
        self.selected_format_id = fmt_id
        self._refresh_company_formats()
        QMessageBox.information(self, "Saved", f"Format '{data['format_name']}' saved in memory.")

    def _save_and_apply_format(self) -> None:
        self._save_company_format()
        if self.selected_format_id:
            idx = self.format_combo.findData(self.selected_format_id)
            if idx >= 0:
                self.format_combo.setCurrentIndex(idx)
        self._run_step2_auto_map(silent=False)

    def _delete_company_format(self) -> None:
        if not self.selected_format_id:
            return
        self.service.delete_company_format(self.selected_format_id)
        self.selected_format_id = None
        self._refresh_company_formats()

    def _test_company_format_pdf(self) -> None:
        pdf, _ = QFileDialog.getOpenFileName(
            self,
            "Select Sample PDF",
            str(SAMPLE_INVOICES_DIR if SAMPLE_INVOICES_DIR.exists() else Path.home()),
            "PDF Files (*.pdf)",
        )
        if not pdf:
            return
        fmt_data = self._collect_format_dict()
        if not fmt_data["format_name"]:
            fmt_data["format_name"] = "Preview Format"
        try:
            raw_text, recs = self.service.preview_pdf_with_format(
                self.current_client_id,
                pdf,
                fmt_data,
                backend="OFFLINE_HEURISTIC" if not self.gemini_key_edit.text().strip() else self.fmt_mode_combo.currentText(),
                gemini_api_key=self.gemini_key_edit.text(),
            )
            summaries = [
                {
                    "source": inv.source_file,
                    "status": inv.validation_status,
                    "table": inv.gstr1_table,
                    "inv_no": inv.invoice_number,
                    "date": inv.invoice_date,
                    "party": inv.recipient_name,
                    "gstin": inv.recipient_gstin,
                    "taxable": inv.taxable_value,
                    "cgst": inv.cgst_amount,
                    "sgst": inv.sgst_amount,
                    "igst": inv.igst_amount,
                    "total": inv.invoice_total,
                }
                for inv in recs[:5]
            ]
            self.fmt_test_preview.setPlainText(
                f"EXTRACTED {len(recs)} INVOICE(S):\n"
                + json.dumps(summaries, indent=2)
                + "\n\nRAW TEXT:\n"
                + raw_text[:1200]
            )
        except Exception as exc:
            QMessageBox.critical(self, "Test Failed", str(exc))

    # --- Ingestion & Export Actions ---

    def _pick_pdf_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Invoice PDFs or Images",
            str(SAMPLE_INVOICES_DIR if SAMPLE_INVOICES_DIR.exists() else Path.home()),
            "Invoices (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp);;PDF Files (*.pdf);;Images (*.png *.jpg *.jpeg *.tif *.tiff *.bmp)",
        )
        if files:
            self._start_ingestion([Path(f) for f in files])

    def _pick_pdf_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Folder",
            str(SAMPLE_INVOICES_DIR if SAMPLE_INVOICES_DIR.exists() else Path.home()),
        )
        if folder:
            exts = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
            files = sorted(p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in exts)
            if not files:
                QMessageBox.information(self, "Empty", "No PDFs or invoice images found in that folder.")
                return
            self._start_ingestion(files)

    def _load_sample_dataset(self) -> None:
        if not SAMPLE_INVOICES_DIR.exists():
            QMessageBox.warning(self, "Missing", f"Not found:\n{SAMPLE_INVOICES_DIR}")
            return
        pdfs = sorted(SAMPLE_INVOICES_DIR.glob("*.pdf"))
        if not pdfs:
            QMessageBox.warning(self, "Empty", f"No PDFs in:\n{SAMPLE_INVOICES_DIR}")
            return
        self._start_ingestion(pdfs)

    def _start_ingestion(self, pdf_paths: list[Path]) -> None:
        self._set_busy(True)
        fmt_id = self.format_combo.currentData()
        month_filter = self._parse_collect_month_filter(self.s1_collect_month_edit.text())
        self.worker = IngestionWorker(
            service=self.service,
            client_id=self.current_client_id,
            pdf_paths=pdf_paths,
            backend=self.backend_combo.currentText(),
            gemini_key=self.gemini_key_edit.text(),
            ollama_url=DEFAULT_OLLAMA_URL,
            ollama_model=self.ollama_model_edit.text() or DEFAULT_OLLAMA_MODEL,
            format_id=int(fmt_id) if fmt_id is not None else None,
            existing_staged=self.staged_invoices,
            month_filter=month_filter,
        )
        self.worker.finished_batch.connect(self._on_ingestion_done)
        self.worker.failed.connect(self._on_ingestion_failed)
        self.worker.start()

    def _on_ingestion_done(self, records: list) -> None:
        self._set_busy(False)
        self.staged_invoices.extend(records)
        self._staged_by_id = {inv.id: inv for inv in self.staged_invoices if inv.id is not None}
        self._switch_page(0)
        self._refresh_all()

        dups = [r for r in records if r.is_duplicate]
        err_cnt = sum(1 for r in records if r.validation_status == "ERROR")
        QMessageBox.information(
            self,
            "Step 1: Invoices Collected to Staging",
            f"Collected {len(records)} invoice(s) into Staging (not saved to DB yet).\n"
            f"Ready: {len(records) - err_cnt - len(dups)} | Errors: {err_cnt} | Duplicates: {len(dups)}\n\n"
            "Proceed to Step 2 (Map Tally >90%) -> Step 3 (Verify) -> Step 4 (Save to Database).",
        )

    def _on_ingestion_failed(self, err_msg: str) -> None:
        self._set_busy(False)
        QMessageBox.critical(self, "Error", err_msg)

    def _set_busy(self, busy: bool) -> None:
        self.progress_bar.setVisible(busy)
        for btn in (
            self.ingest_files_btn,
            self.ingest_folder_btn,
            self.load_samples_btn,
            self.refresh_btn,
            self.scan_dups_btn,
            self.approve_all_valid_btn,
            self.push_tally_btn,
            self.export_gstr1_btn,
            self.export_excel_btn,
            self.sb_excel_btn,
        ):
            btn.setEnabled(not busy)

    def _push_to_tally(self) -> None:
        try:
            mk = str(self.s5_month_combo.currentData() or "")
            self._pull_live_tally_table()
            ok, summary, count = self.service.push_tally_http(
                self.current_client_id, verify_live_company=True, month_key=mk
            )
            self._refresh_logs_table()
            if ok:
                QMessageBox.information(self, "Pushed", f"Pushed {count} voucher(s):\n\n{summary}")
            else:
                QMessageBox.warning(self, "Push Blocked", summary)
        except Exception as exc:
            QMessageBox.warning(self, "Blocked", str(exc))

    def _export_gstr1_json(self) -> None:
        try:
            mk = str(self.s5_month_combo.currentData() or "")
            fp = self.fp_edit.text().strip()
            default_name = str(EXPORTS_DIR / f"GSTR1_{fp or 'return'}.json")
            save_path, _ = QFileDialog.getSaveFileName(self, "Save GSTR-1 JSON", default_name, "JSON Files (*.json)")
            if not save_path:
                return
            out, count, json_str = self.service.export_gstr1_json_file(
                self.current_client_id, filing_period=fp or None, output_path=save_path, month_key=mk
            )
            self.preview_box.setPlainText(json_str)
            self._switch_page(4)
            self._refresh_logs_table()
            QMessageBox.information(self, "Exported", f"Exported {count} invoice(s) to:\n{out}")
        except Exception as exc:
            QMessageBox.warning(self, "Blocked", str(exc))

    def _get_visible_rows(
        self, table: QTableWidget, id_map: dict[int, InvoiceRecord]
    ) -> list[InvoiceRecord]:
        out: list[InvoiceRecord] = []
        for r in range(table.rowCount()):
            if not table.isRowHidden(r):
                inv = self._get_invoice_at_table_row(r, id_map, table)
                if inv is not None:
                    out.append(inv)
        return out

    def _export_current_excel(self) -> None:
        if self.pages.currentIndex() in (3, 4):
            self._export_db_excel()
        else:
            self._export_review_excel()

    def _export_review_excel(self) -> None:
        self._export_excel_from_table(self.inv_table, self._staged_by_id, "Staging Verify")

    def _export_db_excel(self) -> None:
        if self.pages.currentIndex() == 4 or (self.db_table.rowCount() == 0 and self.invoices_cache):
            mk = str(self.s5_month_combo.currentData() or "")
            rows = self.service.get_invoices(self.current_client_id, month_key=mk)
            if not rows:
                QMessageBox.information(self, "Empty", "No saved database rows to export.")
                return
            client = self.service.get_client(self.current_client_id)
            default_name = str(EXPORTS_DIR / f"Saved_Database_{client['gstin']}.xlsx")
            save_path, _ = QFileDialog.getSaveFileName(self, "Export Saved Database to Excel", default_name, "Excel Files (*.xlsx)")
            if not save_path:
                return
            out, count = self.service.export_review_excel(
                self.current_client_id,
                output_path=save_path,
                invoices_subset=rows,
                filter_summary=f"Saved Database ({format_month_label(mk) if mk else 'All Months'}, {len(rows)} rows)",
            )
            self._refresh_logs_table()
            QMessageBox.information(self, "Excel Exported", f"Exported {count} row(s) to:\n{out}")
            return
        self._export_excel_from_table(self.db_table, self._invoice_by_id, "Saved Database")

    def _export_excel_from_table(
        self, table: QTableWidget, id_map: dict[int, InvoiceRecord], label: str
    ) -> None:
        try:
            visible_rows = self._get_visible_rows(table, id_map)
            if not visible_rows:
                QMessageBox.information(self, "Empty", f"No visible rows in {label} to export.")
                return
            client = self.service.get_client(self.current_client_id)
            default_name = str(EXPORTS_DIR / f"{label.replace(' ', '_')}_{client['gstin']}.xlsx")
            save_path, _ = QFileDialog.getSaveFileName(
                self, f"Export {label} to Excel", default_name, "Excel Files (*.xlsx)"
            )
            if not save_path:
                return
            out, count = self.service.export_review_excel(
                self.current_client_id,
                output_path=save_path,
                invoices_subset=visible_rows,
                filter_summary=f"{label} ({len(visible_rows)} rows)",
            )
            self._refresh_logs_table()
            QMessageBox.information(self, "Excel Exported", f"Exported {count} row(s) to:\n{out}")
        except Exception as exc:
            QMessageBox.warning(self, "Export Failed", str(exc))

    def _refresh_settings_license_info(self) -> None:
        res, rec = self.service.get_active_license_status()
        if res.valid:
            firm = f" | Firm: {rec['licensed_to']}" if (rec and rec.get("licensed_to")) else ""
            self.settings_lic_status_lbl.setText(
                f"{res.plan_name} | Key {mask_license_key(res.normalized_key)} | Issued {res.issued_date} | Valid till {res.expiry_date}{firm}"
            )
            self.settings_lic_status_lbl.setStyleSheet("color: #10B981; font-weight: 600;")
        else:
            self.settings_lic_status_lbl.setText(f"Not Active: {res.reason}")
            self.settings_lic_status_lbl.setStyleSheet("color: #EF4444; font-weight: 600;")

    def _activate_license_from_settings(self) -> None:
        raw = self.settings_lic_key_edit.text().strip()
        if not raw:
            QMessageBox.warning(self, "Missing Key", "Enter a license key generated by License_Key_Generator.")
            return
        try:
            res = self.service.activate_license_key(raw, licensed_to=self.settings_lic_firm_edit.text().strip())
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid License Key", str(exc))
            return
        self.settings_lic_key_edit.clear()
        self._refresh_settings_license_info()
        QMessageBox.information(
            self,
            "License Activated",
            f"Activated {res.plan_name} license.\nValid till: {res.expiry_date}",
        )

    def _change_password_from_settings(self) -> None:
        old_pw = self.settings_old_pw_edit.text()
        new_pw = self.settings_new_pw_edit.text()
        conf_pw = self.settings_confirm_pw_edit.text()
        if new_pw != conf_pw:
            QMessageBox.warning(self, "Mismatch", "New password and confirmation do not match.")
            return
        try:
            self.service.change_user_password(
                self.current_user.get("username", "admin"), old_pw, new_pw
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Password Update Failed", str(exc))
            return
        self.settings_old_pw_edit.clear()
        self.settings_new_pw_edit.clear()
        self.settings_confirm_pw_edit.clear()
        QMessageBox.information(self, "Password Updated", "Password updated successfully.")

    def _apply_software_branding(self) -> None:
        brand = self.service.get_software_branding()
        name = brand["name"]
        self.setWindowTitle(name)
        if hasattr(self, "brand_lbl"):
            self.brand_lbl.setText(name)
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setApplicationName(name)
        if hasattr(self, "brand_name_edit"):
            self.brand_name_edit.setText(name)
            self.brand_tagline_edit.setText(brand["tagline"])

    def _save_software_branding(self) -> None:
        saved = self.service.set_software_branding(
            self.brand_name_edit.text().strip(),
            self.brand_tagline_edit.text().strip(),
        )
        self._apply_software_branding()
        QMessageBox.information(
            self,
            "Software Name Updated",
            f"Software name saved and applied as:\n{saved['name']}",
        )

    def _reset_software_branding(self) -> None:
        self.service.set_software_branding(DEFAULT_APP_NAME, DEFAULT_APP_TAGLINE)
        self._apply_software_branding()

    def _switch_user_session(self) -> None:
        dlg = LoginDialog(self.service, self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.authenticated_user:
            self.current_user = dlg.authenticated_user
            self.user_badge_lbl.setText(f"👤 {self.current_user.get('username', 'admin')}")
            self.settings_user_lbl.setText(
                f"{self.current_user.get('display_name', '')} ({self.current_user.get('username', 'admin')} • {self.current_user.get('role', 'CA_ADMIN')})"
            )
            self._refresh_settings_license_info()


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AICA.GSTR1.TallyPipeline.2.0")
        except Exception:
            pass


def main() -> int:
    _set_windows_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName("GSTR-1 & Tally Pipeline")
    ico_path = get_asset_path("app_icon.png")
    if ico_path.exists():
        app.setWindowIcon(QIcon(str(ico_path)))
    dark = _detect_system_dark_mode()
    app.setStyle("Fusion")
    app.setPalette(build_palette(dark_mode=dark))
    app.setStyleSheet(DARK_QSS if dark else LIGHT_QSS)

    service = PipelineService()
    brand = service.get_software_branding()
    app.setApplicationName(brand["name"])
    login_dlg = LoginDialog(service)
    if login_dlg.exec() != QDialog.DialogCode.Accepted or not login_dlg.authenticated_user:
        return 0

    win = MainWindow(service=service, current_user=login_dlg.authenticated_user)
    screen = app.primaryScreen()
    if screen is not None and screen.availableGeometry().width() <= 1500:
        win.showMaximized()
    else:
        win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
