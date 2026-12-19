"""Application context: wires the local engines together (no GUI dependency)."""
from __future__ import annotations

from ..app_paths import AppPaths
from .audit_log import log_event
from .classifier import ClassifierService
from .db import Database
from .metadata import ClientMatcher
from .ocr import OcrEngine
from .settings import Settings


class AppContext:
    def __init__(self, paths: AppPaths | None = None, bootstrap_model: bool = True):
        paths = paths or AppPaths.default()
        self.paths = AppPaths(paths.root.resolve()).ensure()  # long-form path (no 8.3 short names)
        self.db = Database(self.paths.database)
        self.settings = Settings(self.db)
        self.ocr = OcrEngine(self.settings.get("tesseract_path") or "")
        self.classifier = ClassifierService(self.db, self.paths.models,
                                            float(self.settings.get("classification_threshold") or 0.6))
        if bootstrap_model:
            try:
                if self.classifier.bootstrap():
                    log_event(self.db, "application_initialised", str(self.paths.root),
                              details="First run: database created and baseline model trained on synthetic data")
            except Exception as exc:  # classification degrades to rules only
                self.classifier.load_error = f"Baseline model training failed: {exc}"
        self.monitor = None  # set by the GUI / caller (MonitorService)

    def client_matcher(self) -> ClientMatcher:
        return ClientMatcher.from_db(self.db)

    def protected_paths(self) -> list:
        out = [self.paths.backups]
        dest = self.settings.get("backup_destination")
        if dest:
            from pathlib import Path
            out.append(Path(dest))
        return out

    def reopen(self) -> None:
        """Re-open the database after a restore."""
        self.db.close_all()
        self.db = Database(self.paths.database)
        self.settings = Settings(self.db)
        self.classifier = ClassifierService(self.db, self.paths.models,
                                            float(self.settings.get("classification_threshold") or 0.6))

    def close(self) -> None:
        if self.monitor is not None:
            try:
                self.monitor.stop()
            except Exception:
                pass
        self.db.close_all()
