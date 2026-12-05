"""Folder monitoring mode: watches the download folder and processes files once downloads settle."""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from utils.logging_utils import get_logger

log = get_logger("monitor")


class FolderMonitor:
    """Runs `on_batch(list_of_paths)` when new files have been quiet for `settle_seconds`.
    Uses watchdog when available, otherwise polls. Pause/resume/stop are thread-safe."""

    def __init__(self, folder: Path, on_batch: Callable[[list[Path]], None], settle_seconds: float = 15,
                 poll_seconds: float = 5):
        self.folder = Path(folder)
        self.on_batch = on_batch
        self.settle = settle_seconds
        self.poll = poll_seconds
        self._pending: dict[str, float] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._thread: threading.Thread | None = None
        self._observer = None
        self._known: set[str] = set()

    # watchdog callback
    def _touch(self, path: str):
        with self._lock:
            self._pending[path] = time.time()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._known = {str(p) for p in self.folder.iterdir() if p.is_file()} if self.folder.exists() else set()
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
            mon = self

            class H(FileSystemEventHandler):
                def on_created(self, e):
                    if not e.is_directory:
                        mon._touch(e.src_path)

                def on_modified(self, e):
                    if not e.is_directory:
                        mon._touch(e.src_path)

                def on_moved(self, e):
                    if not e.is_directory:
                        mon._touch(e.dest_path)
            self._observer = Observer()
            self._observer.schedule(H(), str(self.folder), recursive=False)
            self._observer.start()
        except Exception as e:
            log.info("watchdog unavailable (%s); polling", e.__class__.__name__)
            self._observer = None
        self._thread = threading.Thread(target=self._loop, name="FolderMonitor", daemon=True)
        self._thread.start()

    def _loop(self):
        while not self._stop.wait(self.poll):
            if self._observer is None and self.folder.exists():
                for p in self.folder.iterdir():
                    if p.is_file() and str(p) not in self._known:
                        self._known.add(str(p))
                        self._touch(str(p))
            if self._paused.is_set():
                continue
            now = time.time()
            with self._lock:
                ready = [p for p, t in self._pending.items() if now - t >= self.settle]
                for p in ready:
                    self._pending.pop(p, None)
            ready_paths = [Path(p) for p in ready if Path(p).exists() and not Path(p).name.startswith((".tjc_", "~$"))]
            if ready_paths:
                try:
                    self.on_batch(ready_paths)
                except Exception:
                    log.exception("monitor batch failed")

    def pause(self):
        self._paused.set()

    def resume(self):
        self._paused.clear()

    @property
    def paused(self) -> bool:
        return self._paused.is_set()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def stop(self):
        self._stop.set()
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
        if self._thread:
            self._thread.join(timeout=10)
