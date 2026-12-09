"""Background workers: the GUI thread never runs OCR or exports."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QObject, Signal, Slot

from core.models import Report
from core.pipeline import process_file
from core.settings import Settings


class BatchWorker(QObject):
    """Reads a list of PDFs one after another. Cancel stops at the next checkpoint inside the current file."""

    file_started = Signal(int)                       # row id
    file_progress = Signal(int, str, int, int)       # row id, stage, done, total
    file_done = Signal(int, object)                  # row id, Report
    finished = Signal()

    def __init__(self, jobs: list[tuple[int, str, Optional[str], int]], settings: Settings) -> None:
        super().__init__()
        self._jobs = jobs                            # (row id, path, password or None, sequence)
        self._settings = settings
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    @Slot()
    def run(self) -> None:
        try:
            for rid, path, pw, seq in self._jobs:
                if self._cancel:
                    rep = Report(source_file=path, sequence=seq, status="Cancelled", error="Cancelled by the user.")
                    self.file_done.emit(rid, rep)
                    continue
                self.file_started.emit(rid)
                rep = process_file(path, pw, self._settings,
                                   progress=lambda st, d, t, rid=rid: self.file_progress.emit(rid, st, d, t),
                                   cancel=lambda: self._cancel, sequence=seq)
                self.file_done.emit(rid, rep)
        finally:
            self.finished.emit()


class FuncWorker(QObject):
    """Runs one function (used for exports) off the GUI thread."""

    done = Signal(object)            # result
    failed = Signal(str)             # plain-language message only (never file contents)
    finished = Signal()

    def __init__(self, fn: Callable[[], object]) -> None:
        super().__init__()
        self._fn = fn

    @Slot()
    def run(self) -> None:
        try:
            self.done.emit(self._fn())
        except PermissionError:
            self.failed.emit("The file could not be written. It may be open in another program, or the folder is read-only.")
        except OSError as e:
            self.failed.emit(f"The file could not be saved ({type(e).__name__}). Check the folder and free disk space.")
        except Exception as e:  # noqa: BLE001
            from core.logutil import get_logger

            get_logger("export").exception("export failed")
            self.failed.emit(f"The export failed ({type(e).__name__}).")
        finally:
            self.finished.emit()
