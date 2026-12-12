"""Filesystem locations used by the application.

Two places:

* the **app folder** (ROOT) holds the program and its shipped defaults
  (profiles, default cleaning rules, default synonyms). It is only read, so the
  app also works when installed under C:\\Program Files.
* the **user folder** (USER_DIR) holds everything a user creates: the local
  database, logs, the app password, saved templates, edited rules and
  synonyms, and generated sample files. Default:
  %LOCALAPPDATA%\\PayrollStudio on Windows; override with the STUDIO_HOME
  environment variable (the tests use this).
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parent.parent


def _user_dir() -> Path:
    env = os.environ.get("STUDIO_HOME")
    if env:
        return Path(env).expanduser().resolve()
    base = os.environ.get("LOCALAPPDATA")
    return (Path(base) / "PayrollStudio") if base else (Path.home() / ".payroll_studio")


USER_DIR: Path = _user_dir()

# Shipped, read-only defaults (app folder).
CONFIG_DIR: Path = ROOT / "config"
PROFILES_DIR: Path = CONFIG_DIR / "profiles"
DEFAULT_RULES_DIR: Path = CONFIG_DIR / "rules"
DEFAULT_SYNONYMS_FILE: Path = CONFIG_DIR / "synonyms.json"
SAMPLE_DIR: Path = ROOT / "sample_data"  # generator code only

# User data (written at run time).
USER_CONFIG_DIR: Path = USER_DIR / "config"
USER_PROFILES_DIR: Path = USER_CONFIG_DIR / "profiles"
TEMPLATES_DIR: Path = USER_CONFIG_DIR / "templates"
RULES_DIR: Path = USER_CONFIG_DIR / "rules"
SYNONYMS_FILE: Path = USER_CONFIG_DIR / "synonyms.json"
APP_SETTINGS_FILE: Path = USER_CONFIG_DIR / "app_settings.json"
DATA_DIR: Path = USER_DIR / "data"
DB_FILE: Path = DATA_DIR / "studio.duckdb"
LOG_DIR: Path = USER_DIR / "logs"
SAMPLE_FILES_DIR: Path = USER_DIR / "sample_files"


def ensure_dirs() -> None:
    """Create the user folders and bring over settings from an older version once."""
    for d in (USER_CONFIG_DIR, TEMPLATES_DIR, RULES_DIR, DATA_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)
    _migrate_legacy()


def _migrate_legacy() -> None:
    """Versions before 1.1 kept user files in the app folder: copy them once, never overwrite."""
    legacy = [(CONFIG_DIR / "app_settings.json", APP_SETTINGS_FILE)]
    old_templates = CONFIG_DIR / "templates"
    if old_templates.is_dir():
        legacy += [(p, TEMPLATES_DIR / p.name) for p in old_templates.glob("*.json")]
    for src, dst in legacy:
        if src.is_file() and not dst.exists():
            try:
                shutil.copy2(src, dst)
            except OSError:
                pass
