"""Re-create the files in sample_data/ (all synthetic). Run from the project folder after seed_sample:

    set CA_DEBUG=1& set CA_DB_ENGINE=sqlite
    python manage.py migrate
    python manage.py seed_sample
    python scripts/make_sample_files.py

Writes: Sample_Assessee_Import.xlsx, Sample_Case_Import.xlsx, Sample_Notice_143(2)_ZZZPZ1111Z.pdf
"""
import os
import sys
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ca_notice.settings")

import django  # noqa: E402

django.setup()

import pymupdf as fitz  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from apps.cases import bulk as case_bulk  # noqa: E402
from apps.masters import bulk as master_bulk  # noqa: E402
from apps.masters.registry import MASTERS  # noqa: E402

OUT = ROOT / "sample_data"
OUT.mkdir(exist_ok=True)

# 1. Assessee import: two NEW fictional assessees
wb = load_workbook(BytesIO(master_bulk.template_workbook(MASTERS["assessee"])))
ws = wb.active
headers = [c.value for c in ws[1]]
rows = [
    {"Group": "Sample Client Group", "Name": "Meena Sample Devi", "Father Name": "Mohan Sample Lal",
     "PAN": "ZZZPZ3333Z", "Status": "Individual", "Email": "meena.sample@example.invalid", "Mobile": "9000000001"},
    {"Group": "Sample Client Group", "Name": "Sample Infra Private Limited", "Father Name": "",
     "PAN": "ZZZCZ4444Z", "Status": "Company", "Email": "cfo@sampleinfra.example.invalid", "CIN": ""},
]
for r in rows:
    ws.append([r.get(h, "") for h in headers])
wb.save(OUT / "Sample_Assessee_Import.xlsx")

# 2. Case import: two new cases for the sample assessees (uses the dropdown template)
wb = load_workbook(BytesIO(case_bulk.template_workbook()))
ws = wb["Cases"]
data = [
    ("Ramesh Sample Kumar | ZZZPZ1111Z", "RA-01 – Proceedings under section 148A", "2021-22", "demo_partner",
     "Sample case added through Excel import"),
    ("Sample Traders (Partnership Firm) | ZZZFZ2222Z", "SC-02 – Other scrutiny assessments", "2024-25",
     "demo_partner", "Sample case added through Excel import"),
]
for i, (assessee, proc, ay, partner, desc) in enumerate(data, start=2):
    ws.cell(i, 1, assessee)
    ws.cell(i, 4, proc)
    ws.cell(i, 6, ay)
    ws.cell(i, 11, partner)
    ws.cell(i, 15, desc)
wb.save(OUT / "Sample_Case_Import.xlsx")

# 3. A typed (text) sample notice that the Incoming folder pipeline can read without OCR
TEXT = """GOVERNMENT OF INDIA
INCOME TAX DEPARTMENT
Office of the Income Tax Officer, Ward 1(1), Sample City

DIN & Letter No: ITBA/AST/S/143(2)/2026-27/1000000003(1)
Dated: 10/12/2026

To,
RAMESH SAMPLE KUMAR
PAN: ZZZPZ1111Z

Assessment Year: 2025-26

NOTICE UNDER SECTION 143(2) OF THE INCOME-TAX ACT, 1961

This is to inform you that the return of income filed by you for the Assessment Year 2025-26
has been selected for scrutiny. You are requested to furnish the following on or before 26/12/2026:

1. Copy of bank statements for all accounts held during FY 2024-25.
2. Details of investments made during the year with evidence.
3. Explanation for the high-value transactions reported in the AIS.

Income Tax Officer, Ward 1(1), Sample City
(This is a SYNTHETIC notice made for a software demo. It is not a real document.)
"""
doc = fitz.open()
page = doc.new_page()
page.insert_textbox(fitz.Rect(56, 56, 540, 800), TEXT, fontsize=10.5, fontname="helv")
doc.save(OUT / "Sample_Notice_143(2)_ZZZPZ1111Z.pdf")
print("Sample files written to", OUT)
