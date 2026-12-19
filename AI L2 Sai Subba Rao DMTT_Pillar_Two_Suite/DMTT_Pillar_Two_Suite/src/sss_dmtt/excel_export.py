"""Excel export (openpyxl): one sheet per section plus data sheets."""
import io

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import rules as R
from .charts import render_chart

NAVY, GOLD, LIGHT = "0B1F3A", "C9A227", "F3F5F9"


def _sheet_name(t, used):
    n = "".join(ch for ch in t if ch not in '[]:*?/\\')[:28] or "Sheet"
    base, i = n, 2
    while n in used:
        n = f"{base[:25]}_{i}"
        i += 1
    used.add(n)
    return n


def _num(v):
    if isinstance(v, str):
        s = v.replace(",", "")
        try:
            if s and not s.endswith("%") and s.replace("-", "").replace(".", "").isdigit():
                return float(s) if "." in s else int(s)
        except ValueError:
            pass
    return v


def build_xlsx(path, sections, title, group_name, results=None, company=None):
    wb = Workbook()
    ws = wb.active
    ws.title = "Cover"
    ws["B2"], ws["B2"].font = (company or {}).get("firm", R.FIRM_NAME).upper(), Font(bold=True, color=GOLD, size=12)
    ws["B4"], ws["B4"].font = title, Font(bold=True, color=NAVY, size=22)
    ws["B5"], ws["B5"].font = group_name, Font(color=GOLD, size=14)
    ws["B7"] = R.LAW_REF
    ws["B9"] = R.DISCLAIMER
    ws["B9"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["B"].width = 120
    used = {"Cover"}
    for s in sections:
        w = wb.create_sheet(_sheet_name(s["title"], used))
        w.sheet_view.showGridLines = False
        r = 1
        w.cell(r, 1, s["title"]).font = Font(bold=True, size=14, color=NAVY)
        r += 2
        for b in s["blocks"]:
            if b[0] in ("p", "note"):
                w.cell(r, 1, ("Note: " if b[0] == "note" else "") + str(b[1])).alignment = Alignment(wrap_text=False)
                r += 1
            elif b[0] == "kpi":
                for i, (l, v) in enumerate(b[1]):
                    c = w.cell(r, 1 + i, _num(v))
                    c.font, c.fill = Font(bold=True, size=12, color=NAVY), PatternFill("solid", fgColor=LIGHT)
                    c2 = w.cell(r + 1, 1 + i, l)
                    c2.font, c2.fill = Font(size=8), PatternFill("solid", fgColor=LIGHT)
                r += 3
            elif b[0] == "table":
                for i, h in enumerate(b[1]):
                    c = w.cell(r, 1 + i, h)
                    c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=NAVY)
                    c.alignment = Alignment(wrap_text=True, vertical="center")
                for ri, row in enumerate(b[2]):
                    for i, v in enumerate(row):
                        c = w.cell(r + 1 + ri, 1 + i, _num(v))
                        if isinstance(c.value, (int, float)):
                            c.number_format = "#,##0.00" if isinstance(c.value, float) and abs(c.value) < 1000 and c.value != int(c.value) else "#,##0"
                r += len(b[2]) + 2
            elif b[0] == "chart":
                img = XLImage(io.BytesIO(render_chart(b[1], b[2], b[3], b[4], dpi=100)))
                w.add_image(img, f"A{r}")
                r += 18
        for col in range(1, 14):
            w.column_dimensions[get_column_letter(col)].width = 22 if col > 1 else 34
    if results is not None:
        d = wb.create_sheet(_sheet_name("TB data", used))
        d.append(["Entity"] + R.TB_COLUMNS)
        for e in results.entities:
            for t in e.tb:
                d.append([e.name, t["code"], t["name"], t["cat"], t["ifrs"], t["debit"], t["credit"], t["adj_code"], t["adj_pct"],
                          t["covered_tax"], t["counterparty"], t["notes"]])
        for c in d[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor=NAVY)
    wb.save(path)
    return path
