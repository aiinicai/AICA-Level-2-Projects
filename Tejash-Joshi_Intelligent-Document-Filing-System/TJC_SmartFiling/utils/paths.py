"""Locations of application resources and per-user data."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "TJC SmartFiling"
APP_VERSION = "0.3.1"


def resource_dir() -> Path:
    """Folder that holds bundled read-only resources (config, assets)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """Per-user writable folder (database, logs, user rule overrides)."""
    env = os.environ.get("TJC_SMARTFILING_HOME")
    if env:
        base = Path(env)
    else:
        root = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
        base = Path(root) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def db_path() -> Path:
    return data_dir() / "smartfiling.db"


def logs_dir() -> Path:
    p = data_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def user_config_dir() -> Path:
    p = data_dir() / "config"
    p.mkdir(parents=True, exist_ok=True)
    return p


def default_reports_dir() -> Path:
    return Path.home() / "Documents" / "TJC SmartFiling Reports"


def default_backup_dir() -> Path:
    return data_dir() / "backups"
