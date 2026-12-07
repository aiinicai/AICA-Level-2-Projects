"""Automatic backups: one copy of the database per day (default 01:00), kept for 5 days. Folder, time and days are settings."""
import json
import os
import re
import sqlite3
from datetime import datetime, time

from . import db

NAME_RE = re.compile(r"^familytasks-(\d{4}-\d{2}-\d{2})_(\d{4})\.db$")
DEFAULTS = {"backup_dir": "", "backup_time": "01:00", "backup_keep_days": 5}


def get_settings() -> dict:
    out = dict(DEFAULTS)
    try:
        with db.connect() as c:
            for r in c.execute("SELECT key, value FROM settings WHERE key IN ('backup_dir','backup_time','backup_keep_days')"):
                out[r["key"]] = json.loads(r["value"])
    except sqlite3.Error:
        pass
    return out


def default_folder() -> str:
    return os.environ.get("FAMILYTASKS_BACKUP_DIR") or os.path.join(os.path.dirname(os.path.abspath(db.DB_PATH)), "backups")


def check_folder(path: str) -> str:
    """Make sure a folder can be used; returns its absolute path or raises ValueError with a plain message."""
    p = os.path.abspath(os.path.expanduser((path or "").strip() or default_folder()))
    try:
        os.makedirs(p, exist_ok=True)
        probe = os.path.join(p, ".write-test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
    except OSError as e:
        raise ValueError(f"Cannot write to that folder ({e.strerror or e})")
    return p


def save_settings(patch: dict) -> dict:
    cur = get_settings()
    new = {**cur, **{k: v for k, v in patch.items() if k in DEFAULTS and v is not None}}
    if hm(new["backup_time"]) is None:
        raise ValueError("Backup time must look like 01:00")
    if not isinstance(new["backup_keep_days"], int) or not 1 <= new["backup_keep_days"] <= 60:
        raise ValueError("Keep days must be between 1 and 60")
    if "backup_dir" in patch and patch["backup_dir"] is not None:
        new["backup_dir"] = "" if not str(patch["backup_dir"]).strip() else check_folder(str(patch["backup_dir"]))
        check_folder(new["backup_dir"])
    with db.connect() as c:
        for k in DEFAULTS:
            c.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, json.dumps(new[k])))
    return {**new, "folder": folder()}


def hm(text):
    try:
        h, m = (int(x) for x in str(text).split(":")[:2])
        return time(h, m)
    except (ValueError, TypeError):
        return None


def folder() -> str:
    d = get_settings()["backup_dir"] or default_folder()
    os.makedirs(d, exist_ok=True)
    return d


def make(now: datetime | None = None) -> dict:
    """Copy the live database (safe while the app is running)."""
    now = now or datetime.now()
    name = f"familytasks-{now:%Y-%m-%d_%H%M}.db"
    path = os.path.join(folder(), name)
    src = sqlite3.connect(db.DB_PATH)
    try:
        dst = sqlite3.connect(path)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    prune(now)
    return info(name)


def info(name: str) -> dict:
    p = os.path.join(folder(), name)
    st = os.stat(p)
    m = NAME_RE.match(name)
    return {"name": name, "size": st.st_size, "created": f"{m.group(1)}T{m.group(2)[:2]}:{m.group(2)[2:]}"}


def list_all() -> list[dict]:
    names = sorted((n for n in os.listdir(folder()) if NAME_RE.match(n)), reverse=True)
    return [info(n) for n in names]


def prune(now: datetime):
    keep_days = get_settings()["backup_keep_days"]
    days = []
    for b in list_all():                                   # newest first: keep the latest copy of each of the last N days
        day = b["created"][:10]
        if day not in days:
            if len(days) < keep_days:
                days.append(day)
                continue
        elif day in days:
            continue
        os.remove(os.path.join(folder(), b["name"]))
    seen = set()
    for b in list_all():                                   # extra copies on the same day: keep only the newest
        day = b["created"][:10]
        if day in seen:
            os.remove(os.path.join(folder(), b["name"]))
        seen.add(day)


def ensure_daily(now: datetime) -> bool:
    """Called by the scheduler: make today's backup once, after the backup time (or at the first start after it)."""
    at = hm(get_settings()["backup_time"]) or time(1, 0)
    if now.time() < at:
        return False
    if any(b["created"].startswith(now.strftime("%Y-%m-%d")) for b in list_all()):
        return False
    make(now)
    return True


def path_for(name: str) -> str | None:
    if not NAME_RE.match(name or ""):
        return None
    p = os.path.join(folder(), name)
    return p if os.path.isfile(p) else None


def restore(name_or_path: str):
    """Put a backup back (run with the app stopped). The current database is kept as .before-restore."""
    src = name_or_path if os.path.isfile(name_or_path) else path_for(name_or_path)
    if not src:
        raise FileNotFoundError(name_or_path)
    test = sqlite3.connect(src)
    try:
        if test.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("That backup file is damaged")
        test.execute("SELECT COUNT(*) FROM members")
    finally:
        test.close()
    if os.path.exists(db.DB_PATH):
        os.replace(db.DB_PATH, db.DB_PATH + ".before-restore")
    for ext in ("-wal", "-shm"):
        if os.path.exists(db.DB_PATH + ext):
            os.remove(db.DB_PATH + ext)
    s, d = sqlite3.connect(src), sqlite3.connect(db.DB_PATH)
    try:
        s.backup(d)
    finally:
        s.close()
        d.close()
