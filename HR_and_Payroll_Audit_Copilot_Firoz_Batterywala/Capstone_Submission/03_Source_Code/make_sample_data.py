# Generates fictional sample payroll & HR files (Excel, CSV, PDF, JPEG) into ./sample_data
import os, sys
from datetime import date
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pandas as pd
import hr_payroll_audit_copilot as app

OUT = Path(__file__).parent / "sample_data"
OUT.mkdir(exist_ok=True)
PE = date(2026, 11, 30)
pay, hr = app.demo_data(PE)

# ---------- Excel (formatted, with title rows) ----------
from openpyxl.styles import Font, PatternFill, Alignment
def styled_xlsx(df, path, title):
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        df.to_excel(xw, index=False, startrow=3, sheet_name="Register")
        ws = xw.sheets["Register"]
        ws["A1"] = title
        ws["A1"].font = Font(bold=True, size=14, color="4F46E5")
        ws["A2"] = "FICTIONAL SAMPLE DATA — for demonstration of HR and Payroll Audit Copilot only"
        ws["A2"].font = Font(italic=True, color="B45309")
        for c in ws[4]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="4F46E5")
            c.alignment = Alignment(wrap_text=True)
        for col in ws.columns:
            ws.column_dimensions[col[3].column_letter].width = max(12, min(34, max(len(str(c.value or "")) for c in col[3:]) + 2))
        for row in ws.iter_rows(min_row=5):
            for c in row:
                if isinstance(c.value, float):
                    c.number_format = "#,##0.000"
        ws.freeze_panes = "C5"

styled_xlsx(pay, OUT / "Payroll_Register_Nov2026.xlsx", "ACME Trading Co. W.L.L. — Payroll Register — November 2026 (KWD)")
styled_xlsx(hr, OUT / "HR_Master_Nov2026.xlsx", "ACME Trading Co. W.L.L. — HR Master Records — as of 30-Nov-2026")

# ---------- CSV ----------
pay.to_csv(OUT / "Payroll_Register_Nov2026.csv", index=False)
hr.to_csv(OUT / "HR_Master_Nov2026.csv", index=False)

# ---------- Standalone payroll (no HR master needed: status/termination inside payroll) ----------
solo = pay.copy()
solo.insert(solo.columns.get_loc("Hire Date") + 1, "Termination Date", "")
solo.loc[4, ["Status", "Termination Date"]] = [hr.loc[4, "Status"], hr.loc[4, "Termination Date"]]
styled_xlsx(solo, OUT / "Payroll_Register_Standalone_Nov2026.xlsx", "ACME Trading Co. W.L.L. — Payroll Register incl. HR status — November 2026")

# ---------- PDF (gridded table) ----------
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
def fmt(v):
    return f"{v:,.3f}".replace(",", "") if isinstance(v, float) else str(v)
doc = SimpleDocTemplate(str(OUT / "Payroll_Register_Nov2026.pdf"), pagesize=landscape(A3), leftMargin=15, rightMargin=15)
ss = getSampleStyleSheet()
tbl = Table([list(pay.columns)] + [[fmt(v) for v in r] for r in pay.values.tolist()], repeatRows=1)
tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 6.5),
                         ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                         ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF2FF")])]))
doc.build([Paragraph("ACME Trading Co. W.L.L. — Payroll Register — November 2026 (KWD) — FICTIONAL SAMPLE", ss["Title"]), Spacer(1, 8), tbl])

# ---------- JPEG (scanned-style register for OCR; needs Tesseract installed) ----------
from PIL import Image, ImageDraw, ImageFont
cols = ["Employee ID", "Employee Name", "Civil ID", "IBAN", "Status", "Hire Date", "Basic Salary", "Net Pay", "EOSI Accrued"]
sub = pay[cols].copy()
lines = [[str(c) for c in cols]] + [[fmt(v) for v in r] for r in sub.values.tolist()]
try:
    font, bold = ImageFont.truetype("arial.ttf", 20), ImageFont.truetype("arialbd.ttf", 20)
except OSError:
    font = bold = ImageFont.load_default()
cw = [max(int(font.getlength(r[i])) for r in lines) + 40 for i in range(len(cols))]
W, H = sum(cw) + 60, len(lines) * 36 + 100
img = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(img)
d.text((30, 20), "ACME Trading Co. W.L.L. - Payroll Register - November 2026 (KWD) - FICTIONAL SAMPLE", fill="black", font=bold)
for i, r in enumerate(lines):
    x = 30
    for j, c in enumerate(r):
        d.text((x, 70 + i * 36), c, fill="black", font=bold if i == 0 else font)
        x += cw[j]
img.save(OUT / "Payroll_Register_Scan_Nov2026.jpg", quality=95)
print("Generated:", *sorted(p.name for p in OUT.iterdir()), sep="\n  ")
