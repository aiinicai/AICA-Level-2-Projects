"""Main application window for ComplianceRadar."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from pydantic import ValidationError
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
)

from app.config import APP_NAME, APP_SUBTITLE, APP_VERSION
from app.db.repository import ComplianceRepository
from app.engine import evaluate_assessment, load_rules_for_fy
from app.models.client import ClientAssessmentInput
from app.models.rule import AssessmentSummary
from app.pdf import export_excel_report, export_json_report, generate_pdf_report
from app.ui.input_tabs import ClientInputTabs
from app.ui.results_view import ResultsView
from app.ui.rules_manager import RulesManagerView
from app.ui.settings_dialog import SettingsDialog

logger = logging.getLogger(__name__)


class SavedAssessmentsDialog(QDialog):
    """Dialog to browse, load, or delete saved client assessments from SQLite."""

    def __init__(self, repo: ComplianceRepository, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Load Saved Assessment")
        self.setMinimumSize(680, 380)
        self.repo = repo
        self.selected_id: Optional[int] = None

        lay = QVBoxLayout(self)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["ID", "Client Name", "PAN", "Constitution", "FY / Updated"])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self._accept_selected)
        lay.addWidget(self.table)

        btn_row = QHBoxLayout()
        del_btn = QPushButton("Delete Selected")
        del_btn.setObjectName("secondaryBtn")
        del_btn.clicked.connect(self._delete_selected)
        btn_row.addWidget(del_btn)
        btn_row.addStretch()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Open | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept_selected)
        buttons.rejected.connect(self.reject)
        btn_row.addWidget(buttons)
        lay.addLayout(btn_row)

        self._refresh()

    def _refresh(self) -> None:
        self._items = self.repo.list_assessments()
        self.table.setRowCount(len(self._items))
        for row, meta in enumerate(self._items):
            self.table.setItem(row, 0, QTableWidgetItem(str(meta.id)))
            self.table.setItem(row, 1, QTableWidgetItem(meta.client_name))
            self.table.setItem(row, 2, QTableWidgetItem(meta.pan or "-"))
            self.table.setItem(row, 3, QTableWidgetItem(meta.constitution))
            self.table.setItem(row, 4, QTableWidgetItem(f"{meta.financial_year} ({meta.updated_at})"))

    def _accept_selected(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        self.selected_id = self._items[rows[0].row()].id
        self.accept()

    def _delete_selected(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        meta = self._items[rows[0].row()]
        if (
            QMessageBox.question(
                self, "Confirm Delete", f"Delete saved assessment for '{meta.client_name}'?"
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.repo.delete_assessment(meta.id)
            self._refresh()


class MainWindow(QMainWindow):
    """Primary desktop window for ComplianceRadar."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} – {APP_SUBTITLE} (v{APP_VERSION})")
        self.resize(1240, 820)

        self.repo = ComplianceRepository()
        self._current_assessment_id: Optional[int] = None
        self._last_client: Optional[ClientAssessmentInput] = None
        self._last_summary: Optional[AssessmentSummary] = None

        self._setup_toolbar()

        self.main_tabs = QTabWidget()
        self.input_view = ClientInputTabs()
        self.results_view = ResultsView()
        self.rules_view = RulesManagerView()
        self.rules_view.rules_updated.connect(self._on_rules_updated)

        self.main_tabs.addTab(self.input_view, "Client Profile & Inputs")
        self.main_tabs.addTab(self.results_view, "Assessment Results & Gaps")
        self.main_tabs.addTab(self.rules_view, "Rules Manager")
        self.setCentralWidget(self.main_tabs)

        self.statusBar().showMessage("Ready. Enter client details or click 'Load Sample Pvt Ltd', then press F5.")

    def _setup_toolbar(self) -> None:
        tb = QToolBar("Main Toolbar")
        tb.setMovable(False)
        self.addToolBar(tb)

        act_new = QAction("New", self)
        act_new.triggered.connect(self._new_assessment)
        tb.addAction(act_new)

        act_load = QAction("Load Saved", self)
        act_load.triggered.connect(self._load_assessment)
        tb.addAction(act_load)

        act_save = QAction("Save (Ctrl+S)", self)
        act_save.setShortcut(QKeySequence("Ctrl+S"))
        act_save.triggered.connect(self._save_assessment)
        tb.addAction(act_save)

        tb.addSeparator()

        act_run = QAction("Run Check (F5)", self)
        act_run.setShortcut(QKeySequence("F5"))
        act_run.triggered.connect(self._run_check)
        tb.addAction(act_run)

        tb.addSeparator()

        act_pdf = QAction("Export PDF (Ctrl+P)", self)
        act_pdf.setShortcut(QKeySequence("Ctrl+P"))
        act_pdf.triggered.connect(self._export_pdf)
        tb.addAction(act_pdf)

        act_excel = QAction("Export Excel", self)
        act_excel.triggered.connect(self._export_excel)
        tb.addAction(act_excel)

        act_json = QAction("Export JSON", self)
        act_json.triggered.connect(self._export_json)
        tb.addAction(act_json)

        tb.addSeparator()

        act_settings = QAction("Firm Settings", self)
        act_settings.triggered.connect(self._open_settings)
        tb.addAction(act_settings)

    def _new_assessment(self) -> None:
        self._current_assessment_id = None
        self._last_client = None
        self._last_summary = None
        self.input_view.reset_form()
        self.main_tabs.setCurrentIndex(0)
        self.statusBar().showMessage("Started new client assessment.")

    def _run_check(self) -> bool:
        try:
            client = self.input_view.to_model()
        except ValidationError as exc:
            msgs = "\n".join(f"• {e['loc'][-1]}: {e['msg']}" for e in exc.errors())
            QMessageBox.warning(self, "Input Validation Error", f"Please fix the following inputs:\n\n{msgs}")
            return False
        except Exception as exc:
            QMessageBox.critical(self, "Input Error", str(exc))
            return False

        rules, _ = load_rules_for_fy(client.entity.financial_year)
        summary = evaluate_assessment(rules, client)

        self._last_client = client
        self._last_summary = summary
        self.results_view.set_summary(
            summary,
            client.entity.constitution,
            doc_progress=self.results_view.get_doc_progress(),
        )
        self.main_tabs.setCurrentIndex(1)

        stale_msg = (
            f" | Warning: {summary.stale_rules_count} rule(s) > 6 months old (check Rules Manager)."
            if summary.stale_rules_count
            else ""
        )
        self.statusBar().showMessage(
            f"Assessed '{client.entity.client_name}' (FY {summary.financial_year}): "
            f"{summary.counts['Mandatory']} Mandatory, {summary.counts['Review']} Review, "
            f"{len(summary.registration_gaps)} Registration Gap(s){stale_msg}"
        )
        return True

    def _save_assessment(self) -> None:
        if not self._run_check() or not self._last_client or not self._last_summary:
            return
        doc_prog = self.results_view.get_doc_progress()
        row_id = self.repo.save_assessment(
            self._last_client,
            self._last_summary,
            doc_progress=doc_prog,
            assessment_id=self._current_assessment_id,
        )
        self._current_assessment_id = row_id
        self.statusBar().showMessage(f"Assessment saved to database (ID #{row_id}).")
        QMessageBox.information(self, "Saved", f"Assessment for '{self._last_client.entity.client_name}' saved (ID #{row_id}).")

    def _load_assessment(self) -> None:
        dlg = SavedAssessmentsDialog(self.repo, parent=self)
        if dlg.exec() and dlg.selected_id is not None:
            loaded = self.repo.load_assessment(dlg.selected_id)
            if not loaded:
                return
            client, summary, doc_prog = loaded
            self._current_assessment_id = dlg.selected_id
            self._last_client = client
            self._last_summary = summary
            self.input_view.load_model(client)
            self.results_view.set_summary(summary, client.entity.constitution, doc_progress=doc_prog)
            self.main_tabs.setCurrentIndex(1)
            self.statusBar().showMessage(f"Loaded assessment #{dlg.selected_id}: {client.entity.client_name}")

    def _export_pdf(self) -> None:
        if self._last_summary is None and not self._run_check():
            return
        assert self._last_client and self._last_summary
        safe_name = "".join(c if c.isalnum() or c in "-_ " else "_" for c in self._last_client.entity.client_name).strip()
        default_name = f"ComplianceRadar_{safe_name}_{self._last_summary.financial_year}.pdf"
        path, _ = QFileDialog.getSaveFileName(self, "Export Client PDF Report", default_name, "PDF Files (*.pdf)")
        if not path:
            return
        try:
            firm = self.repo.get_firm_settings()
            generate_pdf_report(
                Path(path),
                self._last_client,
                self._last_summary,
                firm,
                doc_progress=self.results_view.get_doc_progress(),
            )
            QMessageBox.information(self, "PDF Exported", f"Client report saved to:\n{path}")
        except Exception as exc:
            logger.exception("PDF export failed")
            QMessageBox.critical(self, "PDF Export Error", str(exc))

    def _export_excel(self) -> None:
        if self._last_summary is None and not self._run_check():
            return
        assert self._last_client and self._last_summary
        default_name = f"ComplianceRadar_{self._last_summary.financial_year}.xlsx"
        path, _ = QFileDialog.getSaveFileName(self, "Export Excel Workbook", default_name, "Excel Files (*.xlsx)")
        if not path:
            return
        try:
            export_excel_report(Path(path), self._last_client, self._last_summary)
            QMessageBox.information(self, "Excel Exported", f"Workbook saved to:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Excel Export Error", str(exc))

    def _export_json(self) -> None:
        if self._last_summary is None and not self._run_check():
            return
        assert self._last_client and self._last_summary
        default_name = f"ComplianceRadar_{self._last_summary.financial_year}.json"
        path, _ = QFileDialog.getSaveFileName(self, "Export JSON", default_name, "JSON Files (*.json)")
        if not path:
            return
        try:
            export_json_report(Path(path), self._last_client, self._last_summary)
            QMessageBox.information(self, "JSON Exported", f"JSON saved to:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "JSON Export Error", str(exc))

    def _open_settings(self) -> None:
        curr = self.repo.get_firm_settings()
        dlg = SettingsDialog(curr, parent=self)
        if dlg.exec():
            self.repo.save_firm_settings(dlg.get_settings())
            self.statusBar().showMessage("CA Firm settings updated.")

    def _on_rules_updated(self) -> None:
        if self._last_client is not None:
            self._run_check()
