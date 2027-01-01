"""
AI-Assisted Invoice PDF Generator  -  version 1.0.0
====================================================
A small educational desktop application that turns manually entered details
into a PDF invoice. Prepared as an ICAI AICA Level 2 capstone project.

"AI-assisted" describes how this program was DEVELOPED. The program itself
contains no AI model and makes no internet connection. Every figure comes from
fixed decimal arithmetic.

The file has four parts:
    1. Calculations   (no screen or PDF code)
    2. Validation
    3. PDF creation   (ReportLab)
    4. Screen         (Tkinter)

Requires:  Python 3.13 and ReportLab   ->   python -m pip install reportlab
Run with:  python InvoicePDFGenerator_v1_0_0.py
"""

import io
import os
import re
import sys
import tkinter as tk
import tkinter.font as tkfont
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from tkinter import filedialog, messagebox, ttk
from xml.sax.saxutils import escape

try:
    from PIL import Image as PILImage
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import (Image, KeepTogether, Paragraph,
                                    SimpleDocTemplate, Spacer, Table,
                                    TableStyle)
except ImportError:
    _root = tk.Tk()
    _root.withdraw()
    messagebox.showerror(
        "ReportLab is not installed",
        "This application needs the ReportLab library.\n\n"
        "Open Command Prompt and run:\n\npython -m pip install reportlab")
    sys.exit(1)

APP_NAME = "AI-Assisted Invoice PDF Generator"
APP_VERSION = "1.0.0"

MODE_INTRA = "Intra-state (CGST + SGST)"
MODE_INTER = "Inter-state (IGST)"
MODE_NONE = "No Tax"
TAX_MODES = (MODE_INTRA, MODE_INTER, MODE_NONE)

GST_RATES = ("0", "0.25", "1.5", "3", "5", "12", "18", "28", "40")
COMMON_UNITS = ("Nos", "Kg", "Ltr", "Mtr", "Box", "Set", "Hrs", "Job")


# =========================================================================
# 1. CALCULATIONS
# =========================================================================

PAISA = Decimal("0.01")
ZERO = Decimal("0.00")


def round_money(value):
    """Round to two decimals; exactly half a paisa is rounded up."""
    return value.quantize(PAISA, rounding=ROUND_HALF_UP)


def calculate_line(item, tax_mode, use_discount):
    """Return the amounts for one invoice item."""
    gross = round_money(item["qty"] * item["rate"])
    percent = item["discount"] if use_discount else ZERO
    discount = round_money(gross * percent / 100)
    taxable = gross - discount

    cgst = sgst = igst = ZERO
    if tax_mode == MODE_INTRA:
        # Each tax is half the GST rate and is rounded separately.
        cgst = sgst = round_money(taxable * item["gst"] / 200)
    elif tax_mode == MODE_INTER:
        igst = round_money(taxable * item["gst"] / 100)

    return {"gross": gross, "discount": discount, "taxable": taxable,
            "cgst": cgst, "sgst": sgst, "igst": igst,
            "total": taxable + cgst + sgst + igst}


def calculate_invoice(items, tax_mode, use_discount):
    """Return (list of line amounts, dictionary of invoice totals)."""
    lines = [calculate_line(item, tax_mode, use_discount) for item in items]
    keys = ("gross", "discount", "taxable", "cgst", "sgst", "igst", "total")
    return lines, {key: sum((line[key] for line in lines), ZERO)
                   for key in keys}


def format_indian(value):
    """1234567.5 -> 12,34,567.50"""
    whole, paise = f"{round_money(value):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(groups + [tail]) + "." + paise


def format_plain(value):
    """Remove unnecessary zeros: 2.500 -> 2.5 and 10.00 -> 10"""
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


_ONES = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve "
         "Thirteen Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen").split()
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy",
         "Eighty", "Ninety")


def number_to_words(number):
    """Whole number in words using the Indian system (lakh, crore)."""
    if number < 20:
        return _ONES[number]
    if number < 100:
        tens, rest = divmod(number, 10)
        return _TENS[tens] + (" " + _ONES[rest] if rest else "")
    for size, name in ((10_000_000, "Crore"), (100_000, "Lakh"),
                       (1_000, "Thousand"), (100, "Hundred")):
        if number >= size:
            count, rest = divmod(number, size)
            words = number_to_words(count) + " " + name
            return words + (" " + number_to_words(rest) if rest else "")


def amount_in_words(value):
    """118.50 -> Rupees One Hundred Eighteen and Fifty Paise Only"""
    rupees, paise = divmod(int(round_money(value) * 100), 100)
    words = "Rupees " + number_to_words(rupees)
    if paise:
        words += " and " + number_to_words(paise) + " Paise"
    return words + " Only"


# =========================================================================
# 2. VALIDATION
# =========================================================================

class InputError(Exception):
    """An entry that the user needs to correct."""


def check_text(value, label, required=False, max_length=100):
    value = value.strip()
    if required and not value:
        raise InputError(f"{label} is required.")
    if len(value) > max_length:
        raise InputError(f"{label} is too long (maximum {max_length} characters).")
    try:
        value.encode("cp1252")
    except UnicodeEncodeError as error:
        bad = value[error.start]
        raise InputError(f"{label} contains the character '{bad}', which the "
                         "PDF font cannot print. Please use English "
                         "characters (for example, Rs. for rupees).") from None
    return value


def check_number(value, label, max_decimals, minimum=None, above_zero=False,
                 maximum=Decimal("99999999")):
    """Convert typed text to Decimal. Commas are allowed."""
    text = value.strip().replace(",", "")
    if not text:
        raise InputError(f"{label} is required.")
    if not re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", text):
        raise InputError(f"{label} must be a number.")
    number = Decimal(text)
    if above_zero and number <= 0:
        raise InputError(f"{label} must be more than zero.")
    if minimum is not None and number < minimum:
        raise InputError(f"{label} cannot be less than {minimum}.")
    if number > maximum:
        raise InputError(f"{label} cannot be more than {maximum}.")
    if "." in text and len(text.split(".")[1]) > max_decimals:
        raise InputError(f"{label} can have at most {max_decimals} decimals.")
    return number


def check_gstin(value, label):
    """Optional. Checks the length and characters only, not genuineness."""
    value = value.strip().upper()
    if value and not re.fullmatch(r"[0-9A-Z]{15}", value):
        raise InputError(f"{label} must have exactly 15 letters and digits, "
                         "or be left blank.")
    return value


def check_address(value, label):
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    if len(lines) > 6:
        raise InputError(f"{label} can have at most 6 lines.")
    return check_text("\n".join(lines), label, required=True, max_length=300)


def check_date(value):
    try:
        return datetime.strptime(value.strip(), "%d-%m-%Y").strftime("%d-%m-%Y")
    except ValueError:
        raise InputError("Invoice date must be a valid date in DD-MM-YYYY "
                         "format.") from None


def check_image(path, label):
    if not path:
        raise InputError(f"{label} is ticked, but no image has been chosen.")
    try:
        with PILImage.open(path) as picture:
            if picture.format not in ("PNG", "JPEG"):
                raise InputError(f"{label} must be a PNG or JPG image.")
            picture.load()
    except OSError:
        raise InputError(f"{label} could not be opened:\n{path}") from None
    return path


def build_item(desc, hsn, qty, unit, rate, discount, gst):
    """Validate one item. All arguments are text as typed by the user."""
    desc = check_text(desc, "Item description", required=True, max_length=300)
    hsn = hsn.strip()
    if hsn and not re.fullmatch(r"[0-9]{2,8}", hsn):
        raise InputError("HSN/SAC must be 2 to 8 digits, or be left blank.")
    gst = gst.strip()
    if gst not in GST_RATES:
        raise InputError("Please select a GST rate from the list.")
    return {
        "desc": desc,
        "hsn": hsn,
        "qty": check_number(qty, "Quantity", 3, above_zero=True,
                            maximum=Decimal("999999")),
        "unit": check_text(unit, "Unit", max_length=10),
        "rate": check_number(rate, "Rate per unit", 2, minimum=0),
        "discount": check_number(discount.strip() or "0", "Discount %", 2,
                                 minimum=0, maximum=100),
        "gst": Decimal(gst),
    }


# =========================================================================
# 3. PDF CREATION
# =========================================================================

NAVY = colors.HexColor("#1F3A5F")
PALE = colors.HexColor("#EEF2F7")
GREY = colors.HexColor("#9AA5B1")

NORMAL = ParagraphStyle("normal", fontName="Helvetica", fontSize=9, leading=12)
SMALL = ParagraphStyle("small", parent=NORMAL, fontSize=8, leading=10)
RIGHT = ParagraphStyle("right", parent=NORMAL, alignment=TA_RIGHT)
TITLE = ParagraphStyle("title", parent=NORMAL, fontName="Helvetica-Bold",
                       fontSize=16, leading=20, alignment=TA_RIGHT,
                       textColor=NAVY)
HEAD = ParagraphStyle("head", parent=SMALL, fontName="Helvetica-Bold",
                      alignment=TA_CENTER, textColor=colors.white)


def safe(text):
    """Make typed text safe for ReportLab and keep line breaks."""
    return escape(text).replace("\n", "<br/>")


def fitted_image(path, max_width, max_height):
    with PILImage.open(path) as picture:
        width, height = picture.size
    scale = min(max_width / width, max_height / height)
    image = Image(path, width * scale, height * scale)
    image.hAlign = "LEFT"
    return image


def party_text(heading, name, address, gstin):
    text = (f'<font color="#1F3A5F"><b>{heading}</b></font><br/>'
            f"<b>{safe(name)}</b><br/>{safe(address)}")
    if gstin:
        text += f"<br/>GSTIN: {safe(gstin)}"
    return Paragraph(text, NORMAL)


def item_table_columns(inv, lines, totals):
    """Return the item table as columns: (heading, cells, total, alignment)."""
    items, show, mode = inv["items"], inv["show"], inv["tax_mode"]
    money = lambda key: [format_indian(line[key]) for line in lines]

    cols = [("No.", [str(n) for n in range(1, len(items) + 1)], "", "CENTER"),
            ("Description", [item["desc"] for item in items], "Total", "LEFT"),
            ("HSN/SAC", [item["hsn"] or "-" for item in items], "", "CENTER"),
            ("Qty", [format_plain(item["qty"]) for item in items], "", "RIGHT")]
    if show["unit"]:
        cols.append(("Unit", [i["unit"] or "-" for i in items], "", "CENTER"))
    cols.append(("Rate", [format_indian(i["rate"]) for i in items], "", "RIGHT"))
    if show["discount"]:
        cols.append(("Disc %", [format_plain(i["discount"]) for i in items],
                     "", "RIGHT"))
    cols.append(("Taxable value", money("taxable"),
                 format_indian(totals["taxable"]), "RIGHT"))
    if mode != MODE_NONE:
        cols.append(("GST %", [format_plain(i["gst"]) for i in items], "",
                     "RIGHT"))
        keys = ("cgst", "sgst") if mode == MODE_INTRA else ("igst",)
        for key in keys:
            cols.append((key.upper(), money(key), format_indian(totals[key]),
                         "RIGHT"))
        cols.append(("Amount", money("total"), format_indian(totals["total"]),
                     "RIGHT"))
    return cols


def column_widths(cols, available):
    """Fit each column to its contents; Description receives the rest."""
    widths = []
    for heading, cells, total, _ in cols:
        longest_word = max(heading.split(), key=len)
        needed = [stringWidth(longest_word, "Helvetica-Bold", 8),
                  stringWidth(total, "Helvetica-Bold", 8)]
        if heading != "Description":
            needed += [stringWidth(cell, "Helvetica", 8) for cell in cells]
        widths.append(max(needed) + 9)
    widths[1] = 0
    widths[1] = available - sum(widths)
    return widths


def create_pdf(inv):
    """Build the invoice and return the finished PDF as bytes."""
    show, mode = inv["show"], inv["tax_mode"]
    lines, totals = calculate_invoice(inv["items"], mode, show["discount"])
    cols = item_table_columns(inv, lines, totals)

    # Portrait is used unless the description column would become too narrow.
    margin = 36
    page = A4
    if column_widths(cols, page[0] - 2 * margin)[1] < 110:
        page = landscape(A4)
    width = page[0] - 2 * margin
    widths = column_widths(cols, width)

    story = []

    # --- Heading, with the optional logo on the left
    title = "INVOICE" if mode == MODE_NONE else "TAX INVOICE"
    logo = fitted_image(inv["logo"], 150, 60) if show["logo"] else ""
    top = Table([[logo, Paragraph(title, TITLE)]],
                colWidths=[width * 0.5, width * 0.5])
    top.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LINEBELOW", (0, 0), (-1, -1), 1.5, NAVY)]))
    story += [top, Spacer(1, 8)]

    # --- Seller, customer and invoice particulars
    particulars = (f"<b>Invoice No.:</b> {safe(inv['number'])}<br/>"
                   f"<b>Invoice Date:</b> {inv['date']}")
    if inv["place"]:
        particulars += f"<br/><b>Place of Supply:</b> {safe(inv['place'])}"
    parties = Table([[
        party_text("SELLER", inv["seller_name"], inv["seller_address"],
                   inv["seller_gstin"]),
        party_text("CUSTOMER", inv["customer_name"], inv["customer_address"],
                   inv["customer_gstin"]),
        Paragraph(particulars, NORMAL)]],
        colWidths=[width * 0.35, width * 0.35, width * 0.30])
    parties.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOX", (0, 0), (-1, -1), 0.5, GREY),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, GREY),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story += [parties, Spacer(1, 10)]

    # --- Items
    data = [[Paragraph(col[0], HEAD) for col in cols]]
    for row in range(len(inv["items"])):
        cells = [col[1][row] for col in cols]
        cells[1] = Paragraph(safe(cells[1]), SMALL)
        data.append(cells)
    data.append([col[2] for col in cols])
    style = [("FONT", (0, 1), (-1, -2), "Helvetica", 8),
             ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 8),
             ("BACKGROUND", (0, 0), (-1, 0), NAVY),
             ("BACKGROUND", (0, -1), (-1, -1), PALE),
             ("GRID", (0, 0), (-1, -1), 0.5, GREY),
             ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
             ("VALIGN", (0, 1), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (-1, -1), 4),
             ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    for index, col in enumerate(cols):
        style.append(("ALIGN", (index, 1), (index, -1), col[3]))
    story += [Table(data, colWidths=widths, repeatRows=1,
                    style=TableStyle(style)), Spacer(1, 10)]

    # --- Totals
    rows = []
    if show["discount"]:
        rows += [("Gross value", totals["gross"]),
                 ("Less: Discount", totals["discount"])]
    rows.append(("Total taxable value", totals["taxable"]))
    if mode == MODE_INTRA:
        rows += [("Total CGST", totals["cgst"]), ("Total SGST", totals["sgst"])]
    elif mode == MODE_INTER:
        rows.append(("Total IGST", totals["igst"]))
    rows.append(("Invoice total (Rs.)", totals["total"]))
    summary = Table([[label, format_indian(value)] for label, value in rows],
                    colWidths=[130, 100])
    summary.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -2), "Helvetica", 9),
        ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 10),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, -1), (-1, -1), 1, NAVY),
        ("BACKGROUND", (0, -1), (-1, -1), PALE)]))

    left = []
    if show["words"]:
        left.append(Paragraph("<b>Amount in words</b><br/>"
                              + amount_in_words(totals["total"]), NORMAL))
        left.append(Spacer(1, 8))
    if show["bank"]:
        bank = inv["bank"]
        left.append(Paragraph(
            "<b>Bank details</b><br/>"
            f"Account name: {safe(bank['name'])}<br/>"
            f"Bank: {safe(bank['bank'])}<br/>"
            f"Account no.: {safe(bank['account'])}<br/>"
            f"IFSC: {safe(bank['ifsc'])}", NORMAL))
    closing = Table([[left, summary]], colWidths=[width - 236, 236])
    closing.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, 0), 0),
        ("RIGHTPADDING", (1, 0), (1, 0), 0)]))

    # --- Signature area
    if show["signature"]:
        signature = fitted_image(inv["signature"], 130, 45)
    else:
        signature = Spacer(1, 40)
    sign = Table([[Paragraph(f"For <b>{safe(inv['seller_name'])}</b>", RIGHT)],
                  [signature],
                  [Paragraph("Authorised Signatory", RIGHT)]],
                 colWidths=[width * 0.5], hAlign="RIGHT")
    sign.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(KeepTogether([closing, Spacer(1, 14), sign]))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#5B6672"))
        canvas.drawString(margin, 22, f"Created with {APP_NAME} "
                                      "(educational project)")
        canvas.drawRightString(page[0] - margin, 22, f"Page {document.page}")
        canvas.restoreState()

    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=page, leftMargin=margin,
                      rightMargin=margin, topMargin=32, bottomMargin=40,
                      title=f"Invoice {inv['number']}",
                      author=inv["seller_name"]).build(
        story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def save_pdf(inv, path):
    """Create the PDF fully in memory first, then write it to disk."""
    content = create_pdf(inv)
    with open(path, "wb") as file:
        file.write(content)


# =========================================================================
# 4. SCREEN
# =========================================================================

OPTIONS = (("logo", "Logo"), ("words", "Amount in words"),
           ("discount", "Discount"), ("unit", "Unit of measure"),
           ("bank", "Bank details"), ("signature", "Signature image"))


class InvoiceApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME}  v{APP_VERSION}")
        self.items = []
        self.images = {"logo": "", "signature": ""}
        self.option_vars = {key: tk.BooleanVar(value=False)
                            for key, _ in OPTIONS}

        style = ttk.Style(self)
        line_height = tkfont.nametofont("TkDefaultFont").metrics("linespace")
        style.configure("Treeview", rowheight=line_height + 8)
        style.configure("Total.TLabel", font=("TkDefaultFont", 11, "bold"))

        outer = ttk.Frame(self, padding=8)
        outer.pack(fill="both", expand=True)
        self._build_buttons(outer)      # packed first so it is always visible
        self._build_details(outer)
        self._build_options(outer)
        self._build_items(outer)

        self.set_defaults()
        self.update_idletasks()
        self.minsize(min(self.winfo_reqwidth(), self.winfo_screenwidth()), 560)
        self.protocol("WM_DELETE_WINDOW", self.exit_app)

    # --- Building the window ---------------------------------------------

    def _field(self, parent, row, label, width=30):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="nw",
                                           padx=(0, 6), pady=2)
        entry = ttk.Entry(parent, width=width)
        entry.grid(row=row, column=1, sticky="ew", pady=2)
        parent.columnconfigure(1, weight=1)
        return entry

    def _party(self, parent, heading):
        frame = ttk.LabelFrame(parent, text=heading, padding=6)
        name = self._field(frame, 0, "Name *")
        ttk.Label(frame, text="Address *").grid(row=1, column=0, sticky="nw")
        address = tk.Text(frame, width=30, height=3, font="TkTextFont",
                          relief="solid", borderwidth=1)
        address.grid(row=1, column=1, sticky="ew", pady=2)
        # Tab should move to the next field, not insert a tab character.
        address.bind("<Tab>", self._next_field)
        gstin = self._field(frame, 2, "GSTIN")
        return frame, name, address, gstin

    @staticmethod
    def _next_field(event):
        event.widget.tk_focusNext().focus_set()
        return "break"

    def _build_details(self, outer):
        area = ttk.Frame(outer)
        area.pack(fill="x")
        area.columnconfigure((0, 1, 2), weight=1, uniform="details")
        frame, self.seller_name, self.seller_address, self.seller_gstin = \
            self._party(area, "Seller")
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        frame, self.customer_name, self.customer_address, self.customer_gstin = \
            self._party(area, "Customer")
        frame.grid(row=0, column=1, sticky="nsew", padx=(0, 6))

        frame = ttk.LabelFrame(area, text="Invoice", padding=6)
        frame.grid(row=0, column=2, sticky="nsew")
        self.number = self._field(frame, 0, "Invoice no. *")
        self.date = self._field(frame, 1, "Date (DD-MM-YYYY) *")
        self.place = self._field(frame, 2, "Place of supply")
        ttk.Label(frame, text="Tax treatment *").grid(row=3, column=0,
                                                      sticky="w")
        self.tax_mode = ttk.Combobox(frame, values=TAX_MODES, state="readonly")
        self.tax_mode.grid(row=3, column=1, sticky="ew", pady=2)
        self.tax_mode.bind("<<ComboboxSelected>>", lambda e: self.refresh())

    def _build_options(self, outer):
        frame = ttk.LabelFrame(outer, text="Optional fields", padding=6)
        frame.pack(fill="x", pady=(6, 0))
        ticks = ttk.Frame(frame)
        ticks.pack(fill="x")
        for key, label in OPTIONS:
            ttk.Checkbutton(ticks, text=label, variable=self.option_vars[key],
                            command=self.refresh).pack(side="left", padx=(0, 16))

        # These rows are shown only when their option is ticked.
        self.image_rows, self.image_labels = {}, {}
        self.image_area = ttk.Frame(frame)
        for key, label in (("logo", "Logo"), ("signature", "Signature")):
            row = ttk.Frame(self.image_area)
            ttk.Button(row, text=f"Choose {label}...",
                       command=lambda k=key: self.choose_image(k)
                       ).pack(side="left")
            self.image_labels[key] = ttk.Label(row)
            self.image_labels[key].pack(side="left", padx=(6, 24))
            self.image_rows[key] = row

        self.bank_row = ttk.Frame(frame)
        self.bank = {}
        for key, label, width in (("name", "Account name", 24),
                                  ("bank", "Bank", 20),
                                  ("account", "Account no.", 20),
                                  ("ifsc", "IFSC", 14)):
            ttk.Label(self.bank_row, text=label).pack(side="left", padx=(0, 4))
            self.bank[key] = ttk.Entry(self.bank_row, width=width)
            self.bank[key].pack(side="left", padx=(0, 12))

    def _build_items(self, outer):
        frame = ttk.LabelFrame(outer, text="Invoice items", padding=6)
        frame.pack(fill="both", expand=True, pady=(6, 0))

        entry_row = ttk.Frame(frame)
        entry_row.pack(fill="x")
        entry_row.columnconfigure(0, weight=1)
        self.entry, self.entry_labels = {}, {}
        fields = (("desc", "Description *", 34), ("hsn", "HSN/SAC", 10),
                  ("qty", "Quantity *", 9), ("unit", "Unit", 7),
                  ("rate", "Rate per unit *", 13), ("discount", "Disc %", 7),
                  ("gst", "GST % *", 6))
        for column, (key, label, width) in enumerate(fields):
            self.entry_labels[key] = ttk.Label(entry_row, text=label)
            self.entry_labels[key].grid(row=0, column=column, sticky="w", padx=2)
            if key == "unit":
                widget = ttk.Combobox(entry_row, values=COMMON_UNITS, width=width)
            elif key == "gst":
                widget = ttk.Combobox(entry_row, values=GST_RATES, width=width,
                                      state="readonly")
            else:
                widget = ttk.Entry(entry_row, width=width)
            widget.grid(row=1, column=column, sticky="ew", padx=2)
            widget.bind("<Return>", lambda e: self.add_item())
            self.entry[key] = widget
        ttk.Button(entry_row, text="Add Item", command=self.add_item).grid(
            row=1, column=len(fields), padx=(8, 2))
        ttk.Button(entry_row, text="Remove Item", command=self.remove_item).grid(
            row=1, column=len(fields) + 1, padx=2)

        holder = ttk.Frame(frame)
        holder.pack(fill="both", expand=True, pady=(6, 0))
        columns = (("no", "No.", 40), ("desc", "Description", 240),
                   ("hsn", "HSN/SAC", 90), ("qty", "Qty", 70),
                   ("unit", "Unit", 60), ("rate", "Rate", 95),
                   ("discount", "Disc %", 60), ("taxable", "Taxable", 105),
                   ("gst", "GST %", 60), ("cgst", "CGST", 90),
                   ("sgst", "SGST", 90), ("igst", "IGST", 90),
                   ("total", "Amount", 110))
        self.table = ttk.Treeview(holder, columns=[c[0] for c in columns],
                                  show="headings", height=6)
        for key, label, width in columns:
            left = key in ("desc", "hsn", "unit")
            self.table.heading(key, text=label, anchor="w" if left else "e")
            self.table.column(key, width=width, minwidth=40,
                              anchor="w" if left else "e",
                              stretch=key == "desc")
        bar = ttk.Scrollbar(holder, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<Delete>", lambda e: self.remove_item())
        self.table.bind("<Configure>", lambda e: self.fit_table())

    def fit_table(self):
        """Give Description the width left over by the visible columns."""
        available = self.table.winfo_width() - 4
        others = sum(self.table.column(key, "width")
                     for key in self.table["displaycolumns"] if key != "desc")
        if available > 1:
            self.table.column("desc", width=max(120, available - others))

    def _build_buttons(self, outer):
        row = ttk.Frame(outer)
        row.pack(side="bottom", fill="x", pady=(8, 0))
        for text, command in (("Generate PDF", self.generate_pdf),
                              ("Reset Invoice", self.reset),
                              ("Exit", self.exit_app)):
            ttk.Button(row, text=text, command=command).pack(
                side="left", padx=(0, 8), ipadx=8, ipady=4)
        self.grand_total = ttk.Label(row, style="Total.TLabel")
        self.grand_total.pack(side="right")
        self.tax_totals = ttk.Label(row)
        self.tax_totals.pack(side="right", padx=(0, 20))

    # --- Behaviour --------------------------------------------------------

    def set_defaults(self):
        for widget in (self.seller_name, self.seller_gstin, self.customer_name,
                       self.customer_gstin, self.number, self.date, self.place,
                       *self.bank.values()):
            widget.delete(0, "end")
        self.seller_address.delete("1.0", "end")
        self.customer_address.delete("1.0", "end")
        self.date.insert(0, date.today().strftime("%d-%m-%Y"))
        self.tax_mode.set(MODE_INTRA)
        for variable in self.option_vars.values():
            variable.set(False)
        self.images = {"logo": "", "signature": ""}
        self.items = []
        self.clear_entry()
        self.refresh()
        self.seller_name.focus_set()

    def clear_entry(self):
        for key, widget in self.entry.items():
            if key != "gst":
                widget.delete(0, "end")
        self.entry["gst"].set("18")

    def options(self):
        return {key: var.get() for key, var in self.option_vars.items()}

    def refresh(self):
        """Redraw everything that depends on the options or the items."""
        show, mode = self.options(), self.tax_mode.get()

        for key in ("unit", "discount"):
            for widget in (self.entry[key], self.entry_labels[key]):
                widget.grid() if show[key] else widget.grid_remove()

        self.image_area.pack_forget()
        self.bank_row.pack_forget()
        for key, row in self.image_rows.items():
            row.pack_forget()
            self.image_labels[key].config(
                text=os.path.basename(self.images[key]) or "No image chosen")
            if show[key]:
                row.pack(side="left")
        if show["logo"] or show["signature"]:
            self.image_area.pack(fill="x", pady=(6, 0))
        if show["bank"]:
            self.bank_row.pack(fill="x", pady=(6, 0))

        hidden = {key for key in ("unit", "discount") if not show[key]}
        if mode != MODE_INTRA:
            hidden |= {"cgst", "sgst"}
        if mode != MODE_INTER:
            hidden.add("igst")
        if mode == MODE_NONE:
            hidden |= {"gst", "total"}
        self.table.configure(displaycolumns=[
            key for key in self.table["columns"] if key not in hidden])
        self.fit_table()

        lines, totals = calculate_invoice(self.items, mode, show["discount"])
        self.table.delete(*self.table.get_children())
        for index, (item, line) in enumerate(zip(self.items, lines)):
            self.table.insert("", "end", iid=str(index), values=(
                index + 1, item["desc"], item["hsn"], format_plain(item["qty"]),
                item["unit"], format_indian(item["rate"]),
                format_plain(item["discount"]), format_indian(line["taxable"]),
                format_plain(item["gst"]), format_indian(line["cgst"]),
                format_indian(line["sgst"]), format_indian(line["igst"]),
                format_indian(line["total"])))

        text = f"Taxable: {format_indian(totals['taxable'])}"
        if mode == MODE_INTRA:
            text += (f"    CGST: {format_indian(totals['cgst'])}"
                     f"    SGST: {format_indian(totals['sgst'])}")
        elif mode == MODE_INTER:
            text += f"    IGST: {format_indian(totals['igst'])}"
        self.tax_totals.config(text=text)
        self.grand_total.config(
            text=f"Invoice total: Rs. {format_indian(totals['total'])}")

    def choose_image(self, key):
        path = filedialog.askopenfilename(
            parent=self, title=f"Choose {key} image",
            filetypes=[("PNG or JPG images", "*.png *.jpg *.jpeg")])
        if not path:
            return
        try:
            self.images[key] = check_image(path, key.capitalize())
        except InputError as error:
            messagebox.showerror("Please check the image", str(error))
        self.refresh()

    def add_item(self):
        show = self.options()
        typed = {key: widget.get() for key, widget in self.entry.items()}
        if not show["unit"]:
            typed["unit"] = ""
        if not show["discount"]:
            typed["discount"] = ""
        try:
            self.items.append(build_item(**typed))
        except InputError as error:
            messagebox.showerror("Please check the item", str(error))
            return
        self.clear_entry()
        self.refresh()
        self.table.see(str(len(self.items) - 1))
        self.entry["desc"].focus_set()

    def remove_item(self):
        selected = self.table.selection()
        if not selected:
            messagebox.showinfo("Remove Item",
                                "Click an item in the table first.")
            return
        for index in sorted((int(i) for i in selected), reverse=True):
            del self.items[index]
        self.refresh()

    def collect_invoice(self):
        """Validate the whole form and return it as a dictionary."""
        show = self.options()
        inv = {
            "seller_name": check_text(self.seller_name.get(), "Seller name", True),
            "seller_address": check_address(
                self.seller_address.get("1.0", "end"), "Seller address"),
            "seller_gstin": check_gstin(self.seller_gstin.get(), "Seller GSTIN"),
            "customer_name": check_text(self.customer_name.get(),
                                        "Customer name", True),
            "customer_address": check_address(
                self.customer_address.get("1.0", "end"), "Customer address"),
            "customer_gstin": check_gstin(self.customer_gstin.get(),
                                          "Customer GSTIN"),
            "number": check_text(self.number.get(), "Invoice number", True, 30),
            "date": check_date(self.date.get()),
            "place": check_text(self.place.get(), "Place of supply",
                                max_length=50),
            "tax_mode": self.tax_mode.get(),
            "show": show,
            "items": self.items,
        }
        if not self.items:
            raise InputError("Add at least one item before generating the PDF.")
        if any(self.entry[key].get().strip() for key in ("desc", "qty", "rate")):
            raise InputError("An item has been typed but not added. Click "
                             "Add Item, or clear those boxes.")
        for key in ("logo", "signature"):
            if show[key]:
                inv[key] = check_image(self.images[key], key.capitalize())
        if show["bank"]:
            labels = {"name": "Account name", "bank": "Bank",
                      "account": "Account number", "ifsc": "IFSC"}
            inv["bank"] = {key: check_text(self.bank[key].get(), label, True, 60)
                           for key, label in labels.items()}
        return inv

    def generate_pdf(self):
        try:
            inv = self.collect_invoice()
        except InputError as error:
            messagebox.showerror("Please check the invoice", str(error))
            return

        name = re.sub(r"[^A-Za-z0-9_-]+", "_", inv["number"]).strip("_")
        path = filedialog.asksaveasfilename(
            parent=self, title="Save invoice PDF", defaultextension=".pdf",
            initialfile=f"Invoice_{name}.pdf",
            filetypes=[("PDF file", "*.pdf")])
        if not path:
            return
        try:
            save_pdf(inv, path)
        except OSError as error:
            messagebox.showerror(
                "PDF not saved",
                "The PDF could not be saved at this location. If a PDF with "
                "the same name is open, close it and try again.\n\n"
                f"Details: {error.strerror or error}")
            return
        except Exception as error:
            messagebox.showerror("PDF not created",
                                 f"The PDF could not be created.\n\n{error}")
            return
        if messagebox.askyesno("PDF created",
                               f"Invoice saved to:\n{path}\n\nOpen it now?"):
            self.open_file(path)

    @staticmethod
    def open_file(path):
        try:
            os.startfile(path)          # available on Windows only
        except (AttributeError, OSError):
            messagebox.showinfo("Open PDF", f"Please open this file:\n{path}")

    def reset(self):
        if messagebox.askyesno("Reset Invoice", "Clear all entered details?"):
            self.set_defaults()

    def exit_app(self):
        if messagebox.askyesno("Exit", "Close the application? Details on the "
                                       "screen are not saved."):
            self.destroy()


def main():
    try:                                # sharper text on scaled Windows screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (ImportError, AttributeError, OSError):
        pass
    InvoiceApp().mainloop()


if __name__ == "__main__":
    main()
