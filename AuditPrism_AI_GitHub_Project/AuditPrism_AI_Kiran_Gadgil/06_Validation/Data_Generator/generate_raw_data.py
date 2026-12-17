"""
AuditPrism AI - Stage 0: Raw data generator
Fictitious company: Shreeyash Engineering Pvt. Ltd., FY 2025-26 (1 Apr 2025 - 31 Mar 2026)

Creates a full set of messy, real-life-style raw files with PLANTED anomalies,
plus an answer key listing every anomaly the app should detect.

Run in Google Colab:  !python generate_raw_data.py
Needs: pandas, numpy, openpyxl, python-pptx, reportlab, matplotlib
       (in Colab: !pip install python-pptx reportlab)

All names, banks, GSTINs, PANs and account numbers are fictitious.
"""
import zlib
import os, random, math, datetime as dt
from collections import defaultdict
import numpy as np
import pandas as pd

SEED = 2026
random.seed(SEED); np.random.seed(SEED)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output" + ("_small" if os.environ.get("AP_SMALL") else ""))
SET_A = os.path.join(OUT, "Raw_Data_Set_A")
SET_B = os.path.join(OUT, "Raw_Data_Set_B_alternate_formats")
for d in (SET_A, SET_B):
    os.makedirs(d, exist_ok=True)

COMPANY = "Shreeyash Engineering Pvt. Ltd."
BANK = "Deccan Commercial Bank Ltd."
FY_START, FY_END = dt.date(2025, 4, 1), dt.date(2026, 3, 31)
SUB_END = dt.date(2026, 4, 15)          # subsequent period covered by some files
BOOKS_CLOSED = dt.date(2026, 4, 10)     # normal year-end entries are entered by this date
APPROVAL_LIMIT = 100000.00
HOLIDAYS = {dt.date(2025, 8, 15), dt.date(2025, 10, 2), dt.date(2026, 1, 26)}

ANSWER_KEY = []   # filled as anomalies are planted


def plant(aid, title, report, test, docs, detail, amount, dept, sensitivity, sia):
    ANSWER_KEY.append(dict(ID=aid, Anomaly=title, Report=report, Test=test,
                           Documents=docs, Details=detail, Amount_INR=round(amount, 2),
                           Department=dept, Sensitivity=sensitivity, SIA_anchor=sia))


# ---------------------------------------------------------------- calendar helpers
def is_working(d):
    return d.weekday() != 6 and d not in HOLIDAYS


def prev_working(d):
    while not is_working(d):
        d -= dt.timedelta(days=1)
    return d


def next_working(d):
    while not is_working(d):
        d += dt.timedelta(days=1)
    return d


def rand_working_day(start, end):
    while True:
        d = start + dt.timedelta(days=random.randint(0, (end - start).days))
        if is_working(d):
            return d


def month_ends():
    out, d = [], FY_START
    while d <= FY_END:
        nxt = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        out.append(nxt - dt.timedelta(days=1))
        d = nxt
    return out


MONTH_ENDS = month_ends()


def entry_date_for(pdate):
    """Normal entry (CPU) date: same day to 3 days later, never after books closed for FY entries."""
    e = pdate + dt.timedelta(days=random.choice([0, 0, 0, 1, 1, 2, 3]))
    if pdate <= FY_END and e > BOOKS_CLOSED:
        e = BOOKS_CLOSED
    while not is_working(e):          # staff do not key entries on Sundays or holidays
        e += dt.timedelta(days=1)
    return e


def amt(x):
    return round(float(x), 2)


def ugly(x, lo=0.97, hi=1.03):
    """Make an amount non-round (natural looking)."""
    v = x * random.uniform(lo, hi)
    v = math.floor(v) + random.choice([0, .25, .5, .75, .38, .62, .14, .86, .07])
    if abs(v - round(v, -3)) < 1:      # avoid accidental round thousands
        v += 137.45
    return amt(v)


# ---------------------------------------------------------------- chart of accounts
COA = [
    # code, name, FS line, MIS line, type
    ("110100", "Share Capital", "Share capital", "Net worth", "BS"),
    ("120100", "Reserves & Surplus", "Other equity", "Net worth", "BS"),
    ("210100", "Term Loan - Deccan Commercial Bank", "Long-term borrowings", "Borrowings", "BS"),
    ("220100", "Cash Credit - Deccan Commercial Bank", "Short-term borrowings", "Borrowings", "BS"),
    ("230100", "Trade Payables - Control", "Trade payables", "Trade payables", "BS"),
    ("230200", "Output GST Payable", "Other current liabilities", "Other current liabilities", "BS"),
    ("230400", "Provision for Expenses", "Other current liabilities", "Other current liabilities", "BS"),
    ("230500", "Provision for Gratuity", "Other current liabilities", "Other current liabilities", "BS"),
    ("310100", "Plant & Machinery", "Property, plant and equipment", "Fixed assets (net)", "BS"),
    ("310200", "Factory Building", "Property, plant and equipment", "Fixed assets (net)", "BS"),
    ("310300", "Furniture & Office Equipment", "Property, plant and equipment", "Fixed assets (net)", "BS"),
    ("310900", "Accumulated Depreciation", "Property, plant and equipment", "Fixed assets (net)", "BS"),
    ("320100", "Inventory - Raw Materials", "Inventories", "Inventories", "BS"),
    ("320200", "Inventory - Components", "Inventories", "Inventories", "BS"),
    ("320300", "Inventory - Finished Goods", "Inventories", "Inventories", "BS"),
    ("330100", "Trade Receivables - Control", "Trade receivables", "Trade receivables", "BS"),
    ("340100", "Bank - Deccan Commercial Bank CA 5021", "Cash and bank balances", "Cash and bank", "BS"),
    ("340200", "Cash on Hand", "Cash and bank balances", "Cash and bank", "BS"),
    ("350100", "Input GST Credit", "Other current assets", "Other current assets", "BS"),
    ("350300", "Prepaid Expenses", "Other current assets", "Other current assets", "BS"),
    ("350400", "Export Incentive Receivable", "Other current assets", "Other current assets", "BS"),
    ("399999", "Suspense Account", "Other current assets", "Other current assets", "BS"),
    ("410100", "Sales - Domestic", "Revenue from operations", "Revenue", "PL"),
    ("410200", "Sales - Export", "Revenue from operations", "Revenue", "PL"),
    ("420200", "Export Incentive", "Other income", "Other income", "PL"),
    ("510100", "Purchase of Raw Materials", "Cost of materials consumed", "Material cost", "PL"),
    ("510200", "Purchase of Components", "Cost of materials consumed", "Material cost", "PL"),
    ("510300", "Freight Inward", "Cost of materials consumed", "Material cost", "PL"),
    ("520100", "Change in Inventory - Materials", "Cost of materials consumed", "Material cost", "PL"),
    ("520200", "Change in Inventory - Finished Goods", "Changes in inventories of finished goods", "Material cost", "PL"),
    ("530100", "Salaries & Wages", "Employee benefits expense", "Employee cost", "PL"),
    ("530200", "Contribution to PF", "Employee benefits expense", "Employee cost", "PL"),
    ("530300", "Gratuity Expense", "Employee benefits expense", "Employee cost", "PL"),
    ("540100", "Power & Fuel", "Other expenses", "Other expenses", "PL"),
    ("540200", "Rent", "Other expenses", "Other expenses", "PL"),
    ("540300", "Repairs & Maintenance", "Other expenses", "Other expenses", "PL"),
    ("540400", "Consultancy Charges", "Other expenses", "Other expenses", "PL"),
    ("540500", "Travelling Expenses", "Other expenses", "Other expenses", "PL"),
    ("540600", "Miscellaneous Expenses", "Other expenses", "Other expenses", "PL"),
    ("540700", "Bank Charges", "Other expenses", "Other expenses", "PL"),
    ("540800", "Freight Outward", "Other expenses", "Other expenses", "PL"),
    ("550100", "Interest on Term Loan", "Finance costs", "Finance cost", "PL"),
    ("550200", "Interest on Cash Credit", "Finance costs", "Finance cost", "PL"),
    ("560100", "Depreciation", "Depreciation and amortisation", "Depreciation", "PL"),
    ("570100", "Inventory Write-off", "Other expenses", "Other expenses", "PL"),
]
GLNAME = {c[0]: c[1] for c in COA}

# ---------------------------------------------------------------- masters
FIRST = ["Mahesh", "Sunita", "Rahul", "Priya", "Sandeep", "Anita", "Vikas", "Meera", "Ajay", "Kavita",
         "Nitin", "Pooja", "Suresh", "Rekha", "Amol", "Swati", "Ramesh", "Deepa", "Ganesh", "Shilpa",
         "Prakash", "Neha", "Sachin", "Asha", "Vinod", "Manisha", "Rohit", "Snehal", "Yogesh", "Varsha"]
LAST = ["Patil", "Deshmukh", "Joshi", "Kulkarni", "Pawar", "Shinde", "Jadhav", "More", "Gaikwad", "Kale",
        "Bhosale", "Chavan", "Sawant", "Naik", "Kadam", "Thorat", "Mane", "Salunkhe", "Kamble", "Wagh"]
AREAS = ["Bhosari MIDC", "Chakan MIDC", "Pimpri", "Hadapsar", "Kothrud", "Talawade", "Ranjangaon MIDC",
         "Kharadi", "Wakad", "Baner", "Aundh", "Shivajinagar", "Bibwewadi", "Kondhwa", "Narhe"]
DEPTS = ["Accounts & Finance", "Purchase", "Sales & Marketing", "Treasury", "Materials / Stores", "Production", "HR"]


def acct_no():
    return "".join(random.choice("0123456789") for _ in range(12))


def pan(name_initial="A", ptype="C"):
    L = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    return "".join(random.choice(L) for _ in range(3)) + ptype + name_initial.upper() + \
        "".join(random.choice("0123456789") for _ in range(4)) + random.choice(L)


GST_CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
def gst_checksum(s14):
    tot = 0
    for i, ch in enumerate(s14):
        v = GST_CH.index(ch) * (2 if i % 2 else 1)
        tot += v // 36 + v % 36
    return GST_CH[(36 - tot % 36) % 36]


def gstin(p, state="27"):
    base = state + p + random.choice("123") + "Z"
    random.choice("0123456789ABCDEFGH")          # keeps the random sequence of earlier versions
    return base + gst_checksum(base)


R2 = random.Random(77)   # separate generator for v3 additions


# Employees
employees = []
for i in range(1, 31):
    fn, ln = FIRST[i - 1], LAST[(i * 7) % len(LAST)]
    employees.append(dict(EmpCode=f"E{i:03d}", Name=f"{fn} {ln}", Designation="Executive",
                          Department=random.choice(DEPTS),
                          Address=f"{random.randint(1, 99)}, {random.choice(['Lane', 'Society', 'Nagar', 'Colony'])} {random.randint(1, 20)}, {random.choice(AREAS)}, Pune",
                          BankAccount=acct_no(), IFSC=f"DCBL000{random.randint(1000, 9999)}",
                          DateOfJoining=dt.date(random.randint(2010, 2024), random.randint(1, 12), random.randint(1, 28))))
employees[0].update(Name="Mahesh Patil", Designation="Managing Director", Department="Management",
                    Address="Plot 12, Pashan-Sus Road, Pashan, Pune 411021")
employees[1].update(Name="Sunita Deshmukh", Designation="Whole-time Director", Department="Management")
employees[2].update(Designation="Chief Financial Officer", Department="Accounts & Finance")
employees[16].update(Name="Ramesh Kale", Designation="Purchase Executive", Department="Purchase",
                     Address="Flat 7, Shree Residency, Moshi, Pune 412105")
for e in employees[3:]:
    if e["Designation"] == "Executive":
        e["Designation"] = random.choice(["Executive", "Senior Executive", "Officer", "Manager", "Supervisor"])

# Vendors
VEND_NAMES = ["Shree Ganesh Traders", "Precision Castings", "Bharat Steel Suppliers", "Ajinkya Polymers",
              "Sahyadri Fasteners", "Deccan Bearings", "Omkar Tools & Dies", "Laxmi Industrial Gases",
              "Pune Power Distribution Co.", "Krishna Packaging", "Vighnaharta Electricals", "Shivam Hydraulics",
              "Mauli Engineering Works", "Navkar Metals", "Siddhi Logistics", "Rajhans Rubber Products",
              "Trimurti Pipes & Fittings", "Mangal Murti Enterprises", "Swami Samarth Transport", "Eagle Paints",
              "Unique Forgings", "Sai Leela Estates (Landlord)", "Vardhaman Copper Wires", "Sharada Consultants",
              "Patil Engineering Works", "Gajanan Machine Shop", "Matrix Automation Components", "Ashwini Chemicals",
              "Om Sai Services", "Kesari Freight Carriers", "Vishwakarma Welding", "Indrayani Springs",
              "Moraya Trading Co.", "Zenith Instruments", "Bhairavnath Packaging", "Sunrise Electronics",
              "Apex Gaskets", "Om Trading Co.", "Shubham Office Supplies", "Pragati Safety Equipment",
              "Sai Krupa Enterprises"]
VCAT = {}  # vendor -> category
mat_vendors = [1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 16, 17, 20, 21, 23, 25, 26, 27, 28, 31, 32, 33, 34, 35, 36, 37, 38, 40]
for i in range(1, 42):
    VCAT[f"V{i:04d}"] = "Material" if i in mat_vendors else "Service"
SERVICE_GL = {"V0008": "540100", "V0009": "540100", "V0015": "540800", "V0019": "510300", "V0022": "540200",
              "V0024": "540400", "V0029": "540300", "V0030": "540800", "V0039": "540600", "V0018": "540600",
              "V0041": "540400"}
vendors = []
for i, nm in enumerate(VEND_NAMES, start=1):
    code = f"V{i:04d}"
    p = pan(nm[0], "F" if "Works" in nm or "Shop" in nm else "C")
    vendors.append(dict(VendorCode=code, VendorName=nm,
                        Address=f"{random.choice(['Gat No', 'Plot', 'Shed', 'Survey No'])} {random.randint(10, 400)}, {random.choice(AREAS)}, Pune",
                        City="Pune", GSTIN=gstin(p), PAN=p, BankAccount=acct_no(),
                        IFSC=f"{random.choice(['DCBL', 'SHRB', 'MHCB', 'PNWB'])}000{random.randint(1000, 9999)}",
                        Category=VCAT[code], PaymentTermsDays=random.choice([45, 60, 60, 75]),
                        CreatedOn=dt.date(random.randint(2014, 2024), random.randint(1, 12), random.randint(1, 28)),
                        CreatedBy=random.choice(["AP01", "AP02", "PURCH01"])))
V = {v["VendorCode"]: v for v in vendors}
# planted vendor-master red flags
ghost, e17 = V["V0041"], employees[16]
ghost.update(BankAccount=e17["BankAccount"], IFSC=e17["IFSC"], Address="Flat 7, Shree Residency, Moshi, Pune 412105",
             CreatedOn=dt.date(2025, 11, 5), CreatedBy="PURCH01", PaymentTermsDays=7)
V["V0033"].update(BankAccount=V["V0007"]["BankAccount"], IFSC=V["V0007"]["IFSC"])
V["V0025"].update(Address="Plot 12, Pashan-Sus Road, Pashan, Pune 411021")
# --- v3: states, MSME, GSTIN plants, near-duplicate vendor
for v in vendors:
    v.update(State="Maharashtra", MSME="No", UdyamNo="")
for code, st, sc, city, addr in (("V0027", "Gujarat", "24", "Ahmedabad", "Plot 88, Naroda GIDC, Ahmedabad"), ("V0035", "Karnataka", "29", "Bengaluru", "No 14, Peenya Industrial Area, Bengaluru")):
    b = sc + V[code]["PAN"] + "1Z"; V[code].update(State=st, City=city, Address=addr, GSTIN=b + gst_checksum(b))
for i, (code, terms) in enumerate((("V0005", 30), ("V0013", 30), ("V0020", 30), ("V0031", 30), ("V0010", 75), ("V0016", 60))):
    V[code].update(MSME="Yes", UdyamNo=f"UDYAM-MH-26-{1234567 + i * 1111:07d}", PaymentTermsDays=terms)
g = V["V0034"]["GSTIN"]; V["V0034"]["GSTIN"] = g[:-1] + GST_CH[(GST_CH.index(g[-1]) + 7) % 36]       # wrong check digit
op = "AAKFM" + "4471" + "Q"; b = "27" + op + "1Z"; V["V0036"]["GSTIN"] = b + gst_checksum(b)           # PAN in GSTIN differs from PAN
dup_pan = "BBQCO" + "8823" + "K"; b = "27" + dup_pan + "1Z"
vendors.append(dict(VendorCode="V0042", VendorName="Om Sai Service", Address=V["V0029"]["Address"].replace(",", " ,", 1), City="Pune",
                    GSTIN=b + gst_checksum(b), PAN=dup_pan, BankAccount="".join(R2.choice("0123456789") for _ in range(12)), IFSC="SHRB0004417",
                    Category="Service", PaymentTermsDays=30, CreatedOn=dt.date(2026, 1, 12), CreatedBy="PURCH01", State="Maharashtra", MSME="No", UdyamNo=""))
V["V0042"] = vendors[-1]; VCAT["V0042"] = "Service"
plant("A91", "Near-duplicate vendor in the master", "A", "Near-duplicate vendors", "Vendor master",
      "V0042 'Om Sai Service' (created 12-Jan-2026 by PURCH01) has almost the same name and the same address as V0029 'Om Sai Services', with a different PAN and bank account. No transactions yet.",
      0, "Purchase", "Normal", "SIA 280, SIA 230")
plant("B91", "Invalid GSTINs in the vendor master", "B", "GST compliance", "Vendor master",
      "V0034 Bhairavnath Packaging: GSTIN check digit is wrong. V0036 Sunrise Electronics: the PAN inside the GSTIN does not match the vendor's PAN.",
      0, "Accounts & Finance", "Normal", "SIA 160")
plant("A05", "Ghost vendor: vendor bank account and address same as an employee", "A", "Vendor master red flags",
      "Vendor master; Employee master; Purchase register; Bank book",
      "V0041 Sai Krupa Enterprises has the same bank account and address as employee E017 Ramesh Kale (Purchase Executive). Created 05-Nov-2025 by PURCH01; 7-day payment terms; only consultancy invoices in Q4; did not respond to balance confirmation.",
      0, "Purchase", "Restricted", "SIA 280, SIA 230")
plant("A06", "Two vendors share one bank account", "A", "Vendor master red flags", "Vendor master",
      "V0007 Omkar Tools & Dies and V0033 Moraya Trading Co. have the same bank account and IFSC.",
      0, "Purchase", "Normal", "SIA 280, SIA 230")
plant("A07", "Undisclosed related-party vendor", "A", "Related-party matching", "Vendor master; Employee master",
      "V0025 Patil Engineering Works has the same address as the Managing Director Mahesh Patil (E001).",
      0, "Accounts & Finance", "Restricted", "SIA 280, SIA 160")

# Customers
CUST_NAMES = ["Kirti Auto Components", "Sahyog Motors", "Prime Agro Equipments", "Vertex Pumps", "Nova Compressors",
              "Trident Tractors", "Shakti Gensets", "Alpha Conveyors", "Mahalaxmi Infra Projects", "Orion Cranes",
              "Bluestar Valves (fictitious)", "Pioneer Rail Systems", "Garuda Earthmovers", "Sapphire Turbines",
              "Kalyani Fabricators", "Indus Water Systems", "Mehta Process Plants", "Rudra Boilers", "Surya Solar Structures",
              "Vayu Fans & Blowers", "Hindva Steel Structures", "Global Hydro Controls", "Nandi Forgings",
              "Atlas Machinery GmbH (Export)", "Gulf Industrial Trading LLC (Export)"]
customers = []
for i, nm in enumerate(CUST_NAMES, start=1):
    code = f"C{i:04d}"
    p = pan(nm[0])
    customers.append(dict(CustomerCode=code, CustomerName=nm,
                          Type="Export" if i >= 24 else "Domestic",
                          GSTIN="" if i >= 24 else gstin(p), CreditDays=random.choice([30, 45, 45, 60]),
                          City="Overseas" if i >= 24 else random.choice(["Pune", "Mumbai", "Nashik", "Aurangabad", "Kolhapur", "Satara"])))
C = {c["CustomerCode"]: c for c in customers}

# Items (standard cost per unit)
items = []
RM = [("RM-%03d" % i, n, u, r) for i, (n, u, r) in enumerate([
    ("MS Plate 10mm", "Kg", 68), ("MS Round Bar 25mm", "Kg", 72), ("SS Sheet 304 2mm", "Kg", 245), ("Aluminium Ingot", "Kg", 228),
    ("Copper Wire 2.5mm", "Kg", 790), ("Cast Iron Scrap", "Kg", 41), ("HR Coil 3mm", "Kg", 63), ("EN8 Bright Bar", "Kg", 88),
    ("Paint - Epoxy Primer", "Ltr", 410), ("Welding Electrodes", "Kg", 182), ("Industrial Oxygen", "Cyl", 320), ("MS Pipe 50NB", "Mtr", 465),
    ("Rubber Compound", "Kg", 205), ("PVC Granules", "Kg", 118), ("Hydraulic Oil", "Ltr", 165), ("Packing Wood", "Cft", 690),
    ("Corrugated Boxes", "Nos", 48), ("Brass Rod", "Kg", 560), ("Graphite Grease", "Kg", 290), ("Zinc Plating Chemical", "Ltr", 380)], start=1)]
CMP = [("CMP-%03d" % i, n, u, r) for i, (n, u, r) in enumerate([
    ("Ball Bearing 6205", "Nos", 145), ("Hex Bolt M12", "Nos", 9), ("Oil Seal 45x62", "Nos", 38), ("Hydraulic Cylinder 63mm", "Nos", 6800),
    ("Gear Box Assembly", "Nos", 18500), ("Coupling Spider", "Nos", 420), ("Pressure Gauge", "Nos", 780), ("Solenoid Valve", "Nos", 2350),
    ("Electric Motor 5HP", "Nos", 14800), ("V-Belt B52", "Nos", 310), ("Control Panel PCB", "Nos", 5200), ("Spring Washer Set", "Nos", 65)], start=1)]
FG = [("FG-%03d" % i, n, u, r) for i, (n, u, r) in enumerate([
    ("Hydraulic Power Pack HP-10", "Nos", 145000), ("Gear Pump Assembly GP-25", "Nos", 38500), ("Conveyor Drive Unit CD-5", "Nos", 212000),
    ("Valve Manifold Block VM-4", "Nos", 26800), ("Lifting Jack Assembly LJ-20", "Nos", 54000), ("Compressor Skid CS-15", "Nos", 386000),
    ("Agitator Shaft AS-3", "Nos", 71500), ("Spare Kit SK-Old Model", "Nos", 18200)], start=1)]
for code, n, u, r in RM:
    items.append(dict(ItemCode=code, Description=n, UOM=u, Class="Raw Materials", StdRate=r, GL="320100"))
for code, n, u, r in CMP:
    items.append(dict(ItemCode=code, Description=n, UOM=u, Class="Components", StdRate=r, GL="320200"))
for code, n, u, r in FG:
    items.append(dict(ItemCode=code, Description=n, UOM=u, Class="Finished Goods", StdRate=r, GL="320300"))
I = {it["ItemCode"]: it for it in items}
SLOW = {"RM-019", "CMP-011", "FG-008"}       # no movement during the year
LOC = {"Raw Materials": "Main Store - Bay A", "Components": "Component Store - Bay C", "Finished Goods": "FG Warehouse"}

# ---------------------------------------------------------------- journal engine
JOURNAL = []          # one row per GL line
DOC_SEQ = defaultdict(int)
DOC_BASE = {"KR": 5100000000, "KZ": 1500000000, "DR": 9000000000, "DZ": 1400000000, "SA": 100000000, "KG": 5200000000, "DG": 9100000000}


def new_doc(dtype):
    DOC_SEQ[dtype] += 1
    return str(DOC_BASE[dtype] + DOC_SEQ[dtype])


def post(dtype, pdate, lines, user, text, ref="", edate=None, vendor="", customer=""):
    """lines: list of (gl, signed amount: +Dr / -Cr, vendor, customer)"""
    tot = round(sum(l[1] for l in lines), 2)
    assert abs(tot) < 0.01, (dtype, pdate, text, tot, lines)
    doc = new_doc(dtype)
    ed = edate or entry_date_for(pdate)
    for gl, a, v, c in lines:
        JOURNAL.append(dict(DocNo=doc, DocType=dtype, PostingDate=pdate, EntryDate=ed, User=user, GL=gl,
                            Amount=amt(a), Vendor=v or "", Customer=c or "", Text=text, Ref=ref))
    return doc


# Opening balances (1-Apr-2025), Dr + / Cr -
OPENING = {"110100": -20000000, "210100": -40000000, "220100": -30000000, "230200": -2850000.00,
           "230400": -1850000.00, "310100": 142000000, "310200": 31000000, "310300": 7000000,
           "310900": -60000000, "340100": 11843250.55, "230500": -3850000.00, "340200": 48750.00, "350300": 950000.00}
# opening stock from item quantities
OPEN_QTY = {}
for it in items:
    if it["Class"] == "Finished Goods":
        q = random.randint(4, 14) if it["StdRate"] < 100000 else random.randint(2, 5)
    elif it["StdRate"] > 5000:
        q = random.randint(8, 30)
    elif it["StdRate"] > 300:
        q = random.randint(300, 900)
    else:
        q = random.randint(4000, 18000)
    OPEN_QTY[it["ItemCode"]] = q
for gl in ("320100", "320200", "320300"):
    OPENING[gl] = amt(sum(OPEN_QTY[c] * I[c]["StdRate"] for c in I if I[c]["GL"] == gl))

# opening vendor and customer open items
vendor_open = defaultdict(list)    # vendor -> list of [date, ref, amount outstanding (+ = we owe)]
cust_open = defaultdict(list)      # customer -> list of [date, ref, amount (+ = they owe)]
for v in vendors:
    code = v["VendorCode"]
    if code in ("V0041", "V0022"):
        continue
    for k in range(random.randint(1, 3)):
        vendor_open[code].append([dt.date(2025, 3, random.randint(1, 28)), f"OB/{code}/{k + 1}", ugly(random.uniform(60000, 900000))])
vendor_open["V0019"] = [[dt.date(2023, 8, 14), "ADV/V0019/2023", -340000.00]]          # old debit balance (advance)
for c in customers:
    code = c["CustomerCode"]
    for k in range(random.randint(1, 3)):
        cust_open[code].append([dt.date(2025, 3, random.randint(1, 28)) - dt.timedelta(days=random.randint(0, 40)),
                                f"OB/{code}/{k + 1}", ugly(random.uniform(250000, 2600000))])
cust_open["C0015"] = [[dt.date(2024, 11, 20), "ADV/C0015/2024", -210000.00]]           # old credit balance (advance)
OPENING["230100"] = -amt(sum(x[2] for v in vendor_open.values() for x in v))
OPENING["330100"] = amt(sum(x[2] for c in cust_open.values() for x in c))
OPENING["120100"] = -amt(sum(OPENING.values()))     # balancing figure: retained earnings
assert abs(sum(OPENING.values())) < 0.01
plant("B07", "Creditor with old debit balance", "B", "Sign anomalies (sub-ledger)", "Creditors ledger",
      "V0019 Swami Samarth Transport shows a debit balance of Rs 3,40,000 (advance of Aug-2023) with no movement during the year.",
      340000, "Purchase", "Normal", "SIA 230")
plant("B08", "Debtor with old credit balance", "B", "Sign anomalies (sub-ledger)", "Debtors ledger",
      "C0015 Kalyani Fabricators shows a credit balance of Rs 2,10,000 (advance of Nov-2024) with no movement during the year.",
      210000, "Sales & Marketing", "Normal", "SIA 230")

# ---------------------------------------------------------------- purchases (vendor invoices)
PURCHASES = []          # purchase register rows
STOCK_TX = []           # stock ledger movements (qty +in / -out)
GRN_SEQ = [70000]
INVNO_SEQ = defaultdict(lambda: random.randint(100, 900))


def vendor_inv_no(code):
    INVNO_SEQ[code] += random.randint(1, 9)
    style = zlib.crc32(code.encode()) % 4   # fixed per vendor, the same on every run (Python's hash() is not)
    n = INVNO_SEQ[code]
    return [f"INV-{n}", f"{V[code]['VendorName'][:2].upper()}/25-26/{n}", f"{n}/2025-26", f"TI{n:05d}"][style]


def purchase_invoice(code, idate, taxable, item=None, qty=None, rate=None, user=None, grn=True, invno=None,
                     in_register=True, gl=None, text=None, edate=None):
    gst = amt(taxable * 0.18)
    total = amt(taxable + gst)
    invno = invno or vendor_inv_no(code)
    if gl is None:
        gl = ("510100" if I[item]["Class"] == "Raw Materials" else "510200") if item else SERVICE_GL.get(code, "540600")
    grn_no = ""
    if item and grn:
        GRN_SEQ[0] += 1
        grn_no = f"GRN{GRN_SEQ[0]}"
    user = user or random.choice(["AP01", "AP01", "AP02"])
    txt = text or (f"{I[item]['Description']} {qty} {I[item]['UOM']}" if item else f"{GLNAME[gl]} - {V[code]['VendorName']}")
    doc = post("KR", idate, [(gl, taxable, code, ""), ("350100", gst, code, ""), ("230100", -total, code, "")],
               user, txt, ref=invno, vendor=code, edate=edate)
    vendor_open[code].append([idate, invno, total])
    if in_register:
        PURCHASES.append(dict(InvDate=idate, VendorCode=code, VendorName=V[code]["VendorName"], GSTIN=V[code]["GSTIN"],
                              InvoiceNo=invno, DocNo=doc, GRNNo=grn_no, ItemCode=item or "", Description=txt, Qty=qty or "",
                              Rate=rate or "", Taxable=amt(taxable), GST=gst, Total=total, Category=VCAT[code], GL=gl))
    if item and grn:
        rcv = max(idate - dt.timedelta(days=random.randint(0, 3)), FY_START)
        STOCK_TX.append(dict(Date=rcv, ItemCode=item, Type="GRN", Ref=grn_no, Qty=qty))
    return doc, total


mat_codes = [c for c in V if VCAT[c] == "Material" and c not in ("V0041",)]
rm_items = [c for c in I if I[c]["Class"] == "Raw Materials" and c not in SLOW]
cmp_items = [c for c in I if I[c]["Class"] == "Components" and c not in SLOW]
vendor_items = {c: random.sample(rm_items + cmp_items, k=random.randint(2, 4)) for c in mat_codes}


def mk_material_invoice(code, idate, target=None):
    target = target or 10 ** random.uniform(math.log10(14000), math.log10(1400000))
    cands = [c for c in vendor_items[code] if I[c]["StdRate"] * 2 <= target] or [min(vendor_items[code], key=lambda c: I[c]["StdRate"])]
    item = random.choice(cands)
    qty = max(1, int(round(target / I[item]["StdRate"])))
    rate = amt(target / qty)
    taxable = amt(qty * rate)
    return purchase_invoice(code, idate, taxable, item=item, qty=qty, rate=rate)


# regular material invoices
for _ in range(260 if os.environ.get("AP_SMALL") else 1020):
    d = rand_working_day(FY_START, FY_END)
    code = random.choice(mat_codes)
    if code == "V0025":
        pass
    mk_material_invoice(code, d)

# regular service invoices
for m_end in MONTH_ENDS:
    m_start = m_end.replace(day=1)
    purchase_invoice("V0009", prev_working(m_end - dt.timedelta(days=random.randint(2, 5))), ugly(random.uniform(380000, 520000)))   # power
    purchase_invoice("V0022", next_working(m_start + dt.timedelta(days=1)), 247650.00, text="Factory rent")   # rent (not round)
    purchase_invoice("V0008", rand_working_day(m_start, m_end), ugly(random.uniform(45000, 90000)))   # gases (power & fuel)
    for _ in range(random.randint(3, 6)):
        purchase_invoice(random.choice(["V0015", "V0030"]), rand_working_day(m_start, m_end), ugly(random.uniform(18000, 140000)))
    purchase_invoice("V0024", rand_working_day(m_start, m_end), ugly(random.uniform(60000, 180000)))  # consultancy
    for _ in range(random.randint(1, 3)):
        purchase_invoice(random.choice(["V0039", "V0018"]), rand_working_day(m_start, m_end), ugly(random.uniform(8000, 60000)))
    for _ in range(random.randint(2, 4)):  # freight inward via Siddhi Logistics
        purchase_invoice("V0015", rand_working_day(m_start, m_end), ugly(random.uniform(15000, 70000)), gl="510300")
    for _ in range(random.randint(1, 2)):
        purchase_invoice("V0029", rand_working_day(m_start, m_end), ugly(random.uniform(20000, 160000)))  # repairs (normal)

# --- planted: split invoices just below approval limit (V0001), March 2026
split_dates = [dt.date(2026, 3, 4), dt.date(2026, 3, 6), dt.date(2026, 3, 9), dt.date(2026, 3, 12), dt.date(2026, 3, 16)]
split_totals = [98200.00, 99450.00, 98975.00, 99750.00, 99120.00]
split_docs = []
for d, tot in zip(split_dates, split_totals):
    taxable = amt(tot / 1.18)
    item = "RM-001"
    rate = 69.40
    qty = int(taxable // rate)
    # force exact totals
    gst = amt(tot - taxable)
    invno = vendor_inv_no("V0001")
    GRN_SEQ[0] += 1
    grn_no = f"GRN{GRN_SEQ[0]}"
    doc = post("KR", d, [("510100", taxable, "V0001", ""), ("350100", gst, "V0001", ""), ("230100", -tot, "V0001", "")],
               "AP02", f"MS Plate 10mm {qty} Kg", ref=invno, vendor="V0001")
    vendor_open["V0001"].append([d, invno, tot])
    PURCHASES.append(dict(InvDate=d, VendorCode="V0001", VendorName=V["V0001"]["VendorName"], GSTIN=V["V0001"]["GSTIN"],
                          InvoiceNo=invno, DocNo=doc, GRNNo=grn_no, ItemCode=item, Description=f"MS Plate 10mm {qty} Kg",
                          Qty=qty, Rate=rate, Taxable=taxable, GST=gst, Total=tot, Category="Material", GL="510100"))
    STOCK_TX.append(dict(Date=d, ItemCode=item, Type="GRN", Ref=grn_no, Qty=qty))
    split_docs.append(invno)
plant("A01", "Invoice splitting just below approval limit", "A", "Threshold / just-below-limit test",
      "Purchase register; GL dump",
      f"V0001 Shree Ganesh Traders: 5 invoices of Rs 98,200 to Rs 99,750 (total Rs {sum(split_totals):,.0f}) between 04-Mar-2026 and 16-Mar-2026, each below the Rs 1,00,000 approval limit. Invoices: {', '.join(split_docs)}.",
      sum(split_totals), "Purchase", "Normal", "SIA 280, SIA 230")

# --- planted: duplicate invoices
dup_details = []
for code, mode in (("V0005", "exact"), ("V0011", "near"), ("V0016", "sameday")):
    d = rand_working_day(dt.date(2025, 6, 1), dt.date(2025, 12, 20))
    item = vendor_items[code][0]
    rate = amt(I[item]["StdRate"] * 1.02)
    qty = int(round(184000 / rate))
    taxable = amt(qty * rate)
    invno = vendor_inv_no(code)
    purchase_invoice(code, d, taxable, item=item, qty=qty, rate=rate, invno=invno)
    if mode == "exact":
        d2, inv2 = next_working(d + dt.timedelta(days=10)), invno
    elif mode == "near":
        d2, inv2 = next_working(d + dt.timedelta(days=6)), invno.replace("-", "").replace("/", "")
        if inv2 == invno:
            inv2 = invno + " "
    else:
        d2, inv2 = d, vendor_inv_no(code)
    purchase_invoice(code, d2, taxable, item=item, qty=qty, rate=rate, invno=inv2, user="AP02")
    dup_details.append(f"{code} '{invno}' ({d:%d-%b-%Y}) and '{inv2.strip()}' ({d2:%d-%b-%Y}) for Rs {amt(taxable * 1.18):,.2f}")
plant("A02", "Duplicate vendor invoices (3 cases)", "A", "Duplicate testing", "Purchase register; GL dump",
      "; ".join(dup_details) + ". First: exact same invoice number; second: invoice number differs only by punctuation; third: same amount, same day, different invoice number.",
      0, "Purchase", "Normal", "SIA 280, SIA 230")

# --- planted: material invoices without GRN (V0023)
nogrn = []
for _ in range(4):
    d = rand_working_day(dt.date(2025, 9, 1), dt.date(2026, 2, 28))
    item = vendor_items["V0023"][0]
    rate = amt(I[item]["StdRate"] * 1.03)
    qty = int(round(random.uniform(150000, 320000) / rate))
    doc, tot = purchase_invoice("V0023", d, amt(qty * rate), item=item, qty=qty, rate=rate, grn=False)
    nogrn.append(f"{d:%d-%b-%Y} Rs {tot:,.2f}")
plant("A10", "Material invoices without GRN", "A", "Invoice without goods receipt", "Purchase register; Stock ledger",
      f"V0023 {V['V0023']['VendorName']}: 4 material invoices have no GRN number and no matching receipt in the stock ledger: " + "; ".join(nogrn) + ".",
      0, "Purchase", "Normal", "SIA 280, SIA 230")

# --- planted: Benford distortion: repairs invoices from V0029 clustered in 40,000-59,999
for _ in range(32):
    d = rand_working_day(FY_START, FY_END)
    purchase_invoice("V0029", d, amt(random.uniform(40000, 59999)), text="Repairs & maintenance - machine shop")
plant("A11", "Benford's Law deviation in Repairs & Maintenance", "A", "Benford's Law (first digit)",
      "GL dump (GL 540300); Purchase register",
      "32 invoices from V0029 Om Sai Services with taxable values between Rs 40,000 and Rs 59,999: first digits 4 and 5 are heavily over-represented in GL 540300.",
      0, "Purchase", "Normal", "SIA 280, SIA 230")

# --- planted: related party vendor V0025 regular material supplies (already in mat_codes); add a few large ones
for _ in range(6):
    mk_material_invoice("V0025", rand_working_day(FY_START, FY_END), target=random.uniform(450000, 900000))

# --- planted: ghost vendor consultancy invoices
ghost_inv = []
for d in (dt.date(2025, 12, 11), dt.date(2026, 1, 14), dt.date(2026, 2, 12), dt.date(2026, 3, 11)):
    doc, tot = purchase_invoice("V0041", d, ugly(random.uniform(480000, 620000)), text="Consultancy - process improvement", user="AP02")
    ghost_inv.append(tot)
ANSWER_KEY[[a["ID"] for a in ANSWER_KEY].index("A05")]["Amount_INR"] = amt(sum(ghost_inv))

# --- planted: invoice in GL but missing from purchase register (V0007)
miss_date = dt.date(2025, 10, 17)
item = vendor_items["V0007"][0]
rate = amt(I[item]["StdRate"])
qty = int(round(200000 / rate))
doc, miss_tot = purchase_invoice("V0007", miss_date, amt(qty * rate), item=item, qty=qty, rate=rate, in_register=False)
plant("B05", "Vendor invoice booked in GL but missing from purchase register", "B", "Register vs ledger",
      "Purchase register; GL dump", f"Document {doc} dated 17-Oct-2025, V0007 Omkar Tools & Dies, Rs {miss_tot:,.2f}, is posted in the GL but not listed in the purchase register.",
      miss_tot, "Accounts & Finance", "Normal", "SIA 230")

# ---------------------------------------------------------------- sales
SALES = []
fg_active = [c for c in I if I[c]["Class"] == "Finished Goods" and c not in SLOW]
dom_customers = [c for c in C if C[c]["Type"] == "Domestic" and c != "C0015"]
exp_customers = [c for c in C if C[c]["Type"] == "Export"]
SINV = [250100]


def sales_invoice(code, idate, item, qty, rate=None, user=None, edate=None, text=None):
    rate = rate or amt(I[item]["StdRate"] * random.uniform(1.05, 1.5))
    taxable = amt(qty * rate)
    export = C[code]["Type"] == "Export"
    gst = 0.0 if export else amt(taxable * 0.18)
    total = amt(taxable + gst)
    SINV[0] += 1
    invno = f"SE/25-26/{SINV[0]}" if idate <= FY_END else f"SE/26-27/{SINV[0] - 250000}"
    lines = [("330100", total, "", code), ("410200" if export else "410100", -taxable, "", code)]
    if gst:
        lines.append(("230200", -gst, "", code))
    doc = post("DR", idate, lines, user or random.choice(["AR01", "AR01", "AR02"]),
               text or f"{I[item]['Description']} x {qty}", ref=invno, customer=code, edate=edate) if idate <= FY_END else None
    if idate <= FY_END:
        cust_open[code].append([idate, invno, total])
    SALES.append(dict(InvDate=idate, InvoiceNo=invno, DocNo=doc or "", CustomerCode=code, CustomerName=C[code]["CustomerName"],
                      GSTIN=C[code]["GSTIN"], Type="Invoice", ItemCode=item, Qty=qty, Rate=rate, Taxable=taxable,
                      GST=gst, Total=total, RefInvoice="", Remarks=""))
    STOCK_TX.append(dict(Date=idate, ItemCode=item, Type="DISPATCH", Ref=invno, Qty=-qty))
    return invno, total, taxable


def credit_note(code, cdate, ref_inv, taxable, reason, user="AR01"):
    export = C[code]["Type"] == "Export"
    gst = 0.0 if export else amt(taxable * 0.18)
    total = amt(taxable + gst)
    cn = f"CN/{'25-26' if cdate <= FY_END else '26-27'}/{random.randint(100, 999)}"
    doc = ""
    if cdate <= FY_END:
        lines = [("330100", -total, "", code), ("410200" if export else "410100", taxable, "", code)]
        if gst:
            lines.append(("230200", gst, "", code))
        doc = post("DG", cdate, lines, user, f"Credit note - {reason}", ref=cn, customer=code)
        cust_open[code].append([cdate, cn, -total])
    SALES.append(dict(InvDate=cdate, InvoiceNo=cn, DocNo=doc, CustomerCode=code, CustomerName=C[code]["CustomerName"],
                      GSTIN=C[code]["GSTIN"], Type="Credit Note", ItemCode="", Qty="", Rate="", Taxable=-taxable,
                      GST=-gst, Total=-total, RefInvoice=ref_inv, Remarks=reason))
    return cn, total


monthly_target = {}
for m_end in MONTH_ENDS:
    m_start = m_end.replace(day=1)
    n = random.randint(24, 27) if os.environ.get("AP_SMALL") else random.randint(54, 62)
    for _ in range(n):
        d = rand_working_day(m_start, m_end if m_end != FY_END else dt.date(2026, 3, 27))
        export = random.random() < 0.09
        code = random.choice(exp_customers if export else dom_customers)
        target = 10 ** random.uniform(math.log10(30000), math.log10(3000000))
        cands = [c for c in fg_active if I[c]["StdRate"] * 1.25 <= target] or ["FG-004"]
        item = random.choice(cands)
        qty = max(1, int(round(target / (I[item]["StdRate"] * 1.25))))
        sales_invoice(code, d, item, qty, rate=amt(target / qty))

# genuine credit notes through the year (quality claims on older invoices)
inv_rows = [s for s in SALES if s["Type"] == "Invoice"]
for s in random.sample(inv_rows, 14):
    cd = next_working(s["InvDate"] + dt.timedelta(days=random.randint(12, 40)))
    if cd > FY_END:
        continue
    credit_note(s["CustomerCode"], cd, s["InvoiceNo"], amt(s["Taxable"] * random.uniform(0.02, 0.06)), "Quality claim")

# --- planted: year-end cut-off. C0009 invoices 28-31 Mar reversed by CN in April
cut = []
for d, item, qty in ((dt.date(2026, 3, 28), "FG-006", 3), (dt.date(2026, 3, 30), "FG-003", 5), (dt.date(2026, 3, 31), "FG-001", 7)):
    invno, tot, taxable = sales_invoice("C0009", d, item, qty, rate=amt(I[item]["StdRate"] * 1.22), user="AR02")
    cut.append((invno, tot, taxable, d))
cut_tot = sum(c[1] for c in cut)
cut_taxable = sum(c[2] for c in cut)
for (invno, tot, taxable, d), cd in zip(cut, (dt.date(2026, 4, 3), dt.date(2026, 4, 6), dt.date(2026, 4, 8))):
    credit_note("C0009", cd, invno, taxable, "Material returned - order cancelled", user="AR02")
plant("B03", "Year-end cut-off: March sales reversed in April", "B", "Year-end cut-off",
      "Sales register (incl. 1-15 Apr 2026); GL dump; Debtor confirmation",
      f"C0009 Mahalaxmi Infra Projects: 3 invoices dated 28-31 Mar 2026 ({', '.join(c[0] for c in cut)}) for Rs {cut_tot:,.2f} (taxable Rs {cut_taxable:,.2f}) were fully reversed by credit notes dated 03-08 Apr 2026. Customer confirmation is lower by the same amount.",
      cut_tot, "Sales & Marketing", "Normal", "SIA 280, SIA 230")

# a few normal April 2026 invoices (subsequent period, sales register only)
for _ in range(18):
    d = rand_working_day(dt.date(2026, 4, 1), SUB_END)
    code = random.choice(dom_customers)
    item = random.choice(fg_active)
    sales_invoice(code, d, item, random.randint(1, 4))
# one normal April credit note on an older invoice (not a cut-off case)
old = [s for s in SALES if s["Type"] == "Invoice" and dt.date(2026, 1, 5) <= s["InvDate"] <= dt.date(2026, 2, 10) and s["CustomerCode"] != "C0009"][0]
credit_note(old["CustomerCode"], dt.date(2026, 4, 9), old["InvoiceNo"], amt(old["Taxable"] * 0.03), "Rate difference")

# renumber sales invoices so numbers run in date order (as a real ERP would)
GAP_N = 1150 if os.environ.get("AP_SMALL") else 1350


def renumber_sales():
    inv = sorted([x for x in SALES if x["Type"] == "Invoice"], key=lambda x: (x["InvDate"], x["InvoiceNo"]))
    mp, n25, n26 = {}, 1000, 1000
    for x in inv:
        if x["InvDate"] <= FY_END:
            n25 += 2 if n25 == GAP_N else 1; mp[x["InvoiceNo"]] = f"SE/25-26/{n25}"     # v3 planted: SE/25-26/1351 missing
        else:
            n26 += 1; mp[x["InvoiceNo"]] = f"SE/26-27/{n26 - 1000:04d}"
    for x in SALES:
        x["InvoiceNo"] = mp.get(x["InvoiceNo"], x["InvoiceNo"])
        x["RefInvoice"] = mp.get(x["RefInvoice"], x["RefInvoice"])
    for j in JOURNAL:
        if j["DocType"] == "DR":
            j["Ref"] = mp.get(j["Ref"], j["Ref"])
    for t in STOCK_TX:
        t["Ref"] = mp.get(t["Ref"], t["Ref"])
    for a in ANSWER_KEY:
        for o, nw in mp.items():
            a["Details"] = a["Details"].replace(o + ",", nw + ",").replace(o + ")", nw + ")")
    cns = sorted([x for x in SALES if x["Type"] == "Credit Note"], key=lambda x: x["InvDate"])
    c25 = c26 = 0
    for x in cns:
        if x["InvDate"] <= FY_END:
            c25 += 1; new = f"CN/25-26/{c25:03d}"
        else:
            c26 += 1; new = f"CN/26-27/{c26:03d}"
        for j in JOURNAL:
            if j["DocType"] == "DG" and j["Ref"] == x["InvoiceNo"] and j["DocNo"] == x["DocNo"]:
                j["Ref"] = new
        x["InvoiceNo"] = new


renumber_sales()
plant("A95", "Sales invoice number missing from the series", "A", "Gap and sequence", "Sales register",
      f"Sales invoice SE/25-26/{GAP_N + 1} is missing from the sales register; the series jumps from {GAP_N} to {GAP_N + 2}.", 0, "Sales & Marketing", "Normal", "SIA 280, SIA 230")

# export incentive (other income), quarterly
for d, a in ((dt.date(2025, 6, 30), 248365.40), (dt.date(2025, 9, 30), 251118.75), (dt.date(2025, 12, 31), 246902.15), (dt.date(2026, 3, 31), 253613.70)):
    post("SA", prev_working(d), [("350400", a, "", ""), ("420200", -a, "", "")], "GL01", "Export incentive (RoDTEP) accrued for quarter")

# ---------------------------------------------------------------- payroll, depreciation, interest, GST
SALARY_BASE = 4385000
for m_end in MONTH_ENDS:
    d = prev_working(m_end)
    sal = ugly(SALARY_BASE * random.uniform(0.97, 1.06))
    pf = ugly(sal * 0.12 * 0.42)
    post("SA", d, [("530100", sal, "", ""), ("340100", -sal, "", "")], "HR01", f"Salary transfer {d:%b-%y}", ref=f"SAL{d:%m%y}")
    post("SA", next_working(d + dt.timedelta(days=12)) if d != prev_working(FY_END) else d,
         [("530200", pf, "", ""), ("340100", -pf, "", "")], "HR01", f"PF contribution {d:%b-%y}", ref=f"PF{d:%m%y}")
    post("SA", d, [("560100", 1262500.00, "", ""), ("310900", -1262500.00, "", "")], "GL01", f"Depreciation {d:%b-%y}")
    ti = ugly(40000000 * 0.0975 / 12)
    ci = ugly(30000000 * 0.1050 / 12)
    post("SA", d, [("550100", ti, "", ""), ("340100", -ti, "", "")], "TREAS01", f"Interest on term loan {d:%b-%y}", ref="BANKDEBIT")
    post("SA", d, [("550200", ci, "", ""), ("340100", -ci, "", "")], "TREAS01", f"Interest on cash credit {d:%b-%y}", ref="BANKDEBIT")
    if m_end.month in (6, 9, 12, 3):
        post("SA", d, [("210100", 2500000.00, "", ""), ("340100", -2500000.00, "", "")], "TREAS01", f"Term loan instalment {d:%b-%y}", ref="BANKDEBIT")

# bank charges: debited monthly by bank; booked monthly except March (BRS item)
CHARGES = {}
for m_end in MONTH_ENDS:
    ch = ugly(random.uniform(2800, 5200))
    CHARGES[m_end] = ch
    if m_end != FY_END:
        post("SA", prev_working(m_end), [("540700", ch, "", ""), ("340100", -ch, "", "")], "TREAS01", f"Bank charges {m_end:%b-%y}", ref="BANKDEBIT")

# travelling (employee reimbursements via bank)
for _ in range(60):
    d = rand_working_day(FY_START, FY_END)
    a = ugly(random.uniform(4000, 38000))
    post("SA", d, [("540500", a, "", ""), ("340100", -a, "", "")], "AP01", f"Travel reimbursement - {random.choice(employees)['Name']}")


def gst_settlement():
    """Monthly: set off input against output; pay net on 20th of next month."""
    for i, m_end in enumerate(MONTH_ENDS):
        out = -sum(j["Amount"] for j in JOURNAL if j["GL"] == "230200" and j["DocType"] in ("DR", "DG") and j["PostingDate"].month == m_end.month and j["PostingDate"].year == m_end.year)
        inp = sum(j["Amount"] for j in JOURNAL if j["GL"] == "350100" and j["DocType"] == "KR" and j["PostingDate"].month == m_end.month and j["PostingDate"].year == m_end.year)
        setoff = amt(min(out, inp))
        d = prev_working(m_end)
        post("SA", d, [("230200", setoff, "", ""), ("350100", -setoff, "", "")], "GL01", f"GST input set-off {d:%b-%y}")
        net = amt(out - setoff)
        pay = next_working(m_end + dt.timedelta(days=20))
        if net > 0 and pay <= FY_END:
            post("SA", pay, [("230200", net, "", ""), ("340100", -net, "", "")], "TREAS01", f"GST paid for {m_end:%b-%y}", ref="GSTR3B")
    # opening GST liability paid in April
    post("SA", dt.date(2025, 4, 19), [("230200", 2850000.00, "", ""), ("340100", -2850000.00, "", "")], "TREAS01", "GST paid for Mar-25", ref="GSTR3B")


# --- v3 planted: purchase at a rate far above the usual rate for the item
pv_item = vendor_items["V0011"][0]; pv_rate = round(I[pv_item]["StdRate"] * 1.42, 2); pv_qty = max(1, int(round(450000 / pv_rate)))
pv_doc, _ = purchase_invoice("V0011", dt.date(2025, 12, 9), amt(pv_qty * pv_rate), item=pv_item, qty=pv_qty, rate=pv_rate)
plant("A92", "Purchase at a rate far above the usual rate", "A", "Price variance by item", "Purchase register",
      f"V0011 Vighnaharta Electricals invoice of 09-Dec-2025: {pv_qty} x {I[pv_item]['Description']} ({pv_item}) at Rs {pv_rate:,.2f}, about 42% above the usual rate of Rs {I[pv_item]['StdRate']:,.2f}. Excess paid about Rs {pv_qty * (pv_rate - I[pv_item]['StdRate']):,.0f}.",
      round(pv_qty * (pv_rate - I[pv_item]["StdRate"])), "Purchase", "Normal", "SIA 280, SIA 230")

# ---------------------------------------------------------------- vendor payments & customer receipts (bank)
BANKBOOK_META = {}     # doc -> dict(mode, chq)
CHQ = [400100]


def settle(open_items, pay_date, terms):
    due = [x for x in open_items if x[2] > 0 and x[0] + dt.timedelta(days=terms) <= pay_date]
    return due


def run_vendor_payments():
    d = FY_START
    fridays = []
    while d <= FY_END:
        if d.weekday() == 4:
            fridays.append(prev_working(d))
        d += dt.timedelta(days=1)
    for f in fridays:
        for code in sorted(vendor_open):
            if code == "V0019":
                continue
            terms = V[code]["PaymentTermsDays"]
            if V[code].get("MSME") == "Yes" and terms <= 45:
                terms -= 7          # MSME suppliers on 30-day terms are paid in the weekly run before the due date (MSMED Act s.15)
            due = settle(vendor_open[code], f, terms)
            if not due:
                continue
            total = amt(sum(x[2] for x in due))
            mode = "CHQ" if random.random() < 0.14 else ("RTGS" if total >= 200000 else "NEFT")
            chq = ""
            if mode == "CHQ":
                CHQ[0] += 3 if CHQ[0] == 400150 else 1      # v3 planted: cheque leaves 400151-400152 missing
                chq = str(CHQ[0])
            doc = post("KZ", f, [("230100", total, code, ""), ("340100", -total, code, "")], random.choice(["TREAS01", "TREAS02"]),
                       f"Payment to {V[code]['VendorName']}", ref=chq or f"UTR{random.randint(10**9, 10**10 - 1)}", vendor=code)
            BANKBOOK_META[doc] = dict(mode=mode, chq=chq, party=V[code]["VendorName"])
            for x in due:
                x[2] = 0.0


def run_customer_receipts():
    d = FY_START
    weds = []
    while d <= FY_END:
        if d.weekday() == 2:
            weds.append(prev_working(d))
        d += dt.timedelta(days=1)
    for w in weds:
        for code in sorted(cust_open):
            if code == "C0015":
                continue
            terms = C[code]["CreditDays"] + random.choice([0, 7, 14])
            items_ = [x for x in cust_open[code] if x[0] + dt.timedelta(days=terms) <= w and abs(x[2]) > 0]
            if not items_ or sum(x[2] for x in items_) <= 0:
                continue
            total = amt(sum(x[2] for x in items_))
            mode = "CHQ" if random.random() < 0.08 else "NEFT"
            doc = post("DZ", w, [("340100", total, "", code), ("330100", -total, "", code)], random.choice(["AR01", "TREAS01"]),
                       f"Receipt from {C[code]['CustomerName']}", ref=f"RCPT{random.randint(10**6, 10**7 - 1)}", customer=code)
            BANKBOOK_META[doc] = dict(mode=mode, chq="", party=C[code]["CustomerName"])
            for x in items_:
                x[2] = 0.0


run_vendor_payments()
# --- v3 planted: the same vendor paid twice
_kz = [j for j in JOURNAL if j["DocType"] == "KZ" and j["Vendor"] == "V0013" and j["GL"] == "340100" and dt.date(2025, 11, 1) <= j["PostingDate"] <= dt.date(2025, 11, 30)]
if _kz:
    _p = _kz[0]; _d2 = next_working(_p["PostingDate"] + dt.timedelta(days=2)); _amt = -_p["Amount"]
    _doc = post("KZ", _d2, [("230100", _amt, "V0013", ""), ("340100", -_amt, "V0013", "")], "TREAS02", f"Payment to {V['V0013']['VendorName']}", ref=f"UTR{R2.randint(10**9, 10**10 - 1)}", vendor="V0013")
    BANKBOOK_META[_doc] = dict(mode="NEFT" if _amt < 200000 else "RTGS", chq="", party=V["V0013"]["VendorName"])
    vendor_open["V0013"].append([_d2, "OVERPAID", -_amt])      # overpayment stays as a debit balance
    plant("A93", "Same vendor paid twice", "A", "Duplicate payments", "Bank book; Creditors ledger",
          f"V0013 {V['V0013']['VendorName']} was paid Rs {_amt:,.2f} on {_p['PostingDate']:%d-%b-%Y} and the same amount again on {_d2:%d-%b-%Y} (user TREAS02).",
          _amt, "Treasury", "Normal", "SIA 280, SIA 230")
plant("B93", "MSME suppliers paid after 45 days", "B", "MSME payments (s.43B(h))", "Vendor master; Creditors ledger",
      "MSME vendors V0010 Krishna Packaging (terms 75 days) and V0016 Rajhans Rubber Products (terms 60 days) are regularly paid after 45 days; invoices unpaid beyond 45 days at 31-Mar-2026 risk disallowance under s.43B(h) and interest under the MSMED Act.",
      0, "Accounts & Finance", "Normal", "SIA 160")
plant("A94", "Cheque numbers missing from the series", "A", "Gap and sequence", "Bank book",
      "Cheque numbers 400151 and 400152 are not recorded in the bank book (unaccounted cheque leaves).", 0, "Treasury", "Normal", "SIA 280, SIA 230")
run_customer_receipts()
# one cheque receipt deposited on 31-Mar-2026 (credited by bank on 02-Apr-2026)
_it = [x for x in cust_open["C0003"] if x[2] > 0][0]
_doc = post("DZ", FY_END, [("340100", _it[2], "", "C0003"), ("330100", -_it[2], "", "C0003")], "AR01",
            f"Receipt from {C['C0003']['CustomerName']}", ref="CHQ 118842", customer="C0003")
BANKBOOK_META[_doc] = dict(mode="CHQ", chq="", party=C["C0003"]["CustomerName"])
_it[2] = 0.0
gst_settlement()

# ---------------------------------------------------------------- planted journal-entry anomalies
# v3: risky narrations
for d, a, gl, u, txt in ((dt.date(2025, 10, 14), 86450.00, "540500", "GL02", "Personal expenses of director reimbursed - adjust later"),
                         (dt.date(2026, 2, 17), 127300.00, "540600", "GL01", "Payment to party to be identified - details awaited")):
    post("SA", d, [(gl, a, "", ""), ("230400", -a, "", "")], u, txt)
plant("A96", "Journals with risky narrations", "A", "Narration keyword search", "GL dump",
      "Manual journals with narrations 'Personal expenses of director reimbursed - adjust later' (Rs 86,450, GL02, 14-Oct-2025) and 'Payment to party to be identified - details awaited' (Rs 1,27,300, GL01, 17-Feb-2026).",
      213750, "Accounts & Finance", "Normal", "SIA 280")
# v3: gratuity - benefits paid, year-end provision (books) vs actuarial valuation
post("KZ", dt.date(2025, 9, 18), [("230500", 412300.00, "", ""), ("340100", -412300.00, "", "")], "TREAS01", "Gratuity paid to retired employee")
post("SA", dt.date(2026, 3, 31), [("530300", 1280000.00, "", ""), ("230500", -1280000.00, "", "")], "GL01", "Provision for gratuity for FY 2025-26 (estimate)")
GRAT = dict(opening=3850000.00, service=1048600.00, interest=273350.00, paid=412300.00, loss=240500.00, valued=28, rate=7.10, esc=8.0, attr=5.0)
GRAT["closing"] = round(GRAT["opening"] + GRAT["service"] + GRAT["interest"] - GRAT["paid"] + GRAT["loss"], 2)
GRAT["books"] = GRAT["opening"] - GRAT["paid"] + 1280000.00
plant("B92", "Gratuity provision differs from the actuarial valuation; valuation misses employees", "B", "Expert report: gratuity actuarial valuation",
      "Actuarial valuation report; Trial balance; Employee master",
      f"The actuary's closing liability is Rs {GRAT['closing']:,.2f}, but the books carry Rs {GRAT['books']:,.2f} (under-provided by Rs {GRAT['closing'] - GRAT['books']:,.2f}). The valuation covers 28 employees, while the employee master has 30 (E029 and E030 missing).",
      round(GRAT["closing"] - GRAT["books"], 2), "Accounts & Finance", "Normal", "SIA 230, SIA 270")

# round-sum JVs by RKSHARMA (provision for expenses)
round_jv = []
for d, a, gl, txt in ((dt.date(2025, 7, 31), 500000, "540400", "Consultancy provision as per MD instruction"),
                      (dt.date(2025, 9, 30), 250000, "540600", "Misc expenses adjustment"),
                      (dt.date(2025, 10, 31), 300000, "540400", "Provision - advisory fees"),
                      (dt.date(2025, 12, 31), 500000, "540600", "Year-end type adjustment"),
                      (dt.date(2026, 1, 31), 200000, "540400", "Consultancy provision"),
                      (dt.date(2026, 2, 28), 400000, "540600", "Misc adjustment as discussed"),
                      (dt.date(2026, 3, 25), 600000, "540400", "Consultancy provision as per MD instruction"),
                      (dt.date(2026, 3, 31), 1000000, "540600", "Provision for expenses - adjustment")):
    d2 = prev_working(d)
    doc = post("SA", d2, [(gl, float(a), "", ""), ("230400", -float(a), "", "")], "RKSHARMA", txt)
    round_jv.append(f"{doc} ({d2:%d-%b-%Y}) Rs {a:,.0f}")
plant("A03", "Round-sum manual journals by one user", "A", "Round-sum / even-amount test",
      "GL dump", "8 manual journals in round lakhs (Rs 2-10 lakh) debiting Consultancy/Misc expenses and crediting Provision for Expenses, all by user RKSHARMA; narrations include 'as per MD instruction' and 'adjustment': " + "; ".join(round_jv) + ".",
      3750000, "Accounts & Finance", "Normal", "SIA 280, SIA 230")

# weekend / holiday postings
wk = []
for d, a, gl, txt in ((dt.date(2025, 8, 15), 185430.50, "540600", "Misc expenses - festival"),
                      (dt.date(2025, 10, 2), 92640.00, "540300", "Repairs - urgent"),
                      (dt.date(2025, 11, 16), 264180.75, "540400", "Consultancy - adjustment"),
                      (dt.date(2026, 1, 26), 148225.00, "540600", "Misc expenses"),
                      (dt.date(2026, 2, 22), 311940.40, "540400", "Consultancy fees"),
                      (dt.date(2026, 3, 29), 226375.60, "540600", "Expenses adjustment")):
    doc = post("SA", d, [(gl, a, "", ""), ("230400", -a, "", "")], random.choice(["RKSHARMA", "GL02"]), txt, edate=d)
    wk.append(f"{doc} {d:%a %d-%b-%Y} Rs {a:,.2f}")
plant("A04", "Postings on Sundays and national holidays", "A", "Weekend / holiday postings", "GL dump",
      "6 manual journals posted and entered on a Sunday or national holiday (15 Aug, 2 Oct, 26 Jan): " + "; ".join(wk) + ". All other postings fall on working days.",
      sum([185430.50, 92640.00, 264180.75, 148225.00, 311940.40, 226375.60]), "Accounts & Finance", "Normal", "SIA 280, SIA 230")

# suspense account balance
post("SA", dt.date(2026, 2, 27), [("399999", 780000.00, "", ""), ("340100", -780000.00, "", "")], "TREAS02",
     "Amount debited - to be identified", ref="BANKDEBIT")
plant("B06", "Unexplained balance in suspense account at year end", "B", "Suspense / clearing account review",
      "Trial balance; GL dump", "GL 399999 Suspense Account carries Rs 7,80,000 at 31-Mar-2026 (bank debit of 27-Feb-2026 'to be identified').",
      780000, "Accounts & Finance", "Normal", "SIA 230")

# round tripping with V0038 Om Trading Co.
d_out, d_in = dt.date(2026, 2, 10), dt.date(2026, 2, 16)
doc1 = post("KZ", d_out, [("230100", 2500000.00, "V0038", ""), ("340100", -2500000.00, "V0038", "")], "TREAS02",
            "Advance to Om Trading Co.", ref=f"UTR{random.randint(10**9, 10**10 - 1)}", vendor="V0038")
BANKBOOK_META[doc1] = dict(mode="RTGS", chq="", party="Om Trading Co.")
doc2 = post("KZ", d_in, [("340100", 2500000.00, "V0038", ""), ("230100", -2500000.00, "V0038", "")], "TREAS02",
            "Refund of advance - Om Trading Co.", ref=f"UTR{random.randint(10**9, 10**10 - 1)}", vendor="V0038")
BANKBOOK_META[doc2] = dict(mode="RTGS", chq="", party="Om Trading Co.")
plant("A08", "Round-tripping of funds", "A", "Bank: same party out and back in", "Bank book; Bank statement; Creditors ledger",
      "Rs 25,00,000 paid by RTGS to V0038 Om Trading Co. on 10-Feb-2026 as 'advance' and received back from the same party on 16-Feb-2026 as 'refund'.",
      2500000, "Treasury", "Normal", "SIA 280")

# stale cheque issued Sep-2025 never presented (V0027)
CHQ[0] += 1
stale_chq = str(CHQ[0])
doc = post("KZ", dt.date(2025, 9, 12), [("230100", 85000.00, "V0027", ""), ("340100", -85000.00, "V0027", "")], "TREAS01",
           "Payment to Matrix Automation Components", ref=stale_chq, vendor="V0027")
BANKBOOK_META[doc] = dict(mode="CHQ", chq=stale_chq, party="Matrix Automation Components")
vendor_open["V0027"].append([dt.date(2025, 9, 12), "ON-ACCOUNT", -85000.00])

# ---------------------------------------------------------------- stock ledger: issues, production, adjustments
def build_stock():
    by_month = defaultdict(lambda: defaultdict(float))
    for t in STOCK_TX:
        if t["Type"] == "GRN":
            by_month[(t["Date"].year, t["Date"].month)][t["ItemCode"]] += t["Qty"]
    for m_end in MONTH_ENDS:
        key = (m_end.year, m_end.month)
        for code in rm_items + cmp_items:
            rec = by_month[key].get(code, 0)
            base = rec if rec else OPEN_QTY[code] * 0.05
            q = int(round(base * random.uniform(0.92, 1.02)))
            if q > 0:
                STOCK_TX.append(dict(Date=prev_working(m_end), ItemCode=code, Type="ISSUE-PROD", Ref=f"MIS{m_end:%m%y}", Qty=-q))
        # FG production = this month's dispatches x 1.0-1.05
        disp = defaultdict(float)
        for t in STOCK_TX:
            if t["Type"] == "DISPATCH" and t["Date"].year == m_end.year and t["Date"].month == m_end.month:
                disp[t["ItemCode"]] += -t["Qty"]
        for code, q in disp.items():
            STOCK_TX.append(dict(Date=m_end.replace(day=1), ItemCode=code, Type="PROD-RECEIPT", Ref=f"PRD{m_end:%m%y}",
                                 Qty=int(math.ceil(q * random.uniform(1.0, 1.06)))))
    # April-2026 dispatches are subsequent period: drop from FY stock ledger
    STOCK_TX[:] = [t for t in STOCK_TX if t["Date"] <= FY_END]


build_stock()


def no_negative_running():
    """Reduce production issues so that no item's running balance goes negative (planted case added later)."""
    for code in I:
        txs = sorted([t for t in STOCK_TX if t["ItemCode"] == code], key=lambda t: (t["Date"], -t["Qty"]))
        run = OPEN_QTY[code]
        for t in txs:
            if run + t["Qty"] < 0:
                if t["Type"] == "ISSUE-PROD":
                    t["Qty"] = -max(0, int(run * 0.9))
                else:   # dispatch exceeding stock: add an earlier production receipt
                    STOCK_TX.append(dict(Date=t["Date"].replace(day=1), ItemCode=code, Type="PROD-RECEIPT",
                                         Ref=f"PRD{t['Date']:%m%y}A", Qty=-(run + t["Qty"]) + 1))
                    run += -(run + t["Qty"]) + 1
            run += t["Qty"]
    STOCK_TX[:] = [t for t in STOCK_TX if t["Qty"] != 0]


no_negative_running()
no_negative_running()

# planted negative stock RM-014 (issue booked before GRN)
on_hand = OPEN_QTY["RM-014"] + sum(t["Qty"] for t in STOCK_TX if t["ItemCode"] == "RM-014" and t["Date"] < dt.date(2025, 11, 12))
STOCK_TX.append(dict(Date=dt.date(2025, 11, 12), ItemCode="RM-014", Type="ISSUE-PROD", Ref="MIS-ADHOC-1125", Qty=-int(on_hand + 640)))
STOCK_TX.append(dict(Date=dt.date(2025, 11, 18), ItemCode="RM-014", Type="GRN", Ref="GRN-LATE-1125", Qty=900))
_run = OPEN_QTY["RM-014"]
for _t in sorted([t for t in STOCK_TX if t["ItemCode"] == "RM-014"], key=lambda t: (t["Date"], -t["Qty"])):
    if _t["Date"] > dt.date(2025, 11, 18) and _t["Type"] == "ISSUE-PROD" and _run + _t["Qty"] < 0:
        _t["Qty"] = -max(0, int(_run * 0.9))
    _run += _t["Qty"]
_txs = sorted([t for t in STOCK_TX if t["ItemCode"] == "RM-014"], key=lambda t: (t["Date"], -t["Qty"]))
_run, _neg = OPEN_QTY["RM-014"], []
for _t in _txs:
    _run += _t["Qty"]
    if _run < 0:
        _neg.append((_t["Date"], _run))
_mn = min(_neg, key=lambda x: x[1])
plant("A12", "Negative stock: issue recorded before receipt", "A", "Negative stock", "Stock ledger",
      f"RM-014 PVC Granules goes negative from {_neg[0][0]:%d-%b-%Y} (lowest {_mn[1]:,} Kg on {_mn[0]:%d-%b-%Y}) because an issue to production was recorded before the GRN of 18-Nov-2025. No other item goes negative.",
      -_mn[1] * I["RM-014"]["StdRate"], "Materials / Stores", "Normal", "SIA 230")

# planted stock write-off just before physical verification (components)
wo_items = ["CMP-004", "CMP-009", "CMP-005"]
wo_val = 0.0
for code in wo_items:
    q = 4 if code != "CMP-005" else 5
    STOCK_TX.append(dict(Date=dt.date(2026, 3, 28), ItemCode=code, Type="ADJ-WRITEOFF", Ref="ADJ/2526/031", Qty=-q))
    wo_val += q * I[code]["StdRate"]
post("SA", dt.date(2026, 3, 28), [("570100", amt(wo_val), "", ""), ("320200", -amt(wo_val), "", "")], "STORES01",
     "Stock adjustment - components (damaged)", ref="ADJ/2526/031")
plant("A13", "Large stock write-off just before physical verification", "A", "Stock adjustments before PV",
      "Stock ledger; GL dump", f"Write-off of components worth Rs {wo_val:,.2f} (CMP-004, CMP-009, CMP-005) on 28-Mar-2026 by user STORES01, three days before the 31-Mar-2026 physical count.",
      wo_val, "Materials / Stores", "Normal", "SIA 280, SIA 230")


def closing_qty():
    q = dict(OPEN_QTY)
    for t in STOCK_TX:
        q[t["ItemCode"]] += t["Qty"]
    return q


CLOSE_QTY = closing_qty()
neg = [c for c, q in CLOSE_QTY.items() if q < 0]
for c in neg:   # top-up any accidental negative closing (keep only planted mid-year negative)
    STOCK_TX.append(dict(Date=dt.date(2026, 3, 20), ItemCode=c, Type="GRN", Ref="GRN-TOPUP", Qty=-CLOSE_QTY[c] + 50))
CLOSE_QTY = closing_qty()
close_val = defaultdict(float)
for c, q in CLOSE_QTY.items():
    close_val[I[c]["GL"]] += q * I[c]["StdRate"]

plant("C02", "Slow / non-moving inventory", "C", "Slow-moving and non-moving stock", "Stock ledger",
      "RM-019 Graphite Grease, CMP-011 Control Panel PCB and FG-008 Spare Kit SK-Old Model have no movement during the whole year; value Rs " +
      f"{sum(OPEN_QTY[c] * I[c]['StdRate'] for c in SLOW):,.2f}.",
      sum(OPEN_QTY[c] * I[c]["StdRate"] for c in SLOW), "Materials / Stores", "Normal", "SIA 230")


def gl_balance(gl, upto=None):
    return sum(j["Amount"] for j in JOURNAL if j["GL"] == gl and (upto is None or j["PostingDate"] <= upto)) + OPENING.get(gl, 0)


# year-end closing stock JVs (bring GL to stock-ledger value)
for gl, chg in (("320100", "520100"), ("320200", "520100"), ("320300", "520200")):
    diff = amt(close_val[gl] - gl_balance(gl))
    post("SA", FY_END, [(gl, diff, "", ""), (chg, -diff, "", "")], "GL01", f"Closing stock adjustment - {GLNAME[gl]}",
         edate=dt.date(2026, 4, 6))

# ---------------------------------------------------------------- post-closing entries (entered after books closed)
pc = []
for ed, lines, txt in ((dt.date(2026, 4, 18), [("350300", 450000.00), ("540400", -450000.00)], "Consultancy expense deferred to next year"),
                       (dt.date(2026, 4, 21), [("230400", 600000.00), ("540600", -600000.00)], "Provision reversed - not required"),
                       (dt.date(2026, 4, 22), [("320300", 320000.00), ("520200", -320000.00)], "Closing stock adjustment as per management"),
                       (dt.date(2026, 4, 25), [("350400", 175000.00), ("420200", -175000.00)], "Additional export incentive accrued")):
    doc = post("SA", FY_END, [(g, a, "", "") for g, a in lines], "CFO_ADMIN", txt, edate=ed)
    pc.append(f"{doc} entered {ed:%d-%b-%Y} ({txt}, Rs {abs(lines[0][1]):,.0f})")
plant("B04", "Post-closing manual entries back-dated to 31 March", "B", "Post-closing / back-dated entries",
      "GL dump (Entry Date vs Posting Date)",
      "4 journals with posting date 31-Mar-2026 were entered between 18 and 25 Apr 2026 by user CFO_ADMIN, after books were closed on 10-Apr-2026; together they increase profit by Rs 15,45,000: " + "; ".join(pc) + ".",
      1545000, "Accounts & Finance", "Restricted", "SIA 280, SIA 230")
plant("B09", "Stock ledger does not agree with trial balance", "B", "Stock ledger vs TB",
      "Stock ledger; Trial balance", "Finished goods inventory in the TB exceeds the stock ledger value by Rs 3,20,000 because of a post-closing 'closing stock adjustment as per management' (22-Apr-2026).",
      320000, "Accounts & Finance", "Normal", "SIA 230")

# renumber documents per type in entry-date order (SAP assigns numbers when a document is entered)
def renumber_docs():
    import re as _re
    first = {}
    for j in JOURNAL:
        k = j["DocNo"]
        if k not in first:
            first[k] = (j["DocType"], j["EntryDate"], j["PostingDate"], int(k))
    mp = {}
    for typ in DOC_BASE:
        ds = sorted([k for k, v in first.items() if v[0] == typ], key=lambda k: first[k][1:])
        for n, k in enumerate(ds, start=1):
            mp[k] = str(DOC_BASE[typ] + n)
    for j in JOURNAL:
        j["DocNo"] = mp[j["DocNo"]]
    for x in PURCHASES + SALES:
        if x.get("DocNo"):
            x["DocNo"] = mp[x["DocNo"]]
    _new = {mp[k]: v for k, v in BANKBOOK_META.items()}
    BANKBOOK_META.clear(); BANKBOOK_META.update(_new)
    for a in ANSWER_KEY:
        a["Details"] = _re.sub(r"\b\d{9,10}\b", lambda mm: mp.get(mm.group(0), mm.group(0)), a["Details"])


renumber_docs()
JOURNAL.sort(key=lambda j: (j["PostingDate"], j["DocNo"]))
GLDF = pd.DataFrame(JOURNAL)
assert abs(GLDF["Amount"].sum()) < 0.5

# ---------------------------------------------------------------- trial balance
tb_rows = []
for code, name, fsl, misl, typ in COA:
    ob = OPENING.get(code, 0.0)
    g = GLDF[GLDF.GL == code]["Amount"]
    dr, cr = g[g > 0].sum(), -g[g < 0].sum()
    cl = ob + dr - cr
    tb_rows.append(dict(GL=code, Name=name, FSLine=fsl, MISLine=misl, Type=typ, Opening=amt(ob), Debit=amt(dr), Credit=amt(cr), Closing=amt(cl)))
TB = pd.DataFrame(tb_rows)
assert abs(TB.Closing.sum()) < 0.5, TB.Closing.sum()
PL = TB[TB.Type == "PL"]
PROFIT = -PL.Closing.sum()

# ---------------------------------------------------------------- bank book, bank statement, BRS
bank = GLDF[GLDF.GL == "340100"].copy()
bank = bank.sort_values(["PostingDate", "DocNo"])
book_rows = []
bal = OPENING["340100"]
for _, r in bank.iterrows():
    meta = BANKBOOK_META.get(r.DocNo, {})
    party = meta.get("party") or r.Text
    bal += r.Amount
    book_rows.append(dict(Date=r.PostingDate, VoucherNo=r.DocNo, Particulars=party if meta else r.Text, Mode=meta.get("mode", "BANK"),
                          ChequeNo=meta.get("chq", ""), Receipts=amt(r.Amount) if r.Amount > 0 else 0.0,
                          Payments=amt(-r.Amount) if r.Amount < 0 else 0.0, Balance=amt(bal), Narration=r.Text))
BANKBOOK = pd.DataFrame(book_rows)
BOOK_CLOSE = amt(bal)

stmt = []
unpresented, in_transit = [], []
for b in book_rows:
    d = b["Date"]
    if b["Narration"].startswith("Bank charges"):
        continue
    if b["Mode"] == "CHQ" and b["Payments"]:
        vd = d + dt.timedelta(days=random.randint(2, 6))
        if b["ChequeNo"] == stale_chq:
            unpresented.append(b); continue
    elif b["Mode"] == "CHQ" and b["Receipts"]:
        vd = d + dt.timedelta(days=random.randint(1, 3))
    else:
        vd = d
    if b["Receipts"] and d >= dt.date(2026, 3, 30) and b["Mode"] == "CHQ":
        vd = dt.date(2026, 4, 2)
    if vd > FY_END:
        (unpresented if b["Payments"] else in_transit).append(b)
    desc = b["Particulars"].upper()
    if b["Mode"] == "CHQ":
        desc = f"CHQ PAID-{b['ChequeNo']}-{desc[:22]}" if b["Payments"] else f"CHQ DEP-{desc[:24]}"
    elif b["Mode"] in ("NEFT", "RTGS"):
        desc = f"{b['Mode']} {'DR' if b['Payments'] else 'CR'}-{desc[:26]}"
    elif "Salary" in b["Narration"]:
        desc = "BULK SAL UPLOAD " + d.strftime("%b%y").upper()
    elif "Interest" in b["Narration"]:
        desc = "INT DEBIT " + ("TL A/C 88412" if "term" in b["Narration"].lower() else "CC A/C 77105")
    elif "instalment" in b["Narration"].lower():
        desc = "TL EMI PRINCIPAL A/C 88412"
    elif "GST" in b["Narration"]:
        desc = "GST CHALLAN CPIN " + str(random.randint(10**13, 10**14 - 1))
    elif "PF" in b["Narration"]:
        desc = "EPFO TRRN " + str(random.randint(10**12, 10**13 - 1))
    elif "to be identified" in b["Narration"]:
        desc = "NEFT DR-SHREE DATTA AGENCIES"
    else:
        desc = "IMPS DR-" + desc[:24]
    stmt.append(dict(TxnDate=vd, ValueDate=vd, Description=desc, Ref=b["ChequeNo"] or b["VoucherNo"],
                     Withdrawal=b["Payments"], Deposit=b["Receipts"]))
# bank charges rows in statement
charges_mar = CHARGES[FY_END]
for m_end, ch in CHARGES.items():
    stmt.append(dict(TxnDate=m_end, ValueDate=m_end, Description="SERVICE CHARGES INCL GST", Ref="CHG",
                     Withdrawal=ch, Deposit=0.0))
# unknown debit in statement, not in books
stmt.append(dict(TxnDate=dt.date(2026, 3, 27), ValueDate=dt.date(2026, 3, 27), Description="NEFT DR-RAJ ENTERPRISES-INV 2231",
                 Ref="N0862711", Withdrawal=175000.00, Deposit=0.0))
# subsequent period (Apr 1-15): clearing of year-end items + a few others
for _ in range(25):
    d = rand_working_day(dt.date(2026, 4, 1), SUB_END)
    if random.random() < 0.5:
        stmt.append(dict(TxnDate=d, ValueDate=d, Description=f"NEFT CR-{random.choice(CUST_NAMES)[:24].upper()}", Ref=str(random.randint(10**7, 10**8)),
                         Withdrawal=0.0, Deposit=ugly(random.uniform(200000, 2500000))))
    else:
        stmt.append(dict(TxnDate=d, ValueDate=d, Description=f"NEFT DR-{random.choice(VEND_NAMES)[:24].upper()}", Ref=str(random.randint(10**7, 10**8)),
                         Withdrawal=ugly(random.uniform(80000, 1200000)), Deposit=0.0))
STMT = pd.DataFrame(stmt)
STMT["ValueDate"] = STMT["ValueDate"].fillna(STMT["TxnDate"])
STMT = STMT.sort_values(["TxnDate", "Withdrawal"]).reset_index(drop=True)
sb = OPENING["340100"]
bals = []
for _, r in STMT.iterrows():
    sb += r.Deposit - r.Withdrawal
    bals.append(amt(sb))
STMT["Balance"] = bals
STMT_CLOSE_FY = amt(STMT[STMT.TxnDate <= FY_END].iloc[-1]["Balance"])

# recompute bank book balance after charges
BANKBOOK = BANKBOOK.sort_values(["Date", "VoucherNo"]).reset_index(drop=True)
b0 = OPENING["340100"]
bb = []
for _, r in BANKBOOK.iterrows():
    b0 += r.Receipts - r.Payments
    bb.append(amt(b0))
BANKBOOK["Balance"] = bb
BOOK_CLOSE = amt(b0)
unp_total = amt(sum(b["Payments"] for b in unpresented))
transit_total = amt(sum(b["Receipts"] for b in in_transit))
# check: statement = book + unpresented - transit - charges_mar - 175000
calc = amt(BOOK_CLOSE + unp_total - transit_total - charges_mar - 175000.00)
assert abs(calc - STMT_CLOSE_FY) < 1, (calc, STMT_CLOSE_FY)
plant("B10", "Bank debit not in books, disguised in BRS as bank charges", "B", "BRS re-performance; bank vs books",
      "Bank statement; Bank book; BRS",
      "Statement shows 'NEFT DR-RAJ ENTERPRISES' Rs 1,75,000 on 27-Mar-2026 not recorded in the bank book. The company's BRS shows it as 'Bank charges debited, not accounted' instead of an unidentified payment to a party not in the vendor master.",
      175000, "Treasury", "Normal", "SIA 280, SIA 230")
plant("B11", "Stale cheque in BRS", "B", "BRS re-performance (stale items)", "BRS; Bank book; Bank statement",
      f"Cheque {stale_chq} dated 12-Sep-2025 for Rs 85,000 to V0027 Matrix Automation Components is still shown as unpresented at 31-Mar-2026 (over 6 months; stale).",
      85000, "Treasury", "Normal", "SIA 230")

# ---------------------------------------------------------------- confirmations
def subledger_balance(code, vendor=True):
    rows = GLDF[(GLDF.GL == ("230100" if vendor else "330100")) & (GLDF.Vendor.eq(code) if vendor else GLDF.Customer.eq(code))]
    ob = sum(x[2] for x in [])  # placeholder
    return rows.Amount.sum()


# opening per party
ven_open_bal = defaultdict(float)
for v in vendors:
    pass
VOPEN = {}
CUOPEN = {}
# recompute opening per party from the first-created open items (those dated before FY)
# (opening items were created before any transactions and were mutated later; rebuild from refs)
# simpler: party opening = closing - movements; closing derived from open items still outstanding
for code in V:
    out = sum(x[2] for x in vendor_open[code])          # current outstanding (we owe)
    mov = -GLDF[(GLDF.GL == "230100") & (GLDF.Vendor == code)].Amount.sum()
    VOPEN[code] = amt(out - mov)
for code in C:
    out = sum(x[2] for x in cust_open[code])
    mov = GLDF[(GLDF.GL == "330100") & (GLDF.Customer == code)].Amount.sum()
    CUOPEN[code] = amt(out - mov)
VCLOSE = {c: amt(VOPEN[c] - GLDF[(GLDF.GL == "230100") & (GLDF.Vendor == c)].Amount.sum()) for c in V}
CCLOSE = {c: amt(CUOPEN[c] + GLDF[(GLDF.GL == "330100") & (GLDF.Customer == c)].Amount.sum()) for c in C}
assert abs(sum(VCLOSE.values()) + TB.set_index("GL").loc["230100", "Closing"]) < 1
assert abs(sum(CCLOSE.values()) - TB.set_index("GL").loc["330100", "Closing"]) < 1

conf = []
def addconf(ptype, code, name, book, confirmed, status, remark):
    conf.append(dict(PartyType=ptype, PartyCode=code, PartyName=name, BalanceAsPerBooks=book,
                     ConfirmedBalance=confirmed, ResponseStatus=status, ResponseDate=dt.date(2026, 4, random.randint(14, 30)) if status == "Received" else None,
                     EmailRef=f"CONF/{code}/2526" if status == "Received" else "", PartyRemarks=remark))
for code in ["V0002", "V0003", "V0005", "V0012", "V0025"]:
    addconf("Supplier", code, V[code]["VendorName"], VCLOSE[code], VCLOSE[code], "Received", "Balance confirmed")
addconf("Supplier", "V0014", V["V0014"]["VendorName"], VCLOSE["V0014"], amt(VCLOSE["V0014"] + 118000.00), "Received",
        "Our invoice NM/1187 dt 24-Mar-2026 Rs 1,18,000 not accounted by you")
addconf("Supplier", "V0022", V["V0022"]["VendorName"], VCLOSE["V0022"], amt(VCLOSE["V0022"] - 60000.00), "Received", "")
addconf("Supplier", "V0041", V["V0041"]["VendorName"], VCLOSE["V0041"], None, "No response", "")
addconf("Supplier", "V0033", V["V0033"]["VendorName"], VCLOSE["V0033"], None, "No response", "")
for code in ["C0001", "C0003", "C0006", "C0012"]:
    addconf("Customer", code, C[code]["CustomerName"], CCLOSE[code], CCLOSE[code], "Received", "Agreed")
addconf("Customer", "C0009", C["C0009"]["CustomerName"], CCLOSE["C0009"], amt(CCLOSE["C0009"] - cut_tot), "Received",
        "Invoices of 28-31 Mar 2026 not accepted - goods returned")
addconf("Customer", "C0020", C["C0020"]["CustomerName"], CCLOSE["C0020"], None, "No response", "")
plant("B12", "Balance confirmation differences and non-responders", "B", "Confirmations vs books",
      "Balance confirmations; Creditors/Debtors ledgers",
      f"V0014 confirms Rs 1,18,000 more (unrecorded invoice - possible unrecorded liability); V0022 confirms Rs 60,000 less; C0009 confirms Rs {cut_tot:,.2f} less (links to cut-off B03); no response from V0041 (ghost vendor), V0033 and C0020.",
      0, "Accounts & Finance", "Normal", "SIA 230")

# ---------------------------------------------------------------- physical verification
pv = []
for it in items:
    c = it["ItemCode"]
    book = CLOSE_QTY[c]
    if it["Class"] == "Components" and c in ("CMP-001", "CMP-002", "CMP-004", "CMP-005", "CMP-007", "CMP-009", "CMP-008"):
        cnt = int(round(book * random.uniform(0.74, 0.84)))
    elif random.random() < 0.25:
        cnt = int(round(book * random.uniform(0.985, 1.01)))
    else:
        cnt = book
    pv.append(dict(Location=LOC[it["Class"]], ItemCode=c, Description=it["Description"], UOM=it["UOM"],
                   CountedQty=cnt, CountedBy=random.choice(["S. Pawar", "A. Jadhav", "N. Kadam"]),
                   VerifiedBy="Internal Audit", CountDate=FY_END))
PV = pd.DataFrame(pv)
comp_book = sum(CLOSE_QTY[c] * I[c]["StdRate"] for c in I if I[c]["Class"] == "Components")
comp_cnt = sum(r.CountedQty * I[r.ItemCode]["StdRate"] for r in PV.itertuples() if I[r.ItemCode]["Class"] == "Components")
comp_pct = (comp_book - comp_cnt) / comp_book * 100
plant("C03", "Physical verification shortage of 10% or more in Components", "C", "Book vs physical by class",
      "Stock ledger; Physical verification sheets",
      f"Components: book value Rs {comp_book:,.2f}, counted value Rs {comp_cnt:,.2f}, shortage {comp_pct:.1f}% (7 items short by 16-26%). Raw materials and finished goods differences are below 1.5%.",
      comp_book - comp_cnt, "Materials / Stores", "Normal", "SIA 230")

# ---------------------------------------------------------------- financial statements & MIS
fs = TB.groupby(["Type", "FSLine"]).Closing.sum().reset_index()
REV = -TB[TB.GL.isin(["410100", "410200"])].Closing.sum()
OTHINC = -TB[TB.GL == "420200"].Closing.sum()
MAT = TB[TB.MISLine == "Material cost"].Closing.sum()
EMP = TB[TB.MISLine == "Employee cost"].Closing.sum()
OTH = TB[TB.MISLine == "Other expenses"].Closing.sum()
FIN = TB[TB.MISLine == "Finance cost"].Closing.sum()
DEP = TB[TB.MISLine == "Depreciation"].Closing.sum()
MIS_REV = REV + 1000000.00 + 3200000.00     # 10L explained (export incentive shown as revenue) + 32L unexplained
MIS_OTHINC = OTHINC - 1000000.00
EBITDA_MIS = MIS_REV + MIS_OTHINC - MAT - EMP - OTH
plant("B01", "MIS revenue overstated vs books (unexplained Rs 32 lakh)", "B", "MIS vs books chain",
      "MIS presentation; Trial balance; Financial statements",
      f"MIS revenue Rs {MIS_REV/1e7:,.2f} Cr vs books Rs {REV/1e7:,.2f} Cr: difference Rs 42,00,000, of which Rs 10,00,000 is explained (export incentive shown in revenue in MIS, in other income in books) and Rs 32,00,000 is unexplained. Monthly MIS shows the whole gap in March 2026.",
      3200000, "Accounts & Finance", "Normal", "SIA 230")

ANSWER_KEY.append(dict(ID="B13", Anomaly="Fixed deposit in bank certificate not in books", Report="B", Test="Bank certificate vs books",
                       Documents="Bank balance certificate; Trial balance", Details="Bank certificate shows FD No. FD/88/2291 of Rs 10,00,000 (lien-marked against CC limit) which is not recorded in the books.",
                       Amount_INR=1000000, Department="Treasury", Sensitivity="Normal", SIA_anchor="SIA 230"))

print("Profit before tax (books):", round(PROFIT, 2))
print("Revenue:", round(REV, 2), "Journal lines:", len(GLDF))

# hand over to writer
import pickle
with open(os.path.join(OUT, "_model.pkl"), "wb") as f:
    pickle.dump(dict(GRAT=GRAT, GLDF=GLDF, TB=TB, OPENING=OPENING, COA=COA, PURCHASES=PURCHASES, SALES=SALES, STOCK_TX=STOCK_TX,
                     OPEN_QTY=OPEN_QTY, CLOSE_QTY=CLOSE_QTY, items=items, vendors=vendors, customers=customers,
                     employees=employees, BANKBOOK=BANKBOOK, STMT=STMT, unpresented=unpresented, in_transit=in_transit,
                     charges_mar=charges_mar, BOOK_CLOSE=BOOK_CLOSE, STMT_CLOSE_FY=STMT_CLOSE_FY, stale_chq=stale_chq,
                     conf=conf, PV=PV, VOPEN=VOPEN, CUOPEN=CUOPEN, VCLOSE=VCLOSE, CCLOSE=CCLOSE, ANSWER_KEY=ANSWER_KEY,
                     REV=REV, MIS_REV=MIS_REV, OTHINC=OTHINC, MIS_OTHINC=MIS_OTHINC, MAT=MAT, EMP=EMP, OTH=OTH, FIN=FIN, DEP=DEP,
                     PROFIT=PROFIT), f)
