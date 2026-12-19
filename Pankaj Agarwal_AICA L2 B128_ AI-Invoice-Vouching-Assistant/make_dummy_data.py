"""Creates the dummy purchase register, 50 sample invoices and the answer key.
All names and GSTINs are invented. Re-running this replaces the sample_data folder."""
import base64, datetime as dt, hashlib, io, json, random, shutil
from pathlib import Path
import numpy as np, pandas as pd, pymupdf, segno
from PIL import Image
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from gst_utils import gstin_check_char, indian_format as money

random.seed(42); np.random.seed(42)
HERE = Path(__file__).parent
OUT = HERE / "sample_data"; INV = OUT / "invoices"; KEY = HERE / "answer_key"
BUYER = "Demo Manufacturing Private Limited"


def gstin(state, n):
    g = f"{state}ZZZCZ{n:04d}Z1Z"
    return g + gstin_check_char(g)


BUYER_GSTIN = gstin("27", 1)
# name, state code, city, layout, issues e-invoices?
VENDORS = [
    ("Shree Balaji Steel Traders", "27", "Pune", "A", True), ("Kaveri Polymers Private Limited", "29", "Bengaluru", "B", True),
    ("Omkar Packaging Industries", "27", "Nashik", "C", True), ("Nirmal Office Solutions", "27", "Mumbai", "D", False),
    ("Techvista Computers LLP", "27", "Mumbai", "A", True), ("Sahyadri Roadlines", "27", "Pune", "D", False),
    ("Gurukrupa Engineering Works", "24", "Rajkot", "B", True), ("Meera and Associates", "27", "Mumbai", "C", False),
    ("Brightline Media Private Limited", "07", "New Delhi", "A", True), ("Annapurna Caterers", "27", "Pune", "D", False),
    ("Suraj Electricals", "27", "Thane", "C", False), ("Vertex Chemicals Private Limited", "24", "Vadodara", "B", True),
]
# vendor index -> (description, HSN/SAC, GST %, correct ledger, low value, high value)
ITEMS = {
    0: [("MS angle 50x50x6 mm", "7216", 18, "Raw Material Purchases", 90000, 420000), ("HR steel coil 2.5 mm", "7208", 18, "Raw Material Purchases", 150000, 600000)],
    1: [("HDPE granules natural grade", "3901", 18, "Raw Material Purchases", 120000, 480000), ("PP granules injection grade", "3902", 18, "Raw Material Purchases", 100000, 350000)],
    2: [("5 ply corrugated boxes printed", "4819", 18, "Packing Material", 20000, 90000), ("Stretch wrap film rolls 500 mm", "3920", 18, "Packing Material", 15000, 60000)],
    3: [("A4 copier paper 75 gsm 100 reams", "4802", 18, "Printing & Stationery", 8000, 26000), ("Box files and ball pens", "4820", 18, "Printing & Stationery", 3000, 9000)],
    4: [("HP LaserJet printer for accounts dept", "8443", 18, "Computers & Office Equipment", 18000, 45000), ("Desktop computer i5 16 GB", "8471", 18, "Computers & Office Equipment", 52000, 160000)],
    5: [("Transport charges Nagpur to Pune by lorry", "9965", 12, "Freight Inward", 12000, 48000), ("Goods carriage Surat to Pune", "9965", 12, "Freight Inward", 15000, 52000)],
    6: [("Servicing of hydraulic press with seal kit", "9987", 18, "Repairs & Maintenance", 18000, 75000), ("CNC drilling machine with accessories", "8459", 18, "Plant & Machinery", 450000, 900000)],
    7: [("Professional fees for GST advisory", "9982", 18, "Legal & Professional Fees", 25000, 80000), ("Legal consultation on vendor agreement", "9982", 18, "Legal & Professional Fees", 20000, 60000)],
    8: [("Newspaper advertisement half page", "9983", 18, "Advertisement & Publicity", 40000, 140000), ("Exhibition stall banners and brochures", "9983", 18, "Advertisement & Publicity", 25000, 90000)],
    9: [("Lunch for factory workers monthly", "9963", 5, "Staff Welfare", 30000, 70000), ("Tea and snacks supply for staff", "9963", 5, "Staff Welfare", 8000, 22000)],
    10: [("Motor rewinding and bearing replacement", "9987", 18, "Repairs & Maintenance", 9000, 32000), ("Electrical panel repair work", "9987", 18, "Repairs & Maintenance", 12000, 40000)],
    11: [("Titanium dioxide pigment 25 kg bags", "3206", 18, "Raw Material Purchases", 80000, 300000), ("Industrial solvent in drums", "3814", 18, "Raw Material Purchases", 60000, 220000)],
}
PREFIX = ["SBS/25-26/", "KPL-", "OPI/", "NOS", "TVC/2526/", "SR-", "GEW/25/", "MA/", "BMP-", "AC", "SE/", "VCPL/25-26/"]
TEST_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def signed_qr(r):
    """Same structure as an e-invoice QR (a signed token) but signed with OUR test key."""
    irn = hashlib.sha256(f"{r['gstin']}2025-26INV{r['inv_no']}".encode()).hexdigest()
    data = dict(SellerGstin=r["gstin"], BuyerGstin=BUYER_GSTIN, DocNo=r["inv_no"], DocTyp="INV",
                DocDt=r["date"].strftime("%d/%m/%Y"), TotInvVal=r["total"], ItemCnt=1, MainHsnCode=r["hsn"],
                Irn=irn, IrnDt=r["date"].strftime("%Y-%m-%d 11:30:00"))
    body = b64(json.dumps(dict(alg="RS256", typ="JWT")).encode()) + "." + b64(json.dumps(dict(data=json.dumps(data), iss="TEST")).encode())
    return body + "." + b64(TEST_KEY.sign(body.encode(), padding.PKCS1v15(), hashes.SHA256()))


def compute(r):
    half = round(r["taxable"] * r["rate"] / 200, 2)
    if r["gstin"][:2] == BUYER_GSTIN[:2]:
        r.update(cgst=half, sgst=half, igst=0.0)
    else:
        r.update(cgst=0.0, sgst=0.0, igst=round(r["taxable"] * r["rate"] / 100, 2))
    r["total"] = round(r["taxable"] + r["cgst"] + r["sgst"] + r["igst"], 2)


def draw(r, path, scanned):
    doc = pymupdf.open(); p = doc.new_page(width=595, height=842)
    def t(x, y, s, size=9.5, bold=False, right=False):
        font = "hebo" if bold else "helv"
        if right: x -= pymupdf.get_text_length(s, font, size)
        p.insert_text((x, y), s, fontname=font, fontsize=size)
    line = lambda y: p.draw_line((40, y), (555, y), width=.6)
    L, d = r["layout"], r["date"]
    date = {"A": d.strftime("%d-%m-%Y"), "B": d.strftime("%d/%m/%Y"), "C": d.strftime("%d-%b-%Y"), "D": d.strftime("%d %B %Y")}[L]
    addr = f"Plot {10 + r['vendor']}, Industrial Area, {r['city']}"
    p.insert_text((150, 500), "SAMPLE", fontname="hebo", fontsize=70, color=(.9, .9, .9))
    if L == "A":
        t(40, 50, r["supplier"], 15, True); t(40, 66, addr); t(40, 80, "GSTIN: " + r["gstin"])
        t(400, 110, "TAX INVOICE", 12, True); line(120)
        t(40, 138, "Invoice No: " + r["inv_no"]); t(40, 154, "Invoice Date: " + date)
        t(40, 180, "Bill To:", bold=True); t(40, 194, BUYER); t(40, 208, "GSTIN: " + BUYER_GSTIN); y = 250
    elif L == "B":
        t(230, 40, "TAX INVOICE", 13, True); t(40, 65, r["supplier"], 13, True); t(40, 80, addr); t(40, 94, "GSTIN/UIN: " + r["gstin"])
        line(110)
        for x, a, b in [(40, "Invoice No.", r["inv_no"]), (200, "Dated", date), (330, "Payment Terms", "45 Days")]:
            t(x, 124, a, 8); t(x, 138, b, 10, True)
        line(146); t(40, 165, "Buyer", 8); t(40, 178, BUYER, bold=True); t(40, 192, "GSTIN/UIN: " + BUYER_GSTIN); y = 250
    elif L == "C":
        t(40, 45, "Customer", 8); t(40, 58, BUYER); t(40, 72, "Customer GSTIN " + BUYER_GSTIN)
        t(320, 45, r["supplier"], 12, True); t(320, 60, addr, 8.5); t(320, 74, "Supplier GSTIN " + r["gstin"])
        line(150); t(40, 166, "Tax Invoice", 12, True); t(200, 166, "Bill No.  " + r["inv_no"]); t(390, 166, "Bill Date  " + date); y = 250
    else:
        t(40, 50, r["supplier"].upper(), 14, True); t(40, 64, addr); t(40, 90, "GST No. " + r["gstin"])
        t(40, 120, "Inv. No."); t(120, 120, r["inv_no"], bold=True); t(40, 136, "Date"); t(120, 136, date)
        t(40, 165, "M/s " + BUYER); t(40, 179, "GST No. " + BUYER_GSTIN); y = 250
    line(y - 14)
    heads = {"A": ("Description of Goods", "HSN/SAC", "Amount"), "B": ("Particulars", "HSN/SAC", "Amount"),
             "C": ("Item Description", "HSN", "Value"), "D": ("Particulars", "SAC/HSN", "Amount")}[L]
    t(40, y, heads[0], bold=True); t(330, y, heads[1], bold=True); t(555, y, heads[2], bold=True, right=True); line(y + 6)
    t(40, y + 24, r["desc"]); t(330, y + 24, r["hsn"]); t(555, y + 24, money(r["p_taxable"]), right=True)
    y += 130; line(y - 16)
    half, full = f"{r['rate'] / 2:g}%", f"{r['rate']:g}%"
    rows = [({"A": "Taxable Value", "B": "Taxable Amount", "C": "Sub Total", "D": "Taxable Value"}[L], r["p_taxable"])]
    rows += [(f"IGST @ {full}", r["igst"])] if r["igst"] else [(f"CGST @ {half}", r["cgst"]), (f"SGST @ {half}", r["sgst"])]
    for a, v in rows:
        t(340, y, a); t(555, y, money(v), right=True); y += 17
    t(340, y + 4, {"A": "Grand Total", "B": "Total Amount", "C": "Invoice Total", "D": "Amount Payable"}[L], 11, True)
    t(555, y + 4, ("Rs. " if L in "AD" else "") + money(r["p_total"]), 11, True, right=True); line(y + 14)
    if r["qr"]:
        buf = io.BytesIO(); segno.make(r["qr"], error="l").save(buf, kind="png", scale=4, border=3)
        p.insert_image(pymupdf.Rect(40, 560, 200, 720), stream=buf.getvalue()); t(40, 732, "E-invoice QR (test signature)", 7)
    t(400, 700, "For " + r["supplier"][:28], 8); t(400, 740, "Authorised Signatory", 8)
    t(40, 810, "SAMPLE - dummy invoice created for an AI course project. Not a real transaction.", 7)
    if scanned:
        pix = p.get_pixmap(dpi=200)
        im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).rotate(random.uniform(-.5, .5), fillcolor="white", resample=Image.BICUBIC)
        a = np.asarray(im.convert("L")).astype(float) * .93 + 10 + np.random.normal(0, 6, (im.height, im.width))
        b = io.BytesIO(); Image.fromarray(a.clip(0, 255).astype("uint8")).save(b, "JPEG", quality=72)
        doc = pymupdf.open(); doc.new_page(width=595, height=842).insert_image(pymupdf.Rect(0, 0, 595, 842), stream=b.getvalue())
    doc.save(path, deflate=True)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    INV.mkdir(parents=True); KEY.mkdir(exist_ok=True)
    recs, serial = [], [random.randint(11, 60) for _ in VENDORS]
    for i in range(49):                                   # 48 with PDFs + 1 with a missing PDF
        v = i % 12; name, st, city, lay, einv = VENDORS[v]
        desc, hsn, rate, ledger, lo, hi = ITEMS[v][(i // 12) % 2]
        serial[v] += random.randint(1, 9)
        r = dict(vendor=v, code=f"V{v + 1:03d}", supplier=name, city=city, layout=lay, gstin=gstin(st, 101 + v), inv_no=f"{PREFIX[v]}{serial[v]:03d}",
                 date=dt.date(2025, 4, 5) + dt.timedelta(days=int(i * 7.2) + random.randint(0, 5)), desc=desc, hsn=hsn, rate=rate,
                 ledger=ledger, taxable=float(random.randint(lo // 10, hi // 10) * 10), einv=einv, key=[])
        compute(r); recs.append(r)
    plant = lambda r, kind, note: r["key"].append((kind, note))

    # --- errors on the face of the invoice ---
    g = recs[22]["gstin"]; bad = g[:-1] + ("A" if g[-1] != "A" else "B"); recs[22]["gstin"] = bad
    plant(recs[22], "Invalid GSTIN", "GSTIN fails the check-digit test")
    r = recs[20]; r["cgst"] = r["sgst"] = round(r["taxable"] * r["rate"] / 200, 2); r["igst"] = 0.0
    plant(r, "Wrong GST type", "Inter-state supplier charged CGST and SGST")
    r = recs[31]; r["cgst"] = r["sgst"] = round(r["cgst"] * 1.1, 2); r["total"] = round(r["taxable"] + 2 * r["cgst"], 2)
    plant(r, "GST calculation error", "Tax is 10% more than the stated rate gives")
    recs[2]["date"] = dt.date(2025, 3, 18); plant(recs[2], "Wrong period", "FY 2024-25 invoice booked in FY 2025-26")
    r = recs[28]; r.update(desc="Dell Latitude laptop 14 inch", hsn="8471", taxable=68500.0, ledger="Repairs & Maintenance"); compute(r)
    plant(r, "Ledger review", "Laptop booked to Repairs & Maintenance")
    r = recs[33]; r.update(desc="Family holiday package Goa 3 nights", hsn="9985", rate=5, taxable=54000.0); compute(r)
    plant(r, "Ledger review", "Personal holiday booked to Staff Welfare")

    for r in recs:
        r["qr"] = signed_qr(r) if r["einv"] else None
        r["p_taxable"], r["p_total"] = r["taxable"], r["total"]
    # --- PDFs edited after the QR was created ---
    r = recs[24]; r["taxable"] += 90000; compute(r); r["p_taxable"], r["p_total"] = r["taxable"], r["total"]
    plant(r, "QR mismatch", "Printed value raised by 90,000 plus GST after the QR was created")
    r = recs[47]; r["date"] = dt.date(2026, 4, 6); r["qr"] = signed_qr(r); r["date"] = dt.date(2026, 3, 28)
    plant(r, "QR mismatch", "Printed date moved from 06-04-2026 to 28-03-2026")

    for r in recs: r["reg"] = {k: r[k] for k in ("code", "supplier", "gstin", "inv_no", "date", "ledger", "hsn", "taxable", "cgst", "sgst", "igst", "total")}
    # --- errors only in the register ---
    for i, new in [(12, None), (35, None)]:
        r = recs[i]; old = r["taxable"]; fake = dict(r, taxable=old + 27000 if i == 12 else old + 18000); compute(fake)
        r["reg"].update({k: fake[k] for k in ("taxable", "cgst", "sgst", "igst", "total")})
        plant(r, "Amount mismatch", f"Register taxable value is higher than the invoice by {fake['taxable'] - old:,.0f}")
    recs[18]["reg"]["gstin"] = gstin("24", 777); plant(recs[18], "GSTIN mismatch", "Register GSTIN differs from the invoice")
    # --- duplicates ---
    def duplicate(i, number, code, name, days):
        o = recs[i]; n = dict(o, key=[], reg=dict(o["reg"], inv_no=number, code=code, supplier=name)); n["late"] = days
        plant(n, "Possible duplicate", f"Same bill as {o['inv_no']} already booked"); return n
    a = recs[14]; d1 = duplicate(14, "OPI-" + a["inv_no"].split("/")[1].lstrip("0").zfill(5), a["code"], a["supplier"], 40)
    d2 = duplicate(0, recs[0]["inv_no"], "V019", "Sri Balaji Steel Trader", 55)
    missing = recs[40]; plant(missing, "Missing invoice", "No PDF for this entry")
    allr = recs + [d1, d2]
    for r in allr: r["vdate"] = min(max(r["reg"]["date"], dt.date(2025, 4, 2)) + dt.timedelta(days=r.get("late", random.randint(1, 6))), dt.date(2026, 3, 31))
    allr.sort(key=lambda r: r["vdate"])
    scans = set(id(recs[i]) for i in (3, 9, 16, 19, 35, 38, 43, 45))
    reg, truth, key, n = [], [], [], 0
    for k, r in enumerate(allr, 1):
        vno = f"PUR/{k:04d}"; g = r["reg"]
        reg.append({"Voucher No": vno, "Voucher Date": r["vdate"], "Vendor Code": g["code"], "Vendor Name": g["supplier"], "Vendor GSTIN": g["gstin"],
                    "Invoice No": g["inv_no"], "Invoice Date": g["date"], "Ledger": g["ledger"], "HSN/SAC": g["hsn"], "Taxable Value": g["taxable"],
                    "CGST": g["cgst"], "SGST": g["sgst"], "IGST": g["igst"], "Total": g["total"]})
        key += [{"Voucher No": vno, "Error type": a, "What was planted": b} for a, b in r["key"]]
        if r is missing: continue
        n += 1; fn = f"DOC_{n:03d}.pdf"; draw(r, INV / fn, id(r) in scans)
        truth.append(dict(file=fn, voucher=vno, scanned=id(r) in scans, supplier=r["supplier"], gstin=r["gstin"], invoice_no=r["inv_no"], date=r["date"],
                          description=r["desc"], hsn=r["hsn"], taxable=r["p_taxable"], cgst=r["cgst"], sgst=r["sgst"], igst=r["igst"], total=r["p_total"]))
    with pd.ExcelWriter(OUT / "Purchase_Register.xlsx", engine="openpyxl", date_format="DD-MM-YYYY") as w:
        pd.DataFrame(reg).to_excel(w, index=False, sheet_name="Purchase Register"); ws = w.sheets["Purchase Register"]
        for c in ws.columns: ws.column_dimensions[c[0].column_letter].width = max(12, min(36, max(len(str(x.value)) for x in c) + 2))
        for row in ws.iter_rows(min_row=2, min_col=10, max_col=14):
            for c in row: c.number_format = "#,##0.00"
        ws.freeze_panes = "A2"
    pd.DataFrame(key).to_csv(KEY / "answer_key.csv", index=False); pd.DataFrame(truth).to_csv(KEY / "invoice_truth.csv", index=False)
    (OUT / "test_qr_public_key.pem").write_bytes(TEST_KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    print(f"{len(reg)} register entries, {n} invoices ({len(scans)} scanned), {len(key)} planted errors. Buyer GSTIN {BUYER_GSTIN}")


if __name__ == "__main__":
    main()
