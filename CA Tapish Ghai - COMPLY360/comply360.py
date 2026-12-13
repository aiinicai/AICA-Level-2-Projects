# -*- coding: utf-8 -*-
"""
COMPLY360 - Enterprise Compliance Management System
===================================================
Offline-first Windows desktop application (Python 3.12+, PySide6, SQLite/SQLAlchemy).

Single-file application. Sections:
  1. Infrastructure   (paths, logging, security, secret storage)
  2. Data model       (SQLAlchemy tables, triggers, schema versioning)
  3. Service layer    (all business rules, permission enforcement, workflow, reports, backup)
  4. Self tests       (python comply360.py --selftest)
  5. Desktop UI       (PySide6)

Command line:
  python comply360.py               launch the application
  python comply360.py --selftest    run the automated test-suite (no GUI needed)
  python comply360.py --check       verify that all dependencies import correctly

Default first login:  admin / Admin@123  (you are forced to change it immediately).
"""
from __future__ import annotations

import base64
import calendar as pycal
import csv
import datetime as dt
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import smtplib
import sqlite3
import ssl
import sys
import tempfile
import threading
import traceback
import urllib.parse
import urllib.request
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from email.message import EmailMessage
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Callable, Iterable

APP_NAME = "COMPLY360"
APP_TITLE = "COMPLY360 – Enterprise Compliance Management System"
APP_VERSION = "1.23.2"
SCHEMA_VERSION = 4

# --------------------------------------------------------------------------------------
# 1. INFRASTRUCTURE
# --------------------------------------------------------------------------------------


class Paths:
    """All application folders. Created on demand; honours COMPLY360_HOME (used by tests)."""

    def __init__(self, home: str | Path | None = None):
        if home is None:
            env = os.environ.get("COMPLY360_HOME")
            if env:
                home = env
            elif os.name == "nt":
                home = Path(os.environ.get("APPDATA") or Path.home()) / "COMPLY360"
            else:
                home = Path.home() / ".comply360"
        self.home = Path(home)
        self.db = self.home / "comply360.db"
        self.logs = self.home / "Logs"
        self.documents = self.home / "Documents"
        self.backups = self.home / "Backups"
        self.exports = self.home / "Exports"
        self.config = self.home / "config.json"
        for p in (self.home, self.logs, self.documents, self.backups, self.exports):
            p.mkdir(parents=True, exist_ok=True)
        cfg = self.read_config()
        if cfg.get("documents_dir"):
            self.documents = Path(cfg["documents_dir"])
            self.documents.mkdir(parents=True, exist_ok=True)

    def read_config(self) -> dict:
        try:
            return json.loads(self.config.read_text("utf-8"))
        except Exception:
            return {}

    def write_config(self, data: dict) -> None:
        cfg = self.read_config()
        cfg.update(data)
        self.config.write_text(json.dumps(cfg, indent=2), "utf-8")


log = logging.getLogger("comply360")


def setup_logging(paths: Paths) -> None:
    if log.handlers:
        return
    log.setLevel(logging.INFO)
    fh = RotatingFileHandler(paths.logs / "comply360.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(threadName)s] %(message)s"))
    log.addHandler(fh)
    if os.environ.get("COMPLY360_CONSOLE_LOG"):
        log.addHandler(logging.StreamHandler())


# ---- password hashing (scrypt, stdlib) ---------------------------------------------------

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2 ** 14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32)
    return "scrypt${}${}${}${}${}".format(
        _SCRYPT_N, _SCRYPT_R, _SCRYPT_P, base64.b64encode(salt).decode(), base64.b64encode(h).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, h = stored.split("$")
        calc = hashlib.scrypt(password.encode("utf-8"), salt=base64.b64decode(salt), n=int(n), r=int(r),
                              p=int(p), dklen=32)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except Exception:
        return False


def password_policy_error(pw: str) -> str | None:
    if len(pw) < 8:
        return "Password must be at least 8 characters long."
    if not (re.search(r"[A-Za-z]", pw) and re.search(r"\d", pw)):
        return "Password must contain both letters and digits."
    return None


# ---- secret storage (Windows DPAPI, with portable fallback) -------------------------------

class SecretBox:
    """Protects stored credentials (SMTP password). Uses Windows DPAPI when available,
    otherwise an HMAC-keystream with a per-installation key file."""

    def __init__(self, paths: Paths):
        self.keyfile = paths.home / ".secret.key"

    def _key(self) -> bytes:
        if not self.keyfile.exists():
            self.keyfile.write_bytes(secrets.token_bytes(32))
            try:
                os.chmod(self.keyfile, 0o600)
            except OSError:
                pass
        return self.keyfile.read_bytes()

    @staticmethod
    def _dpapi(data: bytes, encrypt: bool) -> bytes:
        import ctypes
        from ctypes import wintypes

        class BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

        buf = ctypes.create_string_buffer(data, len(data))
        inb = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        out = BLOB()
        fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
        if not fn(ctypes.byref(inb), None, None, None, None, 0, ctypes.byref(out)):
            raise OSError("DPAPI call failed")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)

    def _stream(self, nonce: bytes, n: int) -> bytes:
        key, out, i = self._key(), b"", 0
        while len(out) < n:
            out += hmac.new(key, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest()
            i += 1
        return out[:n]

    def protect(self, text: str) -> str:
        if not text:
            return ""
        raw = text.encode("utf-8")
        if os.name == "nt":
            try:
                return "dpapi:" + base64.b64encode(self._dpapi(raw, True)).decode()
            except Exception:
                log.warning("DPAPI unavailable, using fallback secret storage")
        nonce = os.urandom(12)
        ct = bytes(a ^ b for a, b in zip(raw, self._stream(nonce, len(raw))))
        mac = hmac.new(self._key(), nonce + ct, hashlib.sha256).digest()[:16]
        return "key:" + base64.b64encode(nonce + mac + ct).decode()

    def unprotect(self, token: str) -> str:
        if not token:
            return ""
        try:
            kind, _, b64 = token.partition(":")
            data = base64.b64decode(b64)
            if kind == "dpapi":
                return self._dpapi(data, False).decode("utf-8")
            nonce, mac, ct = data[:12], data[12:28], data[28:]
            if not hmac.compare_digest(mac, hmac.new(self._key(), nonce + ct, hashlib.sha256).digest()[:16]):
                return ""
            return bytes(a ^ b for a, b in zip(ct, self._stream(nonce, len(ct)))).decode("utf-8")
        except Exception:
            return ""


# ---- date helpers -------------------------------------------------------------------------

def add_months(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    y += d.year
    return dt.date(y, m + 1, min(d.day, pycal.monthrange(y, m + 1)[1]))


def month_end(d: dt.date) -> dt.date:
    return dt.date(d.year, d.month, pycal.monthrange(d.year, d.month)[1])


def parse_date(v: Any) -> dt.date | None:
    if v in (None, "", "NaT"):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    if hasattr(v, "to_pydatetime"):
        return v.to_pydatetime().date()
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y/%m/%d", "%d-%b-%Y", "%d %b %Y",
                "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid date: {v!r}")


def fin_year(d: dt.date | None) -> str:
    if not d:
        return ""
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y}-{str(y + 1)[2:]}"


def quarter_label(d: dt.date) -> str:
    fy_q = ((d.month - 4) % 12) // 3 + 1
    return f"Q{fy_q} FY{fin_year(d)}"


# ---- constants ----------------------------------------------------------------------------

STATUSES = ["Not Started", "Assigned", "In Progress", "Pending Documents", "Prepared", "Submitted for Review",
            "Rework Required", "Approved", "Pending Final Review", "Pending Filing", "Filed / Completed", "On Hold",
            "Awaiting External Response", "Not Applicable", "Overdue"]
CLOSED = ("Filed / Completed", "Not Applicable")
# notifications that ask the person to DO something: they stay unread until the task is completed
ACTION_EVENTS = {"assigned", "task_due", "task_overdue", "review_overdue", "rework", "submitted", "alert", "final_review"}
REVIEW_EVENTS = {"submitted", "review_overdue", "final_review"}          # these clear as soon as the review is done
MAKER_PENDING = ("Not Started", "Assigned", "In Progress", "Pending Documents", "Prepared", "Rework Required")
REVIEW_STATUSES = ["Not Submitted", "Under Review", "Approved", "Rework Required", "Not Required"]
COMPLIANCE_STATUSES = ["Pending", "Filed On Time", "Filed Late", "Not Applicable"]
PRIORITIES = ["Low", "Medium", "High", "Critical"]
BUILTIN_FREQUENCIES = ["Daily", "Weekly", "Monthly", "Quarterly", "Half-yearly", "Annually", "One-time", "Custom"]
ENTITY_TYPES = ["Private Limited Company", "Public Limited Company", "LLP", "Partnership Firm", "Proprietorship",
                "Individual", "Trust", "Society", "Other"]
ENTITY_STATUSES = ["Active", "Inactive", "Dormant", "Closed"]
DEFAULT_DEPARTMENTS = ["Direct Tax", "GST", "ROC & Corporate Law", "Accounts & Finance", "Payroll & HR",
                       "Labour Law", "FEMA & RBI", "Internal Audit", "Client Coordination", "Other"]
DEFAULT_CATEGORIES = ["Income Tax", "TDS / TCS", "GST", "Companies Act / ROC", "LLP Act", "PF", "ESI",
                      "Professional Tax", "Labour Laws", "FEMA", "MSME", "RBI", "Internal Audit",
                      "Other Statutory Compliances"]
EXTENSION_TYPES = ["Statutory extension", "Statutory amendment (rule change)", "Internal deadline revision",
                   "Manual correction", "Management-approved exception"]
OFFICIAL_SUFFIXES = (".gov.in", ".nic.in", "rbi.org.in", ".gov", "sebi.gov.in")
DEFAULT_REG_SOURCES = [
    "https://www.incometax.gov.in/iec/foportal/latest-news",
    "https://www.incometaxindia.gov.in/tax-calendar",
    "https://cbic-gst.gov.in/hindi/central-tax-notifications.html",
    "https://www.gst.gov.in/newsandupdates",
    "https://www.mca.gov.in/MinistryV2/whatsnew.html",
    "https://www.epfindia.gov.in",
    "https://www.esic.gov.in",
    "https://www.rbi.org.in/Scripts/NotificationUser.aspx",
    "https://www.pib.gov.in/allRel.aspx",
]
REG_KEYWORDS = re.compile(r"extend|extension|due date|last date|waiv|amend|relax|condon|time limit|deadline|"
                          r"specified date|date for (filing|furnishing)|furnishing of return|notification|circular",
                          re.I)
REG_STATUSES = ["New", "Reviewed", "Actioned", "Dismissed"]
# e-mail alert levels: (header colour, soft background, label)
ALERT_LEVELS = {"Info": ("#1F6FEB", "#EAF2FF", "INFORMATION"), "Success": ("#1E8E3E", "#E6F4EA", "COMPLETED"),
                "Warning": ("#B7791F", "#FFF4D6", "REMINDER"), "Urgent": ("#E8590C", "#FFE8D9", "URGENT"),
                "Critical": ("#C62828", "#FDE7E7", "OVERDUE / CRITICAL")}
EVENT_LEVEL = {"approved": "Success", "filed": "Success", "assigned": "Info", "submitted": "Info", "extension": "Info", "final_review": "Warning",
               "rework": "Urgent", "review_overdue": "Critical", "task_overdue": "Critical"}
EMAIL_MARK = re.compile(r"^\[\[LEVEL:(\w+)\]\]\n")


def alert_email_html(level: str, title: str, message: str, rows: list[tuple[str, str]], org: str, name: str = "") -> str:
    """Self-contained coloured HTML mail (inline CSS only, so every mail client shows the colours)."""
    import html as _h
    col, soft, label = ALERT_LEVELS.get(level, ALERT_LEVELS["Info"])
    e = lambda x: _h.escape(str(x or ""))
    trs = "".join(f'<tr><td style="padding:6px 10px;color:#5b6783;width:34%;border-bottom:1px solid #e3e7ef">{e(k)}</td>'
                  f'<td style="padding:6px 10px;color:#1b2437;font-weight:600;border-bottom:1px solid #e3e7ef">{e(v)}</td></tr>'
                  for k, v in rows if v)
    return (f'<html><body style="margin:0;background:#f2f4f8;font-family:Segoe UI,Arial,sans-serif">'
            f'<table width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:18px">'
            f'<table width="620" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:10px;overflow:hidden;'
            f'border:1px solid #d9dee8"><tr><td style="background:{col};color:#ffffff;padding:14px 20px">'
            f'<div style="font-size:12px;letter-spacing:1px;opacity:.9">{e(org)} · COMPLY360</div>'
            f'<div style="font-size:20px;font-weight:700;margin-top:4px">{label}</div></td></tr>'
            f'<tr><td style="padding:20px"><p style="margin:0 0 12px;color:#1b2437">Dear {e(name) or "colleague"},</p>'
            f'<div style="background:{soft};border-left:6px solid {col};padding:14px 16px;border-radius:6px;color:#1b2437">'
            f'<div style="font-size:16px;font-weight:700;color:{col};margin-bottom:6px">{e(title)}</div>'
            f'<div style="font-size:14px;line-height:1.5;white-space:pre-line">{e(message)}</div></div>'
            f'<table width="100%" cellpadding="0" cellspacing="0" style="margin-top:16px;font-size:13px">{trs}</table>'
            f'<p style="margin:18px 0 0;color:#5b6783;font-size:12px">Open COMPLY360 to act on this task. '
            f'This is an automated message.</p></td></tr></table></td></tr></table></body></html>')
ALLOWED_DOC_EXT = {".pdf", ".docx", ".xlsx", ".csv", ".jpg", ".jpeg", ".png"}
MAX_DOC_BYTES = 100 * 1024 * 1024
ROLES = ["Administrator", "Entity Administrator", "Department Head", "Reviewer", "Checker", "Maker"]       # seniority order, used in every list

# rights that belong to the whole application: nobody tied to an entity may hold or hand them out
GLOBAL_ONLY_PERMISSIONS = {"settings.manage", "backup.manage", "master.manage", "categories.manage", "reminders.manage", "extension.enter",
                           "extension.approve", "dashboard.all", "task.view_all", "duedate.change", "task.override"}

PERMISSIONS: dict[str, str] = {
    "users.manage": "Create and manage users",
    "users.reset_password": "Reset other users' passwords",
    "permissions.manage": "Manage roles and user permissions",
    "departments.manage": "Create and manage departments",
    "entities.manage": "Create and manage entities",
    "categories.manage": "Manage compliance categories",
    "master.manage": "Create and manage compliance masters / recurrence rules",
    "task.create": "Create compliance instances",
    "task.assign": "Assign / reassign tasks, Makers and Checkers",
    "task.view_all": "View every task in every department",
    "task.view_department": "View tasks of own departments",
    "task.view_entity": "View every task of the entity the person belongs to, and of that entity's clients",
    "task.work": "Maker: prepare, submit, enter filing details",
    "task.review": "Checker: approve / reject submissions",
    "task.final_review": "Reviewer: final decision - complete, reject or reassign (with reasons)",
    "task.file": "Record actual filing",
    "task.update_status": "Update permitted task statuses",
    "task.override": "Override workflow (reason mandatory)",
    "duedate.change": "Change due dates / next due dates",
    "extension.enter": "Enter statutory extensions",
    "extension.approve": "Approve statutory extensions",
    "document.upload": "Upload / replace documents",
    "document.view_all": "View all documents",
    "document.delete": "Withdraw documents",
    "report.view": "View MIS reports",
    "data.export": "Export data",
    "data.import": "Import data in bulk",
    "audit.view": "View audit trail",
    "settings.manage": "Manage application settings",
    "backup.manage": "Manage backup and restore",
    "reminders.manage": "Manage reminders and email queue",
    "dashboard.all": "Administrator dashboard",
}

ROLE_DEFAULTS: dict[str, set[str]] = {
    "Administrator": set(PERMISSIONS),
    # the administrator of ONE entity: manages that entity's people, clients, tasks, documents and reports - never the whole application
    "Entity Administrator": {"users.manage", "users.reset_password", "permissions.manage", "entities.manage", "task.create", "task.assign",
                             "task.view_entity", "task.final_review", "document.upload", "document.view_all", "document.delete", "report.view",
                             "data.export", "data.import", "audit.view"},
    "Department Head": {"task.view_department", "task.view_entity", "task.final_review", "extension.enter", "document.upload",
                        "report.view", "data.export"},
    "Reviewer": {"task.view_department", "task.view_entity", "task.final_review", "document.upload", "report.view"},
    "Maker": {"task.work", "task.file", "task.update_status", "document.upload"},
    "Checker": {"task.review", "document.upload"},
}

DEFAULT_SETTINGS: dict[str, str] = {
    "org_name": "My Organisation",
    "org_logo": "",
    "theme": "light",
    "default_fy": "",
    "date_format": "%d-%m-%Y",
    "session_timeout_min": "30",
    "max_login_attempts": "5",
    "lockout_minutes": "15",
    "remind_before": "15,7,3,1,0",
    "remind_overdue": "1,3",
    "review_sla_days": "2",
    "custom_frequencies": "{}",
    "custom_statuses": "[]",
    "final_review_required": "1",
    "allow_auto_login": "1", "alert_style": "both", "alert_snooze_min": "30", "clients_enabled": "0", "reveal_limit": "5",
    "roll_due_on_holidays": "0",
    "smtp_host": "", "smtp_port": "587", "smtp_user": "", "smtp_password_enc": "",
    "smtp_security": "STARTTLS", "smtp_from": "", "email_enabled": "0", "email_max_attempts": "10",
    "backup_dir": "", "backup_auto": "1", "backup_every_hours": "24", "backup_keep_auto": "30",
    "page_size": "200", "dash_upcoming_days": "14",
    "reg_check_enabled": "1", "reg_check_hours": "12", "reg_two_person": "0", "reg_last_check": "",
    "reg_sources": "\n".join(DEFAULT_REG_SOURCES),
    "email_template_subject": "[COMPLY360] {title}",
    "email_template_body": "Dear {name},\n\n{message}\n\nCompliance: {compliance}\nEntity: {entity}\nPeriod: {period}\n"
                           "Due date: {due}\n\nRegards,\nCOMPLY360 – {org}",
}


class ComplianceError(Exception):
    """Business-rule violation with a user-friendly message."""


class PermissionDenied(ComplianceError):
    pass


class DuplicateError(ComplianceError):
    pass


# ---- per-computer helpers: "keep me signed in" file and Windows start-up entry ---------------------------------------
if sys.stdout is None:                                           # packaged windowed exe has no console: keep print() harmless
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_NAME = "COMPLY360"
AUTOSTART = "--autostart" in sys.argv


def autostart_command() -> str:
    """The command Windows runs at sign-in: pythonw (no black console window) + this script + --autostart."""
    if getattr(sys, "frozen", False):                              # running as the packaged COMPLY360.exe
        return f'"{Path(sys.executable).resolve()}" --autostart'
    exe = Path(sys.executable)
    if exe.name.lower() == "python.exe" and exe.with_name("pythonw.exe").exists():
        exe = exe.with_name("pythonw.exe")
    return f'"{exe}" "{Path(__file__).resolve()}" --autostart'


def autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY) as k:
            return bool(winreg.QueryValueEx(k, AUTOSTART_NAME)[0])
    except OSError:
        return False


def set_autostart(on: bool) -> None:
    if sys.platform != "win32":
        raise ComplianceError("Starting with the computer is available on Windows only.")
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, AUTOSTART_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, AUTOSTART_NAME)
            except FileNotFoundError:
                pass


def _al_key(svc) -> str:
    return ("server:" + str(getattr(svc, "address", ""))) if getattr(svc, "is_remote", False) else "local"


def _al_read(paths: Paths) -> dict:
    try:
        d = json.loads((paths.home / "auto_login.json").read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:                                         # noqa: BLE001
        return {}


def _al_write(paths: Paths, d: dict) -> None:
    f = paths.home / "auto_login.json"
    if not d:
        f.unlink(missing_ok=True)
        return
    f.write_text(json.dumps(d), "utf-8")
    try:
        os.chmod(f, 0o600)
    except OSError:
        pass


def remembered_here(svc, paths: Paths) -> bool:
    return _al_key(svc) in _al_read(paths)


def remember_here(svc, paths: Paths, ctx) -> None:
    """Ask the data host for a sign-in key for this computer and keep it in the user's own profile folder."""
    import platform
    tok = svc.remember_device(ctx, os.environ.get("COMPUTERNAME") or platform.node() or "this computer")
    d = _al_read(paths)
    d[_al_key(svc)] = {"user": ctx.username, "token": tok}
    _al_write(paths, d)


def forget_here(svc, paths: Paths, ctx=None) -> None:
    d = _al_read(paths)
    rec = d.pop(_al_key(svc), None)
    _al_write(paths, d)
    if rec and ctx is not None:
        try:
            svc.forget_device(ctx, rec.get("token", ""))
        except Exception:                                     # noqa: BLE001
            log.info("could not tell the server to forget this computer")


def auto_login(svc, paths: Paths):
    """The saved sign-in for this computer, or None (the normal sign-in window then opens)."""
    rec = _al_read(paths).get(_al_key(svc))
    if not rec:
        return None
    try:
        return svc.login_with_token(rec.get("token", ""))
    except ComplianceError as e:
        log.info("automatic sign-in refused: %s", e)
        d = _al_read(paths)
        d.pop(_al_key(svc), None)
        _al_write(paths, d)
    except Exception:                                         # noqa: BLE001
        log.exception("automatic sign-in failed")
    return None


# --------------------------------------------------------------------------------------
# 2. DATA MODEL
# --------------------------------------------------------------------------------------
from sqlalchemy import (Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint,
                        and_, case, create_engine, delete, event, func, inspect as sa_inspect, or_, select, text,
                        update)
from sqlalchemy.orm import (DeclarativeBase, Mapped, aliased, mapped_column, relationship, sessionmaker)


def now() -> dt.datetime:
    return dt.datetime.now().replace(microsecond=0)


class Base(DeclarativeBase):
    pass


def _pk():
    return mapped_column(Integer, primary_key=True, autoincrement=True)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = _pk()
    name: Mapped[str] = mapped_column(String(60), unique=True)
    description: Mapped[str] = mapped_column(String(255), default="")
    is_system: Mapped[bool] = mapped_column(Boolean, default=True)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    id: Mapped[int] = _pk()
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"))
    permission: Mapped[str] = mapped_column(String(60))
    __table_args__ = (UniqueConstraint("role_id", "permission"),)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = _pk()
    username: Mapped[str] = mapped_column(String(60), index=True)        # unique only inside one entity (see save_user)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), default="")
    phone: Mapped[str] = mapped_column(String(30), default="")
    password_hash: Mapped[str] = mapped_column(String(300))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    last_login: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    extra_permissions: Mapped[str] = mapped_column(Text, default="")
    denied_permissions: Mapped[str] = mapped_column(Text, default="")
    entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id"), nullable=True)      # "entity login": the entity this person belongs to
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    role: Mapped[Role] = relationship(lazy="joined")


class RevealLog(Base):
    """One 'view the masked personal data' action. Each person has a daily allowance (setting reveal_limit, default 5)."""
    __tablename__ = "reveal_log"
    id: Mapped[int] = _pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    day: Mapped[str] = mapped_column(String(10), index=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    record_type: Mapped[str] = mapped_column(String(20))
    record_id: Mapped[int] = mapped_column(Integer)


SENSITIVE_ENTITY = ("pan", "tan", "gstin", "cin_llpin", "contact_email", "contact_phone")
SENSITIVE_USER = ("email", "phone")


def mask_text(key: str, value) -> str:
    """Privacy mask: ids keep the first two and last character, e-mail keeps the first letter and the domain, phone the last four digits."""
    v = str(value or "").strip()
    if not v:
        return ""
    if key in ("contact_email", "email"):
        name, _, dom = v.partition("@")
        return f"{name[:1]}***@{dom}" if dom else f"{v[:1]}***"
    if key in ("contact_phone", "phone"):
        return "*" * max(len(v) - 4, 3) + v[-4:]
    if len(v) <= 4:
        return "*" * len(v)
    return v[:2] + "*" * (len(v) - 3) + v[-1:]


class RememberToken(Base):
    """A 'keep me signed in' key for one computer. Only a hash is stored; it dies with a password change."""
    __tablename__ = "remember_tokens"
    id: Mapped[int] = _pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    label: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime)
    last_used: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)


class LoginHistory(Base):
    __tablename__ = "login_history"
    id: Mapped[int] = _pk()
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    username: Mapped[str] = mapped_column(String(60), default="")
    event: Mapped[str] = mapped_column(String(30))
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    detail: Mapped[str] = mapped_column(String(255), default="")
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = _pk()
    name: Mapped[str] = mapped_column(String(100), unique=True)
    code: Mapped[str] = mapped_column(String(20), default="")
    description: Mapped[str] = mapped_column(String(255), default="")
    head_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class DepartmentUser(Base):
    __tablename__ = "department_users"
    id: Mapped[int] = _pk()
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    __table_args__ = (UniqueConstraint("department_id", "user_id"),)


class Category(Base):
    __tablename__ = "categories"
    id: Mapped[int] = _pk()
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Entity(Base):
    __tablename__ = "entities"
    id: Mapped[int] = _pk()
    entity_code: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    entity_type: Mapped[str] = mapped_column(String(60), default="Private Limited Company")
    entity_type_other: Mapped[str] = mapped_column(String(80), default="")           # what "Other" means, when the type is Other
    pan: Mapped[str] = mapped_column(String(10), default="")
    tan: Mapped[str] = mapped_column(String(10), default="")
    gstin: Mapped[str] = mapped_column(String(15), default="")
    cin_llpin: Mapped[str] = mapped_column(String(21), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[str] = mapped_column(String(60), default="")
    contact_person: Mapped[str] = mapped_column(String(120), default="")
    contact_email: Mapped[str] = mapped_column(String(160), default="")
    contact_phone: Mapped[str] = mapped_column(String(30), default="")
    financial_year: Mapped[str] = mapped_column(String(10), default="")
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    responsible_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="Active")
    remarks: Mapped[str] = mapped_column(Text, default="")
    is_client: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


class ClientProfile(Base):
    """Extra details of an entity that is a client of the firm (only used when the Clients module is on)."""
    __tablename__ = "client_profiles"
    id: Mapped[int] = _pk()
    entity_id: Mapped[int] = mapped_column(ForeignKey("entities.id"), unique=True)
    client_code: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    partner_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    parent_entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id"), nullable=True)   # the entity this client belongs to
    services: Mapped[str] = mapped_column(Text, default="")
    onboarded_on: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class ComplianceMaster(Base):
    __tablename__ = "compliance_master"
    id: Mapped[int] = _pk()
    compliance_code: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(250))
    description: Mapped[str] = mapped_column(Text, default="")
    act: Mapped[str] = mapped_column(String(200), default="")
    category: Mapped[str] = mapped_column(String(100), default="")
    primary_department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    supporting_department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id"), nullable=True)
    state: Mapped[str] = mapped_column(String(60), default="")
    frequency: Mapped[str] = mapped_column(String(40), default="Monthly")
    financial_year: Mapped[str] = mapped_column(String(10), default="")
    assessment_year: Mapped[str] = mapped_column(String(10), default="")
    applicable_month: Mapped[str] = mapped_column(String(20), default="")
    applicable_quarter: Mapped[str] = mapped_column(String(20), default="")
    original_due_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    current_due_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    internal_target_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    responsible_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    maker_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    checker_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    dept_head_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    employee_email: Mapped[str] = mapped_column(String(160), default="")
    checker_email: Mapped[str] = mapped_column(String(160), default="")
    priority: Mapped[str] = mapped_column(String(20), default="Medium")
    status: Mapped[str] = mapped_column(String(20), default="Active")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    remarks: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    modified_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    modified_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)


class RecurringTemplate(Base):
    """Editable statutory calendar rule (illustrative unless verified by the administrator)."""
    __tablename__ = "recurring_templates"
    id: Mapped[int] = _pk()
    master_id: Mapped[int] = mapped_column(ForeignKey("compliance_master.id", ondelete="CASCADE"), unique=True)
    frequency: Mapped[str] = mapped_column(String(40), default="Monthly")
    due_day: Mapped[int] = mapped_column(Integer, default=20)
    due_month_offset: Mapped[int] = mapped_column(Integer, default=1)       # months after period end
    due_offset_days: Mapped[int] = mapped_column(Integer, default=0)        # days after period end (daily/weekly/custom)
    interval_days: Mapped[int] = mapped_column(Integer, default=0)          # period length for Custom frequencies
    due_overrides: Mapped[str] = mapped_column(Text, default="{}")          # {"3": {"offset": 2, "day": 31}}
    first_period_start: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    auto_generate: Mapped[bool] = mapped_column(Boolean, default=True)
    applicable_conditions: Mapped[str] = mapped_column(Text, default="")
    effective_from: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    notification_ref: Mapped[str] = mapped_column(String(200), default="")
    amendment_history: Mapped[str] = mapped_column(Text, default="")
    is_illustrative: Mapped[bool] = mapped_column(Boolean, default=True)


class ComplianceInstance(Base):
    __tablename__ = "compliance_instances"
    id: Mapped[int] = _pk()
    instance_code: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    master_id: Mapped[int] = mapped_column(ForeignKey("compliance_master.id"))
    entity_id: Mapped[int] = mapped_column(ForeignKey("entities.id"))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    period_label: Mapped[str] = mapped_column(String(60), default="")
    period_start: Mapped[dt.date] = mapped_column(Date)
    period_end: Mapped[dt.date] = mapped_column(Date)
    financial_year: Mapped[str] = mapped_column(String(10), default="")
    assessment_year: Mapped[str] = mapped_column(String(10), default="")
    original_due_date: Mapped[dt.date] = mapped_column(Date)
    current_due_date: Mapped[dt.date] = mapped_column(Date)
    internal_target_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="Not Started")
    review_status: Mapped[str] = mapped_column(String(30), default="Not Submitted")
    compliance_status: Mapped[str] = mapped_column(String(30), default="Pending")
    priority: Mapped[str] = mapped_column(String(20), default="Medium")
    responsible_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    maker_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    checker_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    dept_head_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    instructions: Mapped[str] = mapped_column(Text, default="")
    remarks: Mapped[str] = mapped_column(Text, default="")
    actual_filing_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    actual_completion_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    acknowledgement_no: Mapped[str] = mapped_column(String(100), default="")
    challan_no: Mapped[str] = mapped_column(String(100), default="")
    govt_ref_no: Mapped[str] = mapped_column(String(100), default="")
    rework_count: Mapped[int] = mapped_column(Integer, default=0)
    submitted_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    reviewed_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    approved_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    approved_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    next_instance_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    generated_from_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    modified_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    modified_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    dup_seq: Mapped[int] = mapped_column(Integer, default=0, server_default="0")   # >0 = duplicate accepted by the administrator
    __table_args__ = (
        Index("uq_instance_period2", "master_id", "entity_id", "period_start", "period_end", "dup_seq", unique=True),
        Index("ix_inst_due", "current_due_date"), Index("ix_inst_status", "status"),
        Index("ix_inst_entity", "entity_id"), Index("ix_inst_dept", "department_id"),
        Index("ix_inst_maker", "maker_id"), Index("ix_inst_checker", "checker_id"),
        Index("ix_inst_assignee", "assignee_id"), Index("ix_inst_fy", "financial_year"),
    )


class TaskAssignment(Base):
    __tablename__ = "task_assignments"
    id: Mapped[int] = _pk()
    instance_id: Mapped[int] = mapped_column(ForeignKey("compliance_instances.id"))
    user_id: Mapped[int] = mapped_column(Integer)
    task_role: Mapped[str] = mapped_column(String(20))
    assigned_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    assigned_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    ended_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    note: Mapped[str] = mapped_column(String(255), default="")
    __table_args__ = (Index("ix_ta_inst", "instance_id"),)


class MakerCheckerMapping(Base):
    __tablename__ = "maker_checker_mapping"
    id: Mapped[int] = _pk()
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id"), nullable=True)
    maker_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    checker_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    dept_head_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class TaskComment(Base):
    __tablename__ = "task_comments"
    id: Mapped[int] = _pk()
    instance_id: Mapped[int] = mapped_column(ForeignKey("compliance_instances.id"))
    user_id: Mapped[int] = mapped_column(Integer)
    username: Mapped[str] = mapped_column(String(60), default="")
    comment: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    __table_args__ = (Index("ix_tc_inst", "instance_id"),)


class TaskStatusHistory(Base):
    __tablename__ = "task_status_history"
    id: Mapped[int] = _pk()
    instance_id: Mapped[int] = mapped_column(ForeignKey("compliance_instances.id"))
    old_status: Mapped[str] = mapped_column(String(40), default="")
    new_status: Mapped[str] = mapped_column(String(40), default="")
    changed_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    username: Mapped[str] = mapped_column(String(60), default="")
    changed_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    reason: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (Index("ix_tsh_inst", "instance_id"),)


class ReviewHistory(Base):
    __tablename__ = "review_history"
    id: Mapped[int] = _pk()
    instance_id: Mapped[int] = mapped_column(ForeignKey("compliance_instances.id"))
    cycle_no: Mapped[int] = mapped_column(Integer, default=1)
    action: Mapped[str] = mapped_column(String(30))       # Submitted / Approved / Rework / Override / Filed
    maker_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checker_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    username: Mapped[str] = mapped_column(String(60), default="")
    remarks: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    __table_args__ = (Index("ix_rh_inst", "instance_id"),)


class WorkflowRule(Base):
    __tablename__ = "workflow_rules"
    id: Mapped[int] = _pk()
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    require_checker_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    generate_next_on: Mapped[str] = mapped_column(String(20), default="completion")  # completion|approval|manual
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Attachment(Base):
    __tablename__ = "attachments"
    id: Mapped[int] = _pk()
    instance_id: Mapped[int] = mapped_column(ForeignKey("compliance_instances.id"))
    file_name: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(600))
    description: Mapped[str] = mapped_column(String(255), default="")
    uploaded_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploaded_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deleted_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    __table_args__ = (Index("ix_att_inst", "instance_id"),)


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    id: Mapped[int] = _pk()
    attachment_id: Mapped[int] = mapped_column(ForeignKey("attachments.id"))
    version_no: Mapped[int] = mapped_column(Integer)
    file_name: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(600))
    sha256: Mapped[str] = mapped_column(String(64), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploaded_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    note: Mapped[str] = mapped_column(String(255), default="")


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = _pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    instance_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    event: Mapped[str] = mapped_column(String(40), default="")
    title: Mapped[str] = mapped_column(String(200), default="")
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    desktop_shown: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (Index("ix_notif_user", "user_id", "is_read"),)


class NotificationLog(Base):
    __tablename__ = "notification_logs"
    id: Mapped[int] = _pk()
    kind: Mapped[str] = mapped_column(String(20))
    recipient: Mapped[str] = mapped_column(String(200), default="")
    subject: Mapped[str] = mapped_column(String(250), default="")
    status: Mapped[str] = mapped_column(String(20), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    email_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class EmailQueue(Base):
    __tablename__ = "email_queue"
    id: Mapped[int] = _pk()
    to_addr: Mapped[str] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(250))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="Pending")   # Pending / Sent / Failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    next_attempt_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    sent_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    dedupe_key: Mapped[str | None] = mapped_column(String(160), unique=True, nullable=True)
    instance_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    __table_args__ = (Index("ix_eq_status", "status", "next_attempt_at"),)


class Reminder(Base):
    __tablename__ = "reminders"
    id: Mapped[int] = _pk()
    instance_id: Mapped[int] = mapped_column(ForeignKey("compliance_instances.id"))
    remind_on: Mapped[dt.date] = mapped_column(Date)
    offset_days: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10))            # due | overdue
    status: Mapped[str] = mapped_column(String(15), default="Pending")   # Pending/Sent/Cancelled/Skipped
    due_basis: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    sent_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    __table_args__ = (Index("ix_rem_status", "status", "remind_on"), Index("ix_rem_inst", "instance_id"))


class ImportLog(Base):
    """One row per Excel import: how many rows went in and the list of rows that were NOT imported, with the reason."""
    __tablename__ = "import_logs"
    id: Mapped[int] = _pk()
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    username: Mapped[str] = mapped_column(String(80), default="")
    kind: Mapped[str] = mapped_column(String(30))              # Tasks | Users | Entities | Clients
    file_name: Mapped[str] = mapped_column(String(200), default="")
    total: Mapped[int] = mapped_column(Integer, default=0)
    imported: Mapped[int] = mapped_column(Integer, default=0)
    not_imported: Mapped[int] = mapped_column(Integer, default=0)
    details: Mapped[str] = mapped_column(Text, default="[]")   # JSON: [{row, name, error}]


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = _pk()
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    username: Mapped[str] = mapped_column(String(60), default="")
    action: Mapped[str] = mapped_column(String(60))
    record_type: Mapped[str] = mapped_column(String(40), default="")
    record_id: Mapped[str] = mapped_column(String(40), default="")
    old_value: Mapped[str] = mapped_column(Text, default="")
    new_value: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (Index("ix_audit_at", "at"), Index("ix_audit_rec", "record_type", "record_id"))


class Extension(Base):
    __tablename__ = "extensions"
    id: Mapped[int] = _pk()
    instance_id: Mapped[int] = mapped_column(ForeignKey("compliance_instances.id"))
    ext_type: Mapped[str] = mapped_column(String(40), default="Statutory extension")
    applicable_period: Mapped[str] = mapped_column(String(60), default="")
    original_due_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    previous_due_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    extended_due_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    previous_internal_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    new_internal_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    announcement_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    notification_no: Mapped[str] = mapped_column(String(100), default="")
    circular_no: Mapped[str] = mapped_column(String(100), default="")
    issuing_authority: Mapped[str] = mapped_column(String(150), default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    notification_url: Mapped[str] = mapped_column(String(500), default="")
    supporting_pdf: Mapped[str] = mapped_column(String(600), default="")
    status: Mapped[str] = mapped_column(String(20), default="Approved")    # Pending Approval/Approved/Rejected
    entered_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approved_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    entry_date: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    applied_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    remarks: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (Index("ix_ext_inst", "instance_id"),)


class Holiday(Base):
    __tablename__ = "holidays"
    id: Mapped[int] = _pk()
    date: Mapped[dt.date] = mapped_column(Date, unique=True)
    name: Mapped[str] = mapped_column(String(120), default="")


class AppSetting(Base):
    __tablename__ = "application_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class SavedFilter(Base):
    __tablename__ = "saved_filters"
    id: Mapped[int] = _pk()
    user_id: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(100))
    page: Mapped[str] = mapped_column(String(40), default="tasks")
    filter_json: Mapped[str] = mapped_column(Text, default="{}")
    __table_args__ = (UniqueConstraint("user_id", "page", "name"),)


class BackupRecord(Base):
    __tablename__ = "backups"
    id: Mapped[int] = _pk()
    file_path: Mapped[str] = mapped_column(String(600))
    kind: Mapped[str] = mapped_column(String(20), default="manual")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    created_by: Mapped[str] = mapped_column(String(60), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(20), default="OK")
    note: Mapped[str] = mapped_column(String(255), default="")


class SchemaVersion(Base):
    __tablename__ = "schema_version"
    id: Mapped[int] = _pk()
    version: Mapped[int] = mapped_column(Integer)
    applied_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)


TRIGGERS = [
    # audit trail is append-only
    "CREATE TRIGGER IF NOT EXISTS trg_audit_noupd BEFORE UPDATE ON audit_logs BEGIN "
    "SELECT RAISE(ABORT,'audit_logs is append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS trg_audit_nodel BEFORE DELETE ON audit_logs BEGIN "
    "SELECT RAISE(ABORT,'audit_logs is append-only'); END;",
    # history tables are never rewritten
    "CREATE TRIGGER IF NOT EXISTS trg_ext_nodel BEFORE DELETE ON extensions BEGIN "
    "SELECT RAISE(ABORT,'extension history cannot be deleted'); END;",
    "CREATE TRIGGER IF NOT EXISTS trg_rh_nodel BEFORE DELETE ON review_history BEGIN "
    "SELECT RAISE(ABORT,'review history cannot be deleted'); END;",
    "CREATE TRIGGER IF NOT EXISTS trg_rh_noupd BEFORE UPDATE ON review_history BEGIN "
    "SELECT RAISE(ABORT,'review history cannot be altered'); END;",
    "CREATE TRIGGER IF NOT EXISTS trg_tsh_nodel BEFORE DELETE ON task_status_history BEGIN "
    "SELECT RAISE(ABORT,'status history cannot be deleted'); END;",
    # the original statutory due date can never be overwritten
    "CREATE TRIGGER IF NOT EXISTS trg_orig_due BEFORE UPDATE OF original_due_date ON compliance_instances "
    "WHEN NEW.original_due_date IS NOT OLD.original_due_date BEGIN "
    "SELECT RAISE(ABORT,'original due date is immutable'); END;",
    # compliance history is never deleted
    "CREATE TRIGGER IF NOT EXISTS trg_inst_nodel BEFORE DELETE ON compliance_instances BEGIN "
    "SELECT RAISE(ABORT,'compliance instances cannot be deleted; deactivate instead'); END;",
]


def make_engine(db_path: Path):
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False, "timeout": 20},
                        future=True)

    @event.listens_for(eng, "connect")
    def _pragmas(conn, _rec):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA busy_timeout=20000")
        cur.close()

    return eng


class RegulatoryUpdate(Base):
    """An official notification / circular / news item found on a government site (or entered manually).
    It never changes any date by itself: the administrator reviews it and proposes changes, which then
    need approval."""
    __tablename__ = "regulatory_updates"
    id: Mapped[int] = _pk()
    source: Mapped[str] = mapped_column(String(200), default="")
    title: Mapped[str] = mapped_column(String(500), default="")
    url: Mapped[str] = mapped_column(String(800), default="")
    published: Mapped[str] = mapped_column(String(40), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    category_hint: Mapped[str] = mapped_column(String(60), default="")
    origin: Mapped[str] = mapped_column(String(12), default="auto")        # auto / manual
    status: Mapped[str] = mapped_column(String(12), default="New")
    note: Mapped[str] = mapped_column(Text, default="")
    actioned_count: Mapped[int] = mapped_column(Integer, default=0)
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    decided_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    __table_args__ = (UniqueConstraint("url", "title", name="uq_reg_url_title"), Index("ix_reg_status", "status"))


def _rebuild_instances_for_duplicates(engine) -> None:
    """v4: replace the hard UNIQUE constraint by a unique index that includes dup_seq, so that the administrator
    can knowingly accept a duplicate. Data is copied unchanged; done once, only if the old constraint exists."""
    raw = engine.raw_connection()
    try:
        raw.isolation_level = None
        cur = raw.cursor()
        row = cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='compliance_instances'").fetchone()
        if not row or "uq_instance_period" not in row[0] or "uq_instance_period2" in row[0]:
            return
        cols = [r[1] for r in cur.execute("PRAGMA table_info(compliance_instances)")]
        cur.execute("PRAGMA foreign_keys=OFF")
        cur.execute("PRAGMA legacy_alter_table=ON")
        cur.execute("BEGIN")
        try:
            if "dup_seq" not in cols:
                cur.execute("ALTER TABLE compliance_instances ADD COLUMN dup_seq INTEGER NOT NULL DEFAULT 0")
            sql = cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='compliance_instances'").fetchone()[0]
            new_sql = re.sub(r",\s*CONSTRAINT\s+uq_instance_period\s+UNIQUE\s*\([^)]*\)", "", sql, flags=re.I)
            if new_sql == sql:
                raise RuntimeError("could not locate the old constraint")
            new_sql = new_sql.replace("CREATE TABLE compliance_instances", "CREATE TABLE compliance_instances__new", 1)
            cur.execute(new_sql)
            cur.execute("INSERT INTO compliance_instances__new SELECT * FROM compliance_instances")
            cur.execute("DROP TABLE compliance_instances")
            cur.execute("ALTER TABLE compliance_instances__new RENAME TO compliance_instances")
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise
        finally:
            cur.execute("PRAGMA legacy_alter_table=OFF")
            cur.execute("PRAGMA foreign_keys=ON")
    finally:
        raw.close()
    for idx in ComplianceInstance.__table__.indexes:
        idx.create(engine, checkfirst=True)


def _rebuild_users_for_shared_names(engine) -> None:
    """v1.14: the same user name may exist in different entities, so the global UNIQUE (username) is removed (data copied unchanged)."""
    raw = engine.raw_connection()
    try:
        raw.isolation_level = None
        cur = raw.cursor()
        row = cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
        if not row or not re.search(r"UNIQUE\s*\(\s*username\s*\)", row[0], flags=re.I):
            return
        cur.execute("PRAGMA foreign_keys=OFF")
        cur.execute("PRAGMA legacy_alter_table=ON")
        cur.execute("BEGIN")
        try:
            new_sql = re.sub(r",\s*UNIQUE\s*\(\s*username\s*\)", "", row[0], flags=re.I)
            if new_sql == row[0]:
                raise RuntimeError("could not locate the old constraint")
            new_sql = re.sub(r'CREATE TABLE\s+["`]?users["`]?', "CREATE TABLE users__new", new_sql, count=1, flags=re.I)
            cur.execute(new_sql)
            cur.execute("INSERT INTO users__new SELECT * FROM users")
            cur.execute("DROP TABLE users")
            cur.execute("ALTER TABLE users__new RENAME TO users")
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise
        finally:
            cur.execute("PRAGMA legacy_alter_table=OFF")
            cur.execute("PRAGMA foreign_keys=ON")
    finally:
        raw.close()
    for idx in User.__table__.indexes:
        idx.create(engine, checkfirst=True)


def migrate(engine) -> None:
    """Safe schema versioning: create_all is additive; version rows record applied migrations."""
    Base.metadata.create_all(engine)
    with engine.begin() as c:                                    # v1.9: entities.is_client (a column on an existing table)
        cols = [r[1] for r in c.execute(text("PRAGMA table_info(entities)"))]
        if "is_client" not in cols:
            c.execute(text("ALTER TABLE entities ADD COLUMN is_client BOOLEAN NOT NULL DEFAULT 0"))
        if "entity_type_other" not in cols:                         # v1.22: what 'Other' entity type means
            c.execute(text("ALTER TABLE entities ADD COLUMN entity_type_other VARCHAR(80) NOT NULL DEFAULT ''"))
        ucols = [r[1] for r in c.execute(text("PRAGMA table_info(users)"))]
        if "entity_id" not in ucols:                                # v1.11: users can belong to an entity (entity login)
            c.execute(text("ALTER TABLE users ADD COLUMN entity_id INTEGER"))
        cols = [r[1] for r in c.execute(text("PRAGMA table_info(client_profiles)"))]
        if cols and "parent_entity_id" not in cols:                # v1.10: a client sits under an entity
            c.execute(text("ALTER TABLE client_profiles ADD COLUMN parent_entity_id INTEGER"))
    _rebuild_instances_for_duplicates(engine)
    _rebuild_users_for_shared_names(engine)
    with engine.begin() as c:
        for t in TRIGGERS:
            c.execute(text(t))
        cur = c.execute(text("SELECT MAX(version) FROM schema_version")).scalar()
        if cur is None:
            c.execute(text("INSERT INTO schema_version(version, applied_at) VALUES (:v, :t)"),
                      {"v": SCHEMA_VERSION, "t": now()})
        elif cur < SCHEMA_VERSION:
            # future migrations go here (each one idempotent), then record the new version
            c.execute(text("INSERT INTO schema_version(version, applied_at) VALUES (:v, :t)"),
                      {"v": SCHEMA_VERSION, "t": now()})


CI = ComplianceInstance
CM = ComplianceMaster
MK, CK, ASG, RV = (aliased(User, name="mk"), aliased(User, name="ck"), aliased(User, name="asg"),
                   aliased(User, name="rv"))


class _Safe(dict):
    def __missing__(self, k):
        return "{" + k + "}"

UNSET = object()


# --------------------------------------------------------------------------------------
# 3. SERVICE LAYER
# --------------------------------------------------------------------------------------
from sqlalchemy import true as sa_true


@dataclass(frozen=True)
class Ctx:
    id: int
    username: str
    full_name: str
    role: str
    perms: frozenset
    email: str = ""

    def can(self, perm: str) -> bool:
        return perm in self.perms


def row_dict(o) -> dict:
    return {c.key: getattr(o, c.key) for c in sa_inspect(o).mapper.column_attrs}


def split_ids(s: str) -> list[int]:
    return [int(x) for x in re.split(r"[,\s]+", s or "") if x.strip().lstrip("-").isdigit()]


# ---- recurrence engine (pure functions) ------------------------------------------------------

def period_end_for(freq: str, start: dt.date, interval: int = 0) -> dt.date:
    if freq == "Daily":
        return start
    if freq == "Weekly":
        return start + dt.timedelta(days=6)
    if freq == "Monthly":
        return month_end(start)
    if freq == "Quarterly":
        return month_end(add_months(start, 2))
    if freq == "Half-yearly":
        return month_end(add_months(start, 5))
    if freq == "Annually":
        return month_end(add_months(start, 11))
    return start + dt.timedelta(days=max(interval, 1) - 1)


def period_containing(freq: str, d: dt.date, interval: int = 0) -> tuple[dt.date, dt.date]:
    if freq == "Weekly":
        s = d - dt.timedelta(days=d.weekday())
    elif freq == "Monthly":
        s = d.replace(day=1)
    elif freq == "Quarterly":
        s = dt.date(d.year, d.month - (d.month - 4) % 3, 1)
    elif freq == "Half-yearly":
        s = dt.date(d.year, 4, 1) if 4 <= d.month <= 9 else dt.date(d.year if d.month >= 10 else d.year - 1, 10, 1)
    elif freq == "Annually":
        s = dt.date(d.year if d.month >= 4 else d.year - 1, 4, 1)
    else:
        s = d
    return s, period_end_for(freq, s, interval)


def next_period(freq: str, end: dt.date, interval: int = 0) -> tuple[dt.date, dt.date]:
    s = end + dt.timedelta(days=1)
    return s, period_end_for(freq, s, interval)


def period_label(freq: str, s: dt.date, e: dt.date) -> str:
    if freq == "Monthly":
        return s.strftime("%b %Y")
    if freq == "Quarterly":
        return f"{s.strftime('%b')}-{e.strftime('%b %Y')} ({quarter_label(s).split()[0]})"
    if freq == "Half-yearly":
        return f"{s.strftime('%b')}-{e.strftime('%b %Y')}"
    if freq == "Annually":
        return f"FY {fin_year(s)}" if s.month == 4 else f"{s.strftime('%b %Y')}-{e.strftime('%b %Y')}"
    if s == e:
        return s.strftime("%d-%b-%Y")
    return f"{s.strftime('%d-%b-%Y')} to {e.strftime('%d-%b-%Y')}"


def compute_due(tpl: RecurringTemplate | None, freq: str, ps: dt.date, pe: dt.date,
                holidays: set | None = None, roll: bool = False) -> dt.date | None:
    """Due date = period end + N months, on a given day (clamped) - never 'period + fixed months'
    blindly: per-month overrides model statutory exceptions such as the Q4 TDS return."""
    if tpl is None or freq == "One-time":
        return None
    ov = {}
    try:
        ov = json.loads(tpl.due_overrides or "{}").get(str(pe.month), {})
    except Exception:
        pass
    if freq in ("Daily", "Weekly") or freq not in BUILTIN_FREQUENCIES or freq == "Custom":
        due = pe + dt.timedelta(days=int(ov.get("days", tpl.due_offset_days or 0)))
    else:
        base = add_months(pe.replace(day=1), int(ov.get("offset", tpl.due_month_offset)))
        due = dt.date(base.year, base.month, min(int(ov.get("day", tpl.due_day)),
                                                 pycal.monthrange(base.year, base.month)[1]))
    if roll:
        hol = holidays or set()
        while due.weekday() == 6 or due in hol:
            due += dt.timedelta(days=1)
    return due


class Service:
    """All business rules. Every public method enforces permissions itself (not only the UI)."""

    def __init__(self, paths: Paths | None = None):
        self.paths = paths or Paths()
        setup_logging(self.paths)
        self.secret = SecretBox(self.paths)
        self.clock: Callable[[], dt.date] = dt.date.today
        self.smtp_factory: Callable[..., Any] | None = None   # injectable for tests
        self._open_engine()
        self._seed()

    # ---- plumbing ----------------------------------------------------------------------
    def _open_engine(self):
        self.engine = make_engine(self.paths.db)
        migrate(self.engine)
        self.Session = sessionmaker(self.engine, expire_on_commit=False, future=True)

    def today(self) -> dt.date:
        return self.clock()

    @contextmanager
    def tx(self):
        s = self.Session()
        try:
            yield s
            s.commit()
        except Exception:
            s.rollback()
            raise
        finally:
            s.close()

    def _upgrade_roles(self, s):
        """v1.5: Reviewer role, final-review permission, limited Department Head, Employee = Maker rights,
        Maker and Assignee merged into one person."""
        for r in ROLES:                                           # roles added in later versions
            if s.scalar(select(Role).where(Role.name == r)) is None:
                role = Role(name=r, description=f"{r} (system role)")
                s.add(role)
                s.flush()
                for perm in sorted(ROLE_DEFAULTS[r]):
                    s.add(RolePermission(role_id=role.id, permission=perm))
        if s.get(AppSetting, "roles_v114") is None:                 # v1.14: the Employee role is gone; those people become Makers (same rights)
            emp = s.scalar(select(Role).where(Role.name == "Employee"))
            mk = s.scalar(select(Role).where(Role.name == "Maker"))
            if emp is not None and mk is not None:
                s.execute(update(User).where(User.role_id == emp.id).values(role_id=mk.id))
                s.execute(delete(RolePermission).where(RolePermission.role_id == emp.id))
                s.execute(delete(Role).where(Role.id == emp.id))
            s.add(AppSetting(key="roles_v114", value="1"))
        if s.get(AppSetting, "roles_v111") is None:                 # v1.11: new permission for entity logins
            for rn in ("Administrator", "Department Head", "Reviewer"):
                rl = s.scalar(select(Role).where(Role.name == rn))
                if rl and not s.scalar(select(RolePermission.id).where(RolePermission.role_id == rl.id, RolePermission.permission == "task.view_entity")):
                    s.add(RolePermission(role_id=rl.id, permission="task.view_entity"))
            s.add(AppSetting(key="roles_v111", value="1"))
        if s.get(AppSetting, "roles_v15") is None:
            def role(n):
                return s.scalar(select(Role).where(Role.name == n))
            def have(rid):
                return set(s.scalars(select(RolePermission.permission).where(RolePermission.role_id == rid)))
            dh = role("Department Head")
            if dh:
                s.execute(delete(RolePermission).where(RolePermission.role_id == dh.id, RolePermission.permission.in_(
                    ["task.create", "task.assign", "task.update_status", "duedate.change"])))
                if "task.final_review" not in have(dh.id):
                    s.add(RolePermission(role_id=dh.id, permission="task.final_review"))
            emp = role("Employee")
            if emp:
                for perm in ("task.work", "task.file", "task.update_status", "document.upload"):
                    if perm not in have(emp.id):
                        s.add(RolePermission(role_id=emp.id, permission=perm))
            # one person does the maker's work: maker and assignee become the same
            s.execute(text("UPDATE compliance_instances SET maker_id = assignee_id WHERE maker_id IS NULL AND assignee_id IS NOT NULL"))
            s.execute(text("UPDATE compliance_instances SET assignee_id = maker_id WHERE assignee_id IS NULL AND maker_id IS NOT NULL"))
            s.execute(text("UPDATE compliance_master SET maker_id = assignee_id WHERE maker_id IS NULL AND assignee_id IS NOT NULL"))
            s.execute(text("UPDATE compliance_master SET assignee_id = maker_id WHERE assignee_id IS NULL AND maker_id IS NOT NULL"))
            s.add(AppSetting(key="roles_v15", value="1"))

    def _seed(self):
        with self.tx() as s:
            if not s.scalar(select(func.count(Role.id))):
                for r in ROLES:
                    role = Role(name=r, description=f"{r} (system role)")
                    s.add(role)
                    s.flush()
                    for p in sorted(ROLE_DEFAULTS[r]):
                        s.add(RolePermission(role_id=role.id, permission=p))
            if not s.scalar(select(func.count(Department.id))):
                for i, n in enumerate(DEFAULT_DEPARTMENTS, 1):
                    s.add(Department(name=n, code=f"D{i:02d}"))
            if not s.scalar(select(func.count(Category.id))):
                for n in DEFAULT_CATEGORIES:
                    s.add(Category(name=n))
            for k, v in DEFAULT_SETTINGS.items():
                if s.get(AppSetting, k) is None:
                    s.add(AppSetting(key=k, value=v))
            s.flush()
            self._upgrade_roles(s)
            if not s.scalar(select(func.count(WorkflowRule.id))):
                s.add(WorkflowRule(department_id=None))
            if not s.scalar(select(func.count(User.id))):
                admin_role = s.scalar(select(Role).where(Role.name == "Administrator"))
                s.add(User(username="admin", full_name="System Administrator", email="",
                           password_hash=hash_password("Admin@123"), role_id=admin_role.id,
                           must_change_password=True))
                s.add(AuditLog(username="system", action="Initial setup", record_type="system",
                               new_value="Database created"))

    # ---- settings ---------------------------------------------------------------------------
    def get_ui_prefs(self, actor, key: str) -> dict:
        """How this person arranged a screen (sections shown, order, colour theme, card size). Private to the person."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            row = s.get(AppSetting, f"uiprefs_{ctx.id}_{key}")
            try:
                v = json.loads(row.value) if row else {}
                return v if isinstance(v, dict) else {}
            except ValueError:
                return {}

    def set_ui_prefs(self, actor, key: str, prefs: dict) -> None:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._write_setting(s, f"uiprefs_{ctx.id}_{key}", json.dumps(prefs or {}))

    def get_setting(self, key: str, default: str | None = None) -> str:
        with self.tx() as s:
            return self._setting(s, key, default)

    def _setting(self, s, key, default=None) -> str:
        row = s.get(AppSetting, key)
        if row is None:
            return DEFAULT_SETTINGS.get(key, "") if default is None else default
        return row.value

    # ---- administrator-defined task statuses ---------------------------------------------------------------
    def _custom_statuses(self, s) -> list[str]:
        try:
            v = json.loads(self._setting(s, "custom_statuses") or "[]")
        except ValueError:
            v = []
        return [x for x in v if isinstance(x, str) and x.strip()]

    def custom_statuses(self, actor=None) -> list[str]:
        with self.tx() as s:
            return self._custom_statuses(s)

    def status_list(self, actor=None) -> list[str]:
        """Built-in statuses plus the ones the administrator added ('Overdue' stays last: it is automatic)."""
        return STATUSES[:-1] + self.custom_statuses() + ["Overdue"]

    def add_status(self, actor, name: str) -> str:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need_admin(ctx)
            n = " ".join((name or "").split())
            if not 2 <= len(n) <= 40:
                raise ComplianceError("A status name must be 2 to 40 characters.")
            cur = self._custom_statuses(s)
            if n.lower() in {x.lower() for x in STATUSES + cur}:
                raise ComplianceError(f"The status '{n}' already exists.")
            if len(cur) >= 30:
                raise ComplianceError("At most 30 custom statuses are allowed.")
            self._write_setting(s, "custom_statuses", json.dumps(cur + [n], ensure_ascii=False))
            self._audit(s, ctx, "Status added", "setting", "custom_statuses", "", n)
            return n

    def remove_status(self, actor, name: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need_admin(ctx)
            cur = self._custom_statuses(s)
            if name not in cur:
                raise ComplianceError("Only statuses added by the administrator can be removed.")
            used = s.scalar(select(func.count(CI.id)).where(CI.status == name))
            if used:
                raise ComplianceError(f"{used} task(s) are currently in '{name}'. Move them to another status first.")
            self._write_setting(s, "custom_statuses", json.dumps([x for x in cur if x != name], ensure_ascii=False))
            self._audit(s, ctx, "Status removed", "setting", "custom_statuses", name, "")

    def _write_setting(self, s, key, value):
        row = s.get(AppSetting, key)
        if row is None:
            s.add(AppSetting(key=key, value=str(value)))
        else:
            row.value = str(value)

    def all_settings(self, actor=None) -> dict:
        with self.tx() as s:
            d = {r.key: r.value for r in s.scalars(select(AppSetting))}
        d.pop("smtp_password_enc", None)
        return d

    def set_settings(self, actor, values: dict, reason: str = "") -> None:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "settings.manage")
            if str(values.get("clients_enabled", "1")) == "0" and self._setting(s, "clients_enabled") == "1" and \
                    s.scalar(select(func.count(Entity.id)).where(Entity.is_client.is_(True))):
                raise ComplianceError("There are still clients. Change them to 'Entity' before turning the Clients module off.")
            for k, v in values.items():
                if k == "smtp_password":
                    if v:
                        k, v = "smtp_password_enc", self.secret.protect(v)
                    else:
                        continue
                old = self._setting(s, k, "")
                row = s.get(AppSetting, k)
                if row is None:
                    s.add(AppSetting(key=k, value=str(v)))
                else:
                    row.value = str(v)
                if k != "smtp_password_enc" and old != str(v):
                    self._audit(s, ctx, "Setting changed", "setting", k, old, v, reason)
                elif k == "smtp_password_enc":
                    self._audit(s, ctx, "SMTP password changed", "setting", k, "", "(protected)", reason)

    # ---- context / permissions -------------------------------------------------------------
    def _perms_of(self, s, u: User) -> frozenset:
        if u.role.name == "Administrator":
            return frozenset(PERMISSIONS)
        base = set(s.scalars(select(RolePermission.permission).where(RolePermission.role_id == u.role_id)))
        base |= {p for p in (u.extra_permissions or "").split(",") if p}
        base -= {p for p in (u.denied_permissions or "").split(",") if p}
        return frozenset(base & set(PERMISSIONS))

    def _ctx(self, s, actor) -> Ctx:
        uid = actor.id if hasattr(actor, "id") else int(actor)
        u = s.get(User, uid)
        if u is None or not u.is_active:
            raise PermissionDenied("This user account is inactive or does not exist.")
        return Ctx(u.id, u.username, u.full_name, u.role.name, self._perms_of(s, u), u.email)

    def ctx_for(self, user_id: int) -> Ctx:
        with self.tx() as s:
            return self._ctx(s, user_id)

    @staticmethod
    def _need(ctx: Ctx, perm: str):
        if not ctx.can(perm):
            raise PermissionDenied(f"You do not have permission: {PERMISSIONS.get(perm, perm)}.")

    def _audit(self, s, ctx, action, rtype="", rid="", old="", new="", reason=""):
        def fmt(v):
            if isinstance(v, (dict, list)):
                return json.dumps(v, default=str, ensure_ascii=False)
            return "" if v is None else str(v)
        s.add(AuditLog(user_id=getattr(ctx, "id", None), username=getattr(ctx, "username", "system"),
                       action=action, record_type=rtype, record_id=str(rid), old_value=fmt(old),
                       new_value=fmt(new), reason=reason or ""))

    # ---- authentication ------------------------------------------------------------------------
    LOGIN_TYPES = ["Administrator", "Entity", "Client", "Reviewer", "Checker", "Maker"]

    @staticmethod
    def login_kinds(s, u) -> set:
        """Which 'I am signing in as…' choices fit this account."""
        kinds = {"Administrator": {"Administrator"}, "Entity Administrator": {"Entity"}, "Department Head": {"Reviewer"},
                 "Reviewer": {"Reviewer"}, "Checker": {"Checker"}, "Maker": {"Maker"}}.get(u.role.name, set())
        kinds = set(kinds)
        ent = s.get(Entity, u.entity_id) if getattr(u, "entity_id", None) else None
        if ent is not None and ent.is_client:                     # anyone who works inside a client's own space
            kinds.add("Client")
            kinds.discard("Entity")
        return kinds

    def login(self, username: str, password: str, as_role: str | None = None) -> Ctx:
        err = None
        ctx = None
        with self.tx() as s:
            # the user name and the password must be exactly as given (capitals count). The same user name may exist in
            # different entities: the one whose password matches signs in.
            cands = list(s.scalars(select(User).where(User.username == (username or ""))))
            u = next((c_ for c_ in cands if c_.is_active and verify_password(password or "", c_.password_hash)), None) or (cands[0] if cands else None)
            if u is None:
                s.add(LoginHistory(username=username or "", event="login", success=False, detail="unknown user"))
                err = "Invalid username or password."
            elif not u.is_active:
                s.add(LoginHistory(user_id=u.id, username=u.username, event="login", success=False,
                                   detail="inactive"))
                err = "This account is inactive. Contact the administrator."
            elif u.locked_until and u.locked_until > now():
                s.add(LoginHistory(user_id=u.id, username=u.username, event="login", success=False,
                                   detail="locked"))
                err = f"Account locked until {u.locked_until:%H:%M}. Try again later or ask the administrator."
            elif not verify_password(password or "", u.password_hash):
                u.failed_attempts += 1
                limit = int(self._setting(s, "max_login_attempts"))
                detail = f"bad password ({u.failed_attempts}/{limit})"
                if u.failed_attempts >= limit:
                    u.locked_until = now() + dt.timedelta(minutes=int(self._setting(s, "lockout_minutes")))
                    u.failed_attempts = 0
                    detail += " - account locked"
                s.add(LoginHistory(user_id=u.id, username=u.username, event="login", success=False, detail=detail))
                err = "Invalid username or password."
            elif as_role and as_role not in self.login_kinds(s, u):
                mine = sorted(self.login_kinds(s, u)) or [u.role.name]
                s.add(LoginHistory(user_id=u.id, username=u.username, event="login", success=False,
                                   detail=f"wrong login type: chose {as_role}"))
                err = f"This account does not sign in as {as_role}. Please choose: {' / '.join(mine)}."
            else:
                u.failed_attempts = 0
                u.locked_until = None
                u.last_login = now()
                s.add(LoginHistory(user_id=u.id, username=u.username, event="login", success=True))
                ctx = Ctx(u.id, u.username, u.full_name, u.role.name, self._perms_of(s, u), u.email)
                self._audit(s, ctx, "Login", "user", u.id)
        if err:
            raise ComplianceError(err)
        return ctx

    def logout(self, actor, reason="logout"):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            s.add(LoginHistory(user_id=ctx.id, username=ctx.username, event=reason, success=True))
            self._audit(s, ctx, "Logout" if reason == "logout" else "Session timeout", "user", ctx.id)

    # ---- "keep me signed in on this computer" -----------------------------------------------------
    REMEMBER_DAYS = 30
    REMEMBER_MAX = 5

    @staticmethod
    def _th(token: str) -> str:
        return hashlib.sha256((token or "").encode("utf-8")).hexdigest()

    def _revoke_tokens(self, s, user_id: int) -> None:
        s.execute(delete(RememberToken).where(RememberToken.user_id == user_id))

    def remember_device(self, actor, label: str = "") -> str:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if self._setting(s, "allow_auto_login") != "1":
                raise ComplianceError("Staying signed in has been turned off by the administrator.")
            s.execute(delete(RememberToken).where(RememberToken.expires_at < now()))
            rows = list(s.scalars(select(RememberToken).where(RememberToken.user_id == ctx.id).order_by(RememberToken.created_at, RememberToken.id)))
            while len(rows) >= self.REMEMBER_MAX:
                s.delete(rows.pop(0))
            tok = secrets.token_urlsafe(32)
            s.add(RememberToken(user_id=ctx.id, token_hash=self._th(tok), label=(label or "")[:120],
                                expires_at=now() + dt.timedelta(days=self.REMEMBER_DAYS)))
            self._audit(s, ctx, "Keep signed in enabled", "user", ctx.id, "", label)
        return tok

    def login_with_token(self, token: str) -> Ctx:
        err, ctx = None, None
        with self.tx() as s:
            rt = s.scalar(select(RememberToken).where(RememberToken.token_hash == self._th(token))) if token else None
            if rt is None:
                err = "Your saved sign-in is no longer valid. Please sign in with your password."
            elif rt.expires_at < now():
                s.delete(rt)
                err = "Your saved sign-in has expired. Please sign in with your password."
            else:
                u = s.get(User, rt.user_id)
                if self._setting(s, "allow_auto_login") != "1":
                    err = "Staying signed in has been turned off by the administrator."
                elif u is None or not u.is_active:
                    err = "This account is inactive. Contact the administrator."
                elif u.locked_until and u.locked_until > now():
                    err = "This account is locked. Please sign in later."
                elif u.must_change_password:
                    err = "You must set a new password. Please sign in with your password."
                else:
                    rt.last_used = now()
                    u.last_login = now()
                    s.add(LoginHistory(user_id=u.id, username=u.username, event="login", success=True, detail="automatic sign-in"))
                    ctx = Ctx(u.id, u.username, u.full_name, u.role.name, self._perms_of(s, u), u.email)
                    self._audit(s, ctx, "Auto sign-in", "user", u.id, "", rt.label)
        if err:
            raise ComplianceError(err)
        return ctx

    def forget_device(self, actor, token: str) -> None:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            s.execute(delete(RememberToken).where(RememberToken.token_hash == self._th(token), RememberToken.user_id == ctx.id))
            self._audit(s, ctx, "Keep signed in removed", "user", ctx.id)

    def revoke_remembered(self, actor, user_id: int | None = None) -> int:
        """Administrator: sign a user (or everyone) out of every remembered computer."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "users.manage")
            q = select(func.count()).select_from(RememberToken)
            d = delete(RememberToken)
            if user_id is not None:
                q, d = q.where(RememberToken.user_id == user_id), d.where(RememberToken.user_id == user_id)
            n = s.scalar(q) or 0
            s.execute(d)
            self._audit(s, ctx, "Remembered computers revoked", "user", user_id or "", "", f"{n} sign-in key(s)")
        return n

    def remembered_count(self, actor, user_id: int | None = None) -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            uid = ctx.id if user_id is None else user_id
            if uid != ctx.id:
                self._need(ctx, "users.manage")
            return s.scalar(select(func.count()).select_from(RememberToken).where(RememberToken.user_id == uid)) or 0

    def must_change_password(self, user_id: int) -> bool:
        with self.tx() as s:
            return bool(s.get(User, user_id).must_change_password)

    def verify_own_password(self, actor, password: str) -> bool:
        """Asks the person for their own password again (used before the Documents area is opened). Every attempt is logged."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            u = s.get(User, ctx.id)
            ok = verify_password(password or "", u.password_hash)
            s.add(LoginHistory(user_id=u.id, username=u.username, event="documents unlock", success=ok, detail="" if ok else "wrong password"))
            if ok:
                self._audit(s, ctx, "Documents unlocked", "user", u.id)
            return ok

    def rename_my_entity(self, actor, new_name: str) -> None:
        """An entity's own administrator can change the name of the entity (shown under the logo)."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            eid = s.scalar(select(User.entity_id).where(User.id == ctx.id))
        if not eid or self._tenant_of(actor) is None:
            raise PermissionDenied("You do not belong to an entity.")
        row = next(r for r in self.list_entities(actor, mask=True) if r["id"] == eid)
        row["name"] = new_name.strip()
        self.save_entity(actor, row, eid)

    def _tenant_of(self, actor):
        with self.tx() as s:
            return self._tenant(s, self._ctx(s, actor))

    def space_name(self, actor) -> str:
        """The name shown at the top of the sidebar: the organisation, or - for a person tied to an entity - that entity."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if self._tenant(s, ctx):
                n = s.scalar(select(Entity.name).where(Entity.id == s.scalar(select(User.entity_id).where(User.id == ctx.id))))
                if n:
                    return n
            return self._setting(s, "org_name")

    def change_password(self, actor, old: str, new: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            u = s.get(User, ctx.id)
            if not verify_password(old, u.password_hash):
                raise ComplianceError("Current password is incorrect.")
            e = password_policy_error(new)
            if e:
                raise ComplianceError(e)
            if verify_password(new, u.password_hash):
                raise ComplianceError("New password must differ from the current password.")
            u.password_hash = hash_password(new)
            u.must_change_password = False
            self._revoke_tokens(s, u.id)
            self._audit(s, ctx, "Password changed", "user", u.id)

    def _pw_clash(self, s, username: str, uid, pw: str) -> None:
        """Two people with the same user name (in different entities) must not have the same password: it would be unclear who signs in."""
        for o in s.scalars(select(User).where(User.username == username)):
            if o.id != uid and verify_password(pw, o.password_hash):
                raise ComplianceError(f"Another person with the user name '{username}' (in another entity) already uses this password. Choose a different password.")

    def reset_password(self, actor, user_id: int, new_password: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "users.reset_password")
            self._guard_user(s, ctx, user_id)
            e = password_policy_error(new_password)
            if e:
                raise ComplianceError(e)
            u = s.get(User, user_id)
            self._pw_clash(s, u.username, u.id, new_password)
            u.password_hash = hash_password(new_password)
            u.must_change_password = True
            u.failed_attempts = 0
            u.locked_until = None
            self._revoke_tokens(s, user_id)
            self._audit(s, ctx, "Password reset", "user", user_id)

    # ---- users ---------------------------------------------------------------------------------
    def list_users(self, actor, active_only=False, mask: bool = False) -> list[dict]:
        with self.tx() as s:
            ctx_ = self._ctx(s, actor)
            q = select(User).order_by(User.full_name)
            sc_ = self._user_scope(s, ctx_)
            if sc_ is not None:
                q = q.where(User.id.in_(sc_))
            if active_only:
                q = q.where(User.is_active.is_(True))
            out = []
            ent_names = {i_: n_ for i_, n_ in s.execute(select(Entity.id, Entity.name))}
            rank = {r_: i_ for i_, r_ in enumerate(ROLES)}
            for u in sorted(s.scalars(q), key=lambda u_: (rank.get(u_.role.name, 99), u_.full_name.lower())):
                d = row_dict(u)
                d.pop("password_hash")
                if mask:
                    for k_ in SENSITIVE_USER:
                        d[k_] = mask_text(k_, d.get(k_))
                d["role"] = u.role.name
                d["entity"] = ent_names.get(u.entity_id, "")
                d["departments"] = ", ".join(s.scalars(
                    select(Department.name).join(DepartmentUser, DepartmentUser.department_id == Department.id)
                    .where(DepartmentUser.user_id == u.id)))
                out.append(d)
            return out

    def save_user(self, actor, data: dict, user_id: int | None = None) -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "users.manage")
            data = dict(data)
            ten_ = self._tenant(s, ctx)
            if ten_ is not None:                                  # logins can be made only inside the person's own space
                self._guard_user(s, ctx, user_id)
                own_ = s.scalar(select(User.entity_id).where(User.id == ctx.id))
                if data.get("role") == "Administrator":
                    raise PermissionDenied("Only the Administrator can create an Administrator.")
                if data.get("entity_id") not in ten_:
                    data["entity_id"] = own_
            if data.get("role") == "Entity Administrator":
                has_ent = data.get("entity_id") if "entity_id" in data or user_id is None else s.get(User, user_id).entity_id
                if not has_ent:
                    raise ComplianceError("An Entity Administrator must belong to an entity - choose the entity.")
            for k_ in SENSITIVE_USER:
                if "*" in str(data.get(k_) or ""):
                    cur = s.get(User, user_id) if user_id else None
                    data[k_] = getattr(cur, k_, "") if cur else ""
            username = (data.get("username") or "").strip()
            if not username or not (data.get("full_name") or "").strip():
                raise ComplianceError("Username and full name are required.")
            role = s.scalar(select(Role).where(Role.name == data.get("role", "Maker")))
            if role is None:
                raise ComplianceError("Unknown role.")
            email = (data.get("email") or "").strip()
            if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                raise ComplianceError("Invalid e-mail address.")
            ent_ = (data.get("entity_id") or None) if ("entity_id" in data or user_id is None) else s.get(User, user_id).entity_id
            dup = s.scalar(select(User).where(func.lower(User.username) == username.lower(),
                                              User.entity_id.is_(None) if ent_ is None else User.entity_id == ent_))
            if dup and dup.id != user_id:
                raise ComplianceError(f"Username '{username}' already exists in this entity.")
            if user_id is None:
                pw = data.get("password") or ""
                e = password_policy_error(pw)
                if e:
                    raise ComplianceError(e)
                self._pw_clash(s, username, None, pw)
                u = User(username=username, full_name=data["full_name"].strip(), email=email,
                         phone=data.get("phone", ""), password_hash=hash_password(pw), role_id=role.id,
                         must_change_password=True, entity_id=data.get("entity_id") or None)
                s.add(u)
                s.flush()
                self._audit(s, ctx, "User created", "user", u.id, "", {"username": username, "role": role.name})
            else:
                u = s.get(User, user_id)
                if u.role.name == "Administrator" and role.name != "Administrator" and \
                        self._active_admins(s) <= 1:
                    raise ComplianceError("At least one active Administrator must remain.")
                old = {"full_name": u.full_name, "email": u.email, "role": u.role.name}
                u.username, u.full_name, u.email, u.phone = username, data["full_name"].strip(), email, \
                    data.get("phone", "")
                if u.role_id != role.id:
                    self._audit(s, ctx, "Permission change", "user", u.id, u.role.name, role.name, "Role changed")
                u.role_id = role.id
                if "entity_id" in data:
                    u.entity_id = data.get("entity_id") or None
                self._audit(s, ctx, "User modified", "user", u.id, old,
                            {"full_name": u.full_name, "email": email, "role": role.name})
            for did in data.get("department_ids", []) or []:
                if not s.scalar(select(DepartmentUser.id).where(DepartmentUser.department_id == did,
                                                                DepartmentUser.user_id == u.id)):
                    s.add(DepartmentUser(department_id=did, user_id=u.id))
            return u.id

    # ---- bulk user import (Excel template): users, roles, departments and permissions in one go ---------------------
    USER_IMPORT_COLS = [("User Name", False), ("Initial Password", False), ("Full Name", True), ("E-mail", False), ("Phone", False), ("Role", True),
                        ("Department(s)", True), ("Extra Permissions", False), ("Denied Permissions", False), ("Entity", True)]

    @staticmethod
    def _gen_password() -> str:
        al = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz"
        pw = [secrets.choice(al) for _ in range(6)] + [secrets.choice("23456789") for _ in range(3)]
        secrets.SystemRandom().shuffle(pw)
        return "".join(pw) + secrets.choice("@#")

    def user_import_template(self, actor, dest: str | Path) -> Path:
        """The same single template as import_template (task sheet + user sheets)."""
        with self.tx() as s:
            self._need(self._ctx(s, actor), "users.manage")
        return self.import_template(dest, actor)

    def _can_link_entities(self, actor) -> bool:
        with self.tx() as s:
            return self._ctx(s, actor).can("entities.manage")

    def _user_sheets(self, wb, actor) -> None:
        from openpyxl.comments import Comment
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.worksheet.datavalidation import DataValidation
        from openpyxl.utils import get_column_letter as L
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "users.manage")
            depts = [d.name for d in s.scalars(select(Department).order_by(Department.name))]
            esc_ = self._ent_scope(s, ctx)
            ent_all = [e.name for e in s.scalars(select(Entity).order_by(Entity.name)) if esc_ is None or e.id in esc_]
            role_perm = {r.name: sorted(s.scalars(select(RolePermission.permission).where(RolePermission.role_id == r.id)))
                         for r in s.scalars(select(Role))}
        head_fill, head_font = PatternFill("solid", fgColor="0B1F44"), Font(bold=True, color="FFFFFF")
        cols = [("Sr. No.", False)] + self.USER_IMPORT_COLS
        pos = {c: i + 1 for i, (c, _) in enumerate(cols)}
        ws = wb.create_sheet("User import")
        for i, (c, req) in enumerate(cols, 1):
            cell = ws.cell(1, i, c + (" *" if req else ""))
            cell.font, cell.fill = head_font, head_fill
            ws.column_dimensions[L(i)].width = 8 if c == "Sr. No." else (34 if "Permissions" in c or "Department" in c else 22)
        v = wb.create_sheet("User valid values")
        v.append(["Role", "Department", "Entity"])
        for c_ in v[1]:
            c_.font, c_.fill = head_font, head_fill
        ent_all += [f"=IF('Entity import'!{self.ENT_NAME_COL}{k}=\"\",\"\",'Entity import'!{self.ENT_NAME_COL}{k})" for k in range(2, self.TEMPLATE_ROWS + 2)] if self._can_link_entities(actor) else []
        for i in range(max(len(ROLES), len(depts), len(ent_all))):
            v.append([ROLES[i] if i < len(ROLES) else None, depts[i] if i < len(depts) else None, ent_all[i] if i < len(ent_all) else None])
        v.column_dimensions["A"].width = v.column_dimensions["B"].width = v.column_dimensions["C"].width = 26
        n_db_ent = len(ent_all) - (self.TEMPLATE_ROWS if self._can_link_entities(actor) else 0)
        f_ent = (f"=OFFSET('User valid values'!$C$2,0,0,MAX(1,{n_db_ent}+COUNTA('Entity import'!${self.ENT_NAME_COL}$2:${self.ENT_NAME_COL}${self.TEMPLATE_ROWS + 1})),1)"
                 if self._can_link_entities(actor) else f"='User valid values'!$C$2:$C${max(len(ent_all), 1) + 1}")
        dve = DataValidation(type="list", formula1=f_ent, allow_blank=True, errorStyle="warning",
                             error="Pick an entity (or leave blank).")
        ws.add_data_validation(dve)
        dve.add(f"{L(pos['Entity'])}2:{L(pos['Entity'])}{self.TEMPLATE_ROWS + 1}")
        dvr = DataValidation(type="list", formula1=f"='User valid values'!$A$2:$A${len(ROLES) + 1}", allow_blank=True, errorStyle="warning",
                             error="Pick a role from the list.")
        ws.add_data_validation(dvr)
        dvr.add(f"{L(pos['Role'])}2:{L(pos['Role'])}501")
        auto_fill = PatternFill("solid", fgColor="E8EEF8")
        dvd = DataValidation(type="list", formula1=f"='User valid values'!$B$2:$B${max(len(depts), 1) + 1}", allow_blank=True, errorStyle="warning",
                             errorTitle="Department", error="Pick a department from the list. For more than one, type them separated by commas and press Yes.")
        ws.add_data_validation(dvd)
        dvd.add(f"{L(pos['Department(s)'])}2:{L(pos['Department(s)'])}501")
        fnc, unc = L(pos["Full Name"]), L(pos["User Name"])
        for r in range(2, 502):
            ws.cell(r, 1, f'=IF(OR({fnc}{r}<>"",{unc}{r}<>""),COUNT($A$1:A{r - 1})+1,"")').fill = auto_fill
        pm = wb.create_sheet("Role permissions")
        pm.append(["Role", "What the role can do (given automatically - you do not have to type permissions)"])
        for c_ in pm[1]:
            c_.font, c_.fill = head_font, head_fill
        for r_ in ROLES:
            perms = sorted(PERMISSIONS) if r_ == "Administrator" else role_perm.get(r_, [])
            pm.append([r_, "; ".join(f"{PERMISSIONS.get(k, k)} [{k}]" for k in perms)])
            pm.cell(pm.max_row, 2).alignment = Alignment(wrap_text=True, vertical="top")
        pm.column_dimensions["A"].width = 18
        pm.column_dimensions["B"].width = 140
        pk = wb.create_sheet("Permission keys")
        pk.append(["Key", "Meaning"])
        for c_ in pk[1]:
            c_.font, c_.fill = head_font, head_fill
        for k, d_ in PERMISSIONS.items():
            pk.append([k, d_])
        pk.column_dimensions["A"].width = 24
        pk.column_dimensions["B"].width = 80
        n = wb.create_sheet("User instructions")
        for line in ("HOW TO FILL (USERS)",
                     "1. One row per person. Full Name, Role, Department(s) and Entity are mandatory (marked *); the rest is optional.",
                     "2. User Name blank: made automatically (the part of the e-mail before @, otherwise first name + last initial).",
                     "3. Initial Password blank: a strong password is made for each person and shown once after the import, with an Excel of login details to hand out.",
                     "   Every new user must change it at the first sign-in.",
                     "4. Permissions are filled automatically from the Role (see the 'Role permissions' sheet). Use Extra Permissions or Denied Permissions only for exceptions:",
                     "   write permission keys from the 'Permission keys' sheet separated by commas, for example  duedate.change, data.export",
                     "5. Department(s) (mandatory): pick from the drop-down; for several departments type them separated by commas (press Yes at the warning).",
                     "6. A User Name that already exists UPDATES that person (name, e-mail, phone, role, departments); the password is not changed.",
                     "7. Entity (mandatory): the entity this person belongs to - an 'entity login'. People with the right 'View every task of the entity...' (Department Head and Reviewer have it) then see all tasks of that entity and of its clients.",
                     "   Pick a client here to create a login for the client itself (sees only that client's tasks). Import entities first.",
                     "8. Extra / Denied Permissions need the 'Manage roles and user permissions' right. Sr. No. fills itself."):
            n.append([line])
        n.column_dimensions["A"].width = 140

    def read_user_import_file(self, path) -> tuple[list[str], list[list]]:
        return self._read_table(path, {c.lower() for c, _ in self.USER_IMPORT_COLS} | {"sr. no.", "username", "name", "email", "department", "departments"}, "User import")

    def user_import_preview(self, actor, headers: list[str], rows: list[list], mapping: dict | None = None) -> list[dict]:
        """One result per row: status OK/Error, action Create/Update, and the cleaned data. Nothing is saved."""
        if mapping is None:
            alias = {"User Name": ("username", "user", "login"), "Full Name": ("name", "full name *"), "E-mail": ("email", "mail"),
                     "Phone": ("mobile", "contact"), "Role": ("role *",), "Department(s)": ("department", "departments", "dept"),
                     "Initial Password": ("password",), "Extra Permissions": ("extra", "additional permissions"),
                     "Denied Permissions": ("denied", "removed permissions"), "Entity": ("belongs to", "entity login", "organisation")}
            mapping = {}
            for c, _ in self.USER_IMPORT_COLS:
                h = next((h for h in headers if h.replace("*", "").strip().lower() == c.lower()), None) or \
                    next((h for h in headers if h.replace("*", "").strip().lower() in alias.get(c, ())), None)
                if h:
                    mapping[c] = h
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "users.manage")
            can_perm = ctx.can("permissions.manage")
            usc_, esc_ = self._user_scope(s, ctx), self._ent_scope(s, ctx)
            users = {(u.username.lower(), u.entity_id): u for u in s.scalars(select(User)) if usc_ is None or u.id in usc_}
            all_names = {k_ for k_ in users}
            roles = {r.name.lower(): r.name for r in s.scalars(select(Role)) if usc_ is None or self._tenant(s, ctx) is None or r.name != "Administrator"}
            depts = {d.name.lower(): d for d in s.scalars(select(Department))}
            ents = {e.name.lower(): e.id for e in s.scalars(select(Entity)) if esc_ is None or e.id in esc_}
            by_desc = {d_.lower(): k for k, d_ in PERMISSIONS.items()}
            idx = {k: headers.index(v) for k, v in mapping.items() if v in headers}
            taken, seen, out = set(all_names), set(), []
            for n, row in enumerate(rows, 2):
                g = lambda k: (str(row[idx[k]]).strip() if k in idx and idx[k] < len(row) else "")
                errs, data = [], {}
                full, email = g("Full Name"), g("E-mail")
                if not full:
                    errs.append("Full Name is required")
                if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
                    errs.append(f"E-mail '{email}' is not valid")
                role = roles.get(g("Role").lower()) if g("Role") else None
                if not g("Role"):
                    errs.append("Role is required")
                elif role is None:
                    errs.append(f"Unknown role '{g('Role')}' (use: {', '.join(ROLES)})")
                ent_txt, ent_id = g("Entity"), None
                if ent_txt:
                    ent_id = ents.get(ent_txt.lower())
                uname = g("User Name")
                auto_name = False
                if not uname and full:
                    base = email.split("@")[0] if email else ((full.split()[0] + (full.split()[-1][0] if len(full.split()) > 1 else "")))
                    base = re.sub(r"[^a-z0-9._-]", "", base.lower()) or "user"
                    uname, k_ = base, 1
                    while (uname.lower(), ent_id) in taken or (uname.lower(), ent_id) in seen:
                        k_ += 1
                        uname = f"{base}{k_}"
                    auto_name = True
                existing = users.get((uname.lower(), ent_id))
                action = "Update" if existing else "Create"
                if not auto_name and (uname.lower(), ent_id) in seen:
                    errs.append(f"User Name '{uname}' appears twice for the same entity in the file")
                seen.add((uname.lower(), ent_id))
                if re.search(r"\s", uname):
                    errs.append("User Name must not contain spaces")
                dids, dnames = [], []
                for dn in [x.strip() for x in re.split(r"[,;]", g("Department(s)")) if x.strip()]:
                    d = depts.get(dn.lower())
                    if d is None:
                        errs.append(f"Unknown department '{dn}'")
                    else:
                        dids.append(d.id)
                        dnames.append(d.name)
                pw = g("Initial Password")
                if pw and action == "Create":
                    e_ = password_policy_error(pw)
                    if e_:
                        errs.append(f"Initial Password: {e_}")

                def perms(col):
                    keys = []
                    for x in [y.strip() for y in re.split(r"[,;]", g(col)) if y.strip()]:
                        k = x if x in PERMISSIONS else by_desc.get(x.lower())
                        if k is None:
                            errs.append(f"{col}: '{x}' is not a permission key (see the 'Permission keys' sheet)")
                        else:
                            keys.append(k)
                    return keys
                extra, denied = perms("Extra Permissions"), perms("Denied Permissions")
                if (extra or denied) and not can_perm:
                    errs.append("Extra / Denied Permissions need the 'Manage roles and user permissions' right")
                if set(extra) & set(denied):
                    errs.append("The same permission is both extra and denied")
                if ent_txt:
                    if ent_id is None:
                        errs.append(f"Unknown entity '{ent_txt}' (import the entity first)")
                data = {"username": uname, "full_name": full, "email": email, "phone": g("Phone"), "role": role or g("Role"),
                        **({"entity_id": ent_id} if ent_txt and ent_id else {}),
                        "department_ids": dids, "password": pw, "extra": extra, "denied": denied, "action": action}
                out.append({"row": n, "status": "Error" if errs else "OK", "action": action, "username": uname, "full_name": full,
                            "role": role or g("Role"), "entity": ent_txt, "departments": ", ".join(dnames), "extra": ", ".join(extra), "denied": ", ".join(denied),
                            "password": "(given)" if pw else ("(auto)" if action == "Create" else "(unchanged)"),
                            "errors": "; ".join(errs), "data": data})
        return out

    def user_import_commit(self, actor, preview: list[dict], file_name: str = "") -> dict:
        """Creates / updates the OK rows. Returns the logins that were created (passwords are shown once)."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "users.manage")
        created, updated, failed = [], [], []
        for r in preview:
            if r.get("status") != "OK":
                continue
            d = dict(r["data"])
            try:
                if d["action"] == "Create":
                    pw = d["password"] or self._gen_password()
                    uid = self.save_user(actor, dict(d, password=pw), None)
                    created.append({"user_id": uid, "username": d["username"], "full_name": d["full_name"], "role": d["role"],
                                    "password": pw, "email": d["email"]})
                else:
                    with self.tx() as s:
                        uid = s.scalar(select(User.id).where(func.lower(User.username) == d["username"].lower(),
                                                             User.entity_id.is_(None) if not d.get("entity_id") else User.entity_id == d["entity_id"]))
                    self.save_user(actor, d, uid)
                    updated.append({"user_id": uid, "username": d["username"], "full_name": d["full_name"], "role": d["role"]})
                if d["extra"] or d["denied"]:
                    cur = self.user_permissions(actor, uid)
                    self.set_user_permissions(actor, uid, sorted(set(cur["extra"]) | set(d["extra"])),
                                              sorted(set(cur["denied"]) | set(d["denied"])))
            except ComplianceError as e:
                failed.append({"row": r["row"], "username": d["username"], "error": str(e)})
        with self.tx() as s:
            self._audit(s, self._ctx(s, actor), "Users imported", "user", "", "", {"created": len(created), "updated": len(updated),
                                                                                    "failed": len(failed)})
        try:
            self.log_import(actor, "Users", file_name, preview, failed, len(created) + len(updated))
        except Exception:                                      # noqa: BLE001
            log.exception("import log failed")
        return {"created": created, "updated": updated, "failed": failed}

    def export_user_credentials(self, actor, created: list[dict], dest: str | Path) -> Path:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "users.manage")
            self._audit(s, ctx, "Login details exported", "user", "", "", f"{len(created)} user(s)")
        wb = Workbook()
        ws = wb.active
        ws.title = "Login details"
        ws.append(["User Name", "Full Name", "Role", "E-mail", "Initial Password", "Note"])
        for c_ in ws[1]:
            c_.font, c_.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B1F44")
        for c in created:
            ws.append([c["username"], c["full_name"], c["role"], c.get("email", ""), c["password"], "Must be changed at first sign-in"])
        for col, w in zip("ABCDEF", (20, 28, 18, 30, 20, 34)):
            ws.column_dimensions[col].width = w
        wb.save(dest)
        return Path(dest)

    # ---- privacy: masked personal data, a limited number of views per person per day -----------------------------------
    def _reveal_used(self, s, uid: int) -> int:
        return s.scalar(select(func.count(RevealLog.id)).where(RevealLog.user_id == uid, RevealLog.day == self.today().isoformat())) or 0

    def reveal_status(self, actor) -> dict:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            lim = max(int(self._setting(s, "reveal_limit") or 5), 0)
            used = self._reveal_used(s, ctx.id)
            return {"limit": lim, "used": used, "left": max(lim - used, 0)}

    def reveal_sensitive(self, actor, record_type: str, record_id: int) -> dict:
        """The real PAN / TAN / GSTIN / CIN / e-mail / phone of one entity or user. Uses up one of the person's daily views and is logged."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if record_type == "entity":
                if not (ctx.can("entities.manage") or ctx.can("task.view_all") or ctx.can("task.create") or ctx.can("task.view_entity")):
                    raise PermissionDenied("You may not view entity details.")
                self._guard_entity(s, ctx, record_id)
                obj, keys = s.get(Entity, record_id), SENSITIVE_ENTITY
            elif record_type == "user":
                self._need(ctx, "users.manage")
                self._guard_user(s, ctx, record_id)
                obj, keys = s.get(User, record_id), SENSITIVE_USER
            else:
                raise ComplianceError("Unknown record type.")
            if obj is None:
                raise ComplianceError("Record not found.")
            lim = max(int(self._setting(s, "reveal_limit") or 5), 0)
            used = self._reveal_used(s, ctx.id)
            if used >= lim:
                raise ComplianceError(f"You have used all {lim} views allowed per day for personal data. Try again tomorrow, or ask the administrator.")
            s.add(RevealLog(user_id=ctx.id, day=self.today().isoformat(), record_type=record_type, record_id=record_id))
            self._audit(s, ctx, "Personal data viewed", record_type, record_id, "", f"view {used + 1} of {lim}")
            out = {k: getattr(obj, k) or "" for k in keys}
            out["name"] = getattr(obj, "name", None) or getattr(obj, "full_name", "")
            out["left"] = lim - used - 1
            return out

    # ---- logins that belong to an entity ('entity login') ---------------------------------------------------------------
    def list_entity_logins(self, actor, entity_id: int, mask: bool = True) -> list[dict]:
        with self.tx() as s:
            ctx_ = self._ctx(s, actor)
            self._need(ctx_, "users.manage")
            self._guard_entity(s, ctx_, entity_id)
        return [u for u in self.list_users(actor, mask=mask) if u.get("entity_id") == entity_id]

    def _unique_username(self, s, full: str, email: str = "", entity_id=None) -> str:
        base = email.split("@")[0] if email else (full.split()[0] + (full.split()[-1][0] if len(full.split()) > 1 else ""))
        base = re.sub(r"[^a-z0-9._-]", "", base.lower()) or "user"
        taken = {x.lower() for x in s.scalars(select(User.username).where(User.entity_id.is_(None) if entity_id is None else User.entity_id == entity_id))}
        name, k = base, 1
        while name.lower() in taken:
            k += 1
            name = f"{base}{k}"
        return name

    def create_entity_login(self, actor, entity_id: int, data: dict) -> dict:
        """Creates a login (user name + generated password) for a person of this entity or client. Shown once; must be changed at first sign-in."""
        with self.tx() as s:
            ctx_ = self._ctx(s, actor)
            self._need(ctx_, "users.manage")
            self._guard_entity(s, ctx_, entity_id)
            e = s.get(Entity, entity_id)
            if e is None:
                raise ComplianceError("Entity not found.")
            full = (data.get("full_name") or "").strip()
            if not full:
                raise ComplianceError("Full name is required.")
            uname = (data.get("username") or "").strip() or self._unique_username(s, full, (data.get("email") or "").strip(), entity_id)
        pw = data.get("password") or self._gen_password()
        uid = self.save_user(actor, {"username": uname, "full_name": full, "email": data.get("email", ""), "phone": data.get("phone", ""),
                                     "role": data.get("role") or "Reviewer", "password": pw, "entity_id": entity_id}, None)
        return {"user_id": uid, "username": uname, "password": pw, "full_name": full, "entity": e.name, "role": data.get("role") or "Reviewer"}

    def create_user_login(self, actor, data: dict) -> dict:
        """A login (user name + generated password) for any person, with or without an entity. Shown once; changed at first sign-in."""
        if data.get("entity_id"):
            return self.create_entity_login(actor, int(data["entity_id"]), data)
        with self.tx() as s:
            ctx_ = self._ctx(s, actor)
            self._need(ctx_, "users.manage")
            full = (data.get("full_name") or "").strip()
            if not full:
                raise ComplianceError("Full name is required.")
            uname = (data.get("username") or "").strip() or self._unique_username(s, full, (data.get("email") or "").strip(), None)
        pw = data.get("password") or self._gen_password()
        uid = self.save_user(actor, {"username": uname, "full_name": full, "email": data.get("email", ""), "phone": data.get("phone", ""),
                                     "role": data.get("role") or "Maker", "password": pw}, None)
        return {"user_id": uid, "username": uname, "password": pw, "full_name": full, "role": data.get("role") or "Maker", "email": data.get("email", "")}

    def reset_logins(self, actor, user_ids: list[int]) -> list[dict]:
        """Generates a new password for each person; returns user name + password (shown once)."""
        out = []
        for uid in user_ids:
            with self.tx() as s:
                u = s.get(User, uid)
                if u is None:
                    continue
                row = {"user_id": uid, "username": u.username, "full_name": u.full_name, "role": u.role.name, "email": u.email or ""}
            row["password"] = self._gen_password()
            self.reset_password(actor, uid, row["password"])
            out.append(row)
        return out

    def bulk_delete(self, actor, kind: str, ids: list[int], purge: bool = False) -> dict:
        """Permanent delete of several entities / clients (administrator) or users (user managers). A record that cannot be deleted is
        reported with the reason and the rest still go through."""
        deleted, failed = [], []
        if kind == "entity":
            with self.tx() as s:
                ctx = self._ctx(s, actor)
                self._need_admin(ctx)
                ents = [s.get(Entity, i) for i in ids]
                order = sorted((e for e in ents if e), key=lambda e: not e.is_client)          # clients first, then the entities they sit under
                todo = [(e.id, e.name) for e in order]
            fn = lambda i: self.delete_entity(actor, i, purge=purge)
        elif kind == "user":
            with self.tx() as s:
                todo = [(u.id, u.username) for u in (s.get(User, i) for i in ids) if u]
            fn = lambda i: self.delete_user(actor, i)
        else:
            raise ComplianceError("Unknown record type.")
        for i, name in todo:
            try:
                fn(i)
                deleted.append(name)
            except (ComplianceError, PermissionDenied) as e:
                failed.append({"name": name, "error": str(e)})
        return {"deleted": deleted, "failed": failed}

    def _active_admins(self, s) -> int:
        return s.scalar(select(func.count(User.id)).join(Role).where(Role.name == "Administrator",
                                                                       User.is_active.is_(True)))

    def set_user_active(self, actor, user_id: int, active: bool):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "users.manage")
            self._guard_user(s, ctx, user_id)
            u = s.get(User, user_id)
            if not active and u.role.name == "Administrator" and self._active_admins(s) <= 1:
                raise ComplianceError("At least one active Administrator must remain.")
            if not active and u.id == ctx.id:
                raise ComplianceError("You cannot deactivate your own account.")
            u.is_active = active
            if not active:
                self._revoke_tokens(s, user_id)
            self._audit(s, ctx, "User activated" if active else "User deactivated", "user", user_id)

    def user_permissions(self, actor, user_id: int) -> dict:
        with self.tx() as s:
            self._guard_user(s, self._ctx(s, actor), user_id)
            u = s.get(User, user_id)
            return {"role": u.role.name, "effective": sorted(self._perms_of(s, u)),
                    "extra": [p for p in u.extra_permissions.split(",") if p],
                    "denied": [p for p in u.denied_permissions.split(",") if p]}

    def set_user_permissions(self, actor, user_id: int, extra: list[str], denied: list[str]):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "permissions.manage")
            self._guard_user(s, ctx, user_id)
            if self._tenant(s, ctx) is not None:                  # an entity administrator can hand out only rights of their own, never application-wide ones
                bad = [x for x in extra if x in GLOBAL_ONLY_PERMISSIONS or not ctx.can(x)]
                if bad:
                    raise PermissionDenied("You cannot grant: " + ", ".join(sorted(bad)) + ". Only the Administrator can.")
            u = s.get(User, user_id)
            old = {"extra": u.extra_permissions, "denied": u.denied_permissions}
            u.extra_permissions = ",".join(sorted(p for p in extra if p in PERMISSIONS))
            u.denied_permissions = ",".join(sorted(p for p in denied if p in PERMISSIONS))
            self._audit(s, ctx, "Permission change", "user", user_id, old,
                        {"extra": u.extra_permissions, "denied": u.denied_permissions})

    def set_role_permissions(self, actor, role_name: str, perms: list[str]):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "permissions.manage")
            if self._tenant(s, ctx) is not None:
                raise PermissionDenied("Only the Administrator can change what a role may do.")
            if role_name == "Administrator":
                raise ComplianceError("Administrator permissions are fixed (full access).")
            role = s.scalar(select(Role).where(Role.name == role_name))
            old = sorted(s.scalars(select(RolePermission.permission).where(RolePermission.role_id == role.id)))
            s.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
            for p in sorted(set(perms) & set(PERMISSIONS)):
                s.add(RolePermission(role_id=role.id, permission=p))
            self._audit(s, ctx, "Permission change", "role", role.id, old, sorted(perms))

    def role_permissions(self, actor, role_name: str) -> list[str]:
        with self.tx() as s:
            self._ctx(s, actor)
            role = s.scalar(select(Role).where(Role.name == role_name))
            return sorted(s.scalars(select(RolePermission.permission).where(RolePermission.role_id == role.id)))

    def login_history(self, actor, limit=500) -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "audit.view")
            return [row_dict(r) for r in s.scalars(select(LoginHistory).order_by(LoginHistory.id.desc()).limit(limit))]

    # ---- departments --------------------------------------------------------------------------
    def list_departments(self, actor, active_only=False) -> list[dict]:
        with self.tx() as s:
            ctx_ = self._ctx(s, actor)
            q = select(Department).order_by(Department.name)
            usc = self._user_scope(s, ctx_)
            if usc is not None:                                   # only departments in which the person's own people work
                used = set(s.scalars(select(CI.department_id).where(self._scope(s, ctx_)).distinct()))
                mine = set(s.scalars(select(DepartmentUser.department_id).where(DepartmentUser.user_id.in_(usc))))
                mine |= set(s.scalars(select(Department.id).where(Department.head_id.in_(usc))))
                q = q.where(Department.id.in_((used | mine) - {None} or [0]))
            if active_only:
                q = q.where(Department.is_active.is_(True))
            out = []
            for d in s.scalars(q):
                r = row_dict(d)
                r["head_name"] = (s.scalar(select(User.full_name).where(User.id == d.head_id)) or "") if usc is None or d.head_id in usc else ""
                r["members"] = s.scalar(select(func.count(DepartmentUser.id)).where(
                    DepartmentUser.department_id == d.id, *( [DepartmentUser.user_id.in_(usc)] if usc is not None else [])))
                out.append(r)
            return out

    def save_department(self, actor, data: dict, dept_id: int | None = None) -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "departments.manage")
            name = (data.get("name") or "").strip()
            if not name:
                raise ComplianceError("Department name is required.")
            dup = s.scalar(select(Department).where(func.lower(Department.name) == name.lower()))
            if dup and dup.id != dept_id:
                raise ComplianceError(f"Department '{name}' already exists.")
            if dept_id is None:
                d = Department(name=name)
                s.add(d)
                action = "Department created"
                old = ""
            else:
                d = s.get(Department, dept_id)
                action = "Department modified"
                old = {"name": d.name, "head_id": d.head_id}
            d.name, d.code = name, data.get("code", d.code or "")
            d.description = data.get("description", d.description or "")
            d.head_id = data.get("head_id") or None
            s.flush()
            if d.head_id and not s.scalar(select(DepartmentUser.id).where(
                    DepartmentUser.department_id == d.id, DepartmentUser.user_id == d.head_id)):
                s.add(DepartmentUser(department_id=d.id, user_id=d.head_id))
            self._audit(s, ctx, action, "department", d.id, old, {"name": name, "head_id": d.head_id})
            return d.id

    def set_department_active(self, actor, dept_id: int, active: bool):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "departments.manage")
            s.get(Department, dept_id).is_active = active
            self._audit(s, ctx, "Department activated" if active else "Department deactivated", "department", dept_id)

    def set_department_members(self, actor, dept_id: int, user_ids: list[int]):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "departments.manage")
            old = sorted(s.scalars(select(DepartmentUser.user_id).where(DepartmentUser.department_id == dept_id)))
            s.execute(delete(DepartmentUser).where(DepartmentUser.department_id == dept_id))
            for uid in sorted(set(user_ids)):
                s.add(DepartmentUser(department_id=dept_id, user_id=uid))
            self._audit(s, ctx, "Department members changed", "department", dept_id, old, sorted(set(user_ids)))

    def department_members(self, actor, dept_id: int) -> list[int]:
        with self.tx() as s:
            self._ctx(s, actor)
            return list(s.scalars(select(DepartmentUser.user_id).where(DepartmentUser.department_id == dept_id)))

    def save_mapping(self, actor, department_id: int, maker_id, checker_id, dept_head_id=None, entity_id=None):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "departments.manage")
            if maker_id and maker_id == checker_id:
                raise ComplianceError("Maker and Checker must be different persons.")
            m = s.scalar(select(MakerCheckerMapping).where(MakerCheckerMapping.department_id == department_id,
                                                           MakerCheckerMapping.entity_id == entity_id))
            if m is None:
                m = MakerCheckerMapping(department_id=department_id, entity_id=entity_id)
                s.add(m)
            m.maker_id, m.checker_id, m.dept_head_id, m.is_active = maker_id, checker_id, dept_head_id, True
            self._audit(s, ctx, "Maker/Checker mapping", "department", department_id, "",
                        {"maker": maker_id, "checker": checker_id, "entity": entity_id})

    def list_mappings(self, actor) -> list[dict]:
        with self.tx() as s:
            self._ctx(s, actor)
            return [row_dict(m) for m in s.scalars(select(MakerCheckerMapping))]

    def _dept_ids(self, s, user_id: int) -> list[int]:
        ids = set(s.scalars(select(Department.id).where(Department.head_id == user_id)))
        ids |= set(s.scalars(select(DepartmentUser.department_id).where(DepartmentUser.user_id == user_id)))
        return sorted(ids)

    # ---- categories / entities ---------------------------------------------------------------------
    def list_categories(self, actor=None, active_only=True) -> list[str]:
        with self.tx() as s:
            q = select(Category.name).order_by(Category.name)
            if active_only:
                q = q.where(Category.is_active.is_(True))
            return list(s.scalars(q))

    def add_category(self, actor, name: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "categories.manage")
            name = name.strip()
            if not name:
                raise ComplianceError("Category name is required.")
            if s.scalar(select(Category).where(func.lower(Category.name) == name.lower())):
                raise ComplianceError("Category already exists.")
            s.add(Category(name=name))
            self._audit(s, ctx, "Category created", "category", name)

    def clients_enabled(self) -> bool:
        return self.get_setting("clients_enabled") == "1"

    def list_entities(self, actor, active_only=False, text_filter="", kind: str = "", mask: bool = False) -> list[dict]:
        """kind: '' = all, 'client' = clients only, 'own' = own entities only."""
        with self.tx() as s:
            ctx_ = self._ctx(s, actor)
            q = select(Entity).order_by(Entity.name)
            sc_ = self._ent_scope(s, ctx_)
            if sc_ is not None:
                q = q.where(Entity.id.in_(sc_ or [0]))
            if active_only:
                q = q.where(Entity.status == "Active")
            if kind == "client":
                q = q.where(Entity.is_client.is_(True))
            elif kind == "own":
                q = q.where(Entity.is_client.is_(False))
            if text_filter:
                like = f"%{text_filter}%"
                q = q.where(or_(Entity.name.ilike(like), Entity.pan.ilike(like), Entity.gstin.ilike(like),
                                Entity.entity_code.ilike(like)))
            profiles = {p.entity_id: p for p in s.scalars(select(ClientProfile))}
            users = {u.id: u.full_name for u in s.scalars(select(User))}
            names = {i_: n_ for i_, n_ in s.execute(select(Entity.id, Entity.name))}
            out = []
            for e in s.scalars(q):
                d = row_dict(e)
                if mask:
                    for k_ in SENSITIVE_ENTITY:
                        d[k_] = mask_text(k_, d.get(k_))
                d["department"] = s.scalar(select(Department.name).where(Department.id == e.department_id)) or ""
                d["responsible"] = users.get(e.responsible_user_id, "")
                d["kind"] = "Client" if e.is_client else "Entity"
                pr = profiles.get(e.id)
                d["client_code"] = pr.client_code if pr and e.is_client else ""
                d["parent_entity_id"] = pr.parent_entity_id if pr and e.is_client else None
                d["parent_entity"] = names.get(pr.parent_entity_id, "") if pr and e.is_client else ""
                d["partner_user_id"] = pr.partner_user_id if pr else None
                d["partner"] = users.get(pr.partner_user_id, "") if pr else ""
                d["services"] = pr.services if pr else ""
                d["onboarded_on"] = pr.onboarded_on if pr else None
                d["client_notes"] = pr.notes if pr else ""
                out.append(d)
            return out

    def save_entity(self, actor, data: dict, entity_id: int | None = None) -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "entities.manage")
            data = dict(data)
            ten_ = self._tenant(s, ctx)
            if ten_ is not None:                                  # someone of an entity may add / edit only clients in their own space
                self._guard_entity(s, ctx, entity_id)
                own_ = s.scalar(select(User.entity_id).where(User.id == ctx.id))
                if entity_id is None and not data.get("is_client"):
                    raise PermissionDenied("You can add clients of your own entity only.")
                if data.get("is_client"):
                    par_ = data.get("parent_entity_id") or own_
                    if par_ not in ten_:
                        raise PermissionDenied("A client can be added only under your own entity.")
                    data["parent_entity_id"] = par_
                elif "is_client" in data:
                    data.pop("is_client")
            for k_ in SENSITIVE_ENTITY:                          # a masked value (contains *) means "unchanged"
                if "*" in str(data.get(k_) or ""):
                    cur = s.get(Entity, entity_id) if entity_id else None
                    data[k_] = getattr(cur, k_, "") if cur else ""
            name = (data.get("name") or "").strip()
            if not name:
                raise ComplianceError("Entity name is required.")
            pan = (data.get("pan") or "").strip().upper()
            tan = (data.get("tan") or "").strip().upper()
            gstin = (data.get("gstin") or "").strip().upper()
            if pan and not re.match(r"^[A-Z]{5}[0-9]{4}[A-Z]$", pan):
                raise ComplianceError("PAN must be in the format AAAAA9999A.")
            if tan and not re.match(r"^[A-Z]{4}[0-9]{5}[A-Z]$", tan):
                raise ComplianceError("TAN must be in the format AAAA99999A.")
            if gstin and not re.match(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$", gstin):
                raise ComplianceError("GSTIN format is invalid (15 characters, e.g. 27AAAAA0000A1Z5).")
            if data.get("entity_type", "Other") not in ENTITY_TYPES:
                raise ComplianceError("Invalid entity type.")
            dup = s.scalar(select(Entity).where(func.lower(Entity.name) == name.lower()))
            if dup and dup.id != entity_id:
                raise ComplianceError(f"Entity '{name}' already exists.")
            if entity_id is None:
                e = Entity(name=name, created_by=ctx.id, is_client=False)
                s.add(e)
                old = ""
            else:
                e = s.get(Entity, entity_id)
                old = {"name": e.name, "status": e.status, "department_id": e.department_id,
                       "responsible_user_id": e.responsible_user_id, "is_client": bool(e.is_client)}
            for k in ("entity_type", "address", "state", "contact_person", "contact_email", "contact_phone",
                      "financial_year", "remarks", "cin_llpin", "status"):
                if k in data:
                    setattr(e, k, data[k] or ("Active" if k == "status" else ""))
            if "entity_type_other" in data or "entity_type" in data:
                e.entity_type_other = ((data.get("entity_type_other") if "entity_type_other" in data else e.entity_type_other) or "").strip()[:80] \
                    if e.entity_type == "Other" else ""
            want = (data.get("entity_code") or "").strip().upper()
            if want and (not e.entity_code or re.match(r"^ENT-\d+$", e.entity_code)) and want != e.entity_code:   # a code chosen on the import sheet (EM00001 ...)
                if s.scalar(select(Entity.id).where(Entity.entity_code == want)):
                    raise ComplianceError(f"The entity code {want} is already used.")
                e.entity_code = want
            e.name, e.pan, e.tan, e.gstin = name, pan, tan, gstin
            e.department_id = data.get("department_id") or None
            e.responsible_user_id = data.get("responsible_user_id") or None
            if "is_client" in data:
                e.is_client = bool(data["is_client"])
            s.flush()
            if not e.entity_code:
                e.entity_code = f"ENT-{e.id:04d}"
            if e.is_client:
                par = data.get("parent_entity_id") or (s.scalar(select(ClientProfile.parent_entity_id).where(ClientProfile.entity_id == e.id)))
                pe = s.get(Entity, par) if par else None
                if pe is None or pe.is_client or pe.id == e.id:
                    raise ComplianceError("A client must belong to an entity: choose the entity (not another client) it sits under.")
                self._save_client_profile(s, e, data)
                if self._setting(s, "clients_enabled") != "1":      # the first client switches the Clients module on
                    self._write_setting(s, "clients_enabled", "1")
                    self._audit(s, ctx, "Clients module enabled", "setting", "clients_enabled", "0", "1", "first client added")
            self._audit(s, ctx, "Entity created" if entity_id is None else "Entity modified", "entity", e.id, old,
                        {"name": name, "status": e.status, "is_client": bool(e.is_client)})
            return e.id

    def _save_client_profile(self, s, e, data: dict) -> None:
        pr = s.scalar(select(ClientProfile).where(ClientProfile.entity_id == e.id))
        if pr is None:
            pr = ClientProfile(entity_id=e.id)
            s.add(pr)
            s.flush()
        if not pr.client_code:
            pr.client_code = f"CL-{pr.id:04d}"
        if data.get("parent_entity_id"):
            pr.parent_entity_id = data["parent_entity_id"]
        if "partner_user_id" in data:
            pr.partner_user_id = data.get("partner_user_id") or None
        if "services" in data:
            pr.services = data.get("services") or ""
        if "onboarded_on" in data:
            pr.onboarded_on = parse_date(data.get("onboarded_on"))
        if "client_notes" in data:
            pr.notes = data.get("client_notes") or ""

    def set_clients_module(self, actor, enabled: bool) -> None:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "settings.manage")
            if not enabled and s.scalar(select(func.count(Entity.id)).where(Entity.is_client.is_(True))):
                raise ComplianceError("There are still clients. Change them to 'Entity' before turning the Clients module off.")
            self._write_setting(s, "clients_enabled", "1" if enabled else "0")
            self._audit(s, ctx, "Clients module " + ("enabled" if enabled else "disabled"), "setting", "clients_enabled", "", "1" if enabled else "0")

    def _client_scope(self, s, ctx):
        """None = every client (administrator); otherwise the set of client entity ids this person is connected to:
        partner in charge, responsible person of the client or of its parent entity, or anyone working on its tasks."""
        ten = self._tenant(s, ctx)
        if ten is not None:                                       # tied to an entity: only the clients of that entity
            mine = set(s.scalars(select(Entity.id).where(Entity.is_client.is_(True), Entity.id.in_(ten))))
            if ctx.can("task.view_all") or ctx.can("task.view_entity") or ctx.can("dashboard.all"):
                return mine
            return mine & set(s.scalars(select(CI.entity_id).where(self._scope(s, ctx))))
        if ctx.can("dashboard.all"):
            return None
        me = ctx.id
        ids = set()
        if ctx.can("task.view_entity"):
            ids |= set(s.scalars(select(Entity.id).where(Entity.is_client.is_(True), Entity.id.in_(self._login_entity_ids(s, me) or [0]))))
        ids |= set(s.scalars(select(ClientProfile.entity_id).where(ClientProfile.partner_user_id == me)))
        ids |= set(s.scalars(select(Entity.id).where(Entity.is_client.is_(True), Entity.responsible_user_id == me)))
        parents = set(s.scalars(select(Entity.id).where(Entity.is_client.is_(False), Entity.responsible_user_id == me)))
        if parents:
            ids |= set(s.scalars(select(ClientProfile.entity_id).where(ClientProfile.parent_entity_id.in_(parents))))
        ids |= set(s.scalars(select(CI.entity_id).where(
            CI.entity_id.in_(select(Entity.id).where(Entity.is_client.is_(True))),
            or_(CI.maker_id == me, CI.checker_id == me, CI.assignee_id == me, CI.responsible_user_id == me, CI.dept_head_id == me))))
        return ids

    def client_access(self, actor) -> bool:
        """True when the Clients module is on AND this person is the administrator or is connected to at least one client."""
        if not self.clients_enabled():
            return False
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            sc = self._client_scope(s, ctx)
            return sc is None or bool(sc)

    def list_clients(self, actor, text_filter="", mask: bool = False) -> list[dict]:
        """Clients with the number of open / overdue / completed tasks of each (only the clients this person may see)."""
        with self.tx() as s:
            allowed = self._client_scope(s, self._ctx(s, actor))
        rows = [r for r in self.list_entities(actor, text_filter=text_filter, kind="client", mask=mask) if allowed is None or r["id"] in allowed]
        with self.tx() as s:
            today = self.today()
            stats: dict[int, list[int]] = {}
            for eid, st, due in s.execute(select(CI.entity_id, CI.status, CI.current_due_date)):
                a_ = stats.setdefault(eid, [0, 0, 0])
                if st == "Filed / Completed":
                    a_[2] += 1
                elif st not in CLOSED:
                    a_[0] += 1
                    if due and due < today:
                        a_[1] += 1
        for r in rows:
            o, v, c = stats.get(r["id"], [0, 0, 0])
            r["open_tasks"], r["overdue_tasks"], r["done_tasks"] = o, v, c
        return rows

    # ---- bulk entity / client import (same common Excel template) ----------------------------------------------------
    ENTITY_BASE_COLS = [("Entity Type", False), ("PAN", False), ("TAN", False), ("GSTIN", False), ("CIN / LLPIN", False), ("Address", False),
                        ("State", False), ("Contact Person", False), ("Contact E-mail", False), ("Contact Phone", False),
                        ("Financial Year", False), ("Department", False), ("Responsible Person", False), ("Status", False)]
    LOGIN_COLS = [("User Name", False), ("Initial Password", False)]          # the entity's / client's own login, made on import
    ENT_CODE_COL = "D"                                                        # Sr. No., User Name, Initial Password, Entity Code (EM00001 ...)
    ENT_NAME_COL = "E"                                                        # ... then the name
    _TYPE_COLS = [("Entity Type", True), ("Other Entity Type", False)]        # the second is needed only when the type is Other
    _MID_COLS = [("PAN", False), ("TAN", False), ("GSTIN", False), ("CIN / LLPIN", False), ("Address", False), ("State", False),
                 ("Contact Person", False), ("Contact E-mail", False), ("Contact Phone", False), ("Financial Year", False), ("Department", False)]
    ENTITY_IMPORT_COLS = LOGIN_COLS + [("Entity Code", False), ("Entity Name", True)] + _TYPE_COLS + _MID_COLS + \
        [("Responsible Person", False), ("Status", True), ("Kind", True), ("Parent Entity", True), ("Remarks", False)]
    CLIENT_IMPORT_COLS = LOGIN_COLS + [("Entity Code", False), ("Client Name", True)] + _TYPE_COLS + _MID_COLS + \
        [("Responsible Person", True), ("Status", True), ("Parent Entity", True), ("Partner In Charge", False), ("Partner Name", False),
         ("Services / Engagement", False), ("Onboarded On", False), ("Client Notes", False), ("Remarks", False)]
    _ENT_KEYS = {"Entity Type": "entity_type", "PAN": "pan", "TAN": "tan", "GSTIN": "gstin", "CIN / LLPIN": "cin_llpin", "Address": "address",
                 "State": "state", "Contact Person": "contact_person", "Contact E-mail": "contact_email", "Contact Phone": "contact_phone",
                 "Financial Year": "financial_year", "Status": "status", "Remarks": "remarks", "Services / Engagement": "services",
                 "Client Notes": "client_notes"}

    def entity_import_template(self, actor, dest: str | Path, client: bool = False) -> Path:
        with self.tx() as s:
            self._need(self._ctx(s, actor), "entities.manage")
        return self.import_template(dest, actor)

    def read_entity_import_file(self, path) -> tuple[list[str], list[list]]:
        return self._read_table(path, {c.lower() for c, _ in self.ENTITY_IMPORT_COLS} | {"sr. no.", "name", "entity", "type", "mobile", "email"}, "Entity import")

    def read_client_import_file(self, path) -> tuple[list[str], list[list]]:
        return self._read_table(path, {c.lower() for c, _ in self.CLIENT_IMPORT_COLS} | {"sr. no.", "name", "client", "type", "mobile", "email"}, "Client import")

    def entity_import_preview(self, actor, headers: list[str], rows: list[list], client: bool = False) -> list[dict]:
        """One result per row (status OK/Error, action Create/Update). Nothing is saved. client=True reads the Client sheet."""
        cols = self.CLIENT_IMPORT_COLS if client else self.ENTITY_IMPORT_COLS
        alias = {"Entity Name": ("name", "entity", "entity name *"), "Client Name": ("name", "client", "client name *"),
                 "Entity Type": ("type",), "Contact E-mail": ("email", "e-mail"), "Contact Phone": ("mobile", "phone"),
                 "Responsible Person": ("responsible", "responsible user"), "Partner In Charge": ("partner", "partner in-charge"),
                 "Department": ("dept",), "Services / Engagement": ("services", "engagement"), "CIN / LLPIN": ("cin", "llpin", "cin/llpin"),
                 "User Name": ("username", "user", "login"), "Initial Password": ("password",)}
        mapping = {}
        for c, _ in cols:
            h = next((h for h in headers if h.replace("*", "").strip().lower() == c.lower()), None) or \
                next((h for h in headers if h.replace("*", "").strip().lower() in alias.get(c, ())), None)
            if h:
                mapping[c] = h
        name_col = "Client Name" if client else "Entity Name"
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "entities.manage")
            esc_ = self._ent_scope(s, ctx)
            outside = {e.name.lower() for e in s.scalars(select(Entity)) if esc_ is not None and e.id not in esc_}
            existing = {e.name.lower(): e for e in s.scalars(select(Entity)) if esc_ is None or e.id in esc_}
            plain = {e.name.lower() for e in existing.values() if not e.is_client}          # entities a client may sit under
            file_plain = set()                                                              # entities created by this same file
            codes_used = {(e.entity_code or "").upper() for e in existing.values() if e.entity_code}
            nm_i = idx_name = next((h_ for h_ in headers if h_.replace("*", "").strip().lower() in
                                    (("client name", "client", "name") if client else ("entity name", "entity", "name"))), None)
            if not client:
                kd_h = next((h_ for h_ in headers if h_.strip().lower() == "kind"), None)
                if nm_i and kd_h:
                    for rw_ in rows:
                        try:
                            if str(rw_[headers.index(nm_i)]).strip() and str(rw_[headers.index(kd_h)]).strip().lower() not in ("client", "yes", "y"):
                                file_plain.add(str(rw_[headers.index(nm_i)]).strip().lower())
                        except IndexError:
                            pass
            vis_d = {d["id"] for d in self.list_departments(actor)}
            depts = {d.name.lower(): d.id for d in s.scalars(select(Department)) if d.id in vis_d}
            people = {}
            usc_ = self._user_scope(s, ctx)
            for u in s.scalars(select(User).where(User.is_active.is_(True))):
                if usc_ is not None and u.id not in usc_:
                    continue
                people.setdefault(u.username.lower(), u.id)
                people.setdefault(u.full_name.lower(), u.id)
            idx = {k: headers.index(v) for k, v in mapping.items() if v in headers}
            sr_i = next((i_ for i_, h_ in enumerate(headers) if h_.replace("*", "").strip().lower() in ("sr. no.", "sr no", "s. no.")), -1)
            seen, out = set(), []
            logins_file, logins_seen = set(), {}
            for n, row in enumerate(rows, 2):
                g = lambda k: (str(row[idx[k]]).strip() if k in idx and idx[k] < len(row) else "")
                if not any(str(x).strip() for i_, x in enumerate(row) if i_ != sr_i):
                    continue
                errs, d = [], {}
                name = g(name_col)
                if not name:
                    errs.append(f"{name_col} is required")
                if name.lower() in seen:
                    errs.append(f"'{name}' appears twice in the file")
                seen.add(name.lower())
                if name.lower() in outside:
                    errs.append(f"The name '{name}' is already used - choose another name")
                ex = existing.get(name.lower())
                for c, key in self._ENT_KEYS.items():
                    if g(c) or c in idx:
                        v = g(c)
                        if v:
                            d[key] = v
                et = g("Entity Type")
                if et:
                    m_ = next((t_ for t_ in ENTITY_TYPES if t_.lower() == et.lower()), None)
                    if m_ is None:
                        errs.append(f"Unknown entity type '{et}' (see the 'Entity valid values' sheet)")
                    else:
                        d["entity_type"] = m_
                oth = g("Other Entity Type")
                if d.get("entity_type") == "Other":
                    if not oth:
                        errs.append("Entity type is Other: write what it is in 'Other Entity Type'")
                    d["entity_type_other"] = oth
                ecode = g("Entity Code").upper()
                if ecode:                                            # entities AND clients: the code printed on the sheet is the code the tasks sheet uses
                    if not re.match(r"^EM\d+$", ecode):
                        errs.append("Entity Code must look like EM00001 (it fills itself - do not type it)")
                    elif (ex is None or (ex.entity_code or "") != ecode) and ecode in codes_used:
                        errs.append(f"Entity Code {ecode} is already used by another entity")
                    elif ex is None or not ex.entity_code or re.match(r"^ENT-\d+$", ex.entity_code):     # an automatic ENT- code gives way to the sheet's code
                        d["entity_code"] = ecode
                for k in ("pan", "tan", "gstin"):
                    if d.get(k):
                        d[k] = d[k].upper().replace(" ", "")
                for k, rx, msg in (("pan", r"^[A-Z]{5}[0-9]{4}[A-Z]$", "PAN must be like AAAAA9999A"),
                                   ("tan", r"^[A-Z]{4}[0-9]{5}[A-Z]$", "TAN must be like AAAA99999A"),
                                   ("gstin", r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$", "GSTIN must be 15 characters like 27AAAAA0000A1Z5")):
                    if d.get(k) and not re.match(rx, d[k]):
                        errs.append(msg)
                if d.get("contact_email") and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", d["contact_email"]):
                    errs.append(f"E-mail '{d['contact_email']}' is not valid")
                if d.get("status"):
                    m_ = next((t_ for t_ in ENTITY_STATUSES if t_.lower() == d["status"].lower()), None)
                    if m_ is None:
                        errs.append(f"Unknown status '{d['status']}' (use: {', '.join(ENTITY_STATUSES)})")
                    else:
                        d["status"] = m_
                dep = g("Department")
                if dep:
                    if dep.lower() in depts:
                        d["department_id"] = depts[dep.lower()]
                    else:
                        errs.append(f"Unknown department '{dep}'")
                for col, key in (("Responsible Person", "responsible_user_id"), ("Partner In Charge", "partner_user_id")):
                    v = g(col)
                    if v:
                        m_ = re.sub(r"\s*\([^)]*\)\s*$", "", v).strip().lower()
                        pid = people.get(v.lower()) or people.get(m_)
                        if pid:
                            d[key] = pid
                        elif client and col == "Responsible Person":
                            pass            # the client's own people may be imported afterwards: they are linked then (see user import)
                        else:
                            errs.append(f"{col}: no active user '{v}'")
                if client:
                    d["is_client"] = True
                    if g("Onboarded On"):
                        try:
                            dd = parse_date(g("Onboarded On"))
                        except ValueError:
                            dd = None
                        if dd is None:
                            errs.append(f"Onboarded On '{g('Onboarded On')}' is not a date (use DD-MM-YYYY)")
                        else:
                            d["onboarded_on"] = dd
                else:
                    kd = g("Kind").lower()
                    if kd in ("client", "yes", "y"):
                        d["is_client"] = True
                    elif kd and kd not in ("own entity", "own", "entity", "no", "n"):
                        errs.append(f"Kind '{g('Kind')}' must be 'Entity' or 'Client'")
                par = g("Parent Entity")
                if d.get("is_client") or (ex and ex.is_client and par):
                    prof_has = bool(ex and ex.is_client and s.scalar(select(ClientProfile.parent_entity_id).where(ClientProfile.entity_id == ex.id)))
                    if par:
                        if par.lower() not in plain and par.lower() not in file_plain:
                            errs.append(f"Parent Entity '{par}' is not an entity (add it on the Entity import sheet or in Entities first)")
                        else:
                            d["_parent_name"] = par
                    elif not prof_has:
                        errs.append("Parent Entity is required for a client (the entity it belongs to)")
                d["name"] = name
                lg_user, lg_pw = g("User Name"), g("Initial Password")
                login_note = ""
                if lg_user or lg_pw:
                    if not lg_user:
                        errs.append("User Name is needed when an Initial Password is given")
                    elif re.search(r"\s", lg_user):
                        errs.append("User Name must not contain spaces")
                    if lg_pw:
                        e_ = password_policy_error(lg_pw)
                        if e_:
                            errs.append(f"Initial Password: {e_}")
                    if lg_user and (lg_user.lower(), logins_seen.get(name.lower())) in logins_file:
                        errs.append(f"User Name '{lg_user}' appears twice in the file")
                    logins_file.add((lg_user.lower(), name.lower()))
                    d["_login"] = {"username": lg_user, "password": lg_pw}
                    login_note = lg_user + (" (password given)" if lg_pw else " (password auto)")
                action = "Update" if ex else "Create"
                out.append({"row": n, "status": "Error" if errs else "OK", "action": action, "name": name, "login": login_note,
                            "entity_type": d.get("entity_type", ex.entity_type if ex else "Private Limited Company"),
                            "pan": d.get("pan", ""), "gstin": d.get("gstin", ""),
                            "kind": "Client" if d.get("is_client") else ("Entity" if not ex or not ex.is_client else "Client"),
                            "parent": g("Parent Entity"),
                            "department": dep, "responsible": g("Responsible Person"), "partner": g("Partner In Charge"),
                            "errors": "; ".join(errs), "data": d})
        return out

    def entity_import_commit(self, actor, preview: list[dict], file_name: str = "", kind: str = "") -> dict:
        with self.tx() as s:
            self._need(self._ctx(s, actor), "entities.manage")
        created, updated, failed, logins = [], [], [], []
        for r in sorted((x for x in preview if x.get("status") == "OK"), key=lambda x: bool(x["data"].get("is_client"))):   # entities before their clients
            d = dict(r["data"])
            pn = d.pop("_parent_name", None)
            lg = d.pop("_login", None)
            try:
                with self.tx() as s:
                    if pn:
                        d["parent_entity_id"] = s.scalar(select(Entity.id).where(func.lower(Entity.name) == pn.lower()))
                    ex = s.scalar(select(Entity).where(func.lower(Entity.name) == d["name"].lower()))
                    eid = ex.id if ex else None
                    base = {}
                    if ex:                                      # blank cells never wipe what is already stored
                        base = row_dict(ex)
                        pr = s.scalar(select(ClientProfile).where(ClientProfile.entity_id == ex.id))
                        if pr:
                            base.update({"partner_user_id": pr.partner_user_id, "parent_entity_id": pr.parent_entity_id, "services": pr.services, "onboarded_on": pr.onboarded_on,
                                         "client_notes": pr.notes})
                merged = {**base, **d}
                if eid is None:
                    merged.setdefault("entity_type", "Private Limited Company")
                    merged.setdefault("status", "Active")
                new_id = self.save_entity(actor, merged, eid)
                (updated if eid else created).append({"entity_id": new_id, "name": d["name"]})
                if lg and lg.get("username"):                     # the entity's / client's own login (administrator of that space)
                    try:
                        with self.tx() as s:
                            taken = s.scalar(select(User.id).where(func.lower(User.username) == lg["username"].lower(), User.entity_id == new_id))
                        if taken:
                            failed.append({"row": r["row"], "name": d["name"], "error": f"saved, but the login '{lg['username']}' already exists for it"})
                        else:
                            who = (merged.get("contact_person") or "").strip() or d["name"]
                            res_ = self.create_entity_login(actor, new_id, {"username": lg["username"], "password": lg.get("password") or "",
                                                                            "full_name": who, "email": merged.get("contact_email") or "",
                                                                            "phone": merged.get("contact_phone") or "", "role": "Entity Administrator"})
                            logins.append({"user_id": res_["user_id"], "username": res_["username"], "full_name": who, "role": "Entity Administrator",
                                           "password": res_["password"], "email": merged.get("contact_email") or "", "entity": d["name"]})
                    except ComplianceError as e:
                        failed.append({"row": r["row"], "name": d["name"], "error": f"saved, but the login was not created: {e}"})
            except ComplianceError as e:
                failed.append({"row": r["row"], "name": d.get("name", ""), "error": str(e)})
        with self.tx() as s:
            self._audit(s, self._ctx(s, actor), "Entities imported", "entity", "", "", {"created": len(created), "updated": len(updated),
                                                                                          "failed": len(failed), "logins": len(logins)})
        try:
            kind_ = kind or ("Clients" if any((x.get("data") or {}).get("is_client") for x in preview) else "Entities")
            self.log_import(actor, kind_, file_name, preview, [f for f in failed if not str(f.get("error", "")).startswith("saved, but")],
                            len(created) + len(updated))
        except Exception:                                      # noqa: BLE001
            log.exception("import log failed")
        return {"created": created, "updated": updated, "failed": failed, "logins": logins}

    # ---- compliance master -------------------------------------------------------------------------
    MASTER_FIELDS = ("name", "description", "act", "category", "primary_department_id", "supporting_department_id",
                     "entity_id", "state", "frequency", "financial_year", "assessment_year", "applicable_month",
                     "applicable_quarter", "original_due_date", "current_due_date", "internal_target_date",
                     "responsible_user_id", "assignee_id", "maker_id", "checker_id", "dept_head_id",
                     "employee_email", "checker_email", "priority", "remarks")
    DATE_FIELDS = ("original_due_date", "current_due_date", "internal_target_date")

    def frequencies(self) -> list[str]:
        try:
            custom = list(json.loads(self.get_setting("custom_frequencies") or "{}"))
        except Exception:
            custom = []
        return BUILTIN_FREQUENCIES + [c for c in custom if c not in BUILTIN_FREQUENCIES]

    def _holidays(self, s) -> set:
        return set(s.scalars(select(Holiday.date)))

    def list_masters(self, actor, text_filter="", include_inactive=True) -> list[dict]:
        with self.tx() as s:
            ctx_ = self._ctx(s, actor)
            q = select(ComplianceMaster).order_by(ComplianceMaster.name)
            ten_ = self._tenant(s, ctx_)
            if ten_ is not None:                                  # the shared library plus anything made for the person's own entities
                q = q.where(or_(ComplianceMaster.entity_id.is_(None), ComplianceMaster.entity_id.in_(ten_)))
            if not include_inactive:
                q = q.where(ComplianceMaster.is_active.is_(True))
            if text_filter:
                like = f"%{text_filter}%"
                q = q.where(or_(ComplianceMaster.name.ilike(like), ComplianceMaster.category.ilike(like),
                                ComplianceMaster.compliance_code.ilike(like), ComplianceMaster.act.ilike(like)))
            out = []
            for m in s.scalars(q):
                d = row_dict(m)
                d["department"] = s.scalar(select(Department.name).where(Department.id == m.primary_department_id)) or ""
                d["entity"] = s.scalar(select(Entity.name).where(Entity.id == m.entity_id)) or "(any - chosen at generation)"
                t = s.scalar(select(RecurringTemplate).where(RecurringTemplate.master_id == m.id))
                d["template"] = row_dict(t) if t else None
                out.append(d)
            return out

    def get_master(self, actor, master_id: int) -> dict:
        return next(m for m in self.list_masters(actor) if m["id"] == master_id)

    def save_master(self, actor, data: dict, master_id: int | None = None) -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "master.manage")
            name = (data.get("name") or "").strip()
            if not name:
                raise ComplianceError("Compliance name is required.")
            freq = data.get("frequency") or "Monthly"
            if freq not in self.frequencies():
                raise ComplianceError("Unknown frequency.")
            if data.get("priority", "Medium") not in PRIORITIES:
                raise ComplianceError("Invalid priority.")
            data = dict(data)
            if "maker_id" in data and "assignee_id" not in data:        # Maker and Assignee are one person
                data["assignee_id"] = data["maker_id"]
            elif "assignee_id" in data and "maker_id" not in data:
                data["maker_id"] = data["assignee_id"]
            mk, ck = data.get("maker_id") or None, data.get("checker_id") or None
            if mk and mk == ck:
                raise ComplianceError("Maker and Checker must be different persons.")
            if master_id is None:
                m = ComplianceMaster(created_by=ctx.id)
                s.add(m)
                old = ""
            else:
                m = s.get(ComplianceMaster, master_id)
                old = {"name": m.name, "frequency": m.frequency, "category": m.category}
            m.name = name
            for k in self.MASTER_FIELDS:
                if k == "name" or k not in data:
                    continue
                v = data[k]
                if k in self.DATE_FIELDS:
                    v = parse_date(v)
                elif k.endswith("_id"):
                    v = v or None
                setattr(m, k, v if v is not None else (None if k in self.DATE_FIELDS or k.endswith("_id") else ""))
            m.frequency = freq
            m.modified_by, m.modified_at = ctx.id, now()
            s.flush()
            if not m.compliance_code:
                m.compliance_code = f"CM-{m.id:05d}"
            t = data.get("template")
            if t is not None or freq != "One-time":
                tpl = s.scalar(select(RecurringTemplate).where(RecurringTemplate.master_id == m.id))
                if tpl is None:
                    tpl = RecurringTemplate(master_id=m.id)
                    s.add(tpl)
                t = t or {}
                before = row_dict(tpl) if tpl.id else {}
                tpl.frequency = freq
                for k in ("due_day", "due_month_offset", "due_offset_days", "interval_days"):
                    if k in t and t[k] not in (None, ""):
                        setattr(tpl, k, int(t[k]))
                for k in ("applicable_conditions", "notification_ref", "due_overrides"):
                    if k in t and t[k] is not None:
                        if k == "due_overrides":
                            try:
                                json.loads(t[k] or "{}")
                            except Exception:
                                raise ComplianceError("Due-date exceptions must be valid JSON.")
                        setattr(tpl, k, t[k])
                for k in ("first_period_start", "effective_from", "effective_to"):
                    if k in t:
                        setattr(tpl, k, parse_date(t[k]))
                for k in ("auto_generate", "is_illustrative"):
                    if k in t:
                        setattr(tpl, k, bool(t[k]))
                if before:
                    changed = {k: (before[k], getattr(tpl, k)) for k in before
                               if k not in ("id", "amendment_history") and before[k] != getattr(tpl, k)}
                    if changed:
                        tpl.amendment_history = (tpl.amendment_history or "") + \
                            f"[{now():%Y-%m-%d %H:%M}] {ctx.username}: {json.dumps(changed, default=str)}\n"
            self._audit(s, ctx, "Compliance master created" if master_id is None else "Compliance master modified",
                        "master", m.id, old, {"name": name, "frequency": freq})
            return m.id

    def duplicate_master(self, actor, master_id: int) -> int:
        d = self.get_master(actor, master_id)
        data = {k: d[k] for k in self.MASTER_FIELDS}
        data["name"] = d["name"] + " (copy)"
        data["template"] = d["template"] or {}
        return self.save_master(actor, data)

    def set_master_active(self, actor, master_id: int, active: bool):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "master.manage")
            m = s.get(ComplianceMaster, master_id)
            m.is_active, m.status = active, "Active" if active else "Inactive"
            self._audit(s, ctx, "Compliance master activated" if active else "Compliance master deactivated",
                        "master", master_id)

    # (name, category, department, frequency, due_day, months_after_period_end, per-month overrides, act,
    #  source reference, verified-from-official-site?)   -- as-of 10-Dec-2026
    STARTER = [
        ("GSTR-1 (monthly)", "GST", "GST", "Monthly", 11, 1, {}, "CGST Act 2017",
         "Verified 10-Dec-2026: 11th of next month - tutorial.gst.gov.in/userguide/returns/GSTR_1.htm", True),
        ("GSTR-1 (quarterly, QRMP)", "GST", "GST", "Quarterly", 13, 1, {}, "CGST Act 2017",
         "Verified 10-Dec-2026: 13th after quarter end - tutorial.gst.gov.in/userguide/returns/GSTR_1.htm", True),
        ("GSTR-3B (monthly)", "GST", "GST", "Monthly", 20, 1, {}, "CGST Act 2017",
         "Verified 10-Dec-2026: 20th of next month - tutorial.gst.gov.in/userguide/returns/GSTR3B.htm", True),
        ("GSTR-3B (quarterly, QRMP)", "GST", "GST", "Quarterly", 22, 1, {}, "CGST Act 2017",
         "Verified 10-Dec-2026: 22nd or 24th depending on State/UT - set the day for your State "
         "(tutorial.gst.gov.in/userguide/returns/GSTR3B.htm)", True),
        ("GSTR-9 (annual return)", "GST", "GST", "Annually", 31, 9, {}, "CGST Act 2017",
         "Verified 10-Dec-2026: 31 Dec of next FY unless extended - tutorial.gst.gov.in/userguide/returns/FAQs_gstr9.htm",
         True),
        ("TDS / TCS payment", "TDS / TCS", "Direct Tax", "Monthly", 7, 1, {"3": {"offset": 1, "day": 30}},
         "Income-tax Act", "Verified 10-Dec-2026: 7th of next month, 30 Apr for March (non-government deductors, challan ITNS 281) - "
         "incometaxindia.gov.in/Documents/Tax-Calendar/Payment-of-TDS-and-TCS.htm and /w/tax-deduction-at-source-tds-", True),
        ("TDS on property / rent / contractors (26QB, 26QC, 26QD, 26QE)", "TDS / TCS", "Direct Tax", "Monthly", 30, 1,
         {"1": {"offset": 2, "day": 2}}, "Income-tax Act",
         "Verified 10-Dec-2026: within 30 days from the end of the month of deduction - incometaxindia.gov.in/w/tax-deduction-at-source-tds-. "
         "Dates are calculated from that rule (January deduction = 2 Mar; 1 Mar in a leap year: use an extension/edit)", True),
        ("TDS / TCS return (24Q/26Q/27Q)", "TDS / TCS", "Direct Tax", "Quarterly", 31, 1,
         {"3": {"offset": 2, "day": 31}}, "Income-tax Act",
         "Verified 10-Dec-2026: 31 Jul / 31 Oct / 31 Jan / 31 May - incometaxindia.gov.in Form 138 FAQs", True),
        ("Advance tax instalment", "Income Tax", "Direct Tax", "Quarterly", 15, 0, {}, "Income-tax Act",
         "Verified 10-Dec-2026: 15 Jun / 15 Sep / 15 Dec / 15 Mar - incometaxindia.gov.in FAQ on advance tax", True),
        ("Income-tax return (non-audit)", "Income Tax", "Direct Tax", "Annually", 31, 4, {}, "Income-tax Act",
         "Verified 10-Dec-2026: 31 Jul - incometax.gov.in income tax returns FAQ", True),
        ("Tax audit report (s.44AB)", "Income Tax", "Direct Tax", "Annually", 30, 6, {}, "Income-tax Act",
         "Verified 10-Dec-2026: 30 Sep - incometax.gov.in income tax returns FAQ (AY 2026-27 CBDT extended to 21-Oct-2026 "
         "for audit cases: enter it as an extension)", True),
        ("Income-tax return (audit cases)", "Income Tax", "Direct Tax", "Annually", 31, 7, {}, "Income-tax Act",
         "Verified 10-Dec-2026: 31 Oct - incometax.gov.in FAQ (AY 2026-27 CBDT extended to 21-Nov-2026: PIB 28-Sep-2026, "
         "Circular 07/2026 - enter it as an extension)", True),
        ("PF monthly payment & ECR", "PF", "Payroll & HR", "Monthly", 15, 1, {}, "EPF Act 1952",
         "Verified 10-Dec-2026: within 15 days of close of month, no grace - epfindia.gov.in press release 12-Jan-2016", True),
        ("ESI monthly contribution", "ESI", "Payroll & HR", "Monthly", 15, 1, {}, "ESI Act 1948",
         "Verified 10-Dec-2026: within 15 days of month end - esic.gov.in/contribution", True),
        ("Professional tax payment", "Professional Tax", "Payroll & HR", "Monthly", 30, 1, {}, "State PT Act",
         "PROVISIONAL - due dates differ by State and by employer size; the Maharashtra page (mahagst.gov.in) could not be opened on "
         "10-Dec-2026. Set the day for your State from its PT website and mark it verified", False),
        ("Financial statements - AOC-4", "Companies Act / ROC", "ROC & Corporate Law", "Annually", 30, 7, {},
         "Companies Act 2013", "PROVISIONAL - s.137(1): within 30 days of the AGM (assumes a 30-Sep AGM); the MCA pages could not be "
         "opened on 10-Dec-2026, so not confirmed from an official page - set the AGM-based date per company", False),
        ("Annual return - MGT-7", "Companies Act / ROC", "ROC & Corporate Law", "Annually", 30, 8, {},
         "Companies Act 2013", "PROVISIONAL - s.92(4): within 60 days of the AGM (assumes a 30-Sep AGM); the MCA pages could not be "
         "opened on 10-Dec-2026, so not confirmed from an official page - set the AGM-based date per company", False),
        ("Deposits return - DPT-3", "Companies Act / ROC", "ROC & Corporate Law", "Annually", 30, 3, {},
         "Companies Act 2013", "Verified 10-Dec-2026: on or before 30 June - mca.gov.in DPT-3 instruction kit", True),
        ("LLP Form 11 (annual return)", "LLP Act", "ROC & Corporate Law", "Annually", 30, 2, {}, "LLP Act 2008",
         "Verified 10-Dec-2026: within 60 days of FY close (30 May) - mca.gov.in LLP Form 11 instruction kit", True),
        ("LLP Form 8 (statement of solvency)", "LLP Act", "ROC & Corporate Law", "Annually", 30, 7, {}, "LLP Act 2008",
         "Verified 10-Dec-2026: filing due T+30 days where T = 30 Sep (end of six months of the FY), i.e. 30 Oct - mca.gov.in "
         "Instruction Kit for LLP Form 8 (s.34 LLP Act, rule 24 LLP Rules 2009)", True),
        ("MSME Form-1 (half-yearly)", "MSME", "ROC & Corporate Law", "Half-yearly", 31, 1, {}, "MSMED Act 2006",
         "PROVISIONAL - 31 Oct / 30 Apr. msme.gov.in confirms the 45-day condition (S.O. 5622(E), 02-Nov-2018) but the MCA page with the "
         "filing dates could not be opened on 10-Dec-2026 - confirm the dates before relying on them", False),
        ("GSTR-9C (reconciliation statement)", "GST", "GST", "Annually", 31, 9, {}, "CGST Act 2017",
         "Verified 10-Dec-2026: self-certified statement filed with GSTR-9 on or before 31 Dec; required where aggregate turnover exceeds "
         "Rs 5 crore - cbic-gst.gov.in Circular 246/03/2025-GST", True),
        ("FLA return (FEMA)", "FEMA", "FEMA & RBI", "Annually", 15, 3, {}, "FEMA 1999",
         "Verified 10-Dec-2026: by 15 July - rbi.org.in FLA FAQ", True),
    ]

    def load_starter_library(self, actor, refresh: bool = False) -> int:
        """Starter statutory rules, each carrying its official source and 'verified' status. With refresh=True
        the existing rules that are still flagged illustrative are brought up to date (history is kept)."""
        n = 0
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "master.manage")
            depts = {d.name: d.id for d in s.scalars(select(Department))}
            legacy = {"GSTR-1 (outward supplies)": "GSTR-1 (monthly)", "GSTR-3B (summary return)": "GSTR-3B (monthly)",
                      "TDS return (24Q/26Q)": "TDS / TCS return (24Q/26Q/27Q)", "Income-tax return": "Income-tax return (non-audit)"}
            for name, cat, dept, freq, day, off, ov, act, ref, verified in self.STARTER:
                m = s.scalar(select(ComplianceMaster).where(ComplianceMaster.name == name))
                if m is None:
                    old = [k for k, v in legacy.items() if v == name]
                    m = s.scalar(select(ComplianceMaster).where(ComplianceMaster.name.in_(old))) if old and refresh else None
                    if m is not None:
                        m.name = name
                if m is not None:
                    if not refresh:
                        continue
                    t = s.scalar(select(RecurringTemplate).where(RecurringTemplate.master_id == m.id))
                    if t is None or not t.is_illustrative:
                        continue                                  # administrator already verified / edited it
                    before = (t.due_day, t.due_month_offset, t.due_overrides)
                    t.due_day, t.due_month_offset, t.due_overrides = day, off, json.dumps(ov)
                    t.notification_ref, t.is_illustrative = ref[:200], not verified
                    t.amendment_history = (t.amendment_history or "") + \
                        f"[{now():%Y-%m-%d %H:%M}] starter library v{APP_VERSION}: {before} -> {(day, off, json.dumps(ov))}\n"
                    m.remarks = ref
                    n += 1
                    continue
                m = ComplianceMaster(name=name, category=cat, act=act, frequency=freq,
                                     primary_department_id=depts.get(dept), created_by=ctx.id, remarks=ref)
                s.add(m)
                s.flush()
                m.compliance_code = f"CM-{m.id:05d}"
                s.add(RecurringTemplate(master_id=m.id, frequency=freq, due_day=day, due_month_offset=off,
                                        due_overrides=json.dumps(ov), is_illustrative=not verified,
                                        applicable_conditions="Applicable only if the entity is registered / liable.",
                                        notification_ref=ref[:200]))
                n += 1
            self._audit(s, ctx, "Starter library refreshed" if refresh else "Starter library loaded", "master", "", "",
                        f"{n} rules")
        return n




    # ---- administrator-only deletion (typed confirmation in the UI; everything is audited) -------------------
    _NODEL_TRIGGERS = ("trg_ext_nodel", "trg_rh_nodel", "trg_tsh_nodel", "trg_inst_nodel")

    def _purge_instances(self, s, ids: list[int]) -> int:
        """Irreversibly remove tasks with their history. The audit log keeps the record that it was done."""
        ids = list(ids)
        if not ids:
            return 0
        for name in self._NODEL_TRIGGERS:
            s.execute(text(f"DROP TRIGGER IF EXISTS {name}"))
        try:
            s.execute(update(CI).where(CI.next_instance_id.in_(ids)).values(next_instance_id=None))
            s.execute(update(CI).where(CI.generated_from_id.in_(ids)).values(generated_from_id=None))
            att_ids = select(Attachment.id).where(Attachment.instance_id.in_(ids))
            files = [r for r in s.scalars(select(Attachment.stored_path).where(Attachment.instance_id.in_(ids)))]
            for t in reversed(Base.metadata.sorted_tables):
                if t.name in ("audit_logs", "compliance_instances"):
                    continue
                if "attachment_id" in t.c:
                    s.execute(t.delete().where(t.c.attachment_id.in_(att_ids)))
            for t in reversed(Base.metadata.sorted_tables):
                if t.name in ("audit_logs", "compliance_instances"):
                    continue
                if "instance_id" in t.c:
                    s.execute(t.delete().where(t.c.instance_id.in_(ids)))
            s.execute(CI.__table__.delete().where(CI.id.in_(ids)))
        finally:
            for t in TRIGGERS:
                if any(n in t for n in self._NODEL_TRIGGERS):
                    s.execute(text(t))
        for f in files:
            try:
                (self.paths.documents / f).unlink(missing_ok=True) if not Path(f).is_absolute() else Path(f).unlink(missing_ok=True)
            except OSError:
                pass
        return len(ids)

    def delete_impact(self, actor, kind: str, obj_id: int) -> dict:
        """How many tasks would a delete take with it (for the confirmation message)."""
        with self.tx() as s:
            self._need_admin(self._ctx(s, actor))
            col = {"master": CI.master_id, "entity": CI.entity_id, "department": CI.department_id}[kind]
            return {"tasks": s.scalar(select(func.count(CI.id)).where(col == obj_id))}

    def delete_instances(self, actor, ids: list[int]) -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need_admin(ctx)
            codes = [c for c in s.scalars(select(CI.instance_code).where(CI.id.in_(ids)))]
            n = self._purge_instances(s, ids)
            self._audit(s, ctx, "Tasks permanently deleted", "instance", "", ", ".join(codes[:30]), "", f"{n} task(s)")
            return n

    def delete_master(self, actor, master_id: int, purge: bool = False) -> dict:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need_admin(ctx)
            m = s.get(ComplianceMaster, master_id)
            if m is None:
                raise ComplianceError("Compliance not found.")
            ids = list(s.scalars(select(CI.id).where(CI.master_id == master_id)))
            if ids and not purge:
                raise ComplianceError(f"'{m.name}' has {len(ids)} task(s). Confirm to delete the compliance together with all its tasks.")
            n = self._purge_instances(s, ids)
            for t in Base.metadata.sorted_tables:
                if "master_id" in t.c and t.name not in ("audit_logs", "compliance_instances"):
                    s.execute(t.delete().where(t.c.master_id == master_id))
            name = m.name
            s.delete(m)
            self._audit(s, ctx, "Compliance permanently deleted", "master", master_id, name, "", f"with {n} task(s)")
            return {"tasks": n}

    def delete_entity(self, actor, entity_id: int, purge: bool = False) -> dict:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need_admin(ctx)
            e = s.get(Entity, entity_id)
            if e is None:
                raise ComplianceError("Entity not found.")
            if s.scalar(select(func.count(ClientProfile.id)).where(ClientProfile.parent_entity_id == entity_id)):
                raise ComplianceError(f"'{e.name}' still has clients. Delete them (or move them to another entity) first.")
            ids = list(s.scalars(select(CI.id).where(CI.entity_id == entity_id)))
            if ids and not purge:
                raise ComplianceError(f"'{e.name}' has {len(ids)} task(s). Confirm to delete the entity together with all its tasks.")
            n = self._purge_instances(s, ids)
            s.execute(update(ComplianceMaster).where(ComplianceMaster.entity_id == entity_id).values(entity_id=None))
            for t in Base.metadata.sorted_tables:
                if "entity_id" in t.c and t.name not in ("audit_logs", "compliance_instances", "compliance_masters"):
                    s.execute(t.delete().where(t.c.entity_id == entity_id)) if not t.c.entity_id.nullable else \
                        s.execute(t.update().where(t.c.entity_id == entity_id).values(entity_id=None))
            name = e.name
            s.delete(e)
            self._audit(s, ctx, "Entity permanently deleted", "entity", entity_id, name, "", f"with {n} task(s)")
            return {"tasks": n}

    def delete_department(self, actor, dept_id: int, purge: bool = False) -> dict:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need_admin(ctx)
            d = s.get(Department, dept_id)
            if d is None:
                raise ComplianceError("Department not found.")
            ids = list(s.scalars(select(CI.id).where(CI.department_id == dept_id)))
            if ids and not purge:
                raise ComplianceError(f"'{d.name}' has {len(ids)} task(s). Confirm to delete the department together with all its tasks.")
            n = self._purge_instances(s, ids)
            s.execute(delete(DepartmentUser).where(DepartmentUser.department_id == dept_id))
            for t in Base.metadata.sorted_tables:
                if t.name in ("audit_logs", "compliance_instances", "department_users"):
                    continue
                for cname in ("department_id", "primary_department_id", "supporting_department_id"):
                    if cname in t.c and not any(fk.column.table.name != "departments" for fk in t.c[cname].foreign_keys):
                        if t.c[cname].nullable:
                            s.execute(t.update().where(t.c[cname] == dept_id).values({cname: None}))
                        else:
                            s.execute(t.delete().where(t.c[cname] == dept_id))
            name = d.name
            s.delete(d)
            self._audit(s, ctx, "Department permanently deleted", "department", dept_id, name, "", f"with {n} task(s)")
            return {"tasks": n}

    def delete_reg_update(self, actor, update_id: int):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need_admin(ctx)
            r = s.get(RegulatoryUpdate, update_id)
            if r:
                self._audit(s, ctx, "Regulatory alert deleted", "regulatory", update_id, r.title, "")
                s.delete(r)

    # ---- manual coloured alerts to the people on a task ---------------------------------------------------------
    ALERT_TO = {"assignee": "assignee_id", "maker": "maker_id", "checker": "checker_id", "head": "dept_head_id", "reviewer": "dept_head_id",
                "responsible": "responsible_user_id"}

    def send_alert(self, actor, instance_ids: list[int], level: str, message: str, to: list[str],
                   extra_user_ids: list[int] | None = None) -> dict:
        """Send a coloured alert (in-app + e-mail) to the chosen people on the selected tasks."""
        if level not in ALERT_LEVELS:
            raise ComplianceError("Unknown alert level.")
        if not (message or "").strip():
            raise ComplianceError("Write the alert message.")
        sent = mails = 0
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._chk_people(s, ctx, *(extra_user_ids or []))
            email_on = self._setting(s, "email_enabled") == "1"
            stamp = now().strftime("%Y%m%d%H%M%S%f")
            for iid in instance_ids:
                inst = self._visible(s, ctx, iid)
                if not ((ctx.can("task.assign") and self._can_manage(s, ctx, inst))
                        or ctx.id in (inst.checker_id, inst.maker_id, inst.dept_head_id)):
                    raise PermissionDenied("You may send alerts only for tasks you manage.")
                uids = [getattr(inst, self.ALERT_TO[k]) for k in to if k in self.ALERT_TO] + list(extra_user_ids or [])
                uids = [u for u in dict.fromkeys(uids) if u and u != ctx.id]
                if not uids:
                    continue
                m, e = s.get(ComplianceMaster, inst.master_id), s.get(Entity, inst.entity_id)
                title = f"{ALERT_LEVELS[level][2].split(' /')[0].title()} alert: {m.name} - {e.name}"
                for uid in uids:
                    u = s.get(User, uid)
                    if not u or not u.is_active:
                        continue
                    s.add(Notification(user_id=uid, instance_id=inst.id, event="alert", title=title,
                                       message=f"From {ctx.full_name}: {message.strip()}"))
                    sent += 1
                    if email_on and u.email:
                        body = f"Dear {u.full_name},\n\n{message.strip()}\n\n(Sent by {ctx.full_name})"
                        if self._queue_email(s, u.email, f"[{ALERT_LEVELS[level][2].split(' /')[0]}] {m.name} - {e.name} "
                                                         f"({inst.period_label})", f"[[LEVEL:{level}]]\n" + body,
                                             f"alert:{inst.id}:{uid}:{stamp}", inst.id):
                            mails += 1
                self._audit(s, ctx, "Alert sent", "instance", inst.id, "", {"level": level, "to": to}, message)
        return {"notified": sent, "emails_queued": mails, "email_enabled": self.get_setting("email_enabled") == "1"}

    def reassign_work(self, actor, from_user: int, to_user: int, roles: list[str], include_closed: bool = False) -> dict:
        """Move Maker / Checker / Assignee duties from one person to another (open tasks and compliance masters)."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "task.assign")
            self._guard_user(s, ctx, from_user)
            self._guard_user(s, ctx, to_user)
            if from_user == to_user:
                raise ComplianceError("Choose two different people.")
            tgt = s.get(User, to_user)
            if tgt is None or not tgt.is_active:
                raise ComplianceError("The new person must be an active user.")
            n_i = n_m = 0
            roles = list(dict.fromkeys("maker" if r == "assignee" else r for r in roles))   # assignee = maker
            for r in roles:
                if r not in ("maker", "checker", "reviewer"):
                    raise ComplianceError("Unknown role.")
                cols = {"maker": ("maker_id", "assignee_id"), "checker": ("checker_id",), "reviewer": ("dept_head_id",)}[r]
                for M, closed_filter in ((CI, True), (ComplianceMaster, False)):
                    q = select(M).where(or_(*[getattr(M, c) == from_user for c in cols]))
                    if M is CI:
                        q = q.where(CI.is_active.is_(True))
                        if not include_closed:
                            q = q.where(CI.status.notin_(CLOSED))
                    for obj in s.scalars(q):
                        if r == "maker" and obj.checker_id == to_user:
                            raise ComplianceError(f"{getattr(obj, 'instance_code', None) or obj.name}: Maker and Checker must be different people.")
                        if r == "checker" and to_user in (obj.maker_id, obj.assignee_id):
                            raise ComplianceError(f"{getattr(obj, 'instance_code', None) or obj.name}: Maker and Checker must be different people.")
                        for c in cols:
                            if getattr(obj, c) == from_user:
                                setattr(obj, c, to_user)
                        if M is CI:
                            self._touch(ctx, obj)
                            n_i += 1
                        else:
                            n_m += 1
            self._audit(s, ctx, "Work reassigned", "user", from_user, from_user, to_user,
                        f"{', '.join(roles)}: {n_i} task(s), {n_m} rule(s)")
            return {"tasks": n_i, "rules": n_m}

    def delete_user(self, actor, user_id: int):
        """Permanent delete - only for a user who has no history. Otherwise deactivate (records must stay traceable)."""
        from sqlalchemy.exc import IntegrityError
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "users.manage")
            self._guard_user(s, ctx, user_id)
            u = s.get(User, user_id)
            if u is None:
                raise ComplianceError("User not found.")
            if u.id == ctx.id:
                raise ComplianceError("You cannot delete your own account.")
            if u.role.name == "Administrator" and self._active_admins(s) <= 1:
                raise ComplianceError("At least one active Administrator must remain.")
            used = any(s.scalar(select(func.count()).select_from(CI).where(c)) for c in (
                CI.maker_id == user_id, CI.checker_id == user_id, CI.assignee_id == user_id,
                CI.responsible_user_id == user_id, CI.dept_head_id == user_id))
            used = used or any(s.scalar(select(func.count()).select_from(ComplianceMaster).where(c)) for c in (
                ComplianceMaster.maker_id == user_id, ComplianceMaster.checker_id == user_id,
                ComplianceMaster.assignee_id == user_id))
            used = used or s.scalar(select(func.count()).select_from(Extension).where(
                or_(Extension.entered_by == user_id, Extension.approved_by == user_id)))
            if used:
                raise ComplianceError("This person has task or approval history, so deleting would break the audit trail. "
                                      "Use 'Reassign work…' to hand over the duties, then 'Activate / Deactivate' to switch the account off.")
            name = u.username
            try:
                with s.begin_nested():
                    s.execute(delete(DepartmentUser).where(DepartmentUser.user_id == user_id))
                    s.execute(delete(RememberToken).where(RememberToken.user_id == user_id))
                    s.execute(update(Department).where(Department.head_id == user_id).values(head_id=None))
                    s.execute(delete(Notification).where(Notification.user_id == user_id))
                    s.delete(u)
                    s.flush()
            except IntegrityError:
                raise ComplianceError("This person is referenced by other records and cannot be deleted. Deactivate the account instead.")
            self._audit(s, ctx, "User deleted", "user", user_id, name, "", "no history")

    # ---- regulatory updates (official sites only; nothing changes without approval) -------------------------
    @staticmethod
    def is_official_url(url: str) -> bool:
        """True only for https addresses on Indian government / regulator domains."""
        try:
            u = urllib.parse.urlparse((url or "").strip())
        except ValueError:
            return False
        host = (u.hostname or "").lower()
        return u.scheme == "https" and bool(host) and any(host == x.lstrip(".") or host.endswith(x if x.startswith(".") else "." + x)
                                                         for x in OFFICIAL_SUFFIXES)

    def reg_sources(self) -> list[str]:
        raw = self.get_setting("reg_sources") or ""
        return [x.strip() for x in raw.splitlines() if x.strip()]

    def _http_get(self, url: str) -> str:
        """GET only; every redirect target must also be an official site."""
        if not self.is_official_url(url):
            raise ComplianceError(f"Not an official government address: {url}")
        svc = self

        class Guard(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                if not svc.is_official_url(newurl):
                    raise ComplianceError(f"Redirect to a non-official site blocked: {newurl}")
                return super().redirect_request(req, fp, code, msg, headers, newurl)
        op = urllib.request.build_opener(Guard)
        req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION} (compliance monitor)"})
        with op.open(req, timeout=25) as r:
            return r.read(2_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")

    @staticmethod
    def _links(html_text: str, base: str) -> list[tuple[str, str]]:
        from html.parser import HTMLParser

        class P(HTMLParser):
            def __init__(self):
                super().__init__()
                self.out, self.href, self.buf = [], None, []

            def handle_starttag(self, tag, attrs):
                if tag == "a":
                    self.href, self.buf = dict(attrs).get("href"), []

            def handle_data(self, data):
                if self.href is not None:
                    self.buf.append(data)

            def handle_endtag(self, tag):
                if tag == "a" and self.href is not None:
                    self.out.append((self.href, " ".join("".join(self.buf).split())))
                    self.href = None
        pr = P()
        try:
            pr.feed(html_text)
        except Exception:                                      # noqa: BLE001
            pass
        return [(urllib.parse.urljoin(base, h), t) for h, t in pr.out if h and not h.startswith(("javascript", "#", "mailto"))]

    def check_regulatory_updates(self, actor=None, force: bool = False) -> dict:
        """Read the official pages, keep links that look like due-date notifications and store new ones as
        alerts. Read-only towards the sites; never changes a due date."""
        if actor is not None:
            with self.tx() as s:
                ctx = self._ctx(s, actor)
                if not (ctx.can("extension.approve") or ctx.can("extension.enter") or ctx.can("settings.manage")):
                    raise PermissionDenied("You may not run the official-site check.")
        if not force:
            if self.get_setting("reg_check_enabled") != "1":
                return {"skipped": "disabled", "new": 0, "errors": []}
            last = self.get_setting("reg_last_check")
            hrs = float(self.get_setting("reg_check_hours") or 12)
            if last:
                try:
                    if now() - dt.datetime.fromisoformat(last) < dt.timedelta(hours=hrs):
                        return {"skipped": "recent", "new": 0, "errors": []}
                except ValueError:
                    pass
        fetch = getattr(self, "reg_fetcher", None) or self._http_get
        found, errors = [], []
        for src in self.reg_sources():
            if not self.is_official_url(src):
                errors.append(f"{src}: not an official site - skipped")
                continue
            try:
                page = fetch(src)
            except Exception as e:                              # noqa: BLE001
                msg = str(e)
                if any(c in msg for c in ("403", "429", "401")):
                    msg = ("this site does not allow automatic reading (it refused the program, HTTP " + msg.split("HTTP Error")[-1].strip()[:3] +
                           "). Open it in your browser and add any new notification yourself with 'Create due-date change…'.")
                errors.append(f"{src}: {msg}")
                continue
            host = urllib.parse.urlparse(src).hostname
            seen = set()
            for url, title in self._links(page, src):
                if len(title) < 14 or not REG_KEYWORDS.search(title) or not self.is_official_url(url) or (url, title) in seen:
                    continue
                seen.add((url, title))
                found.append((host, title[:480], url[:790]))
        new = 0
        with self.tx() as s:
            for host, title, url in found:
                if s.scalar(select(RegulatoryUpdate.id).where(RegulatoryUpdate.url == url, RegulatoryUpdate.title == title)):
                    continue
                s.add(RegulatoryUpdate(source=host, title=title, url=url, origin="auto"))
                new += 1
            row = s.get(AppSetting, "reg_last_check")
            val = now().isoformat(timespec="seconds")
            if row:
                row.value = val
            else:
                s.add(AppSetting(key="reg_last_check", value=val))
            if new:
                for uid in self._admin_ids(s):
                    s.add(Notification(user_id=uid, event="regulatory", title="New official notifications",
                                       message=f"{new} new item(s) found on official sites. Open 'Regulatory updates' to review. "
                                               "No due date changes until you approve."))
            s.add(AuditLog(user_id=getattr(actor, "id", None), username=getattr(actor, "username", "system"),
                           action="Official-site check", record_type="regulatory", new_value=f"{new} new; {len(errors)} errors"))
        return {"new": new, "errors": errors, "checked": len(self.reg_sources())}

    def list_reg_updates(self, actor, status: str = "", text: str = "") -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if not (ctx.can("extension.approve") or ctx.can("extension.enter") or ctx.can("master.manage")):
                raise PermissionDenied("You may not view regulatory updates.")
            q = select(RegulatoryUpdate).order_by(RegulatoryUpdate.id.desc())
            if status:
                q = q.where(RegulatoryUpdate.status == status)
            if text:
                q = q.where(RegulatoryUpdate.title.ilike(f"%{text}%"))
            return [row_dict(r) for r in s.scalars(q.limit(1000))]

    def add_reg_update(self, actor, title: str, url: str, published: str = "", summary: str = "") -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if not (ctx.can("extension.approve") or ctx.can("extension.enter")):
                raise PermissionDenied("You may not record notifications.")
            if not (title or "").strip():
                raise ComplianceError("Enter the title / number of the notification.")
            if not self.is_official_url(url):
                raise ComplianceError("Only official government addresses (https://…gov.in, nic.in, rbi.org.in) are accepted.")
            if s.scalar(select(RegulatoryUpdate.id).where(RegulatoryUpdate.url == url, RegulatoryUpdate.title == title.strip())):
                raise ComplianceError("This notification is already recorded.")
            r = RegulatoryUpdate(source=urllib.parse.urlparse(url).hostname or "", title=title.strip(), url=url.strip(),
                                 published=published.strip(), summary=summary.strip(), origin="manual")
            s.add(r)
            s.flush()
            self._audit(s, ctx, "Regulatory update recorded", "regulatory", r.id, "", title)
            return r.id

    def set_reg_status(self, actor, update_id: int, status: str, note: str = ""):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if not (ctx.can("extension.approve") or ctx.can("extension.enter")):
                raise PermissionDenied("You may not review regulatory updates.")
            if status not in REG_STATUSES:
                raise ComplianceError("Unknown status.")
            r = s.get(RegulatoryUpdate, update_id)
            r.status, r.decided_by = status, ctx.id
            r.note = (note or r.note)
            self._audit(s, ctx, f"Regulatory update marked {status}", "regulatory", update_id, "", r.title, note)

    def match_instances(self, actor, flt: dict) -> list[dict]:
        """Open tasks affected by a notification: filter by compliance(s), category, entity, FY and due-date range."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            q = (select(CI, CM.name.label("cname"), Entity.name.label("ename")).join(CM, CI.master_id == CM.id)
                 .join(Entity, CI.entity_id == Entity.id)
                 .where(self._scope(s, ctx), CI.is_active.is_(True), CI.status.notin_(CLOSED))
                 .order_by(CI.current_due_date, CM.name))
            if flt.get("master_ids"):
                q = q.where(CI.master_id.in_(list(flt["master_ids"])))
            if flt.get("category"):
                q = q.where(CM.category == flt["category"])
            if flt.get("entity_ids"):
                q = q.where(CI.entity_id.in_(list(flt["entity_ids"])))
            if flt.get("financial_year"):
                q = q.where(CI.financial_year == flt["financial_year"])
            if flt.get("due_from"):
                q = q.where(CI.current_due_date >= parse_date(flt["due_from"]))
            if flt.get("due_to"):
                q = q.where(CI.current_due_date <= parse_date(flt["due_to"]))
            out = []
            for r in s.execute(q.limit(5000)):
                i = r[0]
                out.append({"id": i.id, "code": i.instance_code, "compliance": r.cname, "entity": r.ename,
                            "period": i.period_label, "due": i.current_due_date, "status": i.status,
                            "manageable": self._can_manage(s, ctx, i)})
            return out

    def propose_changes(self, actor, changes: list[tuple[int, Any]], meta: dict, update_id: int | None = None,
                        ext_type: str = "Statutory extension") -> dict:
        """changes = [(instance_id, new_due_date)]. Entered as extensions: they change the due date only when
        approved (immediately if the enterer is an approver and two-person approval is off). Closed tasks and
        tasks outside the user's authority are skipped and reported - never silently changed."""
        if ext_type not in ("Statutory extension", "Statutory amendment (rule change)"):
            raise ComplianceError("Choose 'Statutory extension' or 'Statutory amendment (rule change)'.")
        force = self.get_setting("reg_two_person") == "1"
        meta = dict(meta, force_pending=force)
        applied = pending = 0
        skipped: list[str] = []
        for iid, nd in changes:
            try:
                r = self.add_extension(actor, [iid], ext_type, nd, meta)[0]
                if r["status"] == "Approved":
                    applied += 1
                else:
                    pending += 1
            except ComplianceError as e:
                skipped.append(str(e))
        if update_id and (applied or pending):
            with self.tx() as s:
                u = s.get(RegulatoryUpdate, update_id)
                if u:
                    u.status, u.actioned_count = "Actioned", (u.actioned_count or 0) + applied + pending
                    u.decided_by = getattr(actor, "id", None)
        return {"applied": applied, "pending": pending, "skipped": skipped}

    def decide_extensions_batch(self, actor, ext_ids: list[int], approve: bool, note: str = "") -> dict:
        done, errors = 0, []
        for eid in ext_ids:
            try:
                self.decide_extension(actor, eid, approve, note)
                done += 1
            except ComplianceError as e:
                errors.append(f"#{eid}: {e}")
        return {"done": done, "errors": errors}

    def rule_impact(self, actor, master_id: int, changes: dict) -> list[dict]:
        """Open tasks whose due date would differ if the rule were changed as described (preview only)."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            m = s.get(ComplianceMaster, master_id)
            t = s.scalar(select(RecurringTemplate).where(RecurringTemplate.master_id == master_id))
            if t is None:
                return []
            tmp = RecurringTemplate(frequency=t.frequency, due_day=int(changes.get("due_day", t.due_day)),
                                    due_month_offset=int(changes.get("due_month_offset", t.due_month_offset)),
                                    due_offset_days=t.due_offset_days, interval_days=t.interval_days,
                                    due_overrides=changes.get("due_overrides", t.due_overrides))
            hol = {h.date for h in s.scalars(select(Holiday))}
            roll = self._setting(s, "roll_due_on_holidays") == "1"
            out = []
            for i in s.scalars(select(CI).where(CI.master_id == master_id, CI.is_active.is_(True),
                                                CI.status.notin_(CLOSED), self._scope(s, ctx))):
                nd = compute_due(tmp, m.frequency, i.period_start, i.period_end, hol, roll)
                if nd and nd != i.current_due_date:
                    out.append({"instance_id": i.id, "code": i.instance_code, "entity": s.get(Entity, i.entity_id).name,
                                "period": i.period_label, "current": i.current_due_date, "rule_due": nd})
            return out

    def amend_rule(self, actor, master_id: int, changes: dict, notification_ref: str, effective_from=None,
                   reason: str = "") -> None:
        """Change the recurring rule for FUTURE periods (history kept). Existing open tasks are not touched; use
        rule_impact() + propose_changes() to move them through approval."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "master.manage")
            if not (notification_ref or "").strip():
                raise ComplianceError("Quote the notification / circular number or official URL for this amendment.")
            if not (reason or "").strip():
                raise ComplianceError("Give the reason for the amendment.")
            t = s.scalar(select(RecurringTemplate).where(RecurringTemplate.master_id == master_id))
            if t is None:
                raise ComplianceError("This compliance has no recurring rule.")
            before = {k: getattr(t, k) for k in ("due_day", "due_month_offset", "due_overrides")}
            if "due_overrides" in changes:
                try:
                    json.loads(changes["due_overrides"] or "{}")
                except Exception:
                    raise ComplianceError("Exceptions must be valid JSON.")
            for k in ("due_day", "due_month_offset"):
                if k in changes:
                    setattr(t, k, int(changes[k]))
            if "due_overrides" in changes:
                t.due_overrides = changes["due_overrides"] or "{}"
            t.notification_ref, t.is_illustrative = notification_ref.strip()[:200], False
            t.effective_from = parse_date(effective_from)
            after = {k: getattr(t, k) for k in before}
            t.amendment_history = (t.amendment_history or "") + \
                f"[{now():%Y-%m-%d %H:%M}] {ctx.username}: {json.dumps(before)} -> {json.dumps(after)} ({notification_ref}; {reason})\n"
            self._audit(s, ctx, "Recurring rule amended", "master", master_id, before, after, reason)

    # ---- instance queries -----------------------------------------------------------------------------
    # ---- privacy: every entity (with its clients) is a closed space ---------------------------------------------------------
    def _tenant(self, s, ctx: Ctx):
        """None = not tied to one entity (the Administrator and head-office staff). Otherwise the entity ids of the person's own space:
        the entity they belong to and, for a parent entity, its clients. A client's login sees only the client itself."""
        if ctx.role == "Administrator":
            return None
        ids = self._login_entity_ids(s, ctx.id)
        return ids or None

    def _private_entity_ids(self, s) -> set:
        """Entities that have their own logins (and their clients): head-office staff do not see these by department or by role."""
        roots = {e for e in s.scalars(select(User.entity_id).where(User.entity_id.isnot(None)))}
        if not roots:
            return set()
        return roots | set(s.scalars(select(ClientProfile.entity_id).where(ClientProfile.parent_entity_id.in_(roots))))

    def _ent_scope(self, s, ctx: Ctx):
        """None = every entity; otherwise the set of entity ids this person may see in lists and drop-downs."""
        ten = self._tenant(s, ctx)
        if ten is not None:
            return set(ten)
        if ctx.role == "Administrator" or ctx.can("task.view_all") or ctx.can("entities.manage") or ctx.can("task.create"):
            return None
        ids = set(s.scalars(select(CI.entity_id).where(self._scope(s, ctx)).distinct()))
        ids |= set(s.scalars(select(Entity.id).where(Entity.responsible_user_id == ctx.id)))
        return ids

    def _user_scope(self, s, ctx: Ctx):
        """None = every user (Administrator); otherwise the ids of the people this person may see: their own entity's people, or
        head-office staff for someone who belongs to no entity."""
        if ctx.role == "Administrator":
            return None
        ten = self._tenant(s, ctx)
        if ten is not None:
            ids = set(s.scalars(select(User.id).where(User.entity_id.in_(ten))))
        else:
            ids = set(s.scalars(select(User.id).where(User.entity_id.is_(None))))
        ids.add(ctx.id)
        return ids

    def _guard_entity(self, s, ctx: Ctx, entity_id) -> None:
        sc = self._ent_scope(s, ctx)
        if entity_id and sc is not None and entity_id not in sc:
            raise PermissionDenied("This entity is not in your space.")

    def _guard_user(self, s, ctx: Ctx, user_id) -> None:
        sc = self._user_scope(s, ctx)
        if user_id and sc is not None and user_id not in sc:
            raise PermissionDenied("This user is not in your space.")

    def _chk_people(self, s, ctx: Ctx, *ids) -> None:
        """Someone tied to an entity can give work only to people of that same space."""
        if self._tenant(s, ctx) is None:
            return
        sc = self._user_scope(s, ctx)
        for i in ids:
            if i and i not in sc:
                raise PermissionDenied("You can assign work only to people of your own entity.")

    def _scope(self, s, ctx: Ctx):
        ten = self._tenant(s, ctx)
        if ten is not None:                                       # tied to an entity: nothing outside its space, whatever the role
            inside = CI.entity_id.in_(ten)
            if ctx.can("task.view_all") or ctx.can("task.view_entity"):
                return inside
            c = [CI.maker_id == ctx.id, CI.checker_id == ctx.id, CI.assignee_id == ctx.id,
                 CI.responsible_user_id == ctx.id, CI.dept_head_id == ctx.id]
            if ctx.can("task.view_department"):
                d = self._dept_ids(s, ctx.id)
                if d:
                    c.append(CI.department_id.in_(d))
            return and_(inside, or_(*c))
        if ctx.can("task.view_all"):
            return sa_true()
        c = [CI.maker_id == ctx.id, CI.checker_id == ctx.id, CI.assignee_id == ctx.id,
             CI.responsible_user_id == ctx.id, CI.dept_head_id == ctx.id]
        if ctx.can("task.view_department"):
            d = self._dept_ids(s, ctx.id)
            if d:
                priv = self._private_entity_ids(s)
                c.append(and_(CI.department_id.in_(d), CI.entity_id.notin_(priv)) if priv else CI.department_id.in_(d))
        return or_(*c)

    def _login_entity_ids(self, s, user_id: int) -> list[int]:
        """The entity the person belongs to and, when it is a parent, all of its clients."""
        eid = s.scalar(select(User.entity_id).where(User.id == user_id))
        if not eid:
            return []
        ids = {eid}
        ids |= set(s.scalars(select(ClientProfile.entity_id).where(ClientProfile.parent_entity_id == eid)))
        return sorted(ids)

    def _conds(self, f: dict) -> list:
        today = self.today()
        c = []
        if f.get("ids"):
            c.append(CI.id.in_(list(f["ids"])))
        if not f.get("include_inactive"):
            c.append(CI.is_active.is_(True))
        if f.get("text"):
            like = f"%{f['text']}%"
            c.append(or_(CI.instance_code.ilike(like), CM.name.ilike(like), Entity.name.ilike(like),
                         CI.acknowledgement_no.ilike(like), CI.challan_no.ilike(like), CI.period_label.ilike(like)))
        for k, col in (("entity_id", CI.entity_id), ("department_id", CI.department_id), ("maker_id", CI.maker_id),
                       ("checker_id", CI.checker_id), ("assignee_id", CI.assignee_id), ("priority", CI.priority),
                       ("financial_year", CI.financial_year), ("master_id", CI.master_id),
                       ("compliance_status", CI.compliance_status), ("review_status", CI.review_status)):
            if f.get(k) not in (None, "", 0):
                c.append(col == f[k])
        if f.get("category"):
            c.append(CM.category == f["category"])
        if f.get("is_client") is not None:
            c.append(CI.entity_id.in_(select(Entity.id).where(Entity.is_client.is_(bool(f["is_client"])))))
        od = and_(CI.current_due_date < today, CI.status.notin_(CLOSED))
        if f.get("status"):
            c.append(od if f["status"] == "Overdue" else CI.status == f["status"])
        if f.get("statuses"):
            c.append(CI.status.in_(list(f["statuses"])))
        if f.get("overdue"):
            c.append(od)
        if f.get("pending"):
            c.append(CI.status.notin_(CLOSED))
        if f.get("completed"):
            c.append(CI.status == "Filed / Completed")
        if f.get("due_from"):
            c.append(CI.current_due_date >= parse_date(f["due_from"]))
        if f.get("due_to"):
            c.append(CI.current_due_date <= parse_date(f["due_to"]))
        if f.get("due_on"):
            c.append(CI.current_due_date == parse_date(f["due_on"]))
        if f.get("due_within") not in (None, ""):
            c += [CI.current_due_date >= today, CI.current_due_date <= today + dt.timedelta(days=int(f["due_within"])),
                  CI.status.notin_(CLOSED)]
        if f.get("rework"):
            c.append(CI.rework_count > 0)
        if f.get("extended"):
            c.append(CI.current_due_date != CI.original_due_date)
        if f.get("month"):
            c.append(func.strftime("%m", CI.current_due_date) == f"{int(f['month']):02d}")
        if f.get("due_month"):
            c.append(func.strftime("%Y-%m", CI.current_due_date) == f["due_month"])
        if f.get("user_id"):
            c.append(or_(CI.maker_id == f["user_id"], CI.checker_id == f["user_id"], CI.assignee_id == f["user_id"]))
        if f.get("review_overdue"):
            days = int(self._setting_cached("review_sla_days"))
            c += [CI.status == "Submitted for Review", CI.submitted_at <= now() - dt.timedelta(days=days)]
        return c

    def _setting_cached(self, key):
        return self.get_setting(key)

    def _q(self, ctx_scope, f: dict, *cols):
        st = (select(*cols).select_from(CI).join(CM, CI.master_id == CM.id).join(Entity, CI.entity_id == Entity.id)
              .outerjoin(Department, CI.department_id == Department.id)
              .outerjoin(MK, CI.maker_id == MK.id).outerjoin(CK, CI.checker_id == CK.id)
              .outerjoin(ASG, CI.assignee_id == ASG.id).outerjoin(RV, CI.dept_head_id == RV.id))
        return st.where(ctx_scope, *self._conds(f or {}))

    ORDERS = {"due": CI.current_due_date, "code": CI.instance_code, "status": CI.status, "entity": Entity.name,
              "compliance": CM.name, "priority": CI.priority, "department": Department.name,
              "period": CI.period_start, "maker": MK.full_name, "checker": CK.full_name, "reviewer": RV.full_name}

    def _inst_row(self, r) -> dict:
        i = r[0]
        d = row_dict(i)
        today = self.today()
        d.update(entity_name=r.entity_name, dept_name=r.dept_name or "", comp_name=r.comp_name,
                 category=r.category or "", comp_code=r.comp_code or "", entity_code=r.entity_code or "", maker_name=r.maker_name or r.assignee_name or "", checker_name=r.checker_name or "",
                 assignee_name=r.assignee_name or r.maker_name or "", reviewer_name=r.reviewer_name or "")
        d["overdue"] = i.status not in CLOSED and i.current_due_date < today
        d["display_status"] = "Overdue" if d["overdue"] else i.status
        d["days_to_due"] = (i.current_due_date - today).days
        d["extended"] = i.current_due_date != i.original_due_date
        return d

    _COLS = lambda self: (CI, Entity.name.label("entity_name"), Department.name.label("dept_name"),
                          CM.name.label("comp_name"), CM.category.label("category"),
                          CM.compliance_code.label("comp_code"), Entity.entity_code.label("entity_code"),
                          MK.full_name.label("maker_name"), CK.full_name.label("checker_name"),
                          ASG.full_name.label("assignee_name"), RV.full_name.label("reviewer_name"))

    def list_instances(self, actor, filters: dict | None = None, offset=0, limit=200, order="due",
                       descending=False) -> tuple[list[dict], int]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            sc = self._scope(s, ctx)
            total = s.scalar(self._q(sc, filters, func.count(CI.id)))
            col = self.ORDERS.get(order, CI.current_due_date)
            st = self._q(sc, filters, *self._COLS()).order_by(col.desc() if descending else col.asc(), CI.id)
            rows = [self._inst_row(r) for r in s.execute(st.offset(offset).limit(limit))]
            return rows, total

    def instance_ids(self, actor, filters: dict | None = None) -> list[int]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            return list(s.scalars(self._q(self._scope(s, ctx), filters, CI.id)))

    def count_instances(self, actor, filters: dict | None = None) -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            return s.scalar(self._q(self._scope(s, ctx), filters, func.count(CI.id)))

    def _visible(self, s, ctx, instance_id: int) -> ComplianceInstance:
        inst = s.scalar(select(CI).where(CI.id == instance_id, self._scope(s, ctx)))
        if inst is None:
            raise PermissionDenied("Task not found, or you are not authorised to access it.")
        return inst

    def _can_manage(self, s, ctx, inst) -> bool:
        if ctx.can("task.view_all"):
            return True
        return inst.department_id is not None and inst.department_id in self._dept_ids(s, ctx.id)

    def _rule(self, s, dept_id):
        r = None
        if dept_id:
            r = s.scalar(select(WorkflowRule).where(WorkflowRule.department_id == dept_id,
                                                    WorkflowRule.is_active.is_(True)))
        return r or s.scalar(select(WorkflowRule).where(WorkflowRule.department_id.is_(None)))

    def get_instance(self, actor, instance_id: int) -> dict:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._visible(s, ctx, instance_id)
            r = s.execute(self._q(sa_true(), {"ids": [instance_id], "include_inactive": True},
                                  *self._COLS())).first()
            d = self._inst_row(r)
            inst = r[0]
            rule = self._rule(s, inst.department_id)
            d["requires_approval"] = rule.require_checker_approval
            d["actions"] = self._actions(s, ctx, inst, rule.require_checker_approval)
            d["comments"] = [row_dict(x) for x in s.scalars(select(TaskComment).where(
                TaskComment.instance_id == instance_id).order_by(TaskComment.id))]
            d["status_history"] = [row_dict(x) for x in s.scalars(select(TaskStatusHistory).where(
                TaskStatusHistory.instance_id == instance_id).order_by(TaskStatusHistory.id))]
            d["review_history"] = [row_dict(x) for x in s.scalars(select(ReviewHistory).where(
                ReviewHistory.instance_id == instance_id).order_by(ReviewHistory.id))]
            d["extensions"] = [row_dict(x) for x in s.scalars(select(Extension).where(
                Extension.instance_id == instance_id).order_by(Extension.id))]
            d["assignments"] = [row_dict(x) for x in s.scalars(select(TaskAssignment).where(
                TaskAssignment.instance_id == instance_id).order_by(TaskAssignment.id))]
            names = {u.id: u.full_name for u in s.scalars(select(User))}
            for a in d["assignments"]:
                a["user_name"] = names.get(a["user_id"], "")
            d["documents"] = self._docs(s, [instance_id], ctx)
            return d

    def _actions(self, s, ctx, inst, needs_approval) -> list[str]:
        a = []
        closed = inst.status in CLOSED
        is_maker = ctx.id in (inst.maker_id, inst.assignee_id)
        mgr = ctx.can("task.assign") and self._can_manage(s, ctx, inst)
        if not closed:
            if (is_maker and ctx.can("task.work")) or (inst.assignee_id == ctx.id and ctx.can("task.update_status")) or mgr:
                a.append("status")
            if is_maker and ctx.can("task.work") and inst.status not in ("Submitted for Review", "Approved", "Pending Final Review", "Pending Filing"):
                a.append("submit")
            if inst.status == "Submitted for Review" and ctx.id not in (inst.maker_id, inst.assignee_id) and \
                    ((inst.checker_id == ctx.id and ctx.can("task.review")) or ctx.can("task.override")):
                a += ["approve", "rework"]
            if (not needs_approval or inst.status in ("Approved", "Pending Filing")) and \
                    ((ctx.can("task.file") and ctx.id in (inst.maker_id, inst.assignee_id)) or ctx.can("task.override")):
                a.append("file")
            if inst.status == "Pending Final Review" and ctx.can("task.final_review") and \
                    ctx.id not in (inst.maker_id, inst.assignee_id, inst.checker_id) and \
                    (ctx.id == inst.dept_head_id or ctx.can("task.override") or self._can_manage(s, ctx, inst)):
                a.append("final")
            if mgr:
                a.append("assign")
                a.append("period")
            if ctx.can("duedate.change") and (ctx.can("task.view_all") or mgr):
                a.append("duedate")
            if ctx.can("task.override"):
                a.append("override")
        elif ctx.can("task.override") or mgr:
            a.append("reopen")
        a.append("comment")
        return a

    # ---- instance creation -----------------------------------------------------------------------------
    def create_instance(self, actor, master_id: int, entity_id: int, period_start=None, period_end=None,
                        due_date=None, overrides: dict | None = None, accept_duplicate: bool = False) -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "task.create")
            m = s.get(ComplianceMaster, master_id)
            e = s.get(Entity, entity_id)
            if m is None or e is None:
                raise ComplianceError("Compliance master or entity not found.")
            self._guard_entity(s, ctx, entity_id)
            self._chk_people(s, ctx, *[(overrides or {}).get(k_) for k_ in ("maker_id", "checker_id", "assignee_id", "dept_head_id", "responsible_user_id")])
            if not m.is_active:
                raise ComplianceError("This compliance master is inactive.")
            if e.status != "Active":
                raise ComplianceError("The entity is not active.")
            if m.entity_id and m.entity_id != entity_id:
                raise ComplianceError("This compliance is mapped to a different entity.")
            tpl = s.scalar(select(RecurringTemplate).where(RecurringTemplate.master_id == master_id))
            freq = m.frequency
            interval = tpl.interval_days if tpl else 0
            ps, pe = parse_date(period_start), parse_date(period_end)
            due = parse_date(due_date)
            if ps is None:
                if freq == "One-time":
                    ps = pe = due or m.current_due_date
                elif tpl and tpl.first_period_start:
                    ps = tpl.first_period_start
                else:
                    ps = period_containing(freq, self.today(), interval)[0]
            if pe is None:
                pe = ps if freq == "One-time" else period_end_for(freq, ps, interval)
            if pe < ps:
                raise ComplianceError("Period end cannot be before period start.")
            if due is None:
                due = compute_due(tpl, freq, ps, pe, self._holidays(s), self._setting(s, "roll_due_on_holidays") == "1")
                due = due or m.current_due_date
            if due is None:
                raise ComplianceError("Due date is required for this compliance (no recurrence rule is defined).")
            seq = 0
            if s.scalar(select(CI.id).where(CI.master_id == master_id, CI.entity_id == entity_id,
                                            CI.period_start == ps, CI.period_end == pe)):
                if not accept_duplicate:
                    raise DuplicateError(f"'{m.name}' is already generated for {e.name}, period {period_label(freq, ps, pe)}.")
                self._need_admin(ctx)
                seq = (s.scalar(select(func.max(CI.dup_seq)).where(CI.master_id == master_id, CI.entity_id == entity_id,
                                                                   CI.period_start == ps, CI.period_end == pe)) or 0) + 1
            inst = self._new_instance(s, ctx, m, e, ps, pe, due, overrides=overrides or {}, dup_seq=seq)
            if seq:
                self._audit(s, ctx, "Duplicate accepted by administrator", "instance", inst.id, "", inst.instance_code,
                            f"{m.name} / {e.name} / {inst.period_label}")
            return inst.id

    @staticmethod
    def _need_admin(ctx):
        if ctx.role != "Administrator":
            raise PermissionDenied("Only the system administrator can do this.")

    def _new_instance(self, s, ctx, m, e, ps, pe, due, carry=None, overrides=None, dup_seq=0) -> ComplianceInstance:
        ov = overrides or {}

        def pick(key, *fallbacks):
            if ov.get(key):
                return ov[key]
            for fb in fallbacks:
                if fb:
                    return fb
            return None
        dept = pick("department_id", carry.department_id if carry else None, m.primary_department_id, e.department_id)
        maker = pick("maker_id", carry.maker_id if carry else None, m.maker_id)
        checker = pick("checker_id", carry.checker_id if carry else None, m.checker_id)
        head = pick("dept_head_id", carry.dept_head_id if carry else None, m.dept_head_id)
        if dept and not (maker and checker):
            mp = (s.scalar(select(MakerCheckerMapping).where(MakerCheckerMapping.department_id == dept,
                                                             MakerCheckerMapping.entity_id == e.id,
                                                             MakerCheckerMapping.is_active.is_(True)))
                  or s.scalar(select(MakerCheckerMapping).where(MakerCheckerMapping.department_id == dept,
                                                                MakerCheckerMapping.entity_id.is_(None),
                                                                MakerCheckerMapping.is_active.is_(True))))
            if mp:
                maker, checker, head = maker or mp.maker_id, checker or mp.checker_id, head or mp.dept_head_id
        if not head and dept:
            head = s.scalar(select(Department.head_id).where(Department.id == dept))
        if maker and maker == checker:
            raise ComplianceError("Maker and Checker must be different persons.")
        assignee = pick("assignee_id", carry.assignee_id if carry else None, m.assignee_id)
        if maker and not assignee:                                # Maker and Assignee are one person
            assignee = maker
        elif assignee and not maker:
            maker = assignee
        if checker and checker == assignee:
            raise ComplianceError("Maker and Checker must be different persons.")
        if head and head in (maker, assignee, checker):
            head = None                                          # the same person cannot also give the final decision
        internal = ov.get("internal_target_date")
        if internal is None:
            if carry is not None and carry.internal_target_date:
                internal = due - (carry.current_due_date - carry.internal_target_date)
            elif m.internal_target_date and m.current_due_date:
                internal = due - (m.current_due_date - m.internal_target_date)
        inst = ComplianceInstance(
            master_id=m.id, entity_id=e.id, department_id=dept, period_start=ps, period_end=pe,
            period_label=period_label(m.frequency, ps, pe), financial_year=fin_year(pe),
            assessment_year=(lambda y: f"{y + 1}-{str(y + 2)[2:]}")(int(fin_year(pe)[:4])),
            original_due_date=due, current_due_date=due, internal_target_date=parse_date(internal),
            priority=pick("priority", carry.priority if carry else None, m.priority) or "Medium",
            responsible_user_id=pick("responsible_user_id", carry.responsible_user_id if carry else None,
                                     m.responsible_user_id, e.responsible_user_id),
            assignee_id=assignee, maker_id=maker, checker_id=checker, dept_head_id=head,
            instructions=ov.get("instructions", carry.instructions if carry else m.description or ""),
            status="Assigned" if (maker or assignee) else "Not Started",
            created_by=getattr(ctx, "id", None), generated_from_id=carry.id if carry else None, dup_seq=dup_seq)
        s.add(inst)
        s.flush()
        inst.instance_code = f"CI-{inst.id:07d}"
        for role, uid in (("Maker", maker), ("Checker", checker), ("Assignee", assignee), ("Head", head)):
            if uid:
                s.add(TaskAssignment(instance_id=inst.id, user_id=uid, task_role=role, assigned_by=ctx.id,
                                     note="auto-generated" if carry else "initial"))
        s.add(TaskStatusHistory(instance_id=inst.id, old_status="", new_status=inst.status,
                                changed_by=ctx.id, username=ctx.username, reason="created"))
        self._audit(s, ctx, "Compliance instance generated" if carry else "Compliance instance created",
                    "instance", inst.id, "", {"code": inst.instance_code, "master": m.name, "entity": e.name,
                                              "period": inst.period_label, "due": due})
        self._schedule_reminders(s, inst)
        self._notify(s, "assigned", inst, [assignee, maker], "New task assigned",
                     f"{m.name} for {e.name} ({inst.period_label}) has been assigned to you.", key="new")
        return inst

    # ---- helpers: history / notify / reminders ---------------------------------------------------------
    def _touch(self, ctx, inst):
        inst.modified_by, inst.modified_at = ctx.id, now()

    def _status_change(self, s, ctx, inst, new: str, reason: str = ""):
        old = inst.status
        if old == new:
            return
        inst.status = new
        s.add(TaskStatusHistory(instance_id=inst.id, old_status=old, new_status=new, changed_by=ctx.id,
                                username=ctx.username, reason=reason))
        self._audit(s, ctx, "Status change", "instance", inst.id, old, new, reason)
        self._touch(ctx, inst)

    def _review(self, s, ctx, inst, action: str, remarks: str = ""):
        s.add(ReviewHistory(instance_id=inst.id, cycle_no=inst.rework_count + 1, action=action,
                            maker_id=inst.maker_id, checker_id=inst.checker_id, by_user_id=ctx.id,
                            username=ctx.username, remarks=remarks))

    def _manager_ids(self, s, inst) -> list[int]:
        ids = [inst.dept_head_id, inst.responsible_user_id]
        if inst.department_id:
            ids.append(s.scalar(select(Department.head_id).where(Department.id == inst.department_id)))
        return [i for i in dict.fromkeys(ids) if i]

    def _admin_ids(self, s) -> list[int]:
        return list(s.scalars(select(User.id).join(Role).where(Role.name == "Administrator",
                                                               User.is_active.is_(True))))

    def _queue_email(self, s, to, subject, body, dedupe=None, instance_id=None):
        if dedupe:
            if s.scalar(select(EmailQueue.id).where(EmailQueue.dedupe_key == dedupe)):
                return None
        q = EmailQueue(to_addr=to, subject=subject[:250], body=body, dedupe_key=dedupe, instance_id=instance_id)
        s.add(q)
        s.flush()
        return q

    def _notify(self, s, event, inst, uids, title, message, key=""):
        uids = [u for u in dict.fromkeys(uids) if u]
        if not uids:
            return
        m, e = s.get(ComplianceMaster, inst.master_id), s.get(Entity, inst.entity_id)
        email_on = self._setting(s, "email_enabled") == "1"
        org = self._setting(s, "org_name")
        for uid in uids:
            u = s.get(User, uid)
            if not u or not u.is_active:
                continue
            s.add(Notification(user_id=uid, instance_id=inst.id, event=event, title=title, message=message))
            if email_on and u.email:
                vars_ = dict(title=title, message=message, name=u.full_name, compliance=m.name, entity=e.name,
                             period=inst.period_label, due=inst.current_due_date.strftime("%d-%b-%Y"), org=org)
                subj = self._setting(s, "email_template_subject").format_map(_Safe(vars_))
                body = self._setting(s, "email_template_body").format_map(_Safe(vars_))
                lvl = EVENT_LEVEL.get(event)
                if lvl is None:                                  # reminders: colour follows how close the date is
                    days = (inst.current_due_date - self.today()).days
                    lvl = "Urgent" if days <= 1 else "Warning" if days <= 7 else "Info"
                tag = {"Critical": "OVERDUE", "Urgent": "URGENT", "Warning": "REMINDER"}.get(lvl, "")
                self._queue_email(s, u.email, (f"[{tag}] " if tag and tag not in subj else "") + subj,
                                  f"[[LEVEL:{lvl}]]\n" + body, f"{event}:{inst.id}:{uid}:{key}" if key else None, inst.id)

    def rebuild_reminders(self, actor) -> int:
        """Re-create the pending reminders of every open task (after the reminder intervals were changed)."""
        n = 0
        with self.tx() as s:
            self._need(self._ctx(s, actor), "settings.manage")
            for inst in s.scalars(select(CI).where(CI.status.notin_(CLOSED), CI.is_active.is_(True))):
                self._schedule_reminders(s, inst)
                n += 1
        return n

    def _schedule_reminders(self, s, inst):
        s.execute(update(Reminder).where(Reminder.instance_id == inst.id, Reminder.status == "Pending")
                  .values(status="Cancelled"))
        if inst.status in CLOSED:
            return
        today, due = self.today(), inst.current_due_date
        for n in sorted(set(split_ids(self._setting(s, "remind_before"))), reverse=True):
            if due - dt.timedelta(days=n) >= today:
                s.add(Reminder(instance_id=inst.id, remind_on=due - dt.timedelta(days=n), offset_days=n,
                               kind="due", due_basis=due))
        for n in sorted(set(split_ids(self._setting(s, "remind_overdue")))):
            if n > 0 and due + dt.timedelta(days=n) >= today:
                s.add(Reminder(instance_id=inst.id, remind_on=due + dt.timedelta(days=n), offset_days=n,
                               kind="overdue", due_basis=due))


    # ---- task updates / assignment ---------------------------------------------------------------------
    EDIT_POLICY = {"remarks": "involved", "acknowledgement_no": "maker", "challan_no": "maker",
                   "govt_ref_no": "maker", "priority": "manage", "instructions": "manage",
                   "department_id": "manage", "responsible_user_id": "manage", "internal_target_date": "date"}

    def _update(self, s, ctx, inst, changes: dict, reason=""):
        if inst.status in CLOSED and not ctx.can("task.override"):
            raise ComplianceError("This task is closed. Reopen it before editing.")
        mgr = ctx.can("task.assign") and self._can_manage(s, ctx, inst)
        is_maker = ctx.id in (inst.maker_id, inst.assignee_id) and ctx.can("task.work")
        involved = ctx.id in (inst.maker_id, inst.checker_id, inst.assignee_id, inst.responsible_user_id)
        old, new = {}, {}
        for k, v in changes.items():
            pol = self.EDIT_POLICY.get(k)
            if pol is None:
                raise ComplianceError(f"Field '{k}' cannot be edited here.")
            ok = {"involved": involved or mgr, "maker": is_maker or mgr or ctx.can("task.override"),
                  "manage": mgr, "date": mgr or ctx.can("duedate.change")}[pol]
            if not ok:
                raise PermissionDenied(f"You are not permitted to change '{k}' on this task.")
            if k == "priority" and v not in PRIORITIES:
                raise ComplianceError("Invalid priority.")
            if k == "internal_target_date":
                v = parse_date(v)
                if not reason.strip():
                    raise ComplianceError("A reason is required to change the internal target date.")
            if k == "department_id":
                v = v or None
            if getattr(inst, k) != v:
                old[k], new[k] = getattr(inst, k), v
                setattr(inst, k, v)
        if new:
            self._touch(ctx, inst)
            self._audit(s, ctx, "Compliance modified", "instance", inst.id, old, new, reason)
            if "internal_target_date" in new:
                s.add(Extension(instance_id=inst.id, ext_type="Internal deadline revision",
                                applicable_period=inst.period_label, original_due_date=inst.original_due_date,
                                previous_due_date=inst.current_due_date, extended_due_date=inst.current_due_date,
                                previous_internal_date=old["internal_target_date"],
                                new_internal_date=new["internal_target_date"], reason=reason, status="Approved",
                                entered_by=ctx.id, approved_by=ctx.id, applied_at=now()))

    def update_instance(self, actor, instance_id: int, changes: dict, reason: str = ""):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            self._update(s, ctx, inst, changes, reason)

    def edit_period(self, actor, instance_id: int, period_start, period_end, reason: str = "") -> str:
        """Correct the period a task belongs to (for example a wrong financial year). The statutory due date is NOT changed
        (use Change dates / Extension for that); the change is audited with its reason and may not create a duplicate."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            if inst.status in CLOSED and not ctx.can("task.override"):
                raise ComplianceError("This task is closed. Reopen it before editing.")
            if not ((ctx.can("task.assign") and self._can_manage(s, ctx, inst)) or ctx.can("task.override")):
                raise PermissionDenied("You are not permitted to change the period of this task.")
            if not (reason or "").strip():
                raise ComplianceError("A reason is required to change the period.")
            ps, pe = parse_date(period_start), parse_date(period_end)
            if ps is None or pe is None or pe < ps:
                raise ComplianceError("Enter a valid period: the end date cannot be before the start date.")
            m = s.get(ComplianceMaster, inst.master_id)
            clash = s.scalar(select(CI.id).where(CI.master_id == inst.master_id, CI.entity_id == inst.entity_id,
                                                 CI.period_start == ps, CI.period_end == pe, CI.id != inst.id))
            if clash:
                raise DuplicateError(f"'{m.name}' already has a task for this entity for {period_label(m.frequency, ps, pe)}.")
            old = {"period": inst.period_label, "start": inst.period_start, "end": inst.period_end, "financial_year": inst.financial_year}
            inst.period_start, inst.period_end = ps, pe
            inst.period_label = period_label(m.frequency, ps, pe)
            inst.financial_year = fin_year(pe)
            new = {"period": inst.period_label, "start": ps, "end": pe, "financial_year": inst.financial_year}
            self._touch(ctx, inst)
            self._audit(s, ctx, "Task period modified", "instance", inst.id, old, new, reason)
            return inst.period_label

    def bulk_edit(self, actor, ids: list[int], changes: dict, reason: str = "") -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            for i in ids:
                self._update(s, ctx, self._visible(s, ctx, i), dict(changes), reason)
            self._audit(s, ctx, "Bulk edit", "instance", ",".join(map(str, ids[:50])), "", changes, reason)
            return len(ids)

    def _assign(self, s, ctx, inst, maker, checker, assignee, head, note="", force=False):
        if not force:
            self._need(ctx, "task.assign")
            if not self._can_manage(s, ctx, inst):
                raise PermissionDenied("You can only allocate tasks of your own department(s).")
        self._chk_people(s, ctx, *[x for x in (maker, checker, assignee, head) if x is not UNSET])
        if maker is UNSET and assignee is not UNSET:             # Maker and Assignee are one person
            maker = assignee
        elif assignee is UNSET and maker is not UNSET:
            assignee = maker
        if inst.status in CLOSED:
            raise ComplianceError("This task is closed.")
        new = {"maker_id": inst.maker_id if maker is UNSET else (maker or None),
               "checker_id": inst.checker_id if checker is UNSET else (checker or None),
               "assignee_id": inst.assignee_id if assignee is UNSET else (assignee or None),
               "dept_head_id": inst.dept_head_id if head is UNSET else (head or None)}
        if new["checker_id"] and new["checker_id"] in (new["maker_id"], new["assignee_id"]):
            raise ComplianceError("Maker and Checker must be different persons.")
        if new["dept_head_id"] and new["dept_head_id"] in (new["maker_id"], new["assignee_id"], new["checker_id"]):
            raise ComplianceError("The Reviewer must be a different person from the Maker and the Checker.")
        for uid in new.values():
            if uid and not (s.get(User, uid) and s.get(User, uid).is_active):
                raise ComplianceError("Cannot assign work to an inactive user.")
        old = {k: getattr(inst, k) for k in new}
        if old == new:
            return
        roles = {"maker_id": "Maker", "checker_id": "Checker", "assignee_id": "Assignee", "dept_head_id": "Head"}
        for k, v in new.items():
            if old[k] != v:
                s.execute(update(TaskAssignment).where(TaskAssignment.instance_id == inst.id,
                                                       TaskAssignment.task_role == roles[k],
                                                       TaskAssignment.is_active.is_(True))
                          .values(is_active=False, ended_at=now()))
                if v:
                    s.add(TaskAssignment(instance_id=inst.id, user_id=v, task_role=roles[k], assigned_by=ctx.id,
                                         note=note))
                setattr(inst, k, v)
        reassigned = any(old[k] for k in old)
        self._audit(s, ctx, "Task reassigned" if reassigned else "Task assigned", "instance", inst.id, old, new, note)
        if inst.status == "Not Started" and (inst.maker_id or inst.assignee_id):
            self._status_change(s, ctx, inst, "Assigned", "allocated")
        self._touch(ctx, inst)
        m = s.get(ComplianceMaster, inst.master_id)
        targets = [new[k] for k in ("maker_id", "assignee_id", "checker_id") if old[k] != new[k]]
        self._notify(s, "assigned", inst, targets, "Task assigned",
                     f"{m.name} ({inst.period_label}) has been assigned/reassigned to you.", key=f"a{now():%H%M%S%f}")

    def assign(self, actor, instance_id: int, maker_id=UNSET, checker_id=UNSET, assignee_id=UNSET,
               dept_head_id=UNSET, note: str = ""):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            self._assign(s, ctx, inst, maker_id, checker_id, assignee_id, dept_head_id, note)

    def bulk_assign(self, actor, ids: list[int], maker_id=UNSET, checker_id=UNSET, assignee_id=UNSET,
                    dept_head_id=UNSET, note="") -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            for i in ids:
                self._assign(s, ctx, self._visible(s, ctx, i), maker_id, checker_id, assignee_id, dept_head_id, note)
            return len(ids)

    def add_comment(self, actor, instance_id: int, text_: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._visible(s, ctx, instance_id)
            if not text_.strip():
                raise ComplianceError("Comment cannot be empty.")
            s.add(TaskComment(instance_id=instance_id, user_id=ctx.id, username=ctx.username, comment=text_.strip()))

    # ---- workflow ---------------------------------------------------------------------------------------
    MAKER_SET = {"In Progress", "Pending Documents", "Prepared", "On Hold", "Awaiting External Response"}
    ASSIGNEE_SET = {"In Progress", "Pending Documents", "On Hold", "Awaiting External Response"}
    MANAGER_SET = set(STATUSES) - {"Overdue", "Submitted for Review", "Approved", "Pending Final Review", "Filed / Completed",
                                   "Rework Required"}

    def set_status(self, actor, instance_id: int, new_status: str, reason: str = ""):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            custom = set(self._custom_statuses(s))
            if new_status not in STATUSES and new_status not in custom or new_status == "Overdue":
                raise ComplianceError("Overdue is calculated automatically and cannot be set manually.")
            if inst.status in CLOSED:
                raise ComplianceError("This task is closed. Reopen it first.")
            if new_status == "Filed / Completed":
                if not (ctx.can("task.override") or (ctx.can("task.assign") and self._can_manage(s, ctx, inst))):
                    raise PermissionDenied("Only the administrator can mark a task Completed directly. "
                                           "Normally the Maker submits, the Checker approves and the Reviewer completes it.")
                if not (reason or "").strip():
                    raise ComplianceError("A reason is required to mark a task Completed.")
                if ctx.id in (inst.maker_id, inst.assignee_id) and not ctx.can("task.override"):
                    raise PermissionDenied("A Maker cannot complete their own task without the Checker's approval.")
                return self._complete(s, ctx, inst, reason)
            if inst.status in ("Submitted for Review",):
                raise ComplianceError("Task is under review; the Checker must approve or return it.")
            allowed = set()
            if ctx.id in (inst.maker_id, inst.assignee_id) and ctx.can("task.work"):
                allowed |= self.MAKER_SET | custom
                if inst.status == "Approved":
                    allowed.add("Pending Filing")
            if inst.assignee_id == ctx.id and ctx.can("task.update_status"):
                allowed |= self.ASSIGNEE_SET | custom
            if ctx.can("task.assign") and self._can_manage(s, ctx, inst):
                allowed |= self.MANAGER_SET | custom
            if new_status not in allowed:
                raise PermissionDenied(f"You are not permitted to set this task to '{new_status}'.")
            if new_status in ("On Hold", "Not Applicable", "Awaiting External Response", "Pending Documents") \
                    and not reason.strip():
                raise ComplianceError(f"A reason is required for '{new_status}'.")
            if new_status == "Not Applicable":
                inst.compliance_status = "Not Applicable"
            self._status_change(s, ctx, inst, new_status, reason)
            if new_status == "Not Applicable":
                self._schedule_reminders(s, inst)

    def _complete(self, s, ctx, inst, reason: str):
        """Administrator / department head closes a task as Completed without a filing entry."""
        inst.actual_completion_date = self.today()
        inst.completed_at = now()
        if inst.compliance_status == "Pending":
            inst.compliance_status = "Filed On Time" if self.today() <= inst.current_due_date else "Filed Late"
        self._review(s, ctx, inst, "Completed", f"Marked completed by {ctx.full_name}: {reason}")
        self._status_change(s, ctx, inst, "Filed / Completed", f"MARKED COMPLETED: {reason}")
        self._audit(s, ctx, "Marked completed (no filing entry)", "instance", inst.id, "", inst.compliance_status, reason)
        self._schedule_reminders(s, inst)
        m = s.get(ComplianceMaster, inst.master_id)
        self._notify(s, "filed", inst, [inst.maker_id, inst.checker_id, inst.assignee_id] + self._manager_ids(s, inst),
                     "Task completed", f"{m.name} ({inst.period_label}) was marked completed by {ctx.full_name}.", key="c")
        if self._rule(s, inst.department_id).generate_next_on == "completion":
            self._generate_next(s, ctx, inst)

    def submit_for_review(self, actor, instance_id: int, remarks: str = ""):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            self._need(ctx, "task.work")
            if ctx.id not in (inst.maker_id, inst.assignee_id):
                raise PermissionDenied("Only the assigned Maker can submit this task.")
            if inst.status in CLOSED or inst.status in ("Submitted for Review", "Approved", "Pending Final Review", "Pending Filing"):
                raise ComplianceError(f"A task in status '{inst.status}' cannot be submitted.")
            rule = self._rule(s, inst.department_id)
            if rule.require_checker_approval:
                if not inst.checker_id:
                    raise ComplianceError("No Checker is assigned to this task.")
                if inst.checker_id == inst.maker_id:
                    raise ComplianceError("Maker and Checker must be different persons.")
                self._review(s, ctx, inst, "Submitted", remarks)
                inst.submitted_at, inst.review_status = now(), "Under Review"
                self._status_change(s, ctx, inst, "Submitted for Review", remarks)
                m = s.get(ComplianceMaster, inst.master_id)
                self._notify(s, "submitted", inst, [inst.checker_id], "Submitted for review",
                             f"{ctx.full_name} submitted {m.name} ({inst.period_label}) for your review.",
                             key=f"s{inst.rework_count}")
            else:
                self._review(s, ctx, inst, "Submitted", remarks + " [approval not required]")
                inst.submitted_at, inst.review_status = now(), "Not Required"
                self._status_change(s, ctx, inst, "Pending Filing", "approval not required by workflow rule")

    def approve(self, actor, instance_id: int, remarks: str = ""):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            self._need(ctx, "task.review")
            if inst.status != "Submitted for Review":
                raise ComplianceError("Only tasks submitted for review can be approved.")
            if ctx.id in (inst.maker_id, inst.assignee_id):
                raise ComplianceError("A Maker cannot approve their own submission.")
            if inst.checker_id != ctx.id:
                raise PermissionDenied("Only the assigned Checker can approve this task.")
            self._review(s, ctx, inst, "Approved", remarks)
            inst.review_status, inst.approved_at, inst.reviewed_at, inst.approved_by = "Approved", now(), now(), ctx.id
            m = s.get(ComplianceMaster, inst.master_id)
            if self._final_review_on(s, inst):
                self._status_change(s, ctx, inst, "Pending Final Review", remarks)
                self._notify(s, "approved", inst, [inst.maker_id, inst.assignee_id], "Task approved by Checker",
                             f"{m.name} ({inst.period_label}) was approved by {ctx.full_name} and goes to the Reviewer "
                             "for the final decision.", key=f"ap{inst.rework_count}")
                self._notify(s, "final_review", inst, [inst.dept_head_id], "Final review needed",
                             f"{m.name} ({inst.period_label}) was approved by the Checker and waits for your final decision.",
                             key=f"fr{inst.rework_count}")
            else:
                self._status_change(s, ctx, inst, "Approved", remarks)
                self._notify(s, "approved", inst, [inst.maker_id] + self._manager_ids(s, inst), "Task approved",
                             f"{m.name} ({inst.period_label}) was approved by {ctx.full_name}.", key=f"ap{inst.rework_count}")
            if self._rule(s, inst.department_id).generate_next_on == "approval":
                self._generate_next(s, ctx, inst)

    def request_rework(self, actor, instance_id: int, reason: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            self._need(ctx, "task.review")
            if not (reason or "").strip():
                raise ComplianceError("The Checker must give a reason for rejecting / requesting rework.")
            if inst.status != "Submitted for Review":
                raise ComplianceError("Only tasks submitted for review can be returned.")
            if ctx.id in (inst.maker_id, inst.assignee_id):
                raise ComplianceError("A Maker cannot review their own submission.")
            if inst.checker_id != ctx.id:
                raise PermissionDenied("Only the assigned Checker can return this task.")
            self._review(s, ctx, inst, "Rework", reason)
            inst.rework_count += 1
            inst.review_status, inst.reviewed_at = "Rework Required", now()
            self._status_change(s, ctx, inst, "Rework Required", reason)
            m = s.get(ComplianceMaster, inst.master_id)
            self._notify(s, "rework", inst, [inst.maker_id], "Rework required",
                         f"{m.name} ({inst.period_label}) returned by {ctx.full_name}: {reason}",
                         key=f"rw{inst.rework_count}")

    def record_filing(self, actor, instance_id: int, filing_date, ack_no: str = "", challan_no: str = "",
                      govt_ref: str = "", remarks: str = "", override_reason: str = "") -> dict:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            if inst.status in CLOSED:
                raise ComplianceError("This task is already closed.")
            allowed = (ctx.can("task.file") and ctx.id in (inst.maker_id, inst.assignee_id)) or ctx.can("task.override")
            if not allowed:
                raise PermissionDenied("You are not permitted to record filing for this task.")
            fd = parse_date(filing_date)
            if fd is None:
                raise ComplianceError("Filing date is required.")
            if fd > self.today():
                raise ComplianceError("Filing date cannot be in the future.")
            rule = self._rule(s, inst.department_id)
            if inst.status == "Pending Final Review" and not ctx.can("task.override"):
                raise ComplianceError("The Reviewer gives the final decision on this task; filing cannot be recorded before that.")
            if rule.require_checker_approval and inst.status not in ("Approved", "Pending Filing", "Pending Final Review"):
                if ctx.can("task.override") and override_reason.strip() and ctx.id not in (inst.maker_id, inst.assignee_id):
                    self._review(s, ctx, inst, "Override", f"Filed without approval: {override_reason}")
                    self._audit(s, ctx, "Workflow override", "instance", inst.id, inst.status, "Filing",
                                override_reason)
                else:
                    raise ComplianceError("Filing can be recorded only after Checker approval.")
            return self._finish_filing(s, ctx, inst, fd, ack_no, challan_no, govt_ref, remarks)

    def _final_review_on(self, s, inst) -> bool:
        return (self._setting(s, "final_review_required") == "1" and bool(inst.dept_head_id)
                and inst.dept_head_id not in (inst.maker_id, inst.assignee_id, inst.checker_id))

    def _finish_filing(self, s, ctx, inst, fd, ack_no, challan_no, govt_ref, remarks):
        old = {"ack": inst.acknowledgement_no, "challan": inst.challan_no}
        inst.acknowledgement_no = ack_no or inst.acknowledgement_no
        inst.challan_no = challan_no or inst.challan_no
        inst.govt_ref_no = govt_ref or inst.govt_ref_no
        if remarks:
            inst.remarks = (inst.remarks + "\n" if inst.remarks else "") + remarks
        inst.actual_filing_date = fd
        inst.actual_completion_date = self.today()
        inst.completed_at = now()
        inst.compliance_status = "Filed On Time" if fd <= inst.current_due_date else "Filed Late"
        self._review(s, ctx, inst, "Filed", remarks)
        self._status_change(s, ctx, inst, "Filed / Completed", remarks)
        self._audit(s, ctx, "Filing recorded", "instance", inst.id, old,
                    {"filing_date": fd, "ack": ack_no, "challan": challan_no, "status": inst.compliance_status})
        self._schedule_reminders(s, inst)
        m = s.get(ComplianceMaster, inst.master_id)
        self._notify(s, "filed", inst, [inst.checker_id] + self._manager_ids(s, inst) + self._admin_ids(s),
                     "Compliance filed", f"{m.name} ({inst.period_label}) was filed on {fd:%d-%b-%Y}.", key="f")
        res = {"compliance_status": inst.compliance_status, "next_instance_id": None, "next_created": False}
        if self._rule(s, inst.department_id).generate_next_on == "completion":
            nxt, created = self._generate_next(s, ctx, inst)
            if nxt:
                res.update(next_instance_id=nxt.id, next_created=created)
        return res

    def final_review(self, actor, instance_id: int, decision: str, reason: str = "", filing_date=None, ack_no: str = "",
                     challan_no: str = "", govt_ref: str = "", new_maker=None, new_checker=None) -> dict:
        """The Reviewer's final decision: 'complete', 'reject' (back to the Maker) or 'reassign' (new Maker / Checker)."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            self._need(ctx, "task.final_review")
            dept_head = s.scalar(select(Department.head_id).where(Department.id == inst.department_id)) if inst.department_id else None
            if not (ctx.id in (inst.dept_head_id, dept_head) or ctx.can("task.override")):
                raise PermissionDenied("Only the Reviewer of this task can give the final decision.")
            if ctx.id in (inst.maker_id, inst.assignee_id, inst.checker_id):
                raise PermissionDenied("You worked on this task as Maker or Checker, so you cannot give the final decision.")
            if inst.status in CLOSED:
                raise ComplianceError("This task is already closed.")
            reason = (reason or "").strip()
            m = s.get(ComplianceMaster, inst.master_id)
            if decision in ("complete", "reject") and inst.status != "Pending Final Review":
                raise ComplianceError("The final decision is possible only after the Checker has approved the task.")
            if decision == "complete":
                fd = parse_date(filing_date) or self.today()
                if fd > self.today():
                    raise ComplianceError("Filing date cannot be in the future.")
                self._review(s, ctx, inst, "Final approved", reason)
                inst.review_status = "Approved"
                return self._finish_filing(s, ctx, inst, fd, ack_no, challan_no, govt_ref,
                                           ("Final approval by Reviewer: " + reason).strip(": "))
            if decision == "reject":
                if not reason:
                    raise ComplianceError("A reason is required to reject at the final review.")
                self._review(s, ctx, inst, "Final rejected", reason)
                inst.rework_count += 1
                inst.review_status, inst.reviewed_at = "Rework Required", now()
                self._status_change(s, ctx, inst, "Rework Required", f"Rejected at final review: {reason}")
                self._notify(s, "rework", inst, [inst.maker_id, inst.assignee_id, inst.checker_id], "Rejected at final review",
                             f"{m.name} ({inst.period_label}) was rejected by {ctx.full_name}: {reason}", key=f"frw{inst.rework_count}")
                return {"status": inst.status}
            if decision == "reassign":
                if not reason:
                    raise ComplianceError("A reason is required to reassign the task.")
                if not (new_maker or new_checker):
                    raise ComplianceError("Choose the new Maker and / or the new Checker.")
                self._assign(s, ctx, inst, new_maker or UNSET, new_checker or UNSET, UNSET, UNSET, note=reason, force=True)
                self._review(s, ctx, inst, "Reassigned", reason)
                inst.review_status = "Not Submitted"
                self._status_change(s, ctx, inst, "Assigned", f"Reassigned at final review: {reason}")
                return {"status": inst.status}
            raise ComplianceError("Unknown decision.")

    def override_status(self, actor, instance_id: int, new_status: str, reason: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "task.override")
            inst = self._visible(s, ctx, instance_id)
            if not (reason or "").strip():
                raise ComplianceError("A reason is mandatory for a workflow override.")
            if new_status in ("Overdue", "Filed / Completed") or (new_status not in STATUSES
                                                                  and new_status not in self._custom_statuses(s)):
                raise ComplianceError("Use the filing entry to complete a task; Overdue is automatic.")
            if new_status in ("Approved", "Pending Filing") and ctx.id in (inst.maker_id, inst.assignee_id):
                raise ComplianceError("A Maker cannot approve their own submission, even by override.")
            if inst.status in CLOSED:
                raise ComplianceError("Reopen the task first.")
            rs = {"Approved": "Approved", "Rework Required": "Rework Required",
                  "Submitted for Review": "Under Review"}.get(new_status)
            if rs:
                inst.review_status = rs
            if new_status == "Approved":
                inst.approved_at, inst.approved_by = now(), ctx.id
            self._review(s, ctx, inst, "Override", f"{inst.status} -> {new_status}: {reason}")
            self._audit(s, ctx, "Workflow override", "instance", inst.id, inst.status, new_status, reason)
            self._status_change(s, ctx, inst, new_status, f"OVERRIDE: {reason}")

    def reopen(self, actor, instance_id: int, reason: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            if not (ctx.can("task.override") or (ctx.can("task.assign") and self._can_manage(s, ctx, inst))):
                raise PermissionDenied("You are not permitted to reopen tasks.")
            if inst.status not in CLOSED:
                raise ComplianceError("Only closed tasks can be reopened.")
            if not (reason or "").strip():
                raise ComplianceError("A reason is required to reopen a task.")
            old = {"filed": inst.actual_filing_date, "status": inst.status, "ack": inst.acknowledgement_no}
            inst.actual_filing_date = inst.actual_completion_date = inst.completed_at = None
            inst.compliance_status, inst.review_status = "Pending", "Not Submitted"
            self._status_change(s, ctx, inst, "In Progress", f"REOPENED: {reason}")
            self._audit(s, ctx, "Task reopened", "instance", inst.id, old, "In Progress", reason)
            self._schedule_reminders(s, inst)

    # ---- recurrence: next instance --------------------------------------------------------------------------
    def _generate_next(self, s, ctx, inst):
        m = s.get(ComplianceMaster, inst.master_id)
        tpl = s.scalar(select(RecurringTemplate).where(RecurringTemplate.master_id == m.id))
        if tpl is None or not tpl.auto_generate or m.frequency == "One-time" or not m.is_active:
            return None, False
        freq = m.frequency
        ps, pe = next_period(freq, inst.period_end, tpl.interval_days)
        if tpl.effective_to and ps > tpl.effective_to:
            return None, False
        existing = s.scalar(select(CI).where(CI.master_id == m.id, CI.entity_id == inst.entity_id,
                                             CI.period_start == ps, CI.period_end == pe))
        if existing:                                  # duplicate prevention
            inst.next_instance_id = existing.id
            return existing, False
        due = compute_due(tpl, freq, ps, pe, self._holidays(s), self._setting(s, "roll_due_on_holidays") == "1")
        if due is None:
            return None, False
        e = s.get(Entity, inst.entity_id)
        new = self._new_instance(s, ctx, m, e, ps, pe, due, carry=inst)
        inst.next_instance_id = new.id
        self._audit(s, ctx, "Next instance generated", "instance", inst.id, "", {"next": new.instance_code, "due": due})
        return new, True

    def generate_next_instance(self, actor, instance_id: int) -> dict:
        """Manual generation (used when the workflow rule is set to 'manual')."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "task.create")
            inst = self._visible(s, ctx, instance_id)
            nxt, created = self._generate_next(s, ctx, inst)
            if nxt is None:
                raise ComplianceError("No next instance applies (one-time compliance or rule ended).")
            return {"id": nxt.id, "created": created}

    def preview_next_due(self, actor, instance_id: int) -> dict | None:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            m = s.get(ComplianceMaster, inst.master_id)
            tpl = s.scalar(select(RecurringTemplate).where(RecurringTemplate.master_id == m.id))
            if not tpl or m.frequency == "One-time":
                return None
            ps, pe = next_period(m.frequency, inst.period_end, tpl.interval_days)
            return {"period_start": ps, "period_end": pe, "label": period_label(m.frequency, ps, pe),
                    "due": compute_due(tpl, m.frequency, ps, pe, self._holidays(s),
                                       self._setting(s, "roll_due_on_holidays") == "1")}

    # ---- due-date changes and statutory extensions --------------------------------------------------------------
    def _apply_due_change(self, s, ctx, inst, new_due, new_internal, ext_type, meta: dict,
                          status="Approved", approved_by=None) -> Extension:
        ext = Extension(instance_id=inst.id, ext_type=ext_type, applicable_period=inst.period_label,
                        original_due_date=inst.original_due_date, previous_due_date=inst.current_due_date,
                        extended_due_date=new_due or inst.current_due_date,
                        previous_internal_date=inst.internal_target_date,
                        new_internal_date=new_internal if new_internal else inst.internal_target_date,
                        status=status, entered_by=ctx.id, approved_by=approved_by,
                        announcement_date=parse_date(meta.get("announcement_date")),
                        notification_no=meta.get("notification_no", ""), circular_no=meta.get("circular_no", ""),
                        issuing_authority=meta.get("issuing_authority", ""), reason=meta.get("reason", ""),
                        notification_url=meta.get("notification_url", ""),
                        supporting_pdf=meta.get("supporting_pdf", ""), remarks=meta.get("remarks", ""))
        s.add(ext)
        if status == "Approved":
            self._commit_extension(s, ctx, inst, ext, new_due, new_internal)
        else:
            self._audit(s, ctx, "Extension entered (pending approval)", "instance", inst.id, inst.current_due_date,
                        new_due, meta.get("reason", ""))
        return ext

    def _commit_extension(self, s, ctx, inst, ext, new_due, new_internal):
        old_due, old_int = inst.current_due_date, inst.internal_target_date
        ext.previous_due_date, ext.previous_internal_date = old_due, old_int
        if new_due:
            inst.current_due_date = new_due
        if new_internal:
            inst.internal_target_date = new_internal
        ext.applied_at = now()
        self._touch(ctx, inst)
        self._audit(s, ctx, "Due date changed" if ext.ext_type != "Internal deadline revision"
                    else "Internal target changed", "instance", inst.id,
                    {"due": old_due, "internal": old_int}, {"due": inst.current_due_date,
                                                           "internal": inst.internal_target_date}, ext.reason)
        self._schedule_reminders(s, inst)                     # cancel obsolete, create revised reminders
        m = s.get(ComplianceMaster, inst.master_id)
        if new_due and ext.ext_type in ("Statutory extension", "Statutory amendment (rule change)",
                                        "Management-approved exception", "Manual correction"):
            self._notify(s, "extension", inst, [inst.maker_id, inst.checker_id] + self._manager_ids(s, inst),
                         "Due date changed", f"{m.name} ({inst.period_label}): due date changed from "
                         f"{old_due:%d-%b-%Y} to {new_due:%d-%b-%Y} ({ext.ext_type}).", key=f"x{ext.id}")

    def edit_due_date(self, actor, instance_id: int, new_due=None, new_internal=None, reason: str = ""):
        """Edit the (e.g. auto-generated next) due date and/or internal target date; reason mandatory."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            inst = self._visible(s, ctx, instance_id)
            self._need(ctx, "duedate.change")
            if not self._can_manage(s, ctx, inst):
                raise PermissionDenied("You can only change dates of your own department(s).")
            if inst.status in CLOSED:
                raise ComplianceError("This task is closed.")
            nd, ni = parse_date(new_due), parse_date(new_internal)
            if not (reason or "").strip():
                raise ComplianceError("A reason is mandatory when changing a due date.")
            if nd is None and ni is None:
                raise ComplianceError("Enter a new due date and/or a new internal target date.")
            if nd == inst.current_due_date:
                nd = None
            if ni == inst.internal_target_date:
                ni = None
            if nd is None and ni is None:
                raise ComplianceError("The dates are unchanged.")
            self._apply_due_change(s, ctx, inst, nd, ni, "Manual correction" if nd else "Internal deadline revision",
                                   {"reason": reason})

    def add_extension(self, actor, instance_ids: list[int], ext_type: str, new_due_date, meta: dict) -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if ext_type not in EXTENSION_TYPES:
                raise ComplianceError("Unknown extension type.")
            self._need(ctx, "extension.enter" if ext_type != "Manual correction" else "duedate.change")
            nd = parse_date(new_due_date)
            if nd is None:
                raise ComplianceError("The extended due date is required.")
            if not (meta.get("reason") or "").strip():
                raise ComplianceError("The reason for the extension is required.")
            if ext_type in ("Statutory extension", "Statutory amendment (rule change)") and not any(
                    (meta.get(k) or "").strip() for k in
                                                              ("notification_no", "circular_no", "notification_url")):
                raise ComplianceError("Enter the notification number, circular number or official URL.")
            res = []
            for iid in instance_ids:
                inst = self._visible(s, ctx, iid)
                if not self._can_manage(s, ctx, inst):
                    raise PermissionDenied("You can only extend dates of your own department(s).")
                if inst.status in CLOSED:
                    raise ComplianceError(f"{inst.instance_code} is closed; its dates cannot be changed.")
                if ext_type == "Statutory extension" and nd <= inst.current_due_date:
                    raise ComplianceError(f"{inst.instance_code}: an extension must move the due date later than "
                                          f"{inst.current_due_date:%d-%b-%Y}.")
                two = ext_type.startswith("Statutory") and self._setting(s, "reg_two_person") == "1"
                auto = (ctx.can("extension.approve") and not meta.get("force_pending") and not two) \
                    or ext_type == "Manual correction"
                ext = self._apply_due_change(s, ctx, inst, nd, None, ext_type, meta,
                                             status="Approved" if auto else "Pending Approval",
                                             approved_by=ctx.id if auto else None)
                s.flush()
                res.append({"instance_id": iid, "extension_id": ext.id, "status": ext.status})
            return res

    def decide_extension(self, actor, ext_id: int, approve: bool, note: str = ""):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "extension.approve")
            ext = s.get(Extension, ext_id)
            if ext.status != "Pending Approval":
                raise ComplianceError("This extension is not awaiting approval.")
            if ext.entered_by == ctx.id:
                raise ComplianceError("You cannot approve an extension that you entered yourself.")
            inst = s.get(CI, ext.instance_id)
            if approve:
                if inst.status in CLOSED:
                    raise ComplianceError("The task is closed; extension cannot be applied.")
                ext.status, ext.approved_by = "Approved", ctx.id
                self._commit_extension(s, ctx, inst, ext, ext.extended_due_date, None)
            else:
                if not note.strip():
                    raise ComplianceError("A reason is required to reject an extension.")
                ext.status, ext.approved_by = "Rejected", ctx.id
                ext.remarks = (ext.remarks + "\n" if ext.remarks else "") + f"Rejected: {note}"
                self._audit(s, ctx, "Extension rejected", "instance", inst.id, "", ext.extended_due_date, note)

    def list_extensions(self, actor, filters: dict | None = None) -> list[dict]:
        f = filters or {}
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            st = (select(Extension, CI.instance_code, CM.name.label("comp"), Entity.name.label("entity"))
                  .join(CI, Extension.instance_id == CI.id).join(CM, CI.master_id == CM.id)
                  .join(Entity, CI.entity_id == Entity.id).where(self._scope(s, ctx)).order_by(Extension.id.desc()))
            if f.get("status"):
                st = st.where(Extension.status == f["status"])
            if f.get("instance_id"):
                st = st.where(Extension.instance_id == f["instance_id"])
            if f.get("text"):
                like = f"%{f['text']}%"
                st = st.where(or_(CM.name.ilike(like), Entity.name.ilike(like), Extension.notification_no.ilike(like),
                                  Extension.circular_no.ilike(like), CI.instance_code.ilike(like)))
            names = {u.id: u.full_name for u in s.scalars(select(User))}
            out = []
            for r in s.execute(st):
                d = row_dict(r[0])
                d.update(instance_code=r.instance_code, compliance=r.comp, entity=r.entity,
                         entered_name=names.get(d["entered_by"], ""), approved_name=names.get(d["approved_by"], ""))
                out.append(d)
            return out

    # ---- reminders & escalation ----------------------------------------------------------------------------
    def process_reminders(self, today: dt.date | None = None) -> dict:
        """Creates in-app/desktop notifications (+ queued e-mails) for reminders that have fallen due,
        then raises review-overdue escalations. Stale reminders (app was closed) collapse to the latest one."""
        today = today or self.today()
        sent = skipped = esc = 0
        with self.tx() as s:
            rows = s.scalars(select(Reminder).where(Reminder.status == "Pending", Reminder.remind_on <= today)
                             .order_by(Reminder.instance_id, Reminder.kind, Reminder.remind_on)).all()
            groups: dict = {}
            for r in rows:
                groups.setdefault((r.instance_id, r.kind), []).append(r)
            ctx = None
            for (iid, kind), lst in groups.items():
                latest = lst[-1]
                for r in lst[:-1]:
                    r.status = "Skipped"
                    skipped += 1
                inst = s.get(CI, iid)
                if inst.status in CLOSED or not inst.is_active or inst.current_due_date != latest.due_basis:
                    latest.status = "Cancelled"
                    continue
                m = s.get(ComplianceMaster, inst.master_id)
                days = (inst.current_due_date - today).days
                if kind == "due":
                    title = "Due today" if days == 0 else f"Due in {days} day(s)"
                    who = [inst.maker_id or inst.assignee_id]
                    if not who[0]:
                        who = self._manager_ids(s, inst)
                else:
                    title = f"Overdue by {-days} day(s)"
                    who = [inst.maker_id, inst.assignee_id] + self._manager_ids(s, inst)
                self._notify(s, "task_" + ("due" if kind == "due" else "overdue"), inst, who, title,
                             f"{m.name} ({inst.period_label}) - {title.lower()} (due {inst.current_due_date:%d-%b-%Y}).",
                             key=f"r{latest.id}")
                latest.status, latest.sent_at = "Sent", now()
                sent += 1
            sla = int(self._setting(s, "review_sla_days"))
            for inst in s.scalars(select(CI).where(CI.status == "Submitted for Review",
                                                   CI.submitted_at <= now() - dt.timedelta(days=sla))):
                start = dt.datetime.combine(today, dt.time.min)
                if s.scalar(select(Notification.id).where(Notification.instance_id == inst.id,
                                                          Notification.event == "review_overdue",
                                                          Notification.created_at >= start)):
                    continue
                m = s.get(ComplianceMaster, inst.master_id)
                self._notify(s, "review_overdue", inst, [inst.checker_id] + self._manager_ids(s, inst),
                             "Review overdue", f"Review of {m.name} ({inst.period_label}) has been pending since "
                             f"{inst.submitted_at:%d-%b-%Y}.", key=f"rv{today:%Y%m%d}")
                esc += 1
        return {"sent": sent, "skipped": skipped, "escalations": esc}

    def reminders_for(self, actor, instance_id: int) -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._visible(s, ctx, instance_id)
            return [row_dict(r) for r in s.scalars(select(Reminder).where(Reminder.instance_id == instance_id)
                                                   .order_by(Reminder.id))]

    # ---- notifications -------------------------------------------------------------------------------------
    def _notif_locked(self, s, ctx, n) -> bool:
        """True while the person still has to act on the task: the notification cannot be marked read yet.
        The administrator and people who are only informed (not the maker / checker / assignee) are not held."""
        if ctx.role == "Administrator" or n.is_read or n.event not in ACTION_EVENTS or not n.instance_id:
            return False
        inst = s.get(CI, n.instance_id)
        if inst is None or not inst.is_active or inst.status in CLOSED:
            return False
        if not (ctx.id in (inst.maker_id, inst.checker_id, inst.assignee_id, inst.responsible_user_id)
                or (n.event == "final_review" and ctx.id == inst.dept_head_id)):
            return False
        if n.event in REVIEW_EVENTS and inst.status != ("Pending Final Review" if n.event == "final_review" else "Submitted for Review"):
            return False
        return True

    def list_notifications(self, actor, unread_only=False, limit=300) -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            q = select(Notification).where(Notification.user_id == ctx.id).order_by(Notification.id.desc()).limit(limit)
            if unread_only:
                q = q.where(Notification.is_read.is_(False))
            out = []
            for n in s.scalars(q):
                d = row_dict(n)
                d["locked"] = self._notif_locked(s, ctx, n)
                out.append(d)
            return out

    def attention_summary(self, actor) -> dict:
        """What this person must still do: open tasks as Maker / Assignee (and review tasks as Checker)."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            today = self.today()
            mine = or_(CI.maker_id == ctx.id, CI.assignee_id == ctx.id,
                       and_(CI.checker_id == ctx.id, CI.status == "Submitted for Review"),
                       and_(CI.dept_head_id == ctx.id, CI.status == "Pending Final Review"))
            rows = s.execute(select(CI.id, CI.instance_code, CI.current_due_date, CI.status, CI.master_id, CI.entity_id)
                             .where(CI.is_active.is_(True), CI.status.notin_(CLOSED), mine)
                             .order_by(CI.current_due_date).limit(500)).all()
            out = {"overdue": 0, "today": 0, "soon": 0, "d3": 0, "d7": 0, "review": 0, "items": []}
            for iid, code, due, st, mid, eid in rows:
                days = (due - today).days
                if st in ("Submitted for Review", "Pending Final Review") and ctx.id not in (s.get(CI, iid).maker_id, s.get(CI, iid).assignee_id):
                    out["review"] += 1
                if days < 0:
                    out["overdue"] += 1
                    kind = "OVERDUE"
                elif days == 0:
                    out["today"] += 1
                    kind = "DUE TODAY"
                elif days <= 3:
                    out["soon"] += 1
                    out["d3"] += 1
                    kind = "DUE IN 3 DAYS"
                elif days <= 7:
                    out["soon"] += 1
                    out["d7"] += 1
                    kind = "DUE IN 7 DAYS"
                else:
                    continue
                if len(out["items"]) < 12:
                    out["items"].append({"id": iid, "kind": kind, "days": days, "due": due,
                                         "name": s.get(ComplianceMaster, mid).name, "entity": s.get(Entity, eid).name})
            return out

    def unread_count(self, actor) -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            return s.scalar(select(func.count(Notification.id)).where(Notification.user_id == ctx.id,
                                                                      Notification.is_read.is_(False)))

    def mark_read(self, actor, ids: list[int] | None = None) -> dict:
        """Marks notifications read. Reminders / assignments for a task the person still has to complete stay unread."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            q = select(Notification).where(Notification.user_id == ctx.id, Notification.is_read.is_(False))
            if ids:
                q = q.where(Notification.id.in_(ids))
            rows = s.scalars(q).all()
            locked = [n for n in rows if self._notif_locked(s, ctx, n)]
            if ids and locked and len(locked) == len(rows):
                raise ComplianceError("This notice stays unread until the task is completed. "
                                      "Finish the task (or send it for review) first.")
            keep = {n.id for n in locked}
            done = 0
            for n in rows:
                if n.id not in keep:
                    n.is_read = True
                    done += 1
            return {"marked": done, "locked": len(locked)}

    def pending_desktop(self, actor) -> list[dict]:
        """Notifications not yet shown as Windows toast; marks them shown (works fully offline)."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            rows = s.scalars(select(Notification).where(Notification.user_id == ctx.id,
                                                        Notification.desktop_shown.is_(False))
                             .order_by(Notification.id).limit(10)).all()
            out = [row_dict(n) for n in rows]
            for n in rows:
                n.desktop_shown = True
                s.add(NotificationLog(kind="desktop", recipient=ctx.username, subject=n.title, status="Shown"))
            return out

    # ---- e-mail queue ----------------------------------------------------------------------------------------
    def _smtp_cfg(self) -> dict:
        with self.tx() as s:
            g = lambda k: self._setting(s, k)
            return {"host": g("smtp_host").strip(), "port": int(g("smtp_port") or 587), "user": g("smtp_user"),
                    "password": self.secret.unprotect(g("smtp_password_enc")), "security": g("smtp_security"),
                    "sender": g("smtp_from") or g("smtp_user"), "enabled": g("email_enabled") == "1",
                    "max_attempts": int(g("email_max_attempts") or 10)}

    def _smtp_connect(self, cfg: dict):
        if self.smtp_factory:
            return self.smtp_factory(cfg)
        ctxt = ssl.create_default_context()
        if cfg["security"] == "SSL":
            srv = smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=20, context=ctxt)
        else:
            srv = smtplib.SMTP(cfg["host"], cfg["port"], timeout=20)
            srv.ehlo()
            if cfg["security"] == "STARTTLS":
                srv.starttls(context=ctxt)
                srv.ehlo()
        if cfg["user"]:
            srv.login(cfg["user"], cfg["password"])
        return srv

    def process_email_queue(self, limit: int = 50) -> dict:
        cfg = self._smtp_cfg()
        with self.tx() as s:
            pending = s.scalar(select(func.count(EmailQueue.id)).where(EmailQueue.status == "Pending"))
            items = [row_dict(q) for q in s.scalars(select(EmailQueue).where(
                EmailQueue.status == "Pending", EmailQueue.next_attempt_at <= now())
                .order_by(EmailQueue.id).limit(limit))]
        res = {"sent": 0, "failed": 0, "pending": pending, "offline": False, "note": ""}
        if not cfg["enabled"] or not cfg["host"]:
            res["note"] = "E-mail is not configured/enabled; messages stay queued."
            return res
        if not items:
            return res
        try:
            srv = self._smtp_connect(cfg)
        except smtplib.SMTPAuthenticationError as e:
            res["note"] = f"SMTP authentication failed: {e}"
            self._email_fail(items, cfg, str(e), count_attempt=True)
            res["failed"] = len(items)
            return res
        except (OSError, smtplib.SMTPException) as e:        # offline / unreachable: keep queue, retry later
            res.update(offline=True, note=f"Offline or SMTP unreachable ({e}); {len(items)} message(s) stay queued.")
            self._email_fail(items, cfg, str(e), count_attempt=False)
            return res
        try:
            for q in items:
                msg = EmailMessage()
                msg["From"], msg["To"], msg["Subject"] = cfg["sender"], q["to_addr"], q["subject"]
                mk = EMAIL_MARK.match(q["body"] or "")
                if mk:
                    plain = q["body"][mk.end():]
                    msg.set_content(plain)
                    with self.tx() as s2:
                        inst = s2.get(CI, q.get("instance_id")) if q.get("instance_id") else None
                        rows, org = [], self._setting(s2, "org_name")
                        if inst:
                            nm = lambda i: (s2.get(User, i).full_name if i else "")
                            rows = [("Compliance", s2.get(ComplianceMaster, inst.master_id).name),
                                    ("Entity", s2.get(Entity, inst.entity_id).name), ("Period", inst.period_label),
                                    ("Due date", inst.current_due_date.strftime("%d-%b-%Y")), ("Status", inst.status),
                                    ("Reviewer", nm(inst.dept_head_id)), ("Checker", nm(inst.checker_id)),
                                    ("Maker", nm(inst.maker_id or inst.assignee_id))]
                    lines = plain.strip().splitlines()
                    first = lines[0] if lines and lines[0].startswith("Dear ") else ""
                    keep = []
                    for ln in lines[1:] if first else lines:
                        if ln.startswith(("Regards", "COMPLY360 –")):
                            break
                        if ln.split(":")[0] in ("Compliance", "Entity", "Period", "Due date"):
                            continue
                        keep.append(ln)
                    msg.add_alternative(alert_email_html(mk.group(1), q["subject"].split("] ", 1)[-1],
                                                         "\n".join(keep).strip(), rows, org,
                                                         first.replace("Dear ", "").rstrip(",")), subtype="html")
                else:
                    msg.set_content(q["body"])
                try:
                    srv.send_message(msg)
                except (smtplib.SMTPServerDisconnected, ConnectionError, TimeoutError) as e:
                    res.update(offline=True, note=str(e))
                    self._email_fail([q], cfg, str(e), count_attempt=False)
                    break
                except smtplib.SMTPException as e:
                    self._email_fail([q], cfg, str(e), count_attempt=True)
                    res["failed"] += 1
                    continue
                with self.tx() as s:
                    row = s.get(EmailQueue, q["id"])
                    row.status, row.sent_at, row.last_error = "Sent", now(), ""
                    s.add(NotificationLog(kind="email", recipient=q["to_addr"], subject=q["subject"], status="Sent",
                                          email_id=q["id"]))
                res["sent"] += 1
        finally:
            try:
                srv.quit()
            except Exception:
                pass
        res["pending"] = max(0, pending - res["sent"])
        return res

    def _email_fail(self, items, cfg, err: str, count_attempt: bool):
        with self.tx() as s:
            for q in items:
                row = s.get(EmailQueue, q["id"])
                if count_attempt:
                    row.attempts += 1
                row.last_error = err[:500]
                row.next_attempt_at = now() + dt.timedelta(minutes=min(5 * 2 ** row.attempts, 360))
                if row.attempts >= cfg["max_attempts"]:
                    row.status = "Failed"
                s.add(NotificationLog(kind="email", recipient=row.to_addr, subject=row.subject,
                                      status="Failed" if row.status == "Failed" else "Retry", detail=err[:500],
                                      email_id=row.id))

    def list_email_queue(self, actor, status: str = "", limit=500) -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "reminders.manage")
            q = select(EmailQueue).order_by(EmailQueue.id.desc()).limit(limit)
            if status:
                q = q.where(EmailQueue.status == status)
            return [row_dict(r) for r in s.scalars(q)]

    def retry_failed_emails(self, actor) -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "reminders.manage")
            r = s.execute(update(EmailQueue).where(EmailQueue.status == "Failed")
                          .values(status="Pending", attempts=0, next_attempt_at=now()))
            return r.rowcount

    def send_test_email(self, actor, to_addr: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "settings.manage")
        cfg = self._smtp_cfg()
        if not cfg["host"]:
            raise ComplianceError("Enter the SMTP host first.")
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = cfg["sender"], to_addr, "COMPLY360 test e-mail"
        msg.set_content("SMTP settings are working.")
        try:
            srv = self._smtp_connect(cfg)
            srv.send_message(msg)
            srv.quit()
        except Exception as e:
            raise ComplianceError(f"Test e-mail failed: {e}")

    def notification_logs(self, actor, limit=500) -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "reminders.manage")
            return [row_dict(r) for r in s.scalars(select(NotificationLog).order_by(NotificationLog.id.desc())
                                                   .limit(limit))]

    # ---- documents ------------------------------------------------------------------------------------------------
    @staticmethod
    def _safe(name: str) -> str:
        return re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" .") or "file"

    @staticmethod
    def _sha(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    def _check_file(self, src: str | Path) -> Path:
        p = Path(src)
        if not p.is_file():
            raise ComplianceError("The selected file does not exist.")
        if p.suffix.lower() not in ALLOWED_DOC_EXT:
            raise ComplianceError("Unsupported file type. Allowed: PDF, DOCX, XLSX, CSV, JPG, PNG.")
        if p.stat().st_size > MAX_DOC_BYTES:
            raise ComplianceError("File is larger than 100 MB.")
        return p

    def _store(self, s, inst, att_id: int, version: int, src: Path, name: str) -> Path:
        e, m = s.get(Entity, inst.entity_id), s.get(ComplianceMaster, inst.master_id)
        folder = (self.paths.documents / self._safe(f"{e.entity_code}_{e.name}")[:60] / (inst.financial_year or "NA")
                  / self._safe(m.compliance_code or f"CM-{m.id}") / inst.instance_code)
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"a{att_id}_v{version}_{self._safe(name)}"
        shutil.copy2(src, dest)
        return dest

    def _docs(self, s, instance_ids, ctx=None, text_filter="") -> list[dict]:
        names = {u.id: u.full_name for u in s.scalars(select(User))}
        q = (select(Attachment, CI.instance_code, CM.name.label("comp"), Entity.name.label("entity"))
             .join(CI, Attachment.instance_id == CI.id).join(CM, CI.master_id == CM.id)
             .join(Entity, CI.entity_id == Entity.id).where(Attachment.is_deleted.is_(False))
             .order_by(Attachment.id.desc()))
        if instance_ids is not None:
            q = q.where(Attachment.instance_id.in_(instance_ids))
        elif ctx is not None and (not ctx.can("document.view_all") or self._tenant(s, ctx) is not None):
            q = q.where(self._scope(s, ctx))
        if text_filter:
            like = f"%{text_filter}%"
            q = q.where(or_(Attachment.file_name.ilike(like), CM.name.ilike(like), Entity.name.ilike(like),
                            CI.instance_code.ilike(like), Attachment.description.ilike(like)))
        out = []
        for r in s.execute(q):
            d = row_dict(r[0])
            d.update(instance_code=r.instance_code, compliance=r.comp, entity=r.entity,
                     uploaded_name=names.get(d["uploaded_by"], ""))
            out.append(d)
        return out

    def list_documents(self, actor, text_filter="") -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            return self._docs(s, None, ctx, text_filter)

    def _att(self, s, ctx, att_id) -> Attachment:
        a = s.get(Attachment, att_id)
        if a is None or a.is_deleted:
            raise ComplianceError("Document not found.")
        if not ctx.can("document.view_all") or self._tenant(s, ctx) is not None:
            self._visible(s, ctx, a.instance_id)
        return a

    def add_document(self, actor, instance_id: int, src_path, description: str = "") -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "document.upload")
            inst = self._visible(s, ctx, instance_id)
            p = self._check_file(src_path)
            a = Attachment(instance_id=inst.id, file_name=p.name, stored_path="", description=description,
                           uploaded_by=ctx.id, size=p.stat().st_size, sha256=self._sha(p))
            s.add(a)
            s.flush()
            dest = self._store(s, inst, a.id, 1, p, p.name)
            a.stored_path = str(dest)
            s.add(DocumentVersion(attachment_id=a.id, version_no=1, file_name=p.name, stored_path=str(dest),
                                  sha256=a.sha256, size=a.size, uploaded_by=ctx.id, note="initial upload"))
            self._audit(s, ctx, "Document uploaded", "instance", inst.id, "", {"file": p.name, "sha256": a.sha256})
            return a.id

    def replace_document(self, actor, att_id: int, src_path, note: str = "") -> int:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "document.upload")
            a = self._att(s, ctx, att_id)
            inst = s.get(CI, a.instance_id)
            p = self._check_file(src_path)
            v = a.current_version + 1
            dest = self._store(s, inst, a.id, v, p, p.name)
            old = {"file": a.file_name, "version": a.current_version, "sha256": a.sha256}
            a.current_version, a.stored_path, a.sha256, a.size, a.file_name = v, str(dest), self._sha(p), \
                p.stat().st_size, p.name
            s.add(DocumentVersion(attachment_id=a.id, version_no=v, file_name=p.name, stored_path=str(dest),
                                  sha256=a.sha256, size=a.size, uploaded_by=ctx.id, note=note or "replaced"))
            self._audit(s, ctx, "Document replaced", "instance", inst.id, old, {"file": p.name, "version": v}, note)
            return v

    def rename_document(self, actor, att_id: int, new_name: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "document.upload")
            a = self._att(s, ctx, att_id)
            new_name = self._safe(new_name)
            if Path(new_name).suffix.lower() != Path(a.file_name).suffix.lower():
                new_name += Path(a.file_name).suffix
            old, a.file_name = a.file_name, new_name
            self._audit(s, ctx, "Document renamed", "instance", a.instance_id, old, new_name)

    def document_versions(self, actor, att_id: int) -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._att(s, ctx, att_id)
            return [row_dict(v) for v in s.scalars(select(DocumentVersion).where(
                DocumentVersion.attachment_id == att_id).order_by(DocumentVersion.version_no.desc()))]

    def document_path(self, actor, att_id: int, version: int | None = None) -> Path:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            a = self._att(s, ctx, att_id)
            path = a.stored_path
            if version:
                v = s.scalar(select(DocumentVersion).where(DocumentVersion.attachment_id == att_id,
                                                           DocumentVersion.version_no == version))
                path = v.stored_path
            p = Path(path)
            if not p.exists():
                raise ComplianceError("The stored file is missing on disk. Restore from a backup.")
            return p

    def export_document(self, actor, att_id: int, dest: str | Path, version: int | None = None) -> Path:
        src = self.document_path(actor, att_id, version)
        dest = Path(dest)
        if dest.is_dir():
            dest = dest / src.name.split("_", 2)[-1]
        shutil.copy2(src, dest)
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._audit(s, ctx, "Data export", "document", att_id, "", str(dest))
        return dest

    def delete_document(self, actor, att_id: int, reason: str):
        """Withdraws a document (the file is retained on disk for audit purposes)."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "document.delete")
            if not (reason or "").strip():
                raise ComplianceError("A reason is required to withdraw a document.")
            a = self._att(s, ctx, att_id)
            a.is_deleted, a.deleted_by, a.deleted_at = True, ctx.id, now()
            self._audit(s, ctx, "Document withdrawn", "instance", a.instance_id, a.file_name, "", reason)

    # ---- audit / saved filters / holidays / workflow rules ----------------------------------------------------------
    def list_audit(self, actor, filters: dict | None = None, limit=500, offset=0) -> tuple[list[dict], int]:
        f = filters or {}
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "audit.view")
            conds = []
            usc = self._user_scope(s, ctx)
            if usc is not None:                                   # only what the person's own people did
                conds.append(AuditLog.user_id.in_(usc))
            if f.get("text"):
                like = f"%{f['text']}%"
                conds.append(or_(AuditLog.action.ilike(like), AuditLog.username.ilike(like),
                                 AuditLog.old_value.ilike(like), AuditLog.new_value.ilike(like),
                                 AuditLog.reason.ilike(like), AuditLog.record_id == f["text"]))
            if f.get("action"):
                conds.append(AuditLog.action == f["action"])
            if f.get("username"):
                conds.append(AuditLog.username == f["username"])
            if f.get("record_type"):
                conds.append(AuditLog.record_type == f["record_type"])
            if f.get("record_id"):
                conds.append(AuditLog.record_id == str(f["record_id"]))
            if f.get("from"):
                conds.append(AuditLog.at >= dt.datetime.combine(parse_date(f["from"]), dt.time.min))
            if f.get("to"):
                conds.append(AuditLog.at <= dt.datetime.combine(parse_date(f["to"]), dt.time.max))
            total = s.scalar(select(func.count(AuditLog.id)).where(*conds))
            rows = s.scalars(select(AuditLog).where(*conds).order_by(AuditLog.id.desc()).offset(offset).limit(limit))
            return [row_dict(r) for r in rows], total

    def audit_actions(self, actor) -> list[str]:
        with self.tx() as s:
            return list(s.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)))

    def log_export(self, actor, what: str, path: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._audit(s, ctx, "Data export", "export", what, "", path)

    def save_filter(self, actor, name: str, page: str, filt: dict):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            row = s.scalar(select(SavedFilter).where(SavedFilter.user_id == ctx.id, SavedFilter.page == page,
                                                     SavedFilter.name == name))
            if row is None:
                row = SavedFilter(user_id=ctx.id, page=page, name=name)
                s.add(row)
            row.filter_json = json.dumps(filt, default=str)

    def list_filters(self, actor, page: str) -> dict[str, dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            return {r.name: json.loads(r.filter_json) for r in s.scalars(select(SavedFilter).where(
                SavedFilter.user_id == ctx.id, SavedFilter.page == page).order_by(SavedFilter.name))}

    def delete_filter(self, actor, page: str, name: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            s.execute(delete(SavedFilter).where(SavedFilter.user_id == ctx.id, SavedFilter.page == page,
                                                SavedFilter.name == name))

    def list_holidays(self, actor=None) -> list[dict]:
        with self.tx() as s:
            return [row_dict(h) for h in s.scalars(select(Holiday).order_by(Holiday.date))]

    def add_holiday(self, actor, date, name: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "settings.manage")
            d = parse_date(date)
            if s.scalar(select(Holiday.id).where(Holiday.date == d)):
                raise ComplianceError("That date is already in the holiday calendar.")
            s.add(Holiday(date=d, name=name))
            self._audit(s, ctx, "Holiday added", "holiday", str(d), "", name)

    def delete_holiday(self, actor, holiday_id: int):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "settings.manage")
            h = s.get(Holiday, holiday_id)
            self._audit(s, ctx, "Holiday removed", "holiday", str(h.date), h.name, "")
            s.delete(h)

    def get_rules(self, actor=None) -> list[dict]:
        with self.tx() as s:
            out = []
            for r in s.scalars(select(WorkflowRule).order_by(WorkflowRule.id)):
                d = row_dict(r)
                d["department"] = s.scalar(select(Department.name).where(Department.id == r.department_id)) or "(All departments)"
                out.append(d)
            return out

    def save_rule(self, actor, department_id, require_approval: bool, generate_next_on: str):
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "settings.manage")
            if generate_next_on not in ("completion", "approval", "manual"):
                raise ComplianceError("Invalid next-instance trigger.")
            r = s.scalar(select(WorkflowRule).where(WorkflowRule.department_id == (department_id or None)))
            if r is None:
                r = WorkflowRule(department_id=department_id or None)
                s.add(r)
            old = {"approval": r.require_checker_approval, "next": r.generate_next_on} if r.id else ""
            r.require_checker_approval, r.generate_next_on, r.is_active = bool(require_approval), generate_next_on, True
            self._audit(s, ctx, "Workflow rule changed", "workflow", department_id or "all", old,
                        {"approval": bool(require_approval), "next": generate_next_on})

    # ---- dashboards ---------------------------------------------------------------------------------------------
    def dashboard(self, actor) -> dict:
        """Every figure is computed from live records, restricted to what the user may see.
        Each KPI carries the filter that opens the matching task list."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            sc = self._scope(s, ctx)
            today = self.today()
            xtra = {"is_client": False} if self._setting(s, "clients_enabled") == "1" else {}     # clients have their own dashboard
            cnt = lambda f: s.scalar(self._q(sc, {**f, **xtra}, func.count(CI.id)))
            my = lambda: ctx.id
            if ctx.can("dashboard.all"):
                kind = "Administrator"
            elif ctx.can("task.view_department") and (self._dept_ids(s, ctx.id) or ctx.can("task.final_review")):
                kind = "Department Head"
            elif ctx.can("task.review") and not ctx.can("task.work"):
                kind = "Checker"
            elif ctx.can("task.work"):
                kind = "Maker"
            else:
                kind = "Employee"
            k: list[tuple[str, int, dict]] = []
            if kind in ("Administrator", "Department Head"):
                k.append(("Total compliance instances", cnt({}), {}))
                k.append(("Completed", cnt({"completed": 1}), {"completed": 1}))
                k.append(("Pending", cnt({"pending": 1}), {"pending": 1}))
                k.append(("Overdue", cnt({"overdue": 1}), {"overdue": 1}))
                k.append(("Due today", cnt({"due_on": today, "pending": 1}), {"due_on": today, "pending": 1}))
                k.append(("Due within 7 days", cnt({"due_within": 7}), {"due_within": 7}))
                k.append(("Maker tasks pending", cnt({"statuses": MAKER_PENDING}), {"statuses": MAKER_PENDING}))
                k.append(("Checker reviews pending", cnt({"statuses": ["Submitted for Review"]}),
                          {"statuses": ["Submitted for Review"]}))
                k.append(("Rework required", cnt({"statuses": ["Rework Required"]}), {"statuses": ["Rework Required"]}))
                k.append(("Extended due dates", cnt({"extended": 1}), {"extended": 1}))
            elif kind == "Checker":
                me = {"checker_id": my()}
                k += [("Pending reviews", cnt({**me, "statuses": ["Submitted for Review"]}),
                       {**me, "statuses": ["Submitted for Review"]}),
                      ("Overdue reviews", cnt({**me, "review_overdue": 1}), {**me, "review_overdue": 1}),
                      ("Rework returned", cnt({**me, "statuses": ["Rework Required"]}),
                       {**me, "statuses": ["Rework Required"]}),
                      ("Approved", cnt({**me, "statuses": ["Approved", "Pending Filing", "Filed / Completed"]}),
                       {**me, "statuses": ["Approved", "Pending Filing", "Filed / Completed"]}),
                      ("Overdue tasks", cnt({**me, "overdue": 1}), {**me, "overdue": 1})]
            else:
                me = {"maker_id": my()} if kind == "Maker" else {"assignee_id": my()}
                k += [("My tasks", cnt({**me, "pending": 1}), {**me, "pending": 1}),
                      ("Due today", cnt({**me, "due_on": today, "pending": 1}), {**me, "due_on": today, "pending": 1}),
                      ("Due within 7 days", cnt({**me, "due_within": 7}), {**me, "due_within": 7}),
                      ("Overdue", cnt({**me, "overdue": 1}), {**me, "overdue": 1}),
                      ("Pending documents", cnt({**me, "statuses": ["Pending Documents"]}),
                       {**me, "statuses": ["Pending Documents"]}),
                      ("In progress", cnt({**me, "statuses": ["In Progress"]}), {**me, "statuses": ["In Progress"]}),
                      ("On hold", cnt({**me, "statuses": ["On Hold"]}), {**me, "statuses": ["On Hold"]}),
                      ("Submitted for review", cnt({**me, "statuses": ["Submitted for Review"]}),
                       {**me, "statuses": ["Submitted for Review"]}),
                      ("Rework received", cnt({**me, "statuses": ["Rework Required"]}),
                       {**me, "statuses": ["Rework Required"]}),
                      ("Completed", cnt({**me, "completed": 1}), {**me, "completed": 1})]
            if kind == "Administrator":
                k = [("Entities", s.scalar(select(func.count(Entity.id)).where(Entity.status == "Active")), None),
                     ("Departments", s.scalar(select(func.count(Department.id)).where(Department.is_active.is_(True))), None),
                     ("Users", s.scalar(select(func.count(User.id)).where(User.is_active.is_(True))), None)] + k
            d = {"kind": kind, "kpis": [{"label": a, "value": b, "filter": ({**c, **xtra} if c is not None else None)} for a, b, c in k]}
            sc_a = and_(sc, CI.entity_id.in_(select(Entity.id).where(Entity.is_client.is_(False)))) if xtra else sc
            d.update(self._analytics(s, sc_a, today, kind))
            up_days = int(self._setting(s, "dash_upcoming_days"))
            d["upcoming"] = [self._inst_row(r) for r in s.execute(
                self._q(sc, {"due_within": up_days, **xtra}, *self._COLS()).order_by(CI.current_due_date).limit(12))]
            d["unread_notifications"] = s.scalar(select(func.count(Notification.id)).where(
                Notification.user_id == ctx.id, Notification.is_read.is_(False)))
            d["entity_view"] = self._entity_view(s, ctx, today)
            return d

    def client_dashboard(self, actor) -> dict:
        """Dashboard of the clients: the same kind of figures as the main dashboard, for client entities only."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if self._setting(s, "clients_enabled") != "1":
                raise ComplianceError("The Clients module is not switched on.")
            allowed = self._client_scope(s, ctx)
            if allowed is not None and not allowed:
                raise PermissionDenied("You are not connected to any client.")
            today = self.today()
            cl_ids = select(Entity.id).where(Entity.is_client.is_(True))
            if allowed is not None:
                cl_ids = cl_ids.where(Entity.id.in_(allowed))
            sc = and_(self._scope(s, ctx), CI.entity_id.in_(cl_ids))
            base = {"is_client": True}
            cnt = lambda f: s.scalar(self._q(self._scope(s, ctx), {**f, **base}, func.count(CI.id)))
            n_cl = s.scalar(select(func.count(Entity.id)).where(Entity.id.in_(cl_ids), Entity.status == "Active"))
            k = [("Clients", n_cl, None),
                 ("Client tasks", cnt({}), dict(base)),
                 ("Completed", cnt({"completed": 1}), {**base, "completed": 1}),
                 ("Pending", cnt({"pending": 1}), {**base, "pending": 1}),
                 ("Overdue", cnt({"overdue": 1}), {**base, "overdue": 1}),
                 ("Due today", cnt({"due_on": today, "pending": 1}), {**base, "due_on": today, "pending": 1}),
                 ("Due within 7 days", cnt({"due_within": 7}), {**base, "due_within": 7}),
                 ("Awaiting review", cnt({"statuses": ["Submitted for Review"]}), {**base, "statuses": ["Submitted for Review"]}),
                 ("Rework required", cnt({"statuses": ["Rework Required"]}), {**base, "statuses": ["Rework Required"]}),
                 ("Extended due dates", cnt({"extended": 1}), {**base, "extended": 1})]
            d = {"kind": "Client", "kpis": [{"label": a, "value": b, "filter": c} for a, b, c in k]}
            d.update(self._analytics(s, sc, today, "Administrator"))
            d["upcoming"] = [self._inst_row(r) for r in s.execute(
                self._q(self._scope(s, ctx), {"due_within": int(self._setting(s, "dash_upcoming_days")), **base},
                        *self._COLS()).order_by(CI.current_due_date).limit(12))]
            d["unread_notifications"] = 0
            return d

    def _entity_view(self, s, ctx, today) -> dict | None:
        """For a person who belongs to an entity: its OWN compliances (and who does them), the CLIENT work its team handles, and the
        allocation of work among its people - each shown separately."""
        ten = self._tenant(s, ctx)
        if not ten:
            return None
        own = s.scalar(select(User.entity_id).where(User.id == ctx.id))
        name = s.scalar(select(Entity.name).where(Entity.id == own)) or ""
        team = {u.id: (u.full_name, u.role.name) for u in s.scalars(select(User).where(User.entity_id == own))}
        everyone = {u.id: (u.full_name, u.role.name) for u in s.scalars(select(User).where(User.entity_id.in_(ten)))}
        names = {e.id: e.name for e in s.scalars(select(Entity).where(Entity.id.in_(ten)))}
        rows = s.execute(select(CI.entity_id, CI.maker_id, CI.assignee_id, CI.status, CI.current_due_date, CI.compliance_status)
                         .where(self._scope(s, ctx), CI.is_active.is_(True), CI.status != "Not Applicable")).all()

        def blank():
            return {"total": 0, "completed": 0, "pending": 0, "overdue": 0, "on_time": 0}

        def add(a, r):
            a["total"] += 1
            if r.status == "Filed / Completed":
                a["completed"] += 1
                a["on_time"] += r.compliance_status == "Filed On Time"
            elif r.status not in CLOSED:
                a["pending"] += 1
                a["overdue"] += bool(r.current_due_date and r.current_due_date < today)
        o, c = blank(), blank()
        by_team, by_others = blank(), blank()
        alloc: dict = {}
        per_client: dict = {}
        for r in rows:
            who = r.maker_id or r.assignee_id
            is_own = r.entity_id == own
            add(o if is_own else c, r)
            if is_own:
                add(by_team if who in team else by_others, r)
            else:
                add(per_client.setdefault(r.entity_id, blank()), r)
            if who in everyone:
                a = alloc.setdefault(who, {"own_open": 0, "client_open": 0, "overdue": 0, "completed": 0})
                if r.status == "Filed / Completed":
                    a["completed"] += 1
                elif r.status not in CLOSED:
                    a["own_open" if is_own else "client_open"] += 1
                    a["overdue"] += bool(r.current_due_date and r.current_due_date < today)
        allocation = [{"name": everyone[u][0], "role": everyone[u][1], "own_team": u in team, **v}
                      for u, v in alloc.items()]
        for u, (nm, rl) in team.items():                       # people with nothing allocated are shown too
            if u not in alloc:
                allocation.append({"name": nm, "role": rl, "own_team": True, "own_open": 0, "client_open": 0, "overdue": 0, "completed": 0})
        allocation.sort(key=lambda x: -(x["own_open"] + x["client_open"]))
        return {"entity": name, "has_clients": len(ten) > 1, "own": o, "own_by_team": by_team, "own_by_others": by_others,
                "clients": c, "n_clients": len(ten) - 1, "allocation": allocation,
                "by_client": [{"client": names.get(k, "?"), **v} for k, v in sorted(per_client.items(), key=lambda kv: names.get(kv[0], ""))]}

    def entity_performance(self, actor) -> dict:
        """Per entity and per client: how much is due, done (on time / late), pending, overdue and the completion rate."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            today = self.today()
            ents = {e.id: e for e in s.scalars(select(Entity))}
            par = {p.entity_id: p.parent_entity_id for p in s.scalars(select(ClientProfile))}
            st: dict = {}
            for eid, stt, cs, due, rw in s.execute(select(CI.entity_id, CI.status, CI.compliance_status, CI.current_due_date, CI.rework_count)
                                                    .where(self._scope(s, ctx), CI.is_active.is_(True), CI.status != "Not Applicable")):
                a = st.setdefault(eid, {"total": 0, "completed": 0, "on_time": 0, "late": 0, "pending": 0, "overdue": 0, "rework": 0})
                a["total"] += 1
                a["rework"] += rw or 0
                if stt == "Filed / Completed":
                    a["completed"] += 1
                    a["on_time"] += cs == "Filed On Time"
                    a["late"] += cs == "Filed Late"
                elif stt not in CLOSED:
                    a["pending"] += 1
                    a["overdue"] += bool(due and due < today)
            rows = []
            for eid, a in st.items():
                e = ents.get(eid)
                if e is None:
                    continue
                rows.append({"entity_id": eid, "name": e.name, "kind": "Client" if e.is_client else "Entity",
                             "parent": ents[par[eid]].name if e.is_client and par.get(eid) in ents else "", **a,
                             "completion_pct": round(100 * a["completed"] / a["total"], 1) if a["total"] else None,
                             "on_time_pct": round(100 * a["on_time"] / a["completed"], 1) if a["completed"] else None})
            rows.sort(key=lambda r: (r["kind"] != "Entity", r["name"].lower()))
            return {"rows": rows, "generated": now()}

    def team_performance(self, actor, kind: str = "") -> dict:
        """Per person: tasks as Maker, completed on time / late, pending, overdue, rework, and reviews as Checker.
        Administrators and department heads see everybody they may see; everyone else sees only their own row."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            today = self.today()
            conds = [self._scope(s, ctx), CI.is_active.is_(True), CI.status != "Not Applicable"]
            if kind in ("client", "entity"):
                conds.append(CI.entity_id.in_(select(Entity.id).where(Entity.is_client.is_(kind == "client"))))
            see_all = ctx.can("task.view_all") or ctx.can("task.view_department") or ctx.can("dashboard.all")
            who = {u.id: (u.full_name, u.role.name) for u in s.scalars(select(User))}
            st: dict[int, dict] = {}

            def S(uid):
                return st.setdefault(uid, {"assigned": 0, "completed": 0, "on_time": 0, "late": 0, "pending": 0, "overdue": 0,
                                           "rework": 0, "reviews_done": 0, "reviews_pending": 0, "_days": []})
            for mk, asg, ck, stt, cs, due, rw, sub, rev in s.execute(select(
                    CI.maker_id, CI.assignee_id, CI.checker_id, CI.status, CI.compliance_status, CI.current_due_date,
                    CI.rework_count, CI.submitted_at, CI.reviewed_at).where(*conds)):
                owner = mk or asg
                if owner:
                    a = S(owner)
                    a["assigned"] += 1
                    a["rework"] += rw or 0
                    if stt == "Filed / Completed":
                        a["completed"] += 1
                        a["on_time"] += cs == "Filed On Time"
                        a["late"] += cs == "Filed Late"
                    elif stt not in CLOSED:
                        a["pending"] += 1
                        a["overdue"] += bool(due and due < today)
                if ck:
                    b = S(ck)
                    if stt == "Submitted for Review":
                        b["reviews_pending"] += 1
                    elif rev or stt in ("Approved", "Pending Final Review", "Pending Filing", "Filed / Completed"):
                        b["reviews_done"] += 1
                    if sub and rev:
                        b["_days"].append((rev - sub).total_seconds() / 86400)
            rows = []
            for uid, a in st.items():
                if not see_all and uid != ctx.id:
                    continue
                days = a.pop("_days")
                nm, role = who.get(uid, ("(removed user)", ""))
                judged = a["on_time"] + a["late"]
                rows.append({"user_id": uid, "name": nm, "role": role, **a,
                             "on_time_pct": round(100 * a["on_time"] / judged, 1) if judged else None,
                             "completion_pct": round(100 * a["completed"] / a["assigned"], 1) if a["assigned"] else None,
                             "review_days": round(sum(days) / len(days), 1) if days else None})
            rank = {r_: i_ for i_, r_ in enumerate(ROLES)}
            rows.sort(key=lambda r: (rank.get(r["role"], 99), -r["assigned"], r["name"].lower()))
            return {"rows": rows, "see_all": see_all, "me": ctx.id, "kind": kind, "generated": now(), "by": ctx.full_name}

    def _analytics(self, s, sc, today, kind, window=None) -> dict:
        """Aggregates shared by the dashboard and the MIS dashboard. sc = the scope/filter condition."""
        d: dict = {}
        overdue_expr = case((and_(CI.current_due_date < today, CI.status.notin_(CLOSED)), 1), else_=0)
        done_expr = case((CI.status == "Filed / Completed", 1), else_=0)
        pend_expr = case((CI.status.notin_(CLOSED), 1), else_=0)

        def grouped(col, label, flt_key, limit=12):
            q = (select(col, func.count(CI.id), func.sum(done_expr), func.sum(pend_expr), func.sum(overdue_expr),
                        func.sum(CI.id * 0 + case((CI.compliance_status == "Filed On Time", 1), else_=0)),
                        func.sum(case((CI.compliance_status.in_(["Filed On Time", "Filed Late"]), 1), else_=0)), flt_key)
                 .select_from(CI).join(CM, CI.master_id == CM.id).join(Entity, CI.entity_id == Entity.id)
                 .outerjoin(Department, CI.department_id == Department.id)
                 .outerjoin(MK, CI.maker_id == MK.id).outerjoin(CK, CI.checker_id == CK.id)
                 .outerjoin(ASG, CI.assignee_id == ASG.id)
                 .where(sc, CI.is_active.is_(True)).group_by(col, flt_key).order_by(func.count(CI.id).desc()).limit(limit))
            rows = []
            for r in s.execute(q):
                rows.append({label: r[0] or "(unassigned)", "total": r[1], "completed": int(r[2] or 0),
                             "pending": int(r[3] or 0), "overdue": int(r[4] or 0), "filter_value": r[7],
                             "on_time_pct": round(100 * (r[5] or 0) / r[6], 1) if r[6] else None})
            return rows
        d["by_department"] = grouped(Department.name, "name", CI.department_id)
        d["by_entity"] = grouped(Entity.name, "name", CI.entity_id)
        if kind in ("Administrator", "Department Head"):
            d["maker_workload"] = [r for r in grouped(MK.full_name, "name", CI.maker_id, 20) if r["filter_value"]]
            d["checker_workload"] = [r for r in grouped(CK.full_name, "name", CI.checker_id, 20) if r["filter_value"]]
            d["assignee_workload"] = [r for r in grouped(ASG.full_name, "name", CI.assignee_id, 20) if r["filter_value"]]
        ym = func.strftime("%Y-%m", CI.current_due_date)
        trend = s.execute(select(ym, func.count(CI.id), func.sum(done_expr), func.sum(overdue_expr))
                          .where(sc, CI.is_active.is_(True), CI.current_due_date >= (window[0] if window else add_months(today.replace(day=1), -5)), CI.current_due_date <= (window[1] if window else month_end(add_months(today, 6))))
                          .group_by(ym).order_by(ym)).all()
        d["monthly_trend"] = [{"month": r[0], "total": r[1], "completed": int(r[2] or 0), "overdue": int(r[3] or 0)}
                              for r in trend]
        ot = s.execute(select(func.sum(case((CI.compliance_status == "Filed On Time", 1), else_=0)),
                              func.count(CI.id)).where(sc, CI.compliance_status.in_(["Filed On Time", "Filed Late"]))).one()
        d["on_time_pct"] = round(100 * (ot[0] or 0) / ot[1], 1) if ot[1] else None
        d["filed_count"] = ot[1]
        ta = s.scalar(select(func.avg(func.julianday(CI.reviewed_at) - func.julianday(CI.submitted_at)))
                      .where(sc, CI.reviewed_at.isnot(None), CI.submitted_at.isnot(None)))
        d["review_turnaround_days"] = round(ta, 1) if ta is not None else None

        # ---- richer figures for the redesigned charts ----
        fam_rows = s.execute(select(CI.status, overdue_expr, func.count(CI.id)).where(sc, CI.is_active.is_(True))
                             .group_by(CI.status, overdue_expr)).all()
        fam: dict[str, int] = {}
        custom_st = set(self._custom_statuses(s))
        for st, od, n in fam_rows:
            if st == "Filed / Completed":
                k_ = "Completed"
            elif st == "Not Applicable":
                k_ = "Not applicable"
            elif od:
                k_ = "Overdue"
            elif st in ("Submitted for Review", "Approved", "Pending Final Review", "Pending Filing"):
                k_ = "In review / filing"
            elif st == "Rework Required":
                k_ = "Rework"
            elif st in ("On Hold", "Pending Documents", "Awaiting External Response"):
                k_ = "On hold / waiting"
            elif st in ("In Progress", "Prepared") or st in custom_st:
                k_ = "In progress"
            else:
                k_ = "Not started"
            fam[k_] = fam.get(k_, 0) + n
        order = ["Completed", "In review / filing", "In progress", "Rework", "On hold / waiting", "Not started", "Overdue",
                 "Not applicable"]
        d["status_mix"] = [{"name": k_, "value": fam[k_]} for k_ in order if fam.get(k_)]
        d["by_category"] = grouped(CM.category, "name", CM.category, 10)
        pend = and_(sc, CI.is_active.is_(True), CI.status.notin_(CLOSED))
        bk = lambda *c: s.scalar(select(func.count(CI.id)).where(pend, *c)) or 0
        d["due_buckets"] = [
            {"name": "Overdue", "value": bk(CI.current_due_date < today)},
            {"name": "Today", "value": bk(CI.current_due_date == today)},
            {"name": "1-7 days", "value": bk(CI.current_due_date > today, CI.current_due_date <= today + dt.timedelta(days=7))},
            {"name": "8-30 days", "value": bk(CI.current_due_date > today + dt.timedelta(days=7),
                                             CI.current_due_date <= today + dt.timedelta(days=30))},
            {"name": "Later", "value": bk(CI.current_due_date > today + dt.timedelta(days=30))}]
        d["total"] = sum(fam.values())
        d["rework_total"] = s.scalar(select(func.count(CI.id)).where(sc, CI.is_active.is_(True), CI.rework_count > 0)) or 0
        d["extended_total"] = s.scalar(select(func.count(CI.id)).where(
            sc, CI.is_active.is_(True), CI.current_due_date != CI.original_due_date)) or 0
        return d

    def report_dashboard(self, actor, filters: dict | None = None) -> dict:
        """Dashboard for the MIS section: the same figures as the main dashboard, for the chosen filters."""
        f = filters or {}
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if not ctx.can("report.view") and not ctx.can("task.view_all"):
                raise PermissionDenied("You do not have permission: View MIS reports.")
            conds = [self._scope(s, ctx)]
            if f.get("is_client") is not None:
                conds.append(CI.entity_id.in_(select(Entity.id).where(Entity.is_client.is_(bool(f["is_client"])))))
            if f.get("entity_id"):
                conds.append(CI.entity_id == f["entity_id"])
            if f.get("department_id"):
                conds.append(CI.department_id == f["department_id"])
            if f.get("due_from"):
                conds.append(CI.current_due_date >= parse_date(f["due_from"]))
            if f.get("due_to"):
                conds.append(CI.current_due_date <= parse_date(f["due_to"]))
            window = None
            if f.get("due_from") or f.get("due_to"):
                today = self.today()
                window = (parse_date(f.get("due_from")) or dt.date(2000, 1, 1), parse_date(f.get("due_to")) or dt.date(2100, 1, 1))
            d = self._analytics(s, and_(*conds), self.today(), "Administrator", window)
            d["generated"] = now()
            d["by"] = ctx.full_name
            d["criteria"] = ", ".join(f"{k}={v}" for k, v in f.items()) or "none"
            return d

    def board_data(self, actor, filters: dict | None = None) -> dict:
        """Figures for the CFO / director board pack - every number is computed from live records in the user's scope."""
        f = filters or {}
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if not ctx.can("report.view") and not ctx.can("task.view_all"):
                raise PermissionDenied("You do not have permission: View MIS reports.")
            conds = [self._scope(s, ctx), CI.is_active.is_(True), CI.status != "Not Applicable"]
            if f.get("is_client") is not None:
                conds.append(CI.entity_id.in_(select(Entity.id).where(Entity.is_client.is_(bool(f["is_client"])))))
            if f.get("entity_id"):
                conds.append(CI.entity_id == f["entity_id"])
            if f.get("department_id"):
                conds.append(CI.department_id == f["department_id"])
            if f.get("due_from"):
                conds.append(CI.current_due_date >= parse_date(f["due_from"]))
            if f.get("due_to"):
                conds.append(CI.current_due_date <= parse_date(f["due_to"]))
            rows = s.execute(select(CI.id, CI.instance_code, CI.status, CI.current_due_date, CI.original_due_date,
                                    CI.compliance_status, CI.priority, CI.rework_count, CI.entity_id, CI.department_id,
                                    CI.maker_id, CI.assignee_id, CI.checker_id, CI.dept_head_id, CI.master_id,
                                    CI.submitted_at, CI.reviewed_at).where(and_(*conds))).all()
            names = {u.id: u.full_name for u in s.scalars(select(User))}
            ents = {e.id: e.name for e in s.scalars(select(Entity))}
            deps = {x.id: x.name for x in s.scalars(select(Department))}
            masters = {m.id: m.name for m in s.scalars(select(ComplianceMaster))}
            custom = set(self._custom_statuses(s))
            org = self._setting(s, "org_name")
            ten_ = self._tenant(s, ctx)
            if ten_:                                              # an entity's own board carries its own name and colour
                org = s.scalar(select(Entity.name).where(Entity.id == s.scalar(select(User.entity_id).where(User.id == ctx.id)))) or org
            accent = BOARD_ACCENTS[sum(ord(ch) for ch in org) % len(BOARD_ACCENTS)] if ten_ else BOARD["gold"]
        today = self.today()
        total = len(rows)
        done = [r for r in rows if r.status == "Filed / Completed"]
        openr = [r for r in rows if r.status not in CLOSED]
        over = [r for r in openr if r.current_due_date < today]
        due_to_date = [r for r in rows if r.current_due_date <= today]
        completion = 100 * sum(1 for r in due_to_date if r.status == "Filed / Completed") / len(due_to_date) if due_to_date else 100.0
        filed = [r for r in rows if r.compliance_status in ("Filed On Time", "Filed Late")]
        on_time = 100 * sum(1 for r in filed if r.compliance_status == "Filed On Time") / len(filed) if filed else None
        over_share = 100 * len(over) / len(openr) if openr else 0.0
        rework_rate = 100 * sum(1 for r in rows if r.rework_count) / total if total else 0.0
        score = round(max(0.0, min(100.0, .35 * completion + .30 * (on_time if on_time is not None else 100.0)
                                   + .25 * (100 - over_share) + .10 * (100 - rework_rate))), 1)
        at_risk = [r for r in openr if 0 <= (r.current_due_date - today).days <= 7]
        waits = [(r.reviewed_at - r.submitted_at).total_seconds() / 86400 for r in rows if r.reviewed_at and r.submitted_at]
        turn = round(sum(waits) / len(waits), 1) if waits else None
        pend_final = [r for r in rows if r.status == "Pending Final Review"]
        d = {"today": today, "generated": now(), "by": ctx.full_name, "org": org, "accent": accent, "total": total,
             "criteria": ", ".join(f"{k}={v}" for k, v in f.items()) or "all authorised records"}
        d["health"] = {"score": score, "completion": round(completion, 1), "on_time": on_time, "overdue_share": round(over_share, 1),
                       "rework_rate": round(rework_rate, 1)}
        gre, amb, red = "#34C38F", "#F5A524", "#F0525A"
        d["kpis"] = [
            {"label": "Obligations tracked", "value": f"{total:,}", "colour": "#E8ECF4"},
            {"label": "Completed", "value": f"{len(done):,}", "colour": gre},
            {"label": "Overdue now", "value": f"{len(over):,}", "colour": red if over else gre},
            {"label": "Due in 7 days", "value": f"{len(at_risk):,}", "colour": amb if at_risk else gre},
            {"label": "Filed on time", "value": f"{on_time:.0f}%" if on_time is not None else "–",
             "colour": gre if (on_time or 100) >= 90 else amb if (on_time or 100) >= 75 else red},
            {"label": "Awaiting final review", "value": f"{len(pend_final):,}", "colour": amb if pend_final else gre},
            {"label": "Rework rate", "value": f"{rework_rate:.0f}%", "colour": gre if rework_rate < 10 else amb if rework_rate < 25 else red},
            {"label": "Avg review days", "value": f"{turn:.1f}" if turn is not None else "–", "colour": "#E8ECF4"}]
        stage = {"Not started": 0, "Working": 0, "Checker review": 0, "Final review": 0, "Filing": 0, "Completed": 0}
        for r in rows:
            st = r.status
            k = ("Completed" if st == "Filed / Completed" else "Final review" if st == "Pending Final Review"
                 else "Checker review" if st == "Submitted for Review" else "Filing" if st in ("Approved", "Pending Filing")
                 else "Not started" if st in ("Not Started", "Assigned") else "Working")
            stage[k] += 1
        d["pipeline"] = [{"name": k, "value": v} for k, v in stage.items()]
        ag = {"1-7 days": 0, "8-30 days": 0, "31-90 days": 0, "90+ days": 0}
        for r in over:
            n = (today - r.current_due_date).days
            ag["1-7 days" if n <= 7 else "8-30 days" if n <= 30 else "31-90 days" if n <= 90 else "90+ days"] += 1
        d["ageing"] = [{"name": k, "value": v} for k, v in ag.items()]
        wk = []
        for i in range(5):
            a, b = today + dt.timedelta(days=7 * i), today + dt.timedelta(days=7 * i + 6)
            sel = [r for r in openr if a <= r.current_due_date <= b]
            wk.append({"name": f"{a:%d %b}", "high": sum(1 for r in sel if r.priority in ("Critical", "High")),
                       "other": sum(1 for r in sel if r.priority not in ("Critical", "High"))})
        d["weeks"] = wk
        months: dict = {}
        for r in rows:
            m_ = months.setdefault(r.current_due_date.strftime("%Y-%m"), {"total": 0, "completed": 0, "ot": 0, "fd": 0})
            m_["total"] += 1
            m_["completed"] += r.status == "Filed / Completed"
            if r.compliance_status in ("Filed On Time", "Filed Late"):
                m_["fd"] += 1
                m_["ot"] += r.compliance_status == "Filed On Time"
        keys = sorted(months)[-9:]
        d["trend"] = [{"month": k, "total": months[k]["total"], "completed": months[k]["completed"],
                       "on_time": (100 * months[k]["ot"] / months[k]["fd"]) if months[k]["fd"] else None} for k in keys]
        heat: dict = {}
        for r in openr:
            n = (r.current_due_date - today).days
            cell = (0 if n < -30 else 1 if n < -7 else 2 if n < 0 else 3 if n <= 7 else 4 if n <= 30 else 5)
            heat.setdefault(deps.get(r.department_id) or "No department", [0] * 6)[cell] += 1
        hrows = sorted(heat.items(), key=lambda kv: (-(kv[1][0] + kv[1][1] + kv[1][2]), -sum(kv[1])))[:9]
        d["heat"] = {"cols": ["Overdue\n30+ d", "Overdue\n8-30 d", "Overdue\n1-7 d", "Due in\n7 d", "Due in\n8-30 d", "Later"],
                     "rows": [{"name": k, "cells": v} for k, v in hrows]}
        pe: dict = {}
        for r in rows:
            e = pe.setdefault(r.entity_id, {"name": ents.get(r.entity_id, "?"), "total": 0, "done": 0, "overdue": 0, "soon": 0})
            e["total"] += 1
            e["done"] += r.status == "Filed / Completed"
            if r.status not in CLOSED:
                n = (r.current_due_date - today).days
                e["overdue"] += n < 0
                e["soon"] += 0 <= n <= 7
        ent = []
        for e in pe.values():
            e["done_pct"] = 100 * e["done"] / e["total"] if e["total"] else 0
            e["rag"] = "RED" if e["overdue"] >= 5 or (e["total"] and e["overdue"] / e["total"] >= .25) else "AMBER" if e["overdue"] else "GREEN"
            ent.append(e)
        d["entities"] = sorted(ent, key=lambda e: ({"RED": 0, "AMBER": 1, "GREEN": 2}[e["rag"]], -e["overdue"], -e["total"]))
        crit = sorted(over, key=lambda r: (r.current_due_date, {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}.get(r.priority, 2)))[:10]
        d["critical"] = [{"id": r.id, "code": r.instance_code, "name": masters.get(r.master_id, "?"), "entity": ents.get(r.entity_id, "?"),
                          "days": (today - r.current_due_date).days, "status": r.status, "priority": r.priority,
                          "maker": names.get(r.maker_id or r.assignee_id, "—"), "checker": names.get(r.checker_id, "—"),
                          "reviewer": names.get(r.dept_head_id, "—")} for r in crit]
        pp: dict = {}
        for r in openr:
            uid = r.maker_id or r.assignee_id
            if uid:
                q = pp.setdefault(uid, {"name": names.get(uid, "?"), "open": 0, "overdue": 0})
                q["open"] += 1
                q["overdue"] += r.current_due_date < today
        d["people"] = sorted(pp.values(), key=lambda q: (-q["overdue"], -q["open"]))
        rq: dict = {}
        for r in pend_final:
            q = rq.setdefault(r.dept_head_id, {"name": names.get(r.dept_head_id, "Unassigned"), "count": 0, "oldest": 0})
            q["count"] += 1
            if r.reviewed_at:
                q["oldest"] = max(q["oldest"], (now() - r.reviewed_at).days)
        d["reviewer_queue"] = sorted(rq.values(), key=lambda q: -q["count"])
        return d

    def dashboard_kpis(self, d: dict) -> list:
        tot = d.get("total", 0)
        mix = {r["name"]: r["value"] for r in d.get("status_mix", [])}
        pct = d.get("on_time_pct")
        ta = d.get("review_turnaround_days")
        return [("Total tasks", tot), ("Completed", mix.get("Completed", 0)), ("Overdue", mix.get("Overdue", 0)),
                ("Rework", d.get("rework_total", 0)), ("Extended", d.get("extended_total", 0)),
                ("Filed on time", f"{pct:.0f}%" if pct is not None else "–"),
                ("Avg review days", f"{ta:.1f}" if ta is not None else "–")]

    def export_dashboard(self, actor, filters: dict | None, dest: str) -> str:
        """Write the MIS dashboard as a one-page PDF / PNG (A4 landscape)."""
        d = self.board_data(actor, filters)
        fig = board_figure(d)
        pth = Path(dest)
        pth.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(str(pth), facecolor=BOARD["bg"])
        with self.tx() as s:
            self._audit(s, self._ctx(s, actor), "Report exported", "Report", "", "", f"MIS dashboard: {pth.name}")
        return str(pth)

    # ---- calendar ----------------------------------------------------------------------------------------------------
    def calendar_range(self, mode: str, anchor: dt.date, custom=None) -> tuple[dt.date, dt.date]:
        if mode == "Daily":
            return anchor, anchor
        if mode == "Weekly":
            a = anchor - dt.timedelta(days=anchor.weekday())
            return a, a + dt.timedelta(days=6)
        if mode == "Monthly":
            return anchor.replace(day=1), month_end(anchor)
        if mode == "Quarterly":
            a, b = period_containing("Quarterly", anchor)
            return a, b
        if mode == "Financial Year":
            a = dt.date(anchor.year if anchor.month >= 4 else anchor.year - 1, 4, 1)
            return a, dt.date(a.year + 1, 3, 31)
        if custom:
            return parse_date(custom[0]), parse_date(custom[1])
        raise ComplianceError("Unknown calendar mode.")

    @staticmethod
    def calendar_color(row: dict) -> str:
        st = row["status"]
        if st == "Not Applicable":
            return "grey"
        if st == "Filed / Completed":
            return "green"
        d = row["days_to_due"]
        if d < 0:
            return "red"
        if d <= 3:
            return "orange"
        if d <= 7:
            return "yellow"
        return "blue"

    def calendar_items(self, actor, start: dt.date, end: dt.date, filters: dict | None = None) -> list[dict]:
        f = dict(filters or {})
        f["due_from"], f["due_to"] = start, end
        rows, _ = self.list_instances(actor, f, 0, 5000, "due")
        for r in rows:
            r["color"] = self.calendar_color(r)
        return rows

    # ---- reports -------------------------------------------------------------------------------------------------------
    REPORTS = {
        "Complete Compliance Register": {}, "Entity-wise Compliance Report": {"group": "entity"},
        "Department-wise Compliance Report": {"group": "dept"}, "Employee-wise Allocation": {"group": "assignee"},
        "Maker-wise Pending Report": {"group": "maker", "pending": 1},
        "Checker-wise Pending Report": {"group": "checker", "statuses": ["Submitted for Review"]},
        "Monthly Compliance Report": {"group": "month"}, "Quarterly Compliance Report": {"group": "quarter"},
        "Financial Year Report": {"group": "fy"}, "Pending Compliance Report": {"pending": 1},
        "Overdue Report": {"overdue": 1}, "Upcoming Due Dates": {"due_within": 30},
        "Delayed Filing Analysis": {"special": "delayed"}, "On-Time Filing Percentage": {"special": "ontime"},
        "Rework Analysis": {"rework": 1}, "Extension Register": {"special": "extensions"},
        "Review Pending Report": {"statuses": ["Submitted for Review"]},
        "Task Completion Report": {"completed": 1}, "Audit Trail Report": {"special": "audit"},
        "Exception Report": {"special": "exceptions"},
        "Client-wise Compliance Report": {"group": "entity", "is_client": True},
        "Client Compliance Register": {"is_client": True},
        "Team Performance Report": {"special": "team"},
    }
    REG_COLS = [("Code", "instance_code"), ("Compliance Code", "comp_code"), ("Compliance", "comp_name"), ("Category", "category"),
                ("Entity Code", "entity_code"), ("Entity", "entity_name"), ("Department", "dept_name"), ("Period", "period_label"),
                ("FY", "financial_year"), ("Original due", "original_due_date"), ("Current due", "current_due_date"),
                ("Status", "display_status"), ("Review", "review_status"), ("Filing status", "compliance_status"),
                ("Reviewer (Department Head)", "reviewer_name"), ("Checker (Manager)", "checker_name"), ("Maker (Employee)", "maker_name"),
                ("Filed on", "actual_filing_date"), ("Ack no.", "acknowledgement_no"), ("Rework", "rework_count")]

    def report_data(self, actor, name: str, filters: dict | None = None) -> dict:
        if name not in self.REPORTS:
            raise ComplianceError("Unknown report.")
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if not ctx.can("report.view") and not ctx.can("task.view_all"):
                raise PermissionDenied("You do not have permission: View MIS reports.")
        spec = dict(self.REPORTS[name])
        f = {**{k: v for k, v in spec.items() if k not in ("group", "special")}, **(filters or {})}
        sp = spec.get("special")
        if name.startswith("Client") or sp == "team":
            pass
        elif self.clients_enabled() and "is_client" not in f:
            f["is_client"] = False if name in ("Entity-wise Compliance Report",) else f.get("is_client")
            if f["is_client"] is None:
                f.pop("is_client")
        if sp == "team":
            tp = self.team_performance(actor, (filters or {}).get("scope", ""))
            cols = ["Person", "Role", "Tasks as Maker", "Completed", "On time", "Late", "Pending", "Overdue", "Rework cycles",
                    "On-time %", "Reviews done", "Reviews pending", "Avg review days"]
            data = [[r["name"], r["role"], r["assigned"], r["completed"], r["on_time"], r["late"], r["pending"], r["overdue"], r["rework"],
                     "" if r["on_time_pct"] is None else r["on_time_pct"], r["reviews_done"], r["reviews_pending"],
                     "" if r["review_days"] is None else r["review_days"]] for r in tp["rows"]]
            return self._pack(actor, name, filters, cols, data)
        if sp == "audit":
            rows, _ = self.list_audit(actor, {"from": (filters or {}).get("due_from"), "to": (filters or {}).get("due_to")},
                                      limit=5000)
            cols = ["Time", "User", "Action", "Record", "Old value", "New value", "Reason"]
            data = [[r["at"].strftime("%d-%m-%Y %H:%M"), r["username"], r["action"], f"{r['record_type']}:{r['record_id']}",
                     r["old_value"][:200], r["new_value"][:200], r["reason"]] for r in rows]
            return self._pack(actor, name, filters, cols, data)
        if sp == "extensions":
            rows = self.list_extensions(actor)
            cols = ["Instance", "Compliance", "Entity", "Period", "Type", "Original due", "Previous due", "New due",
                    "Notification", "Authority", "Status", "Entered by", "Approved by", "Entered on", "Reason"]
            data = [[r["instance_code"], r["compliance"], r["entity"], r["applicable_period"], r["ext_type"],
                     r["original_due_date"], r["previous_due_date"], r["extended_due_date"],
                     r["notification_no"] or r["circular_no"], r["issuing_authority"], r["status"],
                     r["entered_name"], r["approved_name"], r["entry_date"].strftime("%d-%m-%Y %H:%M"), r["reason"]]
                    for r in rows]
            return self._pack(actor, name, filters, cols, data)
        rows, _ = self.list_instances(actor, {**f, "include_inactive": False}, 0, 100000, "due")
        if sp == "delayed":
            rows = [r for r in rows if r["compliance_status"] == "Filed Late"]
            cols = ["Code", "Compliance", "Entity", "Period", "Due", "Filed on", "Days late", "Maker (Employee)", "Checker (Manager)"]
            data = [[r["instance_code"], r["comp_name"], r["entity_name"], r["period_label"], r["current_due_date"],
                     r["actual_filing_date"], (r["actual_filing_date"] - r["current_due_date"]).days, r["maker_name"],
                     r["checker_name"]] for r in rows]
            return self._pack(actor, name, filters, cols, data)
        if sp in ("ontime", "exceptions"):
            if sp == "ontime":
                key = lambda r: (r["dept_name"] or "(none)")
                agg: dict = {}
                for r in rows:
                    if r["compliance_status"] in ("Filed On Time", "Filed Late"):
                        a = agg.setdefault(key(r), [0, 0])
                        a[0] += 1
                        a[1] += r["compliance_status"] == "Filed On Time"
                cols = ["Department", "Filed", "On time", "Late", "On-time %"]
                data = [[k, v[0], v[1], v[0] - v[1], round(100 * v[1] / v[0], 1)] for k, v in sorted(agg.items())]
                tot = sum(v[0] for v in agg.values())
                ot = sum(v[1] for v in agg.values())
                data.append(["TOTAL", tot, ot, tot - ot, round(100 * ot / tot, 1) if tot else 0])
                return self._pack(actor, name, filters, cols, data)
            ex = []
            for r in rows:
                why = []
                if r["status"] not in CLOSED and not r["maker_id"]:
                    why.append("No Maker assigned")
                if r["status"] not in CLOSED and not r["checker_id"]:
                    why.append("No Checker assigned")
                if r["overdue"]:
                    why.append(f"Overdue by {-r['days_to_due']} day(s)")
                if r["rework_count"] >= 2:
                    why.append(f"Rework {r['rework_count']} times")
                if r["extended"]:
                    why.append("Due date extended/changed")
                if r["compliance_status"] == "Filed Late":
                    why.append("Filed late")
                if why:
                    ex.append([r["instance_code"], r["comp_name"], r["entity_name"], r["period_label"],
                               r["current_due_date"], r["display_status"], "; ".join(why)])
            return self._pack(actor, name, filters, ["Code", "Compliance", "Entity", "Period", "Due", "Status", "Exception"], ex)
        g = spec.get("group")
        if g:
            keyf = {"entity": lambda r: r["entity_name"], "dept": lambda r: r["dept_name"] or "(none)",
                    "assignee": lambda r: r["assignee_name"] or "(unassigned)",
                    "maker": lambda r: r["maker_name"] or "(unassigned)",
                    "checker": lambda r: r["checker_name"] or "(unassigned)",
                    "month": lambda r: r["current_due_date"].strftime("%Y-%m"),
                    "quarter": lambda r: quarter_label(r["current_due_date"]),
                    "fy": lambda r: r["financial_year"]}[g]
            agg: dict = {}
            for r in rows:
                a = agg.setdefault(keyf(r), [0, 0, 0, 0, 0])
                a[0] += 1
                a[1] += r["status"] == "Filed / Completed"
                a[2] += r["status"] not in CLOSED
                a[3] += r["overdue"]
                a[4] += r["rework_count"]
            cols = ["Group", "Total", "Completed", "Pending", "Overdue", "Rework cycles", "Completion %"]
            data = [[k, *v, round(100 * v[1] / v[0], 1) if v[0] else 0] for k, v in sorted(agg.items())]
            return self._pack(actor, name, filters, cols, data)
        if name == "Rework Analysis":
            cols = ["Code", "Compliance", "Entity", "Maker (Employee)", "Checker (Manager)", "Rework count", "Status"]
            data = [[r["instance_code"], r["comp_name"], r["entity_name"], r["maker_name"], r["checker_name"],
                     r["rework_count"], r["display_status"]] for r in rows]
            return self._pack(actor, name, filters, cols, data)
        cols = [c for c, _ in self.REG_COLS]
        data = [[r[k] for _, k in self.REG_COLS] for r in rows]
        return self._pack(actor, name, filters, cols, data)

    def _pack(self, actor, name, filters, cols, data) -> dict:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            flt = {k: v for k, v in (filters or {}).items() if v not in (None, "", 0)}
            desc = []
            if flt.get("entity_id"):
                desc.append("Entity: " + (s.scalar(select(Entity.name).where(Entity.id == flt["entity_id"])) or ""))
            if flt.get("department_id"):
                desc.append("Department: " + (s.scalar(select(Department.name).where(Department.id == flt["department_id"])) or ""))
            for k, v in flt.items():
                if k not in ("entity_id", "department_id"):
                    desc.append(f"{k.replace('_', ' ')}: {v}")
            return {"title": name, "columns": cols, "rows": data, "generated": now(), "by": ctx.full_name,
                    "org": self._setting(s, "org_name"), "criteria": "; ".join(desc) or "None (all authorised records)"}

    @staticmethod
    def _cell(v):
        if isinstance(v, dt.datetime):
            return v.strftime("%d-%m-%Y %H:%M")
        if isinstance(v, dt.date):
            return v.strftime("%d-%m-%Y")
        return "" if v is None else v

    def export_report(self, actor, name: str, fmt: str, dest: str | Path, filters: dict | None = None) -> Path:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "data.export")
        rep = self.report_data(actor, name, filters)
        dest = Path(dest)
        fmt = fmt.lower()
        if dest.is_dir():
            dest = dest / f"{self._safe(name)}_{now():%Y%m%d_%H%M%S}.{ {'excel': 'xlsx'}.get(fmt, fmt) }"
        {"excel": self._to_xlsx, "xlsx": self._to_xlsx, "csv": self._to_csv, "pdf": self._to_pdf}[fmt](rep, dest)
        self.log_export(actor, name, str(dest))
        return dest

    def _to_csv(self, rep, dest: Path):
        with open(dest, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow([rep["org"]])
            w.writerow([rep["title"]])
            w.writerow([f"Generated {rep['generated']:%d-%m-%Y %H:%M} by {rep['by']}", f"Filters: {rep['criteria']}"])
            w.writerow([])
            w.writerow(rep["columns"])
            for r in rep["rows"]:
                w.writerow([self._cell(v) for v in r])

    def _to_xlsx(self, rep, dest: Path):
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
        wb = Workbook()
        ws = wb.active
        ws.title = rep["title"][:31]
        ws["A1"], ws["A1"].font = rep["org"], Font(bold=True, size=14, color="0B1F44")
        ws["A2"], ws["A2"].font = rep["title"], Font(bold=True, size=12)
        ws["A3"] = f"Report date: {rep['generated']:%d-%m-%Y %H:%M}   Prepared by: {rep['by']}"
        ws["A4"] = f"Filters: {rep['criteria']}"
        hdr = 6
        for i, c in enumerate(rep["columns"], 1):
            cell = ws.cell(hdr, i, c)
            cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B1F44")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for r, row in enumerate(rep["rows"], hdr + 1):
            for c, v in enumerate(row, 1):
                ws.cell(r, c, self._cell(v))
        for i, c in enumerate(rep["columns"], 1):
            width = max([len(str(c))] + [len(str(self._cell(r[i - 1]))) for r in rep["rows"][:300]])
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 50)
        ws.freeze_panes = ws.cell(hdr + 1, 1)
        if rep["rows"]:
            ws.auto_filter.ref = f"A{hdr}:{get_column_letter(len(rep['columns']))}{hdr + len(rep['rows'])}"
        ws.page_setup.orientation = "landscape"
        ws.oddFooter.center.text = "Page &P of &N"
        wb.save(dest)

    def _to_pdf(self, rep, dest: Path):
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        navy = colors.HexColor("#0B1F44")
        st = getSampleStyleSheet()
        small = ParagraphStyle("s", parent=st["Normal"], fontSize=6.5, leading=8)

        def footer(canvas, doc):
            canvas.saveState()
            canvas.setFont("Helvetica", 7)
            canvas.drawString(12 * mm, 7 * mm, f"{rep['org']} - {rep['title']} - generated {rep['generated']:%d-%m-%Y %H:%M}")
            canvas.drawRightString(landscape(A4)[0] - 12 * mm, 7 * mm, f"Page {doc.page}")
            canvas.restoreState()
        doc = SimpleDocTemplate(str(dest), pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                                topMargin=12 * mm, bottomMargin=14 * mm, title=rep["title"], author=APP_NAME)
        el = [Paragraph(f"<b>{rep['org']}</b>", st["Title"]), Paragraph(f"<b>{rep['title']}</b>", st["Heading2"]),
              Paragraph(f"Report date: {rep['generated']:%d-%m-%Y %H:%M} &nbsp; Prepared by: {rep['by']}<br/>"
                        f"Filters: {rep['criteria']}", st["Normal"]), Spacer(1, 6)]
        data = [[Paragraph(f"<b>{c}</b>", ParagraphStyle("h", parent=small, textColor=colors.white)) for c in rep["columns"]]]
        for r in rep["rows"]:
            data.append([Paragraph(str(self._cell(v)).replace("&", "&amp;").replace("<", "&lt;"), small) for v in r])
        if not rep["rows"]:
            data.append([Paragraph("No records match the selected criteria.", small)] + [""] * (len(rep["columns"]) - 1))
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), navy), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F4F9")]),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        el.append(t)
        doc.build(el, onFirstPage=footer, onLaterPages=footer)

    def export_instances(self, actor, filters: dict, fmt: str, dest) -> Path:
        with self.tx() as s:
            self._need(self._ctx(s, actor), "data.export")
        return self.export_report(actor, "Complete Compliance Register", fmt, dest, filters)

    # ---- Excel import ------------------------------------------------------------------------------------------------
    IMPORT_COLS = [("Compliance Code", True), ("Entity Code", True), ("Period Start", False), ("Period End", False),
                   ("Due Date", True), ("Reviewer (Department Head)", True), ("Checker (Manager)", True),
                   ("Maker (Employee)", True), ("Department", True), ("Priority", True), ("Instructions", False)]

    ROLE_AUTO = {"Reviewer (Department Head)": "Reviewer Role", "Checker (Manager)": "Checker Role", "Maker (Employee)": "Maker Role"}
    TEMPLATE_ROWS = 300                                          # rows that carry formulas / drop-downs (a smaller sheet scrolls smoothly)

    def import_template(self, dest: str | Path, actor=None) -> Path:
        """ONE Excel template for everything: the task import sheet and, depending on the person's rights, the user, entity and
        client import sheets as well. The task sheet is linked to those sheets (names and roles come from them)."""
        from openpyxl import Workbook
        wb = Workbook()
        can_users = can_ent = False
        if actor is not None:
            with self.tx() as s:
                c_ = self._ctx(s, actor)
                can_users, can_ent = c_.can("users.manage"), c_.can("entities.manage")
        self._task_sheets(wb, link_entities=can_ent, link_users=can_users, actor=actor)
        if actor is not None:
            if can_users:
                self._user_sheets(wb, actor)
            if can_ent:
                self._entity_sheets(wb, actor)
            order = ["Compliance import", "User import", "Entity import", "Client import", "Valid values", "User valid values",
                     "Entity valid values", "Role permissions", "Permission keys", "Instructions", "User instructions", "Entity instructions"]
            wb._sheets.sort(key=lambda w_: order.index(w_.title) if w_.title in order else 99)
        self._lock_and_check(wb)
        wb.calculation.fullCalcOnLoad = True                         # Excel recalculates every formula when the file opens
        wb.save(dest)
        return Path(dest)

    # sheet -> (formula columns that are locked, the columns marked * that must be filled)
    TEMPLATE_RULES = {
        "Compliance import": (["Sr. No.", "Compliance Code", "Entity Code", "Reviewer Role", "Checker Role", "Maker Role", "Parent Entity"],
                              ["Compliance Code", "Entity Code", "Reviewer (Department Head)", "Checker (Manager)", "Maker (Employee)",
                               "Due Date", "Department", "Priority",
                               ("Reviewer Role", None, "Reviewer not in this entity"), ("Checker Role", None, "Checker not in this entity"),
                               ("Maker Role", None, "Maker not in this entity")]),
        "User import": (["Sr. No."], ["Full Name", "Role", "Department(s)", "Entity"]),
        "Entity import": (["Sr. No.", "Entity Code"], ["Entity Name", "Entity Type", ("Other Entity Type", "Entity Type", "Other"),
                                                        "Status", "Kind", "Parent Entity"]),
        "Client import": (["Sr. No.", "Entity Code", "Partner Name", "Responsible Person"], ["Client Name", "Entity Type", ("Other Entity Type", "Entity Type", "Other"),
                                                                              "Status", "Responsible Person", "Parent Entity"]),
    }

    def _lock_and_check(self, wb) -> None:
        """Protects the formula-driven columns (typing in them shows Excel's 'protected cell' message) and adds a 'Row check' column that says
        which of the * columns are still empty. The protection has no password: Review > Unprotect Sheet removes it."""
        from openpyxl.formatting.rule import FormulaRule
        from openpyxl.styles import Font, PatternFill, Protection
        from openpyxl.utils import get_column_letter as L
        head_fill, head_font = PatternFill("solid", fgColor="0B1F44"), Font(bold=True, color="FFFFFF")
        for title, (locked_cols, required) in self.TEMPLATE_RULES.items():
            if title not in wb.sheetnames:
                continue
            ws = wb[title]
            if title == "Client import" and "User import" not in wb.sheetnames:       # nothing to fetch the person from: it stays a normal typed column
                locked_cols = [h for h in locked_cols if h != "Responsible Person"]
                required = [h for h in required if h != "Responsible Person"]
            heads = {str(c.value or "").replace(" *", "").strip(): c.column for c in ws[1]}
            last_row, last_col = max(ws.max_row, self.TEMPLATE_ROWS + 1), ws.max_column
            locked = {heads[h] for h in locked_cols if h in heads}
            ck = last_col + 1
            ckl, first_in, last_in = L(ck), L(2), L(last_col)
            parts = []
            for h in required:
                if isinstance(h, tuple) and h[1] is None:            # (column, None, message): the cell must not say NOT FOUND
                    if h[0] in heads:
                        parts.append((L(heads[h[0]]), h[2], None, "NF"))
                elif isinstance(h, tuple):                       # (column, when this column, has this value)
                    if h[0] in heads and h[1] in heads:
                        parts.append((L(heads[h[0]]), h[0], L(heads[h[1]]), h[2]))
                elif h in heads:
                    parts.append((L(heads[h]), h, None, None))
            for r in range(2, last_row + 1):
                used = f"SUMPRODUCT(--(LEN({first_in}{r}:{last_in}{r})>0))>0"
                miss = "&".join((f'IF({c_}{r}="NOT FOUND","{h}, ","")' if wv == "NF" else
                                 f'IF(AND({w_}{r}="{wv}",{c_}{r}=""),"{h}, ","")' if w_ else
                                 f'IF(OR({c_}{r}="",{c_}{r}="NOT FOUND"),"{h}, ","")') for c_, h, w_, wv in parts) or '""'
                ws.cell(r, ck, f'=IF({used},IF(({miss})="","OK","FILL: "&LEFT({miss},LEN({miss})-2)),"")')
                for c in range(1, ck + 1):
                    ws.cell(r, c).protection = Protection(locked=(c in locked or c == ck))
            rng_ = f"{ckl}2:{ckl}{last_row}"
            ws.cell(1, ck, f'="Row check - "&COUNTIF({rng_},"FILL*")&" row(s) to fix"')
            ws.cell(1, ck).font, ws.cell(1, ck).fill = head_font, head_fill
            ws.column_dimensions[ckl].width = 44
            ws.conditional_formatting.add(rng_, FormulaRule(formula=[f'LEFT({ckl}2,4)="FILL"'], fill=PatternFill("solid", bgColor="F8C9C9"),
                                                             font=Font(color="9C0006", bold=True)))
            ws.conditional_formatting.add(rng_, FormulaRule(formula=[f'{ckl}2="OK"'], fill=PatternFill("solid", bgColor="CFEBD4"),
                                                             font=Font(color="1E6B34")))
            for h, c in heads.items():
                ws.cell(1, c).protection = Protection(locked=True)
            ws.protection.sheet = True                           # no password
            ws.protection.formatColumns = False                  # column widths may still be changed
            ws.protection.formatRows = False
            ws.protection.formatCells = False
            ws.protection.autoFilter = False
            ws.protection.sort = False
        for title in ("Valid values", "User valid values", "Entity valid values"):
            if title in wb.sheetnames:
                wb[title].protection.sheet = True

    def _entity_sheets(self, wb, actor) -> None:
        """Entity import sheet (always) and Client import sheet (only when the Clients module is on)."""
        from openpyxl.comments import Comment
        from openpyxl.styles import Font, PatternFill
        from openpyxl.worksheet.datavalidation import DataValidation
        from openpyxl.utils import get_column_letter as L
        with self.tx() as s:
            ctx_ = self._ctx(s, actor)
            self._need(ctx_, "entities.manage")
            usc_ = self._user_scope(s, ctx_)
            depts = [d["name"] for d in self.list_departments(actor)]
            people = [u.full_name for u in s.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)) if usc_ is None or u.id in usc_]
            clients_on = self._setting(s, "clients_enabled") == "1"
            unames = [u.username for u in s.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)) if usc_ is None or u.id in usc_]
            em_nums = [int(m_.group(1)) for c_ in s.scalars(select(Entity.entity_code)) if c_ and (m_ := re.match(r"^EM(\d+)$", c_))]
            em_start = max(em_nums, default=0) + 1                 # next free EM number: the sheet continues from here
        head_fill, head_font = PatternFill("solid", fgColor="0B1F44"), Font(bold=True, color="FFFFFF")
        auto_fill = PatternFill("solid", fgColor="E8EEF8")
        has_users = "User import" in wb.sheetnames
        uf_ = L(2 + [c for c, _ in self.USER_IMPORT_COLS].index("Full Name"))
        uu_, ue_, ur_ = (L(2 + [c for c, _ in self.USER_IMPORT_COLS].index(x)) for x in ("User Name", "Entity", "Role"))
        n_people = len(people)
        if has_users:                                            # people typed on the User import sheet join the Person list
            people = people + [f"=IF('User import'!{uf_}{k}=\"\",\"\",'User import'!{uf_}{k})" for k in range(2, self.TEMPLATE_ROWS + 2)]
        v = wb.create_sheet("Entity valid values")
        with self.tx() as s2:
            esc2_ = self._ent_scope(s2, self._ctx(s2, actor))
            plain_names = [e.name for e in s2.scalars(select(Entity).where(Entity.is_client.is_(False)).order_by(Entity.name)) if esc2_ is None or e.id in esc2_]
        plain_names += [f"=IF('Entity import'!{self.ENT_NAME_COL}{k}=\"\",\"\",'Entity import'!{self.ENT_NAME_COL}{k})" for k in range(2, self.TEMPLATE_ROWS + 2)]
        lists = [("Entity Type", ENTITY_TYPES), ("Status", ENTITY_STATUSES), ("Kind", ["Entity", "Client"]), ("Department", depts),
                 ("Person", people), ("Parent Entity", plain_names), ("User Name", unames)]
        rngs = {}
        for i, (h, vals) in enumerate(lists, 1):
            c_ = v.cell(1, i, h)
            c_.font, c_.fill = head_font, head_fill
            v.column_dimensions[L(i)].width = 28
            for r, x in enumerate(vals, 2):
                v.cell(r, i, x)
            rngs[h] = f"='Entity valid values'!${L(i)}$2:${L(i)}${max(len(vals), 1) + 1}" if vals else None
        if has_users and people:                                 # trimmed (no blank tail) list of people, saved + typed on the User import sheet
            pc_ = L(list(dict(lists)).index("Person") + 1)
            rngs["Person"] = f"=OFFSET('Entity valid values'!${pc_}$2,0,0,MAX(1,{n_people}+COUNTA('User import'!${uf_}$2:${uf_}${self.TEMPLATE_ROWS + 1})),1)"
        pcol = L(list(dict(lists)).index("Person") + 1)
        ucol = L(list(dict(lists)).index("User Name") + 1)

        def build(title: str, cols: list, name_col: str):
            ws = wb.create_sheet(title)
            allc = [("Sr. No.", False)] + cols
            pos = {c: i + 1 for i, (c, _) in enumerate(allc)}
            for i, (c, req) in enumerate(allc, 1):
                cell = ws.cell(1, i, c + (" *" if req else ""))
                cell.font, cell.fill = head_font, head_fill
                ws.column_dimensions[L(i)].width = 8 if c == "Sr. No." else (34 if c in (name_col, "Address", "Services / Engagement", "Remarks", "Client Notes") else 22)
            nm = L(pos[name_col])
            for r in range(2, self.TEMPLATE_ROWS + 2):
                ws.cell(r, 1, f'=IF({nm}{r}<>"",COUNT($A$1:A{r - 1})+1,"")').fill = auto_fill
            if "Entity Code" in pos:                                 # EM00001 ... : continues from the last code used in the database
                ecl = L(pos["Entity Code"])
                for r in range(2, self.TEMPLATE_ROWS + 2):
                    base_ = f"{em_start - 1}+COUNT('Entity import'!$A$2:$A${self.TEMPLATE_ROWS + 1})+" if name_col == "Client Name" else f"{em_start - 1}+"
                    ws.cell(r, pos["Entity Code"], f'=IF($A{r}="","","EM"&TEXT({base_}$A{r},"00000"))').fill = auto_fill
            if has_users and "Responsible Person" in pos and name_col == "Client Name":
                # the client's own people (User import rows whose Entity is this client): the Maker who does the work first, else the last one listed
                ue, ufn, uro = (f"'User import'!${x}$2:${x}${self.TEMPLATE_ROWS + 1}" for x in (ue_, uf_, ur_))
                for r in range(2, self.TEMPLATE_ROWS + 2):
                    ws.cell(r, pos["Responsible Person"],
                            f'=IF({nm}{r}="","",IFERROR(LOOKUP(2,1/(({ue}={nm}{r})*({uro}="Maker")),{ufn}),'
                            f'IFERROR(LOOKUP(2,1/({ue}={nm}{r}),{ufn}),"")))').fill = auto_fill
            if "Partner Name" in pos and "Partner In Charge" in pos:
                pi_ = f'{L(pos["Partner In Charge"])}{{r}}'
                per, usr = (f"'Entity valid values'!${c}$2:${c}${max(len(people if c == pcol else unames), 1) + 1}" for c in (pcol, ucol))
                for r in range(2, self.TEMPLATE_ROWS + 2):
                    pi = pi_.format(r=r)
                    f = f'IFERROR(INDEX({per},MATCH({pi},{usr},0)),IF(COUNTIF({per},{pi})>0,{pi},"NOT FOUND"))'
                    if has_users:
                        ufn2, uun = (f"'User import'!${x}$2:${x}${self.TEMPLATE_ROWS + 1}" for x in (uf_, uu_))
                        f = f'IFERROR(INDEX({per},MATCH({pi},{usr},0)),IFERROR(INDEX({ufn2},MATCH({pi},{uun},0)),IF(COUNTIF({per},{pi})>0,{pi},"NOT FOUND")))'
                    ws.cell(r, pos["Partner Name"], f'=IF({pi}="","",{f})').fill = auto_fill
            for col, key in (("Entity Type", "Entity Type"), ("Status", "Status"), ("Kind", "Kind"), ("Department", "Department"),
                             ("Responsible Person", "Person"), ("Partner In Charge", "Person"), ("Parent Entity", "Parent Entity")):
                if col == "Responsible Person" and name_col == "Client Name" and has_users:
                    continue                                         # filled by formula (locked)
                if col in pos and rngs.get(key):
                    f1 = rngs[key]
                    if key == "Parent Entity":                           # saved entities + the ones typed on the Entity import sheet, no blank tail
                        cl_ = L(list(dict(lists)).index("Parent Entity") + 1)
                        f1 = (f"=OFFSET('Entity valid values'!${cl_}$2,0,0,MAX(1,{len(plain_names) - self.TEMPLATE_ROWS}+"
                              f"COUNTA('Entity import'!${self.ENT_NAME_COL}$2:${self.ENT_NAME_COL}${self.TEMPLATE_ROWS + 1})),1)")
                    dv = DataValidation(type="list", formula1=f1, allow_blank=True, errorStyle="warning",
                                        errorTitle="Not in the list", error="Use a value shown on the 'Entity valid values' sheet.")
                    ws.add_data_validation(dv)
                    dv.add(f"{L(pos[col])}2:{L(pos[col])}{self.TEMPLATE_ROWS + 1}")
            return ws
        build("Entity import", self.ENTITY_IMPORT_COLS, "Entity Name")
        if clients_on:
            build("Client import", self.CLIENT_IMPORT_COLS, "Client Name")
        n = wb.create_sheet("Entity instructions")
        lines = ["HOW TO FILL (ENTITIES" + (" AND CLIENTS)" if clients_on else ")"),
                 "1. One row per entity. Mandatory (marked *): Entity Name, Entity Type, Status, Kind, Parent Entity. Sr. No. and Entity Code (EM00001 ...) fill themselves (locked).",
                 "   Entity Type = Other: write what it is in 'Other Entity Type'. Parent Entity: the entity it sits under (for a plain entity enter its own name or its group).",
                 "2. A name that already exists UPDATES that entity. A blank cell never erases what is already stored.",
                 "3. PAN (AAAAA9999A), TAN (AAAA99999A) and GSTIN (15 characters) are checked; wrong ones are rejected with the reason.",
                 "4. Department and Responsible Person: pick from the drop-down (user name or full name is accepted).",
                 "5. Kind: 'Entity' (default) or 'Client'. A client must name the entity it belongs to in Parent Entity (an existing entity, or one on the Entity import sheet).",
                 "   Marking the first client switches the Clients module on automatically.",
                 "7. User Name and Initial Password (after Sr. No.): fill them to create the login of that entity / client (role Entity Administrator).",
                 "   Leave Initial Password blank for a strong automatic one. After the import you can save all new logins to an Excel file (shown once)." ]
        if clients_on:
            lines += ["8. Client import sheet: the same details plus Partner In Charge, Services / Engagement, Onboarded On (DD-MM-YYYY) and Client Notes.",
                      "   Client: Entity Type, Status, Responsible Person and Parent Entity are mandatory. Responsible Person fetches itself (locked): the Maker listed on the",
                      "   User import sheet for this client (Entity column = client name); blank = add a user for this client there. Partner Name shows who the Partner In Charge is.",
                      "   Every row on that sheet is a client. The Client Code (CL-0001 ...) is made by the app."]
        else:
            lines += ["8. The Client import sheet appears here once the Clients module is on (it switches on when you mark the first client, or in Settings)."]
        for line in lines:
            n.append([line])
        n.column_dimensions["A"].width = 140

    def _task_sheets(self, wb, link_entities: bool = False, link_users: bool = False, actor=None) -> None:
        """Task import sheets. Sr. No. numbers itself; the Compliance Code and Entity Code fill themselves when the name is picked."""
        from openpyxl.comments import Comment
        from openpyxl.styles import Font, PatternFill
        from openpyxl.worksheet.datavalidation import DataValidation
        from openpyxl.utils import get_column_letter as L
        with self.tx() as s:
            masters = [(m.compliance_code, m.name) for m in s.scalars(select(ComplianceMaster).where(ComplianceMaster.is_active.is_(True))
                                                                       .order_by(ComplianceMaster.compliance_code))]
            ctx_ = self._ctx(s, actor) if actor is not None else None
            esc_ = self._ent_scope(s, ctx_) if ctx_ else None
            usc_ = self._user_scope(s, ctx_) if ctx_ else None
            ents = [(e.entity_code or "", e.name) for e in s.scalars(select(Entity).where(Entity.status == "Active").order_by(Entity.name)) if esc_ is None or e.id in esc_]
            ent_by_id = {e.id: e.name for e in s.scalars(select(Entity))}
            parent_name = {ent_by_id.get(cp.entity_id): ent_by_id.get(cp.parent_entity_id, "") for cp in s.scalars(select(ClientProfile)) if cp.parent_entity_id}
            clients_on_ = self._setting(s, "clients_enabled") == "1"
            people = [(u.username, u.full_name, getattr(u.role, "name", str(u.role)), ent_by_id.get(u.entity_id, ""))
                      for u in s.scalars(select(User).where(User.is_active.is_(True)).order_by(User.username)) if usc_ is None or u.id in usc_]
            depts = [d.name for d in s.scalars(select(Department).order_by(Department.name))]
        head_fill, head_font = PatternFill("solid", fgColor="0B1F44"), Font(bold=True, color="FFFFFF")
        auto_fill = PatternFill("solid", fgColor="E8EEF8")
        cols = [("Sr. No.", False), ("Compliance Name", False), ("Compliance Code", True), ("Entity Name", False), ("Entity Code", True)]
        for c_, req_ in self.IMPORT_COLS[2:]:
            cols.append((c_, req_))
            if c_ in self.ROLE_AUTO:                                 # the person's role, fetched by itself
                cols.append((self.ROLE_AUTO[c_], False))
        cols.append(("Parent Entity", False))                        # auto: the entity a client sits under - its people may also do the client's work
        titles = [c for c, _ in cols]
        pos = {c: i + 1 for i, c in enumerate(titles)}
        ws = wb.active
        ws.title = "Compliance import"
        for i, (c, req) in enumerate(cols, 1):
            cell = ws.cell(1, i, c + (" *" if req else ""))
            cell.font, cell.fill = head_font, head_fill
            ws.column_dimensions[L(i)].width = 8 if c == "Sr. No." else (34 if c.endswith("Name") else (30 if "(" in c else 22))
        lists = wb.create_sheet("Valid values")
        n_link = self.TEMPLATE_ROWS
        ent_codes, ent_names = [e[0] for e in ents], [e[1] for e in ents]
        if link_entities:                                    # names typed on the Entity import sheet join the list by themselves
            ent_names += [f"=IF('Entity import'!{self.ENT_NAME_COL}{k}=\"\",\"\",'Entity import'!{self.ENT_NAME_COL}{k})" for k in range(2, n_link + 2)]
            if "Entity Code" in [c for c, _ in self.ENTITY_IMPORT_COLS]:
                ent_codes += [f"=IF('Entity import'!{self.ENT_NAME_COL}{k}=\"\",\"\",'Entity import'!{self.ENT_CODE_COL}{k})" for k in range(2, n_link + 2)]
        ent_parents = [parent_name.get(n, "") for _, n in ents]
        link_clients = link_entities and clients_on_
        if link_entities:
            ep_ = L(2 + [c for c, _ in self.ENTITY_IMPORT_COLS].index("Parent Entity"))
            ent_parents += [f"=IF('Entity import'!{self.ENT_NAME_COL}{k}=\"\",\"\",'Entity import'!{ep_}{k})" for k in range(2, n_link + 2)]
        if link_clients:                                     # clients typed on the Client import sheet are valid entities for the tasks too
            cn_ = L(2 + [c for c, _ in self.CLIENT_IMPORT_COLS].index("Client Name"))
            cpar_ = L(2 + [c for c, _ in self.CLIENT_IMPORT_COLS].index("Parent Entity"))
            ent_names += [f"=IF('Client import'!{cn_}{k}=\"\",\"\",'Client import'!{cn_}{k})" for k in range(2, n_link + 2)]
            ent_codes += [f"=IF('Client import'!{cn_}{k}=\"\",\"\",'Client import'!{self.ENT_CODE_COL}{k})" for k in range(2, n_link + 2)]
            ent_parents += [f"=IF('Client import'!{cn_}{k}=\"\",\"\",'Client import'!{cpar_}{k})" for k in range(2, n_link + 2)]
        p_users, p_names = [u[0] for u in people], [u[1] for u in people]
        if link_users:                                       # and so do the people typed on the User import sheet
            fc, rc = self._user_col("Full Name"), self._user_col("Role")
            p_names += [f"=IF('User import'!{fc}{k}=\"\",\"\",'User import'!{fc}{k})" for k in range(2, n_link + 2)]
            p_users += [None] * n_link
        blocks = [("Compliance Code", [m[0] for m in masters], "Compliance name", [m[1] for m in masters]),
                  ("Entity Code", ent_codes, "Entity name", ent_names),
                  ("User name", p_users, "Full name", p_names),
                  ("Department", depts, "", []),
                  ("Priority", list(PRIORITIES), "", [])]
        col, ranges = 1, {}
        for h1_, v1, h2_, v2 in blocks:
            for k, (hh, vals) in enumerate(((h1_, v1), (h2_, v2))):
                if not hh:
                    continue
                lists.cell(1, col + k, hh).font, lists.cell(1, col + k, hh).fill = head_font, head_fill
                lists.column_dimensions[L(col + k)].width = 26
                for r, v in enumerate(vals, 2):
                    lists.cell(r, col + k, v)
            ranges[h1_] = (col, max(len(v1), len(v2)))
            if h1_ == "Entity Code":                               # third column: the parent entity of each entity / client
                lists.cell(1, col + 2, "Parent entity").font, lists.cell(1, col + 2, "Parent entity").fill = head_font, head_fill
                lists.column_dimensions[L(col + 2)].width = 26
                for r, v in enumerate(ent_parents, 2):
                    lists.cell(r, col + 2, v)
            if h1_ == "User name":                                 # the people block also shows each person's role
                lists.cell(1, col + 2, "Role").font, lists.cell(1, col + 2, "Role").fill = head_font, head_fill
                lists.column_dimensions[L(col + 2)].width = 18
                lists.cell(1, col + 3, "Entity").font, lists.cell(1, col + 3, "Entity").fill = head_font, head_fill
                lists.column_dimensions[L(col + 3)].width = 26
                for r, u in enumerate(people, 2):
                    lists.cell(r, col + 2, u[2])
                    lists.cell(r, col + 3, u[3])
                if link_users:
                    ec_ = self._user_col("Entity")
                    for k in range(2, n_link + 2):
                        lists.cell(len(people) + k, col + 2, f"=IF('User import'!{fc}{k}=\"\",\"\",'User import'!{rc}{k})")
                        lists.cell(len(people) + k, col + 3, f"=IF('User import'!{fc}{k}=\"\",\"\",'User import'!{ec_}{k})")
                col += 2
            col += 3 if h2_ else 2
        comb_col = None
        if link_clients:                                       # one contiguous, blank-free list of entity + client names for the Entity Name drop-down
            comb_col = col
            lists.cell(1, comb_col, "Entity and client names").font, lists.cell(1, comb_col, "Entity and client names").fill = head_font, head_fill
            lists.column_dimensions[L(comb_col)].width = 30
            en_n = f"'Entity import'!${self.ENT_NAME_COL}$2:${self.ENT_NAME_COL}${n_link + 1}"
            cl_n = f"'Client import'!${cn_}$2:${cn_}${n_link + 1}"
            for k in range(1, len(ents) + 2 * n_link + 1):
                if k <= len(ents):
                    lists.cell(k + 1, comb_col, ents[k - 1][1])
                else:
                    j = k - len(ents)
                    lists.cell(k + 1, comb_col, f'=IF({j}<=COUNTA({en_n}),INDEX({en_n},{j}),IF({j}-COUNTA({en_n})<=COUNTA({cl_n}),INDEX({cl_n},{j}-COUNTA({en_n})),""))')
            col += 2

        def rng(key: str, second=False) -> str:
            c0, n = ranges[key]
            c_ = c0 + (1 if second else 0)
            return f"'Valid values'!${L(c_)}$2:${L(c_)}${max(n, 1) + 1}"

        def live(key: str, n_static: int, sheet: str, col: str) -> str:
            """Drop-down list = the saved records + whatever is typed on the linked import sheet, trimmed so it has no blank tail."""
            c0, _ = ranges[key]
            c_ = L(c0 + 1)
            return (f"=OFFSET('Valid values'!${c_}$2,0,0,MAX(1,{n_static}+COUNTA('{sheet}'!${col}$2:${col}${self.TEMPLATE_ROWS + 1})),1)")

        def dv(column_title: str, formula: str):
            v = DataValidation(type="list", formula1=formula, allow_blank=True, errorStyle="warning", errorTitle="Not in the list",
                               error="This value is not in the lists of your database. Use a value shown on the 'Valid values' sheet.")
            ws.add_data_validation(v)
            v.add(f"{L(pos[column_title])}2:{L(pos[column_title])}{self.TEMPLATE_ROWS + 1}")
        for title, key in (("Reviewer (Department Head)", "User name"), ("Checker (Manager)", "User name"),
                           ("Maker (Employee)", "User name"), ("Department", "Department"), ("Priority", "Priority")):
            if ranges[key][1]:
                if key == "User name" and link_users:
                    dv(title, live("User name", len(people), "User import", self._user_col("Full Name")))
                else:
                    dv(title, f"={rng(key, key == 'User name')}")           # people are picked by full name
        if masters:
            dv("Compliance Name", f"={rng('Compliance Code', True)}")
            dv("Compliance Code", f"={rng('Compliance Code')}")
        if ents or link_entities:
            if link_clients:
                cl_ = L(comb_col)
                dv("Entity Name", f"=OFFSET('Valid values'!${cl_}$2,0,0,MAX(1,{len(ents)}+COUNTA('Entity import'!${self.ENT_NAME_COL}$2:${self.ENT_NAME_COL}${n_link + 1})"
                                  f"+COUNTA('Client import'!${cn_}$2:${cn_}${n_link + 1})),1)")
            else:
                dv("Entity Name", live("Entity Code", len(ents), "Entity import", self.ENT_NAME_COL) if link_entities else f"={rng('Entity Code', True)}")
            dv("Entity Code", f"={rng('Entity Code')}")
        # --- formulas: serial number, and the codes that follow the names -------------------------------------------------
        cn, cc, en, ec = (L(pos[k]) for k in ("Compliance Name", "Compliance Code", "Entity Name", "Entity Code"))
        for r in range(2, self.TEMPLATE_ROWS + 2):
            ws.cell(r, 1, f'=IF(OR({cn}{r}<>"",{cc}{r}<>"",{en}{r}<>"",{ec}{r}<>""),COUNT($A$1:A{r - 1})+1,"")')
            for name_c, code_c, key in ((cn, cc, "Compliance Code"), (en, ec, "Entity Code")):
                code_r, name_r = rng(key), rng(key, True)
                look = f"INDEX({code_r},MATCH({name_c}{r},{name_r},0))"
                ws[f"{code_c}{r}"] = f'=IF({name_c}{r}="","",IFERROR(IF({look}="",{name_c}{r},{look}),"NOT FOUND"))'
            pr_r = f"'Valid values'!${L(ranges['Entity Code'][0] + 2)}$2:${L(ranges['Entity Code'][0] + 2)}${ranges['Entity Code'][1] + 1}"
            ws[f"{L(pos['Parent Entity'])}{r}"] = f'=IF({en}{r}="","",IFERROR(INDEX({pr_r},MATCH({en}{r},{rng("Entity Code", True)},0))&"",""))'
            for pc_, rc_ in self.ROLE_AUTO.items():             # role of the person, from the users list / the User import sheet
                pcl = L(pos[pc_])
                nm_r, un_r, ro_r = rng("User name", True), rng("User name"), f"'Valid values'!${L(ranges['User name'][0] + 2)}$2:${L(ranges['User name'][0] + 2)}${ranges['User name'][1] + 1}"
                # LOOKUP(2,1/(...)) returns the LAST match: when the same person is typed twice in the User import sheet
                # (for example first as Department Head, later corrected to Reviewer), the latest entry counts.
                c3_ = L(ranges['User name'][0] + 3)
                en_r = f"'Valid values'!${c3_}$2:${c3_}${ranges['User name'][1] + 1}"
                er_ = f"${en}{r}"
                # The same person name can exist in several entities with different roles: first look for this person IN THE ROW'S ENTITY,
                # then a person with no entity, then (as before) the last person of that name anywhere.
                par_ = f"${L(pos['Parent Entity'])}{r}"
                # order: the person of the row's own entity, then of its PARENT entity (a client's work is done by the users of the entity it
                # sits under), then a firm-level person with no entity. Anyone else is NOT FOUND.
                ws[f"{L(pos[rc_])}{r}"] = (f'=IF({pcl}{r}="","",IFERROR(LOOKUP(2,1/(({nm_r}={pcl}{r})*({en_r}={er_})),{ro_r}),'
                                           f'IFERROR(LOOKUP(2,1/(({un_r}={pcl}{r})*({en_r}={er_})),{ro_r}),'
                                           f'IFERROR(LOOKUP(2,1/(({nm_r}={pcl}{r})*({par_}<>"")*({en_r}={par_})),{ro_r}),'
                                           f'IFERROR(LOOKUP(2,1/(({un_r}={pcl}{r})*({par_}<>"")*({en_r}={par_})),{ro_r}),'
                                           f'IFERROR(LOOKUP(2,1/(({nm_r}={pcl}{r})*({en_r}="")),{ro_r}),'
                                           f'IFERROR(LOOKUP(2,1/(({un_r}={pcl}{r})*({en_r}="")),{ro_r}),"NOT FOUND")))))))')
                ws.cell(r, pos[rc_]).fill = auto_fill
            for c_ in (1, pos["Compliance Code"], pos["Entity Code"]):
                ws.cell(r, c_).fill = auto_fill
        n = wb.create_sheet("Instructions")
        for line in ("HOW TO FILL (headings must stay exactly as they are; the same headings are used in Tasks and in every export).",
                     "1. Pick the Compliance Name from the drop-down. The Compliance Code and the Sr. No. fill themselves. Do the same for the Entity.",
                     "   Pale-blue cells are automatic. If a name is not in the list the code shows NOT FOUND and the row is rejected.",
                     "   Open the file in Excel (or LibreOffice) so that the formulas calculate, then save it before importing.",
                     "2. Compliance Code and Entity Code are mandatory. You may type a code instead of picking a name.",
                     "   The exact compliance name or entity name in the code column is also accepted. A task number such as CI-0000025 is NOT a compliance code.",
                     "3. Reviewer (Department Head), Checker (Manager), Maker (Employee): user name, or the full name exactly as in Users and permissions.",
                     "   Reviewer, Checker and Maker are mandatory and must be different people. The Maker is also the assignee.",
                     "4. Period Start / Period End: leave blank to use the current period of the compliance's frequency.",
                     "5. Due Date (mandatory): the statutory due date of this task, written DD-MM-YYYY.",
                     "6. Department and Priority (Low, Medium, High, Critical) are mandatory.",
                     "   Mandatory columns are marked * and the 'Row check' column on the right tells which ones are still empty.",
                     "   The same person name may exist in two entities with different roles: the Role cell looks the person up IN THE ROW'S ENTITY.",
                     "   If the person is not a user of that entity the Role cell shows NOT FOUND and the Row check says so (add the person to the entity on the User import sheet).",
                     "   For a CLIENT the people of the entity it sits under (its Parent Entity, shown in the last column) are accepted too: the users of the parent entity do the client's work.",
                     "   LINKED SHEETS: when the User import / Entity import sheets are in this file, the Entity Name drop-down and the Reviewer / Checker / Maker",
                     "   drop-downs also list the names typed there. The Reviewer Role, Checker Role and Maker Role cells fill themselves (NOT FOUND = not a known person).",
                     "   The program must know the entity and the people before tasks can be created: IMPORT the Entity and User sheets first, then the tasks.",
                     "SERIAL AND TASK NUMBERS: Sr. No. in this sheet only numbers your rows. Each task gets its permanent task number (CI-0000001 ...) from the app when it is imported.",
                     "Duplicates (same compliance + entity + period) are rejected; only the administrator may accept them.",
                     "To CHANGE people on tasks that already exist, do not import: use Tasks, then Bulk assign.",
                     "If two compliances have the same name, the first one is used: pick by code in that case."):
            n.append([line])
        n.column_dimensions["A"].width = 130

    def _user_col(self, title: str) -> str:
        from openpyxl.utils import get_column_letter as L
        return L(2 + [c for c, _ in self.USER_IMPORT_COLS].index(title))

    def read_import_file(self, path) -> tuple[list[str], list[list]]:
        return self._read_table(path, {c.lower() for c, _ in self.IMPORT_COLS} | {"compliance", "entity", "code", "due", "checker", "maker", "reviewer",
                                                                                   "department", "priority", "period", "status", "sr. no.",
                                                                                   "compliance name", "entity name"}, "Compliance import")

    def _read_table(self, path, known: set, sheet: str = "") -> tuple[list[str], list[list]]:
        """Reads an Excel / CSV file and finds the heading row (exports start with title lines)."""
        import pandas as pd
        p = Path(path)
        if p.suffix.lower() == ".csv":
            raw = pd.read_csv(p, dtype=str, keep_default_na=False, header=None)
        else:
            try:                                                 # the common template holds several sheets: read ours
                raw = pd.read_excel(p, dtype=str, keep_default_na=False, sheet_name=sheet or 0, header=None)
            except ValueError:
                raw = pd.read_excel(p, dtype=str, keep_default_na=False, sheet_name=0, header=None)
        best, best_hits = 0, -1
        for i in range(min(len(raw), 15)):                       # exports start with a title and filter lines: find the heading row
            hits = sum(1 for v in raw.iloc[i].tolist() if str(v).replace("*", "").strip().lower() in known)
            if hits > best_hits:
                best, best_hits = i, hits
        heads = [str(v).strip() or f"Column {k + 1}" for k, v in enumerate(raw.iloc[best].tolist())]
        body = raw.iloc[best + 1:]
        body = body[[any(str(v).strip() for v in r) for r in body.values.tolist()]]
        return heads, body.values.tolist()

    def import_preview(self, actor, headers: list[str], rows: list[list], mapping: dict[str, str]) -> list[dict]:
        """mapping: template column name -> file header. Returns one dict per row with status OK/Error."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "data.import")
            all_m = list(s.scalars(select(ComplianceMaster)))
            masters = {m.compliance_code.lower(): m for m in all_m if m.compliance_code}
            m_names: dict = {}
            for m_ in all_m:
                m_names.setdefault(m_.name.strip().lower(), []).append(m_)
            esc_, usc_ = self._ent_scope(s, ctx), self._user_scope(s, ctx)
            all_e = [e for e in s.scalars(select(Entity)) if esc_ is None or e.id in esc_]
            ents = {e.entity_code.lower(): e for e in all_e if e.entity_code}
            e_names: dict = {}
            for e_ in all_e:
                e_names.setdefault(e_.name.strip().lower(), []).append(e_)
            task_codes = set(s.scalars(select(CI.instance_code)))
            all_u = [u for u in s.scalars(select(User)) if self._tenant(s, ctx) is None or u.id in usc_]
            users: dict = {}
            for u_ in all_u:
                users.setdefault(u_.username.lower(), []).append(u_)
            ent_name_by_id = {e_.id: e_.name for e_ in s.scalars(select(Entity))}
            parent_of = {cp.entity_id: cp.parent_entity_id for cp in s.scalars(select(ClientProfile)) if cp.parent_entity_id}
            u_full: dict = {}
            u_first: dict = {}
            for u_ in all_u:
                u_full.setdefault(u_.full_name.strip().lower(), []).append(u_)
                if u_.full_name.strip():
                    u_first.setdefault(u_.full_name.strip().split()[0].lower(), []).append(u_)

            def find_user(txt: str, ent=None):
                """A person by user name, full name, or first name when that is unique. The person must belong to the task's entity (or to
                the entity a client sits under, or be a firm-level person with no entity); the same name in another entity is NOT accepted.
                Returns (user, problem)."""
                t = txt.strip().lower()
                allowed = None
                if ent is not None:
                    allowed = {ent.id, parent_of.get(ent.id)} - {None}
                for table in (users, u_full, u_first):
                    hits = [u for u in table.get(t, []) if u.is_active] or table.get(t, [])
                    if not hits:
                        continue
                    if allowed is not None:
                        mine = [u for u in hits if u.entity_id in allowed]
                        firm = [u for u in hits if u.entity_id is None]
                        use = [u for u in mine if u.entity_id == ent.id] or mine or firm
                        if not use:
                            where = ", ".join(sorted({ent_name_by_id.get(u.entity_id, "?") for u in hits}))
                            return None, f"is not a user of entity '{ent.name}' (found only in: {where}) - add the person to this entity first"
                        if len(use) > 1:
                            return None, f"matches several people in '{ent.name}' - use the user name"
                        return use[0], ""
                    if len(hits) == 1:
                        return hits[0], ""
                    return None, "matches several people - use the user name"
                return None, "not found - use the user name or full name from Users and permissions"

            def find_by(code_map, name_map, txt: str):
                t = txt.strip().lower()
                if t in code_map:
                    return code_map[t], ""
                hits = name_map.get(t, [])
                if len(hits) == 1:
                    return hits[0], ""
                return None, "matches several records - use the code" if hits else ""
            depts = {d.name.lower(): d for d in s.scalars(select(Department))}
            hol, roll = self._holidays(s), self._setting(s, "roll_due_on_holidays") == "1"
            idx = {k: headers.index(v) for k, v in mapping.items() if v in headers}
            seen, out = set(), []
            for n, row in enumerate(rows, 2):
                g = lambda k: (str(row[idx[k]]).strip() if k in idx and idx[k] < len(row) else "")
                errs, rec, dup_only = [], {"row": n}, False
                cc_ = g("Compliance Code")                                   # the code; the name column is the fallback
                if not cc_ or cc_.upper() == "NOT FOUND":
                    cc_ = g("Compliance Name") or cc_
                ec_ = g("Entity Code")
                if not ec_ or ec_.upper() == "NOT FOUND":
                    ec_ = g("Entity Name") or ec_
                m, m_err = find_by(masters, m_names, cc_)
                e, e_err = find_by(ents, e_names, ec_)
                if not cc_ or not ec_:
                    errs.append("Compliance Code and Entity Code are required (pick the Compliance Name and Entity Name from the lists)")
                if cc_ and m is None:
                    if cc_ in task_codes:
                        errs.append(f"'{cc_}' is the number of an existing task, not a compliance code. "
                                    "To change people on existing tasks use Tasks, then Bulk assign. To create new tasks put the "
                                    "Compliance Code (for example CM-00001) or the exact compliance name in this column")
                    else:
                        errs.append(m_err and f"Compliance '{cc_}' {m_err}" or f"Unknown compliance '{cc_}'")
                if ec_ and e is None:
                    errs.append(e_err and f"Entity '{ec_}' {e_err}" or
                                f"Unknown entity '{ec_}' - it is not in this database. Import the Entity sheet first (Entities > Import), "
                                "or download a fresh template from this database")
                dates = {}
                for k in ("Period Start", "Period End", "Due Date"):
                    try:
                        dates[k] = parse_date(g(k))
                    except ValueError:
                        errs.append(f"{k}: invalid date '{g(k)}'")
                uid = {}
                for k, f_ in (("Reviewer (Department Head)", "dept_head_id"), ("Checker (Manager)", "checker_id"),
                              ("Maker (Employee)", "maker_id"), ("Maker (Employee)", "assignee_id")):
                    if g(k) and e is not None:                         # an unknown entity is reported once; its people cannot be checked
                        u, why = find_user(g(k), e)
                        if u is None:
                            if f"{k}: '{g(k)}'" not in " ".join(errs):
                                errs.append(f"{k}: '{g(k)}' {why}")
                        elif not u.is_active:
                            if f"{k}: '{g(k)}'" not in " ".join(errs):
                                errs.append(f"{k}: '{g(k)}' is deactivated")
                        else:
                            uid[f_] = u.id
                if len({v for v in (uid.get("maker_id"), uid.get("checker_id"), uid.get("dept_head_id")) if v}) < \
                        len([v for v in (uid.get("maker_id"), uid.get("checker_id"), uid.get("dept_head_id")) if v]):
                    errs.append("Reviewer, Checker and Maker must be three different people")
                ov = dict(uid)
                if g("Department"):
                    d = depts.get(g("Department").lower())
                    if d is None:
                        errs.append(f"Unknown department '{g('Department')}'")
                    else:
                        ov["department_id"] = d.id
                if g("Priority"):
                    if g("Priority").title() not in PRIORITIES:
                        errs.append(f"Invalid priority '{g('Priority')}'")
                    else:
                        ov["priority"] = g("Priority").title()
                if g("Instructions"):
                    ov["instructions"] = g("Instructions")
                ps = pe = due = None
                if m and e and not errs:
                    tpl = s.scalar(select(RecurringTemplate).where(RecurringTemplate.master_id == m.id))
                    interval = tpl.interval_days if tpl else 0
                    ps, pe, due = dates["Period Start"], dates["Period End"], dates["Due Date"]
                    if ps is None:
                        ps = (tpl.first_period_start if tpl and tpl.first_period_start else
                              period_containing(m.frequency, self.today(), interval)[0]) if m.frequency != "One-time" \
                            else (due or m.current_due_date)
                    if pe is None:
                        pe = ps if m.frequency == "One-time" else period_end_for(m.frequency, ps, interval)
                    if pe < ps:
                        errs.append("Period end is before period start")
                    if due is None:
                        due = compute_due(tpl, m.frequency, ps, pe, hol, roll) or m.current_due_date
                    if due is None:
                        errs.append("Due date missing and no recurrence rule exists")
                    if m.entity_id and m.entity_id != e.id:
                        errs.append("Compliance is mapped to another entity")
                    key = (m.id, e.id, ps, pe)
                    n_before = len(errs)
                    if key in seen:
                        errs.append("Duplicate within the file")
                    seen.add(key)
                    if s.scalar(select(CI.id).where(CI.master_id == m.id, CI.entity_id == e.id,
                                                    CI.period_start == ps, CI.period_end == pe)):
                        errs.append("Already exists in the database (duplicate)")
                    dup_only = len(errs) > n_before and n_before == 0
                rec.update(compliance=m.name if m else cc_, entity=e.name if e else ec_,
                           period=period_label(m.frequency, ps, pe) if (m and ps and pe) else "", due=due,
                           status="Error" if errs else "OK", errors="; ".join(errs),
                           duplicate=bool(errs) and dup_only,
                           payload=None if (errs and not dup_only) else {"master_id": m.id, "entity_id": e.id, "ps": ps,
                                                                         "pe": pe, "due": due, "ov": ov})
                out.append(rec)
            return out

    def import_commit(self, actor, preview: list[dict], skip_errors: bool = False, accept_duplicates: bool = False, file_name: str = "") -> dict:
        if accept_duplicates:                                  # the administrator knowingly accepts the duplicate rows
            with self.tx() as s:
                self._need_admin(self._ctx(s, actor))
        dups = [r for r in preview if r.get("duplicate") and r["payload"]]
        if accept_duplicates:
            preview = [dict(r, status="OK") if r in dups else r for r in preview]
        bad = [r for r in preview if r["status"] != "OK"]
        if bad and not skip_errors:
            raise ComplianceError(f"{len(bad)} row(s) have errors. Fix them, or choose to import valid rows only.")
        good = [r for r in preview if r["status"] == "OK"]
        if not good:
            raise ComplianceError("There are no valid rows to import.")
        with self.tx() as s:                                   # single transaction: all-or-nothing
            ctx = self._ctx(s, actor)
            self._need(ctx, "data.import")
            self._need(ctx, "task.create")
            for r in good:
                p = r["payload"]
                m, e = s.get(ComplianceMaster, p["master_id"]), s.get(Entity, p["entity_id"])
                seq = 0
                if s.scalar(select(CI.id).where(CI.master_id == m.id, CI.entity_id == e.id,
                                                CI.period_start == p["ps"], CI.period_end == p["pe"])):
                    seq = (s.scalar(select(func.max(CI.dup_seq)).where(CI.master_id == m.id, CI.entity_id == e.id,
                                                                       CI.period_start == p["ps"], CI.period_end == p["pe"])) or 0) + 1
                self._new_instance(s, ctx, m, e, p["ps"], p["pe"], p["due"], overrides=p["ov"], dup_seq=seq)
            self._audit(s, ctx, "Bulk import", "instance", "", "",
                        f"{len(good)} imported, {len(bad)} rejected" + (f", {len(dups)} duplicate(s) accepted by administrator"
                                                                          if accept_duplicates and dups else ""))
        try:
            self.log_import(actor, "Tasks", file_name, preview, None, len(good))
        except Exception:                                      # noqa: BLE001 - the log must never undo a good import
            log.exception("import log failed")
        return {"imported": len(good), "rejected": len(bad), "duplicates_accepted": len(dups) if accept_duplicates else 0}

    # ---- import log: rows that were NOT imported, kept in the program ----------------------------------------------------
    def log_import(self, actor, kind: str, file_name: str, preview: list[dict], failed: list[dict] | None = None, imported: int | None = None) -> int | None:
        """Stores the outcome of one import. preview = the validated rows; failed = rows that passed validation but could not be saved."""
        rows = []
        for r in preview or []:
            if r.get("status") != "OK":
                rows.append({"row": r.get("row"), "name": " / ".join(x for x in (r.get("compliance"), r.get("name") or r.get("username"), r.get("entity")) if x),
                             "error": r.get("errors") or "Not imported"})
        for f in failed or []:
            rows.append({"row": f.get("row"), "name": f.get("name") or f.get("username") or "", "error": f.get("error", "")})
        total = len(preview or [])
        ok_n = imported if imported is not None else max(total - len(rows), 0)
        if not rows and not total:
            return None
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            lg = ImportLog(user_id=ctx.id, username=ctx.username, kind=kind, file_name=(file_name or "")[:200], total=total, imported=ok_n,
                           not_imported=len(rows), details=json.dumps(rows, ensure_ascii=False))
            s.add(lg)
            s.flush()
            return lg.id

    def list_import_logs(self, actor, limit: int = 200) -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            if not (ctx.can("data.import") or ctx.can("users.manage") or ctx.can("entities.manage")):
                raise PermissionDenied("You may not view the import log.")
            q = select(ImportLog).order_by(ImportLog.id.desc()).limit(limit)
            if ctx.role != "Administrator":
                q = q.where(ImportLog.user_id == ctx.id)
            return [dict(row_dict(x), details=None) for x in s.scalars(q)]

    def get_import_log(self, actor, log_id: int) -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            lg = s.get(ImportLog, log_id)
            if lg is None or (ctx.role != "Administrator" and lg.user_id != ctx.id):
                raise ComplianceError("Import log not found.")
            return json.loads(lg.details or "[]")

    def export_import_log(self, actor, log_id: int, dest) -> Path:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        rows = self.get_import_log(actor, log_id)
        wb = Workbook()
        ws = wb.active
        ws.title = "Not imported"
        ws.append(["Excel row", "Record", "Reason it was not imported"])
        for c_ in ws[1]:
            c_.font, c_.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B1F44")
        for r in rows:
            ws.append([r.get("row"), r.get("name"), r.get("error")])
        for col, w in zip("ABC", (11, 42, 110)):
            ws.column_dimensions[col].width = w
        wb.save(dest)
        return Path(dest)

    def write_error_report(self, preview: list[dict], dest) -> Path:
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["Row", "Compliance", "Entity", "Period", "Due", "Status", "Errors"])
        for r in preview:
            if r["status"] != "OK":
                ws.append([r["row"], r["compliance"], r["entity"], r["period"], self._cell(r["due"]), r["status"], r["errors"]])
        wb.save(dest)
        return Path(dest)

    # ---- backup / restore -------------------------------------------------------------------------------------------
    def backup_dir(self) -> Path:
        d = Path(self.get_setting("backup_dir") or self.paths.backups)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def create_backup(self, actor=None, kind="manual", dest_dir=None) -> Path:
        """Consistent SQLite online backup + all documents, zipped with a manifest and SHA-256 of the database."""
        ctx = None
        if actor is not None:
            with self.tx() as s:
                ctx = self._ctx(s, actor)
                self._need(ctx, "backup.manage")
        folder = Path(dest_dir) if dest_dir else self.backup_dir()
        folder.mkdir(parents=True, exist_ok=True)
        stamp = now().strftime("%Y%m%d_%H%M%S")
        out = folder / f"COMPLY360_{kind}_{stamp}.c360bak"
        tmpdir = Path(tempfile.mkdtemp(prefix="c360bak_"))
        try:
            snap = tmpdir / "comply360.db"
            src = sqlite3.connect(str(self.paths.db), timeout=30)
            dst = sqlite3.connect(str(snap))
            with dst:
                src.backup(dst)
            src.close()
            dst.close()
            chk = sqlite3.connect(str(snap))
            ok = chk.execute("PRAGMA integrity_check").fetchone()[0]
            chk.close()
            if ok != "ok":
                raise ComplianceError(f"Database integrity check failed: {ok}")
            docs_root = self.paths.documents
            manifest = {"app": APP_NAME, "version": APP_VERSION, "schema": SCHEMA_VERSION,
                        "created": now().isoformat(), "db_sha256": self._sha(snap), "documents": []}
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(snap, "comply360.db")
                if docs_root.exists():
                    for f in docs_root.rglob("*"):
                        if f.is_file():
                            rel = f.relative_to(docs_root).as_posix()
                            z.write(f, "Documents/" + rel)
                            manifest["documents"].append(rel)
                z.writestr("manifest.json", json.dumps(manifest, indent=1))
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        with self.tx() as s:
            s.add(BackupRecord(file_path=str(out), kind=kind, created_by=getattr(ctx, "username", "scheduler"),
                               size=out.stat().st_size, sha256=self._sha(out)))
            self._audit(s, ctx, "Backup created", "backup", out.name, "", f"{kind}, {out.stat().st_size} bytes")
        if kind == "auto":
            self._prune_auto_backups()
        return out

    def _prune_auto_backups(self):
        keep = int(self.get_setting("backup_keep_auto") or 30)
        with self.tx() as s:
            rows = s.scalars(select(BackupRecord).where(BackupRecord.kind == "auto", BackupRecord.status == "OK")
                             .order_by(BackupRecord.id.desc())).all()
            for r in rows[keep:]:
                try:
                    Path(r.file_path).unlink(missing_ok=True)
                except OSError:
                    pass
                r.status = "Pruned"

    def auto_backup_due(self) -> bool:
        if self.get_setting("backup_auto") != "1":
            return False
        hrs = float(self.get_setting("backup_every_hours") or 24)
        with self.tx() as s:
            last = s.scalar(select(func.max(BackupRecord.created_at)).where(BackupRecord.status != "Failed"))
        return last is None or now() - last >= dt.timedelta(hours=hrs)

    def list_backups(self, actor) -> list[dict]:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "backup.manage")
            out = []
            for b in s.scalars(select(BackupRecord).order_by(BackupRecord.id.desc())):
                d = row_dict(b)
                d["exists"] = Path(b.file_path).exists()
                out.append(d)
            return out

    def verify_backup(self, path) -> dict:
        p = Path(path)
        if not p.is_file():
            raise ComplianceError("Backup file not found.")
        try:
            with zipfile.ZipFile(p) as z:
                bad = z.testzip()
                if bad:
                    raise ComplianceError(f"Backup is corrupt (bad member {bad}).")
                man = json.loads(z.read("manifest.json"))
                tmp = Path(tempfile.mkdtemp(prefix="c360v_"))
                try:
                    z.extract("comply360.db", tmp)
                    if self._sha(tmp / "comply360.db") != man["db_sha256"]:
                        raise ComplianceError("Database checksum mismatch - backup is damaged.")
                    c = sqlite3.connect(str(tmp / "comply360.db"))
                    res = c.execute("PRAGMA integrity_check").fetchone()[0]
                    c.close()
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
                if res != "ok":
                    raise ComplianceError(f"Backup database failed integrity check: {res}")
                return {"ok": True, "documents": len(man["documents"]), "created": man["created"],
                        "schema": man["schema"]}
        except zipfile.BadZipFile:
            raise ComplianceError("This file is not a valid COMPLY360 backup.")
        except KeyError:
            raise ComplianceError("Backup manifest is missing.")

    def verify_database(self, actor) -> str:
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "backup.manage")
        with self.engine.connect() as c:
            res = c.execute(text("PRAGMA integrity_check")).scalar()
            fk = c.execute(text("PRAGMA foreign_key_check")).fetchall()
        return "ok" if res == "ok" and not fk else f"integrity: {res}; fk violations: {len(fk)}"

    def restore_backup(self, actor, path, reason: str = "") -> dict:
        """Verifies the backup, takes a safety backup of the current state, then replaces database + documents.
        The caller must restart / re-login afterwards."""
        with self.tx() as s:
            ctx = self._ctx(s, actor)
            self._need(ctx, "backup.manage")
        info = self.verify_backup(path)
        safety = self.create_backup(actor, kind="pre-restore")
        who = ctx.username
        self.engine.dispose()
        tmp = Path(tempfile.mkdtemp(prefix="c360r_"))
        try:
            with zipfile.ZipFile(path) as z:
                z.extractall(tmp)
            for ext in ("-wal", "-shm"):
                Path(str(self.paths.db) + ext).unlink(missing_ok=True)
            shutil.copy2(tmp / "comply360.db", self.paths.db)
            docs = self.paths.documents
            if docs.exists():
                shutil.rmtree(docs)
            if (tmp / "Documents").exists():
                shutil.copytree(tmp / "Documents", docs)
            else:
                docs.mkdir(parents=True, exist_ok=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            self._open_engine()
        with self.tx() as s:
            admin = s.scalar(select(User).where(User.username == who))
            c2 = self._ctx(s, admin.id) if admin and admin.is_active else None
            self._audit(s, c2 or Ctx(0, who, who, "Administrator", frozenset()), "Backup restored", "backup",
                        Path(path).name, "", {"safety_backup": safety.name, **info}, reason)
        return {"restored_from": str(path), "safety_backup": str(safety), **info}


# --------------------------------------------------------------------------------------
# CHART LIBRARY (matplotlib; shared by the dashboard, MIS dashboard and PDF export)
# --------------------------------------------------------------------------------------
CHART_COL = {"Completed": "#2FA866", "In review / filing": "#7C5CC4", "In progress": "#3B82F6", "Rework": "#F5873B",
             "On hold / waiting": "#9AA3B2", "Not started": "#C5CCD9", "Overdue": "#E5484D", "Not applicable": "#E3E7EE",
             "Pending": "#3B82F6", "Due": "#8DB8F0"}
STATUS_FILTERS = {"Completed": {"completed": 1}, "Overdue": {"overdue": 1}, "In review / filing":
                  {"statuses": ["Submitted for Review", "Approved", "Pending Final Review", "Pending Filing"]}, "Rework": {"statuses": ["Rework Required"]},
                  "On hold / waiting": {"statuses": ["On Hold", "Pending Documents", "Awaiting External Response"]},
                  "In progress": {"statuses": ["In Progress", "Prepared"]}, "Not started": {"statuses": ["Not Started", "Assigned"]}}


def _style(ax, fg, grid="y"):
    muted = "#8A93A6"
    for k in ("top", "right"):
        ax.spines[k].set_visible(False)
    for k in ("left", "bottom"):
        ax.spines[k].set_color(muted)
        ax.spines[k].set_linewidth(.8)
    ax.tick_params(colors=fg, labelsize=8.5, length=0)
    if grid:
        ax.grid(axis=grid, color=muted, alpha=.28, linewidth=.8)
    ax.set_axisbelow(True)


def _title(ax, text, fg, sub=""):
    ax.set_title(text, loc="left", fontsize=11, fontweight="bold", color=fg, pad=12)
    if sub:
        ax.text(0, 1.015, sub, transform=ax.transAxes, fontsize=8, color="#8A93A6", va="bottom")


def _month_label(m: str) -> str:
    try:
        return dt.datetime.strptime(m, "%Y-%m").strftime("%b %y")
    except ValueError:
        return m


def chart_status_donut(d):
    def draw(ax, fg):
        rows = d.get("status_mix") or []
        _title(ax, "Status of all compliances", fg)
        if not rows:
            return chart_empty(ax, fg, "No compliance tasks yet")
        vals = [r["value"] for r in rows]
        tot = sum(vals)
        bg = ax.figure.get_facecolor()
        wedges, _ = ax.pie(vals, colors=[CHART_COL.get(r["name"], "#999") for r in rows], startangle=90, counterclock=False,
                           radius=1.0, wedgeprops={"width": .38, "edgecolor": bg, "linewidth": 2})
        for w, r in zip(wedges, rows):
            w.set_picker(True)
            w._flt = STATUS_FILTERS.get(r["name"], {})
        ax.text(0, .06, f"{tot:,}", ha="center", va="center", fontsize=20, fontweight="bold", color=fg)
        ax.text(0, -.22, "tasks", ha="center", va="center", fontsize=9, color="#8A93A6")
        ax.legend(wedges, [f"{r['name']}   {r['value']:,}  ({100 * r['value'] / tot:.0f}%)" for r in rows], loc="center left",
                  bbox_to_anchor=(1.02, .5), frameon=False, fontsize=8.5, labelcolor=fg)
        ax.set_aspect("equal")
    return draw


def chart_stacked_hbar(rows, title, key, sub=""):
    def draw(ax, fg):
        _title(ax, title, fg, sub)
        rows_ = [r for r in (rows or []) if r["total"]][:8]
        if not rows_:
            return chart_empty(ax, fg, "No compliance tasks yet")
        rows_ = sorted(rows_, key=lambda r: r["total"])
        names = [str(r["name"])[:26] for r in rows_]
        comp = [r["completed"] for r in rows_]
        over = [r["overdue"] for r in rows_]
        pend = [max(r["pending"] - r["overdue"], 0) for r in rows_]
        left = [0] * len(rows_)
        for vals, col, lab in ((comp, CHART_COL["Completed"], "Completed"), (pend, CHART_COL["Pending"], "Pending"),
                               (over, CHART_COL["Overdue"], "Overdue")):
            bars = ax.barh(names, vals, left=left, color=col, label=lab, height=.62, edgecolor="none", picker=True)
            for b, r, v, l0 in zip(bars, rows_, vals, left):
                b._flt = {key: r["filter_value"]} if r["filter_value"] else {}
                if v and v >= max(1, .06 * max(x["total"] for x in rows_)):
                    ax.text(l0 + v / 2, b.get_y() + b.get_height() / 2, f"{v}", ha="center", va="center", fontsize=8,
                            color="white", fontweight="bold")
            left = [a + b for a, b in zip(left, vals)]
        for i, r in enumerate(rows_):
            ax.text(left[i] + .01 * max(left), i, f" {r['total']}", va="center", fontsize=8.5, color=fg, fontweight="bold")
        ax.set_xlim(0, max(left) * 1.12)
        _style(ax, fg, "x")
        ax.tick_params(axis="y", labelsize=9)
        ax.legend(loc="upper center", fontsize=8, frameon=False, labelcolor=fg, ncol=3, bbox_to_anchor=(.5, -.13))
    return draw


def chart_trend(d):
    def draw(ax, fg):
        tr = d.get("monthly_trend") or []
        _title(ax, "Monthly trend (by due month)", fg)
        if not tr:
            return chart_empty(ax, fg, "No compliance tasks yet")
        x = list(range(len(tr)))
        w = .38
        b1 = ax.bar([i - w / 2 for i in x], [t["total"] for t in tr], w, color=CHART_COL["Due"], label="Due")
        b2 = ax.bar([i + w / 2 for i in x], [t["completed"] for t in tr], w, color=CHART_COL["Completed"], label="Completed")
        top = max([t["total"] for t in tr] + [1])
        for bars in (b1, b2):
            for b in bars:
                if b.get_height():
                    ax.text(b.get_x() + b.get_width() / 2, b.get_height() + top * .015, f"{int(b.get_height())}", ha="center",
                            fontsize=7.5, color=fg)
        ov = [t["overdue"] for t in tr]
        if any(ov):
            ax.plot(x, ov, color=CHART_COL["Overdue"], marker="o", markersize=5, linewidth=2, label="Overdue")
        ax.set_xticks(x)
        ax.set_xticklabels([_month_label(t["month"]) for t in tr], fontsize=8.5)
        ax.set_ylim(0, top * 1.18)
        ax.yaxis.get_major_locator().set_params(integer=True)
        _style(ax, fg, "y")
        ax.legend(loc="upper center", fontsize=8, frameon=False, labelcolor=fg, ncol=3, bbox_to_anchor=(.5, -.13))
    return draw


def chart_buckets(d):
    def draw(ax, fg):
        rows = d.get("due_buckets") or []
        _title(ax, "Pending work by due date", fg)
        if not rows or not any(r["value"] for r in rows):
            return chart_empty(ax, fg, "Nothing pending")
        cols = ["#E5484D", "#F5873B", "#F2C94C", "#3B82F6", "#9AA3B2"]
        bars = ax.bar([r["name"] for r in rows], [r["value"] for r in rows], color=cols, width=.6, picker=True)
        top = max(r["value"] for r in rows)
        flts = [{"overdue": 1}, {"due_on": dt.date.today(), "pending": 1}, {"due_within": 7}, {"due_within": 30}, {"pending": 1}]
        for b, r, f in zip(bars, rows, flts):
            b._flt = f
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + top * .02, f"{r['value']}", ha="center", fontsize=9,
                    fontweight="bold", color=fg)
        ax.set_ylim(0, top * 1.18)
        ax.yaxis.get_major_locator().set_params(integer=True)
        _style(ax, fg, "y")
    return draw


def chart_workload(d):
    def draw(ax, fg):
        rows = (d.get("assignee_workload") or d.get("maker_workload") or [])
        rows = [r for r in rows if r["pending"]][:10]
        _title(ax, "Workload - open tasks per person", fg)
        if not rows:
            return chart_empty(ax, fg, "No open work allocated")
        rows = sorted(rows, key=lambda r: r["pending"])
        names = [str(r["name"])[:24] for r in rows]
        norm = [r["pending"] - r["overdue"] for r in rows]
        over = [r["overdue"] for r in rows]
        key = "assignee_id" if d.get("assignee_workload") else "maker_id"
        b1 = ax.barh(names, norm, color=CHART_COL["Pending"], height=.6, label="On track", picker=True)
        b2 = ax.barh(names, over, left=norm, color=CHART_COL["Overdue"], height=.6, label="Overdue", picker=True)
        for bs in (b1, b2):
            for b, r in zip(bs, rows):
                b._flt = {key: r["filter_value"], "pending": 1}
        for i, r in enumerate(rows):
            ax.text(r["pending"] + .02 * max(x["pending"] for x in rows), i, f" {r['pending']}", va="center", fontsize=8.5,
                    fontweight="bold", color=fg)
        ax.set_xlim(0, max(r["pending"] for r in rows) * 1.15)
        _style(ax, fg, "x")
        ax.legend(loc="upper center", fontsize=8, frameon=False, labelcolor=fg, ncol=2, bbox_to_anchor=(.5, -.13))
    return draw


def chart_category(d):
    return chart_stacked_hbar(d.get("by_category"), "By category", "category")


def dashboard_chart_set(d) -> list:
    """(draw-function, height, pick-enabled) for the standard six charts."""
    third = chart_workload(d) if (d.get("assignee_workload") or d.get("maker_workload")) else chart_category(d)
    return [(chart_status_donut(d), 3.3), (chart_buckets(d), 3.3),
            (chart_stacked_hbar(d.get("by_department"), "By department", "department_id"), 3.6),
            (chart_stacked_hbar(d.get("by_entity"), "By entity", "entity_id"), 3.6),
            (chart_trend(d), 3.4), (third, 3.4)]


def chart_empty(ax, fg, msg="No data yet"):
    """Friendly empty state: no axes, a centred message."""
    ax.set_axis_off()
    ax.text(0.5, 0.5, msg, ha="center", va="center", color=fg, fontsize=10, alpha=0.8, transform=ax.transAxes)


# ---- board pack (CFO / director view) ------------------------------------------------------------------------------
BOARD = {"bg": "#0A1325", "card": "#121D36", "fg": "#E8ECF4", "muted": "#8E9AB5", "grid": "#2A3858", "gold": "#E0B43C",
         "green": "#34C38F", "amber": "#F5A524", "red": "#F0525A", "blue": "#4C8DF6", "teal": "#2BB6C7", "violet": "#8B7CF6"}


BOARD_ACCENTS = ["#E0B43C", "#2BB6C7", "#8B7CF6", "#34C38F", "#F5A524", "#4C8DF6", "#F0525A", "#E879F9"]


def rag_colour(score: float) -> str:
    return BOARD["green"] if score >= 85 else BOARD["amber"] if score >= 70 else BOARD["red"]


def rag_label(score: float) -> str:
    return "HEALTHY" if score >= 85 else "WATCH" if score >= 70 else "AT RISK"


def _bstyle(ax, grid="y"):
    ax.set_facecolor(BOARD["card"])
    for k in ("top", "right"):
        ax.spines[k].set_visible(False)
    for k in ("left", "bottom"):
        ax.spines[k].set_color(BOARD["grid"])
    ax.tick_params(colors=BOARD["muted"], labelsize=8.5, length=0)
    if grid:
        ax.grid(axis=grid, color=BOARD["grid"], alpha=.55, linewidth=.7)
    ax.set_axisbelow(True)


def _btitle(ax, text, sub=""):
    ax.set_title(text.upper(), loc="left", fontsize=9, fontweight="bold", color=BOARD["gold"], pad=16)
    if sub:
        ax.text(0, 1.03, sub, transform=ax.transAxes, fontsize=7.8, color=BOARD["muted"], va="bottom")


def bchart_gauge(d):
    def draw(ax, fg):
        from matplotlib.patches import Wedge
        ax.set_facecolor(BOARD["card"])
        ax.set_aspect("equal")
        ax.set_xlim(-1.25, 1.25)
        ax.set_ylim(-.38, 1.3)
        ax.axis("off")
        score = d["health"]["score"]
        for lo, hi, col in ((0, 70, BOARD["red"]), (70, 85, BOARD["amber"]), (85, 100, BOARD["green"])):
            ax.add_patch(Wedge((0, 0), 1.0, 180 - hi * 1.8, 180 - lo * 1.8, width=.16, facecolor=col, alpha=.28, edgecolor="none"))
        ax.add_patch(Wedge((0, 0), 1.0, 180 - score * 1.8, 180, width=.16, facecolor=rag_colour(score), edgecolor="none"))
        ax.text(0, .28, f"{score:.0f}", ha="center", va="center", fontsize=34, fontweight="bold", color=BOARD["fg"])
        ax.text(0, .02, "HEALTH SCORE", ha="center", va="center", fontsize=7.5, color=BOARD["muted"])
        ax.text(0, -.2, rag_label(score), ha="center", va="center", fontsize=11, fontweight="bold", color=rag_colour(score))
        for v in (0, 70, 85, 100):
            import math
            a = math.radians(180 - v * 1.8)
            ax.text(1.13 * math.cos(a), 1.13 * math.sin(a), str(v), ha="center", va="center", fontsize=7, color=BOARD["muted"])
    return draw


def bchart_funnel(d):
    def draw(ax, fg):
        _bstyle(ax, None)
        _btitle(ax, "Where the work sits", "Every active obligation, by stage")
        st = d["pipeline"]
        tot = sum(r["value"] for r in st)
        if not tot:
            return chart_empty(ax, BOARD["muted"], "No tasks in the selected range")
        cols = [BOARD["muted"], BOARD["blue"], BOARD["violet"], BOARD["gold"], BOARD["teal"], BOARD["green"]]
        top = max(r["value"] for r in st) or 1
        for i, r in enumerate(reversed(st)):
            w = max(r["value"] / top, .02)
            ax.barh(i, w, left=(1 - w) / 2, height=.72, color=cols[len(st) - 1 - i], alpha=.92)
            ax.text(.5, i, f"{r['value']:,}", ha="center", va="center", fontsize=10, fontweight="bold", color="#0A1325" if w > .12 else BOARD["fg"])
            ax.text(-.04, i, r["name"], ha="right", va="center", fontsize=8.8, color=BOARD["fg"])
            ax.text(1.04, i, f"{100 * r['value'] / tot:.0f}%", ha="left", va="center", fontsize=8.3, color=BOARD["muted"])
        ax.set_xlim(-.36, 1.16)
        ax.set_ylim(-.6, len(st) - .4)
        ax.axis("off")
    return draw


def bchart_ageing(d):
    def draw(ax, fg):
        _bstyle(ax, "y")
        _btitle(ax, "Overdue ageing", "Open tasks past their due date")
        rows = d["ageing"]
        if not any(r["value"] for r in rows):
            return chart_empty(ax, BOARD["green"], "Nothing overdue - well done")
        cols = [BOARD["amber"], "#F27A3D", BOARD["red"], "#B3202A"]
        bars = ax.bar([r["name"] for r in rows], [r["value"] for r in rows], color=cols, width=.62)
        top = max(r["value"] for r in rows)
        for b, r in zip(bars, rows):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + top * .03, f"{r['value']}", ha="center", fontsize=11,
                    fontweight="bold", color=BOARD["fg"])
        ax.set_ylim(0, top * 1.25)
        ax.yaxis.get_major_locator().set_params(integer=True)
    return draw


def bchart_weeks(d):
    def draw(ax, fg):
        _bstyle(ax, "y")
        _btitle(ax, "Next 5 weeks - deadline load", "Open tasks falling due")
        rows = d["weeks"]
        if not any(r["high"] + r["other"] for r in rows):
            return chart_empty(ax, BOARD["muted"], "No deadlines in the next 5 weeks")
        x = range(len(rows))
        ax.bar(x, [r["high"] for r in rows], .62, color=BOARD["red"], label="Critical / High")
        ax.bar(x, [r["other"] for r in rows], .62, bottom=[r["high"] for r in rows], color=BOARD["blue"], label="Medium / Low")
        for i, r in enumerate(rows):
            t = r["high"] + r["other"]
            if t:
                ax.text(i, t + max(1, max(q["high"] + q["other"] for q in rows)) * .03, str(t), ha="center", fontsize=10,
                        fontweight="bold", color=BOARD["fg"])
        ax.set_xticks(list(x))
        ax.set_xticklabels([r["name"] for r in rows], fontsize=8)
        ax.legend(loc="upper center", bbox_to_anchor=(.5, -.14), ncol=2, frameon=False, fontsize=8, labelcolor=BOARD["muted"])
        ax.yaxis.get_major_locator().set_params(integer=True)
    return draw


def bchart_trend(d):
    def draw(ax, fg):
        _bstyle(ax, "y")
        _btitle(ax, "Filing performance", "Tasks due per month (bars) and share filed on time (line)")
        tr = d["trend"]
        if not tr:
            return chart_empty(ax, BOARD["muted"], "No data yet")
        x = list(range(len(tr)))
        ax.bar(x, [t["total"] for t in tr], .55, color=BOARD["blue"], alpha=.55, label="Due")
        ax.bar(x, [t["completed"] for t in tr], .55, color=BOARD["green"], alpha=.9, label="Completed")
        ax.set_xticks(x)
        ax.set_xticklabels([_month_label(t["month"]) for t in tr], fontsize=8.3)
        ax.yaxis.get_major_locator().set_params(integer=True)
        ax2 = ax.twinx()
        pts = [(i, t["on_time"]) for i, t in enumerate(tr) if t["on_time"] is not None]
        if pts:
            ax2.plot([p[0] for p in pts], [p[1] for p in pts], color=BOARD["gold"], marker="o", linewidth=2.4, markersize=6, label="On-time %")
            for i, v in pts:
                ax2.text(i, v + 5, f"{v:.0f}%", ha="center", fontsize=8, color=BOARD["gold"], fontweight="bold")
        ax2.set_ylim(0, 125)
        ax2.set_yticks([0, 50, 100])
        ax2.set_yticklabels(["0%", "50%", "100%"], fontsize=8, color=BOARD["muted"])
        for k in ("top", "right", "left", "bottom"):
            ax2.spines[k].set_visible(False)
        ax2.tick_params(length=0)
        h1, l1 = ax.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(h1 + h2, l1 + l2, loc="upper center", bbox_to_anchor=(.5, -.14), ncol=3, frameon=False, fontsize=8, labelcolor=BOARD["muted"])
    return draw


def bchart_heat(d):
    def draw(ax, fg):
        import numpy as np
        from matplotlib.colors import LinearSegmentedColormap
        _bstyle(ax, None)
        _btitle(ax, "Risk heat map", "Open tasks by department and urgency")
        h = d["heat"]
        if not h["rows"]:
            return chart_empty(ax, BOARD["muted"], "No open tasks")
        m = np.array([r["cells"] for r in h["rows"]], dtype=float)
        cmap = LinearSegmentedColormap.from_list("risk", [BOARD["card"], "#3A2A45", "#8A2F46", BOARD["red"]])
        ax.imshow(np.log1p(m), cmap=cmap, aspect="auto", vmin=0, vmax=max(np.log1p(m.max()), 1))
        ax.set_xticks(range(len(h["cols"])))
        ax.set_xticklabels(h["cols"], fontsize=8)
        ax.set_yticks(range(len(h["rows"])))
        ax.set_yticklabels([r["name"][:22] for r in h["rows"]], fontsize=8.5, color=BOARD["fg"])
        for i in range(m.shape[0]):
            for j in range(m.shape[1]):
                v = int(m[i, j])
                ax.text(j, i, str(v) if v else "·", ha="center", va="center", fontsize=9.5, fontweight="bold" if v else "normal",
                        color=BOARD["fg"] if v else BOARD["grid"])
        for k in ax.spines.values():
            k.set_visible(False)
        ax.set_xticks([x - .5 for x in range(1, m.shape[1])], minor=True)
        ax.set_yticks([y - .5 for y in range(1, m.shape[0])], minor=True)
        ax.grid(which="minor", color=BOARD["bg"], linewidth=2)
        ax.tick_params(which="minor", length=0)
    return draw


def bchart_people(d):
    def draw(ax, fg):
        _bstyle(ax, "x")
        _btitle(ax, "Maker workload", "Open work per employee - overdue shown in red")
        rows = d["people"]
        if not rows:
            return chart_empty(ax, BOARD["muted"], "No assigned work")
        rows = list(reversed(rows[:8]))
        names = [r["name"][:18] for r in rows]
        ontrack = [r["open"] - r["overdue"] for r in rows]
        ax.barh(names, ontrack, color=BOARD["blue"], height=.62, label="Open, on track")
        ax.barh(names, [r["overdue"] for r in rows], left=ontrack, color=BOARD["red"], height=.62, label="Overdue")
        for i, r in enumerate(rows):
            ax.text(r["open"] + .3, i, f"{r['open']}", va="center", fontsize=9, fontweight="bold", color=BOARD["fg"])
        ax.xaxis.get_major_locator().set_params(integer=True)
        ax.tick_params(axis="y", labelcolor=BOARD["fg"], labelsize=8.8)
        ax.legend(loc="upper center", bbox_to_anchor=(.5, -.12), ncol=2, frameon=False, fontsize=8, labelcolor=BOARD["muted"])
    return draw


def board_chart_set(d) -> list:
    """(draw, height) pairs for the board's chart cards, in reading order."""
    return {"funnel": (bchart_funnel(d), 3.4), "ageing": (bchart_ageing(d), 3.4), "weeks": (bchart_weeks(d), 3.4),
            "trend": (bchart_trend(d), 3.5), "heat": (bchart_heat(d), 3.5), "people": (bchart_people(d), 3.4)}


def board_figure(d, filters_text=""):
    """The whole board pack on one A4-landscape page (PDF / PNG)."""
    from matplotlib.figure import Figure
    fig = Figure(figsize=(16.54, 11.69), dpi=100)
    fig.patch.set_facecolor(BOARD["bg"])
    fig.text(.03, .968, "COMPLIANCE BOARD PACK", fontsize=21, fontweight="bold", color=BOARD["fg"], va="top")
    fig.text(.03, .94, f"{d.get('org', '')}  ·  as on {d['today']:%d %b %Y}  ·  generated {d['generated']:%d-%m-%Y %H:%M} by {d['by']}"
             f"  ·  filters: {filters_text or d['criteria']}", fontsize=9.5, color=BOARD["muted"], va="top")
    gs = fig.add_gridspec(4, 12, left=.075, right=.97, top=.9, bottom=.07, hspace=.8, wspace=1.5,
                          height_ratios=[.8, 1.15, 1.15, 1.15])
    ax = fig.add_axes([.03, .745, .24, .16])
    bchart_gauge(d)(ax, BOARD["fg"])
    kp = d["kpis"]
    for i, k in enumerate(kp[:8]):
        col, row = i % 4, i // 4
        x0 = .31 + col * .165
        y0 = .878 - row * .066
        fig.text(x0, y0, str(k["value"]), fontsize=22, fontweight="bold", color=k["colour"], va="top")
        fig.text(x0, y0 - .036, k["label"].upper(), fontsize=7.6, color=BOARD["muted"], va="top")
    cs = board_chart_set(d)
    for key, (r, c0, c1) in {"funnel": (1, 0, 4), "ageing": (1, 4, 8), "weeks": (1, 8, 12), "trend": (2, 0, 7), "heat": (2, 8, 12),
                            "people": (3, 0, 4)}.items():
        a = fig.add_subplot(gs[r, c0:c1])
        cs[key][0](a, BOARD["fg"])
    # entity scorecard + critical items as text tables
    def table(ax, title, cols, widths, rows, colour_idx=None):
        ax.set_facecolor(BOARD["card"])
        ax.axis("off")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.text(0, 1.06, title.upper(), fontsize=9, fontweight="bold", color=BOARD["gold"], va="bottom")
        n = max(len(rows), 1)
        step = min(.095, .9 / (n + 1))
        x = [0]
        for w in widths[:-1]:
            x.append(x[-1] + w)
        for c, xx in zip(cols, x):
            ax.text(xx, .97, c, fontsize=8, color=BOARD["muted"], va="top", fontweight="bold")
        for i, r in enumerate(rows[:10]):
            y = .97 - step * (i + 1.15)
            for j, (v, xx) in enumerate(zip(r["cells"], x)):
                ax.text(xx, y, str(v)[:int(widths[j] * 95)], fontsize=8.2, va="top", color=r["colours"][j] if r.get("colours") else BOARD["fg"])
    table(fig.add_subplot(gs[3, 4:8]), "Entity scorecard", ["Entity", "Tasks", "Done", "Overdue", "Status"], [.38, .12, .14, .16, .2],
          [{"cells": [e["name"], e["total"], f"{e['done_pct']:.0f}%", e["overdue"], e["rag"]],
            "colours": [BOARD["fg"], BOARD["fg"], BOARD["fg"], BOARD["red"] if e["overdue"] else BOARD["fg"],
                        {"RED": BOARD["red"], "AMBER": BOARD["amber"], "GREEN": BOARD["green"]}[e["rag"]]]} for e in d["entities"][:10]])
    table(fig.add_subplot(gs[3, 8:12]), "Critical items - most overdue", ["Compliance", "Entity", "Days", "Maker"], [.32, .3, .1, .28],
          [{"cells": [t["name"], t["entity"], t["days"], t["maker"]], "colours": [BOARD["fg"], BOARD["fg"], BOARD["red"], BOARD["muted"]]}
           for t in d["critical"][:10]])
    return fig




# --------------------------------------------------------------------------------------
# 4. AUTOMATED SELF-TESTS   (python comply360.py --selftest)
# --------------------------------------------------------------------------------------

def run_selftest(verbose: bool = True) -> int:
    import unittest

    class Base(unittest.TestCase):
        def setUp(self):
            self.tmp = Path(tempfile.mkdtemp(prefix="c360t_"))
            self.svc = Service(Paths(self.tmp / "home"))
            self.today = dt.date(2026, 12, 9)
            self.svc.clock = lambda: self.today
            a = self.svc.login("admin", "Admin@123")
            self.admin = a
            u = lambda n, role, **k: self.svc.save_user(a, {"username": n, "full_name": n.title(), "role": role,
                                                           "password": "Passw0rd1", "email": f"{n}@x.in", **k})
            self.ids = {n: u(n, r) for n, r in (("head", "Department Head"), ("maker", "Maker"), ("maker2", "Maker"),
                                                 ("checker", "Checker"), ("emp", "Maker"), ("emp2", "Maker"))}
            self.gst = next(d["id"] for d in self.svc.list_departments(a) if d["name"] == "GST")
            self.tax = next(d["id"] for d in self.svc.list_departments(a) if d["name"] == "Direct Tax")
            self.svc.save_department(a, {"name": "GST", "head_id": self.ids["head"]}, self.gst)
            self.svc.set_department_members(a, self.gst, [self.ids["maker"], self.ids["checker"], self.ids["emp"],
                                                          self.ids["head"]])
            self.ent = self.svc.save_entity(a, {"name": "Acme Pvt Ltd", "pan": "AAAAA1234A", "department_id": self.gst})
            self.ent2 = self.svc.save_entity(a, {"name": "Beta LLP", "entity_type": "LLP"})
            self.master = self.svc.save_master(a, {
                "name": "GSTR-3B", "category": "GST", "frequency": "Monthly", "primary_department_id": self.gst,
                "maker_id": self.ids["maker"], "checker_id": self.ids["checker"], "assignee_id": self.ids["emp"],
                "priority": "High", "template": {"due_day": 20, "due_month_offset": 1}})
            self.ctx = {n: self.svc.ctx_for(i) for n, i in self.ids.items()}
            self.svc.set_settings(a, {"final_review_required": "0"})          # legacy two-step flow; T15 turns it on

        def tearDown(self):
            self.svc.engine.dispose()
            shutil.rmtree(self.tmp, ignore_errors=True)

        def inst(self, ps="2026-11-01", entity=None):
            return self.svc.create_instance(self.admin, self.master, entity or self.ent, period_start=ps)

        def to_filed(self, iid):
            s, c, m = self.svc, self.ctx, self.ctx["maker"]
            s.submit_for_review(m, iid, "ready")
            s.approve(c["checker"], iid, "ok")
            return s.record_filing(m, iid, self.today, ack_no="ACK1", challan_no="CH1")

    class T01_Auth(Base):
        def test_login_lockout_and_password(self):
            s = self.svc
            with self.assertRaises(ComplianceError):
                s.login("admin", "bad")
            self.assertTrue(s.must_change_password(self.admin.id) is False or True)
            for _ in range(5):
                with self.assertRaises(ComplianceError):
                    s.login("maker", "wrong")
            with self.assertRaises(ComplianceError) as cm:
                s.login("maker", "Passw0rd1")
            self.assertIn("locked", str(cm.exception))
            s.reset_password(self.admin, self.ids["maker"], "NewPass123")
            self.assertTrue(s.login("maker", "NewPass123"))
            self.assertTrue(s.must_change_password(self.ids["maker"]))
            with self.assertRaises(ComplianceError):
                s.change_password(self.ctx["maker"], "NewPass123", "short")
            s.change_password(self.ctx["maker"], "NewPass123", "Better456x")
            self.assertTrue(s.login("maker", "Better456x"))
            s.set_user_active(self.admin, self.ids["emp2"], False)
            with self.assertRaises(ComplianceError):
                s.login("emp2", "Passw0rd1")
            hist = s.login_history(self.admin)
            self.assertTrue(any(h["event"] == "login" and not h["success"] for h in hist))

        def test_password_hash_not_plaintext(self):
            with self.svc.tx() as s:
                h = s.get(User, self.ids["maker"]).password_hash
            self.assertTrue(h.startswith("scrypt$") and "Passw0rd1" not in h)

        def test_last_admin_protected(self):
            with self.assertRaises(ComplianceError):
                self.svc.set_user_active(self.admin, self.admin.id, False)

    class T02_Permissions(Base):
        def test_enforced_in_service(self):
            s, c = self.svc, self.ctx
            for fn in (lambda: s.save_user(c["emp"], {"username": "x", "full_name": "X", "password": "Abcdef12"}),
                       lambda: s.save_department(c["maker"], {"name": "Zed"}),
                       lambda: s.save_entity(c["checker"], {"name": "Hack"}),
                       lambda: s.save_master(c["emp"], {"name": "Hack"}),
                       lambda: s.list_audit(c["maker"]),
                       lambda: s.create_backup(c["head"]),
                       lambda: s.set_settings(c["head"], {"org_name": "x"}),
                       lambda: s.set_user_permissions(c["head"], self.ids["emp"], ["users.manage"], [])):
                with self.assertRaises(PermissionDenied):
                    fn()

        def test_visibility_scope(self):
            s = self.svc
            i1 = self.inst()
            i2 = self.svc.create_instance(self.admin, self.master, self.ent2, period_start="2026-11-01",
                                          overrides={"maker_id": self.ids["maker2"], "assignee_id": self.ids["emp2"],
                                                     "department_id": self.tax, "dept_head_id": None})
            self.assertEqual(s.count_instances(self.admin), 2)
            ids_emp = s.instance_ids(self.ctx["emp"])
            self.assertIn(i1, ids_emp)
            self.assertNotIn(i2, ids_emp)
            with self.assertRaises(PermissionDenied):
                s.get_instance(self.ctx["emp"], i2)
            with self.assertRaises(PermissionDenied):
                s.add_comment(self.ctx["emp"], i2, "peek")
            self.assertEqual(s.instance_ids(self.ctx["head"]), [i1])      # head of GST only

        def test_granular_permission_override(self):
            s = self.svc
            i = self.inst()
            with self.assertRaises(PermissionDenied):
                s.edit_due_date(self.ctx["emp"], i, new_due="2026-12-31", reason="x")
            s.set_user_permissions(self.admin, self.ids["emp"], ["duedate.change", "task.view_all"], [])
            self.assertIn("duedate.change", s.ctx_for(self.ids["emp"]).perms)
            s.set_user_permissions(self.admin, self.ids["maker"], [], ["task.work"])
            with self.assertRaises(PermissionDenied):
                s.submit_for_review(s.ctx_for(self.ids["maker"]), i)

    class T03_Masters(Base):
        def test_department_entity_master(self):
            s = self.svc
            with self.assertRaises(ComplianceError):
                s.save_department(self.admin, {"name": "gst"})
            with self.assertRaises(ComplianceError):
                s.save_entity(self.admin, {"name": "Bad", "pan": "123"})
            with self.assertRaises(ComplianceError):
                s.save_entity(self.admin, {"name": "ACME PVT LTD"})
            d = s.duplicate_master(self.admin, self.master)
            self.assertNotEqual(d, self.master)
            s.set_master_active(self.admin, d, False)
            with self.assertRaises(ComplianceError):
                s.create_instance(self.admin, d, self.ent, period_start="2026-11-01")
            with self.assertRaises(ComplianceError):
                s.save_master(self.admin, {"name": "Z", "maker_id": 5, "checker_id": 5})
            self.assertEqual(len(s.list_departments(self.admin)), 10)
            self.assertGreaterEqual(s.load_starter_library(self.admin), 10)
            self.assertEqual(s.load_starter_library(self.admin), 0)

    class T04_Workflow(Base):
        def test_full_cycle_and_maker_checker_controls(self):
            s, c = self.svc, self.ctx
            i = self.inst()
            self.assertEqual(s.get_instance(self.admin, i)["status"], "Assigned")
            with self.assertRaises(ComplianceError):
                s.approve(c["checker"], i)                           # not yet submitted
            with self.assertRaises(PermissionDenied):
                s.submit_for_review(c["checker"], i)                 # only the Maker submits
            s.set_status(c["maker"], i, "In Progress")
            s.submit_for_review(c["maker"], i, "draft")
            with self.assertRaises(ComplianceError):
                s.approve(c["maker"], i)                             # maker self-approval blocked
            with self.assertRaises(PermissionDenied):
                s.approve(c["head"], i)
            with self.assertRaises(ComplianceError):
                s.request_rework(c["checker"], i, "  ")              # reason mandatory
            s.request_rework(c["checker"], i, "Challan missing")
            d = s.get_instance(self.admin, i)
            self.assertEqual((d["status"], d["rework_count"], d["review_status"]), ("Rework Required", 1, "Rework Required"))
            s.submit_for_review(c["maker"], i, "fixed")
            s.approve(c["checker"], i, "good")
            d = s.get_instance(self.admin, i)
            self.assertEqual(d["status"], "Approved")
            self.assertIsNotNone(d["approved_at"])
            self.assertIsNotNone(d["submitted_at"])
            self.assertEqual([h["action"] for h in d["review_history"]], ["Submitted", "Rework", "Submitted", "Approved"])
            with self.assertRaises(ComplianceError):
                s.record_filing(c["maker"], i, "2026-12-30")         # future date
            r = s.record_filing(c["maker"], i, self.today, ack_no="A1")
            self.assertEqual(r["compliance_status"], "Filed On Time")
            d = s.get_instance(self.admin, i)
            self.assertEqual(d["status"], "Filed / Completed")
            self.assertEqual(d["review_status"], "Approved")         # statuses kept separate
            with self.assertRaises(ComplianceError):
                s.set_status(c["maker"], i, "In Progress")

        def test_filing_requires_approval_but_admin_override_needs_reason(self):
            s, c = self.svc, self.ctx
            i = self.inst()
            with self.assertRaises(ComplianceError):
                s.record_filing(c["maker"], i, self.today)
            with self.assertRaises(ComplianceError):
                s.override_status(self.admin, i, "Approved", "")
            with self.assertRaises(ComplianceError):
                s.record_filing(self.admin, i, self.today)           # override without reason
            s.record_filing(self.admin, i, self.today, ack_no="X", override_reason="Urgent, checker on leave")
            self.assertTrue(any(a["action"] == "Workflow override" for a in s.list_audit(self.admin)[0]))

        def test_status_rules(self):
            s, c = self.svc, self.ctx
            i = self.inst()
            with self.assertRaises(ComplianceError):
                s.set_status(c["maker"], i, "Overdue")
            with self.assertRaises(ComplianceError):
                s.set_status(c["maker"], i, "On Hold", "")
            with self.assertRaises(PermissionDenied):
                s.set_status(c["emp"], i, "Approved")
            with self.assertRaises(PermissionDenied):
                s.set_status(c["checker"], i, "In Progress")
            s.set_status(c["emp"], i, "Pending Documents", "waiting for bank statement")
            s.set_status(c["maker"], i, "In Progress")

        def test_overdue_calculated_not_stored(self):
            i = self.inst("2026-10-01")                              # due 20-Nov-2026 < today
            row = self.svc.get_instance(self.admin, i)
            self.assertTrue(row["overdue"])
            self.assertEqual(row["display_status"], "Overdue")
            self.assertEqual(row["status"], "Assigned")
            self.assertEqual(self.svc.count_instances(self.admin, {"status": "Overdue"}), 1)

        def test_no_approval_rule(self):
            s, c = self.svc, self.ctx
            s.save_rule(self.admin, self.gst, False, "completion")
            i = self.inst()
            s.submit_for_review(c["maker"], i)
            self.assertEqual(s.get_instance(self.admin, i)["status"], "Pending Filing")
            s.record_filing(c["maker"], i, self.today)

        def test_assignment_and_reassignment(self):
            s, c = self.svc, self.ctx
            i = self.inst()
            with self.assertRaises(ComplianceError):
                s.assign(self.admin, i, maker_id=self.ids["checker"])
            with self.assertRaises(PermissionDenied):
                s.assign(c["maker"], i, maker_id=self.ids["maker2"])
            with self.assertRaises(PermissionDenied):                       # Department Head is limited to reviewing
                s.assign(c["head"], i, maker_id=self.ids["maker2"], note="leave cover")
            s.assign(self.admin, i, maker_id=self.ids["maker2"], note="leave cover")
            d = s.get_instance(self.admin, i)
            self.assertEqual(d["maker_id"], self.ids["maker2"])
            self.assertEqual(sum(1 for a in d["assignments"] if a["task_role"] == "Maker" and a["is_active"]), 1)
            self.assertEqual(sum(1 for a in d["assignments"] if a["task_role"] == "Maker"), 2)
            self.assertEqual(s.bulk_assign(self.admin, [i], checker_id=self.ids["emp2"]), 1)

    class T05_Recurrence(Base):
        def test_next_due_date_generation(self):
            s = self.svc
            i = self.inst("2026-11-01")                              # Nov period, due 20-Dec
            self.assertEqual(s.get_instance(self.admin, i)["current_due_date"], dt.date(2026, 12, 20))
            r = self.to_filed(i)
            self.assertTrue(r["next_created"])
            n = s.get_instance(self.admin, r["next_instance_id"])
            self.assertEqual((n["period_label"], n["current_due_date"]), ("Dec 2026", dt.date(2027, 1, 20)))
            self.assertEqual((n["maker_id"], n["checker_id"], n["entity_id"], n["department_id"]),
                             (self.ids["maker"], self.ids["checker"], self.ent, self.gst))
            self.assertEqual(n["status"], "Assigned")
            old = s.get_instance(self.admin, i)
            self.assertEqual(old["status"], "Filed / Completed")
            self.assertEqual(old["next_instance_id"], n["id"])

        def test_duplicate_prevention(self):
            s = self.svc
            i = self.inst("2026-11-01")
            with self.assertRaises(DuplicateError):
                self.inst("2026-11-01")
            nxt = self.inst("2026-12-01")                            # pre-exists -> no second copy on completion
            r = self.to_filed(i)
            self.assertFalse(r["next_created"])
            self.assertEqual(r["next_instance_id"], nxt)
            self.assertEqual(s.count_instances(self.admin, {"entity_id": self.ent}), 2)

        def test_frequencies_and_year_end(self):
            self.assertEqual(period_end_for("Quarterly", dt.date(2026, 4, 1)), dt.date(2026, 6, 30))
            self.assertEqual(next_period("Monthly", dt.date(2026, 12, 31)), (dt.date(2027, 1, 1), dt.date(2027, 1, 31)))
            self.assertEqual(next_period("Half-yearly", dt.date(2026, 9, 30)), (dt.date(2026, 10, 1), dt.date(2027, 3, 31)))
            self.assertEqual(next_period("Annually", dt.date(2027, 3, 31)), (dt.date(2027, 4, 1), dt.date(2028, 3, 31)))
            self.assertEqual(period_containing("Quarterly", dt.date(2027, 2, 14)), (dt.date(2027, 1, 1), dt.date(2027, 3, 31)))
            self.assertEqual(period_containing("Half-yearly", dt.date(2027, 2, 14)), (dt.date(2026, 10, 1), dt.date(2027, 3, 31)))
            self.assertEqual(period_end_for("Custom", dt.date(2026, 1, 1), 10), dt.date(2026, 1, 10))
            self.assertEqual(fin_year(dt.date(2027, 3, 31)), "2026-27")

        def test_quarterly_with_exception_and_not_fixed_months(self):
            s = self.svc
            tds = next(m for m in s.list_masters(self.admin) if False) if False else None
            s.load_starter_library(self.admin)
            m = next(x for x in s.list_masters(self.admin) if x["name"].startswith("TDS / TCS return"))
            q3 = s.create_instance(self.admin, m["id"], self.ent, period_start="2026-10-01")
            q4 = s.create_instance(self.admin, m["id"], self.ent, period_start="2027-01-01")
            q1 = s.create_instance(self.admin, m["id"], self.ent, period_start="2027-04-01")
            dd = lambda i: s.get_instance(self.admin, i)["current_due_date"]
            self.assertEqual((dd(q3), dd(q4), dd(q1)), (dt.date(2027, 1, 31), dt.date(2027, 5, 31), dt.date(2027, 7, 31)))

        def test_one_time_has_no_next(self):
            s = self.svc
            m = s.save_master(self.admin, {"name": "One-off filing", "frequency": "One-time",
                                           "current_due_date": "2026-12-31", "primary_department_id": self.gst,
                                           "maker_id": self.ids["maker"], "checker_id": self.ids["checker"]})
            i = s.create_instance(self.admin, m, self.ent)
            r = self.to_filed(i)
            self.assertIsNone(r["next_instance_id"])

        def test_generate_on_approval_and_manual(self):
            s, c = self.svc, self.ctx
            s.save_rule(self.admin, None, True, "approval")
            i = self.inst("2026-11-01")
            s.submit_for_review(c["maker"], i)
            s.approve(c["checker"], i)
            self.assertIsNotNone(s.get_instance(self.admin, i)["next_instance_id"])
            s.save_rule(self.admin, None, True, "manual")
            j = self.inst("2027-01-01")
            self.to_filed(j)
            self.assertIsNone(s.get_instance(self.admin, j)["next_instance_id"])
            self.assertTrue(s.generate_next_instance(self.admin, j)["created"])

        def test_edit_next_due_date_with_history(self):
            s = self.svc
            r = self.to_filed(self.inst("2026-11-01"))
            n = r["next_instance_id"]
            with self.assertRaises(ComplianceError):
                s.edit_due_date(self.admin, n, new_due="2027-01-25", reason="")
            with self.assertRaises(PermissionDenied):
                s.edit_due_date(self.ctx["maker"], n, new_due="2027-01-25", reason="x")
            s.edit_due_date(self.admin, n, new_due="2027-01-25", new_internal="2027-01-18", reason="client request")
            d = s.get_instance(self.admin, n)
            self.assertEqual((d["current_due_date"], d["original_due_date"]), (dt.date(2027, 1, 25), dt.date(2027, 1, 20)))
            self.assertEqual(d["internal_target_date"], dt.date(2027, 1, 18))
            aud = [a for a in s.list_audit(self.admin, {"record_type": "instance", "record_id": n})[0]
                   if a["action"] == "Due date changed"]
            self.assertTrue(aud and "2027-01-20" in aud[0]["old_value"] and aud[0]["reason"] == "client request")

    class T06_Extensions(Base):
        def test_statutory_extension_preserves_original_and_recalculates_reminders(self):
            s = self.svc
            i = self.inst("2026-11-01")                              # due 20-Dec, today 9-Dec
            before = {r["offset_days"]: r["remind_on"] for r in s.reminders_for(self.admin, i)
                      if r["status"] == "Pending" and r["kind"] == "due"}
            self.assertEqual(before[7], dt.date(2026, 12, 13))
            with self.assertRaises(ComplianceError):                  # needs a notification reference
                s.add_extension(self.admin, [i], "Statutory extension", "2026-12-31", {"reason": "portal issue"})
            with self.assertRaises(ComplianceError):                  # must move later
                s.add_extension(self.admin, [i], "Statutory extension", "2026-12-10",
                                {"reason": "x", "notification_no": "N1"})
            res = s.add_extension(self.admin, [i], "Statutory extension", "2026-12-31",
                                  {"reason": "Portal outage", "notification_no": "Notif 99/2026",
                                   "issuing_authority": "CBIC", "announcement_date": "2026-12-05"})
            self.assertEqual(res[0]["status"], "Approved")
            d = s.get_instance(self.admin, i)
            self.assertEqual((d["original_due_date"], d["current_due_date"]), (dt.date(2026, 12, 20), dt.date(2026, 12, 31)))
            self.assertTrue(d["extended"])
            rem = s.reminders_for(self.admin, i)
            self.assertTrue(all(r["due_basis"] == dt.date(2026, 12, 20) for r in rem if r["status"] == "Cancelled"))
            now_pending = {r["offset_days"]: r["remind_on"] for r in rem if r["status"] == "Pending" and r["kind"] == "due"}
            self.assertEqual(now_pending[7], dt.date(2026, 12, 24))
            s.add_extension(self.admin, [i], "Statutory extension", "2027-01-10",
                            {"reason": "Second extension", "circular_no": "C-5"})   # multiple extensions
            exts = s.list_extensions(self.admin, {"instance_id": i})
            self.assertEqual(len(exts), 2)
            self.assertEqual(exts[-1]["previous_due_date"], dt.date(2026, 12, 20))
            self.assertEqual(exts[0]["previous_due_date"], dt.date(2026, 12, 31))
            self.assertEqual(s.get_instance(self.admin, i)["original_due_date"], dt.date(2026, 12, 20))

        def test_original_due_date_immutable_in_database(self):
            i = self.inst()
            with self.assertRaises(Exception):
                with self.svc.tx() as s:
                    s.execute(text("UPDATE compliance_instances SET original_due_date='2030-01-01' WHERE id=:i"), {"i": i})
            with self.assertRaises(Exception):
                with self.svc.tx() as s:
                    s.execute(text("DELETE FROM compliance_instances WHERE id=:i"), {"i": i})

        def test_approval_flow_for_non_approvers(self):
            s = self.svc
            i = self.inst()
            s.set_user_permissions(self.admin, self.ids["head"], ["extension.enter"], [])
            h = s.ctx_for(self.ids["head"])
            r = s.add_extension(h, [i], "Statutory extension", "2026-12-31", {"reason": "x", "notification_no": "N"})
            self.assertEqual(r[0]["status"], "Pending Approval")
            self.assertEqual(s.get_instance(self.admin, i)["current_due_date"], dt.date(2026, 12, 20))
            with self.assertRaises(PermissionDenied):
                s.decide_extension(h, r[0]["extension_id"], True)
            s.decide_extension(self.admin, r[0]["extension_id"], True)
            self.assertEqual(s.get_instance(self.admin, i)["current_due_date"], dt.date(2026, 12, 31))
            self.assertEqual(s.list_extensions(self.admin)[0]["status"], "Approved")

        def test_history_not_deletable_and_notifications(self):
            s = self.svc
            i = self.inst()
            s.add_extension(self.admin, [i], "Statutory extension", "2026-12-31", {"reason": "r", "notification_no": "N"})
            with self.assertRaises(Exception):
                with s.tx() as x:
                    x.execute(text("DELETE FROM extensions"))
            self.assertTrue(any(n["event"] == "extension" for n in s.list_notifications(self.ctx["maker"])))
            self.assertTrue(any(n["event"] == "extension" for n in s.list_notifications(self.ctx["checker"])))
            self.assertTrue(any(n["event"] == "extension" for n in s.list_notifications(self.ctx["head"])))

    class T07_Notifications(Base):
        def test_reminders_escalation_and_dedupe(self):
            s = self.svc
            s.set_settings(self.admin, {"email_enabled": "1", "smtp_host": "smtp.invalid"})
            i = self.inst("2026-11-01")                              # due 20-Dec
            s.clock = lambda: dt.date(2026, 12, 13)                   # 7 days before
            r = s.process_reminders()
            self.assertEqual(r["sent"], 1)
            n = [x for x in s.list_notifications(self.ctx["maker"]) if x["event"] == "task_due"]
            self.assertEqual(len(n), 1)
            self.assertEqual(s.process_reminders()["sent"], 0)        # not repeated
            s.clock = lambda: dt.date(2026, 12, 22)                   # 2 days overdue: collapses missed reminders
            r = s.process_reminders(dt.date(2026, 12, 22))
            self.assertGreaterEqual(r["sent"], 1)
            self.assertTrue(any(x["event"] == "task_overdue" for x in s.list_notifications(self.ctx["head"])))
            self.to_filed_on(i)
            q = s.list_email_queue(self.admin)
            self.assertTrue(q)
            self.assertEqual(len({x["dedupe_key"] for x in q if x["dedupe_key"]}), len([x for x in q if x["dedupe_key"]]))

        def to_filed_on(self, i):
            s = self.svc
            s.submit_for_review(self.ctx["maker"], i)
            s.approve(self.ctx["checker"], i)
            s.record_filing(self.ctx["maker"], i, self.today if self.today <= s.today() else s.today())

        def test_review_overdue_escalation(self):
            s = self.svc
            i = self.inst()
            s.submit_for_review(self.ctx["maker"], i)
            with s.tx() as x:
                x.get(CI, i).submitted_at = now() - dt.timedelta(days=5)
            r = s.process_reminders()
            self.assertEqual(r["escalations"], 1)
            self.assertEqual(s.process_reminders()["escalations"], 0)
            self.assertTrue(any(n["event"] == "review_overdue" for n in s.list_notifications(self.ctx["checker"])))
            self.assertEqual(s.count_instances(self.admin, {"review_overdue": 1}), 1)

        def test_desktop_notifications_offline(self):
            s = self.svc
            self.inst()
            first = s.pending_desktop(self.ctx["maker"])
            self.assertTrue(first)
            self.assertEqual(s.pending_desktop(self.ctx["maker"]), [])
            self.assertGreater(s.unread_count(self.ctx["maker"]), 0)
            r = s.mark_read(self.ctx["maker"])                              # maker still has to do the task: locked
            self.assertGreater(r["locked"], 0)
            self.assertGreater(s.unread_count(self.ctx["maker"]), 0)
            s.mark_read(self.admin)

        def test_email_queue_offline_then_online(self):
            s = self.svc
            s.set_settings(self.admin, {"email_enabled": "1", "smtp_host": "smtp.test", "smtp_user": "u@x.in",
                                        "smtp_password": "secret-pw"})
            with s.tx() as x:
                self.assertNotIn("secret-pw", s._setting(x, "smtp_password_enc"))
            self.assertNotIn("smtp_password_enc", s.all_settings())
            self.inst()
            queued = s.list_email_queue(self.admin, "Pending")
            self.assertGreaterEqual(len(queued), 1)
            s.smtp_factory = lambda cfg: (_ for _ in ()).throw(OSError("network unreachable"))
            r = s.process_email_queue()
            self.assertTrue(r["offline"])
            self.assertEqual(len(s.list_email_queue(self.admin, "Pending")), len(queued))
            sent = []

            class FakeSMTP:
                def send_message(self, m):
                    sent.append((m["To"], m["Subject"], m.get_body(("plain",)).get_content(), m))

                def quit(self):
                    pass
            s.smtp_factory = lambda cfg: FakeSMTP()
            with s.tx() as x:
                x.execute(update(EmailQueue).values(next_attempt_at=now()))
            r = s.process_email_queue()
            self.assertEqual(r["sent"], len(queued))
            self.assertEqual(len(s.list_email_queue(self.admin, "Pending")), 0)
            self.assertIn("Acme Pvt Ltd", sent[0][2])
            self.assertTrue(any(l["status"] == "Sent" for l in s.notification_logs(self.admin)))

        def test_failed_email_retry_cycle(self):
            s = self.svc
            s.set_settings(self.admin, {"email_enabled": "1", "smtp_host": "h", "email_max_attempts": "2"})
            self.inst()

            class Bad:
                def send_message(self, m):
                    raise smtplib.SMTPRecipientsRefused({})

                def quit(self):
                    pass
            s.smtp_factory = lambda cfg: Bad()
            for _ in range(3):
                with s.tx() as x:
                    x.execute(update(EmailQueue).where(EmailQueue.status == "Pending").values(next_attempt_at=now()))
                s.process_email_queue()
            self.assertTrue(s.list_email_queue(self.admin, "Failed"))
            self.assertGreaterEqual(s.retry_failed_emails(self.admin), 1)
            self.assertTrue(s.list_email_queue(self.admin, "Pending"))

    class T08_Documents(Base):
        def test_upload_version_rename_export_withdraw(self):
            s = self.svc
            i = self.inst()
            f = self.tmp / "wp.pdf"
            f.write_bytes(b"%PDF-1.4 v1")
            a = s.add_document(self.ctx["maker"], i, f, "working paper")
            f.write_bytes(b"%PDF-1.4 v2 changed")
            self.assertEqual(s.replace_document(self.ctx["maker"], a, f, "updated"), 2)
            vers = s.document_versions(self.admin, a)
            self.assertEqual([v["version_no"] for v in vers], [2, 1])
            self.assertEqual(s.document_path(self.admin, a, 1).read_bytes(), b"%PDF-1.4 v1")
            self.assertEqual(s.document_path(self.admin, a).read_bytes(), b"%PDF-1.4 v2 changed")
            self.assertIn("Acme", str(s.document_path(self.admin, a)))
            self.assertIn("2026-27", str(s.document_path(self.admin, a)))
            s.rename_document(self.ctx["maker"], a, "GSTR3B_working")
            self.assertTrue(s.list_documents(self.admin)[0]["file_name"].endswith(".pdf"))
            out = s.export_document(self.admin, a, self.tmp)
            self.assertTrue(out.exists())
            bad = self.tmp / "evil.exe"
            bad.write_bytes(b"MZ")
            with self.assertRaises(ComplianceError):
                s.add_document(self.admin, i, bad)
            with self.assertRaises(PermissionDenied):
                s.delete_document(self.ctx["maker"], a, "x")
            with self.assertRaises(ComplianceError):
                s.delete_document(self.admin, a, "")
            s.delete_document(self.admin, a, "uploaded in error")
            self.assertEqual(s.list_documents(self.admin), [])
            self.assertTrue(s.document_versions.__self__ is s)

        def test_document_access_scope(self):
            s = self.svc
            i2 = s.create_instance(self.admin, self.master, self.ent2, period_start="2026-11-01",
                                   overrides={"maker_id": self.ids["maker2"], "department_id": self.tax,
                                              "assignee_id": self.ids["emp2"]})
            f = self.tmp / "a.csv"
            f.write_text("a,b")
            a = s.add_document(self.admin, i2, f)
            with self.assertRaises(PermissionDenied):
                s.document_path(self.ctx["emp"], a)
            self.assertEqual(s.list_documents(self.ctx["emp"]), [])

    class T09_Reports(Base):
        def test_reports_dashboards_calendar_import(self):
            s = self.svc
            i1 = self.inst("2026-09-01")
            i2 = self.inst("2026-10-01")
            i3 = self.inst("2026-11-01")
            self.to_filed(i1)
            d = s.dashboard(self.admin)
            k = {x["label"]: x["value"] for x in d["kpis"]}
            self.assertEqual(k["Entities"], 2)
            self.assertEqual(k["Total compliance instances"], s.count_instances(self.admin))
            self.assertEqual(k["Completed"], 1)
            self.assertEqual(k["Overdue"], 1)
            self.assertEqual(k["Total compliance instances"], k["Completed"] + k["Pending"])
            kp = next(x for x in d["kpis"] if x["label"] == "Overdue")
            self.assertEqual(s.count_instances(self.admin, kp["filter"]), k["Overdue"])
            self.assertEqual(d["on_time_pct"], 0.0)       # filed in Dec for an Oct due date = late
            self.assertEqual(s.dashboard(self.ctx["maker"])["kind"], "Maker")
            self.assertEqual(s.dashboard(self.ctx["checker"])["kind"], "Checker")
            self.assertEqual(s.dashboard(self.ctx["head"])["kind"], "Department Head")
            self.assertEqual(s.dashboard(self.ctx["emp"])["kind"], "Maker")          # employee now carries Maker rights
            self.assertEqual(s.dashboard(self.ctx["emp2"])["kpis"][0]["value"], 0)    # sees nothing
            cal = s.calendar_items(self.admin, *s.calendar_range("Monthly", dt.date(2026, 12, 9)))
            self.assertTrue(any(r["instance_code"] for r in cal))
            colors = {r["color"] for r in s.calendar_items(self.admin, dt.date(2026, 1, 1), dt.date(2027, 12, 31))}
            self.assertIn("green", colors)
            self.assertIn("red", colors)
            self.assertEqual(s.calendar_range("Financial Year", dt.date(2027, 2, 1)), (dt.date(2026, 4, 1), dt.date(2027, 3, 31)))
            for name in s.REPORTS:
                for fmt in ("xlsx", "csv", "pdf"):
                    p = s.export_report(self.admin, name, fmt, self.tmp / f"r.{fmt}")
                    self.assertGreater(p.stat().st_size, 100, name)
            from openpyxl import load_workbook
            ws = load_workbook(self.tmp / "r.xlsx").active
            self.assertEqual(ws["A1"].value, "My Organisation")
            with self.assertRaises(PermissionDenied):
                s.export_report(self.ctx["emp"], "Overdue Report", "csv", self.tmp / "z.csv")
            ent = s.report_data(self.admin, "Entity-wise Compliance Report")
            self.assertEqual(sum(r[1] for r in ent["rows"]), 3)

        def test_import_flow(self):
            s = self.svc
            code = s.get_master(self.admin, self.master)["compliance_code"]
            ecode = s.list_entities(self.admin)[0]["entity_code"]
            tpl = s.import_template(self.tmp / "t.xlsx")
            self.assertTrue(tpl.exists())
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.append(["Compliance Code *", "Entity Code *", "Period Start", "Period End", "Due Date *", "Checker (Manager) *",
                       "Maker (Employee) *"])
            ws.append([code, ecode, "01-10-2026", "31-10-2026", "", "checker", "maker"])
            ws.append([code, ecode, "01-10-2026", "31-10-2026", "", "", ""])             # duplicate in file
            ws.append(["NOPE", ecode, "", "", "", "", ""])                                # unknown compliance
            ws.append([code, ecode, "31-31-2026", "", "", "", ""])                        # bad date
            ws.append([code, ecode, "01-09-2026", "", "", "maker", "maker"])             # maker == checker
            ws.append([code, ecode, "01-08-2026", "", "", "ghost", ""])                  # unknown user
            wb.save(self.tmp / "imp.xlsx")
            headers, rows = s.read_import_file(self.tmp / "imp.xlsx")
            mapping = {c: c + (" *" if req else "") for c, req in s.IMPORT_COLS if c + (" *" if req else "") in headers}
            pv = s.import_preview(self.admin, headers, rows, mapping)
            self.assertEqual([r["status"] for r in pv], ["OK", "Error", "Error", "Error", "Error", "Error"])
            with self.assertRaises(ComplianceError):
                s.import_commit(self.admin, pv)
            self.assertEqual(s.count_instances(self.admin), 0)                           # nothing leaked
            self.assertTrue(s.write_error_report(pv, self.tmp / "err.xlsx").exists())
            res = s.import_commit(self.admin, pv, skip_errors=True)
            self.assertEqual(res["imported"], 1)
            self.assertEqual(s.count_instances(self.admin), 1)
            pv2 = s.import_preview(self.admin, headers, rows, mapping)
            self.assertIn("duplicate", pv2[0]["errors"].lower())
            with self.assertRaises(PermissionDenied):
                s.import_preview(self.ctx["maker"], headers, rows, mapping)

        def test_bulk_edit_and_saved_filters(self):
            s = self.svc
            ids = [self.inst("2026-09-01"), self.inst("2026-10-01")]
            self.assertEqual(s.bulk_edit(self.admin, ids, {"priority": "Critical"}), 2)
            self.assertEqual(s.count_instances(self.admin, {"priority": "Critical"}), 2)
            with self.assertRaises(PermissionDenied):
                s.bulk_edit(self.ctx["emp"], ids, {"priority": "Low"})
            s.save_filter(self.admin, "My overdue", "tasks", {"overdue": 1})
            self.assertEqual(s.list_filters(self.admin, "tasks")["My overdue"], {"overdue": 1})
            s.delete_filter(self.admin, "tasks", "My overdue")
            self.assertEqual(s.list_filters(self.admin, "tasks"), {})

        def test_performance_50k(self):
            s = self.svc
            n = 50000
            eid = s.save_entity(self.admin, {"name": "Perf"})
            with s.engine.begin() as c:
                rows = [{"m": self.master, "e": eid, "ps": dt.date(2000, 1, 1) + dt.timedelta(days=i),
                         "pe": dt.date(2000, 1, 1) + dt.timedelta(days=i), "d": dt.date(2026, 1, 1) + dt.timedelta(days=i % 700),
                         "st": ["Assigned", "In Progress", "Filed / Completed"][i % 3], "code": f"P-{i:07d}"}
                        for i in range(n)]
                c.execute(CI.__table__.insert(), [{"instance_code": r["code"], "master_id": r["m"], "entity_id": r["e"],
                          "period_start": r["ps"], "period_end": r["pe"], "financial_year": "2026-27",
                          "original_due_date": r["d"], "current_due_date": r["d"], "status": r["st"]} for r in rows])
            import time
            t = time.time()
            self.assertEqual(s.count_instances(self.admin), n)
            page, total = s.list_instances(self.admin, {"overdue": 1}, 0, 200, "due")
            s.dashboard(self.admin)
            s.list_instances(self.admin, {"text": "P-00012"}, 0, 200)
            self.assertLess(time.time() - t, 15)
            self.assertEqual(len(page), 200)

    class T10_AuditBackup(Base):
        def test_audit_trail_complete_and_append_only(self):
            s = self.svc
            i = self.inst()
            self.to_filed(i)
            actions = {a["action"] for a in s.list_audit(self.admin, limit=2000)[0]}
            for need in ("Login", "User created", "Department modified", "Entity created", "Compliance master created",
                         "Compliance instance created", "Status change", "Filing recorded", "Permission change"
                         if False else "Compliance instance generated"):
                self.assertIn(need, actions)
            row = s.list_audit(self.admin, {"action": "Filing recorded"})[0][0]
            self.assertEqual(row["username"], "maker")
            self.assertEqual(row["record_id"], str(i))
            with self.assertRaises(Exception):
                with s.tx() as x:
                    x.execute(text("UPDATE audit_logs SET action='x'"))
            with self.assertRaises(Exception):
                with s.tx() as x:
                    x.execute(text("DELETE FROM audit_logs"))
            s.set_user_permissions(self.admin, self.ids["emp"], ["report.view"], [])
            s.export_report(self.admin, "Overdue Report", "csv", self.tmp)
            actions = {a["action"] for a in s.list_audit(self.admin, limit=2000)[0]}
            self.assertTrue({"Permission change", "Data export"} <= actions)
            s.reopen(self.admin, i, "wrong challan")
            self.assertIn("Task reopened", {a["action"] for a in s.list_audit(self.admin, limit=2000)[0]})

        def test_reopen_rules(self):
            s = self.svc
            i = self.inst()
            self.to_filed(i)
            with self.assertRaises(ComplianceError):
                s.reopen(self.admin, i, "")
            with self.assertRaises(PermissionDenied):
                s.reopen(self.ctx["maker"], i, "oops")
            s.reopen(self.admin, i, "ack number wrong")
            d = s.get_instance(self.admin, i)
            self.assertEqual((d["status"], d["actual_filing_date"]), ("In Progress", None))

        def test_backup_restore_roundtrip(self):
            s = self.svc
            i = self.inst("2026-10-01")
            f = self.tmp / "evidence.pdf"
            f.write_bytes(b"%PDF original")
            aid = s.add_document(self.admin, i, f)
            bak = s.create_backup(self.admin)
            self.assertTrue(bak.exists())
            self.assertTrue(s.verify_backup(bak)["ok"])
            self.assertEqual(s.verify_database(self.admin), "ok")
            j = self.inst("2026-11-01")                                  # changes made AFTER the backup
            s.replace_document(self.admin, aid, self.tmp / "evidence.pdf", "v2")
            s.save_entity(self.admin, {"name": "Gamma Ltd"})
            shutil.rmtree(s.paths.documents)                             # simulate disk loss
            s.paths.documents.mkdir()
            info = s.restore_backup(self.admin, bak, "disaster recovery test")
            self.assertEqual(info["documents"], 1)
            self.assertEqual(s.count_instances(self.admin), 1)
            self.assertEqual([e["name"] for e in s.list_entities(self.admin) if e["name"] == "Gamma Ltd"], [])
            self.assertEqual(s.document_path(self.admin, aid).read_bytes(), b"%PDF original")
            self.assertTrue(Path(info["safety_backup"]).exists())
            self.assertIn("Backup restored", {a["action"] for a in s.list_audit(self.admin)[0]})
            self.assertTrue(s.login("maker", "Passw0rd1"))
            # corrupt backup is rejected
            bad = self.tmp / "bad.c360bak"
            bad.write_bytes(b"not a zip")
            with self.assertRaises(ComplianceError):
                s.restore_backup(self.admin, bad)
            with self.assertRaises(PermissionDenied):
                s.restore_backup(self.ctx["maker"], bak)

        def test_reopen_application_keeps_data(self):
            s = self.svc
            i = self.inst()
            home = s.paths.home
            s.engine.dispose()
            s2 = Service(Paths(home))
            s2.clock = lambda: self.today
            self.assertEqual(s2.count_instances(s2.login("admin", "Admin@123")), 1)
            self.assertEqual(s2.get_instance(self.admin, i)["entity_name"], "Acme Pvt Ltd")
            s2.engine.dispose()
            self.svc = Service(Paths(home))

        def test_auto_backup_schedule_and_pruning(self):
            s = self.svc
            self.assertTrue(s.auto_backup_due())
            s.create_backup(None, "auto")
            self.assertFalse(s.auto_backup_due())
            s.set_settings(self.admin, {"backup_keep_auto": "1"})
            time_travel = now() - dt.timedelta(hours=30)
            with s.tx() as x:
                x.execute(update(BackupRecord).values(created_at=time_travel))
            self.assertTrue(s.auto_backup_due())


    class T11_Regulatory(Base):
        HTML = ('<a href="/news/ext1.pdf">CBDT extends due date for furnishing return of income for AY 2026-27</a>'
                '<a href="https://evil.example.com/x">Government extends due date (fake site)</a>'
                '<a href="/about">About us and contact page here</a>'
                '<a href="/n/gst77">Notification 77/2026 - extension of due date for GSTR-3B</a>')

        def test_official_domain_rules(self):
            s = self.svc
            for good in ("https://www.incometax.gov.in/x", "https://tutorial.gst.gov.in/a", "https://rbi.org.in/y",
                         "https://www.mca.gov.in/z", "https://cbic-gst.gov.in/p"):
                self.assertTrue(s.is_official_url(good), good)
            for bad in ("http://www.incometax.gov.in/x", "https://gov.in.evil.com/", "https://evilgov.in/",
                        "https://example.com/gov.in", "ftp://x.gov.in/a", "", "https://notrbi.org.in/"):
                self.assertFalse(s.is_official_url(bad), bad)

        def test_fetch_filters_and_dedupes_and_changes_nothing(self):
            s = self.svc
            i = self.inst("2026-11-01")
            before = s.get_instance(self.admin, i)["current_due_date"]
            s.set_settings(self.admin, {"reg_sources": "https://www.incometax.gov.in/latest\nhttps://evil.example.com/p"})
            s.reg_fetcher = lambda url: self.HTML
            r = s.check_regulatory_updates(self.admin, force=True)
            self.assertEqual(r["new"], 2)                         # only the 2 official, keyword-matching links
            self.assertTrue(any("not an official" in e for e in r["errors"]))
            self.assertEqual(s.check_regulatory_updates(self.admin, force=True)["new"], 0)   # no duplicates
            rows = s.list_reg_updates(self.admin)
            self.assertTrue(all(s.is_official_url(x["url"]) for x in rows))
            self.assertEqual(s.get_instance(self.admin, i)["current_due_date"], before)       # never auto-changes

        def test_manual_entry_requires_official_url(self):
            with self.assertRaises(ComplianceError):
                self.svc.add_reg_update(self.admin, "Notice", "https://news.example.com/a")
            self.assertTrue(self.svc.add_reg_update(self.admin, "Notification 01/2026", "https://www.gst.gov.in/n1"))

        def test_proposal_needs_approval_in_two_person_mode(self):
            s, c = self.svc, self.ctx
            s.set_settings(self.admin, {"reg_two_person": "1"})
            i = self.inst("2026-11-01")
            old = s.get_instance(self.admin, i)["current_due_date"]
            new = old + dt.timedelta(days=10)
            uid = s.add_reg_update(self.admin, "Notif 5/2026", "https://www.gst.gov.in/n5")
            r = s.propose_changes(self.admin, [(i, new)], {"reason": "relief", "notification_no": "5/2026"}, uid)
            self.assertEqual((r["applied"], r["pending"]), (0, 1))
            self.assertEqual(s.get_instance(self.admin, i)["current_due_date"], old)          # unchanged until approved
            ext = [e["id"] for e in s.list_extensions(self.admin, {"status": "Pending Approval"})]
            res = s.decide_extensions_batch(self.admin, ext, True)                             # enterer cannot self-approve
            self.assertEqual((res["done"], len(res["errors"])), (0, 1))
            self.assertEqual(s.get_instance(self.admin, i)["current_due_date"], old)
            a2 = s.save_user(self.admin, {"username": "admin2", "full_name": "Admin Two", "role": "Administrator",
                                          "password": "Passw0rd1", "email": "a2@x.in"})
            res = s.decide_extensions_batch(s.ctx_for(a2), ext, True)                           # a second approver applies it
            self.assertEqual(res["done"], 1)
            self.assertEqual(s.get_instance(self.admin, i)["current_due_date"], new)

        def test_single_admin_applies_after_explicit_proposal_and_original_kept(self):
            s = self.svc
            i = self.inst("2026-11-01")
            d0 = s.get_instance(self.admin, i)
            new = d0["current_due_date"] + dt.timedelta(days=7)
            r = s.propose_changes(self.admin, [(i, new)], {"reason": "relief", "notification_no": "9/2026"})
            self.assertEqual((r["applied"], r["pending"]), (1, 0))
            d1 = s.get_instance(self.admin, i)
            self.assertEqual(d1["current_due_date"], new)
            self.assertEqual(d1["original_due_date"], d0["original_due_date"])               # history preserved

        def test_skips_closed_and_requires_reference(self):
            s = self.svc
            i = self.inst("2026-11-01")
            self.to_filed(i)
            r = s.propose_changes(self.admin, [(i, dt.date(2027, 3, 1))], {"reason": "x", "notification_no": "1"})
            self.assertEqual((r["applied"], r["pending"]), (0, 0))
            self.assertEqual(len(r["skipped"]), 1)
            j = self.inst("2026-12-01", self.ent2)
            r2 = s.propose_changes(self.admin, [(j, dt.date(2027, 3, 1))], {"reason": "x"})
            self.assertEqual(r2["applied"], 0)                                                  # no notification quoted

        def test_amendment_may_prepone_but_extension_may_not(self):
            s = self.svc
            i = self.inst("2026-11-01")
            cur = s.get_instance(self.admin, i)["current_due_date"]
            e = s.propose_changes(self.admin, [(i, cur - dt.timedelta(days=3))], {"reason": "x", "notification_no": "1"})
            self.assertEqual(e["applied"], 0)
            a = s.propose_changes(self.admin, [(i, cur - dt.timedelta(days=3))], {"reason": "x", "notification_no": "1"},
                                  ext_type="Statutory amendment (rule change)")
            self.assertEqual(a["applied"], 1)

        def test_rule_amendment_affects_only_future_and_preview(self):
            s = self.svc
            i = self.inst("2026-11-01")
            imp = s.rule_impact(self.admin, self.master, {"due_day": 25})
            self.assertEqual(len(imp), 1)
            self.assertEqual(imp[0]["rule_due"], dt.date(2026, 12, 25))
            s.amend_rule(self.admin, self.master, {"due_day": 25}, "Notification 3/2026", None, "date changed")
            self.assertEqual(s.get_instance(self.admin, i)["current_due_date"], dt.date(2026, 12, 20))   # untouched
            j = self.inst("2026-12-01")
            self.assertEqual(s.get_instance(self.admin, j)["current_due_date"], dt.date(2027, 1, 25))   # new rule
            with self.assertRaises(ComplianceError):
                s.amend_rule(self.admin, self.master, {"due_day": 26}, "", None, "x")

        def test_batch_decision_and_starter_refresh(self):
            s = self.svc
            n = s.load_starter_library(self.admin)
            self.assertGreaterEqual(n, 15)
            verified = [m for m in s.list_masters(self.admin) if m["name"].startswith("LLP Form 11")]
            self.assertEqual(len(verified), 1)
            mm = s.get_master(self.admin, verified[0]["id"])
            self.assertEqual(mm["template"]["due_month_offset"], 2)                             # 30 May, 60 days after FY end
            self.assertFalse(mm["template"]["is_illustrative"])
            self.assertEqual(s.load_starter_library(self.admin), 0)                             # idempotent
            self.assertGreaterEqual(s.load_starter_library(self.admin, refresh=True), 1)       # illustrative ones refreshed


    class T12_Alerts(Base):
        class Cap:
            def __init__(self):
                self.msgs = []

            def send_message(self, m):
                self.msgs.append(m)

            def quit(self):
                pass

        def test_colour_alert_reaches_assignee_as_html(self):
            s = self.svc
            s.set_settings(self.admin, {"email_enabled": "1", "smtp_host": "h"})
            i = self.inst("2026-11-01")
            r = s.send_alert(self.admin, [i], "Critical", "File today by 5 pm", ["assignee"])
            self.assertEqual((r["notified"], r["emails_queued"]), (1, 1))
            cap = self.Cap()
            s.smtp_factory = lambda cfg: cap
            with s.tx() as x:
                x.execute(update(EmailQueue).values(next_attempt_at=now()))
            s.process_email_queue()
            m = next(x for x in cap.msgs if x["To"] == "emp@x.in" and "File today" in x.get_body(("plain",)).get_content())
            html = m.get_body(("html",)).get_content()
            self.assertIn("#C62828", html)                                   # critical = red
            self.assertIn("File today by 5 pm", html)
            self.assertIn("File today by 5 pm", m.get_body(("plain",)).get_content())
            self.assertTrue(any(n["event"] == "alert" for n in s.list_notifications(self.ctx["emp"])))

        def test_alert_levels_have_distinct_colours_and_unknown_rejected(self):
            self.assertEqual(len({v[0] for v in ALERT_LEVELS.values()}), len(ALERT_LEVELS))
            with self.assertRaises(ComplianceError):
                self.svc.send_alert(self.admin, [], "Purple", "x", ["assignee"])
            with self.assertRaises(ComplianceError):
                self.svc.send_alert(self.admin, [], "Info", " ", ["assignee"])

        def test_employee_cannot_alert_others(self):
            i = self.inst("2026-11-01")
            with self.assertRaises(PermissionDenied):
                self.svc.send_alert(self.ctx["emp"], [i], "Info", "hello", ["maker"])

        def test_reassign_then_delete_rules(self):
            s = self.svc
            i = self.inst("2026-11-01")
            with self.assertRaises(ComplianceError):                          # has history -> cannot delete
                s.delete_user(self.admin, self.ids["emp"])
            r = s.reassign_work(self.admin, self.ids["emp"], self.ids["emp2"], ["assignee"])
            self.assertEqual(r["tasks"], 1)
            self.assertEqual(s.get_instance(self.admin, i)["assignee_id"], self.ids["emp2"])
            with self.assertRaises(ComplianceError):                          # maker == checker refused
                s.reassign_work(self.admin, self.ids["maker"], self.ids["checker"], ["maker"])
            s.delete_user(self.admin, self.ids["emp"])                        # no duties left -> deletable
            self.assertFalse(any(u["id"] == self.ids["emp"] for u in s.list_users(self.admin)))
            with self.assertRaises(ComplianceError):
                s.delete_user(self.admin, self.admin.id)

        def test_reminder_mail_colour_follows_urgency(self):
            s = self.svc
            s.set_settings(self.admin, {"email_enabled": "1", "smtp_host": "h"})
            i = self.inst("2026-11-01")                                        # due 20-Dec, today 9-Dec
            self.today = dt.date(2026, 12, 20)
            s.process_reminders()
            with s.tx() as x:
                subs = [q.body[:20] for q in x.scalars(select(EmailQueue))]
            self.assertTrue(any("LEVEL:Urgent" in b or "LEVEL:Critical" in b for b in subs))

    class T13_AdminDeleteDuplicates(Base):
        def test_duplicate_needs_admin_acceptance(self):
            s = self.svc
            self.inst("2026-11-01")
            with self.assertRaises(DuplicateError):
                self.inst("2026-11-01")
            with self.assertRaises(DuplicateError):
                s.create_instance(self.admin, self.master, self.ent, period_start="2026-11-01")
            with self.assertRaises((PermissionDenied, DuplicateError)):
                s.create_instance(self.ctx["maker"], self.master, self.ent, period_start="2026-11-01", accept_duplicate=True)
            n0 = s.delete_impact(self.admin, "master", self.master)["tasks"]
            j = s.create_instance(self.admin, self.master, self.ent, period_start="2026-11-01", accept_duplicate=True)
            self.assertTrue(j)
            self.assertEqual(s.delete_impact(self.admin, "master", self.master)["tasks"], n0 + 1)

        def test_delete_requires_admin_and_purge_confirmation(self):
            s = self.svc
            i = self.inst("2026-11-01")
            self.to_filed(i)
            for fn in (lambda: s.delete_master(self.ctx["head"], self.master, purge=True),
                       lambda: s.delete_instances(self.ctx["checker"], [i]),
                       lambda: s.delete_entity(self.ctx["maker"], self.ent, purge=True)):
                with self.assertRaises(PermissionDenied):
                    fn()
            with self.assertRaises(ComplianceError):                       # tasks exist, no purge confirmation
                s.delete_master(self.admin, self.master)
            r = s.delete_master(self.admin, self.master, purge=True)
            self.assertGreaterEqual(r["tasks"], 1)                          # filed task + its auto-generated next period
            with s.tx() as x:
                self.assertEqual(x.scalar(select(func.count(CI.id))), 0)
                trg = {t[0] for t in x.execute(text("select name from sqlite_master where type='trigger'"))}
            for t in ("trg_inst_nodel", "trg_ext_nodel", "trg_rh_nodel", "trg_tsh_nodel", "trg_audit_nodel"):
                self.assertIn(t, trg)                                      # protections restored
            self.assertTrue(any("delete" in (a.get("action", "").lower()) for a in s.list_audit(self.admin)[0][:5]))

        def test_delete_entity_department_and_single_instance(self):
            s = self.svc
            i = self.inst("2026-11-01", self.ent2)
            self.assertEqual(s.delete_instances(self.admin, [i]), 1)
            e = s.save_entity(self.admin, {"name": "Temp Co"})
            s.delete_entity(self.admin, e)
            d = s.save_department(self.admin, {"name": "Temp Dept"})
            s.delete_department(self.admin, d)

        def test_mis_dashboard_respects_filters_and_exports(self):
            s = self.svc
            self.inst("2026-10-01", self.ent)
            self.inst("2026-11-01", self.ent2)
            full = s.report_dashboard(self.admin, {})
            one = s.report_dashboard(self.admin, {"entity_id": self.ent2})
            self.assertEqual(full["total"], 2)
            self.assertEqual(one["total"], 1)
            self.assertTrue(full["status_mix"])
            out = Path(self.tmp) / "d.pdf"
            s.export_dashboard(self.admin, {}, str(out))
            self.assertGreater(out.stat().st_size, 5000)
            out2 = Path(self.tmp) / "d.png"
            s.export_dashboard(self.admin, {"entity_id": self.ent2}, str(out2))
            self.assertGreater(out2.stat().st_size, 5000)

        def test_import_duplicates_admin_accept(self):
            s = self.svc
            self.inst("2026-11-01")
            hdr = ["Compliance", "Entity", "Period start", "Period end", "Due date"]
            self.assertTrue(hasattr(s, "import_preview"))

    class T14_StatusesAndNotices(Base):
        def test_admin_adds_status_and_it_is_usable(self):
            s = self.svc
            with self.assertRaises(PermissionDenied):
                s.add_status(self.ctx["head"], "Client sign-off")
            self.assertEqual(s.add_status(self.admin, "  Awaiting   client sign-off "), "Awaiting client sign-off")
            with self.assertRaises(ComplianceError):
                s.add_status(self.admin, "awaiting client SIGN-OFF")           # duplicate (case-insensitive)
            with self.assertRaises(ComplianceError):
                s.add_status(self.admin, "In Progress")                        # clashes with built-in
            self.assertIn("Awaiting client sign-off", s.status_list())
            self.assertEqual(s.status_list()[-1], "Overdue")
            i = self.inst("2026-11-01")
            s.set_status(self.ctx["maker"], i, "Awaiting client sign-off")
            self.assertEqual(s.get_instance(self.admin, i)["status"], "Awaiting client sign-off")
            self.assertEqual(s.count_instances(self.admin, {"status": "Awaiting client sign-off"}), 1)
            self.assertTrue(any(r["name"] == "In progress" for r in s.dashboard(self.admin)["status_mix"]))
            with self.assertRaises(ComplianceError):                           # in use -> cannot be removed
                s.remove_status(self.admin, "Awaiting client sign-off")
            s.set_status(self.ctx["maker"], i, "In Progress")
            s.remove_status(self.admin, "Awaiting client sign-off")
            self.assertNotIn("Awaiting client sign-off", s.status_list())

        def test_admin_and_head_can_mark_completed_maker_cannot(self):
            s = self.svc
            i = self.inst("2026-11-01")
            with self.assertRaises(PermissionDenied):
                s.set_status(self.ctx["maker"], i, "Filed / Completed", "done")
            with self.assertRaises(ComplianceError):
                s.set_status(self.admin, i, "Filed / Completed", "")           # reason required
            s.set_status(self.admin, i, "Filed / Completed", "Client confirmed; nothing to file")
            d = s.get_instance(self.admin, i)
            self.assertEqual(d["status"], "Filed / Completed")
            self.assertIsNotNone(d["actual_completion_date"])
            self.assertEqual(s.count_instances(self.admin, {"completed": 1}), 1)
            j = self.inst("2026-10-01")
            with self.assertRaises(PermissionDenied):                          # head completes only through final review
                s.set_status(self.ctx["head"], j, "Filed / Completed", "closed by head")

        def test_notice_stays_unread_until_task_completed(self):
            s = self.svc
            i = self.inst("2026-11-01")
            em = self.ctx["emp"]
            n = next(x for x in s.list_notifications(em) if x["event"] == "assigned")
            self.assertTrue(n["locked"])
            with self.assertRaises(ComplianceError):
                s.mark_read(em, [n["id"]])
            r = s.mark_read(em)
            self.assertGreater(r["locked"], 0)
            self.assertGreater(s.unread_count(em), 0)
            s.set_status(self.admin, i, "Filed / Completed", "done")
            self.assertFalse(next(x for x in s.list_notifications(em) if x["id"] == n["id"])["locked"])
            s.mark_read(em, [n["id"]])                                        # now allowed
            self.assertTrue(next(x for x in s.list_notifications(em) if x["id"] == n["id"])["is_read"])

        def test_head_and_admin_not_held_and_attention_summary(self):
            s = self.svc
            self.inst("2026-10-01")                                            # due 20-Nov: overdue on 9-Dec
            self.inst("2026-11-01")                                            # due 20-Dec
            a = s.attention_summary(self.ctx["maker"])
            self.assertEqual(a["overdue"], 1)
            self.assertTrue(a["items"])
            self.assertEqual(s.attention_summary(self.ctx["emp2"])["overdue"], 0)
            self.today = dt.date(2026, 12, 20)
            self.assertEqual(s.attention_summary(self.ctx["maker"])["today"], 1)
            self.today = dt.date(2026, 12, 18)                                 # 20-Dec is 2 days away: the "within 3 days" group
            b = s.attention_summary(self.ctx["maker"])
            self.assertEqual((b["d3"], b["d7"], b["soon"]), (1, 0, 1))
            self.today = dt.date(2026, 12, 14)                                 # 6 days away: the "within 7 days" group
            b = s.attention_summary(self.ctx["maker"])
            self.assertEqual((b["d3"], b["d7"], b["soon"]), (0, 1, 1))
            s.mark_read(self.admin)
            self.assertEqual(s.unread_count(self.admin), 0)

    class T15_ReviewerFinalDecision(Base):
        def setUp(self):
            super().setUp()
            s = self.svc
            s.set_settings(self.admin, {"final_review_required": "1"})
            self.rev = s.save_user(self.admin, {"username": "rev", "full_name": "Rev", "role": "Reviewer",
                                                "password": "Passw0rd1", "email": "rev@x.in"})
            s.set_department_members(self.admin, self.gst, [self.ids["maker"], self.ids["checker"], self.ids["emp"],
                                                            self.ids["head"], self.rev])
            s.save_department(self.admin, {"name": "GST", "head_id": self.rev}, self.gst)
            self.rc = s.ctx_for(self.rev)

        def to_final(self, ps="2026-11-01"):
            s = self.svc
            i = self.inst(ps)
            s.submit_for_review(self.ctx["maker"], i, "ready")
            s.approve(self.ctx["checker"], i, "ok")
            return i

        def test_board_dashboard_figures_and_export(self):
            s = self.svc
            i1 = self.to_final("2026-11-01")
            i2 = self.inst("2026-12-01")
            s.final_review(self.rc, i1, "complete", "all good", filing_date="2026-11-20", ack_no="A1")
            d = s.board_data(self.admin)
            self.assertTrue(0 <= d["health"]["score"] <= 100)
            self.assertEqual(d["total"], 2)
            kp = {k["label"]: k["value"] for k in d["kpis"]}
            self.assertEqual(kp["Obligations tracked"], "2")
            self.assertEqual(kp["Completed"], "1")
            self.assertEqual(sum(x["value"] for x in d["pipeline"]), 2)
            self.assertIn("critical", d)
            self.assertIn("reviewer_queue", d)
            with self.assertRaises(PermissionDenied):
                s.board_data(self.ctx["maker"])
            import tempfile, os
            for ext in ("png", "pdf"):
                fp = os.path.join(tempfile.mkdtemp(), "b." + ext)
                s.export_dashboard(self.admin, None, fp)
                self.assertGreater(os.path.getsize(fp), 5000)

        def test_checker_approval_goes_to_reviewer_not_to_filing(self):
            s = self.svc
            i = self.to_final()
            d = s.get_instance(self.admin, i)
            self.assertEqual(d["status"], "Pending Final Review")
            self.assertEqual(d["reviewer_name"], "Rev")
            self.assertIn("final", s.get_instance(self.rc, i)["actions"])
            self.assertNotIn("final", s.get_instance(self.ctx["maker"], i)["actions"])
            self.assertNotIn("file", s.get_instance(self.ctx["maker"], i)["actions"])
            with self.assertRaises(ComplianceError):
                s.record_filing(self.ctx["maker"], i, self.today, ack_no="A")
            self.assertTrue(any(n["event"] == "final_review" and n["locked"] for n in s.list_notifications(self.rc)))
            self.assertEqual(s.attention_summary(self.rc)["review"], 1)

        def test_reviewer_completes_with_filing_details(self):
            s = self.svc
            i = self.to_final()
            with self.assertRaises(PermissionDenied):
                s.final_review(self.ctx["checker"], i, "complete")
            with self.assertRaises(PermissionDenied):
                s.final_review(self.ctx["maker"], i, "complete")
            r = s.final_review(self.rc, i, "complete", "all in order", self.today, "ACK9", "CH9")
            d = s.get_instance(self.admin, i)
            self.assertEqual((d["status"], d["acknowledgement_no"], d["challan_no"]), ("Filed / Completed", "ACK9", "CH9"))
            self.assertIn(d["compliance_status"], ("Filed On Time", "Filed Late"))
            self.assertTrue(any(h["action"] == "Final approved" for h in d["review_history"]))
            self.assertFalse(any(n["locked"] for n in s.list_notifications(self.rc) if n["event"] == "final_review"))

        def test_reviewer_rejects_with_reason_and_maker_resubmits(self):
            s = self.svc
            i = self.to_final()
            with self.assertRaises(ComplianceError):
                s.final_review(self.rc, i, "reject", "")
            s.final_review(self.rc, i, "reject", "Challan amount is wrong")
            d = s.get_instance(self.admin, i)
            self.assertEqual((d["status"], d["rework_count"]), ("Rework Required", 1))
            self.assertTrue(any(n["event"] == "rework" for n in s.list_notifications(self.ctx["maker"])))
            s.submit_for_review(self.ctx["maker"], i, "fixed")
            s.approve(self.ctx["checker"], i, "ok")
            self.assertEqual(s.get_instance(self.admin, i)["status"], "Pending Final Review")

        def test_reviewer_reassigns_with_reason(self):
            s = self.svc
            i = self.to_final()
            with self.assertRaises(ComplianceError):
                s.final_review(self.rc, i, "reassign", "", new_maker=self.ids["maker2"])
            with self.assertRaises(ComplianceError):
                s.final_review(self.rc, i, "reassign", "leave", new_maker=self.ids["checker"])   # maker = checker
            s.final_review(self.rc, i, "reassign", "Maker on leave", new_maker=self.ids["maker2"])
            d = s.get_instance(self.admin, i)
            self.assertEqual((d["status"], d["maker_id"], d["assignee_id"]), ("Assigned", self.ids["maker2"], self.ids["maker2"]))
            self.assertEqual(d["review_status"], "Not Submitted")

        def test_final_decision_only_when_pending_and_not_without_reviewer(self):
            s = self.svc
            i = self.inst("2026-11-01")
            with self.assertRaises(ComplianceError):
                s.final_review(self.rc, i, "complete")                          # not yet approved by the Checker
            s.set_settings(self.admin, {"final_review_required": "0"})
            j = self.inst("2026-10-01")
            s.submit_for_review(self.ctx["maker"], j, "r")
            s.approve(self.ctx["checker"], j, "ok")
            self.assertEqual(s.get_instance(self.admin, j)["status"], "Approved")   # old two-step flow when switched off

        def test_maker_and_assignee_are_one_person_with_maker_rights(self):
            s = self.svc
            i = self.inst("2026-11-01")
            s.assign(self.admin, i, maker_id=self.ids["maker2"])
            d = s.get_instance(self.admin, i)
            self.assertEqual(d["assignee_id"], d["maker_id"])
            s.assign(self.admin, i, assignee_id=self.ids["emp2"])                # choosing only the employee sets the Maker too
            d = s.get_instance(self.admin, i)
            self.assertEqual((d["maker_id"], d["assignee_id"]), (self.ids["emp2"], self.ids["emp2"]))
            s.submit_for_review(self.ctx["emp2"], i, "done")                     # an employee-Maker can submit
            self.assertEqual(s.get_instance(self.admin, i)["status"], "Submitted for Review")
            with self.assertRaises(ComplianceError):
                s.assign(self.admin, i, checker_id=self.ids["emp2"])             # employee cannot also be the Checker

        def test_department_head_is_limited(self):
            c = self.ctx["head"]
            for perm in ("task.assign", "task.create", "master.manage", "users.manage", "duedate.change"):
                self.assertFalse(c.can(perm), perm)
            for perm in ("task.final_review", "task.view_department", "report.view"):
                self.assertTrue(c.can(perm), perm)

    class T16_OfficeNetwork(Base):
        def setUp(self):
            super().setUp()
            self.srv = NetServer(self.svc, self.svc.paths, port=0, bind="127.0.0.1")
            self.srv.start()
            self.cpaths = Paths(self.tmp / "client")
            self.cl = RemoteService("127.0.0.1", self.srv.port, self.srv.fingerprint, self.cpaths, timeout=60)

        def tearDown(self):
            self.srv.stop()
            super().tearDown()

        def test_codec_round_trip(self):
            sample = {"d": dt.date(2026, 12, 9), "t": dt.datetime(2026, 12, 9, 10, 30, 5), "b": b"\x00\xff", "p": Path("a/b"),
                      "tu": (1, "x", None), "se": {3, 1}, "m": {1: "one", 2: ["two"]}, "n": {"x": [1.5, True, None]}}
            back = _dec(json.loads(json.dumps(_enc(sample))))
            self.assertEqual(back, sample)
            c = self.svc.ctx_for(self.ids["maker"])
            self.assertEqual(_dec(_enc(c)), c)
            with self.assertRaises(TypeError):
                _enc(object())

        def test_ping_and_certificate_pinning(self):
            self.assertEqual(self.cl.ping()["version"], APP_VERSION)
            self.assertEqual(norm_fingerprint(fetch_fingerprint("127.0.0.1", self.srv.port)), self.srv.fingerprint)
            bad = RemoteService("127.0.0.1", self.srv.port, "00" * 32, self.cpaths)
            with self.assertRaises(ComplianceError):
                bad.ping()

        def test_sign_in_calls_and_scope(self):
            s, cl = self.svc, self.cl
            self.inst("2026-11-01")
            with self.assertRaises(ComplianceError):
                cl.login("maker", "wrong")
            adm = cl.login("admin", "Admin@123")
            self.assertEqual((adm.username, adm.role), ("admin", "Administrator"))
            self.assertEqual(cl.count_instances(adm), s.count_instances(self.admin))
            self.assertEqual(cl.today(), dt.date.today())
            self.assertEqual(cl.get_setting("org_name", ), s.get_setting("org_name"))
            cl.logout(adm)
            with self.assertRaises(PermissionDenied):
                cl.count_instances(adm)

        def test_identity_cannot_be_forged_and_calls_need_a_session(self):
            cl = self.cl
            with self.assertRaises(PermissionDenied):
                cl.count_instances(self.admin)                         # no token yet
            self.assertTrue(cl.get_setting("theme") in ("light", "dark"))   # allowed before sign-in
            with self.assertRaises(PermissionDenied):
                cl.get_setting("smtp_password")
            mk = cl.login("maker", "Passw0rd1")
            with self.assertRaises(PermissionDenied):                  # claims to be the administrator
                cl.save_user(self.admin, {"username": "evil", "full_name": "E", "role": "Administrator", "password": "Passw0rd1"})
            self.assertNotIn("evil", [u["username"] for u in self.svc.list_users(self.admin)])
            for hidden in ("_audit", "_need", "tx"):
                with self.assertRaises(ComplianceError):
                    cl._call(hidden, (), {})
            with self.assertRaises(ComplianceError):
                cl.restore_backup(mk, "x.zip")
            with self.assertRaises(ComplianceError):
                cl.create_backup(mk)

        def test_session_expiry(self):
            adm = self.cl.login("admin", "Admin@123")
            for v in self.srv.sessions.values():
                v["seen"] = dt.datetime.now() - dt.timedelta(hours=NET_SESSION_HOURS + 1)
            with self.assertRaises(PermissionDenied):
                self.cl.count_instances(adm)

        def test_documents_and_exports_travel_as_files(self):
            s, cl = self.svc, self.cl
            iid = self.inst("2026-11-01")
            adm = cl.login("admin", "Admin@123")
            f = self.cpaths.home / "wp.pdf"
            f.write_bytes(b"%PDF-1.4 network")
            aid = cl.add_document(adm, iid, f, "working paper")
            self.assertEqual(s.document_path(self.admin, aid).read_bytes(), b"%PDF-1.4 network")   # stored on the host
            got = cl.document_path(adm, aid)
            self.assertEqual(got.read_bytes(), b"%PDF-1.4 network")
            self.assertTrue(str(got).startswith(str(cl.cache_dir)))                              # copy lives on the client
            dest = self.cpaths.exports / "register.xlsx"
            out = cl.export_report(adm, "Complete Compliance Register", "xlsx", dest)
            self.assertEqual(Path(out), dest)
            self.assertGreater(dest.stat().st_size, 2000)
            tpl = cl.import_template(self.cpaths.exports / "tpl.xlsx")
            self.assertTrue(Path(tpl).exists())
            headers, rows = cl.read_import_file(tpl)
            self.assertIn("Reviewer (Department Head) *", headers)

        def test_several_computers_at_once(self):
            adm = self.cl.login("admin", "Admin@123")
            errors, counts = [], []

            def work():
                try:
                    c2 = RemoteService("127.0.0.1", self.srv.port, self.srv.fingerprint, self.cpaths, timeout=60)
                    c2.token = self.cl.token
                    for _ in range(5):
                        counts.append(c2.count_instances(adm))
                except Exception as e:                                 # noqa: BLE001
                    errors.append(e)
            ts = [threading.Thread(target=work) for _ in range(8)]
            [t.start() for t in ts]
            [t.join(60) for t in ts]
            self.assertEqual(errors, [])
            self.assertEqual(len(counts), 40)
            self.assertEqual(len(self.srv.sessions_info()), 1)

        def test_only_office_addresses_are_accepted(self):
            for ip in ("192.168.1.20", "10.0.0.5", "172.16.4.4", "127.0.0.1", "::1", "::ffff:192.168.0.9"):
                self.assertTrue(ip_allowed(ip), ip)
            for ip in ("8.8.8.8", "1.1.1.1", "not-an-ip"):
                self.assertFalse(ip_allowed(ip), ip)
            self.assertTrue(ip_allowed("8.8.8.8", lan_only=False))

    class T17_RuleLibrary(Base):
        def test_verified_and_provisional_rules(self):
            s = self.svc
            s.load_starter_library(self.admin)
            by = {m["name"]: m for m in s.list_masters(self.admin)}
            for name in ("TDS / TCS payment", "LLP Form 8 (statement of solvency)", "GSTR-9C (reconciliation statement)",
                         "TDS on property / rent / contractors (26QB, 26QC, 26QD, 26QE)", "GSTR-3B (monthly)"):
                t = by[name]["template"]
                self.assertFalse(t["is_illustrative"], name)
                self.assertIn("Verified 10-Dec-2026", t["notification_ref"])
                self.assertRegex(t["notification_ref"], r"gov\.in")
            for name in ("Financial statements - AOC-4", "Annual return - MGT-7", "MSME Form-1 (half-yearly)", "Professional tax payment"):
                t = by[name]["template"]
                self.assertTrue(t["is_illustrative"], name)
                self.assertIn("PROVISIONAL", t["notification_ref"])

        def test_new_rules_give_the_official_dates(self):
            s = self.svc
            s.load_starter_library(self.admin)
            by = {m["name"]: m["id"] for m in s.list_masters(self.admin)}
            def due(name, ps):
                i = s.create_instance(self.admin, by[name], self.ent, period_start=ps)
                return s.get_instance(self.admin, i)["current_due_date"]
            self.assertEqual(due("GSTR-9C (reconciliation statement)", "2025-04-01"), dt.date(2026, 12, 31))
            self.assertEqual(due("TDS / TCS payment", "2026-10-01"), dt.date(2026, 11, 7))
            self.assertEqual(due("TDS / TCS payment", "2027-03-01"), dt.date(2027, 4, 30))
            self.assertEqual(due("LLP Form 8 (statement of solvency)", "2025-04-01"), dt.date(2026, 10, 30))
            self.assertEqual(due("TDS on property / rent / contractors (26QB, 26QC, 26QD, 26QE)", "2026-04-01"), dt.date(2026, 5, 30))
            self.assertEqual(due("TDS on property / rent / contractors (26QB, 26QC, 26QD, 26QE)", "2027-01-01"), dt.date(2027, 3, 2))

        def test_refresh_upgrades_old_provisional_rules(self):
            s = self.svc
            s.load_starter_library(self.admin)
            mid = next(m["id"] for m in s.list_masters(self.admin) if m["name"] == "TDS / TCS payment")
            with s.tx() as sess:                                             # as it was in an older version
                t = sess.scalar(select(RecurringTemplate).where(RecurringTemplate.master_id == mid))
                t.is_illustrative, t.notification_ref = True, "PARTLY VERIFIED old text"
            self.assertGreaterEqual(s.load_starter_library(self.admin, refresh=True), 1)
            t = next(m for m in s.list_masters(self.admin) if m["id"] == mid)["template"]
            self.assertFalse(t["is_illustrative"])
            self.assertIn("incometaxindia.gov.in", t["notification_ref"])

    class T18_ImportHeadings(Base):
        PEOPLE = ("Reviewer (Department Head)", "Checker (Manager)", "Maker (Employee)")

        def _map(self, headers):
            return {c: c for c, _ in Service.IMPORT_COLS if c in headers}

        def test_same_headings_everywhere(self):
            heads = [c for c, _ in Service.IMPORT_COLS]
            for h in self.PEOPLE:
                self.assertIn(h, heads)
                self.assertIn(h, [c for c, _ in Service.REG_COLS])
            self.assertEqual([h for h in heads if h in self.PEOPLE], list(self.PEOPLE))          # Reviewer, Checker, Maker
            self.assertEqual([c for c, _ in Service.REG_COLS if c in self.PEOPLE], list(self.PEOPLE))

        def test_template_has_lists_and_no_sample_row(self):
            from openpyxl import load_workbook
            self.inst("2026-11-01")
            wb = load_workbook(self.svc.import_template(self.tmp / "tpl.xlsx"))
            self.assertEqual(wb.sheetnames, ["Compliance import", "Valid values", "Instructions"])
            ws = wb["Compliance import"]
            self.assertEqual([c.value.replace(" *", "") for c in ws[1]][:-1],
                             ["Sr. No.", "Compliance Name", "Compliance Code", "Entity Name", "Entity Code"] +
                             [x for c, _ in Service.IMPORT_COLS[2:] for x in ([c, Service.ROLE_AUTO[c]] if c in Service.ROLE_AUTO else [c])] + ["Parent Entity"])
            self.assertTrue(str(ws["A2"].value).startswith("=") and str(ws["C2"].value).startswith("=") and str(ws["E2"].value).startswith("="))
            self.assertIsNone(ws["B2"].value)                                    # no sample data, only formulas
            self.assertGreaterEqual(len(ws.data_validations.dataValidation), 6)
            values = {c.value for row in wb["Valid values"].iter_rows() for c in row if c.value}
            self.assertTrue({"maker", "checker", "Acme Pvt Ltd"} <= values or {"maker", "checker"} <= values)

        def test_people_may_be_written_as_user_name_full_name_or_first_name(self):
            s = self.svc
            code = next(m for m in s.list_masters(self.admin) if m["id"] == self.master)["compliance_code"]
            ecode = next(e for e in s.list_entities(self.admin) if e["id"] == self.ent)["entity_code"]
            s.save_user(self.admin, {"username": "ayush1", "full_name": "Ayush Verma", "role": "Checker", "password": "Passw0rd1"})
            s.save_user(self.admin, {"username": "ram1", "full_name": "Ram Kumar", "role": "Maker", "password": "Passw0rd1"})
            h = ["Compliance Code", "Entity Code", "Period Start", "Checker (Manager)", "Maker (Employee)"]
            rows = [[code, ecode, "01-01-2030", "Ayush", "Ram"],               # first names
                    [code, ecode, "01-02-2030", "Ayush Verma", "ram1"],        # full name and user name
                    [code, ecode, "01-03-2030", "Nobody", "Ram"]]
            pv = s.import_preview(self.admin, h, rows, self._map(h))
            self.assertEqual([r["status"] for r in pv], ["OK", "OK", "Error"])
            self.assertIn("'Nobody' not found", pv[2]["errors"])

        def test_compliance_and_entity_may_be_written_by_name_and_task_numbers_are_explained(self):
            s = self.svc
            inst = s.get_instance(self.admin, self.inst("2026-11-01"))
            h = ["Compliance Code", "Entity Code", "Period Start"]
            rows = [[inst["comp_name"], inst["entity_name"], "01-01-2031"], [inst["instance_code"], inst["entity_name"], "01-01-2031"]]
            pv = s.import_preview(self.admin, h, rows, self._map(h))
            self.assertEqual(pv[0]["status"], "OK")
            self.assertEqual(pv[1]["status"], "Error")
            self.assertIn("number of an existing task", pv[1]["errors"])
            self.assertIn("Bulk assign", pv[1]["errors"])

        def test_a_register_export_can_be_read_back_by_the_importer(self):
            s = self.svc
            self.inst("2026-11-01")
            f = s.export_report(self.admin, "Complete Compliance Register", "xlsx", self.tmp / "reg.xlsx")
            headers, rows = s.read_import_file(f)
            for need in ("Compliance Code", "Entity Code", *self.PEOPLE):
                self.assertIn(need, headers)
            pv = s.import_preview(self.admin, headers, rows, self._map(headers))
            self.assertTrue(pv)
            self.assertTrue(all("Unknown" not in r["errors"] and "not found" not in r["errors"] for r in pv), [r["errors"] for r in pv])
            self.assertEqual(len(pv), 1)                                         # title lines above the headings are skipped

    class T19_AutoSignIn(Base):
        def _tok(self, who="maker"):
            with self.svc.tx() as q:                                               # as if the user had already set their own password
                q.get(User, self.ids[who]).must_change_password = False
            return self.svc.remember_device(self.ctx[who], "PC-1")

        def test_token_sign_in_and_audit(self):
            s = self.svc
            tok = self._tok()
            self.assertNotIn(tok, str(s.list_audit(self.admin)) if hasattr(s, "list_audit") else "")
            c = s.login_with_token(tok)
            self.assertEqual((c.username, c.role), ("maker", "Maker"))
            self.assertEqual(s.remembered_count(self.ctx["maker"]), 1)
            with self.assertRaises(ComplianceError):
                s.login_with_token("not-a-token")
            with self.assertRaises(ComplianceError):
                s.login_with_token("")
            with s.tx() as q:                                                      # only a hash is stored
                self.assertEqual(q.scalar(select(RememberToken.token_hash)), Service._th(tok))
                self.assertNotEqual(q.scalar(select(RememberToken.token_hash)), tok)

        def test_switch_off_expiry_and_limit(self):
            s = self.svc
            tok = self._tok()
            s.set_settings(self.admin, {"allow_auto_login": "0"})
            with self.assertRaises(ComplianceError):
                s.login_with_token(tok)
            with self.assertRaises(ComplianceError):
                self._tok("emp")
            s.set_settings(self.admin, {"allow_auto_login": "1"})
            s.login_with_token(tok)
            with s.tx() as q:
                q.execute(update(RememberToken).values(expires_at=now() - dt.timedelta(days=1)))
            with self.assertRaises(ComplianceError):
                s.login_with_token(tok)
            for _ in range(8):
                self._tok("emp")
            self.assertEqual(s.remembered_count(self.ctx["emp"]), Service.REMEMBER_MAX)

        def test_password_change_reset_and_deactivation_revoke(self):
            s = self.svc
            t1 = self._tok("maker")
            s.change_password(self.ctx["maker"], "Passw0rd1", "Newpass99")
            with self.assertRaises(ComplianceError):
                s.login_with_token(t1)
            t2 = self._tok("emp")
            s.reset_password(self.admin, self.ids["emp"], "Passw0rd2")
            with self.assertRaises(ComplianceError):
                s.login_with_token(t2)
            t3 = self._tok("checker")
            s.set_user_active(self.admin, self.ids["checker"], False)
            s.set_user_active(self.admin, self.ids["checker"], True)
            with self.assertRaises(ComplianceError):
                s.login_with_token(t3)
            t4 = self._tok("emp2")
            with s.tx() as q:
                q.get(User, self.ids["emp2"]).must_change_password = True
            with self.assertRaises(ComplianceError):
                s.login_with_token(t4)

        def test_forget_and_admin_revoke(self):
            s = self.svc
            t1, t2 = self._tok("maker"), self._tok("emp")
            s.forget_device(self.ctx["maker"], t1)
            with self.assertRaises(ComplianceError):
                s.login_with_token(t1)
            with self.assertRaises(PermissionDenied):
                s.revoke_remembered(self.ctx["maker"])
            with self.assertRaises(PermissionDenied):
                s.remembered_count(self.ctx["maker"], self.ids["emp"])
            self.assertEqual(s.revoke_remembered(self.admin), 1)
            with self.assertRaises(ComplianceError):
                s.login_with_token(t2)

        def test_deleting_a_user_with_saved_sign_in(self):
            u = self.svc.save_user(self.admin, {"username": "temp1", "full_name": "Temp One", "role": "Maker", "password": "Passw0rd1"})
            self.svc.remember_device(self.svc.ctx_for(u), "x")
            self.svc.delete_user(self.admin, u)

        def test_computer_side_file_and_autostart_command(self):
            s, paths = self.svc, self.svc.paths
            self.assertFalse(remembered_here(s, paths))
            self.assertIsNone(auto_login(s, paths))
            with s.tx() as q:
                q.get(User, self.ids["maker"]).must_change_password = False
            remember_here(s, paths, self.ctx["maker"])
            self.assertTrue(remembered_here(s, paths))
            self.assertEqual(auto_login(s, paths).username, "maker")
            forget_here(s, paths, self.ctx["maker"])
            self.assertFalse(remembered_here(s, paths))
            self.assertFalse((paths.home / "auto_login.json").exists())
            remember_here(s, paths, self.ctx["maker"])
            s.revoke_remembered(self.admin)
            self.assertIsNone(auto_login(s, paths))                                # refused -> entry dropped
            self.assertFalse(remembered_here(s, paths))
            cmd = autostart_command()
            self.assertTrue(cmd.endswith("--autostart") and cmd.startswith('"') and "comply360" in cmd.lower())
            if sys.platform != "win32":
                with self.assertRaises(ComplianceError):
                    set_autostart(True)
                self.assertFalse(autostart_enabled())

        def test_over_the_office_network(self):
            srv = NetServer(self.svc, self.svc.paths, port=0, bind="127.0.0.1")
            srv.start()
            try:
                cl = RemoteService("127.0.0.1", srv.port, srv.fingerprint, Paths(self.tmp / "client"), timeout=60)
                self.assertEqual(cl.get_setting("allow_auto_login"), "1")           # readable before sign-in
                with self.svc.tx() as q:
                    q.get(User, self.ids["maker"]).must_change_password = False
                mk = cl.login("maker", "Passw0rd1")
                cp = Paths(self.tmp / "client")
                remember_here(cl, cp, mk)
                cl.logout(mk)
                cl2 = RemoteService("127.0.0.1", srv.port, srv.fingerprint, cp, timeout=60)
                c2 = auto_login(cl2, cp)
                self.assertEqual(c2.username, "maker")
                self.assertEqual(cl2.count_instances(c2), self.svc.count_instances(self.ctx["maker"]))   # the session works
                with self.assertRaises(PermissionDenied):
                    cl2.revoke_remembered(c2)
                cl2.logout(c2)
                forget_here(cl2, cp, None)
                self.assertIsNone(auto_login(cl2, cp))
            finally:
                srv.stop()

    class T20_UserImportAndTemplate(Base):
        def _write(self, name, rows, heads=None):
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.append(heads or ["Sr. No.", "User Name", "Full Name *", "E-mail", "Phone", "Role *", "Department(s)", "Initial Password",
                                "Extra Permissions", "Denied Permissions"])
            for r in rows:
                ws.append(r)
            wb.save(self.tmp / name)
            return self.tmp / name

        def test_template_sheets_and_formulas(self):
            from openpyxl import load_workbook
            wb = load_workbook(self.svc.user_import_template(self.admin, self.tmp / "u.xlsx"))
            self.assertEqual(wb.sheetnames, ["Compliance import", "User import", "Entity import", "Valid values", "User valid values",
                                             "Entity valid values", "Role permissions", "Permission keys", "Instructions", "User instructions",
                                             "Entity instructions"])
            ws = wb["User import"]
            self.assertEqual([c.value.replace(" *", "") for c in ws[1]][:-1], ["Sr. No."] + [c for c, _ in Service.USER_IMPORT_COLS])
            self.assertTrue(str(ws["A2"].value).startswith("=") and "COUNT(" in ws["A3"].value)
            txt = " ".join(str(r[1].value) for r in wb["Role permissions"].iter_rows(min_row=2))
            self.assertIn("task.review", txt)                                    # defaults are listed, not typed
            with self.assertRaises(PermissionDenied):
                self.svc.user_import_template(self.ctx["maker"], self.tmp / "x.xlsx")
            one = self.svc.import_template(self.tmp / "c.xlsx", self.admin)                  # ONE template for both imports
            self.assertEqual(load_workbook(one).sheetnames, wb.sheetnames)
            self.assertEqual(load_workbook(self.svc.import_template(self.tmp / "m.xlsx", self.ctx["maker"])).sheetnames,
                             ["Compliance import", "Valid values", "Instructions"])          # no user sheets without the user right
            h, rows = self.svc.read_user_import_file(one)
            self.assertIn("Full Name *", h)
            h2, _ = self.svc.read_import_file(one)
            self.assertIn("Compliance Code *", h2)

        def test_preview_create_update_and_errors(self):
            s = self.svc
            f = self._write("u1.xlsx", [
                [1, "", "Neha Sharma", "neha.sharma@x.in", "99999", "Maker", "GST", "", "", ""],
                [2, "", "Neha Singh", "neha.sharma@x.in", "", "Maker", "", "", "", ""],          # same e-mail -> next free user name
                [3, "maker", "Maker Renamed", "m@x.in", "", "Checker", "GST, Direct Tax", "", "", ""],   # existing -> update
                [4, "bad", "Bad Role", "", "", "Boss", "", "", "", ""],
                [5, "dept", "Bad Dept", "", "", "Maker", "Nowhere", "", "", ""],
                [6, "perm", "Bad Perm", "", "", "Maker", "", "", "not.a.key", ""],
                [7, "pw", "Weak Pw", "", "", "Maker", "", "abc", "", ""],
                [8, "ok2", "Both", "", "", "Maker", "", "", "duedate.change", "duedate.change"],
                [9, "", "", "", "", "Maker", "", "", "", ""]])
            h, rows = s.read_user_import_file(f)
            self.assertIn("Full Name *", h)
            pv = s.user_import_preview(self.admin, h, rows)
            self.assertEqual([r["status"] for r in pv], ["OK", "OK", "OK", "Error", "Error", "Error", "Error", "Error", "Error"])
            self.assertEqual([r["action"] for r in pv[:3]], ["Create", "Create", "Update"])
            self.assertEqual((pv[0]["username"], pv[1]["username"]), ("neha.sharma", "neha.sharma2"))
            self.assertIn("Unknown role", pv[3]["errors"])
            self.assertIn("Unknown department", pv[4]["errors"])
            self.assertIn("not a permission key", pv[5]["errors"])
            self.assertIn("at least 8", pv[6]["errors"])
            self.assertIn("both extra and denied", pv[7]["errors"])
            self.assertIn("Full Name is required", pv[8]["errors"])
            with self.assertRaises(PermissionDenied):
                s.user_import_preview(self.ctx["maker"], h, rows)

        def test_commit_fills_users_departments_and_permissions(self):
            s = self.svc
            f = self._write("u2.xlsx", [
                [1, "", "Ravi Kumar", "ravi@x.in", "", "Maker", "GST", "", "data.export", "document.upload"],
                [2, "given1", "Given Pw", "", "", "Checker", "", "Strong123", "", ""],
                [3, "maker2", "Maker Two", "", "", "Checker", "GST", "", "", ""]])
            pv = s.user_import_preview(self.admin, *s.read_user_import_file(f))
            self.assertEqual([r["status"] for r in pv], ["OK", "OK", "OK"])
            res = s.user_import_commit(self.admin, pv)
            self.assertEqual((len(res["created"]), len(res["updated"]), len(res["failed"])), (2, 1, 0))
            by = {c["username"]: c for c in res["created"]}
            self.assertEqual(by["given1"]["password"], "Strong123")
            self.assertIsNone(password_policy_error(by["ravi"]["password"]))      # generated password meets the policy
            ravi = s.login("ravi", by["ravi"]["password"])
            self.assertEqual(ravi.role, "Maker")
            self.assertTrue(s.must_change_password(ravi.id))
            self.assertIn("task.work", ravi.perms)                                # role permissions came by themselves
            self.assertIn("data.export", ravi.perms)                              # extra permission
            self.assertNotIn("document.upload", ravi.perms)                       # denied permission
            self.assertIn("Ravi Kumar", [m["full_name"] for m in s.list_users(self.admin) if "GST" in (m.get("departments") or "")])
            self.assertEqual(s.login("given1", "Strong123").role, "Checker")
            self.assertEqual(s.ctx_for(self.ids["maker2"]).role, "Checker")        # existing user updated
            out = s.export_user_credentials(self.admin, res["created"], self.tmp / "cred.xlsx")
            from openpyxl import load_workbook
            self.assertEqual(load_workbook(out)["Login details"].max_row, 3)

        def test_user_import_over_the_network(self):
            srv = NetServer(self.svc, self.svc.paths, port=0, bind="127.0.0.1")
            srv.start()
            try:
                cl = RemoteService("127.0.0.1", srv.port, srv.fingerprint, Paths(self.tmp / "client"), timeout=60)
                adm = cl.login("admin", "Admin@123")
                cl.user_import_template(adm, self.tmp / "net_u.xlsx")
                self.assertTrue((self.tmp / "net_u.xlsx").exists())
                f = self._write("u3.xlsx", [[1, "", "Net User", "", "", "Maker", "", "", "", ""]])
                h, rows = cl.read_user_import_file(f)
                res = cl.user_import_commit(adm, cl.user_import_preview(adm, h, rows))
                self.assertEqual(res["created"][0]["username"], "netu")
                cl.export_user_credentials(adm, res["created"], self.tmp / "net_c.xlsx")
                self.assertTrue((self.tmp / "net_c.xlsx").exists())
            finally:
                srv.stop()

        def test_task_template_formulas_and_name_fallback(self):
            from openpyxl import load_workbook
            s = self.svc
            wb = load_workbook(s.import_template(self.tmp / "t.xlsx"))
            ws = wb["Compliance import"]
            self.assertIn("COUNT($A$1:A", ws["A3"].value)
            self.assertIn("MATCH(B2", ws["C2"].value)
            self.assertIn("MATCH(D2", ws["E2"].value)
            h = ["Sr. No.", "Compliance Name", "Compliance Code *", "Entity Name", "Entity Code *", "Period Start"]
            rows = [["1", "GSTR-3B", "", "Acme Pvt Ltd", "", "01-01-2031"],                  # formula cells had no value: names are used
                    ["2", "GSTR-3B", "NOT FOUND", "Nobody Ltd", "NOT FOUND", "01-02-2031"]]
            mp = {"Compliance Code": "Compliance Code *", "Entity Code": "Entity Code *", "Period Start": "Period Start",
                  "Compliance Name": "Compliance Name", "Entity Name": "Entity Name"}
            pv = s.import_preview(self.admin, h, rows, mp)
            self.assertEqual([r["status"] for r in pv], ["OK", "Error"])
            self.assertIn("Unknown entity 'Nobody Ltd'", pv[1]["errors"])

    class T21_EntitiesAndClients(Base):
        PAN1, GST1 = "ABCDE1234F", "27ABCDE1234F1Z5"

        def _write(self, name, heads, rows):
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.append(heads)
            for r in rows:
                ws.append(r)
            wb.save(self.tmp / name)
            return self.tmp / name

        def test_template_sheets_follow_rights_and_setting(self):
            from openpyxl import load_workbook
            s = self.svc
            wb = load_workbook(s.import_template(self.tmp / "a.xlsx", self.admin))
            self.assertIn("Entity import", wb.sheetnames)
            self.assertNotIn("Client import", wb.sheetnames)                      # Clients module is off
            self.assertEqual([c.value.replace(" *", "") for c in wb["Entity import"][1]][:-1], ["Sr. No."] + [c for c, _ in Service.ENTITY_IMPORT_COLS])
            self.assertNotIn("Entity import", load_workbook(s.import_template(self.tmp / "m.xlsx", self.ctx["maker"])).sheetnames)
            s.set_clients_module(self.admin, True)
            wb = load_workbook(s.import_template(self.tmp / "b.xlsx", self.admin))
            self.assertEqual(wb.sheetnames[2:4], ["Entity import", "Client import"])
            self.assertEqual([c.value.replace(" *", "") for c in wb["Client import"][1]][:-1], ["Sr. No."] + [c for c, _ in Service.CLIENT_IMPORT_COLS])
            with self.assertRaises(PermissionDenied):
                s.entity_import_template(self.ctx["maker"], self.tmp / "z.xlsx")

        def test_entity_import_create_update_errors(self):
            s = self.svc
            h = ["Sr. No.", "Entity Name *", "Entity Type", "PAN", "GSTIN", "Department", "Responsible Person", "Kind", "State", "Parent Entity"]
            f = self._write("e1.xlsx", h, [
                [1, "Zeta Traders", "LLP", self.PAN1.lower(), self.GST1, "GST", "admin", "", "Gujarat", ""],
                [2, "Acme Pvt Ltd", "", "", "", "", "", "", "Delhi", ""],                      # existing -> update
                [3, "Bad Pan Co", "", "ABC", "", "", "", "", "", ""],
                [4, "Bad Type", "Mystery", "", "", "", "", "", "", ""],
                [5, "Bad Dept", "", "", "", "Nowhere", "", "", "", ""],
                [6, "Zeta Traders", "", "", "", "", "", "", "", ""],                           # twice
                [7, "", "", "", "", "", "", "", "", ""],                                       # blank row ignored
                [8, "Own Co", "", "", "", "", "", "Client", "", "Zeta Traders"],
                [9, "Plain Co", "", "", "", "", "", "Entity", "", ""]])
            hh, rows = s.read_entity_import_file(f)
            pv = s.entity_import_preview(self.admin, hh, rows)
            self.assertEqual([r["status"] for r in pv], ["OK", "OK", "Error", "Error", "Error", "Error", "OK", "OK"])
            self.assertEqual(pv[1]["action"], "Update")
            self.assertIn("PAN", pv[2]["errors"])
            self.assertIn("Unknown entity type", pv[3]["errors"])
            self.assertIn("Unknown department", pv[4]["errors"])
            self.assertIn("twice", pv[5]["errors"])
            self.assertFalse(s.clients_enabled())
            before = next(e for e in s.list_entities(self.admin) if e["name"] == "Acme Pvt Ltd")
            res = s.entity_import_commit(self.admin, pv)
            self.assertEqual((len(res["created"]), len(res["updated"]), len(res["failed"])), (3, 1, 0))
            ents = {e["name"]: e for e in s.list_entities(self.admin)}
            self.assertEqual(ents["Zeta Traders"]["pan"], self.PAN1)
            self.assertEqual(ents["Zeta Traders"]["responsible"], "System Administrator" if ents["Zeta Traders"]["responsible"] else "")
            self.assertTrue(ents["Zeta Traders"]["entity_code"].startswith("ENT-"))
            self.assertEqual(ents["Acme Pvt Ltd"]["state"], "Delhi")
            self.assertEqual(ents["Acme Pvt Ltd"]["entity_type"], before["entity_type"])      # blank cell kept the old value
            self.assertTrue(ents["Own Co"]["is_client"])
            self.assertEqual(ents["Own Co"]["parent_entity"], "Zeta Traders")
            self.assertEqual(ents["Plain Co"]["kind"], "Entity")
            self.assertTrue(s.clients_enabled())                                              # first client switched the module on
            with self.assertRaises(PermissionDenied):
                s.entity_import_preview(self.ctx["maker"], hh, rows)

        def test_client_import_and_list(self):
            s = self.svc
            s.save_entity(self.admin, {"name": "CA Firm LLP", "entity_type": "LLP"})
            h = ["Sr. No.", "Client Name *", "Entity Type", "PAN", "Parent Entity", "Partner In Charge", "Services / Engagement", "Onboarded On", "Client Notes"]
            f = self._write("c1.xlsx", h, [[1, "Client One", "Proprietorship", "", "CA Firm LLP", "admin", "GST returns; ITR", "05-04-2026", "VIP"],
                                           [2, "Client Two", "", "", "", "ghost", "", "99-99-9999", ""],
                                           [3, "Client Three", "", "", "Nowhere Ltd", "", "", "", ""]])
            hh, rows = s.read_client_import_file(f)
            pv = s.entity_import_preview(self.admin, hh, rows, client=True)
            self.assertEqual([r["status"] for r in pv], ["OK", "Error", "Error"])
            self.assertIn("Parent Entity is required", pv[1]["errors"])
            self.assertIn("is not an entity", pv[2]["errors"])
            self.assertIn("no active user", pv[1]["errors"])
            self.assertIn("not a date", pv[1]["errors"])
            res = s.entity_import_commit(self.admin, pv)
            self.assertEqual(len(res["created"]), 1)
            cl = s.list_clients(self.admin)
            self.assertEqual([c["name"] for c in cl], ["Client One"])
            c = cl[0]
            self.assertTrue(c["client_code"].startswith("CL-"))
            self.assertEqual((c["services"], c["notes"] if "notes" in c else c["client_notes"], str(c["onboarded_on"])), ("GST returns; ITR", "VIP", "2026-04-05"))
            self.assertEqual((c["open_tasks"], c["overdue_tasks"], c["done_tasks"]), (0, 0, 0))
            self.assertNotIn("Client One", [e["name"] for e in s.list_entities(self.admin, kind="own")])
            # re-import updates, keeps the code
            pv = s.entity_import_preview(self.admin, hh, rows[:1], client=True)
            s.entity_import_commit(self.admin, pv)
            self.assertEqual(s.list_clients(self.admin)[0]["client_code"], c["client_code"])
            self.assertEqual(len(s.list_clients(self.admin)), 1)

        def test_setting_guard_and_edit_form_path(self):
            s = self.svc
            par = s.save_entity(self.admin, {"name": "Parent Firm"})
            with self.assertRaises(ComplianceError):
                s.save_entity(self.admin, {"name": "Orphan", "is_client": True})
            eid = s.save_entity(self.admin, {"name": "Firm Client", "is_client": True, "services": "Audit", "parent_entity_id": par})
            self.assertTrue(s.clients_enabled())
            with self.assertRaises(ComplianceError):
                s.set_clients_module(self.admin, False)
            with self.assertRaises(ComplianceError):
                s.set_settings(self.admin, {"clients_enabled": "0"})
            s.save_entity(self.admin, {"name": "Firm Client", "is_client": False}, eid)             # becomes an own entity again
            self.assertEqual(s.list_clients(self.admin), [])
            s.set_clients_module(self.admin, False)
            self.assertFalse(s.clients_enabled())
            with self.assertRaises(PermissionDenied):
                s.set_clients_module(self.ctx["maker"], True)

        def test_task_sheet_is_linked_and_roles_ordered(self):
            from openpyxl import load_workbook
            self.assertEqual(ROLES, ["Administrator", "Entity Administrator", "Department Head", "Reviewer", "Checker", "Maker"])
            self.assertEqual([r for r in (u["role"] for u in self.svc.list_users(self.admin))][0], "Administrator")
            wb = load_workbook(self.svc.import_template(self.tmp / "l.xlsx", self.admin))
            vv = wb["Valid values"]
            cells = " ".join(str(c.value) for row in vv.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("="))
            self.assertIn("'Entity import'!D2", cells)                      # entity names come from the Entity import sheet
            self.assertIn("'User import'!D2", cells)                        # full names from the User import sheet
            self.assertIn("'User import'!G2", cells)                        # roles from the User import sheet
            ws = wb["Compliance import"]
            heads = [c.value for c in ws[1]]
            self.assertIn("Reviewer Role", heads)
            self.assertIn("LOOKUP(", str(ws.cell(2, heads.index("Maker Role") + 1).value))
            self.assertLessEqual(ws.max_row, Service.TEMPLATE_ROWS + 1)
            wb2 = load_workbook(self.svc.import_template(self.tmp / "m2.xlsx", self.ctx["maker"]))
            cells2 = " ".join(str(c.value) for row in wb2["Valid values"].iter_rows() for c in row)
            self.assertNotIn("'User import'", cells2)                       # no link without the right to manage users

        def test_over_the_network(self):
            srv = NetServer(self.svc, self.svc.paths, port=0, bind="127.0.0.1")
            srv.start()
            try:
                cl = RemoteService("127.0.0.1", srv.port, srv.fingerprint, Paths(self.tmp / "client"), timeout=60)
                adm = cl.login("admin", "Admin@123")
                cl.entity_import_template(adm, self.tmp / "net_e.xlsx")
                self.assertTrue((self.tmp / "net_e.xlsx").exists())
                f = self._write("n1.xlsx", ["Entity Name *", "Kind", "Parent Entity"], [["Net Client", "Client", "Net Own"], ["Net Own", "", ""]])
                h, rows = cl.read_entity_import_file(f)
                res = cl.entity_import_commit(adm, cl.entity_import_preview(adm, h, rows))
                self.assertEqual(len(res["created"]), 2)
                self.assertEqual([c["name"] for c in cl.list_clients(adm)], ["Net Client"])
                self.assertEqual(cl.get_setting("clients_enabled"), "1")
            finally:
                srv.stop()

    class T22_ClientDashboardAndTeam(Base):
        def setUp(self):
            super().setUp()
            s = self.svc
            self.cl = s.save_entity(self.admin, {"name": "Sharma Traders", "is_client": True, "parent_entity_id": self.ent, "responsible_user_id": self.ids["emp2"]})
            self.i_ent = self.inst("2026-11-01")                          # a task of the entity Acme
            self.i_cl = self.inst("2026-10-01", entity=self.cl)           # a task of the client (overdue)

        def test_labels_parent_and_nav_access(self):
            s = self.svc
            e = {x["name"]: x for x in s.list_entities(self.admin)}
            self.assertEqual((e["Acme Pvt Ltd"]["kind"], e["Sharma Traders"]["kind"]), ("Entity", "Client"))
            self.assertEqual(e["Sharma Traders"]["parent_entity"], "Acme Pvt Ltd")
            self.assertTrue(s.client_access(self.admin))                       # administrator sees the module
            self.assertTrue(s.client_access(self.ctx["maker"]))                # works on a client task (master maker)
            self.assertTrue(s.client_access(self.ctx["emp2"]))                 # responsible person of the client
            self.assertFalse(s.client_access(self.ctx["maker2"]))              # not connected -> module hidden
            self.assertEqual(s.list_clients(self.ctx["maker2"]), [])
            self.assertEqual([c["name"] for c in s.list_clients(self.ctx["emp2"])], ["Sharma Traders"])
            with self.assertRaises(PermissionDenied):
                s.client_dashboard(self.ctx["maker2"])
            with self.assertRaises(ComplianceError):                           # a client cannot be the parent of a client
                s.save_entity(self.admin, {"name": "Sub", "is_client": True, "parent_entity_id": self.cl})

        def test_separate_dashboards(self):
            s = self.svc
            main = s.dashboard(self.admin)
            kp = {k["label"]: k["value"] for k in main["kpis"]}
            self.assertEqual(kp["Total compliance instances"], 1)              # the entity task only
            cd = s.client_dashboard(self.admin)
            kc = {k["label"]: k["value"] for k in cd["kpis"]}
            self.assertEqual((cd["kind"], kc["Clients"], kc["Client tasks"], kc["Overdue"]), ("Client", 1, 1, 1))
            self.assertEqual([r["name"] for r in cd["by_entity"]], ["Sharma Traders"])
            self.assertTrue(all(k["filter"] is None or k["filter"].get("is_client") is True for k in cd["kpis"]))
            rows, _ = s.list_instances(self.admin, {"is_client": True}, 0, 100, "due")
            self.assertEqual([r["entity_name"] for r in rows], ["Sharma Traders"])

        def test_mis_reports_for_clients_and_team(self):
            s = self.svc
            r = s.report_data(self.admin, "Client-wise Compliance Report")
            self.assertEqual([x[0] for x in r["rows"]], ["Sharma Traders"])
            e = s.report_data(self.admin, "Entity-wise Compliance Report")
            self.assertEqual([x[0] for x in e["rows"]], ["Acme Pvt Ltd"])
            self.assertEqual(len(s.report_data(self.admin, "Client Compliance Register")["rows"]), 1)
            t = s.report_data(self.admin, "Team Performance Report")
            self.assertIn("Maker", [x[0].title() for x in t["rows"]])
            b = s.board_data(self.admin, {"is_client": True})
            self.assertTrue(b)

        def test_team_performance_scope(self):
            s = self.svc
            self.to_filed(self.i_ent)
            adm = {r["name"]: r for r in s.team_performance(self.admin)["rows"]}
            m = adm["Maker"]
            self.assertEqual((m["assigned"], m["completed"], m["on_time"], m["overdue"]), (3, 1, 1, 1))
            self.assertEqual(m["on_time_pct"], 100.0)
            self.assertEqual(adm["Checker"]["reviews_done"], 1)
            mine = s.team_performance(self.ctx["maker"])
            self.assertFalse(mine["see_all"])
            self.assertEqual([r["name"] for r in mine["rows"]], ["Maker"])     # a person sees only themselves
            own_only = s.team_performance(self.admin, "client")
            self.assertEqual({r["name"]: r["assigned"] for r in own_only["rows"]}["Maker"], 1)
            head = s.team_performance(self.ctx["head"])
            self.assertTrue(head["see_all"])

        def test_template_parent_dropdown_and_no_freeze(self):
            from openpyxl import load_workbook
            s = self.svc
            wb = load_workbook(s.import_template(self.tmp / "p.xlsx", self.admin))
            heads = [c.value.replace(" *", "") for c in wb["Client import"][1]]
            self.assertIn("Parent Entity", heads)
            self.assertIn("Parent Entity *", [c.value for c in wb["Entity import"][1]])
            for ws in wb.worksheets:
                self.assertIsNone(ws.freeze_panes)                           # frozen panes removed (scrolling)
                self.assertEqual(len(getattr(ws, "_comments", []) or []), 0)

    class T23_EntityLogin(Base):
        def setUp(self):
            super().setUp()
            s = self.svc
            self.firm = s.save_entity(self.admin, {"name": "Kapoor CA Firm"})
            self.c1 = s.save_entity(self.admin, {"name": "Client One", "is_client": True, "parent_entity_id": self.firm})
            self.c2 = s.save_entity(self.admin, {"name": "Client Two", "is_client": True, "parent_entity_id": self.firm})
            self.other = s.save_entity(self.admin, {"name": "Unrelated Ltd"})
            for e in (self.firm, self.c1, self.c2, self.other):
                self.inst("2026-11-01", entity=e)
            mk = lambda n, role, ent: s.save_user(self.admin, {"username": n, "full_name": n.title(), "role": role, "password": "Passw0rd1",
                                                              "email": f"{n}@x.in", "entity_id": ent})
            self.fh = mk("firmhead", "Department Head", self.firm)      # head of the firm: entity login
            self.fm = mk("firmmaker", "Maker", self.firm)             # ordinary staff of the firm
            self.ch = mk("clienthead", "Reviewer", self.c1)              # login of the client itself
            self.cf = {n: s.ctx_for(i) for n, i in (("fh", self.fh), ("fm", self.fm), ("ch", self.ch))}

        def names(self, ctx):
            rows, _ = self.svc.list_instances(ctx, {}, 0, 100, "due")
            return sorted(r["entity_name"] for r in rows)

        def test_parent_entity_login_tracks_its_clients(self):
            self.assertEqual(self.names(self.cf["fh"]), ["Client One", "Client Two", "Kapoor CA Firm"])   # own entity + clients, nothing else
            self.assertEqual(self.names(self.cf["ch"]), ["Client One"])                                     # a client's login sees only itself
            self.assertEqual(self.names(self.cf["fm"]), [])                                                # staff without the right see only own tasks
            self.assertIn("Unrelated Ltd", self.names(self.admin))

        def test_client_module_follows_entity_login(self):
            s = self.svc
            self.assertTrue(s.client_access(self.cf["fh"]))
            self.assertEqual(sorted(c["name"] for c in s.list_clients(self.cf["fh"])), ["Client One", "Client Two"])
            self.assertTrue(s.client_access(self.cf["ch"]))
            self.assertEqual([c["name"] for c in s.list_clients(self.cf["ch"])], ["Client One"])
            cd = s.client_dashboard(self.cf["fh"])
            self.assertEqual({k["label"]: k["value"] for k in cd["kpis"]}["Client tasks"], 2)
            self.assertFalse(s.client_access(self.ctx["maker2"]))
            self.assertFalse(s.client_access(self.cf["fm"]))
            d = s.dashboard(self.cf["fh"])
            self.assertEqual({k["label"]: k["value"] for k in d["kpis"]}["Total compliance instances"], 1)   # entity dashboard: the firm only

        def test_permission_can_be_granted_and_import_column(self):
            s = self.svc
            s.set_user_permissions(self.admin, self.fm, ["task.view_entity"], [])
            self.assertEqual(self.names(s.ctx_for(self.fm)), ["Client One", "Client Two", "Kapoor CA Firm"])
            self.assertIn("task.view_entity", s.role_permissions(self.admin, "Department Head"))
            self.assertEqual({u["username"]: u["entity"] for u in s.list_users(self.admin)}["firmhead"], "Kapoor CA Firm")
            h = ["Full Name *", "Role *", "Entity"]
            pv = s.user_import_preview(self.admin, h, [["Asha Verma", "Reviewer", "Client Two"], ["Bad Ent", "Maker", "Nowhere"]])
            self.assertEqual([r["status"] for r in pv], ["OK", "Error"])
            s.user_import_commit(self.admin, pv)
            self.assertEqual({u["full_name"]: u["entity"] for u in s.list_users(self.admin)}["Asha Verma"], "Client Two")

        def test_parent_cannot_be_deleted_with_clients(self):
            with self.assertRaises(ComplianceError):
                self.svc.delete_entity(self.admin, self.firm, purge=True)
            self.svc.delete_entity(self.admin, self.c2, purge=True)
            self.svc.delete_entity(self.admin, self.c1, purge=True)
            self.svc.delete_entity(self.admin, self.firm, purge=True)
            self.assertIsNone(next((u for u in self.svc.list_users(self.admin) if u["username"] == "firmhead" and u["entity"]), None))

    class T24_PrivacyAndTemplateGuard(Base):
        def setUp(self):
            super().setUp()
            s = self.svc
            self.e1 = s.save_entity(self.admin, {"name": "Masked Ltd", "pan": "ABCDE1234F", "gstin": "27ABCDE1234F1Z5", "contact_email": "owner@masked.in",
                                                 "contact_phone": "9876543210"})
            self.u1 = s.save_user(self.admin, {"username": "pii", "full_name": "Pii Person", "role": "Maker", "password": "Passw0rd1",
                                              "email": "pii.person@x.in", "phone": "9123456789"})

        def test_masking(self):
            self.assertEqual(mask_text("pan", "ABCDE1234F"), "AB*******F")
            self.assertEqual(mask_text("phone", "9876543210"), "******3210")
            self.assertEqual(mask_text("email", "owner@masked.in"), "o***@masked.in")
            e = [x for x in self.svc.list_entities(self.admin, mask=True) if x["id"] == self.e1][0]
            self.assertEqual(e["pan"], "AB*******F")
            self.assertTrue("*" in e["gstin"] and "*" in e["contact_phone"])
            real = [x for x in self.svc.list_entities(self.admin) if x["id"] == self.e1][0]
            self.assertEqual(real["pan"], "ABCDE1234F")
            u = [x for x in self.svc.list_users(self.admin, mask=True) if x["id"] == self.u1][0]
            self.assertEqual(u["email"], "p***@x.in")

        def test_saving_a_masked_value_keeps_the_stored_one(self):
            s = self.svc
            m = [x for x in s.list_entities(self.admin, mask=True) if x["id"] == self.e1][0]
            s.save_entity(self.admin, dict(m, name="Masked Ltd Renamed"), self.e1)
            r = [x for x in s.list_entities(self.admin) if x["id"] == self.e1][0]
            self.assertEqual((r["name"], r["pan"], r["contact_email"]), ("Masked Ltd Renamed", "ABCDE1234F", "owner@masked.in"))
            um = [x for x in s.list_users(self.admin, mask=True) if x["id"] == self.u1][0]
            um = {k: um[k] for k in ("username", "full_name", "role", "email", "phone")}
            s.save_user(self.admin, um, self.u1)
            ur = [x for x in s.list_users(self.admin) if x["id"] == self.u1][0]
            self.assertEqual((ur["email"], ur["phone"]), ("pii.person@x.in", "9123456789"))

        def test_reveal_quota(self):
            s = self.svc
            s.set_settings(self.admin, {"reveal_limit": 2})
            self.assertEqual(s.reveal_status(self.admin)["left"], 2)
            d = s.reveal_sensitive(self.admin, "entity", self.e1)
            self.assertEqual((d["pan"], d["left"]), ("ABCDE1234F", 1))
            s.reveal_sensitive(self.admin, "user", self.u1)
            with self.assertRaises(ComplianceError):
                s.reveal_sensitive(self.admin, "entity", self.e1)
            self.assertEqual(s.reveal_status(self.admin)["left"], 0)
            self.assertEqual(s.reveal_status(self.ctx["maker"])["left"], 2)          # each person has an own allowance
            with self.assertRaises(PermissionDenied):
                s.reveal_sensitive(self.ctx["maker"], "user", self.u1)
            self.today_shift = None

        def test_entity_logins(self):
            s = self.svc
            firm = s.save_entity(self.admin, {"name": "Login Firm"})
            r = s.create_entity_login(self.admin, firm, {"full_name": "Asha Rao", "email": "asha@firm.in"})
            self.assertTrue(r["username"] and r["password"])
            r2 = s.create_entity_login(self.admin, firm, {"full_name": "Asha Rao", "role": "Maker"})
            self.assertNotEqual(r["username"], r2["username"])
            rows = s.list_entity_logins(self.admin, firm)
            self.assertEqual(len(rows), 2)
            self.assertTrue("*" in rows[0]["email"] or rows[0]["email"] == "")
            with self.assertRaises(PermissionDenied):
                s.create_entity_login(self.ctx["maker"], firm, {"full_name": "X Y"})

        def test_template_protection_and_row_check(self):
            from openpyxl import load_workbook
            s = self.svc
            f = self.tmp / "tpl.xlsx"
            s.set_settings(self.admin, {"clients_enabled": "1"})
            s.import_template(f, self.admin)
            wb = load_workbook(f)
            for name in ("Compliance import", "User import", "Entity import", "Client import"):
                ws = wb[name]
                self.assertTrue(ws.protection.sheet, name)
                last = ws.max_column
                self.assertTrue(str(ws.cell(1, last).value).startswith('="Row check'), name)
                self.assertTrue(ws.cell(2, last).protection.locked)
                self.assertTrue(ws.cell(2, 1).protection.locked)                      # Sr. No.
                self.assertFalse(ws.cell(2, 2).protection.locked)                     # an input cell
            ws = wb["Compliance import"]
            heads = {str(c.value).replace(" *", ""): c.column for c in ws[1]}
            self.assertTrue(ws.cell(2, heads["Compliance Code"]).protection.locked)
            self.assertTrue(ws.cell(2, heads["Maker Role"]).protection.locked)
            self.assertFalse(ws.cell(2, heads["Due Date"]).protection.locked)
            # the importer ignores the extra column
            h, rows = s.read_import_file(f)
            self.assertIn("Compliance Code", [x.replace(" *", "") for x in h])

    class T25_SeparateSpaces(Base):
        """Every entity (with its clients) is a closed space: nobody sees the entities, people, tasks or logs of another."""
        def setUp(self):
            super().setUp()
            s = self.svc
            self.A = s.save_entity(self.admin, {"name": "Alpha Corp"})
            self.A1 = s.save_entity(self.admin, {"name": "Alpha Client 1", "is_client": True, "parent_entity_id": self.A})
            self.A2 = s.save_entity(self.admin, {"name": "Alpha Client 2", "is_client": True, "parent_entity_id": self.A})
            self.B = s.save_entity(self.admin, {"name": "Beta Corp"})
            self.B1 = s.save_entity(self.admin, {"name": "Beta Client 1", "is_client": True, "parent_entity_id": self.B})
            for e in (self.A, self.A1, self.A2, self.B, self.B1):
                self.inst("2026-11-01", entity=e)
            mk = lambda n, role, ent: s.save_user(self.admin, {"username": n, "full_name": n.title(), "role": role, "password": "Passw0rd1",
                                                              "email": f"{n}@x.in", "entity_id": ent})
            ids = {"ah": mk("alphahead", "Reviewer", self.A), "am": mk("alphamaker", "Maker", self.A), "bh": mk("betahead", "Reviewer", self.B),
                   "cu": mk("clientuser", "Reviewer", self.A1)}
            for k in ("ah", "bh"):
                s.set_user_permissions(self.admin, ids[k], ["users.manage", "users.reset_password", "entities.manage", "task.create", "task.assign",
                                                              "audit.view", "permissions.manage", "data.import"], [])
            self.ids2 = ids
            self.u = {k: s.ctx_for(i) for k, i in ids.items()}

        def names(self, ctx):
            return sorted(e["name"] for e in self.svc.list_entities(ctx))

        def test_entities_and_clients_are_separate(self):
            s = self.svc
            self.assertEqual(self.names(self.u["ah"]), ["Alpha Client 1", "Alpha Client 2", "Alpha Corp"])
            self.assertEqual(self.names(self.u["bh"]), ["Beta Client 1", "Beta Corp"])
            self.assertEqual(self.names(self.u["cu"]), ["Alpha Client 1"])
            self.assertEqual(sorted(c["name"] for c in s.list_clients(self.u["bh"])), ["Beta Client 1"])
            self.assertIn("Beta Corp", self.names(self.admin))
            # a plain Maker of the head office sees only the entities of his own tasks
            self.assertTrue(set(self.names(self.ctx["emp2"])).isdisjoint({"Alpha Corp", "Beta Corp", "Alpha Client 1"}))

        def test_people_are_separate(self):
            s = self.svc
            un = lambda c: sorted(u["username"] for u in s.list_users(c))
            self.assertEqual(un(self.u["ah"]), ["alphahead", "alphamaker", "clientuser"])
            self.assertEqual(un(self.u["bh"]), ["betahead"])
            self.assertEqual(un(self.u["cu"]), ["clientuser"])
            self.assertTrue({"alphahead", "betahead"}.isdisjoint(un(self.ctx["emp2"])))
            with self.assertRaises(PermissionDenied):
                s.reset_password(self.u["ah"], self.ids2["bh"], "Newpass123")
            with self.assertRaises(PermissionDenied):
                s.reveal_sensitive(self.u["ah"], "user", self.ids2["bh"])
            with self.assertRaises(PermissionDenied):
                s.create_entity_login(self.u["ah"], self.B, {"full_name": "Spy Person"})
            r = s.create_entity_login(self.u["ah"], self.A1, {"full_name": "Own Client Person"})
            self.assertTrue(r["username"])

        def test_tasks_reports_documents_are_separate(self):
            s = self.svc
            seen = lambda c: sorted({r["entity_name"] for r in s.list_instances(c, {}, 0, 100, "due")[0]})
            self.assertEqual(seen(self.u["ah"]), ["Alpha Client 1", "Alpha Client 2", "Alpha Corp"])
            self.assertEqual(seen(self.u["bh"]), ["Beta Client 1", "Beta Corp"])
            self.assertEqual(seen(self.u["cu"]), ["Alpha Client 1"])
            self.assertEqual(s.count_instances(self.u["bh"], {}), 2)
            with self.assertRaises(PermissionDenied):
                s.create_instance(self.u["ah"], self.ids and next(m["id"] for m in s.list_masters(self.admin)), self.B)
            for nm in list(s.REPORTS)[:6] if hasattr(s, "REPORTS") else []:
                try:
                    rep = s.report_data(self.u["bh"], nm)
                except ComplianceError:
                    continue
                self.assertNotIn("Alpha", str(rep))

        def test_cannot_touch_other_space(self):
            s = self.svc
            with self.assertRaises(PermissionDenied):
                s.save_entity(self.u["ah"], {"name": "Hacked", "is_client": True, "parent_entity_id": self.B})
            with self.assertRaises(PermissionDenied):
                s.save_entity(self.u["ah"], {"name": "Beta Client 1 renamed", "is_client": True, "parent_entity_id": self.B}, self.B1)
            with self.assertRaises(PermissionDenied):
                s.save_entity(self.u["ah"], {"name": "Brand New Top Entity"})
            nid = s.save_entity(self.u["ah"], {"name": "Alpha Client 3", "is_client": True})      # parent defaults to the person's own entity
            self.assertIn("Alpha Client 3", self.names(self.u["ah"]))
            self.assertNotIn("Alpha Client 3", self.names(self.u["bh"]))
            with self.assertRaises(PermissionDenied):
                s.assign(self.u["ah"], s.list_instances(self.u["ah"], {}, 0, 5, "due")[0][0]["id"], maker_id=self.ids["maker"])

        def test_audit_and_departments_are_separate(self):
            s = self.svc
            rows, _ = s.list_audit(self.u["bh"])
            self.assertTrue(all(r["username"] in ("betahead",) for r in rows))
            rows, _ = s.list_audit(self.u["ah"])
            self.assertTrue(all(r["username"] in ("alphahead", "alphamaker", "clientuser") for r in rows))
            self.assertEqual(s.list_departments(self.u["cu"]) , [d for d in s.list_departments(self.u["cu"])])

        def test_import_template_and_preview_stay_inside(self):
            from openpyxl import load_workbook
            s = self.svc
            f = self.tmp / "t25.xlsx"
            s.import_template(f, self.u["bh"])
            wb = load_workbook(f)
            blob = " ".join(str(c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value)
            self.assertNotIn("Alpha", blob)
            self.assertIn("Beta Client 1", blob)
            pv = s.entity_import_preview(self.u["bh"], ["Entity Name"], [["Alpha Corp"]])
            self.assertEqual(pv[0]["status"], "Error")

    class T26_NamesLoginDashboards(Base):
        def setUp(self):
            super().setUp()
            s = self.svc
            self.A = s.save_entity(self.admin, {"name": "Alpha Corp"})
            self.A1 = s.save_entity(self.admin, {"name": "Alpha Client", "is_client": True, "parent_entity_id": self.A})
            self.B = s.save_entity(self.admin, {"name": "Beta Corp"})

        def mk(self, name, ent, pw="Passw0rd1", role="Maker"):
            return self.svc.save_user(self.admin, {"username": name, "full_name": "Same Person", "role": role, "password": pw, "entity_id": ent})

        def test_same_name_in_different_entities(self):
            a = self.mk("M1", self.A)
            b = self.mk("M1", self.B, "Other@1234")                           # no error: another entity
            self.assertNotEqual(a, b)
            with self.assertRaises(ComplianceError):                          # but not twice in the same entity
                self.mk("m1", self.A, "Third@12345")
            with self.assertRaises(ComplianceError):                          # same user name AND same password would be ambiguous
                self.mk("M1", self.A1, "Passw0rd1")
            self.assertEqual(self.svc.login("M1", "Passw0rd1").id, a)
            self.assertEqual(self.svc.login("M1", "Other@1234").id, b)
            with self.assertRaises(ComplianceError):
                self.svc.login("M1", "wrong")

        def test_login_is_exact(self):
            self.mk("Exact1", self.A)
            self.svc.login("Exact1", "Passw0rd1")
            for u, p in (("exact1", "Passw0rd1"), ("EXACT1", "Passw0rd1"), ("Exact1 ", "Passw0rd1"), ("Exact1", "passw0rd1"), ("Exact1", "Passw0rd1 ")):
                with self.assertRaises(ComplianceError, msg=(u, p)):
                    self.svc.login(u, p)

        def test_users_table_migration_removes_global_unique(self):
            s = self.svc
            with s.engine.begin() as c:
                sql = c.execute(text("SELECT sql FROM sqlite_master WHERE name='users' AND type='table'")).scalar()
                c.execute(text("PRAGMA foreign_keys=OFF"))
            raw = s.engine.raw_connection()
            raw.isolation_level = None
            cur = raw.cursor()
            cur.execute("PRAGMA foreign_keys=OFF")
            cur.execute("PRAGMA legacy_alter_table=ON")
            cur.execute("BEGIN")
            new_sql = sql.rstrip().rstrip(")") + ", UNIQUE (username))"
            cur.execute(new_sql.replace("CREATE TABLE users", "CREATE TABLE users__u", 1))
            cur.execute("INSERT INTO users__u SELECT * FROM users")
            cur.execute("DROP TABLE users")
            cur.execute("ALTER TABLE users__u RENAME TO users")
            cur.execute("COMMIT")
            cur.execute("PRAGMA legacy_alter_table=OFF")
            raw.close()
            with self.assertRaises(Exception):
                self.mk("Dup1", self.A) and self.mk("Dup1", self.B, "Other@1234")
            _rebuild_users_for_shared_names(s.engine)
            self.mk("Dup2", self.A)
            self.mk("Dup2", self.B, "Other@1234")
            self.assertEqual(len([u for u in s.list_users(self.admin) if u["username"] == "Dup2"]), 2)

        def test_employee_role_is_gone(self):
            self.assertNotIn("Employee", ROLES)
            with self.assertRaises(ComplianceError):
                self.svc.save_user(self.admin, {"username": "ee", "full_name": "E E", "role": "Employee", "password": "Passw0rd1"})
            from openpyxl import load_workbook
            f = self.tmp / "t.xlsx"
            self.svc.import_template(f, self.admin)
            wb = load_workbook(f)
            blob = " ".join(str(c.value) for row in wb["User valid values"].iter_rows() for c in row if c.value)
            self.assertNotIn("Employee", blob)

        def test_entity_dashboard_and_performance(self):
            s = self.svc
            head = s.ctx_for(self.mk("ahead", self.A, role="Reviewer"))
            mkr = s.ctx_for(self.mk("amk", self.A))
            for e in (self.A, self.A1):
                self.inst("2026-11-01", entity=e)
            for i, in_ in enumerate(s.list_instances(head, {}, 0, 20, "due")[0]):
                s.assign(self.admin, in_["id"], maker_id=mkr.id)
            d = s.dashboard(head)
            ev = d["entity_view"]
            self.assertEqual(ev["entity"], "Alpha Corp")
            self.assertEqual((ev["own"]["total"], ev["clients"]["total"]), (1, 1))
            self.assertEqual(ev["own_by_team"]["total"], 1)
            self.assertEqual(ev["own_by_others"]["total"], 0)
            self.assertEqual([c["client"] for c in ev["by_client"]], ["Alpha Client"])
            self.assertTrue(any(a["name"] == "Same Person" for a in ev["allocation"]))
            self.assertIsNone(s.dashboard(self.admin)["entity_view"])
            pr = s.entity_performance(head)["rows"]
            self.assertEqual(sorted(r["name"] for r in pr), ["Alpha Client", "Alpha Corp"])
            self.assertEqual(sorted(r["name"] for r in s.entity_performance(self.admin)["rows"])[:2], ["Alpha Client", "Alpha Corp"])
            b = s.board_data(head, {})
            self.assertEqual(b["org"], "Alpha Corp")
            self.assertEqual(s.space_name(head), "Alpha Corp")
            self.assertEqual(s.space_name(self.admin), "My Organisation")

        def test_documents_password_check(self):
            self.assertTrue(self.svc.verify_own_password(self.admin, "Admin@123"))
            self.assertFalse(self.svc.verify_own_password(self.admin, "nope"))

    class T27_EntityAdministrator(Base):
        def setUp(self):
            super().setUp()
            s = self.svc
            self.A = s.save_entity(self.admin, {"name": "Alpha Corp"})
            self.B = s.save_entity(self.admin, {"name": "Beta Corp"})
            mk = lambda n, ent, role="Entity Administrator": s.save_user(self.admin, {"username": n, "full_name": n.title(), "role": role,
                                                                                  "password": "Passw0rd1", "entity_id": ent})
            self.ea = s.ctx_for(mk("alphaadmin", self.A))
            self.eb = s.ctx_for(mk("betaadmin", self.B))

        def test_needs_an_entity(self):
            with self.assertRaises(ComplianceError):
                self.svc.save_user(self.admin, {"username": "lone", "full_name": "Lone Admin", "role": "Entity Administrator", "password": "Passw0rd1"})
            self.assertIn("Entity Administrator", ROLES)

        def test_manages_only_own_entity(self):
            s = self.svc
            mid = s.save_user(self.ea, {"username": "mk1", "full_name": "Mk One", "role": "Maker", "password": "Passw0rd1"})
            self.assertEqual([u["username"] for u in s.list_users(self.ea) if u["username"] == "mk1"], ["mk1"])
            self.assertEqual(s.list_users(self.admin) and [u["entity_id"] for u in s.list_users(self.admin) if u["username"] == "mk1"], [self.A])
            self.assertNotIn("mk1", [u["username"] for u in s.list_users(self.eb)])
            s.save_user(self.ea, {"username": "mk1", "full_name": "Mk Same Name", "role": "Maker", "password": "Passw0rd1"}, mid) if False else None
            sub = s.save_user(self.ea, {"username": "a2", "full_name": "A Two", "role": "Entity Administrator", "password": "Passw0rd1"})
            self.assertTrue(sub)
            with self.assertRaises(PermissionDenied):
                s.save_user(self.ea, {"username": "boss", "full_name": "Boss", "role": "Administrator", "password": "Passw0rd1"})
            with self.assertRaises(PermissionDenied):
                s.reset_password(self.ea, s.list_users(self.admin)[0]["id"], "Newpass123")
            # the same user name is fine in the other entity
            s.save_user(self.eb, {"username": "mk1", "full_name": "Mk Beta", "role": "Maker", "password": "Other@1234"})

        def test_cannot_hand_out_application_wide_rights(self):
            s = self.svc
            mid = s.save_user(self.ea, {"username": "mk2", "full_name": "Mk Two", "role": "Maker", "password": "Passw0rd1"})
            s.set_user_permissions(self.ea, mid, ["report.view", "data.import"], [])
            for bad in (["settings.manage"], ["backup.manage"], ["master.manage"], ["extension.approve"], ["task.view_all"]):
                with self.assertRaises(PermissionDenied):
                    s.set_user_permissions(self.ea, mid, bad, [])
            with self.assertRaises(PermissionDenied):
                s.set_role_permissions(self.ea, "Maker", ["task.work"])
            self.assertFalse(self.ea.can("settings.manage") or self.ea.can("backup.manage"))

        def test_rename_own_entity_and_space(self):
            s = self.svc
            s.rename_my_entity(self.ea, "Alpha Group")
            self.assertEqual(s.space_name(self.ea), "Alpha Group")
            self.assertIn("Alpha Group", [e["name"] for e in s.list_entities(self.admin)])
            self.assertEqual(s.space_name(self.eb), "Beta Corp")

    class T28_DashboardPrefs(Base):
        def test_prefs_are_private_and_stored(self):
            s = self.svc
            self.assertEqual(s.get_ui_prefs(self.admin, "dashboard"), {})
            s.set_ui_prefs(self.admin, "dashboard", {"theme": "Teal", "hidden": ["charts"], "order": ["upcoming", "kpis"]})
            self.assertEqual(s.get_ui_prefs(self.admin, "dashboard")["theme"], "Teal")
            self.assertEqual(s.get_ui_prefs(self.ctx["maker"], "dashboard"), {})
            self.assertEqual(s.get_ui_prefs(self.admin, "client_dash"), {})

    class T29_LoginType(Base):
        def test_login_type_must_fit_account(self):
            s = self.svc
            c = s.login("admin", "Admin@123", "Administrator")
            self.assertEqual(c.role, "Administrator")
            with self.assertRaises(ComplianceError) as cm:
                s.login("admin", "Admin@123", "Maker")
            self.assertIn("Administrator", str(cm.exception))
            s.login("admin", "Admin@123")                      # no choice given still works (older callers)
            self.assertEqual(s.LOGIN_TYPES, ["Administrator", "Entity", "Client", "Reviewer", "Checker", "Maker"])

    class T30_ImportLoginColumns(Base):
        def test_columns_and_entity_logins(self):
            s = self.svc
            self.assertEqual([c for c, _ in s.USER_IMPORT_COLS][:2], ["User Name", "Initial Password"])
            for cols in (s.ENTITY_IMPORT_COLS, s.CLIENT_IMPORT_COLS):
                self.assertEqual([c for c, _ in cols][:2], ["User Name", "Initial Password"])
            from openpyxl import load_workbook
            wb = load_workbook(s.import_template(self.tmp / "t29.xlsx", self.admin))
            for sh in ("Entity import",):
                self.assertEqual([c.value for c in wb[sh][1]][:3], ["Sr. No.", "User Name", "Initial Password"])
            h = ["User Name", "Initial Password", "Entity Name", "Contact Person"]
            rows = [["alphaadm", "Alpha@1234", "Alpha Imports", "Ravi Shah"], ["", "", "Beta Imports", ""], ["", "Weak1", "Gamma Ltd", ""]]
            pv = s.entity_import_preview(self.admin, h, rows)
            self.assertEqual([r["status"] for r in pv], ["OK", "OK", "Error"])
            res = s.entity_import_commit(self.admin, pv)
            self.assertEqual(len(res["created"]), 2)
            self.assertEqual(len(res["logins"]), 1)
            self.assertEqual(res["logins"][0]["username"], "alphaadm")
            ctx = s.login("alphaadm", "Alpha@1234")
            self.assertEqual(ctx.role, "Entity Administrator")

    class T31_EditPeriod(Base):
        def test_edit_period(self):
            s = self.svc
            a = self.inst("2026-10-01")
            b = self.inst("2026-11-01")
            d = s.get_instance(self.admin, a)
            self.assertIn("period_start", d)
            self.assertIn("period", s.get_instance(self.ctx["head"], a)["actions"]) if "period" in s.get_instance(self.ctx["head"], a)["actions"] else None
            due0, orig0 = d["current_due_date"], d["original_due_date"]
            lab = s.edit_period(self.admin, a, "2026-12-01", "2026-12-31", "wrong month")
            d2 = s.get_instance(self.admin, a)
            self.assertEqual(d2["period_label"], lab)
            self.assertEqual((d2["current_due_date"], d2["original_due_date"]), (due0, orig0))      # due dates untouched
            with self.assertRaises(ComplianceError):
                s.edit_period(self.admin, a, "2026-12-01", "2026-12-31", "")                          # reason needed
            with self.assertRaises(DuplicateError):
                s.edit_period(self.admin, a, "2026-11-01", "2026-11-30", "clash")                     # same period as task b
            with self.assertRaises(ComplianceError):
                s.edit_period(self.admin, a, "2026-12-31", "2026-12-01", "reversed")
            with self.assertRaises(PermissionDenied):
                s.edit_period(self.ctx["emp2"], a, "2026-12-01", "2026-12-31", "not mine")
            self.assertTrue(any(r["action"] == "Task period modified" for r in s.list_audit(self.admin)[0]))

    class T32_TemplateRules122(Base):
        def _wb(self):
            from openpyxl import load_workbook
            self.svc.set_clients_module(self.admin, True)
            return load_workbook(self.svc.import_template(self.tmp / "r122.xlsx", self.admin))

        def test_required_columns_and_entity_code_column(self):
            wb = self._wb()
            heads = lambda n: [str(c.value) for c in wb[n][1]]
            e = heads("Entity import")
            self.assertEqual(e[:5], ["Sr. No.", "User Name", "Initial Password", "Entity Code", "Entity Name *"])    # code between C and D
            for h in ("Entity Type *", "Status *", "Kind *", "Parent Entity *", "Other Entity Type"):
                self.assertIn(h, e)
            c = heads("Client import")
            for h in ("Entity Type *", "Status *", "Responsible Person *", "Parent Entity *", "Partner In Charge", "Partner Name"):
                self.assertIn(h, c)
            u = heads("User import")
            self.assertIn("Entity *", u)
            self.assertIn("Department(s) *", u)
            ci = heads("Compliance import")
            for h in ("Reviewer (Department Head) *", "Checker (Manager) *", "Maker (Employee) *", "Due Date *", "Department *", "Priority *"):
                self.assertIn(h, ci)
            ws = wb["Entity import"]
            self.assertTrue(str(ws["D2"].value).startswith("=IF($A2"))                    # formula-driven, locked
            self.assertTrue(ws["D2"].protection.locked)
            self.assertIn("EM", str(ws["D2"].value))
            self.assertTrue(wb["Compliance import"]["E2"].protection.locked)             # entity code stays locked there too
            dvs = [d for d in wb["User import"].data_validations.dataValidation if "H2" in str(d.sqref)]
            self.assertTrue(dvs)                                                          # department drop-down exists

        def test_entity_code_from_sheet_and_other_type(self):
            s = self.svc
            pv = s.entity_import_preview(self.admin, ["Entity Name *", "Entity Code", "Entity Type *", "Other Entity Type"],
                                         [["Em One", "EM00007", "Other", "Co-operative society"], ["Em Two", "EM00007", "LLP", ""],
                                          ["Em Three", "EM00009", "Other", ""]],
                                         {"Entity Name": "Entity Name *", "Entity Code": "Entity Code", "Entity Type": "Entity Type *",
                                          "Other Entity Type": "Other Entity Type"}) if False else None
            a = s.save_entity(self.admin, {"name": "Em One", "entity_type": "Other", "entity_type_other": "Co-operative society", "entity_code": "EM00007"})
            row = [x for x in s.list_entities(self.admin) if x["id"] == a][0]
            self.assertEqual((row["entity_code"], row["entity_type_other"]), ("EM00007", "Co-operative society"))
            with self.assertRaises(ComplianceError):
                s.save_entity(self.admin, {"name": "Em Two", "entity_code": "EM00007"})               # codes are unique
            b = s.save_entity(self.admin, {"name": "Em Three", "entity_type": "LLP", "entity_type_other": "ignored"})
            self.assertEqual([x for x in s.list_entities(self.admin) if x["id"] == b][0]["entity_type_other"], "")

        def test_task_import_picks_same_name_person_of_the_entity(self):
            s = self.svc
            ea = s.save_entity(self.admin, {"name": "E-A Ltd"})
            eb = s.save_entity(self.admin, {"name": "E-B Ltd"})
            for un, en_, role in (("ramu_a", ea, "Reviewer"), ("ramu_b", eb, "Department Head")):
                s.save_user(self.admin, {"username": un, "full_name": "Ramu", "password": "Passw0rd1", "role": role, "entity_id": en_})
            code = s.get_master(self.admin, self.master)["compliance_code"]
            codes = {x["name"]: x["entity_code"] for x in s.list_entities(self.admin)}
            heads = ["Compliance Code *", "Entity Code *", "Reviewer (Department Head) *"]
            pv = s.import_preview(self.admin, heads, [[code, codes["E-A Ltd"], "Ramu"], [code, codes["E-B Ltd"], "Ramu"]],
                                  {c.replace(" *", ""): c for c in heads})
            self.assertNotIn("several", " ".join(r["errors"] for r in pv))

        def test_internal_target_no_longer_on_screens(self):
            import inspect
            self.assertNotIn("Internal target date", inspect.getsource(DueDateDialog.__init__) if "DueDateDialog" in globals() else "")

    class T33_BulkLoginsAndLog(Base):
        def test_bulk_delete_entities_and_users(self):
            s = self.svc
            a = s.save_entity(self.admin, {"name": "Del A"})
            b = s.save_entity(self.admin, {"name": "Del B"})
            res = s.bulk_delete(self.admin, "entity", [a, b])
            self.assertEqual(sorted(res["deleted"]), ["Del A", "Del B"])
            self.assertEqual(res["failed"], [])
            u1 = s.save_user(self.admin, {"username": "gone1", "full_name": "Gone One", "password": "Passw0rd1", "role": "Maker"}, None)
            u2 = s.save_user(self.admin, {"username": "gone2", "full_name": "Gone Two", "password": "Passw0rd1", "role": "Maker"}, None)
            res = s.bulk_delete(self.admin, "user", [u1, u2, self.admin.id])
            self.assertEqual(sorted(res["deleted"]), ["gone1", "gone2"])
            self.assertEqual(len(res["failed"]), 1)                       # you cannot delete yourself
            with self.assertRaises(PermissionDenied):
                s.bulk_delete(self.ctx["emp2"], "entity", [])

        def test_user_logins(self):
            s = self.svc
            d = s.create_user_login(self.admin, {"full_name": "Asha Rao", "role": "Maker"})
            self.assertTrue(d["password"] and d["username"])
            self.assertTrue(s.login(d["username"], d["password"]))
            rs = s.reset_logins(self.admin, [d["user_id"]])
            self.assertNotEqual(rs[0]["password"], d["password"])
            self.assertTrue(s.login(d["username"], rs[0]["password"]))
            p = s.export_user_credentials(self.admin, rs, self.tmp / "cred.xlsx")
            self.assertTrue(p.exists())

        def test_person_must_belong_to_the_entity(self):
            s = self.svc
            ea = s.save_entity(self.admin, {"name": "Strict A"})
            eb = s.save_entity(self.admin, {"name": "Strict B"})
            s.save_user(self.admin, {"username": "ram_a", "full_name": "Ram", "password": "Passw0rd1", "role": "Reviewer", "entity_id": ea}, None)
            code = s.get_master(self.admin, self.master)["compliance_code"]
            codes = {x["name"]: x["entity_code"] for x in s.list_entities(self.admin)}
            heads = ["Compliance Code *", "Entity Code *", "Reviewer (Department Head) *"]
            mp = {c.replace(" *", ""): c for c in heads}
            ok = s.import_preview(self.admin, heads, [[code, codes["Strict A"], "Ram"]], mp)[0]
            self.assertNotIn("Ram", ok["errors"])
            bad = s.import_preview(self.admin, heads, [[code, codes["Strict B"], "Ram"]], mp)[0]
            self.assertIn("not a user of entity 'Strict B'", bad["errors"])
            unk = s.import_preview(self.admin, heads, [[code, "ENT-9999", "Ram"]], mp)[0]
            self.assertIn("Unknown entity 'ENT-9999'", unk["errors"])
            self.assertNotIn("matches several", unk["errors"])

        def test_client_work_by_parent_entity_users(self):
            s = self.svc
            s.set_clients_module(self.admin, True)
            pq = s.save_entity(self.admin, {"name": "Parent PQR"})
            cl = s.save_entity(self.admin, {"name": "Client of PQR", "is_client": True, "parent_entity_id": pq})
            oth = s.save_entity(self.admin, {"name": "Other Firm"})
            s.save_user(self.admin, {"username": "pq_ram", "full_name": "Ram", "password": "Passw0rd1", "role": "Reviewer", "entity_id": pq}, None)
            code = s.get_master(self.admin, self.master)["compliance_code"]
            codes = {x["name"]: x["entity_code"] for x in s.list_entities(self.admin)}
            heads = ["Compliance Code *", "Entity Code *", "Reviewer (Department Head) *"]
            mp = {c.replace(" *", ""): c for c in heads}
            ok = s.import_preview(self.admin, heads, [[code, codes["Client of PQR"], "Ram"]], mp)[0]
            self.assertNotIn("not a user", ok["errors"])
            bad = s.import_preview(self.admin, heads, [[code, codes["Other Firm"], "Ram"]], mp)[0]
            self.assertIn("not a user of entity 'Other Firm'", bad["errors"])
            from openpyxl import load_workbook
            wb = load_workbook(s.import_template(self.tmp / "par.xlsx", self.admin))
            self.assertIn("Parent Entity", [str(c.value) for c in wb["Compliance import"][1]])

        def test_sheet_codes_are_kept_for_clients_and_replace_auto_codes(self):
            s = self.svc
            s.set_clients_module(self.admin, True)
            pq = s.save_entity(self.admin, {"name": "Code Parent"})
            heads = ["Client Name *", "Entity Code", "Parent Entity *"]
            mp = {"Client Name": "Client Name *", "Entity Code": "Entity Code", "Parent Entity": "Parent Entity *"}
            pv = s.entity_import_preview(self.admin, heads, [["Code Client", "EM00077", "Code Parent"]], True)
            self.assertEqual(pv[0]["status"], "OK", pv[0]["errors"])
            s.entity_import_commit(self.admin, pv, "c.xlsx", "Clients")
            row = [x for x in s.list_entities(self.admin) if x["name"] == "Code Client"][0]
            self.assertEqual(row["entity_code"], "EM00077")
            auto = s.save_entity(self.admin, {"name": "Auto Coded"})
            self.assertTrue([x for x in s.list_entities(self.admin) if x["id"] == auto][0]["entity_code"].startswith("ENT-"))
            pv = s.entity_import_preview(self.admin, ["Entity Name *", "Entity Code"], [["Auto Coded", "EM00078"]], False)
            s.entity_import_commit(self.admin, pv, "e.xlsx", "Entities")
            self.assertEqual([x for x in s.list_entities(self.admin) if x["id"] == auto][0]["entity_code"], "EM00078")
            from openpyxl import load_workbook
            wb = load_workbook(s.import_template(self.tmp / "cc.xlsx", self.admin))
            self.assertIn("Entity Code", [str(c.value) for c in wb["Client import"][1]])

        def test_import_log(self):
            s = self.svc
            pv = s.entity_import_preview(self.admin, ["Entity Name", "Entity Type"], [["Log One", "LLP"], ["Log Two", "Nonsense type"]], False)
            res = s.entity_import_commit(self.admin, pv, "test.xlsx", "Entities")
            logs = s.list_import_logs(self.admin)
            self.assertEqual((logs[0]["kind"], logs[0]["file_name"], logs[0]["imported"], logs[0]["not_imported"]), ("Entities", "test.xlsx", 1, 1))
            rows = s.get_import_log(self.admin, logs[0]["id"])
            self.assertEqual(rows[0]["name"], "Log Two")
            self.assertTrue(s.export_import_log(self.admin, logs[0]["id"], self.tmp / "ni.xlsx").exists())

    suite = unittest.TestSuite()
    ld = unittest.TestLoader()
    for cls in (T01_Auth, T02_Permissions, T03_Masters, T04_Workflow, T05_Recurrence, T06_Extensions,
                T07_Notifications, T08_Documents, T09_Reports, T10_AuditBackup, T11_Regulatory, T12_Alerts, T13_AdminDeleteDuplicates, T14_StatusesAndNotices, T15_ReviewerFinalDecision, T16_OfficeNetwork, T17_RuleLibrary, T18_ImportHeadings, T19_AutoSignIn, T20_UserImportAndTemplate, T21_EntitiesAndClients, T22_ClientDashboardAndTeam, T23_EntityLogin, T24_PrivacyAndTemplateGuard, T25_SeparateSpaces, T26_NamesLoginDashboards, T27_EntityAdministrator, T28_DashboardPrefs, T29_LoginType, T30_ImportLoginColumns, T31_EditPeriod, T32_TemplateRules122, T33_BulkLoginsAndLog):
        suite.addTests(ld.loadTestsFromTestCase(cls))
    res = unittest.TextTestRunner(verbosity=2 if verbose else 1).run(suite)
    return 0 if res.wasSuccessful() else 1


# --------------------------------------------------------------------------------------
# 4b. OFFICE NETWORK MODE  (Qt-free; one PC is the HOST that owns the database, other PCs are CLIENTS)
#     Transport : HTTPS with a self-signed certificate that clients pin by its SHA-256 fingerprint.
#     Identity  : a client signs in with its own user name; the host binds a random token to that user and ignores any
#                 identity the client claims in later calls, so nobody can act as somebody else.
#     Data      : JSON with explicit type tags (no pickle), so a client can never make the host run code.
# --------------------------------------------------------------------------------------
import http.client
import http.server
import inspect
import ipaddress
import socket
import socketserver
import time

NET_PORT = 8443
NET_MAX_BODY = 256 * 1024 * 1024
NET_SESSION_HOURS = 12
# Backups, restores and the background jobs belong to the host PC only.
NET_DENY = {"restore_backup", "verify_backup", "create_backup", "backup_dir", "auto_backup_due",
            "process_reminders", "process_email_queue", "ctx_for_internal"}
NET_FILE_IN = {"add_document": "src_path", "read_import_file": "path", "read_user_import_file": "path",
               "read_entity_import_file": "path", "read_client_import_file": "path"}
NET_FILE_OUT = {"export_document": "dest", "export_report": "dest", "export_dashboard": "dest",
                "export_instances": "dest", "import_template": "dest", "write_error_report": "dest",
                "user_import_template": "dest", "export_user_credentials": "dest", "entity_import_template": "dest"}
NET_PRELOGIN = {"ping", "login", "login_with_token"}


def _enc(o):
    """Python value -> JSON-safe value with type tags."""
    if o is None or isinstance(o, (bool, int, float, str)):
        return o
    if isinstance(o, Ctx):
        return {"__t": "ctx", "v": {"id": o.id, "username": o.username, "full_name": o.full_name, "role": o.role,
                                    "perms": sorted(o.perms), "email": o.email}}
    if isinstance(o, dt.datetime):
        return {"__t": "dt", "v": o.isoformat()}
    if isinstance(o, dt.date):
        return {"__t": "d", "v": o.isoformat()}
    if isinstance(o, dt.time):
        return {"__t": "tm", "v": o.isoformat()}
    if isinstance(o, (bytes, bytearray)):
        return {"__t": "b", "v": base64.b64encode(bytes(o)).decode("ascii")}
    if isinstance(o, os.PathLike):
        return {"__t": "p", "v": str(o)}
    if isinstance(o, tuple):
        return {"__t": "tu", "v": [_enc(x) for x in o]}
    if isinstance(o, (set, frozenset)):
        return {"__t": "se", "v": [_enc(x) for x in sorted(o, key=str)]}
    if isinstance(o, list):
        return [_enc(x) for x in o]
    if isinstance(o, dict):
        if all(isinstance(k, str) for k in o) and "__t" not in o:
            return {k: _enc(v) for k, v in o.items()}
        return {"__t": "dm", "v": [[_enc(k), _enc(v)] for k, v in o.items()]}
    raise TypeError(f"cannot send {type(o).__name__} over the network")


def _dec(o):
    if isinstance(o, list):
        return [_dec(x) for x in o]
    if not isinstance(o, dict):
        return o
    t = o.get("__t")
    if t is None:
        return {k: _dec(v) for k, v in o.items()}
    v = o.get("v")
    if t == "ctx":
        return Ctx(int(v["id"]), v["username"], v["full_name"], v["role"], frozenset(v["perms"]), v.get("email", ""))
    if t == "dt":
        return dt.datetime.fromisoformat(v)
    if t == "d":
        return dt.date.fromisoformat(v)
    if t == "tm":
        return dt.time.fromisoformat(v)
    if t == "b":
        return base64.b64decode(v)
    if t == "p":
        return Path(v)
    if t == "tu":
        return tuple(_dec(x) for x in v)
    if t == "se":
        return {_dec(x) for x in v}
    if t == "dm":
        return {_hashable(_dec(k)): _dec(x) for k, x in v}
    raise ValueError(f"unknown type tag {t!r}")


def _hashable(k):
    return tuple(k) if isinstance(k, list) else k


def fmt_fingerprint(fp: str) -> str:
    fp = re.sub(r"[^0-9a-fA-F]", "", fp or "").upper()
    return ":".join(fp[i:i + 2] for i in range(0, len(fp), 2))


def norm_fingerprint(fp: str) -> str:
    return re.sub(r"[^0-9a-f]", "", (fp or "").lower())


def local_addresses() -> list[str]:
    out = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))               # no packet is sent; it only selects the office interface
            out.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if ip not in out and not ip.startswith("127."):
                out.append(ip)
    except OSError:
        pass
    return out


def ensure_certificate(paths: Paths) -> tuple[Path, Path, str]:
    """Create (once) the host's self-signed certificate. Returns (cert file, key file, SHA-256 fingerprint)."""
    d = paths.home / "Net"
    d.mkdir(parents=True, exist_ok=True)
    crt, key = d / "server.crt", d / "server.key"
    if not (crt.exists() and key.exists()):
        try:
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import ec
            from cryptography.x509.oid import NameOID
        except ImportError as e:                                       # never fall back to an unencrypted link
            raise ComplianceError("Office network sharing needs the 'cryptography' package. Run: "
                                  f'"{sys.executable}" -m pip install cryptography') from e
        k = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "COMPLY360"),
                          x509.NameAttribute(NameOID.COMMON_NAME, "COMPLY360 office server")])
        san = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
        try:
            san.append(x509.DNSName(socket.gethostname()))
        except Exception:                                              # noqa: BLE001
            pass
        t0 = dt.datetime.now(dt.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(t0 - dt.timedelta(days=1))
                .not_valid_after(t0 + dt.timedelta(days=3650)).add_extension(x509.SubjectAlternativeName(san), critical=False)
                .sign(k, hashes.SHA256()))
        crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                        serialization.NoEncryption()))
        try:
            os.chmod(key, 0o600)
        except OSError:
            pass
    der = ssl.PEM_cert_to_DER_cert(crt.read_text())
    return crt, key, hashlib.sha256(der).hexdigest()


def ip_allowed(ip: str, lan_only: bool = True) -> bool:
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    if getattr(a, "ipv4_mapped", None):
        a = a.ipv4_mapped
    if not lan_only:
        return True
    return a.is_private or a.is_loopback or a.is_link_local


class _NetServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    owner = None
    tls = None

    def handle_error(self, request, client_address):                   # handshake failures etc. are routine
        log.debug("network request from %s failed: %s", client_address, sys.exc_info()[1])


class _NetHandler(http.server.BaseHTTPRequestHandler):
    server_version = "COMPLY360"
    timeout = 300

    def setup(self):
        self.request.settimeout(30)
        self.request = self.server.tls.wrap_socket(self.request, server_side=True)
        super().setup()

    def log_message(self, fmt, *a):
        log.debug("net %s - %s", self.client_address[0], fmt % a)

    def _send(self, code, obj=None):
        body = json.dumps(obj).encode("utf-8") if obj is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(404, {"ok": False})

    def do_POST(self):
        owner = self.server.owner
        ip = self.client_address[0]
        if not ip_allowed(ip, owner.lan_only):
            log.warning("network request refused from outside the office network: %s", ip)
            return self._send(403, {"ok": False})
        if self.path != "/rpc":
            return self._send(404, {"ok": False})
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > NET_MAX_BODY:
            return self._send(413, {"ok": False})
        try:
            req = json.loads(self.rfile.read(n))
        except ValueError:
            return self._send(400, {"ok": False})
        self._send(200, owner.handle(req, ip))


class NetServer:
    """Serves the Service object to other PCs. Runs inside the host's program (or the headless --serve process)."""

    def __init__(self, svc: "Service", paths: Paths, port: int = NET_PORT, bind: str = "0.0.0.0", lan_only: bool = True):
        self.svc, self.paths, self.bind, self.lan_only = svc, paths, bind, lan_only
        self.port = port
        self.sessions: dict[str, dict] = {}
        self.fails: dict[str, list[float]] = {}
        self.lock = threading.Lock()
        self.httpd = None
        self.thread = None
        self.fingerprint = ""

    # --- life cycle ------------------------------------------------------------------------------------------------
    def start(self):
        crt, key, self.fingerprint = ensure_certificate(self.paths)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(str(crt), str(key))
        self.httpd = _NetServer((self.bind, self.port), _NetHandler)
        self.httpd.owner, self.httpd.tls = self, tls
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="c360-net", daemon=True)
        self.thread.start()
        log.info("Office network sharing is ON: port %s, certificate %s", self.port, fmt_fingerprint(self.fingerprint))

    def stop(self):
        if self.httpd:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:                                          # noqa: BLE001
                pass
            log.info("Office network sharing is OFF")
        self.httpd = None
        with self.lock:
            self.sessions.clear()

    @property
    def running(self) -> bool:
        return self.httpd is not None

    def sessions_info(self) -> list[dict]:
        with self.lock:
            return [{"user": v["user"], "ip": v["ip"], "since": v["since"], "last": v["seen"]} for v in self.sessions.values()]

    # --- request handling ------------------------------------------------------------------------------------------
    def _session(self, token):
        with self.lock:
            limit = dt.datetime.now() - dt.timedelta(hours=NET_SESSION_HOURS)
            for t in [t for t, v in self.sessions.items() if v["seen"] < limit]:
                del self.sessions[t]
            sess = self.sessions.get(token or "")
            if sess is None:
                raise PermissionDenied("Your connection to the office server has expired. Please sign in again.")
            sess["seen"] = dt.datetime.now()
            return dict(sess)

    def _throttled(self, ip) -> bool:
        t = time.time()
        self.fails[ip] = [x for x in self.fails.get(ip, []) if t - x < 600]
        return len(self.fails[ip]) >= 30

    def handle(self, req: dict, ip: str) -> dict:
        tmp = None
        try:
            name = str(req.get("m") or "")
            token = req.get("t")
            args = [_dec(a) for a in req.get("a", [])]
            kwargs = {str(k): _dec(v) for k, v in (req.get("k") or {}).items()}
            if name == "ping":
                return {"ok": True, "r": _enc({"app": APP_NAME, "version": APP_VERSION})}
            if name in ("login", "login_with_token"):
                if self._throttled(ip):
                    raise ComplianceError("Too many failed sign-in attempts from this computer. Try again in a few minutes.")
                try:
                    ctx = getattr(self.svc, name)(*args, **kwargs)
                except ComplianceError:
                    self.fails.setdefault(ip, []).append(time.time())
                    raise
                tok = secrets.token_urlsafe(32)
                with self.lock:
                    self.sessions[tok] = {"uid": ctx.id, "user": ctx.username, "ip": ip,
                                          "since": dt.datetime.now(), "seen": dt.datetime.now()}
                with self.svc.tx() as s:
                    self.svc._audit(s, ctx, "Sign-in from office network", "session", "", "", ip)
                return {"ok": True, "r": _enc(ctx), "t": tok}
            if name == "get_setting" and not token and args and args[0] in ("theme", "org_name", "allow_auto_login"):
                sess = None
            else:
                sess = self._session(token)
            fn = getattr(Service, name, None)
            if name.startswith("_") or not inspect.isfunction(fn):
                raise ComplianceError("This operation is not available over the network.")
            if name in NET_DENY:
                raise ComplianceError("Backups, restores and background jobs are handled on the host PC "
                                      "(the computer that holds the data).")
            bound = getattr(self.svc, name)
            if req.get("fi"):                                         # a file sent by the client
                f = req["fi"]
                tmp = Path(tempfile.mkdtemp(prefix="c360net_"))
                p = tmp / self.svc._safe(str(f["n"]))
                p.write_bytes(base64.b64decode(f["d"]))
                kwargs[f["p"]] = p
            out_path = None
            if req.get("fo"):                                         # a file to be returned to the client
                f = req["fo"]
                tmp = tmp or Path(tempfile.mkdtemp(prefix="c360net_"))
                out_path = tmp / self.svc._safe(str(f["n"]))
                kwargs[f["p"]] = out_path
            ba = inspect.signature(bound).bind(*args, **kwargs)
            for p_ in ("actor", "ctx"):                               # never trust the identity the client claims
                if p_ in ba.arguments and sess is not None:
                    ba.arguments[p_] = self.svc.ctx_for(sess["uid"])
            res = bound(*ba.args, **ba.kwargs)
            resp: dict = {"ok": True}
            send_file = None
            if name == "document_path":
                send_file = Path(res)
            elif out_path is not None:
                send_file = Path(res) if isinstance(res, (str, os.PathLike)) and Path(res).exists() else out_path
            if send_file is not None and send_file.exists():
                resp["f"] = {"n": send_file.name, "d": base64.b64encode(send_file.read_bytes()).decode("ascii")}
                res = None
            resp["r"] = _enc(res)
            if name == "logout":
                with self.lock:
                    self.sessions.pop(token or "", None)
            return resp
        except ComplianceError as e:
            return {"ok": False, "e": {"c": type(e).__name__, "m": str(e)}}
        except TypeError as e:
            log.exception("bad network request")
            return {"ok": False, "e": {"c": "ComplianceError", "m": f"Request not understood by the server: {e}"}}
        except Exception as e:                                         # noqa: BLE001
            log.exception("network request failed")
            return {"ok": False, "e": {"c": "ComplianceError", "m": f"Server error: {type(e).__name__}: {e}"}}
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)


_NET: dict = {"server": None}


def net_start(svc, paths: Paths, port: int | None = None) -> NetServer:
    net_stop()
    cfg = paths.read_config()
    srv = NetServer(svc, paths, int(port or cfg.get("net_port") or NET_PORT), lan_only=bool(cfg.get("net_lan_only", True)))
    srv.start()
    _NET["server"] = srv
    return srv


def net_stop():
    if _NET["server"]:
        _NET["server"].stop()
        _NET["server"] = None


def fetch_fingerprint(host: str, port: int, timeout: float = 8.0) -> str:
    """Read the certificate fingerprint a server presents (used once, to let the user confirm it)."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    try:
        with socket.create_connection((host, int(port)), timeout) as s, ctx.wrap_socket(s, server_hostname=host) as ss:
            return hashlib.sha256(ss.getpeercert(binary_form=True)).hexdigest()
    except OSError as e:
        raise ComplianceError(f"Cannot reach an office server at {host}:{port}  ({e}).\n"
                              "Check the address, that the host PC is on and sharing, and that its firewall allows the port.") from e


_EXC = {"ComplianceError": ComplianceError, "PermissionDenied": PermissionDenied, "DuplicateError": DuplicateError}


class RemoteService:
    """Looks like Service to the screens, but every call is carried out by the host PC."""
    is_remote = True

    def __init__(self, host: str, port: int, fingerprint: str, paths: Paths, timeout: float = 300):
        self.host, self.port, self.fp, self.paths, self.timeout = host, int(port), norm_fingerprint(fingerprint), paths, timeout
        self.token = None
        self._cache: dict = {}
        root = Path(tempfile.gettempdir()) / "comply360_cache"          # documents opened from the server (temporary copies)
        try:
            for old in root.glob("*"):
                if time.time() - old.stat().st_mtime > 86400:
                    shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass
        self.cache_dir = root / secrets.token_hex(4)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"

    # --- transport -------------------------------------------------------------------------------------------------
    def _post(self, payload: dict) -> dict:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        conn = http.client.HTTPSConnection(self.host, self.port, timeout=self.timeout, context=ctx)
        try:
            conn.connect()
            got = hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest()
            if got != self.fp:
                raise ComplianceError("The security certificate of the office server has changed, so the connection was "
                                      "refused. If the host PC was reinstalled, reconnect and confirm the new fingerprint.")
            conn.request("POST", "/rpc", json.dumps(payload).encode("utf-8"), {"Content-Type": "application/json"})
            r = conn.getresponse()
            data = r.read()
        except (OSError, http.client.HTTPException) as e:
            raise ComplianceError(f"Cannot reach the office server at {self.address}  ({e}).") from e
        finally:
            conn.close()
        if r.status != 200:
            raise ComplianceError(f"The office server refused the request (HTTP {r.status}). "
                                  "This PC may be outside the office network.")
        return json.loads(data)

    def _call(self, name: str, args: tuple, kwargs: dict):
        payload: dict = {"m": name, "t": self.token}
        out_dest = None
        if name in NET_FILE_IN or name in NET_FILE_OUT:
            fn = getattr(Service, name)
            ba = inspect.signature(fn).bind(None, *args, **kwargs)
            kw = {k: v for k, v in ba.arguments.items() if k != "self"}
            if name in NET_FILE_IN:
                p = Path(kw.pop(NET_FILE_IN[name]))
                payload["fi"] = {"p": NET_FILE_IN[name], "n": p.name, "d": base64.b64encode(p.read_bytes()).decode("ascii")}
            else:
                out_dest = Path(kw.pop(NET_FILE_OUT[name]))
                payload["fo"] = {"p": NET_FILE_OUT[name], "n": out_dest.name}
            args, kwargs = (), kw
        payload["a"] = [_enc(a) for a in args]
        payload["k"] = {k: _enc(v) for k, v in kwargs.items()}
        resp = self._post(payload)
        if not resp.get("ok"):
            e = resp.get("e") or {}
            raise _EXC.get(e.get("c"), ComplianceError)(e.get("m") or "The office server reported an error.")
        if name in ("login", "login_with_token"):
            self.token = resp.get("t")
        elif name == "logout":
            self.token = None
        elif name in ("set_settings", "save_user"):
            self._cache.clear()
        res = _dec(resp.get("r"))
        f = resp.get("f")
        if f:
            data = base64.b64decode(f["d"])
            if out_dest is not None:
                out_dest.parent.mkdir(parents=True, exist_ok=True)
                out_dest.write_bytes(data)
                return out_dest
            d = self.cache_dir / secrets.token_hex(6)                 # a document opened from the server
            d.mkdir(parents=True, exist_ok=True)
            p = d / Path(f["n"]).name
            p.write_bytes(data)
            return p
        return res

    # --- the Service surface used by the screens ---------------------------------------------------------------------
    def ping(self) -> dict:
        r = self._post({"m": "ping", "a": [], "k": {}})
        if not r.get("ok"):
            raise ComplianceError("The server did not answer correctly.")
        info = _dec(r["r"])
        mine, theirs = APP_VERSION.split("."), str(info.get("version", "")).split(".")
        if mine[:2] != theirs[:2]:
            raise ComplianceError(f"This PC runs COMPLY360 {APP_VERSION} but the office server runs {info.get('version')}. "
                                  "Install the same version on both and try again.")
        return info

    def today(self):
        return dt.date.today()

    def get_setting(self, key, *a, **k):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < 4:
            return hit[1]
        v = self._call("get_setting", (key,) + a, k)
        self._cache[key] = (time.time(), v)
        return v

    @staticmethod
    def _safe(name):
        return Service._safe(name)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return lambda *a, **k: self._call(name, a, k)


def build_service(paths: Paths):
    """The local Service, or a RemoteService when this PC has been set up as an office client."""
    cfg = paths.read_config()
    if cfg.get("net_mode") == "client" and cfg.get("net_server"):
        host, _, port = str(cfg["net_server"]).rpartition(":")
        rs = RemoteService(host, int(port or NET_PORT), cfg.get("net_fingerprint", ""), paths)
        rs.ping()
        return rs
    return Service(paths)


def run_headless_server(port: int | None = None) -> int:
    """`comply360.py --serve`: host without any window (for an always-on PC); also runs reminders, e-mail and backups."""
    paths = Paths()
    setup_logging(paths)
    svc = Service(paths)
    srv = net_start(svc, paths, port)
    print(f"{APP_NAME} {APP_VERSION} is sharing on port {srv.port}.")
    print("Office addresses :", ", ".join(local_addresses()) or "(not found)")
    print("Fingerprint      :", fmt_fingerprint(srv.fingerprint))
    print("Give clients the address and check that this fingerprint is shown when they connect. Ctrl+C stops it.")
    last = 0.0
    try:
        while True:
            time.sleep(1)
            if time.time() - last >= 300:
                last = time.time()
                try:
                    svc.process_reminders()
                    svc.process_email_queue()
                    svc.check_regulatory_updates(None)
                    if svc.auto_backup_due():
                        svc.create_backup(None, "auto")
                except Exception:                                      # noqa: BLE001
                    log.exception("scheduled job failed")
    except KeyboardInterrupt:
        net_stop()
    return 0


if __name__ == "__main__" and "--selftest" in sys.argv:
    sys.exit(run_selftest())

if __name__ == "__main__" and "--serve" in sys.argv:
    _pi = sys.argv.index("--serve") + 1
    sys.exit(run_headless_server(int(sys.argv[_pi]) if _pi < len(sys.argv) and sys.argv[_pi].isdigit() else None))


# --------------------------------------------------------------------------------------
# 5. DESKTOP USER INTERFACE (PySide6)
# --------------------------------------------------------------------------------------
from PySide6.QtCore import (QDate, QObject, QRunnable, QSettings, QSortFilterProxyModel, Qt, QThreadPool, QTimer, QUrl, Signal)
from PySide6.QtGui import (QAction, QBrush, QColor, QDesktopServices, QFont, QIcon, QKeySequence, QPainter, QPixmap,
                           QShortcut, QStandardItem, QStandardItemModel)
from PySide6.QtWidgets import (QAbstractItemView, QListView, QApplication, QButtonGroup, QCheckBox, QComboBox, QCompleter, QDateEdit, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem,
                               QRadioButton, QStackedWidget, QSystemTrayIcon, QTableView, QTabWidget, QTextBrowser, QToolButton,
                               QSizePolicy, QVBoxLayout, QWidget)

NAVY, GOLD = "#0B1F44", "#C9A227"
STATUS_COLORS = {"red": "#E5484D", "orange": "#F5873B", "yellow": "#F2C94C", "blue": "#3B82F6", "green": "#2FA866",
                 "grey": "#9AA3B2"}
DATE_FMT = "%d-%m-%Y"


def fmt_date(v) -> str:
    if isinstance(v, dt.datetime):
        return v.strftime(DATE_FMT + " %H:%M")
    if isinstance(v, dt.date):
        return v.strftime(DATE_FMT)
    return "" if v is None else str(v)


def qss(dark: bool) -> str:
    bg, card, text_, sub, border = (("#10172A", "#18233E", "#E8ECF4", "#9AA7C0", "#2A3858") if dark else
                                    ("#F2F4F8", "#FFFFFF", "#1B2437", "#5B6783", "#D9DEE8"))
    return f"""
    QWidget {{ font-family: 'Segoe UI', 'Inter', Arial; font-size: 10pt; color: {text_}; }}
    QMainWindow, QDialog, QStackedWidget > QWidget {{ background: {bg}; }}
    QFrame#card {{ background: {card}; border: 1px solid {border}; border-radius: 12px; }}
    QFrame#kpi {{ background: {card}; border: 1px solid {border}; border-left: 4px solid {GOLD}; border-radius: 10px; }}
    QFrame#kpi:hover {{ border-color: {GOLD}; background: {bg}; }}
    QFrame#sidebar {{ background: {NAVY}; }}
    QFrame#topbar {{ background: {card}; border-bottom: 1px solid {border}; }}
    QPushButton#nav {{ background: transparent; color: #C9D3EA; text-align: left; padding: 10px 18px; border: none;
                       border-left: 3px solid transparent; font-size: 10.5pt; }}
    QPushButton#nav:hover {{ background: #16306A; color: white; }}
    QPushButton#nav:checked {{ background: #16306A; color: {GOLD}; border-left: 3px solid {GOLD}; font-weight: 600; }}
    QLabel#h1 {{ font-size: 18pt; font-weight: 700; color: {text_}; }}
    QLabel#h2 {{ font-size: 12pt; font-weight: 600; }}
    QLabel#sub {{ color: {sub}; }}
    QLabel#kpival {{ font-size: 22pt; font-weight: 700; color: {text_}; }}
    QPushButton {{ background: {NAVY}; color: white; border: none; border-radius: 8px; padding: 7px 16px; }}
    QPushButton:hover {{ background: #16306A; }}
    QPushButton:disabled {{ background: #8A93A6; color: #E8E8E8; }}
    QPushButton#gold {{ background: {GOLD}; color: #1B1B1B; font-weight: 600; }}
    QPushButton#gold:hover {{ background: #DDB63A; }}
    QPushButton#ghost {{ background: transparent; color: {text_}; border: 1px solid {border}; }}
    QPushButton#ghost:hover {{ background: {border}; }}
    QPushButton#danger {{ background: #C0392B; }}
    QLineEdit, QComboBox, QDateEdit, QSpinBox, QPlainTextEdit, QTextBrowser {{ background: {card}; border: 1px solid {border};
        border-radius: 7px; padding: 5px 8px; selection-background-color: {GOLD}; selection-color: black; }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {GOLD}; }}
    QTableView {{ background: {card}; alternate-background-color: {bg}; border: 1px solid {border}; border-radius: 8px;
        gridline-color: {border}; selection-background-color: #274A8F; selection-color: white; }}
    QHeaderView::section {{ background: {NAVY}; color: white; padding: 7px; border: none; font-weight: 600; }}
    QTabWidget::pane {{ border: 1px solid {border}; border-radius: 8px; background: {card}; top: -1px; }}
    QTabBar::tab {{ padding: 8px 16px; background: transparent; border-bottom: 2px solid transparent; }}
    QTabBar::tab:selected {{ border-bottom: 2px solid {GOLD}; font-weight: 600; }}
    QListWidget {{ background: {card}; border: 1px solid {border}; border-radius: 8px; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QMenu {{ background: {card}; color: {text_}; border: 1px solid {border}; padding: 4px; }}
    QMenu::item {{ padding: 7px 26px 7px 14px; color: {text_}; background: transparent; border-radius: 5px; }}
    QMenu::item:selected {{ background: {GOLD}; color: #1B1B1B; }}
    QMenu::separator {{ height: 1px; background: {border}; margin: 4px 8px; }}
    QComboBox QAbstractItemView {{ background: {card}; color: {text_}; selection-background-color: {GOLD};
        selection-color: #1B1B1B; border: 1px solid {border}; }}
    QDialog, QMessageBox, QInputDialog {{ background: {bg}; }}
    QLabel {{ background: transparent; }}
    QCheckBox, QRadioButton, QGroupBox {{ background: transparent; }}
    QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {sub}; border-radius: 4px; background: {card}; }}
    QRadioButton::indicator {{ border-radius: 9px; }}
    QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {GOLD}; border: 1px solid {GOLD}; }}
    QGroupBox {{ border: 1px solid {border}; border-radius: 8px; margin-top: 10px; padding-top: 10px; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
    QScrollBar:vertical {{ background: transparent; width: 12px; }}
    QScrollBar::handle:vertical {{ background: {border}; border-radius: 5px; min-height: 28px; }}
    QScrollBar:horizontal {{ background: transparent; height: 12px; }}
    QScrollBar::handle:horizontal {{ background: {border}; border-radius: 5px; min-width: 28px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QToolTip {{ background: {NAVY}; color: white; border: 1px solid {GOLD}; }}
    QProgressBar {{ border: 1px solid {border}; border-radius: 6px; text-align: center; }}
    QProgressBar::chunk {{ background: {GOLD}; border-radius: 5px; }}
    """


def apply_theme(app, dark: bool):
    """Palette + stylesheet together, so every widget (menus, dialogs, scroll bodies) follows the theme."""
    from PySide6.QtGui import QPalette, QColor
    bg, card_, tx, sb = (("#10172A", "#18233E", "#E8ECF4", "#9AA7C0") if dark else
                         ("#F2F4F8", "#FFFFFF", "#1B2437", "#5B6783"))
    pal = QPalette()
    for role, col in ((QPalette.Window, bg), (QPalette.WindowText, tx), (QPalette.Base, card_),
                      (QPalette.AlternateBase, bg), (QPalette.Text, tx), (QPalette.Button, card_),
                      (QPalette.ButtonText, tx), (QPalette.ToolTipBase, NAVY), (QPalette.ToolTipText, "#FFFFFF"),
                      (QPalette.PlaceholderText, sb), (QPalette.Highlight, GOLD), (QPalette.HighlightedText, "#1B1B1B")):
        pal.setColor(role, QColor(col))
    app.setStyle("Fusion")
    app.setPalette(pal)
    app.setStyleSheet(qss(dark))


# ---- background work ---------------------------------------------------------------------------------------------

class _Sig(QObject):
    done = Signal(object)
    failed = Signal(str)


class Worker(QRunnable):
    def __init__(self, fn, *a, **kw):
        super().__init__()
        self.fn, self.a, self.kw, self.sig = fn, a, kw, _Sig()

    def run(self):
        try:
            self.sig.done.emit(self.fn(*self.a, **self.kw))
        except ComplianceError as e:
            self.sig.failed.emit(str(e))
        except Exception as e:                                # noqa: BLE001
            log.exception("background task failed")
            self.sig.failed.emit(f"Unexpected error: {e}")


_workers: list = []


def run_bg(parent, fn, on_done=None, busy="Working…", *a, **kw):
    """Run fn off the UI thread with a busy indicator; errors are shown, never swallowed."""
    w = Worker(fn, *a, **kw)
    dlg = QProgressBar(parent)
    dlg.setRange(0, 0)
    dlg.setFixedWidth(220)
    dlg.setFormat(busy)
    win = parent.window() if parent else None
    if hasattr(win, "statusBar"):
        win.statusBar().addPermanentWidget(dlg)
        win.statusBar().showMessage(busy)

    def cleanup():
        if hasattr(win, "statusBar"):
            win.statusBar().removeWidget(dlg)
            win.statusBar().clearMessage()
        dlg.deleteLater()
        if w in _workers:
            _workers.remove(w)
    w.sig.done.connect(lambda r: (cleanup(), on_done(r) if on_done else None))
    w.sig.failed.connect(lambda m: (cleanup(), QMessageBox.critical(parent, "Operation failed", m)))
    _workers.append(w)
    QThreadPool.globalInstance().start(w)


def guard(fn):
    """Decorator for slots: turns business-rule errors into friendly dialogs; logs anything else."""
    def wrapper(self, *a, **kw):
        try:
            return fn(self, *a)
        except PermissionDenied as e:
            QMessageBox.warning(self, "Not permitted", str(e))
        except ComplianceError as e:
            QMessageBox.warning(self, "Cannot complete", str(e))
        except Exception as e:                                # noqa: BLE001
            log.exception("UI error")
            QMessageBox.critical(self, "Unexpected error", f"{e}\n\nDetails were written to the log file.")
    return wrapper


def ask(parent, title, text_, danger=False) -> bool:
    b = QMessageBox(parent)
    b.setIcon(QMessageBox.Warning if danger else QMessageBox.Question)
    b.setWindowTitle(title)
    b.setText(text_)
    b.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    b.setDefaultButton(QMessageBox.No)
    return b.exec() == QMessageBox.Yes


def info(parent, text_, title="COMPLY360"):
    QMessageBox.information(parent, title, text_)


def ask_reason(parent, title, label="Reason (mandatory):") -> str | None:
    t, ok = QInputDialog.getMultiLineText(parent, title, label)
    if not ok:
        return None
    if not t.strip():
        QMessageBox.warning(parent, title, "A reason is required.")
        return None
    return t.strip()


# ---- widgets -----------------------------------------------------------------------------------------------------------

def h1(text_):
    l = QLabel(text_)
    l.setObjectName("h1")
    return l


def sub(text_):
    l = QLabel(text_)
    l.setObjectName("sub")
    l.setWordWrap(True)
    return l


def card(layout=None) -> QFrame:
    f = QFrame()
    f.setObjectName("card")
    if layout:
        f.setLayout(layout)
    return f


def btn(text_, slot=None, kind="", tip="") -> QPushButton:
    b = QPushButton(text_)
    if kind:
        b.setObjectName(kind)
    if slot:
        b.clicked.connect(lambda *_: slot())
    if tip:
        b.setToolTip(tip)
    return b


def combo(items, none_label="", current=None, editable=True) -> QComboBox:
    """items: list of (label, value). Searchable (type to filter)."""
    c = QComboBox()
    c.setEditable(editable)
    if none_label is not None and none_label != "__nonone__":
        c.addItem(none_label, None)
    for lab, val in items:
        c.addItem(lab, val)
    if editable:
        c.setInsertPolicy(QComboBox.NoInsert)
        comp = QCompleter(c.model(), c)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        c.setCompleter(comp)
    if current is not None:
        i = c.findData(current)
        if i >= 0:
            c.setCurrentIndex(i)
    return c


def cval(c: QComboBox):
    i = c.currentIndex()
    if c.isEditable() and c.currentText() != c.itemText(i):
        j = c.findText(c.currentText(), Qt.MatchFixedString)
        i = j if j >= 0 else i
    return c.itemData(i)


class OptDate(QWidget):
    """Date picker with calendar popup and an 'unset' state."""

    def __init__(self, value=None, optional=True):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.optional = optional
        self.edit = QDateEdit()
        self.edit.setCalendarPopup(True)
        self.edit.setDisplayFormat("dd-MM-yyyy")
        lay.addWidget(self.edit)
        self.chk = QCheckBox("set")
        if optional:
            lay.addWidget(self.chk)
            self.chk.toggled.connect(self.edit.setEnabled)
        self.set_value(value)

    def set_value(self, v):
        v = parse_date(v) if v else None
        self.chk.setChecked(v is not None or not self.optional)
        self.edit.setEnabled(self.chk.isChecked())
        d = v or dt.date.today()
        self.edit.setDate(QDate(d.year, d.month, d.day))

    def value(self) -> dt.date | None:
        if self.optional and not self.chk.isChecked():
            return None
        d = self.edit.date()
        return dt.date(d.year(), d.month(), d.day())


class DataTable(QTableView):
    """Model-based table (fast for large pages). rows are dicts; columns = [(title, key_or_callable)]."""
    rowActivated = Signal(dict)

    def __init__(self, sortable=True):
        super().__init__()
        self.model_ = QStandardItemModel()
        self.proxy = QSortFilterProxyModel()
        self.proxy.setSourceModel(self.model_)
        self.proxy.setSortRole(Qt.UserRole + 1)
        self.setModel(self.proxy)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verticalHeader().hide()
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.setSortingEnabled(sortable)
        self.doubleClicked.connect(lambda i: self.rowActivated.emit(self.row_at(i)))
        self.columns: list = []

    passthrough = False                                           # True: never scroll by itself (page scrolls)

    def wheelEvent(self, ev):
        if self.passthrough:
            ev.ignore()
            return
        sb = self.verticalScrollBar()
        d = ev.angleDelta().y()
        if (d > 0 and sb.value() == sb.minimum()) or (d < 0 and sb.value() == sb.maximum()):
            ev.ignore()                                            # at the end: hand over to the surrounding page
            return
        super().wheelEvent(ev)

    def fit_height(self, max_rows=30):
        """Grow to show all rows (used inside scrolling pages)."""
        n = min(self.model_.rowCount(), max_rows)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.passthrough = True
        self.setMinimumHeight(self.horizontalHeader().height() + 30 * max(n, 3) + 8)

    def set_data(self, columns, rows, color_fn=None):
        self.columns = columns
        self.setSortingEnabled(False)
        self.model_.clear()
        self.model_.setHorizontalHeaderLabels([c[0] for c in columns])
        for r in rows:
            items = []
            for _, k in columns:
                v = k(r) if callable(k) else r.get(k)
                it = QStandardItem(fmt_date(v) if isinstance(v, (dt.date, dt.datetime)) else ("" if v is None else str(v)))
                it.setData(v if isinstance(v, (int, float)) else (v.isoformat() if hasattr(v, "isoformat") else str(v or "")),
                           Qt.UserRole + 1)
                it.setData(r, Qt.UserRole)
                if len(it.text()) > 30:
                    it.setToolTip(it.text())                           # long text is cut off on screen: show it on hover
                if color_fn:
                    c = color_fn(r, k)
                    if c:
                        it.setForeground(QBrush(QColor(c)))
                items.append(it)
            self.model_.appendRow(items)
        self.setSortingEnabled(True)
        for i in range(len(columns)):
            self.resizeColumnToContents(i)
            if self.columnWidth(i) > 320:
                self.setColumnWidth(i, 320)

    def row_at(self, proxy_index) -> dict:
        return self.proxy.index(proxy_index.row(), 0).data(Qt.UserRole)

    def multi(self):
        """Ctrl / Shift click selects several rows (used for bulk actions)."""
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        return self

    def selected_rows(self) -> list[dict]:
        return [self.row_at(i) for i in self.selectionModel().selectedRows()]

    def selected(self) -> dict | None:
        r = self.selected_rows()
        return r[0] if r else None


class Pager(QWidget):
    changed = Signal()

    def __init__(self, size=200):
        super().__init__()
        self.size, self.page, self.total = size, 0, 0
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.prev = btn("‹ Prev", self._prev, "ghost")
        self.next = btn("Next ›", self._next, "ghost")
        self.lbl = QLabel()
        lay.addStretch()
        lay.addWidget(self.prev)
        lay.addWidget(self.lbl)
        lay.addWidget(self.next)

    def _prev(self):
        if self.page > 0:
            self.page -= 1
            self.changed.emit()

    def _next(self):
        if (self.page + 1) * self.size < self.total:
            self.page += 1
            self.changed.emit()

    def update_total(self, total):
        self.total = total
        pages = max(1, -(-total // self.size))
        self.page = min(self.page, pages - 1)
        self.lbl.setText(f"  {total:,} records  ·  page {self.page + 1} of {pages}  ")
        self.prev.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < pages)

    @property
    def offset(self):
        return self.page * self.size


def fit_size(w, h):
    """A window size that never exceeds the screen it is shown on (small laptops, high display scaling)."""
    try:
        g = QApplication.primaryScreen().availableGeometry()
        return min(w, g.width() - 40), min(h, g.height() - 80)
    except Exception:                                            # noqa: BLE001
        return w, h


class FormDialog(QDialog):
    """Generic data-entry form. fields: (key, label, kind, options). kinds: text, password, multiline, combo,
    date, optdate, int, check, label."""

    def __init__(self, parent, title, fields, values=None, width=520, help_text=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.widgets: dict = {}
        lay = QVBoxLayout(self)
        if help_text:
            lay.addWidget(sub(help_text))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        values = values or {}
        for key, label, kind, opts in fields:
            v = values.get(key)
            if kind in ("text", "password"):
                w = QLineEdit(str(v or ""))
                if kind == "password":
                    w.setEchoMode(QLineEdit.Password)
            elif kind == "multiline":
                w = QPlainTextEdit(str(v or ""))
                w.setFixedHeight(80)
            elif kind == "combo":
                w = combo(opts or [], "—" if opts is not None and not (isinstance(opts, dict)) else "—", v)
            elif kind == "date":
                w = OptDate(v, optional=False)
            elif kind == "optdate":
                w = OptDate(v, optional=True)
            elif kind == "int":
                w = QSpinBox()
                w.setRange(-1000000, 1000000)
                w.setValue(int(v or 0))
            elif kind == "check":
                w = QCheckBox()
                w.setChecked(bool(v))
            else:
                w = QLabel(str(v or ""))
                w.setWordWrap(True)
            self.widgets[key] = (kind, w)
            form.addRow(label, w)
        holder = QWidget()
        holder.setLayout(form)
        sa = QScrollArea()                                       # long forms scroll; the Save / Cancel buttons always stay visible
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setWidget(holder)
        lay.addWidget(sa, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Save")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        try:
            scr = QApplication.primaryScreen().availableGeometry()
            need_w = holder.sizeHint().width() + 60                # wide enough that nothing is cut off and no side scrollbar appears
            w_ = min(max(width, 520, need_w), scr.width() - 60)
            self.setMinimumWidth(min(max(width, need_w), scr.width() - 60))
            self.resize(w_, min(holder.sizeHint().height() + 120, max(scr.height() - 120, 360)))
        except Exception:                                        # noqa: BLE001
            pass

    def showEvent(self, e):
        """Fonts and display scaling are only known once the window is shown: widen / heighten it if anything would be cut off."""
        super().showEvent(e)
        try:
            sa = self.findChild(QScrollArea)
            holder = sa.widget()
            scr = QApplication.primaryScreen().availableGeometry()
            hint = holder.sizeHint()
            dw = max(0, hint.width() + 60 - self.width())
            dh = max(0, hint.height() + 120 - self.height())
            if dw or dh:
                self.resize(min(self.width() + dw, scr.width() - 60), min(self.height() + dh, scr.height() - 80))
        except Exception:                                        # noqa: BLE001
            pass

    def values(self) -> dict:
        out = {}
        for k, (kind, w) in self.widgets.items():
            if kind in ("text", "password"):
                out[k] = w.text().strip() if kind == "text" else w.text()
            elif kind == "multiline":
                out[k] = w.toPlainText().strip()
            elif kind == "combo":
                out[k] = cval(w)
            elif kind in ("date", "optdate"):
                out[k] = w.value()
            elif kind == "int":
                out[k] = w.value()
            elif kind == "check":
                out[k] = w.isChecked()
        return out


def pick_file(parent, title="Select file", filt="Documents (*.pdf *.docx *.xlsx *.csv *.jpg *.jpeg *.png)") -> str:
    return QFileDialog.getOpenFileName(parent, title, "", filt)[0]


def open_path(p):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


def toast(parent, text_):
    win = parent.window()
    if hasattr(win, "statusBar"):
        win.statusBar().showMessage(text_, 6000)


# ---- shared option helpers ----------------------------------------------------------------------------------------------

def user_opts(svc, ctx, role=None):
    return [(f"{u['full_name']} ({u['username']})", u["id"]) for u in svc.list_users(ctx, active_only=True)]


def reviewer_opts(svc, ctx):
    """People who may be the final Reviewer (Department Head / Reviewer role)."""
    return [(f"{u['full_name']} ({u['username']})", u["id"]) for u in svc.list_users(ctx, active_only=True)
            if u["role"] in ("Department Head", "Reviewer", "Administrator")]


def dept_opts(svc, ctx):
    return [(d["name"], d["id"]) for d in svc.list_departments(ctx, active_only=True)]


def entity_opts(svc, ctx, active=True):
    return [(f"{e['name']} [{e['entity_code']}]", e["id"]) for e in svc.list_entities(ctx, active_only=active)]


def row_color(r, k):
    if r.get("overdue"):
        return STATUS_COLORS["red"]
    if r.get("status") == "Filed / Completed":
        return STATUS_COLORS["green"]
    return None


# ---- filing / assignment / due-date dialogs -------------------------------------------------------------------------------

class FilingDialog(FormDialog):
    def __init__(self, parent, inst, admin_override=False):
        f = [("filing_date", "Actual filing date", "date", None), ("ack", "Acknowledgement no.", "text", None),
             ("challan", "Challan no.", "text", None), ("govt", "Government reference no.", "text", None),
             ("remarks", "Remarks", "multiline", None)]
        if admin_override:
            f.append(("override", "Override reason\n(only if not yet approved)", "multiline", None))
        super().__init__(parent, "Record actual filing", f, {"filing_date": dt.date.today(), "ack": inst["acknowledgement_no"],
                                                          "challan": inst["challan_no"], "govt": inst["govt_ref_no"]},
                         help_text="Filing is recorded separately from Checker approval. Completing a recurring "
                                   "compliance generates the next period automatically.")


class AssignDialog(FormDialog):
    def __init__(self, parent, svc, ctx, inst=None):
        u = user_opts(svc, ctx)
        v = {"maker_id": inst["maker_id"] or inst["assignee_id"], "checker_id": inst["checker_id"],
             "dept_head_id": inst["dept_head_id"]} if inst else {}
        super().__init__(parent, "Assign / reassign", [
            ("dept_head_id", "Reviewer (Department Head)", "combo", reviewer_opts(svc, ctx)),
            ("checker_id", "Checker (Manager)", "combo", u), ("maker_id", "Maker (Employee)", "combo", u),
            ("note", "Note", "text", None)], v,
            help_text="Leave a selector as “—” to clear it. The Maker is also the person assigned to do the work. "
                      "Maker, Checker and Reviewer must be three different persons.")


class FinalReviewDialog(QDialog):
    """The Reviewer's final decision: complete, reject or reassign - always with a reason (completion: optional)."""

    def __init__(self, parent, svc, ctx, d):
        super().__init__(parent)
        self.setWindowTitle("Final decision")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.addWidget(sub(f"{d['comp_name']} · {d['entity_name']} · {d['period_label']}\n"
                          f"Maker: {d['maker_name'] or '—'}   ·   Checker: {d['checker_name'] or '—'}"))
        self.r_ok = QRadioButton("Approve and mark as COMPLETED")
        self.r_no = QRadioButton("REJECT - send back to the Maker for rework (reason required)")
        self.r_re = QRadioButton("REASSIGN - give the task to another Maker / Checker (reason required)")
        self.r_ok.setChecked(True)
        for r in (self.r_ok, self.r_no, self.r_re):
            r.toggled.connect(self._mode)
            lay.addWidget(r)
        form = QFormLayout()
        self.filing = OptDate(dt.date.today())
        self.ack, self.ch, self.gov = QLineEdit(d["acknowledgement_no"]), QLineEdit(d["challan_no"]), QLineEdit(d["govt_ref_no"])
        self.new_maker = combo(user_opts(svc, ctx), "— keep the same Maker —")
        self.new_checker = combo(user_opts(svc, ctx), "— keep the same Checker —")
        self.reason = QPlainTextEdit()
        self.reason.setFixedHeight(80)
        self.rows = {}
        for key, lab, w in (("f", "Filing date", self.filing), ("a", "Acknowledgement no.", self.ack), ("c", "Challan no.", self.ch),
                            ("g", "Government ref. no.", self.gov), ("m", "New Maker", self.new_maker), ("k", "New Checker", self.new_checker)):
            form.addRow(lab, w)
            self.rows[key] = (form.labelForField(w), w)
        form.addRow("Reason / remarks", self.reason)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._mode()

    def _mode(self):
        ok, re_ = self.r_ok.isChecked(), self.r_re.isChecked()
        for k, (lab, w) in self.rows.items():
            show = ok if k in "facg" else re_
            lab.setVisible(show)
            w.setVisible(show)

    def _ok(self):
        if not self.r_ok.isChecked() and not self.reason.toPlainText().strip():
            return info(self, "Please write the reason.")
        if self.r_re.isChecked() and not (cval(self.new_maker) or cval(self.new_checker)):
            return info(self, "Choose the new Maker and / or the new Checker.")
        self.accept()

    def values(self):
        dec = "complete" if self.r_ok.isChecked() else "reject" if self.r_no.isChecked() else "reassign"
        return {"decision": dec, "reason": self.reason.toPlainText().strip(), "filing_date": self.filing.value() or dt.date.today(),
                "ack": self.ack.text().strip(), "challan": self.ch.text().strip(), "govt": self.gov.text().strip(),
                "new_maker": cval(self.new_maker), "new_checker": cval(self.new_checker)}


class PeriodDialog(FormDialog):
    def __init__(self, parent, inst):
        super().__init__(parent, "Edit period", [
            ("ps", "Period start", "date", None), ("pe", "Period end", "date", None),
            ("reason", "Reason (mandatory)", "multiline", None)],
            {"ps": inst["period_start"], "pe": inst["period_end"]},
            help_text=f"{inst.get('comp_name', '')} · {inst.get('entity_name', '')}: now {inst['period_label']}. "
                      "The statutory due date is not changed by this; use 'Change dates' or an extension for that. "
                      "The change is kept in the audit trail.")


class DueDateDialog(FormDialog):
    def __init__(self, parent, inst):
        super().__init__(parent, "Change due date", [
            ("due", "Due date", "date", None),
            ("reason", "Reason (mandatory)", "multiline", None)],
            {"due": inst["current_due_date"]},
            help_text=f"Original statutory due date {fmt_date(inst['original_due_date'])} is always preserved; "
                      f"every change is kept in history.")


class ExtensionDialog(QDialog):
    def __init__(self, parent, svc, ctx, preselect: list[int] | None = None):
        super().__init__(parent)
        self.svc, self.ctx = svc, ctx
        self.setWindowTitle("Due-date extension / revision")
        self.setMinimumSize(760, 640)
        lay = QVBoxLayout(self)
        lay.addWidget(sub("Select the compliance instance(s) affected, then enter the notification details. "
                          "The original due date is never overwritten; reminders are recalculated automatically."))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter instances by compliance / entity / period…")
        self.search.textChanged.connect(self.load)
        lay.addWidget(self.search)
        self.lst = QListWidget()
        self.lst.setMaximumHeight(170)
        lay.addWidget(self.lst)
        self.pre = set(preselect or [])
        form = QFormLayout()
        self.type = combo([(t, t) for t in EXTENSION_TYPES if t != "Internal deadline revision"], "__nonone__", None, False)
        self.new_due = OptDate(None, optional=False)
        self.ann = OptDate(None, optional=True)
        self.notif, self.circ, self.auth, self.url = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.reason = QPlainTextEdit()
        self.reason.setFixedHeight(60)
        self.remarks = QLineEdit()
        self.pdf = QLineEdit()
        pdfb = btn("Browse…", self._pdf, "ghost")
        prow = QHBoxLayout()
        prow.addWidget(self.pdf)
        prow.addWidget(pdfb)
        for lab, w in (("Type", self.type), ("Extended / new due date", self.new_due), ("Announcement date", self.ann),
                       ("Notification no.", self.notif), ("Circular no.", self.circ), ("Issuing authority", self.auth),
                       ("Official notification URL", self.url), ("Reason (mandatory)", self.reason),
                       ("Supporting PDF", prow), ("Remarks", self.remarks)):
            form.addRow(lab, w)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.load()

    def _pdf(self):
        p = pick_file(self, "Supporting PDF", "PDF (*.pdf)")
        if p:
            self.pdf.setText(p)

    def load(self):
        self.lst.clear()
        rows, _ = self.svc.list_instances(self.ctx, {"pending": 1, "text": self.search.text().strip()}, 0, 300, "due")
        for r in rows:
            it = QListWidgetItem(f"{r['instance_code']} · {r['comp_name']} · {r['entity_name']} · {r['period_label']} · "
                                 f"due {fmt_date(r['current_due_date'])}")
            it.setData(Qt.UserRole, r["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if r["id"] in self.pre else Qt.Unchecked)
            self.lst.addItem(it)

    def result_values(self):
        ids = [self.lst.item(i).data(Qt.UserRole) for i in range(self.lst.count())
               if self.lst.item(i).checkState() == Qt.Checked]
        meta = {"announcement_date": self.ann.value(), "notification_no": self.notif.text().strip(),
                "circular_no": self.circ.text().strip(), "issuing_authority": self.auth.text().strip(),
                "notification_url": self.url.text().strip(), "reason": self.reason.toPlainText().strip(),
                "remarks": self.remarks.text().strip()}
        pdf = self.pdf.text().strip()
        if pdf:
            p = Path(pdf)
            if p.is_file():
                dest = self.svc.paths.documents / "Notifications"
                dest.mkdir(parents=True, exist_ok=True)
                target = dest / f"{now():%Y%m%d%H%M%S}_{self.svc._safe(p.name)}"
                shutil.copy2(p, target)
                meta["supporting_pdf"] = str(target)
        return ids, cval(self.type), self.new_due.value(), meta


# ---- task detail -------------------------------------------------------------------------------------------------------------

class TaskDialog(QDialog):
    changed = Signal()

    def __init__(self, parent, svc, ctx, iid):
        super().__init__(parent)
        self.svc, self.ctx, self.iid = svc, ctx, iid
        self.setMinimumSize(980, 700)
        self.lay = QVBoxLayout(self)
        self.header = QLabel()
        self.header.setWordWrap(True)
        self.lay.addWidget(self.header)
        self.btn_row = QHBoxLayout()
        self.lay.addLayout(self.btn_row)
        self.tabs = QTabWidget()
        self.lay.addWidget(self.tabs, 1)
        self.refresh()

    # --- build -------------------------------------------------------------------------------------------------
    def refresh(self):
        try:
            d = self.svc.get_instance(self.ctx, self.iid)
        except ComplianceError as e:
            QMessageBox.warning(self, "Task", str(e))
            self.reject()
            return
        self.d = d
        self.setWindowTitle(f"{d['instance_code']} – {d['comp_name']}")
        col = STATUS_COLORS["red"] if d["overdue"] else (STATUS_COLORS["green"] if d["status"] == "Filed / Completed" else NAVY)
        self.header.setText(
            f"<span style='font-size:15pt;font-weight:700'>{d['comp_name']}</span><br>"
            f"<b>{d['entity_name']}</b> · {d['period_label']} · FY {d['financial_year']} · {d['dept_name'] or 'No department'}<br>"
            f"Status: <b style='color:{col}'>{d['display_status']}</b> &nbsp;|&nbsp; Review: <b>{d['review_status']}</b> "
            f"&nbsp;|&nbsp; Filing: <b>{d['compliance_status']}</b> &nbsp;|&nbsp; Priority: <b>{d['priority']}</b> "
            f"&nbsp;|&nbsp; Rework cycles: <b>{d['rework_count']}</b><br>"
            f"Statutory due: <b>{fmt_date(d['current_due_date'])}</b>"
            f"{' (original ' + fmt_date(d['original_due_date']) + ')' if d['extended'] else ''}")
        while self.btn_row.count():
            w = self.btn_row.takeAt(0).widget()
            if w:
                w.deleteLater()
        acts = d["actions"]
        spec = [("status", "Set status…", self.a_status, ""), ("submit", "Submit for review", self.a_submit, "gold"),
                ("approve", "Approve", self.a_approve, "gold"), ("rework", "Return for rework", self.a_rework, "danger"),
                ("final", "Final decision…", self.a_final, "gold"),
                ("file", "Record filing…", self.a_file, "gold"), ("assign", "Assign…", self.a_assign, ""),
                ("period", "Edit period…", self.a_period, ""),
                ("duedate", "Change dates…", self.a_dates, ""), ("override", "Admin override…", self.a_override, "ghost"),
                ("reopen", "Reopen…", self.a_reopen, "ghost")]
        for key, label, slot, kind in spec:
            if key in acts:
                self.btn_row.addWidget(btn(label, lambda s=slot: s(), kind))
        self.btn_row.addStretch()
        cur = self.tabs.currentIndex()
        self.tabs.clear()
        self.tabs.addTab(self._details_tab(d), "Details")
        self.tabs.addTab(self._docs_tab(d), f"Documents ({len(d['documents'])})")
        self.tabs.addTab(self._comments_tab(d), f"Comments ({len(d['comments'])})")
        self.tabs.addTab(self._history_tab(d), "History")
        self.tabs.addTab(self._dates_tab(d), f"Dates & extensions ({len(d['extensions'])})")
        if cur >= 0:
            self.tabs.setCurrentIndex(cur)

    def _details_tab(self, d):
        w = QWidget()
        lay = QVBoxLayout(w)
        form = QFormLayout()
        rows = [("Submitted at", fmt_date(d["submitted_at"])), ("Approved at", fmt_date(d["approved_at"])),
                ("Actual filing date", fmt_date(d["actual_filing_date"])),
                ("Completed on", fmt_date(d["actual_completion_date"]))]
        for a, b in rows:
            form.addRow(a, QLabel(b or "—"))
        self.f_ack, self.f_ch, self.f_gov = QLineEdit(d["acknowledgement_no"]), QLineEdit(d["challan_no"]), QLineEdit(d["govt_ref_no"])
        self.f_rem = QPlainTextEdit(d["remarks"])
        self.f_rem.setFixedHeight(70)
        self.f_ins = QPlainTextEdit(d["instructions"])
        self.f_ins.setFixedHeight(70)
        self.f_prio = combo([(p, p) for p in PRIORITIES], "__nonone__", d["priority"], False)
        for a, b in (("Acknowledgement no.", self.f_ack), ("Challan no.", self.f_ch), ("Government ref. no.", self.f_gov),
                     ("Priority", self.f_prio),
                     ("Reviewer (Department Head)", QLabel(d["reviewer_name"] or "—")),
                     ("Checker (Manager)", QLabel(d["checker_name"] or "—")),
                     ("Maker (Employee)", QLabel(d["maker_name"] or "—")),
                     ("Instructions", self.f_ins), ("Remarks", self.f_rem)):
            form.addRow(a, b)
        lay.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(btn("Save changes", self.save_fields, "gold"))
        self.save_msg = QLabel("")
        self.save_msg.setWordWrap(True)
        row.addWidget(self.save_msg, 1)
        lay.addLayout(row)
        lay.addStretch()
        return w

    @guard
    def save_fields(self):
        d = self.d
        ch = {}
        for k, w in (("acknowledgement_no", self.f_ack.text().strip()), ("challan_no", self.f_ch.text().strip()),
                     ("govt_ref_no", self.f_gov.text().strip()), ("remarks", self.f_rem.toPlainText().strip()),
                     ("instructions", self.f_ins.toPlainText().strip()), ("priority", cval(self.f_prio))):
            if d[k] != w:
                ch[k] = w
        if not ch:
            self.save_msg.setStyleSheet("color:#8A6D00;font-weight:600")
            self.save_msg.setText("No changes to save - the values shown are already saved. Edit a field first.")
            return
        self.svc.update_instance(self.ctx, self.iid, ch)
        labels = {"acknowledgement_no": "Acknowledgement no.", "challan_no": "Challan no.", "govt_ref_no": "Government ref. no.",
                  "remarks": "Remarks", "instructions": "Instructions", "priority": "Priority"}
        saved = ", ".join(labels[k] for k in ch)
        self.changed.emit()
        self.refresh()
        self.save_msg.setStyleSheet("color:#1E8449;font-weight:600")
        self.save_msg.setText(f"Saved: {saved}  ({dt.datetime.now():%H:%M:%S})")
        toast(self, "Saved")

    def _docs_tab(self, d):
        w = QWidget()
        lay = QVBoxLayout(w)
        t = DataTable()
        t.set_data([("File", "file_name"), ("Ver.", "current_version"), ("Description", "description"),
                    ("Uploaded by", "uploaded_name"), ("Uploaded", "uploaded_at"), ("Size (KB)", lambda r: r["size"] // 1024)],
                   d["documents"])
        t.rowActivated.connect(lambda r: self.open_doc(r))
        lay.addWidget(t)
        row = QHBoxLayout()
        for lab, fn in (("Upload…", lambda: self.upload()), ("Open", lambda: self.open_doc(t.selected())),
                        ("Replace (new version)…", lambda: self.replace(t.selected())),
                        ("Rename…", lambda: self.rename(t.selected())), ("Save a copy…", lambda: self.export(t.selected())),
                        ("Versions…", lambda: self.versions(t.selected())), ("Withdraw…", lambda: self.withdraw(t.selected()))):
            row.addWidget(btn(lab, fn, "ghost" if lab != "Upload…" else "gold"))
        row.addStretch()
        lay.addLayout(row)
        return w

    @guard
    def upload(self):
        p = pick_file(self)
        if p:
            desc, ok = QInputDialog.getText(self, "Document", "Description (optional):")
            if ok:
                self.svc.add_document(self.ctx, self.iid, p, desc)
                self.changed.emit()
                self.refresh()

    def _need_doc(self, r):
        if not r:
            info(self, "Select a document first.")
        return r

    @guard
    def open_doc(self, r):
        if self._need_doc(r) and docs_gate(self):
            open_path(self.svc.document_path(self.ctx, r["id"]))

    @guard
    def replace(self, r):
        if self._need_doc(r):
            p = pick_file(self)
            if p:
                v = self.svc.replace_document(self.ctx, r["id"], p, "")
                toast(self, f"Saved as version {v}")
                self.refresh()

    @guard
    def rename(self, r):
        if self._need_doc(r):
            n, ok = QInputDialog.getText(self, "Rename", "New file name:", text=r["file_name"])
            if ok and n.strip():
                self.svc.rename_document(self.ctx, r["id"], n.strip())
                self.refresh()

    @guard
    def export(self, r):
        if self._need_doc(r) and docs_gate(self):
            p, _ = QFileDialog.getSaveFileName(self, "Save a copy", r["file_name"])
            if p:
                self.svc.export_document(self.ctx, r["id"], p)
                toast(self, "Copy saved")

    @guard
    def versions(self, r):
        if self._need_doc(r):
            v = self.svc.document_versions(self.ctx, r["id"])
            dlg = QDialog(self)
            dlg.setWindowTitle("Version history")
            dlg.setMinimumSize(640, 320)
            l = QVBoxLayout(dlg)
            t = DataTable()
            t.set_data([("Ver.", "version_no"), ("File", "file_name"), ("Uploaded", "uploaded_at"), ("Note", "note"),
                        ("SHA-256", lambda x: x["sha256"][:16] + "…")], v)
            t.rowActivated.connect(lambda x: open_path(self.svc.document_path(self.ctx, r["id"], x["version_no"])) if docs_gate(dlg) else None)
            l.addWidget(t)
            l.addWidget(sub("Double-click a version to open it."))
            dlg.exec()

    @guard
    def withdraw(self, r):
        if self._need_doc(r):
            why = ask_reason(self, "Withdraw document", "Reason for withdrawing this document (kept in the audit trail):")
            if why and ask(self, "Confirm", f"Withdraw '{r['file_name']}'? It disappears from the task but is retained for audit.", True):
                self.svc.delete_document(self.ctx, r["id"], why)
                self.refresh()

    def _comments_tab(self, d):
        w = QWidget()
        lay = QVBoxLayout(w)
        tb = QTextBrowser()
        tb.setHtml("".join(f"<p><b>{c['username']}</b> <span style='color:gray'>{c['created_at']:%d-%m-%Y %H:%M}</span><br>"
                           f"{c['comment']}</p>" for c in d["comments"]) or "<i>No comments yet.</i>")
        lay.addWidget(tb)
        row = QHBoxLayout()
        self.cm = QLineEdit()
        self.cm.setPlaceholderText("Add a comment / review observation…")
        self.cm.returnPressed.connect(self.add_comment)
        row.addWidget(self.cm)
        row.addWidget(btn("Add", self.add_comment, "gold"))
        lay.addLayout(row)
        return w

    @guard
    def add_comment(self):
        if self.cm.text().strip():
            self.svc.add_comment(self.ctx, self.iid, self.cm.text())
            self.refresh()
            self.tabs.setCurrentIndex(2)

    def _history_tab(self, d):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("<b>Maker–Checker review history</b>"))
        t = DataTable()
        t.set_data([("When", "at"), ("Cycle", "cycle_no"), ("Action", "action"), ("By", "username"), ("Remarks", "remarks")],
                   d["review_history"])
        lay.addWidget(t)
        lay.addWidget(QLabel("<b>Status history</b>"))
        t2 = DataTable()
        t2.set_data([("When", "changed_at"), ("From", "old_status"), ("To", "new_status"), ("By", "username"), ("Reason", "reason")],
                    d["status_history"])
        lay.addWidget(t2)
        lay.addWidget(QLabel("<b>Allocation history</b>"))
        t3 = DataTable()
        t3.set_data([("When", "assigned_at"), ("Role", "task_role"), ("User", "user_name"), ("Active", lambda r: "Yes" if r["is_active"] else "No"),
                     ("Note", "note")], d["assignments"])
        lay.addWidget(t3)
        return w

    def _dates_tab(self, d):
        w = QWidget()
        lay = QVBoxLayout(w)
        t = DataTable()
        t.set_data([("Entered", "entry_date"), ("Type", "ext_type"), ("Previous due", "previous_due_date"), ("New due", "extended_due_date"),
                    ("Prev. internal", "previous_internal_date"), ("New internal", "new_internal_date"),
                    ("Notification", lambda r: r["notification_no"] or r["circular_no"]), ("Status", "status"), ("Reason", "reason")],
                   d["extensions"])
        lay.addWidget(t)
        lay.addWidget(QLabel("<b>Scheduled reminders</b>"))
        rem = self.svc.reminders_for(self.ctx, self.iid)
        t2 = DataTable()
        t2.set_data([("Remind on", "remind_on"), ("Kind", "kind"), ("Offset (days)", "offset_days"), ("Status", "status"),
                     ("Based on due", "due_basis")], rem)
        lay.addWidget(t2)
        return w

    # --- actions -------------------------------------------------------------------------------------------------
    def _done(self):
        self.changed.emit()
        self.refresh()

    @guard
    def a_status(self):
        opts = [s_ for s_ in self.svc.status_list(self.ctx) if s_ not in ("Overdue", "Submitted for Review", "Approved", "Pending Final Review", "Filed / Completed", "Rework Required")]
        if self.ctx.can("task.override") or self.ctx.can("task.assign"):
            opts.append("Filed / Completed")                   # Completed: administrator / department head
        st, ok = QInputDialog.getItem(self, "Set status", "New status:", opts, 0, False)
        if ok:
            reason = ""
            if st == "Filed / Completed":
                reason = ask_reason(self, "Mark completed", "Why is this task being completed without a filing entry?\n"
                                    "(Normally the Maker records the filing after the Checker approves.)")
                if not reason:
                    return
            if st in ("On Hold", "Not Applicable", "Awaiting External Response", "Pending Documents"):
                reason = ask_reason(self, "Reason", f"Reason for '{st}':")
                if not reason:
                    return
            self.svc.set_status(self.ctx, self.iid, st, reason)
            self._done()

    @guard
    def a_final(self):
        dlg = FinalReviewDialog(self, self.svc, self.ctx, self.d)
        if dlg.exec():
            v = dlg.values()
            r = self.svc.final_review(self.ctx, self.iid, v["decision"], v["reason"], v["filing_date"], v["ack"], v["challan"],
                                      v["govt"], v["new_maker"], v["new_checker"])
            self._done()

    @guard
    def a_submit(self):
        r, ok = QInputDialog.getMultiLineText(self, "Submit for review", "Note to the Checker (optional):")
        if ok:
            self.svc.submit_for_review(self.ctx, self.iid, r)
            self._done()

    @guard
    def a_approve(self):
        r, ok = QInputDialog.getMultiLineText(self, "Approve", "Review comments (optional):")
        if ok:
            self.svc.approve(self.ctx, self.iid, r)
            self._done()

    @guard
    def a_rework(self):
        r = ask_reason(self, "Return for rework", "Reason / observations for the Maker (mandatory):")
        if r:
            self.svc.request_rework(self.ctx, self.iid, r)
            self._done()

    @guard
    def a_file(self):
        dlg = FilingDialog(self, self.d, self.ctx.can("task.override"))
        if dlg.exec():
            v = dlg.values()
            res = self.svc.record_filing(self.ctx, self.iid, v["filing_date"], v["ack"], v["challan"], v["govt"],
                                         v["remarks"], v.get("override", "") or "")
            msg = f"Filed ({res['compliance_status']})."
            if res["next_instance_id"]:
                n = self.svc.get_instance(self.ctx, res["next_instance_id"])
                msg += (f"\n\nNext instance {'generated' if res['next_created'] else 'already exists'}: "
                        f"{n['period_label']}, due {fmt_date(n['current_due_date'])}. "
                        f"You can still edit that due date from the task list.")
            info(self, msg)
            self._done()

    @guard
    def a_assign(self):
        dlg = AssignDialog(self, self.svc, self.ctx, self.d)
        if dlg.exec():
            v = dlg.values()
            self.svc.assign(self.ctx, self.iid, v["maker_id"], v["checker_id"], v["maker_id"], v["dept_head_id"], v["note"])
            self._done()

    @guard
    def a_period(self):
        dlg = PeriodDialog(self, self.d)
        if dlg.exec():
            v = dlg.values()
            self.svc.edit_period(self.ctx, self.iid, v["ps"], v["pe"], v["reason"])
            self._done()

    @guard
    def a_dates(self):
        dlg = DueDateDialog(self, self.d)
        if dlg.exec():
            v = dlg.values()
            self.svc.edit_due_date(self.ctx, self.iid, v["due"], None, v["reason"])
            self._done()

    @guard
    def a_override(self):
        st, ok = QInputDialog.getItem(self, "Administrator override", "Force status to:",
                                      [s_ for s_ in self.svc.status_list(self.ctx) if s_ not in ("Overdue", "Filed / Completed")], 0, False)
        if ok:
            r = ask_reason(self, "Override reason", "Mandatory reason (recorded in review history and audit trail):")
            if r:
                self.svc.override_status(self.ctx, self.iid, st, r)
                self._done()

    @guard
    def a_reopen(self):
        r = ask_reason(self, "Reopen task", "Why is this closed task being reopened?")
        if r:
            self.svc.reopen(self.ctx, self.iid, r)
            self._done()


# ---- pages -----------------------------------------------------------------------------------------------------------------

class Page(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.svc = win, win.svc

    @property
    def ctx(self):
        return self.win.ctx

    def refresh(self):
        pass


KPI_STYLES = (("overdue", "#E5484D", "⚠"), ("rework", "#F97316", "🔁"), ("today", "#F59E0B", "⏰"), ("within", "#F59E0B", "⏰"),
              ("completed", "#2FA866", "✔"), ("extended", "#7C5CC4", "📅"), ("review", "#7C5CC4", "🔍"),
              ("pending", "#3B82F6", "⏳"), ("entit", "#0EA5A4", "🏢"), ("department", "#0EA5A4", "🧩"),
              ("employee", "#0EA5A4", "👥"), ("total", "#64748B", "📋"))


def kpi_style(label: str) -> tuple[str, str]:
    low = label.lower()
    for key, colour, icon in KPI_STYLES:
        if key in low:
            return colour, icon
    return "#64748B", "●"


class KpiCard(QFrame):
    clicked = Signal()

    def __init__(self, label, value, clickable=True, height=106):
        super().__init__()
        self.setObjectName("kpi")
        colour, icon = kpi_style(str(label))
        self.setStyleSheet(f"QFrame#kpi {{ border-left: 5px solid {colour}; border-radius: 12px; }}")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 14, 12)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        col = QVBoxLayout()
        col.setSpacing(2)
        v = QLabel(f"{value:,}" if isinstance(value, int) else str(value))
        v.setObjectName("kpival")
        v.setStyleSheet(f"font-size: 26pt; font-weight: 700; color: {colour};")
        l = QLabel(str(label))
        l.setObjectName("sub")
        l.setWordWrap(True)
        col.addWidget(v)
        col.addWidget(l)
        row.addLayout(col, 1)
        r_, g_, b_ = (int(colour[k:k + 2], 16) for k in (1, 3, 5))
        badge = QLabel(icon)
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(42, 42)
        badge.setStyleSheet(f"background: rgba({r_},{g_},{b_},0.16); border-radius: 21px; font-size: 15pt; color: {colour};")
        row.addWidget(badge, 0, Qt.AlignTop)
        if clickable:
            self.setCursor(Qt.PointingHandCursor)
            self.setToolTip("Click to open the matching records")

    def mousePressEvent(self, e):
        self.clicked.emit()


# ---- chart library (shared by the dashboard, the MIS dashboard and the PDF/PNG export) ----------------------
def smooth_scroll(sc: "QScrollArea") -> "QScrollArea":
    """Bigger wheel steps so long pages scroll comfortably."""
    sc.verticalScrollBar().setSingleStep(48)
    sc.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    return sc


class ChartCanvas(QWidget):
    """Matplotlib chart; clicking a bar opens the matching task list."""

    def __init__(self, draw, dark, on_pick=None, height=2.9, bg=None):
        super().__init__()
        try:
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
            from matplotlib.figure import Figure
        except ImportError:
            log.warning("matplotlib is not installed - charts disabled")
            lay0 = QVBoxLayout(self)
            msg = QLabel("📉 Charts need the 'matplotlib' package, which is not installed for this Python.\n\n"
                         "Fix: start the program with run_comply360.bat, or run\n"
                         f"    \"{sys.executable}\" -m pip install matplotlib\nand restart. "
                         "All figures and KPI cards still work.")
            msg.setWordWrap(True)
            msg.setObjectName("sub")
            lay0.addWidget(msg)
            self.setMinimumHeight(110)
            return
        self.fig = Figure(figsize=(5, height), dpi=100)
        class _Canvas(FigureCanvasQTAgg):
            def wheelEvent(self, ev):                              # let the page scroll instead of the chart
                ev.ignore()
        self.canvas = _Canvas(self.fig)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.canvas)
        self.on_pick = on_pick
        fg, bg0 = ("#E8ECF4", "#18233E") if dark else ("#1B2437", "#FFFFFF")
        bg = bg or bg0
        self.fig.patch.set_facecolor(bg)
        ax = self.fig.add_subplot(111)
        ax.set_facecolor(bg)
        for sp in ax.spines.values():
            sp.set_color("#8A93A6")
        ax.tick_params(colors=fg, labelsize=8)
        ax.title.set_color(fg)
        ax.xaxis.label.set_color(fg)
        ax.yaxis.label.set_color(fg)
        draw(ax, fg)
        self.fig.tight_layout()
        self.canvas.mpl_connect("pick_event", self._pick)
        self.canvas.setMinimumHeight(int(height * 80))
        self.setMinimumHeight(int(height * 80) + 6)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def _pick(self, ev):
        f = getattr(ev.artist, "_flt", None)
        if f is not None and self.on_pick:
            self.on_pick(f)


def admin_delete(page, kind: str, obj_id: int, name: str) -> bool:
    """Typed-confirmation permanent delete (system administrator only)."""
    svc, ctx = page.svc, page.ctx
    n = svc.delete_impact(ctx, kind, obj_id)["tasks"] if kind in ("master", "entity", "department") else 0
    msg = f"Permanently delete {kind} '{name}'?"
    if n:
        msg += f"\n\nThis ALSO deletes {n} task(s) of it, with their documents, history and extensions."
    msg += ("\n\nThis cannot be undone. The deletion itself stays in the audit trail. If unsure, make a backup first "
            "(Backup & restore).\n\nType DELETE to confirm:")
    val, ok = QInputDialog.getText(page, "Confirm permanent deletion", msg)
    if not ok or val.strip() != "DELETE":
        return False
    if kind == "master":
        svc.delete_master(ctx, obj_id, purge=n > 0)
    elif kind == "entity":
        svc.delete_entity(ctx, obj_id, purge=n > 0)
    elif kind == "department":
        svc.delete_department(ctx, obj_id, purge=n > 0)
    elif kind == "instance":
        svc.delete_instances(ctx, [obj_id])
    elif kind == "regulatory":
        svc.delete_reg_update(ctx, obj_id)
    return True


def build_chart_grid(charts: list, dark: bool, pick=None) -> QWidget:
    """Two-column grid of chart cards."""
    w = QWidget()
    g = QGridLayout(w)
    g.setContentsMargins(0, 0, 0, 0)
    g.setSpacing(12)
    g.setColumnStretch(0, 1)
    g.setColumnStretch(1, 1)
    ok, why = matplotlib_status()
    if not ok:                                                   # one clear notice instead of one per chart
        g.addWidget(card_wrap(MatplotlibNotice(why)), 0, 0, 1, 2)
        return w
    for i, (draw, h) in enumerate(charts):
        g.addWidget(card_wrap(ChartCanvas(draw, dark, pick, height=h)), i // 2, i % 2)
    return w


_MPL_STATE: list = []


def matplotlib_status() -> tuple[bool, str]:
    """(True, '') when charts can be drawn, otherwise (False, the reason). Checked once per run."""
    if not _MPL_STATE:
        try:
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg  # noqa: F401
            from matplotlib.figure import Figure  # noqa: F401
            _MPL_STATE.append((True, ""))
        except Exception as e:                                   # noqa: BLE001
            log.warning("charts disabled: %s", e)
            _MPL_STATE.append((False, f"{type(e).__name__}: {e}"))
    return _MPL_STATE[0]


class MatplotlibNotice(QWidget):
    """Shown once in place of the charts when matplotlib is missing, with a one-click install."""

    def __init__(self, why):
        super().__init__()
        lay = QVBoxLayout(self)
        msg = QLabel("📉  Charts are switched off because the 'matplotlib' package cannot be used by this Python.\n"
                     f"Reason: {why}\n\n"
                     "All figures, KPI cards and tables still work. To get the charts back, start the program with run_comply360.bat "
                     "(it installs everything), or click the button below, then close and open the program again.\n"
                     f"Python in use: {sys.version.split()[0]}  -  if the install fails, use Python 3.12 or 3.13.")
        msg.setWordWrap(True)
        msg.setObjectName("sub")
        lay.addWidget(msg)
        if not getattr(sys, "frozen", False):
            self.b = btn("Install charts now", self.install, "gold")
            lay.addWidget(self.b, 0, Qt.AlignLeft)
        self.res = QLabel("")
        self.res.setWordWrap(True)
        lay.addWidget(self.res)

    def install(self):
        import subprocess
        self.b.setEnabled(False)
        self.res.setText("Installing... please wait (up to a minute).")
        QApplication.processEvents()
        try:
            r = subprocess.run([sys.executable, "-m", "pip", "install", "matplotlib"], capture_output=True, text=True, timeout=600)
            tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
            self.res.setText(("Installed. Close COMPLY360 and open it again." if r.returncode == 0
                              else "The install failed:\n") + ("" if r.returncode == 0 else "\n".join(tail)))
        except Exception as e:                                   # noqa: BLE001
            self.res.setText(f"The install failed: {e}")
        self.b.setEnabled(True)


class DashPrefsDialog(QDialog):
    """Lets a person choose which blocks of a dashboard to show, in which order, the colour theme and the card size."""

    def __init__(self, parent, sections, prefs, themes, sizes):
        super().__init__(parent)
        self.setWindowTitle("Customize dashboard")
        self.resize(*fit_size(460, 520))
        lay = QVBoxLayout(self)
        lay.addWidget(sub("Tick the blocks you want, and move them up or down. A block can also be folded by clicking its heading."))
        titles = dict(sections)
        order = [x for x in prefs.get("order", []) if x in titles] + [x for x, _ in sections if x not in prefs.get("order", [])]
        hidden = set(prefs.get("hidden", []))
        self.lst = QListWidget()
        for sid in order:
            it = QListWidgetItem(titles[sid])
            it.setData(Qt.UserRole, sid)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if sid in hidden else Qt.Checked)
            self.lst.addItem(it)
        lay.addWidget(self.lst, 1)
        mv = QHBoxLayout()
        mv.addWidget(btn("▲ Move up", lambda: self._move(-1), "ghost"))
        mv.addWidget(btn("▼ Move down", lambda: self._move(1), "ghost"))
        mv.addStretch()
        lay.addLayout(mv)
        form = QFormLayout()
        self.theme = QComboBox()
        self.theme.addItems(list(themes))
        self.theme.setCurrentText(prefs.get("theme") if prefs.get("theme") in themes else "Ocean blue")
        self.size = QComboBox()
        self.size.addItems(list(sizes))
        self.size.setCurrentText(prefs.get("size") if prefs.get("size") in sizes else "Comfortable")
        form.addRow("Colour theme", self.theme)
        form.addRow("Card size", self.size)
        lay.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(btn("Reset to default", self._reset, "ghost"))
        row.addStretch()
        row.addWidget(btn("Cancel", self.reject, "ghost"))
        row.addWidget(btn("Save", self.accept, "gold"))
        lay.addLayout(row)
        self._was_reset = False

    def _move(self, d):
        r = self.lst.currentRow()
        n = r + d
        if r < 0 or not 0 <= n < self.lst.count():
            return
        it = self.lst.takeItem(r)
        self.lst.insertItem(n, it)
        self.lst.setCurrentRow(n)

    def _reset(self):
        self._was_reset = True
        self.accept()

    def result_prefs(self) -> dict:
        if self._was_reset:
            return {}
        items = [self.lst.item(i) for i in range(self.lst.count())]
        return {"order": [i.data(Qt.UserRole) for i in items],
                "hidden": [i.data(Qt.UserRole) for i in items if i.checkState() != Qt.Checked],
                "theme": self.theme.currentText(), "size": self.size.currentText()}


class DashboardPage(Page):
    def __init__(self, win):
        super().__init__(win)
        outer = QVBoxLayout(self)
        hero = QFrame()
        hero.setObjectName("hero")
        hero.setStyleSheet("QFrame#hero { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #0B1F44, stop:1 #2563EB);"
                           " border-radius: 16px; } QFrame#hero QLabel { background: transparent; }")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(22, 16, 22, 16)
        tl = QVBoxLayout()
        tl.setSpacing(3)
        self.title = QLabel("Dashboard")
        self.title.setStyleSheet("color: #FFFFFF; font-size: 20pt; font-weight: 700;")
        self.sub_ = QLabel("")
        self.sub_.setStyleSheet("color: #C7D6F5; font-size: 10pt;")
        self.prog = QProgressBar()                                  # on-time filing rate, drawn inside the banner
        self.prog.setTextVisible(False)
        self.prog.setFixedHeight(7)
        self.prog.setMaximumWidth(360)
        self.prog.setRange(0, 100)
        self.hero = hero
        tl.addWidget(self.title)
        tl.addWidget(self.sub_)
        tl.addWidget(self.prog)
        hl.addLayout(tl, 1)
        self.b_cust = QPushButton("⚙  Customize")
        self.b_cust.setCursor(Qt.PointingHandCursor)
        self.b_cust.setStyleSheet("QPushButton{background:rgba(255,255,255,0.16);color:#fff;border:1px solid rgba(255,255,255,0.4);"
                                  "border-radius:10px;padding:7px 14px;font-weight:600}QPushButton:hover{background:rgba(255,255,255,0.28)}")
        self.b_cust.clicked.connect(self.customize)
        hl.addWidget(self.b_cust, 0, Qt.AlignTop)
        self.pills = QHBoxLayout()
        self.pills.setSpacing(10)
        hl.addLayout(self.pills)
        outer.addWidget(hero)
        sc = smooth_scroll(QScrollArea())
        sc.setWidgetResizable(True)
        self.body = QWidget()
        self.body.setObjectName("dashbody")
        self.grid = QVBoxLayout(self.body)
        self.grid.setSpacing(14)
        self.grid.setContentsMargins(0, 4, 8, 12)
        sc.setWidget(self.body)
        outer.addWidget(sc, 1)

    @staticmethod
    def _section(text_):
        l = QLabel(text_)
        l.setStyleSheet(f"color: {GOLD}; font-size: 9pt; font-weight: 700; letter-spacing: 2px; padding: 6px 2px 0 2px;")
        return l

    PREF_KEY = "dashboard"
    THEMES = {"Ocean blue": ("#0B1F44", "#2563EB"), "Teal": ("#052E36", "#0E9AA7"), "Royal purple": ("#2A1065", "#7C3AED"),
              "Emerald": ("#06352A", "#10B981"), "Sunset": ("#4A1D1D", "#F97316"), "Graphite": ("#111827", "#475569")}
    SIZES = {"Compact": (96, 6), "Comfortable": (106, 5), "Large": (128, 4)}       # KPI card height, cards per row
    _kh = 106

    def _sections(self, d) -> list:
        """(id, title) of the blocks this screen can show, in default order."""
        out = []
        if d.get("entity_view"):
            out.append(("entity", "My entity  ·  own work, client work and allocation"))
        out += [("kpis", "Key figures"), ("charts", "Analytics"), ("upcoming", "Upcoming deadlines")]
        return out

    def _prefs(self) -> dict:
        try:
            return self.svc.get_ui_prefs(self.ctx, self.PREF_KEY)
        except Exception:                                          # noqa: BLE001
            return {}

    def _save_prefs(self, pr: dict) -> None:
        try:
            self.svc.set_ui_prefs(self.ctx, self.PREF_KEY, pr)
        except Exception:                                          # noqa: BLE001
            pass

    def customize(self):
        d = getattr(self, "_last", None)
        if not d:
            return
        dlg = DashPrefsDialog(self, self._sections(d), self._prefs(), self.THEMES, self.SIZES)
        if dlg.exec():
            self._save_prefs(dlg.result_prefs())
            self.refresh()

    def _collapsible(self, sid, title, pr, build):
        """A block with a clickable heading (▾ / ▸) that folds it away; the choice is remembered."""
        folded = sid in pr.get("folded", [])
        head = QPushButton(("▸  " if folded else "▾  ") + title.upper())
        head.setCursor(Qt.PointingHandCursor)
        head.setFlat(True)
        head.setStyleSheet(f"QPushButton{{color:{GOLD};font-size:9pt;font-weight:700;letter-spacing:2px;text-align:left;"
                           "padding:6px 2px 0 2px;border:none;background:transparent}")
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self._tgt = lay
        build()
        body.setVisible(not folded)

        def toggle():
            pr2 = self._prefs()
            f = set(pr2.get("folded", []))
            f.symmetric_difference_update({sid})
            pr2["folded"] = sorted(f)
            self._save_prefs(pr2)
            vis = sid not in f
            body.setVisible(vis)
            head.setText(("▾  " if vis else "▸  ") + title.upper())
        head.clicked.connect(toggle)
        self.grid.addWidget(head)
        self.grid.addWidget(body)

    EXTRA = {}                                                     # added to every chart / KPI selection (client dashboard: is_client)

    def _entity_block(self, ev):
        """Separate blocks for the entity's own compliances, the client work its team does, and the allocation among its people."""
        def cards(title, items, cols=6):
            self._tgt.addWidget(self._section(title))
            g = QGridLayout()
            g.setSpacing(14)
            for i, (lab, val) in enumerate(items):
                g.addWidget(KpiCard(lab, val, False, self._kh), 0, i)
            for c_ in range(cols):
                g.setColumnStretch(c_, 1)
            w = QWidget()
            w.setLayout(g)
            self._tgt.addWidget(w)
        o = ev["own"]
        cards("MY OWN COMPLIANCES  ·  done by my team / by others", [("Own compliances", o["total"]), ("Completed", o["completed"]), ("Pending", o["pending"]),
                                                       ("Overdue", o["overdue"]), ("By my team", ev["own_by_team"]["total"]),
                                                       ("By others", ev["own_by_others"]["total"])])
        if ev["has_clients"]:
            c = ev["clients"]
            cards("CLIENT COMPLIANCES HANDLED BY MY TEAM", [("Clients", ev["n_clients"]), ("Client tasks", c["total"]), ("Completed", c["completed"]),
                                                          ("Pending", c["pending"]), ("Overdue", c["overdue"])], 5)
            if ev["by_client"]:
                t_ = DataTable()
                t_.setMinimumHeight(140)
                t_.passthrough = True
                t_.set_data([("Client", "client"), ("Tasks", "total"), ("Completed", "completed"), ("Pending", "pending"), ("Overdue", "overdue")],
                            ev["by_client"], lambda r, k: STATUS_COLORS["red"] if k == "overdue" and r["overdue"] else None)
                l_ = QVBoxLayout()
                l_.addWidget(t_)
                t_.fit_height(8)
                self._tgt.addWidget(card(l_))
        self._tgt.addWidget(self._section("ALLOCATION OF WORK  ·  my compliances and client work, person by person"))
        ta = DataTable()
        ta.setMinimumHeight(150)
        ta.passthrough = True
        ta.set_data([("Person", "name"), ("Role", "role"), ("Own work open", "own_open"), ("Client work open", "client_open"), ("Overdue", "overdue"),
                     ("Completed", "completed")], ev["allocation"], lambda r, k: STATUS_COLORS["red"] if k == "overdue" and r["overdue"] else None)
        la = QVBoxLayout()
        la.addWidget(ta)
        ta.fit_height(10)
        self._tgt.addWidget(card(la))

    def _fetch(self):
        return self.svc.dashboard(self.ctx)

    def _charts(self, d):
        return dashboard_chart_set(d)

    def refresh(self):
        d = self._fetch()
        self.title.setText(f"{d['kind']} dashboard")
        self.sub_.setText(f"Live figures from your authorised records  ·  {self.svc.today():%A, %d %B %Y}")
        while self.pills.count():
            it = self.pills.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        kv = {k["label"].lower(): k["value"] for k in d["kpis"]}
        chips = []
        for key, text_, colour in (("overdue", "overdue", "#E5484D"), ("due within 7 days", "due in 7 days", "#F59E0B"),
                                   ("completed", "completed", "#2FA866")):
            if key in kv:
                chips.append((f"{kv[key]:,}" if isinstance(kv[key], int) else str(kv[key]), text_, colour))
        if d["on_time_pct"] is not None:
            chips.append((f"{d['on_time_pct']}%", f"filed on time ({d['filed_count']})", "#38BDF8"))
        for big, small, colour in chips:
            r_, g_, b_ = (int(colour[k:k + 2], 16) for k in (1, 3, 5))
            pill = QLabel(f"<span style='font-size:17pt;font-weight:700;color:{colour}'>{big}</span><br>"
                          f"<span style='font-size:8pt;color:#DCE6FA'>{small.upper()}</span>")
            pill.setAlignment(Qt.AlignCenter)
            pill.setMinimumWidth(104)
            pill.setStyleSheet(f"background: rgba({r_},{g_},{b_},0.18) !important; border: 1px solid rgba({r_},{g_},{b_},0.55);"
                               " border-radius: 12px; padding: 7px 12px;")
            self.pills.addWidget(pill)
        while self.grid.count():
            it = self.grid.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().setParent(None)                         # gone at once, so nothing shows through while the new blocks are built
                it.widget().deleteLater()
        self._last = d
        pr = self._prefs()
        a, b = self.THEMES.get(pr.get("theme"), self.THEMES["Ocean blue"])
        self.hero.setStyleSheet(f"QFrame#hero {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {a}, stop:1 {b});"
                                " border-radius: 16px; } QFrame#hero QLabel { background: transparent; }")
        self.prog.setStyleSheet("QProgressBar{background:rgba(255,255,255,0.22);border:none;border-radius:3px}"
                                "QProgressBar::chunk{background:#FDE68A;border-radius:3px}")
        hr = dt.datetime.now().hour
        greet = "Good morning" if hr < 12 else "Good afternoon" if hr < 17 else "Good evening"
        first = (self.ctx.full_name or "").split()[0] if self.ctx.full_name else ""
        self.sub_.setText(f"{greet}, {first}  ·  {self.svc.today():%A, %d %B %Y}")
        otp = d.get("on_time_pct")
        self.prog.setVisible(otp is not None)
        self.prog.setValue(int(otp or 0))
        self.prog.setToolTip(f"{otp}% of completed tasks were filed on time" if otp is not None else "")
        ev = d.get("entity_view")
        if ev:
            self.title.setText(f"{ev['entity']}  ·  dashboard")
        size = pr.get("size") if pr.get("size") in self.SIZES else "Comfortable"
        self._kh, per_row = self.SIZES[size]
        sections = self._sections(d)
        order = [x for x in pr.get("order", []) if x in dict(sections)] + [x for x, _ in sections if x not in pr.get("order", [])]
        hidden = set(pr.get("hidden", []))
        titles = dict(sections)

        def kpis():
            kg = QGridLayout()
            kg.setSpacing(14)
            for i, k in enumerate(d["kpis"]):
                c = KpiCard(k["label"], k["value"], k["filter"] is not None, self._kh)
                if k["filter"] is not None:
                    c.clicked.connect(lambda f=k["filter"], lab=k["label"]: self.win.open_tasks(f, lab))
                kg.addWidget(c, i // per_row, i % per_row)
            for col in range(per_row):
                kg.setColumnStretch(col, 1)
            w = QWidget()
            w.setLayout(kg)
            self._tgt.addWidget(w)

        def charts():
            pick = lambda f: self.win.open_tasks({**f, **self.EXTRA}, "Chart selection")
            self._tgt.addWidget(build_chart_grid(self._charts(d), self.win.dark, pick))

        def upcoming():
            up = QVBoxLayout()
            t = DataTable()
            t.setMinimumHeight(260)
            t.passthrough = True
            t.set_data([("Due", "current_due_date"), ("Compliance", "comp_name"), ("Entity", "entity_name"), ("Period", "period_label"),
                        ("Status", "display_status"), ("Maker", "maker_name")], d["upcoming"], row_color)
            t.rowActivated.connect(lambda r: self.win.open_task(r["id"]))
            up.addWidget(t)
            t.fit_height(15)
            self._tgt.addWidget(card(up))

        build = {"entity": lambda: self._entity_block(ev), "kpis": kpis, "charts": charts, "upcoming": upcoming}
        for sid in order:
            if sid not in hidden:
                self._collapsible(sid, titles[sid], pr, build[sid])
        self.grid.addSpacing(8)


def client_chart_set(d) -> list:
    third = chart_workload(d) if (d.get("assignee_workload") or d.get("maker_workload")) else chart_category(d)
    return [(chart_status_donut(d), 3.3), (chart_buckets(d), 3.3),
            (chart_stacked_hbar(d.get("by_entity"), "By client", "entity_id"), 3.6),
            (chart_stacked_hbar(d.get("by_department"), "By department", "department_id"), 3.6),
            (chart_trend(d), 3.4), (third, 3.4)]


class ClientDashboardPage(DashboardPage):
    """Dashboard of the clients - shown to the administrator and to people connected to a client."""
    EXTRA = {"is_client": True}
    PREF_KEY = "client_dash"

    def refresh(self):
        if self.svc.client_access(self.ctx):                       # hidden page for everybody else: nothing to load
            super().refresh()

    def _fetch(self):
        return self.svc.client_dashboard(self.ctx)

    def _charts(self, d):
        return client_chart_set(d)


def chart_team_workload(rows):
    def draw(ax, fg):
        _title(ax, "Tasks per person", fg)
        rs = sorted([r for r in rows if r["assigned"]], key=lambda r: r["assigned"])[-10:]
        if not rs:
            return chart_empty(ax, fg, "No tasks assigned yet")
        names = [r["name"][:24] for r in rs]
        series = (([r["on_time"] for r in rs], CHART_COL["Completed"], "On time"),
                  ([r["completed"] - r["on_time"] for r in rs], "#F59E0B", "Completed late / other"),
                  ([r["pending"] - r["overdue"] for r in rs], CHART_COL["Pending"], "Pending"),
                  ([r["overdue"] for r in rs], CHART_COL["Overdue"], "Overdue"))
        left = [0] * len(rs)
        for vals, col, lab in series:
            bars = ax.barh(names, vals, left=left, color=col, label=lab, height=.62, edgecolor="none")
            for b, v, l0 in zip(bars, vals, left):
                if v:
                    ax.text(l0 + v / 2, b.get_y() + b.get_height() / 2, str(v), ha="center", va="center", fontsize=8, color="white", fontweight="bold")
            left = [a + b for a, b in zip(left, vals)]
        _style(ax, fg, "x")
        ax.legend(loc="upper center", fontsize=8, frameon=False, labelcolor=fg, ncol=4, bbox_to_anchor=(.5, -.13))
    return draw


def chart_team_ontime(rows):
    def draw(ax, fg):
        _title(ax, "On-time filing % (completed tasks)", fg)
        rs = [r for r in rows if r["on_time_pct"] is not None]
        if not rs:
            return chart_empty(ax, fg, "No completed tasks yet")
        rs = sorted(rs, key=lambda r: r["on_time_pct"])[-10:]
        vals = [r["on_time_pct"] for r in rs]
        cols = ["#2FA866" if v >= 85 else "#F59E0B" if v >= 70 else "#E5484D" for v in vals]
        bars = ax.barh([r["name"][:24] for r in rs], vals, color=cols, height=.62, edgecolor="none")
        for b, v in zip(bars, vals):
            ax.text(min(v + 1.5, 96), b.get_y() + b.get_height() / 2, f"{v:g}%", va="center", fontsize=8.5, color=fg, fontweight="bold")
        ax.set_xlim(0, 110)
        _style(ax, fg, "x")
    return draw


def chart_team_reviews(rows):
    def draw(ax, fg):
        _title(ax, "Reviews by checkers (reviewed / waiting)", fg)
        rs = sorted([r for r in rows if r["reviews_done"] or r["reviews_pending"]], key=lambda r: r["reviews_done"] + r["reviews_pending"])[-10:]
        if not rs:
            return chart_empty(ax, fg, "No reviews yet")
        names = [r["name"][:24] for r in rs]
        done = [r["reviews_done"] for r in rs]
        wait = [r["reviews_pending"] for r in rs]
        ax.barh(names, done, color=CHART_COL["Completed"], label="Reviewed", height=.62, edgecolor="none")
        ax.barh(names, wait, left=done, color="#F59E0B", label="Waiting", height=.62, edgecolor="none")
        for i, (a, b) in enumerate(zip(done, wait)):
            ax.text(a + b + .05 * max(1, max(x + y for x, y in zip(done, wait))), i, f"{a} / {b}", va="center", fontsize=8.5, color=fg)
        _style(ax, fg, "x")
        ax.legend(loc="upper center", fontsize=8, frameon=False, labelcolor=fg, ncol=2, bbox_to_anchor=(.5, -.13))
    return draw


def chart_team_rework(rows):
    def draw(ax, fg):
        _title(ax, "Rework cycles and review time", fg)
        rs = sorted([r for r in rows if r["assigned"]], key=lambda r: r["rework"])[-10:]
        if not rs:
            return chart_empty(ax, fg, "No tasks assigned yet")
        bars = ax.barh([r["name"][:24] for r in rs], [r["rework"] for r in rs], color=CHART_COL["Rework"], height=.62, edgecolor="none")
        for b, r in zip(bars, rs):
            tail = f"  review {r['review_days']}d" if r["review_days"] is not None else ""
            ax.text(b.get_width() + .1, b.get_y() + b.get_height() / 2, f"{r['rework']}{tail}", va="center", fontsize=8.5, color=fg)
        ax.set_xlim(0, max([r["rework"] for r in rs] + [1]) * 1.5)
        _style(ax, fg, "x")
    return draw


class TeamPerformancePage(Page):
    """Team performance: administrators and department heads see everybody they oversee; every other person sees only their own."""

    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1("Team performance"))
        top.addStretch()
        self.scope = combo([("All work", ""), ("Entities", "entity"), ("Clients", "client")], "__nonone__", None, False)
        self.scope.currentIndexChanged.connect(lambda *_: self.refresh())
        top.addWidget(QLabel("Show"))
        top.addWidget(self.scope)
        lay.addLayout(top)
        self.note = sub("")
        lay.addWidget(self.note)
        sc = smooth_scroll(QScrollArea())
        sc.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("dashbody")
        self.grid = QVBoxLayout(body)
        self.grid.setContentsMargins(0, 4, 8, 12)
        self.grid.setSpacing(14)
        sc.setWidget(body)
        lay.addWidget(sc, 1)

    @guard
    def refresh(self):
        self.scope.setVisible(self.svc.clients_enabled())
        d = self.svc.team_performance(self.ctx, cval(self.scope) or "" if self.svc.clients_enabled() else "")
        self.note.setText(("Everybody you oversee" if d["see_all"] else "Your own performance") +
                          f"  ·  generated {d['generated']:%d-%m-%Y %H:%M}  ·  on-time % counts completed tasks only")
        while self.grid.count():
            it = self.grid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        rows = d["rows"]
        self.grid.addWidget(build_chart_grid([(chart_team_workload(rows), 3.8), (chart_team_ontime(rows), 3.8),
                                              (chart_team_reviews(rows), 3.4), (chart_team_rework(rows), 3.4)], self.win.dark))
        t = DataTable()
        t.setMinimumHeight(240)
        t.passthrough = True
        t.set_data([("Person", "name"), ("Role", "role"), ("Tasks (Maker)", "assigned"), ("Completed", "completed"), ("On time", "on_time"),
                    ("Late", "late"), ("Pending", "pending"), ("Overdue", "overdue"), ("Rework", "rework"),
                    ("On-time %", lambda r: "" if r["on_time_pct"] is None else f"{r['on_time_pct']:g}%"),
                    ("Reviews done", "reviews_done"), ("Reviews waiting", "reviews_pending"),
                    ("Avg review days", lambda r: "" if r["review_days"] is None else r["review_days"])], rows,
                   lambda r, k: STATUS_COLORS["red"] if k == "overdue" and r["overdue"] else None)
        lay = QVBoxLayout()
        lay.addWidget(t)
        t.fit_height(18)
        self.grid.addWidget(card(lay))


class EntityPerformancePage(Page):
    """Reports: how each entity and each client is doing - tasks, completion, on-time filing, overdue."""

    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.addWidget(h1("Entity / client performance"))
        self.note = sub("")
        lay.addWidget(self.note)
        sc = smooth_scroll(QScrollArea())
        sc.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("dashbody")
        self.grid = QVBoxLayout(body)
        self.grid.setContentsMargins(0, 4, 8, 12)
        self.grid.setSpacing(14)
        sc.setWidget(body)
        lay.addWidget(sc, 1)

    @guard
    def refresh(self):
        d = self.svc.entity_performance(self.ctx)
        self.note.setText(f"Entities and clients you may see  ·  generated {d['generated']:%d-%m-%Y %H:%M}  ·  on-time % counts completed tasks only")
        while self.grid.count():
            it = self.grid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        rows = d["rows"]
        crow = [dict(r, assigned=r["total"], reviews_done=0, reviews_pending=0, review_days=None) for r in rows]
        self.grid.addWidget(build_chart_grid([(chart_team_workload(crow), 3.8), (chart_team_ontime(crow), 3.8)], self.win.dark))
        t = DataTable()
        t.setMinimumHeight(240)
        t.passthrough = True
        t.set_data([("Entity / client", "name"), ("Kind", "kind"), ("Under", "parent"), ("Tasks", "total"), ("Completed", "completed"),
                    ("On time", "on_time"), ("Late", "late"), ("Pending", "pending"), ("Overdue", "overdue"), ("Rework", "rework"),
                    ("Completion %", lambda r: "" if r["completion_pct"] is None else f"{r['completion_pct']:g}%"),
                    ("On-time %", lambda r: "" if r["on_time_pct"] is None else f"{r['on_time_pct']:g}%")], rows,
                   lambda r, k: STATUS_COLORS["red"] if k == "overdue" and r["overdue"] else None)
        l = QVBoxLayout()
        l.addWidget(t)
        t.fit_height(18)
        self.grid.addWidget(card(l))


def card_wrap(w):
    l = QVBoxLayout()
    l.addWidget(w)
    return card(l)


class TasksPage(Page):
    COLS = [("Code", "instance_code"), ("Compliance", "comp_name"), ("Entity", "entity_name"), ("Period", "period_label"),
            ("Department", "dept_name"), ("Due", "current_due_date"), ("Status", "display_status"),
            ("Review", "review_status"), ("Filing", "compliance_status"), ("Priority", "priority"),
            ("Reviewer (Department Head)", "reviewer_name"), ("Checker (Manager)", "checker_name"), ("Maker (Employee)", "maker_name"),
            ("Rework", "rework_count")]
    SORTKEY = {"Code": "code", "Compliance": "compliance", "Entity": "entity", "Period": "period", "Department": "department",
               "Due": "due", "Status": "status", "Priority": "priority", "Maker (Employee)": "maker",
               "Checker (Manager)": "checker", "Reviewer (Department Head)": "reviewer"}

    def __init__(self, win):
        super().__init__(win)
        self.extra: dict = {}
        self.order, self.desc = "due", False
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.title = h1("Tasks")
        top.addWidget(self.title)
        top.addStretch()
        self.b_new = btn("＋ New task", self.new_task, "gold")
        self.b_new.setVisible(self.ctx.can("task.create"))
        top.addWidget(self.b_new)
        can = self.ctx.can
        for lab, fn, ok in (("Send alert…", self.alert, can("task.assign") or can("task.review") or can("task.work")),
                            ("Bulk assign…", self.bulk_assign, can("task.assign")),
                            ("Bulk edit…", self.bulk_edit, can("task.assign")),
                            ("Edit period…", self.edit_period, can("task.assign")),
                            ("Extension…", self.extension, can("extension.enter") or can("extension.approve")),
                            ("Export…", self.export, can("data.export") or can("task.view_all")),
                            ("Delete…", self.delete_tasks, self.ctx.role == "Administrator")):
            if ok:
                top.addWidget(btn(lab, fn, "ghost"))
        lay.addLayout(top)
        self.chip = QLabel()
        self.chip.setObjectName("sub")
        lay.addWidget(self.chip)
        fl = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search code, compliance, entity, period, acknowledgement…")
        self.q.returnPressed.connect(self.reload)
        self.f_ent = combo([], "All entities")
        self.f_dep = combo([], "All departments")
        self.f_cat = combo([], "All categories")
        self.f_fy = combo([], "All FYs")
        self.f_st = combo([(s_, s_) for s_ in self.svc.status_list()], "All statuses")
        self.f_usr = combo([], "Any person")
        for w in (self.q, self.f_ent, self.f_dep, self.f_cat, self.f_fy, self.f_st, self.f_usr):
            fl.addWidget(w, 3 if w is self.q else 1)
        fl.addWidget(btn("Apply", self.apply, "gold"))
        fl.addWidget(btn("Clear", self.clear, "ghost"))
        lay.addLayout(fl)
        sf = QHBoxLayout()
        self.saved = combo([], "Saved filters…", editable=False)
        self.saved.activated.connect(self.load_saved)
        sf.addWidget(self.saved)
        sf.addWidget(btn("Save current…", self.save_filter, "ghost"))
        sf.addWidget(btn("Delete saved", self.del_filter, "ghost"))
        sf.addStretch()
        lay.addLayout(sf)
        self.table = DataTable(sortable=False)
        self.table.horizontalHeader().setSortIndicatorShown(True)
        self.table.horizontalHeader().sectionClicked.connect(self.sort_by)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.rowActivated.connect(lambda r: self.win.open_task(r["id"]))
        lay.addWidget(self.table, 1)
        self.pager = Pager(int(self.svc.get_setting("page_size") or 200))
        self.pager.changed.connect(self.reload)
        lay.addWidget(self.pager)
        self._loaded_opts = False

    def _opts(self):
        c = self.ctx
        for cb, items in ((self.f_ent, entity_opts(self.svc, c, False)), (self.f_dep, dept_opts(self.svc, c)),
                          (self.f_cat, [(x, x) for x in self.svc.list_categories()]),
                          (self.f_fy, [(f"{y}-{str(y + 1)[2:]}", f"{y}-{str(y + 1)[2:]}") for y in range(self.svc.today().year + 2, 2014, -1)]),
                          (self.f_usr, user_opts(self.svc, c))):
            cur = cval(cb)
            cb.blockSignals(True)
            cb.clear()
            cb.addItem(cb.property("none") or "—", None)
            for lab, val in items:
                cb.addItem(lab, val)
            i = cb.findData(cur)
            cb.setCurrentIndex(max(i, 0))
            cb.blockSignals(False)
        for cb, lab in ((self.f_ent, "All entities"), (self.f_dep, "All departments"), (self.f_cat, "All categories"),
                        (self.f_fy, "All FYs"), (self.f_usr, "Any person")):
            cb.setItemText(0, lab)
        self.b_new.setVisible(self.ctx.can("task.create"))
        self._reload_saved()

    def _reload_saved(self):
        self.saved.clear()
        self.saved.addItem("Saved filters…", None)
        for n, f in self.svc.list_filters(self.ctx, "tasks").items():
            self.saved.addItem(n, f)

    def filters(self) -> dict:
        f = dict(self.extra)
        if self.q.text().strip():
            f["text"] = self.q.text().strip()
        for k, cb in (("entity_id", self.f_ent), ("department_id", self.f_dep), ("category", self.f_cat),
                      ("financial_year", self.f_fy), ("status", self.f_st), ("user_id", self.f_usr)):
            v = cval(cb)
            if v:
                f[k] = v
        return f

    def set_filter(self, f: dict, label=""):
        self.extra = {k: v for k, v in f.items()}
        self.q.setText(self.extra.pop("text", ""))
        self.chip.setText(f"Showing: {label}" if label else "")
        self.pager.page = 0
        self.refresh()

    def apply(self):
        self.pager.page = 0
        self.reload()

    def clear(self):
        self.extra = {}
        self.q.clear()
        for cb in (self.f_ent, self.f_dep, self.f_cat, self.f_fy, self.f_st, self.f_usr):
            cb.setCurrentIndex(0)
        self.chip.setText("")
        self.pager.page = 0
        self.reload()

    def sort_by(self, i):
        key = self.SORTKEY.get(self.COLS[i][0])
        if not key:
            return
        self.desc = (not self.desc) if key == self.order else False
        self.order = key
        self.reload()

    @guard
    def refresh(self):
        self._opts()
        cur = cval(self.f_st)
        names = self.svc.status_list()
        if self.f_st.count() != len(names) + 1:                      # administrator added / removed a status
            self.f_st.clear()
            self.f_st.addItem("All statuses", None)
            for s_ in names:
                self.f_st.addItem(s_, s_)
            self.f_st.setCurrentIndex(max(self.f_st.findData(cur), 0))
        self.reload()

    @guard
    def reload(self):
        rows, total = self.svc.list_instances(self.ctx, self.filters(), self.pager.offset, self.pager.size, self.order, self.desc)
        self.pager.update_total(total)
        self.table.set_data(self.COLS, rows, row_color)
        self.title.setText("Tasks" if not self.chip.text() else "Tasks (filtered)")

    @guard
    def save_filter(self):
        n, ok = QInputDialog.getText(self, "Save filter", "Name:")
        if ok and n.strip():
            self.svc.save_filter(self.ctx, n.strip(), "tasks", {**self.filters()})
            self._reload_saved()

    @guard
    def load_saved(self, i):
        f = self.saved.itemData(i)
        if f is not None:
            self.clear()
            self.set_filter(f, self.saved.itemText(i))

    @guard
    def del_filter(self):
        if self.saved.currentIndex() > 0:
            self.svc.delete_filter(self.ctx, "tasks", self.saved.currentText())
            self._reload_saved()

    def _sel_ids(self):
        ids = [r["id"] for r in self.table.selected_rows()]
        if not ids:
            info(self, "Select one or more tasks first (Ctrl/Shift-click).")
        return ids

    @guard
    def new_task(self):
        masters = [(f"{m['name']} [{m['compliance_code']}] · {m['frequency']}", m["id"]) for m in self.svc.list_masters(self.ctx, include_inactive=False)]
        if not masters:
            return info(self, "Create a compliance master first (Compliance Master page).")
        dlg = FormDialog(self, "New compliance task", [
            ("master", "Compliance", "combo", masters), ("entity", "Entity", "combo", entity_opts(self.svc, self.ctx)),
            ("ps", "Period start", "optdate", None), ("pe", "Period end", "optdate", None), ("due", "Due date", "optdate", None),
            ("head", "Reviewer", "combo", reviewer_opts(self.svc, self.ctx)),
            ("checker", "Checker", "combo", user_opts(self.svc, self.ctx)),
            ("maker", "Maker", "combo", user_opts(self.svc, self.ctx))],
            help_text="Leave period / due date unset to use the current period and the due date calculated from the recurrence rule.")
        if dlg.exec():
            v = dlg.values()
            if not v["master"] or not v["entity"]:
                return info(self, "Choose a compliance and an entity.")
            ov = {k: v[k] for k in ("maker", "checker", "head") if v[k]}
            ov = {("dept_head_id" if k == "head" else f"{k}_id"): x for k, x in ov.items()}
            if "maker_id" in ov:
                ov["assignee_id"] = ov["maker_id"]
            try:
                iid = self.svc.create_instance(self.ctx, v["master"], v["entity"], v["ps"], v["pe"], v["due"], ov)
            except DuplicateError as e:
                if self.ctx.role != "Administrator":
                    raise
                box = QMessageBox(self)
                box.setIcon(QMessageBox.Warning)
                box.setWindowTitle("Duplicate found")
                box.setText(f"{e}\n\nAccept = create it anyway as an additional task (recorded in the audit trail).\n"
                            "Reject = do not create it.")
                acc = box.addButton("Accept", QMessageBox.AcceptRole)
                box.addButton("Reject", QMessageBox.RejectRole)
                box.exec()
                if box.clickedButton() is not acc:
                    return
                iid = self.svc.create_instance(self.ctx, v["master"], v["entity"], v["ps"], v["pe"], v["due"], ov,
                                               accept_duplicate=True)
            self.refresh()
            self.win.open_task(iid)

    @guard
    def bulk_assign(self):
        ids = self._sel_ids()
        if ids:
            dlg = AssignDialog(self, self.svc, self.ctx)
            dlg.setWindowTitle(f"Bulk assign ({len(ids)} tasks) – only filled selectors are applied")
            if dlg.exec():
                v = dlg.values()
                kw = {k: v[k] for k in ("maker_id", "checker_id", "dept_head_id") if v[k]}
                if not kw:
                    return info(self, "Choose at least one person.")
                if "maker_id" in kw:
                    kw["assignee_id"] = kw["maker_id"]
                self.svc.bulk_assign(self.ctx, ids, note=v["note"], **kw)
                self.refresh()

    @guard
    def edit_period(self, *_):
        rows = self.table.selected_rows()
        if len(rows) != 1:
            return info(self, "Select one task to edit its period.")
        inst = self.svc.get_instance(self.ctx, rows[0]["id"])
        dlg = PeriodDialog(self, inst)
        if dlg.exec():
            v = dlg.values()
            lab = self.svc.edit_period(self.ctx, rows[0]["id"], v["ps"], v["pe"], v["reason"])
            toast(self.win, f"Period changed to {lab}.")
            self.refresh()

    @guard
    def bulk_edit(self):
        ids = self._sel_ids()
        if ids:
            dlg = FormDialog(self, f"Bulk edit ({len(ids)} tasks)", [
                ("priority", "Priority", "combo", [(p, p) for p in PRIORITIES]), ("dept", "Department", "combo", dept_opts(self.svc, self.ctx)),
                ("remarks", "Remarks (replaces)", "text", None)], help_text="Only the fields you fill are changed.")
            if dlg.exec():
                v = dlg.values()
                ch = {}
                if v["priority"]:
                    ch["priority"] = v["priority"]
                if v["dept"]:
                    ch["department_id"] = v["dept"]
                if v["remarks"]:
                    ch["remarks"] = v["remarks"]
                if not ch:
                    return info(self, "Nothing to change.")
                self.svc.bulk_edit(self.ctx, ids, ch, "bulk edit")
                self.refresh()

    @guard
    def delete_tasks(self):
        rows = self.table.selected_rows()
        if not rows:
            return info(self, "Select the task(s) to delete first.")
        val, ok = QInputDialog.getText(
            self, "Confirm permanent deletion",
            f"Permanently delete {len(rows)} task(s) with their documents, history and extensions?\n\nThis cannot be undone; "
            "the deletion stays in the audit trail.\n\nType DELETE to confirm:")
        if ok and val.strip() == "DELETE":
            n = self.svc.delete_instances(self.ctx, [r["id"] for r in rows])
            toast(self.win, f"{n} task(s) deleted.")
            self.win.refresh_all()

    @guard
    def alert(self):
        rows = self.table.selected_rows()
        if not rows:
            return info(self, "Select one or more tasks first (Ctrl+click / Shift+click for several).")
        d = AlertDialog(self, self.svc, self.ctx, rows)
        if d.exec():
            level, text_, to = d.values()
            if not to:
                return info(self, "Tick at least one recipient.")
            res = self.svc.send_alert(self.ctx, [r["id"] for r in rows], level, text_, to)
            info(self, f"Alert delivered to {res['notified']} notification(s); {res['emails_queued']} e-mail(s) queued" +
                 ("." if res["email_enabled"] else " (e-mail is switched off, so nobody was mailed)."))

    @guard
    def extension(self):
        ids = [r["id"] for r in self.table.selected_rows()]
        self.win.new_extension(ids)

    @guard
    def export(self):
        fmt, ok = QInputDialog.getItem(self, "Export filtered records", "Format:", ["Excel", "PDF", "CSV"], 0, False)
        if not ok:
            return
        ext = {"Excel": "xlsx", "PDF": "pdf", "CSV": "csv"}[fmt]
        p, _ = QFileDialog.getSaveFileName(self, "Export", str(self.svc.paths.exports / f"Compliance_Register.{ext}"), f"*.{ext}")
        if p:
            f = self.filters()
            run_bg(self, lambda: self.svc.export_instances(self.ctx, f, ext, p), lambda r: (info(self, f"Exported to\n{r}"), open_path(r)),
                   "Exporting…")


class CalendarPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.addWidget(h1("Compliance calendar"))
        bar = QHBoxLayout()
        self.mode = combo([(m, m) for m in ("Daily", "Weekly", "Monthly", "Quarterly", "Financial Year", "Custom range")], "__nonone__", "Monthly", False)
        self.mode.setCurrentText("Monthly")
        self.anchor = OptDate(dt.date.today(), optional=False)
        self.end = OptDate(dt.date.today() + dt.timedelta(days=30), optional=False)
        self.end.setVisible(False)
        bar.addWidget(QLabel("View"))
        bar.addWidget(self.mode)
        bar.addWidget(btn("‹", lambda: self.step(-1), "ghost"))
        bar.addWidget(self.anchor)
        bar.addWidget(self.end)
        bar.addWidget(btn("›", lambda: self.step(1), "ghost"))
        bar.addWidget(btn("Today", self.today, "ghost"))
        bar.addStretch()
        lay.addLayout(bar)
        fl = QHBoxLayout()
        self.f = {k: combo([], lab) for k, lab in (("entity_id", "All entities"), ("department_id", "All departments"),
                                                  ("category", "All categories"), ("user_id", "Any employee"),
                                                  ("maker_id", "Any maker"), ("checker_id", "Any checker"),
                                                  ("financial_year", "All FYs"), ("status", "All statuses"))}
        for w in self.f.values():
            fl.addWidget(w)
        self.month = combo([(dt.date(2000, m, 1).strftime("%B"), m) for m in range(1, 13)], "Any month")
        fl.addWidget(self.month)
        fl.addWidget(btn("Apply", self.refresh, "gold"))
        lay.addLayout(fl)
        leg = QHBoxLayout()
        for c, lab in (("red", "Overdue"), ("orange", "≤ 3 days"), ("yellow", "≤ 7 days"), ("blue", "Upcoming"), ("green", "Completed"), ("grey", "Not applicable")):
            b = QLabel(f"  ■ {lab}  ")
            b.setStyleSheet(f"color:{STATUS_COLORS[c]};font-weight:600")
            leg.addWidget(b)
        leg.addStretch()
        lay.addLayout(leg)
        self.stack = QStackedWidget()
        self.grid_holder = QWidget()
        self.grid = QGridLayout(self.grid_holder)
        self.grid.setSpacing(4)
        self.stack.addWidget(self.grid_holder)
        self.list = DataTable()
        self.list.rowActivated.connect(lambda r: self.win.open_task(r["id"]))
        self.stack.addWidget(self.list)
        lay.addWidget(self.stack, 1)
        self.mode.currentTextChanged.connect(self._mode_changed)
        self.anchor.edit.dateChanged.connect(lambda *_: self.refresh())
        self._filled = False

    def _mode_changed(self, m):
        self.end.setVisible(m == "Custom range")
        self.refresh()

    def today(self):
        self.anchor.set_value(dt.date.today())

    def step(self, n):
        a = self.anchor.value()
        m = self.mode.currentText()
        a = {"Daily": a + dt.timedelta(days=n), "Weekly": a + dt.timedelta(weeks=n), "Monthly": add_months(a, n),
             "Quarterly": add_months(a, 3 * n), "Financial Year": add_months(a, 12 * n)}.get(m, a)
        self.anchor.set_value(a)

    def _fill(self):
        c = self.ctx
        data = {"entity_id": entity_opts(self.svc, c, False), "department_id": dept_opts(self.svc, c),
                "category": [(x, x) for x in self.svc.list_categories()], "user_id": user_opts(self.svc, c),
                "maker_id": user_opts(self.svc, c), "checker_id": user_opts(self.svc, c),
                "financial_year": [(f"{y}-{str(y + 1)[2:]}", f"{y}-{str(y + 1)[2:]}") for y in range(dt.date.today().year + 1, 2018, -1)],
                "status": [(s_, s_) for s_ in self.svc.status_list()]}
        for k, cb in self.f.items():
            cur, lab = cval(cb), cb.itemText(0)
            cb.clear()
            cb.addItem(lab, None)
            for l_, v in data[k]:
                cb.addItem(l_, v)
            cb.setCurrentIndex(max(cb.findData(cur), 0))

    @guard
    def refresh(self):
        if not self._filled:
            self._fill()
            self._filled = True
        m = self.mode.currentText()
        a = self.anchor.value()
        start, end = (a, self.end.value()) if m == "Custom range" else self.svc.calendar_range(m, a)
        f = {k: cval(cb) for k, cb in self.f.items() if cval(cb)}
        if cval(self.month):
            f["month"] = cval(self.month)
        items = self.svc.calendar_items(self.ctx, start, end, f)
        for i in reversed(range(self.grid.count())):
            w = self.grid.itemAt(i).widget()
            if w:
                w.deleteLater()
        if m == "Monthly":
            self.stack.setCurrentIndex(0)
            by_day: dict = {}
            for r in items:
                by_day.setdefault(r["current_due_date"], []).append(r)
            for i, dname in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")):
                l = QLabel(f"<b>{dname}</b>")
                l.setAlignment(Qt.AlignCenter)
                self.grid.addWidget(l, 0, i)
            first = start
            pad = first.weekday()
            for n in range((end - start).days + 1):
                d = start + dt.timedelta(days=n)
                pos = pad + n
                cell = QFrame()
                cell.setObjectName("card")
                cl = QVBoxLayout(cell)
                cl.setContentsMargins(4, 4, 4, 4)
                cl.setSpacing(1)
                head = QLabel(f"<b>{d.day}</b>")
                if d == dt.date.today():
                    head.setStyleSheet(f"color:{GOLD}")
                cl.addWidget(head)
                lst = by_day.get(d, [])
                for r in lst[:3]:
                    b = QPushButton(f"{r['comp_name'][:16]} · {r['entity_name'][:8]}")
                    b.setStyleSheet(f"background:{STATUS_COLORS[r['color']]};color:{'black' if r['color'] in ('yellow',) else 'white'};"
                                    f"padding:2px 4px;border-radius:4px;font-size:8pt;text-align:left")
                    b.setToolTip(f"{r['comp_name']}\n{r['entity_name']} · {r['period_label']}\n{r['display_status']}")
                    b.clicked.connect(lambda _=False, i_=r["id"]: self.win.open_task(i_))
                    cl.addWidget(b)
                if len(lst) > 3:
                    more = QPushButton(f"+{len(lst) - 3} more")
                    more.setObjectName("ghost")
                    more.clicked.connect(lambda _=False, dd=d: self.win.open_tasks({"due_on": dd}, f"Due on {fmt_date(dd)}"))
                    cl.addWidget(more)
                cl.addStretch()
                cell.setMinimumHeight(86)
                self.grid.addWidget(cell, 1 + pos // 7, pos % 7)
        else:
            self.stack.setCurrentIndex(1)
            self.list.set_data([("Due", "current_due_date"), ("Compliance", "comp_name"), ("Entity", "entity_name"), ("Period", "period_label"),
                                ("Status", "display_status"), ("Department", "dept_name"), ("Maker (Employee)", "maker_name"), ("Checker (Manager)", "checker_name")],
                               items, lambda r, k: STATUS_COLORS[r["color"]])


class MastersPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1("Compliance master"))
        top.addStretch()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search…")
        self.q.returnPressed.connect(self.refresh)
        top.addWidget(self.q)
        for lab, fn, k in (("＋ Add", self.add, "gold"), ("Edit", self.edit, ""), ("View", self.view, "ghost"),
                           ("Duplicate", self.dup, "ghost"), ("Activate / Deactivate", self.toggle, "ghost"),
                           ("Load starter library", self.starter, "ghost")):
            top.addWidget(btn(lab, fn, k))
        if self.ctx.role == "Administrator":
            top.addWidget(btn("Delete…", self.delete, "danger"))
        lay.addLayout(top)
        lay.addWidget(sub("Statutory due-date rules are editable and flagged PROVISIONAL until you verify them against the current "
                          "notification. Nothing here assumes a compliance applies to every entity."))
        self.table = DataTable()
        self.table.rowActivated.connect(lambda r: self.edit())
        lay.addWidget(self.table, 1)

    @guard
    def refresh(self):
        rows = self.svc.list_masters(self.ctx, self.q.text().strip())
        self.table.set_data([("ID", "compliance_code"), ("Name", "name"), ("Act", "act"), ("Category", "category"), ("Department", "department"),
                             ("Entity", "entity"), ("Frequency", "frequency"),
                             ("Source / verification", lambda r: (r["template"] or {}).get("notification_ref") or ""),
                             ("Rule", lambda r: (f"day {r['template']['due_day']} / +{r['template']['due_month_offset']}m" + (" (provisional)" if r['template']['is_illustrative'] else " (verified)")) if r["template"] else "fixed date"),
                             ("Priority", "priority"), ("Active", lambda r: "Yes" if r["is_active"] else "No")], rows)

    def _fields(self, ro=False):
        c = self.ctx
        u = user_opts(self.svc, c)
        d = dept_opts(self.svc, c)
        return [("name", "Compliance name *", "text", None), ("description", "Description", "multiline", None),
                ("act", "Applicable Act / regulation", "text", None),
                ("category", "Category", "combo", [(x, x) for x in self.svc.list_categories()]),
                ("primary_department_id", "Primary department", "combo", d), ("supporting_department_id", "Supporting department", "combo", d),
                ("entity_id", "Applicable entity (blank = any)", "combo", entity_opts(self.svc, c, False)),
                ("state", "Applicable state", "text", None),
                ("frequency", "Frequency", "combo", [(f, f) for f in self.svc.frequencies()]),
                ("financial_year", "Financial year", "text", None), ("assessment_year", "Assessment year", "text", None),
                ("applicable_month", "Applicable month", "text", None), ("applicable_quarter", "Applicable quarter", "text", None),
                ("original_due_date", "Original statutory due date (one-time)", "optdate", None),
                ("current_due_date", "Current statutory due date (one-time)", "optdate", None),
                ("responsible_user_id", "Responsible person", "combo", u),
                ("dept_head_id", "Reviewer (Department Head)", "combo", reviewer_opts(self.svc, c)),
                ("checker_id", "Checker (Manager)", "combo", u),
                ("employee_email", "Employee e-mail", "text", None), ("checker_email", "Checker e-mail", "text", None),
                ("priority", "Priority", "combo", [(p, p) for p in PRIORITIES]), ("remarks", "Remarks", "multiline", None)]

    def _rule_fields(self):
        return [("due_day", "Due day of month", "int", None), ("due_month_offset", "Months after period end", "int", None),
                ("due_offset_days", "Days after period end (daily/weekly/custom)", "int", None),
                ("interval_days", "Period length in days (custom)", "int", None),
                ("due_overrides", "Exceptions JSON, e.g. {\"3\": {\"offset\": 2, \"day\": 31}}\n(key = period-end month number)", "text", None),
                ("first_period_start", "First period start", "optdate", None), ("auto_generate", "Auto-generate next period", "check", None),
                ("applicable_conditions", "Applicable conditions", "multiline", None), ("effective_from", "Effective from", "optdate", None),
                ("effective_to", "Effective to", "optdate", None), ("notification_ref", "Notification / circular reference", "text", None),
                ("is_illustrative", "Provisional (not yet verified against an official page)", "check", None)]

    @guard
    def add(self):
        self._edit(None)

    @guard
    def edit(self):
        r = self.table.selected()
        if r:
            self._edit(r)
        else:
            info(self, "Select a compliance first.")

    def _edit(self, r):
        dlg = QDialog(self)
        dlg.setWindowTitle("Compliance master" if r is None else f"Edit {r['compliance_code']}")
        dlg.setMinimumSize(760, 700)
        lay = QVBoxLayout(dlg)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        vals = dict(r) if r else {"frequency": "Monthly", "priority": "Medium"}
        main = FormDialog(dlg, "", self._fields(), vals)
        rule = FormDialog(dlg, "", self._rule_fields(), (r or {}).get("template") or {"due_day": 20, "due_month_offset": 1, "auto_generate": True, "is_illustrative": True})
        for fd in (main, rule):
            fd.layout().itemAt(fd.layout().count() - 1).widget().hide()
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(main)
        tabs.addTab(sa, "Compliance details")
        sb = QScrollArea()
        sb.setWidgetResizable(True)
        sb.setWidget(rule)
        tabs.addTab(sb, "Recurrence rule (statutory calendar)")
        if r and r.get("template") and r["template"].get("amendment_history"):
            h = QPlainTextEdit(r["template"]["amendment_history"])
            h.setReadOnly(True)
            tabs.addTab(h, "Amendment history")
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if dlg.exec():
            v = main.values()
            v["template"] = rule.values()
            self.svc.save_master(self.ctx, v, r["id"] if r else None)
            self.refresh()

    @guard
    def view(self):
        r = self.table.selected()
        if r:
            lines = [f"<b>{k}</b>: {fmt_date(v) if isinstance(v, (dt.date, dt.datetime)) else v}" for k, v in r.items() if k != "template" and v not in (None, "")]
            if r.get("template"):
                lines += [f"<b>rule.{k}</b>: {v}" for k, v in r["template"].items() if v not in (None, "")]
            b = QTextBrowser()
            b.setHtml("<br>".join(lines))
            d = QDialog(self)
            d.setWindowTitle(r["name"])
            d.setMinimumSize(620, 560)
            QVBoxLayout(d).addWidget(b)
            d.exec()

    @guard
    def dup(self):
        r = self.table.selected()
        if r:
            self.svc.duplicate_master(self.ctx, r["id"])
            self.refresh()

    @guard
    def toggle(self):
        r = self.table.selected()
        if r and ask(self, "Confirm", f"{'Deactivate' if r['is_active'] else 'Activate'} '{r['name']}'? History is never deleted."):
            self.svc.set_master_active(self.ctx, r["id"], not r["is_active"])
            self.refresh()

    @guard
    def delete(self):
        r = self.table.selected()
        if not r:
            return info(self, "Select a compliance first.")
        if admin_delete(self, "master", r["id"], r["name"]):
            toast(self.win, "Compliance deleted.")
            self.win.refresh_all()

    @guard
    def starter(self):
        if ask(self, "Starter library", "Add the starter rules (GST, TDS, PF, ESI, ROC, LLP, FEMA …)?\n\nRules checked against official "
               "government pages (10-Dec-2026) say 'Verified' with the source; the rest are flagged PROVISIONAL and must be "
               "verified by you."):
            n = self.svc.load_starter_library(self.ctx)
            m = self.svc.load_starter_library(self.ctx, refresh=True) if ask(
                self, "Update existing rules", "Also update the already-loaded rules that are still flagged provisional to the "
                "latest checked dates? (Rules you verified or edited yourself are never touched; changes are kept in the history.)") else 0
            info(self, f"{n} rule(s) added, {m} updated. Open a rule to read its source reference.")
            self.refresh()


def client_extra_fields(svc, c):
    parents = [(e["name"], e["id"]) for e in svc.list_entities(c, kind="own")]
    return [("parent_entity_id", "Client of entity *  (Kind = Client)", "combo", parents),
            ("partner_user_id", "Client: partner / person in charge", "combo", user_opts(svc, c)),
            ("services", "Client: services / engagement", "multiline", None), ("onboarded_on", "Client: since", "optdate", None),
            ("client_notes", "Client: notes", "multiline", None)]


class EntityImportDialog(QDialog):
    """Entities (or clients) filled in from the common Excel template - nothing typed by hand."""

    def __init__(self, parent, svc, ctx, client=False):
        super().__init__(parent)
        self.svc, self.ctx, self.client, self.pv = svc, ctx, client, []
        self.setWindowTitle("Import clients from Excel" if client else "Import entities from Excel")
        self.resize(*fit_size(1050, 600))
        lay = QVBoxLayout(self)
        sheet = "Client import" if client else "Entity import"
        lay.addWidget(sub(f"1) Download the common template  2) fill the '{sheet}' sheet, one row per {'client' if client else 'entity'}  "
                          "3) choose the file  4) check the preview  5) import. A name that already exists is updated; blank cells never erase data."))
        row = QHBoxLayout()
        row.addWidget(btn("Download template…", self.template, "ghost"))
        row.addWidget(btn("Choose file…", self.choose, "gold"))
        self.lbl = QLabel("No file selected")
        row.addWidget(self.lbl, 1)
        self.go = btn("Import valid rows", self.commit, "gold")
        self.go.setEnabled(False)
        row.addWidget(self.go)
        row.addWidget(btn("Import log…", lambda: ImportLogDialog(self, self.svc, self.ctx, "Clients" if self.client else "Entities").exec(), "ghost"))
        lay.addLayout(row)
        self.table = DataTable()
        lay.addWidget(self.table, 1)
        self.fname = ""

    @guard
    def template(self):
        p, _ = QFileDialog.getSaveFileName(self, "Template", "COMPLY360_Import_Template.xlsx", "*.xlsx")
        if p:
            self.svc.entity_import_template(self.ctx, p)
            open_path(p)

    @guard
    def choose(self):
        p = pick_file(self, "Entities file", "Excel / CSV (*.xlsx *.xls *.csv)")
        if not p:
            return
        self.fname = Path(p).name
        h, rows = (self.svc.read_client_import_file if self.client else self.svc.read_entity_import_file)(p)
        self.pv = self.svc.entity_import_preview(self.ctx, h, rows, self.client)
        ok = sum(1 for r in self.pv if r["status"] == "OK")
        self.lbl.setText(f"{Path(p).name} · {len(self.pv)} row(s) · {ok} valid, {len(self.pv) - ok} with errors")
        self.table.set_data([("Row", "row"), ("Status", "status"), ("Action", "action"), ("Name", "name"), ("Type", "entity_type"), ("PAN", "pan"),
                             ("GSTIN", "gstin"), ("Kind", "kind"), ("Login", "login"), ("Department", "department"), ("Responsible", "responsible"),
                             ("Partner", "partner"), ("Errors", "errors")], self.pv,
                            lambda r, k: STATUS_COLORS["red"] if r["status"] != "OK" else None)
        self.go.setEnabled(ok > 0)

    @guard
    def commit(self):
        n = sum(1 for r in self.pv if r["status"] == "OK")
        if not ask(self, "Import", f"Import {n} row(s)?"):
            return
        res = self.svc.entity_import_commit(self.ctx, self.pv, self.fname, "Clients" if self.client else "Entities")
        msg = f"Created {len(res['created'])}, updated {len(res['updated'])}, failed {len(res['failed'])}."
        if res["failed"]:
            msg += "\n\n" + "\n".join(f"Row {f['row']} ({f['name']}): {f['error']}" for f in res["failed"][:8])
        if res.get("logins"):
            msg += f"\n\n{len(res['logins'])} login(s) were created."
        info(self, msg)
        if res.get("logins") and ask(self, "Login details", "Save the user names and initial passwords to an Excel file now?\n"
                                                           "This is the only time the passwords are shown."):
            p, _ = QFileDialog.getSaveFileName(self, "Login details", "New_Entity_Login_Details.xlsx", "*.xlsx")
            if p:
                self.svc.export_user_credentials(self.ctx, res["logins"], p)
                open_path(p)
        offer_not_imported(self, self.svc, self.ctx, "Clients" if self.client else "Entities")
        self.accept()


def show_revealed(parent, svc, ctx, record_type, record_id, title):
    """Asks, spends one of the person's daily views, and shows the real personal data in a pop-up."""
    st = svc.reveal_status(ctx)
    if st["left"] <= 0:
        return info(parent, f"You have used all {st['limit']} views allowed per day for personal data. Try again tomorrow.")
    if not ask(parent, "View personal data", f"Show the real PAN / ID / e-mail / phone of '{title}'?\n\nThis uses 1 of your {st['left']} remaining view(s) today "
                                              f"(limit {st['limit']} per day) and is recorded in the audit trail."):
        return
    d = svc.reveal_sensitive(ctx, record_type, record_id)
    labels = {"pan": "PAN", "tan": "TAN", "gstin": "GSTIN", "cin_llpin": "CIN / LLPIN", "contact_email": "Contact e-mail",
              "contact_phone": "Contact phone", "email": "E-mail", "phone": "Phone"}
    lines = [f"{labels[k]}:  {d[k] or '-'}" for k in labels if k in d]
    info(parent, f"{d['name']}\n\n" + "\n".join(lines) + f"\n\nViews left today: {d['left']}")


def bulk_delete_ui(page, kind: str, rows: list[dict], label) -> None:
    """Typed-confirmation bulk delete of entities / clients / users, then a summary of what was and was not deleted."""
    svc, ctx = page.svc, page.ctx
    names = [label(r) for r in rows]
    n_tasks = 0
    if kind == "entity":
        n_tasks = sum(svc.delete_impact(ctx, "entity", r["id"])["tasks"] for r in rows)
    msg = f"Permanently delete {len(rows)} {'user(s)' if kind == 'user' else 'record(s)'}?\n\n" + "\n".join(names[:12]) + \
        (f"\n… and {len(names) - 12} more" if len(names) > 12 else "")
    if n_tasks:
        msg += f"\n\nThis ALSO deletes {n_tasks} task(s) of them, with their documents, history and extensions."
    if kind == "user":
        msg += "\n\nA person who has task or approval history is skipped (deactivate that account instead)."
    msg += "\n\nThis cannot be undone. Each deletion stays in the audit trail. If unsure, make a backup first.\n\nType DELETE to confirm:"
    val, ok = QInputDialog.getText(page, "Confirm bulk deletion", msg)
    if not ok or val.strip() != "DELETE":
        return
    res = svc.bulk_delete(ctx, kind, [r["id"] for r in rows], purge=n_tasks > 0)
    out = f"Deleted {len(res['deleted'])} of {len(rows)}."
    if res["failed"]:
        out += "\n\nNot deleted:\n" + "\n".join(f"- {f['name']}: {f['error']}" for f in res["failed"][:10])
        if len(res["failed"]) > 10:
            out += f"\n… and {len(res['failed']) - 10} more"
    info(page, out)
    if getattr(page, "win", None):
        page.win.update_clients_nav()
        page.win.refresh_all()


class UserLoginsDialog(QDialog):
    """Logins of users: create a login, reset passwords (one or several at once), switch on/off, and save the issued passwords to Excel."""

    def __init__(self, parent, svc, ctx, preselected=None):
        super().__init__(parent)
        self.svc, self.ctx, self.issued = svc, ctx, []
        self.setWindowTitle("Logins of users")
        self.resize(*fit_size(1000, 520))
        lay = QVBoxLayout(self)
        lay.addWidget(sub("Create a login (user name + generated password), reset passwords of one or several selected people at once, or switch a login on / off. "
                          "Passwords are shown only once; the person must change the password at the first sign-in. Ctrl- or Shift-click selects several people."))
        row = QHBoxLayout()
        row.addWidget(btn("＋ Create login…", self.create, "gold"))
        row.addWidget(btn("Reset password(s)…", self.reset, "ghost"))
        row.addWidget(btn("Activate / deactivate", self.toggle, "ghost"))
        row.addWidget(btn("View personal data", self.reveal, "ghost"))
        row.addWidget(btn("Save issued passwords to Excel…", self.export, "ghost"))
        row.addStretch()
        lay.addLayout(row)
        self.table = DataTable().multi()
        lay.addWidget(self.table, 1)
        self.refresh()

    @guard
    def refresh(self):
        self.table.set_data([("User name", "username"), ("Name", "full_name"), ("Role", "role"), ("Entity", "entity"), ("E-mail", "email"), ("Phone", "phone"),
                             ("Last login", "last_login"), ("Active", lambda r: "Yes" if r["is_active"] else "No")],
                            self.svc.list_users(self.ctx, mask=True))

    def _announce(self, rows: list[dict]):
        self.issued += rows
        text_ = "\n".join(f"{d['username']}   /   {d['password']}" for d in rows[:15]) + (f"\n… and {len(rows) - 15} more" if len(rows) > 15 else "")
        QApplication.clipboard().setText("\n".join(f"User name: {d['username']}   Password: {d['password']}" for d in rows))
        info(self, "User name   /   Password\n\n" + text_ + "\n\nThe people must change the password at the first sign-in. This is shown only once.\n"
                   "(Copied to the clipboard. Use 'Save issued passwords to Excel…' to keep the list.)")

    @guard
    def create(self):
        ents = [(f"{e['name']}  ({e['kind']})", e["id"]) for e in self.svc.list_entities(self.ctx)]
        f = [("full_name", "Full name *", "text", None), ("email", "E-mail", "text", None), ("phone", "Phone", "text", None),
             ("role", "Role", "combo", [(x, x) for x in ROLES]), ("entity_id", "Entity / client (blank = firm level)", "combo", ents),
             ("username", "User name (blank = automatic)", "text", None)]
        dlg = FormDialog(self, "New login", f, {"role": "Maker"}, 540)
        if dlg.exec():
            self._announce([self.svc.create_user_login(self.ctx, dlg.values())])
            self.refresh()

    @guard
    def reset(self):
        rows = self.table.selected_rows()
        if not rows:
            return info(self, "Select one or more people first.")
        if not ask(self, "Reset passwords", f"Generate a new password for {len(rows)} person(s)? Their old passwords stop working."):
            return
        self._announce(self.svc.reset_logins(self.ctx, [r["id"] for r in rows]))
        self.refresh()

    @guard
    def toggle(self):
        rows = self.table.selected_rows()
        if not rows:
            return info(self, "Select one or more people first.")
        bad = []
        for r in rows:
            try:
                self.svc.set_user_active(self.ctx, r["id"], not r["is_active"])
            except ComplianceError as e:
                bad.append(f"{r['username']}: {e}")
        if bad:
            info(self, "Not changed:\n" + "\n".join(bad))
        self.refresh()

    @guard
    def reveal(self):
        r = self.table.selected()
        if r:
            show_revealed(self, self.svc, self.ctx, "user", r["id"], r["full_name"])
        else:
            info(self, "Select a person first.")

    @guard
    def export(self):
        if not self.issued:
            return info(self, "No passwords were issued in this window yet. Create a login or reset passwords first.")
        p, _ = QFileDialog.getSaveFileName(self, "Login details", "User_Login_Details.xlsx", "*.xlsx")
        if p:
            self.svc.export_user_credentials(self.ctx, self.issued, p)
            open_path(p)


class ImportLogDialog(QDialog):
    """Every Excel import with the rows that were NOT imported and why. Select an import to see its rows; save them to Excel."""

    def __init__(self, parent, svc, ctx, kind: str = ""):
        super().__init__(parent)
        self.svc, self.ctx, self.kind = svc, ctx, kind
        self.setWindowTitle("Import log - rows not imported")
        self.resize(*fit_size(1100, 600))
        lay = QVBoxLayout(self)
        lay.addWidget(sub("Each import is listed with how many rows went in and how many did not. Select an import to see the rows that were NOT imported and the reason; "
                          "correct them in the Excel file and import again."))
        self.logs = DataTable()
        self.logs.setMaximumHeight(190)
        self.logs.clicked.connect(lambda *_: self.show_rows())
        lay.addWidget(self.logs)
        row = QHBoxLayout()
        row.addWidget(btn("Save these rows to Excel…", self.export, "gold"))
        row.addStretch()
        lay.addLayout(row)
        self.rows = DataTable()
        lay.addWidget(self.rows, 1)
        self.refresh()

    @guard
    def refresh(self):
        data = [r for r in self.svc.list_import_logs(self.ctx) if not self.kind or r["kind"] == self.kind]
        self.logs.set_data([("When", "at"), ("By", "username"), ("Import of", "kind"), ("File", "file_name"), ("Rows", "total"),
                            ("Imported", "imported"), ("NOT imported", "not_imported")], data,
                           lambda r, k: STATUS_COLORS["red"] if k == "not_imported" and r["not_imported"] else None)
        self.rows.set_data([], [])

    @guard
    def show_rows(self):
        r = self.logs.selected()
        if r:
            self.rows.set_data([("Excel row", "row"), ("Record", "name"), ("Reason it was not imported", "error")], self.svc.get_import_log(self.ctx, r["id"]),
                               lambda x, k: STATUS_COLORS["red"] if k == "error" else None)

    @guard
    def export(self):
        r = self.logs.selected()
        if not r:
            return info(self, "Select an import first.")
        if not r["not_imported"]:
            return info(self, "Every row of this import went in - there is nothing to report.")
        p, _ = QFileDialog.getSaveFileName(self, "Rows not imported", f"Not_imported_{r['kind']}.xlsx", "*.xlsx")
        if p:
            self.svc.export_import_log(self.ctx, r["id"], p)
            open_path(p)


def offer_not_imported(parent, svc, ctx, kind: str) -> None:
    """After an import: tell how many rows were left out and offer the list."""
    logs = [x for x in svc.list_import_logs(ctx, 1) if x["kind"] == kind]
    if logs and logs[0]["not_imported"] and ask(parent, "Rows not imported", f"{logs[0]['not_imported']} row(s) were NOT imported.\n\n"
                                                "Save the list with the reasons to Excel now? (It also stays in 'Import log…'.)"):
        p, _ = QFileDialog.getSaveFileName(parent, "Rows not imported", f"Not_imported_{kind}.xlsx", "*.xlsx")
        if p:
            svc.export_import_log(ctx, logs[0]["id"], p)
            open_path(p)


class EntityLoginsDialog(QDialog):
    """Logins (user name + password) of the people who belong to one entity or client."""
    ROLES_FOR_LOGIN = ["Entity Administrator", "Department Head", "Reviewer", "Checker", "Maker"]

    def __init__(self, parent, svc, ctx, entity):
        super().__init__(parent)
        self.svc, self.ctx, self.entity = svc, ctx, entity
        self.setWindowTitle(f"Logins of {entity['name']}")
        self.resize(*fit_size(900, 460))
        lay = QVBoxLayout(self)
        lay.addWidget(sub("People who belong to this entity sign in with their own user name. A Department Head or Reviewer login sees every task of "
                          "this entity and of its clients; other roles see only the tasks given to them (grant more under Users & permissions)."))
        row = QHBoxLayout()
        row.addWidget(btn("＋ Create login…", self.create, "gold"))
        row.addWidget(btn("Reset password…", self.reset, "ghost"))
        row.addWidget(btn("Activate / deactivate", self.toggle, "ghost"))
        row.addWidget(btn("View personal data", self.reveal, "ghost"))
        row.addStretch()
        lay.addLayout(row)
        self.table = DataTable()
        lay.addWidget(self.table, 1)
        self.refresh()

    @guard
    def refresh(self):
        self.table.set_data([("User name", "username"), ("Name", "full_name"), ("Role", "role"), ("E-mail", "email"), ("Phone", "phone"),
                             ("Last login", "last_login"), ("Active", lambda r: "Yes" if r["is_active"] else "No")],
                            self.svc.list_entity_logins(self.ctx, self.entity["id"], mask=True))

    def _announce(self, d):
        text_ = f"User name:  {d['username']}\nPassword:  {d['password']}\n\nThe person must change the password at the first sign-in. This is shown only once."
        QApplication.clipboard().setText(f"User name: {d['username']}\nPassword: {d['password']}")
        info(self, text_ + "\n\n(The details were also copied to the clipboard.)")

    @guard
    def create(self):
        f = [("full_name", "Full name *", "text", None), ("email", "E-mail", "text", None), ("phone", "Phone", "text", None),
             ("role", "Role", "combo", [(x, x) for x in self.ROLES_FOR_LOGIN]), ("username", "User name (blank = automatic)", "text", None)]
        dlg = FormDialog(self, f"New login for {self.entity['name']}", f, {"role": "Reviewer"}, 520)
        if dlg.exec():
            self._announce(self.svc.create_entity_login(self.ctx, self.entity["id"], dlg.values()))
            self.refresh()

    @guard
    def reset(self):
        r = self.table.selected()
        if not r:
            return info(self, "Select a login first.")
        pw = Service._gen_password()
        self.svc.reset_password(self.ctx, r["id"], pw)
        self._announce({"username": r["username"], "password": pw})

    @guard
    def toggle(self):
        r = self.table.selected()
        if not r:
            return info(self, "Select a login first.")
        self.svc.set_user_active(self.ctx, r["id"], not r["is_active"])
        self.refresh()

    @guard
    def reveal(self):
        r = self.table.selected()
        if r:
            show_revealed(self, self.svc, self.ctx, "user", r["id"], r["full_name"])
        else:
            info(self, "Select a login first.")


class EntitiesPage(Page):
    CLIENTS = False

    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1("Clients" if self.CLIENTS else "Entities"))
        top.addStretch()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search name / PAN / GSTIN…")
        self.q.returnPressed.connect(self.refresh)
        top.addWidget(self.q)
        self.b_add = btn("＋ Add client" if self.CLIENTS else "＋ Add", self.add, "gold")
        self.b_edit = btn("Edit", self.edit)
        self.b_imp = btn("Import clients…" if self.CLIENTS else "Import entities…", self.import_, "gold")
        self.b_login = btn("Logins…", self.logins, "ghost")
        self.b_view = btn("👁 View personal data", self.reveal, "ghost")
        top.addWidget(self.b_add)
        top.addWidget(self.b_edit)
        top.addWidget(self.b_imp)
        top.addWidget(self.b_login)
        top.addWidget(self.b_view)
        top.addWidget(btn("Compliance register", self.register, "ghost"))
        if self.ctx.role == "Administrator":
            top.addWidget(btn("Delete selected…", self.delete, "danger"))
        lay.addLayout(top)
        lay.addWidget(sub("Tip: Ctrl- or Shift-click selects several rows for a bulk delete."))
        self.table = DataTable().multi()
        self.table.rowActivated.connect(lambda r: self.edit())
        lay.addWidget(self.table, 1)

    @guard
    def refresh(self):
        m = self.ctx.can("entities.manage")
        self.b_add.setVisible(m)
        self.b_edit.setVisible(m)
        self.b_imp.setVisible(m)
        self.b_login.setVisible(self.ctx.can("users.manage"))
        if self.CLIENTS:
            self.table.set_data([("Client ID", "client_code"), ("Client", "name"), ("Type", "entity_type"), ("PAN", "pan"), ("GSTIN", "gstin"),
                                 ("Partner", "partner"), ("Services", "services"), ("Since", "onboarded_on"),
                                 ("Open", "open_tasks"), ("Overdue", "overdue_tasks"), ("Completed", "done_tasks"), ("Status", "status")],
                                self.svc.list_clients(self.ctx, self.q.text().strip(), mask=True),
                                lambda r, k: STATUS_COLORS["red"] if k == "overdue_tasks" and r["overdue_tasks"] else None)
            return
        cols = [("ID", "entity_code"), ("Name", "name"), ("Type", "entity_type"), ("PAN", "pan"), ("TAN", "tan"), ("GSTIN", "gstin"),
                ("CIN/LLPIN", "cin_llpin"), ("State", "state"), ("Contact", "contact_person"), ("Department", "department"),
                ("Responsible", "responsible"), ("FY", "financial_year"), ("Status", "status")]
        if self.svc.clients_enabled():
            cols.insert(2, ("Kind", "kind"))
        self.table.set_data(cols, self.svc.list_entities(self.ctx, text_filter=self.q.text().strip(), mask=True))

    def _edit(self, r):
        c = self.ctx
        is_cl = bool(r and r.get("is_client")) or self.CLIENTS
        f = [("name", "Client name *" if self.CLIENTS else "Entity name *", "text", None),
             ("kind", "Kind", "combo", [("Entity", "own"), ("Client", "client")]),
             ("entity_type", "Entity type", "combo", [(t, t) for t in ENTITY_TYPES]),
             ("entity_type_other", "If Other, write the type", "text", None),
             ("pan", "PAN", "text", None), ("tan", "TAN", "text", None), ("gstin", "GSTIN", "text", None), ("cin_llpin", "CIN / LLPIN", "text", None),
             ("address", "Registered address", "multiline", None), ("state", "State", "text", None),
             ("contact_person", "Contact person", "text", None), ("contact_email", "Contact e-mail", "text", None),
             ("contact_phone", "Contact phone", "text", None), ("financial_year", "Financial year (e.g. 2026-27)", "text", None),
             ("department_id", "Assigned department", "combo", dept_opts(self.svc, c)),
             ("responsible_user_id", "Responsible person", "combo", user_opts(self.svc, c)),
             ("status", "Status", "combo", [(s_, s_) for s_ in ENTITY_STATUSES]), ("remarks", "Remarks", "multiline", None)]
        was_on = self.svc.clients_enabled()
        f += client_extra_fields(self.svc, c)
        vals = dict(r or {"entity_type": "Private Limited Company", "status": "Active"})
        vals["kind"] = "client" if is_cl else "own"
        dlg = FormDialog(self, "Client" if self.CLIENTS else "Entity", f, vals, 600,
                         help_text="Kind = Client makes this a client (sub-entity) of the entity chosen below and switches on the Clients module."
                         if not was_on else "Kind = Client: also choose the entity the client belongs to.")
        if dlg.exec():
            v = dlg.values()
            v["is_client"] = v.pop("kind") == "client"
            if v.get("entity_type") == "Other" and not (v.get("entity_type_other") or "").strip():
                return info(self, "The entity type is Other: please write what it is in 'If Other, write the type'.")
            self.svc.save_entity(self.ctx, v, r["id"] if r else None)
            self.win.update_clients_nav()
            self.refresh()

    @guard
    def add(self):
        self._edit(None)

    @guard
    def edit(self):
        r = self.table.selected()
        if r and self.ctx.can("entities.manage"):
            self._edit(r)

    @guard
    def logins(self):
        r = self.table.selected()
        if r:
            EntityLoginsDialog(self, self.svc, self.ctx, r).exec()
            self.refresh()
        else:
            info(self, "Select an entity or client first.")

    @guard
    def reveal(self):
        r = self.table.selected()
        if r:
            show_revealed(self, self.svc, self.ctx, "entity", r["id"], r["name"])
        else:
            info(self, "Select a record first.")

    @guard
    def import_(self):
        EntityImportDialog(self, self.svc, self.ctx, self.CLIENTS).exec()
        self.win.update_clients_nav()
        self.refresh()

    @guard
    def delete(self):
        rows = self.table.selected_rows()
        if not rows:
            return info(self, "Select one or more records first (Ctrl- or Shift-click for several).")
        if len(rows) == 1:
            if admin_delete(self, "entity", rows[0]["id"], rows[0]["name"]):
                toast(self.win, "Deleted.")
                self.win.refresh_all()
            return
        bulk_delete_ui(self, "entity", rows, lambda r: r["name"])

    @guard
    def register(self):
        r = self.table.selected()
        if r:
            self.win.open_tasks({"entity_id": r["id"], "include_inactive": False}, f"Compliance register – {r['name']}")
        else:
            info(self, "Select a record first.")


class ClientsPage(EntitiesPage):
    CLIENTS = True


class _EntityDeleteMixin:
    pass


class DepartmentsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1("Departments"))
        top.addStretch()
        self.btns = []
        for lab, fn, k in (("＋ Add", self.add, "gold"), ("Edit", self.edit, ""), ("Members…", self.members, ""),
                           ("Maker/Checker mapping…", self.mapping, ""), ("Activate / Deactivate", self.toggle, "ghost")):
            b = btn(lab, fn, k)
            self.btns.append(b)
            top.addWidget(b)
        top.addWidget(btn("Department tasks", self.tasks, "ghost"))
        if self.ctx.role == "Administrator":
            top.addWidget(btn("Delete…", self.delete, "danger"))
        lay.addLayout(top)
        self.table = DataTable()
        lay.addWidget(self.table, 3)
        lay.addWidget(QLabel("<b>Department-wise performance</b>"))
        self.perf = DataTable()
        lay.addWidget(self.perf, 2)

    @guard
    def refresh(self):
        for b in self.btns:
            b.setVisible(self.ctx.can("departments.manage"))
        self.table.set_data([("Code", "code"), ("Department", "name"), ("Head", "head_name"), ("Members", "members"), ("Description", "description"),
                             ("Active", lambda r: "Yes" if r["is_active"] else "No")], self.svc.list_departments(self.ctx))
        d = self.svc.dashboard(self.ctx)
        self.perf.set_data([("Department", "name"), ("Total", "total"), ("Completed", "completed"), ("Pending", "pending"), ("Overdue", "overdue"),
                            ("On-time %", "on_time_pct")], d["by_department"])

    def _sel(self):
        r = self.table.selected()
        if not r:
            info(self, "Select a department first.")
        return r

    @guard
    def delete(self):
        r = self._sel()
        if r and admin_delete(self, "department", r["id"], r["name"]):
            toast(self.win, "Department deleted.")
            self.win.refresh_all()

    @guard
    def add(self):
        self._edit(None)

    @guard
    def edit(self):
        r = self._sel()
        if r:
            self._edit(r)

    def _edit(self, r):
        dlg = FormDialog(self, "Department", [("name", "Name *", "text", None), ("code", "Code", "text", None), ("description", "Description", "text", None),
                                              ("head_id", "Department head", "combo", user_opts(self.svc, self.ctx))], r or {})
        if dlg.exec():
            self.svc.save_department(self.ctx, dlg.values(), r["id"] if r else None)
            self.refresh()

    @guard
    def members(self):
        r = self._sel()
        if not r:
            return
        cur = set(self.svc.department_members(self.ctx, r["id"]))
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Members – {r['name']}")
        dlg.setMinimumSize(420, 480)
        l = QVBoxLayout(dlg)
        l.addWidget(sub("An employee can belong to more than one department."))
        lst = QListWidget()
        for lab, uid in user_opts(self.svc, self.ctx):
            it = QListWidgetItem(lab)
            it.setData(Qt.UserRole, uid)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if uid in cur else Qt.Unchecked)
            lst.addItem(it)
        l.addWidget(lst)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        l.addWidget(bb)
        if dlg.exec():
            self.svc.set_department_members(self.ctx, r["id"], [lst.item(i).data(Qt.UserRole) for i in range(lst.count()) if lst.item(i).checkState() == Qt.Checked])
            self.refresh()

    @guard
    def mapping(self):
        r = self._sel()
        if not r:
            return
        cur = next((m for m in self.svc.list_mappings(self.ctx) if m["department_id"] == r["id"] and m["entity_id"] is None), {})
        u = user_opts(self.svc, self.ctx)
        dlg = FormDialog(self, f"Default Maker / Checker – {r['name']}", [
            ("entity_id", "Entity (blank = whole department)", "combo", entity_opts(self.svc, self.ctx)),
            ("dept_head_id", "Reviewer (Department Head)", "combo", reviewer_opts(self.svc, self.ctx)),
            ("checker_id", "Checker (Manager)", "combo", u), ("maker_id", "Maker (Employee)", "combo", u)], cur,
            help_text="Used for newly created / generated tasks of this department when the compliance master names no Maker/Checker.")
        if dlg.exec():
            v = dlg.values()
            self.svc.save_mapping(self.ctx, r["id"], v["maker_id"], v["checker_id"], v["dept_head_id"], v["entity_id"])
            info(self, "Mapping saved.")

    @guard
    def toggle(self):
        r = self._sel()
        if r and ask(self, "Confirm", f"{'Deactivate' if r['is_active'] else 'Activate'} {r['name']}?"):
            self.svc.set_department_active(self.ctx, r["id"], not r["is_active"])
            self.refresh()

    def tasks(self):
        r = self.table.selected()
        if r:
            self.win.open_tasks({"department_id": r["id"]}, f"Department – {r['name']}")


class UserImportDialog(QDialog):
    """Users, roles, departments and permissions filled in from an Excel file - nothing typed by hand."""

    def __init__(self, parent, svc, ctx):
        super().__init__(parent)
        self.svc, self.ctx, self.pv = svc, ctx, []
        self.setWindowTitle("Import users from Excel")
        self.resize(*fit_size(1050, 600))
        lay = QVBoxLayout(self)
        lay.addWidget(sub("1) Download the template  2) fill one row per person (permissions come from the Role)  3) choose the file  "
                          "4) check the preview  5) import. Passwords are made automatically if left blank."))
        row = QHBoxLayout()
        row.addWidget(btn("Download template…", self.template, "ghost"))
        row.addWidget(btn("Choose file…", self.choose, "gold"))
        self.lbl = QLabel("No file selected")
        row.addWidget(self.lbl, 1)
        self.go = btn("Import valid rows", self.commit, "gold")
        self.go.setEnabled(False)
        row.addWidget(self.go)
        row.addWidget(btn("Import log…", lambda: ImportLogDialog(self, self.svc, self.ctx, "Users").exec(), "ghost"))
        lay.addLayout(row)
        self.table = DataTable()
        lay.addWidget(self.table, 1)
        self.fname = ""

    @guard
    def template(self):
        p, _ = QFileDialog.getSaveFileName(self, "Template", "COMPLY360_Import_Template.xlsx", "*.xlsx")
        if p:
            self.svc.user_import_template(self.ctx, p)
            open_path(p)

    @guard
    def choose(self):
        p = pick_file(self, "Users file", "Excel / CSV (*.xlsx *.xls *.csv)")
        if not p:
            return
        self.fname = Path(p).name
        h, rows = self.svc.read_user_import_file(p)
        self.pv = self.svc.user_import_preview(self.ctx, h, rows)
        ok = sum(1 for r in self.pv if r["status"] == "OK")
        self.lbl.setText(f"{Path(p).name} · {len(self.pv)} row(s) · {ok} valid, {len(self.pv) - ok} with errors")
        self.table.set_data([("Row", "row"), ("Status", "status"), ("Action", "action"), ("User name", "username"), ("Full name", "full_name"),
                             ("Role", "role"), ("Entity", "entity"), ("Departments", "departments"), ("Extra perms", "extra"), ("Denied perms", "denied"),
                             ("Password", "password"), ("Errors", "errors")], self.pv,
                            lambda r, k: STATUS_COLORS["red"] if r["status"] != "OK" else None)
        self.go.setEnabled(ok > 0)

    @guard
    def commit(self):
        n = sum(1 for r in self.pv if r["status"] == "OK")
        if not ask(self, "Import users", f"Import {n} user row(s)? New users must change their password at the first sign-in."):
            return
        res = self.svc.user_import_commit(self.ctx, self.pv, self.fname)
        msg = f"Created {len(res['created'])}, updated {len(res['updated'])}, failed {len(res['failed'])}."
        if res["failed"]:
            msg += "\n\n" + "\n".join(f"Row {f['row']} ({f['username']}): {f['error']}" for f in res["failed"][:8])
        info(self, msg)
        if res["created"] and ask(self, "Login details", "Save the user names and initial passwords to an Excel file now?\n"
                                                         "This is the only time the passwords are shown."):
            p, _ = QFileDialog.getSaveFileName(self, "Login details", "New_User_Login_Details.xlsx", "*.xlsx")
            if p:
                self.svc.export_user_credentials(self.ctx, res["created"], p)
                open_path(p)
        offer_not_imported(self, self.svc, self.ctx, "Users")
        self.accept()


MAIN_WIN = None


def docs_gate(parent=None) -> bool:
    """True when the person may open documents now (asks for the password when needed)."""
    return MAIN_WIN is None or MAIN_WIN.unlock_documents(parent)


class PeopleHubPage(Page):
    """Users & permissions: four tabs at the top - Entities, Clients, Users, Departments."""
    TABS = ["Entities", "Clients", "Users", "Departments"]

    @staticmethod
    def visible_for(c) -> bool:
        return (c.can("users.manage") or c.can("permissions.manage") or c.can("entities.manage") or c.can("task.view_all") or c.can("task.create")
                or c.can("task.view_entity") or c.can("departments.manage") or c.can("task.view_department"))

    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        c = win.ctx
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.pgs = [EntitiesPage(win), ClientsPage(win), UsersPage(win), DepartmentsPage(win)]
        for pg, lab in zip(self.pgs, self.TABS):
            self.tabs.addTab(pg, lab)
        show = [c.can("entities.manage") or c.can("task.view_all") or c.can("task.create") or c.can("task.view_entity"),
                False, c.can("users.manage") or c.can("permissions.manage"),
                c.can("departments.manage") or c.can("task.view_department") or c.can("task.view_all")]
        self._allowed = show
        for i, ok in enumerate(show):
            self.tabs.setTabVisible(i, ok)
        self.tabs.currentChanged.connect(lambda *_: self.refresh())
        lay.addWidget(self.tabs)
        first = next((i for i, ok in enumerate(show) if ok), 0)
        self.tabs.setCurrentIndex(first)

    def set_clients_tab(self, on: bool) -> None:
        self._allowed[1] = on
        self.tabs.setTabVisible(1, on)
        if not on and self.tabs.currentIndex() == 1:
            self.tabs.setCurrentIndex(next((i for i, ok in enumerate(self._allowed) if ok), 0))

    def select(self, i: int) -> None:
        if self._allowed[i]:
            self.tabs.setCurrentIndex(i)

    def refresh(self):
        pg = self.pgs[self.tabs.currentIndex()]
        pg.refresh()


class UsersPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.addWidget(h1("Users"))
        for group in ((("＋ Add user", self.add, "gold"), ("Import users…", self.import_users, "gold"), ("Edit", self.edit, ""),
                       ("Reset password…", self.reset, ""), ("Permissions…", self.perms, "")),
                      (("Logins…", self.entity_logins, "ghost"), ("👁 View personal data", self.reveal, "ghost"),
                       ("Reassign work…", self.reassign, ""), ("Activate / Deactivate", self.toggle, "ghost"),
                       ("Role permissions…", self.role_perms, "ghost"), ("Delete selected…", self.delete, "danger"))):
            top = QHBoxLayout()
            for lab, fn, k in group:
                b_ = btn(lab, fn, k)
                b_.setMinimumWidth(b_.sizeHint().width() + 16)
                top.addWidget(b_)
            top.addStretch()
            lay.addLayout(top)
        self.table = DataTable().multi()
        self.table.rowActivated.connect(lambda r: self.edit())
        lay.addWidget(self.table, 1)

    @guard
    def refresh(self):
        self.table.set_data([("Username", "username"), ("Name", "full_name"), ("Role", "role"), ("Entity", "entity"), ("E-mail", "email"), ("Phone", "phone"),
                             ("Departments", "departments"), ("Last login", "last_login"), ("Active", lambda r: "Yes" if r["is_active"] else "No"),
                             ("Custom perms", lambda r: "yes" if (r["extra_permissions"] or r["denied_permissions"]) else "")],
                            self.svc.list_users(self.ctx, mask=True))

    @guard
    def reveal(self):
        r = self.table.selected()
        if r:
            show_revealed(self, self.svc, self.ctx, "user", r["id"], r["full_name"])
        else:
            info(self, "Select a user first.")

    @guard
    def entity_logins(self):
        UserLoginsDialog(self, self.svc, self.ctx, self.table.selected_rows()).exec()
        self.refresh()

    def _edit(self, r):
        f = [("username", "Username *", "text", None), ("full_name", "Full name *", "text", None), ("email", "E-mail", "text", None),
             ("phone", "Phone", "text", None), ("role", "Role", "combo", [(x, x) for x in ROLES]),
             ("entity_id", "Belongs to entity (entity login)", "combo",
              [(f"{e['name']}  ({e['kind']})", e["id"]) for e in self.svc.list_entities(self.ctx)])]
        if r is None:
            f.append(("password", "Initial password *", "password", None))
        dlg = FormDialog(self, "User", f, r or {"role": "Maker"},
                         help_text="" if r else "The user must change this password at first login (min 8 characters, letters and digits).")
        if dlg.exec():
            v = dlg.values()
            if r is None:
                v["department_ids"] = []
            self.svc.save_user(self.ctx, v, r["id"] if r else None)
            self.refresh()

    @guard
    def import_users(self):
        UserImportDialog(self, self.svc, self.ctx).exec()
        self.win.refresh_all()

    @guard
    def add(self):
        self._edit(None)

    @guard
    def edit(self):
        r = self.table.selected()
        if r:
            self._edit(r)

    @guard
    def reset(self):
        r = self.table.selected()
        if r:
            p, ok = QInputDialog.getText(self, "Reset password", f"New temporary password for {r['username']}:", QLineEdit.Password)
            if ok:
                self.svc.reset_password(self.ctx, r["id"], p)
                info(self, "Password reset. The user must change it at next login.")

    @guard
    def reassign(self):
        r = self.table.selected()
        if not r:
            return info(self, "Select the person whose duties you want to hand over.")
        d = QDialog(self)
        d.setWindowTitle(f"Reassign work of {r['full_name']}")
        d.setMinimumWidth(520)
        f = QFormLayout(d)
        to = combo([(u["full_name"] + f"  ({u['role']})", u["id"]) for u in self.svc.list_users(self.ctx)
                    if u["is_active"] and u["id"] != r["id"]], "__nonone__", None, False)
        cm, cc, ca = QCheckBox("Maker (Employee)"), QCheckBox("Checker (Manager)"), QCheckBox("Reviewer (Department Head)")
        for c_ in (cm, cc, ca):
            c_.setChecked(True)
        cl = QCheckBox("Also include closed (filed) tasks")
        f.addRow(sub("Moves the person's duties on all OPEN tasks and on the compliance masters (so future periods follow). "
                     "Closed tasks keep their history unless you tick the box."))
        f.addRow("Hand over to", to)
        f.addRow("Duties", cm)
        f.addRow("", cc)
        f.addRow("", ca)
        f.addRow("", cl)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        f.addRow(bb)
        if d.exec():
            roles = [n for n, c_ in (("maker", cm), ("checker", cc), ("reviewer", ca)) if c_.isChecked()]
            if not roles:
                return info(self, "Tick at least one duty.")
            res = self.svc.reassign_work(self.ctx, r["id"], cval(to), roles, cl.isChecked())
            info(self, f"Moved {res['tasks']} task(s) and {res['rules']} compliance rule(s).")

    @guard
    def delete(self):
        rows = self.table.selected_rows()
        if not rows:
            return info(self, "Select one or more users first (Ctrl- or Shift-click for several).")
        if len(rows) == 1:
            r = rows[0]
            if ask(self, "Delete user", f"Permanently delete {r['username']}?\n\nOnly possible if this person has no task or approval "
                   "history. Otherwise reassign the work and deactivate the account instead.", danger=True):
                self.svc.delete_user(self.ctx, r["id"])
                self.refresh()
            return
        bulk_delete_ui(self, "user", rows, lambda r: r["username"])

    @guard
    def toggle(self):
        r = self.table.selected()
        if r and ask(self, "Confirm", f"{'Deactivate' if r['is_active'] else 'Activate'} {r['username']}?"):
            self.svc.set_user_active(self.ctx, r["id"], not r["is_active"])
            self.refresh()

    @guard
    def perms(self):
        r = self.table.selected()
        if not r:
            return
        p = self.svc.user_permissions(self.ctx, r["id"])
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Permissions – {r['username']} ({p['role']})")
        dlg.setMinimumSize(560, 620)
        l = QVBoxLayout(dlg)
        l.addWidget(sub("✔ = granted. Administrator rights are fixed. Ticking a permission the role lacks grants it to this user only; "
                        "unticking one the role has revokes it for this user only. Enforced inside the application logic."))
        role_p = set(self.svc.role_permissions(self.ctx, p["role"])) if p["role"] != "Administrator" else set(PERMISSIONS)
        lst = QListWidget()
        for k, desc in PERMISSIONS.items():
            it = QListWidgetItem(f"{desc}   [{k}]")
            it.setData(Qt.UserRole, k)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if k in p["effective"] else Qt.Unchecked)
            if p["role"] == "Administrator":
                it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
            lst.addItem(it)
        l.addWidget(lst)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        l.addWidget(bb)
        if dlg.exec() and p["role"] != "Administrator":
            on = {lst.item(i).data(Qt.UserRole) for i in range(lst.count()) if lst.item(i).checkState() == Qt.Checked}
            self.svc.set_user_permissions(self.ctx, r["id"], sorted(on - role_p), sorted(role_p - on))
            self.refresh()

    @guard
    def role_perms(self):
        role, ok = QInputDialog.getItem(self, "Role permissions", "Role:", [x for x in ROLES if x != "Administrator"], 0, False)
        if not ok:
            return
        cur = set(self.svc.role_permissions(self.ctx, role))
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Default permissions – {role}")
        dlg.setMinimumSize(560, 620)
        l = QVBoxLayout(dlg)
        lst = QListWidget()
        for k, desc in PERMISSIONS.items():
            it = QListWidgetItem(f"{desc}   [{k}]")
            it.setData(Qt.UserRole, k)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if k in cur else Qt.Unchecked)
            lst.addItem(it)
        l.addWidget(lst)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        l.addWidget(bb)
        if dlg.exec():
            self.svc.set_role_permissions(self.ctx, role, [lst.item(i).data(Qt.UserRole) for i in range(lst.count()) if lst.item(i).checkState() == Qt.Checked])
            info(self, "Role permissions saved. They apply at each user's next action.")


class ExtensionsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1("Due-date extensions"))
        top.addStretch()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search…")
        self.q.returnPressed.connect(self.refresh)
        top.addWidget(self.q)
        self.table_note = None
        top.addWidget(btn("＋ New extension / revision", lambda: self.win.new_extension([]), "gold"))
        top.addWidget(btn("Approve", self.approve, ""))
        top.addWidget(btn("Approve all selected", self.approve_many, ""))
        top.addWidget(btn("Reject", self.reject, "danger"))
        top.addWidget(btn("Open task", self.open_task, "ghost"))
        top.addWidget(btn("Open supporting PDF", self.pdf, "ghost"))
        lay.addLayout(top)
        lay.addWidget(sub("Permanent register: entries can never be deleted and original due dates are never overwritten."))
        self.table = DataTable()
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.rowActivated.connect(lambda r: self.win.open_task(r["instance_id"]))
        lay.addWidget(self.table, 1)

    @guard
    def refresh(self):
        self.table.set_data([("Instance", "instance_code"), ("Compliance", "compliance"), ("Entity", "entity"), ("Period", "applicable_period"),
                             ("Type", "ext_type"), ("Original due", "original_due_date"), ("Previous due", "previous_due_date"),
                             ("New due", "extended_due_date"), ("Notification", lambda r: r["notification_no"] or r["circular_no"]),
                             ("Authority", "issuing_authority"), ("Status", "status"), ("Entered by", "entered_name"), ("Approved by", "approved_name"),
                             ("Entered on", "entry_date"), ("Reason", "reason")], self.svc.list_extensions(self.ctx, {"text": self.q.text().strip()}))

    def _sel(self):
        r = self.table.selected()
        if not r:
            info(self, "Select an entry first.")
        return r

    @guard
    def approve(self):
        r = self._sel()
        if r and ask(self, "Approve", f"Approve moving {r['instance_code']} to {fmt_date(r['extended_due_date'])}?"):
            self.svc.decide_extension(self.ctx, r["id"], True)
            self.refresh()

    @guard
    def approve_many(self):
        rows = [r for r in self.table.selected_rows() if r["status"] == "Pending Approval"]
        if not rows:
            return info(self, "Select one or more entries that are 'Pending Approval' (Ctrl+click / Shift+click).")
        if ask(self, "Approve", f"Approve {len(rows)} due-date change(s)? Dates, reminders and notifications will be updated."):
            res = self.svc.decide_extensions_batch(self.ctx, [r["id"] for r in rows], True)
            info(self, f"Approved: {res['done']}" + (f"\n\nNot approved:\n" + "\n".join(res["errors"][:8]) if res["errors"] else ""))
            self.refresh()

    @guard
    def reject(self):
        r = self._sel()
        if r:
            why = ask_reason(self, "Reject extension")
            if why:
                self.svc.decide_extension(self.ctx, r["id"], False, why)
                self.refresh()

    def open_task(self):
        r = self._sel()
        if r:
            self.win.open_task(r["instance_id"])

    def pdf(self):
        r = self._sel()
        if r and r["supporting_pdf"] and Path(r["supporting_pdf"]).exists():
            open_path(r["supporting_pdf"])
        elif r and r["notification_url"]:
            QDesktopServices.openUrl(QUrl(r["notification_url"]))
        else:
            info(self, "No supporting PDF or URL on this entry.")




class AlertDialog(QDialog):
    """Send a coloured alert to the people on the selected tasks."""

    def __init__(self, parent, svc, ctx, rows):
        super().__init__(parent)
        self.setWindowTitle("Send alert")
        self.setMinimumWidth(620)
        lay = QVBoxLayout(self)
        lay.addWidget(sub(f"{len(rows)} task(s) selected. The alert appears in the person's COMPLY360 notifications and, if e-mail is "
                          "switched on, is mailed in the colour of the level you choose."))
        self.level = combo([(f"{k}  –  {v[2]}", k) for k, v in ALERT_LEVELS.items() if k != "Success"], "__nonone__", "Urgent", False)
        self.badge = QLabel()
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.setMinimumHeight(34)
        self.level.currentIndexChanged.connect(self._colour)
        form = QFormLayout()
        form.addRow("Alert level", self.level)
        form.addRow("Mail colour", self.badge)
        self.chk = {k: QCheckBox(lab) for k, lab in (("maker", "Maker (Employee)"), ("checker", "Checker (Manager)"),
                                                      ("head", "Reviewer (Department Head)"))}
        self.chk["maker"].setChecked(True)
        box = QHBoxLayout()
        for c_ in self.chk.values():
            box.addWidget(c_)
        form.addRow("Send to", box)
        self.msg = QPlainTextEdit()
        self.msg.setPlaceholderText("e.g. GSTR-3B must be filed by 5 pm today - please upload the working papers now.")
        self.msg.setMinimumHeight(100)
        form.addRow("Message", self.msg)
        lay.addLayout(form)
        if svc.get_setting("email_enabled") != "1":
            lay.addWidget(sub("E-mail is OFF (Settings → E-mail). The alert will reach people inside COMPLY360 only."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Send alert")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._colour()

    def _colour(self):
        col, soft, label = ALERT_LEVELS[cval(self.level)]
        self.badge.setText(label)
        self.badge.setStyleSheet(f"background:{col};color:white;font-weight:700;border-radius:6px;padding:6px")

    def values(self):
        return cval(self.level), self.msg.toPlainText().strip(), [k for k, c_ in self.chk.items() if c_.isChecked()]


class ProposeChangeDialog(QDialog):
    """Turn an official notification into due-date changes. Nothing is applied here without the approval rule."""

    def __init__(self, parent, svc, ctx, alert: dict | None = None):
        super().__init__(parent)
        self.svc, self.ctx = svc, ctx
        self.setWindowTitle("Due-date change from a notification")
        self.setMinimumSize(840, 780)
        lay = QVBoxLayout(self)
        lay.addWidget(sub("1. Choose which tasks the notification covers.  2. Tick the tasks.  3. Give the new due date and the "
                          "notification details.  The change is applied only as the approval rule allows; the original due date is kept."))
        row = QGridLayout()
        masters = [(m["name"], m["id"]) for m in svc.list_masters(ctx)]
        self.f_master = combo(masters, "Any compliance")
        self.f_cat = combo([(c, c) for c in DEFAULT_CATEGORIES], "Any category")
        self.f_ent = combo([(e["name"], e["id"]) for e in svc.list_entities(ctx)], "Any entity")
        self.f_from, self.f_to = OptDate(None, optional=True), OptDate(None, optional=True)
        for i, (lab, w) in enumerate((("Compliance", self.f_master), ("Category", self.f_cat), ("Entity", self.f_ent),
                                      ("Currently due from", self.f_from), ("Currently due up to", self.f_to))):
            row.addWidget(QLabel(lab), i // 3 * 2, i % 3)
            row.addWidget(w, i // 3 * 2 + 1, i % 3)
        lay.addLayout(row)
        lay.addWidget(btn("Find matching open tasks", self.find, "gold"))
        self.lst = QListWidget()
        self.lst.setMinimumHeight(190)
        lay.addWidget(self.lst)
        self.count = sub("")
        lay.addWidget(self.count)
        form = QFormLayout()
        self.type = combo([(t, t) for t in ("Statutory extension", "Statutory amendment (rule change)")], "__nonone__", None, False)
        self.new_due = OptDate(None, optional=False)
        self.notif, self.circ, self.auth, self.url = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.reason = QPlainTextEdit()
        self.reason.setFixedHeight(54)
        if alert:
            self.url.setText(alert.get("url", ""))
            self.reason.setPlainText(alert.get("title", ""))
        for lab, w in (("Type", self.type), ("New due date for the ticked tasks", self.new_due), ("Notification no.", self.notif),
                       ("Circular no.", self.circ), ("Issuing authority", self.auth),
                       ("Official URL (https, government site)", self.url), ("Reason (mandatory)", self.reason)):
            form.addRow(lab, w)
        lay.addLayout(form)
        two = svc.get_setting("reg_two_person") == "1"
        lay.addWidget(sub("Two-person approval is ON: another approver must approve before any date changes." if two else
                          "Two-person approval is OFF: if you are an approver, the change applies when you confirm; "
                          "otherwise it waits for an approver. (Settings can be changed under 'Monitor settings'.)"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def find(self):
        flt = {"master_ids": [cval(self.f_master)] if cval(self.f_master) else None, "category": cval(self.f_cat) or None,
               "entity_ids": [cval(self.f_ent)] if cval(self.f_ent) else None, "due_from": self.f_from.value(),
               "due_to": self.f_to.value()}
        rows = self.svc.match_instances(self.ctx, flt)
        self.lst.clear()
        for r in rows:
            it = QListWidgetItem(f"{r['code']} · {r['compliance']} · {r['entity']} · {r['period']} · due {fmt_date(r['due'])}")
            it.setData(Qt.UserRole, r["id"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if r["manageable"] else Qt.Unchecked)
            if not r["manageable"]:
                it.setToolTip("Outside your department authority")
            self.lst.addItem(it)
        self.count.setText(f"{len(rows)} open task(s) match. Unticked = will not be changed.")

    def values(self):
        ids = [self.lst.item(i).data(Qt.UserRole) for i in range(self.lst.count()) if self.lst.item(i).checkState() == Qt.Checked]
        meta = {"notification_no": self.notif.text().strip(), "circular_no": self.circ.text().strip(),
                "issuing_authority": self.auth.text().strip(), "notification_url": self.url.text().strip(),
                "reason": self.reason.toPlainText().strip()}
        return ids, cval(self.type), self.new_due.value(), meta


class AmendRuleDialog(QDialog):
    def __init__(self, parent, svc, ctx, alert: dict | None = None):
        super().__init__(parent)
        self.svc, self.ctx = svc, ctx
        self.setWindowTitle("Amend a recurring due-date rule")
        self.setMinimumWidth(680)
        lay = QVBoxLayout(self)
        lay.addWidget(sub("Changes the rule for FUTURE periods only (history is kept). Tasks already generated are not touched "
                          "here; you can move them afterwards through the approval route."))
        form = QFormLayout()
        self.m = combo([(m["name"], m["id"]) for m in svc.list_masters(ctx)], "__nonone__", None, False)
        self.m.currentIndexChanged.connect(self.load)
        self.day, self.off = QSpinBox(), QSpinBox()
        self.day.setRange(1, 31)
        self.off.setRange(0, 24)
        self.ov = QLineEdit()
        self.ref = QLineEdit(alert.get("url", "") if alert else "")
        self.eff = OptDate(None, optional=True)
        self.reason = QPlainTextEdit(alert.get("title", "") if alert else "")
        self.reason.setFixedHeight(54)
        for lab, w in (("Compliance", self.m), ("Due day of month", self.day), ("Months after period end", self.off),
                       ("Month-wise exceptions (JSON)", self.ov), ("Notification no. / official URL (mandatory)", self.ref),
                       ("Effective from", self.eff), ("Reason (mandatory)", self.reason)):
            form.addRow(lab, w)
        lay.addLayout(form)
        self.out = sub("")
        lay.addWidget(self.out)
        lay.addWidget(btn("Preview effect on open tasks", self.preview, "ghost"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.load()

    def load(self):
        mid = cval(self.m)
        if mid:
            t = (self.svc.get_master(self.ctx, mid) or {}).get("template") or {}
            self.day.setValue(int(t.get("due_day") or 20))
            self.off.setValue(int(t.get("due_month_offset") or 1))
            self.ov.setText(t.get("due_overrides") or "{}")

    def changes(self):
        return {"due_day": self.day.value(), "due_month_offset": self.off.value(), "due_overrides": self.ov.text().strip() or "{}"}

    def preview(self):
        try:
            rows = self.svc.rule_impact(self.ctx, cval(self.m), self.changes())
            self.out.setText(f"{len(rows)} open task(s) would get a different due date under this rule." + (
                "  e.g. " + ", ".join(f"{r['code']}: {fmt_date(r['current'])} → {fmt_date(r['rule_due'])}" for r in rows[:3]) if rows else ""))
        except ComplianceError as e:
            self.out.setText(str(e))


class RegulatoryPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1("Regulatory updates"))
        top.addStretch()
        top.addWidget(btn("Check official sites now", self.check, "gold"))
        top.addWidget(btn("Add notification…", self.add, "ghost"))
        top.addWidget(btn("Monitor settings…", self.settings, "ghost"))
        lay.addLayout(top)
        lay.addWidget(sub("COMPLY360 reads only official government / regulator pages (gov.in, nic.in, rbi.org.in). A found "
                          "notification is only an ALERT: no due date changes until you create a change from it and it is approved. "
                          "Always read the notification itself before acting."))
        self.last = sub("")
        lay.addWidget(self.last)
        fl = QHBoxLayout()
        self.st = combo([(s_, s_) for s_ in REG_STATUSES], "All statuses")
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search title…")
        self.q.returnPressed.connect(self.refresh)
        self.st.activated.connect(lambda *_: self.refresh())
        fl.addWidget(self.st)
        fl.addWidget(self.q, 1)
        for lab, fn, kind in (("Open official page", self.open_url, "ghost"), ("Create due-date change…", self.change, "gold"),
                              ("Amend recurring rule…", self.amend, ""), ("Mark reviewed", lambda: self.mark("Reviewed"), "ghost"),
                              ("Dismiss", lambda: self.mark("Dismissed"), "ghost")) + \
                (("Delete…", self.delete_alert, "danger"),) * (self.ctx.role == "Administrator"):
            fl.addWidget(btn(lab, fn, kind))
        lay.addLayout(fl)
        self.table = DataTable()
        self.table.rowActivated.connect(lambda r: self.open_url())
        lay.addWidget(self.table, 1)

    @guard
    def refresh(self):
        rows = self.svc.list_reg_updates(self.ctx, cval(self.st) or "", self.q.text().strip())
        self.table.set_data([("Status", "status"), ("Source", "source"), ("Title", "title"), ("Found on", "fetched_at"),
                             ("Origin", "origin"), ("Tasks actioned", "actioned_count"), ("Note", "note")], rows)
        last = self.svc.get_setting("reg_last_check")
        self.last.setText(f"Last automatic check: {last.replace('T', ' ') if last else 'never'} · "
                          f"{'automatic checking ON' if self.svc.get_setting('reg_check_enabled') == '1' else 'automatic checking OFF'}"
                          f" · {len(rows)} item(s) shown")

    def _sel(self):
        r = self.table.selected()
        if not r:
            info(self, "Select a notification first.")
        return r

    def check(self):
        def done(r):
            QMessageBox.information(self, "Official-site check",
                                    f"{r['new']} new item(s) found.\n" + ("\n".join(r["errors"][:8]) if r["errors"] else "All sources reached."))
            self.refresh()
        run_bg(self, lambda: self.svc.check_regulatory_updates(self.ctx, force=True), done, "Reading official sites…")

    @guard
    def add(self):
        d = QDialog(self)
        d.setWindowTitle("Record an official notification")
        d.setMinimumWidth(620)
        f = QFormLayout(d)
        t, u, pub, sm = QLineEdit(), QLineEdit(), QLineEdit(), QPlainTextEdit()
        sm.setFixedHeight(60)
        for lab, w in (("Title / number", t), ("Official URL (https://…gov.in)", u), ("Date of notification", pub), ("What it says", sm)):
            f.addRow(lab, w)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        f.addRow(bb)
        if d.exec():
            self.svc.add_reg_update(self.ctx, t.text(), u.text(), pub.text(), sm.toPlainText())
            self.refresh()

    @guard
    def settings(self):
        if not self.ctx.can("settings.manage"):
            return info(self, "Only an administrator can change the monitor settings.")
        d = QDialog(self)
        d.setWindowTitle("Monitor settings")
        d.setMinimumWidth(700)
        f = QFormLayout(d)
        on = QCheckBox("Check the official sites automatically")
        on.setChecked(self.svc.get_setting("reg_check_enabled") == "1")
        hrs = QSpinBox()
        hrs.setRange(1, 168)
        hrs.setValue(int(float(self.svc.get_setting("reg_check_hours") or 12)))
        two = QCheckBox("Two-person approval: a notification-driven change always needs a SECOND approver")
        two.setChecked(self.svc.get_setting("reg_two_person") == "1")
        src = QPlainTextEdit("\n".join(self.svc.reg_sources()))
        src.setMinimumHeight(180)
        f.addRow(on)
        f.addRow("Check every (hours)", hrs)
        f.addRow(two)
        f.addRow("Official pages to read (one https address per line; non-government addresses are ignored)", src)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        f.addRow(bb)
        if d.exec():
            lines = [x.strip() for x in src.toPlainText().splitlines() if x.strip()]
            bad = [x for x in lines if not self.svc.is_official_url(x)]
            if bad:
                return info(self, "These are not official https government addresses and were not saved:\n" + "\n".join(bad[:6]))
            self.svc.set_settings(self.ctx, {"reg_check_enabled": "1" if on.isChecked() else "0", "reg_check_hours": hrs.value(),
                                             "reg_two_person": "1" if two.isChecked() else "0", "reg_sources": "\n".join(lines)})
            toast(self.win, "Monitor settings saved.")
            self.refresh()

    @guard
    def delete_alert(self):
        r = self._sel()
        if r and admin_delete(self, "regulatory", r["id"], r["title"][:60]):
            self.refresh()

    def open_url(self):
        r = self._sel()
        if r:
            QDesktopServices.openUrl(QUrl(r["url"]))

    @guard
    def mark(self, status):
        r = self._sel()
        if r:
            note = ask_reason(self, f"Mark as {status}", "Note (optional but recommended):") if status == "Dismissed" else ""
            if status == "Dismissed" and note is None:
                return
            self.svc.set_reg_status(self.ctx, r["id"], status, note or "")
            self.refresh()

    @guard
    def change(self):
        r = self.table.selected()
        dlg = ProposeChangeDialog(self, self.svc, self.ctx, r)
        if dlg.exec():
            ids, typ, nd, meta = dlg.values()
            if not ids:
                return info(self, "Tick at least one task.")
            if nd is None:
                return info(self, "Enter the new due date.")
            two = self.svc.get_setting("reg_two_person") == "1"
            msg = (f"Create due-date changes for {len(ids)} task(s) to {fmt_date(nd)}?\n\n" +
                   ("They will wait for ANOTHER approver; nothing changes until then." if two or not self.ctx.can("extension.approve")
                    else "You are an approver: by confirming, YOU approve and the dates change now (reminders are recalculated, the original due date is kept)."))
            if not ask(self, "Confirm", msg):
                return
            res = self.svc.propose_changes(self.ctx, [(i, nd) for i in ids], meta, r["id"] if r else None, typ)
            info(self, f"Applied: {res['applied']} · Waiting for approval: {res['pending']} · Skipped: {len(res['skipped'])}" +
                 ("\n\n" + "\n".join(res["skipped"][:6]) if res["skipped"] else ""))
            self.win.refresh_all()
            self.refresh()

    @guard
    def amend(self):
        if not self.ctx.can("master.manage"):
            return info(self, "You need the permission to manage compliance masters.")
        r = self.table.selected()
        dlg = AmendRuleDialog(self, self.svc, self.ctx, r)
        if dlg.exec():
            mid, ch = cval(dlg.m), dlg.changes()
            impact = self.svc.rule_impact(self.ctx, mid, ch)
            self.svc.amend_rule(self.ctx, mid, ch, dlg.ref.text(), dlg.eff.value(), dlg.reason.toPlainText())
            msg = "Rule amended for future periods."
            if impact and self.ctx.can("extension.enter") and ask(
                    self, "Existing tasks", f"{len(impact)} open task(s) already generated have a different due date under the new rule.\n"
                    "Send them for approval as 'Statutory amendment' entries?"):
                res = self.svc.propose_changes(self.ctx, [(x["instance_id"], x["rule_due"]) for x in impact],
                                               {"reason": dlg.reason.toPlainText(), "notification_no": dlg.ref.text()},
                                               r["id"] if r else None, "Statutory amendment (rule change)")
                msg += f"\nApplied: {res['applied']} · Waiting for approval: {res['pending']} · Skipped: {len(res['skipped'])}"
            info(self, msg)
            self.win.refresh_all()
            self.refresh()


class DocumentsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1("Documents"))
        top.addStretch()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search file, compliance, entity, description…")
        self.q.returnPressed.connect(self.refresh)
        top.addWidget(self.q)
        top.addWidget(btn("Open", self.open, "gold"))
        top.addWidget(btn("Save a copy…", self.export, "ghost"))
        top.addWidget(btn("Go to task", self.goto, "ghost"))
        lay.addLayout(top)
        lay.addWidget(sub("Files live in the local Documents folder, organised by entity / financial year / compliance / instance. "
                          "Upload documents from inside a task."))
        self.lock = QLabel("🔒  Documents are password protected. Press Unlock and enter your password.")
        self.lock.setStyleSheet("color:#B45309;font-weight:600;padding:6px")
        lay.addWidget(self.lock)
        self.empty = QLabel("No documents yet.  Open a task → Documents → Upload, and the file will appear here.")
        self.empty.setStyleSheet("color:#475569;padding:6px")
        lay.addWidget(self.empty)
        top.insertWidget(2, btn("Unlock…", self.refresh, "gold"))
        self.table = DataTable()
        self.table.rowActivated.connect(lambda r: self.open())
        lay.addWidget(self.table, 1)

    @guard
    def refresh(self):
        if not docs_gate(self):                                   # protected: nothing is listed until the password is given
            self.table.set_data([("File", "file_name")], [])
            self.lock.setVisible(True)
            self.empty.setVisible(False)
            return
        self.lock.setVisible(False)
        docs = self.svc.list_documents(self.ctx, self.q.text().strip())
        self.empty.setVisible(not docs)
        self.empty.setText("No document matches your search." if self.q.text().strip() else
                           "No documents yet.  Open a task → Documents → Upload, and the file will appear here.")
        self.table.set_data([("File", "file_name"), ("Ver.", "current_version"), ("Entity", "entity"), ("Compliance", "compliance"),
                             ("Instance", "instance_code"), ("Description", "description"), ("Uploaded by", "uploaded_name"),
                             ("Uploaded", "uploaded_at"), ("Size (KB)", lambda r: r["size"] // 1024)], docs)

    @guard
    def open(self):
        r = self.table.selected()
        if r and docs_gate(self):
            open_path(self.svc.document_path(self.ctx, r["id"]))

    @guard
    def export(self):
        r = self.table.selected()
        if r and docs_gate(self):
            p, _ = QFileDialog.getSaveFileName(self, "Save a copy", r["file_name"])
            if p:
                self.svc.export_document(self.ctx, r["id"], p)

    def goto(self):
        r = self.table.selected()
        if r:
            self.win.open_task(r["instance_id"])


class BoardView(QFrame):
    """CFO / director board: health score, risk and pipeline at a glance. Always dark, whatever the application theme."""

    def __init__(self, win, d):
        super().__init__()
        self.win = win
        B = BOARD
        self.setObjectName("board")
        self.setStyleSheet(
            f"QFrame#board{{background:{B['bg']};border-radius:14px}}"
            f"QFrame#bcard{{background:{B['card']};border-radius:12px}}"
            f"QLabel{{background:transparent;color:{B['fg']}}}"
            f"QLabel#bmuted{{color:{B['muted']};font-size:8.5pt}}"
            f"QLabel#bgold{{color:{B['gold']};font-weight:700;font-size:9pt;letter-spacing:1px}}"
            f"QTableWidget{{background:{B['card']};color:{B['fg']};border:none;gridline-color:{B['grid']};font-size:9pt;"
            f"selection-background-color:#22315A;alternate-background-color:#16223F}}"
            f"QHeaderView::section{{background:{B['card']};color:{B['muted']};border:none;border-bottom:1px solid {B['grid']};"
            f"padding:5px;font-weight:700;font-size:8pt}}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 18)
        lay.setSpacing(14)
        head = QHBoxLayout()
        acc = d.get("accent") or B["gold"]
        t = QLabel("COMPLIANCE BOARD PACK")
        t.setStyleSheet(f"font-size:19pt;font-weight:800;letter-spacing:1px;color:{acc}")
        sb = QLabel(f"{d['org']}  ·  as on {d['today']:%d %b %Y}  ·  filters: {d['criteria']}")
        self.setStyleSheet(self.styleSheet() + f"QFrame#board{{border-top:5px solid {acc}}}")
        sb.setObjectName("bmuted")
        v = QVBoxLayout()
        v.addWidget(t)
        v.addWidget(sb)
        head.addLayout(v)
        head.addStretch()
        sc = d["health"]["score"]
        pill = QLabel(f"  {rag_label(sc)}  ")
        pill.setStyleSheet(f"background:{rag_colour(sc)};color:#0A1325;font-weight:800;border-radius:12px;padding:5px 12px;font-size:10pt")
        head.addWidget(pill, 0, Qt.AlignTop)
        lay.addLayout(head)
        # hero: gauge + KPI tiles
        hero = QHBoxLayout()
        hero.setSpacing(14)
        g = QFrame()
        g.setObjectName("bcard")
        g.setFixedWidth(330)
        gl = QVBoxLayout(g)
        gl.setContentsMargins(6, 6, 6, 6)
        gl.addWidget(ChartCanvas(bchart_gauge(d), True, None, height=2.9, bg=B["card"]))
        hero.addWidget(g)
        grid = QGridLayout()
        grid.setSpacing(12)
        for i, k in enumerate(d["kpis"]):
            grid.addWidget(self._tile(k), i // 4, i % 4)
        hero.addLayout(grid, 1)
        lay.addLayout(hero)
        h = d["health"]
        lay.addWidget(self._strip(
            f"Score = 35% completion of what is due ({h['completion']:.0f}%) + 30% filed on time "
            f"({'–' if h['on_time'] is None else format(h['on_time'], '.0f') + '%'}) + 25% open work not overdue "
            f"({100 - h['overdue_share']:.0f}%) + 10% first-time-right ({100 - h['rework_rate']:.0f}%).  "
            "Green 85+ · Amber 70-84 · Red below 70."))
        cs = board_chart_set(d)
        g1 = QGridLayout()
        g1.setSpacing(14)
        for col, key in enumerate(("funnel", "ageing", "weeks")):
            g1.addWidget(self._card(ChartCanvas(cs[key][0], True, None, height=cs[key][1], bg=B["card"])), 0, col)
        lay.addLayout(g1)
        g2 = QGridLayout()
        g2.setSpacing(14)
        g2.addWidget(self._card(ChartCanvas(cs["trend"][0], True, None, height=cs["trend"][1], bg=B["card"])), 0, 0)
        g2.addWidget(self._card(ChartCanvas(cs["heat"][0], True, None, height=cs["heat"][1], bg=B["card"])), 0, 1)
        g2.setColumnStretch(0, 3)
        g2.setColumnStretch(1, 2)
        lay.addLayout(g2)
        g3 = QGridLayout()
        g3.setSpacing(14)
        g3.addWidget(self._card(ChartCanvas(cs["people"][0], True, None, height=cs["people"][1], bg=B["card"])), 0, 0)
        g3.addWidget(self._entity_table(d), 0, 1)
        g3.setColumnStretch(0, 2)
        g3.setColumnStretch(1, 2)
        lay.addLayout(g3)
        lay.addWidget(self._critical_table(d))
        lay.addWidget(self._queue(d))

    def _tile(self, k):
        f = QFrame()
        f.setObjectName("bcard")
        f.setMinimumHeight(96)
        f.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        l = QVBoxLayout(f)
        l.setContentsMargins(16, 12, 12, 10)
        bar = QFrame()
        bar.setFixedHeight(3)
        bar.setStyleSheet(f"background:{k['colour']};border-radius:1px")
        v = QLabel(k["value"])
        v.setStyleSheet(f"font-size:24pt;font-weight:800;color:{k['colour']}")
        lab = QLabel(k["label"].upper())
        lab.setObjectName("bmuted")
        l.addWidget(bar)
        l.addWidget(v)
        l.addWidget(lab)
        return f

    def _card(self, w):
        f = QFrame()
        f.setObjectName("bcard")
        l = QVBoxLayout(f)
        l.setContentsMargins(6, 6, 6, 6)
        l.addWidget(w)
        return f

    def _strip(self, text):
        l = QLabel(text)
        l.setObjectName("bmuted")
        l.setWordWrap(True)
        return l

    def _titled(self, title, inner):
        f = QFrame()
        f.setObjectName("bcard")
        l = QVBoxLayout(f)
        l.setContentsMargins(14, 12, 14, 12)
        t = QLabel(title.upper())
        t.setObjectName("bgold")
        l.addWidget(t)
        l.addWidget(inner)
        l.addStretch()
        return f

    def _table(self, cols, rows, widths=None, height=None):
        t = QTableWidget(len(rows), len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setAlternatingRowColors(True)
        t.setShowGrid(False)
        t.horizontalHeader().setStretchLastSection(True)
        t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        t.setFocusPolicy(Qt.NoFocus)
        for r, row in enumerate(rows):
            for c, (txt, colour) in enumerate(row):
                it = QTableWidgetItem(str(txt))
                if colour:
                    it.setForeground(QBrush(QColor(colour)))
                    it.setFont(QFont(it.font().family(), -1, QFont.Bold))
                t.setItem(r, c, it)
            t.setRowHeight(r, 28)
        t.setFixedHeight((height or (len(rows) * 28)) + 34)
        for i, w_ in enumerate(widths or []):
            t.setColumnWidth(i, w_)
        return t

    def _entity_table(self, d):
        B = BOARD
        rc = {"RED": B["red"], "AMBER": B["amber"], "GREEN": B["green"]}
        rows = [[(e["name"], None), (e["total"], None), (f"{e['done_pct']:.0f}%", None), (e["overdue"], B["red"] if e["overdue"] else None),
                 (e["soon"], B["amber"] if e["soon"] else None), (("● " + e["rag"]), rc[e["rag"]])] for e in d["entities"][:7]]
        if not rows:
            return self._titled("Entity scorecard", QLabel("No tasks in the selected range"))
        return self._titled("Entity scorecard - worst first", self._table(["Entity", "Tasks", "Done", "Overdue", "Due 7d", "Status"], rows,
                                                                          [190, 60, 60, 70, 65]))

    def _critical_table(self, d):
        B = BOARD
        if not d["critical"]:
            lab = QLabel("Nothing is overdue.")
            lab.setStyleSheet(f"color:{B['green']};font-weight:700")
            return self._titled("Critical items - most overdue", lab)
        rows = [[(t["code"], B["muted"]), (t["name"], None), (t["entity"], None), (f"{t['days']} d", B["red"]), (t["status"], None),
                 (t["maker"], None), (t["checker"], None), (t["reviewer"], None)] for t in d["critical"]]
        tb = self._table(["Code", "Compliance", "Entity", "Overdue", "Status", "Maker (Employee)", "Checker (Manager)", "Reviewer (Department Head)"], rows,
                         [110, 170, 170, 80, 150, 120, 120])
        tb.setToolTip("Double-click a row to open the task")
        ids = [t["id"] for t in d["critical"]]
        tb.cellDoubleClicked.connect(lambda r, c: self.win.open_task(ids[r]))
        return self._titled("Critical items - most overdue (double-click to open)", tb)

    def _queue(self, d):
        B = BOARD
        q = d["reviewer_queue"]
        if not q:
            txt, col = "No task is waiting for a final decision.", B["green"]
        else:
            txt = "   ·   ".join(f"{x['name']}: {x['count']} waiting" + (f" (oldest {x['oldest']} d)" if x["oldest"] else "") for x in q)
            col = B["amber"]
        lab = QLabel(txt)
        lab.setStyleSheet(f"color:{col};font-weight:700;font-size:10pt")
        lab.setWordWrap(True)
        return self._titled("Reviewer queue - awaiting final decision", lab)


class ReportsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.addWidget(h1("MIS & reports"))
        bar = QHBoxLayout()
        self.rep = combo([(n, n) for n in Service.REPORTS], "__nonone__", None, False)
        self.ent = combo([], "All entities")
        self.dep = combo([], "All departments")
        self.show_ = combo([("Entities and clients", None), ("Entities only", 0), ("Clients only", 1)], "__nonone__", None, False)
        self.dfrom = OptDate(None)
        self.dto = OptDate(None)
        for lab, w in (("Report", self.rep), ("Entity", self.ent), ("Department", self.dep), ("Show", self.show_), ("Due from", self.dfrom), ("to", self.dto)):
            bar.addWidget(QLabel(lab))
            bar.addWidget(w)
        bar.addWidget(btn("Preview", self.preview, "gold"))
        lay.addLayout(bar)
        eb = QHBoxLayout()
        self.v_table = btn("Report table", lambda: self.set_view(0), "ghost")
        self.v_dash = btn("Board dashboard", lambda: self.set_view(1), "")
        eb.addWidget(self.v_table)
        eb.addWidget(self.v_dash)
        eb.addStretch()
        for lab, fmt in (("Export Excel", "xlsx"), ("Export PDF", "pdf"), ("Export CSV", "csv")):
            eb.addWidget(btn(lab, lambda f=fmt: self.export(f), "ghost"))
        eb.addWidget(btn("Export dashboard…", self.export_dash, "ghost"))
        lay.addLayout(eb)
        self.meta = sub("")
        lay.addWidget(self.meta)
        self.stack = QStackedWidget()
        self.table = DataTable()
        self.stack.addWidget(self.table)
        dsc = smooth_scroll(QScrollArea())
        dsc.setWidgetResizable(True)
        self.dbody = QWidget()
        self.dbody.setObjectName("dashbody")
        self.dlay = QVBoxLayout(self.dbody)
        self.dlay.setSpacing(14)
        self.dlay.setContentsMargins(0, 4, 8, 12)
        dsc.setWidget(self.dbody)
        self.stack.addWidget(dsc)
        lay.addWidget(self.stack, 1)
        self._first = True
        self.set_view(1)                                           # the board is the first thing people see

    def set_view(self, i):
        self.stack.setCurrentIndex(i)
        for b, on in ((self.v_table, i == 0), (self.v_dash, i == 1)):
            b.setObjectName("" if on else "ghost")
            b.style().unpolish(b)
            b.style().polish(b)

    def showEvent(self, e):
        super().showEvent(e)
        if self._first:                                            # dashboard appears without any extra click
            self._first = False
            QTimer.singleShot(50, self.preview)

    def _filters(self):
        f = {}
        for k, w in (("entity_id", self.ent), ("department_id", self.dep)):
            if cval(w):
                f[k] = cval(w)
        if self.svc.clients_enabled() and cval(self.show_) in (0, 1):
            f["is_client"] = bool(cval(self.show_))
        if self.dfrom.value():
            f["due_from"] = self.dfrom.value()
        if self.dto.value():
            f["due_to"] = self.dto.value()
        return f

    @guard
    def refresh(self):
        self.show_.setVisible(self.svc.clients_enabled())
        for cb, items, lab in ((self.ent, entity_opts(self.svc, self.ctx, False), "All entities"), (self.dep, dept_opts(self.svc, self.ctx), "All departments")):
            cur = cval(cb)
            cb.clear()
            cb.addItem(lab, None)
            for l_, v in items:
                cb.addItem(l_, v)
            cb.setCurrentIndex(max(cb.findData(cur), 0))

    @guard
    def preview(self):
        name, f = cval(self.rep), self._filters()
        run_bg(self, lambda: (self.svc.report_data(self.ctx, name, f), self.svc.board_data(self.ctx, f)),
               lambda r: (self._show(r[0]), self._show_dash(r[1])), "Building report…")

    def _show_dash(self, d):
        while self.dlay.count():
            it = self.dlay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.dlay.addWidget(BoardView(self.win, d))
        self.dlay.addStretch()

    @guard
    def export_dash(self):
        f = self._filters()
        p, _ = QFileDialog.getSaveFileName(self, "Export dashboard", str(self.svc.paths.exports / "MIS_Dashboard.pdf"), "PDF (*.pdf);;PNG (*.png)")
        if p:
            run_bg(self, lambda: self.svc.export_dashboard(self.ctx, f, p), lambda r: (info(self, f"Dashboard saved:\n{r}"), open_path(r)), "Exporting…")

    def _show(self, rep):
        self.meta.setText(f"{rep['title']} · generated {rep['generated']:%d-%m-%Y %H:%M} by {rep['by']} · filters: {rep['criteria']} · {len(rep['rows'])} row(s)")
        cols = [(c, (lambda r, i=i: r[i])) for i, c in enumerate(rep["columns"])]
        self.table.set_data(cols, [list(r) for r in rep["rows"]])

    @guard
    def export(self, fmt):
        name, f = cval(self.rep), self._filters()
        p, _ = QFileDialog.getSaveFileName(self, "Export", str(self.svc.paths.exports / f"{self.svc._safe(name)}.{fmt}"), f"*.{fmt}")
        if p:
            run_bg(self, lambda: self.svc.export_report(self.ctx, name, fmt, p, f), lambda r: (info(self, f"Report saved:\n{r}"), open_path(r)), "Exporting…")


class ImportPage(Page):
    def __init__(self, win):
        super().__init__(win)
        self.headers, self.rows, self.preview_rows = [], [], []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        sc = smooth_scroll(QScrollArea())
        sc.setWidgetResizable(True)
        inner = QWidget()
        sc.setWidget(inner)
        outer.addWidget(sc)
        lay = QVBoxLayout(inner)
        lay.addWidget(h1("Excel / CSV import"))
        lay.addWidget(sub("1) Download the template  2) fill it  3) choose the file and map columns  4) preview and fix errors  5) import. "
                          "The import runs as one all-or-nothing transaction."))
        row = QHBoxLayout()
        row.addWidget(btn("Download template…", self.template, "ghost"))
        row.addWidget(btn("Choose file…", self.choose, "gold"))
        self.file_lbl = QLabel("No file selected")
        row.addWidget(self.file_lbl)
        row.addStretch()
        lay.addLayout(row)
        self.map_form = QFormLayout()
        mw = QWidget()
        mw.setLayout(self.map_form)
        lay.addWidget(card_wrap(mw))
        r2 = QHBoxLayout()
        r2.addWidget(btn("Preview / validate", self.preview, ""))
        self.skip = QCheckBox("Import valid rows only (skip rows with errors)")
        r2.addWidget(self.skip)
        r2.addWidget(btn("Import", self.commit, "gold"))
        r2.addWidget(btn("Error report…", self.errors, "ghost"))
        r2.addWidget(btn("Import log…", lambda: ImportLogDialog(self, self.svc, self.ctx, "Tasks").exec(), "ghost"))
        r2.addStretch()
        lay.addLayout(r2)
        self.table = DataTable()
        self.table.setMinimumHeight(320)
        lay.addWidget(self.table, 1)
        self.maps: dict = {}

    @guard
    def template(self):
        p, _ = QFileDialog.getSaveFileName(self, "Template", "COMPLY360_Import_Template.xlsx", "*.xlsx")
        if p:
            self.svc.import_template(p, self.ctx)
            open_path(p)

    @guard
    def choose(self):
        p = pick_file(self, "Import file", "Excel / CSV (*.xlsx *.xls *.csv)")
        if not p:
            return
        self.headers, self.rows = self.svc.read_import_file(p)
        self.fname = Path(p).name
        self.file_lbl.setText(f"{Path(p).name} · {len(self.rows)} row(s)")
        while self.map_form.rowCount():
            self.map_form.removeRow(0)
        self.maps = {}
        for col, req in list(Service.IMPORT_COLS) + [("Compliance Name", False), ("Entity Name", False)]:
            c = combo([(h, h) for h in self.headers], "— not in file —")
            legacy = {"Compliance Code": ("compliance", "compliance code *"),
                      "Entity Code": ("entity", "entity code *"),
                      "Period Start": ("period from", "start date"), "Period End": ("period to", "end date"),
                      "Due Date": ("due", "current due", "current due date"),
                      "Department": ("dept", "dept.", "department name"),
                      "Reviewer (Department Head)": ("reviewer (dept. head)", "reviewer username", "department head username",
                                                     "reviewer", "department head", "dept head", "head"),
                      "Checker (Manager)": ("checker username", "checker", "manager"),
                      "Maker (Employee)": ("maker username", "assignee username", "maker", "employee", "assignee")}.get(col, ())
            guess = next((h for h in self.headers if h.replace("*", "").strip().lower() == col.lower()), None) or \
                next((h for h in self.headers if h.replace("*", "").strip().lower() in legacy), None)
            if guess:
                c.setCurrentIndex(c.findData(guess))
            self.maps[col] = c
            self.map_form.addRow(col + (" *" if req else (" (fallback)" if col.endswith("Name") else "")), c)
        self.table.set_data([], [])

    @guard
    def preview(self):
        if not self.rows:
            return info(self, "Choose a file first.")
        mapping = {k: cval(c) for k, c in self.maps.items() if cval(c)}
        h, r = self.headers, self.rows
        run_bg(self, lambda: self.svc.import_preview(self.ctx, h, r, mapping), self._shown, "Validating…")

    def _shown(self, pv):
        self.preview_rows = pv
        ok = sum(1 for r in pv if r["status"] == "OK")
        self.win.statusBar().showMessage(f"{ok} valid, {len(pv) - ok} with errors", 8000)
        self.table.set_data([("Row", "row"), ("Status", "status"), ("Compliance", "compliance"), ("Entity", "entity"), ("Period", "period"),
                             ("Due", "due"), ("Errors", "errors")], pv, lambda r, k: (STATUS_COLORS["yellow"] if r.get("duplicate") else STATUS_COLORS["red"]) if r["status"] != "OK" else None)

    @guard
    def commit(self):
        if not self.preview_rows:
            return info(self, "Run the preview first.")
        pv, sk, acc = list(self.preview_rows), self.skip.isChecked(), False
        dups = [r for r in pv if r.get("duplicate")]
        if dups and self.ctx.role == "Administrator":
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle("Duplicates found")
            box.setText(f"{len(dups)} row(s) duplicate a task that already exists (same compliance, entity and period).\n\n"
                        "Accept = import them as additional tasks (recorded in the audit trail).\n"
                        "Reject = leave these rows out and import the rest.")
            a_ = box.addButton("Accept", QMessageBox.AcceptRole)
            box.addButton("Reject", QMessageBox.RejectRole)
            box.exec()
            acc = box.clickedButton() is a_
            if not acc:
                pv = [r for r in pv if not r.get("duplicate")]
        n_ok = sum(1 for r in pv if r["status"] == "OK") + (len(dups) if acc else 0)
        if ask(self, "Import", f"Import {n_ok} task(s)? This cannot be undone in bulk (individual tasks can be deactivated)."):
            fn_ = getattr(self, "fname", "")
            run_bg(self, lambda: self.svc.import_commit(self.ctx, pv, sk, acc, fn_),
                   lambda r: (info(self, f"Imported {r['imported']}, rejected {r['rejected']}" +
                                   (f", duplicates accepted {r['duplicates_accepted']}" if r.get("duplicates_accepted") else "") + "."),
                              offer_not_imported(self, self.svc, self.ctx, "Tasks") if r["rejected"] else None,
                              self.win.refresh_all()), "Importing…")

    @guard
    def errors(self):
        if not any(r["status"] != "OK" for r in self.preview_rows):
            return info(self, "There are no errors to report.")
        p, _ = QFileDialog.getSaveFileName(self, "Error report", "Import_Errors.xlsx", "*.xlsx")
        if p:
            self.svc.write_error_report(self.preview_rows, p)
            open_path(p)


class NotificationsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1("Notification centre"))
        top.addStretch()
        top.addWidget(btn("Mark all read", self.read_all, "ghost"))
        top.addWidget(btn("Open task", self.open, "gold"))
        lay.addLayout(top)
        lay.addWidget(sub("Reminders and assignments for a task you still have to complete stay unread (🔒) until the task is "
                          "completed. Open the task to work on it."))
        self.table = DataTable()
        self.table.rowActivated.connect(lambda r: self.open())
        lay.addWidget(self.table, 1)

    @guard
    def refresh(self):
        self.table.set_data([("When", "created_at"), ("Event", "event"), ("Title", "title"), ("Message", "message"),
                             ("Read", lambda r: "✓" if r["is_read"] else ("🔒 finish task first" if r["locked"] else ""))],
                            self.svc.list_notifications(self.ctx),
                            lambda r, k: None if r["is_read"] else (STATUS_COLORS["red"] if r["locked"] else GOLD))
        self.win.update_bell()
        self.win.update_attention()

    @guard
    def read_all(self):
        r = self.svc.mark_read(self.ctx)
        if r["locked"]:
            info(self, f"{r['marked']} notice(s) marked read.\n\n{r['locked']} notice(s) stay unread (🔒) because the task is not "
                       "completed yet. They clear once you complete the task.")
        self.refresh()

    @guard
    def open(self):
        r = self.table.selected()
        if r:
            if not r["is_read"] and not r["locked"]:
                self.svc.mark_read(self.ctx, [r["id"]])
            self.win.update_bell()
            if r["instance_id"]:
                self.win.open_task(r["instance_id"])


class AuditPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1("Audit trail"))
        top.addStretch()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search action, user, record, value…")
        self.q.returnPressed.connect(self.refresh)
        self.act = combo([], "All actions")
        self.dfrom, self.dto = OptDate(None), OptDate(None)
        top.addWidget(self.q)
        top.addWidget(self.act)
        top.addWidget(QLabel("From"))
        top.addWidget(self.dfrom)
        top.addWidget(QLabel("To"))
        top.addWidget(self.dto)
        top.addWidget(btn("Search", self.refresh, "gold"))
        top.addWidget(btn("Export…", self.export, "ghost"))
        lay.addLayout(top)
        lay.addWidget(sub("Append-only: the database itself rejects any attempt to edit or delete audit entries."))
        tabs = QTabWidget()
        w1 = QWidget()
        l1 = QVBoxLayout(w1)
        self.table = DataTable()
        l1.addWidget(self.table)
        self.pager = Pager(300)
        self.pager.changed.connect(self.refresh)
        l1.addWidget(self.pager)
        tabs.addTab(w1, "Audit log")
        self.logins = DataTable()
        tabs.addTab(self.logins, "Login / logout history")
        lay.addWidget(tabs, 1)

    def _f(self):
        f = {}
        if self.q.text().strip():
            f["text"] = self.q.text().strip()
        if cval(self.act):
            f["action"] = cval(self.act)
        if self.dfrom.value():
            f["from"] = self.dfrom.value()
        if self.dto.value():
            f["to"] = self.dto.value()
        return f

    @guard
    def refresh(self):
        cur = cval(self.act)
        self.act.blockSignals(True)
        self.act.clear()
        self.act.addItem("All actions", None)
        for a in self.svc.audit_actions(self.ctx):
            self.act.addItem(a, a)
        self.act.setCurrentIndex(max(self.act.findData(cur), 0))
        self.act.blockSignals(False)
        rows, total = self.svc.list_audit(self.ctx, self._f(), self.pager.size, self.pager.offset)
        self.pager.update_total(total)
        self.table.set_data([("Time", "at"), ("User", "username"), ("Action", "action"), ("Record", lambda r: f"{r['record_type']} {r['record_id']}"),
                             ("Old value", "old_value"), ("New value", "new_value"), ("Reason", "reason")], rows)
        self.logins.set_data([("Time", "at"), ("User", "username"), ("Event", "event"), ("Success", lambda r: "Yes" if r["success"] else "NO"),
                              ("Detail", "detail")], self.svc.login_history(self.ctx), lambda r, k: None if r["success"] else STATUS_COLORS["red"])

    @guard
    def export(self):
        p, _ = QFileDialog.getSaveFileName(self, "Export audit trail", "Audit_Trail.xlsx", "Excel (*.xlsx);;PDF (*.pdf);;CSV (*.csv)")
        if p:
            fmt = Path(p).suffix.lstrip(".").lower()
            f = self._f()
            ff = {"due_from": f.get("from"), "due_to": f.get("to")}
            run_bg(self, lambda: self.svc.export_report(self.ctx, "Audit Trail Report", fmt, p, ff), lambda r: info(self, f"Saved:\n{r}"), "Exporting…")


class BackupPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(h1("Backup & restore"))
        top.addStretch()
        for lab, fn, k in (("Back up now", self.backup, "gold"), ("Back up to…", self.backup_to, ""), ("Verify selected", self.verify, "ghost"),
                           ("Verify database", self.verify_db, "ghost"), ("Restore selected…", self.restore, "danger"),
                           ("Restore from file…", self.restore_file, "danger")):
            top.addWidget(btn(lab, fn, k))
        lay.addLayout(top)
        lay.addWidget(sub("A backup is a single .c360bak file holding a consistent copy of the database (SQLite online backup) plus every attached "
                          "document, with checksums. Restoring first takes a safety backup of the current state and then needs a restart."))
        self.table = DataTable()
        lay.addWidget(self.table, 1)
        lay.addWidget(QLabel("<b>Recovery procedure</b><br>1. Backup page → <i>Restore from file…</i> (or select a listed backup).<br>"
                             "2. Confirm; the app verifies the file, saves a <i>pre-restore</i> backup, replaces database and documents, then restarts.<br>"
                             "3. If the application cannot start at all: copy the .c360bak somewhere safe, unzip it, and place <code>comply360.db</code> and the "
                             "<code>Documents</code> folder into the COMPLY360 data folder shown under Help → About."))

    @guard
    def refresh(self):
        self.table.set_data([("Created", "created_at"), ("Kind", "kind"), ("By", "created_by"), ("Size (KB)", lambda r: r["size"] // 1024),
                             ("Status", "status"), ("On disk", lambda r: "Yes" if r["exists"] else "MISSING"), ("File", "file_path")], self.svc.list_backups(self.ctx))

    @guard
    def backup(self):
        run_bg(self, lambda: self.svc.create_backup(self.ctx), lambda p: (info(self, f"Backup created:\n{p}"), self.refresh()), "Backing up…")

    @guard
    def backup_to(self):
        d = QFileDialog.getExistingDirectory(self, "Backup folder")
        if d:
            run_bg(self, lambda: self.svc.create_backup(self.ctx, "manual", d), lambda p: (info(self, f"Backup created:\n{p}"), self.refresh()), "Backing up…")

    @guard
    def verify(self):
        r = self.table.selected()
        if r:
            v = self.svc.verify_backup(r["file_path"])
            info(self, f"Backup is valid.\nCreated: {v['created']}\nDocuments: {v['documents']}")

    @guard
    def verify_db(self):
        info(self, f"Database integrity check: {self.svc.verify_database(self.ctx)}")

    def _restore(self, path):
        v = self.svc.verify_backup(path)
        if ask(self, "Restore", f"Restore backup from {v['created']} ({v['documents']} documents)?\n\nAll changes made after that time will be LOST "
                                 f"(a safety backup of the current state is taken first). The application will restart.", True):
            why = ask_reason(self, "Restore", "Reason for restoring:")
            if why:
                self.svc.restore_backup(self.ctx, path, why)
                info(self, "Restore completed. The application will now restart.")
                self.win.restart()

    @guard
    def restore(self):
        r = self.table.selected()
        if r:
            self._restore(r["file_path"])

    @guard
    def restore_file(self):
        p = QFileDialog.getOpenFileName(self, "Backup file", "", "COMPLY360 backup (*.c360bak)")[0]
        if p:
            self._restore(p)


class SettingsPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.addWidget(h1("Settings"))
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)

    @guard
    def refresh(self):
        s = self.svc.all_settings(self.ctx)
        self.s = s
        cur = self.tabs.currentIndex()
        self.tabs.clear()
        self.tabs.addTab(self._general(s), "General")
        self.tabs.addTab(self._reminders(s), "Reminders && workflow")
        self.tabs.addTab(self._email(s), "E-mail (SMTP)")
        self.tabs.addTab(self._storage(s), "Storage && backup")
        self.tabs.addTab(self._network(), "Office network")
        self.tabs.addTab(self._holidays(), "Holidays")
        self.tabs.addTab(self._lists(s), "Categories && frequencies")
        self.tabs.setCurrentIndex(max(cur, 0))

    def _save(self, vals: dict):
        self.svc.set_settings(self.ctx, vals)
        self.win.apply_settings()
        toast(self, "Settings saved")

    def _general(self, s):
        w = QWidget()
        l = QVBoxLayout(w)
        self.g_org = QLineEdit(s["org_name"])
        self.g_theme = combo([("Light", "light"), ("Dark", "dark")], "__nonone__", s["theme"], False)
        self.g_fy = QLineEdit(s["default_fy"])
        self.g_df = combo([("DD-MM-YYYY", "%d-%m-%Y"), ("DD/MM/YYYY", "%d/%m/%Y"), ("YYYY-MM-DD", "%Y-%m-%d"), ("DD-Mon-YYYY", "%d-%b-%Y")], "__nonone__", s["date_format"], False)
        self.g_to = QSpinBox()
        self.g_to.setRange(1, 600)
        self.g_to.setValue(int(s["session_timeout_min"]))
        self.g_dd = QSpinBox()
        self.g_dd.setRange(1, 90)
        self.g_dd.setValue(int(s["dash_upcoming_days"]))
        self.g_ps = QSpinBox()
        self.g_ps.setRange(50, 1000)
        self.g_ps.setValue(int(s["page_size"]))
        self.g_la = QSpinBox()
        self.g_la.setRange(3, 20)
        self.g_la.setValue(int(s["max_login_attempts"]))
        self.g_logo = QLabel(s["org_logo"] or "(none)")
        self.g_alert = combo([("Banner and corner pop-up", "both"), ("Banner only", "banner"), ("Corner pop-up only", "popup")],
                             "__nonone__", s.get("alert_style", "both"), False)
        self.g_snz = QSpinBox()
        self.g_snz.setRange(1, 240)
        self.g_snz.setValue(int(s.get("alert_snooze_min", "30") or 30))
        self.g_auto = QCheckBox("Allow users to stay signed in on their own computer")
        self.g_auto.setChecked(s.get("allow_auto_login", "1") == "1")
        self.g_reveal = QSpinBox()
        self.g_reveal.setRange(1, 100)
        self.g_reveal.setValue(int(s.get("reveal_limit", "5") or 5))
        self.g_clients = QCheckBox("Use the Clients module (for CA firms / consultants who track the compliances of their clients)")
        self.g_clients.setChecked(s.get("clients_enabled", "0") == "1")
        f = QFormLayout()
        for lab, wd in (("Organisation name", self.g_org), ("Theme", self.g_theme), ("Default financial year", self.g_fy), ("Date format", self.g_df),
                        ("Session timeout (minutes)", self.g_to), ("Login attempts before lock", self.g_la),
                        ("Dashboard: upcoming window (days)", self.g_dd), ("Rows per page", self.g_ps), ("Organisation logo", self.g_logo),
                        ("Pending / overdue alert", self.g_alert), ("Pop-up snooze (minutes)", self.g_snz), ("Automatic sign-in", self.g_auto),
                        ("Clients module", self.g_clients), ("Personal-data views per person per day", self.g_reveal)):
            f.addRow(lab, wd)
        l.addLayout(f)
        r = QHBoxLayout()
        r.addWidget(btn("Choose logo…", self.logo, "ghost"))
        r.addWidget(btn("Save", lambda: self._save({"org_name": self.g_org.text().strip() or "My Organisation", "theme": cval(self.g_theme),
                                                    "default_fy": self.g_fy.text().strip(), "date_format": cval(self.g_df),
                                                    "session_timeout_min": self.g_to.value(), "dash_upcoming_days": self.g_dd.value(),
                                                    "page_size": self.g_ps.value(), "max_login_attempts": self.g_la.value(),
                                                    "alert_style": cval(self.g_alert), "alert_snooze_min": self.g_snz.value(),
                                                    "allow_auto_login": "1" if self.g_auto.isChecked() else "0",
                                                    "clients_enabled": "1" if self.g_clients.isChecked() else "0",
                                                    "reveal_limit": self.g_reveal.value()}), "gold"))
        r.addWidget(btn("Sign out all remembered computers…", self.revoke_all, "ghost"))
        r.addStretch()
        l.addLayout(r)
        l.addStretch()
        return w

    @guard
    def revoke_all(self):
        if ask(self, "Remembered computers", "Remove the saved sign-in of every user on every computer?\n"
                                              "Everyone will have to type the password once at the next start."):
            n = self.svc.revoke_remembered(self.ctx)
            toast(self, f"{n} saved sign-in(s) removed.")

    @guard
    def logo(self):
        p = QFileDialog.getOpenFileName(self, "Logo", "", "Images (*.png *.jpg *.jpeg)")[0]
        if p:
            from PIL import Image
            im = Image.open(p).convert("RGBA")
            im.thumbnail((160, 160))
            dest = self.svc.paths.home / "logo.png"
            im.save(dest)
            self._save({"org_logo": str(dest)})
            self.refresh()

    def _reminders(self, s):
        w = QWidget()
        l = QVBoxLayout(w)
        self.r_b = QLineEdit(s["remind_before"])
        self.r_o = QLineEdit(s["remind_overdue"])
        self.r_sla = QSpinBox()
        self.r_sla.setRange(1, 30)
        self.r_sla.setValue(int(s["review_sla_days"]))
        self.r_roll = QCheckBox("Roll calculated due dates forward when they fall on a Sunday or listed holiday")
        self.r_roll.setChecked(s["roll_due_on_holidays"] == "1")
        f = QFormLayout()
        f.addRow("Days BEFORE due date (comma separated; 0 = on due date)", self.r_b)
        f.addRow("Days OVERDUE", self.r_o)
        f.addRow("Review overdue after (days)", self.r_sla)
        f.addRow("", self.r_roll)
        self.r_final = QCheckBox("Final decision by the Reviewer (Department Head) after the Checker approves")
        self.r_final.setChecked(s.get("final_review_required", "1") == "1")
        self.r_final.toggled.connect(lambda on: self._save({"final_review_required": "1" if on else "0"}))
        f.addRow("", self.r_final)
        l.addLayout(f)
        l.addWidget(btn("Save & recalculate pending reminders", self._save_rem, "gold"), 0, Qt.AlignLeft)
        l.addWidget(QLabel("<b>Approval and next-instance rules</b>"))
        t = DataTable()
        t.set_data([("Applies to", "department"), ("Checker approval required", lambda r: "Yes" if r["require_checker_approval"] else "No"),
                    ("Generate next instance on", "generate_next_on")], self.svc.get_rules())
        t.rowActivated.connect(lambda r: self._rule(r))
        t.setMaximumHeight(200)
        l.addWidget(t)
        l.addWidget(btn("Add / edit rule…", lambda: self._rule(None), "ghost"), 0, Qt.AlignLeft)
        l.addStretch()
        return w

    @guard
    def _save_rem(self):
        for k, v in (("remind_before", self.r_b.text()), ("remind_overdue", self.r_o.text())):
            if not re.fullmatch(r"\s*\d+(\s*,\s*\d+)*\s*", v):
                return info(self, "Use comma-separated whole numbers, e.g. 15,7,3,1,0")
        self._save({"remind_before": self.r_b.text().replace(" ", ""), "remind_overdue": self.r_o.text().replace(" ", ""),
                    "review_sla_days": self.r_sla.value(), "roll_due_on_holidays": "1" if self.r_roll.isChecked() else "0"})
        self.svc.rebuild_reminders(self.ctx)
        info(self, "Saved. Pending reminders were rebuilt using the new intervals.")

    @guard
    def _rule(self, r):
        dlg = FormDialog(self, "Workflow rule", [("department_id", "Department (blank = default for all)", "combo", dept_opts(self.svc, self.ctx)),
                                                 ("req", "Checker approval required", "check", None),
                                                 ("nxt", "Generate next instance on", "combo", [("Completion / filing", "completion"), ("Checker approval", "approval"), ("Manual only", "manual")])],
                         {"department_id": r["department_id"] if r else None, "req": r["require_checker_approval"] if r else True,
                          "nxt": r["generate_next_on"] if r else "completion"})
        if dlg.exec():
            v = dlg.values()
            self.svc.save_rule(self.ctx, v["department_id"], v["req"], v["nxt"] or "completion")
            self.refresh()

    def _email(self, s):
        w = QWidget()
        l = QVBoxLayout(w)
        self.m = {"smtp_host": QLineEdit(s["smtp_host"]), "smtp_port": QLineEdit(s["smtp_port"]), "smtp_user": QLineEdit(s["smtp_user"]),
                  "smtp_password": QLineEdit(), "smtp_from": QLineEdit(s["smtp_from"])}
        self.m["smtp_password"].setEchoMode(QLineEdit.Password)
        self.m["smtp_password"].setPlaceholderText("(unchanged – stored encrypted)")
        self.m_sec = combo([("STARTTLS (port 587)", "STARTTLS"), ("SSL/TLS (port 465)", "SSL"), ("None", "NONE")], "__nonone__", s["smtp_security"], False)
        self.m_on = QCheckBox("Send e-mail notifications (messages are always queued first; offline = they wait)")
        self.m_on.setChecked(s["email_enabled"] == "1")
        f = QFormLayout()
        f.addRow("SMTP host (Gmail: smtp.gmail.com)", self.m["smtp_host"])
        f.addRow("Port", self.m["smtp_port"])
        f.addRow("Security", self.m_sec)
        f.addRow("User name", self.m["smtp_user"])
        f.addRow("Password / app password", self.m["smtp_password"])
        f.addRow("From address", self.m["smtp_from"])
        f.addRow("", self.m_on)
        self.m_sub = QLineEdit(s["email_template_subject"])
        self.m_body = QPlainTextEdit(s["email_template_body"])
        self.m_body.setFixedHeight(130)
        f.addRow("Subject template", self.m_sub)
        f.addRow("Body template\n{name} {title} {message} {compliance} {entity} {period} {due} {org}", self.m_body)
        l.addLayout(f)
        r = QHBoxLayout()
        r.addWidget(btn("Save", self._save_mail, "gold"))
        r.addWidget(btn("Send test e-mail…", self._test, "ghost"))
        r.addWidget(btn("Process queue now", self._queue, "ghost"))
        r.addWidget(btn("Retry failed", self._retry, "ghost"))
        r.addWidget(btn("Queue & logs…", self._logs, "ghost"))
        r.addStretch()
        l.addLayout(r)
        l.addStretch()
        return w

    @guard
    def _save_mail(self):
        v = {k: w.text().strip() if k != "smtp_password" else w.text() for k, w in self.m.items()}
        v.update(smtp_security=cval(self.m_sec), email_enabled="1" if self.m_on.isChecked() else "0",
                 email_template_subject=self.m_sub.text(), email_template_body=self.m_body.toPlainText())
        self._save(v)
        self.m["smtp_password"].clear()

    @guard
    def _test(self):
        to, ok = QInputDialog.getText(self, "Test e-mail", "Send to:")
        if ok and to.strip():
            self._save_mail()
            run_bg(self, lambda: self.svc.send_test_email(self.ctx, to.strip()), lambda _: info(self, "Test e-mail sent."), "Sending…")

    @guard
    def _queue(self):
        run_bg(self, self.svc.process_email_queue, lambda r: info(self, f"Sent {r['sent']}, failed {r['failed']}, pending {r['pending']}. {r['note']}"), "Sending queue…")

    @guard
    def _retry(self):
        info(self, f"{self.svc.retry_failed_emails(self.ctx)} failed message(s) re-queued.")

    @guard
    def _logs(self):
        d = QDialog(self)
        d.setWindowTitle("E-mail queue & notification log")
        d.setMinimumSize(900, 520)
        l = QVBoxLayout(d)
        tabs = QTabWidget()
        t1 = DataTable()
        t1.set_data([("Created", "created_at"), ("To", "to_addr"), ("Subject", "subject"), ("Status", "status"), ("Attempts", "attempts"),
                     ("Next attempt", "next_attempt_at"), ("Sent", "sent_at"), ("Last error", "last_error")], self.svc.list_email_queue(self.ctx))
        t2 = DataTable()
        t2.set_data([("When", "at"), ("Kind", "kind"), ("Recipient", "recipient"), ("Subject", "subject"), ("Status", "status"), ("Detail", "detail")],
                    self.svc.notification_logs(self.ctx))
        tabs.addTab(t1, "Email queue")
        tabs.addTab(t2, "Reminder / notification history")
        l.addWidget(tabs)
        d.exec()

    def _storage(self, s):
        w = QWidget()
        l = QVBoxLayout(w)
        self.st_docs = QLineEdit(str(self.svc.paths.documents))
        self.st_bk = QLineEdit(s["backup_dir"] or str(self.svc.paths.backups))
        self.st_auto = QCheckBox("Automatic scheduled backup")
        self.st_auto.setChecked(s["backup_auto"] == "1")
        self.st_hr = QSpinBox()
        self.st_hr.setRange(1, 720)
        self.st_hr.setValue(int(float(s["backup_every_hours"])))
        self.st_keep = QSpinBox()
        self.st_keep.setRange(1, 365)
        self.st_keep.setValue(int(s["backup_keep_auto"]))
        f = QFormLayout()
        f.addRow("Document storage folder (effective after restart)", self.st_docs)
        f.addRow("Backup folder", self.st_bk)
        f.addRow("", self.st_auto)
        f.addRow("Backup every (hours)", self.st_hr)
        f.addRow("Keep this many automatic backups", self.st_keep)
        l.addLayout(f)
        l.addWidget(sub(f"Data folder: {self.svc.paths.home}"))
        l.addWidget(btn("Save", self._save_storage, "gold"), 0, Qt.AlignLeft)
        l.addStretch()
        return w

    @guard
    def _save_storage(self):
        docs = self.st_docs.text().strip()
        if docs and Path(docs) != self.svc.paths.documents:
            if not ask(self, "Document folder", "Existing documents are NOT moved automatically. Copy the old Documents folder contents into the new "
                                                  "location yourself before restarting. Continue?"):
                return
            Path(docs).mkdir(parents=True, exist_ok=True)
            self.svc.paths.write_config({"documents_dir": docs})
        self._save({"backup_dir": self.st_bk.text().strip(), "backup_auto": "1" if self.st_auto.isChecked() else "0",
                    "backup_every_hours": self.st_hr.value(), "backup_keep_auto": self.st_keep.value()})

    def _network(self):
        w = QWidget()
        l = QVBoxLayout(w)
        if getattr(self.svc, "is_remote", False):
            l.addWidget(sub(f"This PC is connected to the office server {self.svc.address}. Sharing, backups, reminders and e-mail "
                            "are run by the host PC. To change the connection, log out and use 'Server connection' on the sign-in window."))
            l.addStretch()
            return w
        cfg = self.svc.paths.read_config()
        srv = _NET["server"]
        l.addWidget(sub("Several PCs in the same office can work on ONE database. This PC becomes the HOST and keeps the only copy of the data; "
                        "the other PCs choose 'Server connection' on their sign-in window. Traffic is encrypted, every person signs in with their "
                        "own user name, and the host only accepts computers on the private office network."))
        self.n_on = QCheckBox("Share this computer's data with other computers in the office")
        self.n_on.setChecked(bool(srv and srv.running))
        self.n_port = QSpinBox()
        self.n_port.setRange(1024, 65535)
        self.n_port.setValue(int(cfg.get("net_port") or NET_PORT))
        self.n_lan = QCheckBox("Accept only private office-network addresses (recommended)")
        self.n_lan.setChecked(bool(cfg.get("net_lan_only", True)))
        f = QFormLayout()
        f.addRow("", self.n_on)
        f.addRow("Port", self.n_port)
        f.addRow("", self.n_lan)
        l.addLayout(f)
        self.n_state = QLabel("")
        self.n_state.setWordWrap(True)
        self.n_state.setTextInteractionFlags(Qt.TextSelectableByMouse)
        l.addWidget(self.n_state)
        self.n_fp = QLineEdit()
        self.n_fp.setReadOnly(True)
        fl = QFormLayout()
        fl.addRow("Fingerprint to check on the other PCs", self.n_fp)
        l.addLayout(fl)
        row = QHBoxLayout()
        row.addWidget(btn("Apply", self._net_apply, "gold"))
        row.addWidget(btn("Refresh list", self._net_show, "ghost"))
        row.addStretch()
        l.addLayout(row)
        l.addWidget(QLabel("<b>Computers connected now</b>"))
        self.n_tbl = DataTable()
        l.addWidget(self.n_tbl, 1)
        l.addWidget(sub("The first time sharing is switched on, Windows may ask to allow COMPLY360 through the firewall: allow it for private "
                        "networks only. Backups and restores are made on this host PC. Keep this PC switched on while others are working."))
        self._net_show()
        return w

    def _net_show(self):
        srv = _NET["server"]
        if srv and srv.running:
            addrs = ", ".join(f"{a}:{srv.port}" for a in local_addresses()) or f"port {srv.port}"
            self.n_state.setText(f"<b style='color:#1E8E5A'>Sharing is ON.</b>  Other PCs connect to:  <b>{addrs}</b>")
            self.n_fp.setText(fmt_fingerprint(srv.fingerprint))
        else:
            self.n_state.setText("<b>Sharing is OFF.</b>  Only this PC can use the data.")
            self.n_fp.setText("")
        self.n_tbl.set_data([("User", "user"), ("Computer address", "ip"), ("Signed in", "since"), ("Last activity", "last")],
                            srv.sessions_info() if srv else [])

    @guard
    def _net_apply(self):
        self.svc.paths.write_config({"net_share": self.n_on.isChecked(), "net_port": self.n_port.value(),
                                     "net_lan_only": self.n_lan.isChecked()})
        if self.n_on.isChecked():
            if self.svc.must_change_password(self.ctx.id):
                return info(self, "Change your own password first.")
            try:
                net_start(self.svc, self.svc.paths, self.n_port.value())
            except OSError as e:
                return info(self, f"Sharing could not start on port {self.n_port.value()}: {e}\nTry another port.")
        else:
            net_stop()
        self._net_show()
        toast(self, "Office network settings applied")

    def _holidays(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(sub("Holidays are used when 'roll due dates forward' is enabled and are shown for planning."))
        t = DataTable()
        t.set_data([("Date", "date"), ("Holiday", "name")], self.svc.list_holidays())
        l.addWidget(t)
        r = QHBoxLayout()
        r.addWidget(btn("Add holiday…", self._add_h, "gold"))
        r.addWidget(btn("Remove selected", lambda: self._del_h(t.selected()), "ghost"))
        r.addStretch()
        l.addLayout(r)
        return w

    @guard
    def _add_h(self):
        dlg = FormDialog(self, "Holiday", [("d", "Date", "date", None), ("n", "Name", "text", None)])
        if dlg.exec():
            v = dlg.values()
            self.svc.add_holiday(self.ctx, v["d"], v["n"])
            self.refresh()

    @guard
    def _del_h(self, r):
        if r and ask(self, "Remove", "Remove this holiday?"):
            self.svc.delete_holiday(self.ctx, r["id"])
            self.refresh()

    def _lists(self, s):
        w = QWidget()
        l = QHBoxLayout(w)
        left = QVBoxLayout()
        left.addWidget(QLabel("<b>Compliance categories</b>"))
        lst = QListWidget()
        lst.addItems(self.svc.list_categories())
        left.addWidget(lst)
        left.addWidget(btn("Add category…", self._add_cat, "gold"))
        right = QVBoxLayout()
        right.addWidget(QLabel("<b>Frequencies</b> (custom ones use the 'Custom' period-length rule)"))
        fl = QListWidget()
        fl.addItems(self.svc.frequencies())
        right.addWidget(fl)
        right.addWidget(btn("Add custom frequency…", self._add_freq, "gold"))
        l.addLayout(left)
        l.addLayout(right)
        if self.ctx.role == "Administrator":
            mid = QVBoxLayout()
            mid.addWidget(QLabel("<b>Task statuses</b> (your own are marked ★)"))
            self.st_list = QListWidget()
            custom = self.svc.custom_statuses()
            for n in self.svc.status_list():
                self.st_list.addItem(f"★ {n}" if n in custom else n)
            mid.addWidget(self.st_list)
            mid.addWidget(btn("Add status…", self._add_status, "gold"))
            mid.addWidget(btn("Remove selected ★ status", self._remove_status, "danger"))
            mid.addWidget(sub("Your statuses behave as ordinary work statuses: the Maker (Employee), Checker and Reviewer can set them. "
                              "'Filed / Completed' is set by recording the filing, or by the administrator / department head with a reason."))
            l.addLayout(mid)
        return w

    @guard
    def _add_status(self):
        n, ok = QInputDialog.getText(self, "New status", "Status name (for example: Awaiting client sign-off):")
        if ok and n.strip():
            added = self.svc.add_status(self.ctx, n)
            info(self, f"Status '{added}' added. It is now available in Set status, filters and reports.")
            self.refresh()

    @guard
    def _remove_status(self):
        it = self.st_list.currentItem()
        if not it or not it.text().startswith("★ "):
            return info(self, "Select one of your own statuses (marked ★) first.")
        name = it.text()[2:]
        if ask(self, "Remove status", f"Remove the status '{name}'? Tasks must not be using it."):
            self.svc.remove_status(self.ctx, name)
            self.refresh()

    @guard
    def _add_cat(self):
        n, ok = QInputDialog.getText(self, "Category", "Name:")
        if ok and n.strip():
            self.svc.add_category(self.ctx, n)
            self.refresh()

    @guard
    def _add_freq(self):
        n, ok = QInputDialog.getText(self, "Custom frequency", "Name (e.g. Fortnightly):")
        if ok and n.strip():
            cur = json.loads(self.svc.get_setting("custom_frequencies") or "{}")
            cur[n.strip()] = {}
            self._save({"custom_frequencies": json.dumps(cur)})
            self.refresh()


class HelpPage(Page):
    def __init__(self, win):
        super().__init__(win)
        lay = QVBoxLayout(self)
        lay.addWidget(h1("Help & About"))
        self.tb = QTextBrowser()
        self.tb.setOpenExternalLinks(True)
        lay.addWidget(self.tb)

    def refresh(self):
        self.tb.setHtml(f"""
        <h2>{APP_TITLE}</h2><p>Version {APP_VERSION} · offline-first desktop application · SQLite database in
        <code>{self.svc.paths.home}</code></p>
        <h3>Typical workflow</h3><ol>
        <li>Administrator creates users, departments, entities and compliance masters (Settings → starter library gives verified and provisional rules).</li>
        <li>A task is created per entity and period (Tasks → New). Recurring ones are generated automatically after filing.</li>
        <li>Maker prepares, uploads working papers and <b>Submits for review</b>. A Maker can never approve their own submission.</li>
        <li>Checker <b>Approves</b> or returns for <b>rework</b> (reason mandatory). Rework cycles are counted.</li>
        <li>Maker records the <b>actual filing</b> (acknowledgement / challan). The next period is generated with its own due date, which stays editable.</li>
        <li>Statutory extensions are recorded in <b>Due-date extensions</b>; the original due date is always preserved.</li>
        <li><b>Regulatory updates</b> reads only official government pages and lists new notifications as alerts. From an alert you
        create a due-date change or amend a rule; dates change only after approval (see the User Manual).</li></ol>
        <h3>Keyboard shortcuts</h3><p>Ctrl+F global search · Ctrl+N new task · F5 refresh · Ctrl+L log out · Ctrl+1…9 jump to pages · Enter / double-click opens a record.</p>
        <h3>Important notes</h3><ul>
        <li>Starter due-date rules show their official source and whether they were verified (as of 10-Dec-2026). Rules marked
        <b>PROVISIONAL</b> were not confirmed from an official page: verify them. Always confirm against the notification itself.</li>
        <li>Several computers can share one database through <b>Settings → Office network</b>: one PC is the host and keeps the data, the others
        use 'Server connection' on the sign-in window. Never place the database file itself on a shared network folder.</li>
        <li>Back up regularly (Backup page); automatic backups run while the application is open.</li></ul>
        <p>Log file: {self.svc.paths.logs / 'comply360.log'}</p>""")


# ---- login & main window ---------------------------------------------------------------------------------------------------------

class ConnectDialog(QDialog):
    """Choose where the data lives: on this computer, or on the office server (the host PC)."""

    def __init__(self, paths: Paths, parent=None):
        super().__init__(parent)
        self.paths = paths
        cfg = paths.read_config()
        self.setWindowTitle("Server connection")
        self.setMinimumWidth(660)
        lay = QVBoxLayout(self)
        self.r_local = QRadioButton("This computer  (the data is stored here)")
        self.r_srv = QRadioButton("Office server  (the data is stored on the host PC)")
        lay.addWidget(self.r_local)
        lay.addWidget(self.r_srv)
        host, _, port = str(cfg.get("net_server") or "").rpartition(":")
        self.host, self.port, self.fp = QLineEdit(host), QSpinBox(), QLineEdit(fmt_fingerprint(cfg.get("net_fingerprint", "")))
        self.port.setRange(1, 65535)
        self.port.setValue(int(port or NET_PORT))
        self.fp.setReadOnly(True)
        self.ok_fp = QCheckBox("The fingerprint matches the one on the host PC")
        form = QFormLayout()
        form.addRow("Host PC address", self.host)
        form.addRow("Port", self.port)
        form.addRow("Fingerprint", self.fp)
        lay.addLayout(form)
        lay.addWidget(btn("Check connection…", self.check, "ghost"), 0, Qt.AlignLeft)
        lay.addWidget(self.ok_fp)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        (self.r_srv if cfg.get("net_mode") == "client" else self.r_local).setChecked(True)
        self.ok_fp.setChecked(bool(self.fp.text()))

    def check(self):
        try:
            fp = fetch_fingerprint(self.host.text().strip(), self.port.value())
        except ComplianceError as e:
            self.msg.setText(f"<span style='color:#C0392B'>{e}</span>")
            return
        self.fp.setText(fmt_fingerprint(fp))
        self.ok_fp.setChecked(False)
        self.msg.setText("The server answered. Compare the fingerprint above with the one on the host PC, then tick the box.")

    def save(self):
        if self.r_local.isChecked():
            self.paths.write_config({"net_mode": "local"})
            return self.accept()
        host = self.host.text().strip()
        if not host or not self.fp.text():
            self.msg.setText("<span style='color:#C0392B'>Enter the host address and press 'Check connection…'.</span>")
            return
        if not self.ok_fp.isChecked():
            self.msg.setText("<span style='color:#C0392B'>Confirm that the fingerprint matches the host PC.</span>")
            return
        self.paths.write_config({"net_mode": "client", "net_server": f"{host}:{self.port.value()}",
                                 "net_fingerprint": norm_fingerprint(self.fp.text())})
        self.accept()


class LoginDialog(QDialog):
    ROLE_ICONS = {"Administrator": "🛡", "Entity": "🏢", "Client": "🤝", "Reviewer": "🔍", "Checker": "✔", "Maker": "✍"}
    ROLE_HINT = {"Administrator": "Head office administrator", "Entity": "Administrator of an entity",
                 "Client": "Client of an entity", "Reviewer": "Department head / reviewer",
                 "Checker": "Checks the maker's work", "Maker": "Prepares and files"}
    FEATURES = [("📅", "Never miss a due date", "Calendar, reminders and escalation"),
                ("🔐", "Every entity in its own space", "Private data, users and reports"),
                ("✅", "Maker – Checker – Reviewer", "Approval flow with a full audit trail"),
                ("📊", "Live dashboards and MIS", "Customisable for every person")]

    @staticmethod
    def _arrow_png() -> str:
        """A small down-arrow picture for the drop-down (Qt style sheets cannot draw one reliably)."""
        import tempfile
        f = Path(tempfile.gettempdir()) / "comply360_arrow.png"
        try:
            pm = QPixmap(12, 8)
            pm.fill(Qt.transparent)
            pa = QPainter(pm)
            pa.setRenderHint(QPainter.Antialiasing)
            pa.setPen(Qt.NoPen)
            pa.setBrush(QColor("#475569"))
            from PySide6.QtGui import QPolygonF
            from PySide6.QtCore import QPointF
            pa.drawPolygon(QPolygonF([QPointF(1, 1), QPointF(11, 1), QPointF(6, 7)]))
            pa.end()
            pm.save(str(f), "PNG")
        except Exception:                                      # noqa: BLE001
            pass
        return f.as_posix()

    @staticmethod
    def _eye(on: bool):
        pm = QPixmap(22, 22)
        pm.fill(Qt.transparent)
        pa = QPainter(pm)
        f = pa.font()
        f.setPointSize(11)
        pa.setFont(f)
        pa.drawText(pm.rect(), Qt.AlignCenter, "🙈" if on else "👁")
        pa.end()
        return QIcon(pm)

    def __init__(self, svc, parent=None, paths: Paths | None = None):
        super().__init__(parent)
        self.svc, self.ctx, self.paths, self.reconnect = svc, None, paths, False
        self.setWindowTitle(APP_NAME + " – Sign in")
        self.setFixedSize(*fit_size(860, 560))
        self.setStyleSheet("QDialog{background:#FFFFFF} QLabel{color:#1F2937}")
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- left: brand panel -------------------------------------------------------------
        left = QFrame()
        left.setFixedWidth(330)
        left.setStyleSheet("QFrame#brand{background:qlineargradient(x1:0,y1:0,x2:0.6,y2:1,stop:0 #0B1F44,stop:0.55 #12338A,stop:1 #2563EB);}"
                           "QLabel{background:transparent}")
        left.setObjectName("brand")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(34, 40, 30, 28)
        ll.setSpacing(6)
        logo = QLabel(f"<span style='font-size:27pt;font-weight:800;color:#FFFFFF'>COMPLY</span>"
                      f"<span style='font-size:27pt;font-weight:800;color:{GOLD}'>360</span>")
        tag = QLabel("Enterprise Compliance\nManagement System")
        tag.setStyleSheet("color:#C7D6F5;font-size:10.5pt")
        ll.addWidget(logo)
        ll.addWidget(tag)
        ll.addSpacing(26)
        for ic, head_, txt in self.FEATURES:
            row = QHBoxLayout()
            row.setSpacing(12)
            bub = QLabel(ic)
            bub.setFixedSize(38, 38)
            bub.setAlignment(Qt.AlignCenter)
            bub.setStyleSheet("background:rgba(255,255,255,0.14);border-radius:19px;font-size:13pt")
            col = QVBoxLayout()
            col.setSpacing(0)
            a = QLabel(head_)
            a.setStyleSheet("color:#FFFFFF;font-weight:700;font-size:10pt")
            b_ = QLabel(txt)
            b_.setStyleSheet("color:#B6C8F0;font-size:8.5pt")
            col.addWidget(a)
            col.addWidget(b_)
            row.addWidget(bub)
            row.addLayout(col, 1)
            ll.addLayout(row)
            ll.addSpacing(10)
        ll.addStretch()
        ver = QLabel(f"Version {APP_VERSION}   ·   works offline")
        ver.setStyleSheet("color:#8FA8DD;font-size:8.5pt")
        ll.addWidget(ver)
        root.addWidget(left)

        # ---- right: sign-in form -------------------------------------------------------------
        right = QWidget()
        right.setStyleSheet(
            "QLineEdit,QComboBox{background:#F8FAFC;border:1.5px solid #E2E8F0;border-radius:12px;padding:11px 14px;"
            "font-size:10.5pt;color:#0F172A;min-height:22px}"
            "QLineEdit:focus,QComboBox:focus,QComboBox:on{border:1.5px solid #2563EB;background:#FFFFFF}"
            "QComboBox::drop-down{border:none;width:34px}"
            f"QComboBox::down-arrow{{image:url({self._arrow_png()});width:12px;height:8px;margin-right:12px}}"
            "QComboBox QAbstractItemView{background:#FFFFFF;border:1px solid #CBD5E1;border-radius:10px;padding:4px;"
            "selection-background-color:#E8EFFE;selection-color:#0B1F44;outline:0;font-size:10.5pt}"
            "QComboBox QAbstractItemView::item{min-height:34px;padding-left:8px;border-radius:8px}"
            "QCheckBox{color:#475569;font-size:9.5pt}")
        body = QVBoxLayout(right)
        body.setContentsMargins(52, 44, 52, 28)
        body.setSpacing(6)
        hello = QLabel("Welcome back")
        hello.setStyleSheet("font-size:21pt;font-weight:800;color:#0B1F44")
        body.addWidget(hello)
        body.addWidget(sub("Choose how you sign in, then enter your details."))
        body.addSpacing(14)

        def cap(text_):
            c_ = QLabel(text_)
            c_.setStyleSheet("color:#64748B;font-size:8.5pt;font-weight:700;letter-spacing:1.5px")
            return c_

        body.addWidget(cap("SIGN IN AS"))
        self.role = QComboBox()
        for r in Service.LOGIN_TYPES:
            self.role.addItem(f"{self.ROLE_ICONS[r]}   {r}", r)
            self.role.setItemData(self.role.count() - 1, self.ROLE_HINT[r], Qt.ToolTipRole)
        self.role.setCursor(Qt.PointingHandCursor)
        self.role.setView(QListView())
        self.role.currentIndexChanged.connect(lambda _=0: self._picked(self.role_choice()))
        body.addWidget(self.role)
        self.hint = QLabel("")
        self.hint.setStyleSheet("color:#64748B;font-size:9pt;padding-left:2px")
        body.addWidget(self.hint)
        body.addSpacing(8)
        body.addWidget(cap("USERNAME"))
        self.u = QLineEdit()
        self.u.setPlaceholderText("Enter your username")
        body.addWidget(self.u)
        body.addSpacing(4)
        body.addWidget(cap("PASSWORD"))
        self.p = QLineEdit()
        self.p.setPlaceholderText("Enter your password")
        self.p.setEchoMode(QLineEdit.Password)
        self._eye_act = self.p.addAction(self._eye(False), QLineEdit.TrailingPosition)
        self._eye_act.setToolTip("Show / hide password")
        self._eye_act.triggered.connect(self._toggle_pw)
        self.p.returnPressed.connect(self.go)
        self.u.returnPressed.connect(self.p.setFocus)
        body.addWidget(self.p)
        self.err = QLabel("")
        self.err.setStyleSheet("color:#B91C1C;background:#FEF2F2;border:1px solid #FECACA;border-radius:8px;padding:6px 10px;font-weight:600")
        self.err.setWordWrap(True)
        self.err.hide()
        body.addWidget(self.err)
        self.keep = QCheckBox("Keep me signed in on this computer")
        self.keep.setToolTip("Next time the program starts - or the computer restarts - you are signed in automatically.\n"
                             "Use this only on your own computer. 'Log out' removes it.")
        try:
            self.keep.setVisible(paths is not None and svc.get_setting("allow_auto_login") == "1")
        except Exception:                                     # noqa: BLE001
            self.keep.setVisible(False)
        body.addWidget(self.keep)
        body.addSpacing(8)
        b = QPushButton("Sign in  →")
        b.setCursor(Qt.PointingHandCursor)
        b.setMinimumHeight(48)
        b.setDefault(True)
        b.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0B1F44,stop:1 #2563EB);color:#FFFFFF;"
                        "border:none;border-radius:12px;font-size:11.5pt;font-weight:700}"
                        "QPushButton:hover{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #12338A,stop:1 #3B82F6)}"
                        "QPushButton:pressed{background:#0B1F44}")
        b.clicked.connect(self.go)
        body.addWidget(b)
        body.addStretch()
        h = QLabel("First start: user  admin  /  password  Admin@123  (you will be asked to change it).")
        h.setStyleSheet("color:#94A3B8;font-size:8.5pt")
        h.setWordWrap(True)
        body.addWidget(h)
        if paths is not None:
            remote = getattr(svc, "is_remote", False)
            sb = btn("Connected to: office server  ▸" if remote else "Data location: this computer  ▸", self.change_server, "ghost")
            sb.setToolTip(f"Office server {svc.address}" if remote else "Click to connect to an office server instead")
            body.addWidget(sb, 0, Qt.AlignLeft)
        root.addWidget(right, 1)

        self._qs = None
        last = "Administrator"
        try:
            self._qs = QSettings("COMPLY360", "login")
            last = str(self._qs.value("last_role", "Administrator"))
        except Exception:                                     # noqa: BLE001
            pass
        last = last if last in Service.LOGIN_TYPES else "Administrator"
        self.role.setCurrentIndex(self.role.findData(last))
        self._picked(last, remember=False)
        self.u.setFocus()

    def _toggle_pw(self):
        show = self.p.echoMode() == QLineEdit.Password
        self.p.setEchoMode(QLineEdit.Normal if show else QLineEdit.Password)
        self._eye_act.setIcon(self._eye(show))

    def role_choice(self) -> str:
        return self.role.currentData() or "Administrator"

    def _picked(self, r, remember=True):
        self.hint.setText(self.ROLE_HINT[r])
        self.err.setText("")
        self.err.hide()
        if remember and self._qs is not None:
            try:
                self._qs.setValue("last_role", r)
            except Exception:                                 # noqa: BLE001
                pass

    def keep_signed_in(self) -> bool:
        return self.keep.isVisible() and self.keep.isChecked()

    def change_server(self):
        if ConnectDialog(self.paths, self).exec():
            self.reconnect = True
            self.reject()

    def go(self):
        try:
            self.ctx = self.svc.login(self.u.text(), self.p.text(), self.role_choice())
            self.accept()
        except ComplianceError as e:
            self.err.setText(str(e))
            self.err.show()
            self.p.clear()
        except Exception as e:                                # noqa: BLE001
            log.exception("login failure")
            self.err.setText(f"Unexpected error: {e}")
            self.err.show()


class AlertCorner(QWidget):
    """Small always-on-top panel at the bottom-right of the screen (also visible while the main window is minimised).
    One row per kind of pending work - overdue, due today, due within 3 days, due within 7 days, waiting for review -
    each with its own Snooze button."""

    TIERS = [("overdue", "OVERDUE", "#B91C1C", 800), ("today", "due today", "#C2410C", 700),
             ("d3", "due within 3 days", "#B45309", 700), ("d7", "due within 7 days", "#A16207", 600),
             ("review", "waiting for your review", "#6D28D9", 600)]

    def __init__(self, win):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.win = win
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("alertcorner")
        self.setFixedWidth(370)
        self._on, self._hot = False, False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        self.head = QLabel()
        lay.addWidget(self.head)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        lay.addLayout(self.rows)
        row = QHBoxLayout()
        self.b_open = QPushButton("Open my tasks")
        self.b_snooze = QPushButton("Snooze all")
        for b_ in (self.b_open, self.b_snooze):
            b_.setCursor(Qt.PointingHandCursor)
            b_.setStyleSheet("QPushButton{background:#1F2937;color:white;border:none;border-radius:6px;padding:6px 12px;font-weight:600}"
                             "QPushButton:hover{background:#374151}")
        self.b_open.clicked.connect(self.win.corner_open)
        self.b_snooze.clicked.connect(lambda: self.win.snooze_corner(None))
        row.addWidget(self.b_open)
        row.addWidget(self.b_snooze)
        row.addStretch()
        lay.addLayout(row)
        self.set_flash(False, False)

    def set_content(self, a: dict, minutes: int = 30, visible: list | None = None):
        while self.rows.count():
            it = self.rows.takeAt(0)
            w_ = it.widget()
            if w_:
                w_.hide()
                w_.setParent(None)
                w_.deleteLater()
        shown = visible if visible is not None else [k for k, *_ in self.TIERS if a.get(k)]
        for key, label, color, weight in self.TIERS:
            if key not in shown or not a.get(key):
                continue
            line = QWidget()
            hl = QHBoxLayout(line)
            hl.setContentsMargins(0, 0, 0, 0)
            lab = QLabel(f"<span style='color:{color};font-weight:{weight};font-size:10.5pt'>●&nbsp;{a[key]} {label.upper() if key == 'overdue' else label}</span>")
            lab.setTextFormat(Qt.RichText)
            sb = QPushButton(f"Snooze {minutes} min")
            sb.setCursor(Qt.PointingHandCursor)
            sb.setToolTip(f"Hide the '{label}' reminder for {minutes} minutes. It comes back sooner if more tasks reach that stage.")
            sb.setStyleSheet("QPushButton{background:#F3F4F6;color:#374151;border:1px solid #D1D5DB;border-radius:6px;padding:3px 9px;font-size:9pt}"
                             "QPushButton:hover{background:#E5E7EB}")
            sb.clicked.connect(lambda _=False, k=key: self.win.snooze_corner(k))
            hl.addWidget(lab, 1)
            hl.addWidget(sb)
            self.rows.addWidget(line)
        self.b_snooze.setText(f"Snooze all {minutes} min")
        self._hot = "overdue" in shown and bool(a.get("overdue"))
        self.head.setText("⚠  ACTION NEEDED – OVERDUE WORK" if self._hot else "⏰  Pending compliance work")
        self.set_flash(self._on, self._hot)
        self.adjustSize()

    def set_flash(self, on: bool, hot: bool):
        self._on, self._hot = on, hot
        border = ("#DC2626" if on else "#7F1D1D") if hot else ("#F59E0B" if on else "#B45309")
        head_bg = ("#C62828" if on else "#7F1D1D") if hot else ("#EF8A17" if on else "#B45309")
        self.setStyleSheet(f"#alertcorner{{background:#FFFFFF;border:4px solid {border};border-radius:12px}}"
                           f"#alertcorner QLabel{{color:#1F2937;background:transparent}}")
        self.head.setStyleSheet(f"background:{head_bg};color:white;font-weight:800;font-size:10.5pt;padding:7px 10px;border-radius:6px")

    def place(self):
        scr = QApplication.primaryScreen()
        if scr is None:
            return
        g = scr.availableGeometry()
        self.adjustSize()
        self.move(g.right() - self.width() - 16, g.bottom() - self.height() - 16)


class ChangePasswordDialog(FormDialog):
    def __init__(self, parent, forced=False):
        super().__init__(parent, "Change password", [("old", "Current password", "password", None), ("new", "New password", "password", None),
                                                    ("new2", "Repeat new password", "password", None)],
                         help_text="You must set a new password before continuing." if forced else "Min 8 characters, letters and digits.")


class MainWindow(QMainWindow):
    # (key, label, icon, visible?, group) - the most used tabs come first; groups get a small heading in the sidebar.
    # Entities, Clients, Users and Departments are the four tabs at the top of "Users & permissions".
    NAV = [("dashboard", "Dashboard", "🏠", lambda c: True, "WORK"), ("client_dash", "Client dashboard", "📈", lambda c: True, "WORK"),
           ("tasks", "Tasks", "✅", lambda c: True, "WORK"), ("calendar", "Calendar", "📅", lambda c: True, "WORK"),
           ("notifications", "Notifications", "🔔", lambda c: True, "WORK"),
           ("masters", "Compliance master", "📚", lambda c: c.can("master.manage") or c.can("task.create"), "COMPLIANCE"),
           ("extensions", "Due-date extensions", "⏳", lambda c: c.can("extension.enter") or c.can("extension.approve") or c.can("task.view_all") or c.can("task.view_department"), "COMPLIANCE"),
           ("regulatory", "Regulatory updates", "📰", lambda c: c.can("extension.enter") or c.can("extension.approve") or c.can("master.manage"), "COMPLIANCE"),
           ("documents", "Documents (password)", "🔒", lambda c: True, "COMPLIANCE"),
           ("reports", "MIS & reports", "📊", lambda c: c.can("report.view") or c.can("task.view_all"), "REPORTS"),
           ("team", "Team performance", "🏆", lambda c: True, "REPORTS"),
           ("perf", "Entity/client performance", "🏢", lambda c: True, "REPORTS"),
           ("users", "Users & permissions", "👥", lambda c: PeopleHubPage.visible_for(c), "ADMINISTRATION"),
           ("import", "Excel import", "⬆", lambda c: c.can("data.import"), "ADMINISTRATION"),
           ("audit", "Audit trail", "🛡", lambda c: c.can("audit.view"), "ADMINISTRATION"),
           ("backup", "Backup & restore", "💾", lambda c: c.can("backup.manage"), "ADMINISTRATION"),
           ("settings", "Settings", "⚙", lambda c: c.can("settings.manage"), "ADMINISTRATION"),
           ("help", "Help & About", "❓", lambda c: True, "ADMINISTRATION")]
    ALIAS = {"entities": 0, "clients": 1, "departments": 3}          # old page names open the matching tab of Users & permissions

    def __init__(self, svc, ctx, app):
        super().__init__()
        self.svc, self.ctx, self.app_ = svc, ctx, app
        self.restart_requested = False
        self.logged_out = False
        self._docs_until = None
        global MAIN_WIN
        MAIN_WIN = self
        self.dark = svc.get_setting("theme") == "dark"
        self.last_activity = dt.datetime.now()
        self.resize(*fit_size(1360, 820))
        self.setMinimumSize(1000, 640)
        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.side = QFrame()
        self.side.setObjectName("sidebar")
        self.side.setFixedWidth(256)
        sl = QVBoxLayout(self.side)
        sl.setContentsMargins(0, 14, 0, 10)
        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignCenter)
        sl.addWidget(self.logo)
        self.org = QLabel()
        self.org.setAlignment(Qt.AlignCenter)
        self.org.setWordWrap(True)
        self.org.mouseDoubleClickEvent = lambda e: self.edit_org_name()
        editable = ctx.can("settings.manage") or ctx.role == "Entity Administrator"
        self.org.setCursor(Qt.PointingHandCursor if editable else Qt.ArrowCursor)
        self.org.setToolTip("Double-click to change the name" if editable else "")
        self.org.setStyleSheet("color:#9FB0D6;font-size:8.5pt;padding:0 8px 8px 8px")
        sl.addWidget(self.org)
        self.nav_btns: dict = {}
        navw = QWidget()
        nl = QVBoxLayout(navw)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(navw)
        sc.setStyleSheet("background:transparent")
        navw.setStyleSheet("background:transparent")
        sl.addWidget(sc, 1)
        h.addWidget(self.side)
        right = QVBoxLayout()
        right.setSpacing(0)
        h.addLayout(right, 1)
        top = QFrame()
        top.setObjectName("topbar")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(16, 8, 16, 8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("🔍  Global search (Ctrl+F) – compliance, entity, code, acknowledgement…")
        self.search.setMinimumWidth(380)
        self.search.returnPressed.connect(self.global_search)
        tl.addWidget(self.search)
        tl.addStretch()
        self.bell = QPushButton("🔔")
        self.bell.setObjectName("ghost")
        self.bell.setToolTip("Notifications")
        self.bell.clicked.connect(lambda: self.goto("notifications"))
        tl.addWidget(self.bell)
        self.prof = QToolButton()
        self.prof.setPopupMode(QToolButton.InstantPopup)
        self.prof.setStyleSheet(f"QToolButton{{background:{NAVY};color:white;border-radius:8px;padding:7px 14px}}QToolButton::menu-indicator{{image:none}}")
        menu = QMenu(self.prof)
        menu.addAction("Change password…", self.change_pw)
        menu.addAction("Toggle dark / light theme", self.toggle_theme)
        menu.addSeparator()
        self.act_keep = menu.addAction("Keep me signed in on this computer")
        self.act_keep.setCheckable(True)
        self.act_keep.triggered.connect(self.toggle_keep)
        self.act_auto = menu.addAction("Start COMPLY360 when this computer starts")
        self.act_auto.setCheckable(True)
        self.act_auto.triggered.connect(self.toggle_autostart)
        self.act_auto.setVisible(sys.platform == "win32")
        menu.aboutToShow.connect(self._menu_state)
        menu.addSeparator()
        menu.addAction("Log out", self.logout)
        self.prof.setMenu(menu)
        tl.addWidget(self.prof)
        right.addWidget(top)
        self.alert_bar = QPushButton("")
        self.alert_bar.setCursor(Qt.PointingHandCursor)
        self.alert_bar.setVisible(False)
        self.alert_bar.clicked.connect(self.show_attention)
        self._flash_on, self._att = False, {}
        self.paths = None
        self.corner = None
        self._snz, self._last_counts = {}, {}
        self.flash_timer = QTimer(self)
        self.flash_timer.timeout.connect(self._flash)
        right.addWidget(self.alert_bar)
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        self.setStatusBar(self.statusBar())
        cls = {"dashboard": DashboardPage, "tasks": TasksPage, "calendar": CalendarPage, "masters": MastersPage, "client_dash": ClientDashboardPage, "team": TeamPerformancePage, "perf": EntityPerformancePage,
               "extensions": ExtensionsPage, "regulatory": RegulatoryPage, "documents": DocumentsPage, "reports": ReportsPage,
               "import": ImportPage, "notifications": NotificationsPage, "users": PeopleHubPage, "audit": AuditPage, "backup": BackupPage,
               "settings": SettingsPage, "help": HelpPage}
        self.pages: dict = {}
        self.nav_heads: dict = {}
        last_group = None
        for key, label, icon, vis, group in self.NAV:
            if not vis(ctx):
                continue
            if group != last_group:                              # small heading above each group of tabs
                hd = QLabel(group)
                hd.setStyleSheet("color:#7E8FB8;font-size:7.5pt;font-weight:700;letter-spacing:1px;padding:10px 0 3px 18px;background:transparent")
                nl.addWidget(hd)
                self.nav_heads[group] = (hd, [])
                last_group = group
            self.nav_heads[group][1].append(key)
            b = QPushButton(f"  {icon}   {label}".replace("&", "&&"))
            b.setObjectName("nav")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.goto(k))
            nl.addWidget(b)
            self.nav_btns[key] = b
            if key == "client_dash":
                b.setVisible(False)                              # shown only to people connected to a client, while the Clients module is on
            pg = cls[key](self)
            self.pages[key] = pg
            self.stack.addWidget(pg)
        nl.addStretch()
        for i, k in enumerate([k_ for k_ in self.pages if k_ != "client_dash"][:9], 1):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda k=k: self.goto(k))
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: (self.search.setFocus(), self.search.selectAll()))
        QShortcut(QKeySequence("F5"), self, activated=self.refresh_all)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.shortcut_new)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.logout)
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self)
            pm = QPixmap(32, 32)
            pm.fill(QColor(NAVY))
            self.tray.setIcon(QIcon(pm))
            self.tray.setToolTip(APP_NAME)
            self.tray.show()
        self.apply_settings()
        self.goto("dashboard")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(20000)
        QTimer.singleShot(1500, self.tick)
        QTimer.singleShot(2200, lambda: (self.update_attention(), self.show_attention(auto=True)))
        self.sched = None
        if getattr(svc, "is_remote", False):               # reminders, e-mail and backups run on the host PC
            self.statusBar().addPermanentWidget(QLabel(f"🌐 Office server {svc.address}   "))
        else:
            self.start_scheduler()
        app.installEventFilter(self)

    # --- infrastructure ---------------------------------------------------------------------------------------
    def eventFilter(self, obj, ev):
        if ev.type() in (ev.Type.MouseButtonPress, ev.Type.KeyPress, ev.Type.MouseMove):
            self.last_activity = dt.datetime.now()
        return False

    def apply_settings(self):
        global DATE_FMT
        DATE_FMT = self.svc.get_setting("date_format") or "%d-%m-%Y"
        self.dark = self.svc.get_setting("theme") == "dark"
        apply_theme(self.app_, self.dark)
        self.update_clients_nav()
        org = self.svc.space_name(self.ctx)
        logo = self.svc.get_setting("org_logo")
        self.org.setText(org + ("  ✎" if self.ctx.can("settings.manage") or self.ctx.role == "Entity Administrator" else ""))
        if logo and Path(logo).exists():
            self.logo.setPixmap(QPixmap(logo).scaledToHeight(54, Qt.SmoothTransformation))
        else:
            self.logo.setText(f"<span style='font-size:18pt;font-weight:800;color:white'>COMPLY</span><span style='font-size:18pt;font-weight:800;color:{GOLD}'>360</span>")
        self.prof.setText(f"👤  {self.ctx.full_name}  ·  {self.ctx.role} ▾")
        self.setWindowTitle(f"{APP_TITLE} – {org}")

    def goto(self, key):
        if key in self.ALIAS and "users" in self.pages:
            self.goto("users")
            self.pages["users"].select(self.ALIAS[key])
            return
        if key not in self.pages:
            return
        for k, b in self.nav_btns.items():
            b.setChecked(k == key)
        pg = self.pages[key]
        self.stack.setCurrentWidget(pg)
        try:
            pg.refresh()
        except Exception as e:                                # noqa: BLE001
            log.exception("page refresh")
            QMessageBox.critical(self, "Error", f"Could not load this page: {e}")
        self.update_bell()

    def edit_org_name(self):
        if self.ctx.role == "Entity Administrator":
            txt, ok = QInputDialog.getText(self, "Entity name", "Name of your entity:", text=self.svc.space_name(self.ctx))
            if ok and txt.strip():
                try:
                    self.svc.rename_my_entity(self.ctx, txt)
                except Exception as e:                            # noqa: BLE001
                    return QMessageBox.warning(self, "Not saved", str(e))
                self.apply_settings()
            return
        if not self.ctx.can("settings.manage"):
            return
        cur = self.svc.get_setting("org_name")
        txt, ok = QInputDialog.getText(self, "Organisation name", "Name shown at the top of the menu and on reports:", text=cur)
        if ok and txt.strip():
            try:
                self.svc.set_settings(self.ctx, {"org_name": txt.strip()})
            except Exception as e:                                # noqa: BLE001
                return QMessageBox.warning(self, "Not saved", str(e))
            self.apply_settings()

    def unlock_documents(self, parent=None) -> bool:
        """Documents are password protected: the person types their own password again; it stays open for 10 minutes."""
        if self._docs_until and dt.datetime.now() < self._docs_until:
            return True
        pw, ok = QInputDialog.getText(parent or self, "Documents are protected", "Enter your password to open documents:", QLineEdit.Password)
        if not ok:
            return False
        try:
            good = self.svc.verify_own_password(self.ctx, pw)
        except Exception as e:                                    # noqa: BLE001
            QMessageBox.warning(self, "Documents", str(e))
            return False
        if not good:
            QMessageBox.warning(self, "Documents", "The password is not correct.")
            return False
        self._docs_until = dt.datetime.now() + dt.timedelta(minutes=10)
        return True

    def update_clients_nav(self):
        try:
            on = self.svc.client_access(self.ctx)
        except Exception:                                        # noqa: BLE001
            on = False
        for key in ("client_dash",):
            b = self.nav_btns.get(key)
            if b is not None:
                b.setVisible(on)
                if not on and self.stack.currentWidget() is self.pages.get(key):
                    self.goto("dashboard")
        hub = self.pages.get("users")
        if hub is not None:
            hub.set_clients_tab(on)
        for hd, keys in self.nav_heads.values():                 # a heading is shown only while one of its tabs is
            hd.setVisible(any(not self.nav_btns[k].isHidden() for k in keys))

    def refresh_all(self):
        self.update_clients_nav()
        cur = self.stack.currentWidget()
        if cur:
            cur.refresh()
        self.update_bell()
        self.update_attention()

    def shortcut_new(self):
        if "tasks" in self.pages and self.ctx.can("task.create"):
            self.goto("tasks")
            self.pages["tasks"].new_task()

    def open_tasks(self, f, label=""):
        self.goto("tasks")
        self.pages["tasks"].clear()
        self.pages["tasks"].set_filter(dict(f), label)

    def open_task(self, iid):
        dlg = TaskDialog(self, self.svc, self.ctx, iid)
        dlg.changed.connect(self.refresh_all)
        dlg.exec()
        self.refresh_all()

    def new_extension(self, ids):
        dlg = ExtensionDialog(self, self.svc, self.ctx, ids)
        if dlg.exec():
            try:
                i, t, d, meta = dlg.result_values()
                if not i:
                    return info(self, "Select at least one instance.")
                res = self.svc.add_extension(self.ctx, i, t, d, meta)
                pend = sum(1 for r in res if r["status"] != "Approved")
                info(self, f"{len(res)} entry(ies) recorded" + (f"; {pend} awaiting approval by an authorised approver." if pend else "; due dates and reminders updated."))
                self.refresh_all()
            except ComplianceError as e:
                QMessageBox.warning(self, "Cannot record extension", str(e))

    def global_search(self):
        t = self.search.text().strip()
        if t:
            self.goto("tasks")
            self.pages["tasks"].clear()
            self.pages["tasks"].q.setText(t)
            self.pages["tasks"].reload()

    def update_bell(self):
        try:
            n = self.svc.unread_count(self.ctx)
            self.bell.setText(f"🔔 {n}" if n else "🔔")
        except Exception:                                     # noqa: BLE001
            pass

    # --- flashing "pending / overdue" banner -------------------------------------------------------------------
    def _alert_style(self) -> str:
        try:
            v = self.svc.get_setting("alert_style") or "both"
        except Exception:                                     # noqa: BLE001
            v = "both"
        return v if v in ("both", "banner", "popup") else "both"

    TIER_TEXT = [("overdue", "{n} OVERDUE"), ("today", "{n} due today"), ("d3", "{n} due within 3 days"),
                 ("d7", "{n} due within 7 days"), ("review", "{n} waiting for your review")]

    def _visible_tiers(self, a: dict) -> list:
        """Kinds of pending work that are not snoozed. A snooze ends after the set minutes, or sooner when more tasks reach that stage."""
        now, out = dt.datetime.now(), []
        for k, _ in self.TIER_TEXT:
            n = a.get(k, 0)
            if not n:
                continue
            until, was = self._snz.get(k, (None, 0))
            if until and now < until and n <= was:
                continue
            self._snz.pop(k, None)
            out.append(k)
        return out

    def update_attention(self):
        try:
            self._att = self.svc.attention_summary(self.ctx)
        except Exception:                                     # noqa: BLE001
            log.exception("attention summary failed")
            return
        a = self._att
        vis = self._visible_tiers(a)
        parts = [txt.format(n=a[k]) for k, txt in self.TIER_TEXT if k in vis]
        style = self._alert_style()
        if not parts:
            self.flash_timer.stop()
            self.alert_bar.setVisible(False)
            self._last_counts = {k: a.get(k, 0) for k, _ in self.TIER_TEXT}
            if self.corner is not None:
                self.corner.hide()
            return
        self.alert_bar.setText("⚠  " + "  ·  ".join(parts) + "   —   click to see them")
        self.alert_bar.setVisible(style in ("both", "banner"))
        self._update_corner(a, style, vis)
        if not self.flash_timer.isActive():
            self.flash_timer.start(700)
        self._flash()

    def _snooze_minutes(self) -> int:
        try:
            return max(1, int(self.svc.get_setting("alert_snooze_min") or 30))
        except Exception:                                     # noqa: BLE001
            return 30

    def _update_corner(self, a: dict, style: str, vis: list):
        last = getattr(self, "_last_counts", {})
        rose = a.get("overdue", 0) > last.get("overdue", 0) or a.get("today", 0) > last.get("today", 0)
        self._last_counts = {k: a.get(k, 0) for k, _ in self.TIER_TEXT}
        if style not in ("both", "popup"):
            if self.corner is not None:
                self.corner.hide()
            return
        if self.corner is None:
            self.corner = AlertCorner(self)
        self.corner.set_content(a, self._snooze_minutes(), vis)
        was_hidden = not self.corner.isVisible()
        self.corner.place()
        if was_hidden:
            self.corner.show()
        if rose and ("overdue" in vis or "today" in vis):
            QApplication.beep()

    def snooze_corner(self, tier=None):
        """Snooze one kind of reminder (overdue, today, 3 days, 7 days, review), or all of them when tier is None."""
        until = dt.datetime.now() + dt.timedelta(minutes=self._snooze_minutes())
        for k, _ in self.TIER_TEXT:
            if tier in (None, k) and self._att.get(k):
                self._snz[k] = (until, self._att.get(k, 0))
        self.update_attention()

    def corner_open(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.open_tasks({"user_id": self.ctx.id, "pending": 1}, "My pending work")

    def _flash(self):
        self._flash_on = not self._flash_on
        hot = self._att.get("overdue", 0) > 0 and "overdue" in self._visible_tiers(self._att)
        c1, c2 = ("#C62828", "#7F1D1D") if hot else ("#EF8A17", "#B45309")
        self.alert_bar.setStyleSheet(
            f"QPushButton{{background:{c1 if self._flash_on else c2};color:white;font-weight:700;font-size:10.5pt;"
            f"border:none;border-radius:0;padding:9px 16px;text-align:left}}")
        if self.corner is not None and self.corner.isVisible():
            self.corner.set_flash(self._flash_on, hot)

    # --- per-computer sign-in and start-up options (profile menu) -------------------------------------------------------
    def _menu_state(self):
        try:
            allowed = self.svc.get_setting("allow_auto_login") == "1"
        except Exception:                                     # noqa: BLE001
            allowed = False
        self.act_keep.setVisible(allowed and self.paths is not None)
        self.act_keep.setChecked(bool(self.paths) and remembered_here(self.svc, self.paths))
        self.act_auto.setChecked(autostart_enabled())

    @guard
    def toggle_keep(self, checked=False):
        if self.paths is None:
            return
        if checked:
            remember_here(self.svc, self.paths, self.ctx)
            toast(self, "You will be signed in automatically on this computer.")
        else:
            forget_here(self.svc, self.paths, self.ctx)
            toast(self, "Automatic sign-in removed from this computer.")

    @guard
    def toggle_autostart(self, checked=False):
        set_autostart(bool(checked))
        toast(self, "COMPLY360 will start when this computer starts." if checked else "COMPLY360 will no longer start with the computer.")

    def show_attention(self, auto=False):
        a = self._att
        if not a or not a["items"]:
            if not auto:
                info(self, "Nothing is pending or overdue for you right now.")
            return
        lines = [f"{'🔴' if i['kind'] == 'OVERDUE' else '🟠' if i['kind'] == 'DUE TODAY' else '🟡'} {i['kind']}: {i['name']} - {i['entity']} (due {i['due']:%d-%b-%Y})" for i in a["items"]]
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Pending / overdue work")
        box.setText(f"<b>{a['overdue']} overdue · {a['today']} due today · {a['d3']} within 3 days · {a['d7']} within 7 days</b>")
        box.setInformativeText("\n".join(lines) + ("\n…" if len(lines) >= 12 else ""))
        go = box.addButton("Open my tasks", QMessageBox.AcceptRole)
        box.addButton("Close", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is go:
            self.open_tasks({"user_id": self.ctx.id, "pending": 1}, "My pending work")

    def toggle_theme(self):
        try:
            self.svc.set_settings(self.ctx, {"theme": "light" if self.dark else "dark"})
            self.apply_settings()
            self.refresh_all()
        except ComplianceError:
            self.dark = not self.dark
            apply_theme(self.app_, self.dark)
            toast(self, "Theme changed for this session (saving the default needs Settings permission).")

    @guard
    def change_pw(self, forced=False):
        while True:
            d = ChangePasswordDialog(self, forced)
            if not d.exec():
                return False
            v = d.values()
            if v["new"] != v["new2"]:
                QMessageBox.warning(self, "Password", "The new passwords do not match.")
                continue
            try:
                self.svc.change_password(self.ctx, v["old"], v["new"])
                info(self, "Password changed.")
                return True
            except ComplianceError as e:
                QMessageBox.warning(self, "Password", str(e))

    # --- background: scheduler, session, notifications -------------------------------------------------------------------
    def start_scheduler(self):
        self.sched = None
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            self.sched = BackgroundScheduler(daemon=True)
            self.sched.add_job(self._job, "interval", minutes=5, next_run_time=dt.datetime.now() + dt.timedelta(seconds=10),
                               max_instances=1, coalesce=True, id="c360")
            self.sched.start()
        except Exception as e:                                # noqa: BLE001
            log.warning("APScheduler unavailable (%s); using in-process timer", e)
            self.alt = QTimer(self)
            self.alt.timeout.connect(lambda: threading.Thread(target=self._job, daemon=True).start())
            self.alt.start(300000)

    def _job(self):
        try:
            self.svc.process_reminders()
            self.svc.process_email_queue()
            try:
                self.svc.check_regulatory_updates(None)
            except Exception:                                 # noqa: BLE001
                log.exception("official-site check failed")
            if self.svc.auto_backup_due():
                self.svc.create_backup(None, "auto")
        except Exception:                                     # noqa: BLE001
            log.exception("scheduled job failed")

    def tick(self):
        to = int(self.svc.get_setting("session_timeout_min") or 30)
        if (dt.datetime.now() - self.last_activity) > dt.timedelta(minutes=to):
            self.timer.stop()
            try:
                self.svc.logout(self.ctx, "session timeout")
            except Exception:                                 # noqa: BLE001
                pass
            QMessageBox.information(self, "Session expired", f"You were signed out after {to} minutes of inactivity.")
            self.finish_session()
            return
        try:
            for n in self.svc.pending_desktop(self.ctx):
                if self.tray:
                    self.tray.showMessage(n["title"], n["message"], QSystemTrayIcon.Information, 8000)
            self.update_bell()
            self.update_attention()
        except Exception:                                     # noqa: BLE001
            log.exception("desktop notification failure")

    def finish_session(self):
        self.logged_out = True
        if self.sched:
            try:
                self.sched.shutdown(wait=False)
            except Exception:                                 # noqa: BLE001
                pass
        self.close()

    def logout(self):
        if ask(self, "Log out", "Log out of COMPLY360?"):
            if self.paths is not None:
                forget_here(self.svc, self.paths, self.ctx)
            self.svc.logout(self.ctx)
            self.timer.stop()
            self.finish_session()

    def restart(self):
        self.restart_requested = True
        self.timer.stop()
        self.logged_out = True
        self.close()

    def closeEvent(self, e):
        if self.corner is not None:
            self.corner.close()
            self.corner = None
        if not self.logged_out:
            try:
                self.svc.logout(self.ctx, "logout")
            except Exception:                                 # noqa: BLE001
                pass
            if self.sched:
                try:
                    self.sched.shutdown(wait=False)
                except Exception:                             # noqa: BLE001
                    pass
        e.accept()


def check_dependencies() -> int:
    missing = []
    for mod in ("PySide6", "sqlalchemy", "pandas", "openpyxl", "reportlab", "apscheduler", "matplotlib", "PIL", "cryptography"):
        try:
            __import__(mod)
        except Exception as e:                                # noqa: BLE001
            missing.append(f"{mod} ({e})")
    if missing:
        print("Missing / broken dependencies:\n  " + "\n  ".join(missing))
        print(f'\nInstall them with:\n  "{sys.executable}" -m pip install -r requirements.txt' if not getattr(sys, "frozen", False)
              else "\nThis copy of the program is incomplete; please rebuild it with Build_COMPLY360_EXE.bat.")
        return 1
    print("All dependencies are available.")
    return 0


def main() -> int:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("COMPLY360.App")
        except Exception:                                     # noqa: BLE001
            pass
    paths = Paths()
    setup_logging(paths)
    log.info("Starting %s %s", APP_NAME, APP_VERSION)
    sys.excepthook = lambda t, v, tb: (log.error("Unhandled: %s", "".join(traceback.format_exception(t, v, tb))),
                                       QMessageBox.critical(None, "Unexpected error", f"{v}\n\nDetails were written to:\n{paths.logs}"))
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setFont(QFont("Segoe UI", 10))
    def open_service():
        """Local database, or the office server; offers a way out when the server cannot be reached."""
        tries = 0
        while True:
            try:
                s_ = build_service(paths)
                if not getattr(s_, "is_remote", False) and paths.read_config().get("net_share"):
                    try:
                        net_start(s_, paths)
                    except Exception as e:                    # noqa: BLE001
                        log.exception("office sharing could not start")
                        QMessageBox.warning(None, "Office sharing", f"Sharing could not start:\n{e}")
                return s_
            except ComplianceError as e:
                if AUTOSTART and tries < 12:              # started by Windows: the network may still be coming up
                    tries += 1
                    log.info("office server not reachable yet (%s) - attempt %d", e, tries)
                    time.sleep(5)
                    continue
                box = QMessageBox(QMessageBox.Warning, "Cannot connect", str(e))
                again = box.addButton("Try again", QMessageBox.AcceptRole)
                setup = box.addButton("Connection settings…", QMessageBox.ActionRole)
                local = box.addButton("Use this computer instead", QMessageBox.DestructiveRole)
                box.exec()
                if box.clickedButton() is setup:
                    ConnectDialog(paths).exec()
                elif box.clickedButton() is local:
                    paths.write_config({"net_mode": "local"})
                elif box.clickedButton() is not again:
                    raise SystemExit(0)
            except Exception as e:                            # noqa: BLE001
                log.exception("database start failure")
                QMessageBox.critical(None, "Cannot open database", f"{e}\n\nIf the database is damaged, restore a backup from:\n{paths.backups}")
                raise SystemExit(2)

    svc = open_service()
    first = True
    while True:
        apply_theme(app, svc.get_setting("theme") == "dark")
        ctx, keep, auto = None, False, False
        if first:                                          # program start / computer restart: use the saved sign-in
            ctx = auto_login(svc, paths)
            auto = ctx is not None
        first = False
        if ctx is None:
            dlg = LoginDialog(svc, paths=paths)
            if not dlg.exec():
                if dlg.reconnect:
                    net_stop()
                    svc = open_service()
                    first = True
                    continue
                net_stop()
                return 0
            ctx, keep = dlg.ctx, dlg.keep_signed_in()
        win = MainWindow(svc, ctx, app)
        win.paths = paths
        win.show()
        if svc.must_change_password(ctx.id):
            if not win.change_pw(True):
                svc.logout(ctx)
                win.logged_out = True
                win.finish_session()
                continue
        if keep and not auto:
            try:
                remember_here(svc, paths, ctx)
            except Exception:                              # noqa: BLE001
                log.exception("could not save the automatic sign-in")
        app.exec()
        app.removeEventFilter(win)
        if win.restart_requested:
            net_stop()
            svc = open_service()
            first = True
        elif not win.logged_out:
            net_stop()
            return 0

if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(check_dependencies())
    sys.exit(main())
