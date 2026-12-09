"""Main window: load -> review (mandatory) -> export."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Optional

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QProgressBar, QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from core import paths
from core.grouping import resolve_groups
from core.models import Report
from core.patient import plan_grouping
from core.pipeline import collect_pdfs
from core.settings import Settings, load_settings, save_settings
from export import files as exfiles
from export.model import ExportModel, build_model

from . import theme
from .common import disclaimer_label, hint
from .dialogs import DateDialog, IdentityDialog, PasswordDialog, SettingsDialog, TrendPickerDialog
from .dropzone import DropZone
from .review import ReviewPanel
from .worker import BatchWorker, FuncWorker

DONE_STATES = ("Done", "Needs review")
MAX_PASSWORD_TRIES = 3


@dataclass
class Entry:
    rid: int
    path: str
    seq: int
    report: Optional[Report] = None
    status: str = "Queued"
    detail: str = ""
    tries: int = 0
    skipped: bool = False

    @property
    def name(self) -> str:
        return os.path.basename(self.path)

    @property
    def usable(self) -> bool:
        return self.report is not None and self.report.status in DONE_STATES and self.report.kind != "empty"


@dataclass
class Group:
    reports: list[Report]
    confirmed: bool = False
    patient_name: str = ""


class MainWindow(QMainWindow):
    batch_finished = Signal()                 # every queued file has been read (or cancelled/failed)
    export_finished = Signal(list)            # paths written

    def __init__(self, settings: Optional[Settings] = None) -> None:
        super().__init__()
        self.settings = settings or load_settings()
        self.setWindowTitle("MedCompare - medical report summary and comparison")
        self.resize(1180, 760)
        theme.apply_theme(self.settings.theme)
        self.entries: list[Entry] = []
        self.groups: list[Group] = []
        self.trend_pick: Optional[list[str]] = None
        self.last_export: list[str] = []
        self._next_id = 0
        self._thread: Optional[QThread] = None
        self._worker: Optional[BatchWorker] = None
        self._pending: list[tuple[int, str, Optional[str], int]] = []
        self._export_thread: Optional[QThread] = None
        self._export_worker: Optional[FuncWorker] = None
        self._last_dir = os.path.join(os.path.expanduser("~"), "Documents")

        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)
        outer.addWidget(disclaimer_label())            # the disclaimer is visible on every screen
        self.setCentralWidget(central)
        self.stack.addWidget(self._build_load_page())
        self.stack.addWidget(self._build_review_page())

    # ============================================================================ load page
    def _build_load_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        head = QHBoxLayout()
        t = QLabel("MedCompare")
        t.setObjectName("h1")
        head.addWidget(t)
        head.addStretch(1)
        head.addWidget(QLabel("Theme:"))
        self.theme_combo = QComboBox()
        for key, label in theme.THEME_CHOICES:
            self.theme_combo.addItem(label, key)
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(self.settings.theme)))
        self.theme_combo.setToolTip("Light, Dark, or follow the Windows setting")
        self.theme_combo.currentIndexChanged.connect(self._theme_changed)
        head.addWidget(self.theme_combo)
        self.settings_btn = QPushButton("Settings and privacy")
        self.settings_btn.clicked.connect(self.open_settings)
        self.reset_btn = QPushButton("Start over")
        self.reset_btn.setToolTip("Forget the loaded reports and delete temporary page images.")
        self.reset_btn.clicked.connect(self.start_over)
        head.addWidget(self.settings_btn)
        head.addWidget(self.reset_btn)
        lay.addLayout(head)
        lay.addWidget(hint("Works completely offline. Add one report to summarise it, or several reports of the same person to compare them over time."))
        self.drop = DropZone()
        self.drop.paths_dropped.connect(self.add_paths)
        lay.addWidget(self.drop)
        self.notice = QLabel("")
        self.notice.setWordWrap(True)
        self.notice.setObjectName("warn")
        lay.addWidget(self.notice)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["File", "Status", "Pages", "Patient", "Report date"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 340)
        self.table.setColumnWidth(1, 220)
        self.table.verticalHeader().setVisible(False)
        lay.addWidget(self.table, 1)

        bar = QHBoxLayout()
        self.remove_btn = QPushButton("Remove selected")
        self.remove_btn.clicked.connect(self.remove_selected)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress_label = QLabel("")
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel_processing)
        self.continue_btn = QPushButton("Review extracted data  →")
        self.continue_btn.setObjectName("primary")
        self.continue_btn.setEnabled(False)
        self.continue_btn.clicked.connect(self.begin_review)
        bar.addWidget(self.remove_btn)
        bar.addWidget(self.progress, 1)
        bar.addWidget(self.progress_label)
        bar.addWidget(self.cancel_btn)
        bar.addWidget(self.continue_btn)
        lay.addLayout(bar)
        return w

    # -- adding files -----------------------------------------------------------------------------
    def add_paths(self, inputs: list[str]) -> None:
        pdfs, rejected = collect_pdfs(list(inputs))
        have = {os.path.normcase(os.path.abspath(e.path)) for e in self.entries}
        added, dups = 0, 0
        for p in pdfs:
            key = os.path.normcase(os.path.abspath(p))
            if key in have:
                dups += 1
                continue
            have.add(key)
            e = Entry(self._next_id, p, len(self.entries))
            self._next_id += 1
            self.entries.append(e)
            self._pending.append((e.rid, p, None, e.seq))
            added += 1
        msgs = []
        if rejected:
            msgs.append("Skipped (only PDF files are accepted): " + ", ".join(rejected[:5]) + (" ..." if len(rejected) > 5 else ""))
        if dups:
            msgs.append(f"{dups} file(s) were already in the list.")
        if not pdfs and not rejected:
            msgs.append("No PDF files were found there.")
        self.notice.setText(" ".join(msgs))
        self._refresh_table()
        if self._pending and self._thread is None:
            self._start_batch()

    def remove_selected(self) -> None:
        if self._thread is not None:
            return
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        for r in rows:
            del self.entries[r]
        for i, e in enumerate(self.entries):
            e.seq = i
        self._refresh_table()

    def _refresh_table(self) -> None:
        self.table.setRowCount(len(self.entries))
        for row, e in enumerate(self.entries):
            rep = e.report
            pat = rep.patient.name if rep and rep.status in DONE_STATES else ""
            date = (rep.dates.used_date or "") if rep and rep.status in DONE_STATES else ""
            status = e.status + (f": {e.detail}" if e.detail else "")
            vals = [e.name, status, str(rep.page_count) if rep and rep.page_count else "", pat, date]
            for c, v in enumerate(vals):
                self.table.setItem(row, c, QTableWidgetItem(v))
        self._update_buttons()

    def _update_buttons(self) -> None:
        busy = self._thread is not None
        self.cancel_btn.setEnabled(busy)
        self.remove_btn.setEnabled(not busy)
        self.reset_btn.setEnabled(not busy)
        self.continue_btn.setEnabled(not busy and any(e.usable for e in self.entries))
        self.drop.setEnabled(True)

    # -- background processing --------------------------------------------------------------------
    def _start_batch(self) -> None:
        jobs, self._pending = self._pending, []
        if not jobs:
            return
        for rid, *_ in jobs:
            self._entry(rid).status = "Queued"
        self._total_jobs, self._done_jobs = len(jobs), 0
        self.progress.setValue(0)
        self._thread = QThread()
        self._worker = BatchWorker(jobs, self.settings)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.file_started.connect(self._on_file_started)
        self._worker.file_progress.connect(self._on_file_progress)
        self._worker.file_done.connect(self._on_file_done)
        self._worker.finished.connect(self._on_batch_finished)
        self._thread.start()
        self._update_buttons()

    def _entry(self, rid: int) -> Entry:
        return next(e for e in self.entries if e.rid == rid)

    def _on_file_started(self, rid: int) -> None:
        e = self._entry(rid)
        e.status, e.detail = "Reading", ""
        self._refresh_table()

    def _on_file_progress(self, rid: int, stage: str, done: int, total: int) -> None:
        e = self._entry(rid)
        e.status, e.detail = stage, f"page {min(done + 1, total)} of {total}"
        frac = (self._done_jobs + (done / total if total else 0)) / max(self._total_jobs, 1)
        self.progress.setValue(int(frac * 100))
        self.progress_label.setText(f"{stage}: {e.name}")
        row = self.entries.index(e)
        if row < self.table.rowCount():
            self.table.setItem(row, 1, QTableWidgetItem(f"{e.status}: {e.detail}"))

    def _on_file_done(self, rid: int, rep: Report) -> None:
        e = self._entry(rid)
        rep.sequence = e.seq
        e.report, e.status, e.detail = rep, rep.status, rep.error
        self._done_jobs += 1
        self.progress.setValue(int(100 * self._done_jobs / max(self._total_jobs, 1)))
        self._refresh_table()

    def _on_batch_finished(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
        self._thread = self._worker = None
        self.progress_label.setText("")
        # password-protected files: ask once per file (the password is used for one attempt and dropped)
        for e in self.entries:
            if e.report is not None and e.report.status == "Password needed" and not e.skipped:
                e.tries += 1
                wrong = e.report.error_code == "WRONG_PASSWORD"
                pw = self._ask_password(e.name, wrong) if e.tries <= MAX_PASSWORD_TRIES else None
                if pw:
                    self._pending.append((e.rid, e.path, pw, e.seq))
                else:
                    e.skipped = True
                    e.status, e.detail = "Skipped", "password not provided"
        if self._pending:
            self._start_batch()
            return
        self.progress.setValue(100 if self.entries else 0)
        self._refresh_table()
        self.batch_finished.emit()

    def cancel_processing(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.progress_label.setText("Cancelling...")

    def is_busy(self) -> bool:
        return self._thread is not None

    # -- dialogs (separate methods so tests can replace them) -------------------------------------
    def _ask_password(self, file_name: str, wrong: bool) -> Optional[str]:
        d = PasswordDialog(file_name, wrong, self)
        return d.password() if d.exec() and d.password() else None

    def _ask_identity(self, a: Report, b: Report, q: dict) -> str:
        d = IdentityDialog(a, b, q, self)
        d.exec()
        return d.choice

    def _ask_date(self, rep: Report) -> Optional[str]:
        d = DateDialog(rep, self)
        return d.iso() if d.exec() else None

    def _confirm_low_confidence(self, n: int) -> bool:
        return QMessageBox.question(self, "Values still need checking",
                                    f"{n} value(s) are still marked as needing a check. Confirm anyway?\n"
                                    "They will be listed on the 'Needs Review' sheet.") == QMessageBox.StandardButton.Yes

    def _choose_save_path(self, default_path: str, flt: str) -> str:
        p, _ = QFileDialog.getSaveFileName(self, "Save summary", default_path, flt)
        return p

    def _choose_trends(self, names: list[str], chosen: list[str]) -> Optional[list[str]]:
        d = TrendPickerDialog(names, chosen, self.settings.max_trend_charts, self)
        return d.selected() if d.exec() else None

    def _theme_changed(self) -> None:
        self.settings.theme = self.theme_combo.currentData()
        theme.apply_theme(self.settings.theme)
        try:
            save_settings(self.settings)
        except OSError:
            pass

    def open_settings(self) -> None:
        d = SettingsDialog(self.settings, self)
        if d.exec():
            save_settings(self.settings)
        if d.cleared:
            self.start_over(confirm=False)

    def start_over(self, confirm: bool = True) -> None:
        if self._thread is not None:
            return
        self.entries.clear()
        self.groups.clear()
        self._pending.clear()
        self.last_export = []
        self.trend_pick = None
        self.notice.setText("")
        paths.wipe_session_temp()
        self._refresh_table()
        self.stack.setCurrentIndex(0)

    # ============================================================================ review
    def _build_review_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        head = QHBoxLayout()
        self.back_btn = QPushButton("← Back to files")
        self.back_btn.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        t = QLabel("Check the extracted data")
        t.setObjectName("h1")
        head.addWidget(self.back_btn)
        head.addWidget(t)
        head.addStretch(1)
        self.group_label = QLabel("Patient group:")
        head.addWidget(self.group_label)
        self.group_combo = QComboBox()
        self.group_combo.currentIndexChanged.connect(self._group_changed)
        head.addWidget(self.group_combo)
        lay.addLayout(head)
        self.skipped_label = QLabel("")
        self.skipped_label.setWordWrap(True)
        self.skipped_label.setObjectName("warn")
        lay.addWidget(self.skipped_label)
        self.panel = ReviewPanel(self.settings)
        self.panel.edited.connect(self._on_edited)
        lay.addWidget(self.panel, 1)

        frame = QFrame()
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        fl = QHBoxLayout(frame)
        self.confirm_btn = QPushButton("Confirm data")
        self.confirm_btn.setObjectName("primary")
        self.confirm_btn.clicked.connect(self.confirm_clicked)
        self.confirm_label = QLabel("Not confirmed: export is disabled until you confirm the data.")
        self.fmt_excel = QCheckBox("Excel")
        self.fmt_excel.setChecked(True)
        self.fmt_pdf = QCheckBox("PDF")
        self.fmt_pdf.setChecked(True)
        self.trend_btn = QPushButton("Trend charts...")
        self.trend_btn.clicked.connect(self.pick_trends)
        self.export_btn = QPushButton("Export")
        self.export_btn.setObjectName("primary")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self.export_clicked)
        for wdg in (self.confirm_btn, self.confirm_label):
            fl.addWidget(wdg)
        fl.addStretch(1)
        for wdg in (self.fmt_excel, self.fmt_pdf, self.trend_btn, self.export_btn):
            fl.addWidget(wdg)
        lay.addWidget(frame)
        self.export_bar = QHBoxLayout()
        self.export_msg = QLabel("")
        self.export_msg.setWordWrap(True)
        lay.addWidget(self.export_msg)
        self.result_box = QVBoxLayout()
        lay.addLayout(self.result_box)
        self.export_progress = QProgressBar()
        self.export_progress.setRange(0, 0)
        self.export_progress.setVisible(False)
        lay.addWidget(self.export_progress)
        return w

    def begin_review(self) -> None:
        usable = [e for e in self.entries if e.usable]
        if not usable:
            QMessageBox.information(self, "Nothing to review", "None of the files could be read. See the status column for the reason.")
            return
        reps = [e.report for e in usable]
        for r in reps:                                          # dates decide the order: never guess silently
            if not r.dates.used_date:
                iso = self._ask_date(r)
                if iso:
                    r.dates.used, r.dates.used_source = iso, "manual"
        plan = plan_grouping(reps)
        idx = resolve_groups(len(reps), plan, lambda q: self._ask_identity(reps[q["a"]], reps[q["b"]], q))
        self.groups = []
        for g in idx:
            members = [reps[i] for i in g]
            name = next((r.patient.name for r in members if r.patient.name), "")
            self.groups.append(Group(members, False, name))
        skipped = [f"{e.name} ({e.status.lower()}{': ' + e.detail if e.detail else ''})" for e in self.entries if not e.usable]
        self.skipped_label.setText("Not included: " + "; ".join(skipped) if skipped else "")
        self.group_combo.blockSignals(True)
        self.group_combo.clear()
        for i, g in enumerate(self.groups):
            self.group_combo.addItem(f"{g.patient_name or 'Unnamed patient'} ({len(g.reports)} report{'s' if len(g.reports) != 1 else ''})")
        self.group_combo.blockSignals(False)
        self.group_combo.setVisible(len(self.groups) > 1)
        self.group_label.setVisible(len(self.groups) > 1)
        self.group_combo.setCurrentIndex(0)
        self._group_changed()
        self.stack.setCurrentIndex(1)

    def current_group(self) -> Optional[Group]:
        i = self.group_combo.currentIndex()
        return self.groups[i] if 0 <= i < len(self.groups) else None

    def _group_changed(self) -> None:
        g = self.current_group()
        if g is None:
            return
        self.panel.load(g.reports, g.patient_name)
        self._set_confirmed(g.confirmed)
        self.trend_pick = None
        self._clear_results()

    # -- confirm gating ---------------------------------------------------------------------------
    def _set_confirmed(self, on: bool) -> None:
        g = self.current_group()
        if g is not None:
            g.confirmed = on
        self.export_btn.setEnabled(on)
        self.confirm_btn.setEnabled(not on)
        self.confirm_label.setText("Data confirmed. You can export." if on else "Not confirmed: export is disabled until you confirm the data.")

    def _on_edited(self) -> None:
        g = self.current_group()
        if g is not None:
            g.patient_name = self.panel.patient_name() or g.patient_name
            if g.confirmed:
                self._set_confirmed(False)            # any change needs a fresh confirmation

    def confirm_clicked(self) -> None:
        g = self.current_group()
        if g is None:
            return
        from core.validate import needs_review

        n = sum(1 for r in g.reports for p in r.parameters if needs_review(p, self.settings) or p.is_unmapped)
        if n and not self._confirm_low_confidence(n):
            return
        g.patient_name = self.panel.patient_name() or g.patient_name
        self._set_confirmed(True)

    # -- export -----------------------------------------------------------------------------------
    def _model(self) -> ExportModel:
        g = self.current_group()
        assert g is not None
        return build_model(g.reports, self.settings, g.patient_name or None, self.trend_pick)

    def pick_trends(self) -> None:
        g = self.current_group()
        if g is None:
            return
        m = build_model(g.reports, self.settings, g.patient_name or None, None)
        names = [r.name for r in m.rows if not r.qualitative and sum(1 for c in r.cells if c is not None and c.value is not None) >= 2]
        if not names:
            QMessageBox.information(self, "Trend charts", "No parameter has two or more numeric values to chart.")
            return
        picked = self._choose_trends(names, [t.name for t in m.trends])
        if picked is not None:
            self.trend_pick = picked or None

    def _clear_results(self) -> None:
        while self.result_box.count():
            it = self.result_box.takeAt(0)
            if it.layout():
                while it.layout().count():
                    w = it.layout().takeAt(0).widget()
                    if w:
                        w.deleteLater()
            elif it.widget():
                it.widget().deleteLater()
        self.export_msg.setText("")
        theme.set_role(self.export_msg, "")

    def export_clicked(self) -> None:
        g = self.current_group()
        if g is None or not g.confirmed:
            return                                              # export is impossible before confirmation
        want_x, want_p = self.fmt_excel.isChecked(), self.fmt_pdf.isChecked()
        if not (want_x or want_p):
            QMessageBox.information(self, "Export", "Tick Excel, PDF or both.")
            return
        model = self._model()
        ext, flt = ("xlsx", "Excel workbook (*.xlsx)") if want_x else ("pdf", "PDF document (*.pdf)")
        default = os.path.join(self._last_dir, f"{model.default_name}.{ext}")
        chosen = self._choose_save_path(default, flt)
        if not chosen:
            return
        folder, base = os.path.dirname(chosen) or self._last_dir, os.path.splitext(os.path.basename(chosen))[0]
        self._last_dir = folder
        self.export_btn.setEnabled(False)
        self.export_progress.setVisible(True)
        self._clear_results()
        self._export_thread = QThread()
        self._export_worker = FuncWorker(lambda: exfiles.export_files(model, folder, base, want_x, want_p, overwrite=True))
        self._export_worker.moveToThread(self._export_thread)
        self._export_thread.started.connect(self._export_worker.run)
        self._export_worker.done.connect(self._on_export_done)
        self._export_worker.failed.connect(self._on_export_failed)
        self._export_worker.finished.connect(self._on_export_finished)
        self._export_thread.start()

    def _on_export_done(self, written: list) -> None:
        self.last_export = list(written)
        self.export_msg.setText("Saved " + str(len(written)) + " file(s).")
        for p in written:
            row = QHBoxLayout()
            row.addWidget(QLabel(p))
            row.addStretch(1)
            b1, b2 = QPushButton("Open file"), QPushButton("Show in folder")
            b1.clicked.connect(lambda _=False, p=p: exfiles.open_file(p))
            b2.clicked.connect(lambda _=False, p=p: exfiles.show_in_folder(p))
            b1.setObjectName("open_file")
            b2.setObjectName("show_folder")
            row.addWidget(b1)
            row.addWidget(b2)
            self.result_box.addLayout(row)

    def _on_export_failed(self, msg: str) -> None:
        self.export_msg.setText(msg)
        theme.set_role(self.export_msg, "error")
        QMessageBox.warning(self, "Export failed", msg)

    def _on_export_finished(self) -> None:
        if self._export_thread is not None:
            self._export_thread.quit()
            self._export_thread.wait()
        self._export_thread = self._export_worker = None
        self.export_progress.setVisible(False)
        g = self.current_group()
        self.export_btn.setEnabled(bool(g and g.confirmed))
        self.export_finished.emit(list(self.last_export))

    def closeEvent(self, event) -> None:
        if self._worker is not None:
            self._worker.cancel()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(5000)
        paths.wipe_session_temp()
        super().closeEvent(event)

