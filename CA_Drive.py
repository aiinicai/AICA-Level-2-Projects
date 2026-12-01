# -*- coding: utf-8 -*-
"""
CA Drive  -  Multi Google Drive file manager (desktop edition, PyQt6)
=====================================================================
Browse and manage the REAL contents of all your connected Google Drive
accounts in one window (no special application folder).

Features
  * Browse My Drive, Shared with me, Starred, Recent and Trash
  * One account or "All accounts" merged view
  * List view and Grid view (with thumbnails), sorting, breadcrumbs, Back/Up
  * Search across Drive, Preview (images, text, PDF/Office via default app)
  * Upload files / whole folders (also drag & drop), New folder
  * Download (files, folders, Google Docs exported to Office/PDF)
  * Rename, Move, Copy, Star, Trash, Restore, Delete forever, Empty trash
  * Bulk actions on many selected items, right-click menu and shortcuts
  * Quota dashboard, account manager, Google Credentials tab, Setup Guide

Shortcuts: F2 rename | Delete trash | F5 refresh | Ctrl+F search |
           Alt+Left back | Alt+Up up | Ctrl+Shift+N new folder

Run
  * Open in IDLE and press F5. On the very first run, missing libraries are
    installed automatically (needs internet).
  * When packaged as .exe (PyInstaller) the install step is skipped:
        pyinstaller --noconsole --onefile --collect-all googleapiclient ^
                    --collect-all google_auth_oauthlib CA_Drive.py

Data (credentials, tokens, settings) is kept in:  <your home folder>/.ca_drive/
"""

# ----------------------------------------------------------------------------
# 1. AUTO-INSTALL OF LIBRARIES (only for .py runs; skipped inside a frozen .exe)
# ----------------------------------------------------------------------------
import sys
import os
import subprocess
import importlib
import importlib.util

REQUIRED = [
    ("PyQt6", "PyQt6"),
    ("googleapiclient", "google-api-python-client"),
    ("google_auth_oauthlib", "google-auth-oauthlib"),
    ("google.oauth2", "google-auth"),
    ("requests", "requests"),
]


def _module_exists(name):
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def _report_fatal(message):
    print(message)
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror("CA Drive - setup problem", message)
        root.destroy()
    except Exception:
        pass


def ensure_dependencies():
    """Install missing libraries once. Does nothing in a packaged .exe."""
    if getattr(sys, "frozen", False):
        return
    missing = [pkg for mod, pkg in REQUIRED if not _module_exists(mod)]
    if not missing:
        return
    print("CA Drive: first run - installing required libraries: " + ", ".join(missing))
    print("Please wait, this can take a minute...")
    flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
    last_output = ""
    for extra in ([], ["--user"]):
        cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"] + extra + missing
        try:
            result = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, **flags)
            last_output = result.stdout or ""
            if result.returncode == 0:
                importlib.invalidate_caches()
                print("Libraries installed successfully.")
                return
        except Exception as exc:
            last_output = str(exc)
    _report_fatal("Could not install: " + ", ".join(missing) +
                  "\n\nCheck your internet connection, or run this in Command Prompt:\n"
                  "pip install " + " ".join(missing) + "\n\nDetails:\n" + last_output[-600:])
    raise SystemExit(1)


ensure_dependencies()

# ----------------------------------------------------------------------------
# 2. IMPORTS
# ----------------------------------------------------------------------------
import re
import json
import shutil
import sqlite3
import tempfile
import mimetypes
import webbrowser
from html import escape as html_escape
from pathlib import Path
from datetime import datetime

import requests

from PyQt6.QtCore import Qt, QThread, pyqtSignal, QUrl, QSize, QRect
from PyQt6.QtGui import (QDesktopServices, QPixmap, QPainter, QColor, QFont, QIcon,
                         QKeySequence, QShortcut)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QFormLayout, QTabWidget, QPushButton, QLabel, QLineEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QTreeWidget,
    QTreeWidgetItem, QSplitter, QFrame, QProgressBar, QMessageBox, QFileDialog,
    QInputDialog, QGroupBox, QScrollArea, QComboBox, QTextBrowser, QCheckBox,
    QMenu, QDialog, QListWidget, QListWidgetItem, QListView, QStackedWidget,
    QPlainTextEdit,
)

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

# ----------------------------------------------------------------------------
# 3. CONSTANTS AND STORAGE LOCATIONS
# ----------------------------------------------------------------------------
APP_NAME = "CA Drive"
SCOPES = ["https://www.googleapis.com/auth/drive"]
CHUNK = 8 * 1024 * 1024  # 8 MB (must be a multiple of 256 KB)

FOLDER_MIME = "application/vnd.google-apps.folder"
SHORTCUT_MIME = "application/vnd.google-apps.shortcut"
GOOGLE_PREFIX = "application/vnd.google-apps."

APP_DIR = Path.home() / ".ca_drive"
TOKEN_DIR = APP_DIR / "tokens"
CRED_FILE = APP_DIR / "credentials.json"
DB_FILE = APP_DIR / "cadrive.db"
APP_DIR.mkdir(parents=True, exist_ok=True)
TOKEN_DIR.mkdir(parents=True, exist_ok=True)

TEXT_EXT = {".txt", ".md", ".log", ".json", ".xml", ".csv", ".tsv", ".py", ".js", ".html",
            ".css", ".ini", ".yml", ".yaml", ".bat", ".sql", ".cfg"}

EXPORTS = {
    GOOGLE_PREFIX + "document": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", ".docx"),
    GOOGLE_PREFIX + "spreadsheet": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx"),
    GOOGLE_PREFIX + "presentation": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", ".pptx"),
    GOOGLE_PREFIX + "drawing": ("image/png", ".png"),
}

LIST_FIELDS = ("nextPageToken, files(id,name,mimeType,size,modifiedTime,parents,starred,trashed,"
               "webViewLink,thumbnailLink,shared,ownedByMe,owners(displayName),"
               "shortcutDetails(targetId,targetMimeType))")


def protect_file(path):
    """Make a secret file readable only by the current user (best effort)."""
    try:
        os.chmod(str(path), 0o600)
    except Exception:
        pass


def fmt_size(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%.0f %s" % (n, unit)) if unit == "B" else ("%.2f %s" % (n, unit))
        n /= 1024.0


def fmt_time(s):
    if not s:
        return ""
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
    except Exception:
        return s[:16].replace("T", " ")


def unique_path(path):
    p = Path(path)
    if not p.exists():
        return str(p)
    i = 1
    while True:
        cand = p.with_name("%s (%d)%s" % (p.stem, i, p.suffix))
        if not cand.exists():
            return str(cand)
        i += 1


def safe_name(name):
    for ch in '<>:"/\\|?*':
        name = name.replace(ch, "_")
    return name.strip() or "file"


def esc_q(text):
    return text.replace("\\", "\\\\").replace("'", "\\'")


# ----------------------------------------------------------------------------
# 4. LOCAL DATABASE (SQLite) - only accounts and settings (files are NOT copied)
# ----------------------------------------------------------------------------
def dbq(sql, params=(), fetch=False):
    conn = sqlite3.connect(str(DB_FILE), timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(sql, params)
        rows = cur.fetchall() if fetch else None
        conn.commit()
        return rows if fetch else cur.lastrowid
    finally:
        conn.close()


def db_init():
    conn = sqlite3.connect(str(DB_FILE), timeout=30)
    try:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS accounts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE, token_file TEXT,
            priority INTEGER DEFAULT 1,
            limit_bytes INTEGER DEFAULT 0,
            used_bytes INTEGER DEFAULT 0,
            root_id TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        """)
        conn.commit()
    finally:
        conn.close()


def get_setting(key, default=""):
    rows = dbq("SELECT value FROM settings WHERE key=?", (key,), fetch=True)
    return rows[0]["value"] if rows else default


def set_setting(key, value):
    dbq("INSERT OR REPLACE INTO settings(key, value) VALUES(?, ?)", (key, str(value)))


def get_account(acc_id):
    rows = dbq("SELECT * FROM accounts WHERE id=?", (acc_id,), fetch=True)
    if not rows:
        raise RuntimeError("Account not found in CA Drive (it may have been removed).")
    return rows[0]


# ----------------------------------------------------------------------------
# 5. GOOGLE DRIVE HELPERS (always called from worker threads)
# ----------------------------------------------------------------------------
def load_creds(token_file):
    creds = Credentials.from_authorized_user_file(token_file, SCOPES)
    if not creds.valid:
        if creds.refresh_token:
            creds.refresh(Request())
            Path(token_file).write_text(creds.to_json(), encoding="utf-8")
            protect_file(token_file)
        else:
            raise RuntimeError("Login expired. Remove and re-connect this account.")
    return creds


def get_service(acc):
    return build("drive", "v3", credentials=load_creds(acc["token_file"]), cache_discovery=False)


def svc_cache(cache, acc_id):
    if acc_id not in cache:
        cache[acc_id] = get_service(get_account(acc_id))
    return cache[acc_id]


def refresh_account_quota(acc_id):
    acc = get_account(acc_id)
    svc = get_service(acc)
    about = svc.about().get(fields="storageQuota,user").execute()
    sq = about.get("storageQuota", {})
    limit = int(sq.get("limit", 0) or 0)
    used = int(sq.get("usage", 0) or 0)
    dbq("UPDATE accounts SET limit_bytes=?, used_bytes=? WHERE id=?", (limit, used, acc_id))


def account_free(acc):
    if acc["limit_bytes"] and acc["limit_bytes"] > 0:
        return acc["limit_bytes"] - acc["used_bytes"]
    return 10 ** 18  # unlimited (e.g. some Workspace plans)


def pick_account(size):
    accs = dbq("SELECT * FROM accounts ORDER BY priority, id", fetch=True)
    if not accs:
        raise RuntimeError("No Google account is connected yet. Open the 'Accounts' tab and connect one.")
    ok = [a for a in accs if account_free(a) >= size]
    if not ok:
        raise RuntimeError("None of the connected accounts has enough free space for this upload.")
    policy = get_setting("policy", "most_available")
    if policy == "priority":
        return ok[0]
    if policy == "round_robin":
        ok = sorted(ok, key=lambda a: a["id"])
        last = int(get_setting("rr_last", "0") or 0)
        later = [a for a in ok if a["id"] > last]
        chosen = later[0] if later else ok[0]
        set_setting("rr_last", chosen["id"])
        return chosen
    return max(ok, key=account_free)


def normalize(f, acc):
    f["acc_id"] = acc["id"]
    f["acc_email"] = acc["email"]
    details = f.get("shortcutDetails")
    if f.get("mimeType") == SHORTCUT_MIME and details:
        f["real_id"] = details.get("targetId", f["id"])
        f["real_mime"] = details.get("targetMimeType", f["mimeType"])
        f["is_shortcut"] = True
    else:
        f["real_id"] = f["id"]
        f["real_mime"] = f.get("mimeType", "")
        f["is_shortcut"] = False
    f["size"] = int(f.get("size", 0) or 0)
    f["parents"] = f.get("parents", [])
    return f


def is_folder(item):
    return item.get("real_mime") == FOLDER_MIME


# ----------------------------------------------------------------------------
# 6. BACKGROUND TASKS  (each gets report(percent, text) as first argument)
# ----------------------------------------------------------------------------
def task_connect(report):
    if not CRED_FILE.exists():
        raise RuntimeError("credentials.json not found. Use the 'Google Credentials' tab first.")
    report(5, "Opening your browser for Google sign-in...")
    flow = InstalledAppFlow.from_client_secrets_file(str(CRED_FILE), SCOPES)
    creds = flow.run_local_server(
        port=0, prompt="consent", access_type="offline",
        authorization_prompt_message="",
        success_message="CA Drive is linked to your Google account. You can close this tab.",
        timeout_seconds=180)
    report(70, "Reading account details...")
    svc = build("drive", "v3", credentials=creds, cache_discovery=False)
    about = svc.about().get(fields="user").execute()
    email = about["user"]["emailAddress"]
    safe = "".join(ch if ch.isalnum() else "_" for ch in email)
    token_path = TOKEN_DIR / ("token_%s.json" % safe)
    token_path.write_text(creds.to_json(), encoding="utf-8")
    protect_file(token_path)
    existing = dbq("SELECT id FROM accounts WHERE email=?", (email,), fetch=True)
    if existing:
        dbq("UPDATE accounts SET token_file=? WHERE id=?", (str(token_path), existing[0]["id"]))
        acc_id = existing[0]["id"]
    else:
        nxt = dbq("SELECT COALESCE(MAX(priority),0)+1 AS p FROM accounts", fetch=True)[0]["p"]
        acc_id = dbq("INSERT INTO accounts(email, token_file, priority) VALUES(?,?,?)",
                     (email, str(token_path), nxt))
    report(90, "Reading storage quota...")
    refresh_account_quota(acc_id)
    return email


def task_refresh_all(report):
    accs = dbq("SELECT * FROM accounts ORDER BY id", fetch=True)
    errors = []
    for i, a in enumerate(accs):
        report(int(i * 100 / max(len(accs), 1)), "Checking %s ..." % a["email"])
        try:
            refresh_account_quota(a["id"])
        except Exception as exc:
            errors.append("%s: %s" % (a["email"], exc))
    return errors


def task_list(report, req):
    """req: acc (0 = all), place, folder, search"""
    if req["acc"]:
        accs = [get_account(req["acc"])]
    else:
        accs = dbq("SELECT * FROM accounts ORDER BY priority, id", fetch=True)
    place = req["place"]
    items, errors = [], []
    for acc in accs:
        try:
            svc = get_service(acc)
            order = None
            cap = 3000
            if req.get("search"):
                query = "name contains '%s' and trashed=false" % esc_q(req["search"])
                cap = 1000
            elif place == "drive":
                query = "'%s' in parents and trashed=false" % (req["folder"] or "root")
            elif place == "shared":
                query = "sharedWithMe=true and trashed=false"
            elif place == "starred":
                query = "starred=true and trashed=false"
            elif place == "recent":
                query = "trashed=false and mimeType!='%s'" % FOLDER_MIME
                order = "modifiedTime desc"
                cap = 100
            else:  # trash
                query = "trashed=true"
            page, got = None, 0
            while True:
                kwargs = dict(q=query, pageSize=200, fields=LIST_FIELDS, pageToken=page)
                if order:
                    kwargs["orderBy"] = order
                res = svc.files().list(**kwargs).execute()
                for f in res.get("files", []):
                    items.append(normalize(f, acc))
                    got += 1
                page = res.get("nextPageToken")
                if not page or got >= cap:
                    break
        except Exception as exc:
            errors.append("%s: %s" % (acc["email"], exc))
    return {"items": items, "errors": errors}


def task_each(report, label, items, fn, refresh_quota=False):
    """Run fn(service, item) for each item; collect errors instead of stopping."""
    cache, errors, touched = {}, [], set()
    n = max(len(items), 1)
    for i, it in enumerate(items):
        report(int(i * 100 / n), "%s: %s" % (label, it["name"]))
        try:
            fn(svc_cache(cache, it["acc_id"]), it)
            touched.add(it["acc_id"])
        except Exception as exc:
            errors.append("%s: %s" % (it["name"], exc))
    if refresh_quota:
        for acc_id in touched:
            try:
                refresh_account_quota(acc_id)
            except Exception:
                pass
    return {"done": len(items) - len(errors), "errors": errors}


def task_make_folder(report, acc_id, parent, name):
    svc = get_service(get_account(acc_id))
    body = {"name": name, "mimeType": FOLDER_MIME, "parents": [parent]}
    svc.files().create(body=body, fields="id").execute()
    return {"done": 1, "errors": []}


def task_empty_trash(report, acc_ids):
    errors = []
    for acc_id in acc_ids:
        acc = get_account(acc_id)
        try:
            report(10, "Emptying trash of %s" % acc["email"])
            get_service(acc).files().emptyTrash().execute()
            refresh_account_quota(acc_id)
        except Exception as exc:
            errors.append("%s: %s" % (acc["email"], exc))
    return {"done": len(acc_ids) - len(errors), "errors": errors}


def _ensure_dir(svc, parent, cache, parts):
    cur = parent
    for k in range(len(parts)):
        key = parts[:k + 1]
        if key not in cache:
            body = {"name": parts[k], "mimeType": FOLDER_MIME, "parents": [cur]}
            cache[key] = svc.files().create(body=body, fields="id").execute()["id"]
        cur = cache[key]
    return cur


def _upload_file(svc, path, parent, cb):
    size = os.path.getsize(path)
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    resumable = size > 0
    media = MediaFileUpload(path, mimetype=mime, resumable=resumable,
                            chunksize=CHUNK if resumable else -1)
    req = svc.files().create(body={"name": os.path.basename(path), "parents": [parent]},
                             media_body=media, fields="id")
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            cb(status.progress())
    return resp["id"]


def task_upload(report, paths, acc_id, parent_id):
    """acc_id = 0 means 'automatic': each top-level item goes to the best account."""
    groups = []
    for p in paths:
        p = os.path.normpath(p)
        files, dirs, total = [], [], 0
        if os.path.isdir(p):
            base = os.path.basename(p)
            for root, _dn, fnames in os.walk(p):
                rel = os.path.relpath(root, p)
                parts = (base,) if rel == "." else (base,) + tuple(rel.split(os.sep))
                dirs.append(parts)
                for fn in fnames:
                    fp = os.path.join(root, fn)
                    sz = os.path.getsize(fp)
                    files.append((fp, parts, sz))
                    total += sz
        else:
            sz = os.path.getsize(p)
            files.append((p, (), sz))
            total = sz
        groups.append((p, files, dirs, total))
    total_files = max(sum(len(g[1]) for g in groups), 1)
    done, errors, touched = 0, [], set()
    for p, files, dirs, total in groups:
        try:
            acc = get_account(acc_id) if acc_id else pick_account(total)
            svc = get_service(acc)
            parent = parent_id if acc_id else "root"
            cache = {}
            for parts in dirs:
                _ensure_dir(svc, parent, cache, parts)  # keeps empty folders too
            for fp, parts, _sz in files:
                try:
                    target = _ensure_dir(svc, parent, cache, parts) if parts else parent
                    name = os.path.basename(fp)
                    _upload_file(svc, fp, target,
                                 lambda frac, d=done, nm=name, em=acc["email"]:
                                 report(int((d + frac) * 100 / total_files), "Uploading %s -> %s" % (nm, em)))
                except Exception as exc:
                    errors.append("%s: %s" % (os.path.basename(fp), exc))
                done += 1
                report(int(done * 100 / total_files), "Uploaded %d of %d" % (done, total_files))
            touched.add(acc["id"])
        except Exception as exc:
            errors.append("%s: %s" % (os.path.basename(p), exc))
            done += len(files)
    for acc_id2 in touched:
        try:
            refresh_account_quota(acc_id2)
        except Exception:
            pass
    return {"done": done - len(errors), "errors": errors}


def fetch_file(svc, fid, mime, path, preview=False, cb=None):
    """Download a file, or export a Google Docs/Sheets/Slides file. Returns final path."""
    if mime.startswith(GOOGLE_PREFIX):
        if preview and mime != GOOGLE_PREFIX + "drawing":
            exp = ("application/pdf", ".pdf")
        else:
            exp = EXPORTS.get(mime, ("application/pdf", ".pdf"))
        if not path.lower().endswith(exp[1]):
            path += exp[1]
        req = svc.files().export_media(fileId=fid, mimeType=exp[0])
    else:
        req = svc.files().get_media(fileId=fid)
    with open(path, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req, chunksize=CHUNK)
        finished = False
        while not finished:
            status, finished = dl.next_chunk()
            if status and cb:
                cb(status.progress())
    return path


def download_folder(svc, fid, dest_dir, errors, say):
    os.makedirs(dest_dir, exist_ok=True)
    page = None
    while True:
        res = svc.files().list(q="'%s' in parents and trashed=false" % fid, pageSize=200, pageToken=page,
                               fields="nextPageToken, files(id,name,mimeType)").execute()
        for f in res.get("files", []):
            mime = f["mimeType"]
            if mime == SHORTCUT_MIME:
                continue
            path = unique_path(os.path.join(dest_dir, safe_name(f["name"])))
            try:
                say("Downloading %s" % f["name"])
                if mime == FOLDER_MIME:
                    download_folder(svc, f["id"], path, errors, say)
                else:
                    fetch_file(svc, f["id"], mime, path)
            except Exception as exc:
                errors.append("%s: %s" % (f["name"], exc))
        page = res.get("nextPageToken")
        if not page:
            break


def task_download(report, items, dest, as_file):
    cache, errors, saved = {}, [], 0
    n = max(len(items), 1)
    for i, it in enumerate(items):
        try:
            svc = svc_cache(cache, it["acc_id"])
            fid, mime = it["real_id"], it["real_mime"]
            report(int(i * 100 / n), "Downloading %s" % it["name"])
            if mime == FOLDER_MIME:
                download_folder(svc, fid, unique_path(os.path.join(dest, safe_name(it["name"]))), errors,
                                lambda t, k=i: report(int(k * 100 / n), t))
            elif as_file:
                fetch_file(svc, fid, mime, dest)
            else:
                fetch_file(svc, fid, mime, unique_path(os.path.join(dest, safe_name(it["name"]))))
            saved += 1
        except Exception as exc:
            errors.append("%s: %s" % (it["name"], exc))
    return {"done": saved, "errors": errors}


def task_preview(report, item, folder):
    svc = get_service(get_account(item["acc_id"]))
    sub = os.path.join(folder, item["real_id"][:12])
    os.makedirs(sub, exist_ok=True)
    path = os.path.join(sub, safe_name(item["name"]))
    path = fetch_file(svc, item["real_id"], item["real_mime"], path, preview=True)
    return {"path": path, "item": item}


class Task(QThread):
    progress = pyqtSignal(int, str)
    finished_ok = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, fn, *args):
        super().__init__()
        self.fn = fn
        self.args = args

    def run(self):
        try:
            result = self.fn(self.progress.emit, *self.args)
            self.finished_ok.emit(result)
        except Exception as exc:
            self.failed.emit("%s: %s" % (type(exc).__name__, exc))


class ThumbLoader(QThread):
    """Loads thumbnails for the grid view in the background."""
    loaded = pyqtSignal(int, int, bytes)

    def __init__(self, gen, jobs):
        super().__init__()
        self.gen = gen
        self.jobs = jobs  # list of (index, url, acc_id)
        self.stop_flag = False

    def stop(self):
        self.stop_flag = True

    def run(self):
        creds = {}
        for idx, url, acc_id in self.jobs:
            if self.stop_flag:
                return
            try:
                url = re.sub(r"=s\d+$", "=s220", url)
                r = requests.get(url, timeout=15)
                if r.status_code != 200:
                    if acc_id not in creds:
                        creds[acc_id] = load_creds(get_account(acc_id)["token_file"])
                    r = requests.get(url, timeout=15, headers={"Authorization": "Bearer " + creds[acc_id].token})
                if r.status_code == 200 and r.content:
                    self.loaded.emit(self.gen, idx, r.content)
            except Exception:
                pass


# ----------------------------------------------------------------------------
# 7. ICONS AND LOOK AND FEEL
# ----------------------------------------------------------------------------
def file_kind(mime, name):
    """returns (label, colour, short text drawn on the icon)"""
    ext = os.path.splitext(name)[1].lower().lstrip(".")
    if mime == FOLDER_MIME:
        return ("Folder", "#F59E0B", "")
    g = GOOGLE_PREFIX
    if mime == g + "document":
        return ("Google Doc", "#4285F4", "DOC")
    if mime == g + "spreadsheet":
        return ("Google Sheet", "#0F9D58", "XLS")
    if mime == g + "presentation":
        return ("Google Slides", "#F4B400", "PPT")
    if mime == g + "form":
        return ("Google Form", "#7248B9", "FORM")
    if mime == g + "drawing":
        return ("Google Drawing", "#EA4335", "DRAW")
    if mime == "application/pdf" or ext == "pdf":
        return ("PDF document", "#EA4335", "PDF")
    if ext in ("doc", "docx", "rtf", "odt"):
        return ("Word document", "#2B579A", "DOC")
    if ext in ("xls", "xlsx", "csv", "ods"):
        return ("Spreadsheet", "#217346", "XLS")
    if ext in ("ppt", "pptx", "odp"):
        return ("Presentation", "#D24726", "PPT")
    if ext in ("zip", "rar", "7z", "tar", "gz"):
        return ("Archive", "#6B7280", "ZIP")
    if mime.startswith("image/"):
        return ("Image", "#EC4899", (ext.upper()[:4] or "IMG"))
    if mime.startswith("video/"):
        return ("Video", "#8B5CF6", "VID")
    if mime.startswith("audio/"):
        return ("Audio", "#14B8A6", "AUD")
    if mime.startswith("text/") or ("." + ext) in TEXT_EXT:
        return ("Text file", "#64748B", "TXT")
    if mime.startswith(g):
        return ("Google file", "#6366F1", "G")
    return ("File", "#6366F1", (ext.upper()[:4] or "FILE"))


_ICON_CACHE = {}


def make_icon(info, size=64):
    key = (info[0] == "Folder", info[1], info[2], size)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(info[1]))
    m = size // 8
    if info[0] == "Folder":
        p.drawRoundedRect(m, int(size * 0.14), int(size * 0.42), int(size * 0.2), 5, 5)
        p.drawRoundedRect(m, int(size * 0.24), size - 2 * m, int(size * 0.6), 6, 6)
    else:
        p.drawRoundedRect(int(size * 0.18), m, int(size * 0.64), size - 2 * m, 6, 6)
        if info[2]:
            p.setPen(QColor("white"))
            f = QFont("Segoe UI")
            f.setBold(True)
            f.setPixelSize(max(8, int(size * 0.2)))
            p.setFont(f)
            p.drawText(QRect(int(size * 0.18), int(size * 0.35), int(size * 0.64), int(size * 0.3)),
                       Qt.AlignmentFlag.AlignCenter, info[2])
    p.end()
    icon = QIcon(pm)
    _ICON_CACHE[key] = icon
    return icon


def grad(c1, c2):
    return "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 %s,stop:1 %s)" % (c1, c2)


TONES = {
    "indigo": ("#6366F1", "#8B5CF6"),
    "green": ("#10B981", "#059669"),
    "red": ("#F43F5E", "#E11D48"),
    "orange": ("#F59E0B", "#F97316"),
    "blue": ("#3B82F6", "#06B6D4"),
    "pink": ("#EC4899", "#D946EF"),
}

STYLE = """
QMainWindow, QWidget#root { background: #F5F3FF; }
QWidget { font-family: 'Segoe UI', Arial, sans-serif; font-size: 10pt; color: #1F2937; }
QFrame#header { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 #4F46E5, stop:0.45 #7C3AED, stop:0.8 #EC4899, stop:1 #F59E0B); }
QFrame#header QLabel { background: transparent; color: white; }
QTabWidget::pane { border: 0; background: transparent; }
QTabBar::tab { background: #E0E7FF; color: #3730A3; padding: 10px 24px; margin-right: 5px;
    border-top-left-radius: 10px; border-top-right-radius: 10px; font-weight: bold; }
QTabBar::tab:hover { background: #C7D2FE; }
QTabBar::tab:selected { color: white; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 #6366F1, stop:1 #EC4899); }
QGroupBox { background: white; border: 2px solid #DDD6FE; border-radius: 12px;
    margin-top: 16px; padding: 14px; font-weight: bold; }
QGroupBox::title { subcontrol-origin: margin; left: 16px; padding: 2px 12px; color: white;
    border-radius: 8px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #6366F1, stop:1 #8B5CF6); }
QLineEdit, QComboBox { background: white; border: 2px solid #C7D2FE; border-radius: 8px; padding: 6px 10px; }
QLineEdit:focus, QComboBox:focus { border: 2px solid #8B5CF6; }
QTableWidget, QTreeWidget { background: white; alternate-background-color: #F5F3FF;
    border: 2px solid #DDD6FE; border-radius: 10px; gridline-color: #EDE9FE;
    selection-background-color: #C4B5FD; selection-color: #1F1147; }
QListWidget { background: white; border: 2px solid #DDD6FE; border-radius: 10px; padding: 4px; }
QListWidget::item { border-radius: 8px; padding: 6px; }
QListWidget::item:hover { background: #EDE9FE; }
QListWidget::item:selected { background: #C4B5FD; color: #1F1147; }
QListWidget#places { background: #FAF5FF; font-weight: bold; }
QListWidget#places::item { padding: 10px 8px; }
QListWidget#places::item:selected { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 #6366F1, stop:1 #EC4899); color: white; }
QHeaderView::section { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #6366F1, stop:1 #8B5CF6);
    color: white; padding: 7px; border: 0; font-weight: bold; }
QTextBrowser { background: white; border: 2px solid #DDD6FE; border-radius: 12px; padding: 10px; }
QStatusBar { background: #EDE9FE; color: #3730A3; }
QProgressBar { border: 0; background: #E5E7EB; border-radius: 8px; text-align: center; color: #111827; height: 16px; }
QProgressBar::chunk { border-radius: 8px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #6366F1, stop:1 #EC4899); }
QPushButton { color: white; border: 0; border-radius: 9px; padding: 7px 14px; font-weight: bold; }
QPushButton:disabled { background: #C9C9D6; color: #F3F4F6; }
"""
for _name, (_c1, _c2) in TONES.items():
    STYLE += ('QPushButton[tone="%s"] { background: %s; } '
              'QPushButton[tone="%s"]:hover { background: %s; }\n') % (_name, grad(_c1, _c2), _name, grad(_c2, _c1))


def make_button(text, tone, slot):
    b = QPushButton(text)
    b.setProperty("tone", tone)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(lambda _checked=False: slot())
    return b


def make_card(title, c1, c2):
    frame = QFrame()
    frame.setObjectName("card")
    frame.setStyleSheet("QFrame#card { background: %s; border-radius: 16px; } "
                        "QLabel { background: transparent; color: white; }" % grad(c1, c2))
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(18, 14, 18, 14)
    t = QLabel(title)
    t.setStyleSheet("font-size: 10pt; font-weight: bold;")
    v = QLabel("-")
    v.setStyleSheet("font-size: 20pt; font-weight: bold;")
    lay.addWidget(t)
    lay.addWidget(v)
    return frame, v


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()


def bar_color(pct):
    if pct < 60:
        return "#10B981"
    if pct < 85:
        return "#F59E0B"
    return "#F43F5E"


GUIDE_HTML = """
<h2 style="color:#4F46E5;">Link your Google account - step by step</h2>
<p>CA Drive talks to Google Drive through <b>your own</b> free Google Cloud project. Do this once;
afterwards you can connect as many Google accounts as you like.</p>

<h3 style="color:#7C3AED;">Step 1 - Create a Google Cloud project</h3>
<ol>
<li>Open <a href="https://console.cloud.google.com/projectcreate">console.cloud.google.com/projectcreate</a> and sign in.</li>
<li>Project name: <b>CA Drive</b> &rarr; click <b>Create</b>. Make sure the new project is selected in the top bar.</li>
</ol>

<h3 style="color:#EC4899;">Step 2 - Enable the Google Drive API</h3>
<ol>
<li>Open <a href="https://console.cloud.google.com/apis/library/drive.googleapis.com">Google Drive API page</a>.</li>
<li>Click <b>Enable</b> (wait a minute if Google says it was just enabled).</li>
</ol>

<h3 style="color:#F59E0B;">Step 3 - Set up the OAuth consent screen</h3>
<ol>
<li>Open <a href="https://console.cloud.google.com/apis/credentials/consent">OAuth consent screen</a>
(newer consoles call it <i>Google Auth Platform</i> &rarr; <i>Branding / Audience</i>).</li>
<li>User type: <b>External</b>. Fill App name (CA Drive), your support e-mail and developer e-mail. Save.</li>
<li><b style="color:#E11D48;">Must do:</b> while the publishing status is <b>Testing</b>, only approved test users can sign in.
Open <b>Audience</b> (older console: <b>OAuth consent screen &rarr; Test users</b>), click <b>+ Add users</b>, type
<b>every Gmail address</b> you want to connect (one per account, including the one you are logged in with) and click <b>Save</b>.
Without this, Google shows <i>"Access blocked ... Error 403: access_denied"</i> (see Troubleshooting below).</li>
<li>Scope: CA Drive uses <code>https://www.googleapis.com/auth/drive</code>. Adding it under
<i>Data Access / Scopes</i> is recommended.</li>
</ol>

<h3 style="color:#10B981;">Step 4 - Create the OAuth client (the important one)</h3>
<ol>
<li>Open <a href="https://console.cloud.google.com/apis/credentials">Credentials</a> &rarr;
<b>Create credentials</b> &rarr; <b>OAuth client ID</b>.</li>
<li>Application type: <b style="color:#E11D48;">Desktop app</b> (NOT "Web application"). Name: CA Drive Desktop &rarr; <b>Create</b>.</li>
<li>Google now shows the <b>Client ID</b> and <b>Client secret</b>.</li>
</ol>

<h3 style="color:#3B82F6;">Step 5 - Give the credentials to CA Drive (choose A or B)</h3>
<ul>
<li><b>Option A - type them in:</b> open the <b>Google Credentials</b> tab, enter Project ID, Client ID and
Client Secret, then click <b>Save credentials.json</b>. You may also click <b>Export a copy</b> to keep the JSON file.</li>
<li><b>Option B - use the downloaded file:</b> on the Google screen click <b>Download JSON</b>, then in the
<b>Google Credentials</b> tab click <b>Import existing JSON</b> and pick that file.</li>
</ul>

<h3 style="color:#F97316;">Step 6 - Connect your Google account</h3>
<ol>
<li><b style="color:#E11D48;">Before you start:</b> the Gmail address you will sign in with must be added as a
<b>Test user</b> (Step 3). Otherwise Google blocks you with "Error 403: access_denied".</li>
<li>Go to the <b>Accounts</b> tab and click <b>Connect Google Account</b>.</li>
<li>Your browser opens. Choose the Google account. If you see <i>"Google hasn't verified this app"</i>,
click <b>Advanced</b> &rarr; <b>Go to CA Drive (unsafe)</b> - it is your own app - then <b>Allow</b>.</li>
<li>When the browser says the app is linked, return to CA Drive. The account appears in the table.</li>
<li>Repeat for more accounts. Then open the <b>My Files</b> tab to browse all of them.</li>
</ol>

<h3 style="color:#E11D48;">Troubleshooting: "Access blocked - has not completed the Google verification process / Error 403: access_denied"</h3>
<p>This means the Google account you picked is <b>not on the Test users list</b> of your app. Fix it like this:</p>
<ol>
<li>Open <a href="https://console.cloud.google.com/apis/credentials/consent">Google Auth Platform / OAuth consent screen</a>
and make sure the <b>CA Drive project</b> (the same project that owns your Client ID) is selected in the top bar.</li>
<li>Click <b>Audience</b> in the left menu (older console: the <b>Test users</b> section on the consent screen page).</li>
<li>Under <b>Test users</b> click <b>+ Add users</b>, enter the exact Gmail address you are trying to connect, press <b>Save</b>. Wait about a minute.</li>
<li>Go back to CA Drive, click <b>Connect Google Account</b> again and sign in with <b>that same address</b>.</li>
<li>On the next screen click <b>Advanced &rarr; Go to CA Drive (unsafe) &rarr; Continue/Allow</b>.</li>
</ol>
<ul>
<li>Check that <b>Publishing status</b> says <i>Testing</i> and <b>User type</b> says <i>External</i>.</li>
<li>Alternative: on the <b>Audience</b> page click <b>Publish app</b> (In production). The 7-day login expiry then goes away.</li>
<li>If CA Drive says the sign-in timed out, just click Connect again.</li>
</ul>

<h3 style="color:#E11D48;">Troubleshooting: "Google Drive API has not been used in project ... or it is disabled" (Error 403 accessNotConfigured)</h3>
<p>Sign-in worked, but the <b>Google Drive API</b> is not switched on in the project that owns your Client ID.</p>
<ol>
<li>Note the number in the error (for example <i>project 34034352673</i>). That is your project.</li>
<li>Open <a href="https://console.cloud.google.com/apis/library/drive.googleapis.com">Google Drive API page</a>,
choose <b>that same project</b> at the top, and click <b>Enable</b>.</li>
<li>Wait 1-2 minutes, then try again.</li>
</ol>

<h3 style="color:#EC4899;">Good to know</h3>
<ul>
<li>CA Drive shows your <b>real</b> Google Drive (My Drive, Shared with me, Starred, Recent, Trash). It does not use a special folder.
Shared drives (team drives) are not listed.</li>
<li>Files cannot be moved between two different Google accounts; copy by downloading and uploading instead.</li>
<li>While the consent screen is in <b>Testing</b> mode Google expires the login after about 7 days.
Remove the account and connect it again, or set the app to <b>In production</b>.</li>
<li>Credentials and login tokens are saved only on this computer in your home folder (<code>.ca_drive</code>). Never share them.</li>
</ul>
"""


# ----------------------------------------------------------------------------
# 8. FOLDER PICKER DIALOG (used by Move / Copy)
# ----------------------------------------------------------------------------
class FolderPicker(QDialog):
    def __init__(self, parent, acc_id, title="Choose destination folder"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(460, 520)
        self.svc = get_service(get_account(acc_id))
        self.root_id = self.svc.files().get(fileId="root", fields="id").execute()["id"]
        self.chosen_id = None
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Pick a folder (expand with the arrows):"))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabel("Folders")
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(make_button("Choose this folder", "green", self.accept_choice))
        row.addWidget(make_button("Cancel", "red", self.reject))
        lay.addLayout(row)
        self.tree.itemExpanded.connect(self.on_expand)
        root = QTreeWidgetItem(["My Drive"])
        root.setData(0, Qt.ItemDataRole.UserRole, self.root_id)
        root.setData(0, Qt.ItemDataRole.UserRole + 1, False)
        QTreeWidgetItem(root, ["..."])
        self.tree.addTopLevelItem(root)
        root.setExpanded(True)
        self.tree.setCurrentItem(root)

    def on_expand(self, item):
        if item.data(0, Qt.ItemDataRole.UserRole + 1):
            return
        item.takeChildren()
        fid = item.data(0, Qt.ItemDataRole.UserRole)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            page = None
            while True:
                res = self.svc.files().list(
                    q="'%s' in parents and mimeType='%s' and trashed=false" % (fid, FOLDER_MIME),
                    fields="nextPageToken, files(id,name)", pageSize=200, pageToken=page,
                    orderBy="name").execute()
                for f in res.get("files", []):
                    child = QTreeWidgetItem(item, [f["name"]])
                    child.setData(0, Qt.ItemDataRole.UserRole, f["id"])
                    child.setData(0, Qt.ItemDataRole.UserRole + 1, False)
                    QTreeWidgetItem(child, ["..."])
                page = res.get("nextPageToken")
                if not page:
                    break
            item.setData(0, Qt.ItemDataRole.UserRole + 1, True)
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, "Could not load folders:\n%s" % exc)
        finally:
            QApplication.restoreOverrideCursor()

    def accept_choice(self):
        item = self.tree.currentItem()
        if item is None:
            return
        self.chosen_id = item.data(0, Qt.ItemDataRole.UserRole)
        self.accept()


# ----------------------------------------------------------------------------
# 9. MAIN WINDOW
# ----------------------------------------------------------------------------
PLACES = [("drive", "My Drive", "#6366F1"), ("shared", "Shared with me", "#10B981"),
          ("starred", "Starred", "#F59E0B"), ("recent", "Recent files", "#3B82F6"),
          ("trash", "Trash", "#F43F5E")]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME + " - Multi Google Drive File Manager")
        self.resize(1320, 840)
        self.setAcceptDrops(True)
        self.busy = False
        self._tasks = []
        self._bg = []
        self.preview_dir = None
        # browsing state
        self.place = "drive"
        self.path = []          # list of {"acc", "id", "name"}
        self.search_text = ""
        self.history = []
        self.items = []
        self.shown = []
        self.req_gen = 0
        self.thumb_gen = 0
        self.thumb_loader = None
        self._old_thumbs = []
        self.sort_key = "name"
        self.sort_desc = False

        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header())

        self.tabs = QTabWidget()
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(14, 12, 14, 6)
        wl.addWidget(self.tabs)
        outer.addWidget(wrap, 1)

        self.tabs.addTab(self._build_dashboard(), "Dashboard")
        self.tabs.addTab(self._build_files(), "My Files")
        self.tabs.addTab(self._build_accounts(), "Accounts")
        self.tabs.addTab(self._build_credentials(), "Google Credentials")
        self.tabs.addTab(self._build_guide(), "Setup Guide")

        self.status_lbl = QLabel("Ready")
        self.progress = QProgressBar()
        self.progress.setFixedWidth(260)
        self.progress.setVisible(False)
        self.statusBar().addWidget(self.status_lbl, 1)
        self.statusBar().addPermanentWidget(self.progress)

        for seq, fn in (("F2", self.do_rename), ("F5", self.load), ("Delete", self.do_trash),
                        ("Alt+Left", self.go_back), ("Alt+Up", self.go_up),
                        ("Ctrl+Shift+N", self.do_new_folder)):
            QShortcut(QKeySequence(seq), self, activated=self._files_only(fn))
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.focus_search)

        self.reload_accounts_everywhere()
        saved_view = get_setting("view", "list")
        self.set_view(1 if saved_view == "grid" else 0)
        if not CRED_FILE.exists():
            self.tabs.setCurrentIndex(4)
            self.status_lbl.setText("Welcome! Follow the Setup Guide, then save your credentials.")
        else:
            self.tabs.setCurrentIndex(1)
        self.load()

    def _files_only(self, fn):
        def runner():
            if self.tabs.currentIndex() == 1:
                fn()
        return runner

    def focus_search(self):
        self.tabs.setCurrentIndex(1)
        self.search.setFocus()
        self.search.selectAll()

    # ----- header -----
    def _build_header(self):
        header = QFrame()
        header.setObjectName("header")
        lay = QVBoxLayout(header)
        lay.setContentsMargins(24, 12, 24, 12)
        title = QLabel("CA Drive")
        title.setStyleSheet("font-size: 24pt; font-weight: bold;")
        sub = QLabel("All your Google Drive accounts in one smart file manager")
        sub.setStyleSheet("font-size: 11pt;")
        lay.addWidget(title)
        lay.addWidget(sub)
        return header

    # ----- task runners -----
    def run_task(self, fn, args, on_ok, label):
        """Foreground task (uploads, deletes ...). One at a time, shows a progress bar."""
        if self.busy:
            QMessageBox.information(self, APP_NAME, "Please wait - another operation is still running.")
            return
        self.busy = True
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.status_lbl.setText(label)
        t = Task(fn, *args)
        t.progress.connect(self._on_progress)
        t.finished_ok.connect(lambda res, task=t: self._task_done(task, res, on_ok))
        t.failed.connect(lambda msg, task=t: self._task_failed(task, msg))
        self._tasks.append(t)
        t.start()

    def _on_progress(self, pct, text):
        self.progress.setValue(max(0, min(100, pct)))
        self.status_lbl.setText(text)

    def _finish_task(self, task):
        task.wait()
        if task in self._tasks:
            self._tasks.remove(task)
        self.busy = False
        self.progress.setVisible(False)

    def _task_done(self, task, result, on_ok):
        self._finish_task(task)
        self.status_lbl.setText("Done")
        try:
            if on_ok:
                on_ok(result)
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, "Finished, but updating the screen failed:\n%s" % exc)

    def _task_failed(self, task, message):
        self._finish_task(task)
        self.status_lbl.setText("Failed")
        self.show_error(message)

    def run_bg(self, fn, args, on_ok, on_fail=None):
        """Background task for listing / previews. Does not block other work."""
        t = Task(fn, *args)
        t.finished_ok.connect(lambda res, task=t: self._bg_done(task, res, on_ok))
        t.failed.connect(lambda msg, task=t: self._bg_failed(task, msg, on_fail))
        self._bg.append(t)
        t.start()

    def _bg_finish(self, task):
        task.wait()
        if task in self._bg:
            self._bg.remove(task)

    def _bg_done(self, task, result, on_ok):
        self._bg_finish(task)
        try:
            on_ok(result)
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, "Updating the screen failed:\n%s" % exc)

    def _bg_failed(self, task, message, on_fail):
        self._bg_finish(task)
        if on_fail:
            on_fail(message)
        else:
            self.show_error(message)

    def show_error(self, message):
        low = message.lower()
        if "accessnotconfigured" in message or "has not been used" in message:
            found = re.search(r"project[= ](\d{6,})", message)
            url = "https://console.cloud.google.com/apis/library/drive.googleapis.com"
            if found:
                url += "?project=" + found.group(1)
            ans = QMessageBox.question(
                self, APP_NAME,
                "The Google Drive API is switched off in the Google Cloud project that owns your Client ID.\n\n"
                "Click Enable on the page that opens (same project as your Client ID), wait 1-2 minutes and try again.\n\n"
                "Open the Enable page now?")
            if ans == QMessageBox.StandardButton.Yes:
                webbrowser.open(url)
            return
        hint = ""
        if "invalid_grant" in message or "expired" in low or "revoked" in low:
            hint = "\n\nTip: the Google login has expired or was revoked. Remove the account in the Accounts tab and connect it again."
        elif "access_denied" in message:
            hint = "\n\nTip: add your Gmail address as a Test user on the OAuth consent screen (Setup Guide, step 3)."
        elif "timeout" in low or "timed out" in low:
            hint = ("\n\nTip: the operation timed out. If the browser showed 'Access blocked / Error 403', add your Gmail "
                    "address under Audience -> Test users (Setup Guide, Troubleshooting), then try again.")
        QMessageBox.critical(self, APP_NAME, message[:1500] + hint)

    def reload_accounts_everywhere(self):
        self.refresh_dashboard()
        self.reload_accounts()
        self.reload_account_combo()

    # ===================== DASHBOARD =====================
    def _build_dashboard(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(12)
        f1, self.lbl_total = make_card("TOTAL STORAGE", "#6366F1", "#8B5CF6")
        f2, self.lbl_used = make_card("USED", "#EC4899", "#F43F5E")
        f3, self.lbl_free = make_card("FREE", "#10B981", "#14B8A6")
        f4, self.lbl_accs = make_card("ACCOUNTS", "#F59E0B", "#F97316")
        f5, self.lbl_pct = make_card("OVERALL USAGE", "#3B82F6", "#06B6D4")
        for f in (f1, f2, f3, f4, f5):
            row.addWidget(f)
        v.addLayout(row)

        box = QGroupBox("Storage by account")
        bl = QVBoxLayout(box)
        top = QHBoxLayout()
        top.addStretch(1)
        top.addWidget(make_button("Refresh Quota", "blue", self.do_refresh_quota))
        bl.addLayout(top)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        holder = QWidget()
        holder.setStyleSheet("background: transparent;")
        self.acc_layout = QVBoxLayout(holder)
        scroll.setWidget(holder)
        bl.addWidget(scroll)
        v.addWidget(box, 1)
        return page

    def refresh_dashboard(self):
        accs = dbq("SELECT * FROM accounts ORDER BY priority, id", fetch=True)
        unlimited = any(not a["limit_bytes"] for a in accs)
        used = sum(a["used_bytes"] for a in accs)
        total = sum(a["limit_bytes"] for a in accs)
        self.lbl_used.setText(fmt_size(used))
        self.lbl_accs.setText(str(len(accs)))
        if not accs:
            self.lbl_total.setText("0 B")
            self.lbl_free.setText("0 B")
            self.lbl_pct.setText("-")
        elif unlimited:
            self.lbl_total.setText("Unlimited")
            self.lbl_free.setText("Unlimited")
            self.lbl_pct.setText("-")
        else:
            self.lbl_total.setText(fmt_size(total))
            self.lbl_free.setText(fmt_size(max(total - used, 0)))
            self.lbl_pct.setText("%d%%" % (int(used * 100 / total) if total else 0))

        clear_layout(self.acc_layout)
        if not accs:
            msg = QLabel("No account connected yet.\nFollow the Setup Guide, save your credentials, then use Accounts -> Connect Google Account.")
            msg.setStyleSheet("color:#6B7280; font-size: 11pt;")
            self.acc_layout.addWidget(msg)
        for a in accs:
            limit = a["limit_bytes"]
            pct = int(a["used_bytes"] * 100 / limit) if limit else 0
            card = QFrame()
            card.setStyleSheet("QFrame { background: #FAF5FF; border: 1px solid #E9D5FF; border-radius: 10px; }"
                               "QLabel { border: 0; background: transparent; }")
            cl = QVBoxLayout(card)
            txt = "%s   -   %s used of %s" % (a["email"], fmt_size(a["used_bytes"]),
                                                fmt_size(limit) if limit else "Unlimited")
            lab = QLabel(txt)
            lab.setStyleSheet("font-weight: bold; color: #4C1D95;")
            bar = QProgressBar()
            bar.setValue(max(1, pct) if a["used_bytes"] else 0)
            bar.setFormat("%d%%" % pct)
            bar.setStyleSheet("QProgressBar { border:0; background:#E5E7EB; border-radius:8px; text-align:center; height:16px; }"
                              "QProgressBar::chunk { background:%s; border-radius:8px; }" % bar_color(pct))
            cl.addWidget(lab)
            cl.addWidget(bar)
            self.acc_layout.addWidget(card)
        self.acc_layout.addStretch(1)

    def do_refresh_quota(self):
        def ok(errors):
            self.reload_accounts_everywhere()
            if errors:
                QMessageBox.warning(self, APP_NAME, "Some accounts could not be checked:\n\n" + "\n".join(errors))
        self.run_task(task_refresh_all, (), ok, "Refreshing quota...")

    # ===================== MY FILES (the file manager) =====================
    def _build_files(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setSpacing(8)

        # --- navigation row ---
        nav = QHBoxLayout()
        nav.addWidget(make_button("Back", "indigo", self.go_back))
        nav.addWidget(make_button("Up", "indigo", self.go_up))
        nav.addWidget(make_button("Refresh", "blue", self.load))
        self.acc_combo = QComboBox()
        self.acc_combo.setMinimumWidth(240)
        self.acc_combo.currentIndexChanged.connect(lambda _i: self.on_account_changed())
        nav.addWidget(self.acc_combo)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search in Google Drive (press Enter)...")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self.do_search)
        self.search.textChanged.connect(self.on_search_text)
        nav.addWidget(self.search, 1)
        v.addLayout(nav)

        # --- breadcrumb ---
        self.crumb = QLabel()
        self.crumb.setTextFormat(Qt.TextFormat.RichText)
        self.crumb.setStyleSheet("font-size: 11pt; padding: 2px 4px; color: #4C1D95;")
        self.crumb.linkActivated.connect(self.on_crumb)
        v.addWidget(self.crumb)

        # --- action rows ---
        self.btn_upload = make_button("Upload Files", "green", self.do_upload)
        self.btn_upload_dir = make_button("Upload Folder", "green", self.do_upload_folder)
        self.btn_newfolder = make_button("New Folder", "orange", self.do_new_folder)
        self.create_only = [self.btn_upload, self.btn_upload_dir, self.btn_newfolder]
        row1 = QHBoxLayout()
        for b in self.create_only:
            row1.addWidget(b)
        row1.addStretch(1)
        row1.addWidget(QLabel("Sort:"))
        self.sort_combo = QComboBox()
        for label, key in (("Name", "name"), ("Modified", "modified"), ("Size", "size"), ("Type", "type")):
            self.sort_combo.addItem(label, key)
        self.sort_combo.currentIndexChanged.connect(lambda _i: self.on_sort_combo())
        row1.addWidget(self.sort_combo)
        self.btn_order = make_button("A-Z", "pink", self.toggle_order)
        row1.addWidget(self.btn_order)
        self.btn_list = make_button("List", "indigo", lambda: self.set_view(0))
        self.btn_grid = make_button("Grid", "indigo", lambda: self.set_view(1))
        row1.addWidget(self.btn_list)
        row1.addWidget(self.btn_grid)
        v.addLayout(row1)

        self.btn_preview = make_button("Preview", "indigo", self.do_preview)
        self.btn_download = make_button("Download", "blue", self.do_download)
        self.btn_rename = make_button("Rename", "pink", self.do_rename)
        self.btn_move = make_button("Move", "orange", self.do_move)
        self.btn_copy = make_button("Copy", "orange", self.do_copy)
        self.btn_star = make_button("Star / Unstar", "pink", self.do_star)
        self.btn_trash = make_button("Move to Trash", "red", self.do_trash)
        self.btn_restore = make_button("Restore", "green", self.do_restore)
        self.btn_purge = make_button("Delete Forever", "red", self.do_purge)
        self.btn_empty = make_button("Empty Trash", "orange", self.do_empty_trash)
        self.btn_open = make_button("Open in Browser", "blue", self.do_open_browser)
        self.btn_details = make_button("Details", "indigo", self.do_details)
        self.btn_selall = make_button("Select All", "indigo", self.do_select_all)
        self.normal_only = [self.btn_rename, self.btn_move, self.btn_copy, self.btn_star, self.btn_trash]
        self.trash_only = [self.btn_restore, self.btn_purge, self.btn_empty]
        row2 = QHBoxLayout()
        for b in (self.btn_preview, self.btn_download, self.btn_rename, self.btn_move, self.btn_copy,
                  self.btn_star, self.btn_trash, self.btn_restore, self.btn_purge, self.btn_empty,
                  self.btn_open, self.btn_details, self.btn_selall):
            row2.addWidget(b)
        row2.addStretch(1)
        v.addLayout(row2)

        # --- body: places | views ---
        split = QSplitter()
        self.places = QListWidget()
        self.places.setObjectName("places")
        self.places.setFixedWidth(190)
        for key, label, color in PLACES:
            it = QListWidgetItem(make_icon(("Folder", color, ""), 32), label)
            it.setData(Qt.ItemDataRole.UserRole, key)
            self.places.addItem(it)
        self.places.setCurrentRow(0)
        self.places.currentRowChanged.connect(self.on_place_changed)
        split.addWidget(self.places)

        self.stack = QStackedWidget()
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Name", "Account", "Modified", "Size", "Type"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setIconSize(QSize(26, 26))
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in (1, 2, 3, 4):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        hh.sectionClicked.connect(self.on_header_clicked)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(lambda pos: self.show_menu(self.table, pos))
        self.table.itemActivated.connect(lambda _it: self.open_selected())
        self.table.itemSelectionChanged.connect(self.update_count)
        self.stack.addWidget(self.table)

        self.grid = QListWidget()
        self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setMovement(QListView.Movement.Static)
        self.grid.setIconSize(QSize(96, 96))
        self.grid.setGridSize(QSize(140, 150))
        self.grid.setSpacing(6)
        self.grid.setWordWrap(True)
        self.grid.setUniformItemSizes(True)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(lambda pos: self.show_menu(self.grid, pos))
        self.grid.itemActivated.connect(lambda _it: self.open_selected())
        self.grid.itemSelectionChanged.connect(self.update_count)
        self.stack.addWidget(self.grid)
        split.addWidget(self.stack)
        split.setStretchFactor(1, 1)
        v.addWidget(split, 1)

        self.count_lbl = QLabel("")
        self.count_lbl.setStyleSheet("color:#4C1D95; font-weight:bold; padding:2px 4px;")
        v.addWidget(self.count_lbl)
        return page

    # ----- state helpers -----
    def effective_acc(self):
        if self.path:
            return self.path[-1]["acc"]
        return self.acc_combo.currentData() or 0

    def push_history(self):
        self.history.append((self.place, [dict(p) for p in self.path], self.search_text))
        if len(self.history) > 50:
            self.history.pop(0)

    def sync_ui_from_state(self):
        keys = [k for k, _l, _c in PLACES]
        self.places.blockSignals(True)
        self.places.setCurrentRow(keys.index(self.place))
        self.places.blockSignals(False)
        self.search.blockSignals(True)
        self.search.setText(self.search_text)
        self.search.blockSignals(False)

    def reload_account_combo(self):
        cur = self.acc_combo.currentData() if self.acc_combo.count() else 0
        self.acc_combo.blockSignals(True)
        self.acc_combo.clear()
        self.acc_combo.addItem("All accounts", 0)
        for a in dbq("SELECT id, email FROM accounts ORDER BY priority, id", fetch=True):
            self.acc_combo.addItem(a["email"], a["id"])
        self.acc_combo.setCurrentIndex(max(self.acc_combo.findData(cur), 0))
        self.acc_combo.blockSignals(False)

    # ----- navigation -----
    def on_place_changed(self, row):
        if row < 0:
            return
        key = self.places.item(row).data(Qt.ItemDataRole.UserRole)
        self.push_history()
        self.place = key
        self.path = []
        self.search_text = ""
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.load()

    def on_account_changed(self):
        self.path = []
        self.load()

    def do_search(self):
        text = self.search.text().strip()
        if not text:
            return
        self.push_history()
        self.search_text = text
        self.load()

    def on_search_text(self, text):
        if not text.strip() and self.search_text:
            self.search_text = ""
            self.load()

    def go_back(self):
        if not self.history:
            return
        self.place, self.path, self.search_text = self.history.pop()
        self.sync_ui_from_state()
        self.load()

    def go_up(self):
        if self.search_text:
            self.push_history()
            self.search_text = ""
            self.sync_ui_from_state()
            self.load()
        elif self.path:
            self.push_history()
            self.path.pop()
            self.load()

    def on_crumb(self, href):
        try:
            idx = int(href)
        except ValueError:
            return
        self.push_history()
        self.path = self.path[:idx]
        self.load()

    def open_folder(self, item):
        if self.place == "trash":
            QMessageBox.information(self, APP_NAME, "Restore the folder first to open it.")
            return
        self.push_history()
        self.place = "drive"
        self.search_text = ""
        self.path.append({"acc": item["acc_id"], "id": item["real_id"], "name": item["name"]})
        self.sync_ui_from_state()
        self.load()

    def update_crumb(self):
        names = dict((k, label) for k, label, _c in PLACES)
        if self.search_text:
            html = 'Search results for <b>"%s"</b>' % html_escape(self.search_text)
        elif self.place == "drive" and self.path:
            parts = ['<a href="0">My Drive</a>']
            for i, p in enumerate(self.path):
                nm = html_escape(p["name"])
                if i == len(self.path) - 1:
                    parts.append("<b>%s</b>" % nm)
                else:
                    parts.append('<a href="%d">%s</a>' % (i + 1, nm))
            html = " &rsaquo; ".join(parts)
        else:
            html = "<b>%s</b>" % names[self.place]
        scope = self.acc_combo.currentText() if self.acc_combo.currentData() else "all accounts"
        if self.path:
            scope = "account of this folder"
        self.crumb.setText(html + "  <span style='color:#9CA3AF;'>(%s)</span>" % html_escape(scope))

    def update_buttons_for_place(self):
        trash = self.place == "trash"
        creating = self.place == "drive" and not self.search_text
        for b in self.create_only:
            b.setVisible(creating)
        for b in self.normal_only:
            b.setVisible(not trash)
        for b in self.trash_only:
            b.setVisible(trash)

    def load(self):
        self.req_gen += 1
        gen = self.req_gen
        self.update_crumb()
        self.update_buttons_for_place()
        if not dbq("SELECT COUNT(*) AS c FROM accounts", fetch=True)[0]["c"]:
            self.items = []
            self.populate()
            self.count_lbl.setText("No Google account connected yet. Open the Accounts tab to connect one.")
            return
        req = {"acc": self.effective_acc(), "place": self.place,
               "folder": self.path[-1]["id"] if self.path else "root",
               "search": self.search_text}
        self.count_lbl.setText("Loading...")
        self.status_lbl.setText("Loading from Google Drive...")
        self.run_bg(task_list, (req,), lambda res, g=gen: self.on_listed(g, res),
                    lambda msg, g=gen: self.on_list_failed(g, msg))

    def on_listed(self, gen, res):
        if gen != self.req_gen:
            return
        self.items = res["items"]
        self.populate()
        self.status_lbl.setText("Ready")
        if res["errors"]:
            self.show_error("\n".join(res["errors"]))

    def on_list_failed(self, gen, msg):
        if gen != self.req_gen:
            return
        self.count_lbl.setText("Could not load this view.")
        self.show_error(msg)

    # ----- sorting / populating -----
    def on_sort_combo(self):
        self.sort_key = self.sort_combo.currentData()
        self.populate()

    def toggle_order(self):
        self.sort_desc = not self.sort_desc
        self.btn_order.setText("Z-A" if self.sort_desc else "A-Z")
        self.populate()

    def on_header_clicked(self, col):
        key = {0: "name", 2: "modified", 3: "size", 4: "type"}.get(col)
        if key is None:
            return
        if key == self.sort_key:
            self.sort_desc = not self.sort_desc
            self.btn_order.setText("Z-A" if self.sort_desc else "A-Z")
        else:
            self.sort_key = key
            self.sort_combo.blockSignals(True)
            self.sort_combo.setCurrentIndex(self.sort_combo.findData(key))
            self.sort_combo.blockSignals(False)
        self.populate()

    def sorted_items(self):
        key = self.sort_key

        def k(it):
            if key == "modified":
                return it.get("modifiedTime", "")
            if key == "size":
                return it.get("size", 0)
            if key == "type":
                return file_kind(it["real_mime"], it["name"])[0]
            return it["name"].lower()
        folders = sorted([i for i in self.items if is_folder(i)], key=k, reverse=self.sort_desc)
        files = sorted([i for i in self.items if not is_folder(i)], key=k, reverse=self.sort_desc)
        return folders + files

    def display_name(self, it):
        name = it["name"]
        if it.get("is_shortcut"):
            name = "\u21AA " + name
        if it.get("starred"):
            name = "\u2605 " + name
        return name

    def populate(self):
        self.shown = self.sorted_items()
        self.table.setRowCount(len(self.shown))
        self.grid.clear()
        for idx, it in enumerate(self.shown):
            info = file_kind(it["real_mime"], it["name"])
            size_txt = "-" if (is_folder(it) or it["real_mime"].startswith(GOOGLE_PREFIX)) else fmt_size(it["size"])
            vals = [self.display_name(it), it["acc_email"], fmt_time(it.get("modifiedTime")), size_txt, info[0]]
            for c, val in enumerate(vals):
                cell = QTableWidgetItem(val)
                if c == 0:
                    cell.setIcon(make_icon(info, 32))
                    cell.setData(Qt.ItemDataRole.UserRole, idx)
                self.table.setItem(idx, c, cell)
            g = QListWidgetItem(make_icon(info, 96), self.display_name(it))
            g.setData(Qt.ItemDataRole.UserRole, idx)
            g.setToolTip("%s\n%s" % (it["name"], it["acc_email"]))
            self.grid.addItem(g)
        self.update_count()
        self.maybe_load_thumbs()

    def update_count(self):
        if not dbq("SELECT COUNT(*) AS c FROM accounts", fetch=True)[0]["c"]:
            return
        sel = len(self.selected_items())
        txt = "%d item(s)" % len(self.shown)
        if sel:
            txt += "   |   %d selected" % sel
        self.count_lbl.setText(txt)

    def set_view(self, idx):
        self.stack.setCurrentIndex(idx)
        set_setting("view", "grid" if idx == 1 else "list")
        self.btn_list.setProperty("tone", "pink" if idx == 0 else "indigo")
        self.btn_grid.setProperty("tone", "pink" if idx == 1 else "indigo")
        for b in (self.btn_list, self.btn_grid):
            b.style().unpolish(b)
            b.style().polish(b)
        if idx == 1:
            self.maybe_load_thumbs()

    def maybe_load_thumbs(self):
        self.thumb_gen += 1
        if self.thumb_loader is not None:
            self.thumb_loader.stop()
            self._old_thumbs.append(self.thumb_loader)
            self.thumb_loader = None
        self._old_thumbs = [t for t in self._old_thumbs if not t.isFinished()]
        if self.stack.currentIndex() != 1:
            return
        jobs = [(i, it["thumbnailLink"], it["acc_id"]) for i, it in enumerate(self.shown) if it.get("thumbnailLink")]
        if not jobs:
            return
        loader = ThumbLoader(self.thumb_gen, jobs)
        loader.loaded.connect(self.on_thumb)
        self.thumb_loader = loader
        loader.start()

    def on_thumb(self, gen, idx, data):
        if gen != self.thumb_gen or idx >= self.grid.count():
            return
        pm = QPixmap()
        if pm.loadFromData(data):
            self.grid.item(idx).setIcon(QIcon(pm))

    # ----- selection helpers -----
    def selected_items(self):
        if self.stack.currentIndex() == 0:
            rows = sorted(set(i.row() for i in self.table.selectedIndexes()))
            idxs = []
            for r in rows:
                cell = self.table.item(r, 0)
                if cell is not None:
                    idxs.append(cell.data(Qt.ItemDataRole.UserRole))
        else:
            idxs = [g.data(Qt.ItemDataRole.UserRole) for g in self.grid.selectedItems()]
        return [self.shown[i] for i in idxs if i is not None and 0 <= i < len(self.shown)]

    def need_sel(self, exactly_one=False):
        items = self.selected_items()
        if not items:
            QMessageBox.information(self, APP_NAME, "Please select one or more items first.")
            return None
        if exactly_one and len(items) != 1:
            QMessageBox.information(self, APP_NAME, "Please select exactly one item.")
            return None
        return items

    def do_select_all(self):
        if self.stack.currentIndex() == 0:
            self.table.selectAll()
        else:
            self.grid.selectAll()

    def open_selected(self):
        items = self.selected_items()
        if not items:
            return
        it = items[0]
        if is_folder(it):
            self.open_folder(it)
        else:
            self.do_preview()

    def show_menu(self, widget, pos):
        menu = QMenu(self)
        items = self.selected_items()
        trash = self.place == "trash"
        if not items:
            if self.place == "drive" and not self.search_text:
                menu.addAction("New Folder", self.do_new_folder)
                menu.addAction("Upload Files", self.do_upload)
                menu.addAction("Upload Folder", self.do_upload_folder)
            menu.addAction("Refresh", self.load)
            if trash:
                menu.addAction("Empty Trash", self.do_empty_trash)
        else:
            menu.addAction("Open / Preview", self.open_selected)
            menu.addAction("Download", self.do_download)
            menu.addAction("Open in Browser", self.do_open_browser)
            menu.addSeparator()
            if trash:
                menu.addAction("Restore", self.do_restore)
                menu.addAction("Delete Forever", self.do_purge)
            else:
                menu.addAction("Rename", self.do_rename)
                menu.addAction("Move to...", self.do_move)
                menu.addAction("Copy to...", self.do_copy)
                menu.addAction("Star / Unstar", self.do_star)
                menu.addSeparator()
                menu.addAction("Move to Trash", self.do_trash)
            menu.addSeparator()
            menu.addAction("Details", self.do_details)
        menu.exec(widget.viewport().mapToGlobal(pos))

    # ----- file actions -----
    def act(self, label, items, fn, refresh_quota=False):
        def ok(res):
            self.load()
            if refresh_quota:
                self.refresh_dashboard()
            if res["errors"]:
                QMessageBox.warning(self, APP_NAME, "%s finished with problems (%d ok):\n\n%s" %
                                    (label, res["done"], "\n".join(res["errors"][:15])))
            else:
                self.status_lbl.setText("%s: %d item(s) done" % (label, res["done"]))
        self.run_task(task_each, (label, items, fn, refresh_quota), ok, label + "...")

    def drive_target(self, auto_ok):
        """Where do uploads / new folders go?  Returns (acc_id, parent_id) or None."""
        if self.place != "drive" or self.search_text:
            QMessageBox.information(self, APP_NAME, "Open 'My Drive' (and a folder) first. Uploads and new folders are created in the folder you are viewing.")
            return None
        acc = self.effective_acc()
        if acc:
            return (acc, self.path[-1]["id"] if self.path else "root")
        rows = dbq("SELECT id, email FROM accounts ORDER BY priority, id", fetch=True)
        if not rows:
            QMessageBox.information(self, APP_NAME, "Connect a Google account first (Accounts tab).")
            return None
        if len(rows) == 1:
            return (rows[0]["id"], "root")
        labels = [r["email"] for r in rows]
        if auto_ok:
            labels = ["Automatic (best account by routing policy)"] + labels
        choice, ok = QInputDialog.getItem(self, "Choose account", "In which Google account?", labels, 0, False)
        if not ok:
            return None
        if auto_ok and labels.index(choice) == 0:
            return (0, "root")
        for r in rows:
            if r["email"] == choice:
                return (r["id"], "root")
        return None

    def start_upload(self, paths):
        target = self.drive_target(True)
        if target is None:
            return

        def ok(res):
            self.load()
            self.refresh_dashboard()
            if res["errors"]:
                QMessageBox.warning(self, APP_NAME, "Upload finished with problems:\n\n" + "\n".join(res["errors"][:15]))
            else:
                self.status_lbl.setText("Uploaded %d file(s)" % res["done"])
        self.run_task(task_upload, (paths, target[0], target[1]), ok, "Uploading...")

    def do_upload(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Choose files to upload")
        if paths:
            self.start_upload(paths)

    def do_upload_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder to upload")
        if folder:
            self.start_upload([folder])

    def do_new_folder(self):
        target = self.drive_target(False)
        if target is None:
            return
        name, ok = QInputDialog.getText(self, "New Folder", "Folder name:")
        name = name.strip()
        if not ok or not name:
            return
        self.run_task(task_make_folder, (target[0], target[1], name), lambda _r: self.load(), "Creating folder...")

    def do_download(self):
        items = self.need_sel()
        if not items:
            return
        if len(items) == 1 and not is_folder(items[0]):
            it = items[0]
            suggested = it["name"]
            mime = it["real_mime"]
            if mime.startswith(GOOGLE_PREFIX):
                suggested += EXPORTS.get(mime, ("", ".pdf"))[1]
            dest, _ = QFileDialog.getSaveFileName(self, "Save file as", suggested)
            if not dest:
                return
            as_file = True
        else:
            dest = QFileDialog.getExistingDirectory(self, "Choose a folder to save into")
            if not dest:
                return
            as_file = False

        def ok(res):
            if res["errors"]:
                QMessageBox.warning(self, APP_NAME, "Downloaded %d item(s) with problems:\n\n%s" %
                                    (res["done"], "\n".join(res["errors"][:15])))
            else:
                QMessageBox.information(self, APP_NAME, "Downloaded %d item(s)." % res["done"])
        self.run_task(task_download, (items, dest, as_file), ok, "Downloading...")

    def do_preview(self):
        items = self.need_sel()
        if not items:
            return
        it = items[0]
        if is_folder(it):
            self.open_folder(it)
            return
        if it["size"] > 100 * 1024 * 1024:
            if QMessageBox.question(self, APP_NAME, "This file is %s. Download it to preview?" % fmt_size(it["size"])) != QMessageBox.StandardButton.Yes:
                return
        if self.preview_dir is None:
            self.preview_dir = tempfile.mkdtemp(prefix="cadrive_")
        self.status_lbl.setText("Preparing preview of %s ..." % it["name"])
        self.run_bg(task_preview, (it, self.preview_dir), self.show_preview)

    def show_preview(self, res):
        self.status_lbl.setText("Ready")
        path = res["path"]
        name = res["item"]["name"]
        ext = os.path.splitext(path)[1].lower()
        mime = mimetypes.guess_type(path)[0] or ""
        if mime.startswith("image/") and ext != ".svg":
            pix = QPixmap(path)
            if not pix.isNull():
                self._show_image(name, pix)
                return
        if (mime.startswith("text/") or ext in TEXT_EXT) and os.path.getsize(path) < 1500000:
            self._show_text(name, path)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _show_image(self, title, pix):
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.resize(960, 700)
        lay = QVBoxLayout(dlg)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        label = QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if pix.width() > 1800:
            pix = pix.scaledToWidth(1800, Qt.TransformationMode.SmoothTransformation)
        label.setPixmap(pix)
        scroll.setWidget(label)
        lay.addWidget(scroll)
        dlg.exec()

    def _show_text(self, title, path):
        with open(path, "rb") as fh:
            data = fh.read(1500000)
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.resize(960, 700)
        lay = QVBoxLayout(dlg)
        ed = QPlainTextEdit()
        ed.setReadOnly(True)
        ed.setStyleSheet("font-family: Consolas, 'Courier New', monospace;")
        ed.setPlainText(data.decode("utf-8", errors="replace"))
        lay.addWidget(ed)
        dlg.exec()

    def do_rename(self):
        items = self.need_sel(exactly_one=True)
        if not items or self.place == "trash":
            return
        it = items[0]
        new, ok = QInputDialog.getText(self, "Rename", "New name:", text=it["name"])
        new = new.strip()
        if not ok or not new or new == it["name"]:
            return
        self.act("Renaming", items, lambda svc, x: svc.files().update(
            fileId=x["id"], body={"name": new}, fields="id").execute())

    def _pick_destination(self, items, title):
        accs = set(i["acc_id"] for i in items)
        if len(accs) != 1:
            QMessageBox.information(self, APP_NAME, "Please select items from ONE Google account only (Drive cannot move/copy between accounts).")
            return None
        try:
            dlg = FolderPicker(self, list(accs)[0], title)
        except Exception as exc:
            self.show_error(str(exc))
            return None
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None
        return dlg.chosen_id

    def do_move(self):
        items = self.need_sel()
        if not items or self.place == "trash":
            return
        dest = self._pick_destination(items, "Move to folder")
        if not dest:
            return

        def mover(svc, x):
            kwargs = dict(fileId=x["id"], addParents=dest, fields="id,parents")
            if x["parents"]:
                kwargs["removeParents"] = ",".join(x["parents"])
            svc.files().update(**kwargs).execute()
        self.act("Moving", items, mover)

    def do_copy(self):
        items = self.need_sel()
        if not items or self.place == "trash":
            return
        dest = self._pick_destination(items, "Copy to folder")
        if not dest:
            return

        def copier(svc, x):
            if is_folder(x):
                raise RuntimeError("Google Drive cannot copy folders (copy the files inside instead).")
            body = {"parents": [dest]}
            if dest in x["parents"]:
                body["name"] = "Copy of " + x["name"]
            svc.files().copy(fileId=x["id"], body=body, fields="id").execute()
        self.act("Copying", items, copier, refresh_quota=True)

    def do_star(self):
        items = self.need_sel()
        if not items or self.place == "trash":
            return
        make_star = not all(i.get("starred") for i in items)
        self.act("Starring" if make_star else "Unstarring", items, lambda svc, x: svc.files().update(
            fileId=x["id"], body={"starred": make_star}, fields="id").execute())

    def do_trash(self):
        items = self.need_sel()
        if not items:
            return
        if self.place == "trash":
            self.do_purge()
            return
        self.act("Moving to trash", items, lambda svc, x: svc.files().update(
            fileId=x["id"], body={"trashed": True}, fields="id").execute(), refresh_quota=True)

    def do_restore(self):
        items = self.need_sel()
        if not items:
            return
        self.act("Restoring", items, lambda svc, x: svc.files().update(
            fileId=x["id"], body={"trashed": False}, fields="id").execute(), refresh_quota=True)

    def do_purge(self):
        items = self.need_sel()
        if not items:
            return
        msg = "Permanently delete %d item(s) from Google Drive?\nThis cannot be undone." % len(items)
        if QMessageBox.question(self, APP_NAME, msg) != QMessageBox.StandardButton.Yes:
            return
        self.act("Deleting forever", items, lambda svc, x: svc.files().delete(fileId=x["id"]).execute(),
                 refresh_quota=True)

    def do_empty_trash(self):
        acc = self.effective_acc()
        if acc:
            ids = [acc]
            who = "the selected account"
        else:
            ids = [r["id"] for r in dbq("SELECT id FROM accounts", fetch=True)]
            who = "ALL connected accounts"
        if not ids:
            return
        if QMessageBox.question(self, APP_NAME, "Permanently empty the trash of %s?\nThis cannot be undone." % who) != QMessageBox.StandardButton.Yes:
            return

        def ok(res):
            self.load()
            self.refresh_dashboard()
            if res["errors"]:
                QMessageBox.warning(self, APP_NAME, "\n".join(res["errors"]))
        self.run_task(task_empty_trash, (ids,), ok, "Emptying trash...")

    def do_open_browser(self):
        items = self.need_sel()
        if not items:
            return
        for it in items[:5]:
            link = it.get("webViewLink")
            if link:
                webbrowser.open(link)
        if len(items) > 5:
            self.status_lbl.setText("Opened the first 5 items in the browser.")

    def do_details(self):
        items = self.need_sel(exactly_one=True)
        if not items:
            return
        it = items[0]
        owner = ", ".join(o.get("displayName", "") for o in it.get("owners", [])) or "-"
        text = ("Name: %s\nType: %s\nSize: %s\nModified: %s\nOwner: %s\nAccount: %s\nShared: %s\nStarred: %s\nFile ID: %s" %
                (it["name"], file_kind(it["real_mime"], it["name"])[0],
                 "-" if (is_folder(it) or it["real_mime"].startswith(GOOGLE_PREFIX)) else fmt_size(it["size"]),
                 fmt_time(it.get("modifiedTime")), owner, it["acc_email"],
                 "Yes" if it.get("shared") else "No", "Yes" if it.get("starred") else "No", it["id"]))
        QMessageBox.information(self, "Details", text)

    # ----- drag and drop upload -----
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.tabs.setCurrentIndex(1)
            self.start_upload(paths)

    # ===================== ACCOUNTS =====================
    def _build_accounts(self):
        page = QWidget()
        v = QVBoxLayout(page)
        bar = QHBoxLayout()
        bar.addWidget(make_button("Connect Google Account", "green", self.do_connect))
        bar.addWidget(make_button("Browse Files", "indigo", self.do_browse_account))
        bar.addWidget(make_button("Refresh Quota", "blue", self.do_refresh_quota))
        bar.addWidget(make_button("Set Priority", "orange", self.do_priority))
        bar.addWidget(make_button("Remove Account", "red", self.do_remove_account))
        bar.addStretch(1)
        v.addLayout(bar)

        self.acc_table = QTableWidget(0, 6)
        self.acc_table.setHorizontalHeaderLabels(["Priority", "Google account", "Used", "Total", "Free", "Usage"])
        self.acc_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.acc_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.acc_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.acc_table.setAlternatingRowColors(True)
        self.acc_table.verticalHeader().setVisible(False)
        hh = self.acc_table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for c in (0, 2, 3, 4, 5):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        v.addWidget(self.acc_table, 1)

        box = QGroupBox("Automatic upload routing policy")
        bl = QVBoxLayout(box)
        bl.addWidget(QLabel("Used when you upload from the 'All accounts' view and choose 'Automatic':"))
        self.policy = QComboBox()
        self.policy.addItem("Account with the most free space", "most_available")
        self.policy.addItem("Round-robin (take turns)", "round_robin")
        self.policy.addItem("Priority order (lowest number first)", "priority")
        idx = self.policy.findData(get_setting("policy", "most_available"))
        self.policy.setCurrentIndex(max(idx, 0))
        self.policy.currentIndexChanged.connect(lambda _i: set_setting("policy", self.policy.currentData()))
        bl.addWidget(self.policy)
        v.addWidget(box)
        return page

    def reload_accounts(self):
        accs = dbq("SELECT * FROM accounts ORDER BY priority, id", fetch=True)
        self.acc_table.setRowCount(0)
        for a in accs:
            row = self.acc_table.rowCount()
            self.acc_table.insertRow(row)
            limit = a["limit_bytes"]
            pct = ("%d%%" % int(a["used_bytes"] * 100 / limit)) if limit else "-"
            vals = [str(a["priority"]), a["email"], fmt_size(a["used_bytes"]),
                    fmt_size(limit) if limit else "Unlimited",
                    fmt_size(max(limit - a["used_bytes"], 0)) if limit else "Unlimited", pct]
            for c, val in enumerate(vals):
                cell = QTableWidgetItem(val)
                if c == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, a["id"])
                self.acc_table.setItem(row, c, cell)

    def selected_account_id(self):
        rows = self.acc_table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, APP_NAME, "Please select an account in the table first.")
            return None
        return self.acc_table.item(rows[0].row(), 0).data(Qt.ItemDataRole.UserRole)

    def do_connect(self):
        if not CRED_FILE.exists():
            QMessageBox.warning(self, APP_NAME, "Credentials are missing.\nSave them in the 'Google Credentials' tab first (see Setup Guide).")
            self.tabs.setCurrentIndex(3)
            return
        pre = QMessageBox.question(
            self, APP_NAME,
            "Before signing in, make sure the Gmail address you will use is added as a TEST USER "
            "in Google Cloud Console (Audience -> Test users), otherwise Google shows 'Access blocked: "
            "Error 403 access_denied'.\n\nContinue to Google sign-in?")
        if pre != QMessageBox.StandardButton.Yes:
            return

        def ok(email):
            self.reload_accounts_everywhere()
            self.load()
            QMessageBox.information(self, APP_NAME, "Connected: %s\n\nOpen the 'My Files' tab to browse it." % email)
        self.run_task(task_connect, (), ok, "Waiting for Google sign-in in your browser (up to 3 minutes)...")

    def do_browse_account(self):
        acc_id = self.selected_account_id()
        if acc_id is None:
            return
        self.acc_combo.blockSignals(True)
        self.acc_combo.setCurrentIndex(max(self.acc_combo.findData(acc_id), 0))
        self.acc_combo.blockSignals(False)
        self.path = []
        self.tabs.setCurrentIndex(1)
        self.load()

    def do_priority(self):
        acc_id = self.selected_account_id()
        if acc_id is None:
            return
        acc = get_account(acc_id)
        val, ok = QInputDialog.getInt(self, "Priority", "Priority (1 = used first):", int(acc["priority"]), 1, 99)
        if ok:
            dbq("UPDATE accounts SET priority=? WHERE id=?", (val, acc_id))
            self.reload_accounts()

    def do_remove_account(self):
        acc_id = self.selected_account_id()
        if acc_id is None:
            return
        acc = get_account(acc_id)
        msg = ("Remove %s from CA Drive?\n\nYour files stay safe in that Google Drive; "
               "the account just disappears from this app.") % acc["email"]
        if QMessageBox.question(self, APP_NAME, msg) != QMessageBox.StandardButton.Yes:
            return
        try:
            Path(acc["token_file"]).unlink()
        except Exception:
            pass
        dbq("DELETE FROM accounts WHERE id=?", (acc_id,))
        self.path = [p for p in self.path if p["acc"] != acc_id]
        self.reload_accounts_everywhere()
        self.load()

    # ===================== GOOGLE CREDENTIALS =====================
    def _build_credentials(self):
        page = QWidget()
        v = QVBoxLayout(page)

        box = QGroupBox("Enter your Google OAuth credentials")
        form = QFormLayout(box)
        self.ed_project = QLineEdit()
        self.ed_project.setPlaceholderText("e.g. ca-drive-123456")
        self.ed_client_id = QLineEdit()
        self.ed_client_id.setPlaceholderText("xxxxxxxx-xxxx.apps.googleusercontent.com")
        self.ed_secret = QLineEdit()
        self.ed_secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.ed_secret.setPlaceholderText("GOCSPX-...")
        show = QCheckBox("Show secret")
        show.toggled.connect(lambda on: self.ed_secret.setEchoMode(
            QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        form.addRow("Project ID:", self.ed_project)
        form.addRow("Client ID:", self.ed_client_id)
        form.addRow("Client Secret:", self.ed_secret)
        form.addRow("", show)
        btns = QHBoxLayout()
        btns.addWidget(make_button("Save credentials.json", "green", self.save_credentials))
        btns.addWidget(make_button("Export a copy...", "blue", self.export_credentials))
        btns.addWidget(make_button("Import existing JSON...", "orange", self.import_credentials))
        btns.addStretch(1)
        form.addRow(btns)
        self.cred_status = QLabel()
        self.cred_status.setWordWrap(True)
        form.addRow(self.cred_status)
        v.addWidget(box)

        links = QGroupBox("Quick links to Google Cloud Console")
        grid = QGridLayout(links)
        link_defs = [
            ("1. Create project", "indigo", "https://console.cloud.google.com/projectcreate"),
            ("2. Enable Drive API", "pink", "https://console.cloud.google.com/apis/library/drive.googleapis.com"),
            ("3. Consent screen", "orange", "https://console.cloud.google.com/apis/credentials/consent"),
            ("4. Create OAuth client", "green", "https://console.cloud.google.com/apis/credentials"),
        ]
        for i, (text, tone, url) in enumerate(link_defs):
            grid.addWidget(make_button(text, tone, lambda u=url: webbrowser.open(u)), 0, i)
        v.addWidget(links)

        note = QLabel("Important: create the client as <b>Desktop app</b>. The Client ID and Secret are shown by Google right "
                      "after you create it. Saved files stay on this computer only:<br><code>%s</code><br><br>"
                      "After saving, go to the <b>Accounts</b> tab and click <b>Connect Google Account</b>. "
                      "Need help? Open the <b>Setup Guide</b> tab." % str(CRED_FILE))
        note.setWordWrap(True)
        note.setStyleSheet("background:#FEF3C7; border:2px solid #FCD34D; border-radius:10px; padding:12px; color:#78350F;")
        v.addWidget(note)
        v.addStretch(1)
        self.load_credential_fields()
        return page

    def load_credential_fields(self):
        if CRED_FILE.exists():
            try:
                data = json.loads(CRED_FILE.read_text(encoding="utf-8"))
                inst = data.get("installed", {})
                self.ed_project.setText(inst.get("project_id", ""))
                self.ed_client_id.setText(inst.get("client_id", ""))
                self.ed_secret.setText(inst.get("client_secret", ""))
                self.cred_status.setText("<span style='color:#059669;'><b>credentials.json is saved and ready.</b></span>")
                return
            except Exception:
                pass
        self.cred_status.setText("<span style='color:#E11D48;'><b>No credentials saved yet.</b></span>")

    def _credentials_dict(self):
        project = self.ed_project.text().strip()
        cid = self.ed_client_id.text().strip()
        secret = self.ed_secret.text().strip()
        if not cid or not secret:
            QMessageBox.warning(self, APP_NAME, "Please enter both the Client ID and the Client Secret.")
            return None
        if not cid.endswith(".apps.googleusercontent.com"):
            QMessageBox.warning(self, APP_NAME, "The Client ID should end with '.apps.googleusercontent.com'.\nPlease copy it again from Google Cloud Console.")
            return None
        return {"installed": {
            "client_id": cid,
            "project_id": project or "ca-drive",
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
            "client_secret": secret,
            "redirect_uris": ["http://localhost"]}}

    def save_credentials(self):
        data = self._credentials_dict()
        if data is None:
            return
        CRED_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        protect_file(CRED_FILE)
        self.load_credential_fields()
        QMessageBox.information(self, APP_NAME, "credentials.json saved.\nNext: Accounts tab -> Connect Google Account.")

    def export_credentials(self):
        data = self._credentials_dict()
        if data is None:
            return
        dest, _ = QFileDialog.getSaveFileName(self, "Export credentials.json", "credentials.json", "JSON files (*.json)")
        if dest:
            Path(dest).write_text(json.dumps(data, indent=2), encoding="utf-8")
            QMessageBox.information(self, APP_NAME, "Saved a copy to:\n" + dest + "\n\nKeep this file private.")

    def import_credentials(self):
        src, _ = QFileDialog.getOpenFileName(self, "Choose the JSON downloaded from Google", "", "JSON files (*.json)")
        if not src:
            return
        try:
            data = json.loads(Path(src).read_text(encoding="utf-8"))
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, "That file is not valid JSON:\n%s" % exc)
            return
        if "installed" not in data:
            if "web" in data:
                QMessageBox.critical(self, APP_NAME, "This JSON is for a 'Web application' client.\nCA Drive needs a 'Desktop app' client. Create a new OAuth client of type Desktop app (Setup Guide, step 4).")
            else:
                QMessageBox.critical(self, APP_NAME, "This does not look like a Google OAuth client file.")
            return
        inst = data["installed"]
        if not inst.get("client_id") or not inst.get("client_secret"):
            QMessageBox.critical(self, APP_NAME, "The file is missing the client_id or client_secret.")
            return
        shutil.copyfile(src, str(CRED_FILE))
        protect_file(CRED_FILE)
        self.load_credential_fields()
        QMessageBox.information(self, APP_NAME, "Credentials imported.\nNext: Accounts tab -> Connect Google Account.")

    # ===================== GUIDE =====================
    def _build_guide(self):
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setHtml(GUIDE_HTML)
        return browser

    # ----- shutdown -----
    def closeEvent(self, event):
        if self.busy:
            QMessageBox.information(self, APP_NAME, "An operation is still running. Please wait for it to finish, then close the app.")
            event.ignore()
            return
        if self.thumb_loader is not None:
            self.thumb_loader.stop()
            self.thumb_loader.wait(3000)
        for t in list(self._bg) + list(self._old_thumbs):
            t.wait(3000)
        if self.preview_dir:
            shutil.rmtree(self.preview_dir, ignore_errors=True)
        event.accept()


# ----------------------------------------------------------------------------
# 10. START
# ----------------------------------------------------------------------------
def main():
    db_init()
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    win = MainWindow()
    win.show()
    app.exec()


if __name__ == "__main__":
    main()
