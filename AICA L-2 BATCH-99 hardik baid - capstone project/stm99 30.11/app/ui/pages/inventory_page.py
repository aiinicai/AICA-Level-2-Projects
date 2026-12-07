"""Inventory Management Page (Section 8)."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox, QComboBox,
)
from app.engine.inventory_engine import INVENTORY_CATEGORIES, compute_inventory_summary
from app.utils.decimal_utils import format_indian_number
from app.ui.context import AppContext


class InventoryPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        top = QHBoxLayout()
        hdr = QLabel("Inventory Management (Notes 15, 21 & 22)")
        hdr.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1B2A4A;")
        top.addWidget(hdr)
        top.addStretch()
        btn_save = QPushButton("Save & Recalculate Inventory")
        btn_save.setProperty("primary", "true")
        btn_save.clicked.connect(self._save)
        top.addWidget(btn_save)
        layout.addLayout(top)

        self.tbl = QTableWidget(len(INVENTORY_CATEGORIES), 12)
        self.tbl.setHorizontalHeaderLabels([
            "Category", "Opening", "Purchases", "Closing (CY)", "Closing (PY)",
            "Qty", "Rate", "Valuation Method", "Goods in Transit",
            "Obsolete", "Slow-moving", "Write-down Prov."
        ])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.tbl.setAlternatingRowColors(True)
        for r, cat in enumerate(INVENTORY_CATEGORIES):
            self.tbl.setItem(r, 0, QTableWidgetItem(cat))
            for c in (1, 2, 3, 4, 5, 6, 8, 9, 10, 11):
                self.tbl.setItem(r, c, QTableWidgetItem("0.00"))
            cb = QComboBox()
            cb.addItems(["Lower of Cost and NRV", "Cost", "Net Realisable Value"])
            self.tbl.setCellWidget(r, 7, cb)
        layout.addWidget(self.tbl, 1)

        self.lbl_summary = QLabel("Cost of Material Consumed: 0.00 | Changes in Inventories: 0.00 | Closing Stock (Note 15): 0.00")
        self.lbl_summary.setStyleSheet("font-weight: bold; padding: 8px; background: #F1F5F9; border-radius: 4px;")
        layout.addWidget(self.lbl_summary)

    def refresh(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            return
        items = {it["category"]: it for it in self.ctx.repo.get_inventory_items(fy_id)}
        for r, cat in enumerate(INVENTORY_CATEGORIES):
            it = items.get(cat, {})
            vals = {
                1: it.get("opening_value", "0.00"),
                2: it.get("purchases_value", "0.00"),
                3: it.get("closing_value", "0.00"),
                4: it.get("prev_closing_value", "0.00"),
                5: it.get("quantity", "0.00"),
                6: it.get("rate", "0.00"),
                8: it.get("goods_in_transit", "0.00"),
                9: it.get("obsolete_inventory", "0.00"),
                10: it.get("slow_moving_inventory", "0.00"),
                11: it.get("write_down_provision", "0.00"),
            }
            for c, v in vals.items():
                self.tbl.setItem(r, c, QTableWidgetItem(str(v)))
            cb = self.tbl.cellWidget(r, 7)
            if cb and it.get("valuation_method"):
                cb.setCurrentText(it["valuation_method"])
        self._update_summary(list(items.values()))

    def _collect_rows(self) -> list[dict]:
        rows = []
        for r, cat in enumerate(INVENTORY_CATEGORIES):
            cb = self.tbl.cellWidget(r, 7)
            rows.append({
                "category": cat,
                "opening_value": self.tbl.item(r, 1).text(),
                "purchases_value": self.tbl.item(r, 2).text(),
                "closing_value": self.tbl.item(r, 3).text(),
                "prev_closing_value": self.tbl.item(r, 4).text(),
                "quantity": self.tbl.item(r, 5).text(),
                "rate": self.tbl.item(r, 6).text(),
                "valuation_method": cb.currentText() if cb else "Lower of Cost and NRV",
                "goods_in_transit": self.tbl.item(r, 8).text(),
                "obsolete_inventory": self.tbl.item(r, 9).text(),
                "slow_moving_inventory": self.tbl.item(r, 10).text(),
                "write_down_provision": self.tbl.item(r, 11).text(),
            })
        return rows

    def _update_summary(self, rows: list[dict]):
        s = compute_inventory_summary(rows)
        self.lbl_summary.setText(
            f"Cost of Material Consumed (Note 21): {format_indian_number(s['total_material_consumed_cy'])} | "
            f"Changes in Inventories (Note 22): {format_indian_number(s['total_changes_cy'])} | "
            f"Closing Stock (Note 15): {format_indian_number(s['total_closing_cy'])}"
        )

    def _save(self):
        fy_id = self.ctx.active_fy_id
        if not fy_id:
            QMessageBox.warning(self, "No Project", "Open a project first.")
            return
        rows = self._collect_rows()
        self.ctx.repo.upsert_inventory_items(fy_id, rows)
        self._update_summary(rows)
        QMessageBox.information(self, "Saved", "Inventory figures saved and recalculated.")
