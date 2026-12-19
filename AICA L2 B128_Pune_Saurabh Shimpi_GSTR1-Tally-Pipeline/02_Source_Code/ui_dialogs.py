"""Reusable PyQt6 dialogs, worker threads, table helpers, and editable widgets."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStyledItemDelegate,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import extract_state_code, format_state_code_name, get_asset_path, state_code_choices
from logic import InvoiceRecord, LicenseValidationResult, PipelineService, mask_license_key, normalize_license_key


class EditableComboBox(QComboBox):
    """Searchable editable QComboBox with .text()/.setText() compatibility."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(6)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(85)
        comp = self.completer()
        if comp is not None:
            comp.setFilterMode(Qt.MatchFlag.MatchContains)
            comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

    def text(self) -> str:
        return self.currentText()

    def setText(self, val: str) -> None:
        self.setCurrentText(val or "")

    def set_choices(self, choices: list[str]) -> None:
        cur = self.currentText()
        self.blockSignals(True)
        try:
            self.clear()
            if choices:
                self.addItems(choices)
            self.setCurrentText(cur)
        finally:
            self.blockSignals(False)


def _configure_adjustable_table(table: QTableWidget, stretch_col: int | None = None) -> None:
    table.setWordWrap(True)
    table.setHorizontalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
    table.setVerticalScrollMode(QTableWidget.ScrollMode.ScrollPerPixel)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setMinimumSectionSize(48)
    header.setStretchLastSection(stretch_col is None)
    if stretch_col is not None and 0 <= stretch_col < table.columnCount():
        header.setSectionResizeMode(stretch_col, QHeaderView.ResizeMode.Stretch)
    table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)


class IngestionWorker(QThread):
    """Background worker for Step 1 PDF extraction into the staged verification batch."""

    finished_batch = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(
        self,
        service: PipelineService,
        client_id: int,
        pdf_paths: list[Path],
        backend: str,
        gemini_key: str,
        ollama_url: str,
        ollama_model: str,
        format_id: int | None,
        existing_staged: list[InvoiceRecord] | None = None,
        month_filter: str = "",
    ) -> None:
        super().__init__()
        self.service = service
        self.client_id = client_id
        self.pdf_paths = pdf_paths
        self.backend = backend
        self.gemini_key = gemini_key
        self.ollama_url = ollama_url
        self.ollama_model = ollama_model
        self.format_id = format_id
        self.existing_staged = existing_staged or []
        self.month_filter = month_filter

    def run(self) -> None:
        try:
            records = self.service.collect_invoices_staged(
                client_id=self.client_id,
                pdf_paths=self.pdf_paths,
                backend=self.backend,
                gemini_api_key=self.gemini_key,
                ollama_url=self.ollama_url,
                ollama_model=self.ollama_model,
                format_id=self.format_id,
                existing_staged=self.existing_staged,
                month_filter=self.month_filter,
            )
            self.finished_batch.emit(records)
        except Exception as exc:
            self.failed.emit(str(exc))


class DuplicateReviewDialog(QDialog):
    """Modal review dialog notifying the CA of detected duplicate/similar invoices."""

    def __init__(self, duplicates: list[InvoiceRecord], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.duplicates = duplicates
        self.decision_combos: list[QComboBox] = []
        self.setWindowTitle("Duplicate Check")
        self.resize(1020, 480)

        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        banner = QLabel(f"{len(duplicates)} duplicate / similar invoice(s) found. Choose action:")
        banner.setStyleSheet("font-weight: 600;")
        layout.addWidget(banner)

        self.table = QTableWidget(len(duplicates), 8)
        self.table.setHorizontalHeaderLabels(
            ["Source", "Inv No", "Date", "Party", "GSTIN", "Total (₹)", "Match Reason", "Decision"]
        )
        _configure_adjustable_table(self.table, stretch_col=6)

        for row_idx, inv in enumerate(duplicates):
            vals = [
                inv.source_file,
                inv.invoice_number,
                inv.invoice_date,
                inv.recipient_name,
                inv.recipient_gstin or "Unregistered",
                f"{inv.invoice_total:,.2f}",
                inv.duplicate_reason,
            ]
            for col_idx, val in enumerate(vals):
                item = QTableWidgetItem(str(val))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row_idx, col_idx, item)

            combo = QComboBox()
            combo.addItem("Exclude", "DO_NOT_CONSIDER")
            combo.addItem("Consider", "CONSIDER")
            combo.setCurrentIndex(1 if inv.duplicate_decision == "CONSIDER" else 0)
            self.decision_combos.append(combo)
            self.table.setCellWidget(row_idx, 7, combo)

        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(7, 130)
        layout.addWidget(self.table, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        excl_all_btn = QPushButton("Exclude All")
        excl_all_btn.setObjectName("dangerBtn")
        excl_all_btn.clicked.connect(lambda: self._set_all(0))

        cons_all_btn = QPushButton("Consider All")
        cons_all_btn.setObjectName("secondaryBtn")
        cons_all_btn.clicked.connect(lambda: self._set_all(1))

        apply_btn = QPushButton("Apply")
        apply_btn.setObjectName("successBtn")
        apply_btn.clicked.connect(self.accept)

        btn_row.addWidget(excl_all_btn)
        btn_row.addWidget(cons_all_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(apply_btn)
        layout.addLayout(btn_row)

    def _set_all(self, index: int) -> None:
        for combo in self.decision_combos:
            combo.setCurrentIndex(index)

    def get_decisions(self) -> list[tuple[int, str]]:
        out: list[tuple[int, str]] = []
        for inv, combo in zip(self.duplicates, self.decision_combos):
            if inv.id is not None:
                out.append((inv.id, str(combo.currentData())))
        return out


class ClientDialog(QDialog):
    """Modal dialog to create or update a company GSTIN profile (Tally Name Pull-Only)."""

    def __init__(
        self,
        service: PipelineService,
        parent: QWidget | None = None,
        client: dict | None = None,
    ) -> None:
        super().__init__(parent)
        self.service = service
        self.setWindowTitle("Company Profile")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(8)

        self.gstin_edit = QLineEdit(client["gstin"] if client else "")
        self.legal_edit = QLineEdit(client["legal_name"] if client else "")
        self.trade_edit = QLineEdit(client.get("trade_name", "") if client else "")
        self.state_edit = EditableComboBox()
        self.state_edit.set_choices(state_code_choices())
        self.state_edit.setText(format_state_code_name(client["state_code"] if client else "27"))
        self.gstin_edit.textChanged.connect(self._sync_state_from_gstin)
        self.turnover_spin = QDoubleSpinBox()
        self.turnover_spin.setRange(0.0, 1_000_000_000_000.0)
        self.turnover_spin.setDecimals(2)
        self.turnover_spin.setPrefix("₹ ")
        self.turnover_spin.setGroupSeparatorShown(True)
        self.turnover_spin.setValue(float(client.get("gross_turnover") or 0.0) if client else 0.0)
        self.turnover_spin.setToolTip("Preceding FY turnover (for GSTR-1 Table 12 HSN length)")
        self.tally_url_edit = QLineEdit(
            client.get("tally_url", "http://localhost:9000") if client else "http://localhost:9000"
        )

        tally_row = QHBoxLayout()
        tally_row.setSpacing(6)
        self.tally_company_combo = QComboBox()
        self.tally_company_combo.setEditable(False)
        existing_tally_name = (client.get("tally_company_name", "") if client else "").strip()
        if existing_tally_name:
            self.tally_company_combo.addItem(existing_tally_name, existing_tally_name)
        else:
            self.tally_company_combo.addItem("-- Pull from Tally --", "")

        self.pull_tally_btn = QPushButton("Pull")
        self.pull_tally_btn.clicked.connect(self._pull_from_tally)
        tally_row.addWidget(self.tally_company_combo, 1)
        tally_row.addWidget(self.pull_tally_btn)

        self.tally_status_lbl = QLabel("Tally Company is pull-only.")
        self.tally_status_lbl.setWordWrap(True)

        form.addRow("GSTIN:", self.gstin_edit)
        form.addRow("Legal Name:", self.legal_edit)
        form.addRow("Trade Name:", self.trade_edit)
        form.addRow("State (Code - Name):", self.state_edit)
        form.addRow("Prev. FY Turnover:", self.turnover_spin)
        form.addRow("Tally URL:", self.tally_url_edit)
        form.addRow("Tally Company:", tally_row)
        layout.addLayout(form)
        layout.addWidget(self.tally_status_lbl)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _pull_from_tally(self) -> None:
        url = self.tally_url_edit.text().strip() or "http://localhost:9000"
        status = self.service.check_live_tally_companies(tally_url=url)
        if not status["online"]:
            self.tally_status_lbl.setText(status["message"])
            QMessageBox.warning(self, "Tally Offline", status["message"])
            return

        companies = status["company_details"]
        if not companies:
            self.tally_status_lbl.setText(status["message"])
            return

        self.tally_company_combo.clear()
        active_idx = 0
        for idx, c in enumerate(companies):
            label = f"{c['name']} {'[LIVE]' if c.get('is_active') else '[OPEN]'}"
            self.tally_company_combo.addItem(label, c["name"])
            if c.get("is_active"):
                active_idx = idx
        self.tally_company_combo.setCurrentIndex(active_idx)
        self.tally_status_lbl.setText(status["message"])

    def _sync_state_from_gstin(self, gstin_txt: str) -> None:
        cleaned = (gstin_txt or "").strip().upper()
        if len(cleaned) >= 2 and cleaned[:2].isdigit():
            formatted = format_state_code_name(cleaned[:2])
            if " - " in formatted:
                self.state_edit.setText(formatted)

    def get_values(self) -> dict[str, Any]:
        return {
            "gstin": self.gstin_edit.text().strip().upper(),
            "legal_name": self.legal_edit.text().strip(),
            "trade_name": self.trade_edit.text().strip(),
            "state_code": extract_state_code(self.state_edit.text()) or "27",
            "gross_turnover": float(self.turnover_spin.value()),
            "tally_company_name": str(self.tally_company_combo.currentData() or "").strip(),
            "tally_url": self.tally_url_edit.text().strip() or "http://localhost:9000",
        }


class SortableTableItem(QTableWidgetItem):
    """QTableWidgetItem supporting numeric, chronological date, and checkbox sorting."""

    SORT_ROLE = Qt.ItemDataRole.UserRole + 10

    def __init__(self, text: str, sort_value: Any = None) -> None:
        super().__init__(text)
        if sort_value is not None:
            self.setData(self.SORT_ROLE, sort_value)

    def __lt__(self, other: QTableWidgetItem) -> bool:
        a = self.data(self.SORT_ROLE)
        b = other.data(self.SORT_ROLE)
        if a is not None and b is not None:
            try:
                return a < b
            except TypeError:
                return str(a) < str(b)
        return super().__lt__(other)


class ExcelColumnFilterDialog(QDialog):
    """Excel-style column AutoFilter & Arrange popup."""

    def __init__(
        self,
        col_title: str,
        value_counts: dict[str, int],
        active_values: set[str] | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Filter & Arrange: {col_title}")
        self.setMinimumSize(320, 420)
        self.sort_order: Qt.SortOrder | None = None
        self.clear_column: bool = False

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        sort_row = QHBoxLayout()
        btn_asc = QPushButton("Sort A -> Z (Smallest)")
        btn_asc.clicked.connect(lambda: self._pick_sort(Qt.SortOrder.AscendingOrder))
        btn_desc = QPushButton("Sort Z -> A (Largest)")
        btn_desc.clicked.connect(lambda: self._pick_sort(Qt.SortOrder.DescendingOrder))
        sort_row.addWidget(btn_asc)
        sort_row.addWidget(btn_desc)
        layout.addLayout(sort_row)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(f"Search in {col_title}...")
        self.search_edit.textChanged.connect(self._filter_list)
        layout.addWidget(self.search_edit)

        sel_row = QHBoxLayout()
        btn_all = QPushButton("Select All")
        btn_all.setObjectName("secondaryBtn")
        btn_all.clicked.connect(lambda: self._set_all_checked(True))
        btn_none = QPushButton("Clear All")
        btn_none.setObjectName("secondaryBtn")
        btn_none.clicked.connect(lambda: self._set_all_checked(False))
        sel_row.addWidget(btn_all)
        sel_row.addWidget(btn_none)
        sel_row.addStretch(1)
        layout.addLayout(sel_row)

        self.list_widget = QListWidget()
        for val in sorted(value_counts.keys(), key=lambda x: x.lower()):
            cnt = value_counts[val]
            item = QListWidgetItem(f"{val} ({cnt})")
            item.setData(Qt.ItemDataRole.UserRole, val)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            is_on = True if active_values is None else (val in active_values)
            item.setCheckState(Qt.CheckState.Checked if is_on else Qt.CheckState.Unchecked)
            self.list_widget.addItem(item)
        layout.addWidget(self.list_widget, 1)

        btn_row = QHBoxLayout()
        clear_btn = QPushButton("Clear Filter")
        clear_btn.setObjectName("warningBtn")
        clear_btn.clicked.connect(self._on_clear_col)
        apply_btn = QPushButton("Apply Filter")
        apply_btn.setObjectName("successBtn")
        apply_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("secondaryBtn")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(clear_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(apply_btn)
        layout.addLayout(btn_row)

    def _pick_sort(self, order: Qt.SortOrder) -> None:
        self.sort_order = order
        self.accept()

    def _on_clear_col(self) -> None:
        self.clear_column = True
        self.accept()

    def _filter_list(self, text: str) -> None:
        needle = text.lower().strip()
        for idx in range(self.list_widget.count()):
            it = self.list_widget.item(idx)
            val = str(it.data(Qt.ItemDataRole.UserRole) or "").lower()
            it.setHidden(bool(needle) and needle not in val)

    def _set_all_checked(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for idx in range(self.list_widget.count()):
            it = self.list_widget.item(idx)
            if not it.isHidden():
                it.setCheckState(state)

    def selected_values(self) -> set[str]:
        out: set[str] = set()
        for idx in range(self.list_widget.count()):
            it = self.list_widget.item(idx)
            if it.checkState() == Qt.CheckState.Checked:
                out.add(str(it.data(Qt.ItemDataRole.UserRole) or ""))
        return out


class ComboBoxDelegate(QStyledItemDelegate):
    """Lightweight on-demand QComboBox editor avoiding upfront cell widgets."""

    def __init__(self, options_getter, editable: bool = True, on_committed=None, parent=None) -> None:
        super().__init__(parent)
        self._options_getter = options_getter
        self._editable = editable
        self._on_committed = on_committed

    def createEditor(self, parent, option, index):
        cb = QComboBox(parent)
        cb.setEditable(self._editable)
        if self._editable:
            cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        opts = self._options_getter() if callable(self._options_getter) else list(self._options_getter)
        for opt in opts:
            cb.addItem(opt)
        return cb

    def setEditorData(self, editor, index):
        val = str(index.model().data(index, Qt.ItemDataRole.EditRole) or "")
        pos = editor.findText(val)
        if pos >= 0:
            editor.setCurrentIndex(pos)
        elif self._editable:
            editor.setCurrentText(val)

    def setModelData(self, editor, model, index):
        val = editor.currentText().strip()
        model.setData(index, val, Qt.ItemDataRole.EditRole)
        if self._on_committed is not None:
            self._on_committed(index.row(), index.column(), val)


class LoginDialog(QDialog):
    """Startup sign-in & software license key activation dialog."""

    def __init__(self, service: PipelineService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.service = service
        self.authenticated_user: dict[str, Any] | None = None
        self.active_license: LicenseValidationResult | None = None
        branding = self.service.get_software_branding()

        self.setWindowTitle(f"Sign In & License Activation — {branding['name']}")
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        ico_path = get_asset_path("app_icon.png")
        if ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        w = min(540, avail.width() - 32) if avail else 540
        h = min(610, avail.height() - 48) if avail else 610
        self.resize(w, h)
        self.setMinimumWidth(min(460, w))

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # --- Header with Custom Icon ---
        hdr_frame = QFrame()
        hdr_frame.setStyleSheet(
            "background-color: #1E3A8A; border-radius: 8px; padding: 6px;"
        )
        hdr_lay = QHBoxLayout(hdr_frame)
        hdr_lay.setContentsMargins(12, 10, 12, 10)
        hdr_lay.setSpacing(12)
        icon_lbl = QLabel()
        if ico_path.exists():
            pix = QPixmap(str(ico_path)).scaled(
                44, 44, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            icon_lbl.setPixmap(pix)
        hdr_lay.addWidget(icon_lbl)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        t1 = QLabel(branding["name"])
        t1.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        t1.setStyleSheet("color: #FFFFFF; background: transparent;")
        t2 = QLabel(branding["tagline"])
        t2.setStyleSheet("color: #DBEAFE; font-size: 10px; background: transparent;")
        title_col.addWidget(t1)
        title_col.addWidget(t2)
        hdr_lay.addLayout(title_col, 1)
        root.addWidget(hdr_frame)

        # --- License Status & Insertion Box ---
        self.license_group = QGroupBox("Software License Key")
        lic_lay = QVBoxLayout(self.license_group)
        lic_lay.setSpacing(6)

        badge_row = QHBoxLayout()
        self.license_status_lbl = QLabel("")
        self.license_status_lbl.setWordWrap(True)
        self.license_status_lbl.setStyleSheet("font-weight: 600; padding: 4px 8px; border-radius: 4px;")
        self.change_key_btn = QPushButton("Insert / Change Key")
        self.change_key_btn.setObjectName("secondaryBtn")
        self.change_key_btn.clicked.connect(self._toggle_key_entry)
        badge_row.addWidget(self.license_status_lbl, 1)
        badge_row.addWidget(self.change_key_btn)
        lic_lay.addLayout(badge_row)

        self.license_entry_host = QWidget()
        entry_lay = QVBoxLayout(self.license_entry_host)
        entry_lay.setContentsMargins(0, 4, 0, 0)
        entry_lay.setSpacing(5)
        key_row = QHBoxLayout()
        self.license_key_edit = QLineEdit()
        self.license_key_edit.setPlaceholderText("GSTR-XXXXXX-XXXXXX-XXXXXX-XXXXXX")
        self.license_key_edit.setFont(QFont("Consolas", 10))
        self.license_key_edit.textChanged.connect(self._uppercase_license_input)
        self.activate_key_btn = QPushButton("Activate Key")
        self.activate_key_btn.setObjectName("successBtn")
        self.activate_key_btn.clicked.connect(self._activate_entered_key)
        key_row.addWidget(self.license_key_edit, 1)
        key_row.addWidget(self.activate_key_btn)
        entry_lay.addLayout(key_row)

        self.licensed_to_edit = QLineEdit()
        self.licensed_to_edit.setPlaceholderText("Licensed Firm / Client Name (optional)")
        entry_lay.addWidget(self.licensed_to_edit)
        lic_lay.addWidget(self.license_entry_host)
        root.addWidget(self.license_group)

        # --- Auth Tabs (Sign In / Create Account) ---
        self.auth_tabs = QTabWidget()

        sign_in_tab = QWidget()
        si_lay = QVBoxLayout(sign_in_tab)
        si_lay.setSpacing(8)
        form = QFormLayout()
        form.setSpacing(8)
        self.username_edit = QLineEdit(self.service.get_remembered_username())
        self.username_edit.setPlaceholderText("Enter username")
        pw_row = QHBoxLayout()
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Enter password")
        self.password_edit.returnPressed.connect(self._on_sign_in)
        self.toggle_pw_btn = QPushButton("👁")
        self.toggle_pw_btn.setObjectName("secondaryBtn")
        self.toggle_pw_btn.setFixedWidth(34)
        self.toggle_pw_btn.setToolTip("Show / hide password")
        self.toggle_pw_btn.clicked.connect(self._toggle_pw_visibility)
        pw_row.addWidget(self.password_edit, 1)
        pw_row.addWidget(self.toggle_pw_btn)
        form.addRow("Username:", self.username_edit)
        form.addRow("Password:", pw_row)
        si_lay.addLayout(form)

        self.remember_chk = QCheckBox("Remember username on this workstation")
        self.remember_chk.setChecked(True)
        si_lay.addWidget(self.remember_chk)

        self.default_hint_lbl = QLabel(
            "First-time default login: username <b>admin</b> | password <b>admin123</b> (change in Settings)."
        )
        self.default_hint_lbl.setWordWrap(True)
        self.default_hint_lbl.setStyleSheet("font-size: 10px; color: #64748B;")
        self.default_hint_lbl.setVisible(self.service.is_using_default_admin_password())
        si_lay.addWidget(self.default_hint_lbl)

        self.auth_error_lbl = QLabel("")
        self.auth_error_lbl.setWordWrap(True)
        self.auth_error_lbl.setStyleSheet("color: #DC2626; font-weight: 600;")
        self.auth_error_lbl.setVisible(False)
        si_lay.addWidget(self.auth_error_lbl)

        si_btns = QHBoxLayout()
        self.exit_btn = QPushButton("Exit")
        self.exit_btn.setObjectName("secondaryBtn")
        self.exit_btn.clicked.connect(self.reject)
        self.login_btn = QPushButton("Sign In && Launch")
        self.login_btn.setObjectName("successBtn")
        self.login_btn.setDefault(True)
        self.login_btn.clicked.connect(self._on_sign_in)
        si_btns.addWidget(self.exit_btn)
        si_btns.addStretch(1)
        si_btns.addWidget(self.login_btn)
        si_lay.addStretch(1)
        si_lay.addLayout(si_btns)
        self.auth_tabs.addTab(sign_in_tab, "Sign In")

        # Tab 2: Create Account
        reg_tab = QWidget()
        reg_lay = QVBoxLayout(reg_tab)
        rform = QFormLayout()
        rform.setSpacing(7)
        self.reg_display_edit = QLineEdit()
        self.reg_display_edit.setPlaceholderText("e.g. CA Rajesh Sharma")
        self.reg_username_edit = QLineEdit()
        self.reg_username_edit.setPlaceholderText("Min 3 characters (lowercase)")
        self.reg_role_combo = QComboBox()
        self.reg_role_combo.addItems(["STAFF", "CA_ADMIN"])
        self.reg_password_edit = QLineEdit()
        self.reg_password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.reg_password_edit.setPlaceholderText("Min 4 characters")
        self.reg_confirm_edit = QLineEdit()
        self.reg_confirm_edit.setEchoMode(QLineEdit.EchoMode.Password)
        rform.addRow("Full Name:", self.reg_display_edit)
        rform.addRow("Username:", self.reg_username_edit)
        rform.addRow("Role:", self.reg_role_combo)
        rform.addRow("Password:", self.reg_password_edit)
        rform.addRow("Confirm Password:", self.reg_confirm_edit)
        reg_lay.addLayout(rform)
        self.reg_msg_lbl = QLabel("")
        self.reg_msg_lbl.setWordWrap(True)
        self.reg_msg_lbl.setVisible(False)
        reg_lay.addWidget(self.reg_msg_lbl)
        reg_btns = QHBoxLayout()
        reg_btns.addStretch(1)
        self.create_acct_btn = QPushButton("Create User Account")
        self.create_acct_btn.clicked.connect(self._on_create_account)
        reg_btns.addWidget(self.create_acct_btn)
        reg_lay.addStretch(1)
        reg_lay.addLayout(reg_btns)
        self.auth_tabs.addTab(reg_tab, "Create Account")

        root.addWidget(self.auth_tabs, 1)
        self._refresh_license_banner()

    def _uppercase_license_input(self, txt: str) -> None:
        up = txt.upper()
        if up != txt:
            pos = self.license_key_edit.cursorPosition()
            self.license_key_edit.blockSignals(True)
            self.license_key_edit.setText(up)
            self.license_key_edit.setCursorPosition(pos)
            self.license_key_edit.blockSignals(False)

    def _toggle_pw_visibility(self) -> None:
        is_hidden = self.password_edit.echoMode() == QLineEdit.EchoMode.Password
        self.password_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if is_hidden else QLineEdit.EchoMode.Password
        )

    def _toggle_key_entry(self) -> None:
        show = not self.license_entry_host.isVisible()
        self.license_entry_host.setVisible(show)
        if show:
            self.license_key_edit.setFocus()

    def _refresh_license_banner(self) -> None:
        res, rec = self.service.get_active_license_status()
        if res.valid:
            self.active_license = res
            firm = f" • {rec['licensed_to']}" if (rec and rec.get("licensed_to")) else ""
            masked = mask_license_key(res.normalized_key)
            self.license_status_lbl.setText(
                f"ACTIVE: {res.plan_name}{firm} | Key {masked} | Valid till {res.expiry_date}"
            )
            self.license_status_lbl.setStyleSheet(
                "background-color: #064E3B; color: #A7F3D0; padding: 5px 8px; border-radius: 4px; font-weight: 600;"
            )
            self.license_entry_host.setVisible(False)
            self.change_key_btn.setVisible(True)
        else:
            self.active_license = None
            self.license_status_lbl.setText(f"ACTIVATION REQUIRED: {res.reason}")
            self.license_status_lbl.setStyleSheet(
                "background-color: #7F1D1D; color: #FECACA; padding: 5px 8px; border-radius: 4px; font-weight: 600;"
            )
            self.license_entry_host.setVisible(True)
            self.change_key_btn.setVisible(False)

    def _activate_entered_key(self) -> bool:
        raw = self.license_key_edit.text().strip()
        if not raw:
            self._show_auth_error("Please enter or paste a valid License Key (generated via License Key Generator).")
            self.license_entry_host.setVisible(True)
            self.license_key_edit.setFocus()
            return False
        try:
            res = self.service.activate_license_key(raw, licensed_to=self.licensed_to_edit.text().strip())
        except ValueError as exc:
            self._show_auth_error(f"License Key Error: {exc}")
            self.license_entry_host.setVisible(True)
            self.license_key_edit.setFocus()
            return False
        self.active_license = res
        self.license_key_edit.setText(normalize_license_key(raw))
        self.auth_error_lbl.setVisible(False)
        self._refresh_license_banner()
        return True

    def _show_auth_error(self, msg: str) -> None:
        self.auth_error_lbl.setText(msg)
        self.auth_error_lbl.setVisible(True)

    def _on_sign_in(self) -> None:
        self.auth_error_lbl.setVisible(False)
        typed_key = self.license_key_edit.text().strip()
        if typed_key:
            if not self._activate_entered_key():
                return
        res, _rec = self.service.get_active_license_status()
        if not res.valid:
            self._show_auth_error(
                "A valid License Key is required before launching. Generate one in License_Key_Generator.exe and paste it above."
            )
            self.license_entry_host.setVisible(True)
            self.license_key_edit.setFocus()
            return

        username = self.username_edit.text().strip()
        password = self.password_edit.text()
        try:
            user = self.service.authenticate_user(username, password)
        except ValueError as exc:
            self._show_auth_error(str(exc))
            self.password_edit.selectAll()
            self.password_edit.setFocus()
            return

        if self.remember_chk.isChecked():
            self.service.set_remembered_username(user["username"])
        self.authenticated_user = user
        self.active_license = res
        self.accept()

    def _on_create_account(self) -> None:
        self.reg_msg_lbl.setVisible(False)
        pw = self.reg_password_edit.text()
        if pw != self.reg_confirm_edit.text():
            self.reg_msg_lbl.setStyleSheet("color: #DC2626; font-weight: 600;")
            self.reg_msg_lbl.setText("Passwords do not match.")
            self.reg_msg_lbl.setVisible(True)
            return
        try:
            user = self.service.register_user(
                username=self.reg_username_edit.text().strip(),
                password=pw,
                display_name=self.reg_display_edit.text().strip(),
                role=self.reg_role_combo.currentText(),
            )
        except ValueError as exc:
            self.reg_msg_lbl.setStyleSheet("color: #DC2626; font-weight: 600;")
            self.reg_msg_lbl.setText(str(exc))
            self.reg_msg_lbl.setVisible(True)
            return
        self.reg_password_edit.clear()
        self.reg_confirm_edit.clear()
        self.username_edit.setText(user["username"])
        self.auth_tabs.setCurrentIndex(0)
        self.password_edit.setFocus()
        self.reg_msg_lbl.setStyleSheet("color: #047857; font-weight: 600;")
        self.reg_msg_lbl.setText(f"Created account '{user['username']}'. Switched to Sign In.")
        self.reg_msg_lbl.setVisible(True)


