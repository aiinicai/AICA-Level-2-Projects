"""Main Dashboard Page (Section 4)."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPainter, QColor, QFont
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton,
)
from app.ui.context import AppContext


class ProjectSummaryChart(QWidget):
    """Lightweight native PyQt6 bar chart for dashboard project metrics."""

    def __init__(self):
        super().__init__()
        self._data: list[tuple[str, int]] = [
            ("Clients", 0), ("Active", 0), ("Done", 0), ("Pending", 0)
        ]
        self.setMinimumHeight(190)

    def set_data(self, data: list[tuple[str, int]]):
        self._data = data
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#FFFFFF"))
        w, h = self.width(), self.height()
        pad_l, pad_r, pad_t, pad_b = 30, 16, 20, 32
        plot_w = max(1, w - pad_l - pad_r)
        plot_h = max(1, h - pad_t - pad_b)
        max_v = max([v for _, v in self._data] + [1])

        p.setPen(QColor("#CBD5E1"))
        p.drawLine(pad_l, pad_t + plot_h, pad_l + plot_w, pad_t + plot_h)

        n = len(self._data)
        slot_w = plot_w / max(1, n)
        bar_w = min(44, slot_w * 0.55)
        colors = ["#2563EB", "#0284C7", "#16A34A", "#D97706"]
        p.setFont(QFont("Segoe UI", 8))

        for i, (lbl, val) in enumerate(self._data):
            bh = int((val / max_v) * (plot_h - 16))
            x = int(pad_l + i * slot_w + (slot_w - bar_w) / 2)
            y = pad_t + plot_h - bh
            p.fillRect(x, y, int(bar_w), bh, QColor(colors[i % len(colors)]))
            p.setPen(QColor("#0F172A"))
            p.drawText(x, y - 16, int(bar_w), 14, Qt.AlignmentFlag.AlignCenter, str(val))
            p.drawText(int(pad_l + i * slot_w), pad_t + plot_h + 6, int(slot_w), 20, Qt.AlignmentFlag.AlignCenter, lbl)


class DashboardPage(QWidget):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        top_row = QHBoxLayout()
        title = QLabel("Dashboard Overview")
        title.setStyleSheet("font-size: 15pt; font-weight: bold; color: #1B2A4A;")
        top_row.addWidget(title)
        top_row.addStretch()

        btn_new = QPushButton("+ New Client / Project")
        btn_new.setProperty("primary", "true")
        btn_new.clicked.connect(lambda: self.ctx.navigate_to and self.ctx.navigate_to("client_master"))
        top_row.addWidget(btn_new)

        btn_refresh = QPushButton("Refresh")
        btn_refresh.clicked.connect(self.refresh)
        top_row.addWidget(btn_refresh)
        layout.addLayout(top_row)

        # KPI Cards
        kpi_row = QHBoxLayout()
        self.kpi_labels: dict[str, QLabel] = {}
        cards = [
            ("total_clients", "Total Clients"),
            ("active_projects", "Active Financial Statement Projects"),
            ("completed_projects", "Completed Financial Statements"),
            ("pending_reviews", "Pending Reviews"),
            ("last_working", "Last Working Project"),
        ]
        for key, caption in cards:
            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            val_lbl = QLabel("0")
            val_lbl.setObjectName("KpiValue")
            if key == "last_working":
                val_lbl.setStyleSheet("font-size: 11pt; font-weight: bold; color: #1B2A4A;")
                val_lbl.setWordWrap(True)
            cap_lbl = QLabel(caption)
            cap_lbl.setObjectName("KpiLabel")
            cl.addWidget(val_lbl)
            cl.addWidget(cap_lbl)
            kpi_row.addWidget(card)
            self.kpi_labels[key] = val_lbl
        layout.addLayout(kpi_row)

        # Chart + Recent Projects Split
        mid_row = QHBoxLayout()

        # Native PyQt6 Summary Chart
        chart_card = QFrame()
        chart_card.setObjectName("Card")
        chart_lay = QVBoxLayout(chart_card)
        chart_lbl = QLabel("Project Status Summary")
        chart_lbl.setStyleSheet("font-weight: bold; color: #1B2A4A;")
        chart_lay.addWidget(chart_lbl)
        self.plot = ProjectSummaryChart()
        chart_lay.addWidget(self.plot)
        chart_card.setMaximumWidth(360)
        mid_row.addWidget(chart_card)

        # Recent Projects Table
        proj_card = QFrame()
        proj_card.setObjectName("Card")
        proj_lay = QVBoxLayout(proj_card)
        proj_hdr = QLabel("Recent Financial Statement Projects (Double-click to open)")
        proj_hdr.setStyleSheet("font-weight: bold; color: #1B2A4A;")
        proj_lay.addWidget(proj_hdr)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels([
            "Client Name", "Entity Type", "Financial Year",
            "Trial Balance", "Mapping Status", "FS Status",
            "Last Modified", "Action",
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.cellDoubleClicked.connect(self._on_row_double_click)
        proj_lay.addWidget(self.table)
        mid_row.addWidget(proj_card, 1)

        layout.addLayout(mid_row, 1)

    def refresh(self):
        stats = self.ctx.repo.get_dashboard_stats()
        for k, lbl in self.kpi_labels.items():
            lbl.setText(str(stats.get(k, 0)))

        # Update summary chart
        self.plot.set_data([
            ("Clients", stats["total_clients"]),
            ("Active", stats["active_projects"]),
            ("Done", stats["completed_projects"]),
            ("Pending", stats["pending_reviews"]),
        ])

        projects = stats["recent_projects"]
        self.table.setRowCount(len(projects))
        for r, p in enumerate(projects):
            self.table.setItem(r, 0, QTableWidgetItem(p["client_name"]))
            self.table.setItem(r, 1, QTableWidgetItem(p["entity_type"]))
            self.table.setItem(r, 2, QTableWidgetItem(p["fy_label"]))
            self.table.setItem(r, 3, QTableWidgetItem(p["tb_status"]))
            self.table.setItem(r, 4, QTableWidgetItem(p["mapping_status"]))
            self.table.setItem(r, 5, QTableWidgetItem(p["fs_status"]))
            self.table.setItem(r, 6, QTableWidgetItem(p["updated_at"]))

            btn_open = QPushButton("Open")
            btn_open.setProperty("primary", "true")
            cid, fid = p["client_id"], p["fy_id"]
            btn_open.clicked.connect(lambda _, c=cid, f=fid: self._open_project(c, f))
            self.table.setCellWidget(r, 7, btn_open)

        self._projects = projects

    def _on_row_double_click(self, row: int, _col: int):
        if hasattr(self, "_projects") and 0 <= row < len(self._projects):
            p = self._projects[row]
            self._open_project(p["client_id"], p["fy_id"])

    def _open_project(self, client_id: int, fy_id: int):
        self.ctx.set_active_project(client_id, fy_id)
        if self.ctx.navigate_to:
            self.ctx.navigate_to("entity_info")
