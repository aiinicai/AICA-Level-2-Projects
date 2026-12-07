"""Creates synthetic vendor invoices (PDF with text layer, and a scanned-look PNG) and a bank statement PDF
used to demonstrate the OCR / Document Intelligence module. Deterministic. Run after generate_sample_data.py."""
from __future__ import annotations
from pathlib import Path
import random
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parents[1] / "sample_data" / "documents"
OUT.mkdir(parents=True, exist_ok=True)
random.seed(7)

def lines_for(inv):
    sub = sum(q * p for _, q, p in inv["items"])
    vat = inv.get("vat_override", round(sub * 0.05, 3))
    tot = inv.get("total_override", round(sub + vat, 3))
    L = ["TAX INVOICE", inv["vendor"], f"VAT Reg No: {inv['vatno']}", f"Invoice No: {inv['no']}",
         f"Invoice Date: {inv['date']}", f"Due Date: {inv['due']}", f"Bill To: Gulf Equipment Trading LLC",
         "Description | Qty | Unit Price | Amount"]
    for d, q, p in inv["items"]:
        L.append(f"{d} | {q} | {p:,.3f} | {q*p:,.3f}")
    L += [f"Sub-total {sub:,.3f}", f"VAT {inv.get('vat_rate','5%')} {vat:,.3f}", f"TOTAL (OMR) {tot:,.3f}",
          f"Bank: {inv['bank']}  IBAN: {inv['iban']}"]
    return L

def pdf(inv, path):
    c = canvas.Canvas(str(path), pagesize=A4); w, h = A4
    c.setFillColorRGB(.06, .16, .33); c.rect(0, h - 70, w, 70, fill=1, stroke=0)
    c.setFillColorRGB(1, 1, 1); c.setFont("Helvetica-Bold", 20); c.drawString(40, h - 45, "TAX INVOICE")
    c.setFillColorRGB(0, 0, 0); y = h - 110
    for i, l in enumerate(lines_for(inv)[1:], 1):
        c.setFont("Helvetica-Bold" if l.startswith(("TOTAL", inv["vendor"])) else "Helvetica", 12)
        c.drawString(40, y, l.replace(" | ", "     ")); y -= 24
    c.save()

def scanned(inv, path):
    try: f = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 28); fb = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 38)
    except Exception: f = fb = ImageFont.load_default()
    img = Image.new("RGB", (1240, 1100), (246, 244, 238)); d = ImageDraw.Draw(img)
    d.text((60, 40), "TAX INVOICE", font=fb, fill=(20, 20, 20)); y = 120
    for l in lines_for(inv)[1:]:
        d.text((60, y), l.replace(" | ", "     "), font=f, fill=(25, 25, 25)); y += 52
    img = img.rotate(1.1, fillcolor=(246, 244, 238)).filter(ImageFilter.GaussianBlur(0.7))
    px = img.load()
    for _ in range(9000):
        x, yy = random.randrange(img.width), random.randrange(img.height); v = random.randint(150, 215); px[x, yy] = (v, v, v)
    img.save(path)

BANK = ("Bank Muscat", "OM81 0270 0000 1234 5678 901")
base = dict(bank=BANK[0], iban=BANK[1])
docs = {
 "INV_01_Precision_Parts_clean.pdf": dict(vendor="Precision Parts Trading", vatno="OM1100123456", no="PPT-2026-1187", date="05-Oct-2026", due="19-Nov-2026",
     items=[("Hydraulic hose assembly", 120, 18.500), ("Seal kit - excavator", 80, 24.250), ("Oil filter", 400, 6.100)], **base),
 "INV_02_Eastern_Heavy_scanned.png": dict(vendor="Eastern Heavy Equipment Co", vatno="OM1100654321", no="EHE-2026-04417", date="12-Oct-2026", due="26-Nov-2026",
     items=[("Hydraulic pump assembly", 4, 1250.000), ("Control valve", 6, 410.000)], **base),
 "INV_03_Precision_Parts_DUPLICATE.pdf": dict(vendor="Precision Parts Trading", vatno="OM1100123456", no="PPT-2026-1187", date="05-Oct-2026", due="19-Nov-2026",
     items=[("Hydraulic hose assembly", 120, 18.500), ("Seal kit - excavator", 80, 24.250), ("Oil filter", 400, 6.100)], **base),
 "INV_04_Tyre_Wheel_VAT_error.pdf": dict(vendor="Tyre & Wheel Importers", vatno="OM1100778899", no="TWI-8841", date="14-Oct-2026", due="13-Nov-2026",
     items=[("Tyre 17.5-25", 36, 285.000), ("Wheel bearing", 40, 32.000)], vat_override=1000.000, vat_rate="5%", **base),
 "INV_05_Global_Machinery_over_limit.pdf": dict(vendor="Global Machinery Mfg (Intl)", vatno="OM1100445566", no="GMM-INT-30921", date="20-Oct-2026", due="19-Dec-2026",
     items=[("Excavator 20T", 3, 18500.000), ("Wheel Loader 3T", 2, 14200.000)], **base),
 "INV_06_NEW_VENDOR_Sahara_Spares.pdf": dict(vendor="Sahara Spares FZE", vatno="", no="SSF-0099", date="22-Oct-2026", due="21-Nov-2026",
     items=[("Turbocharger", 10, 640.000), ("Alternator", 12, 215.000)], bank="First Gulf Bank (Dubai)", iban="AE07 0331 2345 6789 0123 456"),
}
for fn, inv in docs.items():
    (scanned if fn.endswith(".png") else pdf)(inv, OUT / fn)

# bank statement
c = canvas.Canvas(str(OUT / "Bank_Statement_Oct2026.pdf"), pagesize=A4); w, h = A4
c.setFont("Helvetica-Bold", 16); c.drawString(40, h - 50, "Bank Muscat - Account Statement"); c.setFont("Helvetica", 11)
rows = ["Account: Gulf Equipment Trading LLC - 0123456789", "Period: 01-Oct-2026 to 31-Oct-2026", "Opening balance 612,430.250",
        "03-Oct-2026 Receipt Alpha Roadworks LLC  +85,000.000", "07-Oct-2026 Payment Precision Parts Trading  -42,350.000",
        "12-Oct-2026 Receipt Zenith Infrastructure  +120,500.000", "18-Oct-2026 Salaries Oct  -168,000.000",
        "25-Oct-2026 Loan instalment  -20,000.000", "Closing balance 727,358.062"]
y = h - 90
for r in rows: c.drawString(40, y, r); y -= 22
c.save()
print("documents:", sorted(p.name for p in OUT.iterdir()))
