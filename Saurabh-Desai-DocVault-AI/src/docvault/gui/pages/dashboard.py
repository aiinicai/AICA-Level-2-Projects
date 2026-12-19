from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QListWidget, QPushButton

from ...core.monitor import EVENT_LABELS
from ...core.stats import category_counts, dashboard_stats, exception_status, folder_storage
from ...util import human_size
from ..widgets import BarChart, Card, DataTable, DonutChart, StatCard, banner
from . import Page


class DashboardPage(Page):
    title = "Dashboard"
    subtitle = "Live overview derived from the local database"

    def __init__(self, main):
        super().__init__(main)
        top = QHBoxLayout()
        top.addWidget(banner("<b>Local processing only.</b> Documents, metadata and the classification model stay on this "
                             "computer. No cloud service or external API is used. All figures below are read from the "
                             "local database."), 1)
        demo_btn = QPushButton("Demonstration Mode…")
        demo_btn.setObjectName("Primary")
        demo_btn.clicked.connect(main.open_demo)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        top.addWidget(demo_btn)
        top.addWidget(refresh)
        self.lay.addLayout(top)
        grid = QGridLayout()
        grid.setSpacing(10)
        specs = [("documents", "Total documents indexed", "accent"), ("storage", "Total storage size", "accent"),
                 ("folders_registered", "Folders registered", "accent"), ("folders_monitored", "Folders actively monitored", "success"),
                 ("duplicates", "Duplicate documents", "warning"), ("classified", "Classified documents", "success"),
                 ("unclassified", "Unclassified documents", "warning"), ("pending_review", "Pending review items", "warning"),
                 ("organised", "Documents organised", "success"), ("integrity_alerts", "Integrity alerts (unacknowledged)", "danger"),
                 ("monitoring", "Monitoring status", "accent"), ("last_backup", "Last successful backup", "accent")]
        self.cards = {}
        for i, (key, label, acc) in enumerate(specs):
            c = StatCard(label, acc)
            self.cards[key] = c
            grid.addWidget(c, i // 6, i % 6)
        self.lay.addLayout(grid)
        charts = QHBoxLayout()
        self.cat_chart = BarChart("Document categories")
        self.folder_chart = BarChart("Folder-wise storage", fmt=human_size)
        self.exc_chart = DonutChart("Exception status")
        for ch in (self.cat_chart, self.folder_chart, self.exc_chart):
            card = Card()
            card.lay.addWidget(ch)
            charts.addWidget(card, 1)
        self.lay.addLayout(charts)
        bottom = QHBoxLayout()
        c1 = Card()
        c1.lay.addWidget(QLabel("<b>Recent audit sessions</b>"))
        self.sessions = DataTable("Audit sessions", "No audits yet. Open the Audit screen or Demonstration Mode.",
                                  show_search=False)
        c1.lay.addWidget(self.sessions)
        c2 = Card()
        c2.lay.addWidget(QLabel("<b>Monitoring activity feed</b>"))
        self.feed = QListWidget()
        self.feed.setMinimumHeight(240)
        c2.lay.addWidget(self.feed)
        bottom.addWidget(c1, 3)
        bottom.addWidget(c2, 2)
        self.lay.addLayout(bottom)

    def refresh(self):
        db = self.ctx.db
        s = dashboard_stats(db)
        self.cards["documents"].set(s["documents"])
        self.cards["storage"].set(human_size(s["storage"]))
        self.cards["folders_registered"].set(s["folders_registered"])
        self.cards["folders_monitored"].set(s["folders_monitored"])
        self.cards["duplicates"].set(f"{s['duplicates']} ({s['duplicate_groups']} groups)")
        self.cards["classified"].set(s["classified"])
        self.cards["unclassified"].set(s["unclassified"])
        self.cards["pending_review"].set(s["pending_review"])
        self.cards["organised"].set(s["organised"])
        self.cards["integrity_alerts"].set(s["integrity_alerts"], "danger" if s["integrity_alerts"] else "success")
        mon = self.ctx.monitor.status()["state"] if self.ctx.monitor else "stopped"
        self.cards["monitoring"].set(mon.title(), {"running": "success", "paused": "warning"}.get(mon, "muted"))
        lb = s["last_backup"]
        self.cards["last_backup"].set(lb[:16].replace("T", " ") if lb else "Never", "accent" if lb else "danger")
        self.cat_chart.set_data(category_counts(db))
        self.folder_chart.set_data(folder_storage(db))
        self.exc_chart.set_data(exception_status(db))
        rows = db.query("SELECT * FROM audit_sessions ORDER BY id DESC LIMIT 15")
        self.sessions.set_rows(["#", "Started", "Source folder", "Status", "Files", "Size", "Duplicates", "Findings"],
                               [[r["id"], r["started_at"][:19].replace("T", " "), r["source_folder"], r["status"],
                                 r["files_scanned"], human_size(r["total_size"]), r["duplicates"], r["findings"]] for r in rows],
                               keys=[r["id"] for r in rows], status_cols=["Status"])
        self.feed.clear()
        for e in db.query("SELECT e.*, f.name fname FROM monitoring_events e LEFT JOIN registered_folders f ON f.id=e.folder_id "
                          "ORDER BY e.id DESC LIMIT 40"):
            label = EVENT_LABELS.get(e["event_type"], e["event_type"])
            path = (e["path"] or "").split("\\")[-1]
            self.feed.addItem(f"{e['detected_at'][11:19]}  {'⚠ ' if e['is_alert'] else ''}{label}  {path}  {('· ' + e['fname']) if e['fname'] else ''}")
        if self.feed.count() == 0:
            self.feed.addItem("No monitoring activity yet. Register a folder on the Continuous Monitor screen.")
