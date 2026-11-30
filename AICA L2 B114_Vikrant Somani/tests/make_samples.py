"""Creates sample invoices / bank statements for testing (fictional parties)."""
import base64, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from vsparser.gst import gstin_check_digit

def mk_gstin(state, pan, ent="1"):
    g = f"{state}{pan}{ent}Z"
    return g + gstin_check_digit(g)

CLIENT = mk_gstin("27", "AAKCS5678M")
SUP_MH = mk_gstin("27", "AABCP1234F")
SUP_KA = mk_gstin("29", "AAACB4321K")
OUT = os.path.join(os.path.dirname(__file__), "samples")
os.makedirs(OUT, exist_ok=True)
ST = getSampleStyleSheet()

def invoice(fn, sup, supgst, inv_no, date, pos, rows, taxes, total, rnd=None, qr_png=None, buyer="Sharma Retail Pvt Ltd"):
    doc = SimpleDocTemplate(os.path.join(OUT, fn), pagesize=A4)
    el = [Paragraph(f"<b>{sup}</b>", ST["Title"]), Paragraph(f"GSTIN: {supgst}", ST["Normal"]),
          Paragraph("TAX INVOICE", ST["Heading2"]),
          Paragraph(f"Invoice No: {inv_no}<br/>Invoice Date: {date}<br/>Place of Supply: {pos}", ST["Normal"]), Spacer(1, 8),
          Paragraph(f"Bill To: {buyer}<br/>GSTIN: {CLIENT}", ST["Normal"]), Spacer(1, 10)]
    data = [["Sr", "Description", "HSN/SAC", "Qty", "Rate", "Taxable Value", "GST %"]] + rows
    t = Table(data, colWidths=[25, 190, 60, 40, 60, 80, 45])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
    el += [t, Spacer(1, 10)]
    taxable = sum(float(r[5].replace(",", "")) for r in rows)
    lines = [f"Taxable Value  {taxable:,.2f}"] + [f"{k}  {v:,.2f}" for k, v in taxes]
    if rnd is not None: lines.append(f"Round Off  {rnd:,.2f}")
    lines.append(f"Grand Total  {total:,.2f}")
    for l in lines: el.append(Paragraph(l, ST["Normal"]))
    if qr_png: el += [Spacer(1, 10), Image(qr_png, 90, 90)]
    doc.build(el)

invoice("inv1_intra.pdf", "Pioneer Packaging Pvt Ltd", SUP_MH, "PP/25-26/0142", "12/10/2025", "27-Maharashtra",
        [["1", "Corrugated boxes 5 ply", "4819", "100", "800.00", "80,000.00", "18"],
         ["2", "Packing tape", "3919", "50", "40.00", "2,000.00", "18"]],
        [("CGST @ 9%", 7380), ("SGST @ 9%", 7380)], 96760.00)
invoice("inv2_inter.pdf", "Bengal Bolts & Co", SUP_KA, "BB-7781", "03-Nov-2025", "27-Maharashtra",
        [["1", "Hex bolts M12", "7318", "1000", "12.55", "12,550.00", "18"]],
        [("IGST @ 18%", 2259.00)], 14809.00, rnd=0.00)
invoice("inv3_wrong.pdf", "Pioneer Packaging Pvt Ltd", SUP_MH, "PP/25-26/0150", "20/10/2025", "27-Maharashtra",
        [["1", "Consulting services - professional fees", "9983", "1", "50000.00", "50,000.00", "18"]],
        [("IGST @ 18%", 9000.00)], 60500.00)
invoice("inv1_dup.pdf", "Pioneer Packaging Pvt Ltd", SUP_MH, "PP/25-26/0142", "12/10/2025", "27-Maharashtra",
        [["1", "Corrugated boxes 5 ply", "4819", "100", "800.00", "80,000.00", "18"],
         ["2", "Packing tape", "3919", "50", "40.00", "2,000.00", "18"]],
        [("CGST @ 9%", 7380), ("SGST @ 9%", 7380)], 96760.00, buyer="Sharma Retail Private Limited")

import cv2
def b64(d): return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
payload = {"data": json.dumps({"SellerGstin": SUP_KA, "BuyerGstin": CLIENT, "DocNo": "EI-2025-991", "DocTyp": "INV",
           "DocDt": "15/11/2025", "TotInvVal": 11800.0, "ItemCnt": 1, "MainHsnCode": "8481", "Irn": "a"*64}), "iss": "NIC"}
jwt = b64({"alg": "RS256", "typ": "JWT"}) + "." + b64(payload) + "." + "sig"
qr = cv2.QRCodeEncoder.create().encode(jwt)
qr = cv2.resize(qr, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
qr = cv2.copyMakeBorder(qr, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
cv2.imwrite(os.path.join(OUT, "qr.png"), qr)
invoice("inv5_einvoice.pdf", "Bengal Bolts & Co", SUP_KA, "EI-2025-991", "15/11/2025", "27-Maharashtra",
        [["1", "Valve assembly", "8481", "10", "1000.00", "10,000.00", "18"]],
        [("IGST @ 18%", 1800.00)], 11800.00, qr_png=os.path.join(OUT, "qr.png"))

import pdfplumber
with pdfplumber.open(os.path.join(OUT, "inv2_inter.pdf")) as p:
    im = p.pages[0].to_image(resolution=170).original.convert("L")
    im = im.rotate(0.6, expand=True, fillcolor=255)
    im.save(os.path.join(OUT, "scan_inv2.png"))

ACCT = "50100234567891"
TX = [
 ("01/10/2025", "UPI/527401234567/SWIGGY/okaxis/Payment", 450.00, 0),
 ("03/10/2025", "NEFT-HDFCN52025100312345-SHARMA RETAIL PVT LTD-INV 55", 0, 125000.00),
 ("05/10/2025", "ATM CASH WDL MUMBAI 1234", 10000.00, 0),
 ("07/10/2025", "NEFT-SBIN52025100755555-PIONEER PACKAGING PVT LTD-PP/142", 96760.00, 0),
 ("15/10/2025", "SMS ALERT CHARGES Q2", 17.70, 0),
 ("31/10/2025", "INT.PD 01-07-25 TO 30-09-25", 0, 412.00),
 ("02/11/2025", "CHQ DEP 004512 CLG", 0, 25000.00),
]
OPEN = 200000.00
rows, bal = [], OPEN
for d, n, db, cr in TX:
    bal = round(bal - db + cr, 2); rows.append((d, n, db, cr, bal))
CLOSE = bal
f = lambda x: f"{x:,.2f}" if x else ""
def bank_pdf(fn, ruled, drop_row=None):
    doc = SimpleDocTemplate(os.path.join(OUT, fn), pagesize=A4)
    el = [Paragraph("<b>HDFC BANK LTD</b>", ST["Title"]), Paragraph("Statement of Account", ST["Heading2"]),
          Paragraph(f"Account No: {ACCT}<br/>Statement period: 01/10/2025 to 02/11/2025<br/>"
                    f"Opening Balance: {OPEN:,.2f}<br/>Closing Balance: {CLOSE:,.2f}", ST["Normal"]), Spacer(1, 10)]
    R = [r for i, r in enumerate(rows) if i != drop_row]
    if ruled:
        data = [["Date", "Narration", "Chq/Ref No", "Value Dt", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"]]
        for d, n, db, cr, b in R: data.append([d, n, "", d, f(db), f(cr), f"{b:,.2f}"])
        t = Table(data, colWidths=[55, 190, 50, 55, 60, 60, 65])
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("FONTSIZE", (0, 0), (-1, -1), 6.5)]))
        el.append(t)
    else:
        el.append(Paragraph("Date Narration Value Dt Withdrawal Deposit Balance", ST["Normal"]))
        for d, n, db, cr, b in R:
            el.append(Paragraph(f"{d} {n} {d} {(f(db) or f(cr))} {b:,.2f}", ST["Normal"]))
    doc.build(el)
bank_pdf("bank_ruled.pdf", True)
bank_pdf("bank_text.pdf", False)
bank_pdf("bank_missing_row.pdf", True, drop_row=3)
import csv
with open(os.path.join(OUT, "bank.csv"), "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["Statement of Account", ACCT]); w.writerow([])
    w.writerow(["Date", "Narration", "Chq./Ref.No.", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"])
    for d, n, db, cr, b in rows: w.writerow([d, n, "", f(db), f(cr), f"{b:,.2f}"])

b2b = {"data": {"rtnprd": "102025", "docdata": {"b2b": [
  {"ctin": SUP_MH, "trdnm": "Pioneer Packaging Pvt Ltd", "inv": [
     {"inum": "PP/25-26/0142", "dt": "12-10-2025", "val": 96760.0, "itcavl": "Y", "txval": 82000.0, "igst": 0, "cgst": 7380.0, "sgst": 7380.0, "cess": 0},
     {"inum": "PP/25-26/0199", "dt": "28-10-2025", "val": 5900.0, "itcavl": "Y", "txval": 5000.0, "igst": 0, "cgst": 450.0, "sgst": 450.0, "cess": 0}]},
  {"ctin": SUP_KA, "trdnm": "Bengal Bolts & Co", "inv": [
     {"inum": "BB-7781", "dt": "03-11-2025", "val": 14900.0, "itcavl": "Y", "txval": 12550.0, "igst": 2350.0, "cgst": 0, "sgst": 0, "cess": 0}]}]}}}
json.dump(b2b, open(os.path.join(OUT, "gstr2b.json"), "w"))
json.dump({"CLIENT": CLIENT, "SUP_MH": SUP_MH, "SUP_KA": SUP_KA, "ACCT": ACCT, "OPEN": OPEN, "CLOSE": CLOSE}, open(os.path.join(OUT, "meta.json"), "w"))
print("samples ok", CLIENT, SUP_MH, SUP_KA, OPEN, CLOSE)

# odd-layout invoice the rules cannot read (no 'total' label) + sensitive data to prove redaction
doc = SimpleDocTemplate(os.path.join(OUT, "inv_odd.pdf"), pagesize=A4)
el = [Paragraph("<b>Kaveri Fabricators LLP</b>", ST["Title"]),
      Paragraph(f"Regd. mobile 9822012345 | PAN AAGFK7788L | A/c 912010055667788 IFSC UTIB0001234", ST["Normal"]),
      Paragraph(f"Ref: KF/2526/77 dated 9 Dec 2025. Supplier reg: {mk_gstin('27','AAGFK7788L')}  Customer reg: {CLIENT}", ST["Normal"]),
      Paragraph("Fabrication work as per PO: 40,000.00 plus CGST 3,600.00 plus SGST 3,600.00 payable 47,200.00", ST["Normal"])]
doc.build(el)
print("odd ok")
