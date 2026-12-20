"""Generate dummy sample files with known reconciliation cases. All parties are fictitious."""
import csv
import random
import sys
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.clean import gstin_check_digit  # noqa: E402

rng = random.Random(42)
HOME_STATE = "27"

# name, state code, short code, line descriptions
VENDORS = [
    ("Demo Steel Traders", "27", "DST", ["MS steel rods", "Steel angle sections"]),
    ("Sample Packaging Co", "24", "SPC", ["Corrugated boxes", "Packing tape rolls"]),
    ("Placeholder IT Services", "29", "PIT", ["Annual software licence", "IT support retainer"]),
    ("Mock Logistics", "27", "MLG", ["Freight charges", "Warehouse handling charges"]),
    ("Fictional Office Supplies", "27", "FOS", ["Printer paper and stationery", "Laptop accessories"]),
    ("Example Caterers", "27", "EXC", ["Outdoor catering for annual day", "Staff lunch catering"]),
    ("Specimen Sports Club", "27", "SSC", ["Corporate club membership fee", "Gym membership for directors"]),
    ("Testcase Auto Works", "27", "TAW", ["Motor vehicle repair of company sedan", "Car servicing charges"]),
    ("Illustrative Insurance Brokers", "07", "IIB", ["Employee health insurance premium", "Factory fire insurance premium"]),
    ("Dummy Events", "33", "DEV", ["Diwali gift hampers for clients", "Exhibition stall fabrication"]),
]


def gstin(state, index):
    letters = "ABCDEFGHJK"[index]
    first14 = f"{state}AAAC{letters}{1000 + index:04d}{letters}1Z"
    return first14 + gstin_check_digit(first14)


def amounts(state, taxable):
    tax = round(taxable * 0.18, 2)
    if state == HOME_STATE:
        half = round(tax / 2, 2)
        return {"taxable": taxable, "igst": 0.0, "cgst": half, "sgst": half, "cess": 0.0}
    return {"taxable": taxable, "igst": tax, "cgst": 0.0, "sgst": 0.0, "cess": 0.0}


CASES = (["exact"] * 62 + ["rounding"] * 8 + ["format"] * 8 + ["value"] * 8 + ["head"] * 3 +
         ["date"] * 4 + ["probable"] * 3 + ["missing_2b"] * 12 + ["missing_books"] * 9 +
         ["duplicate"] * 2 + ["cn_exact"] * 3 + ["cn_missing"] * 1)


def build():
    cases = CASES[:]
    rng.shuffle(cases)
    books, gstr, expected = [], [], []
    for n, case in enumerate(cases, 1):
        v = n % len(VENDORS)
        name, state, code, items = VENDORS[v]
        note = case.startswith("cn_")
        number = f"{code}/{'CN' if note else 'INV'}/{n:04d}"
        doc = {
            "gstin": gstin(state, v), "vendor": name, "type": "Credit Note" if note else "Invoice",
            "number": number, "date": date(2026, 10, 1) + timedelta(days=rng.randrange(60)),
            "email": f"accounts@{code.lower()}.example.com", "description": rng.choice(items),
            **amounts(state, float(rng.randrange(2000, 150000, 50))),
        }
        b, g = dict(doc), dict(doc)
        bucket = "Exact Match"
        if case == "rounding":
            for head in ("taxable", "igst", "cgst", "sgst"):
                if g[head]:
                    g[head] = round(g[head] + rng.choice([-0.6, -0.4, 0.4, 0.6]), 2)
        elif case == "format":
            b["number"] = f"{code.lower()}-inv-{n}"
        elif case == "value":
            g.update(amounts(state, doc["taxable"] - rng.randrange(500, 1500, 50)))
            bucket = "Value / Tax Mismatch"
        elif case == "head":
            tax = round(b["igst"] + b["cgst"] + b["sgst"], 2)
            if state == HOME_STATE:
                g.update(igst=tax, cgst=0.0, sgst=0.0)
            else:
                g.update(igst=0.0, cgst=round(tax / 2, 2), sgst=round(tax / 2, 2))
            bucket = "Value / Tax Mismatch"
        elif case == "date":
            g["date"] = doc["date"] + timedelta(days=rng.choice([1, 2, 7]))
            bucket = "Value / Tax Mismatch"
        elif case == "probable":
            g["number"] = f"{code}/INV/{n + 500:04d}A"
            bucket = "Value / Tax Mismatch"
        elif case in ("missing_2b", "cn_missing"):
            g, bucket = None, "Missing in GSTR-2B"
        elif case == "missing_books":
            b, bucket = None, "Missing in Books"
        if b:
            books.append(b)
        if g:
            gstr.append(g)
        expected.append([doc["gstin"], b["number"] if b else g["number"], bucket])
        if case == "duplicate":
            books.append(dict(b))
            expected.append([doc["gstin"], b["number"], "Value / Tax Mismatch"])
    rng.shuffle(books)
    rng.shuffle(gstr)
    return books, gstr, expected


def write_books(books, path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Purchase Register"
    ws.append(["Supplier GSTIN", "Vendor Name", "Document Type", "Invoice No", "Invoice Date",
               "Taxable Value", "IGST", "CGST", "SGST", "Cess", "Description", "Vendor Email"])
    for r in books:
        ws.append([r["gstin"], r["vendor"], r["type"], r["number"], r["date"].strftime("%d-%m-%Y"),
                   r["taxable"], r["igst"], r["cgst"], r["sgst"], r["cess"], r["description"], r["email"]])
    for i, width in enumerate([18, 30, 15, 18, 13, 14, 11, 11, 11, 8, 40, 28]):
        ws.column_dimensions[chr(65 + i)].width = width
    wb.save(path)


def write_gstr2b(rows, path):
    """Mimic the portal layout: B2B and B2B-CDNR sheets with title rows and a two-row header."""
    wb = Workbook()
    wb.remove(wb.active)
    for sheet, note in (("B2B", False), ("B2B-CDNR", True)):
        ws = wb.create_sheet(sheet)
        ws.append(["Goods and Services Tax - GSTR-2B (DUMMY SAMPLE DATA)"])
        ws.append([])
        ws.append([])
        ws.append([])
        first = ["GSTIN of supplier", "Trade/Legal name"]
        first += ["Credit note/Debit note details", "", ""] if note else ["Invoice Details", "", ""]
        first += ["Taxable Value (₹)", "Tax Amount", "", "", ""]
        ws.append(first)
        second = ["", ""]
        second += ["Note number", "Note type", "Note date"] if note else \
            ["Invoice number", "Invoice type", "Invoice Date"]
        second += ["", "Integrated Tax(₹)", "Central Tax(₹)", "State/UT Tax(₹)", "Cess(₹)"]
        ws.append(second)
        for r in rows:
            if (r["type"] == "Credit Note") == note:
                ws.append([r["gstin"], r["vendor"], r["number"], "Credit Note" if note else "Regular",
                           r["date"].strftime("%d/%m/%Y"), r["taxable"], r["igst"], r["cgst"], r["sgst"],
                           r["cess"]])
        for i, width in enumerate([18, 30, 18, 14, 13, 16, 16, 14, 16, 10]):
            ws.column_dimensions[chr(65 + i)].width = width
    wb.save(path)


if __name__ == "__main__":
    books, gstr, expected = build()
    write_books(books, ROOT / "sample_data" / "purchase_register.xlsx")
    write_gstr2b(gstr, ROOT / "sample_data" / "gstr2b.xlsx")
    with open(ROOT / "tests" / "expected_results.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["gstin", "invoice_no", "bucket"])
        writer.writerows(expected)
    print(f"{len(books)} book rows, {len(gstr)} GSTR-2B rows, {len(expected)} expected results")
