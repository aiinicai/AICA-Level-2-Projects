"""
Reads Upasthiti's settings file: config.ini.

config.ini sits next to manage.py (or next to Upasthiti.exe). It is created
automatically, with safe defaults and a fresh secret key, the first time the
app starts. Edit it with Notepad to switch the database or the port.

You can point to a different file with the UPASTHITI_CONFIG environment variable.
"""
import configparser
import os
import secrets
import sys
from pathlib import Path


def app_dir() -> Path:
    """Folder that holds config.ini: next to the .exe when frozen, else the project root."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


DEFAULT_CONFIG = """\
; ---------------------------------------------------------------
; Upasthiti settings. Restart Upasthiti after changing this file.
; ---------------------------------------------------------------

[database]
; engine = postgresql  (recommended for the office: safer, many users)
; engine = sqlite      (single file, fine for trying the app out)
engine = sqlite
name = upasthiti
user = upasthiti
password =
host = localhost
port = 5432
; Folder holding pg_dump.exe / pg_restore.exe (needed for PostgreSQL backups).
; Leave blank if they are on the PATH.
pg_bin =

[server]
; 0.0.0.0 lets other PCs on the office network open the app.
host = 0.0.0.0
port = 8000

[paths]
; Where logos, the SQLite file and archived import files are kept.
data_dir = data

[security]
; Never share this key. It is created automatically.
secret_key = {secret}
; Log users out after this many hours of inactivity.
session_hours = 9
"""


def load_config() -> configparser.ConfigParser:
    path = Path(os.environ.get("UPASTHITI_CONFIG", app_dir() / "config.ini"))
    if not path.exists():
        path.write_text(DEFAULT_CONFIG.format(secret=secrets.token_urlsafe(50)), encoding="utf-8")
    cfg = configparser.ConfigParser()
    cfg.read(path, encoding="utf-8")
    cfg["_meta"] = {"path": str(path)}
    return cfg


def data_dir(cfg) -> Path:
    d = Path(cfg.get("paths", "data_dir", fallback="data"))
    if not d.is_absolute():
        d = app_dir() / d
    d.mkdir(parents=True, exist_ok=True)
    return d
