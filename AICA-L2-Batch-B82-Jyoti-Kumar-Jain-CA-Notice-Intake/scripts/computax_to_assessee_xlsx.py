"""Convert the Computax 'Column wise master report' (.xls) into the app's assessee import file."""
# Usage: python scripts/computax_to_assessee_xlsx.py "Master Report Computax.xls" assessee_import.xlsx
import re, sys
import xlrd
from openpyxl import Workbook
from openpyxl.styles import Font

STATUS = {"P": "Individual", "H": "HUF", "F": "Firm", "C": "Company", "A": "AOP", "B": "BOI", "T": "Trust",
          "L": "Local Authority", "J": "AJP", "G": "Government"}
RES = {"resident": "Resident", "non-resident": "Non-resident", "non resident": "Non-resident"}
HEADER = ["Group", "Name", "Father Name", "PAN", "Status", "Computax Code", "Business Name", "Email", "Email 2",
          "Mobile", "AO Code", "Residential Status", "TAN", "GSTIN", "CIN", "Partnership Firm(s)", "Partners / Directors"]

src, dst = sys.argv[1], sys.argv[2]
s = xlrd.open_workbook(src).sheet_by_index(0)
hdr_row = next(i for i in range(10) if "P.A.N." in s.row_values(i))
H = [str(h) for h in s.row_values(hdr_row)]
col = lambda prefix: next(i for i, h in enumerate(H) if h.startswith(prefix))
ix = {k: col(k) for k in ["Code No.", "Group No.", "Name", "Business Name", "P.A.N.", "T.A.N.", "Email", "AoCode",
                          "Mobile", "Residental Status", "GSTIN", "Father Name", "CIN", "Email2",
                          "Name of Partnership Firm", "Name of Partner"]}
main = [s.row_values(i) for i in range(hdr_row + 1, s.nrows) if str(s.cell_value(i, 0)).strip()]


def cell(r, k):
    v = r[ix[k]]
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    v = " ".join(str(v).split())
    return "" if v in ("---", "-", "NA", "N.A.") else v


heads = {}
for r in main:
    g = cell(r, "Group No.")
    if g and g not in heads:
        heads[g] = cell(r, "Name")
out, skipped, seen = [], [], {}
for r in main:
    code, pan = cell(r, "Code No."), cell(r, "P.A.N.").upper()
    if not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", pan):
        skipped.append([code, cell(r, "Name"), pan, "PAN missing or invalid"]); continue
    if pan in seen:
        skipped.append([code, cell(r, "Name"), pan, f"Same PAN as Computax code {seen[pan]} (that one is imported)"]); continue
    seen[pan] = code
    g = cell(r, "Group No.")
    out.append([
        f"Group {g} - {heads[g]}" if g else "", cell(r, "Name"), cell(r, "Father Name"), pan, STATUS[pan[3]], code,
        cell(r, "Business Name"), cell(r, "Email"), cell(r, "Email2"), cell(r, "Mobile"), cell(r, "AoCode"),
        RES.get(cell(r, "Residental Status").lower(), ""), cell(r, "T.A.N.").upper(), cell(r, "GSTIN").upper(),
        cell(r, "CIN").upper(), cell(r, "Name of Partnership Firm"), cell(r, "Name of Partner"),
    ])
wb = Workbook(); ws = wb.active; ws.title = "Assessees"
ws.append(HEADER)
for row in out:
    ws.append(row)
for c in ws[1]:
    c.font = Font(bold=True)
for i, w in enumerate([34, 34, 28, 13, 12, 13, 30, 30, 30, 13, 15, 14, 12, 17, 23, 30, 40]):
    ws.column_dimensions[chr(65 + i)].width = w
ws.freeze_panes = "A2"
sk = wb.create_sheet("Not included")
sk.append(["Computax code", "Name", "PAN", "Reason"])
for row in skipped:
    sk.append(row)
note = wb.create_sheet("About this file")
for line in [
    "Made from the Computax 'Column wise master report'. Only the first sheet is imported.",
    "Status is taken from the 4th letter of the PAN. Computax status codes were not used.",
    "Group: Computax Group No. plus the first member's name. Rename groups in the app afterwards if you wish.",
    "Residential status 'Computation not created/Prepared this year' is left blank.",
    "Not copied on purpose: Aadhaar, bank details, date of birth, addresses, income, notes.",
]:
    note.append([line])
wb.save(dst)
print(len(out), len(skipped), len(heads))
