"""Income tax section of Notice Desk: logins, attended portal download, dashboard.

The app fills the PAN and password. The secure access message, any OTP and any
reply stay with you. It never clicks Submit Response. Notice PDFs are read on
this computer only.

Self test:  python income_tax.py --selftest
"""
import hashlib
import json
import os
import queue
import re
import sys
import threading
from datetime import date, datetime
from email.message import EmailMessage
from pathlib import Path

import gst_notice_desk as core

pymupdf = core.pymupdf
LOGIN_URL = "https://eportal.incometax.gov.in/iec/foservices/#/login"
PAN = r"[A-Z]{5}\d{4}[A-Z]"
NAVY, GOLD, BG = core.NAVY, core.GOLD, core.BG
SECTIONS = {
    "139(9)": "Defective return", "142(1)": "Inquiry before assessment", "143(1)": "Return processing intimation",
    "143(2)": "Scrutiny notice", "143(3)": "Assessment order", "144": "Best judgment assessment",
    "148": "Income escaping assessment", "148A": "Show cause before reassessment", "154": "Rectification",
    "156": "Demand notice", "245": "Refund adjustment", "263": "Revision", "270A": "Penalty - under-reporting",
    "271AAC": "Penalty", "271(1)(c)": "Penalty - concealment", "274": "Penalty show cause",
}
MARKS = ("", "Reply filed", "Closed")


# ------------------------------------------------------------ storage
def base(root):
    folder = Path(root) / "IncomeTax"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def open_db(root):
    db = core.sqlite3.connect(base(root) / "it_register.db")
    db.row_factory = core.sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS clients(pan TEXT PRIMARY KEY, name TEXT, email TEXT);
    CREATE TABLE IF NOT EXISTS docs(hash TEXT, pan TEXT, path TEXT, info TEXT, mark TEXT DEFAULT '',
        added TEXT, PRIMARY KEY(hash, pan));
    CREATE TABLE IF NOT EXISTS downloads(pan TEXT, key TEXT, PRIMARY KEY(pan, key));
    """)
    return db


def open_vault(root, master):
    blob = (base(root) / "vault_it.bin").read_bytes()
    try:
        return json.loads(core._cipher(master, blob[:16]).decrypt(blob[16:]))
    except core.InvalidToken:
        raise ValueError("Wrong master password.")


def save_logins(root, master, rows):
    """rows: (pan, name, password, email, date of birth). Passwords and DOB go only into the vault."""
    if not master:
        raise ValueError("Set a master password to protect the logins.")
    vault = base(root) / "vault_it.bin"
    secrets = open_vault(root, master) if vault.exists() else {}
    db, count, bad = open_db(root), 0, []
    for pan, name, password, email, dob in rows:
        pan = pan.strip().upper()
        if not re.fullmatch(PAN, pan) or not name.strip():
            bad.append(pan or name)
            continue
        old = db.execute("SELECT * FROM clients WHERE pan=?", (pan,)).fetchone()
        db.execute("INSERT OR REPLACE INTO clients VALUES(?,?,?)",
                   (pan, name.strip(), email.strip() or (old["email"] if old else "")))
        if password:
            previous = secrets.get(pan, ["", ""])
            secrets[pan] = [password, re.sub(r"\D", "", dob) or previous[1]]
        count += 1
    db.commit()
    db.close()
    salt = os.urandom(16)
    vault.write_bytes(salt + core._cipher(master, salt).encrypt(json.dumps(secrets).encode()))
    return count, bad


def import_excel(root, path, master):
    book = core.load_workbook(path, read_only=True, data_only=True)
    rows = list(book.active.iter_rows(values_only=True))
    book.close()
    header = [str(h or "").strip().lower() for h in rows[0]]
    if "pan" not in header or "client name" not in header:
        raise ValueError("Excel needs at least the columns 'Client Name' and 'PAN'.")

    def col(row, name):
        if name not in header:
            return ""
        value = row[header.index(name)]
        if isinstance(value, datetime):
            return value.strftime("%d%m%Y")
        return str(value or "").strip()

    return save_logins(root, master, [(col(r, "pan"), col(r, "client name"), col(r, "password"),
                                       col(r, "client email"), col(r, "date of birth"))
                                      for r in rows[1:] if col(r, "pan")])


# ------------------------------------------------------------ reading notices
def read_text(path, passwords=()):
    with pymupdf.open(path) as doc:
        if doc.needs_pass and not any(doc.authenticate(p) for p in passwords):
            return None
        return "\n".join(page.get_text() for page in doc)


def iso(text):
    text = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text.strip()).replace(",", "")
    for shape in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d-%b-%Y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, shape).date().isoformat()
        except ValueError:
            pass
    return ""


DATE = r"(\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{1,2}-[A-Za-z]{3}-\d{4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9},?\s+\d{4})"


def analyse(text, filename=""):
    flat = re.sub(r"\s+", " ", text or "")

    def first(pattern):
        found = re.search(pattern, flat, re.I)
        return found.group(1) if found else ""

    section = first(r"(?:u/s\.?|under\s+section|under\s+sub-section\s*\(\d\)\s*of\s+section)\s*"
                    r"(\d{2,3}[A-Z]{0,3}(?:\(\d+[A-Z]?\)){0,2}(?:\([a-z]\))?)").upper().replace("(C)", "(c)")
    demand = first(r"(?:demand(?:\s+payable)?|amount\s+payable|sum\s+payable)\D{0,60}?(?:Rs\.?|INR|\u20b9)\s*([\d,]+(?:\.\d+)?)")
    year = first(r"(?:assessment\s+year|A\.?Y\.?|tax\s+year)\s*[:\-]?\s*(20\d{2}\s*-\s*\d{2,4})").replace(" ", "")
    return {
        "section": section,
        "type": SECTIONS.get(section) or SECTIONS.get(section.split("(")[0]) or ("Notice / letter" if section else "Not identified"),
        "year": year,
        "din": first(r"\b((?:ITBA|CPC)/[A-Z0-9/\-]+(?:\(\d+\))?)"),
        "issued": iso(first(r"(?:date\s+of\s+issue|dated?)\s*[:\-]?\s*" + DATE)),
        "due": iso(first(r"(?:on\s+or\s+before|due\s+date(?:\s+for\s+(?:response|compliance|reply))?|latest\s+by|response\s+by)"
                         r"\s*[:\-]?\s*" + DATE)),
        "demand": float(demand.replace(",", "")) if demand else None,
        "locked": text is None,
        "file": filename,
    }


def process_inbox(root, secrets=None):
    """Read new PDFs under IncomeTax/Inbox/<PAN>/. Each file is registered once."""
    folder, db = base(root), open_db(root)
    inbox = folder / "Inbox"
    new, failed = 0, []
    known = {r["pan"] for r in db.execute("SELECT pan FROM clients")}
    for path in sorted(inbox.rglob("*.pdf")) if inbox.exists() else []:
        pan = path.relative_to(inbox).parts[0].upper()
        if pan not in known:
            failed.append(f"{path.name}: no client with PAN {pan}")
            continue
        digest = core.file_hash(path)
        old = db.execute("SELECT info FROM docs WHERE hash=? AND pan=?", (digest, pan)).fetchone()
        dob = (secrets or {}).get(pan, ["", ""])[1]
        if old and not (json.loads(old["info"])["locked"] and dob):
            continue
        try:
            text = read_text(path, (pan.lower() + dob, pan.upper() + dob) if dob else ())
        except Exception as exc:
            failed.append(f"{path.name}: {exc}")
            continue
        db.execute("INSERT OR REPLACE INTO docs(hash, pan, path, info, added) VALUES(?,?,?,?,?)",
                   (digest, pan, str(path.relative_to(folder)), json.dumps(analyse(text, path.name)),
                    date.today().isoformat()))
        new += 1
    db.commit()
    db.close()
    return new, failed


def position(info, mark, today=None):
    today = today or date.today().isoformat()
    if mark:
        return mark
    if info["locked"]:
        return "Password protected"
    if info["due"]:
        return "Overdue" if info["due"] < today else "Reply pending"
    return "Check due date"


def records(root):
    db = open_db(root)
    rows = db.execute("SELECT d.*, c.name, c.email FROM docs d JOIN clients c USING(pan)").fetchall()
    db.close()
    items = []
    for r in rows:
        info = json.loads(r["info"])
        items.append(dict(info, hash=r["hash"], pan=r["pan"], client=r["name"], email=r["email"],
                          path=r["path"], position=position(info, r["mark"])))
    return sorted(items, key=lambda i: (i["position"] in MARKS[1:], i["due"] or "9999", i["client"]))


def set_mark(root, item, mark):
    db = open_db(root)
    db.execute("UPDATE docs SET mark=? WHERE hash=? AND pan=?", (mark, item["hash"], item["pan"]))
    db.commit()
    db.close()


COLUMNS = (("Client", "client"), ("PAN", "pan"), ("Year", "year"), ("Section", "section"), ("Type", "type"),
           ("DIN", "din"), ("Issued", "issued"), ("Due", "due"), ("Demand", "demand"), ("Position", "position"),
           ("File", "file"))


def write_excel(root, path):
    book = core.Workbook()
    sheet = book.active
    sheet.title = "Income tax notices"
    sheet.append([c[0] for c in COLUMNS])
    for item in records(root):
        sheet.append([core.dmy(item[k]) if k in ("issued", "due") else item[k] for _, k in COLUMNS])
    for cell in sheet[1]:
        cell.font = core.Font(bold=True, color="FFFFFF")
        cell.fill = core.PatternFill("solid", fgColor="14315C")
    for i, width in enumerate((30, 13, 10, 10, 30, 34, 12, 12, 14, 18, 44)):
        sheet.column_dimensions[chr(65 + i)].width = width
    sheet.freeze_panes = "A2"
    book.save(path)


def email_text(item, firm):
    lines = ["Dear Sir/Madam,", "",
             f"An income tax communication for {item['client']} (PAN {item['pan']}) needs your attention.", "",
             f"Type: {item['type']}" + (f" (section {item['section']})" if item["section"] else ""),
             f"Year: {item['year'] or 'to be confirmed'}",
             f"Date of issue: {core.dmy(item['issued']) or 'to be confirmed'}",
             f"Reply due by: {core.dmy(item['due']) or 'to be confirmed'}"]
    if item["demand"] is not None:
        lines.append(f"Demand: {core.rupees(item['demand'])}")
    lines += ["", "Please share the relevant documents and explanations at the earliest so that we can prepare the response.",
              "", "Regards,", firm]
    return f"Income tax notice - {item['client']} - AY {item['year'] or '?'}", "\n".join(lines)


def make_draft(root, to, subject, body, attachment):
    """Gmail draft if set up, otherwise an .eml file. Nothing is sent."""
    message = EmailMessage()
    message["To"], message["Subject"] = to, subject
    message.set_content(body)
    message.add_attachment(Path(attachment).read_bytes(), maintype="application", subtype="pdf",
                           filename=Path(attachment).name)
    if (Path(root) / "credentials.json").exists():
        raw = core.base64.urlsafe_b64encode(message.as_bytes()).decode()
        core.gmail_service(Path(root)).users().drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
        return "Gmail draft created"
    message["X-Unsent"] = "1"
    folder = base(root) / "Email drafts"
    folder.mkdir(exist_ok=True)
    path = folder / f"{core.safe(subject)}_{datetime.now():%H%M%S}.eml"
    path.write_bytes(message.as_bytes())
    return f"Draft file saved: {path}"


# ------------------------------------------------------------ attended portal download
# Only these exact labels are ever clicked.
CLICK = """([pattern, i]) => {
  const want = new RegExp(pattern, 'i');
  const els = [...document.querySelectorAll('a, button, [role=button], [role=tab], [role=menuitem], mat-card')]
    .filter(e => e.offsetParent && !e.disabled && want.test(e.innerText.replace(/\\s+/g, ' ').trim()));
  if (i !== null) { if (els[i]) els[i].click(); return null; }
  return els.map(e => { let box = e; for (let n = 0; n < 6 && box.parentElement && box.innerText.length < 60; n++)
    box = box.parentElement; return box.innerText.replace(/\\s+/g, ' ').trim().slice(0, 300); });
}"""
PENDING = r"^pending actions?$"
EPROCEEDINGS = r"^e-?proceedings?$"
VIEW = r"^view notices?(\s*\(\d+\))?$"
LETTER = r"^notice ?/ ?letter pdf$"
DOWNLOAD = r"^(download|[^\n]{1,80}\.pdf)$"
NEXT = r"^(next|\u203a|>)( page)?$"


class Session(threading.Thread):
    """One client in one visible Chrome window."""

    def __init__(self, root, pan, password, url=LOGIN_URL, headless=False, channel="chrome"):
        super().__init__(daemon=True)
        self.root, self.pan, self.password = root, pan, password
        self.url, self.headless, self.channel = url, headless, channel
        self.folder = base(root) / "Inbox" / pan
        self.commands, self.messages = queue.Queue(), queue.Queue()
        self.saved = self.missed = 0
        self.complete = False

    def save(self, download):
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            name = Path(download.suggested_filename)
            target, n = self.folder / (core.safe(name.stem) + name.suffix.lower()), 1
            while target.exists():
                n += 1
                target = self.folder / f"{core.safe(name.stem)}_{n}{name.suffix.lower()}"
            download.save_as(target)
            digest = core.file_hash(target)
            if any(o != target and core.file_hash(o) == digest for o in self.folder.iterdir()):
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

    def labels(self, page, pattern):
        return page.evaluate(CLICK, [pattern, None])

    def click(self, page, pattern, i=0, wait=3):
        if i >= len(self.labels(page, pattern)):
            return False
        page.evaluate(CLICK, [pattern, i])
        self.pause(page, wait)
        return True

    def download_visible(self, page, context_key):
        seen = {}
        for i, label in enumerate(self.labels(page, DOWNLOAD)):
            seen[label] = seen.get(label, 0) + 1
            key = hashlib.sha1(f"{context_key}|{label}|{seen[label]}".encode()).hexdigest()
            db = open_db(self.root)
            done = db.execute("SELECT 1 FROM downloads WHERE pan=? AND key=?", (self.pan, key)).fetchone()
            db.close()
            if done and context_key:
                continue
            before = self.saved
            self.click(page, DOWNLOAD, i, 0)
            for _ in range(80):
                self.pause(page, 0.25)
                if self.saved > before:
                    break
            if self.saved == before:
                self.missed += 1
                self.messages.put(f"Not downloaded, will retry next run: {label[:70]}")
            elif context_key:
                db = open_db(self.root)
                db.execute("INSERT OR IGNORE INTO downloads VALUES(?,?)", (self.pan, key))
                db.commit()
                db.close()

    def collect(self, page):
        if not self.labels(page, VIEW):
            self.click(page, PENDING)
            self.click(page, EPROCEEDINGS, wait=5)
        opened = 0
        for number in range(30):
            rows = self.labels(page, VIEW)
            for i, row in enumerate(rows):
                listing = page.url
                if not self.click(page, VIEW, i, 4):
                    break
                opened += 1
                for j, letter in enumerate(self.labels(page, LETTER)):
                    detail = page.url
                    self.click(page, LETTER, j, 4)
                    self.download_visible(page, f"{row}|{letter}")
                    if page.url != detail:
                        page.go_back()
                        self.pause(page, 3)
                if page.url != listing:
                    page.go_back()
                    self.pause(page, 4)
                for _ in range(number):  # the portal may return to page 1
                    if self.labels(page, VIEW) == rows:
                        break
                    self.click(page, NEXT)
            before = self.labels(page, VIEW)
            if not (self.click(page, NEXT) and self.labels(page, VIEW) != before):
                break
        self.complete = opened > 0 and not self.missed
        self.messages.put(f"{opened} proceeding(s) opened. " + ("Finished." if self.complete else
                          "Check the portal; open any missed notice and press Download this page."))

    def run(self):
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as play:
                browser = play.chromium.launch(channel=self.channel, headless=self.headless)
                context = browser.new_context(accept_downloads=True)
                context.on("page", lambda pg: pg.on("download", self.save))
                page = context.new_page()
                page.goto(self.url, timeout=60000)
                try:
                    box = page.locator("#panAdhaarUserId, input[name*='pan' i], input[id*='userid' i]").first
                    box.press_sequentially(self.pan, delay=60, timeout=20000)
                    box.press("Enter")
                    self.messages.put("In Chrome: check the secure access message and tick it.")
                except Exception:
                    self.messages.put("Could not fill the PAN. Type it yourself in Chrome.")
                filled = collected = False
                while context.pages and not page.is_closed():
                    try:
                        command = self.commands.get_nowait()
                    except queue.Empty:
                        command = None
                    if command == "close":
                        break
                    if command == "all":
                        self.download_visible(context.pages[-1], "")
                    if not filled and "/login" in page.url:
                        secret = page.locator("input[type='password']").first
                        if secret.is_visible() and secret.is_enabled():
                            secret.press_sequentially(self.password, delay=40)
                            filled = True
                            self.messages.put("Password filled. Press Continue; enter the OTP if asked.")
                    if not collected and "dashboard" in page.url.lower():
                        collected = True
                        self.messages.put("Logged in. Opening e-Proceedings. Please do not click in Chrome.")
                        try:
                            self.pause(page, 4)
                            self.collect(page)
                        except InterruptedError:
                            break
                        except Exception as exc:
                            self.messages.put(f"Automatic steps stopped: {str(exc).splitlines()[0]}")
                    page.wait_for_timeout(300)
                browser.close()
        except Exception as exc:
            if "closed" not in str(exc).lower():
                self.messages.put(f"Browser problem: {str(exc).splitlines()[0]}")
        self.messages.put("Portal window closed.")


# ------------------------------------------------------------ demo
DEMO = (("AAAPD1111A", "Demo Traders (Fictitious)", "143(2)", "2025-26", 6, None),
        ("BBBPS2222B", "Sample Industries (Fictitious)", "142(1)", "2024-25", -3, None),
        ("CCCPT3333C", "Test Enterprises (Fictitious)", "156", "2024-25", 20, 184500))


DEMO_QUERIES = {
    "142(1)": ["1. Explain the source of cash deposits in your bank account during the year.",
               "2. Furnish confirmations for unsecured loans received during the year.",
               "3. Reconcile the turnover in your return with Form 26AS and GST returns."],
    "143(2)": ["1. Provide details of expenses claimed under the head other expenses.",
               "2. Explain the capital gains on sale of immovable property shown in the return."],
}


def make_demo(root):
    from datetime import timedelta
    save_logins(root, "demo", [(p, n, "not-a-real-password", "demo@example.com", "") for p, n, *_ in DEMO])
    for i, (pan, name, section, year, days, demand) in enumerate(DEMO, 1):
        folder = base(root) / "Inbox" / pan
        folder.mkdir(parents=True, exist_ok=True)
        lines = ["FICTITIOUS SPECIMEN - FOR DEMONSTRATION ONLY", f"PAN: {pan}   Name: {name}",
                 f"Assessment Year: {year}", f"DIN: ITBA/DEMO/F/2026-27/{1000000 + i}(1)",
                 f"Date of issue: {date.today() - timedelta(days=10):%d/%m/%Y}", f"Notice under section {section}",
                 f"Please submit your response on or before {date.today() + timedelta(days=days):%d/%m/%Y}."]
        if demand:
            lines.append(f"Demand payable Rs. {demand:,}")
        lines += [""] + DEMO_QUERIES.get(section, [])
        core.make_pdf(folder / f"demo_notice_{i}.pdf", lines)
    return process_inbox(root)


def details_text(root, item):
    import closure
    case = closure.from_it(root, item)
    demand = "not read" if item["demand"] is None else core.rupees(item["demand"])
    lines = [f"{item['client']}  |  {item['pan']}  |  {item['position']}",
             "Next step: " + closure.progress(root, case)[2], "",
             f"Issued: {core.dmy(item['issued']) or '-'}    Reply by: {core.dmy(item['due']) or '-'}"
             f"    Demand: {demand}",
             f"Section: {item['section'] or '-'} ({item['type'] or 'type not identified'})    "
             f"Assessment year: {item['year'] or '-'}",
             f"DIN: {item['din'] or '-'}", ""]
    if case["queries"]:
        lines += ["Asked in the notice:"] + [f"  {i}. {q}" for i, q in enumerate(case["queries"], 1)]
    else:
        lines.append("No separate questions read from the notice. Open it and check.")
    lines += ["", "Documents needed: " + "; ".join(closure.needed(case)), "", "File: " + Path(item["path"]).name]
    return "\n".join(lines)


# ------------------------------------------------------------ window
def window(win, root, say, parent=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk
    import customtkinter as ctk
    import ui

    root = Path(root)
    if parent is None:
        ui.apply(win)
        box = tk.Toplevel(win)
        box.title("Income Tax Notices")
        box.geometry("1180x700")
        box.configure(bg=BG)
    else:
        box = tk.Frame(parent, bg=BG)
    state = {"items": [], "rows": {}, "filter": "All", "secrets": {}}
    week = lambda: core.days_after(date.today().isoformat(), 7)
    tests = {"All": lambda i: True, "Overdue": lambda i: i["position"] == "Overdue",
             "Due in 7 days": lambda i: i["position"] == "Reply pending" and i["due"] <= week(),
             "Reply pending": lambda i: i["position"] == "Reply pending",
             "With demand": lambda i: bool(i["demand"]) and i["position"] != "Closed",
             "Replied / closed": lambda i: i["position"] in MARKS[1:]}
    shades = (ui.TEXT, ui.RED, ui.TEXT, ui.TEXT, ui.TEXT, ui.TEXT)

    def guard(action):
        def run(*_):
            try:
                action()
            except Exception as exc:
                messagebox.showerror("Income tax", str(exc), parent=box)
        return run

    top, _ = ui.heading(box, "Income Tax", "Notices", f"{date.today():%d %B %Y}"
                        + ("   |   DEMO DATA (fictitious)" if "Demo" in root.name else ""))
    top.pack(anchor="w", padx=32, pady=(24, 0))
    tools = ctk.CTkFrame(box, fg_color="transparent")  # used only when opened as its own window
    cards = ctk.CTkFrame(box, fg_color="transparent")
    cards.pack(fill="x", padx=32, pady=(20, 16))
    note = ctk.CTkLabel(box, text="Dates and sections are read by rules. Check each notice.", anchor="w",
                        font=ui.font(11), text_color=ui.MUTED, height=20)
    note.pack(side="bottom", fill="x", padx=34, pady=(0, 6))
    low = ctk.CTkFrame(box, fg_color="transparent")
    low.pack(side="bottom", fill="x", padx=32, pady=(10, 4))
    panel = ui.card(box)  # details of the selected notice, as on the GST tab
    panel.pack(side="bottom", fill="x", padx=32, pady=(10, 0))
    ctk.CTkLabel(panel, text="Case details", font=ui.head(15), text_color=ui.TEXT).pack(anchor="w", padx=20, pady=(12, 0))
    detail = ctk.CTkTextbox(panel, height=92, wrap="word", font=ui.font(13), fg_color=ui.CARD, text_color=ui.TEXT)
    detail.pack(fill="x", padx=14, pady=(0, 10))

    def show_detail(text):
        detail.configure(state="normal")
        detail.delete("1.0", "end")
        detail.insert("1.0", text)
        detail.configure(state="disabled")

    holder, tree = ui.table(box, (("client", "CLIENT", 210, "w"), ("year", "YEAR", 75, "w"),
                                  ("section", "SECTION", 80, "w"), ("type", "TYPE", 210, "w"),
                                  ("issued", "ISSUED", 90, "w"), ("due", "REPLY BY", 90, "w"),
                                  ("demand", "DEMAND", 100, "e"), ("position", "POSITION", 140, "w")))
    holder.pack(fill="both", expand=True, padx=32)
    for name, colour in (("Overdue", ui.RED), ("Closed", ui.MUTED), ("Reply filed", ui.MUTED)):
        tree.tag_configure(name, foreground=colour)

    def tell(text):
        note.configure(text=text)
        say("Income tax: " + text)

    def fill():
        tree.delete(*tree.get_children())
        state["rows"] = {}
        for item in filter(tests[state["filter"]], state["items"]):
            iid = tree.insert("", "end", tags=(item["position"],), values=(
                item["client"], item["year"], item["section"], item["type"], core.dmy(item["issued"]),
                core.dmy(item["due"]), "" if item["demand"] is None else f"{item['demand']:,.2f}", item["position"]))
            state["rows"][iid] = item
        show_detail("Click a notice above to see its summary, the questions asked and the next step."
                    if state["rows"] else "No notices to show.")

    def pick(event=None):
        if tree.selection():
            guard(lambda: show_detail(details_text(root, state["rows"][tree.selection()[0]])))()

    def pick_filter(name):
        state["filter"] = name
        refresh()

    def refresh():
        state["items"] = records(root)
        ui.stats(cards, [(n, sum(map(tests[n], state["items"])), c) for n, c in zip(tests, shades)],
                 state["filter"], pick_filter)
        fill()

    def process():
        new, failed = process_inbox(root, state["secrets"])
        refresh()
        tell(f"New notices: {new}." + (" " + "; ".join(failed) if failed else ""))

    def ask_master():
        return simpledialog.askstring("Vault", "Master password (income tax logins):", show="*", parent=box)

    def add_login():
        form = tk.Toplevel(box)
        form.title("Add income tax login")
        entries = []
        for i, label in enumerate(("Client name", "PAN", "Portal password", "Client email",
                                   "Date of birth / incorporation (DDMMYYYY, optional)", "Master password")):
            tk.Label(form, text=label).grid(row=i, column=0, sticky="w", padx=8, pady=3)
            entry = ttk.Entry(form, width=34, show="*" if "assword" in label else "")
            entry.grid(row=i, column=1, padx=8, pady=3)
            entries.append(entry)

        def save():
            name, pan, password, email, dob, master = [e.get() for e in entries]
            count, bad = save_logins(root, master, [(pan, name, password, email, dob)])
            if not count:
                raise ValueError("Give a client name and a valid PAN.")
            tell(f"Login saved (encrypted) for {name}.")
            form.destroy()

        core.button(form, "Save login", guard(save)).grid(row=6, column=1, sticky="e", padx=8, pady=8)

    def load_excel():
        path = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")], parent=box)
        if path:
            count, bad = import_excel(root, path, ask_master())
            tell(f"{count} clients imported." + (f" Skipped: {', '.join(bad)}" if bad else "")
                 + " Now delete the plain Excel.")

    def blank_excel():
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="it_client_list.xlsx",
                                            filetypes=[("Excel", "*.xlsx")], parent=box)
        if path:
            book = core.Workbook()
            book.active.append(["Client Name", "PAN", "Password", "Client Email", "Date of birth"])
            for letter in "ABCDE":
                book.active.column_dimensions[letter].width = 24
            book.save(path)

    def client_list():
        db = open_db(root)
        rows = db.execute("SELECT * FROM clients ORDER BY name").fetchall()
        db.close()
        return rows

    def choose_client(title, action):
        rows = client_list()
        if not rows:
            raise ValueError("Add a client login first.")
        form = tk.Toplevel(box)
        form.title(title)
        picker = tk.Listbox(form, width=60, height=12, selectmode="extended")
        for r in rows:
            picker.insert("end", f"{r['name']}  |  {r['pan']}")
        picker.pack(padx=10, pady=10)

        def go():
            pans = [rows[i]["pan"] for i in picker.curselection()]
            if pans:
                form.destroy()
                action(pans)

        core.button(form, "Continue", guard(go)).pack(pady=(0, 10))

    def add_pdfs():
        def go(pans):
            paths = filedialog.askopenfilenames(title=f"Notices for {pans[0]}", filetypes=[("PDF", "*.pdf")], parent=box)
            folder = base(root) / "Inbox" / pans[0]
            folder.mkdir(parents=True, exist_ok=True)
            for path in map(Path, paths):
                target = folder / path.name
                if target.exists() and target.read_bytes() != path.read_bytes():
                    target = folder / f"{path.stem}_{core.file_hash(path)[:6]}{path.suffix}"
                core.shutil.copy2(path, target)
            process()
        choose_client("Which client?", go)

    def download():
        if not (base(root) / "vault_it.bin").exists():
            raise ValueError("Add a client login first.")
        master = ask_master()
        if not master:
            return
        secrets = state["secrets"] = open_vault(root, master)
        core.ensure({"playwright": "playwright>=1.45,<2"})

        def go(pans):
            waiting = [p for p in pans if p in secrets]
            run = {"session": None}
            panel = tk.Toplevel(box)
            panel.title("Income tax download")
            status = tk.Label(panel, width=64, wraplength=440, pady=10, justify="left")
            status.pack()

            def send(command):
                if run["session"] and run["session"].is_alive():
                    run["session"].commands.put(command)

            def stop():
                waiting.clear()
                send("close")

            row = tk.Frame(panel)
            row.pack(pady=8)
            for text, action in (("Download this page", lambda: send("all")), ("Next client", lambda: send("close")),
                                 ("Stop", stop)):
                ttk.Button(row, text=text, command=action).pack(side="left", padx=4)

            def watch():
                session = run["session"]
                while session and not session.messages.empty():
                    text = session.messages.get()
                    status.config(text=f"{session.pan}: {text}")
                    say(f"Income tax {session.pan}: {text}")
                if session and session.is_alive() and session.complete:
                    send("close")
                if not (session and session.is_alive()):
                    if session:
                        process()
                    if waiting:
                        pan = waiting.pop(0)
                        run["session"] = Session(root, pan, secrets[pan][0])
                        run["session"].start()
                    else:
                        run["session"] = None
                        status.config(text="All selected clients done.")
                        return
                if panel.winfo_exists():
                    panel.after(400, watch)

            panel.bind("<Destroy>", lambda e: stop() if e.widget is panel else None)
            watch()
        choose_client("Download notices for", go)

    def selected():
        if not tree.selection():
            raise ValueError("Click a notice in the list first.")
        return state["rows"][tree.selection()[0]]

    def open_pdf():
        path = base(root) / selected()["path"]
        os.startfile(path) if os.name == "nt" else tell(str(path))

    def mark(value):
        set_mark(root, selected(), value)
        refresh()

    def save_draft(item, doc, stem):
        path = core.next_free((base(root) / item["path"]).parent, f"{stem}_{core.safe(item['section'] or 'notice')}")
        doc.save(path)
        os.startfile(path) if os.name == "nt" else None
        return path

    def reply(item=None):
        import replies
        item = item or selected()
        source = base(root) / item["path"]
        text = "\n".join(core.read_pdf(source)) if source.exists() and not item["locked"] else ""
        queries = replies.read_queries(text)
        doc = replies.build_it(item, replies.it_key(item["section"]), core.dmy, queries)
        import closure
        closure.mark_awaited(root, f"IT|{item['pan']}|{item['hash']}", doc)
        path = save_draft(item, doc, "DRAFT_reply")
        names = ", ".join(block["title"] for block, _ in replies.it_topics(queries)) or "notice type only"
        tell(f"Read {len(queries)} query(ies). Replied on: {names}. Saved: {path.name}")

    def adjourn(item=None):
        import replies
        item = item or selected()
        doc = replies.adjournment(item["client"], f"PAN: {item['pan']}", f"DIN {item['din'] or '[DIN]'}",
                                  core.dmy(item["due"]))
        tell(f"Adjournment letter saved: {save_draft(item, doc, 'DRAFT_adjournment').name}")

    def email():
        item = selected()
        form = tk.Toplevel(box)
        form.title("Review the draft (nothing is sent)")
        subject_text, body_text = email_text(item, core.load_rules(root).get("signature", core.FIRM))
        to, subject = ttk.Entry(form, width=90), ttk.Entry(form, width=90)
        for label, widget, value in (("To", to, item["email"]), ("Subject", subject, subject_text)):
            tk.Label(form, text=label).pack(anchor="w", padx=8)
            widget.insert(0, value)
            widget.pack(padx=8, fill="x")
        body = tk.Text(form, width=90, height=18, wrap="word")
        body.insert("1.0", body_text)
        body.pack(padx=8, pady=6)

        def create():
            tell(make_draft(root, to.get().strip(), subject.get().strip(), body.get("1.0", "end-1c"),
                            base(root) / item["path"]))
            form.destroy()

        core.button(form, "Create draft with notice attached", guard(create)).pack(pady=(0, 8))

    def manage():
        import closure
        item = selected()
        closure.case_window(win, root, closure.from_it(root, item),
                            {"reply": lambda: reply(item), "adjourn": lambda: adjourn(item)}, say)

    def export():
        path = base(root) / "IT_Dashboard.xlsx"
        write_excel(root, path)
        os.startfile(path) if os.name == "nt" else tell(str(path))

    actions = [(text, guard(action)) for text, action in (
        ("Download notices", download), ("Add client login", add_login), ("Import client Excel", load_excel),
        ("Blank client Excel", blank_excel), ("Add PDF notices", add_pdfs))]
    if parent is None:
        tools.pack(fill="x", padx=22, before=cards)
        for text, action in actions:
            core.button(tools, text, action).pack(side="left", padx=(0, 8))
    for text, action, kind in (("Manage case", manage, None), ("Draft reply", reply, "soft"), ("Adjournment", adjourn, "soft"), ("Email client", email, "soft"), ("Open notice", open_pdf, "soft"),
                               ("Mark reply filed", lambda: mark("Reply filed"), "soft"),
                               ("Mark closed", lambda: mark("Closed"), "soft"),
                               ("Clear mark", lambda: mark(""), "soft"), ("Excel register", export, "soft")):
        core.button(low, text, guard(action), kind).pack(side="left", padx=(0, 8))
    tree.bind("<Double-1>", guard(open_pdf))
    tree.bind("<<TreeviewSelect>>", pick)
    if "Demo" in root.name and not records(root):
        make_demo(root)
    box.actions, box.reload = actions, guard(process)
    box.reload()
    return box


# ------------------------------------------------------------ self test
def selftest(channel="chrome"):
    import tempfile
    failures = []

    def check(name, ok):
        print(("PASS " if ok else "FAIL ") + name)
        ok or failures.append(name)

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        new, failed = make_demo(root)
        items = {i["pan"]: i for i in records(root)}
        check("three demo notices read", new == 3 and not failed and len(items) == 3)
        a = items["AAAPD1111A"]
        check("section, year, DIN", (a["section"], a["year"]) == ("143(2)", "2025-26") and a["din"].startswith("ITBA/"))
        check("positions", a["position"] == "Reply pending" and items["BBBPS2222B"]["position"] == "Overdue")
        check("demand", items["CCCPT3333C"]["demand"] == 184500)
        check("no re-reading", process_inbox(root)[0] == 0)
        check("password not stored in plain text", b"not-a-real" not in (base(root) / "vault_it.bin").read_bytes())
        write_excel(root, root / "r.xlsx")
        check("excel written", (root / "r.xlsx").stat().st_size > 0)
        check("draft saved", "eml" in make_draft(root, "a@example.com", "s", "b", base(root) / a["path"]))
    return 1 if failures else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    import tkinter as tk
    app = tk.Tk()
    app.withdraw()
    home = Path.home() / "GSTNoticeDesk"
    home.mkdir(exist_ok=True)
    window(app, home, print).protocol("WM_DELETE_WINDOW", app.destroy)
    app.mainloop()
