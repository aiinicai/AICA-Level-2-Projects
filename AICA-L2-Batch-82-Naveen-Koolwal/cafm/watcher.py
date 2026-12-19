"""Downloads watcher: watchdog events -> debounce -> wait until stable -> pipeline."""
from __future__ import annotations
import os, queue, threading, logging, time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from .db import connect
from .routing import process_new_file, wait_until_stable
from .classifier import Classifier

log = logging.getLogger("cafm.watch")


class _Handler(FileSystemEventHandler):
    def __init__(self, q, ignore_ext):
        self.q, self.ignore = q, tuple(ignore_ext)

    def _push(self, p):
        if not p.lower().endswith(self.ignore) and not os.path.basename(p).startswith("~$"):
            self.q.put(p)

    def on_created(self, e):
        if not e.is_directory:
            self._push(e.src_path)

    def on_moved(self, e):
        if not e.is_directory:
            self._push(e.dest_path)


class DownloadsWatcher:
    def __init__(self, cfg, on_event=None):
        self.cfg, self.on_event = cfg, on_event or (lambda ev: None)
        self.q: queue.Queue = queue.Queue()
        self.obs = None
        self.worker = None
        self.stop_ev = threading.Event()
        self.pending: set[str] = set()

    @property
    def running(self): return self.obs is not None

    def start(self):
        w = self.cfg["watcher"]
        folders = [f for f in w["folders"] if os.path.isdir(f)]
        if not folders:
            raise RuntimeError("No valid folders to watch. Add a folder in Downloads Automation.")
        self.stop_ev.clear()
        self.obs = Observer()
        h = _Handler(self.q, w["ignore_ext"])
        for f in folders:
            self.obs.schedule(h, f, recursive=False)
        self.obs.start()
        self.worker = threading.Thread(target=self._loop, name="cafm-watch-worker", daemon=True)
        self.worker.start()
        self.on_event({"action": "started", "detail": "; ".join(folders)})

    def stop(self):
        self.stop_ev.set()
        if self.obs:
            self.obs.stop(); self.obs.join(5); self.obs = None
        self.on_event({"action": "stopped", "detail": ""})

    def _loop(self):
        conn = connect(self.cfg["database_path"])
        clf = Classifier(conn, self.cfg)
        last_reload = time.time()
        while not self.stop_ev.is_set():
            try:
                p = self.q.get(timeout=1)
            except queue.Empty:
                continue
            if p in self.pending or not os.path.exists(p):
                continue
            self.pending.add(p)
            try:
                self.on_event({"action": "detected", "detail": p, "path": p})
                if not wait_until_stable(p, self.cfg["watcher"]["stable_seconds"]):
                    self.on_event({"action": "error", "detail": f"file never became stable: {p}", "path": p})
                    continue
                if time.time() - last_reload > 60:
                    clf.reload(); last_reload = time.time()
                ev = process_new_file(self.cfg, p, conn, clf)
                self.on_event(ev)
            except Exception as e:  # noqa: BLE001
                log.exception("watcher error")
                self.on_event({"action": "error", "detail": str(e), "path": p})
            finally:
                self.pending.discard(p)
        conn.close()
