"""
Backup and restore.

A backup is one zip file, e.g. Upasthiti_backup_2026-12-08_190000.zip, holding:
  manifest.json      – what it is and when it was made
  database.dump      – PostgreSQL (pg_dump custom format), or
  database.sqlite3   – SQLite copy
  media/...          – uploaded files such as company logos

Automatic backups run once a day after the hour set in Settings (and straight
away if the last good backup is more than 24 hours old). Only the newest N
backups are kept; older ones are deleted.
"""
import datetime
import json
import logging
import os
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import zipfile
from pathlib import Path

from django.conf import settings
from django.db import connections
from django.utils import timezone

log = logging.getLogger("upasthiti.backup")
PREFIX = "Upasthiti_backup_"
_lock = threading.Lock()


class BackupError(Exception):
    pass


def backup_folder() -> Path:
    from .models import AppSetting
    folder = AppSetting.get().backup_folder.strip()
    path = Path(folder) if folder else settings.DATA_DIR / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _engine():
    return "postgresql" if "postgresql" in settings.DATABASES["default"]["ENGINE"] else "sqlite"


def _pg_tool(name):
    exe = name + (".exe" if os.name == "nt" else "")
    if settings.PG_BIN:
        return str(Path(settings.PG_BIN) / exe)
    found = shutil.which(exe)
    if not found:
        raise BackupError(f"{exe} was not found. Set 'pg_bin' in config.ini to the PostgreSQL bin folder "
                          r"(e.g. C:\Program Files\PostgreSQL\16\bin).")
    return found


def _pg_env_args():
    db = settings.DATABASES["default"]
    env = dict(os.environ, PGPASSWORD=str(db.get("PASSWORD", "")))
    args = ["-h", str(db.get("HOST") or "localhost"), "-p", str(db.get("PORT") or "5432"), "-U", str(db["USER"])]
    return env, args, db["NAME"]


def _run(cmd, env):
    flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW on Windows
    res = subprocess.run(cmd, env=env, capture_output=True, text=True, creationflags=flags)
    if res.returncode != 0:
        raise BackupError((res.stderr or res.stdout or "unknown error").strip()[-800:])


def _dump_database(dest_dir: Path) -> str:
    if _engine() == "postgresql":
        env, args, name = _pg_env_args()
        out = dest_dir / "database.dump"
        _run([_pg_tool("pg_dump"), *args, "-Fc", "-f", str(out), name], env)
        return out.name
    src_path = settings.DATABASES["default"]["NAME"]
    out = dest_dir / "database.sqlite3"
    src = sqlite3.connect(src_path)
    dst = sqlite3.connect(out)
    with dst:
        src.backup(dst)               # safe copy even while the app is in use
    src.close()
    dst.close()
    return out.name


def make_backup(kind="manual", user=None):
    """Create a backup zip. Returns the BackupRecord (ok=False with a message on failure)."""
    from .models import AppSetting, BackupRecord
    with _lock:
        folder = None
        try:
            folder = backup_folder()
            stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
            target = folder / f"{PREFIX}{stamp}.zip"
            n = 2
            while target.exists():                    # two backups in the same second
                target = folder / f"{PREFIX}{stamp}_{n}.zip"
                n += 1
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                db_file = _dump_database(tmp)
                manifest = {"app": "Upasthiti", "engine": _engine(), "created": stamp, "kind": kind,
                            "database_file": db_file}
                with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
                    z.writestr("manifest.json", json.dumps(manifest, indent=2))
                    z.write(tmp / db_file, db_file)
                    media = Path(settings.MEDIA_ROOT)
                    if media.exists():
                        for f in media.rglob("*"):
                            if f.is_file():
                                z.write(f, "media/" + f.relative_to(media).as_posix())
            rec = BackupRecord.objects.create(kind=kind, file=str(target), size=target.stat().st_size, ok=True,
                                              user=user if user and user.pk else None)
            s = AppSetting.get()
            s.last_backup_at = timezone.now()
            s.save()
            prune(folder, s.backup_keep)
            log.info("Backup created: %s", target)
            return rec
        except Exception as e:                                    # noqa: BLE001 - report every failure
            log.exception("Backup failed")
            return BackupRecord.objects.create(kind=kind, ok=False, message=str(e)[:2000], file=str(folder or ""),
                                               user=user if user and user.pk else None)


def list_backups(folder=None):
    folder = folder or backup_folder()
    files = sorted(folder.glob(f"{PREFIX}*.zip"), reverse=True)
    return [{"name": f.name, "path": f, "size": f.stat().st_size,
             "at": datetime.datetime.fromtimestamp(f.stat().st_mtime)} for f in files]


def prune(folder: Path, keep: int):
    """Delete all but the newest `keep` backup zips."""
    keep = max(int(keep or 1), 1)
    for f in sorted(folder.glob(f"{PREFIX}*.zip"), reverse=True)[keep:]:
        try:
            f.unlink()
            log.info("Old backup deleted: %s", f)
        except OSError:
            log.warning("Could not delete old backup %s", f)


def restore(zip_path: Path, user=None):
    """
    Replace the whole database (and uploaded files) with a backup.
    A fresh 'pre-restore' backup is taken first, so a restore can be undone.
    """
    from .models import BackupRecord
    zip_path = Path(zip_path)
    if not zip_path.exists():
        raise BackupError("Backup file not found.")
    with zipfile.ZipFile(zip_path) as z:
        try:
            manifest = json.loads(z.read("manifest.json"))
        except KeyError:
            raise BackupError("This is not an Upasthiti backup file.")
        if manifest.get("engine") != _engine():
            raise BackupError(f"This backup is from a {manifest.get('engine')} database, but Upasthiti now uses {_engine()}.")
        pre = make_backup("pre-restore", user)
        if not pre.ok:
            raise BackupError("Could not take the safety backup before restoring, so nothing was changed: " + pre.message)
        with tempfile.TemporaryDirectory() as tmp:
            z.extractall(tmp)
            tmp = Path(tmp)
            db_file = tmp / manifest["database_file"]
            for conn in connections.all():
                conn.close()
            if _engine() == "postgresql":
                env, args, name = _pg_env_args()
                _run([_pg_tool("pg_restore"), *args, "--clean", "--if-exists", "--no-owner", "-d", name, str(db_file)], env)
            else:
                src = sqlite3.connect(db_file)
                dst = sqlite3.connect(settings.DATABASES["default"]["NAME"])
                with dst:
                    src.backup(dst)
                src.close()
                dst.close()
            media_src = tmp / "media"
            media = Path(settings.MEDIA_ROOT)
            if media_src.exists():
                if media.exists():
                    shutil.rmtree(media, ignore_errors=True)
                shutil.copytree(media_src, media)
    # This record is written into the restored database.
    BackupRecord.objects.create(kind="restore", file=str(zip_path), ok=True,
                                message=f"Restored backup made on {manifest.get('created')}. Safety backup: {pre.file}",
                                user=user if user and user.pk and type(user).objects.filter(pk=user.pk).exists() else None)
    return pre


# ---------------------------------------------------------------- scheduler
def backup_due(now=None) -> bool:
    from .models import AppSetting, BackupRecord
    now = now or timezone.localtime()
    s = AppSetting.get()
    last_ok = BackupRecord.objects.filter(ok=True).exclude(kind="restore").order_by("-at").first()
    if last_ok is None or now - last_ok.at > datetime.timedelta(hours=24):
        return True
    done_today = BackupRecord.objects.filter(kind="auto", ok=True, at__date=now.date()).exists()
    return now.hour >= s.backup_hour and not done_today


def _loop():
    time.sleep(60)                      # let the server start first
    while True:
        try:
            if backup_due():
                make_backup("auto")
        except Exception:                # noqa: BLE001 - keep the scheduler alive
            log.exception("Scheduled backup check failed")
        finally:
            for conn in connections.all():
                conn.close()
        time.sleep(600)                  # check every 10 minutes


def start_scheduler():
    t = threading.Thread(target=_loop, name="upasthiti-backup", daemon=True)
    t.start()
    return t
