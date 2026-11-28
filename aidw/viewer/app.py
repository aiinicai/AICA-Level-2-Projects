"""Administrator viewer: activity timeline, application time, events, alerts and
a screenshot browser.   Start with:  run.bat viewer

Read-only: it never changes recordings. Opening it is written to the audit log.
On Windows it requires Administrator rights (employees must not browse each
other's screenshots).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QInputDialog, QPlainTextEdit, QAbstractItemView, QApplication, QCheckBox, QComboBox,
                               QDateEdit, QHBoxLayout, QHeaderView, QLabel, QMainWindow,
                               QMessageBox, QPushButton, QSlider, QSplitter, QTableWidget,
                               QScrollArea, QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from .. import __version__
from ..audit import log_action
from ..config import Config
from ..db import connect
from .. import automation, dashboard, discovery, docgen, optimize, performance as perf, perf_report, screens
from ..paths import Paths
from . import queries as q

ALL_USERS = "(all users)"
SEVERITY_COLOR = {"critical": "#f8d7da", "warning": "#fff3cd", "info": "#e7f1ff"}


BLUE, BLUE_DARK, BLUE_LIGHT, INK, BORDER = "#1F5FBF", "#0F3D8C", "#EAF2FF", "#1B2A41", "#C9D8F0"
CREDIT = "Built by CA Sandeep Goenka  |  Contact: 9438035090"

THEME_QSS = f"""
* {{ font-family: "Segoe UI", "Inter", "Open Sans", Arial; font-size: 13px; color: {INK}; }}
QMainWindow, QDialog {{ background: #FFFFFF; }}
QWidget#banner {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {BLUE_DARK}, stop:1 {BLUE}); }}
QWidget#banner QLabel {{ color: #FFFFFF; background: transparent; }}
QLabel#bannerTitle {{ font-size: 20px; font-weight: 700; }}
QLabel#bannerSub {{ font-size: 12px; color: #DCE8FF; }}
QLabel#bannerCredit {{ font-size: 12px; font-weight: 600; }}
QLabel#demoTag {{ background: #FFFFFF; color: {BLUE_DARK}; border-radius: 9px; padding: 3px 10px; font-weight: 700; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 6px; top: -1px; background: #FFFFFF; }}
QTabBar::tab {{ background: {BLUE_LIGHT}; color: {BLUE_DARK}; padding: 8px 16px; margin-right: 2px;
               border-top-left-radius: 6px; border-top-right-radius: 6px; font-weight: 600; }}
QTabBar::tab:selected {{ background: {BLUE}; color: #FFFFFF; }}
QTabBar::tab:hover:!selected {{ background: #D5E5FF; }}
QPushButton {{ background: {BLUE}; color: #FFFFFF; border: none; border-radius: 6px; padding: 6px 14px; font-weight: 600; }}
QPushButton:hover {{ background: {BLUE_DARK}; }}
QPushButton:pressed {{ background: #0A2C66; }}
QPushButton:disabled {{ background: #B8C7E0; color: #FFFFFF; }}
QComboBox, QDateEdit, QLineEdit, QPlainTextEdit, QTextBrowser, QSpinBox {{
    background: #FFFFFF; border: 1px solid {BORDER}; border-radius: 5px; padding: 4px; selection-background-color: {BLUE}; }}
QTableWidget {{ background: #FFFFFF; alternate-background-color: #F5F9FF; gridline-color: #E3ECFA;
               border: 1px solid {BORDER}; border-radius: 6px; selection-background-color: #CFE0FF; selection-color: {INK}; }}
QHeaderView::section {{ background: {BLUE_DARK}; color: #FFFFFF; padding: 6px; border: none; font-weight: 600; }}
QStatusBar {{ background: {BLUE_LIGHT}; color: {BLUE_DARK}; }}
QSlider::groove:horizontal {{ height: 6px; background: {BORDER}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {BLUE}; width: 16px; margin: -5px 0; border-radius: 8px; }}
QScrollBar:vertical {{ background: #F1F6FF; width: 12px; }}
QScrollBar::handle:vertical {{ background: #AFC6EE; border-radius: 6px; min-height: 24px; }}
"""

BROWSER_CSS = f"""
h2 {{ color: {BLUE_DARK}; }} h3 {{ color: {BLUE}; }}
th {{ background-color: {BLUE_DARK}; color: #FFFFFF; }}
td, th {{ padding: 4px; }}
a {{ color: {BLUE}; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setStyleSheet(THEME_QSS)


def make_table(headers: list[str]) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def cell(text, align_right: bool = False) -> QTableWidgetItem:
    item = QTableWidgetItem(str(text))
    if align_right:
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    return item


class ImageView(QLabel):
    """Shows a pixmap scaled to fit, keeping the aspect ratio."""

    def __init__(self) -> None:
        super().__init__("No screenshot")
        self._pix: QPixmap | None = None
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 200)
        self.setStyleSheet("background:#EAF2FF;color:#5A6B8C;border:1px solid #C9D8F0;border-radius:6px;")

    def show_file(self, path: Path | None, message: str = "No screenshot") -> None:
        pix = QPixmap(str(path)) if path else QPixmap()
        if pix.isNull():
            self._pix = None
            self.setPixmap(QPixmap())
            self.setText(message if path is None else "Screenshot file could not be opened")
        else:
            self._pix = pix
            self._fit()

    def _fit(self) -> None:
        if self._pix is not None:
            self.setPixmap(self._pix.scaled(self.size(), Qt.KeepAspectRatio,
                                            Qt.SmoothTransformation))

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self._fit()


class MainWindow(QMainWindow):
    def __init__(self, paths: Paths) -> None:
        super().__init__()
        self.paths = paths
        self.conn = q.open_readonly(paths.db_file)
        self.cfg = Config.load(paths.config_file)
        self.min_sec = self.cfg.discovery_min_instance_sec
        self.shots: list[q.Shot] = []
        self.seg_rows: list = []
        self.idx = -1
        self.setWindowTitle(f"AI Digital Workforce - Activity Viewer {__version__}")
        self.resize(1280, 780)

        # ---- top bar
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd MMM yyyy")
        self.user = QComboBox()
        self.user.setMinimumWidth(160)
        today = QPushButton("Today")
        refresh = QPushButton("Refresh")
        self.auto = QCheckBox("Auto-refresh (30 s)")
        top = QHBoxLayout()
        for w in (QLabel("Date:"), self.date, today, QLabel("Employee:"), self.user,
                  refresh, self.auto):
            top.addWidget(w)
        top.addStretch(1)
        self.summary = QLabel()
        self.summary.setStyleSheet(f"font-weight:600;padding:6px;color:{BLUE_DARK};background:{BLUE_LIGHT};border-radius:6px;")

        # ---- timeline + screenshot preview
        self.seg_table = make_table(["Start", "Duration", "Employee", "Application",
                                     "Window", "Clicks", "Keys"])
        self.seg_table.horizontalHeader().setStretchLastSection(False)
        self.image = ImageView()
        self.caption = QLabel("")
        self.caption.setWordWrap(True)
        self.prev_btn, self.next_btn = QPushButton("< Previous"), QPushButton("Next >")
        self.slider = QSlider(Qt.Horizontal)
        nav = QHBoxLayout()
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.slider, 1)
        nav.addWidget(self.next_btn)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.image, 1)
        rl.addWidget(self.caption)
        rl.addLayout(nav)
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.seg_table)
        split.addWidget(right)
        split.setSizes([640, 620])

        self.app_table = make_table(["Application", "Time", "Share", "Segments", "Clicks", "Keys"])
        self.proc_table = make_table(["Start", "Active", "Employee", "Process", "Confidence",
                                      "Source", "Why this grouping"])
        self.proc_table.horizontalHeader().setStretchLastSection(True)
        self.hide_short = QCheckBox(f"Hide runs shorter than {self.min_sec} s")
        self.hide_short.setChecked(True)
        self.hide_short.toggled.connect(lambda *_: self.reload())
        analyse = QPushButton("Analyse this day")
        correct = QPushButton("Correct selected process...")
        pbar = QHBoxLayout()
        pbar.addWidget(analyse)
        pbar.addWidget(correct)
        pbar.addWidget(self.hide_short)
        pbar.addWidget(QLabel("Corrections are remembered for those documents / sites on all days."))
        pbar.addStretch(1)
        proc_page = QWidget()
        pl = QVBoxLayout(proc_page)
        pl.addLayout(pbar)
        pl.addWidget(self.proc_table, 1)
        self.proc_rows: list = []
        analyse.clicked.connect(self.run_analysis)
        correct.clicked.connect(self.correct_process)
        self.doc_table = make_table(["Process", "Runs", "Employees", "Average time", "Details filled in"])
        self.doc_shots = QCheckBox("Include one screenshot per step (already scrubbed - still check before sharing)")
        edit_btn = QPushButton("Edit details...")
        gen_btn = QPushButton("Generate Word + PDF")
        folder_btn = QPushButton("Open reports folder")
        dbar = QHBoxLayout()
        for w in (edit_btn, gen_btn, folder_btn):
            dbar.addWidget(w)
        dbar.addStretch(1)
        doc_page = QWidget()
        dl = QVBoxLayout(doc_page)
        dl.addLayout(dbar)
        dl.addWidget(self.doc_shots)
        dl.addWidget(QLabel("Observed facts (applications, steps, timings, variations) are filled in automatically. "
                            "Objective, inputs, outputs, rules, decisions, exceptions, expected results and "
                            "approvals need you: use Edit details."))
        dl.itemAt(dl.count() - 1).widget().setWordWrap(True)
        dl.addWidget(self.doc_table, 1)
        self.doc_rows: list = []
        edit_btn.clicked.connect(self.edit_details)
        gen_btn.clicked.connect(self.generate_clicked)
        folder_btn.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self.paths.reports_dir))))
        self.ev_table = make_table(["Time", "Employee", "Event", "Application", "Details"])
        self.al_table = make_table(["Time", "Severity", "Type", "Employee", "Message"])

        # ---- process groups tab (review by group, not by run)
        self.group_table = make_table(["No.", "Status", "Name", "Program", "Runs", "Employees", "Time",
                                       "Recognised by words"])
        self.group_rows: list = []
        gconf = QPushButton("Confirm / rename...")
        gmerge = QPushButton("Merge into...")
        gign = QPushButton("Ignore / restore")
        gref = QPushButton("Refresh")
        gall = QPushButton("Analyse all days")
        gbar = QHBoxLayout()
        for w in (gall, gconf, gmerge, gign, gref):
            gbar.addWidget(w)
        gbar.addStretch(1)
        grp_page = QWidget()
        gl = QVBoxLayout(grp_page)
        gl.addLayout(gbar)
        gl.addWidget(QLabel("Processes found automatically inside programs, from the words on screen. Check each "
                            "group ONCE: confirm or rename it, merge duplicates, or ignore what is not a business "
                            "process. 'auto' names may still change as more data arrives. Applies to all runs."))
        gl.itemAt(gl.count() - 1).widget().setWordWrap(True)
        gl.addWidget(self.group_table, 1)
        self.group_info = QLabel()
        self.group_info.setWordWrap(True)
        gl.addWidget(self.group_info)
        gall.clicked.connect(self.analyse_all_clicked)
        gconf.clicked.connect(self.confirm_group_clicked)
        gmerge.clicked.connect(self.merge_group_clicked)
        gign.clicked.connect(self.ignore_group_clicked)
        gref.clicked.connect(self.reload_groups)

        # ---- dashboard tab (Stage 6)
        self.dash_period = QComboBox()
        self.dash_period.addItems(["Week", "Month"])
        dash_refresh = QPushButton("Refresh dashboard")
        dash_ack = QPushButton("Acknowledge all alerts")
        dbar2 = QHBoxLayout()
        for w in (QLabel("Period:"), self.dash_period, dash_refresh, dash_ack):
            dbar2.addWidget(w)
        dbar2.addStretch(1)
        self.dash_view = QTextBrowser()
        dash_page = QWidget()
        dsl = QVBoxLayout(dash_page)
        dsl.addLayout(dbar2)
        dsl.addWidget(self.dash_view, 1)
        dash_refresh.clicked.connect(self.show_dashboard)
        dash_ack.clicked.connect(self.ack_alerts_clicked)
        self.dash_period.currentIndexChanged.connect(lambda *_: self.show_dashboard())
        self.date.dateChanged.connect(lambda *_: self.show_dashboard())

        # ---- performance tab (Stage 5)
        self.perf_period = QComboBox()
        self.perf_period.addItems(["Week", "Month"])
        show_btn = QPushButton("Show assessment")
        rep_btn = QPushButton("Generate Word + PDF")
        prof_btn = QPushButton("Employee role...")
        qual_btn = QPushButton("Add review record...")
        con_btn = QPushButton("Contests...")
        pbar2 = QHBoxLayout()
        for w in (QLabel("Period:"), self.perf_period, show_btn, rep_btn, prof_btn, qual_btn, con_btn):
            pbar2.addWidget(w)
        pbar2.addStretch(1)
        self.perf_view = QTextBrowser()
        perf_page = QWidget()
        pfl = QVBoxLayout(perf_page)
        pfl.addLayout(pbar2)
        pfl.addWidget(QLabel("Uses the Date and Employee chosen above. A draft for human review - no score, no ranking."))
        pfl.addWidget(self.perf_view, 1)
        self.perf_view.setHtml("<p>Choose an employee and date, then click <b>Show assessment</b>.</p>")
        show_btn.clicked.connect(self.show_performance)
        for sig in (self.user.currentIndexChanged, self.date.dateChanged, self.perf_period.currentIndexChanged):
            sig.connect(lambda *_: self.perf_view.setHtml(
                "<p>Selection changed - click <b>Show assessment</b> to update.</p>"))
        rep_btn.clicked.connect(self.generate_perf_clicked)
        prof_btn.clicked.connect(self.edit_profile)
        qual_btn.clicked.connect(self.add_quality_clicked)
        con_btn.clicked.connect(self.contests_clicked)

        # ---- automation tab (Stage 7)
        self.sug_view = QPlainTextEdit()
        self.sug_view.setReadOnly(True)
        self.wf_table = QTableWidget(0, 5)
        self.wf_table.setHorizontalHeaderLabels(["Workflow", "Status", "Version", "Program", "Last run"])
        self.wf_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.wf_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.wf_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.wf_table.horizontalHeader().setStretchLastSection(True)
        self.wf_rows: list[dict] = []
        wbar = QHBoxLayout()
        for label, fn in (("Refresh", self.reload_automation), ("Decide on a suggestion...", self.decide_clicked),
                          ("Create workflow from a process...", self.create_from_process_clicked),
                          ("Create data template", self.template_clicked), ("Schedule...", self.schedule_clicked),
                          ("Check script", lambda: self.wf_action("validate")), ("Dry run", lambda: self.wf_action("dryrun")),
                          ("Approve", lambda: self.wf_action("approve")), ("Disable", lambda: self.wf_action("disable")),
                          ("Run live (opens a console)", self.run_live_clicked)):
            b = QPushButton(label)
            b.clicked.connect(lambda *_a, f=fn: f())
            wbar.addWidget(b)
        wbar.addStretch(1)
        self.wf_out = QPlainTextEdit()
        self.wf_out.setReadOnly(True)
        self.wf_out.setMaximumHeight(170)
        auto_page = QWidget()
        al = QVBoxLayout(auto_page)
        al.addWidget(QLabel("<b>Suggestions</b> - per process, never per person. Estimates, for the administrator to accept or reject."))
        al.addWidget(self.sug_view, 3)
        al.addWidget(QLabel("<b>Workflows</b> - create/edit scripts with  run.bat workflow new|edit|set  (see README). "
                            "Live runs need a dry run and approval first."))
        al.addLayout(wbar)
        al.addWidget(self.wf_table, 2)
        al.addWidget(self.wf_out)

        tabs = self.tabs = QTabWidget()
        tabs.addTab(dash_page, "Dashboard")
        tabs.addTab(split, "Timeline && screenshots")
        tabs.addTab(proc_page, "Processes")
        tabs.addTab(grp_page, "Process groups")
        tabs.addTab(doc_page, "Documentation")
        tabs.addTab(perf_page, "Performance")
        tabs.addTab(auto_page, "Automation")
        tabs.addTab(self.app_table, "Time by application")
        tabs.addTab(self.ev_table, "Events (idle, lock, gaps...)")
        tabs.addTab(self.al_table, "Alerts")

        tabs.currentChanged.connect(lambda i: self.reload_groups() if tabs.tabText(i) == "Process groups" else (
            self.reload_automation() if tabs.tabText(i) == "Automation" else None))
        for tb in (self.dash_view, self.perf_view):
            tb.document().setDefaultStyleSheet(BROWSER_CSS)
        banner = QWidget()
        banner.setObjectName("banner")
        bl = QHBoxLayout(banner)
        bl.setContentsMargins(16, 10, 16, 10)
        titles = QVBoxLayout()
        t1, t2 = QLabel("AI Digital Workforce"), QLabel("See how work really happens - find repeat work - automate it safely")
        t1.setObjectName("bannerTitle")
        t2.setObjectName("bannerSub")
        titles.addWidget(t1)
        titles.addWidget(t2)
        bl.addLayout(titles, 1)
        self.is_demo = (paths.root / "DEMO_DATA.txt").exists()
        if self.is_demo:
            tag = QLabel("SAMPLE DATA - DEMO")
            tag.setObjectName("demoTag")
            bl.addWidget(tag)
        credit = QLabel(CREDIT)
        credit.setObjectName("bannerCredit")
        bl.addWidget(credit)
        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 6)
        lay.addWidget(banner)
        top.setContentsMargins(10, 4, 10, 0)
        inner = QVBoxLayout()
        inner.setContentsMargins(10, 0, 10, 0)
        lay.addLayout(inner, 1)
        lay = inner
        lay.addLayout(top)
        lay.addWidget(self.summary)
        lay.addWidget(tabs, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Sample data - invented firm, staff, program and screens" if self.is_demo else f"Data folder: {paths.root}")
        self.reload_groups()

        # ---- wiring
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.reload)
        self.auto.toggled.connect(lambda on: self.timer.start(30000) if on else self.timer.stop())
        today.clicked.connect(lambda: self.date.setDate(QDate.currentDate()))
        refresh.clicked.connect(self.reload)
        self.date.dateChanged.connect(lambda *_: self.reload())
        self.user.currentIndexChanged.connect(lambda *_: self.reload())
        self.prev_btn.clicked.connect(lambda: self.show_shot(self.idx - 1))
        self.next_btn.clicked.connect(lambda: self.show_shot(self.idx + 1))
        self.slider.valueChanged.connect(lambda v: self.show_shot(v, from_slider=True))
        self.seg_table.itemSelectionChanged.connect(self.on_segment_selected)
        self.populate_users()
        self.reload()

    # ------------------------------------------------------------------ automation (Stage 7)
    def reload_automation(self) -> None:
        try:
            items = optimize.candidates(self.conn, self.cfg, self.current_day())
            self.sug_view.setPlainText(optimize.to_text(items))
            self.wf_rows = automation.list_workflows(self.conn)
            self.wf_table.setRowCount(len(self.wf_rows))
            for r, w in enumerate(self.wf_rows):
                last = self.conn.execute("SELECT status, rows_done, rows_total FROM workflow_runs WHERE workflow_id=? "
                                         "AND mode='live' ORDER BY id DESC LIMIT 1", (w["id"],)).fetchone()
                vals = [w["name"], w["status"], f"v{w['version']}", w["app"],
                        f"{last['status']} ({last['rows_done']}/{last['rows_total']} rows)" if last else "never run"]
                for c, v in enumerate(vals):
                    self.wf_table.setItem(r, c, QTableWidgetItem(v))
            self.wf_table.resizeColumnsToContents()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Could not read automation data", f"{type(exc).__name__}: {exc}")

    def _wf_selected(self) -> dict | None:
        r = self.wf_table.currentRow()
        if r < 0 or r >= len(self.wf_rows):
            QMessageBox.information(self, "Automation", "Select a workflow in the table first.")
            return None
        return self.wf_rows[r]

    def _write_conn(self):
        return connect(self.paths.db_file)

    def decide_clicked(self) -> None:
        pid, ok = QInputDialog.getInt(self, "Suggestion", "Process number (shown as 'No.' in the suggestions):", 1, 1)
        if not ok:
            return
        kind, ok = QInputDialog.getText(self, "Suggestion", "Which suggestion? Type  automate  or  optimize:transfer  "
                                        "(or optimize:software_delay, method_gap, interrupted, variants):", text="automate")
        if not ok:
            return
        status, ok = QInputDialog.getItem(self, "Decision", "Decision:", ["accepted", "rejected", "deferred"], 0, False)
        if not ok:
            return
        note, _ = QInputDialog.getText(self, "Reason", "Reason (required when rejecting):")
        try:
            wc = self._write_conn()
            try:
                self.decide_suggestion(pid, kind.strip(), status, note, wc)
            finally:
                wc.close()
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))
            return
        self.reload_automation()

    def decide_suggestion(self, pid: int, kind: str, status: str, note: str, conn=None) -> None:
        own = conn is None
        conn = conn or self._write_conn()
        try:
            optimize.decide(conn, pid, kind, status, note, "viewer")
        finally:
            if own:
                conn.close()

    def wf_action(self, action: str, wf: dict | None = None) -> str:
        wf = wf or self._wf_selected()
        if wf is None:
            return ""
        wc = self._write_conn()
        try:
            if action == "validate":
                ps = automation.check_workflow(wc, wf["id"])
                text = "\n".join(f"{p.level.upper()}: {p.text}" for p in ps) or "No problems found."
            elif action == "dryrun":
                res = automation.dry_run(wc, self.cfg, wf["id"], "viewer")
                r = res.report
                text = f"Dry run {res.status}: {res.message}"
                if res.status == "completed":
                    text += (f"\nRows: {r['rows']}, steps per row: {r['steps_per_row']}, approvals you will be asked: "
                             f"{r['approvals_needed']}, about {r['estimated_seconds'] / 60:.1f} min.\n"
                             + "\n".join(r["preview_first_rows"][0] if r["preview_first_rows"] else []))
            elif action == "approve":
                automation.approve_workflow(wc, wf["id"], "viewer")
                text = f"Approved version {wf['version']}. Any edit makes it a draft again."
            else:
                automation.disable_workflow(wc, wf["id"], "viewer")
                text = "Disabled."
        except ValueError as exc:
            text = str(exc)
        finally:
            wc.close()
        self.wf_out.setPlainText(text)
        self.reload_automation()
        return text

    def create_workflow_from_process(self, pid: int, name: str | None = None) -> int:
        """Draft a workflow from what was learned about a recognised process."""
        wc = self._write_conn()
        try:
            script, app = automation.draft_script(wc, pid, self.cfg)
            if not app:
                raise ValueError("The program for this process is not known yet.")
            row = wc.execute("SELECT name FROM process_types WHERE id=?", (pid,)).fetchone()
            return automation.create_workflow(wc, name or row["name"], app, script, "viewer", process_type_id=pid)
        finally:
            wc.close()

    def create_from_process_clicked(self) -> None:
        items = [c for c in optimize.candidates(self.conn, self.cfg, self.current_day()) if c.get("enough_data")]
        if not items:
            QMessageBox.information(self, "Create workflow", "No recognised process has enough observed runs yet.")
            return
        labels = [f"{c['process_type_id']}: {c['name']}  ({c['automate']['rating']})" for c in items]
        pick, ok = QInputDialog.getItem(self, "Create workflow", "Which process?", labels, 0, False)
        if not ok:
            return
        try:
            self.create_workflow_from_process(int(pick.split(":")[0]))
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot create", str(exc))
            return
        self.wf_out.setPlainText("Draft created. Next: Create data template, fill it in, then Check script, Dry run, Approve.")
        self.reload_automation()

    def make_template(self, wf: dict) -> Path:
        wc = self._write_conn()
        try:
            return automation.make_template(wc, wf["id"], self.paths.workflows_dir / "templates", "viewer")
        finally:
            wc.close()

    def template_clicked(self) -> None:
        wf = self._wf_selected()
        if wf is None:
            return
        try:
            out = self.make_template(wf)
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot create", str(exc))
            return
        self.wf_out.setPlainText(f"Created {out}\nFill one row per job in Excel, keep the first line, save.")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(out.parent)))
        self.reload_automation()

    def apply_schedule(self, wf: dict, kind: str, *, at_time=None, every_min=None, inbox_dir=None,
                       unattended=False, grant=False) -> str:
        wc = self._write_conn()
        try:
            automation.set_schedule(wc, wf["id"], "viewer", kind, at_time=at_time, every_min=every_min,
                                    inbox_dir=inbox_dir, unattended=unattended, grant_standing=grant)
            if sys.platform == "win32":
                task = automation.install_task(wc, wf["id"], self.paths, Path(__file__).resolve().parents[2] / "run.bat")
                return f"Schedule saved. Windows task: {task} (runs only while the user is signed in)."
            return "Schedule saved. (The Windows task is created only on Windows.)"
        finally:
            wc.close()

    def schedule_clicked(self) -> None:
        wf = self._wf_selected()
        if wf is None:
            return
        kinds = ["Every day at a time", "Every few minutes", "When a data file arrives in a folder"]
        pick, ok = QInputDialog.getItem(self, "Schedule", "When should it run?", kinds, 0, False)
        if not ok:
            return
        kw: dict = {}
        if pick == kinds[0]:
            t, ok = QInputDialog.getText(self, "Schedule", "Time (HH:MM, 24-hour), e.g. 18:30:")
            kind, kw = "daily", {"at_time": t.strip()}
        elif pick == kinds[1]:
            n, ok = QInputDialog.getInt(self, "Schedule", "Every how many minutes?", 30, 5, 1440)
            kind, kw = "interval", {"every_min": n}
        else:
            folder, ok = QInputDialog.getText(self, "Schedule", "Folder to watch (data files dropped here are processed):")
            kind, kw = "inbox", {"inbox_dir": folder.strip(), "every_min": 10}
        if not ok:
            return
        mode, ok = QInputDialog.getItem(self, "Schedule", "Risky steps (save/post/submit):",
                                        ["Ask me YES each time (safer)", "Run without asking (standing approval)"], 0, False)
        if not ok:
            return
        unattended = mode.startswith("Run without")
        if unattended and QMessageBox.question(
                self, "Standing approval", "You approve ALL risky steps of this exact version for every scheduled run, "
                "with nobody asking. Any edit cancels this. Continue?") != QMessageBox.Yes:
            return
        try:
            self.wf_out.setPlainText(self.apply_schedule(wf, kind, unattended=unattended, grant=unattended, **kw))
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot schedule", str(exc))
        self.reload_automation()

    def run_live_clicked(self) -> None:
        wf = self._wf_selected()
        if wf is None:
            return
        if wf["status"] != "approved":
            QMessageBox.information(self, "Run live", "Only an approved workflow can run. Do a dry run, then Approve.")
            return
        if sys.platform != "win32":
            QMessageBox.information(self, "Run live", "Live runs work only on Windows.")
            return
        import subprocess
        run_bat = Path(__file__).resolve().parents[2] / "run.bat"
        subprocess.Popen(["cmd", "/k", str(run_bat), "workflow", "run", wf["name"]],
                         creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))

    # ------------------------------------------------------------------ data
    def selected_user(self) -> str | None:
        t = self.user.currentText()
        return None if t in ("", ALL_USERS) else t

    def populate_users(self) -> None:
        current = self.user.currentText()
        self.user.blockSignals(True)
        self.user.clear()
        self.user.addItem(ALL_USERS)
        self.user.addItems(q.list_users(self.conn))
        i = self.user.findText(current)
        self.user.setCurrentIndex(max(0, i))
        self.user.blockSignals(False)

    def current_day(self) -> dt.date:
        return self.date.date().toPython()

    def reload(self) -> None:
        try:
            self._reload()
        except Exception as exc:  # noqa: BLE001 - show the problem instead of crashing
            QMessageBox.warning(self, "Could not read data", f"{type(exc).__name__}: {exc}")

    def _reload(self) -> None:
        day, user = self.current_day(), self.selected_user()
        c = self.conn
        self.populate_users_if_new()
        tot = q.day_totals(c, day, user)
        self.summary.setText(
            f"Active time {q.fmt_duration(tot['active_sec'])}   |   {tot['apps']} applications   |   "
            f"{tot['screenshots']} screenshots   |   {tot['interruptions']} interruptions   |   "
            f"{tot['time_gaps']} time gaps   |   {tot['alerts']} alerts")

        self.seg_rows = q.day_segments(c, day, user)
        t = self.seg_table
        t.setRowCount(len(self.seg_rows))
        for r, s in enumerate(self.seg_rows):
            vals = [q.fmt_time(s["start_ts"]), q.fmt_duration(s["end_ts"] - s["start_ts"]),
                    s["username"], s["app_name"], s["window_title"], s["click_count"],
                    s["key_count"]]
            for col, v in enumerate(vals):
                it = cell(v, col in (1, 5, 6))
                if s["excluded"]:
                    it.setForeground(QColor("#888888"))
                t.setItem(r, col, it)
        t.resizeColumnsToContents()
        t.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)

        total = max(1.0, sum(a["secs"] for a in q.app_summary(c, day, user)))
        apps = q.app_summary(c, day, user)
        self.app_table.setRowCount(len(apps))
        for r, a in enumerate(apps):
            name = a["app_name"] + ("  (excluded - time only)" if a["excluded"] else "")
            for col, v in enumerate([name, q.fmt_duration(a["secs"]),
                                     f"{a['secs'] / total * 100:.0f}%", a["segments"],
                                     a["clicks"], a["keys"]]):
                self.app_table.setItem(r, col, cell(v, col > 0))
        self.app_table.resizeColumnsToContents()

        self.proc_rows = discovery.list_instances(
            c, day, user, self.min_sec if self.hide_short.isChecked() else 0)
        pt = self.proc_table
        pt.setRowCount(len(self.proc_rows))
        for r, p in enumerate(self.proc_rows):
            vals = [q.fmt_time(p["start_ts"]), q.fmt_duration(p["active_sec"]), p["username"],
                    p["process_name"], f"{p['confidence']:.0%}", p["label_source"], p["reason"]]
            for col, v in enumerate(vals):
                it = cell(v, col in (1, 4))
                if p["confidence"] < 0.7:
                    it.setBackground(QColor("#fff3cd"))
                    it.setForeground(QColor("#000000"))
                pt.setItem(r, col, it)
        pt.resizeColumnsToContents()
        pt.horizontalHeader().setStretchLastSection(True)

        self.doc_rows = docgen.list_types_summary(c, min_sec=self.min_sec)
        dt_ = self.doc_table
        dt_.setRowCount(len(self.doc_rows))
        for r, d in enumerate(self.doc_rows):
            for col, v in enumerate([d["name"], d["runs"], d["employees"],
                                     q.fmt_duration(d["avg_sec"]) if d["avg_sec"] else "-",
                                     f"{d['filled']} of {d['of']}"]):
                dt_.setItem(r, col, cell(v, col > 0))
        dt_.resizeColumnsToContents()
        dt_.horizontalHeader().setStretchLastSection(True)

        events = q.day_events(c, day, user)
        self.ev_table.setRowCount(len(events))
        for r, e in enumerate(events):
            detail = ""
            if e["detail"]:
                try:
                    detail = ", ".join(f"{k}={v}" for k, v in json.loads(e["detail"]).items()
                                       if k != "ui")
                except (ValueError, AttributeError):
                    detail = e["detail"]
            for col, v in enumerate([q.fmt_time(e["ts"]), e["username"], e["type"],
                                     e["app_name"] or "", detail]):
                self.ev_table.setItem(r, col, cell(v))
        self.ev_table.resizeColumnsToContents()

        alerts = q.day_alerts(c, day)
        self.al_table.setRowCount(len(alerts))
        for r, a in enumerate(alerts):
            for col, v in enumerate([q.fmt_time(a["ts"]), a["severity"], a["kind"],
                                     a["username"] or "", a["message"]]):
                it = cell(v)
                it.setBackground(QColor(SEVERITY_COLOR.get(a["severity"], "#ffffff")))
                it.setForeground(QColor("#000000"))
                self.al_table.setItem(r, col, it)
        self.al_table.resizeColumnsToContents()

        self.shots = q.day_screenshots(c, day, user)
        self.slider.blockSignals(True)
        self.slider.setRange(0, max(0, len(self.shots) - 1))
        self.slider.blockSignals(False)
        self.idx = -1
        self.show_shot(0 if self.shots else -1)

    def populate_users_if_new(self) -> None:
        known = {self.user.itemText(i) for i in range(self.user.count())}
        if set(q.list_users(self.conn)) - known:
            self.populate_users()

    # ---------------------------------------------------------------- processes
    def _actor(self) -> str:
        import getpass
        return f"viewer:{getpass.getuser()}"

    def run_analysis(self) -> None:
        try:
            wconn = connect(self.paths.db_file)
            try:
                cfg = Config.load(self.paths.config_file)
                st = discovery.run_discovery(wconn, cfg, self.current_day(), self.selected_user())
                log_action(wconn, self._actor(), "process_discovery_run",
                           {"day": self.current_day().isoformat(), **st})
            finally:
                wconn.close()
            self.statusBar().showMessage(
                f"Found {st['instances']} processes from {st['segments']} segments.", 8000)
            self.reload()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Analysis failed", f"{type(exc).__name__}: {exc}")

    def correct_process(self) -> None:
        rows = self.proc_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, "Correct process", "Select a process in the table first.")
            return
        p = self.proc_rows[rows[0].row()]
        names = discovery.list_process_types(self.conn)
        name, ok = QInputDialog.getItem(
            self, "Correct process",
            f"This work ({p['reason'][:90]}...)\nbelongs to the process:\n(pick one or type a new name)",
            names, max(0, names.index(p["process_name"])) if p["process_name"] in names else 0, True)
        if not ok or not name.strip():
            return
        try:
            wconn = connect(self.paths.db_file)
            try:
                if p["terms"]:      # recognised from on-screen words: teach the group, applies to similar runs
                    screens.teach_instance(wconn, p["id"], name, self._actor())
                    discovery.run_discovery(wconn, Config.load(self.paths.config_file),
                                            dt.date.fromisoformat(p["day"]), p["username"])
                else:
                    discovery.reassign_instance(wconn, Config.load(self.paths.config_file),
                                                p["id"], name, self._actor())
            finally:
                wconn.close()
            self.reload()
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot correct", str(exc))

    # ------------------------------------------------------------ documentation
    def generate_documents(self, type_id: int, screenshots: bool) -> list[Path]:
        wconn = connect(self.paths.db_file)
        try:
            return docgen.generate(wconn, type_id, self.paths.reports_dir, self.paths.screenshots_dir,
                                   min_sec=self.min_sec, include_screenshots=screenshots, actor=self._actor())
        finally:
            wconn.close()

    # ------------------------------------------------------------ process groups
    def reload_groups(self) -> None:
        try:
            self.group_rows = screens.list_groups(self.conn, min_sec=self.min_sec)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Could not read groups", f"{type(exc).__name__}: {exc}")
            return
        t = self.group_table
        t.setRowCount(len(self.group_rows))
        for r, g in enumerate(self.group_rows):
            for col, v in enumerate([g["id"], g["status"], g["name"], g["app"], g["runs"], g["employees"],
                                     q.fmt_duration(g["total_sec"]), ", ".join(g["words"])]):
                it = cell(v, col in (0, 4, 5, 6))
                if g["status"] == "auto":
                    it.setBackground(QColor("#fff3cd"))
                    it.setForeground(QColor("#000000"))
                t.setItem(r, col, it)
        t.resizeColumnsToContents()
        t.horizontalHeader().setStretchLastSection(True)
        if self.group_rows:
            self.group_info.setText("")
        else:
            try:
                self.group_info.setText("No groups yet.\n" + screens.diagnosis_text(
                    screens.diagnose(self.conn, self.cfg)))
            except Exception as exc:  # noqa: BLE001
                self.group_info.setText(f"No groups yet ({type(exc).__name__}: {exc})")

    def analyse_all_days(self) -> int:
        """Group every recorded day (screen recognition included). Returns the number of days done."""
        wconn = connect(self.paths.db_file)
        try:
            days = q.days_with_data(wconn)
            for d in days:
                discovery.run_discovery(wconn, Config.load(self.paths.config_file), d, None)
            log_action(wconn, self._actor(), "process_discovery_run", {"days": len(days), "scope": "all"})
        finally:
            wconn.close()
        self.reload()
        self.reload_groups()
        return len(days)

    def analyse_all_clicked(self) -> None:
        self.statusBar().showMessage("Analysing all recorded days - please wait...")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            n = self.analyse_all_days()
            self.statusBar().showMessage(f"Analysed {n} day(s).", 8000)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Analysis failed", f"{type(exc).__name__}: {exc}")
        finally:
            QApplication.restoreOverrideCursor()

    def group_action(self, action: str, gid: int, **kw) -> None:
        """Run one review action (also used by the buttons). Re-groups afterwards so it applies everywhere."""
        wconn = connect(self.paths.db_file)
        try:
            actor = self._actor()
            if action == "confirm":
                screens.confirm_group(wconn, gid, actor, kw.get("name"))
            elif action == "ignore":
                screens.ignore_group(wconn, gid, actor, kw.get("ignore", True))
            elif action == "merge":
                screens.merge_groups(wconn, gid, kw["into"], actor)
            else:
                raise ValueError(f"Unknown action {action}")
            for d in q.days_with_data(wconn):
                discovery.run_discovery(wconn, Config.load(self.paths.config_file), d, None)
        finally:
            wconn.close()
        self.reload()
        self.reload_groups()

    def _selected_group(self) -> dict | None:
        rows = self.group_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, "Process groups", "Select a group in the table first.")
            return None
        return self.group_rows[rows[0].row()]

    def confirm_group_clicked(self) -> None:
        g = self._selected_group()
        if g is None:
            return
        name, ok = QInputDialog.getText(self, "Confirm process", "Name of this process (change it if the "
                                        "suggested name is wrong):", text=g["name"])
        if not ok:
            return
        try:
            self.group_action("confirm", g["id"], name=name)
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))

    def merge_group_clicked(self) -> None:
        g = self._selected_group()
        if g is None:
            return
        others = [x for x in self.group_rows if x["id"] != g["id"]]
        if not others:
            QMessageBox.information(self, "Merge", "There is no other group to merge into.")
            return
        labels = [f"{x['id']}: {x['name']}" for x in others]
        pick, ok = QInputDialog.getItem(self, "Merge", f"'{g['name']}' is really the same process as:",
                                        labels, 0, False)
        if not ok:
            return
        try:
            self.group_action("merge", g["id"], into=int(pick.split(":")[0]))
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot merge", str(exc))

    def ignore_group_clicked(self) -> None:
        g = self._selected_group()
        if g is None:
            return
        try:
            self.group_action("ignore", g["id"], ignore=g["status"] != "ignored")
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))

    # ------------------------------------------------------------ dashboard (Stage 6)
    def dashboard_data(self) -> dict:
        d = self.date.date()
        kind = "week" if self.dash_period.currentText() == "Week" else "month"
        return dashboard.build(self.conn, self.cfg, kind, dt.date(d.year(), d.month(), d.day()),
                               db_file=self.paths.db_file, screenshots_dir=self.paths.screenshots_dir)

    def show_dashboard(self) -> None:
        try:
            self.dash_view.setHtml(self.dashboard_html(self.dashboard_data()))
        except Exception as exc:  # noqa: BLE001
            self.dash_view.setHtml(f"<p>Could not build the dashboard: {type(exc).__name__}: {exc}</p>")

    @staticmethod
    def dashboard_html(d: dict) -> str:
        from html import escape as e
        dur = q.fmt_duration
        h, t = d["health"], d["totals"]
        T = "<table border='1' cellspacing='0' cellpadding='4'>"
        out = [f"<h2>Dashboard - {d['kind']} {d['start']} to {d['end']}</h2>",
               "<p><i>Facts and prompts for a person to follow up. No score, no ranking.</i></p>"]
        colour = {"critical": "#b00020", "warning": "#b36b00", "info": "#444"}
        if d["attention"]:
            out.append("<h3>Needs attention</h3><ul>" + "".join(
                f"<li><b style='color:{colour[i['severity']]}'>{i['severity'].upper()}</b> {e(i['text'])}"
                f"<br><small>{e(i['why'])}</small></li>" for i in d["attention"]) + "</ul>")
        else:
            out.append("<h3>Needs attention</h3><p>Nothing needs attention.</p>")
        hb = "never seen" if h["service_heartbeat_age"] is None else f"{h['service_heartbeat_age']:.0f} s ago"
        mb = lambda b: "n/a" if b is None else f"{b / 1048576:.0f} MB"  # noqa: E731
        out.append("<h3>System health</h3>" + T + "".join(f"<tr><td>{a}</td><td>{e(str(b))}</td></tr>" for a, b in [
            ("Service heartbeat", hb), ("Recorder agents running", len(h["agents"])),
            ("Open alerts (critical / warning / info)",
             f"{h['alerts_open']['critical']} / {h['alerts_open']['warning']} / {h['alerts_open']['info']}"),
            ("Screenshots stored", f"{h['screenshots']} (kept {h['screenshot_retention_days']} days)"),
            ("Database / screenshots size", f"{mb(h['db_bytes'])} / {mb(h['screenshot_bytes'])}")]) + "</table>")
        out.append("<h3>This period</h3><p>" + e(
            f"{t['employees']} employee(s) recorded - active {dur(t['active_sec'])} - {t['runs']} process runs - "
            f"{t['processes']} process(es) - private time {dur(t['excluded_sec'])} (never analysed) - "
            f"{t['open_contests']} open contest(s)") + "</p>")
        out.append("<h3>Employees (alphabetical)</h3>" + T + "<tr><th>Employee</th><th>Role</th><th>Active time</th>"
                   "<th>Days</th><th>Runs</th><th>Software delay</th><th>Last seen</th><th>Open contests</th></tr>"
                   + "".join(f"<tr><td>{e(x['username'])}</td><td>{e(x['role'])}</td><td>{dur(x['active_sec'])}</td>"
                             f"<td>{x['days']}</td><td>{x['runs']}</td><td>{dur(x['software_sec'])}</td>"
                             f"<td>{q.fmt_time(x['last_seen'])}</td><td>{x['open_contests']}</td></tr>"
                             for x in d["employees"]) + "</table>")
        out.append("<h3>Processes (alphabetical)</h3>" + T + "<tr><th>Process</th><th>Runs</th><th>Employees</th>"
                   "<th>Total time</th><th>Median run</th><th>Details written</th></tr>"
                   + "".join(f"<tr><td>{e(x['name'])}</td><td>{x['runs']}</td><td>{x['employees']}</td>"
                             f"<td>{dur(x['total_sec'])}</td><td>{dur(x['median_sec'])}</td>"
                             f"<td>{x['details_filled']} of {x['details_total']}</td></tr>" for x in d["processes"])
                   + "</table>")
        top = max([x["active_sec"] for x in d["daily"]] + [1.0])
        out.append("<h3>Last 14 days - total active time</h3>" + T + "".join(
            f"<tr><td>{x['day']}</td><td>{dur(x['active_sec'])}</td><td>{x['employees']} employee(s)</td>"
            f"<td><table width='220'><tr><td bgcolor='#4a78b8' width='{int(100 * x['active_sec'] / top)}%'>&nbsp;</td>"
            f"<td></td></tr></table></td></tr>" for x in d["daily"]) + "</table>")
        out.append("<h3>Recent administrator actions</h3>" + T + "".join(
            f"<tr><td>{q.fmt_time(a['ts'])}</td><td>{e(a['actor'])}</td><td>{e(a['action'])}</td>"
            f"<td>{e(a['detail'][:100])}</td></tr>" for a in d["audit"][:12]) + "</table>")
        out.append("<p><small>" + " ".join(e(n) for n in d["notes"]) + "</small></p>")
        return "".join(out)

    def ack_alerts_clicked(self) -> None:
        if QMessageBox.question(self, "Acknowledge alerts", "Mark every open alert as acknowledged? "
                                "(It is recorded in the audit log; the alerts stay in the Alerts tab.)") != QMessageBox.Yes:
            return
        n = self._write(dashboard.acknowledge_alerts, self._actor())
        self.statusBar().showMessage(f"{n} alert(s) acknowledged.", 6000)
        self.show_dashboard()

    # ------------------------------------------------------------ performance (Stage 5)
    def _perf_args(self) -> tuple[str, str, dt.date]:
        user = self.user.currentText()
        d = self.date.date()
        kind = "week" if self.perf_period.currentText() == "Week" else "month"
        return user, kind, dt.date(d.year(), d.month(), d.day())

    def _perf_analyse(self, user: str, kind: str, day: dt.date) -> None:
        """Make sure every day of the period with recordings has been grouped into processes."""
        start, end = perf.period_bounds(kind, day)
        days = [d for d in q.days_with_data(self.conn, user) if start.isoformat() <= str(d) <= end.isoformat()]
        wconn = connect(self.paths.db_file)
        try:
            for d in days:
                discovery.run_discovery(wconn, self.cfg, dt.date.fromisoformat(str(d)), user)
        finally:
            wconn.close()

    def perf_assessment(self) -> dict | None:
        user, kind, day = self._perf_args()
        if not user or user == ALL_USERS:
            QMessageBox.information(self, "Performance", "Choose one employee in the Employee box first "
                                    "(not '(all users)').")
            return None
        self._perf_analyse(user, kind, day)
        return perf.assess(self.conn, self.cfg, user, kind, day)

    def show_performance(self) -> None:
        a = self.perf_assessment()
        if a is None:
            return
        self.perf_view.setHtml(self.perf_html(a))

    @staticmethod
    def perf_html(a: dict) -> str:
        from html import escape as e
        h = [f"<h2>{e(a['display_name'])} - {a['kind']} {a['start']} to {a['end']}</h2>",
             "<p><i>Draft for human review. Not a decision. No score, no ranking.</i></p>",
             "<table border='1' cellspacing='0' cellpadding='4'><tr><th>Indicator</th><th>Value</th>"
             "<th>Context</th><th>Confidence</th></tr>"]
        for i in a["indicators"]:
            h.append(f"<tr><td>{e(i['label'])}</td><td>{e(i['value'])}</td><td>{e(i['context'])}</td>"
                     f"<td>{e(i['confidence'])}</td></tr>")
        h.append("</table>")
        if a["processes"]:
            h.append("<h3>Process by process</h3><table border='1' cellspacing='0' cellpadding='4'><tr><th>Process</th>"
                     "<th>Runs</th><th>vs colleagues</th><th>vs own previous</th><th>Pauses</th></tr>")
            for p in a["processes"]:
                from ..perf_report import _own_text, _peer_text
                h.append(f"<tr><td>{e(p['name'])}</td><td>{p['runs']}</td><td>{e(_peer_text(p))}</td>"
                         f"<td>{e(_own_text(p))}</td><td>{p['pause']['ratio']:.0%} (normal ~{p['pause']['expected']:.0%})"
                         f"{' - above normal' if p['pause']['flagged'] else ''}</td></tr>")
            h.append("</table>")
        titles = {"strengths": "Strengths", "bottlenecks": "Bottlenecks and delays", "training": "Training",
                  "improvements": "Process improvement", "automation": "Automation opportunities"}
        for k, t in titles.items():
            if a["observations"][k]:
                h.append(f"<h3>{t}</h3><ul>" + "".join(
                    f"<li>{e(o['text'])}<br><small>Evidence: {e(o['evidence'])}</small></li>"
                    for o in a["observations"][k]) + "</ul>")
        h.append(f"<h3>Quality</h3><p>{e(a['quality']['note'])}</p>")
        if a["contests"]:
            h.append("<h3>Contested items</h3><ul>" + "".join(
                f"<li>#{c['id']} [{e(c['status'])}] {e(c['subject'])}: {e(c['comment'])}</li>"
                for c in a["contests"]) + "</ul>")
        h.append("<h3>Limits</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in a["limits"]) + "</ul>")
        return "".join(h)

    def generate_perf_report(self, user: str, kind: str, day: dt.date) -> list[Path]:
        wconn = connect(self.paths.db_file)
        try:
            files, _ = perf_report.generate_report(wconn, self.cfg, self.paths.reports_dir, user, kind, day,
                                                   actor=self._actor())
            return files
        finally:
            wconn.close()

    def generate_perf_clicked(self) -> None:
        user, kind, day = self._perf_args()
        if not user or user == ALL_USERS:
            QMessageBox.information(self, "Performance", "Choose one employee in the Employee box first.")
            return
        try:
            self._perf_analyse(user, kind, day)
            files = self.generate_perf_report(user, kind, day)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Report failed", f"{type(exc).__name__}: {exc}")
            return
        QMessageBox.information(self, "Report written", "Saved in the reports folder:\n\n" + "\n".join(f.name for f in files))

    def _write(self, fn, *a, **kw):
        wconn = connect(self.paths.db_file)
        try:
            return fn(wconn, *a, **kw)
        finally:
            wconn.close()

    def edit_profile(self) -> None:
        user = self.user.currentText()
        if not user or user == ALL_USERS:
            QMessageBox.information(self, "Employee role", "Choose one employee in the Employee box first.")
            return
        cur = perf.get_profiles(self.conn).get(user.lower(), {})
        role, ok = QInputDialog.getText(self, "Employee role", f"Role / job title for {user} "
                                        "(used to compare like with like):", text=cur.get("role", ""))
        if not ok:
            return
        dept, ok = QInputDialog.getText(self, "Department", "Department (optional):", text=cur.get("department", ""))
        if not ok:
            return
        try:
            self._write(perf.set_profile, user, display_name=cur.get("display_name", ""), role=role,
                        department=dept, actor=self._actor())
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))

    def add_quality_clicked(self) -> None:
        user, kind, day = self._perf_args()
        if not user or user == ALL_USERS:
            QMessageBox.information(self, "Review record", "Choose one employee in the Employee box first.")
            return
        start, end = perf.period_bounds(kind, day)
        items, ok = QInputDialog.getInt(self, "Review record", f"Items a reviewer checked for {user}, "
                                        f"{start} to {end}:", 20, 1, 100000)
        if not ok:
            return
        errors, ok = QInputDialog.getInt(self, "Review record", "Items with errors:", 0, 0, items)
        if not ok:
            return
        rework, ok = QInputDialog.getInt(self, "Review record", "Items that needed rework:", 0, 0, items)
        if not ok:
            return
        try:
            self._write(perf.add_quality_record, user, start, end, items, errors, rework, actor=self._actor())
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))

    def contests_clicked(self) -> None:
        user, kind, day = self._perf_args()
        rows = perf.list_contests(self.conn, None if not user or user == ALL_USERS else user)
        box = QMessageBox(self)
        box.setWindowTitle("Contests")
        box.setText("\n".join(f"#{r['id']} [{r['status']}] {r['username']} {r['period_start']}: {r['subject']} - "
                              f"{r['comment']}" for r in rows) or "No contested items.")
        add = box.addButton("Record a contest...", QMessageBox.ActionRole)
        res = box.addButton("Resolve one...", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if box.clickedButton() is add and user and not user == ALL_USERS:
            subj, ok = QInputDialog.getText(self, "Contest", "Which item (for example the process name)?")
            if not ok:
                return
            com, ok = QInputDialog.getText(self, "Contest", "What is wrong or unfair about it?")
            if not ok:
                return
            try:
                self._write(perf.add_contest, user, kind, perf.period_bounds(kind, day)[0], subj, com, self._actor())
            except ValueError as exc:
                QMessageBox.warning(self, "Cannot save", str(exc))
        elif box.clickedButton() is res:
            cid, ok = QInputDialog.getInt(self, "Resolve", "Contest number:", 1, 1, 10**6)
            if not ok:
                return
            status, ok = QInputDialog.getItem(self, "Resolve", "Outcome:", ["upheld", "adjusted", "withdrawn"], 0, False)
            if not ok:
                return
            note, ok = QInputDialog.getText(self, "Resolve", "Reason (required, so the decision can be reviewed):")
            if not ok:
                return
            try:
                self._write(perf.resolve_contest, cid, status, note, self._actor())
            except ValueError as exc:
                QMessageBox.warning(self, "Cannot save", str(exc))

    def _selected_doc_row(self) -> dict | None:
        rows = self.doc_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, "Documentation", "Select a process in the table first.")
            return None
        return self.doc_rows[rows[0].row()]

    def generate_clicked(self) -> None:
        d = self._selected_doc_row()
        if d is None:
            return
        try:
            files = self.generate_documents(d["id"], self.doc_shots.isChecked())
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot generate", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Generation failed", f"{type(exc).__name__}: {exc}")
            return
        QMessageBox.information(self, "Documents written",
                                "Saved in the reports folder:\n\n" + "\n".join(f.name for f in files))

    def edit_details(self) -> None:
        d = self._selected_doc_row()
        if d is None:
            return
        wconn = connect(self.paths.db_file)
        try:
            current = docgen.get_details(wconn, d["id"])
            dlg = QDialog(self)
            dlg.setWindowTitle(f"Process details - {d['name']}")
            avail = QApplication.primaryScreen().availableGeometry()
            dlg.resize(min(720, avail.width() - 40), min(700, avail.height() - 80))
            outer = QVBoxLayout(dlg)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            inner = QWidget()
            lay = QVBoxLayout(inner)
            edits: dict[str, QPlainTextEdit] = {}
            for key, label in docgen.DETAIL_FIELDS.items():
                lay.addWidget(QLabel(label))
                e = QPlainTextEdit(current[key])
                e.setFixedHeight(70)
                edits[key] = e
                lay.addWidget(e)
            scroll.setWidget(inner)
            outer.addWidget(scroll, 1)
            bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            outer.addWidget(bb)
            if dlg.exec() != QDialog.Accepted:
                return
            try:
                docgen.save_details(wconn, d["id"], {k: e.toPlainText() for k, e in edits.items()},
                                    self._actor())
            except ValueError as exc:
                QMessageBox.warning(self, "Cannot save", str(exc))
                return
        finally:
            wconn.close()
        self.reload()

    # ------------------------------------------------------------ screenshots
    def show_shot(self, i: int, from_slider: bool = False) -> None:
        if not self.shots:
            self.idx = -1
            self.image.show_file(None, "No screenshots for this day / employee")
            self.caption.setText("")
            self._nav_state()
            return
        i = max(0, min(i, len(self.shots) - 1))
        self.idx = i
        s = self.shots[i]
        path = q.safe_screenshot_path(self.paths.screenshots_dir, s.file_path)
        self.image.show_file(path, "Screenshot file is missing (deleted by retention?)")
        if path is None:
            self.image.setText("Screenshot file is missing (deleted by retention?)")
        self.caption.setText(
            f"{i + 1} of {len(self.shots)}   {q.fmt_time(s.ts)}   {s.username}   "
            f"[{s.trigger}]\n{s.app_name}  -  {s.window_title}")
        if not from_slider:
            self.slider.blockSignals(True)
            self.slider.setValue(i)
            self.slider.blockSignals(False)
        self._nav_state()

    def _nav_state(self) -> None:
        self.prev_btn.setEnabled(self.idx > 0)
        self.next_btn.setEnabled(0 <= self.idx < len(self.shots) - 1)
        self.slider.setEnabled(len(self.shots) > 1)

    def on_segment_selected(self) -> None:
        rows = self.seg_table.selectionModel().selectedRows()
        if not rows or not self.shots:
            return
        seg = self.seg_rows[rows[0].row()]
        within = [i for i, s in enumerate(self.shots)
                  if seg["start_ts"] <= s.ts <= seg["end_ts"] + 1]
        if within:
            self.show_shot(within[0])
        else:      # nearest screenshot in time
            self.show_shot(min(range(len(self.shots)),
                               key=lambda i: abs(self.shots[i].ts - seg["start_ts"])))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="AI Digital Workforce activity viewer")
    ap.add_argument("--allow-non-admin", action="store_true",
                    help="skip the Administrator check (development only)")
    ap.add_argument("--demo", action="store_true", help="open the sample (demo) data made by:  run.bat demo")
    args = ap.parse_args(argv)
    app = QApplication(sys.argv[:1])
    apply_theme(app)
    from .. import demo as demo_mod
    paths = demo_mod.demo_paths() if args.demo else Paths()

    if args.demo:
        demo_mod.touch(paths)
    if sys.platform == "win32" and not args.allow_non_admin and not args.demo:
        from ..cli import is_admin
        if not is_admin():
            QMessageBox.critical(None, "Administrator required",
                                 "The viewer shows employee screenshots, so it must be opened "
                                 "by an administrator.\n\nRight-click Command Prompt, choose "
                                 "'Run as administrator', then run:  run.bat viewer")
            return 1
    try:
        win = MainWindow(paths)
    except FileNotFoundError as exc:
        QMessageBox.critical(None, "No data yet", str(exc))
        return 1
    try:
        wconn = connect(paths.db_file)
        import getpass
        log_action(wconn, f"viewer:{getpass.getuser()}", "viewer_opened")
        wconn.close()
    except Exception:  # noqa: BLE001 - auditing problems must be visible, not fatal
        import logging
        logging.getLogger(__name__).exception("Could not write viewer audit entry")
    if args.demo:
        d = demo_mod.last_demo_day(paths)
        if d:
            win.date.setDate(QDate(d.year, d.month, d.day))
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
