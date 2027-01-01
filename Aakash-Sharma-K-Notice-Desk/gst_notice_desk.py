"""GST Notice Desk - offline GST notice and order tracker (import route).

Run:            python gst_notice_desk.py
Self test:      python gst_notice_desk.py --selftest

No document text leaves this computer. Network use: pip on first run, Gmail
DRAFTS if you choose (nothing is ever sent), "Verify GSTIN" (public search) and
"Portal download", which opens the GST portal in Chrome with a saved login. You
type every CAPTCHA and OTP yourself.
"""
import base64
import csv
import functools
import hashlib
import importlib
import json
import os
import queue
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from datetime import date, datetime
from email.message import EmailMessage
from pathlib import Path

# ------------------------------------------------------------ library setup
BASE_LIBS = {  # import name: pip requirement
    "pymupdf": "pymupdf>=1.24,<2",
    "openpyxl": "openpyxl>=3.1,<4",
    "docx": "python-docx>=1.1,<2",
    "cryptography": "cryptography>=42",
    "customtkinter": "customtkinter>=5.2,<6",
}
GMAIL_LIBS = {
    "googleapiclient": "google-api-python-client>=2,<3",
    "google_auth_oauthlib": "google-auth-oauthlib>=1,<2",
}


def ensure(libs):
    missing = []
    for module, requirement in libs.items():
        try:
            importlib.import_module(module)
        except ImportError:
            missing.append(requirement)
    if missing:
        if getattr(sys, "frozen", False):
            raise RuntimeError("Libraries missing from the .exe: " + ", ".join(missing))
        print("First run: installing", ", ".join(missing))
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])
        except subprocess.CalledProcessError:
            sys.exit("Could not install libraries. Check the internet connection and run again.")
        importlib.invalidate_caches()


ensure(BASE_LIBS)

import pymupdf  # noqa: E402
from cryptography.fernet import Fernet, InvalidToken  # noqa: E402
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC  # noqa: E402
from docx import Document  # noqa: E402
from openpyxl import Workbook, load_workbook  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402

# ------------------------------------------------------------ rules
FIRM = "Sharma A K & Associates, Chartered Accountants"
DEFAULT_RULES = {
    "signature": FIRM,
    "issues": [
        {"name": "GSTR-1 vs GSTR-3B liability mismatch",
         "keywords": ["gstr-1", "gstr1"], "also": ["3b"],
         "reason": "Outward tax in GSTR-1 appears higher than tax paid in GSTR-3B.",
         "plan": "Reconcile GSTR-1, GSTR-3B and books month-wise; check amendments and credit notes.",
         "documents": "GSTR-1, GSTR-3B, sales register, credit notes, reconciliation statement"},
        {"name": "ITC mismatch: GSTR-3B vs GSTR-2B/2A",
         "keywords": ["2b", "2a"], "also": ["itc", "input tax credit"],
         "reason": "ITC claimed appears higher than ITC reflected in GSTR-2B/2A.",
         "plan": "Match purchase register with GSTR-2B; obtain supplier proof for unmatched invoices.",
         "documents": "Purchase register, tax invoices, GSTR-2B, payment proof, supplier certificate"},
        {"name": "Reverse charge (RCM)",
         "keywords": ["reverse charge", "rcm"], "also": [],
         "reason": "Tax under reverse charge appears unpaid or short paid.",
         "plan": "Review expense ledgers for RCM supplies and trace cash payment in GSTR-3B.",
         "documents": "Expense ledgers, RCM invoices, self-invoices, electronic cash ledger"},
        {"name": "E-way bill vs returns",
         "keywords": ["e-way", "eway"], "also": [],
         "reason": "E-way bill turnover does not agree with turnover in returns.",
         "plan": "Match e-way bills with invoices; identify cancellations, returns and job work movements.",
         "documents": "E-way bill report, invoices, delivery challans, sales register"},
        {"name": "Blocked or ineligible ITC",
         "keywords": ["17(5)", "blocked credit", "ineligible itc"], "also": [],
         "reason": "Credit appears to have been taken on ineligible supplies.",
         "plan": "Check nature of each purchase against the blocked credit provision.",
         "documents": "Invoices, ledger extracts, note on business use"},
        {"name": "ITC from cancelled or non-filing suppliers",
         "keywords": ["cancelled supplier", "registration cancelled", "non-filer", "has not paid the tax"], "also": [],
         "reason": "Credit is questioned because of the supplier's registration or payment default.",
         "plan": "Obtain supplier proof of filing and payment; keep proof of receipt of goods and payment.",
         "documents": "Tax invoices, e-way bills, transport proof, bank payment proof, supplier confirmation"},
        {"name": "Late reporting or time-barred ITC",
         "keywords": ["16(4)", "time limit for availing"], "also": [],
         "reason": "Credit appears to have been taken after the time limit.",
         "plan": "Check the invoice dates and date of availment against section 16(4) and 16(5).",
         "documents": "Invoices, GSTR-3B of the month of availment, purchase register"},
        {"name": "Turnover difference with books or income tax records",
         "keywords": ["gstr-9", "26as", "financial statements", "balance sheet"], "also": ["differen", "mismatch"],
         "reason": "Turnover in GST returns differs from the books or other records.",
         "plan": "Reconcile returns with the audited financial statements.",
         "documents": "Audited financials, GSTR-9/9C, turnover reconciliation"},
        {"name": "Interest or late fee",
         "keywords": ["interest under section 50", "late fee"], "also": ["delay"],
         "reason": "Interest or late fee for delayed filing or payment.",
         "plan": "Verify filing dates and cash paid; recompute interest on the net cash liability.",
         "documents": "Return filing acknowledgements, cash ledger"},
    ],
    # form: [meaning, reply form, kind]
    "forms": {
        "ASMT-10": ["Scrutiny of returns", "ASMT-11", "notice"],
        "DRC-01A": ["Intimation before show cause notice", "Part B of DRC-01A", "notice"],
        "DRC-01": ["Show cause notice (summary)", "DRC-06", "notice"],
        "DRC-07": ["Summary of demand order", "Appeal or rectification (CA to decide)", "order"],
        "REG-03": ["Registration clarification", "REG-04", "notice"],
        "REG-17": ["Show cause for cancellation of registration", "REG-18", "notice"],
        "REG-19": ["Order cancelling registration", "Revocation or appeal (CA to decide)", "order"],
        "REMINDER": ["Reminder", "-", "correspondence"],
        "HEARING": ["Personal hearing notice", "-", "correspondence"],
        "REPLY": ["Reply filed", "-", "reply"],
        "DRC-06": ["Reply to show cause notice", "-", "reply"],
        "ASMT-11": ["Reply to scrutiny notice", "-", "reply"],
        "ASMT-12": ["Order accepting reply", "-", "order"],
        "DRC-05": ["Intimation of conclusion of proceedings", "-", "correspondence"],
        "DRC-03": ["Voluntary payment", "-", "correspondence"],
        "APL-01": ["Appeal filed", "-", "reply"],
        "APL-02": ["Appeal acknowledgement", "-", "correspondence"],
    },
}


def load_rules(root):
    path = root / "rules.json"
    if not path.exists():
        path.write_text(json.dumps(DEFAULT_RULES, indent=2), encoding="utf-8")
    rules = json.loads(path.read_text(encoding="utf-8"))
    rules["forms"] = {**DEFAULT_RULES["forms"], **rules.get("forms", {})}
    known = {i["name"] for i in rules["issues"]}
    rules["issues"] += [i for i in DEFAULT_RULES["issues"] if i["name"] not in known]
    return rules


# ------------------------------------------------------------ storage
def open_db(root):
    db = sqlite3.connect(root / "register.db")
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS clients(gstin TEXT PRIMARY KEY, name TEXT, email TEXT, staff TEXT);
    CREATE TABLE IF NOT EXISTS docs(hash TEXT PRIMARY KEY, gstin TEXT, case_id TEXT, ref TEXT,
        form TEXT, issue_date TEXT, path TEXT, added TEXT, info TEXT);
    CREATE TABLE IF NOT EXISTS downloads(gstin TEXT, key TEXT, PRIMARY KEY(gstin, key));
    CREATE TABLE IF NOT EXISTS drafted(hash TEXT PRIMARY KEY, at TEXT);
    """)
    return db


def safe(text):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", str(text)).strip(" .-")[:60] or "Unknown"


def client_dir(root, gstin, name):
    return root / "Clients" / safe(f"{gstin}_{name}")


def _cipher(password, salt):
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=480000)
    return Fernet(base64.urlsafe_b64encode(kdf.derive(password.encode())))


def import_clients(root, xlsx, master_password):
    """Read client Excel. Usernames/passwords go only into the encrypted vault."""
    book = load_workbook(xlsx, read_only=True, data_only=True)
    rows = iter(list(book.active.iter_rows(values_only=True)))
    book.close()  # Windows cannot delete a file that is still open
    header = [str(h or "").strip().lower() for h in next(rows)]

    def col(row, *names):
        for n in names:
            if n in header and header.index(n) < len(row):
                return str(row[header.index(n)] or "").strip()
        return ""

    if "gstin" not in header or "client name" not in header:
        raise ValueError("Excel needs at least the columns 'Client Name' and 'GSTIN'.")
    db, secrets, count, bad = open_db(root), {}, 0, []
    for row in rows:
        gstin = col(row, "gstin").upper()
        if not gstin:
            continue
        if not re.fullmatch(r"\d{2}[A-Z0-9]{13}", gstin):
            bad.append(gstin)
            continue
        db.execute("INSERT OR REPLACE INTO clients VALUES(?,?,?,?)",
                   (gstin, col(row, "client name"), col(row, "client email"), col(row, "staff in charge")))
        if col(row, "password"):
            secrets[gstin] = [col(row, "username"), col(row, "password")]
        count += 1
    db.commit()
    db.close()
    if secrets:
        if not master_password:
            raise ValueError("Set a master password to protect the client passwords.")
        salt = os.urandom(16)
        token = _cipher(master_password, salt).encrypt(json.dumps(secrets).encode())
        (root / "vault.bin").write_bytes(salt + token)
    return count, bad


def open_vault(root, master_password):
    blob = (root / "vault.bin").read_bytes()
    try:
        return json.loads(_cipher(master_password, blob[:16]).decrypt(blob[16:]))
    except InvalidToken:
        raise ValueError("Wrong master password.")


def save_login(root, master_password, gstin, name, username, password, email=""):
    """Add or update one client login, keeping the others in the vault."""
    gstin = gstin.strip().upper()
    if not re.fullmatch(r"\d{2}[A-Z0-9]{13}", gstin):
        raise ValueError("Invalid GSTIN.")
    if not all((name.strip(), username.strip(), password, master_password)):
        raise ValueError("Name, username, password and master password are all needed.")
    vault = root / "vault.bin"
    secrets = open_vault(root, master_password) if vault.exists() else {}
    secrets[gstin] = [username.strip(), password]
    salt = os.urandom(16)
    vault.write_bytes(salt + _cipher(master_password, salt).encrypt(json.dumps(secrets).encode()))
    db = open_db(root)
    old = db.execute("SELECT * FROM clients WHERE gstin=?", (gstin,)).fetchone()
    db.execute("INSERT OR REPLACE INTO clients VALUES(?,?,?,?)",
               (gstin, name.strip(), email.strip() or (old["email"] if old else ""),
                old["staff"] if old else ""))
    db.commit()
    db.close()


# ------------------------------------------------------------ attended portal download
LOGIN_URL = "https://services.gst.gov.in/services/login"
NOTICE_MENUS = ("view additional notices/orders", "view notices and orders")
CASE_TABS = ("intimation", "notice", "replie", "reply", "order", "proceeding", "reference", "application",
             "appeal", "acknowledgement", "hearing", "submission", "rectification", "document", "attachment")
CLICK_MENU = """name => {
  const a = [...document.querySelectorAll('a')].find(e => e.textContent.replace(/\\s+/g, ' ').trim().toLowerCase() === name);
  if (a) a.click();
  return !!a;
}"""
CLICK_TAB = """name => {
  const want = new RegExp('^' + name + 's?\\\\s*(\\\\(\\\\d+\\\\)|\\\\d+)?$', 'i');
  const hits = [...document.querySelectorAll('a, button, li, div, span, p, h4, h5')].filter(e => e.offsetParent &&
    !e.closest('table, nav, header, .navbar') && want.test(e.innerText.replace(/\\s+/g, ' ').trim()));
  const t = hits[hits.length - 1];
  if (t) t.click();
  return !!t;
}"""
# every entry in the same side menu as a known tab, so appeal and other case types are covered
SIDE_TABS = """known => {
  const clean = e => e.innerText.replace(/\\s+/g, ' ').replace(/\\s*\\(?\\d+\\)?$/, '').trim().toLowerCase();
  const hit = [...document.querySelectorAll('a, button, li, div, span, p, h4, h5')].filter(e => e.offsetParent &&
    !e.closest('table, nav, header, .navbar') && known.some(k => clean(e) === k || clean(e) === k + 's')).pop();
  if (!hit) return [];
  let item = hit;
  while (item.parentElement && item.parentElement.children.length === 1) item = item.parentElement;
  return [...item.parentElement.children].filter(e => e.offsetParent && !e.matches('table') && !e.querySelector('table'))
    .map(clean).filter(t => t && t.length < 40 && !/reply to|file |submit|back|withdraw/.test(t));
}"""
LINKS = """i => {
  const els = [...document.querySelectorAll('a, button')].filter(e => e.offsetParent &&
    (/^\\s*download\\s*$/i.test(e.innerText) || /\\.(pdf|xlsx?|docx?|zip|jpe?g|png)\\s*$/i.test(e.innerText)));
  if (i !== null) { if (els[i]) els[i].click(); return null; }
  return els.map(e => e.innerText.trim() + ' | ' + (e.closest('tr') || e.parentElement).innerText.replace(/\\s+/g, ' ').trim());
}"""
# only controls labelled exactly "View" are opened; nothing is replied to or submitted
VIEWS = """i => {
  const v = [...document.querySelectorAll('a, button')].filter(e => e.offsetParent && /^\\s*view\\s*$/i.test(e.innerText));
  if (i !== null) { if (v[i]) v[i].click(); return null; }
  return v.map(e => (e.closest('tr') || e.parentElement).innerText.replace(/\\s+/g, ' ').trim());
}"""
NEXT_PAGE = """() => {
  const e = [...document.querySelectorAll('a, button')].find(e => e.offsetParent && !e.disabled && !e.closest('.disabled') &&
    (/^\\s*(next|\u00bb|\u203a|>)\\s*$/i.test(e.innerText) || /next/i.test(e.getAttribute('aria-label') || '')));
  if (e) e.click();
  return !!e;
}"""


def case_key(row_text):
    found = re.search(ID_PATTERN, row_text)
    return found.group(0) if found else "CASE-" + hashlib.sha1(row_text[:60].encode()).hexdigest()[:10]


class PortalSession(threading.Thread):
    """One client, one visible Chrome window. The login boxes are filled once;
    CAPTCHA, OTP and the Login button are left to the person. Downloads go to
    Inbox/<GSTIN>/case_<ID>/ and each file is fetched only once."""

    def __init__(self, root, gstin, username, password, url=LOGIN_URL, headless=False):
        super().__init__(daemon=True)
        self.root, self.gstin = Path(root), gstin
        self.folder = self.root / "Inbox" / gstin
        self.login = (username, password)
        self.url, self.headless = url, headless
        self.commands, self.messages = queue.Queue(), queue.Queue()
        self.case, self.tab, self.saved = "", "", 0
        self.complete, self.missed = False, 0

    def save(self, download):
        try:
            folder = self.folder / f"case_{safe(self.case)}" if self.case else self.folder
            folder.mkdir(parents=True, exist_ok=True)
            name = Path(download.suggested_filename)
            stem = (f"{self.tab}__" if self.tab else "") + safe(name.stem)
            target, n = folder / (stem + name.suffix.lower()), 1
            while target.exists():
                n += 1
                target = folder / f"{stem}_{n}{name.suffix.lower()}"
            download.save_as(target)
            digest = file_hash(target)
            if any(o != target and file_hash(o) == digest for o in folder.iterdir() if o.is_file()):
                target.unlink()
            else:
                self.messages.put(f"Downloaded {target.name}")
            self.saved += 1
        except Exception as exc:
            self.messages.put(f"DOWNLOAD FAILED: {exc}")

    def pause(self, page, seconds):
        page.wait_for_timeout(int(seconds * 1000))
        if "close" in list(self.commands.queue):
            raise InterruptedError

    def download_visible(self, page):
        """Click each file link not fetched on an earlier run."""
        links = page.evaluate(LINKS, None)
        seen = {}
        for i, label in enumerate(links):
            seen[label] = seen.get(label, 0) + 1
            key = hashlib.sha1(f"{self.case}|{self.tab}|{label}|{seen[label]}".encode()).hexdigest()
            db = open_db(self.root)
            done = db.execute("SELECT 1 FROM downloads WHERE gstin=? AND key=?", (self.gstin, key)).fetchone()
            db.close()
            if done:
                continue
            before = self.saved
            page.evaluate(LINKS, i)
            for _ in range(80):  # up to 20 seconds
                self.pause(page, 0.25)
                if self.saved > before:
                    break
            if self.saved > before:  # only a saved file is marked done
                db = open_db(self.root)
                db.execute("INSERT OR IGNORE INTO downloads VALUES(?,?)", (self.gstin, key))
                db.commit()
                db.close()
            else:
                self.missed += 1
                self.messages.put(f"Not downloaded, will retry next run: {label[:70]}")
        return len(links)

    def next_page(self, page):
        before = page.inner_text("body")
        if not page.evaluate(NEXT_PAGE):
            return False
        self.pause(page, 3)
        return page.inner_text("body") != before

    def all_pages(self, page):
        for _ in range(50):
            self.download_visible(page)
            if not self.next_page(page):
                break

    def read_case(self, page):
        seen = []
        names = list(dict.fromkeys(page.evaluate(SIDE_TABS, list(CASE_TABS)) + list(CASE_TABS)))
        for name in names:
            if any(name in (t, t + "s", t[:-1]) for t in seen):
                continue
            if page.evaluate(CLICK_TAB, re.escape(name)):
                self.tab = safe("replies" if name in ("replie", "reply") else name)
                seen.append(name)
                self.pause(page, 3)
                self.all_pages(page)
        self.tab = ""
        self.messages.put("  tabs opened: " + (", ".join(seen) or "NONE FOUND"))
        if not seen:
            self.all_pages(page)

    def covered(self, key, opened):
        """A list row whose document is already in a case folder needs no second
        visit, if that folder was read in this run or already holds the order."""
        if not self.folder.exists():
            return False
        for folder in self.folder.glob("case_*"):
            names = [f.name for f in folder.iterdir()]
            if folder.name[5:] != safe(key) and not any(key in re.findall(NAME_ID, n) for n in names):
                continue
            if folder.name[5:] in opened or any(name_details(n)[0] == "DRC-07" for n in names):
                return True
        return False

    def open_list(self, page, menu, number):
        if not page.evaluate(CLICK_MENU, menu):
            return False
        self.pause(page, 5)
        for _ in range(number - 1):
            self.next_page(page)
        return True

    def collect(self, page):
        complete, opened = True, set()
        for menu in NOTICE_MENUS:
            if not self.open_list(page, menu, 1):
                complete = False
                self.messages.put(f"Menu '{menu}' not found. Open it yourself and press Download this page.")
                continue
            for number in range(1, 51):
                self.case = ""
                self.download_visible(page)
                rows = page.evaluate(VIEWS, None)
                self.messages.put(f"{menu}, page {number}: {len(rows)} item(s) to open")
                listing = page.url
                for i, row in enumerate(rows):
                    before = list(page.context.pages)
                    self.case = case_key(row)
                    if self.covered(self.case, opened):
                        self.messages.put(f"  {self.case}: already downloaded, skipped")
                        continue
                    opened.add(safe(self.case))
                    page.evaluate(VIEWS, i)
                    self.pause(page, 4)
                    extra = [p for p in page.context.pages if p not in before]
                    for tab_page in extra:
                        self.all_pages(tab_page)
                        tab_page.close()
                    if not extra:
                        self.read_case(page)
                        if page.url != listing:
                            page.go_back()
                            self.pause(page, 4)
                        if page.evaluate(VIEWS, None) != rows:  # back at page 1 or elsewhere
                            self.case = ""
                            self.open_list(page, menu, number)
                            if page.evaluate(VIEWS, None) != rows:
                                complete = False
                                self.messages.put("The list did not come back as before. Check this list by hand.")
                                break
                self.case = ""
                if not self.next_page(page):
                    break
        self.complete = complete and not self.missed
        self.messages.put("Automatic pass finished." if self.complete else
                          "Finished with gaps. Check the portal, use Download this page, then Next client.")

    def run(self):
        collected = False
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as play:
                browser = play.chromium.launch(channel="chrome", headless=self.headless)
                context = browser.new_context(accept_downloads=True)
                context.on("page", lambda pg: pg.on("download", self.save))
                page = context.new_page()
                page.goto(self.url, timeout=60000)
                try:
                    page.locator("#username").click(timeout=20000)  # real keystrokes load the CAPTCHA
                    page.locator("#username").press_sequentially(self.login[0], delay=60)
                    page.locator("#user_pass").press_sequentially(self.login[1], delay=40)
                    page.click("#captcha", timeout=3000)
                except Exception:
                    self.messages.put("Could not fill the login boxes. Type them yourself in Chrome.")
                self.messages.put("In Chrome: type the CAPTCHA, press Login, enter OTP if asked.")
                while context.pages:
                    try:
                        command = self.commands.get_nowait()
                    except queue.Empty:
                        command = None
                    if command == "close":
                        break
                    if command == "all":
                        ids = set(re.findall(r"\bAD\d{10,}[A-Z0-9]*\b", context.pages[-1].inner_text("body")))
                        self.case = ids.pop() if len(ids) == 1 else ""
                        found = self.download_visible(context.pages[-1])
                        self.messages.put(f"{found} file link(s) checked on this page.")
                        self.case = ""
                    if not collected and not page.is_closed() and "/auth/" in page.url:
                        collected = True
                        self.messages.put("Logged in. Opening the notices pages. Please do not click in Chrome.")
                        try:
                            self.pause(page, 4)
                            self.collect(page)
                        except InterruptedError:
                            continue
                        except Exception as exc:
                            self.case = self.tab = ""
                            self.messages.put(f"Automatic navigation stopped: {str(exc).splitlines()[0]}")
                    if context.pages:
                        context.pages[0].wait_for_timeout(250)  # lets download events arrive
                browser.close()
        except Exception as exc:
            if "closed" not in str(exc).lower():
                self.messages.put(f"Browser problem: {str(exc).splitlines()[0]}")
        self.messages.put("Portal window closed.")


# ------------------------------------------------------------ reading PDFs
def read_pdf(path):
    pages = []
    with pymupdf.open(path) as pdf:
        for page in pdf:
            text = page.get_text("text", sort=True)
            if len(text.strip()) < 20:  # scanned page: offline OCR if installed
                try:
                    tp = page.get_textpage_ocr(dpi=200, full=True)
                    text = page.get_text("text", textpage=tp)
                except Exception:
                    text = ""
            pages.append(text)
    return pages


ID_PATTERN = r"\b[A-Z]{2}\d{10,}[A-Z0-9]*\b"  # ARN, case ID and reference numbers
DATE = r"(\d{1,2}[./-]\d{1,2}[./-]\d{4})"
AMOUNT = r"(?:Rs\.?|INR|\u20b9)?\s*([\d,]+(?:\.\d{1,2})?)"


def to_date(text):
    try:
        return datetime.strptime(re.sub(r"[./]", "-", text), "%d-%m-%Y").date().isoformat()
    except (ValueError, TypeError):
        return ""


def first(pattern, text):
    m = re.search(pattern, text, re.I)
    return m.group(1).strip() if m else ""


def money(label, text):
    value = first(rf"\b{label}\b\s*[:\-]\s*{AMOUNT}", text)
    return float(value.replace(",", "")) if re.search(r"\d", value) else None


def detect_form(text, rules):
    head = text[:600].upper()
    title = text.strip()[:150].upper()  # only the heading decides these
    for word, form in (("REMINDER", "REMINDER"), ("PERSONAL HEARING NOTICE", "HEARING"),
                       ("REPLY TO", "REPLY")):
        if title.startswith(word):
            return form
    found = []  # the form named first in the heading wins
    for form in rules["forms"]:
        if form in ("REMINDER", "HEARING", "REPLY"):  # heading only, checked above
            continue
        m = re.search(re.escape(form).replace(r"\-", r"[\s\-]?") + r"(?![0-9A-Z])", head)
        if m:
            found.append((m.start(), form))
    return min(found)[1] if found else ""


def find_issue(block, rules):
    low = block.lower()
    for issue in rules["issues"]:
        if any(k in low for k in issue["keywords"]) and \
                (not issue["also"] or any(k in low for k in issue["also"])):
            return issue
    return None


def analyse(pages, rules):
    text = "\n".join(pages)
    gstins = re.findall(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b", text)
    info = {
        "gstin": gstins[0] if gstins else "",
        "all_gstins": sorted(set(gstins)),
        "form": detect_form(text, rules),
        "case_id": first(r"Case\s*ID\s*[:\-]\s*([A-Z0-9/\-]+)", text),
        "ref": first(r"(?:Reference\s*(?:No\.?|Number)|\bARN)\s*[:\-]\s*([A-Z0-9/\-]+)", text),
        "section": first(r"(?:under\s+section|u/s\.?)\s*[:\-]?\s*(\d+[A-Z]?(?:\(\d+\))?)", text),
        "period": first(r"(?:Tax\s*Period|Financial\s*Year|F\.?Y\.?)\s*[:\-]\s*([^\n]+?)(?:\s{3,}|\n|$)", text),
        "issue_date": to_date(first(rf"(?:Date\s*of\s*Issue|Issue\s*Date|(?<!Due )Date)\s*[:\-]\s*{DATE}", text)),
        "due_date": to_date(first(
            rf"(?:Due\s*Date(?:\s*(?:of|for)\s*Reply)?|Reply\s*(?:by|due\s*on)|on\s*or\s*before)\s*[:\-]?\s*{DATE}", text)),
        "hearing_date": to_date(first(rf"(?:Date\s*of\s*(?:Personal\s*)?Hearing|Hearing\s*Date)\s*[:\-]\s*{DATE}", text)),
        "points": [], "issues": [], "flags": [],
        "mentions": sorted(set(re.findall(ID_PATTERN, text))),
    }
    # discrepancy points: a line starting "Point 1:" / "Issue 1:" up to the next one
    for page_no, page in enumerate(pages, 1):
        for block in re.split(r"(?im)^(?=\s*(?:Point|Issue|Discrepancy)\s*(?:No\.?\s*)?\d+\s*[:.\-])", page):
            if not re.match(r"(?i)\s*(Point|Issue|Discrepancy)\s*(No\.?\s*)?\d+", block):
                continue
            block = re.split(r"(?im)^\s*(?:Total|You are|Please)\b", block)[0]
            issue = find_issue(block, rules)
            title = " ".join(block.strip().split("\n")[0].split())
            info["points"].append({
                "title": re.sub(r"(?i)^(Point|Issue|Discrepancy)\s*(No\.?\s*)?\d+\s*[:.\-]\s*", "", title),
                "issue": issue["name"] if issue else "Manual review",
                "tax": money("Tax", block), "interest": money("Interest", block),
                "penalty": money("Penalty", block), "page": page_no})
            if issue:
                info["issues"].append(issue["name"])
    if not info["issues"]:
        issue = find_issue(text, rules)
        if issue and rules["forms"].get(info["form"], ["", "", ""])[2] in ("notice", "order"):
            info["issues"] = [issue["name"]]
    info["issues"] = list(dict.fromkeys(info["issues"]))
    for key, label in (("tax", r"Total\s*Tax"), ("interest", r"Total\s*Interest"),
                       ("penalty", r"Total\s*Penalty")):
        value = money(label, text)
        parts = [p[key] for p in info["points"]]
        if value is None and parts and all(v is not None for v in parts):
            value = sum(parts)
        elif value is not None and parts and all(v is not None for v in parts) \
                and abs(sum(parts) - value) > 1:
            info["flags"].append(f"Verify: {key} points do not add up to the stated total")
        info[key] = value
    if info["tax"] is None:
        demand = table_demand(text)
        if demand:
            info["tax"], info["interest"], info["penalty"] = demand
    info["v"] = 3
    info["summary"] = summarise(text)
    days = re.search(r"(?i)within\s+(\d{1,3})\s*(?:\([a-z ]+\)\s*)?days", text)
    info["reply_days"] = int(days.group(1)) if days else 0
    info["fraud"] = bool(re.search(r"(?i)\b(wil+ful|suppression of facts|fraudulent)", text))
    kind = rules["forms"].get(info["form"], ["", "", ""])[2]
    info["outcome"] = outcome_of(text, info["form"]) if kind == "order" else ""
    if kind == "notice" and not info["due_date"] and not info["reply_days"]:
        info["flags"].append("Verify: reply due date not found")
    if kind in ("notice", "order") and info["tax"] is None and not info["form"].startswith("REG"):
        info["flags"].append("Manual review: demand amount not found")
    return info


# ------------------------------------------------------------ reading a notice like a reviewer
NUMBER = r"(?<![\w/.\-])\d[\d,]*(?:\.\d+)?(?![\w/\-])"


def table_demand(text):
    """Demand from the DRC-01 / DRC-07 style table: tax, interest, penalty ... total."""
    rows, totals = [], []
    for line in text.splitlines():
        nums = [float(n.replace(",", "")) for n in re.findall(NUMBER, line) if n.strip(",")]
        found = None
        if len(nums) >= 6 and nums[-1] > 0 and abs(sum(nums[-6:-1]) - nums[-1]) <= 2:
            found = nums[-6:-3]
        elif len(nums) >= 4 and nums[-1] > 0 and re.search(r"(?i)total|[ICS]GST", line) \
                and abs(sum(nums[-4:-1]) - nums[-1]) <= 2:
            found = nums[-4:-1]
        if found:
            (totals if re.match(r"(?i)\s*(grand\s*)?total", line) else rows).append(found)
    if totals:
        return totals[-1]
    return [sum(c) for c in zip(*rows)] if rows else None


KEY_WORDS = r"(?i)differen|excess|short[\s-]?paid|not paid|ineligible|wrong|mismatch|reverse charge|input tax credit|\bITC\b|turnover|late fee|dropped|confirmed"


def summarise(text):
    """Up to three sentences of the document that say what the issue is."""
    header = r"(?i)^\s*(form\b|sample document|gstin|name\b|address|case\s*id|reference|arn\b|date\b|total\b|tax\s*:|point \d|financial year|tax period|reply due|due date)"
    flat = " ".join(line for line in text.splitlines() if not re.match(header, line))
    flat = re.sub(r"\s+", " ", flat).replace("Rs. ", "Rs ")
    picked = []
    subject = re.search(r"(?i)\b(?:subject|sub)\s*[:\-]\s*(.{15,200}?)(?=\s(?:ref|reference|sir|madam|dear)\b|\.\s|$)", flat)
    if subject:
        picked.append(subject.group(1).strip(" ."))
    for sentence in re.split(r"(?<=[.;])\s+(?=[A-Z0-9])", flat):
        if 40 <= len(sentence) <= 320 and re.search(KEY_WORDS, sentence) \
                and not any(sentence[:60] in p for p in picked):
            picked.append(sentence.strip())
        if len(picked) >= 3:
            break
    return " ".join(p.rstrip(".;") + "." for p in picked)


def outcome_of(text, form):
    flat = re.sub(r"\s+", " ", text.lower())
    if form == "ASMT-12":
        return "dropped"
    if re.search(r"not (be )?(dropped|accepted)", flat):
        return "confirmed"
    if re.search(r"(proceedings?|demand|notice)[^.]{0,80}\b(dropped|withdrawn|closed|set aside|nil)\b"
                 r"|reply[^.]{0,60}\b(accepted|found satisfactory)\b|no further action", flat):
        return "dropped"
    return ""


def read_info(path, rules):
    pages = read_pdf(path) if Path(path).suffix.lower() == ".pdf" else [""]
    info = analyse(pages, rules)
    text = "\n".join(pages)
    if Path(path).suffix.lower() == ".pdf" and len(text.strip()) < 40:
        info["flags"].append(f"Scanned copy not read ({Path(path).name[:40]}): install Tesseract or read it yourself")
    return info


def refresh_analysis(root, db, rules):
    """Read documents filed by an earlier version again."""
    for row in [dict(r) for r in db.execute("SELECT hash, gstin, path, issue_date, info FROM docs")]:
        if json.loads(row["info"]).get("v") == 3 or not (root / row["path"]).exists():
            continue
        try:
            info = read_info(root / row["path"], rules)
        except Exception:
            continue
        info["gstin"] = row["gstin"]
        db.execute("UPDATE docs SET info=?, issue_date=? WHERE hash=?",
                   (json.dumps(info), row["issue_date"] or info["issue_date"], row["hash"]))
    db.commit()


# ------------------------------------------------------------ position of a case and money at stake
CLOSED = ("Demand dropped", "Paid / concluded", "Order - demand raised")


def dmy(iso):
    return date.fromisoformat(iso).strftime("%d-%m-%Y") if iso else ""


def add_months(iso, months):
    d = date.fromisoformat(iso)
    y, m = divmod(d.month - 1 + months, 12)
    for day in (d.day, 30, 29, 28):
        try:
            return date(d.year + y, m + 1, day).isoformat()
        except ValueError:
            continue


def days_after(iso, days):
    return date.fromordinal(date.fromisoformat(iso).toordinal() + days).isoformat() if iso else ""


def assess(docs, rules):
    """docs are one case, oldest first. Returns where the matter stands."""
    kind = lambda d: rules["forms"].get(d["form"], ["", "", ""])[2]
    orders = [d for d in docs if kind(d) == "order"]
    notices = [d for d in docs if kind(d) == "notice"]
    replies = [d for d in docs if kind(d) == "reply"]
    last = lambda group, key: next((d["info"].get(key) for d in reversed(group) if d["info"].get(key)), "")
    out = {"notice_date": (notices[-1]["issue_date"] if notices else ""),
           "order_date": (orders[-1]["issue_date"] if orders else ""),
           "reply_date": (replies[-1]["issue_date"] if replies else ""),
           "due_date": last(notices, "due_date"), "due_computed": False,
           "stage": "", "outcome": "", "appeal_by": ""}
    if not out["due_date"] and notices and notices[-1]["info"].get("reply_days") and out["notice_date"]:
        out["due_date"] = days_after(out["notice_date"], notices[-1]["info"]["reply_days"])
        out["due_computed"] = True
    form = notices[-1]["form"] if notices else ""
    out["stage"] = "order" if orders else {"DRC-01": "scn", "DRC-01A": "intimation", "ASMT-10": "scrutiny"}.get(form, form)
    outcomes = [d["info"].get("outcome") for d in orders]
    paid = any(d["form"] in ("DRC-05", "DRC-03") for d in docs)
    if "dropped" in outcomes:
        pos, plan = "Demand dropped", "Keep the order on file. No action unless it was dropped only in part."
    elif paid:
        pos, plan = "Paid / concluded", "Match the DRC-03 payment with the demand and ledger, then close the file."
    elif orders:
        pos = "Order - demand raised"
        if out["order_date"]:
            out["appeal_by"] = add_months(out["order_date"], 3)
        plan = (f"Decide: appeal (with pre-deposit), rectification or payment. Appeal period ends about "
                f"{dmy(out['appeal_by']) or 'three months from service of the order'}.")
    elif any(d["form"].startswith("APL") for d in docs):
        pos, plan = "Appeal filed", "Track the appeal hearing and keep the pre-deposit proof."
    elif replies:
        pos, plan = "Reply filed - order awaited", "Attend any hearing, keep the acknowledgement and watch for the order."
    elif notices and out["due_date"] and out["due_date"] < date.today().isoformat():
        pos, plan = "Reply overdue", "Reply at once with an adjournment request, before an ex parte order is passed."
    elif notices:
        pos = "Intimation - reply pending" if out["stage"] == "intimation" else "Reply pending"
        plan = "Collect documents, reconcile, then reply or pay within the concession period."
    else:
        pos, plan = "To review", "Open the folder and read the documents; the type could not be identified."
    out["position"], out["plan_next"] = pos, plan
    return out


def penalty_position(case):
    """Statutory penalty concessions (CGST sections 73, 74 and 74A)."""
    section = (case["section"] or "").split("(")[0].upper()
    assumed = ""
    if section not in ("73", "74", "74A"):
        year = re.search(r"20\d\d", case["period"] or "")
        section = "74A" if year and int(year.group()) >= 2024 else "73"
        assumed = f"section {section} assumed from the tax period; to be confirmed"
    fraud = section == "74" or (section == "74A" and case.get("fraud"))
    window = 30 if section in ("73", "74") else 60
    return section, fraud, window, assumed


def amounts_for(case, tax, interest, penalty):
    """(early payment total, early penalty, early condition, full total, full penalty)"""
    section, fraud, window, _ = penalty_position(case)
    stage, interest = case["stage"], interest or 0
    statutory = tax if fraud else max(round(tax * 0.10), 10000)
    full_penalty = penalty if penalty else statutory
    if stage in ("scrutiny", "intimation"):
        early = round(tax * 0.15) if fraud else 0
        when = "before a show cause notice is issued"
    else:
        early = round(tax * 0.25) if fraud else 0
        base = case["notice_date"]
        when = f"within {window} days of the notice" + (f" (by {dmy(days_after(base, window))})" if base else "")
    return tax + interest + early, early, when, tax + interest + full_penalty, full_penalty


def compose_email(case, firm):
    """Client letter: what was received, what each document would save, what is payable."""
    pos = case["position"]
    due = dmy(case["due_date"]) + (" (computed from the reply period; please treat as tentative)" if case["due_computed"] else "")
    ref_line = [f"Document          : {case['meaning']} ({case['form']})", f"Case / Ref No.    : {case['ref'] or case['case_id']}",
                f"Section           : {case['section'] or 'to be confirmed'}", f"Tax period        : {case['period'] or 'to be confirmed'}"]
    if case["notice_date"]:
        ref_line.append(f"Date of notice    : {dmy(case['notice_date'])}")
    if case["order_date"]:
        ref_line.append(f"Date of order     : {dmy(case['order_date'])}")
    if case["reply_date"]:
        ref_line.append(f"Reply filed on    : {dmy(case['reply_date'])}")
    if not case["order_date"]:
        ref_line.append(f"Last date to reply: {due or 'to be confirmed'}")
    if case["hearing_date"]:
        ref_line.append(f"Personal hearing  : {dmy(case['hearing_date'])}")
    if case["appeal_by"]:
        ref_line.append(f"Appeal last date  : {dmy(case['appeal_by'])} (approximate, from the order date)")

    head = {"Demand dropped": "demand dropped", "Paid / concluded": "matter concluded",
            "Order - demand raised": "order passed, action required", "Reply filed - order awaited": "status update",
            "Appeal filed": "appeal status"}.get(pos, "documents required")
    last = case["appeal_by"] if pos == "Order - demand raised" else case["due_date"]
    subject = (f"GST {case['form']} | {case['client']} | {case['period'] or case['case_id']} | {head}"
               + (f" | by {dmy(last)}" if last and pos not in CLOSED[:2] else ""))
    out = [f"Dear Sir/Madam,", "", f"M/s {case['client']} (GSTIN {case['gstin']})", "",
           "We have reviewed the following on the GST portal:", "", *ref_line, ""]
    if case["summary_text"]:
        out += ["What the department says:", case["summary_text"], ""]

    if pos == "Demand dropped":
        out += ["The department has dropped the demand. No payment is called for on the basis of this order. "
                "Please keep the order on your records."]
    elif pos == "Paid / concluded":
        out += ["Our records show payment / conclusion of this matter. Please send us the DRC-03 challan and "
                "ledger entry if you have them, so that we can close the file."]
    else:
        points = [p for p in case["points"] if p.get("tax") is not None]
        if not points and case["tax"] is not None:
            points = [{"title": case["reason"] if case["reason"] != "Manual review" else "Demand as per the notice",
                       "issue": "", "tax": case["tax"], "interest": case["interest"], "penalty": case["penalty"]}]
        if pos == "Order - demand raised":
            out += ["An order raising the demand has been passed."]
            if case["total"] is not None:
                out += [f"Demand as per order: Tax {rupees(case['tax'])}, Interest {rupees(case['interest'])}, "
                        f"Penalty {rupees(case['penalty'])}, Total {rupees(case['total'])}."]
            section, fraud, window, _ = penalty_position(case)
            if fraud and case["tax"] is not None and case["order_date"]:
                cut = case["tax"] + (case["interest"] or 0) + round(case["tax"] * 0.5)
                out += [f"If paid by {dmy(days_after(case['order_date'], window))}, the penalty can be limited to 50% "
                        f"of tax, total about {rupees(cut)} plus further interest."]
            out += ["", "Options: (1) appeal with the statutory pre-deposit if the supporting documents below are "
                    "available, (2) rectification for any error apparent on record, or (3) payment.",
                    "", f"Documents required to judge the merits: {case['documents'] if case['documents'] != 'Manual review' else 'the records relating to this demand'}."]
        else:
            if not points:
                out += ["The amount involved is being verified and will be confirmed to you.",
                        "", f"Please send us: {case['documents'] if case['documents'] != 'Manual review' else 'the records relating to the matter above'}."]
            else:
                out += ["Your position on each point:"]
            rules_by_name = case["issue_docs"]
            total_early = total_full = 0
            early_when = ""
            for n, p in enumerate(points, 1):
                early, early_pen, early_when, full, full_pen = amounts_for(case, p["tax"], p["interest"], p["penalty"])
                total_early += early
                total_full += full
                need = rules_by_name.get(p.get("issue")) or (case["documents"] if case["documents"] != "Manual review"
                                                             else "records and reconciliation supporting your figures")
                out += ["", f"{n}. {p['title']}",
                        f"   Demand: Tax {rupees(p['tax'])} + Interest {rupees(p['interest'] or 0)} + Penalty {rupees(p['penalty'] or 0)}",
                        f"   Documents required: {need}",
                        "   - If these fully support your figures and the officer accepts them: no tax, interest or "
                        "penalty should be payable on this point.",
                        "   - If they support only part: the amount reduces to the unsupported part.",
                        f"   - If not supported but paid {early_when}: {rupees(early)}"
                        + (f" (penalty {rupees(early_pen)})." if early_pen else " (no penalty)."),
                        f"   - If not supported and not paid in that time, and the demand is confirmed: about "
                        f"{rupees(full)} (penalty {rupees(full_pen)})."]
            if len(points) > 1:
                out += ["", f"Total if nothing is supported: {rupees(total_early)} if paid {early_when}, "
                        f"otherwise {rupees(total_full)}."]
            if points:
                out += ["", "Interest continues to run until the date of payment, so the final figure may be higher."]
            if pos == "Reply filed - order awaited":
                out += ["", "Our records show a reply has been filed and the order is awaited. Please send any "
                        "further supporting document not yet given, so that it can be placed on record."]
            elif pos == "Reply overdue":
                out += ["", "IMPORTANT: the reply date has passed. Please send the documents immediately; without a "
                        "reply the demand may be confirmed."]
            else:
                ask = ""
                if case["due_date"]:
                    ask = max(date.today().isoformat(), days_after(case["due_date"], -5))
                    ask = f" by {dmy(min(ask, case['due_date']))}"
                out += ["", f"Kindly send the documents{ask}. If they are not received, we will have to proceed on the "
                        "basis that the amount is payable."]
    out += ["", "Regards,", firm]
    return case["email"], subject, "\n".join(out)


# ------------------------------------------------------------ import
def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def inbox_files(inbox, temp, failed):
    """Yield (file, GSTIN of the login used, portal case it was downloaded from)."""
    for path in sorted(inbox.rglob("*")):
        if not path.is_file():
            continue
        parts = path.relative_to(inbox).parts
        gstin = parts[0] if len(parts) > 1 and re.fullmatch(r"\d{2}[A-Z0-9]{13}", parts[0]) else ""
        case = parts[1][5:] if len(parts) > 2 and parts[1].startswith("case_") else ""
        if path.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(path) as zf:
                    for i, member in enumerate(zf.infolist()):
                        name = Path(member.filename.replace("\\", "/")).name
                        if member.is_dir() or member.file_size > 50_000_000 or \
                                not (case or name.lower().endswith(".pdf")):
                            continue
                        out = Path(temp) / f"{safe(path.stem)}_{i}_{safe(Path(name).stem)}{Path(name).suffix.lower()}"
                        out.write_bytes(zf.read(member))
                        yield out, gstin, case
            except (zipfile.BadZipFile, RuntimeError, OSError) as exc:
                failed.append(f"{path.name}: {exc}")
        elif path.suffix.lower() == ".pdf" or (case and not path.name.startswith(("~", "."))):
            yield path, gstin, case


def doc_key(gstin, case, digest):
    """The same file under another client or another case is still filed there."""
    return f"{gstin}:{case}:{digest}" if gstin else digest


def already_filed(db, gstin, case, digest):
    if case:
        sql, args = "SELECT 1 FROM docs WHERE hash=?", (doc_key(gstin, case, digest),)
    elif gstin:
        sql, args = "SELECT 1 FROM docs WHERE gstin=? AND hash LIKE ?", (gstin, "%" + digest)
    else:
        sql, args = "SELECT 1 FROM docs WHERE hash LIKE ?", ("%" + digest,)
    return db.execute(sql, args).fetchone() is not None


def linked_case(db, gstin, info):
    """A document that quotes, or is quoted by, another one belongs to the same case."""
    own = {info["case_id"], info["ref"]} - {""}
    for row in db.execute("SELECT case_id, ref, info FROM docs WHERE gstin=?", (gstin,)):
        other = json.loads(row["info"])
        theirs = {row["case_id"], row["ref"], other.get("case_id", "")} - {""}
        if info["case_id"] and info["case_id"] in theirs:
            return row["case_id"], False
        if theirs & set(info["mentions"]) or own & set(other.get("mentions", [])):
            return row["case_id"], True
    return "", False


NAME_ID = r"(?<![A-Z0-9])(?:ZD|AA|AD|ZA)\d{10,}[A-Z0-9]*"  # IDs inside portal file names
NAME_FORMS = (("^replies?__", "REPLY"), ("intimation", "DRC-01A"), (r"drc[-_ ]?06", "DRC-06"),
              (r"drc[-_ ]?07|order|_or\d{8}", "DRC-07"), (r"_scn\d|scn_|drc[-_ ]?01(?!a)", "DRC-01"),
              (r"asmt[-_ ]?10", "ASMT-10"), ("reply", "REPLY"))


def name_details(filename):
    """Form and issue date as far as the portal's file name shows them."""
    low = filename.lower()
    form = next((f for pattern, f in NAME_FORMS if re.search(pattern, low)), "")
    day = ""
    stamp = re.search(r"_(20\d{2})(\d{2})(\d{2})\d{6}(?!\d)", filename)
    short = re.search(r"(?:SCN|OR)(\d{2})(\d{2})(20\d{2})", filename)
    if stamp:
        day = to_date("-".join(reversed(stamp.groups())))
    elif short:
        day = to_date("-".join(short.groups()))
    return form, day


def regroup(root, db):
    """Join documents that share a case ID, a reference number (also inside file
    names) or an identical file, and keep each such proceeding in one folder."""
    warnings = []
    rows = [dict(r) for r in db.execute("SELECT * FROM docs")]
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for r in rows:
        name = Path(r["path"]).name
        form, day = name_details(name)
        if form and r["form"] in ("ATTACHMENT", "UNKNOWN"):
            r["form"] = form
        r["issue_date"] = r["issue_date"] or day
        keys = [r["case_id"], r["ref"], r["hash"].split(":")[-1], *re.findall(NAME_ID, name)]
        for key in filter(None, keys):
            parent[find((r["gstin"], key))] = find(("doc", r["hash"]))
    groups = {}
    for r in rows:
        groups.setdefault(find(("doc", r["hash"])), []).append(r)

    for docs in groups.values():
        docs.sort(key=lambda d: (d["issue_date"] or "9999", d["added"], d["path"]))
        first_doc = docs[0]
        folder = (root / first_doc["path"]).parent
        kept = {}
        for d in docs:
            source, digest = root / d["path"], d["hash"].split(":")[-1]
            try:
                if digest in kept:
                    if source != kept[digest] and source.exists():
                        source.unlink()  # identical copy; the download stays in Inbox
                    target = kept[digest]
                else:
                    target = source
                    if source.parent != folder:
                        target, n = folder / source.name, 1
                        while target.exists() and file_hash(target) != digest:
                            n += 1
                            target = folder / f"{source.stem}_v{n}{source.suffix}"
                        if target.exists():
                            source.unlink()
                        else:
                            shutil.move(source, target)
                    kept[digest] = target
                db.execute("UPDATE docs SET case_id=?, path=?, form=?, issue_date=? WHERE hash=?",
                           (first_doc["case_id"], str(target.relative_to(root)), d["form"],
                            d["issue_date"], d["hash"]))
                old = source.parent
                if old != folder and old.exists():
                    for extra in old.glob("DRAFT_reply_*"):
                        shutil.move(extra, folder / extra.name)
                    if not any(old.iterdir()):
                        old.rmdir()
            except OSError as exc:
                warnings.append(f"Could not move {source.name} (is it open?): {exc}")
        db.commit()
    return warnings


def process_inbox(root):
    """File new documents, one folder per case. Registered files are skipped."""
    root = Path(root)
    (root / "Inbox").mkdir(parents=True, exist_ok=True)
    rules, db = load_rules(root), open_db(root)
    new, skipped, failed, pending = [], [], [], []
    with tempfile.TemporaryDirectory() as temp:
        for path, hint, case_hint in inbox_files(root / "Inbox", temp, failed):
            try:
                digest = file_hash(path)
                if already_filed(db, hint, case_hint, digest):
                    skipped.append(path.name)
                    continue
                problem = ""
                try:
                    info = read_info(path, rules)
                except Exception as exc:
                    if not case_hint:
                        raise
                    info, problem = analyse([""], rules), f"Verify: could not read {path.name}"
                if problem:
                    info["flags"].append(problem)
                pending.append((path, digest, hint, case_hint, info))
            except Exception as exc:  # one bad file must not stop the run
                failed.append(f"{path.name}: {exc}")

        # portal case files first, then oldest first, so later documents can link to earlier ones
        pending.sort(key=lambda x: (not x[3], x[4]["issue_date"] or "9999", x[0].name))
        for path, digest, hint, case_hint, info in pending:
            try:
                if already_filed(db, hint, case_hint, digest):
                    skipped.append(path.name)
                    continue
                client = db.execute("SELECT * FROM clients WHERE gstin=?", (hint,)).fetchone()
                if not client:
                    marks = ",".join("?" * len(info["all_gstins"])) or "''"
                    matches = db.execute(f"SELECT * FROM clients WHERE gstin IN ({marks})",
                                         info["all_gstins"]).fetchall()
                    if len(matches) != 1:
                        failed.append(f"{path.name}: " + ("unreadable or GSTIN not in client list"
                                      if not matches else "more than one client GSTIN, file manually"))
                        continue
                    client = matches[0]
                info["gstin"] = client["gstin"]
                named_form, named_day = name_details(path.name)
                info["issue_date"] = info["issue_date"] or named_day
                form = info["form"] or named_form
                if not form:
                    if path.name.lower().startswith("replies__"):
                        form = "REPLY"
                    elif case_hint:
                        form = "ATTACHMENT"
                        info["flags"] = [f for f in info["flags"] if f.startswith(("Verify: could not", "Scanned"))]
                    else:
                        form = "UNKNOWN"
                        info["flags"].append("Manual review: form type not recognised")
                if case_hint:
                    case = case_hint
                else:
                    case, by_reference = linked_case(db, client["gstin"], info)
                    if by_reference:
                        info["flags"].append("Verify: linked to this case by reference number")
                    case = case or info["case_id"] or info["ref"] or "UNLINKED-" + digest[:8]
                if info["ref"] and form != "ATTACHMENT" and db.execute(
                        "SELECT 1 FROM docs WHERE gstin=? AND ref=? AND form=? AND issue_date=?",
                        (client["gstin"], info["ref"], form, info["issue_date"])).fetchone():
                    info["flags"].append("Changed version of an earlier document, check both")
                old = db.execute("SELECT path FROM docs WHERE gstin=? AND case_id=? LIMIT 1",
                                 (client["gstin"], case)).fetchone()
                if old:
                    folder = (root / old["path"]).parent
                else:
                    year = info["issue_date"][:4]
                    if year:
                        y = int(year) - (int(info["issue_date"][5:7]) < 4)
                        year = f"FY {y}-{str(y + 1)[2:]}"
                    folder = (client_dir(root, client["gstin"], client["name"]) / "Notices and Orders"
                              / (year or "Date to verify") / safe(case))
                folder.mkdir(parents=True, exist_ok=True)
                if case_hint or not info["form"] or form == "REPLY":  # portal names carry the IDs
                    stem = safe(path.stem)
                else:
                    stem = safe(f"{info['issue_date'] or 'undated'}_{form}_{info['ref'] or digest[:8]}")
                suffix = path.suffix.lower()
                target, n = folder / f"{stem}{suffix}", 1
                while target.exists() and file_hash(target) != digest:
                    n += 1
                    target = folder / f"{stem}_v{n}{suffix}"
                shutil.copy2(path, target)
                if file_hash(target) != digest:
                    raise OSError("copy incomplete")
                db.execute("INSERT INTO docs VALUES(?,?,?,?,?,?,?,?,?)",
                           (doc_key(hint, case_hint, digest), client["gstin"], case, info["ref"], form, info["issue_date"],
                            str(target.relative_to(root)), datetime.now().isoformat(timespec="seconds"),
                            json.dumps(info)))
                db.commit()
                new.append(f"{path.name} -> {client['name']} / {case} / {form}")
            except Exception as exc:
                failed.append(f"{path.name}: {exc}")
    refresh_analysis(root, db, rules)
    failed += regroup(root, db)
    db.close()
    warnings = build_reports(root)
    result = {"new": new, "skipped": skipped, "failed": failed + warnings}
    with open(root / "run_log.txt", "a", encoding="utf-8") as log:
        log.write(f"{datetime.now():%d-%m-%Y %H:%M} new={len(new)} skipped={len(skipped)} "
                  f"failed={len(result['failed'])}\n")
        log.writelines(f"  FAILED {line}\n" for line in result["failed"])
    return result


# ------------------------------------------------------------ cases
def cases(root, rules=None):
    rules = rules or load_rules(root)
    by_name = {i["name"]: i for i in rules["issues"]}
    db = open_db(root)
    clients = {c["gstin"]: dict(c) for c in db.execute("SELECT * FROM clients")}
    grouped = {}
    for d in db.execute("SELECT * FROM docs ORDER BY issue_date, added"):
        same = grouped.setdefault((d["gstin"], d["case_id"]), [])
        if all(x["path"] != d["path"] for x in same):
            same.append(dict(d, info=json.loads(d["info"])))
    db.close()
    out = []
    for (gstin, case_id), docs in grouped.items():
        kind = lambda d: rules["forms"].get(d["form"], ["", "", ""])[2]
        orders = [d for d in docs if kind(d) == "order"]
        notices = [d for d in docs if kind(d) == "notice"]
        main = (orders or notices or docs)[-1]
        info = main["info"]

        def latest(key):
            for d in [main] + docs[::-1]:
                if d["info"].get(key) not in ("", None, []):
                    return d["info"][key]
            return None if key in ("tax", "interest", "penalty") else ""

        status = "Order passed" if orders else \
            "Replied" if any(kind(d) == "reply" for d in docs) else "Open"
        where = assess(docs, rules)
        issues = latest("issues") or []
        points = latest("points") or []
        due = where["due_date"]
        amounts = [latest(k) for k in ("tax", "interest", "penalty")]
        form_row = rules["forms"].get(main["form"], ["Unrecognised", "CA to decide", ""])
        picked = [by_name[i] for i in issues if i in by_name]
        out.append({**where,
            "fraud": any(d["info"].get("fraud") for d in docs),
            "summary_text": next((d["info"]["summary"] for d in (notices[::-1] + orders[::-1] + docs[::-1])
                                  if d["info"].get("summary")), ""),
            "issue_docs": {i["name"]: i["documents"] for i in rules["issues"]},
            "gstin": gstin, "client": clients.get(gstin, {}).get("name", ""),
            "email": clients.get(gstin, {}).get("email", ""), "case_id": case_id,
            "ref": latest("ref"), "form": main["form"], "meaning": form_row[0], "reply_form": form_row[1],
            "section": latest("section"), "period": latest("period"), "issue_date": main["issue_date"],
            "due_date": due, "hearing_date": latest("hearing_date"),
            "days_left": (date.fromisoformat(due) - date.today()).days
            if due and status == "Open" else "",
            "tax": amounts[0], "interest": amounts[1], "penalty": amounts[2],
            "total": sum(a or 0 for a in amounts) if amounts[0] is not None else None,
            "status": status,
            "reason": " ".join(i["reason"] for i in picked) or "Manual review",
            "plan": " ".join(i["plan"] for i in picked) or "Manual review",
            "documents": "; ".join(i["documents"] for i in picked) or "Manual review",
            "flags": "; ".join(dict.fromkeys(f for d in docs for f in d["info"]["flags"])),
            "source": f"{Path(main['path']).name}" + (f", page {points[0]['page']}" if points else ""),
            "points": points, "docs": docs,
        })
    out.sort(key=lambda c: (c["position"] in CLOSED, c["due_date"] or "9999"))
    return out


# ------------------------------------------------------------ Excel
COLUMNS = [("Case ID", "case_id"), ("Reference No", "ref"), ("Form", "form"), ("Type", "meaning"),
           ("Section", "section"), ("Tax period", "period"), ("Issue date", "issue_date"),
           ("Reply due", "due_date"), ("Hearing", "hearing_date"), ("Days left", "days_left"),
           ("Tax", "tax"), ("Interest", "interest"), ("Penalty", "penalty"), ("Total", "total"),
           ("Order date", "order_date"), ("Reply filed", "reply_date"), ("Position", "position"),
           ("Next step", "plan_next"), ("Summary", "summary_text"), ("Why raised", "reason"), ("Plan of action", "plan"),
           ("Documents required", "documents"), ("Reply form", "reply_form"), ("Check", "flags"),
           ("Source", "source"), ("My remarks", "remarks")]


def old_remarks(path):
    if not path.exists():
        return {}
    ws = load_workbook(path).worksheets[0]
    head = [c.value for c in ws[1]]
    if "My remarks" not in head or "Case ID" not in head:
        return {}
    keys = [head.index(k) for k in ("GSTIN", "Case ID") if k in head]
    return {tuple(row[i] for i in keys): row[head.index("My remarks")]
            for row in ws.iter_rows(min_row=2, values_only=True)}


def put(ws, row):
    ws.append(row)
    for cell in ws[ws.max_row]:
        if isinstance(cell.value, str):
            cell.data_type = "s"  # text from a PDF is never treated as a formula
        cell.alignment = Alignment(wrap_text=True, vertical="top")


def style(ws, widths):
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3864")
    for i, width in enumerate(widths):
        ws.column_dimensions[ws.cell(1, i + 1).column_letter].width = width
    ws.freeze_panes = "B2"


def write_book(path, items, extra, trail):
    remarks = old_remarks(path)
    wb = Workbook()
    ws = wb.active
    ws.title = "Case summary"
    cols = extra + COLUMNS
    put(ws, [c[0] for c in cols])
    for item in items:
        key = tuple(item[k] for k in ("gstin", "case_id") if k == "case_id" or extra)
        row = dict(item, remarks=remarks.get(key, ""))
        for k in ("issue_date", "due_date", "hearing_date", "order_date", "reply_date"):
            row[k] = date.fromisoformat(row[k]).strftime("%d-%m-%Y") if row[k] else ""
        put(ws, [row.get(c[1]) for c in cols])
        for i, (_, k) in enumerate(cols, 1):
            if k in ("tax", "interest", "penalty", "total"):
                ws.cell(ws.max_row, i).number_format = "#,##,##0.00"
    style(ws, [44 if c[1] in ("reason", "plan", "documents", "flags") else 17 for c in cols])
    if trail:
        t = wb.create_sheet("Trail")
        put(t, ["Case ID", "Date", "Document", "Open file"])
        for item in items:
            for d in item["docs"]:
                put(t, [item["case_id"], d["issue_date"], d["form"], Path(d["path"]).name])
                link = Path(os.path.relpath(path.parent / d["rel"], path.parent)).as_posix()
                t.cell(t.max_row, 4).hyperlink = link.replace(" ", "%20")
        style(t, [24, 14, 16, 60])
    wb.save(path)


def build_reports(root):
    all_cases, warnings = cases(root), []
    by_client = {}
    for c in all_cases:
        by_client.setdefault((c["gstin"], c["client"]), []).append(c)
    jobs = []
    for (gstin, name), items in by_client.items():
        folder = client_dir(root, gstin, name)
        for item in items:
            for d in item["docs"]:
                d["rel"] = os.path.relpath(root / d["path"], folder)
        jobs.append((folder / f"{safe(gstin + '_' + name)}.xlsx", items, [], True))
    jobs.append((root / "Firm_Dashboard.xlsx", all_cases, [("Client", "client"), ("GSTIN", "gstin")], False))
    for path, items, extra, trail in jobs:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            write_book(path, items, extra, trail)
        except PermissionError:
            warnings.append(f"{path.name} is open in Excel. Close it and run again.")
    return warnings


# ------------------------------------------------------------ draft reply
def rupees(value):
    if value is None:
        return "[amount to verify]"
    whole, dec = f"{value:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
        whole = f"{head},{tail}"
    return f"Rs. {whole}.{dec}"


def next_free(folder, stem):
    path, n = folder / f"{stem}.docx", 1
    while path.exists():
        n += 1
        path = folder / f"{stem}_v{n}.docx"
    return path


def case_queries(root, case, rules=None):
    """The points raised in the notice documents of this case."""
    import replies
    rules = rules or load_rules(root)
    notices = [d for d in case["docs"] if rules["forms"].get(d["form"], ["", "", ""])[2] == "notice"]
    found = []
    for d in notices or case["docs"][:1]:
        path = root / d["path"]
        if path.suffix.lower() == ".pdf" and path.exists():
            found += replies.read_queries("\n".join(read_pdf(path)))
    return list(dict.fromkeys(found))


def draft_reply(root, case):
    """Word draft from the reply library (replies.py), grounds chosen from the notice itself."""
    import replies
    section = penalty_position(case)[0]
    doc = replies.build_gst(case, replies.auto_gst(case, case_queries(root, case)), section, rupees, dmy)
    import closure
    closure.mark_awaited(root, f"GST|{case['gstin']}|{case['case_id']}", doc)
    path = next_free((root / case["docs"][0]["path"]).parent, f"DRAFT_reply_{safe(case['case_id'])}")
    doc.save(path)
    return path


# ------------------------------------------------------------ email drafts
def drafted_hashes(root):
    db = open_db(root)
    done = {r["hash"] for r in db.execute("SELECT hash FROM drafted")}
    db.close()
    return done


def pending_emails(root):
    done = drafted_hashes(root)
    return [c for c in cases(root) if c["position"] not in CLOSED
            and any(d["hash"] not in done for d in c["docs"])]


def build_email(root, case, written=None):
    to, subject, body = written or compose_email(case, load_rules(root).get("signature", FIRM))
    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    total = 0
    for d in case["docs"]:  # the department's documents only; internal reply drafts are not sent
        file = root / d["path"]
        data = file.read_bytes()
        if total + len(data) > 18_000_000:
            continue
        total += len(data)
        msg.add_attachment(data, maintype="application", subtype="octet-stream", filename=file.name)
    return msg


def mark_drafted(root, case):
    db = open_db(root)
    db.executemany("INSERT OR IGNORE INTO drafted VALUES(?,?)",
                   [(d["hash"], datetime.now().isoformat()) for d in case["docs"]])
    db.commit()
    db.close()


def gmail_service(root):
    ensure(GMAIL_LIBS)
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    scopes = ["https://www.googleapis.com/auth/gmail.compose"]
    token, secret = root / "gmail_token.json", root / "credentials.json"
    creds = Credentials.from_authorized_user_file(str(token), scopes) if token.exists() else None
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception:
            creds = None
    if not creds or not creds.valid:
        creds = InstalledAppFlow.from_client_secrets_file(str(secret), scopes).run_local_server(port=0)
    token.write_text(creds.to_json())
    return build("gmail", "v1", credentials=creds)


def create_drafts(root, selected, written=None):
    """Gmail drafts if credentials.json is present, else .eml files. Never sends."""
    use_gmail = (root / "credentials.json").exists()
    service = gmail_service(root) if use_gmail and selected else None
    made, problems = [], []
    for case in selected:
        text = (written or {}).get((case["gstin"], case["case_id"]))
        if not (text[0] if text else case["email"]):
            problems.append(f"{case['client']}: no email address")
            continue
        try:
            msg = build_email(root, case, text)
            if service:
                raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
                service.users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
            else:
                out = root / "Email Drafts"
                out.mkdir(exist_ok=True)
                msg["X-Unsent"] = "1"
                stamp = f"{datetime.now():%Y%m%d_%H%M%S}"
                (out / f"{safe(case['gstin'] + '_' + case['case_id'])}_{stamp}.eml").write_bytes(msg.as_bytes())
            mark_drafted(root, case)
            made.append(f"{case['client']} - {case['case_id']}")
        except Exception as exc:
            problems.append(f"{case['client']}: {exc}")
    return made, problems, "Gmail drafts" if use_gmail else "offline .eml files"


# ------------------------------------------------------------ GSTIN verification
GST_BASE = "https://services.gst.gov.in/services"
RESULT_FIELDS = ["gstin", "business_name", "legal_name", "status", "registration_date", "address", "error"]


SEARCH_URL = GST_BASE + "/searchtp"


def parse_taxpayer(gstin, reply):
    error = reply.get("error") or {}
    code = reply.get("errorCode") or error.get("errorCode")
    if code or not reply.get("lgnm"):
        raise ValueError(reply.get("message") or error.get("message") or code or "No details returned")
    return {"gstin": gstin, "business_name": reply.get("tradeNam", ""), "legal_name": reply["lgnm"],
            "status": reply.get("sts", ""), "registration_date": reply.get("rgdt", ""),
            "address": (reply.get("pradr") or {}).get("adr", ""), "error": ""}


GSTIN_BOX = "#for_gstin"
CAPTCHA_IMAGE = "#imgCaptcha, img[src*='captcha']"
CAPTCHA_BOX = "#fo-captcha, input[name='cap'], input[id*='captcha' i]"
SEARCH_BUTTON = "#lotsearch, button[type='submit']"


class VerifySession(threading.Thread):
    """Public taxpayer search. Chrome runs off screen; its CAPTCHA picture is shown
    in the app, the person types it there, and the portal's reply is read back."""

    def __init__(self, gstins, out, url=SEARCH_URL, headless=False):
        super().__init__(daemon=True)
        self.gstins, self.out, self.url, self.headless = gstins, out, url, headless
        self.commands, self.messages, self.rows = queue.Queue(), queue.Queue(), []
        self.pictures = queue.Queue()  # CAPTCHA images for the window

    def record(self, row):
        self.rows.append(row)
        try:
            save_results(self.out, self.rows)  # saved after every GSTIN
        except OSError as exc:
            self.messages.put(f"Could not save ({exc}). Close the CSV if it is open.")

    def show_captcha(self, page, gstin):
        """Load the search page, type the GSTIN key by key and pick up the CAPTCHA."""
        page.goto(self.url, timeout=60000)
        box = page.locator(GSTIN_BOX)
        box.click(timeout=20000)
        box.press_sequentially(gstin, delay=60)  # the portal reacts to real keystrokes only
        image = page.locator(CAPTCHA_IMAGE).first
        try:
            image.wait_for(state="visible", timeout=8000)
        except Exception:  # same as retyping the last character by hand
            box.press("End")
            box.press("Backspace")
            box.press_sequentially(gstin[-1], delay=100)
            image.wait_for(state="visible", timeout=15000)
        handle = image.element_handle()
        page.wait_for_function("e => e.complete && e.naturalWidth > 0", arg=handle, timeout=15000)
        self.pictures.put(image.screenshot())
        self.messages.put("Type the CAPTCHA here and press Submit.")

    def bring_back(self, page):
        session = page.context.new_cdp_session(page)
        window = session.send("Browser.getWindowForTarget")["windowId"]
        session.send("Browser.setWindowBounds",
                     {"windowId": window, "bounds": {"left": 60, "top": 60, "width": 1100, "height": 800}})

    def run(self):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as play:
                browser = play.chromium.launch(channel="chrome", headless=self.headless,
                                               args=["--window-position=-32000,-32000"])
                page = browser.new_context().new_page()
                replies = []
                page.on("response", lambda r: replies.append(r) if "taxpayerDetails" in r.url else None)
                command = ""
                for number, gstin in enumerate(self.gstins, 1):
                    self.messages.put(f"Processing {number} of {len(self.gstins)}: {gstin}")
                    if not re.fullmatch(r"\d{2}[A-Z0-9]{13}", gstin):
                        self.record({"gstin": gstin, "error": "Invalid GSTIN format"})
                        continue
                    reload = True
                    while not page.is_closed():
                        if reload:
                            reload = False
                            replies.clear()
                            self.messages.put("Fetching CAPTCHA...")
                            try:
                                self.show_captcha(page, gstin)
                            except Exception as exc:
                                self.messages.put(f"CAPTCHA not loaded: {str(exc).splitlines()[0]}. "
                                                  "Press New CAPTCHA, Show Chrome or Skip.")
                        try:
                            command = self.commands.get_nowait()
                        except queue.Empty:
                            command = ""
                        if command in ("skip", "close"):
                            self.record({"gstin": gstin, "error": "Skipped"})
                            break
                        if command == "refresh":
                            reload = True
                        elif command == "show":
                            self.bring_back(page)
                        elif command.startswith("typed:"):
                            try:
                                self.messages.put("Fetching data...")
                                page.locator(CAPTCHA_BOX).first.press_sequentially(command[6:], delay=40)
                                page.locator(SEARCH_BUTTON).first.click(timeout=10000)
                            except Exception as exc:
                                self.messages.put(f"Could not submit: {str(exc).splitlines()[0]}. "
                                                  "Press Show Chrome and search there.")
                        if replies:
                            response = replies.pop(0)
                            try:
                                sent = (response.request.post_data_json or {}).get("gstin", gstin)
                                if sent.upper() != gstin:
                                    raise ValueError(f"a different GSTIN was searched ({sent})")
                                self.record(parse_taxpayer(gstin, response.json()))
                                self.messages.put(f"Saved details for {gstin}")
                                break
                            except Exception as exc:
                                self.messages.put(f"Failed: {exc}. Try the new CAPTCHA.")
                                reload = True
                        page.wait_for_timeout(200)
                    if command == "close" or page.is_closed():
                        break
                browser.close()
        except Exception as exc:
            if "closed" not in str(exc).lower():
                self.messages.put(f"Browser problem: {str(exc).splitlines()[0]}")
        self.messages.put(f"Verification ended. {len(self.rows)} row(s) in {self.out}")


def read_gstins(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        column = next((c for c in reader.fieldnames or [] if c.strip().lower() == "gstin"), None)
        if not column:
            raise ValueError("The CSV needs a column called gstin.")
        return list(dict.fromkeys(row[column].strip().upper() for row in reader if (row[column] or "").strip()))


def downloads_file():
    folder = Path.home() / "Downloads"
    folder.mkdir(exist_ok=True)
    return folder / "gst_extractedresults.csv"


def save_results(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        for row in rows:  # stop Excel reading portal text as a formula
            writer.writerow({k: ("'" + v if str(v).startswith(("=", "+", "-", "@")) else v)
                             for k, v in row.items()})


def new_results_path(path):
    """Never overwrite an earlier result file."""
    if not path.exists():
        return path
    return path.with_name(f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}{path.suffix}")


def verify_window(win, gstins, session=None):
    import tkinter as tk
    from tkinter import ttk

    ensure({"playwright": "playwright>=1.45,<2"})
    box = tk.Toplevel(win)
    box.title("Verify GSTIN")
    box.geometry("620x430")
    session = session or VerifySession(gstins, new_results_path(downloads_file()))
    picture = ttk.Label(box)
    picture.pack(pady=8)
    entry = ttk.Entry(box, width=20, font=("", 14))
    entry.pack()
    buttons = ttk.Frame(box)
    buttons.pack(pady=6)
    text = tk.Text(box, height=10, wrap="word")
    text.pack(fill="both", expand=True, padx=8, pady=6)
    state = {"ready": False, "image": None}

    def clear():
        state["ready"] = False
        picture.config(image="")
        entry.delete(0, "end")

    def submit(event=None):
        typed = entry.get().strip()
        if state["ready"] and typed:
            clear()
            session.commands.put("typed:" + typed)

    def send(command):
        if command != "show":
            clear()
        session.commands.put(command)

    ttk.Button(buttons, text="Submit", command=submit).pack(side="left", padx=4)
    for label, command in (("New CAPTCHA", "refresh"), ("Skip", "skip"), ("Show Chrome", "show"), ("Stop", "close")):
        ttk.Button(buttons, text=label, command=lambda c=command: send(c)).pack(side="left", padx=4)
    entry.bind("<Return>", submit)

    def watch():
        while not session.messages.empty():
            text.insert("end", session.messages.get() + "\n")
            text.see("end")
        while not session.pictures.empty():
            state["image"] = tk.PhotoImage(data=base64.b64encode(session.pictures.get()).decode())
            picture.config(image=state["image"])
            state["ready"] = True
            entry.delete(0, "end")
            entry.focus_set()
        if box.winfo_exists():
            box.after(200, watch)

    box.bind("<Destroy>", lambda e: session.commands.put("close") if e.widget is box else None)
    session.start()
    watch()
    return box


def portal_window(win, root, secrets, names, say, done, make_session=PortalSession):
    import tkinter as tk
    from tkinter import messagebox, ttk

    box = tk.Toplevel(win)
    box.title("Portal download")
    gstins = sorted(secrets, key=lambda g: names.get(g, g))
    ttk.Label(box, text="Select clients (Ctrl or Shift for several)", padding=6).pack()
    clients = tk.Listbox(box, selectmode="extended", width=60, height=12, exportselection=False)
    for g in gstins:
        clients.insert("end", f"{names.get(g, '')}  |  {g}")
    clients.pack(padx=10)
    run = {"session": None, "waiting": [], "total": 0, "auto": False}
    status = ttk.Label(box, padding=6, wraplength=420)

    def alive():
        return run["session"] is not None and run["session"].is_alive()

    def send(command):
        if alive():
            run["session"].commands.put(command)

    def start():
        chosen = [gstins[i] for i in clients.curselection()]
        if alive() or run["waiting"]:
            messagebox.showinfo("Portal download", "A download is already running.", parent=box)
        elif not chosen:
            messagebox.showinfo("Portal download", "Select at least one client.", parent=box)
        else:
            run.update(waiting=chosen, total=len(chosen), session=None)

    def stop():
        run["waiting"] = []
        send("close")

    top = ttk.Frame(box)
    top.pack(pady=4)
    for text, action in (("Select all", lambda: clients.selection_set(0, "end")),
                         ("Clear", lambda: clients.selection_clear(0, "end")),
                         ("Start download", start)):
        ttk.Button(top, text=text, command=action).pack(side="left", padx=4)
    low = ttk.Frame(box)
    low.pack(pady=4)
    for text, action in (("Download this page", lambda: send("all")), ("Next client", lambda: send("close")),
                         ("Stop", stop)):
        ttk.Button(low, text=text, command=action).pack(side="left", padx=4)
    status.pack()

    def watch():
        session = run["session"]
        while session and not session.messages.empty():
            say(session.messages.get())
        if session and session.is_alive() and session.complete and not run["auto"]:
            run["auto"] = True
            session.commands.put("close")  # finished cleanly: move on by itself
        if not alive() and (run["waiting"] or session):
            while session and not session.messages.empty():
                say(session.messages.get())
            if run["waiting"]:
                gstin = run["waiting"].pop(0)
                number = run["total"] - len(run["waiting"])
                status.config(text=f"Client {number} of {run['total']}: {names.get(gstin, gstin)}. "
                                   "Type the CAPTCHA in Chrome.")
                say(f"--- {names.get(gstin, gstin)} ({number} of {run['total']}) ---")
                run.update(session=make_session(root, gstin, *secrets[gstin]), auto=False)
                run["session"].start()
            else:
                run["session"] = None
                status.config(text="All selected clients done.")
                done()
        if box.winfo_exists():
            box.after(300, watch)

    box.bind("<Destroy>", lambda e: stop() if e.widget is box else None)
    watch()
    return box


# ------------------------------------------------------------ demo data
DEMO_CLIENTS = [("Demo Traders (Fictitious)", "33AAAPD1111A1Z1", "demo.traders@example.com"),
                ("Sample Industries (Fictitious)", "33BBBPS2222B1Z2", "sample.ind@example.com"),
                ("Test Enterprises (Fictitious)", "33CCCPT3333C1Z3", "test.ent@example.com")]


def make_pdf(path, lines):
    if path.exists():  # keep demo files identical, so they are not seen as new
        return
    pdf = pymupdf.open()
    page = pdf.new_page()
    for i, line in enumerate(lines):
        page.insert_text((45, 60 + i * 18), line, fontsize=10)
    pdf.save(path)
    pdf.close()


def make_demo(root):
    root = Path(root)
    inbox = root / "Inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    wb.active.append(["Client Name", "GSTIN", "Username", "Password", "Client Email", "Staff in charge"])
    for name, gstin, email in DEMO_CLIENTS:
        wb.active.append([name, gstin, "demo_user", "Dummy@123", email, "Staff A"])
    wb.save(root / "demo_clients.xlsx")
    head = lambda title, i, case, ref, day: [
        title, "SAMPLE DOCUMENT - FICTITIOUS DATA", f"GSTIN: {DEMO_CLIENTS[i][1]}",
        f"Name: {DEMO_CLIENTS[i][0]}", f"Case ID: {case}", f"Reference No: {ref}", f"Date of Issue: {day}"]
    make_pdf(inbox / "demo1_asmt10.pdf", head("FORM GST ASMT-10", 0, "AD330126000001", "ZD330126000011", "05-12-2026") + [
        "Financial Year: 2025-26", "Notice under section 61", "Reply Due Date: 04-01-2027", "",
        "Scrutiny shows a difference in outward tax and excess input tax credit.", "",
        "Point 1: Difference between GSTR-1 and GSTR-3B liability",
        "Tax: Rs. 1,25,000   Interest: Rs. 11,250   Penalty: Rs. 0", "",
        "Point 2: Excess ITC in GSTR-3B compared with GSTR-2B",
        "Tax: Rs. 80,000   Interest: Rs. 7,200   Penalty: Rs. 0", "",
        "Total Tax: Rs. 2,05,000", "Total Interest: Rs. 18,450", "Total Penalty: Rs. 0"])
    make_pdf(inbox / "demo2_drc01.pdf", head("FORM GST DRC-01", 1, "AD330126000002", "ZD330126000022", "10-12-2026") + [
        "Financial Year: 2024-25", "Show cause notice under section 74A", "Reply Due Date: 09-01-2027",
        "Date of Personal Hearing: 12-01-2027", "",
        "Point 1: Tax not paid under reverse charge on freight",
        "Tax: Rs. 46,800   Interest: Rs. 6,318   Penalty: Rs. 10,000"])
    make_pdf(inbox / "demo3_drc07.pdf", head("FORM GST DRC-07", 2, "AD330126000003", "ZD330126000033", "15-12-2026") + [
        "Financial Year: 2022-23", "Order under section 73", "",
        "Point 1: E-way bill turnover higher than turnover in returns",
        "Tax: Rs. 3,10,500   Interest: Rs. 83,835   Penalty: Rs. 31,050"])
    return root / "demo_clients.xlsx"


# ------------------------------------------------------------ self test
def selftest():
    results = []

    def check(name, ok):
        results.append(bool(ok))
        print("PASS" if ok else "FAIL", "-", name)

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        count, bad = import_clients(root, make_demo(root), "master-test")
        check("3 clients imported", count == 3 and not bad)
        check("passwords encrypted", b"Dummy@123" not in (root / "vault.bin").read_bytes()
              and open_vault(root, "master-test")[DEMO_CLIENTS[0][1]][1] == "Dummy@123")
        (root / "Inbox" / "broken.pdf").write_bytes(b"not a pdf")
        run1 = process_inbox(root)
        check("first run files 3 documents, reports the broken one",
              len(run1["new"]) == 3 and len(run1["failed"]) == 1)
        run2 = process_inbox(root)
        check("second run downloads nothing again", not run2["new"] and len(run2["skipped"]) == 3)
        found = {c["case_id"][-1]: c for c in cases(root)}
        a, b, c = found["1"], found["2"], found["3"]
        check("form types recognised", (a["form"], b["form"], c["form"]) == ("ASMT-10", "DRC-01", "DRC-07"))
        check("amounts read correctly", a["tax"] == 205000 and a["total"] == 223450
              and b["total"] == 63118 and c["total"] == 425385)
        check("dates, section and status", a["due_date"] == "2027-01-04" and b["section"] == "74A"
              and b["hearing_date"] == "2027-01-12" and c["status"] == "Order passed")
        check("issues recognised", len(a["points"]) == 2 and "GSTR-2B" in a["documents"]
              and "RCM" in b["documents"])
        xlsx = client_dir(root, a["gstin"], a["client"]) / f"{safe(a['gstin'] + '_' + a['client'])}.xlsx"
        check("client Excel and dashboard created", xlsx.exists() and (root / "Firm_Dashboard.xlsx").exists())
        wb = load_workbook(xlsx)
        wb.worksheets[0].cell(2, len(COLUMNS)).value = "called client"
        wb.save(xlsx)
        build_reports(root)
        check("manual remarks kept", load_workbook(xlsx).worksheets[0].cell(2, len(COLUMNS)).value == "called client")
        reply = draft_reply(root, a)
        check("draft reply created", "DRC-06" not in reply.name and reply.exists())
        _, subject, body = compose_email(a, FIRM)
        check("client mail works out both outcomes, no A/B/C options", "no tax, interest or penalty" in body
              and "Rs. 1,36,250.00 (no penalty)" in body and "Rs. 1,48,750.00 (penalty Rs. 12,500.00)" in body
              and "05-12-2026" in body and "04-01-2027" in body and "Option" not in body)
        check("positions assessed", a["position"] == "Reply pending"
              and c["position"] == "Order - demand raised" and c["appeal_by"] == "2027-03-15")
        made, problems, _ = create_drafts(root, pending_emails(root))
        check("drafts only where no order, none sent", len(made) == 2 and not problems
              and len(list((root / "Email Drafts").glob("*.eml"))) == 2)
        check("no repeat drafts", not pending_emails(root))
        make_pdf(root / "Inbox" / "reminder.pdf", [
            "REMINDER", f"GSTIN: {a['gstin']}", "Case ID: AD330126000001",
            "Reference No: ZD330126000044", "Date of Issue: 20-12-2026"])
        run3 = process_inbox(root)
        a2 = [x for x in cases(root) if x["case_id"] == a["case_id"]][0]
        check("reminder joins the same case folder", len(run3["new"]) == 1 and len(a2["docs"]) == 2
              and len({Path(d["path"]).parent for d in a2["docs"]}) == 1 and a2["total"] == 223450)
    with tempfile.TemporaryDirectory() as temp:
        src = Path(temp) / "in.csv"
        src.write_text("GSTIN\n33aaapd1111a1z1\n33AAAPD1111A1Z1\n\n", encoding="utf-8")
        check("GSTIN CSV read, duplicates removed", read_gstins(src) == ["33AAAPD1111A1Z1"])
        out = Path(temp) / "out.csv"
        save_results(out, [{"gstin": "X", "legal_name": "=1+1"}])
        check("results CSV written safely", "'=1+1" in out.read_text(encoding="utf-8-sig"))
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        save_login(root, "m", "33AAAPD1111A1Z1", "A", "u1", "p1")
        save_login(root, "m", "33BBBPS2222B1Z2", "B", "u2", "p2")
        check("logins saved one by one, encrypted", len(open_vault(root, "m")) == 2
              and b"p1" not in (root / "vault.bin").read_bytes()[16:])
        folder = root / "Inbox" / "33AAAPD1111A1Z1"
        folder.mkdir(parents=True)
        make_pdf(folder / "n.pdf", ["FORM GST ASMT-10", "Date of Issue: 05-12-2026", "Case ID: X1"])
        check("PDF without GSTIN filed under the login used", len(process_inbox(root)["new"]) == 1)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        save_login(root, "m", "33AAAPD1111A1Z1", "A", "u1", "p1")
        folder = root / "Inbox" / "33AAAPD1111A1Z1"
        folder.mkdir(parents=True)
        base = ["Date of Issue: {}", "Reference No: {}"]
        for name, title, day, ref, extra in (
                ("a.pdf", "FORM GST DRC-01A", "01-10-2026", "ZD330000000001", ""),
                ("b.pdf", "FORM GST DRC-01", "01-11-2026", "ZD330000000002", "See ZD330000000001"),
                ("c.pdf", "FORM GST DRC-06", "20-11-2026", "ZD330000000003", "Reply to ZD330000000002"),
                ("d.pdf", "FORM GST DRC-07", "10-12-2026", "ZD330000000004", "SCN ZD330000000002")):
            make_pdf(folder / name, [title, base[0].format(day), base[1].format(ref), extra])
        process_inbox(root)
        chain = cases(root)
        check("intimation, notice, reply and order share one folder", len(chain) == 1
              and len({Path(d["path"]).parent for d in chain[0]["docs"]}) == 1
              and chain[0]["status"] == "Order passed")
        case = folder / "case_AD330000000009"
        case.mkdir()
        make_pdf(case / "proceedings__p.pdf", ["Record of proceedings"])
        (case / "orders__working.xlsx").write_bytes(b"sheet")
        process_inbox(root)
        portal = [c for c in cases(root) if c["case_id"] == "AD330000000009"]
        check("portal case files and attachments stay together", portal and len(portal[0]["docs"]) == 2)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        save_login(root, "m", "33AAAPD1111A1Z1", "A", "u1", "p1")
        order = "DRC07_ORDER_ZD3312221000890_20221226012130.pdf"
        for folder, files in (("ZD330226054425M", [(order, "o"), ("Order 18-19.pdf", "a")]),
                              ("ZD3311220117028", [("document.pdf", "scn")]),
                              ("ZD3312221000890", [("document.pdf", "scn")]),
                              ("ZD330526226401S", [("DOT_INTIMATION_ZD330226118658C_20260213061058.pdf", "i")])):
            target = root / "Inbox" / "33AAAPD1111A1Z1" / f"case_{folder}"
            target.mkdir(parents=True)
            for name, text in files:
                make_pdf(target / name, [text])
            if folder == "ZD3312221000890":  # identical file under a second row
                shutil.copy(root / "Inbox" / "33AAAPD1111A1Z1" / "case_ZD3311220117028" / "document.pdf",
                            target / "document.pdf")
        process_inbox(root)
        again = process_inbox(root)
        found = cases(root)
        folders = {Path(d["path"]).parent for c in found for d in c["docs"]}
        check("rows of one proceeding merge into one folder", len(found) == 2 and len(folders) == 2
              and not again["new"])
        check("mail only for the case without an order",
              [c["status"] for c in pending_emails(root)] == ["Open"])
    real = "Sr Tax Rate Act Tax Interest Penalty Fee Others Total\n1 18 CGST 50,000 9,000 5,000 0 0 64,000\n2 18 SGST 50,000 9,000 5,000 0 0 64,000\nTotal 1,00,000 18,000 10,000 0 0 1,28,000"
    check("demand table of DRC-01 / DRC-07 read", table_demand(real) == [100000, 18000, 10000])
    check("dropped demand recognised", outcome_of("The proceedings initiated are hereby dropped.", "DRC-07") == "dropped"
          and outcome_of("The demand cannot be dropped.", "DRC-07") == "confirmed")
    print(f"{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


# ------------------------------------------------------------ window
NAVY, GOLD, BG = "#1B1F4B", "#3C83F6", "#F8FAFD"
ROW_COLOURS = {"Reply overdue": "#DC2626", "Reply pending": "#2B303B", "Intimation - reply pending": "#2B303B",
               "Order - demand raised": "#2B303B", "Reply filed - order awaited": "#2B303B",  # text colours
               "Demand dropped": "#6B7280", "Paid / concluded": "#6B7280", "Appeal filed": "#2B303B"}


def details_text(case):
    lines = [f"{case['client']}  |  {case['case_id']}  |  {case['position']}", "",
             f"Notice date: {dmy(case['notice_date']) or '-'}    Reply by: {dmy(case['due_date']) or '-'}"
             + (" (computed)" if case["due_computed"] else "")
             + f"    Reply filed: {dmy(case['reply_date']) or '-'}    Order date: {dmy(case['order_date']) or '-'}",
             f"Section: {case['section'] or '-'}    Period: {case['period'] or '-'}    Demand: "
             + (rupees(case["total"]) if case["total"] is not None else "not read"), "",
             "Issue: " + (case["reason"] if case["reason"] != "Manual review" else "not identified"),
             "Summary: " + (case["summary_text"] or "no descriptive sentences found; open the documents"),
             "Plan of action: " + case["plan_next"], "", "Documents on file:"]
    for d in case["docs"]:
        lines.append(f"  {dmy(d['issue_date']) or 'undated':12} {d['form']:10} {Path(d['path']).name}")
    if case["flags"]:
        lines += ["", "Check: " + case["flags"]]
    return "\n".join(lines)


def button(parent, text, command, colour=None):
    import ui
    return ui.button(parent, text, command, colour or "primary")


def email_window(win, root, all_cases, say, only=None):
    import tkinter as tk
    from tkinter import messagebox, ttk

    box = tk.Toplevel(win)
    box.title("Email drafts - review before creating (nothing is sent)")
    box.geometry("1180x640")
    box.configure(bg=BG)
    left, right = tk.Frame(box, bg=BG), tk.Frame(box, bg=BG)
    left.pack(side="left", fill="y", padx=8, pady=8)
    right.pack(side="left", fill="both", expand=True, padx=8, pady=8)
    tk.Label(left, text="Select the cases to mail", bg=BG, font=("Segoe UI", 10, "bold")).pack(anchor="w")
    tree = ttk.Treeview(left, columns=("client", "pos", "by"), show="headings", selectmode="extended", height=18)
    for col, text, width in (("client", "Client", 170), ("pos", "Position", 170), ("by", "Reply by", 85)):
        tree.heading(col, text=text)
        tree.column(col, width=width)
    create_bar = tk.Frame(left, bg=BG)
    create_bar.pack(side="bottom", fill="x", pady=8)
    tree.pack(fill="y", expand=True)
    for colour_name, colour in ROW_COLOURS.items():
        tree.tag_configure(colour_name, foreground=colour)
    firm, done, edits, lookup = load_rules(root).get("signature", FIRM), drafted_hashes(root), {}, {}
    for c in all_cases:
        iid = tree.insert("", "end", values=(c["client"], c["position"], dmy(c["due_date"])), tags=(c["position"],))
        lookup[iid] = c
        wanted = c is only if only else c["position"] not in CLOSED and any(d["hash"] not in done for d in c["docs"])
        if wanted:
            tree.selection_add(iid)
    tk.Label(right, text="To", bg=BG).grid(row=0, column=0, sticky="w")
    to, subject = ttk.Entry(right), ttk.Entry(right)
    to.grid(row=0, column=1, sticky="ew", pady=2)
    tk.Label(right, text="Subject", bg=BG).grid(row=1, column=0, sticky="w")
    subject.grid(row=1, column=1, sticky="ew", pady=2)
    body = tk.Text(right, wrap="word", font=("Consolas", 10), undo=True)
    body.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=6)
    right.columnconfigure(1, weight=1)
    right.rowconfigure(2, weight=1)
    shown = {"iid": None}

    def keep():
        if shown["iid"]:
            edits[shown["iid"]] = (to.get().strip(), subject.get().strip(), body.get("1.0", "end-1c"))

    def show(event=None):
        iid = tree.focus() or (tree.selection() or [None])[0]
        if not iid or iid == shown["iid"]:
            return
        keep()
        shown["iid"] = iid
        values = edits.get(iid) or compose_email(lookup[iid], firm)
        for widget, value in ((to, values[0]), (subject, values[1])):
            widget.delete(0, "end")
            widget.insert(0, value)
        body.delete("1.0", "end")
        body.insert("1.0", values[2])

    def create():
        keep()
        chosen = tree.selection()
        if not chosen or not messagebox.askyesno("Create drafts", f"Create {len(chosen)} draft(s)? Nothing will be sent.", parent=box):
            return
        written = {(lookup[i]["gstin"], lookup[i]["case_id"]): edits.get(i) or compose_email(lookup[i], firm) for i in chosen}
        try:
            made, problems, mode = create_drafts(root, [lookup[i] for i in chosen], written)
        except Exception as exc:
            messagebox.showerror("Email drafts", str(exc), parent=box)
            return
        say(f"{len(made)} draft(s) created as {mode}. " + "; ".join(problems))
        messagebox.showinfo("Email drafts", f"{len(made)} draft(s) created as {mode}.\n" + "\n".join(problems), parent=box)

    button(create_bar, "Create drafts for selected", create).pack(fill="x")
    tree.bind("<<TreeviewSelect>>", show)
    if tree.get_children():
        for iid in tree.selection():
            tree.see(iid)
        first = (tree.selection() or tree.get_children())[0]
        tree.focus(first)
        show()
    return box


def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk
    import customtkinter as ctk
    import ui
    sys.modules.setdefault("gst_notice_desk", sys.modules[__name__])  # one copy of this module

    home = Path.home()  # outside OneDrive: no sync locks, shorter paths, client data stays local
    state = {"root": home / "GSTNoticeDesk", "cases": {}, "all": [], "filter": "All cases",
             "section": "GST", "tax": None, "tax_root": None}
    state["root"].mkdir(exist_ok=True)

    ctk.set_appearance_mode("light")
    win = ctk.CTk()
    win.title("Notice Desk")
    ui.apply(win)
    win.geometry("1280x760")
    scale = max(1.0, win.winfo_fpixels("1i") / 96)  # for the plain Tk pop-ups
    px = lambda n: int(n * scale)
    font = lambda size=10, weight="normal": (ui.family(), size, weight)
    win.minsize(1080, 660)
    win.configure(fg_color=ui.BG)
    if os.name == "nt":
        win.after(50, lambda: win.state("zoomed"))

    # ---------------- top bar, as on the website
    nav_bar = ctk.CTkFrame(win, fg_color=ui.CARD, corner_radius=0, height=76)
    nav_bar.pack(side="top", fill="x")
    nav_bar.pack_propagate(False)
    ctk.CTkFrame(win, fg_color=ui.LINE, corner_radius=0, height=1).pack(side="top", fill="x")
    brand = ctk.CTkFrame(nav_bar, fg_color="transparent")
    brand.pack(side="left", padx=(32, 36))
    ctk.CTkLabel(brand, text="Sharma A K & Associates", font=ui.head(16), text_color=ui.TEXT, height=22).pack(anchor="w")
    ctk.CTkLabel(brand, text="Chartered Accountants", font=ui.font(11), text_color=ui.MUTED, height=16).pack(anchor="w")
    tabs = {}
    for name in ("GST", "Income tax"):
        tabs[name] = ui.button(nav_bar, name, None, "link", width=96, corner_radius=20)
        tabs[name].pack(side="left", padx=3)
    actions_bar = ctk.CTkFrame(nav_bar, fg_color="transparent")
    actions_bar.pack(side="right", padx=(0, 32))

    main = ctk.CTkFrame(win, fg_color=ui.BG, corner_radius=0)
    main.pack(side="top", fill="both", expand=True)

    # ---------------- page title with search and filter
    head = ctk.CTkFrame(main, fg_color="transparent")
    head.pack(fill="x", padx=32, pady=(24, 0))
    title_block, note = ui.heading(head, "GST", "Notices")
    title_block.pack(side="left")
    set_subtitle = lambda text: note.configure(text=text)
    chosen_filter = tk.StringVar(master=win, value="All cases")
    position = ctk.CTkOptionMenu(head, variable=chosen_filter, width=190, height=40, corner_radius=10,
                                 fg_color=ui.CARD, button_color=ui.CARD, button_hover_color=ui.SOFT,
                                 text_color=ui.TEXT, font=ui.font(13), command=lambda v: set_filter(v))
    position.pack(side="right", padx=(12, 0))
    search = ctk.CTkEntry(head, width=280, height=40, corner_radius=10, border_width=1, border_color=ui.LINE,
                          fg_color=ui.CARD, placeholder_text="Search client or case", font=ui.font(13))
    search.pack(side="right")

    # ---------------- status bar (packed early so it is never squeezed out)
    status = ctk.CTkLabel(main, text="", anchor="w", font=ui.font(11), text_color=ui.MUTED, height=20)
    status.pack(side="bottom", fill="x", padx=34, pady=(0, 6))

    def say(text):
        status.configure(text=text)
        with open(state["root"] / "activity_log.txt", "a", encoding="utf-8") as log:
            log.write(f"{datetime.now():%d-%m-%Y %H:%M}  {text}\n")
        win.update_idletasks()

    cards = ctk.CTkFrame(main, fg_color="transparent")
    cards.pack(fill="x", padx=32, pady=(20, 16))

    # ---------------- details of the selected case
    panel = ui.card(main)
    panel.pack(side="bottom", fill="x", padx=32, pady=(16, 8))
    panel_head = ctk.CTkFrame(panel, fg_color="transparent")
    panel_head.pack(fill="x", padx=20, pady=(14, 2))
    ctk.CTkLabel(panel_head, text="Case details", font=ui.head(15), text_color=ui.TEXT).pack(side="left")
    detail = ctk.CTkTextbox(panel, height=132, wrap="word", font=ui.font(13), fg_color=ui.CARD, text_color=ui.TEXT)
    detail.pack(fill="x", padx=14, pady=(0, 12))

    def show_detail(text):
        detail.configure(state="normal")
        detail.delete("1.0", "end")
        detail.insert("1.0", text)
        detail.configure(state="disabled")

    # ---------------- register
    holder, tree = ui.table(main, (("client", "CLIENT", 200, "w"), ("case", "CASE ID", 170, "w"),
                                   ("notice", "NOTICE DATE", 95, "w"), ("by", "REPLY BY", 90, "w"),
                                   ("order", "ORDER DATE", 95, "w"), ("total", "DEMAND (Rs.)", 105, "e"),
                                   ("position", "POSITION", 185, "w")))
    holder.pack(fill="both", expand=True, padx=32)
    for name, colour in ROW_COLOURS.items():
        tree.tag_configure(name, foreground=colour)

    welcome = ("Getting started\n\n1.  Click Add client (top right), or More > Import client Excel.\n"
               "2.  Download notices: select clients and type each CAPTCHA.\n"
               "3.  Click a case, then Manage case: documents, reply, hearings, order and appeal.\n"
               "4.  Draft client emails, review them and create the drafts. Nothing is sent.")

    # ---------------- filling the screen
    week_end = lambda: days_after(date.today().isoformat(), 7)
    tests = {
        "All cases": lambda c: True,
        "Reply overdue": lambda c: c["position"] == "Reply overdue",
        "Due in 7 days": lambda c: "pending" in c["position"] and bool(c["due_date"]) and c["due_date"] <= week_end(),
        "Reply pending": lambda c: "pending" in c["position"],
        "Order with demand": lambda c: c["position"] == "Order - demand raised",
        "Reply filed": lambda c: c["position"] == "Reply filed - order awaited",
        "Dropped / paid": lambda c: c["position"] in CLOSED[:2],
    }
    position.configure(values=list(tests))

    def fill(*_):
        tree.delete(*tree.get_children())
        state["cases"] = {}
        words = search.get().strip().lower()
        for c in state["all"]:
            if not tests[state["filter"]](c) or words not in f"{c['client']} {c['gstin']} {c['case_id']} {c['ref']}".lower():
                continue
            iid = tree.insert("", "end", tags=(c["position"],), values=(
                c["client"], c["case_id"], dmy(c["notice_date"]), dmy(c["due_date"]), dmy(c["order_date"]),
                "" if c["total"] is None else f"{c['total']:,.2f}", c["position"]))
            state["cases"][iid] = c
        chosen_filter.set(state["filter"])
        show_detail(welcome if not state["all"] else "Click a case above to see its summary, plan of action and documents."
                    if state["cases"] else "No case matches this search or filter.")

    def set_filter(name):
        state["filter"] = name
        draw_cards()
        fill()

    def draw_cards():
        shades = (("All cases", ui.TEXT), ("Reply overdue", ui.RED), ("Due in 7 days", ui.TEXT),
                  ("Reply pending", ui.TEXT), ("Order with demand", ui.TEXT), ("Dropped / paid", ui.TEXT))
        ui.stats(cards, [(n, sum(tests[n](c) for c in state["all"]), colour) for n, colour in shades],
                 state["filter"], set_filter)

    def refresh():
        state["all"] = cases(state["root"])
        state["filter"] = "All cases"
        demo_note = "   |   DEMO DATA (fictitious)" if "Demo" in state["root"].name else ""
        set_subtitle(f"{date.today():%d %B %Y}   |   {len(state['all'])} case(s){demo_note}")
        draw_cards()
        fill()

    def pick(event=None):
        if tree.selection():
            show_detail(details_text(state["cases"][tree.selection()[0]]))

    tree.bind("<<TreeviewSelect>>", pick)
    search.bind("<KeyRelease>", fill)

    # ---------------- actions
    def guard(action):
        def run(*_):
            try:
                win.configure(cursor="watch")
                win.update()
                action()
            except Exception as exc:
                messagebox.showerror("GST Notice Desk", str(exc))
            finally:
                win.configure(cursor="")
        return run

    def open_path(path):
        if os.name == "nt":
            os.startfile(path)
        else:
            say(str(path))

    def load(path, password):
        count, bad = import_clients(state["root"], path, password)
        say(f"{count} clients imported." + (f" Invalid GSTIN skipped: {', '.join(bad)}" if bad else ""))

    def clients():
        path = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        password = simpledialog.askstring("Vault", "Master password to encrypt client logins:", show="*")
        load(path, password)
        messagebox.showinfo("Security", "Now delete the plain client Excel. Passwords are in the encrypted vault.")
        refresh()

    def template():
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="client_list.xlsx",
                                            filetypes=[("Excel", "*.xlsx")])
        if path:
            book = Workbook()
            book.active.append(["Client Name", "GSTIN", "Username", "Password", "Client Email", "Staff in charge"])
            for letter in "ABCDEF":
                book.active.column_dimensions[letter].width = 24
            book.save(path)
            open_path(path)

    def demo():
        state["root"] = home / "GSTNoticeDesk Demo 2"
        state["root"].mkdir(exist_ok=True)
        load(make_demo(state["root"]), "demo")
        process()
        show_section(state["section"])

    def my_data():
        state["root"] = home / "GSTNoticeDesk"
        process()
        show_section(state["section"])

    def process():
        result = process_inbox(state["root"])
        say(f"Ready. New documents: {len(result['new'])}. Already on file: {len(result['skipped'])}."
            + (f" Failed: {'; '.join(result['failed'])}" if result["failed"] else ""))
        refresh()

    def add_documents():
        paths = filedialog.askopenfilenames(title="Notices / orders to add", filetypes=[("PDF", "*.pdf")])
        if not paths:
            return
        inbox = state["root"] / "Inbox"
        inbox.mkdir(exist_ok=True)
        for path in map(Path, paths):
            target, n = inbox / path.name, 1
            while target.exists() and target.read_bytes() != path.read_bytes():
                n += 1
                target = inbox / f"{path.stem}_{n}{path.suffix}"
            shutil.copy2(path, target)
        process()

    def selected():
        if not tree.selection():
            raise ValueError("Click a case in the list first.")
        return state["cases"][tree.selection()[0]]

    def case_folder():
        open_path((state["root"] / selected()["docs"][0]["path"]).parent)

    def reply(case=None):
        import replies
        case, root = case or selected(), state["root"]
        queries = case_queries(root, case)
        path = draft_reply(root, case)
        names = ", ".join(replies.GST[key][0] for key in replies.auto_gst(case, queries))
        say(f"Read {len(queries)} point(s) in the notice. Replied on: {names}. Saved: {path.name}")
        open_path(path)

    def adjourn(case=None):
        import replies
        case, root = case or selected(), state["root"]
        path = next_free((root / case["docs"][0]["path"]).parent, f"DRAFT_adjournment_{safe(case['case_id'])}")
        replies.adjournment(case["client"], f"GSTIN: {case['gstin']}", f"Case ID {case['case_id']}",
                            dmy(case["due_date"])).save(path)
        say(f"Adjournment letter saved: {path.name}")
        open_path(path)

    def manage():
        import closure
        case, root = selected(), state["root"]
        closure.case_window(win, root, closure.from_gst(root, case),
                            {"reply": lambda: reply(case), "adjourn": lambda: adjourn(case)}, say)

    def diary():
        import closure
        closure.diary_window(win, state["root"])

    def emails(only=None):
        if not state["all"]:
            raise ValueError("No cases yet. Download notices or add documents first.")
        email_window(win, state["root"], state["all"], say, only)

    def email_one():
        emails(selected())

    def add_login():
        box = tk.Toplevel(win)
        box.title("Add client login")
        box.configure(bg="white", padx=px(14), pady=px(10))
        box.transient(win)
        entries = []
        for i, label in enumerate(("Client name", "GSTIN", "GST username", "GST password",
                                   "Client email", "Master password (protects all logins)")):
            tk.Label(box, text=label, bg="white", fg="#475467", font=font(9)).grid(row=i, column=0, sticky="w", pady=px(3))
            entry = ttk.Entry(box, width=34, font=font(), show="*" if "assword" in label else "")
            entry.grid(row=i, column=1, padx=px(10), pady=px(3))
            entries.append(entry)

        def save():
            name, gstin, user, password, email, master = [e.get() for e in entries]
            save_login(state["root"], master, gstin, name, user, password, email)
            say(f"Login saved (encrypted) for {name}.")
            box.destroy()

        button(box, "Save login", guard(save)).grid(row=6, column=1, sticky="e", padx=px(10), pady=px(10))
        entries[0].focus_set()

    def portal():
        if not (state["root"] / "vault.bin").exists():
            raise ValueError("First use 'Add client login' or 'Import client Excel' (under More).")
        master = simpledialog.askstring("Vault", "Master password:", show="*")
        if not master:
            return
        secrets = open_vault(state["root"], master)
        db = open_db(state["root"])
        names = {r["gstin"]: r["name"] for r in db.execute("SELECT * FROM clients")}
        db.close()
        ensure({"playwright": "playwright>=1.45,<2"})
        portal_window(win, state["root"], secrets, names, say, process)

    def verify():
        path = filedialog.askopenfilename(title="CSV with a gstin column", filetypes=[("CSV", "*.csv")])
        if path:
            gstins = read_gstins(path)
            if not gstins:
                raise ValueError("No GSTINs found in the file.")
            verify_window(win, gstins)

    # ---------------- sidebar menu
    # ---------------- top bar actions and the two sections
    def income_tax_view():
        """Build once per data folder; switching tabs only hides it, so a download keeps running."""
        sys.modules.setdefault("gst_notice_desk", sys.modules[__name__])  # one copy of this module
        import income_tax
        if state["tax_root"] != state["root"]:
            if state["tax"]:
                state["tax"].destroy()
            state["tax"] = income_tax.window(win, state["root"], say_tax, parent=win)
            state["tax_root"] = state["root"]
        else:
            state["tax"].reload()
        return state["tax"]

    def say_tax(text):
        with open(state["root"] / "activity_log.txt", "a", encoding="utf-8") as log:
            log.write(f"{datetime.now():%d-%m-%Y %H:%M}  {text}\n")

    def show_section(name):
        view = income_tax_view() if name == "Income tax" else None
        state["section"] = name
        for key, tab in tabs.items():
            chosen = key == name
            tab.configure(fg_color=ui.SOFT if chosen else ui.CARD, border_color=ui.SOFT if chosen else ui.CARD,
                          text_color=ui.BLUE if chosen else ui.TEXT)
        main.pack_forget()
        if state["tax"]:
            state["tax"].pack_forget()
        (view or main).pack(side="top", fill="both", expand=True)
        if view:
            download, add, excel, blank, pdfs = (action for _, action in view.actions)
            more = [("Add PDF notices", pdfs), ("Import client Excel", excel), ("Blank client Excel", blank)]
        else:
            download, add = guard(portal), guard(add_login)
            more = [("Draft client emails", guard(emails)), ("Add PDF documents", guard(add_documents)),
                    ("Import client Excel", guard(clients)), ("Blank client Excel", guard(template)),
                    ("Verify GSTIN", guard(verify))]
        more += [None, ("Open data folder", guard(lambda: open_path(state["root"]))),
                 ("Show demo (fictitious)", guard(demo)), ("Back to my data", guard(my_data))]
        for child in actions_bar.winfo_children():
            child.destroy()
        win.more = ui.menu(win, more)
        more_button = ui.button(actions_bar, "More  \u25be", None, "link")
        more_button.configure(command=lambda: win.more.tk_popup(
            more_button.winfo_rootx(), more_button.winfo_rooty() + more_button.winfo_height() + 4))
        more_button.pack(side="left", padx=(0, 10))
        ui.button(actions_bar, "Download notices", download, "success", width=170).pack(side="left", padx=(0, 10))
        ui.button(actions_bar, "Add client", add, "navy", width=120).pack(side="left")
        ui.button(actions_bar, "Diary", guard(diary), "soft", width=80).pack(side="left", padx=(10, 0))

    for key, tab in tabs.items():
        tab.configure(command=guard(functools.partial(show_section, key)))

    for text, action, kind in (("Manage case", manage, None), ("Email client", email_one, "soft"), ("Draft reply", reply, "soft"), ("Adjournment", adjourn, "soft"),
                               ("Open folder", case_folder, "soft")):
        button(panel_head, text, guard(action), kind).pack(side="right", padx=(8, 0))
    tree.bind("<Double-1>", guard(case_folder))

    guard(process)()
    guard(lambda: show_section("GST"))()
    win.mainloop()


def check_build():
    """Confirms the portal and Gmail parts are present and can start."""
    ensure(GMAIL_LIBS)
    from googleapiclient.discovery import build
    from google.oauth2.credentials import Credentials
    from playwright.sync_api import sync_playwright
    import closure, fetch, income_tax, replies, ui  # noqa: F401  every part of the app is inside
    import customtkinter  # noqa: F401
    build("gmail", "v1", credentials=Credentials("x"), cache_discovery=False)
    with sync_playwright() as p:
        print("portal driver started;", p.chromium.name)
    print("CHECK OK")
    return 0


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.stdout = sys.stderr = open(Path(tempfile.gettempdir()) / "gnd_selftest.txt", "w", encoding="utf-8")
        sys.exit(check_build())
    if "--selftest" in sys.argv:
        if sys.stdout is None:  # windowed .exe has no console
            sys.stdout = sys.stderr = open(Path(tempfile.gettempdir()) / "gnd_selftest.txt", "w", encoding="utf-8")
        sys.exit(selftest())
    gui()
