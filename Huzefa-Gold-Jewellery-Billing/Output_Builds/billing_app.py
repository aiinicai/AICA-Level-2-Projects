"""Gold Jewellery Billing System (KWD) - fully offline desktop app.

Run with:  py billing_app.py
Needs:     openpyxl (Excel export), reportlab (PDF invoices).
Optional:  arabic-reshaper + python-bidi (Arabic text in PDF invoices).

Bills are stored in a local SQLite file:
    %APPDATA%\\GoldJewelleryBilling\\billing.db
The app never opens a network connection.
"""
import csv
import json
import os
import re
import sqlite3
import sys
import traceback
from contextlib import closing
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

APP_NAME = "Gold Jewellery Billing System (KWD)"
KARATS = ("24K", "22K", "21K", "18K")
KARAT_LABELS = {
    "24K": "24K Pure Gold (999)",
    "22K": "22K Standard (916)",
    "21K": "21K Jewellery (875)",
    "18K": "18K Jewellery (750)",
}
DEFAULT_RATES = {"24K": "26.500", "22K": "24.300", "21K": "23.200", "18K": "19.875"}
DEFAULT_STORE = {
    "storeName": "AL-NOOR GOLD & JEWELLERY",
    "storeAddress": "Gold Souq, Block 4, Kuwait City, Kuwait",
    "storeContact": "Tel: +965 2240 0000 | CR No: 123456 | Hallmarked Jewellery",
}
PAYMENT_MODES = ("KNET", "Cash", "Credit Card", "Bank Transfer", "Gold Exchange + Cash")
DEFAULT_NOTES = (
    "1. All gold items are stamped with official Kuwait Ministry of Commerce hallmark.\n"
    "2. Making charges and stone charges are non-refundable upon exchange.\n"
    "3. Please retain this original invoice for future exchange or buyback."
)
WALK_IN = "Walk-in Customer"

# --------------------------------------------------------------------------
# Calculations (Decimal only - no floats touch money)
# --------------------------------------------------------------------------
FILS = Decimal("0.001")
ZERO = Decimal("0.000")
AMOUNT_RE = re.compile(r"(?:[0-9]{1,9}(?:\.[0-9]{0,9})?|\.[0-9]{1,9})")


def round3(value):
    """Round to 3 decimals (1 fils / 1 mg), halves up."""
    return value.quantize(FILS, rounding=ROUND_HALF_UP)


def parse_amount(value):
    """Blank is 0. Anything negative or non-numeric raises ValueError."""
    text = "" if value is None else str(value).strip()
    if not text:
        return ZERO
    if not AMOUNT_RE.fullmatch(text):
        raise ValueError(f"not a valid amount: {text!r}")
    return round3(Decimal(text))


def _amount_or_zero(value, label, errors):
    try:
        return parse_amount(value)
    except ValueError:
        errors.append(label)
        return ZERO


def compute_bill(items, old_gold="", discount="", tax_percent=""):
    """Calculate a bill. Every printed figure is rounded once and the totals
    are sums of those rounded figures, so the paper invoice always adds up."""
    errors, lines = [], []
    weight_total = gold_total = making_total = ZERO
    for n, item in enumerate(items, 1):
        weight = _amount_or_zero(item.get("weight"), f"Item {n}: Net Wt", errors)
        rate = _amount_or_zero(item.get("rate"), f"Item {n}: Rate/g", errors)
        making = _amount_or_zero(item.get("making"), f"Item {n}: Making/g", errors)
        stone = _amount_or_zero(item.get("stone"), f"Item {n}: Stone/Extra", errors)
        gold_cost = round3(weight * rate)
        making_cost = round3(weight * making)
        lines.append(gold_cost + making_cost + stone)
        weight_total += weight
        gold_total += gold_cost
        making_total += making_cost + stone

    old_gold = _amount_or_zero(old_gold, "Old Gold Exchange", errors)
    discount = _amount_or_zero(discount, "Discount", errors)
    tax_percent = _amount_or_zero(tax_percent, "VAT / Tax %", errors)
    if tax_percent > 100:
        errors.append("VAT / Tax % (above 100)")

    net = gold_total + making_total - old_gold - discount
    excess = max(ZERO, -net)
    net = max(ZERO, net)
    tax = round3(net * tax_percent / 100)
    return {
        "lines": lines,
        "totalWeight": weight_total,
        "subGoldValue": gold_total,
        "subMakingValue": making_total,
        "excessCredit": excess,
        "taxAmount": tax,
        "grandTotal": net + tax,
        "errors": errors,
    }


TOTAL_KEYS = ("totalWeight", "subGoldValue", "subMakingValue", "taxAmount", "grandTotal")


def next_invoice_number(existing, year=None):
    """INV-<year>-<n>. The counter continues from the highest saved INV bill;
    custom numbers (e.g. a phone number typed in by hand) are ignored."""
    year = year or date.today().year
    highest = 0
    for number in existing:
        match = re.fullmatch(r"INV-[0-9]{4}-([0-9]{1,9})", str(number))
        if match:
            highest = max(highest, int(match.group(1)))
    return f"INV-{year}-{highest + 1:03d}"


def utc_stamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _text(value):
    return "" if value is None else str(value)


def normalize_record(raw):
    """Clean one bill from a backup file. Returns None if it is unusable."""
    if not isinstance(raw, dict):
        return None
    number = _text(raw.get("invoiceNo")).strip()
    if not number:
        return None
    record = {"invoiceNo": number}
    for key in ("invoiceDate", "paymentMode", "custName", "custPhone", "custId",
                "oldGoldExchange", "discountAmount", "taxPercent"):
        record[key] = _text(raw.get(key))
    record["custName"] = record["custName"].strip() or WALK_IN
    record["invoiceNotes"] = _text(raw.get("invoiceNotes", DEFAULT_NOTES))
    items = raw.get("items")
    record["items"] = [
        {
            "desc": _text(it.get("desc")),
            "purity": _text(it.get("purity")) or "22K",
            "weight": _text(it.get("weight")),
            "rate": _text(it.get("rate")),
            "making": _text(it.get("making")),
            "stone": _text(it.get("stone")),
        }
        for it in (items if isinstance(items, list) else [])
        if isinstance(it, dict)
    ]
    for key in TOTAL_KEYS:
        record[key] = _text(raw.get(key))
    if not record["grandTotal"]:
        bill = compute_bill(record["items"], record["oldGoldExchange"],
                            record["discountAmount"], record["taxPercent"])
        for key in TOTAL_KEYS:
            record[key] = str(bill[key])
    elif not record["taxAmount"]:
        # Older backups have no tax amount: derive it from their own totals.
        try:
            net = (parse_amount(record["subGoldValue"]) + parse_amount(record["subMakingValue"])
                   - parse_amount(record["oldGoldExchange"]) - parse_amount(record["discountAmount"]))
            has_tax = parse_amount(record["taxPercent"]) > 0
            tax = parse_amount(record["grandTotal"]) - max(ZERO, net)
            record["taxAmount"] = str(tax if has_tax and tax > 0 else ZERO)
        except ValueError:
            pass
    record["savedAt"] = _text(raw.get("savedAt"))
    return record


# --------------------------------------------------------------------------
# Storage (SQLite)
# --------------------------------------------------------------------------
def data_dir():
    override = os.environ.get("GOLD_BILLING_DATA")
    if override:
        return Path(override)
    return Path(os.environ.get("APPDATA") or Path.home()) / "GoldJewelleryBilling"


class Store:
    def __init__(self, folder=None):
        self.folder = Path(folder or data_dir())
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "billing.db"
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS invoices (seq INTEGER PRIMARY KEY AUTOINCREMENT, "
                       "invoice_no TEXT NOT NULL UNIQUE, record TEXT NOT NULL)")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def get_setting(self, key, default):
        with closing(self._connect()) as db:
            row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return {**default, **json.loads(row[0])} if row else dict(default)

    def set_setting(self, key, value):
        with closing(self._connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",
                       (key, json.dumps(value, ensure_ascii=False)))

    def history(self):
        """All bills, newest first."""
        with closing(self._connect()) as db:
            rows = db.execute("SELECT record FROM invoices ORDER BY seq DESC").fetchall()
        return [json.loads(r[0]) for r in rows]

    def get(self, invoice_no):
        with closing(self._connect()) as db:
            row = db.execute("SELECT record FROM invoices WHERE invoice_no=?", (invoice_no,)).fetchone()
        return json.loads(row[0]) if row else None

    def numbers(self):
        with closing(self._connect()) as db:
            return [r[0] for r in db.execute("SELECT invoice_no FROM invoices")]

    @staticmethod
    def _upsert(db, record):
        db.execute("INSERT INTO invoices (invoice_no, record) VALUES (?,?) "
                   "ON CONFLICT(invoice_no) DO UPDATE SET record=excluded.record",
                   (record["invoiceNo"], json.dumps(record, ensure_ascii=False)))

    def save(self, record):
        with closing(self._connect()) as db, db:
            self._upsert(db, record)

    def delete(self, invoice_no):
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM invoices WHERE invoice_no=?", (invoice_no,))

    def clear(self):
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM invoices")

    def merge(self, raw_invoices):
        """Restore bills from a backup. When a bill exists in both places the
        more recently saved copy wins. All-or-nothing.
        Returns (restored, kept_newer, skipped_invalid)."""
        restored = kept = skipped = 0
        with closing(self._connect()) as db, db:
            for raw in reversed(raw_invoices):  # keep the backup's newest-first order
                record = normalize_record(raw)
                if record is None:
                    skipped += 1
                    continue
                row = db.execute("SELECT record FROM invoices WHERE invoice_no=?",
                                 (record["invoiceNo"],)).fetchone()
                if row and json.loads(row[0]).get("savedAt", "") > record["savedAt"]:
                    kept += 1
                    continue
                self._upsert(db, record)
                restored += 1
        return restored, kept, skipped


# --------------------------------------------------------------------------
# Exports: CSV, Excel, JSON, PDF
# --------------------------------------------------------------------------
EXPORT_HEADERS = [
    "Invoice No", "Date", "Customer Name", "Phone", "Civil ID / Passport", "Payment Mode",
    "Item Count", "Items Summary", "Total Net Weight (g)", "Gold Value (KWD)",
    "Making & Stone (KWD)", "Old Gold Exchange (KWD)", "Discount (KWD)", "Tax (%)",
    "Grand Total (KWD)", "Tax Amount (KWD)",
]
ITEM_HEADERS = [
    "Invoice No", "Date", "Customer Name", "#", "Description", "Purity", "Net Wt (g)",
    "Rate/g (KWD)", "Making/g (KWD)", "Stone/Extra (KWD)", "Line Total (KWD)",
]


def export_row(inv):
    items = inv.get("items") or []
    summary = " | ".join(
        f"{it.get('desc') or 'Item'} ({it.get('purity')}, {it.get('weight') or 0}g)" for it in items)
    return [
        inv["invoiceNo"], inv.get("invoiceDate", ""), inv.get("custName", ""), inv.get("custPhone", ""),
        inv.get("custId", ""), inv.get("paymentMode", ""), len(items), summary,
        inv.get("totalWeight", ""), inv.get("subGoldValue", ""), inv.get("subMakingValue", ""),
        inv.get("oldGoldExchange") or "0.000", inv.get("discountAmount") or "0.000",
        inv.get("taxPercent") or "0", inv.get("grandTotal", ""), inv.get("taxAmount", ""),
    ]


def csv_safe(value):
    """Stop Excel from running customer-typed text as a formula.
    Ordinary phone numbers such as +965 9912 3456 are left alone."""
    text = _text(value)
    if text[:1] in ("=", "@", "\t", "\r") or (
            text[:1] in ("+", "-") and not re.fullmatch(r"[+-][0-9 ()./-]*", text)):
        return "'" + text
    return text


def export_csv(history, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(EXPORT_HEADERS)
        for inv in history:
            writer.writerow([csv_safe(v) for v in export_row(inv)])


CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def export_xlsx(history, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()

    def fill(sheet, headers, rows, numeric, widths):
        sheet.append(headers)
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1C1917")
        for r, row in enumerate(rows, 2):
            for c, value in enumerate(row, 1):
                cell = sheet.cell(r, c)
                if c in numeric:
                    try:
                        cell.value = parse_amount(value)
                        cell.number_format = "0.000"
                        continue
                    except ValueError:
                        pass
                if isinstance(value, int):
                    cell.value = value
                else:
                    cell.value = CONTROL_CHARS.sub("", _text(value))
                    cell.data_type = "s"  # always text, never a formula
        for c, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(c)].width = width
        sheet.freeze_panes = "A2"

    sheet = book.active
    sheet.title = "Invoices"
    fill(sheet, EXPORT_HEADERS, [export_row(inv) for inv in history], set(range(9, 17)),
         [16, 12, 24, 18, 20, 20, 11, 48, 19, 17, 20, 23, 15, 9, 18, 17])
    item_rows = []
    for inv in history:
        for n, it in enumerate(inv.get("items") or [], 1):
            bill = compute_bill([it])
            total = "" if bill["errors"] else bill["lines"][0]
            item_rows.append([inv["invoiceNo"], inv.get("invoiceDate", ""), inv.get("custName", ""), n,
                              it.get("desc", ""), it.get("purity", ""), it.get("weight", ""),
                              it.get("rate", ""), it.get("making", ""), it.get("stone", ""), total])
    fill(book.create_sheet("Items"), ITEM_HEADERS, item_rows, set(range(7, 12)),
         [16, 12, 24, 5, 40, 8, 12, 14, 15, 18, 17])
    book.save(path)


def export_json(history, store_profile, rates, path):
    payload = {
        "app": APP_NAME,
        "exportedAt": utc_stamp(),
        "storeProfile": store_profile,
        "rates": {k: float(parse_amount(v)) for k, v in rates.items()},  # same format as the web app
        "invoices": history,
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


def read_backup(path):
    """Returns (invoices, payload). Raises ValueError if it is not a backup."""
    with open(path, encoding="utf-8-sig") as handle:
        parsed = json.load(handle)
    payload = parsed if isinstance(parsed, dict) else {}
    invoices = parsed if isinstance(parsed, list) else payload.get("invoices")
    if not isinstance(invoices, list):
        raise ValueError("no invoice list in file")
    return invoices, payload


ARABIC = re.compile(r"[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")


def export_pdf(record, store_profile, path):
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    regular, bold = "Helvetica", "Helvetica-Bold"
    fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if (fonts / "arial.ttf").exists() and (fonts / "arialbd.ttf").exists():
        regular, bold = "BillArial", "BillArial-Bold"
        if regular not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(regular, str(fonts / "arial.ttf")))
            pdfmetrics.registerFont(TTFont(bold, str(fonts / "arialbd.ttf")))
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
    except ImportError:
        arabic_reshaper = get_display = None

    gold, dark, cream = colors.HexColor("#D4AF37"), colors.HexColor("#1C1917"), colors.HexColor("#FAF9F5")
    line = colors.HexColor("#E5DEC9")

    def para(text, width, size=9, font=regular, color=dark, align=0):
        style = ParagraphStyle("p", fontName=font, fontSize=size, leading=size * 1.35,
                               textColor=color, alignment=align, splitLongWords=1)
        out = []
        for part in CONTROL_CHARS.sub("", _text(text)).split("\n"):
            if arabic_reshaper and ARABIC.search(part):
                # Wrap in reading order first, then reorder each line for display.
                shaped = arabic_reshaper.reshape(part)
                out += [escape(get_display(s)) for s in simpleSplit(shaped, font, size, width - 2)]
            else:
                out.append(escape(part))
        return Paragraph("<br/>".join(out), style)

    bill = compute_bill(record["items"], record["oldGoldExchange"],
                        record["discountAmount"], record["taxPercent"])
    full = A4[0] - 30 * mm
    story = []

    left, right = full * 0.6, full * 0.4
    header = Table([[
        [para(store_profile["storeName"], left, 15, bold),
         para(store_profile["storeAddress"], left, 9, color=colors.HexColor("#555555")),
         para(store_profile["storeContact"], left, 9, color=colors.HexColor("#555555"))],
        [para("TAX / GOLD INVOICE", right, 12, bold, colors.HexColor("#926C15"), TA_RIGHT),
         para(f"Invoice No: {record['invoiceNo']}", right, 9, bold, align=TA_RIGHT),
         para(f"Date: {record['invoiceDate']}", right, align=TA_RIGHT),
         para(f"Payment Mode: {record['paymentMode']}", right, align=TA_RIGHT)],
    ]], colWidths=[left, right])
    header.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 1.5, gold),
                                ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story += [header, Spacer(1, 5 * mm)]

    widths = [full * 0.42, full * 0.28, full * 0.30]
    grey = colors.HexColor("#555555")
    customer = Table([
        [para(t, w, 7.5, bold, grey) for t, w in
         zip(("Customer Name", "Mobile / Phone", "Civil ID / Passport"), widths)],
        [para(record[k] or "-", w - 12, 10) for k, w in zip(("custName", "custPhone", "custId"), widths)],
    ], colWidths=widths)
    customer.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), cream), ("BOX", (0, 0), (-1, -1), 0.5, line)]))
    story += [customer, Spacer(1, 5 * mm)]

    shares = [0.04, 0.29, 0.08, 0.105, 0.11, 0.115, 0.125, 0.135]
    widths = [full * s for s in shares]
    heads = ["#", "Item Description / Design", "Purity", "Net Wt (g)", "Rate/g", "Making/g", "Stone/Extra",
             "Total (KWD)"]
    rows = [[para(h, w, 8, bold, colors.white, TA_RIGHT if i > 2 else 0)
             for i, (h, w) in enumerate(zip(heads, widths))]]
    for n, (it, total) in enumerate(zip(record["items"], bill["lines"]), 1):
        cells = [str(n), it["desc"] or "Item", it["purity"]]
        for key in ("weight", "rate", "making", "stone"):
            cells.append(str(_amount_or_zero(it[key], key, [])))
        cells.append(str(total))
        rows.append([para(c, w - 12, 8.5, bold if i == 7 else regular, align=TA_RIGHT if i > 2 else 0)
                     for i, (c, w) in enumerate(zip(cells, widths))])
    items = Table(rows, colWidths=widths, repeatRows=1)
    items.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), dark), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("LINEBELOW", (0, 1), (-1, -1), 0.5, line)]))
    story += [items, Spacer(1, 6 * mm)]

    def money(value):
        return str(_amount_or_zero(value, "", []))

    totals = [
        ("Total Net Gold Weight:", f"{bill['totalWeight']} g"),
        ("Gold Value Subtotal:", f"{bill['subGoldValue']} KWD"),
        ("Total Making & Stone Charges:", f"{bill['subMakingValue']} KWD"),
        ("Less: Old Gold Exchange:", f"{money(record['oldGoldExchange'])} KWD"),
        ("Less: Discount:", f"{money(record['discountAmount'])} KWD"),
    ]
    if bill["excessCredit"]:
        totals.append(("Deductions above bill value:", f"{bill['excessCredit']} KWD"))
    totals += [
        (f"VAT / Tax ({record['taxPercent'] or '0'}%):", f"{bill['taxAmount']} KWD"),
        ("NET PAYABLE AMOUNT:", f"{bill['grandTotal']} KWD"),
    ]
    box = full * 0.5
    last = len(totals) - 1
    total_table = Table(
        [[para(a, box * 0.6, 10 if i == last else 9, bold if i == last else regular),
          para(b, box * 0.4, 10 if i == last else 9, bold if i == last else regular, align=TA_RIGHT)]
         for i, (a, b) in enumerate(totals)], colWidths=[box * 0.58, box * 0.42])
    total_table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), cream), ("BOX", (0, 0), (-1, -1), 0.5, line),
                                     ("LINEABOVE", (0, last), (-1, last), 1.5, gold)]))
    gap = full * 0.04
    notes_width = full - box - gap
    sign = Table([["", "", ""], [para("Customer Signature", 60 * mm, 8.5, align=TA_CENTER), "",
                                 para("Authorized Signatory & Stamp", 60 * mm, 8.5, align=TA_CENTER)]],
                 colWidths=[60 * mm, full - 120 * mm, 60 * mm], rowHeights=[18 * mm, None])
    sign.setStyle(TableStyle([("LINEABOVE", (0, 1), (0, 1), 0.7, colors.grey),
                              ("LINEABOVE", (2, 1), (2, 1), 0.7, colors.grey)]))
    story += [
        KeepTogether([Table([["", total_table]], colWidths=[full - box, box],
                            style=[("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)])]),
        Spacer(1, 4 * mm),
        para("Terms & Remarks", full, 8.5, bold),
        para(record["invoiceNotes"], full, 8),
        KeepTogether([Spacer(1, 4 * mm), sign]),
    ]

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.grey)
        canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, f"Page {doc.page}")

    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                      bottomMargin=14 * mm, title=f"Invoice {record['invoiceNo']}",
                      author=store_profile["storeName"]).build(story, onFirstPage=footer, onLaterPages=footer)


# --------------------------------------------------------------------------
# User interface (tkinter)
# --------------------------------------------------------------------------
import tkinter as tk  # noqa: E402
import tkinter.font  # noqa: E402,F401
from tkinter import filedialog, messagebox, ttk  # noqa: E402

DARK, GOLD, CREAM, PAGE, INK = "#1c1917", "#d4af37", "#faf9f5", "#f4f1ea", "#222222"
BAD = "#fecaca"
FONT = "Segoe UI"


class BillingApp(tk.Tk):
    def __init__(self, store=None):
        super().__init__()
        self.store = store or Store()
        self.title(f"{APP_NAME} - Offline")
        width = min(1180, self.winfo_screenwidth() - 40)
        height = min(860, self.winfo_screenheight() - 100)
        self.geometry(f"{width}x{height}+20+10")
        self.minsize(900, 560)
        self.configure(bg=PAGE)
        if getattr(sys, "frozen", False):
            try:
                self.iconbitmap(default=sys.executable)
            except tk.TclError:
                pass

        self.rows = []
        self.editing = None      # number of the saved bill on screen, None for a new bill
        self.loading = True      # True while code (not the user) is filling fields
        self.clean_state = None
        self.toast_job = None
        saved_rates = self.store.get_setting("rates", DEFAULT_RATES)
        self.rates = {}
        for karat in KARATS:
            try:
                self.rates[karat] = str(parse_amount(saved_rates[karat]))
            except ValueError:
                self.rates[karat] = DEFAULT_RATES[karat]

        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", font=(FONT, 9), rowheight=int(tk.font.Font(font=(FONT, 9)).metrics("linespace") * 1.5))
        style.configure("Treeview.Heading", font=(FONT, 9, "bold"), background=CREAM)
        for event in ("<MouseWheel>", "<TouchpadScroll>"):  # scrolling must never change a purity
            try:
                self.unbind_class("TCombobox", event)
            except tk.TclError:
                pass

        self._build_top_bar()
        self.status = tk.Label(self, text="", bg="#ecfdf5", fg="#065f46", font=(FONT, 10, "bold"), anchor="w",
                               padx=14, pady=6)
        self.status.pack(side="bottom", fill="x")
        self._build_scroll_area()
        self._build_history()
        self._build_rates()
        self._build_sheet()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind("<Control-s>", lambda e: self.save_bill())
        self.bind("<Control-p>", lambda e: self.save_and_print())
        self.bind("<Control-n>", lambda e: self.new_bill())

        self.loading = False
        self._blank_bill()
        self._refresh_history()
        self.toast("Ready. Everything is stored on this computer only.")

    # ----- dialogs (replaced in tests) -----
    def alert(self, text):
        messagebox.showwarning("Gold Jewellery Billing", text, parent=self)

    def ask(self, text):
        return messagebox.askyesno("Gold Jewellery Billing", text, parent=self, default="no", icon="warning")

    def report_callback_exception(self, exc, value, tb):
        detail = "".join(traceback.format_exception(exc, value, tb))
        try:
            with open(self.store.folder / "error.log", "a", encoding="utf-8") as handle:
                handle.write(f"{datetime.now()}\n{detail}\n")
        except OSError:
            pass
        self.alert(f"Something went wrong and the action was not completed:\n\n{value}")

    def toast(self, text):
        self.status.config(text=text, bg="#a7f3d0")
        if self.toast_job:
            self.after_cancel(self.toast_job)
        self.toast_job = self.after(3500, lambda: self.status.config(bg="#ecfdf5"))

    # ----- layout -----
    def _button(self, parent, text, command, kind="dark"):
        bg, fg = {"dark": ("#33302e", "white"), "green": ("#15803d", "white"), "gold": (GOLD, DARK),
                  "light": ("#fffbeb", "#78350f"), "red": ("#fee2e2", "#b91c1c")}[kind]
        return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
                         font=(FONT, 9, "bold"), relief="flat", padx=11, pady=5, cursor="hand2", bd=0)

    def _build_top_bar(self):
        bar = tk.Frame(self, bg=DARK, padx=18, pady=12)
        bar.pack(fill="x")
        brand = tk.Frame(bar, bg=DARK)
        brand.pack(side="left")
        tk.Label(brand, text="Gold Jewellery Billing System", bg=DARK, fg="white", font=(FONT, 14, "bold")).pack(anchor="w")
        tk.Label(brand, text="Offline POS, Invoice History & Receipt Generator (KWD)", bg=DARK, fg=GOLD,
                 font=(FONT, 9)).pack(anchor="w")
        actions = tk.Frame(bar, bg=DARK)
        actions.pack(side="right")
        self.history_button = self._button(actions, "Saved Bills (0)", self.toggle_history)
        self.history_button.pack(side="left", padx=3)
        for text, command, kind in (("Load Sample", self.load_sample, "dark"), ("New Bill", self.new_bill, "dark"),
                                    ("Save Bill", self.save_bill, "green"),
                                    ("Save & Print", self.save_and_print, "gold")):
            self._button(actions, text, command, kind).pack(side="left", padx=3)

    def _build_scroll_area(self):
        outer = tk.Frame(self, bg=PAGE)
        outer.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(outer, bg=PAGE, highlightthickness=0)
        bar = ttk.Scrollbar(outer, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=PAGE, padx=16, pady=12)
        window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(window, width=e.width))

        def wheel(event):
            widget = event.widget
            if isinstance(widget, (ttk.Treeview, tk.Text)) or isinstance(widget, str):
                return
            if self.body.winfo_height() > self.canvas.winfo_height():
                self.canvas.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1), "units")
        self.bind_all("<MouseWheel>", wheel)

    def _build_history(self):
        self.history_panel = tk.Frame(self.body, bg="white", highlightbackground=GOLD, highlightthickness=2,
                                      padx=14, pady=12)
        tk.Label(self.history_panel, text="Saved Invoice History (Stored Offline on this PC)", bg="white",
                 font=(FONT, 11, "bold")).pack(anchor="w")
        tools = tk.Frame(self.history_panel, bg="white")
        tools.pack(fill="x", pady=8)
        tk.Label(tools, text="Search:", bg="white", font=(FONT, 9)).pack(side="left")
        self.search = tk.StringVar(self)
        self.search.trace_add("write", lambda *_: self._refresh_history())
        tk.Entry(tools, textvariable=self.search, font=(FONT, 10), width=24, relief="solid", bd=1).pack(
            side="left", padx=(4, 8), ipady=3)
        for text, command, kind in (
                ("Export Excel", self.on_export_xlsx, "light"), ("Export CSV", self.on_export_csv, "light"),
                ("Backup JSON", self.on_export_json, "light"), ("Restore JSON", self.on_import_json, "light"),
                ("Clear All", self.clear_history, "red"), ("Close", self.toggle_history, "dark")):
            self._button(tools, text, command, kind).pack(side="left", padx=2)
        holder = tk.Frame(self.history_panel, bg="white")
        holder.pack(fill="x")
        columns = (("Invoice #", 130, "w"), ("Date", 90, "w"), ("Customer Name", 210, "w"), ("Phone", 130, "w"),
                   ("Items", 60, "center"), ("Net Wt (g)", 90, "e"), ("Total (KWD)", 110, "e"))
        self.tree = ttk.Treeview(holder, columns=[c[0] for c in columns], show="headings", height=8,
                                 selectmode="browse")
        for name, width, anchor in columns:
            self.tree.heading(name, text=name)
            self.tree.column(name, width=width, anchor=anchor)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="x", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.tree.identify_row(e.y) and self.load_selected())
        self.tree.bind("<Return>", lambda e: self.load_selected())
        foot = tk.Frame(self.history_panel, bg="white")
        foot.pack(fill="x", pady=(8, 0))
        self._button(foot, "Load Selected", self.load_selected, "gold").pack(side="left", padx=(0, 4))
        self._button(foot, "Delete Selected", self.delete_selected, "red").pack(side="left")
        self.history_note = tk.Label(foot, text="", bg="white", fg="#78716c", font=(FONT, 9, "italic"))
        self.history_note.pack(side="left", padx=10)

    def _build_rates(self):
        self.rate_panel = tk.Frame(self.body, bg="white", highlightbackground="#e5dec9", highlightthickness=1,
                                   padx=14, pady=10)
        self.rate_panel.pack(fill="x", pady=(0, 12))
        tk.Label(self.rate_panel, text="Today's Gold Rates (Per Gram in KWD) - saved automatically", bg="white",
                 fg="#5c4918", font=(FONT, 10, "bold")).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 6))
        self.rate_vars, self.rate_entries = {}, {}
        for c, karat in enumerate(KARATS):
            self.rate_panel.columnconfigure(c, weight=1, uniform="rate")
            tk.Label(self.rate_panel, text=KARAT_LABELS[karat], bg="white", fg="#6b5b35",
                     font=(FONT, 9, "bold")).grid(row=1, column=c, sticky="w", padx=4)
            var = tk.StringVar(self, self.rates[karat])
            entry = tk.Entry(self.rate_panel, textvariable=var, font=(FONT, 12, "bold"), relief="solid", bd=1)
            entry.grid(row=2, column=c, sticky="ew", padx=4, ipady=3)
            entry.bind("<FocusOut>", lambda e: self.commit_rates())
            entry.bind("<Return>", lambda e: self.commit_rates())
            var.trace_add("write", lambda *_, k=karat: self._mark(self.rate_entries[k], self.rate_vars[k].get()))
            self.rate_vars[karat], self.rate_entries[karat] = var, entry

    def _field(self, parent, label, row, column, width=20):
        tk.Label(parent, text=label, bg=parent["bg"], fg="#555555", font=(FONT, 9, "bold")).grid(
            row=row, column=column, sticky="w", padx=4)
        var = tk.StringVar(self)
        tk.Entry(parent, textvariable=var, font=(FONT, 10), width=width, relief="solid", bd=1).grid(
            row=row + 1, column=column, sticky="ew", padx=4, ipady=3)
        return var

    def _build_sheet(self):
        sheet = tk.Frame(self.body, bg="white", highlightbackground="#e2ddd0", highlightthickness=1, padx=22, pady=18)
        sheet.pack(fill="x")
        head = tk.Frame(sheet, bg="white")
        head.pack(fill="x")
        head.columnconfigure(0, weight=1)
        profile = self.store.get_setting("store", DEFAULT_STORE)
        self.store_vars = {}
        for r, (key, font) in enumerate((("storeName", (FONT, 16, "bold")), ("storeAddress", (FONT, 10)),
                                         ("storeContact", (FONT, 10)))):
            var = tk.StringVar(self, profile[key])
            entry = tk.Entry(head, textvariable=var, font=font, relief="flat", bd=0, fg=DARK if r == 0 else "#555555",
                             highlightthickness=1, highlightbackground="white", highlightcolor=GOLD)
            entry.grid(row=r, column=0, sticky="ew", padx=(0, 20), pady=1)
            entry.bind("<FocusOut>", lambda e: self.save_store_profile())
            self.store_vars[key] = var
        meta = tk.Frame(head, bg="white")
        meta.grid(row=0, column=1, rowspan=4, sticky="ne")
        tk.Label(meta, text="TAX / GOLD INVOICE", bg="white", fg="#926c15", font=(FONT, 13, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="e", pady=(0, 4))
        self.invoice_no, self.invoice_date = tk.StringVar(self), tk.StringVar(self)
        self.payment_mode = tk.StringVar(self, PAYMENT_MODES[0])
        for r, (label, var) in enumerate((("Invoice No:", self.invoice_no), ("Date (YYYY-MM-DD):", self.invoice_date),
                                          ("Payment Mode:", self.payment_mode)), 1):
            tk.Label(meta, text=label, bg="white", font=(FONT, 9)).grid(row=r, column=0, sticky="e", padx=6, pady=2)
            if var is self.payment_mode:
                widget = ttk.Combobox(meta, textvariable=var, values=PAYMENT_MODES, state="readonly", width=20,
                                      font=(FONT, 10))
            else:
                widget = tk.Entry(meta, textvariable=var, width=22, font=(FONT, 10), relief="solid", bd=1)
            widget.grid(row=r, column=1, sticky="ew", pady=2, ipady=2)
        tk.Frame(sheet, bg=GOLD, height=2).pack(fill="x", pady=12)

        customer = tk.Frame(sheet, bg=CREAM, highlightbackground="#e8e2d2", highlightthickness=1, padx=10, pady=10)
        customer.pack(fill="x")
        for c, weight in enumerate((14, 10, 10)):
            customer.columnconfigure(c, weight=weight)
        self.cust_name = self._field(customer, "Customer Name", 0, 0)
        self.cust_phone = self._field(customer, "Mobile / Phone", 0, 1)
        self.cust_id = self._field(customer, "Civil ID / Passport (Optional)", 0, 2)

        self.items_frame = tk.Frame(sheet, bg="white")
        self.items_frame.pack(fill="x", pady=(14, 6))
        for c, (text, weight) in enumerate((("#", 0), ("Item Description / Design", 6), ("Purity", 0),
                                            ("Net Wt (g)", 2), ("Rate/g (KWD)", 2), ("Making/g (KWD)", 2),
                                            ("Stone/Extra", 2), ("Total (KWD)", 2), ("", 0))):
            self.items_frame.columnconfigure(c, weight=weight)
            tk.Label(self.items_frame, text=text, bg=DARK, fg="white", font=(FONT, 9, "bold"), padx=6, pady=6,
                     anchor="e" if text.startswith("Total") else "w").grid(row=0, column=c, sticky="ew")
        self._button(sheet, "+ Add Jewellery Item", lambda: self.add_row(), "dark").pack(anchor="w", pady=(0, 14))

        bottom = tk.Frame(sheet, bg="white")
        bottom.pack(fill="x")
        bottom.columnconfigure(0, weight=11, uniform="b")
        bottom.columnconfigure(1, weight=10, uniform="b")
        left = tk.Frame(bottom, bg="white")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 18))
        tk.Label(left, text="Terms & Remarks", bg="white", font=(FONT, 9, "bold")).pack(anchor="w")
        self.notes = tk.Text(left, height=8, width=30, wrap="word", font=(FONT, 9), relief="solid", bd=1,
                             padx=8, pady=6)
        self.notes.pack(fill="both", expand=True)

        box = tk.Frame(bottom, bg=CREAM, highlightbackground="#e6dec8", highlightthickness=1, padx=14, pady=8)
        box.grid(row=0, column=1, sticky="nsew")
        box.columnconfigure(0, weight=1)
        self.total_labels, self.deduct_vars, self.deduct_entries = {}, {}, {}
        for r, (key, label, is_input) in enumerate((
                ("totalWeight", "Total Net Gold Weight:", False), ("subGoldValue", "Gold Value Subtotal:", False),
                ("subMakingValue", "Total Making & Stone Charges:", False),
                ("oldGoldExchange", "Less: Old Gold Exchange (KWD):", True),
                ("discountAmount", "Less: Discount (KWD):", True), ("taxPercent", "VAT / Tax (%):", True),
                ("taxAmount", "VAT / Tax Amount:", False), ("grandTotal", "NET PAYABLE AMOUNT:", False))):
            font = (FONT, 13, "bold") if key == "grandTotal" else (FONT, 10)
            tk.Label(box, text=label, bg=CREAM, font=font).grid(row=r, column=0, sticky="w", pady=3)
            if is_input:
                var = tk.StringVar(self)
                entry = tk.Entry(box, textvariable=var, width=13, justify="right", font=(FONT, 10), relief="solid", bd=1)
                entry.grid(row=r, column=1, sticky="e")
                var.trace_add("write", lambda *_: self.recalculate())
                self.deduct_vars[key], self.deduct_entries[key] = var, entry
            else:
                self.total_labels[key] = tk.Label(box, bg=CREAM, font=font)
                self.total_labels[key].grid(row=r, column=1, sticky="e")
        self.warning = tk.Label(box, text="", bg=CREAM, fg="#b91c1c", font=(FONT, 9, "bold"), wraplength=400,
                                justify="left")
        self.warning.grid(row=8, column=0, columnspan=2, sticky="w")

    # ----- rates and store header -----
    @staticmethod
    def _mark(entry, text):
        try:
            parse_amount(text)
            entry.config(bg="white")
        except ValueError:
            entry.config(bg=BAD)

    def commit_rates(self):
        """Save the rate panel. On an unsaved bill, rows still using the old
        panel rate follow it; hand-typed rates and saved bills are untouched."""
        was_clean = not self.is_dirty()
        changed = {}
        for karat in KARATS:
            try:
                new = str(parse_amount(self.rate_vars[karat].get()))
            except ValueError:
                new = self.rates[karat]
            if self.rate_vars[karat].get() != new:
                self.rate_vars[karat].set(new)
            if new != self.rates[karat]:
                changed[karat] = (self.rates[karat], new)
                self.rates[karat] = new
        if not changed:
            return
        self.store.set_setting("rates", {k: float(v) for k, v in self.rates.items()})
        if self.editing is None:
            for row in self.rows:
                old, new = changed.get(row["purity"].get(), (None, None))
                try:
                    if old is not None and parse_amount(row["rate"].get()) == Decimal(old):
                        row["rate"].set(new)
                except ValueError:
                    pass
            if was_clean:
                self.clean_state = self.snapshot()

    def store_profile(self):
        return {key: var.get() for key, var in self.store_vars.items()}

    def save_store_profile(self):
        self.store.set_setting("store", self.store_profile())

    # ----- item rows -----
    def add_row(self, data=None):
        self.commit_rates()
        data = data or {}
        purity = data.get("purity") or "22K"
        rate = data.get("rate")
        values = {
            "desc": data.get("desc", ""), "purity": purity, "weight": data.get("weight", ""),
            "rate": self.rates.get(purity, "0.000") if rate is None else rate,
            "making": data.get("making", "2.500"), "stone": data.get("stone", "0.000"),
        }
        row = {key: tk.StringVar(self, value) for key, value in values.items()}
        entries = {}
        frame = self.items_frame
        entries["index"] = tk.Label(frame, bg="white", font=(FONT, 9), padx=6)
        for key, width in (("desc", 28), ("weight", 10), ("rate", 10), ("making", 10), ("stone", 10)):
            entries[key] = tk.Entry(frame, textvariable=row[key], width=width, font=(FONT, 10), relief="solid", bd=1,
                                    justify="left" if key == "desc" else "right")
            if key != "desc":
                row[key].trace_add("write", lambda *_: self.recalculate())
        entries["purity"] = ttk.Combobox(frame, textvariable=row["purity"], values=KARATS, state="readonly", width=5,
                                         font=(FONT, 10))
        entries["purity"].bind("<<ComboboxSelected>>", lambda e: self.on_purity(row))
        entries["total"] = tk.Label(frame, bg="white", font=(FONT, 10, "bold"), anchor="e", padx=6)
        entries["remove"] = self._button(frame, "✕", lambda: self.remove_row(row), "red")
        row["widgets"] = entries
        self.rows.append(row)
        self._regrid()
        self.recalculate()
        return row

    def _regrid(self):
        order = ("index", "desc", "purity", "weight", "rate", "making", "stone", "total", "remove")
        for n, row in enumerate(self.rows, 1):
            row["widgets"]["index"].config(text=str(n))
            for c, key in enumerate(order):
                row["widgets"][key].grid(row=n, column=c, sticky="ew", padx=2, pady=3,
                                         ipady=3 if key in ("desc", "weight", "rate", "making", "stone") else 0)

    def on_purity(self, row):
        self.commit_rates()
        row["rate"].set(self.rates.get(row["purity"].get(), "0.000"))

    def remove_row(self, row):
        if len(self.rows) == 1:
            self.alert("At least one item row is required on the invoice.")
            return
        self.rows.remove(row)
        for widget in row["widgets"].values():
            widget.destroy()
        self._regrid()
        self.recalculate()

    def _set_rows(self, items):
        for row in self.rows:
            for widget in row["widgets"].values():
                widget.destroy()
        self.rows = []
        for item in items or [{}]:
            self.add_row(item)

    # ----- reading and calculating the form -----
    def form_items(self):
        return [{key: row[key].get() for key in ("desc", "purity", "weight", "rate", "making", "stone")}
                for row in self.rows]

    def recalculate(self):
        if self.loading:
            return None
        bill = compute_bill(self.form_items(), *(self.deduct_vars[k].get() for k in
                                                 ("oldGoldExchange", "discountAmount", "taxPercent")))
        for row, total in zip(self.rows, bill["lines"]):
            row["widgets"]["total"].config(text=str(total))
            for key in ("weight", "rate", "making", "stone"):
                self._mark(row["widgets"][key], row[key].get())
        for key, entry in self.deduct_entries.items():
            self._mark(entry, self.deduct_vars[key].get())
        for key, label in self.total_labels.items():
            label.config(text=f"{bill[key]} {'g' if key == 'totalWeight' else 'KWD'}")
        if bill["errors"]:
            self.warning.config(text="Please correct: " + ", ".join(bill["errors"]))
        elif bill["excessCredit"]:
            self.warning.config(text=f"Old gold + discount are {bill['excessCredit']} KWD more than the bill value.")
        else:
            self.warning.config(text="")
        return bill

    def form_record(self):
        return {
            "invoiceNo": self.invoice_no.get().strip(),
            "invoiceDate": self.invoice_date.get().strip(),
            "paymentMode": self.payment_mode.get(),
            "custName": self.cust_name.get().strip() or WALK_IN,
            "custPhone": self.cust_phone.get().strip(),
            "custId": self.cust_id.get().strip(),
            **{key: var.get().strip() for key, var in self.deduct_vars.items()},
            "invoiceNotes": self.notes.get("1.0", "end-1c"),
            "items": self.form_items(),
        }

    def snapshot(self):
        return json.dumps(self.form_record(), sort_keys=True)

    def is_dirty(self):
        return self.clean_state is not None and self.snapshot() != self.clean_state

    def ok_to_discard(self):
        return not self.is_dirty() or self.ask("This bill has changes that are not saved. Discard them?")

    def _fill(self, record):
        self.loading = True
        try:
            self.invoice_no.set(record["invoiceNo"])
            self.invoice_date.set(record["invoiceDate"])
            self.payment_mode.set(record["paymentMode"] or PAYMENT_MODES[0])
            self.cust_name.set("" if record["custName"] == WALK_IN else record["custName"])
            self.cust_phone.set(record["custPhone"])
            self.cust_id.set(record["custId"])
            self.deduct_vars["oldGoldExchange"].set(record["oldGoldExchange"] or "0.000")
            self.deduct_vars["discountAmount"].set(record["discountAmount"] or "0.000")
            self.deduct_vars["taxPercent"].set(record["taxPercent"] or "0")
            self.notes.delete("1.0", "end")
            self.notes.insert("1.0", record["invoiceNotes"])
            self._set_rows(record["items"])
        finally:
            self.loading = False
        return self.recalculate()

    def _blank_bill(self):
        self.editing = None
        self._fill({
            "invoiceNo": next_invoice_number(self.store.numbers()), "invoiceDate": date.today().isoformat(),
            "paymentMode": PAYMENT_MODES[0], "custName": "", "custPhone": "", "custId": "", "oldGoldExchange": "",
            "discountAmount": "", "taxPercent": "", "invoiceNotes": DEFAULT_NOTES, "items": [],
        })
        self.clean_state = self.snapshot()

    # ----- top bar actions -----
    def new_bill(self):
        if not self.ok_to_discard():
            return
        self.commit_rates()
        self._blank_bill()
        self.canvas.yview_moveto(0)
        self.toast(f"Started new invoice {self.invoice_no.get()}.")

    def load_sample(self):
        if not self.ok_to_discard():
            return
        self.commit_rates()
        self._blank_bill()
        record = self.form_record()
        record.update(custName="Fatima Al-Sabah", custPhone="+965 9912 3456", custId="290051200456",
                      oldGoldExchange="120.000", discountAmount="15.000", taxPercent="0", items=[
                          {"desc": "22K Bridal Heritage Necklace Set", "purity": "22K", "weight": "34.500",
                           "making": "3.200", "stone": "18.000"},
                          {"desc": "21K Filigree Gold Bangles (Pair)", "purity": "21K", "weight": "18.250",
                           "making": "2.500", "stone": "0.000"},
                          {"desc": "24K Swiss Gold Bar (10g Sealed)", "purity": "24K", "weight": "10.000",
                           "making": "0.800", "stone": "0.000"}])
        self._fill(record)

    def save_bill(self, silent=False):
        """Returns the saved record, or None if it was not saved."""
        self.commit_rates()
        self.save_store_profile()
        if not self.invoice_no.get().strip():
            self.invoice_no.set(next_invoice_number(self.store.numbers()))
        bill = self.recalculate()
        problems = list(bill["errors"])
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", self.invoice_date.get().strip()):
                raise ValueError
            date.fromisoformat(self.invoice_date.get().strip())
        except ValueError:
            problems.append("Date (use YYYY-MM-DD)")
        if problems:
            self.alert("The bill was not saved. Please correct:\n\n- " + "\n- ".join(problems))
            return None
        if sum(bill["lines"]) == 0:
            self.alert("The bill was not saved: it has no item with a weight or charge yet.")
            return None
        number = self.invoice_no.get().strip()
        if number != self.editing and self.store.get(number) and not self.ask(
                f"Invoice {number} already exists. Replace it with this bill?\n\n"
                "Choose No to keep the old bill, then use a different invoice number."):
            return None
        if bill["excessCredit"] and not self.ask(
                f"Old gold + discount are {bill['excessCredit']} KWD more than the bill value, "
                "so the net payable is 0.000 KWD.\n\nSave anyway?"):
            return None
        for row in self.rows:
            for key in ("weight", "rate", "making", "stone"):
                row[key].set(str(parse_amount(row[key].get())))
        for key in ("oldGoldExchange", "discountAmount"):
            self.deduct_vars[key].set(str(parse_amount(self.deduct_vars[key].get())))
        record = self.form_record()
        record.update({key: str(bill[key]) for key in TOTAL_KEYS}, savedAt=utc_stamp())
        self.store.save(record)
        self.editing = number
        self.clean_state = self.snapshot()
        self._refresh_history()
        if not silent:
            self.toast(f"Saved invoice {number} ({record['grandTotal']} KWD) offline.")
        return record

    def save_and_print(self):
        record = self.save_bill(silent=True)
        if record is None:
            return None
        folder = self.store.folder / "Invoices PDF"
        folder.mkdir(exist_ok=True)
        stem = re.sub(r'[^\w .-]', "_", record["invoiceNo"]).strip(" .") or "invoice"
        path = folder / f"Invoice {stem}.pdf"
        try:
            export_pdf(record, self.store_profile(), path)
        except PermissionError:  # the previous copy is still open in the PDF viewer
            path = folder / f"Invoice {stem} {datetime.now():%H%M%S}.pdf"
            export_pdf(record, self.store_profile(), path)
        self.toast(f"Saved {record['invoiceNo']}. Print it from the PDF window (Ctrl+P).")
        try:
            self.open_file(path)
        except OSError:
            self.alert(f"The bill is saved, but no PDF viewer could be opened.\n\nThe invoice PDF is here:\n{path}")
        return path

    def open_file(self, path):
        os.startfile(path)

    # ----- history -----
    def toggle_history(self):
        if self.history_panel.winfo_manager():
            self.history_panel.pack_forget()
        else:
            self._refresh_history()
            self.history_panel.pack(fill="x", pady=(0, 12), before=self.rate_panel)
            self.canvas.yview_moveto(0)

    def _refresh_history(self):
        history = self.store.history()
        self.history_button.config(text=f"Saved Bills ({len(history)})")
        query = self.search.get().lower().strip()
        self.tree.delete(*self.tree.get_children())
        self.tree_numbers = {}
        for inv in history:
            if any(query in inv.get(k, "").lower() for k in ("invoiceNo", "custName", "custPhone")):
                item = self.tree.insert("", "end")
                for column, value in zip(self.tree["columns"], (
                        inv["invoiceNo"], inv["invoiceDate"] or "-", inv["custName"], inv["custPhone"] or "-",
                        str(len(inv["items"])), inv["totalWeight"], inv["grandTotal"])):
                    self.tree.set(item, column, value)
                self.tree_numbers[item] = inv["invoiceNo"]
        self.history_note.config(text="" if self.tree_numbers else "No saved invoices found.")

    def _selected(self):
        selection = self.tree.selection()
        if not selection:
            self.alert("Select a bill in the list first.")
            return None
        return self.tree_numbers[selection[0]]

    def load_selected(self):
        number = self._selected()
        if number:
            self.load_invoice(number)

    def load_invoice(self, number):
        record = self.store.get(number)
        if record is None or not self.ok_to_discard():
            return
        bill = self._fill(record)
        self.editing = number
        self.clean_state = self.snapshot()
        if self.history_panel.winfo_manager():
            self.history_panel.pack_forget()
        self.canvas.yview_moveto(0)
        if str(bill["grandTotal"]) != record["grandTotal"]:
            self.alert(f"Invoice {number} was saved with a total of {record['grandTotal']} KWD.\n"
                       f"Exact recalculation gives {bill['grandTotal']} KWD.\n\n"
                       "The saved bill changes only if you save or print it again.")
        self.toast(f"Loaded invoice {number} for viewing/reprinting.")

    def delete_selected(self):
        number = self._selected()
        if not number or not self.ask(f"Delete saved invoice {number} from offline history?"):
            return
        self.store.delete(number)
        self._forget_editing(lambda n: n == number)
        self._refresh_history()
        self.toast(f"Deleted invoice {number}.")

    def clear_history(self):
        if not self.ask("Are you sure you want to delete ALL saved invoices from this PC?\n\n"
                        "This cannot be undone. Use Backup JSON first if you may need them."):
            return
        self.store.clear()
        self._forget_editing(lambda n: True)
        self._refresh_history()
        self.toast("All saved invoice history cleared.")

    def _forget_editing(self, matches):
        if self.editing is not None and matches(self.editing):
            self.editing = None
            self.clean_state = ""  # the bill on screen is now unsaved

    # ----- export / restore -----
    def _export(self, filename, kind, extension, writer):
        history = self.store.history()
        if not history:
            self.alert("No saved invoices to export yet. Save at least one bill first.")
            return
        path = filedialog.asksaveasfilename(parent=self, initialfile=f"{filename}_{date.today().isoformat()}{extension}",
                                            defaultextension=extension, filetypes=[(kind, f"*{extension}")])
        if not path:
            return
        try:
            writer(history, path)
        except OSError as error:
            self.alert(f"The file could not be written. If it is open in Excel, close it and try again.\n\n{error}")
            return
        self.toast(f"Exported {len(history)} invoice(s) to {Path(path).name}.")

    def on_export_csv(self):
        self._export("Gold_Invoices_Export", "CSV file", ".csv", export_csv)

    def on_export_xlsx(self):
        self._export("Gold_Invoices_Export", "Excel workbook", ".xlsx", export_xlsx)

    def on_export_json(self):
        self.commit_rates()
        self._export("Gold_Billing_Backup", "JSON backup", ".json",
                     lambda history, path: export_json(history, self.store_profile(), self.rates, path))

    def on_import_json(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("JSON backup", "*.json"), ("All files", "*.*")])
        if path:
            self.import_backup(path)

    def import_backup(self, path):
        try:
            invoices, payload = read_backup(path)
        except (OSError, ValueError, RecursionError):
            self.alert("Could not read this file. Please select a valid Gold Billing JSON backup.")
            return
        restored, kept, skipped = self.store.merge(invoices)
        self._refresh_history()
        rates, profile = payload.get("rates"), payload.get("storeProfile")
        if (isinstance(rates, dict) or isinstance(profile, dict)) and self.ask(
                "The bills are restored.\n\nAlso restore the gold rates and store name/address from this backup?"):
            for key, var in self.store_vars.items():
                if isinstance(profile, dict) and isinstance(profile.get(key), str):
                    var.set(profile[key])
            self.save_store_profile()
            for karat in KARATS:
                if isinstance(rates, dict) and karat in rates:
                    self.rate_vars[karat].set(_text(rates[karat]))
            self.commit_rates()
        if self.editing is None and not self.is_dirty():
            self._blank_bill()  # the next free number may have changed
        message = f"Restored {restored} invoice(s) from backup."
        if kept:
            message += f" Kept {kept} newer bill(s) already on this PC."
        if skipped:
            message += f" Skipped {skipped} unreadable entry(ies)."
        self.toast(message)

    def on_close(self):
        if self.ok_to_discard():
            self.commit_rates()
            self.save_store_profile()
            self.destroy()


def self_test(folder):
    """`--self-test <folder>`: exercise every feature in a scratch folder.
    Used to prove that the packaged .exe contains everything it needs."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    result = {"ok": False}
    try:
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            app = BillingApp(Store(temp))
            app.ask = lambda text: True
            app.alert = lambda text: (_ for _ in ()).throw(RuntimeError(text))
            app.open_file = lambda path: None
            app.load_sample()
            app.cust_name.set("فاطمة الصباح")
            pdf = app.save_and_print()
            app.update()
            (folder / "invoice.pdf").write_bytes(Path(pdf).read_bytes())
            history = app.store.history()
            export_csv(history, folder / "export.csv")
            export_xlsx(history, folder / "export.xlsx")
            export_json(history, app.store_profile(), app.rates, folder / "backup.json")
            app.clear_history()
            app.import_backup(folder / "backup.json")
            result = {"ok": len(app.store.history()) == 1, "grandTotal": history[0]["grandTotal"],
                      "frozen": bool(getattr(sys, "frozen", False))}
            app.destroy()
    except Exception:
        result["error"] = traceback.format_exc()
    (folder / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0 if result["ok"] else 1


def main():
    try:  # sharp text on high-resolution Windows screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (ImportError, AttributeError, OSError):
        pass
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        sys.exit(self_test(sys.argv[2]))
    try:
        app = BillingApp()
    except (OSError, sqlite3.Error) as error:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Gold Jewellery Billing",
                             f"The billing data could not be opened:\n{data_dir()}\n\n{error}")
        sys.exit(1)
    app.mainloop()


if __name__ == "__main__":
    main()
