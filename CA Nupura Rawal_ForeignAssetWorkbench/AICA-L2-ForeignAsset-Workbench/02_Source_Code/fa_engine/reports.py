"""Excel working paper and client memo. All figures come from the engine result."""
import io
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEAD = PatternFill("solid", fgColor="1F3A5F")


def rs(value):
    """Indian digit grouping: 12,34,567."""
    s, sign = str(abs(int(value))), "-" if value < 0 else ""
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        s = ",".join([head] + groups + [tail]) if head else ",".join(groups + [tail])
    return sign + s


def rate_text(cell):
    if cell["rate"] is not None:
        extra = f" (for {cell['required_date']:%d-%m-%Y})" if cell["rate_date"] != cell["required_date"] else ""
        return f"{cell['rate']} on {cell['rate_date']:%d-%m-%Y}{extra}"
    return cell["note"] or "-"


def flat_rows(rows):
    """Split money cells into Rs / foreign amount / rate columns."""
    out = []
    for row in rows:
        flat = {}
        for key, value in row.items():
            if key.startswith("_"):
                continue
            if isinstance(value, dict):
                flat[f"{key} (Rs)"] = value["inr"]
                flat[f"{key} - foreign amount"] = f"{value['currency']} {value['fc']:,.2f}"
                flat[f"{key} - rate used / date"] = rate_text(value)
            else:
                flat[key] = value
        if "_lot" in row:
            flat["Lot reference"] = row["_lot"]
        out.append(flat)
    return out


def _sheet(wb, title, records, note=None):
    ws = wb.create_sheet(title)
    if not records:
        ws.append(["Nothing to report"])
        return
    headers = list(records[0])
    ws.append(headers)
    for r in records:
        ws.append([float(v) if type(v).__name__ == "Decimal" else v for v in (r.get(h) for h in headers)])
    for i, h in enumerate(headers, 1):
        head = ws.cell(1, i)
        head.font, head.fill = Font(bold=True, color="FFFFFF"), HEAD
        head.alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[get_column_letter(i)].width = 30 if "rate used" in h else 20
        if h.endswith("(Rs)") or h[:3] in ("(b)", "(c)", "(d)", "(e)") or h.startswith("Total t"):
            for row in range(2, ws.max_row + 1):
                ws.cell(row, i).number_format = "#,##,##0"
    # text that begins with "=" must never become a formula
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str) and c.value.startswith("="):
                c.data_type = "s"
    ws.freeze_panes = "A2"
    if note:
        ws.append([])
        ws.append([note])


def excel_report(result, rules, rate_info="", prior=None, tax=None):
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    lines = [["Schedule FA & Foreign Income working paper"], ["Taxpayer", result["taxpayer"]],
             ["Assessment year", rules["periods"]["assessment_year"]],
             ["Schedule FA period", f"{rules['periods']['fa_start']} to {rules['periods']['fa_end']}"],
             ["FSI / TR period", f"{rules['periods']['fsi_start']} to {rules['periods']['fsi_end']}"],
             ["Prepared on", date.today().isoformat()], ["Rates", rate_info or rules["fx"]["source_note"]], [],
             ["Choices applied (confirm before filing)"]]
    lines += [[k, str(v)] for k, v in rules["choices"].items()]
    lines += [[], ["Warnings and points to check"]] + [[w] for w in result["warnings"]]
    for line in lines:
        ws.append(line)
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 34, 90
    for row in ws.iter_rows():
        for c in row:
            if isinstance(c.value, str) and c.value.startswith("="):
                c.data_type = "s"
    _sheet(wb, "A1 Depository", flat_rows(result["A1"]))
    _sheet(wb, "A2 Custodial", flat_rows(result["A2"]),
           "Column 11 is shown with a break-up by nature; the ITR utility may ask for the nature separately.")
    _sheet(wb, "A3 Equity & Debt", flat_rows(result["A3"]))
    _sheet(wb, "C Immovable Property", flat_rows(result["C"]))
    _sheet(wb, "House property", result["HP"])
    _sheet(wb, "FSI", result["FSI"], "Capital gains are not included. " + rules["compliance"]["ftc_form"])
    _sheet(wb, "TR", result["TR"])
    _sheet(wb, "FSI conversion lines", result["fsi_lines"])
    _sheet(wb, "Black Money check", [{"Test": k, "Result": v} for k, v in result["BMA"].items()])
    audit = []
    for table in ("A1", "A2", "A3"):
        for n, row in enumerate(result[table], 1):
            for key, v in row.items():
                if isinstance(v, dict):
                    audit.append({"Table": table, "Row": n, "Column": key, "Currency": v["currency"],
                                  "Foreign amount": v["fc"], "Rate": v["rate"], "Rate date": v["rate_date"],
                                  "Required date": v["required_date"], "Multiple rates": v["note"], "Value (Rs)": v["inr"]})
    _sheet(wb, "Audit trail", audit)
    if prior is not None:
        _sheet(wb, "Prior year check", prior)
    if tax:
        _sheet(wb, "Average rate", tax["slabs"])
        ws = wb["Average rate"]
        ws.append([])
        for row in tax["summary"]:
            ws.append([row["Step"], row["Amount (Rs)"]])
        ws.append(["Average rate", float(tax["rate"])])
        ws.cell(ws.max_row, 2).number_format = "0.00%"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def covering_note(result, rules):
    """Template narrative (demo mode). Every number here comes from the engine."""
    b, comp = result["BMA"], rules["compliance"]
    peak_sum = lambda t, col: sum(r[col]["inr"] for r in result[t])
    paid = sum(r["(c) Tax paid outside India"] for r in result["FSI"])
    relief = sum(r["(e) Tax relief available"] for r in result["FSI"])
    income = sum(r["(b) Income from outside India"] for r in result["FSI"])
    text = [
        f"We have prepared the foreign asset disclosure working for assessment year {rules['periods']['assessment_year']}. "
        "Schedule FA covers the calendar year 2025; Schedules FSI and TR cover the financial year 2025-26.",
        f"Your return should disclose {len(result['A1'])} depository account(s) in Table A1, "
        f"{len(result['A2'])} custodial account(s) in Table A2 and {len(result['A3'])} holding lot(s) in Table A3."]
    if result["A3"]:
        text.append(f"The closing value of equity holdings on 31 December 2025 is Rs {rs(peak_sum('A3', 'Closing value'))}.")
    if result["C"]:
        cost = sum(r["Total investment (at cost)"]["inr"] for r in result["C"])
        text.append(f"{len(result['C'])} immovable property(ies) outside India with a total cost of Rs {rs(cost)} "
                    "should be disclosed in Table C.")
    text.append(f"Foreign income (other than capital gains) for FSI is Rs {rs(income)}; foreign tax paid is Rs {rs(paid)} "
                f"and the relief computed is Rs {rs(relief)}.")
    return "\n\n".join(text)


def conclusions(result, rules):
    """Fixed wording - never sent to AI."""
    b, comp = result["BMA"], rules["compliance"]
    paid = sum(r["(c) Tax paid outside India"] for r in result["FSI"])
    out = [f"Black Money Act check: highest aggregate value Rs {rs(b['Highest simultaneous aggregate value (Rs)'])}; "
           f"sum of individual peaks Rs {rs(b['Conservative test: sum of individual peaks (Rs)'])}; threshold "
           f"Rs {rs(b['Threshold (Rs)'])}. Status: {b['Status']}. Penalty exposure per assessment year under "
           f"sections 42/43: Rs {rs(b['Penalty exposure per assessment year (Rs)'])}.",
           f"Disclosure in Schedule FA: {b['Disclosure in Schedule FA']}. The Rs 20 lakh relaxation does not remove "
           "the duty to disclose or the tax on any income not offered."]
    if paid:
        out.append(f"File {comp['ftc_form'].split(' applies')[0].rstrip(' -')} with proof of foreign tax, preferably before "
                   "the return; the outer date for AY 2026-27 is 31 March 2027 where the return was filed under "
                   "section 139(1) or 139(4).")
    out.append("If the return already filed is wrong or incomplete, a revised return is free until 31 December 2026 and "
               "allowed with a fee until 31 March 2027; a belated return closes on 31 December 2026. For earlier "
               "years, evaluate FAST-DS 2026 eligibility before it closes on 31 December 2026.")
    return out


def memo_docx(result, rules, narrative, prior=None):
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.add_heading("Client memo: foreign assets and foreign income", 0)
    doc.add_paragraph(f"Client: {result['taxpayer']}\nDate: {date.today():%d %B %Y}\nStatus: DRAFT for CA review")
    for para in narrative.split("\n\n"):
        doc.add_paragraph(para)
    doc.add_heading("Conclusions and actions", 1)
    for line in conclusions(result, rules):
        doc.add_paragraph(line, style="List Bullet")
    if prior:
        doc.add_heading("Earlier years: points from the returns already filed", 1)
        for f in prior:
            doc.add_paragraph(f"AY {f['Assessment year']} [{f['Level']}] Table {f['Table']} - {f['Item']}: {f['Finding']}",
                              style="List Bullet")
    if result["warnings"]:
        doc.add_heading("Points to check", 1)
        for w in result["warnings"]:
            doc.add_paragraph(w, style="List Bullet")
    doc.add_heading("Basis", 1)
    doc.add_paragraph("Rupee values use SBI telegraphic transfer buying rates from a community archive, to be "
                      "verified. Several positions are contested; see the rulebook. This draft is not an opinion "
                      "until reviewed and signed by the Chartered Accountant.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
