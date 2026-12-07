"""Shared application state handed to every screen."""
from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from core.document_reader import DocumentReader
from core.index_builder import build_index
from core.ocr_engine import OCREngine
from core.processing_engine import ProcessingEngine
from core.structure_learning import learn_and_apply
from database.database_manager import Database, load_settings
from utils.paths import default_reports_dir


class AppContext(QObject):
    settings_changed = Signal()
    data_changed = Signal()          # clients / batches / history changed
    navigate = Signal(str)           # page key
    index_status = Signal(str)       # progress text of the automatic client index build
    index_done = Signal(object)      # BuildResult

    def __init__(self, db: Database):
        super().__init__()
        self.db = db
        self.settings = load_settings(db)
        self.ocr = OCREngine(self.settings.get("ocr_languages"))
        self.passwords: dict[str, str] = {}   # memory only, cleared when the app closes
        self.last_results = []
        self.monitor = None
        self.index_running = False
        self._index_cancel = threading.Event()
        self.last_index_result = None

    def save(self, key: str, value) -> None:
        self.db.set_setting(key, value)
        self.settings[key] = value

    def save_many(self, values: dict) -> None:
        for k, v in values.items():
            self.save(k, v)
        if any(k in values for k in ("ocr_languages",)):
            self.ocr = OCREngine(self.settings.get("ocr_languages"))
        self.settings_changed.emit()

    def engine(self) -> ProcessingEngine:
        e = ProcessingEngine(self.db, dict(self.settings), ocr=self.ocr)
        e.passwords = self.passwords
        return e

    def report_dir(self) -> Path:
        return Path(self.settings.get("report_dir") or default_reports_dir())

    def is_configured(self) -> tuple[bool, str]:
        s = self.settings
        if not s.get("download_folder") or not Path(s["download_folder"]).is_dir():
            return False, "Choose the common download folder in Settings."
        if not s.get("client_root") or not Path(s["client_root"]).is_dir():
            return False, "Choose the client master directory in Settings."
        return True, ""

    # ---- automatic set-up -------------------------------------------------------
    def learn_structure(self, path: str) -> dict:
        res = learn_and_apply(self.db, path)
        for k in ("fy_format", "month_format", "ay_format", "quarter_format"):
            self.settings[k] = res[k]
        self.save("structure_template", res["source"])
        self.save("structure_learned", bool(res["suggested_templates"]))
        self.settings_changed.emit()
        return res

    def start_index_build(self, rescan: bool = False) -> bool:
        """Build / update the client index in the background. Returns False if one is already running."""
        if self.index_running or not self.settings.get("client_root"):
            return False
        from ui.widgets import run_in_thread
        self.index_running = True
        self._index_cancel.clear()
        reader = DocumentReader(self.ocr, self.settings.get("ocr_enabled", True))
        settings = dict(self.settings)

        def job(progress):
            return build_index(self.db, settings, reader, progress=progress, rescan=rescan, cancel=self._index_cancel)

        def done(res):
            self.index_running = False
            self.last_index_result = res
            learned = ""
            if res.template_dropped and not res.template_folder:
                self.settings["structure_template"] = ""
                self.settings["structure_learned"] = False
                learned = (f"The folder structure learned from {Path(res.template_dropped).name} was dropped because "
                           "its folders were created by TJC SmartFiling itself. Choose your sample folder structure "
                           "in Settings. ")
                self.settings_changed.emit()
            if res.template_folder:
                tr = res.template_result or {}
                for k in ("fy_format", "month_format", "ay_format", "quarter_format"):
                    if k in tr:
                        self.settings[k] = tr[k]
                self.settings["structure_template"] = res.template_folder
                self.settings["structure_learned"] = True
                learned = (f"Folder structure learned automatically from {Path(res.template_folder).name} "
                           f"({len(tr.get('suggested_templates') or {})} document types). ")
                self.settings_changed.emit()
            msg = learned + (f"Client index ready: {res.clients} clients ({res.new_clients} new), {res.verified_clients} verified "
                   f"automatically from their own documents, {res.identifiers_accepted} identifier(s) recorded"
                   + (f", {res.suggestions} to confirm on the Client Master" if res.suggestions else "") + ".")
            if res.discrepancies:
                msg += f" {len(res.discrepancies)} folder discrepancy(ies) - see Client Index Reconciliation."
            self.index_status.emit(msg)
            self.index_done.emit(res)
            self.data_changed.emit()

        def fail(m):
            self.index_running = False
            self.index_status.emit("Client index could not be built: " + m)

        run_in_thread(self, job, on_done=done, on_fail=fail,
                      on_progress=lambda i, n, m: self.index_status.emit(m))
        return True

    def stop_index_build(self):
        self._index_cancel.set()
