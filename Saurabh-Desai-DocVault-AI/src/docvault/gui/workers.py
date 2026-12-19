"""Background task execution keeping the GUI responsive (QThreadPool + cancellation tokens)."""
from __future__ import annotations

import threading
import traceback

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class TaskSignals(QObject):
    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(object)


class Task(QRunnable):
    def __init__(self, name: str, fn, critical: bool = False):
        super().__init__()
        self.name, self.fn, self.critical = name, fn, critical
        self.cancel = threading.Event()
        self.signals = TaskSignals()
        self.setAutoDelete(False)

    def _progress(self, i, n, msg):
        self.signals.progress.emit(int(i or 0), int(n or 0), str(msg or ""))

    def run(self):
        try:
            res = self.fn(self.cancel, self._progress)
        except Exception as exc:  # delivered to the GUI as a friendly message
            exc.__dv_traceback__ = traceback.format_exc()
            self.signals.failed.emit(exc)
        else:
            self.signals.finished.emit(res)


class TaskManager(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = QThreadPool.globalInstance()
        self.pool.setMaxThreadCount(max(4, self.pool.maxThreadCount()))
        self.running: list[Task] = []

    def run(self, name, fn, on_done=None, on_error=None, on_progress=None, critical=False) -> Task:
        t = Task(name, fn, critical)
        if on_progress:
            t.signals.progress.connect(on_progress)

        def _done(res):
            self._remove(t)
            if on_done:
                on_done(res)

        def _fail(exc):
            self._remove(t)
            if on_error:
                on_error(exc)
        t.signals.finished.connect(_done)
        t.signals.failed.connect(_fail)
        self.running.append(t)
        self.changed.emit()
        self.pool.start(t)
        return t

    def _remove(self, t):
        if t in self.running:
            self.running.remove(t)
        self.changed.emit()

    def critical_running(self) -> list[str]:
        return [t.name for t in self.running if t.critical]

    def cancel_all(self):
        for t in self.running:
            t.cancel.set()
