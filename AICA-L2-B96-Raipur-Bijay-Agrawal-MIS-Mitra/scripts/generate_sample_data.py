"""
Generate FICTIONAL demo data for MIS Mitra, laid out like Tally Prime Excel exports.

Company : ABC Steel Traders (Demo) - a made-up steel trading firm in Raipur
Period  : FY 2025-26 (1-Apr-2025 to 31-Mar-2026)

Files written to ../sample-data/:
  1_Sales_Register.xlsx       voucher-wise columnar sales register
  2_Purchase_Register.xlsx    voucher-wise columnar purchase register
  3_Bills_Receivable.xlsx     outstanding bills as on 31-Mar-2026
  4_Trial_Balance.xlsx        condensed (primary group) trial balance + closing stock memo

A few deliberate data issues are planted (duplicate voucher numbers, wrong GST rate,
missing GSTIN on large invoices) so the "Exceptions" checks have something to find.

All names, GSTINs and amounts are invented. Run:  python scripts/generate_sample_data.py
"""
import random
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

random.seed(2026)
OUT = Path(__file__).resolve().parent.parent / "sample-data"
OUT.mkdir(exist_ok=True)

COMPANY = "ABC Steel Traders (Demo)"
ADDRESS = "Raipur, Chhattisgarh"
FY_START, FY_END = date(2025, 4, 1), date(2026, 3, 31)
AS_ON = FY_END

# Steel demand: soft in monsoon, strong in Q4 (index per month Apr..Mar)
SEASON = [1.00, 1.05, 0.95, 0.78, 0.74, 0.82, 0.98, 1.02, 1.08, 1.18, 1.22, 1.34]

def fake_gstin(state_code, i):
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    pan = "".join(random.choice(letters) for _ in range(5)) + f"{random.randint(1000, 9999)}" + random.choice(letters)
    return f"{state_code}{pan}1Z{random.choice('123456789')}"

# (name, state code, weight) - weight drives customer concentration
CUSTOMERS = [
    ("Alpha Fabrication Works", "22", 16), ("Beta Infra Projects", "22", 11),
    ("Gamma Structurals", "21", 9), ("Delta Roofing Solutions", "22", 7),
    ("Epsilon Builders", "22", 6), ("Zeta Engineering Co", "27", 5),
    ("Eta Pipes & Fittings", "22", 4.5), ("Theta Constructions", "23", 4),
    ("Iota Agro Equipments", "22", 3.5), ("Kappa Gates & Grills", "22", 3.2),
    ("Lambda Warehousing", "21", 3), ("Mu Steel Furniture", "22", 2.8),
    ("Nu Transmission Towers", "23", 2.6), ("Xi Housing Society Works", "22", 2.4),
    ("Omicron Industries", "22", 2.2), ("Pi Fabricators", "22", 2.0),
    ("Rho Poultry Sheds", "22", 1.8), ("Sigma Shuttering Works", "27", 1.6),
    ("Tau Contractors", "22", 1.4), ("Upsilon Welding Shop", "22", 1.2),
    ("Phi Hardware Stores", "22", 1.0), ("Chi Solar Structures", "21", 1.0),
    ("Psi Interiors", "22", 0.8), ("Omega Tractor Trolleys", "22", 0.8),
    ("Walk-in Customer - Ravi Traders", None, 0.6),
]
CUST = [(n, (fake_gstin(s, i) if s else ""), s or "22", w) for i, (n, s, w) in enumerate(CUSTOMERS)]

SUPPLIERS = [
    ("Mega Steel Distributors", "22", 30), ("Prime Rolling Mills", "22", 22),
    ("Eastern TMT Depot", "21", 15), ("Central Pipes Ltd", "23", 12),
    ("National Sheet Traders", "22", 10), ("Western Coil Centre", "27", 7),
    ("Raipur Wire Products", "22", 4),
]
SUPP = [(n, fake_gstin(s, i), s, w) for i, (n, s, w) in enumerate(SUPPLIERS)]

def months():
    d = FY_START
    for i in range(12):
        y, m = d.year + (d.month - 1 + i) // 12, (d.month - 1 + i) % 12 + 1
        start = date(y, m, 1)
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        yield i, start, (nxt - start).days

def gst_split(taxable, state, rate=0.18):
    if state == "22":  # intra-state (Chhattisgarh)
        c = round(taxable * rate / 2, 2)
        return c, c, 0.0
    return 0.0, 0.0, round(taxable * rate, 2)

# ---------------- Sales ----------------
sales = []
vno = 0
for mi, mstart, ndays in months():
    n = int(40 * SEASON[mi])
    for _ in range(n):
        d = mstart + timedelta(days=random.randrange(ndays))
        if d.weekday() == 6:  # no Sunday billing
            d -= timedelta(days=1)
        name, gstin, state, _ = random.choices(CUST, weights=[c[3] for c in CUST])[0]
        taxable = round(random.uniform(1.2, 8.5) * 100000 * (0.4 if not gstin else 1), 0)
        vno += 1
        sales.append(dict(date=d, party=name, vtype="Sales", vno=f"ABC/25-26/{vno:04d}",
                          gstin=gstin, state=state, taxable=taxable))
sales.sort(key=lambda r: r["date"])
for i, r in enumerate(sales, 1):
    r["vno"] = f"ABC/25-26/{i:04d}"
    r["cgst"], r["sgst"], r["igst"] = gst_split(r["taxable"], r["state"])

# planted issues
for r in random.sample(sales[50:400], 3):          # GST charged at 12% instead of 18%
    r["cgst"], r["sgst"], r["igst"] = gst_split(r["taxable"], r["state"], 0.12)
for a, b in [(120, 121), (305, 306)]:                # duplicate voucher numbers
    sales[b]["vno"] = sales[a]["vno"]
# out-of-state customer billed with CGST+SGST instead of IGST (wrong tax type)
oos = [r for r in sales[200:] if r["state"] != "22" and r["gstin"]][:1]
for r in oos:
    r["cgst"], r["sgst"], r["igst"] = gst_split(r["taxable"], "22")
for r in sales:
    r["gross"] = round(r["taxable"] + r["cgst"] + r["sgst"] + r["igst"], 2)

# ---------------- Purchases ----------------
total_sales_taxable = sum(r["taxable"] for r in sales)
purch_target = total_sales_taxable * 0.955
purchases = []
for mi, mstart, ndays in months():
    n = int(14 * SEASON[mi])
    # buy slightly ahead of demand
    share = SEASON[min(mi + 1, 11)] / sum(SEASON)
    month_amt = purch_target * share
    amts = [random.uniform(0.6, 1.4) for _ in range(n)]
    k = month_amt / sum(amts)
    for a in amts:
        d = mstart + timedelta(days=random.randrange(ndays))
        name, gstin, state, _ = random.choices(SUPP, weights=[s[3] for s in SUPP])[0]
        purchases.append(dict(date=d, party=name, vtype="Purchase",
                              vno=f"{name.split()[0][:3].upper()}/{random.randint(1000, 9999)}",
                              gstin=gstin, state=state, taxable=round(a * k, 0)))
purchases.sort(key=lambda r: r["date"])
# scale exactly to target, then GST
scale = purch_target / sum(r["taxable"] for r in purchases)
for r in purchases:
    r["taxable"] = round(r["taxable"] * scale, 0)
    r["cgst"], r["sgst"], r["igst"] = gst_split(r["taxable"], r["state"])
    r["gross"] = round(r["taxable"] + r["cgst"] + r["sgst"] + r["igst"], 2)

def write_register(path, title, rows, kind):
    wb = Workbook(); ws = wb.active; ws.title = title
    ws.append([COMPANY]); ws["A1"].font = Font(bold=True, size=13)
    ws.append([ADDRESS]); ws.append([title]); ws["A3"].font = Font(bold=True)
    ws.append(["1-Apr-2025 to 31-Mar-2026"]); ws.append([])
    led = "Sales - GST 18%" if kind == "S" else "Purchase - GST 18%"
    tag = "Output" if kind == "S" else "Input"
    hdr = ["Date", "Particulars", "Voucher Type", "Voucher No.", "GSTIN/UIN", "Gross Total",
           led, f"CGST {tag} @9%", f"SGST {tag} @9%", f"IGST {tag} @18%"]
    ws.append(hdr)
    for c in ws[6]: c.font = Font(bold=True)
    for r in rows:
        ws.append([r["date"], r["party"], r["vtype"], r["vno"], r["gstin"], r["gross"],
                   r["taxable"], r["cgst"] or None, r["sgst"] or None, r["igst"] or None])
        ws.cell(ws.max_row, 1).number_format = "d-mmm-yy"
    ws.append(["", "Grand Total", "", "", "",
               round(sum(r["gross"] for r in rows), 2), round(sum(r["taxable"] for r in rows), 2),
               round(sum(r["cgst"] for r in rows), 2), round(sum(r["sgst"] for r in rows), 2),
               round(sum(r["igst"] for r in rows), 2)])
    for c in ws[ws.max_row]: c.font = Font(bold=True)
    for col, w in zip("ABCDEFGHIJ", [11, 32, 12, 16, 18, 14, 16, 14, 14, 14]):
        ws.column_dimensions[col].width = w
    wb.save(path)

write_register(OUT / "1_Sales_Register.xlsx", "Sales Register", sales, "S")
write_register(OUT / "2_Purchase_Register.xlsx", "Purchase Register", purchases, "P")

# ---------------- Bills receivable ----------------
SLOW = {"Gamma Structurals", "Nu Transmission Towers", "Sigma Shuttering Works"}
bills = []
for r in sales:
    age = (AS_ON - r["date"]).days
    p = 0.72 if age <= 30 else 0.38 if age <= 60 else 0.16 if age <= 90 else 0.05 if age <= 180 else 0.01
    if r["party"] in SLOW:
        p = min(1, p * 3 + 0.12)
    if random.random() < p:
        pending = r["gross"] if random.random() < 0.8 else round(r["gross"] * random.uniform(0.2, 0.7), 2)
        due = r["date"] + timedelta(days=45)
        bills.append(dict(date=r["date"], ref=r["vno"], party=r["party"], amt=pending, due=due,
                          od=max(0, (AS_ON - due).days)))
wb = Workbook(); ws = wb.active; ws.title = "Bills Receivable"
ws.append([COMPANY]); ws["A1"].font = Font(bold=True, size=13)
ws.append([ADDRESS]); ws.append(["Bills Receivable"]); ws.append(["As on 31-Mar-2026"]); ws.append([])
ws.append(["Date", "Ref. No.", "Party's Name", "Pending Amount", "Due on", "Overdue by days"])
for c in ws[6]: c.font = Font(bold=True)
for b in bills:
    ws.append([b["date"], b["ref"], b["party"], b["amt"], b["due"], b["od"] or None])
    ws.cell(ws.max_row, 1).number_format = "d-mmm-yy"; ws.cell(ws.max_row, 5).number_format = "d-mmm-yy"
ws.append(["", "", "Grand Total", round(sum(b["amt"] for b in bills), 2)])
for c in ws[ws.max_row]: c.font = Font(bold=True)
for col, w in zip("ABCDEF", [11, 16, 32, 16, 11, 16]):
    ws.column_dimensions[col].width = w
wb.save(OUT / "3_Bills_Receivable.xlsx")
debtors = round(sum(b["amt"] for b in bills), 2)

# ---------------- Trial balance ----------------
S = round(sum(r["taxable"] for r in sales), 2)
P = round(sum(r["taxable"] for r in purchases), 2)
DE = round(S * 0.012, 2)           # freight inward, loading/unloading
IE = round(S * 0.028, 2)           # salary, rent, interest on CC, admin
II = round(S * 0.0021, 2)          # discount received, interest on FD
OPEN_STOCK, CLOSE_STOCK = 16200000.0, 21450000.0
CAPITAL, LOANS, CL, FA = 22000000.0, 26500000.0, 34200000.0, 15800000.0
cr_total = CAPITAL + LOANS + CL + S + II
dr_other = FA + P + DE + IE + OPEN_STOCK
CA = round(cr_total - dr_other, 2)
assert CA > debtors, (CA, debtors)

tb = [("Capital Account", None, CAPITAL), ("Loans (Liability)", None, LOANS),
      ("Current Liabilities", None, CL), ("Fixed Assets", FA, None),
      ("Current Assets", CA, None), ("Sales Accounts", None, S),
      ("Purchase Accounts", P, None), ("Direct Expenses", DE, None),
      ("Indirect Expenses", IE, None), ("Indirect Incomes", None, II),
      ("Opening Stock", OPEN_STOCK, None)]
wb = Workbook(); ws = wb.active; ws.title = "Trial Balance"
ws.append([COMPANY]); ws["A1"].font = Font(bold=True, size=13)
ws.append([ADDRESS]); ws.append(["Trial Balance"]); ws.append(["1-Apr-2025 to 31-Mar-2026"]); ws.append([])
ws.append(["Particulars", "Debit", "Credit"])
for c in ws[6]: c.font = Font(bold=True)
for row in tb:
    ws.append(list(row))
ws.append(["Grand Total", round(sum(r[1] or 0 for r in tb), 2), round(sum(r[2] or 0 for r in tb), 2)])
for c in ws[ws.max_row]: c.font = Font(bold=True)
ws.append([])
ws.append(["Closing Stock", CLOSE_STOCK, None])
ws.append(["(Closing stock as per stock summary - memo, not part of TB totals)"])
ws.column_dimensions["A"].width = 30; ws.column_dimensions["B"].width = 16; ws.column_dimensions["C"].width = 16
wb.save(OUT / "4_Trial_Balance.xlsx")

print(f"Sales invoices: {len(sales)}  taxable {S:,.0f}")
print(f"Purchase bills: {len(purchases)}  taxable {P:,.0f}")
print(f"Outstanding bills: {len(bills)}  total {debtors:,.0f}")
print(f"TB balanced: Dr {sum(r[1] or 0 for r in tb):,.2f}  Cr {sum(r[2] or 0 for r in tb):,.2f}")
