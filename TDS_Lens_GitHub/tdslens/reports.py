"""reports.py - Excel working papers and the Word letter to the client."""
import io
from datetime import date

import pandas as pd
import xlsxwriter
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from . import law
from .engine import EXCEPTIONS, money

# lakh and crore grouping in Excel
INR = r'[>=10000000]##\,##\,##\,##0;[>=100000]##\,##\,##0;##,##0'
INR2 = r'[>=10000000]##\,##\,##\,##0.00;[>=100000]##\,##\,##0.00;##,##0.00'

LINE_COLS = ["Row", "Date", "Voucher No", "Party", "PAN", "Payee Type", "Narration", "Amount", "Nature of Payment", "Section", "Payment Code",
             "Rate %", "Taxable Base", "TDS Required", "TDS Deducted", "Shortfall", "Excess Deducted", "TDS Deposit Date", "Status",
             "Remark Code", "Why", "Code Check", "AI Suggestion", "Confidence", "Needs Review", "Interest 1%", "Interest 1.5%", "Disallowance 30%"]


def facts(res):
    s, p = res["summary"], res["profile"]
    out = [f"{s['lines']} ledger lines and {s['payees']} payees were checked up to {p.as_on:%d %B %Y}.",
           f"TDS required is {money(s['required'])}. TDS deducted is {money(s['deducted'])}.",
           f"Tax not deducted or short deducted: {money(s['shortfall'])}.",
           f"Tax deducted but not deposited: {money(s['not_deposited'])}.",
           f"Interest under section 398(3) up to the report date: {money(s['interest'])}.",
           f"Late fee under section 427: {money(s['fee'])}.",
           f"Expense at risk of disallowance under section 35(b)(i): {money(s['disallowance'])}. This is avoidable if the tax is deducted and paid by {p.return_due:%d %B %Y}."]
    if s["needs_review"]:
        out.append(f"{s['needs_review']} lines worth {money(s['needs_review_amount'])} have an uncertain category and need a decision.")
    return out


def excel(res) -> bytes:
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True, "nan_inf_to_errors": True})
    f = lambda **k: wb.add_format({"font_name": "Calibri", "font_size": 11, **k})
    title, sub = f(bold=True, font_size=18, font_color="#1B2559"), f(italic=True, font_color="#5B6478")
    head = f(bold=True, font_color="white", bg_color="#1B2559", border=1, border_color="#D5DAE6", text_wrap=True, valign="vcenter")
    txt, wrap = f(valign="top"), f(text_wrap=True, valign="top")
    rs, dt, pc, num = f(num_format=INR, valign="top"), f(num_format="dd-mmm-yyyy", align="left", valign="top"), f(num_format="0.0#", valign="top"), f(num_format="0", valign="top")
    rs2 = f(num_format=INR2, valign="top")
    tot, totl = f(bold=True, num_format=INR, top=2, bg_color="#EEF1F8"), f(bold=True, top=2, bg_color="#EEF1F8")
    colors = {"Not deducted": "#F9D3D3", "Short deducted": "#FBDDCB", "Deducted, not deposited": "#F9D3D3", "Late": "#FCEBC5",
              "Excess deducted": "#DCE9FB", "Manual review": "#E6E0FA", "Correct": "#D3EFDA"}
    s, p, L, I, F = res["summary"], res["profile"], res["lines"], res["interest"], res["fees"]

    def cell(ws, r, c, v, fmt):
        if v is None or (not isinstance(v, (str, bool)) and pd.isna(v)):
            ws.write_blank(r, c, None, fmt)
        elif isinstance(v, date):
            ws.write_datetime(r, c, pd.Timestamp(v).to_pydatetime(), dt)
        elif isinstance(v, bool):
            ws.write_string(r, c, "Yes" if v else "", fmt)
        elif isinstance(v, str):
            ws.write_string(r, c, v, fmt)          # write_string: a narration that starts with "=" stays text
        else:
            ws.write_number(r, c, float(v), fmt)

    def sheet(name, df, widths, fmts, note):
        ws = wb.add_worksheet(name)
        ws.write(0, 0, name, title); ws.write(1, 0, note, sub)
        ws.set_row(3, 32)
        for c, col in enumerate(df.columns):
            ws.write(3, c, col, head); ws.set_column(c, c, widths.get(col, 14))
        for r, row in enumerate(df.itertuples(index=False), 4):
            for c, v in enumerate(row):
                cell(ws, r, c, v, fmts.get(df.columns[c], txt))
        ws.freeze_panes(4, 0); ws.hide_gridlines(2)
        if len(df):
            ws.autofilter(3, 0, 3 + len(df), len(df.columns) - 1)
        ws.set_landscape(); ws.fit_to_pages(1, 0); ws.repeat_rows(3)
        return ws

    # build data first; the summary sheet is created first so that it opens first
    ws = wb.add_worksheet("Summary")
    Lx = L.copy()
    Lx["Nature of Payment"] = [law.NATURES[n].label for n in Lx["Nature"]]
    Lx["AI Suggestion"] = [law.NATURES[n].label for n in Lx["AI Nature"]] if "AI Nature" in Lx else ""
    if "Confidence" not in Lx:
        Lx["Confidence"] = None
    W = {"Party": 32, "Narration": 42, "Why": 60, "Code Check": 36, "Nature of Payment": 28, "AI Suggestion": 28, "Section": 22, "Status": 22, "PAN": 14, "Row": 7, "Type": 20, "Position": 16, "Period": 14}
    money_cols = ["Amount", "Taxable Base", "TDS Required", "TDS Deducted", "Shortfall", "Excess Deducted", "Interest 1%", "Interest 1.5%", "Disallowance 30%", "Tax", "Tax rounded (rule 269)", "Tax Deductible", "Fee u/s 427"]
    FM = {**{c: rs for c in money_cols}, "Why": wrap, "Narration": wrap, "Code Check": wrap, "Rate %": pc, "Confidence": pc, "Row": num, "Months": num, "Days Late": num}

    def status_colors(w, df):
        if len(df):
            c = list(df.columns).index("Status")
            for k, v in colors.items():
                w.conditional_format(4, c, 3 + len(df), c, {"type": "cell", "criteria": "==", "value": f'"{k}"', "format": wb.add_format({"bg_color": v})})

    ex = Lx[Lx["Status"].isin(EXCEPTIONS) | Lx["Needs Review"]][LINE_COLS]
    w1 = sheet("Exceptions", ex, W, FM, "Lines that need action or a decision.")
    status_colors(w1, ex)
    w2 = sheet("All lines", Lx[LINE_COLS], W, FM, "Every ledger line with the reason for the result.")
    status_colors(w2, Lx)

    # interest sheet with live formulas so that a reviewer can test it
    wi = sheet("Interest 398(3)", I, W, FM, "Interest = tax rounded down to ₹100 (rule 269) x rate x months. The Interest column is a live formula.")
    ci = {c: i for i, c in enumerate(I.columns)}
    col = lambda n: xlsxwriter.utility.xl_col_to_name(ci[n])
    for r in range(len(I)):
        x = r + 5
        wi.write_formula(r + 4, ci["Tax rounded (rule 269)"], f"=FLOOR({col('Tax')}{x},100)", rs, I.iloc[r]["Tax rounded (rule 269)"])
        wi.write_formula(r + 4, ci["Interest"], f"={col('Tax rounded (rule 269)')}{x}*{col('Rate %')}{x}/100*{col('Months')}{x}", rs2, I.iloc[r]["Interest"])
    if len(I):
        wi.write(len(I) + 4, 0, "Total", totl)
        wi.write_formula(len(I) + 4, ci["Interest"], f"=SUM({col('Interest')}5:{col('Interest')}{len(I) + 4})", tot, s["interest"])
    sheet("Late fee 427", F, W, FM, "₹200 a day, limited to the tax deductible for the quarter.")
    code = Lx[Lx["Code Check"] != ""][["Date", "Voucher No", "Party", "Section Quoted", "Payment Code", "Code Check"]]
    sheet("Section codes", code, W, FM, "Entries that quote an old section or a different payment code.")
    sheet("Law table", pd.DataFrame(law.NAVIGATOR, columns=law.NAV_COLUMNS), {"Nature of payment": 46, "New reference (2025)": 26, "Rate": 32, "Threshold": 52, "Payment code": 16, "Old section (1961)": 16}, {}, "Page numbers refer to the ICAI edition of the Act as amended by the Finance Act, 2026.")

    ws.hide_gridlines(2); ws.set_column(0, 0, 58); ws.set_column(1, 1, 22); ws.set_column(2, 2, 60)
    ws.write(0, 0, "TDS Health Check", title); ws.write(1, 0, f"{p.name} | Tax year 2026-27 | Position on {p.as_on:%d %b %Y}", sub)
    for c, h in enumerate(["Particulars", "Amount (₹)", "Reference"]):
        ws.write(3, c, h, head)
    n = len(Lx) + 4
    lc = {c: xlsxwriter.utility.xl_col_to_name(i) for i, c in enumerate(LINE_COLS)}
    S = lambda c: f"=SUM('All lines'!{lc[c]}5:{lc[c]}{n})"
    rows = [("Payments checked", S("Amount"), s["amount"], ""), ("TDS required", S("TDS Required"), s["required"], "Section 393"),
            ("TDS deducted", S("TDS Deducted"), s["deducted"], ""), ("Not deducted or short deducted", S("Shortfall"), s["shortfall"], "Section 398(1)"),
            ("Deducted but not deposited", None, s["not_deposited"], "Rule 218"), ("Excess deducted", S("Excess Deducted"), s["excess"], "Correct through the statement or refund in Form 139"),
            ("Interest up to the report date", f"='Interest 398(3)'!{col('Interest')}{len(I) + 5}" if len(I) else None, s["interest"], "Section 398(3), rule 269"),
            ("Late fee on quarterly statements", f"=SUM('Late fee 427'!G5:G{len(F) + 4})", s["fee"], "Section 427"),
            ("Expense at risk of 30% disallowance", S("Disallowance 30%"), s["disallowance"], f"Section 35(b)(i). Avoidable up to {p.return_due:%d %b %Y}"),
            ("Tax on that disallowance", None, s["tax_on_disallowance"], f"At {p.tax_rate:g}%"),
            ("Short-deduction cases: 30% exposure if the Department contends it", None, s["short_exposure"], "Shown separately. Courts differed on this under the 1961 Act.")]
    for i, (a, fo, v, ref) in enumerate(rows, 4):
        ws.write(i, 0, a, txt); ws.write(i, 2, ref, txt)
        ws.write_formula(i, 1, fo, rs, v) if fo else ws.write_number(i, 1, v, rs)
    r = len(rows) + 6
    ws.write(r, 0, "Assumptions", f(bold=True, font_size=13, font_color="#1B2559"))
    notes = [f"Deductor: {p.entity}. Specified person: {'Yes' if p.specified else 'No'}. Turnover above ₹10 crore: {'Yes' if p.turnover_above_10cr else 'No'}.",
             "Amounts are taken as given, excluding GST.", "TDS is taken as deducted on the voucher date.",
             f"Months are counted by {'calendar month' if p.month_method == 'calendar' else 'elapsed month'}.",
             "Thresholds use only the lines in this ledger. Payments outside it are not counted.",
             "Payments to non-residents and salary are not computed.",
             "Categories were suggested by a machine-learning model and need the reviewer's approval."]
    for i, t in enumerate(notes, r + 1):
        ws.write(i, 0, f"{i - r}. {t}", txt)
    wb.close()
    return buf.getvalue()


# ------------------------------------------------------------------ Word letter
def _shade(cell, hexcolor):
    pr = cell._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hexcolor); pr.append(sh)


def _table(doc, header, rows, widths, right=()):
    t = doc.add_table(rows=1, cols=len(header)); t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    trp = t.rows[0]._tr.get_or_add_trPr(); h = OxmlElement("w:tblHeader"); h.set(qn("w:val"), "true"); trp.append(h)
    for r_i, row in enumerate([header] + rows):
        cells = t.rows[0].cells if r_i == 0 else t.add_row().cells
        for i, v in enumerate(row):
            cells[i].width = Cm(widths[i]); par = cells[i].paragraphs[0]; par.paragraph_format.space_after = Pt(2)
            run = par.add_run(str(v)); run.font.size = Pt(9.5)
            if i in right: par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if r_i == 0:
                run.bold = True; run.font.color.rgb = RGBColor(255, 255, 255); _shade(cells[i], "1B2559")
        cp = t.rows[-1]._tr.get_or_add_trPr(); cs = OxmlElement("w:cantSplit"); cp.append(cs)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def letter(res, firm="", member="", summary_text="") -> bytes:
    s, p, L = res["summary"], res["profile"], res["lines"]
    d = Document(); sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.2); sec.top_margin = sec.bottom_margin = Cm(2)
    st = d.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(11); st.paragraph_format.space_after = Pt(6)
    for i, sz in ((1, 15), (2, 12.5)):
        h = d.styles[f"Heading {i}"]; h.font.name = "Calibri"; h.font.size = Pt(sz); h.font.color.rgb = RGBColor(0x1B, 0x25, 0x59)
        for a in ("w:asciiTheme", "w:hAnsiTheme"):
            h.element.rPr.rFonts.attrib.pop(qn(a), None)
    if firm:
        r = d.add_paragraph().add_run(firm); r.bold = True; r.font.size = Pt(14)
    d.add_paragraph(f"{p.as_on:%d %B %Y}")
    d.add_paragraph(f"To\nThe Management\n{p.name}")
    r = d.add_paragraph().add_run("Subject: TDS health check for tax year 2026-27 (Income-tax Act, 2025)"); r.bold = True
    d.add_paragraph("Dear Sir / Madam,")
    d.add_paragraph("We checked your payment ledger for tax deduction at source, as the new Act has placed all TDS rates in section 393 from 1 April 2026. "
                    "Most of the points below can still be corrected at a low cost if action is taken soon.")
    d.add_heading("Summary", 1)
    if summary_text:
        d.add_paragraph(summary_text)
    else:
        for t in facts(res):
            d.add_paragraph(t, style="List Bullet")
    d.add_heading("Items that need action", 1)
    ex = L[L["Status"].isin(["Not deducted", "Short deducted", "Deducted, not deposited", "Late", "Excess deducted"])].copy()
    ex["_gap"] = ex["Shortfall"] + ex["Not Deposited"] + ex["Excess Deducted"]
    ex["_int"] = ex["Interest 1%"] + ex["Interest 1.5%"]
    if len(ex):
        g = ex.groupby(["Party", "Nature", "Status"], sort=False).agg(gap=("_gap", "sum"), intr=("_int", "sum")).reset_index().sort_values("gap", ascending=False)
        top = g.head(25)
        _table(d, ["Party", "Nature of payment", "Finding", "Tax (₹)", "Interest (₹)"],
               [[x.Party, law.NATURES[x.Nature].label, x.Status, money(x.gap)[1:], money(x.intr)[1:]] for x in top.itertuples()],
               [4.6, 4.6, 3.4, 2.0, 2.0], right=(3, 4))
        if len(g) > 25:
            d.add_paragraph(f"{len(g) - 25} smaller items are in the Excel working papers.")
    else:
        d.add_paragraph("No exceptions were found.")
    man = L[(L["Status"] == "Manual review") | L["Needs Review"]]
    if len(man):
        d.add_heading("Items on which we need information", 1)
        for x in man.drop_duplicates(["Party", "Narration"]).head(15).itertuples():
            d.add_paragraph(f"{x.Party}: {x.Narration} ({money(x.Amount)}, {x.Date:%d %b %Y})", style="List Bullet")
    d.add_heading("Recommended steps", 1)
    steps = []
    if s["shortfall"]: steps.append("Deduct or recover the tax shown above and deposit it with interest. Interest runs for every month or part of a month, so an early deposit saves cost.")
    if s["not_deposited"]: steps.append("Deposit the tax already deducted at once. Non-payment of deducted tax can attract prosecution under section 476.")
    if s["disallowance"]: steps.append(f"Complete deduction and deposit by {p.return_due:%d %B %Y} to protect the expense from disallowance.")
    if s["shortfall"]: steps.append("Where the payee has already paid tax on the income, obtain an accountant's certificate in Form 149 [section 398(2)].")
    if s["no_pan"]: steps.append("Collect valid PAN from the payees who have not given it. The rate is 20% until then.")
    if s["code_errors"]: steps.append(f"Correct the section or payment code in {s['code_errors']} entries and update the accounting software. {s['old_sections']} of them quote a section of the 1961 Act.")
    if s["excess"]: steps.append("Correct the excess deduction through the statement, or claim a refund in Form 139.")
    for t in steps or ["Continue the present process and repeat this check every quarter."]:
        d.add_paragraph(t, style="List Number")
    d.add_heading("Scope and limits", 1)
    d.add_paragraph("This check is based on the ledger given to us. It does not cover salary or payments to non-residents. Amounts are taken excluding GST, and tax is taken as deducted "
                    "on the voucher date. Notifications, circulars and court decisions issued after the publications used should be considered before acting.")
    d.add_paragraph("Yours faithfully,")
    d.add_paragraph(f"\n\n{member or 'Chartered Accountant'}\nMembership No.: ______________\nUDIN (if applicable): ______________")
    b = io.BytesIO(); d.save(b)
    return b.getvalue()


def template() -> bytes:
    """Blank upload format with help."""
    from .engine import INPUT_COLUMNS
    buf = io.BytesIO(); wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    h = wb.add_format({"bold": True, "font_color": "white", "bg_color": "#1B2559", "border": 1}); ws = wb.add_worksheet("Ledger")
    for i, c in enumerate(INPUT_COLUMNS):
        ws.write(0, i, c, h); ws.set_column(i, i, 18)
    ws.freeze_panes(1, 0)
    w = wb.add_worksheet("How to fill"); w.set_column(0, 0, 22); w.set_column(1, 1, 95); w.write_row(0, 0, ["Column", "What to enter"], h)
    for i, x in enumerate([("Date", "Date of credit or payment, whichever is earlier. dd-mm-yyyy."), ("Party", "Name of the payee. Required."),
                           ("PAN", "PAN of the payee. Leave blank if not available."), ("Ledger", "Expense ledger name, such as Audit Fees."),
                           ("Narration", "The voucher narration. Required. The AI reads this."), ("Amount", "Amount credited or paid, excluding GST. Required."),
                           ("TDS Deducted", "TDS booked in this voucher."), ("TDS Deposit Date", "Date of the challan. Leave blank if not deposited."),
                           ("Section Quoted", "Section or payment code used in the books, such as 194C or 1024."),
                           ("Declaration", "Type 'Transporter' or 'Form 121' if a declaration is on record."),
                           ("Certificate Rate %", "Rate in a lower deduction certificate under section 395(1), if any.")], 1):
        w.write_row(i, 0, x)
    wb.close()
    return buf.getvalue()
