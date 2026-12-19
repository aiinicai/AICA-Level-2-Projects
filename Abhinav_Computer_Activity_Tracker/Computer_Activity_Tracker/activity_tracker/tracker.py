from __future__ import annotations

import os
import platform
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import psutil

try:
    from watchdog.events import FileSystemEventHandler
    from watchdog.observers import Observer
except ImportError:  # File monitoring is optional until requirements are installed.
    FileSystemEventHandler = object
    Observer = None


DB_NAME = "activity_log.db"

EXCLUDED_DIR_NAMES = {
    "$recycle.bin", "system volume information", "__pycache__",
    ".git", ".venv", "venv", "node_modules", "windows", "program files",
    "program files (x86)", "appdata", "temp", "tmp"
}
EXCLUDED_SUFFIXES = {".tmp", ".log", ".cache", ".swp", ".lock", ".part"}


def timestamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def is_excluded(path: str) -> bool:
    p = Path(path)
    parts = {part.lower() for part in p.parts}
    if parts & EXCLUDED_DIR_NAMES:
        return True
    if p.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    return False


class ActivityDatabase:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.lock = threading.Lock()
        self._initialize()

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _initialize(self):
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS activities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    occurred_at TEXT NOT NULL,
                    activity_type TEXT NOT NULL,
                    application TEXT,
                    window_title TEXT,
                    file_path TEXT,
                    details TEXT
                )
            """)

    def add(self, activity_type: str, application: str = "",
            window_title: str = "", file_path: str = "", details: str = ""):
        with self.lock, self._connect() as conn:
            conn.execute("""
                INSERT INTO activities
                (occurred_at, activity_type, application, window_title, file_path, details)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (timestamp(), activity_type, application, window_title, file_path, details))

    def fetch(self, limit: Optional[int] = None):
        query = """SELECT occurred_at, activity_type, application, window_title,
                   file_path, details FROM activities ORDER BY id DESC"""
        if limit:
            query += " LIMIT ?"
            params = (limit,)
        else:
            params = ()
        with self._connect() as conn:
            return conn.execute(query, params).fetchall()

    def application_totals(self):
        rows = self.fetch()
        totals = {}
        # Each foreground-window sample represents one polling interval.
        for row in rows:
            if row[1] == "APP_USAGE" and row[2]:
                totals[row[2]] = totals.get(row[2], 0) + 1
        return sorted(totals.items(), key=lambda item: item[1], reverse=True)


def get_foreground_window():
    """Return (process name, window title); does not capture keystrokes or screen content."""
    system = platform.system()
    if system == "Windows":
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return "", ""
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        title = buffer.value
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            process = psutil.Process(pid.value).name()
        except (psutil.Error, OSError):
            process = ""
        return process, title

    if system == "Darwin":
        # macOS active application name only; window title is intentionally omitted.
        import subprocess
        script = 'tell application "System Events" to get name of first application process whose frontmost is true'
        try:
            name = subprocess.check_output(
                ["osascript", "-e", script], text=True, stderr=subprocess.DEVNULL, timeout=2
            ).strip()
            return name, ""
        except Exception:
            return "", ""

    # Linux: use xdotool when available; gracefully degrade otherwise.
    import subprocess
    try:
        wid = subprocess.check_output(
            ["xdotool", "getactivewindow"], text=True, stderr=subprocess.DEVNULL, timeout=2
        ).strip()
        title = subprocess.check_output(
            ["xdotool", "getwindowname", wid], text=True,
            stderr=subprocess.DEVNULL, timeout=2
        ).strip()
        pid = subprocess.check_output(
            ["xdotool", "getwindowpid", wid], text=True,
            stderr=subprocess.DEVNULL, timeout=2
        ).strip()
        try:
            process = psutil.Process(int(pid)).name()
        except Exception:
            process = ""
        return process, title
    except Exception:
        return "", ""


class _FolderEventHandler(FileSystemEventHandler):
    def __init__(self, database: ActivityDatabase):
        self.database = database

    def on_created(self, event):
        if not event.is_directory and not is_excluded(event.src_path):
            self.database.add("FILE_CREATED", file_path=event.src_path)

    def on_modified(self, event):
        if not event.is_directory and not is_excluded(event.src_path):
            self.database.add("FILE_MODIFIED", file_path=event.src_path)

    def on_deleted(self, event):
        if not event.is_directory and not is_excluded(event.src_path):
            self.database.add("FILE_DELETED", file_path=event.src_path)

    def on_moved(self, event):
        if not event.is_directory and not is_excluded(event.src_path):
            self.database.add(
                "FILE_MOVED", file_path=event.dest_path,
                details=f"Moved from: {event.src_path}"
            )


class ActivityTracker:
    def __init__(self, database: ActivityDatabase, interval: int = 5):
        self.database = database
        self.interval = max(2, interval)
        self._stop = threading.Event()
        self._thread = None
        self._observer = None
        self._watched_folders = []

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def add_folder(self, folder: str):
        path = str(Path(folder).expanduser().resolve())
        if not Path(path).is_dir():
            raise ValueError("Please select an existing folder.")
        if path not in self._watched_folders:
            self._watched_folders.append(path)
        if self.running:
            self._restart_observer()
        return path

    def remove_folder(self, folder: str):
        if folder in self._watched_folders:
            self._watched_folders.remove(folder)
        if self.running:
            self._restart_observer()

    def _restart_observer(self):
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=3)
            self._observer = None
        if Observer and self.running and self._watched_folders:
            self._observer = Observer()
            handler = _FolderEventHandler(self.database)
            for folder in self._watched_folders:
                self._observer.schedule(handler, folder, recursive=True)
            self._observer.start()

    def start(self):
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._restart_observer()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=3)
            self._observer = None

    def _run(self):
        last_key = None
        while not self._stop.is_set():
            app, title = get_foreground_window()
            key = (app, title)
            if app and key != last_key:
                self.database.add("APP_USAGE", application=app, window_title=title)
                last_key = key
            self._stop.wait(self.interval)
