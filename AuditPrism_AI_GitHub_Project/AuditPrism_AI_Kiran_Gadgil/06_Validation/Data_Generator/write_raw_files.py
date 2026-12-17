"""
AuditPrism AI - Stage 0: writes the raw data files (Set A + Set B) and the answer key
from the model built by generate_raw_data.py.
"""
import os, re, pickle, random, datetime as dt
from collections import defaultdict
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

random.seed(7)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output" + ("_small" if os.environ.get("AP_SMALL") else ""))
A = os.path.join(OUT, "Raw_Data_Set_A")
B = os.path.join(OUT, "Raw_Data_Set_B_alternate_formats")
m = pickle.load(open(os.path.join(OUT, "_model.pkl"), "rb"))
globals().update(m)
COMPANY = "Shreeyash Engineering Pvt. Ltd."
BANK = "Deccan Commercial Bank Ltd."
FY_END = dt.date(2026, 3, 31)
SYNTH = "Synthetic data for AuditPrism AI demo - all names, numbers and the bank are fictitious"
GLNAME = {c[0]: c[1] for c in COA}
V = {v["VendorCode"]: v for v in vendors}
C = {c["CustomerCode"]: c for c in customers}
I = {i["ItemCode"]: i for i in items}


def inr(x, dec=2):
    neg = x < 0
    x = abs(round(x, dec))
    s = f"{x:.{dec}f}"
    whole, frac = (s.split(".") + [""])[:2]
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        whole = head + "," + tail
    out = whole + ("." + frac if dec else "")
    return "-" + out if neg else out


def fix_rs(text):
    return re.sub(r"Rs ([\d,]+\.\d{2}|[\d,]+)", lambda mm: "Rs " + inr(float(mm.group(1).replace(",", "")),
                                                                      2 if "." in mm.group(1) else 0), text)


def d2(d):
    return d.strftime("%d-%m-%Y")


# ------------------------------------------------------------------ Excel helper
THIN = Side(style="thin", color="BFBFBF")
ACC = '_(* #,##,##0.00_);_(* (#,##,##0.00);_(* "0"_);_(@_)'


def xl(path, sheets, title_rows=True):
    """sheets: list of (sheet_name, title_lines, DataFrame, money_cols)"""
    wb = Workbook()
    wb.remove(wb.active)
    for name, titles, df, money in sheets:
        ws = wb.create_sheet(name[:31])
        r = 1
        ncol = max(1, len(df.columns))
        for t in titles:
            ws.cell(row=r, column=1, value=t).font = Font(bold=True, size=12 if r == 1 else 10)
            if title_rows:
                ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=ncol)
                ws.cell(row=r, column=1).alignment = Alignment(horizontal="center")
            r += 1
        if titles:
            r += 1
        hdr = r
        for j, c in enumerate(df.columns, start=1):
            cell = ws.cell(row=r, column=j, value=c)
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="D9E1F2")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
        for row in df.itertuples(index=False):
            r += 1
            for j, v in enumerate(row, start=1):
                if isinstance(v, float) and pd.isna(v):
                    v = None
                if hasattr(v, "date") and not isinstance(v, dt.date):
                    v = v.date()
                cell = ws.cell(row=r, column=j, value=v)
                col = df.columns[j - 1]
                if col in money and isinstance(v, (int, float)):
                    cell.number_format = ACC
                    cell.alignment = Alignment(horizontal="right")
                elif isinstance(v, dt.date):
                    cell.number_format = "DD-MM-YYYY"
                elif col in ("Details", "Why it is not an anomaly", "Planted anomaly", "Test that should catch it", "Documents needed"):
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
        for j, c in enumerate(df.columns, start=1):
            w = max([len(str(c))] + [len(str(x)) for x in df.iloc[:400, j - 1].tolist()]) + 2
            ws.column_dimensions[get_column_letter(j)].width = 80 if c in ("Details", "Why it is not an anomaly") else min(max(w, 9), 55 if c not in ("Planted anomaly", "Test that should catch it", "Documents needed") else 30)
        ws.freeze_panes = ws.cell(row=hdr + 1, column=1)
    wb.save(path)


# ================================================================== 01 GL dump (SAP-style fixed width .txt)
gl = GLDF.copy()
gl["PostingDate"] = pd.to_datetime(gl.PostingDate)


def sap_amt(a):
    s = f"{abs(a):,.2f}"
    return s + ("-" if a < 0 else " ")


cols = [("CoCd", 4), ("G/L Acct", 8), ("Account Name", 30), ("DocumentNo", 10), ("Ty", 2), ("Pstng Date", 10), ("Entry Date", 10),
        ("User", 9), ("Reference", 16), ("Vendor", 6), ("Customer", 8), ("Text", 40), ("Amount in LC", 18)]
lines = [COMPANY, "G/L Account Line Item Display", "Company Code 1000   Fiscal Year 2025-26   Posting Periods 01 to 12",
         f"Run date {dt.date(2026, 5, 4):%d.%m.%Y}  User AUDITEXT", ""]
hdr = "|" + "|".join(f"{n:<{w}}" for n, w in cols) + "|"
sep = "-" * len(hdr)
lines += [sep, hdr, sep]
for i, r in enumerate(gl.sort_values(["GL", "PostingDate", "DocNo"]).itertuples()):
    vals = ["1000", r.GL, GLNAME[r.GL][:30], r.DocNo, r.DocType, r.PostingDate.strftime("%d.%m.%Y"), r.EntryDate.strftime("%d.%m.%Y"),
            r.User, str(r.Ref)[:16], r.Vendor, r.Customer, str(r.Text)[:40]]
    s = "|" + "|".join(f"{str(v):<{w}}" for v, (n, w) in zip(vals, cols[:-1])) + "|" + f"{sap_amt(r.Amount):>18}" + "|"
    lines.append(s)
    if i and i % 55 == 0:          # SAP-style page header repeats
        lines += ["", sep, hdr, sep]
lines += [sep, f"|{'*  Total':<{len(hdr) - 21}}{sap_amt(gl.Amount.sum()):>18}|", sep, SYNTH]
open(os.path.join(A, "01_SAP_GL_Line_Items_FY2025-26.txt"), "w", encoding="utf-8").write("\n".join(lines))

# ================================================================== 02 Trial balance
tb = TB.copy()
tbx = pd.DataFrame({
    "G/L Account": tb.GL, "Account Description": tb.Name,
    "Opening Dr": tb.Opening.clip(lower=0), "Opening Cr": (-tb.Opening).clip(lower=0),
    "Period Debit": tb.Debit, "Period Credit": tb.Credit,
    "Closing Dr": tb.Closing.clip(lower=0), "Closing Cr": (-tb.Closing).clip(lower=0)})
tot = tbx.iloc[:, 2:].sum()
tbx = pd.concat([tbx, pd.DataFrame([{"G/L Account": "", "Account Description": "TOTAL", **tot.to_dict()}])])
money = list(tbx.columns[2:])
xl(os.path.join(A, "02_Trial_Balance_31-03-2026.xlsx"),
   [("TB 31.03.2026", [COMPANY, "Trial Balance as at 31-03-2026 (Company Code 1000)", "Amounts in INR", SYNTH], tbx, money)])

# ================================================================== 03 Financial statements (Rs lakh)
L = 1e5
cl = tb.set_index("GL").Closing
op = tb.set_index("GL").Opening


def s(glist, src=cl):
    return sum(src.get(g, 0) for g in glist)


rev_ops = -s(["410100", "410200"]); oth = -s(["420200"])
cmc = s(["510100", "510200", "510300", "520100"]); chg_fg = s(["520200"])
emp = s(["530100", "530200", "530300"]); fin = s(["550100", "550200"]); dep = s(["560100"])
othx = s(["540100", "540200", "540300", "540400", "540500", "540600", "540700", "540800", "570100"])
pbt = rev_ops + oth - cmc - chg_fg - emp - fin - dep - othx
pl = pd.DataFrame([
    ("I", "Revenue from operations", "21", rev_ops), ("II", "Other income", "22", oth), ("III", "Total income (I+II)", "", rev_ops + oth),
    ("IV", "Expenses", "", None), ("", "Cost of materials consumed", "23", cmc), ("", "Changes in inventories of finished goods", "24", chg_fg),
    ("", "Employee benefits expense", "25", emp), ("", "Finance costs", "26", fin), ("", "Depreciation and amortisation expense", "27", dep),
    ("", "Other expenses", "28", othx), ("", "Total expenses (IV)", "", cmc + chg_fg + emp + fin + dep + othx),
    ("V", "Profit before tax (III-IV)", "", pbt), ("VI", "Tax expense (provision pending)", "", 0.0), ("VII", "Profit for the year", "", pbt)],
    columns=["Sr", "Particulars", "Note", "FY 2025-26 (Rs lakh)"])
pl["FY 2025-26 (Rs lakh)"] = pl["FY 2025-26 (Rs lakh)"].apply(lambda x: None if x is None else round(x / L, 2))
ppe = s(["310100", "310200", "310300", "310900"]); ppe0 = s(["310100", "310200", "310300", "310900"], op)
inv = s(["320100", "320200", "320300"]); inv0 = s(["320100", "320200", "320300"], op)
oca = s(["350100", "350300", "350400", "399999"]); oca0 = s(["350100", "350300", "350400", "399999"], op)
eq_oe = -s(["120100"], op) + pbt
bs = pd.DataFrame([
    ("ASSETS", "", None, None), ("Non-current assets", "", None, None),
    ("Property, plant and equipment", "3", ppe, ppe0), ("Current assets", "", None, None),
    ("Inventories", "4", inv, inv0), ("Trade receivables", "5", s(["330100"]), s(["330100"], op)),
    ("Cash and bank balances", "6", s(["340100", "340200"]), s(["340100", "340200"], op)),
    ("Other current assets", "7", oca, oca0),
    ("TOTAL ASSETS", "", ppe + inv + s(["330100", "340100", "340200"]) + oca, ppe0 + inv0 + s(["330100", "340100", "340200"], op) + oca0),
    ("EQUITY AND LIABILITIES", "", None, None), ("Share capital", "8", -s(["110100"]), -s(["110100"], op)),
    ("Other equity", "9", eq_oe, -s(["120100"], op)), ("Non-current liabilities", "", None, None),
    ("Long-term borrowings", "10", -s(["210100"]), -s(["210100"], op)), ("Current liabilities", "", None, None),
    ("Short-term borrowings", "11", -s(["220100"]), -s(["220100"], op)), ("Trade payables", "12", -s(["230100"]), -s(["230100"], op)),
    ("Other current liabilities", "13", -s(["230200", "230400", "230500"]), -s(["230200", "230400", "230500"], op)),
    ("TOTAL EQUITY AND LIABILITIES", "", -s(["110100", "210100", "220100", "230100", "230200", "230400", "230500"]) + eq_oe,
     -s(["110100", "120100", "210100", "220100", "230100", "230200", "230400", "230500"], op))],
    columns=["Particulars", "Note", "As at 31-03-2026 (Rs lakh)", "As at 31-03-2025 (Rs lakh)"])
for c in bs.columns[2:]:
    bs[c] = bs[c].apply(lambda x: None if x is None else round(x / L, 2))
grp = tb[["FSLine", "GL", "Name"]].rename(columns={"FSLine": "Financial statement line", "GL": "G/L Account", "Name": "Account Description"})
grp = grp.sort_values(["Financial statement line", "G/L Account"])
# Financial statements are prepared in Excel by the accounts team, with formulas for totals.
# PLANTED: 'Total expenses (IV)' is typed in as a value, Rs 5.00 lakh lower than the sum of the expense lines,
# so profit before tax (a formula) is overstated by Rs 5.00 lakh.
import xlsxwriter
FS_PLUG = 5.00   # Rs lakh


def write_fs(path):
    wb = xlsxwriter.Workbook(path)
    tfmt = wb.add_format({"bold": True, "font_size": 12, "align": "center"})
    sfmt = wb.add_format({"bold": True, "align": "center"})
    hfmt = wb.add_format({"bold": True, "bg_color": "#D9E1F2", "border": 1, "align": "center", "text_wrap": True})
    nfmt = wb.add_format({"num_format": '_(* #,##,##0.00_);_(* (#,##,##0.00);_(* "0"_);_(@_)'})
    bnfmt = wb.add_format({"num_format": '_(* #,##,##0.00_);_(* (#,##,##0.00);_(* "0"_);_(@_)', "bold": True})
    bfmt = wb.add_format({"bold": True})

    # ---- Balance sheet
    ws = wb.add_worksheet("Balance Sheet")
    for i, t in enumerate([COMPANY, "Balance Sheet as at 31 March 2026 (Schedule III)", SYNTH]):
        ws.merge_range(i, 0, i, 3, t, tfmt if i == 0 else sfmt)
    hdr = 4
    for j, c in enumerate(bs.columns):
        ws.write(hdr, j, c, hfmt)
    pos = {}
    for k, r in enumerate(bs.itertuples(index=False)):
        row = hdr + 1 + k
        pos[r[0]] = row
        ws.write(row, 0, r[0], bfmt if r[2] is None or str(r[0]).isupper() else None)
        ws.write(row, 1, r[1])
    for col in (2, 3):
        L_ = "C" if col == 2 else "D"
        for k, r in enumerate(bs.itertuples(index=False)):
            row = hdr + 1 + k
            if r[col] is None or (isinstance(r[col], float) and pd.isna(r[col])):
                continue
            if r[0] == "TOTAL ASSETS":
                refs = [f"{L_}{pos[x] + 1}" for x in ("Property, plant and equipment", "Inventories", "Trade receivables", "Cash and bank balances", "Other current assets")]
                ws.write_formula(row, col, "=" + "+".join(refs), bnfmt, r[col])
            elif r[0] == "TOTAL EQUITY AND LIABILITIES":
                refs = [f"{L_}{pos[x] + 1}" for x in ("Share capital", "Other equity", "Long-term borrowings", "Short-term borrowings", "Trade payables", "Other current liabilities")]
                ws.write_formula(row, col, "=" + "+".join(refs), bnfmt, r[col])
            else:
                ws.write_number(row, col, r[col], nfmt)
    ws.set_column(0, 0, 36); ws.set_column(1, 1, 7); ws.set_column(2, 3, 22)

    # ---- Profit and loss
    ws = wb.add_worksheet("Profit and Loss")
    for i, t in enumerate([COMPANY, "Statement of Profit and Loss for the year ended 31 March 2026", SYNTH]):
        ws.merge_range(i, 0, i, 3, t, tfmt if i == 0 else sfmt)
    for j, c in enumerate(pl.columns):
        ws.write(hdr, j, c, hfmt)
    rowof = {}
    for k, r in enumerate(pl.itertuples(index=False)):
        rowof[r[1]] = hdr + 1 + k
    D = lambda lbl: f"D{rowof[lbl] + 1}"
    exp_lines = ["Cost of materials consumed", "Changes in inventories of finished goods", "Employee benefits expense", "Finance costs",
                 "Depreciation and amortisation expense", "Other expenses"]
    vals = {r[1]: r[3] for r in pl.itertuples(index=False)}
    true_te = round(sum(vals[x] for x in exp_lines), 2)
    plug_te = round(true_te - FS_PLUG, 2)
    ti = round(vals["Revenue from operations"] + vals["Other income"], 2)
    for k, r in enumerate(pl.itertuples(index=False)):
        row = hdr + 1 + k
        ws.write(row, 0, r[0]); ws.write(row, 1, r[1], bfmt if "Total" in r[1] or "Profit" in r[1] else None); ws.write(row, 2, r[2])
        lbl = r[1]
        if lbl == "Total income (I+II)":
            ws.write_formula(row, 3, f"={D('Revenue from operations')}+{D('Other income')}", bnfmt, ti)
        elif lbl == "Total expenses (IV)":
            ws.write_number(row, 3, plug_te, bnfmt)          # typed in, not a formula
        elif lbl == "Profit before tax (III-IV)":
            ws.write_formula(row, 3, f"={D('Total income (I+II)')}-{D('Total expenses (IV)')}", bnfmt, round(ti - plug_te, 2))
        elif lbl == "Profit for the year":
            ws.write_formula(row, 3, f"={D('Profit before tax (III-IV)')}-{D('Tax expense (provision pending)')}", bnfmt, round(ti - plug_te, 2))
        elif r[3] is not None and not (isinstance(r[3], float) and pd.isna(r[3])):
            ws.write_number(row, 3, r[3], nfmt)
    ws.set_column(0, 0, 5); ws.set_column(1, 1, 42); ws.set_column(2, 2, 6); ws.set_column(3, 3, 22)

    # ---- GL grouping
    ws = wb.add_worksheet("GL Grouping")
    for i, t in enumerate([COMPANY, "Grouping of G/L accounts to financial statement lines"]):
        ws.merge_range(i, 0, i, 2, t, tfmt if i == 0 else sfmt)
    for j, c in enumerate(grp.columns):
        ws.write(3, j, c, hfmt)
    for k, r in enumerate(grp.itertuples(index=False)):
        for j, v in enumerate(r):
            ws.write_string(4 + k, j, str(v))
    ws.set_column(0, 0, 42); ws.set_column(1, 1, 12); ws.set_column(2, 2, 40)
    wb.close()
    return true_te, plug_te, ti


FS_TRUE_TE, FS_PLUG_TE, FS_TI = write_fs(os.path.join(A, "03_Financial_Statements_FY2025-26.xlsx"))
ANSWER_KEY.append(dict(ID="A99", Anomaly="Total typed in instead of a formula, understating expenses", Report="A",
                       Test="Manipulated totals (footing and hard-coded totals)", Documents="Financial statements (Excel); Trial balance",
                       Details=f"In the Profit and Loss sheet, 'Total expenses (IV)' is typed in as Rs {FS_PLUG_TE:,.2f} lakh while every other total uses a formula. The six expense lines add up to Rs {FS_TRUE_TE:,.2f} lakh, so expenses are understated and profit before tax is overstated by Rs 5.00 lakh (Rs 5,00,000). Profit per the P&L therefore differs from the trial balance and from the movement in other equity.",
                       Amount_INR=500000, Department="Accounts & Finance", Sensitivity="Normal", SIA_anchor="SIA 280, SIA 230"))

# ================================================================== 04 MIS presentation (pptx)
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.dml.color import RGBColor
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

months = pd.period_range("2025-04", "2026-03", freq="M")
rv = gl[gl.GL.isin(["410100", "410200"])].copy()
rv["P"] = rv.PostingDate.dt.to_period("M")
mon_books = (-rv.groupby("P").Amount.sum()).reindex(months, fill_value=0)
inc = gl[(gl.GL == "420200") & (gl.User == "GL01")].copy()
inc["P"] = inc.PostingDate.dt.to_period("M")
mon_inc = (-inc.groupby("P").Amount.sum()).reindex(months, fill_value=0)
mon_mis = mon_books + mon_inc
mon_mis.iloc[-1] += 3200000.00

mis_rev = mon_mis.sum()
mis_oth = OTHINC - mon_inc.sum()
mis = [("Revenue", mis_rev), ("Other income", mis_oth), ("Material cost", MAT), ("Employee cost", EMP), ("Other expenses", OTH),
       ("EBITDA", mis_rev + mis_oth - MAT - EMP - OTH), ("Finance cost", FIN), ("Depreciation", DEP),
       ("Profit before tax", mis_rev + mis_oth - MAT - EMP - OTH - FIN - DEP)]

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
NAVY = RGBColor(0x1F, 0x3A, 0x5F)


def title_slide(t, sub):
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    tb_ = sl.shapes.add_textbox(Inches(0.8), Inches(2.4), Inches(11.5), Inches(1.4)).text_frame
    tb_.text = t
    tb_.paragraphs[0].runs[0].font.size = Pt(36); tb_.paragraphs[0].runs[0].font.bold = True
    tb_.paragraphs[0].runs[0].font.color.rgb = NAVY
    p = tb_.add_paragraph(); p.text = sub; p.runs[0].font.size = Pt(18)
    p = tb_.add_paragraph(); p.text = SYNTH; p.runs[0].font.size = Pt(10)
    return sl


def head(sl, t):
    tf = sl.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(12), Inches(0.8)).text_frame
    tf.text = t
    tf.paragraphs[0].runs[0].font.size = Pt(26); tf.paragraphs[0].runs[0].font.bold = True
    tf.paragraphs[0].runs[0].font.color.rgb = NAVY


def table(sl, data, left, top, width, colw=None, font=14):
    rows, cols_ = len(data), len(data[0])
    shp = sl.shapes.add_table(rows, cols_, left, top, width, Inches(0.42 * rows))
    t = shp.table
    for i, row in enumerate(data):
        for j, v in enumerate(row):
            c = t.cell(i, j)
            c.text = str(v) if str(v) else " "
            para = c.text_frame.paragraphs[0]
            para.runs[0].font.size = Pt(font)
            para.runs[0].font.bold = (i == 0) or str(row[0]) in ("EBITDA", "Profit before tax", "Total")
            if j > 0 and i > 0:
                from pptx.enum.text import PP_ALIGN
                para.alignment = PP_ALIGN.RIGHT
    if colw:
        for j, w in enumerate(colw):
            t.columns[j].width = w
    return t


title_slide(f"{COMPANY}", "Management Information Report - FY 2025-26  |  Board meeting, 28 April 2026")

sl = prs.slides.add_slide(prs.slide_layouts[6]); head(sl, "Key highlights - FY 2025-26")
tf = sl.shapes.add_textbox(Inches(0.8), Inches(1.4), Inches(11.5), Inches(5)).text_frame
for k, txt in enumerate([
        f"Revenue: Rs {mis_rev / 1e7:.2f} Cr, ahead of budget",
        f"EBITDA: Rs {mis[5][1] / 1e7:.2f} Cr ({mis[5][1] / mis_rev * 100:.1f}% margin)",
        f"Profit before tax: Rs {mis[8][1] / 1e7:.2f} Cr",
        "Order book healthy going into FY 2026-27",
        "Term loan repaid on schedule: Rs 1.00 Cr during the year"]):
    p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
    p.text = "• " + txt; p.runs[0].font.size = Pt(22); p.space_after = Pt(14)

sl = prs.slides.add_slide(prs.slide_layouts[6]); head(sl, "Profit & Loss summary (Rs lakh)")
data = [["Particulars", "FY 2025-26"]] + [[k, inr(v / L)] for k, v in mis]
table(sl, data, Inches(2.5), Inches(1.3), Inches(8), [Inches(5), Inches(3)], font=16)

sl = prs.slides.add_slide(prs.slide_layouts[6]); head(sl, "Monthly revenue (Rs lakh)")
cd = CategoryChartData()
cd.categories = [p.strftime("%b-%y") for p in months]
cd.add_series("Revenue", [round(v / L, 2) for v in mon_mis])
ch = sl.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.8), Inches(1.3), Inches(11.7), Inches(5.6), cd).chart
ch.has_legend = False
ch.plots[0].has_data_labels = True
ch.plots[0].data_labels.font.size = Pt(10)
ch.plots[0].data_labels.number_format = '0.0'
ch.plots[0].data_labels.number_format_is_linked = False

sl = prs.slides.add_slide(prs.slide_layouts[6]); head(sl, "Balance sheet summary as at 31 March 2026 (Rs lakh)")
bsd = [["Assets", "Rs lakh"], ["Fixed assets (net)", inr(ppe / L)], ["Inventories", inr(inv / L)], ["Trade receivables", inr(s(['330100']) / L)],
       ["Cash and bank", inr(s(['340100', '340200']) / L)], ["Other current assets", inr(oca / L)],
       ["Total", inr((ppe + inv + s(['330100', '340100', '340200']) + oca) / L)]]
lia = [["Equity & liabilities", "Rs lakh"], ["Net worth", inr((-s(['110100']) + eq_oe) / L)], ["Borrowings", inr(-s(['210100', '220100']) / L)],
       ["Trade payables", inr(-s(['230100']) / L)], ["Other current liabilities", inr(-s(['230200', '230400', '230500']) / L)],
       ["", ""], ["Total", inr((-s(['110100', '210100', '220100', '230100', '230200', '230400', '230500']) + eq_oe) / L)]]
table(sl, bsd, Inches(0.6), Inches(1.4), Inches(5.9), [Inches(3.9), Inches(2.0)])
table(sl, lia, Inches(6.9), Inches(1.4), Inches(5.9), [Inches(3.9), Inches(2.0)])

# segment table rendered as a PICTURE (as in many real MIS decks)
dom = -cl["410100"]; exp_ = -cl["410200"]
seg = [["Segment", "Rs lakh", "% share"], ["Domestic OEM", inr((dom + 3200000) / L), f"{(dom + 3200000) / mis_rev * 100:.1f}%"],
       ["Exports", inr(exp_ / L), f"{exp_ / mis_rev * 100:.1f}%"], ["Export incentives", inr(mon_inc.sum() / L), f"{mon_inc.sum() / mis_rev * 100:.1f}%"],
       ["Total revenue", inr(mis_rev / L), "100.0%"]]
fig, ax = plt.subplots(figsize=(8, 2.6), dpi=150)
ax.axis("off")
tbl = ax.table(cellText=seg[1:], colLabels=seg[0], loc="center", cellLoc="right", colLoc="center")
tbl.scale(1, 1.9); tbl.auto_set_font_size(False); tbl.set_fontsize(12)
for (r_, c_), cell in tbl.get_celld().items():
    if r_ == 0 or r_ == len(seg) - 1:
        cell.set_text_props(weight="bold")
    if c_ == 0:
        cell.set_text_props(ha="left")
img = os.path.join(OUT, "_segment.png")
plt.savefig(img, bbox_inches="tight"); plt.close()
sl = prs.slides.add_slide(prs.slide_layouts[6]); head(sl, "Revenue by segment - FY 2025-26")
sl.shapes.add_picture(img, Inches(1.8), Inches(1.6), width=Inches(9.6))
tf = sl.shapes.add_textbox(Inches(1.8), Inches(6.3), Inches(9), Inches(0.5)).text_frame
tf.text = "Table pasted from the MIS workbook"; tf.paragraphs[0].runs[0].font.size = Pt(11)

sl = prs.slides.add_slide(prs.slide_layouts[6]); head(sl, "Working capital indicators")
dd_ = s(["330100"]) / mis_rev * 365
tf = sl.shapes.add_textbox(Inches(0.8), Inches(1.4), Inches(11.5), Inches(4)).text_frame
for k, txt in enumerate([f"Debtor days: {dd_:.0f} days", f"Inventory: Rs {inv / 1e7:.2f} Cr",
                         f"Trade payables: Rs {-s(['230100']) / 1e7:.2f} Cr", "Cash credit limit: Rs 3.50 Cr; utilised Rs 3.00 Cr"]):
    p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
    p.text = "• " + txt; p.runs[0].font.size = Pt(22); p.space_after = Pt(14)
prs.save(os.path.join(A, "04_MIS_Presentation_FY2025-26.pptx"))

seg_df = pd.DataFrame([[r[0], float(r[1].replace(",", "")), r[2]] for r in seg[1:]], columns=seg[0])
xl(os.path.join(A, "18_MIS_Slide6_Segment_Table_converted_by_user.xlsx"),
   [("Converted", ["MIS slide 6 - Revenue by segment (converted from picture by user using Excel 'Data from Picture')",
                   "Source: 04_MIS_Presentation_FY2025-26.pptx, slide 6"], seg_df, ["Rs lakh"])])

# ================================================================== 05 Purchase register PDF (page totals)
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
styles = getSampleStyleSheet()

pr = pd.DataFrame(PURCHASES).sort_values(["InvDate", "DocNo"]).reset_index(drop=True)


def footer(canvas, doc_):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.drawString(30, 18, SYNTH)
    canvas.drawRightString(landscape(A4)[0] - 30, 18, f"Page {doc_.page}")
    canvas.restoreState()


def paged_pdf(path, title_lines, header, rows, sum_cols, colw, per_page=34, fontsize=6.6, portrait=False, extra_first=None):
    size = A4 if portrait else landscape(A4)
    doc_ = SimpleDocTemplate(path, pagesize=size, leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=30)
    story = []
    grand = [0.0] * len(sum_cols)
    chunks = [rows[i:i + per_page] for i in range(0, len(rows), per_page)]
    for pi, ch in enumerate(chunks):
        for k, t in enumerate(title_lines):
            story.append(Paragraph(f"<b>{t}</b>" if k == 0 else t, styles["Normal"] if k else styles["Heading4"]))
        if pi == 0 and extra_first:
            story += extra_first
        story.append(Spacer(1, 4))
        page_tot = [sum(r[c] for r in ch) for c in sum_cols]
        grand = [g + p for g, p in zip(grand, page_tot)]
        body = [[inr(v) if (j in sum_cols or isinstance(v, float)) and v != "" else v for j, v in enumerate(r)] for r in ch]
        tot_row = [""] * len(header)
        tot_row[1] = "Page total"
        for c, v in zip(sum_cols, page_tot):
            tot_row[c] = inr(v)
        data = [header] + body + [tot_row]
        if pi == len(chunks) - 1:
            g_row = [""] * len(header); g_row[1] = "GRAND TOTAL"
            for c, v in zip(sum_cols, grand):
                g_row[c] = inr(v)
            data.append(g_row)
        t = Table(data, colWidths=colw, repeatRows=1)
        st = [("FONT", (0, 0), (-1, -1), "Helvetica", fontsize), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", fontsize),
              ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black), ("LINEABOVE", (0, -1 if pi < len(chunks) - 1 else -2), (-1, -1), 0.6, colors.black),
              ("FONT", (0, len(ch) + 1), (-1, -1), "Helvetica-Bold", fontsize), ("VALIGN", (0, 0), (-1, -1), "TOP"),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2), ("TOPPADDING", (0, 0), (-1, -1), 1.2)]
        for c in sum_cols:
            st.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
        t.setStyle(TableStyle(st))
        story.append(t)
        if pi < len(chunks) - 1:
            story.append(PageBreak())
    doc_.build(story, onFirstPage=footer, onLaterPages=footer)
    return grand


rows = []
for i, r in enumerate(pr.itertuples(), start=1):
    rows.append([i, d2(r.InvDate), r.DocNo, r.VendorCode, r.VendorName[:26], r.GSTIN, str(r.InvoiceNo)[:18], r.GRNNo,
                 str(r.Description)[:30], r.Taxable, r.GST, r.Total])
paged_pdf(os.path.join(A, "05_Purchase_Register_FY2025-26.pdf"),
          [COMPANY, "Purchase Register (GST) - Period 01-04-2025 to 31-03-2026 - All vendors - Amounts in INR"],
          ["Sr", "Inv Date", "Doc No", "Vendor", "Vendor Name", "GSTIN", "Invoice No", "GRN No", "Description", "Taxable Value", "GST @18%", "Invoice Total"],
          rows, [9, 10, 11], [22, 44, 52, 32, 110, 72, 80, 46, 120, 62, 52, 62])

# ================================================================== 06 Sales register CSV (semicolon, Indian numbers, title line)
sr = pd.DataFrame(SALES).sort_values(["InvDate", "InvoiceNo"]).reset_index(drop=True)
out = ["Sales Register;Period 01-04-2025 to 15-04-2026;" + COMPANY, ""]
out.append(";".join(["Bill Date", "Bill No", "Voucher Type", "Party Code", "Party Name", "Party GSTIN", "Item Code", "Qty", "Rate",
                     "Assessable Value", "GST Amount", "Bill Amount", "Against Bill", "Remarks"]))
for r in sr.itertuples():
    out.append(";".join([d2(r.InvDate), r.InvoiceNo, "Sales" if r.Type == "Invoice" else "Credit Note", r.CustomerCode, r.CustomerName,
                         r.GSTIN or "", r.ItemCode or "", str(r.Qty), inr(r.Rate) if r.Rate != "" else "",
                         inr(r.Taxable), inr(r.GST), inr(r.Total), r.RefInvoice or "", r.Remarks or ""]))
out += ["", SYNTH]
open(os.path.join(A, "06_Sales_Register_01Apr2025-15Apr2026.csv"), "w", encoding="utf-8").write("\n".join(out))

# ================================================================== 07 Vendor master (SAP-like headings)
vm = pd.DataFrame(vendors)[["VendorCode", "VendorName", "Address", "City", "State", "GSTIN", "PAN", "BankAccount", "IFSC", "Category", "PaymentTermsDays", "MSME", "UdyamNo", "CreatedOn", "CreatedBy"]]
vm.columns = ["Vendor", "Name 1", "Street/House No", "City", "Region", "GST Reg No", "PAN No", "Bank Acct", "Bank Key", "Vendor Group", "Pymt Terms (days)", "MSME", "Udyam Reg No", "Created On", "Created By"]
vm["Bank Acct"] = vm["Bank Acct"].astype(str)
xl(os.path.join(A, "07_Vendor_Master.xlsx"), [("LFA1 extract", [], vm, [])])

# ================================================================== v3: GST purchase register and GSTR-2B
VST = {v["VendorCode"]: v["GSTIN"][:2] for v in vendors}
gst_rows, b2_rows = [], []
tt_plants = {"inter_as_intra": None, "intra_as_inter": None}; mm_inv = None
for r in pr.itertuples(index=False):
    inter = VST.get(r.VendorCode, "27") != "27"
    if inter and tt_plants["inter_as_intra"] is None: tt_plants["inter_as_intra"] = r; inter_show = False
    elif (not inter) and r.VendorCode == "V0012" and tt_plants["intra_as_inter"] is None: tt_plants["intra_as_inter"] = r; inter_show = True
    else: inter_show = inter
    half = round(r.GST / 2, 2)
    cg, sg, ig = (0.0, 0.0, r.GST) if inter_show else (half, round(r.GST - half, 2), 0.0)
    gst_rows.append([r.InvDate, r.GSTIN, r.VendorName, r.InvoiceNo, r.Taxable, 18, cg, sg, ig, r.Total, "Maharashtra" if not inter else {"24": "Gujarat", "29": "Karnataka"}[VST[r.VendorCode]]])
    if r.VendorCode == "V0031" and r.InvDate >= dt.date(2026, 2, 1):
        continue                                   # supplier did not file: missing from GSTR-2B
    tx, gs = r.Taxable, r.GST
    if r.VendorCode == "V0012" and r.InvDate.month == 11 and mm_inv is None:
        tx = round(r.Taxable - 10000, 2); gs = round(tx * 0.18, 2); mm_inv = r.InvoiceNo
    half = round(gs / 2, 2)
    b2_rows.append([r.GSTIN, r.VendorName, r.InvoiceNo, r.InvDate, tx, 0.0 if not inter else gs, half if not inter else 0.0, round(gs - half, 2) if not inter else 0.0, f"{r.InvDate:%b-%Y}"])
gdf = pd.DataFrame(gst_rows, columns=["Invoice Date", "Supplier GSTIN", "Supplier Name", "Invoice No", "Taxable Value", "GST Rate %", "CGST", "SGST", "IGST", "Invoice Value", "Place of Supply"])
xl(os.path.join(A, "19_GST_Purchase_Register_FY2025-26.xlsx"), [("GST Purchase Register", [COMPANY, "GST purchase register (inward supplies) - FY 2025-26"], gdf, ["Taxable Value", "CGST", "SGST", "IGST", "Invoice Value"])])
bdf = pd.DataFrame(b2_rows, columns=["GSTIN of Supplier", "Trade/Legal Name", "Invoice Number", "Invoice Date", "Taxable Value", "Integrated Tax", "Central Tax", "State/UT Tax", "Return Period"])
xl(os.path.join(A, "20_GSTR-2B_Apr2025-Mar2026.xlsx"), [("B2B", [COMPANY + " - GSTIN 27AAACS0000A1Z5 (fictitious)", "GSTR-2B: ITC available - B2B invoices, Apr-2025 to Mar-2026"], bdf, ["Taxable Value", "Integrated Tax", "Central Tax", "State/UT Tax"])])
_a, _b = tt_plants["inter_as_intra"], tt_plants["intra_as_inter"]
ANSWER_KEY.append(dict(ID="B94", Anomaly="Wrong GST type: CGST+SGST on an inter-state purchase and IGST on an intra-state purchase", Report="B", Test="GST compliance",
    Documents="GST purchase register; Vendor master", Details=f"{_a.VendorName} (Gujarat/Karnataka) invoice {_a.InvoiceNo} dated {_a.InvDate:%d-%b-%Y} charged CGST+SGST instead of IGST; {_b.VendorName} (Maharashtra) invoice {_b.InvoiceNo} dated {_b.InvDate:%d-%b-%Y} charged IGST instead of CGST+SGST.",
    Amount_INR=round(_a.GST + _b.GST, 2), Department="Accounts & Finance", Sensitivity="Normal", SIA_anchor="SIA 160"))
_miss = [r for r in pr.itertuples(index=False) if r.VendorCode == "V0031" and r.InvDate >= dt.date(2026, 2, 1)]
ANSWER_KEY.append(dict(ID="B95", Anomaly="Input tax credit in the books not available in GSTR-2B", Report="B", Test="ITC vs GSTR-2B",
    Documents="GST purchase register; GSTR-2B", Details=f"{len(_miss)} invoice(s) of V0031 {_miss[0].VendorName if _miss else ''} from Feb-Mar 2026 (GST Rs {sum(r.GST for r in _miss):,.2f}) are missing from GSTR-2B (supplier has not filed). Invoice {mm_inv} of V0012 is reported Rs 10,000 lower in GSTR-2B.",
    Amount_INR=round(sum(r.GST for r in _miss) + 1800, 2), Department="Accounts & Finance", Sensitivity="Normal", SIA_anchor="SIA 160"))

# ================================================================== v3: actuarial valuation report (management's expert) for gratuity
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas as rl_canvas
EXP = os.path.join(OUT, "Expert_Reports"); os.makedirs(EXP, exist_ok=True)
G = GRAT
lines = ["JOSHI ACTUARIAL CONSULTANTS (fictitious)", "Consulting Actuaries, Pune", "", "ACTUARIAL VALUATION REPORT - GRATUITY", f"Client: {COMPANY}", "Valuation date: 31st March 2026",
  "Standard: AS 15 (Revised) Employee Benefits / Ind AS 19", "Method: Projected Unit Credit Method", "Actuary: A. R. Joshi, Fellow of the Institute of Actuaries of India (FIAI), Membership No. 00000 (fictitious)",
  "Report date: 12th April 2026", "", "1. Data", f"Number of employees valued: {G['valued']}", "Employee data as provided by the Company as at 31st December 2025.", f"Total monthly salary (basic + DA): Rs 31,48,200",
  "", "2. Assumptions", f"Discount rate: {G['rate']:.2f}% per annum", f"Salary escalation rate: {G['esc']:.2f}% per annum", f"Attrition rate: {G['attr']:.2f}% per annum", "Mortality: Indian Assured Lives Mortality (2012-14) Ultimate", "Retirement age: 58 years",
  "", "3. Reconciliation of the defined benefit obligation (Rs)", f"Opening obligation: {G['opening']:,.2f}", f"Current service cost: {G['service']:,.2f}", f"Interest cost: {G['interest']:,.2f}",
  f"Benefits paid: ({G['paid']:,.2f})", f"Actuarial loss: {G['loss']:,.2f}", f"Closing obligation as at 31st March 2026: {G['closing']:,.2f}", "", "4. Amount to be recognised",
  f"Liability to be recognised in the balance sheet: Rs {G['closing']:,.2f}", f"Expense to be recognised in the statement of profit and loss: Rs {G['service'] + G['interest'] + G['loss']:,.2f}", "",
  "The valuation relies on the data supplied by the Company, which has not been audited by us.", "This is a fictitious report created for testing AuditPrism AI."]
c = rl_canvas.Canvas(os.path.join(EXP, "Actuarial_Valuation_Gratuity_31-03-2026.pdf"), pagesize=A4); y = 800
for t in lines:
    c.setFont("Helvetica-Bold" if t.isupper() or t[:2] in ("1.", "2.", "3.", "4.") else "Helvetica", 10.5); c.drawString(55, y, t); y -= 16
c.save()

# ================================================================== 08/09 Sub-ledgers
def subledger(party_codes, glc, key, names, opening, vendor=True):
    rows_ = []
    for code in party_codes:
        ob = opening[code]                    # vendor: + = we owe (Cr); customer: + = receivable (Dr)
        bal = ob
        rows_.append(dict(PartyCode=code, PartyName=names[code], Date=dt.date(2025, 4, 1), VchType="Opening Balance", VchNo="", Ref="",
                          Narration="", Debit=0.0, Credit=0.0, Balance=abs(bal),
                          DrCr=("Cr" if bal >= 0 else "Dr") if vendor else ("Dr" if bal >= 0 else "Cr")))
        g = GLDF[(GLDF.GL == glc) & (GLDF[key] == code)].sort_values(["PostingDate", "DocNo"])
        for r in g.itertuples():
            dr, cr = (r.Amount, 0.0) if r.Amount > 0 else (0.0, -r.Amount)
            bal += (cr - dr) if vendor else (dr - cr)
            vt = {"KR": "Purchase", "KZ": "Payment", "DR": "Sales", "DZ": "Receipt", "DG": "Credit Note", "SA": "Journal"}.get(r.DocType, r.DocType)
            rows_.append(dict(PartyCode=code, PartyName=names[code], Date=r.PostingDate, VchType=vt, VchNo=r.DocNo, Ref=r.Ref,
                              Narration=r.Text, Debit=amt2(dr), Credit=amt2(cr), Balance=abs(round(bal, 2)),
                              DrCr=("Cr" if bal >= 0 else "Dr") if vendor else ("Dr" if bal >= 0 else "Cr")))
    df = pd.DataFrame(rows_)
    df.columns = ["Party Code", "Party Name", "Date", "Voucher Type", "Voucher No", "Reference", "Narration", "Debit", "Credit", "Closing Balance", "Dr/Cr"]
    return df


def amt2(x):
    return round(float(x), 2)


vn = {c: V[c]["VendorName"] for c in V}
cn_ = {c: C[c]["CustomerName"] for c in C}
cred = subledger(sorted(V), "230100", "Vendor", vn, VOPEN, True)
debt = subledger(sorted(C), "330100", "Customer", cn_, CUOPEN, False)
xl(os.path.join(A, "08_Creditors_Ledger_FY2025-26.xlsx"), [("Creditors", [COMPANY, "Creditors Ledger - 01-04-2025 to 31-03-2026", SYNTH], cred, ["Debit", "Credit", "Closing Balance"])])
xl(os.path.join(A, "09_Debtors_Ledger_FY2025-26.xlsx"), [("Debtors", [COMPANY, "Debtors Ledger - 01-04-2025 to 31-03-2026", SYNTH], debt, ["Debit", "Credit", "Closing Balance"])])

# ================================================================== 10 Bank statement PDF + CSV
st = STMT.copy()
open_bal = OPENING["340100"]
srows = []
for r in st.itertuples():
    ref = str(r.Ref) if (str(r.Ref).isdigit() and len(str(r.Ref)) == 6) or r.Ref == "CHG" else f"{random.randint(10**11, 10**12 - 1)}"
    srows.append([d2(r.TxnDate), d2(r.ValueDate), r.Description[:44], ref[:14], float(r.Withdrawal) if r.Withdrawal else "",
                  float(r.Deposit) if r.Deposit else "", float(r.Balance)])


def bank_pdf(path):
    size = landscape(A4)
    doc_ = SimpleDocTemplate(path, pagesize=size, leftMargin=30, rightMargin=30, topMargin=26, bottomMargin=30)
    story = [Paragraph(f"<b>{BANK}</b> - Shivajinagar Branch, Pune (IFSC DCBL0001021)", styles["Heading4"]),
             Paragraph(f"Statement of Account - Current Account No. 0021 5021 7788 - {COMPANY}", styles["Normal"]),
             Paragraph(f"Period: 01-04-2025 to 15-04-2026 &nbsp;&nbsp;&nbsp; Opening balance: {inr(open_bal)} Cr &nbsp;&nbsp;&nbsp; Currency: INR", styles["Normal"]),
             Spacer(1, 6)]
    header = ["Txn Date", "Value Date", "Description", "Chq/Ref No", "Withdrawal (Dr)", "Deposit (Cr)", "Balance"]
    data = [header] + [[r[0], r[1], r[2], r[3], inr(r[4]) if r[4] != "" else "", inr(r[5]) if r[5] != "" else "", inr(r[6])] for r in srows]
    t = Table(data, colWidths=[56, 56, 250, 80, 90, 90, 95], repeatRows=1)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 7), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7),
                           ("ALIGN", (4, 0), (-1, -1), "RIGHT"), ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2), ("TOPPADDING", (0, 0), (-1, -1), 1.2)]))
    story.append(t)
    story.append(Spacer(1, 6))
    story.append(Paragraph(f"Closing balance as on 15-04-2026: {inr(srows[-1][6])} Cr. This is a computer generated statement.", styles["Normal"]))
    doc_.build(story, onFirstPage=footer, onLaterPages=footer)


bank_pdf(os.path.join(A, "10_Bank_Statement_DCB_CA5021_FY2025-26.pdf"))
bcsv = pd.DataFrame(srows, columns=["Txn Date", "Value Date", "Description", "Chq/Ref No", "Withdrawal (Dr)", "Deposit (Cr)", "Balance"])
bcsv.to_csv(os.path.join(A, "10b_Bank_Statement_DCB_CA5021_FY2025-26.csv"), index=False)

# ================================================================== 11 Bank book
bb = BANKBOOK.copy()
bbx = pd.DataFrame({"Date": bb.Date, "Voucher No": bb.VoucherNo, "Particulars": bb.Particulars, "Instrument": bb.Mode,
                    "Cheque No": bb.ChequeNo, "Receipts": bb.Receipts, "Payments": bb.Payments, "Balance": bb.Balance, "Narration": bb.Narration})
ob_row = pd.DataFrame([{"Date": dt.date(2025, 4, 1), "Voucher No": "", "Particulars": "Opening Balance", "Instrument": "", "Cheque No": "",
                        "Receipts": 0.0, "Payments": 0.0, "Balance": OPENING["340100"], "Narration": ""}])
bbx = pd.concat([ob_row, bbx])
xl(os.path.join(A, "11_Bank_Book_DCB_CA5021_FY2025-26.xlsx"),
   [("Bank Book", [COMPANY, f"Bank Book - {BANK} CA 5021 - 01-04-2025 to 31-03-2026", SYNTH], bbx, ["Receipts", "Payments", "Balance"])])

# ================================================================== 12 BRS (as prepared by company)
brs = [("Balance as per bank book (Dr) as on 31-03-2026", "", "", BOOK_CLOSE)]
brs.append(("Add: Cheques issued but not presented for payment", "", "", None))
unp_sum = 0.0
for b_ in unpresented:
    brs.append((f"    Chq {b_['ChequeNo']} dt {d2(b_['Date'])} - {b_['Particulars']}", d2(b_["Date"]), b_["ChequeNo"], b_["Payments"]))
    unp_sum += b_["Payments"]
brs.append(("Less: Cheques deposited but not credited by bank", "", "", None))
tr_sum = 0.0
for b_ in in_transit:
    brs.append((f"    {b_['Particulars']} (deposited {d2(b_['Date'])})", d2(b_["Date"]), "", -b_["Receipts"]))
    tr_sum += b_["Receipts"]
brs.append(("Less: Bank charges debited by bank, not accounted", "", "", -(charges_mar + 175000.00)))
final = BOOK_CLOSE + unp_sum - tr_sum - charges_mar - 175000.00
brs.append(("Balance as per bank statement (Cr) as on 31-03-2026", "", "", final))
brsdf = pd.DataFrame(brs, columns=["Particulars", "Date", "Cheque No", "Amount (INR)"])
assert abs(final - STMT_CLOSE_FY) < 1
xl(os.path.join(A, "12_BRS_DCB_CA5021_31-03-2026.xlsx"),
   [("BRS", [COMPANY, f"Bank Reconciliation Statement - {BANK} CA 5021 - as on 31-03-2026", "Prepared by: TREAS02   Reviewed by: ________", SYNTH],
     brsdf, ["Amount (INR)"])])

# ================================================================== 13 Bank balance certificate PDF
doc_ = SimpleDocTemplate(os.path.join(A, "13_Bank_Balance_Certificate_31-03-2026.pdf"), pagesize=A4, leftMargin=60, rightMargin=60, topMargin=60)
story = [Paragraph(f"<b>{BANK}</b>", styles["Title"]), Paragraph("Shivajinagar Branch, Pune 411005", styles["Normal"]), Spacer(1, 14),
         Paragraph("Ref: DCBL/SVJ/BC/2026/0418 &nbsp;&nbsp;&nbsp;&nbsp; Date: 09-04-2026", styles["Normal"]), Spacer(1, 10),
         Paragraph("<b>TO WHOMSOEVER IT MAY CONCERN - BALANCE CERTIFICATE</b>", styles["Normal"]), Spacer(1, 8),
         Paragraph(f"We certify that the following balances stood in the books of the bank in the name of <b>{COMPANY}</b> as at the close of business on 31 March 2026:", styles["Normal"]),
         Spacer(1, 10)]
cert = [["Account", "Account No.", "Balance (INR)", "Dr / Cr", "Remarks"],
        ["Current Account", "XXXX XXXX 7788 (CA 5021)", inr(STMT_CLOSE_FY), "Cr", ""],
        ["Cash Credit", "XXXX 77105", inr(-cl["220100"]), "Dr", "Limit Rs 3.50 Cr"],
        ["Term Loan", "XXXX 88412", inr(-cl["210100"]), "Dr", "Repayable quarterly"],
        ["Fixed Deposit", "FD/88/2291", inr(1000000.00), "Cr", "Lien vs CC; matures 14-09-2026"]]
t = Table(cert, colWidths=[78, 118, 82, 36, 161])
t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 8), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
                       ("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("ALIGN", (2, 0), (2, -1), "RIGHT")]))
story += [t, Spacer(1, 14), Paragraph("Interest accrued but not applied is not included above. This certificate is issued at the request of the customer without any risk and responsibility on the part of the bank.", styles["Normal"]),
          Spacer(1, 30), Paragraph("For Deccan Commercial Bank Ltd.<br/><br/>Branch Manager", styles["Normal"]), Spacer(1, 40),
          Paragraph(f"<font size=7>{SYNTH}</font>", styles["Normal"])]
doc_.build(story)

# ================================================================== 14 Balance confirmations (template/summary)
cf = pd.DataFrame(conf)
cf.columns = ["Party Type", "Party Code", "Party Name", "Balance as per Books (INR)", "Balance Confirmed by Party (INR)", "Response Status",
              "Response Date", "Email Reference", "Party's Remarks"]
xl(os.path.join(A, "14_Balance_Confirmations_31-03-2026.xlsx"),
   [("Confirmations", [COMPANY, "Balance confirmation tracker - suppliers and customers - as at 31-03-2026", SYNTH], cf,
     ["Balance as per Books (INR)", "Balance Confirmed by Party (INR)"])])

# ================================================================== 15 Stock ledger
stx = pd.DataFrame(STOCK_TX)
rows_ = []
for it in items:
    c = it["ItemCode"]
    rows_.append(dict(Date=dt.date(2025, 4, 1), Item=c, Description=it["Description"], Class=it["Class"], UOM=it["UOM"], TxnType="OPENING",
                      Ref="", QtyIn=OPEN_QTY[c], QtyOut=0, Rate=it["StdRate"]))
    g = stx[stx.ItemCode == c].sort_values(["Date", "Qty"], ascending=[True, False])
    for r in g.itertuples():
        rows_.append(dict(Date=r.Date, Item=c, Description=it["Description"], Class=it["Class"], UOM=it["UOM"], TxnType=r.Type, Ref=r.Ref,
                          QtyIn=r.Qty if r.Qty > 0 else 0, QtyOut=-r.Qty if r.Qty < 0 else 0, Rate=it["StdRate"]))
sl_ = pd.DataFrame(rows_)
sl_["Value In"] = (sl_.QtyIn * sl_.Rate).round(2)
sl_["Value Out"] = (sl_.QtyOut * sl_.Rate).round(2)
sl_.columns = ["Date", "Item Code", "Item Description", "Item Class", "UOM", "Transaction Type", "Reference", "Qty In", "Qty Out",
               "Std Rate", "Value In", "Value Out"]
summ = []
for it in items:
    c = it["ItemCode"]
    g = sl_[sl_["Item Code"] == c]
    qin, qout = g["Qty In"].sum() - OPEN_QTY[c], g["Qty Out"].sum()
    summ.append(dict(**{"Item Code": c, "Item Description": it["Description"], "Item Class": it["Class"], "UOM": it["UOM"],
                        "Opening Qty": OPEN_QTY[c], "Receipts Qty": qin, "Issues Qty": qout, "Closing Qty": CLOSE_QTY[c],
                        "Std Rate": it["StdRate"], "Closing Value": round(CLOSE_QTY[c] * it["StdRate"], 2)}))
summ = pd.DataFrame(summ)
xl(os.path.join(A, "15_Stock_Ledger_FY2025-26.xlsx"),
   [("Stock Ledger", [COMPANY, "Item-wise Stock Ledger (at standard cost) - 01-04-2025 to 31-03-2026", SYNTH], sl_, ["Std Rate", "Value In", "Value Out"]),
    ("Stock Summary", [COMPANY, "Stock Summary as at 31-03-2026", SYNTH], summ, ["Std Rate", "Closing Value"])])

# ================================================================== 16 Physical verification sheets
pv = PV.copy()
pv.insert(0, "Sr", range(1, len(pv) + 1))
pv["Remarks"] = ""
pv.columns = ["Sr", "Location", "Item Code", "Item Description", "UOM", "Physical Qty Counted", "Counted By", "Verified By", "Count Date", "Remarks"]
xl(os.path.join(A, "16_Physical_Verification_Sheets_31-03-2026.xlsx"),
   [("PV Count", [COMPANY, "Physical verification of inventory - blind count - 31-03-2026", SYNTH], pv, [])])

# ================================================================== 17 Employee master
em = pd.DataFrame(employees)
em.columns = ["Emp Code", "Employee Name", "Designation", "Department", "Residential Address", "Salary Bank A/c", "IFSC", "Date of Joining"]
em["Salary Bank A/c"] = em["Salary Bank A/c"].astype(str)
xl(os.path.join(A, "17_Employee_Master.xlsx"), [("Employees", [COMPANY, "Employee master (HR) - as at 31-03-2026", SYNTH], em, [])])

# ================================================================== SET B: alternate formats, same data
vt = {"KR": "Purchase", "KZ": "Payment", "DR": "Sales", "DZ": "Receipt", "DG": "Credit Note", "SA": "Journal"}
glb = GLDF.sort_values(["PostingDate", "DocNo"]).copy()
gb = pd.DataFrame({"Date": glb.PostingDate, "Vch Type": glb.DocType.map(vt), "Vch No.": glb.DocNo,
                   "Ledger": glb.GL.map(lambda g: f"{GLNAME[g]} ({g})"),
                   "Party": glb.apply(lambda r: V[r.Vendor]["VendorName"] if r.Vendor else (C[r.Customer]["CustomerName"] if r.Customer else ""), axis=1),
                   "Debit": glb.Amount.clip(lower=0), "Credit": (-glb.Amount).clip(lower=0), "Narration": glb.Text,
                   "Ref No.": glb.Ref, "Entered By": glb.User, "Entered On": glb.EntryDate})
xl(os.path.join(B, "01_Day_Book_Tally_style_FY2025-26.xlsx"), [("Day Book", [COMPANY, "Day Book 1-Apr-25 to 31-Mar-26"], gb, ["Debit", "Credit"])])

pb = pr.copy()
pbx = pd.DataFrame({"Bill Date": pb.InvDate, "Supplier": pb.VendorName, "Supplier GSTIN": pb.GSTIN, "Bill No": pb.InvoiceNo, "Our Ref": pb.DocNo,
                    "MRN/GRN": pb.GRNNo, "Particulars": pb.Description, "Assessable Value": pb.Taxable,
                    "CGST 9%": (pb.GST / 2).round(2), "SGST 9%": (pb.GST - (pb.GST / 2).round(2)).round(2), "Bill Value": pb.Total})
xl(os.path.join(B, "05_Purchase_Register_FY2025-26.xlsx"), [("Purchase Register", [COMPANY, "Purchase Register"], pbx,
                                                              ["Assessable Value", "CGST 9%", "SGST 9%", "Bill Value"])])
sb_ = pd.DataFrame({"Invoice Dt": sr.InvDate, "Invoice No": sr.InvoiceNo, "Type": sr.Type, "Customer": sr.CustomerName, "Cust Code": sr.CustomerCode,
                    "Product": sr.ItemCode, "Quantity": sr.Qty, "Net Amount": sr.Taxable, "Tax": sr.GST, "Gross Amount": sr.Total,
                    "Reference Invoice": sr.RefInvoice})
xl(os.path.join(B, "06_Sales_Register_01Apr2025-15Apr2026.xlsx"), [("Sales", [], sb_, ["Net Amount", "Tax", "Gross Amount"])], title_rows=False)
bcsv2 = bcsv.rename(columns={"Txn Date": "Date", "Withdrawal (Dr)": "Debit", "Deposit (Cr)": "Credit", "Chq/Ref No": "Cheque No/Ref"})
bcsv2.to_csv(os.path.join(B, "10_Bank_Statement_DCB_CA5021.csv"), index=False)
tbb = pd.DataFrame({"Ledger Code": tb.GL, "Ledger Name": tb.Name,
                    "Opening Balance": tb.Opening.apply(lambda x: f"{inr(abs(x))} {'Dr' if x >= 0 else 'Cr'}"),
                    "Debit": tb.Debit.apply(inr), "Credit": tb.Credit.apply(inr),
                    "Closing Balance": tb.Closing.apply(lambda x: f"{inr(abs(x))} {'Dr' if x >= 0 else 'Cr'}")})
tbb.to_csv(os.path.join(B, "02_Trial_Balance_31-03-2026.csv"), index=False)

# ================================================================== Answer key + control totals
ak = pd.DataFrame(ANSWER_KEY)
ak["Details"] = ak.Details.apply(fix_rs)
ak = ak.sort_values("ID").reset_index(drop=True)
idmap, cnt = {}, defaultdict(int)
for old in ak.ID:
    cnt[old[0]] += 1
    idmap[old] = f"{old[0]}{cnt[old[0]]:02d}"
ak["ID"] = ak.ID.map(idmap)
ak["Details"] = ak.Details.apply(lambda t: re.sub(r"\b([ABC]\d{2})\b", lambda mm: idmap.get(mm.group(1), mm.group(1)), t))
ak.columns = ["ID", "Planted anomaly", "Report", "Test that should catch it", "Documents needed", "Details", "Amount (INR)",
              "Department", "Sensitivity", "SIA anchor"]
fp = pd.DataFrame([
    ("Term loan instalments of Rs 25,00,000 each quarter and the opening GST payment of Rs 28,50,000 (user TREAS01)", "Round-sum test", "Bank repayment schedule and GST return; genuine round amounts"),
    ("Round-sum journals by CFO_ADMIN dated 31-03-2026", "Round-sum test", "Not a false positive: these are the post-closing entries (Report B). Expected to appear in both tests"),
    ("Rent from V0022 Sai Leela Estates: same amount every month", "Duplicate test (same vendor + amount)", "Recurring monthly invoices with different invoice numbers and months; not duplicates"),
    ("Year-end closing stock journals dated 31-03-2026, entered 06-04-2026", "Post-closing entries test", "Entered before books closed on 10-04-2026; normal"),
    ("Export incentive accruals by GL01 each quarter", "Manual journal review", "Routine accruals; non-round amounts"),
    ("April 2026 credit note on a January 2026 invoice (rate difference)", "Cut-off test", "Original invoice not in the last days of March; not a cut-off case"),
    ("Monthly bank charges booked by TREAS01", "Bank vs books", "Booked monthly from the statement; March charges are a normal BRS item")],
    columns=["Item", "Test that may flag it", "Why it is not an anomaly"])
ctl = pd.DataFrame([
    ("GL dump: number of lines", len(GLDF)), ("GL dump: net total (should be 0)", round(GLDF.Amount.sum(), 2)),
    ("Trial balance: total closing debits", round(TB.Closing.clip(lower=0).sum(), 2)),
    ("Revenue from operations (books)", round(REV, 2)), ("MIS revenue", round(MIS_REV, 2)),
    ("Profit before tax (books)", round(PROFIT, 2)),
    ("Purchase register: rows", len(pr)), ("Purchase register: grand total", round(pr.Total.sum(), 2)),
    ("Sales register FY 2025-26 (net of credit notes): total", round(sr[sr.InvDate <= FY_END].Total.sum(), 2)),
    ("Bank book closing balance 31-03-2026", BOOK_CLOSE), ("Bank statement closing balance 31-03-2026", STMT_CLOSE_FY),
    ("Trade payables (TB)", round(-TB.set_index('GL').loc['230100', 'Closing'], 2)),
    ("Trade receivables (TB)", round(TB.set_index('GL').loc['330100', 'Closing'], 2)),
    ("Stock ledger closing value", round(sum(CLOSE_QTY[c] * I[c]['StdRate'] for c in I), 2)),
    ("Inventories (TB)", round(TB[TB.GL.isin(['320100', '320200', '320300'])].Closing.sum(), 2))], columns=["Control total", "Value"])
xl(os.path.join(OUT, "AuditPrism_Stage0_Answer_Key.xlsx"),
   [("Planted anomalies", ["AuditPrism AI - Stage 0 answer key", f"{COMPANY} (fictitious) - FY 2025-26 - for the tester only, not for upload"], ak, ["Amount (INR)"]),
    ("Expected false positives", ["Items some tests may flag that are NOT planted anomalies"], fp, []),
    ("Control totals", ["Control totals for validating the app's extraction"], ctl, ["Value"])])
print("written", len(ak), "anomalies")
