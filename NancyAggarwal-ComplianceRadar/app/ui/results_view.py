"""Results dashboard, filterable applicability table, document checklists, and compliance calendar."""

from __future__ import annotations

from typing import Dict, List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.engine.doc_checklist import get_gap_checklists
from app.models.rule import AssessmentSummary, EvaluationResult

STATUS_COLORS = {
    "Mandatory": ("#DC2626", "#FEE2E2"),
    "Review": ("#B45309", "#FEF3C7"),
    "Voluntary": ("#0369A1", "#E0F2FE"),
    "Not Applicable": ("#475569", "#F1F5F9"),
}


class StatCard(QFrame):
    """Dashboard summary metric card."""

    def __init__(self, title: str, color: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("statCard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        self.val_lbl = QLabel("0")
        self.val_lbl.setStyleSheet(f"font-size: 22pt; font-weight: 700; color: {color};")
        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet("font-size: 9.5pt; font-weight: 600; color: #475569;")
        lay.addWidget(self.val_lbl)
        lay.addWidget(self.title_lbl)

    def set_count(self, n: int) -> None:
        self.val_lbl.setText(str(n))


class ResultsView(QWidget):
    """Displays assessment summary, applicability table, registration gaps, and compliance calendar."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._summary: Optional[AssessmentSummary] = None
        self._constitution: str = "Private Ltd"
        self._filtered_results: List[EvaluationResult] = []
        self._doc_checkboxes: Dict[str, List[QCheckBox]] = {}
        self._doc_progress: Dict[str, List[str]] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        # Dashboard cards row
        cards_row = QHBoxLayout()
        self.card_mandatory = StatCard("Mandatory", "#DC2626")
        self.card_review = StatCard("Review / Borderline", "#D97706")
        self.card_voluntary = StatCard("Voluntary / Optional", "#0284C7")
        self.card_na = StatCard("Not Applicable", "#64748B")
        for c in (self.card_mandatory, self.card_review, self.card_voluntary, self.card_na):
            cards_row.addWidget(c)
        root.addLayout(cards_row)

        self.sub_tabs = QTabWidget()
        root.addWidget(self.sub_tabs)

        self._build_applicability_tab()
        self._build_gaps_tab()
        self._build_calendar_tab()

    def _build_applicability_tab(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)

        # Filter bar
        fbar = QHBoxLayout()
        self.act_filter = QComboBox()
        self.act_filter.addItem("All Acts")
        self.act_filter.currentTextChanged.connect(self._apply_filters)

        self.status_filter = QComboBox()
        self.status_filter.addItems(["All Statuses", "Mandatory", "Review", "Voluntary", "Not Applicable"])
        self.status_filter.currentTextChanged.connect(self._apply_filters)

        self.reg_only_chk = QCheckBox("Registration Required Only")
        self.reg_only_chk.toggled.connect(self._apply_filters)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search title, section, or action...")
        self.search_edit.textChanged.connect(self._apply_filters)

        fbar.addWidget(QLabel("Act:"))
        fbar.addWidget(self.act_filter)
        fbar.addWidget(QLabel("Status:"))
        fbar.addWidget(self.status_filter)
        fbar.addWidget(self.reg_only_chk)
        fbar.addWidget(self.search_edit)
        lay.addLayout(fbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Act", "Provision", "Compliance / Rule", "Status", "Reg. Gap", "Frequency / Due"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        splitter.addWidget(self.table)

        self.detail_pane = QTextEdit()
        self.detail_pane.setReadOnly(True)
        self.detail_pane.setPlaceholderText("Select a row to inspect rule explanation, triggered inputs, and action required.")
        splitter.addWidget(self.detail_pane)
        splitter.setSizes([720, 400])

        lay.addWidget(splitter)
        self.sub_tabs.addTab(w, "Applicability & Details")

    def _build_gaps_tab(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.gaps_container = QWidget()
        self.gaps_layout = QVBoxLayout(self.gaps_container)
        self.gaps_layout.addWidget(QLabel("Run an assessment to view registration gaps and document checklists."))
        self.gaps_layout.addStretch()
        scroll.setWidget(self.gaps_container)
        self.sub_tabs.addTab(scroll, "Registration Gaps & Checklists")

    def _build_calendar_tab(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.cal_table = QTableWidget(0, 5)
        self.cal_table.setHorizontalHeaderLabels(
            ["Frequency", "Act", "Compliance", "Status", "Due Date / Timeline"]
        )
        self.cal_table.setAlternatingRowColors(True)
        self.cal_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.cal_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.cal_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.cal_table)
        self.sub_tabs.addTab(w, "Compliance Calendar")

    # ------------------------------------------------------------------ Data binding
    def set_summary(
        self,
        summary: AssessmentSummary,
        constitution: str,
        doc_progress: Optional[Dict[str, List[str]]] = None,
    ) -> None:
        self._summary = summary
        self._constitution = constitution
        self._doc_progress = doc_progress or {}

        self.card_mandatory.set_count(summary.counts.get("Mandatory", 0))
        self.card_review.set_count(summary.counts.get("Review", 0))
        self.card_voluntary.set_count(summary.counts.get("Voluntary", 0))
        self.card_na.set_count(summary.counts.get("Not Applicable", 0))

        acts = sorted({r.act for r in summary.results})
        self.act_filter.blockSignals(True)
        self.act_filter.clear()
        self.act_filter.addItem("All Acts")
        self.act_filter.addItems(acts)
        self.act_filter.blockSignals(False)

        self._apply_filters()
        self._populate_gaps()
        self._populate_calendar()

    def _apply_filters(self) -> None:
        if not self._summary:
            return
        act_sel = self.act_filter.currentText()
        status_sel = self.status_filter.currentText()
        reg_only = self.reg_only_chk.isChecked()
        q = self.search_edit.text().strip().lower()

        filtered: List[EvaluationResult] = []
        for r in self._summary.results:
            if act_sel != "All Acts" and r.act != act_sel:
                continue
            if status_sel != "All Statuses" and r.status != status_sel:
                continue
            if reg_only and not r.registration_required:
                continue
            if q and q not in f"{r.title} {r.provision} {r.act} {r.action_required}".lower():
                continue
            filtered.append(r)

        self._filtered_results = filtered
        self.table.setRowCount(len(filtered))
        for row, r in enumerate(filtered):
            self.table.setItem(row, 0, QTableWidgetItem(r.act))
            self.table.setItem(row, 1, QTableWidgetItem(r.provision))
            self.table.setItem(row, 2, QTableWidgetItem(r.title))

            status_item = QTableWidgetItem("Review / Borderline" if r.status == "Review" else r.status)
            fg, bg = STATUS_COLORS.get(r.status, ("#1E293B", "#FFFFFF"))
            status_item.setForeground(QColor(fg))
            status_item.setBackground(QColor(bg))
            self.table.setItem(row, 3, status_item)

            gap_txt = f"GAP: {r.registration_ref}" if r.registration_gap else ("Held" if r.registration_required else "-")
            gap_item = QTableWidgetItem(gap_txt)
            if r.registration_gap:
                gap_item.setForeground(QColor("#DC2626"))
            self.table.setItem(row, 4, gap_item)
            self.table.setItem(row, 5, QTableWidgetItem(f"{r.frequency}: {r.due_dates}"))

        if filtered:
            self.table.selectRow(0)
        else:
            self.detail_pane.clear()

    def _on_row_selected(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        if idx < 0 or idx >= len(self._filtered_results):
            return
        r = self._filtered_results[idx]

        sec_html = ""
        if r.provision_old or r.provision_new:
            sec_html = (
                f"<p><b>1961 Act Ref:</b> {r.provision_old or '-'}<br>"
                f"<b>2025 Act Ref:</b> {r.provision_new or '-'}</p>"
            )

        borderline_html = ""
        if r.borderline_reason:
            borderline_html = (
                f"<p style='background:#FEF3C7; padding:6px; border-left:3px solid #D97706;'>"
                f"<b>Borderline / Missing Input Note:</b> {r.borderline_reason}</p>"
            )

        inputs_html = "".join(
            f"<li><code>{k}</code>: <b>{v}</b></li>" for k, v in r.triggered_inputs.items()
        )
        verify_badge = (
            "<p style='color:#B45309;'><b>Verify Before Use:</b> Yes (confirm latest notifications).</p>"
            if r.verify_before_use
            else ""
        )

        html = f"""
        <h3 style='color:#1B365D; margin-bottom:4px;'>{r.title}</h3>
        <p><b>Act:</b> {r.act} | <b>Provision:</b> {r.provision} | <b>Status:</b> {r.status}</p>
        {sec_html}
        {borderline_html}
        <p><b>Why this applies:</b><br>{r.explanation}</p>
        <p><b>Action Required:</b><br>{r.action_required}</p>
        <p><b>Due Dates ({r.frequency}):</b> {r.due_dates or 'N/A'}</p>
        <p><b>Penalty / Consequence:</b> {r.penalty_note or 'N/A'}</p>
        <p><b>Triggered Input Values:</b></p>
        <ul>{inputs_html or '<li>Static / entity-level rule</li>'}</ul>
        <p style='font-size:8.5pt; color:#64748B;'><b>Source:</b> {r.source_notification} | <b>Last Reviewed:</b> {r.last_reviewed_date}</p>
        {verify_badge}
        """
        self.detail_pane.setHtml(html)

    def _populate_gaps(self) -> None:
        # Clear existing widgets
        while self.gaps_layout.count():
            item = self.gaps_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._doc_checkboxes.clear()

        if not self._summary or not self._summary.registration_gaps:
            lbl = QLabel("No registration gaps detected! All triggered registrations are already marked as held.")
            lbl.setStyleSheet("color: #0F766E; font-weight: 600; padding: 12px;")
            self.gaps_layout.addWidget(lbl)
            self.gaps_layout.addStretch()
            return

        checklists = get_gap_checklists(self._summary.registration_gaps)
        for cl in checklists:
            grp = QGroupBox(f"{cl.registration_name} ({cl.registration_ref}) — GAP")
            glay = QVBoxLayout(grp)
            meta = QLabel(
                f"<b>Portal:</b> {cl.portal_name} | <b>Form:</b> {cl.form_number} | "
                f"<b>Timeline:</b> {cl.timeline} | <b>Govt Fee:</b> {cl.govt_fee_note}"
            )
            meta.setWordWrap(True)
            glay.addWidget(meta)

            saved_checked = set(self._doc_progress.get(cl.registration_ref, []))
            checks: List[QCheckBox] = []
            for doc in cl.get_documents(self._constitution):
                cb = QCheckBox(doc)
                cb.setChecked(doc in saved_checked)
                glay.addWidget(cb)
                checks.append(cb)
            self._doc_checkboxes[cl.registration_ref] = checks
            self.gaps_layout.addWidget(grp)

        self.gaps_layout.addStretch()

    def get_doc_progress(self) -> Dict[str, List[str]]:
        """Return currently ticked document checklist items by registration_ref."""
        progress: Dict[str, List[str]] = dict(self._doc_progress)
        for ref, checks in self._doc_checkboxes.items():
            progress[ref] = [cb.text() for cb in checks if cb.isChecked()]
        return progress

    def _populate_calendar(self) -> None:
        if not self._summary:
            self.cal_table.setRowCount(0)
            return
        items = self._summary.calendar_items
        self.cal_table.setRowCount(len(items))
        for row, item in enumerate(items):
            self.cal_table.setItem(row, 0, QTableWidgetItem(item["frequency"]))
            self.cal_table.setItem(row, 1, QTableWidgetItem(item["act"]))
            self.cal_table.setItem(row, 2, QTableWidgetItem(f"{item['title']} ({item['provision']})"))
            self.cal_table.setItem(row, 3, QTableWidgetItem(item["status"]))
            self.cal_table.setItem(row, 4, QTableWidgetItem(item["due_dates"]))
