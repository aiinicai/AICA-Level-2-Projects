"""Creates synthetic bank statements for testing bank_statement_categoriser.py.

    python make_test_data.py

Outputs (in this folder):
    SBI_9723_FY25-26.xlsx         SBI-style Excel, header rows at top, separate Debit/Credit
    HDFC_6789_FY25-26.csv         HDFC-style CSV, single Amount column + Dr/Cr column
    ICICI_4455_FY25-26.pdf        text PDF (3+ pages), multi-line narrations, page headers/footers
    ICICI_4455_FY25-26_locked.pdf same PDF, password  ROHA1985
All data is fictitious. Running balances are consistent so the balance check must pass.
"""
import os
import random
import datetime as dt

import openpyxl
from openpyxl.styles import Font

HERE = os.path.dirname(os.path.abspath(__file__))
random.seed(42)


def inr(v):
    s = f"{abs(v):.2f}"
    whole, frac = s.split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return ("-" if v < 0 else "") + whole + "." + frac


# (narration, direction, amount)   C = credit / receipt, D = debit / payment
CREDITS = [
    ("NEFT-ACME TECHNOLOGIES PVT LTD-SAL MAR 2025", 85000),
    ("INT.PD:30-09-2025 SB A/C 30012349723 CREDIT INTEREST", 1243.50),
    ("CASH DEP-CDM-BRANCH PUNE CAMP-RS 50000-15APR25", 50000),
    ("UPI-RAHUL DESHMUKH-RAHUL@PAYTM-YESB0000001-784521369852-PAYMENT", 2500),
    ("IMPS-OWN A/C TRANSFER-HDFC TO SBI-RS 25000", 25000),
    ("NEFT-NAVKIRAN LLP-INVOICE INV-2025-042 PAYMENT", 118000),
    ("UPI-LOTUS JEWELLERS-LOTUS.JEWELLERS@OKSBI-PAYMENT", 36500),
    ("UPI-SUNIL KAMAT-DEPOSIT-RENT FOR MAR 2025", 22000),
    ("NEFT-ZERODHA BROKING LTD-PAYOUT FUNDS", 15400),
    ("NEFT-NSDL-DIVIDEND-RELIANCE INDUSTRIES LTD", 640),
    ("UPI-REFUND-AMAZON SELLER SERVICES-REF452896", 1299),
    ("OKICICI-ICIC0000002-555126592369", 4000),
    ("NEFT-ROHAN MEHTA-HDFC BANK-50100123456789", 40000),
    ("UPI-PHONEPE-CASHBACK REWARD RS 50", 50),
    ("NEFT-NIPPON INDIA MF-REDEMPTION FOLIO 789456", 30500),
    ("UPI-KAVITA NAIR-KAVITA@OKHDFCBANK-HDFC0000123-512345678901", 1800),
]
DEBITS = [
    ("UPI-BUNDL TECHNOLOGIES-SWIGGY ORDER 784521369", 645),
    ("UPI-ZOMATO LTD-ORDER 456789123-FOOD DELIVERY", 412),
    ("BIL-TATA POWER-CONSUMER NO 100456789-APR 2025", 3250),
    ("NACH-LIC OF INDIA-PREMIUM POLICY NO 12345678", 12500),
    ("UPI/CRED/cred.utility@axisb/payment on/AXIS BANK/412398765432", 18400),
    ("UPI-ZERODHA BROKING-FUND TRANSFER TO TRADING", 20000),
    ("NEFT-NAVKIRAN LLP-PROFESSIONAL CHARGES Q1", 15000),
    ("NEFT-SELF-TO HDFC A/C 50100123456789-RS 100000", 100000),
    ("UPI-PRIYA SHARMA-PRIYA.SHARMA@OKAXIS-BIRTHDAY GIFT", 3000),
    ("UPI-AMIT JOSHI-AMIT@YBL-SBIN0001234-412345678901", 1500),
    ("ATM-NFS-CASH WDL-SBI ATM HINJEWADI PUNE-15APR25", 10000),
    ("SMS ALERT CHARGES APR-JUN 2025", 17.70),
    ("POS 425614XXXXXX7845 SHOPPERS STOP PUNE 15APR25", 4599),
    ("UPI-MAHANAGAR GAS LTD-PNG BILL CONSUMER 987654", 890),
    ("NACH-STAR HEALTH INS-PREMIUM POLICY SH784521", 24300),
    ("NEFT-OLTAS-ADVANCE TAX Q1 FY25-26 CHALLAN 280", 45000),
    ("UPI-SUNSHINE CHS LTD-SOCIETY MAINTENANCE APR 2025", 3500),
    ("IMPS-P2A-9876543210-XYZ1234", 750),
    ("UPI-BLINKIT-GROCERY ORDER 88812", 1120),
    ("NACH-SBI MUTUAL FUND-SIP FOLIO 784521 APR 2025", 5000),
    ("UPI-IRCTC-TRAIN TICKET PNR 4521789632", 2310),
    ("UPI-PHARMEASY-MEDICINES ORDER PE784521", 960),
    ("UPI-RAMESH JADHAV-RAMESH@YBLSBI-452178963", 2000),
    ("CHEQUE RETURN CHARGES - INSUFFICIENT FUNDS CHQ NO. 456789", 590),
    ("UPI-ACT FIBERNET-BROADBAND BILL A/C 456123-APR 2025", 1179),
    ("ECOM PUR-NETFLIX INDIA-MONTHLY SUBSCRIPTION", 649),
    ("UPI-BHARTI AIRTEL-POSTPAID BILL MOB 9876543210", 799),
    ("UPI-URBAN COMPANY-AC SERVICE BOOKING UC784521", 1499),
    ("FASTAG-TOLL PLAZA-KHED SHIVAPUR TOLL-RS 85", 85),
    ("UPI-OLACABS-RIDE OLA PUNE 15APR25", 342),
]
# Long narrations used to test multi-line wrapping in the PDF
LONG = [
    ("D", "UPI-RAMESH JADHAV-RAMESH@YBLSBI-452178963-PAYMENT FOR TILES AND CEMENT FOR HOUSE REPAIR WORK", 8600),
    ("C", "NEFT-XYZ CORP PRIVATE LIMITED-INVOICE INV-2025-117 PROJECT FEE FOR CONSULTANCY SERVICES RENDERED", 59000),
    ("D", "NACH-DR-HDFC LTD-HOME LOAN EMI-UMRN 4587213698745 LOAN ACCOUNT 98765432 INSTALMENT APRIL", 32500),
]


def make_rows(n_months=12, seed=1, start_bal=125000.0, extra_long=False):
    """Random but realistic rows with a consistent running balance."""
    rnd = random.Random(seed)
    rows = []
    d0 = dt.date(2025, 4, 1)
    bal = start_bal
    items = [("C", n, a) for n, a in CREDITS] + [("D", n, a) for n, a in DEBITS]
    if extra_long:
        items += LONG
    day = 0
    for m in range(n_months):
        picks = rnd.sample(items, 9)
        if extra_long:
            picks.append(LONG[m % len(LONG)])
        for side, narr, amt in picks:
            day += rnd.randint(1, 4)
            d = d0 + dt.timedelta(days=day)
            if d.year > 2026 or (d.year == 2026 and d.month > 3):
                break
            amt = round(amt * rnd.choice([1, 1, 1, 0.9, 1.1]), 2)
            if side == "D" and bal - amt < 5000:
                side, narr = "C", "CASH DEPOSIT BY SELF AT BRANCH"
            bal = round(bal + amt if side == "C" else bal - amt, 2)
            rows.append((d, narr, side, amt, bal))
    return rows


def make_sbi_excel(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Statement"
    top = [["STATE BANK OF INDIA"], ["Account Name", "MR ROHAN ANIL MEHTA"], ["Account Number", "'30012349723"],
           ["Branch", "PUNE CAMP"], ["IFS Code", "SBIN0000575"], ["Statement Period", "01-04-2025 to 31-03-2026"],
           ["Balance as on 01-04-2025", "1,25,000.00"], []]
    for r in top:
        ws.append(r)
    ws["A1"].font = Font(bold=True, size=14)
    ws.append(["Txn Date", "Value Date", "Description", "Ref No./Cheque No.", "Debit", "Credit", "Balance"])
    rows = make_rows(seed=7)
    for i, (d, narr, side, amt, bal) in enumerate(rows):
        ref = f"TRF{100000 + i}"
        if i % 11 == 5 and len(narr) > 30:
            # wrapped description continued on the next row (no date)
            cut = narr.rfind("-", 0, 30)
            ws.append([d, d, narr[:cut], ref, amt if side == "D" else None, amt if side == "C" else None, bal])
            ws.append([None, None, narr[cut:], None, None, None, None])
        else:
            ws.append([d.strftime("%d %b %Y"), d.strftime("%d %b %Y"), narr, ref,
                       inr(amt) if side == "D" else "", inr(amt) if side == "C" else "", inr(bal)])
    ws.append([])
    ws.append(["", "", "**This is a computer generated statement**"])
    wb.save(path)
    return rows


def make_hdfc_csv(path):
    rows = make_rows(seed=11, start_bal=80000)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("HDFC BANK Ltd.,Statement of accounts\n")
        fh.write("Account No :,50100123456789\n")
        fh.write("\n")
        fh.write("Date,Narration,Chq./Ref.No.,Value Dt,Amount,Dr/Cr,Closing Balance\n")
        for i, (d, narr, side, amt, bal) in enumerate(rows):
            narr_csv = '"' + narr.replace('"', "'") + '"'
            fh.write(f'{d.strftime("%d/%m/%y")},{narr_csv},{"0000" + str(400000 + i)},{d.strftime("%d/%m/%y")},'
                     f'"{inr(amt)}",{"DR" if side == "D" else "CR"},"{inr(bal)}"\n')
    return rows


def wrap(text, width):
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        while len(w) > width:          # very long tokens
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(w[:width])
            w = w[width:]
        if len(cur) + len(w) + (1 if cur else 0) <= width:
            cur = (cur + " " + w).strip()
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def make_pdf(path):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfgen import canvas
    rows = make_rows(seed=23, start_bal=210000, extra_long=True)
    W, H = landscape(A4)
    c = canvas.Canvas(path, pagesize=(W, H))
    X_DATE, X_VDATE, X_NARR, X_REF = 30, 95, 160, 440
    R_WDL, R_DEP, R_BAL = 590, 690, 800
    pages = []
    page_rows = []
    # pre-compute pagination
    y_start, y_min, lead = H - 150, 70, 11
    y = y_start
    for r in rows:
        lines = wrap(r[1], 46)
        need = lead * len(lines) + 4
        if y - need < y_min:
            pages.append(page_rows)
            page_rows, y = [], y_start
        page_rows.append((r, lines))
        y -= need
    pages.append(page_rows)
    total = len(pages)
    for pno, prows in enumerate(pages, 1):
        c.setFont("Helvetica-Bold", 14)
        c.drawString(30, H - 40, "ICICI BANK LIMITED")
        c.setFont("Helvetica", 9)
        c.drawString(30, H - 56, "Account Holder: MR ROHAN MEHTA    Account No: XXXXXXXX4455    Savings Account")
        c.drawString(30, H - 68, "Statement of Account for the period 01/04/2025 to 31/03/2026")
        if pno == 1:
            c.drawString(30, H - 80, f"Opening Balance: {inr(210000)}")
        c.setFont("Helvetica-Bold", 9)
        hy = H - 120
        c.drawString(X_DATE, hy, "Txn Date")
        c.drawString(X_VDATE, hy, "Value Date")
        c.drawString(X_NARR, hy, "Narration")
        c.drawString(X_REF, hy, "Chq/Ref No")
        c.drawRightString(R_WDL, hy, "Withdrawal")
        c.drawRightString(R_DEP, hy, "Deposit")
        c.drawRightString(R_BAL, hy, "Balance")
        c.line(25, hy - 4, W - 25, hy - 4)
        c.setFont("Helvetica", 8)
        y = y_start
        for k, ((d, narr, side, amt, bal), lines) in enumerate(prows):
            ds = d.strftime("%d/%m/%Y")
            c.drawString(X_DATE, y, ds)
            c.drawString(X_VDATE, y, ds)
            c.drawString(X_REF, y, f"S{7000000 + pno * 100 + k}")
            if side == "D":
                c.drawRightString(R_WDL, y, inr(amt))
            else:
                c.drawRightString(R_DEP, y, inr(amt))
            c.drawRightString(R_BAL, y, inr(bal))
            for li, ln in enumerate(lines):
                c.drawString(X_NARR, y - li * lead, ln)
            y -= lead * len(lines) + 4
        c.setFont("Helvetica", 7)
        c.drawString(30, 40, "This is a computer generated statement and does not require a signature.")
        c.drawRightString(W - 30, 40, f"Page {pno} of {total}")
        c.showPage()
    c.save()
    return rows


def lock_pdf(src, dst, password):
    from pypdf import PdfReader, PdfWriter
    r = PdfReader(src)
    w = PdfWriter()
    for p in r.pages:
        w.add_page(p)
    w.encrypt(user_password=password, owner_password=password + "_owner", algorithm="AES-128")
    with open(dst, "wb") as fh:
        w.write(fh)


if __name__ == "__main__":
    a = make_sbi_excel(os.path.join(HERE, "SBI_9723_FY25-26.xlsx"))
    b = make_hdfc_csv(os.path.join(HERE, "HDFC_6789_FY25-26.csv"))
    c = make_pdf(os.path.join(HERE, "ICICI_4455_FY25-26.pdf"))
    lock_pdf(os.path.join(HERE, "ICICI_4455_FY25-26.pdf"), os.path.join(HERE, "ICICI_4455_FY25-26_locked.pdf"), "ROHA1985")
    print(f"SBI rows {len(a)}, HDFC rows {len(b)}, PDF rows {len(c)}")
