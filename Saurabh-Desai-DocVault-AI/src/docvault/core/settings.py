"""Application settings persisted in the local database (JSON values)."""
from __future__ import annotations

import json

from ..util import now_iso
from .audit_log import log_event

DEFAULTS: dict = {
    "theme": "dark",
    "max_file_size_mb": 100,
    "include_extensions": "",
    "excluded_extensions": ".exe,.dll,.sys,.lnk,.url,.ini,.db-wal,.db-shm",
    "excluded_folder_names": "$RECYCLE.BIN,System Volume Information,.git,__pycache__,node_modules",
    "excluded_paths": [],
    "include_hidden": False,
    "skip_temp_files": True,
    "ocr_enabled": True,
    "tesseract_path": "",
    "classification_threshold": 0.60,
    "store_extracted_text": False,
    "mask_identifiers": True,
    "debounce_seconds": 2.0,
    "stability_seconds": 1.5,
    "reconcile_minutes": 30,
    "health_check_seconds": 10,
    "backup_reminder_days": 7,
    "backup_destination": "",
    "auto_backup_enabled": False,
    "auto_backup_hours": 24,
    "auto_backup_secret": "",
    "close_to_tray": True,
    "hierarchy": "A",
    "custom_hierarchy": "client/financial_year/category",
    "naming_template": "{client}_{category}_{fy}_{date}_{ref}",
    "duplicate_policy": "leave",
    "demo_mode_seen": False,
}

SENSITIVE_KEYS = {"auto_backup_secret"}


class Settings:
    def __init__(self, db):
        self.db = db
        self._cache: dict = {}
        self.reload()

    def reload(self) -> None:
        self._cache = {}
        for r in self.db.query("SELECT key, value FROM app_settings"):
            try:
                self._cache[r["key"]] = json.loads(r["value"])
            except (TypeError, ValueError):
                self._cache[r["key"]] = r["value"]

    def get(self, key: str, default=None):
        if key in self._cache:
            return self._cache[key]
        if default is not None:
            return default
        return DEFAULTS.get(key)

    def set(self, key: str, value, log: bool = True) -> None:
        old = self.get(key)
        if old == value and key in self._cache:
            return
        self.db.execute(
            "INSERT INTO app_settings(key, value, updated_at) VALUES (?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (key, json.dumps(value), now_iso()))
        self._cache[key] = value
        if log:
            if key in SENSITIVE_KEYS:
                log_event(self.db, "settings_changed", key, "[protected]", "[protected]")
            else:
                log_event(self.db, "settings_changed", key, old, value)

    def all(self) -> dict:
        merged = dict(DEFAULTS)
        merged.update(self._cache)
        return merged

    def export_safe(self) -> dict:
        return {k: v for k, v in self.all().items() if k not in SENSITIVE_KEYS}

    # convenience parsers -------------------------------------------------------------
    @staticmethod
    def parse_ext_list(value: str) -> set[str]:
        out = set()
        for part in (value or "").replace(";", ",").split(","):
            p = part.strip().lower()
            if p:
                out.add(p if p.startswith(".") else "." + p)
        return out

    @staticmethod
    def parse_name_list(value: str) -> set[str]:
        return {p.strip().lower() for p in (value or "").replace(";", ",").split(",") if p.strip()}
