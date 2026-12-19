"""Supporting documents for the AICA demo in proper formats.

1. Tax invoices with the particulars of Rule 46 CGST Rules: supplier name, address and GSTIN; serial number
   (16 characters or fewer) and date; recipient name, address and GSTIN; HSN/SAC; description, quantity, unit;
   taxable value; rate and amount of CGST/SGST or IGST; place of supply with state code; whether tax is payable
   on reverse charge; signature of the supplier.
2. A retail fuel cash memo (petrol is outside GST; price includes Maharashtra VAT).
3. A statutory fee payment acknowledgement for the ROC fee.

Amounts are computed here in paise: each tax is rounded half-up, a round-off line brings the total to the
whole rupee, and build() refuses any document whose total differs from its statement line.
All parties, GSTINs, CINs and numbers are fictitious; every page is marked SAMPLE.
"""
import io
from decimal import Decimal, ROUND_HALF_UP

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .sample import make_gstin
from .util import amount_in_words, inr

SAMPLE = "SAMPLE - FICTITIOUS DOCUMENT FOR DEMONSTRATION ONLY - NOT A VALID TAX DOCUMENT"
STATE = "27-Maharashtra"
RECIPIENT = {"name": "ABC & Associates, Chartered Accountants",
             "address": "2nd Floor, Demo Chambers, FC Road, Pune 411004, Maharashtra",
             "gstin": make_gstin("27AAAFA1234B1Z")}

S_TITLE = ParagraphStyle("ti", fontName="Helvetica-Bold", fontSize=15, leading=19)
S_TXT = ParagraphStyle("tx", fontName="Helvetica", fontSize=8.5, leading=11)
S_B = ParagraphStyle("b", fontName="Helvetica-Bold", fontSize=8.5, leading=11)
S_DOC = ParagraphStyle("d", fontName="Helvetica-Bold", fontSize=12, leading=15, alignment=1)
GRID = [("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#7a8794")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 8)]


def rs(p):
    return inr(p, symbol=False)


def _half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def compute(inv: dict) -> dict:
    """Line values, taxes, round-off and total (all paise)."""
    lines = [(d, code, q, unit, rate, int(Decimal(str(q)) * rate)) for d, code, q, unit, rate in inv["items"]]
    taxable = sum(x[-1] for x in lines)
    pct = Decimal(str(inv["gst_rate"]))
    if inv["supply"] == "inter":
        taxes = [("IGST", pct, _half_up(taxable * pct / 100))]
    else:
        half = pct / 2
        taxes = [("CGST", half, _half_up(taxable * half / 100)), ("SGST", half, _half_up(taxable * half / 100))]
    gross = taxable + sum(t[2] for t in taxes)
    total = _half_up(Decimal(gross) / 100) * 100
    return {"lines": lines, "taxable": taxable, "taxes": taxes, "gst": sum(t[2] for t in taxes),
            "round_off": total - gross, "total": total}


def _frame(story) -> bytes:
    buf = io.BytesIO()

    def footer(c, doc):
        c.setFont("Helvetica-Bold", 7.5)
        c.setFillColor(colors.HexColor("#a05a00"))
        c.drawCentredString(A4[0] / 2, 9 * mm, SAMPLE)
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                      bottomMargin=18 * mm).build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def _party_block(sup: dict, title: str) -> list:
    return [Paragraph(sup["name"], S_TITLE),
            Paragraph(f"{sup['address']}<br/>GSTIN: <b>{sup['gstin']}</b>   State: {STATE if sup['gstin'][:2] == '27' else sup['state']}"
                      f"<br/>{sup['contact']}", S_TXT), Spacer(1, 3 * mm), Paragraph(title, S_DOC),
            Paragraph("Original for recipient", ParagraphStyle("o", parent=S_TXT, alignment=1)), Spacer(1, 3 * mm)]


def tax_invoice(inv: dict) -> bytes:
    c = compute(inv)
    sup = inv["supplier"]
    head = Table([[Paragraph(f"<b>Invoice No.:</b> {inv['no']}<br/><b>Invoice date:</b> {inv['date']}<br/>"
                             f"<b>Place of supply:</b> {STATE}<br/><b>Tax payable on reverse charge:</b> No", S_TXT),
                   Paragraph(f"<b>Bill to (recipient)</b><br/>{RECIPIENT['name']}<br/>{RECIPIENT['address']}<br/>"
                             f"GSTIN: <b>{RECIPIENT['gstin']}</b>   State: {STATE}", S_TXT)]],
                 colWidths=[80 * mm, 100 * mm])
    head.setStyle(TableStyle(GRID))
    inter = inv["supply"] == "inter"
    cols = ["Sr", "Description", "HSN/SAC", "Qty", "Unit", "Rate", "Taxable value"]
    rows = [cols] + [[i, Paragraph(d, S_TXT), code, str(q), unit, rs(rate), rs(val)]
                     for i, (d, code, q, unit, rate, val) in enumerate(c["lines"], 1)]
    items = Table(rows, colWidths=[9 * mm, 71 * mm, 20 * mm, 13 * mm, 14 * mm, 25 * mm, 28 * mm], repeatRows=1)
    items.setStyle(TableStyle(GRID + [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3")),
                                      ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("ALIGN", (3, 1), (-1, -1), "RIGHT")]))
    tot = [["Total taxable value", rs(c["taxable"])]]
    tot += [[f"{n} @ {rate.normalize()}%", rs(a)] for n, rate, a in c["taxes"]]
    tot += [["Round off", ("+" if c["round_off"] >= 0 else "") + rs(c["round_off"])], ["Invoice total (Rs)", rs(c["total"])]]
    totals = Table(tot, colWidths=[52 * mm, 28 * mm], hAlign="RIGHT")
    totals.setStyle(TableStyle(GRID + [("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]))
    summary = [["HSN/SAC", "Taxable value"] + sum([[f"{n} rate", f"{n} amount"] for n, _, _ in c["taxes"]], [])]
    by_code = {}
    for _, code, _, _, _, val in c["lines"]:
        by_code[code] = by_code.get(code, 0) + val
    for code, val in by_code.items():
        share = [[f"{r.normalize()}%", rs(_half_up(Decimal(val) * r / 100))] for n, r, _ in c["taxes"]]
        summary.append([code, rs(val)] + sum(share, []))
    hsn = Table(summary, colWidths=[24 * mm, 30 * mm] + [24 * mm, 24 * mm] * len(c["taxes"]), hAlign="LEFT")
    hsn.setStyle(TableStyle(GRID + [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3")), ("ALIGN", (1, 1), (-1, -1), "RIGHT")]))
    story = _party_block(sup, "TAX INVOICE") + [head, Spacer(1, 4 * mm), items, Spacer(1, 2 * mm), totals,
             Spacer(1, 2 * mm), Paragraph(f"<b>Amount in words:</b> {amount_in_words(c['total'])}", S_TXT),
             Spacer(1, 3 * mm), Paragraph("<b>Tax summary by HSN/SAC</b>", S_TXT), hsn, Spacer(1, 3 * mm)]
    story += [Paragraph(n, S_TXT) for n in inv.get("notes", [])]
    story += [Spacer(1, 4 * mm), Paragraph("Certified that the particulars given above are true and correct.", S_TXT),
              Spacer(1, 10 * mm), Paragraph(f"For {sup['name']}<br/><br/>Authorised Signatory", S_B)]
    return _frame(story)


def fuel_memo(m: dict) -> bytes:
    sup = m["supplier"]
    rows = [["Bill / cash memo no.", m["no"]], ["Date and time", m["date"]], ["Product", "Petrol (motor spirit)"],
            ["Nozzle / pump", m["nozzle"]], ["Rate (Rs per litre)", rs(m["rate"])], ["Volume (litres)", m["volume"]],
            ["Preset sale amount (Rs)", rs(m["amount"])], ["Vehicle no.", m["vehicle"]], ["Payment mode", m["mode"]]]
    t = Table(rows, colWidths=[60 * mm, 80 * mm])
    t.setStyle(TableStyle(GRID + [("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9)]))
    story = [Paragraph(sup["name"], S_TITLE),
             Paragraph(f"{sup['address']}<br/>Dealer code: {sup['dealer_code']}   MVAT TIN: {sup['tin']}<br/>{sup['contact']}", S_TXT),
             Spacer(1, 4 * mm), Paragraph("CASH MEMO / FUEL BILL", S_DOC), Spacer(1, 4 * mm), t, Spacer(1, 3 * mm),
             Paragraph(f"<b>Amount in words:</b> {amount_in_words(m['amount'])}", S_TXT), Spacer(1, 3 * mm),
             Paragraph("Price includes Maharashtra VAT. Petrol is outside GST (Article 279A; GST levy not yet notified), "
                       "so no GST is charged and no input tax credit arises. Volume is rounded to two decimals.", S_TXT),
             Spacer(1, 10 * mm), Paragraph(f"For {sup['name']}<br/><br/>Cashier", S_B)]
    return _frame(story)


def fee_receipt(f: dict) -> bytes:
    rows = [["Service Request Number (SRN)", f["srn"]], ["Date of payment", f["date"]], ["Company name", f["company"]],
            ["CIN", f["cin"]], ["Form / purpose", f["form"]], ["Payable to", f["payee"]],
            ["Payment mode", f["mode"]], ["Bank transaction reference", f["bank_ref"]]]
    t = Table(rows, colWidths=[62 * mm, 110 * mm])
    t.setStyle(TableStyle(GRID + [("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9)]))
    fees = [["Fee head", "Amount (Rs)"]] + [[n, rs(a)] for n, a in f["fees"]] + [["Total paid", rs(sum(a for _, a in f["fees"]))]]
    ft = Table(fees, colWidths=[110 * mm, 40 * mm])
    ft.setStyle(TableStyle(GRID + [("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3"))]))
    story = [Paragraph("STATUTORY FEE - PAYMENT ACKNOWLEDGEMENT", S_DOC),
             Paragraph("Sample format prepared for demonstration. This is not a government-issued document.",
                       ParagraphStyle("c", parent=S_TXT, alignment=1)), Spacer(1, 5 * mm), t, Spacer(1, 4 * mm), ft,
             Spacer(1, 3 * mm), Paragraph(f"<b>Amount in words:</b> {amount_in_words(sum(a for _, a in f['fees']))}", S_TXT),
             Spacer(1, 3 * mm), Paragraph("No GST is charged on this statutory fee.", S_TXT)]
    return _frame(story)


def _sup(name, address, pan14, contact, state=None):
    return {"name": name, "address": address, "gstin": make_gstin(pan14), "contact": contact, "state": state}


# key -> (file name, statement amount in paise, kind, spec). key matches the bank or card line.
DOCUMENTS = {
    "fuel": ("01_fuel_bill_shree_balaji_petroleum.pdf", 280000, "fuel", {
        "supplier": {"name": "Shree Balaji Petroleum", "address": "Survey No. 45, Demo Highway, Pune 411045",
                     "dealer_code": "DLR-204517", "tin": "27151234567V", "contact": "Phone 020-00000001"},
        "no": "SBP/2611/0457", "date": "03-11-2026 09:31", "nozzle": "N-3 / DU-2", "rate": 10400,
        "volume": "26.92", "amount": 280000, "vehicle": "MH12AB1234", "mode": "UPI (Ref 633012345601)"}),
    "stat": ("02_tax_invoice_om_stationery.pdf", 177000, "tax", {
        "supplier": _sup("Om Stationery Mart", "Shop 7, Demo Market, Shivajinagar, Pune 411005", "27AAAPO4321K1Z",
                         "Phone 020-00000002  |  omstationery@example.com"),
        "no": "OSM/26-27/0812", "date": "06-11-2026", "supply": "intra", "gst_rate": 18,
        "items": [("Laser printer toner cartridge, black, 2,000 pages", "844399", 1, "Nos", 150000)]}),
    "food": ("03_tax_invoice_hotel_panchavati.pdf", 145000, "tax", {
        "supplier": _sup("Hotel Panchavati Restaurant", "12 Demo Lane, Fort, Mumbai 400001", "27AAAFH2468M1Z",
                         "Phone 022-00000003"),
        "no": "HP/26-27/1123", "date": "10-11-2026", "supply": "intra", "gst_rate": 5,
        "items": [("Veg thali", "996331", 4, "Plate", 28500), ("Masala chaas", "996331", 4, "Glass", 4500),
                  ("Gulab jamun (2 pcs)", "996331", 2, "Plate", 3050)],
        "notes": ["Restaurant service at 5% (CGST 2.5% + SGST 2.5%); the supplier does not avail input tax credit."]}),
    "cour": ("04_tax_invoice_swift_courier.pdf", 59000, "tax", {
        "supplier": _sup("Swift Courier Services Pvt Ltd", "Office 4, Demo Plaza, Camp, Pune 411001", "27AAACS1357N1Z",
                         "Phone 020-00000004  |  billing@example.com"),
        "no": "SCS/MUM/7781", "date": "14-11-2026", "supply": "intra", "gst_rate": 18,
        "items": [("Document courier Pune to Mumbai (PQR Ltd), AWB SC77810452, 1.2 kg", "996812", 1, "Shipment", 50000)]}),
    "roc": ("05_fee_acknowledgement_roc_xyz.pdf", 60000, "fee", {
        "srn": "AB1234567", "date": "20-11-2026", "company": "XYZ Pvt Ltd",
        "cin": "U17120MH2015PTC000001 (fictitious)", "form": "AOC-4, financial statements for FY 2025-26",
        "payee": "Registrar of Companies, Pune (through the MCA21 portal)", "mode": "Net banking, Demo Bank Ltd",
        "bank_ref": "IB201126778", "fees": [("Normal filing fee", 60000), ("Additional fee", 0)]}),
    "cc_soft": ("06_tax_invoice_ledgerly_software.pdf", 590000, "tax", {
        "supplier": _sup("Ledgerly Software Pvt Ltd", "3rd Floor, Demo Tech Park, Koramangala, Bengaluru 560034",
                         "29AAACL8642R1Z", "Phone 080-00000006  |  invoices@example.com", state="29-Karnataka"),
        "no": "LSPL/2627/09114", "date": "09-11-2026", "supply": "inter", "gst_rate": 18,
        "items": [("Audit documentation software, annual licence, 3 users, 09-11-2026 to 08-11-2027", "997331", 1, "Licence", 500000)],
        "notes": ["Inter-State supply (Karnataka to Maharashtra): IGST charged."]}),
    "cc_cab": ("07_tax_invoice_metro_cabs.pdf", 118000, "tax", {
        "supplier": _sup("Metro Cabs", "Unit 9, Demo Estate, Andheri East, Mumbai 400069", "27AAAFM9753Q1Z",
                         "Phone 022-00000007"),
        "no": "MC/26-27/14072", "date": "14-11-2026", "supply": "intra", "gst_rate": 5,
        "items": [("Sedan with driver, local package 8 hours / 80 km", "996601", 1, "Trip", 95000),
                  ("Extra distance", "996601", 15, "Km", 1160)],
        "notes": ["Passenger vehicle hire with operator at 5% (supplier does not avail input tax credit).",
                  "Trip: Fort to PQR Ltd, Lower Parel and back, 14-11-2026."]}),
    "cc_sem": ("08_tax_invoice_tax_forum_seminar.pdf", 236000, "tax", {
        "supplier": _sup("Tax Forum Pune LLP", "Hall 2, Demo Convention Centre, Pune 411016", "27AAAFT3579S1Z",
                         "Phone 020-00000008  |  events@example.com"),
        "no": "TFP/SEM/2611/415", "date": "21-11-2026", "supply": "intra", "gst_rate": 18,
        "items": [("Registration: full-day seminar on GST audit and annual return, 21-11-2026", "999293", 1, "Seat", 200000)]}),
}


def build(key: str) -> tuple[str, bytes, int]:
    """Return (file name, PDF bytes, GST paise). Refuses a document whose total differs from the statement line."""
    name, amount, kind, spec = DOCUMENTS[key]
    if kind == "tax":
        c = compute(spec)
        if c["total"] != amount:
            raise ValueError(f"{name}: invoice total {c['total']} differs from statement amount {amount}")
        return name, tax_invoice(spec), c["gst"]
    if kind == "fuel":
        if spec["amount"] != amount:
            raise ValueError(f"{name}: amount mismatch")
        return name, fuel_memo(spec), 0
    total = sum(a for _, a in spec["fees"])
    if total != amount:
        raise ValueError(f"{name}: amount mismatch")
    return name, fee_receipt(spec), 0
