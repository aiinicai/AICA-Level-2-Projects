"""Standalone License Key Generator Software for GSTR-1 & TallyPrime Pipeline.

Enforces the non-repeat window so newly generated keys never duplicate any of
the previous 24 (or historic) generated keys, backed by persistent SQLite storage.
"""

from __future__ import annotations

import os
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from bootstrap import ensure_required_libraries

ensure_required_libraries()

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from config import get_asset_path
from logic.licensing import (
    NON_REPEAT_WINDOW,
    PLAN_SPECS,
    generate_unique_license_key,
    normalize_license_key,
    validate_license_key,
)
from ui_theme import DARK_QSS, LIGHT_QSS, _detect_system_dark_mode, build_palette


def default_license_history_db() -> Path:
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local_app) / "GSTR1_License_Generator" / "issued_keys.db"


class LicenseHistoryStore:
    """Persistent SQLite registry preventing collisions with previous 24+ keys."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path else default_license_history_db()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS issued_license_keys (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    license_key     TEXT NOT NULL UNIQUE,
                    plan_code       TEXT NOT NULL,
                    plan_name       TEXT NOT NULL,
                    validity_days   INTEGER NOT NULL,
                    client_name     TEXT NOT NULL DEFAULT '',
                    issued_date     TEXT NOT NULL,
                    expiry_date     TEXT NOT NULL,
                    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
                )
                """
            )

    def last_n_keys(self, n: int = NON_REPEAT_WINDOW) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT license_key FROM issued_license_keys ORDER BY id DESC LIMIT ?",
                (int(n),),
            ).fetchall()
        return [str(r["license_key"]) for r in reversed(rows)]

    def all_keys(self) -> set[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT license_key FROM issued_license_keys").fetchall()
        return {str(r["license_key"]) for r in rows}

    def list_issued(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM issued_license_keys ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    def issue_key(
        self,
        plan: str = "STANDARD",
        validity_days: int | None = None,
        client_name: str = "",
        candidate_nonces=None,
    ) -> dict[str, Any]:
        recent_24 = self.last_n_keys(NON_REPEAT_WINDOW)
        existing_all = self.all_keys()
        new_key = generate_unique_license_key(
            plan=plan,
            validity_days=validity_days,
            recent_keys=recent_24,
            exclude_keys=existing_all,
            candidate_nonces=candidate_nonces,
        )
        if new_key in recent_24:
            raise RuntimeError("Non-repeat window violation detected in previous 24 keys.")

        meta = validate_license_key(new_key)
        days_val = 0 if meta.expiry_date == "LIFETIME" else int(validity_days if validity_days is not None else PLAN_SPECS[meta.plan_code][2])
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO issued_license_keys (
                    license_key, plan_code, plan_name, validity_days, client_name, issued_date, expiry_date
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_key,
                    meta.plan_code,
                    meta.plan_name,
                    days_val,
                    client_name.strip(),
                    meta.issued_date,
                    meta.expiry_date,
                ),
            )
            conn.commit()
            row_id = int(cur.lastrowid)
        return {
            "id": row_id,
            "license_key": new_key,
            "plan_code": meta.plan_code,
            "plan_name": meta.plan_name,
            "validity_days": days_val,
            "client_name": client_name.strip(),
            "issued_date": meta.issued_date,
            "expiry_date": meta.expiry_date,
        }


class LicenseGeneratorWindow(QMainWindow):
    """GUI for generating and tracking non-repeating client license keys."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        super().__init__()
        self.store = LicenseHistoryStore(db_path)
        self.dark_mode = _detect_system_dark_mode()

        self.setWindowTitle("License Key Generator — GSTR-1 & TallyPrime Pipeline")
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        ico_path = get_asset_path("license_tool_icon.png")
        if ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        if avail is not None:
            w = min(920, avail.width() - 32)
            h = min(680, avail.height() - 48)
            self.resize(w, h)
            self.setMinimumSize(min(740, avail.width() - 32), min(520, avail.height() - 48))
            self.move(
                avail.x() + max(0, (avail.width() - w) // 2),
                avail.y() + max(0, (avail.height() - h) // 2),
            )
        else:
            self.resize(920, 680)

        self._build_ui()
        self._apply_theme(self.dark_mode)
        self._refresh_history()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # Header
        hdr = QFrame()
        hdr.setStyleSheet("background-color: #064E3B; border-radius: 8px;")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(12, 8, 12, 8)
        icon_lbl = QLabel()
        ico_path = get_asset_path("license_tool_icon.png")
        if ico_path.exists():
            icon_lbl.setPixmap(
                QPixmap(str(ico_path)).scaled(
                    40, 40, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )
        hdr_lay.addWidget(icon_lbl)
        t_col = QVBoxLayout()
        t_col.setSpacing(1)
        t_title = QLabel("GSTR-1 & TallyPrime — License Key Generator")
        t_title.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        t_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        t_sub = QLabel(f"Signed Offline Keys • Zero-Collision Guard Across Previous {NON_REPEAT_WINDOW} Keys")
        t_sub.setStyleSheet("color: #A7F3D0; font-size: 10px; background: transparent;")
        t_col.addWidget(t_title)
        t_col.addWidget(t_sub)
        hdr_lay.addLayout(t_col, 1)
        self.theme_btn = QPushButton("🌙")
        self.theme_btn.setObjectName("themeBtn")
        self.theme_btn.setFixedSize(32, 28)
        self.theme_btn.clicked.connect(lambda: self._apply_theme(not self.dark_mode))
        hdr_lay.addWidget(self.theme_btn)
        root.addWidget(hdr)

        # Generator + Verifier row
        top_split = QHBoxLayout()
        top_split.setSpacing(10)

        gen_box = QGroupBox("Generate New License Key")
        gen_form = QFormLayout(gen_box)
        gen_form.setSpacing(8)
        self.client_name_edit = QLineEdit()
        self.client_name_edit.setPlaceholderText("e.g. Aksha Moneyworks4u Pvt Ltd")
        self.plan_combo = QComboBox()
        for key, (_code, label, _days) in PLAN_SPECS.items():
            self.plan_combo.addItem(label, key)
        self.plan_combo.setCurrentIndex(1)  # STANDARD
        self.plan_combo.currentIndexChanged.connect(self._on_plan_changed)
        self.days_spin = QSpinBox()
        self.days_spin.setRange(1, 3650)
        self.days_spin.setValue(365)
        self.batch_spin = QSpinBox()
        self.batch_spin.setRange(1, 10)
        self.batch_spin.setValue(1)

        gen_btn_row = QHBoxLayout()
        self.generate_btn = QPushButton("Generate License Key")
        self.generate_btn.setObjectName("successBtn")
        self.generate_btn.clicked.connect(self._on_generate)
        self.copy_btn = QPushButton("Copy Latest Key")
        self.copy_btn.setObjectName("secondaryBtn")
        self.copy_btn.clicked.connect(self._copy_latest)
        gen_btn_row.addWidget(self.generate_btn)
        gen_btn_row.addWidget(self.copy_btn)

        self.generated_key_edit = QLineEdit()
        self.generated_key_edit.setReadOnly(True)
        self.generated_key_edit.setFont(QFont("Consolas", 11, QFont.Weight.Bold))
        self.generated_key_edit.setPlaceholderText("GSTR-XXXXXX-XXXXXX-XXXXXX-XXXXXX")

        self.guard_status_lbl = QLabel(f"Non-repeat window: Last {NON_REPEAT_WINDOW} keys protected")
        self.guard_status_lbl.setStyleSheet("color: #10B981; font-weight: 600;")

        gen_form.addRow("Client / Firm:", self.client_name_edit)
        gen_form.addRow("Edition Plan:", self.plan_combo)
        gen_form.addRow("Validity (Days):", self.days_spin)
        gen_form.addRow("Keys to Issue:", self.batch_spin)
        gen_form.addRow("", gen_btn_row)
        gen_form.addRow("Issued Key:", self.generated_key_edit)
        gen_form.addRow("Guard Check:", self.guard_status_lbl)
        top_split.addWidget(gen_box, 3)

        ver_box = QGroupBox("Verify Existing Key")
        ver_lay = QVBoxLayout(ver_box)
        self.verify_input_edit = QLineEdit()
        self.verify_input_edit.setFont(QFont("Consolas", 10))
        self.verify_input_edit.setPlaceholderText("Paste GSTR-XXXXXX-... key to verify")
        self.verify_btn = QPushButton("Verify Key")
        self.verify_btn.clicked.connect(self._on_verify)
        self.verify_result_lbl = QLabel("Paste any key to check cryptographic validity & expiry.")
        self.verify_result_lbl.setWordWrap(True)
        ver_lay.addWidget(self.verify_input_edit)
        ver_lay.addWidget(self.verify_btn)
        ver_lay.addWidget(self.verify_result_lbl, 1)
        top_split.addWidget(ver_box, 2)
        root.addLayout(top_split)

        # History table
        hist_box = QGroupBox(f"Issued Key History (Last {NON_REPEAT_WINDOW} Keys Strictly Non-Repeatable)")
        hist_lay = QVBoxLayout(hist_box)
        h_top = QHBoxLayout()
        self.history_count_lbl = QLabel("0 issued keys")
        self.copy_selected_btn = QPushButton("Copy Selected Row Key")
        self.copy_selected_btn.setObjectName("secondaryBtn")
        self.copy_selected_btn.clicked.connect(self._copy_selected_row)
        h_top.addWidget(self.history_count_lbl, 1)
        h_top.addWidget(self.copy_selected_btn)
        hist_lay.addLayout(h_top)

        self.history_table = QTableWidget(0, 7)
        self.history_table.setHorizontalHeaderLabels(
            ["#", "License Key", "Plan", "Validity", "Client / Firm", "Issued Date", "24-Key Guard"]
        )
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setAlternatingRowColors(True)
        hdr_view = self.history_table.horizontalHeader()
        hdr_view.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hdr_view.setStretchLastSection(True)
        hist_lay.addWidget(self.history_table, 1)
        root.addWidget(hist_box, 1)

    def _apply_theme(self, dark_mode: bool) -> None:
        self.dark_mode = dark_mode
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setStyle("Fusion")
            app.setPalette(build_palette(dark_mode))
            app.setStyleSheet(DARK_QSS if dark_mode else LIGHT_QSS)
        self.theme_btn.setText("☀" if dark_mode else "🌙")

    def _on_plan_changed(self) -> None:
        plan_code = str(self.plan_combo.currentData() or "STANDARD")
        _code, _label, default_days = PLAN_SPECS[plan_code]
        if plan_code == "LIFETIME":
            self.days_spin.setEnabled(False)
            self.days_spin.setValue(3650)
        else:
            self.days_spin.setEnabled(True)
            self.days_spin.setValue(default_days)

    def _on_generate(self) -> None:
        plan_code = str(self.plan_combo.currentData() or "STANDARD")
        days = 0 if plan_code == "LIFETIME" else int(self.days_spin.value())
        client = self.client_name_edit.text().strip()
        count = int(self.batch_spin.value())

        issued_records = []
        for _ in range(count):
            rec = self.store.issue_key(plan=plan_code, validity_days=days, client_name=client)
            issued_records.append(rec)

        latest = issued_records[-1]["license_key"]
        self.generated_key_edit.setText(latest)
        self.verify_input_edit.setText(latest)
        self._on_verify()
        win_cnt = len(self.store.last_n_keys(NON_REPEAT_WINDOW))
        self.guard_status_lbl.setText(
            f"Generated {len(issued_records)} unique key(s) • 0 repeats across last {win_cnt}/{NON_REPEAT_WINDOW} keys"
        )
        self._refresh_history()

    def _copy_latest(self) -> None:
        txt = self.generated_key_edit.text().strip()
        if txt:
            QApplication.clipboard().setText(txt)
            self.guard_status_lbl.setText(f"Copied {txt} to clipboard!")

    def _copy_selected_row(self) -> None:
        row = self.history_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select Row", "Select a key row in the history table first.")
            return
        it = self.history_table.item(row, 1)
        if it:
            QApplication.clipboard().setText(it.text().strip())
            self.guard_status_lbl.setText(f"Copied {it.text().strip()} to clipboard!")

    def _on_verify(self) -> None:
        raw = self.verify_input_edit.text().strip()
        if not raw:
            self.verify_result_lbl.setText("Enter a license key first.")
            return
        res = validate_license_key(normalize_license_key(raw))
        if res.valid:
            self.verify_result_lbl.setStyleSheet("color: #10B981; font-weight: 600;")
            self.verify_result_lbl.setText(
                f"VALID KEY\nPlan: {res.plan_name}\nIssued: {res.issued_date}\nExpiry: {res.expiry_date}\n{res.reason}"
            )
        else:
            self.verify_result_lbl.setStyleSheet("color: #EF4444; font-weight: 600;")
            self.verify_result_lbl.setText(f"{res.status}: {res.reason}")

    def _refresh_history(self) -> None:
        rows = self.store.list_issued(limit=150)
        self.history_count_lbl.setText(
            f"{len(rows)} issued key(s) stored • Top {NON_REPEAT_WINDOW} locked in non-repeat window"
        )
        self.history_table.setRowCount(len(rows))
        for r_idx, rec in enumerate(rows):
            in_guard = "Protected (Last 24)" if r_idx < NON_REPEAT_WINDOW else "Historic"
            val_str = "Lifetime" if int(rec["validity_days"]) == 0 else f"{rec['validity_days']} d ({rec['expiry_date']})"
            vals = [
                str(rec["id"]),
                rec["license_key"],
                rec["plan_code"],
                val_str,
                rec["client_name"] or "-",
                rec["issued_date"],
                in_guard,
            ]
            for c_idx, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if c_idx == 1:
                    it.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
                self.history_table.setItem(r_idx, c_idx, it)
        self.history_table.resizeColumnsToContents()


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AICA.GSTR1.LicenseKeyGenerator.1.0")
        except Exception:
            pass


def main() -> int:
    _set_windows_app_id()
    app = QApplication(sys.argv)
    app.setApplicationName("License Key Generator")
    ico_path = get_asset_path("license_tool_icon.png")
    if ico_path.exists():
        app.setWindowIcon(QIcon(str(ico_path)))
    win = LicenseGeneratorWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
