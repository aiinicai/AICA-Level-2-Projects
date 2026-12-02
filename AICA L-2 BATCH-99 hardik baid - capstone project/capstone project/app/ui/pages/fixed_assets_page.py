"""Fixed Asset Register & Depreciation Page (Section 10, Note 11 & Note 25)."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QComboBox,
)
from app.models.enums import ASSET_CLASSES
from app.engine.depreciation_engine import calculate_asset_depreciation, compute_note11_schedule
from app.utils.decimal_utils import format_indian_number, to_decimal
from app.ui.context import AppContext


class FixedAssetsPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        hdr = QLabel("Property, Plant and Equipments Register & Depreciation (Note 11 & Note 25)")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        top.addWidget(hdr)
        top.addStretch()

        btn_add = QPushButton("+ Add Asset")
        btn_add.clicked.connect(self._add_row)
        btn_del = QPushButton("Remove Selected")
        btn_del.clicked.connect(self._remove_row)
        btn_calc = QPushButton("Calculate & Save FAR")
        btn_calc.setProperty("primary", "true")
        btn_calc.clicked.connect(self._save_and_calc)
        top.addWidget(btn_add)
        top.addWidget(btn_del)
        top.addWidget(btn_calc)
        layout.addLayout(top)

        self.tbl = QTableWidget(0, 15)
        self.tbl.setHorizontalHeaderLabels([
            "Asset ID", "Description", "Asset Class", "Purchase Date", "Cap. Date",
            "Open GB", "Additions", "Disposals", "Method", "Rate (%)",
            "Open Acc Dep", "CY Dep", "Close Acc Dep", "Close Net Block", "Override Remarks"
        ])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.tbl.setAlternatingRowColors(True)
        layout.addWidget(self.tbl, 1)

        # Capital Work in Progress Table (below PPE table, Note 11)
        cwip_lbl = QLabel("Capital Work in Progress (Note 11)")
        cwip_lbl.setStyleSheet("font-size: 11pt; font-weight: bold; color: #1B2A4A;")
        layout.addWidget(cwip_lbl)

        self.tbl_cwip = QTableWidget(4, 3)
        self.tbl_cwip.setHorizontalHeaderLabels(["Capital Work in Progress", "Current Year", "Previous Year"])
        self.tbl_cwip.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_cwip.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.tbl_cwip.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.tbl_cwip.setColumnWidth(1, 180)
        self.tbl_cwip.setColumnWidth(2, 180)
        self.tbl_cwip.setMaximumHeight(165)
        cwip_rows = [
            "Opening Balance",
            "Add: Additions during the year",
            "Less: Capitalized during the year",
            "Closing Balance",
        ]
        for r, lbl in enumerate(cwip_rows):
            it0 = QTableWidgetItem(lbl)
            from PyQt6.QtCore import Qt
            it0.setFlags(it0.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tbl_cwip.setItem(r, 0, it0)
            self.tbl_cwip.setItem(r, 1, QTableWidgetItem("0.00"))
            self.tbl_cwip.setItem(r, 2, QTableWidgetItem("0.00"))
        layout.addWidget(self.tbl_cwip)

        self.lbl_summary = QLabel("Total Tangible Net Block: 0.00 | Total Intangible Net Block: 0.00 | CY Depreciation: 0.00")
        self.lbl_summary.setStyleSheet("font-weight: bold; padding: 8px; background: #F1F5F9; border-radius: 4px;")
        layout.addWidget(self.lbl_summary)

    def _add_row(self, asset: dict | None = None):
        r = self.tbl.rowCount()
        self.tbl.insertRow(r)
        a = asset or {}
        self.tbl.setItem(r, 0, QTableWidgetItem(a.get("asset_code", f"FA-{r+1:03d}")))
        self.tbl.setItem(r, 1, QTableWidgetItem(a.get("description", "")))

        cb_cls = QComboBox()
        cb_cls.addItems([c[0] for c in ASSET_CLASSES])
        if a.get("asset_class"):
            cb_cls.setCurrentText(a["asset_class"])
        self.tbl.setCellWidget(r, 2, cb_cls)

        self.tbl.setItem(r, 3, QTableWidgetItem(a.get("purchase_date", "")))
        self.tbl.setItem(r, 4, QTableWidgetItem(a.get("capitalisation_date", "")))
        self.tbl.setItem(r, 5, QTableWidgetItem(str(a.get("opening_gross_block", "0.00"))))
        self.tbl.setItem(r, 6, QTableWidgetItem(str(a.get("additions", "0.00"))))
        self.tbl.setItem(r, 7, QTableWidgetItem(str(a.get("disposals", "0.00"))))

        cb_m = QComboBox()
        cb_m.addItems(["WDV", "SLM"])
        if a.get("dep_method"):
            cb_m.setCurrentText(a["dep_method"])
        self.tbl.setCellWidget(r, 8, cb_m)

        self.tbl.setItem(r, 9, QTableWidgetItem(str(a.get("dep_rate", "15.00"))))
        self.tbl.setItem(r, 10, QTableWidgetItem(str(a.get("opening_acc_dep", "0.00"))))
        self.tbl.setItem(r, 11, QTableWidgetItem(str(a.get("current_year_dep", "0.00"))))
        self.tbl.setItem(r, 12, QTableWidgetItem(str(a.get("closing_acc_dep", "0.00"))))
        self.tbl.setItem(r, 13, QTableWidgetItem(str(a.get("closing_net_block", "0.00"))))
        self.tbl.setItem(r, 14, QTableWidgetItem(a.get("override_remarks", "")))

    def _remove_row(self):
        row = self.tbl.currentRow()
        if row >= 0:
            self.tbl.removeRow(row)

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        assets = self.ctx.repo.get_fixed_assets(fy_id)
        self.tbl.setRowCount(0)
        for a in assets:
            self._add_row(a)
        cwip = self.ctx.repo.get_cwip_schedule(fy_id)
        cwip_keys = [
            ("opening_cy", "opening_py"),
            ("additions_cy", "additions_py"),
            ("capitalized_cy", "capitalized_py"),
            ("closing_cy", "closing_py"),
        ]
        for r, (k_cy, k_py) in enumerate(cwip_keys):
            self.tbl_cwip.item(r, 1).setText(str(cwip.get(k_cy, "0.00")))
            self.tbl_cwip.item(r, 2).setText(str(cwip.get(k_py, "0.00")))
        self._update_summary(assets)

    def _update_summary(self, assets: list[dict]):
        s = compute_note11_schedule(assets)
        self.lbl_summary.setText(
            f"Tangible Net Block: {format_indian_number(s['tangible_totals']['closing_net_block'])} | "
            f"Intangible Net Block: {format_indian_number(s['intangible_totals']['closing_net_block'])} | "
            f"Total CY Depreciation (Note 25): {format_indian_number(s['total_depreciation'])}"
        )

    def _save_and_calc(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Open a project first.")
            return
        nature_map = dict(ASSET_CLASSES)
        assets = []
        for r in range(self.tbl.rowCount()):
            cls_name = self.tbl.cellWidget(r, 2).currentText()
            method = self.tbl.cellWidget(r, 8).currentText()
            rem = self.tbl.item(r, 14).text().strip()
            raw = {
                "asset_code": self.tbl.item(r, 0).text().strip(),
                "description": self.tbl.item(r, 1).text().strip() or cls_name,
                "asset_class": cls_name,
                "asset_nature": nature_map.get(cls_name, "Tangible"),
                "purchase_date": self.tbl.item(r, 3).text().strip(),
                "capitalisation_date": self.tbl.item(r, 4).text().strip(),
                "opening_gross_block": self.tbl.item(r, 5).text().strip(),
                "additions": self.tbl.item(r, 6).text().strip(),
                "disposals": self.tbl.item(r, 7).text().strip(),
                "dep_method": method,
                "dep_rate": self.tbl.item(r, 9).text().strip(),
                "opening_acc_dep": self.tbl.item(r, 10).text().strip(),
                "current_year_dep": self.tbl.item(r, 11).text().strip(),
                "is_manual_override": bool(rem),
                "override_remarks": rem,
            }
            calc = calculate_asset_depreciation(raw)
            raw["current_year_dep"] = str(calc["current_year_dep"])
            raw["closing_acc_dep"] = str(calc["closing_acc_dep"])
            raw["closing_net_block"] = str(calc["closing_net_block"])
            self.tbl.item(r, 11).setText(raw["current_year_dep"])
            self.tbl.item(r, 12).setText(raw["closing_acc_dep"])
            self.tbl.item(r, 13).setText(raw["closing_net_block"])
            assets.append(raw)

        self.ctx.repo.replace_fixed_assets(fy_id, assets)

        op_cy = to_decimal(self.tbl_cwip.item(0, 1).text())
        ad_cy = to_decimal(self.tbl_cwip.item(1, 1).text())
        cp_cy = to_decimal(self.tbl_cwip.item(2, 1).text())
        cl_cy = op_cy + ad_cy - cp_cy
        op_py = to_decimal(self.tbl_cwip.item(0, 2).text())
        ad_py = to_decimal(self.tbl_cwip.item(1, 2).text())
        cp_py = to_decimal(self.tbl_cwip.item(2, 2).text())
        cl_py = op_py + ad_py - cp_py
        self.tbl_cwip.item(3, 1).setText(str(cl_cy))
        self.tbl_cwip.item(3, 2).setText(str(cl_py))
        self.ctx.repo.save_cwip_schedule(fy_id, {
            "opening_cy": str(op_cy), "additions_cy": str(ad_cy), "capitalized_cy": str(cp_cy), "closing_cy": str(cl_cy),
            "opening_py": str(op_py), "additions_py": str(ad_py), "capitalized_py": str(cp_py), "closing_py": str(cl_py),
        })

        self._update_summary(assets)
        QMessageBox.information(self, "Calculated & Saved", "Property, Plant and Equipments Register & Depreciation updated.")
