"""Sample ("demo") data for presentations and training - clearly fictional.

Everything here is invented: a made-up firm, made-up staff, a made-up accounting program called
"AccuBooks ERP" (not any real product), and screenshots drawn by this program. It is written into a
SEPARATE folder (C:\\ProgramData\\AIDigitalWorkforceDemo) so it can never mix with real recordings.
The analysis (process groups, performance, suggestions, workflows) is produced by the real code,
not typed in. The viewer shows a "SAMPLE DATA - DEMO" tag whenever it opens this folder.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import random
import shutil
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import automation, discovery, docgen, optimize, performance, screens
from .audit import log_action
from .config import Config
from .db import add_alert, init_db, insert_event
from .paths import Paths, default_home

MARKER = "DEMO_DATA.txt"
FIRM = "Sunrise Traders Pvt Ltd"
PROGRAM = "accubooks.exe"
TITLE = f"AccuBooks ERP - {FIRM} (Demo)"

STAFF = [   # username, display name, role, department, speed (lower = faster), pause minutes per day
    ("anita.rao", "Anita Rao", "Accounts Executive", "Accounts", 0.92, 14),
    ("ravi.menon", "Ravi Menon", "Accounts Executive", "Accounts", 1.00, 22),
    ("imran.khan", "Imran Khan", "Accounts Executive", "Accounts", 1.18, 48),
    ("pooja.shah", "Pooja Shah", "Senior Accountant", "Finance", 0.95, 18),
    ("vikram.joshi", "Vikram Joshi", "Senior Accountant", "Finance", 1.05, 26),
    ("neha.gupta", "Neha Gupta", "GST & Compliance Associate", "Compliance", 1.00, 20),
]
ROLE_KINDS = {
    "Accounts Executive": {"receipt": 4, "payment": 3, "sales": 4, "purchase": 3},
    "Senior Accountant": {"bank": 3, "ledger": 3, "payroll": 2, "receipt": 1, "payment": 1},
    "GST & Compliance Associate": {"sales": 2, "purchase": 2, "ledger": 2, "bank": 1},
}
BOILER = "accubooks company period"
SHARED = "voucher amount narration"
KINDS = {   # screen caption words per process (an invented program)
    "receipt": "receipt received particulars cash bank party " + SHARED,
    "payment": "payment paid supplier cheque bank " + SHARED,
    "sales": "sales invoice customer item quantity rate gst " + SHARED,
    "purchase": "purchase bill vendor item quantity rate input gst " + SHARED,
    "bank": "bank reconciliation statement cleared uncleared balance cheque",
    "payroll": "payroll salary attendance deductions payslip employee",
    "ledger": "trial balance ledger debit credit closing schedule group",
    "menu": "dashboard menu reports masters transactions utilities",
}
NAMES = {"receipt": "Receipt voucher entry", "payment": "Payment voucher entry", "sales": "Sales invoice entry",
         "purchase": "Purchase bill entry", "bank": "Bank reconciliation", "payroll": "Payroll processing",
         "ledger": "Trial balance and ledger review"}
MINUTES = {"receipt": (4, 12), "payment": (4, 12), "sales": (6, 15), "purchase": (6, 15), "bank": (15, 40),
           "payroll": (20, 45), "ledger": (10, 25)}
FIELDS = {"receipt": ["Voucher Date", "Party Account", "Amount", "Narration"],
          "payment": ["Voucher Date", "Supplier Account", "Amount", "Narration"],
          "sales": ["Invoice Date", "Customer Name", "Item Name", "Quantity", "Rate"],
          "purchase": ["Bill Date", "Vendor Name", "Item Name", "Quantity", "Rate"],
          "bank": ["Statement Balance"], "payroll": ["Month"], "ledger": ["From Date", "To Date"]}
BUTTONS = {"receipt": "Save", "payment": "Save", "sales": "Save Invoice", "purchase": "Save Bill",
           "bank": "Mark Cleared", "payroll": "Generate Payslips", "ledger": "Show Report"}
PARTIES = ["Sharma Traders", "Kumar Enterprises", "Patel Agencies", "Gupta and Sons", "Mehta Hardware",
           "Reddy Distributors", "Singh Electricals", "Nair Textiles", "Das Stationers", "Bose Pharma",
           "Iyer Foods", "Chopra Motors", "Verma Plastics", "Joshi Paper Mart"]
ITEMS = ["Copier paper A4", "LED bulb 9W", "Steel rod 12mm", "Cotton fabric", "Packing tape", "Office chair",
         "Printer toner", "Water pump", "Cable 2.5mm", "Tea 1kg"]


def demo_paths(root: Path | None = None) -> Paths:
    return Paths(root if root is not None else default_home().parent / "AIDigitalWorkforceDemo")


def last_demo_day(paths: Paths) -> dt.date | None:
    f = paths.root / MARKER
    if not f.exists():
        return None
    for line in f.read_text(encoding="utf-8").splitlines():
        if line.startswith("last_day="):
            return dt.date.fromisoformat(line.split("=", 1)[1].strip())
    return None


# ------------------------------------------------------------------ drawing
_FONTS: dict[tuple[int, bool], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
_CANDIDATES = ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "Inter-Regular.otf", "OpenSans-Regular.ttf"]
_BOLD = ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "Inter-Bold.otf"]


def font(size: int, bold: bool = False):
    key = (size, bold)
    if key not in _FONTS:
        found = None
        for name in (_BOLD if bold else _CANDIDATES):
            try:
                found = ImageFont.truetype(name, size)
                break
            except OSError:
                continue
        _FONTS[key] = found or ImageFont.load_default()
    return _FONTS[key]


W, H = 960, 600
NAVY, BLUE, PALE, LINE, INK, GREY = "#0F3D8C", "#1F5FBF", "#EAF2FF", "#C9D8F0", "#1B2A41", "#6B7C99"


def _window(title: str, chrome: str = NAVY) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), "#FFFFFF")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 34], fill=chrome)
    d.text((14, 8), title, fill="#FFFFFF", font=font(15, True))
    for i, c in enumerate(("#9DB7E5", "#9DB7E5", "#FFFFFF")):
        d.ellipse([W - 90 + i * 26, 10, W - 76 + i * 26, 24], fill=c)
    return img, d


def _table(d, x, y, cols, rows, widths, rh=30):
    cx = x
    for c, w in zip(cols, widths):
        d.rectangle([cx, y, cx + w, y + rh], fill=BLUE)
        d.text((cx + 8, y + 7), c, fill="#FFFFFF", font=font(13, True))
        cx += w
    for i, row in enumerate(rows):
        yy = y + rh * (i + 1)
        d.rectangle([x, yy, x + sum(widths), yy + rh], fill="#F5F9FF" if i % 2 else "#FFFFFF", outline=LINE)
        cx = x
        for v, w in zip(row, widths):
            d.text((cx + 8, yy + 7), str(v), fill=INK, font=font(13))
            cx += w


def _sidebar(d, active: str):
    d.rectangle([0, 34, 180, H], fill=PALE)
    for i, name in enumerate(["Dashboard", "Vouchers", "Sales", "Purchases", "Banking", "Payroll", "Reports"]):
        on = name.lower() in active.lower()
        if on:
            d.rectangle([0, 60 + i * 44, 180, 100 + i * 44], fill=BLUE)
        d.text((18, 70 + i * 44), name, fill="#FFFFFF" if on else NAVY, font=font(15, on))


def _amount(rng) -> str:
    return f"{rng.randrange(1500, 98000):,}.00"


def draw_screen(kind: str, rng: random.Random) -> Image.Image:
    if kind in ("receipt", "payment"):
        img, d = _window(TITLE)
        _sidebar(d, "vouchers")
        d.text((210, 52), "Receipt Voucher" if kind == "receipt" else "Payment Voucher", fill=NAVY, font=font(24, True))
        d.text((210, 88), f"Voucher No: {rng.randrange(1000, 1999)}      Cash/Bank: HDFC-Current (Demo)", fill=GREY, font=font(13))
        party = rng.choice(PARTIES)
        for i, (lab, val) in enumerate([("Date", f"{rng.randrange(1, 28):02d}-Nov-2026"),
                                        ("Party Account" if kind == "receipt" else "Supplier Account", party),
                                        ("Amount", _amount(rng)), ("Narration", "Against invoice " + str(rng.randrange(100, 999)))]):
            y = 130 + i * 62
            d.text((210, y), lab, fill=GREY, font=font(13))
            d.rectangle([210, y + 20, 640, y + 48], outline=LINE, fill="#FFFFFF", width=2)
            d.text((220, y + 26), val, fill=INK, font=font(15))
        d.rounded_rectangle([210, 400, 330, 438], 6, fill=BLUE)
        d.text((246, 410), "Save", fill="#FFFFFF", font=font(16, True))
        d.rounded_rectangle([346, 400, 466, 438], 6, outline=BLUE, width=2)
        d.text((372, 410), "Cancel", fill=BLUE, font=font(16, True))
        d.text((210, 470), "Recent entries", fill=NAVY, font=font(14, True))
        _table(d, 210, 495, ["Date", "Party", "Amount"], [[f"{rng.randrange(1, 28):02d}-Nov", rng.choice(PARTIES), _amount(rng)]
                                                         for _ in range(2)], [110, 260, 160], 26)
    elif kind in ("sales", "purchase"):
        img, d = _window(TITLE)
        _sidebar(d, "sales" if kind == "sales" else "purchases")
        d.text((210, 52), "Sales Invoice" if kind == "sales" else "Purchase Bill", fill=NAVY, font=font(24, True))
        d.text((210, 90), ("Customer: " if kind == "sales" else "Vendor: ") + rng.choice(PARTIES) + f"     Invoice {rng.randrange(2000, 2999)}",
               fill=INK, font=font(14))
        rows, total = [], 0
        for _ in range(4):
            q, r = rng.randrange(1, 40), rng.randrange(40, 900)
            total += q * r
            rows.append([rng.choice(ITEMS), q, f"{r:,}", f"{q * r:,}", "18%"])
        _table(d, 210, 130, ["Item", "Qty", "Rate", "Amount", "GST"], rows, [260, 70, 100, 130, 80], 34)
        d.text((560, 330), f"Taxable value: {total:,}", fill=INK, font=font(15))
        d.text((560, 356), f"GST @18%: {int(total * 0.18):,}", fill=INK, font=font(15))
        d.text((560, 384), f"Total: {int(total * 1.18):,}", fill=NAVY, font=font(18, True))
        d.rounded_rectangle([210, 420, 380, 460], 6, fill=BLUE)
        d.text((236, 431), "Save Invoice" if kind == "sales" else "Save Bill", fill="#FFFFFF", font=font(16, True))
    elif kind == "bank":
        img, d = _window(TITLE)
        _sidebar(d, "banking")
        d.text((210, 52), "Bank Reconciliation", fill=NAVY, font=font(24, True))
        d.text((210, 90), "HDFC-Current (Demo)   |   Statement balance: 4,82,310.00   |   Book balance: 4,61,975.00", fill=GREY, font=font(13))
        rows = []
        for i in range(8):
            rows.append([f"{rng.randrange(1, 28):02d}-Nov", rng.choice(PARTIES), _amount(rng), "Cleared" if i % 3 else "Pending"])
        _table(d, 210, 125, ["Date", "Particulars", "Amount", "Status"], rows, [100, 280, 140, 120], 34)
        d.rounded_rectangle([210, 480, 380, 520], 6, fill=BLUE)
        d.text((232, 491), "Mark Cleared", fill="#FFFFFF", font=font(16, True))
    elif kind == "payroll":
        img, d = _window(TITLE)
        _sidebar(d, "payroll")
        d.text((210, 52), "Payroll - November 2026", fill=NAVY, font=font(24, True))
        emp = ["A. Fernandes", "R. Pillai", "S. Banerjee", "K. Nambiar", "T. Ahmed", "M. Kulkarni", "P. Sethi"]
        rows = [[e, rng.randrange(24, 27), f"{rng.randrange(18000, 52000):,}", f"{rng.randrange(1000, 4000):,}", "Ready"] for e in emp]
        _table(d, 210, 100, ["Employee", "Days", "Gross", "Deductions", "Payslip"], rows, [190, 70, 120, 130, 110], 34)
        d.rounded_rectangle([210, 440, 440, 480], 6, fill=BLUE)
        d.text((232, 451), "Generate Payslips", fill="#FFFFFF", font=font(16, True))
    elif kind == "ledger":
        img, d = _window(TITLE)
        _sidebar(d, "reports")
        d.text((210, 52), "Trial Balance", fill=NAVY, font=font(24, True))
        names = ["Capital Account", "Sundry Debtors", "Sundry Creditors", "Sales", "Purchases", "Bank Accounts", "Duties and Taxes", "Expenses"]
        rows = [[n, f"{rng.randrange(10000, 900000):,}" if i % 2 else "", "" if i % 2 else f"{rng.randrange(10000, 900000):,}"]
                for i, n in enumerate(names)]
        _table(d, 210, 100, ["Ledger group", "Debit", "Credit"], rows, [330, 150, 150], 34)
    elif kind == "excel":
        img, d = _window("GST_Working_Oct.xlsx - Spreadsheet (Demo)", "#1E7A4C")
        cols = ["Invoice", "Party", "Taxable", "CGST", "SGST", "Total"]
        rows = [[f"INV-{rng.randrange(1000, 2999)}", rng.choice(PARTIES), f"{(t := rng.randrange(5000, 90000)):,}", f"{int(t * .09):,}", f"{int(t * .09):,}", f"{int(t * 1.18):,}"]
                for _ in range(13)]
        _table(d, 20, 60, cols, rows, [130, 220, 140, 120, 120, 140], 34)
    elif kind == "portal":
        img, d = _window("Tax Return Portal (Sample) - Browser", "#33415C")
        d.rectangle([0, 34, W, 74], fill="#F1F4F9")
        d.rounded_rectangle([150, 42, 800, 68], 12, fill="#FFFFFF", outline=LINE)
        d.text((164, 47), "sample-tax-portal.example/returns", fill=GREY, font=font(13))
        d.text((60, 110), "Monthly return - summary of outward supplies", fill=NAVY, font=font(24, True))
        _table(d, 60, 170, ["Section", "Invoices", "Taxable value", "Tax"], [[s, rng.randrange(20, 400), f"{rng.randrange(100000, 9000000):,}", f"{rng.randrange(10000, 900000):,}"]
                                                                             for s in ("B2B", "B2C", "Exports", "Credit notes")], [200, 120, 220, 160], 38)
    else:  # outlook
        img, d = _window("Inbox - Mail (Demo)", "#2B5BA8")
        d.rectangle([0, 34, 200, H], fill=PALE)
        for i, n in enumerate(["Inbox", "Sent", "Drafts", "Clients"]):
            d.text((20, 60 + i * 40), n, fill=NAVY, font=font(15, i == 0))
        subs = ["Bank statement for November", "Invoice query - Kumar Enterprises", "TDS challan copy", "GST notice reply draft",
                "Payroll inputs for December", "Audit checklist - please confirm"]
        for i, s in enumerate(subs):
            y = 50 + i * 70
            d.rectangle([210, y, W - 20, y + 62], fill="#FFFFFF" if i % 2 else "#F5F9FF", outline=LINE)
            d.text((226, y + 8), rng.choice(PARTIES), fill=NAVY, font=font(14, True))
            d.text((226, y + 32), s, fill=INK, font=font(14))
    return img


# ------------------------------------------------------------------ generation
def _workdays(end: dt.date, n: int) -> list[dt.date]:
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= dt.timedelta(days=1)
    return sorted(out)


class _Builder:
    def __init__(self, conn, paths: Paths, rng: random.Random, shot_rate: float) -> None:
        self.conn, self.paths, self.rng, self.shot_rate = conn, paths, rng, shot_rate
        self.shots = 0

    def at(self, day: dt.date, hh: float) -> float:
        return dt.datetime.combine(day, dt.time(0)).timestamp() + hh * 3600

    def segment(self, sid, user, app, title, start, end, domain=None, clicks=0, keys=0, samples=None, actions=None,
                shot: str | None = None, shot_prob: float | None = None):
        cur = self.conn.execute(
            "INSERT INTO app_segments(session_id,app_name,window_title,excluded,start_ts,end_ts,click_count,key_count,url_domain)"
            " VALUES (?,?,?,0,?,?,?,?,?)", (sid, app, title, start, end, clicks, keys, domain))
        seg = int(cur.lastrowid)
        insert_event(self.conn, sid, start, "app_switch", app, title, {"excluded": False}, seg)
        for ts, terms in samples or []:
            self.conn.execute("INSERT INTO screen_samples(session_id,segment_id,ts,terms) VALUES (?,?,?,?)", (sid, seg, ts, terms))
        for ts, kind, ctype, label in actions or []:
            self.conn.execute("INSERT INTO ui_actions(session_id,segment_id,ts,kind,control_type,label) VALUES (?,?,?,?,?,?)",
                              (sid, seg, ts, kind, ctype, label))
        if clicks:
            insert_event(self.conn, sid, start + 5, "key_summary", app, title, {"count": keys}, seg)
        p = self.shot_rate if shot_prob is None else shot_prob
        if shot and self.rng.random() < p and end - start > 40:
            self.screenshot(sid, user, app, title, seg, start + min(30, (end - start) / 2), shot)
        return seg

    def screenshot(self, sid, user, app, title, seg, ts, kind):
        img = draw_screen(kind, self.rng)
        rel = Path(time.strftime("%Y-%m-%d", time.localtime(ts))) / user / f"{int(ts * 1000)}.jpg"
        full = self.paths.screenshots_dir / rel
        full.parent.mkdir(parents=True, exist_ok=True)
        img.save(full, "JPEG", quality=72)
        eid = insert_event(self.conn, sid, ts, "screenshot", app, title, {"file": rel.as_posix(), "trigger": "interval"}, seg)
        terms = " ".join(w for w in (KINDS.get(kind, "") or "").split())
        self.conn.execute("INSERT INTO screenshots(session_id,event_id,ts,file_path,width,height,size_bytes,trigger,ocr_terms)"
                          " VALUES (?,?,?,?,?,?,?,?,?)", (sid, eid, ts, rel.as_posix(), W, H, full.stat().st_size, "interval", terms))
        self.shots += 1

    def idle(self, sid, start, end):
        insert_event(self.conn, sid, start, "idle_start", detail={"idle_sec": 120})
        insert_event(self.conn, sid, end, "idle_end", detail={"idle_duration_sec": end - start})

    def run_block(self, sid, user, kind, start, minutes, pause_min, not_responding=0.0):
        """One process run inside the program: menu visit, then the screen, optional pause and software freeze."""
        rng = self.rng
        t = start
        menu_end = t + 8
        self.segment(sid, user, PROGRAM, TITLE, t, menu_end, clicks=2, keys=0, samples=[(t, f"{BOILER} {KINDS['menu']}")])
        t = menu_end
        total = minutes * 60
        # split around a pause (the employee stepped away) and a software freeze (title says Not Responding)
        cuts = [("work", total)]
        if pause_min > 0:
            first = total * rng.uniform(0.35, 0.65)
            cuts = [("work", first), ("pause", pause_min * 60), ("work", total - first)]
        if not_responding > 0:
            nr_at = total * 0.5
            cuts2, acc = [], 0.0
            for typ, sec in cuts:
                if typ == "work" and acc <= nr_at < acc + sec:
                    cuts2 += [("work", nr_at - acc), ("freeze", not_responding * 60), ("work", sec - (nr_at - acc))]
                else:
                    cuts2.append((typ, sec))
                acc += sec if typ == "work" else 0
            cuts = cuts2
        first_work = True
        fields, button = FIELDS[kind], BUTTONS[kind]
        for typ, sec in cuts:
            end = t + sec
            if typ == "pause":
                self.idle(sid, t, end)
                t = end
                continue
            title = TITLE + (" (Not Responding)" if typ == "freeze" else "")
            samples = []
            if typ == "work":
                for s in range(0, int(sec), 10):
                    junk = "zq" + "".join(chr(97 + rng.randrange(26)) for _ in range(7))
                    samples.append((t + s, f"{BOILER} {KINDS[kind]} {junk}"))
            acts, ents = [], max(1, int(sec // 150))
            if typ == "work":
                for e in range(ents):
                    base = t + 20 + e * 140
                    for i, f in enumerate(fields):
                        acts.append((base + i * 9 + rng.random() * 3, "field", "Edit", f))
                    acts.append((base + len(fields) * 9 + 4, "click", "button", button))
            self.segment(sid, user, PROGRAM, title, t, end, clicks=int(sec / 4) if typ == "work" else 0,
                         keys=int(sec * rng.uniform(0.4, 1.4)) if typ == "work" else 0, samples=samples, actions=acts,
                         shot=kind if (typ == "work" and first_work) else None, shot_prob=0.55)
            first_work = first_work and typ != "work"
            t = end
        return t


def generate(paths: Paths, *, days: int = 10, seed: int = 11, shot_rate: float = 0.3, end: dt.date | None = None,
             progress=print) -> dict:
    """Build the sample data. Refuses to touch a folder that is not a demo folder."""
    root = paths.root
    if root.exists() and any(root.iterdir()) and not (root / MARKER).exists():
        raise ValueError(f"{root} exists and is not a demo folder - refusing to overwrite it.")
    if root.exists():
        shutil.rmtree(root)
    paths.ensure_dirs()
    rng = random.Random(seed)
    cfg = Config()
    conn = init_db(paths.db_file)
    end = end or dt.date.today() - dt.timedelta(days=1)
    day_list = _workdays(end, days)
    b = _Builder(conn, paths, rng, shot_rate)
    progress(f"Building {len(day_list)} days for {len(STAFF)} staff (fictional)...")
    for di, day in enumerate(day_list):
        for ui, (user, disp, role, dept, speed, pause_total) in enumerate(STAFF):
            last = di == len(day_list) - 1
            t = b.at(day, 9.35 + rng.uniform(-0.2, 0.3) + ui * 0.02)
            day_end = b.at(day, 17.75 + rng.uniform(-0.3, 0.4))
            sid = int(conn.execute("INSERT INTO sessions(username,hostname,started_at,last_heartbeat,agent_version)"
                                   " VALUES (?,?,?,?,?)", (user, f"PC-ACC{ui + 1}", t, day_end, "demo")).lastrowid)
            pauses_left = pause_total
            lunch_done = False
            weights = ROLE_KINDS[role]
            # morning mail
            b.segment(sid, user, "outlook.exe", "Inbox - Mail (Demo)", t, t + rng.uniform(300, 600), clicks=12, keys=40, shot="outlook")
            t = conn.execute("SELECT MAX(end_ts) FROM app_segments WHERE session_id=?", (sid,)).fetchone()[0]
            while t < day_end - 1200:
                if not lunch_done and t > b.at(day, 13.1):
                    lunch_done = True
                    ls = t + 30
                    le = ls + rng.uniform(2400, 3000)
                    b.idle(sid, ls, le)
                    t = le
                    continue
                roll = rng.random()
                if roll < 0.12 and role != "Accounts Executive":
                    d2 = rng.uniform(8, 20) * 60
                    b.segment(sid, user, "excel.exe", "GST_Working_Oct.xlsx - Spreadsheet (Demo)", t, t + d2, clicks=int(d2 / 5),
                              keys=int(d2 * 0.9), shot="excel")
                    t += d2
                elif roll < 0.18:
                    d2 = rng.uniform(6, 15) * 60
                    b.segment(sid, user, "chrome.exe", "Tax Return Portal (Sample) - Browser", t, t + d2, domain="sample-tax-portal.example",
                              clicks=int(d2 / 6), keys=int(d2 * 0.5), shot="portal")
                    t += d2
                elif roll < 0.24:
                    d2 = rng.uniform(3, 8) * 60
                    b.segment(sid, user, "outlook.exe", "Inbox - Mail (Demo)", t, t + d2, clicks=8, keys=60, shot="outlook")
                    t += d2
                else:
                    kind = rng.choices(list(weights), weights=list(weights.values()))[0]
                    lo, hi = MINUTES[kind]
                    minutes = rng.uniform(lo, hi) * speed
                    pause = 0.0
                    if pauses_left > 0 and rng.random() < 0.25:
                        pause = min(pauses_left, rng.uniform(3, 9))
                        pauses_left -= pause
                    nr = rng.uniform(1.5, 3.5) if (di in (3, 7) and kind in ("receipt", "sales") and rng.random() < 0.5) else 0.0
                    t = b.run_block(sid, user, kind, t, minutes, pause, nr) + rng.uniform(5, 40)
            conn.execute("UPDATE sessions SET ended_at=?, end_reason=? WHERE id=?", (None if last else t, None if last else "logoff", sid))
            conn.execute("UPDATE sessions SET last_heartbeat=? WHERE id=?", (t, sid))
        conn.commit()
        progress(f"  {day.isoformat()} done")
    progress("Analysing (this is the real analysis code)...")
    for day in day_list:
        discovery.run_discovery(conn, cfg, day)
    # an administrator confirms the names (the system proposes names from screen words; this does it for the demo)
    for g in screens.list_groups(conn):
        words = set(g["words"])
        for key, name in (("receipt", "receipt"), ("payment", "payment"), ("invoice", "sales"), ("bill", "purchase"),
                          ("reconciliation", "bank"), ("payroll", "payroll"), ("balance", "ledger")):
            if key in words:
                screens.confirm_group(conn, g["id"], "demo-setup", NAMES[name])
                break
    details = {
        "Receipt voucher entry": ("Record money received from a customer against an invoice.", "Receipt advice or bank credit; party name; invoice number; amount.",
                                  "Receipt voucher posted to the party ledger and bank book.", "Amount must match the bank credit; narration must quote the invoice number."),
        "Payment voucher entry": ("Record money paid to a supplier or for an expense.", "Approved bill; supplier; amount; payment mode.",
                                  "Payment voucher posted; supplier ledger updated.", "Payments above the limit need partner approval."),
        "Sales invoice entry": ("Raise a sales invoice with correct tax.", "Order or delivery note; customer; items, quantity, rate.",
                                "Sales invoice and tax ledger entries.", "Tax rate must match the item master."),
        "Purchase bill entry": ("Record a supplier bill and claim input tax.", "Supplier bill; items; tax details.", "Purchase bill; input tax ledger.",
                                "Bill must be matched to a purchase order or approved by a partner."),
        "Bank reconciliation": ("Match the bank statement with the books.", "Bank statement; cash book.", "Reconciliation statement; list of pending items.",
                                "Items older than 30 days are escalated."),
        "Payroll processing": ("Prepare monthly salaries and payslips.", "Attendance; deductions; salary master.", "Payslips; salary journal.",
                               "Payroll is approved by a partner before payment."),
        "Trial balance and ledger review": ("Review ledgers and the trial balance before closing the month.", "Posted vouchers.",
                                            "Reviewed trial balance with queries listed.", "Every ledger group is reviewed by a senior accountant."),
    }
    for t in conn.execute("SELECT id, name FROM process_types").fetchall():
        o, i, out, rule = details.get(t["name"], ("Supporting work around the main accounting entries.", "Emails, workbooks or portal pages.",
                                                  "Information passed to the accounting steps.", "Follow the firm's review checklist."))
        docgen.save_details(conn, t["id"], {"objective": o, "inputs": i, "outputs": out, "business_rules": rule,
                                            "decisions": "Not determined automatically.", "exceptions": "Escalate unusual items to the partner.",
                                            "expected_results": "Entries are complete and ready for review.", "approvals": "Partner review at month end."},
                            "demo-setup")
    for user, disp, role, dept, *_ in STAFF:
        performance.set_profile(conn, user, display_name=disp, role=role, department=dept, actor="demo-setup")
    qd1, qd2 = day_list[0], day_list[-1]
    for user, checked, errors in (("anita.rao", 120, 1), ("ravi.menon", 118, 3), ("imran.khan", 96, 6),
                                  ("pooja.shah", 60, 1), ("vikram.joshi", 58, 2), ("neha.gupta", 45, 1)):
        performance.add_quality_record(conn, user, qd1, qd2, checked, errors, note="Sample review record", actor="demo-setup")
    cid = performance.add_contest(conn, "imran.khan", "pause", day_list[max(0, len(day_list) - 5)], "Pause time on Day 3",
                                  "The accounting program froze for several minutes that day.", "demo-setup")
    performance.resolve_contest(conn, cid, "adjusted", "Software delay confirmed; the pause was re-classified.", "demo-admin")
    # workflows built by the real engine
    sample = paths.root / "sample_receipts.csv"
    with sample.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Voucher Date", "Party Account", "Amount", "Narration"])
        for i in range(10):
            w.writerow([f"{rng.randrange(1, 28):02d}-11-2026", rng.choice(PARTIES), rng.randrange(2000, 60000), f"Against bill {200 + i}"])
    rec = conn.execute("SELECT id FROM process_types WHERE name=?", (NAMES["receipt"],)).fetchone()
    pay = conn.execute("SELECT id FROM process_types WHERE name=?", (NAMES["payment"],)).fetchone()
    wid = None
    if rec:
        script, app = automation.draft_script(conn, rec["id"], cfg)
        wid = automation.create_workflow(conn, "Receipt voucher entry", app or PROGRAM, script, "demo-setup",
                                         process_type_id=rec["id"], data_path=str(sample), description="Drafted from observed runs")
        automation.dry_run(conn, cfg, wid, "demo-setup")
        try:
            automation.approve_workflow(conn, wid, "demo-admin")
            automation.set_schedule(conn, wid, "demo-admin", "inbox", inbox_dir=str(paths.root / "inbox"))
        except ValueError:
            pass
        now = time.time()
        for k, (rows, st) in enumerate(((10, "completed"), (8, "completed"), (10, "completed"))):
            conn.execute("INSERT INTO workflow_runs(workflow_id,version,mode,started_by,started_at,ended_at,status,rows_total,rows_done,"
                         "message,trigger_kind) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         (wid, 1, "live", "demo-admin", now - (8 + 22 * k) * 3600, now - (8 + 22 * k) * 3600 + 240, st, rows, rows,
                          "finished (sample history)", "manual" if k == 0 else "inbox"))
        conn.execute("INSERT INTO workflow_runs(workflow_id,version,mode,started_by,started_at,ended_at,status,rows_total,rows_done,"
                     "message,trigger_kind) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (wid, 1, "live", "scheduler", now - 60 * 3600, now - 60 * 3600, "failed", 0, 0,
                      f"{PROGRAM} is not open. Open it before the scheduled time.", "inbox"))
    if pay:
        script, app = automation.draft_script(conn, pay["id"], cfg)
        automation.create_workflow(conn, "Payment voucher entry", app or PROGRAM, script, "demo-setup", process_type_id=pay["id"])
    cands = optimize.candidates(conn, cfg, end)
    for c in cands[:1]:
        optimize.decide(conn, c["process_type_id"], "automate", "accepted", "Good candidate - pilot first", "demo-admin")
    add_alert(conn, "warning", "agent_restarted", "Recorder on PC-ACC3 was restarted by the watchdog (sample alert).", "imran.khan",
              time.time() - 5 * 3600)
    add_alert(conn, "info", "retention", "Old screenshots were purged according to the retention setting (sample alert).", None,
              time.time() - 30 * 3600)
    log_action(conn, "demo-setup", "demo_data_created", {"days": len(day_list), "staff": len(STAFF)})
    conn.commit()
    (root / "inbox").mkdir(exist_ok=True)
    (root / MARKER).write_text(
        "SAMPLE DATA - all people, firm names, programs and screens in this folder are invented for demonstration.\n"
        f"last_day={day_list[-1].isoformat()}\ncreated={dt.datetime.now().isoformat(timespec='seconds')}\n", encoding="utf-8")
    conn.close()
    touch(paths)
    return {"days": len(day_list), "staff": len(STAFF), "screenshots": b.shots, "folder": str(root)}


def touch(paths: Paths) -> None:
    """Make the demo look 'live' when opened: fresh service heartbeat, open recorders reporting now,
    and the sample failed scheduled run kept recent."""
    from .db import connect
    conn = connect(paths.db_file)
    now = time.time()
    conn.execute("INSERT INTO kv(key,value,updated_at) VALUES ('service_heartbeat',?,?) "
                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at", (str(now), now))
    conn.execute("UPDATE sessions SET last_heartbeat=? WHERE ended_at IS NULL", (now,))
    conn.execute("UPDATE workflow_runs SET started_at=?, ended_at=? WHERE status='failed' AND trigger_kind!='manual'",
                 (now - 60 * 3600, now - 60 * 3600))
    conn.commit()
    conn.close()
