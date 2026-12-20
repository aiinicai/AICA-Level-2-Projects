"""
datalock.py - guard for a data folder that Google Drive syncs between the office server and a laptop.

SQLite must only be open in one place at a time. While the app runs it keeps 'form146.lock' in the data
folder (computer, Windows user, process id, start time). At start-up the app reports:
  * a lock from another computer  -> the app is open there, or was closed before Drive synced the change;
  * a lock from this computer whose process is still running -> already open in another window;
  * Drive conflict copies such as 'form146 (1).db' -> two places changed the database; sort it out first.
The lock is removed when the app closes. A stale lock (crashed app) can be overridden by the user.
"""
import datetime as _dt
import glob
import json
import os
import socket

LOCK = "form146.lock"


def _me():
    return {"host": socket.gethostname(), "user": os.environ.get("USERNAME") or os.environ.get("USER") or "",
            "pid": os.getpid(), "since": _dt.datetime.now().strftime("%Y-%m-%d %H:%M")}


def _alive(pid):
    try:
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return code.value == 259                                           # STILL_ACTIVE
    except Exception:
        return True


def read(folder):
    try:
        with open(os.path.join(folder, LOCK), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def conflicts(folder, db_name="form146.db"):
    stem = os.path.splitext(db_name)[0]
    return sorted(os.path.basename(p) for p in glob.glob(os.path.join(glob.escape(folder), stem + "*.db"))
                  if os.path.basename(p) != db_name)


def problems(folder, db_name="form146.db"):
    """Plain-language warnings for the start-up check ([] when it is safe to open)."""
    out = []
    lk, me = read(folder), _me()
    if lk:
        if lk.get("host") != me["host"]:
            out.append(f"Form 146 Desk was opened on {lk.get('host')} ({lk.get('user')}) at {lk.get('since')} and "
                       "has not been closed there, or Google Drive has not finished syncing it. Close it there and "
                       "wait until Drive shows the folder as up to date.")
        elif _alive(lk.get("pid", 0)) and lk.get("pid") != me["pid"]:
            out.append(f"Form 146 Desk is already open on this computer (since {lk.get('since')}). Use that window.")
    extra = conflicts(folder, db_name)
    if extra:
        out.append("Google Drive has made conflict copies of the database (" + ", ".join(extra) + "). The data was "
                   "changed in two places. Ask for help before going on; do not delete either file.")
    return out


def acquire(folder):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, LOCK), "w", encoding="utf-8") as fh:
        json.dump(_me(), fh)


def release(folder):
    lk = read(folder)
    me = _me()
    if lk and lk.get("host") == me["host"] and lk.get("pid") == me["pid"]:
        try:
            os.remove(os.path.join(folder, LOCK))
        except OSError:
            pass
