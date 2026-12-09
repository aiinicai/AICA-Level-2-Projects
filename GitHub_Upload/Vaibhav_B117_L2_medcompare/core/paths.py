"""Resource and per-user path helpers (work from source and from a frozen PyInstaller bundle)."""
from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

_SESSION_DIR: Path | None = None


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """Folder that contains data/ (the project root, or sys._MEIPASS when frozen)."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    return app_root().joinpath(*parts)


def app_data_dir() -> Path:
    """%APPDATA%\\MedCompare (override with MEDCOMPARE_HOME for tests)."""
    override = os.environ.get("MEDCOMPARE_HOME")
    if override:
        base = Path(override)
    else:
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "MedCompare"
    base.mkdir(parents=True, exist_ok=True)
    return base


def logs_dir() -> Path:
    p = app_data_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def cache_dir() -> Path:
    return app_data_dir() / "cache"


def session_temp_dir() -> Path:
    """Per-session temp folder (page images). Wiped on exit."""
    global _SESSION_DIR
    if _SESSION_DIR is None or not _SESSION_DIR.exists():
        _SESSION_DIR = Path(tempfile.mkdtemp(prefix="medcompare_"))
        atexit.register(wipe_session_temp)
    return _SESSION_DIR


def wipe_session_temp() -> None:
    global _SESSION_DIR
    if _SESSION_DIR is not None:
        shutil.rmtree(_SESSION_DIR, ignore_errors=True)
        _SESSION_DIR = None
