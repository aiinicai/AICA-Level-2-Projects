"""Master Excel import template: one workbook for everything a user inputs.
Export: blank (structure only), full (pre-filled) or selected sections. Import: parse any subset, validate row by row,
compare with what is in the app, and let the user accept sheet by sheet."""
import io
import json
from datetime import datetime

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .flows import flows
from .forms import SCHEDULES, active_forms, answers
from .tb_layout import all_tags, build_tb, detect, normalise_code
from .utils import clean_str, num

SECTIONS = {"company": "Company & people", "tb": "Trial balance & mapping", "jes": "Adjustments (AJE / RJE / MJE / PY)", "notes": "Checklist & note forms",
            "schedules": "Schedules (cash flow, equity, PPE, ageing, shareholding)",
            "texts": "Texts (policies, Board's Report, MRS / DRS, ratio reasons)",
            "pyrep": "Last year's reported figures (if prepared outside the app)"}
TEXT_SHEETS = ["Narratives", "Board_Report", "Ratio_Explanations", "Variance_Comments"]
NAVY, TEAL = "0B1F3A", "0F766E"
F_HEAD = PatternFill("solid", fgColor="E6F4F1")
F_INPUT = PatternFill("solid", fgColor="FFF9DB")
F_CALC = PatternFill("solid", fgColor="F1F5F9")
B_HEAD = Font(bold=True, color=NAVY)
THIN = Border(bottom=Side(style="thin", color="94A3B8"))
MAX_ROWS = 1500


def _head(ws, row, labels, widths=None):
    for j, h in enumerate(labels, 1):
        c = ws.cell(row, j, h)
        c.font, c.fill, c.border = B_HEAD, F_HEAD, THIN
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for j, w in enumerate(widths or [], 1):
        ws.column_dimensions[ws.cell(1, j).column_letter].width = w
    ws.freeze_panes = ws.cell(row + 1, 1)


def _title(ws, text, sub=None):
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=13, color=TEAL)
    if sub:
        ws["A2"] = sub
        ws["A2"].font = Font(italic=True, size=9, color="475569")


def _help():
    from pathlib import Path
    return json.loads((Path(__file__).resolve().parent.parent / "config" / "template_help.json").read_text(encoding="utf-8"))


def _help_box(ws, spec):
    """'How to update this sheet' box to the right of the data (never moves the data the app reads)."""
    col = (ws.max_column or 1) + 2
    letter = ws.cell(1, col).column_letter
    ws.column_dimensions[letter].width = 62
    box = PatternFill("solid", fgColor="FFF7E6")
    c = ws.cell(1, col, f"{HELP_MARK} · {spec['title']}")
    c.font, c.fill = Font(bold=True, color="92400E"), box
    c = ws.cell(2, col, spec.get("what", ""))
    c.font, c.fill, c.alignment = Font(italic=True, size=9, color="475569"), box, Alignment(wrap_text=True, vertical="top")
    for i, t in enumerate(spec.get("update", []), 3):
        c = ws.cell(i, col, "• " + t)
        c.font, c.fill, c.alignment = Font(size=9), box, Alignment(wrap_text=True, vertical="top")


def _fields_sheet(wb, pack, cfg):
    """The {fields} that texts can use, in plain words with today's value (read only - for reference)."""
    from .compute import build
    from .docstyle import doc_ctx
    from .fields import catalogue
    try:
        R = build(pack, cfg)
        cat = catalogue(cfg, doc_ctx(R))
    except Exception:  # noqa: BLE001 - a template must still download when the figures cannot be built yet
        cat = []
    ws = wb.create_sheet("Fields")
    _title(ws, "Fields you can use in texts", "Type the code in curly brackets, e.g. {company_name} - it prints the value. In the app, 'Insert field' does it for you.")
    _head(ws, 4, ["Group", "What it shows", "Code to type", "Value now"], [24, 60, 34, 40])
    for i, f in enumerate(cat, 5):
        for j, v in enumerate((f["group"], f["label"], "{" + f["key"] + "}", f["value"]), 1):
            ws.cell(i, j, v)


def export_template(pack, cfg, mode="full", sections=None):
    """mode: 'blank' (structure only, no input) or 'full' (pre-filled with what is in the app)."""
    sections = sections or set(SECTIONS)
    blank = mode == "blank"
    wb = Workbook()
    start = wb.active
    start.title = "Start here"
    leaves = cfg["master"]["leaves"]
    lists = wb.create_sheet("Lists")
    for i, x in enumerate(leaves, 1):
        lists.cell(i, 1, x["label"])
    for i, v in enumerate(["Yes", "No"], 1):
        lists.cell(i, 2, v)
    lists.sheet_state = "hidden"
    map_dv = f"=Lists!$A$1:$A${len(leaves)}"
    sheets = []

    # ---------------- company & people
    if "company" in sections:
        ws = wb.create_sheet("Company")
        _title(ws, "Company master", "Yellow cells are inputs. Dates as YYYY-MM-DD.")
        _head(ws, 3, ["Section", "Field", "Value"], [20, 40, 60])
        cur = {} if blank else pack["Company"].set_index("Field")["Value"].to_dict()
        r = 4
        for grp, fields in cfg["schema"]["company_groups"].items():
            for f in fields:
                ws.cell(r, 1, grp).font = Font(color="64748B")
                ws.cell(r, 2, f)
                c = ws.cell(r, 3, cur.get(f, ""))
                c.fill = F_INPUT
                if f in cfg["schema"]["company_options"]:
                    dv = DataValidation(type="list", formula1='"' + ",".join(cfg["schema"]["company_options"][f]) + '"', allow_blank=True)
                    ws.add_data_validation(dv)
                    dv.add(c)
                r += 1
        ws2 = wb.create_sheet("People")
        cols = cfg["schema"]["sheets"]["People"]["columns"]
        _title(ws2, "People - directors, KMP and signatories", "Signs FS / Signs Board Report = Yes prints a signature block.")
        _head(ws2, 3, cols, [8, 28, 24, 30, 16, 18, 12, 18])
        rows = [] if blank else pack["People"].values.tolist()
        for i in range(max(len(rows), 10)):
            for j in range(len(cols)):
                c = ws2.cell(4 + i, j + 1, rows[i][j] if i < len(rows) else None)
                c.fill = F_INPUT
        for col, opts in ((3, cfg["schema"]["people_roles"]), (5, ["DIN", "PAN", "Membership No"]), (7, ["Yes", "No"]), (8, ["Yes", "No"])):
            dv = DataValidation(type="list", formula1='"' + ",".join(opts) + '"', allow_blank=True)
            ws2.add_data_validation(dv)
            letter = ws2.cell(1, col).column_letter
            dv.add(f"{letter}4:{letter}60")
        sheets += [("Company", "Company details, reporting basis, share capital, auditor, signing"), ("People", "Directors, CFO, CS and who signs")]

    # ---------------- TB & mapping (column identifiers in row 4, headings row 5, data from row 6)
    if "tb" in sections:
        ws = wb.create_sheet("TB")
        tbc = cfg["tb_columns"]
        _title(ws, "Trial balance and mapping",
               "Row 4 says what each column is (dropdown) - paste any ERP layout and set row 4. One amount column: debit +, credit -. "
               "Dr / Cr columns: positive amounts. Pick 'Map to' from the dropdown (see Mapping Guide).")
        tags = all_tags(tbc)
        tag_ref = {}
        for i, t_ in enumerate(tags, 1):
            lists.cell(i, 3, t_)
            tag_ref[t_] = f"Lists!$C${i}"
        default = ["GL Code", "GL Name", "ERP Group", "Opening Balance", "Period Dr", "Period Cr", "Closing Balance",
                   "PY Opening Balance", "PY Period Dr", "PY Period Cr", "PY Closing Balance", "Map to"]
        heads = ["GL Code", "GL Name", "ERP Group", "Opening balance", "Debit for the period", "Credit for the period", "Closing balance",
                 "PY opening balance", "PY debit for the period", "PY credit for the period", "PY closing balance", "Map to"]
        calc = ["Mapped row (calc)", "Statement", "Face line", "Note", "Note row", "Schedule", "Cash flow", "CY opening", "CY closing", "CY check",
                "PY opening", "PY closing", "PY check", "Balance side"]
        NI = len(default)  # input columns A..L
        col_ = {h: get_column_letter(NI + 1 + i) for i, h in enumerate(calc)}
        last_in = get_column_letter(NI)
        tb = pack["TB"]
        mp = dict(zip(pack["Mapping"]["GL Code"], pack["Mapping"]["Map ID"])) if len(pack["Mapping"]) else {}
        lab = {x["id"]: x["label"] for x in leaves}
        data = [] if blank else tb.to_dict("records")
        n = max(len(data) + 50, 300)
        first, end = 6, 6 + n - 1
        ws["A3"] = "▼ Column identifier (what this column is)"
        ws["A3"].font = Font(bold=True, size=9, color=TEAL)
        F_TAG = PatternFill("solid", fgColor="DBEAFE")
        dvt = DataValidation(type="list", formula1=f"=Lists!$C$1:$C${len(tags)}", allow_blank=True, showErrorMessage=True,
                             error="Choose what this column contains from the list")
        ws.add_data_validation(dvt)
        for j, (t_, h) in enumerate(zip(default, heads), 1):
            c = ws.cell(4, j, t_)
            c.fill, c.font, c.protection = F_TAG, Font(bold=True, size=9, color="1E3A8A"), Protection(locked=False)
            dvt.add(c)
            c = ws.cell(5, j, h)
            c.font, c.fill, c.border, c.protection = B_HEAD, F_HEAD, THIN, Protection(locked=False)
            c.alignment = Alignment(wrap_text=True, vertical="center")
        for j, h in enumerate(calc, NI + 1):
            ws.cell(4, j, "Calculated").font = Font(italic=True, size=8, color="64748B")
            c = ws.cell(5, j, h)
            c.font, c.fill, c.border = B_HEAD, F_CALC, THIN
            c.alignment = Alignment(wrap_text=True, vertical="center")
        for j, w in enumerate([16, 40, 18] + [15] * 8 + [62] + [40, 16, 34, 34, 30, 26, 40, 14, 14, 10, 14, 14, 10, 22], 1):
            ws.column_dimensions[get_column_letter(j)].width = w
        ws.row_dimensions[5].height = 32
        ws.freeze_panes = "C6"
        TAGS = f"$A$4:${last_in}$4"

        def S(t_, r):
            return f"SUMIF({TAGS},{tag_ref[t_]},$A{r}:${last_in}{r})"

        def CNT(*ts):
            return "(" + "+".join(f"COUNTIF({TAGS},{tag_ref[t_]})" for t_ in ts) + ")"
        nf = "#,##0.00;(#,##0.00);-"
        fl = flows(cfg)
        g_end = 3 + len(leaves)
        guide_col = {"Statement": "H", "Face line": "F", "Note": "C", "Note row": "D", "Schedule": "I", "Cash flow": "J", "Normal": "G"}
        for i in range(n):
            r = first + i
            if i < len(data):
                d = data[i]
                vals = [d["GL Code"], d["GL Name"], d.get("ERP Group", ""), d["Opening"], d["Period Dr"] or None, d["Period Cr"] or None, d["CY Closing"],
                        d["PY Opening"], d["PY Period Dr"] or None, d["PY Period Cr"] or None, d["PY Closing"], lab.get(mp.get(d["GL Code"], ""), "")]
                vals = [None if (isinstance(v, float) and abs(v) < 0.005 and k_ in (3, 7)) else v for k_, v in enumerate(vals)]
            else:
                vals = [None] * NI
            for j, v in enumerate(vals, 1):
                c = ws.cell(r, j, v)
                c.fill, c.protection = F_INPUT, Protection(locked=False)
                if 4 <= j <= 11:
                    c.number_format = nf
            m = col_["Mapped row (calc)"]
            f = {m: f'=IF($A{r}="","",IFERROR(INDEX($A{r}:${last_in}{r},MATCH({tag_ref["Map to"]},{TAGS},0))&"",""))'}
            for h, gc in guide_col.items():
                if h in col_:
                    f[col_[h]] = (f'=IF(${m}{r}="","",IFERROR(INDEX(\'Mapping Guide\'!${gc}$4:${gc}${g_end},'
                                  f'MATCH(${m}{r},\'Mapping Guide\'!$A$4:$A${g_end},0)),"? not in the list"))')
            for y, pre in (("CY", ""), ("PY", "PY ")):
                o = f"({S(pre + 'Opening Balance', r)}+{S(pre + 'Opening Dr', r)}-{S(pre + 'Opening Cr', r)})"
                per = f"({S(pre + 'Period Dr', r)}-{S(pre + 'Period Cr', r)}+{S(pre + 'Period Net', r)})"
                cg = f"({S(pre + 'Closing Balance', r)}+{S(pre + 'Closing Dr', r)}-{S(pre + 'Closing Cr', r)})"
                has_c = CNT(pre + "Closing Balance", pre + "Closing Dr", pre + "Closing Cr") + ">0"
                has_o = CNT(pre + "Opening Balance", pre + "Opening Dr", pre + "Opening Cr") + ">0"
                has_p = CNT(pre + "Period Dr", pre + "Period Cr", pre + "Period Net") + ">0"
                oc, cc, kc = col_[f"{y} opening"], col_[f"{y} closing"], col_[f"{y} check"]
                f[oc] = f'=IF($A{r}="","",{o})'
                f[cc] = f'=IF($A{r}="","",IF({has_c},{cg},{oc}{r}+{per}))'
                f[kc] = f'=IF($A{r}="","",IF(AND({has_c},{has_o},{has_p}),IF(ABS({oc}{r}+{per}-{cg})<0.5,"OK",ROUND({oc}{r}+{per}-{cg},2)),"-"))'
            cyc = col_["CY closing"]
            nb = f"INDEX('Mapping Guide'!$G$4:$G${g_end},MATCH(${m}{r},'Mapping Guide'!$A$4:$A${g_end},0))"
            f[col_["Balance side"]] = (f'=IF(OR(${m}{r}="",N({cyc}{r})=0),"",IFERROR(IF({nb}="Dr",IF({cyc}{r}<0,"Credit balance - check",""),'
                                       f'IF({nb}="Cr",IF({cyc}{r}>0,"Debit balance - check",""),"")),""))')
            for L_, fx in f.items():
                c = ws[f"{L_}{r}"]
                c.value, c.fill = fx, F_CALC
                if L_ in (col_["CY opening"], col_["CY closing"], col_["PY opening"], col_["PY closing"]):
                    c.number_format = nf
        dv = DataValidation(type="list", formula1=map_dv, allow_blank=True, showErrorMessage=True, errorTitle="Choose from the list",
                            error="Pick a row from the dropdown. Search the Mapping Guide sheet to find the right one.")
        ws.add_data_validation(dv)
        dv.add(f"L{first}:L{end}")
        dvn = DataValidation(type="decimal", operator="between", formula1="-1000000000000000", formula2="1000000000000000", allow_blank=True,
                             showErrorMessage=True, errorTitle="Numbers only", error="Enter an amount (use - for credit in a single amount column)")
        ws.add_data_validation(dvn)
        dvn.add(f"D{first}:K{end}")
        red, amber = PatternFill("solid", fgColor="FEE2E2"), PatternFill("solid", fgColor="FEF3C7")
        ws.conditional_formatting.add(f"A{first}:A{end}", FormulaRule(formula=[f'AND($A{first}<>"",COUNTIF($A${first}:$A${end},$A{first})>1)'], fill=red))
        ws.conditional_formatting.add(f"L{first}:L{end}", FormulaRule(formula=[f'AND($A{first}<>"",${col_["Mapped row (calc)"]}{first}="")'], fill=amber))
        ws.conditional_formatting.add(f"D{first}:K{end}", FormulaRule(formula=[f"ISTEXT(D{first})"], fill=red))
        for k_ in ("CY check", "PY check"):
            L_ = col_[k_]
            ws.conditional_formatting.add(f"{L_}{first}:{L_}{end}", FormulaRule(formula=[f"ISNUMBER({L_}{first})"], fill=red))
        L_ = col_["Balance side"]
        ws.conditional_formatting.add(f"{L_}{first}:{L_}{end}", FormulaRule(formula=[f'{L_}{first}<>""'], fill=amber))
        ws.auto_filter.ref = f"A5:{col_['Balance side']}{end}"
        ws.protection.sheet = True
        for k_ in ("insertRows", "deleteRows", "insertColumns", "deleteColumns", "formatColumns", "formatRows", "formatCells", "sort", "autoFilter"):
            setattr(ws.protection, k_, False)
        tb_ref = {"first": first, "end": end, "col": col_}
        g = wb.create_sheet("Mapping Guide")
        _title(g, "Universal FS Master - where each GL goes", "Search with Ctrl+F or the filters. The TB 'Map to' dropdown uses column A.")
        cols = ["Map to (select)", "Section", "Note", "Row", "Detail", "Face line (Schedule III)", "Normal", "Statement", "Linked schedule",
                "Cash flow", "What goes here", "Typical GL names"]
        _head(g, 3, cols, [62, 22, 34, 40, 16, 40, 8, 22, 30, 40, 55, 34])
        for i, x in enumerate(leaves, 4):
            f_ = fl[x["id"]]
            for j, v in enumerate([x["label"], x["section"], x["note"], x["row"], x["detail"], x["face_line"], x["normal"], f_["Statement"],
                                   f_["Schedule"], f_["Cash flow"], x["description"], x["examples"]], 1):
                g.cell(i, j, v)
        g.auto_filter.ref = f"A3:L{3 + len(leaves)}"
        sheets += [("TB", "Trial balance (opening, debits, credits, closing, previous year) with a mapping dropdown per GL"),
                   ("Mapping Guide", "Every mappable row with guidance (reference)")]

    # ---------------- JEs
    if "jes" in sections:
        ws = wb.create_sheet("JEs")
        cols = cfg["schema"]["sheets"]["Adjustments"]["columns"]
        types = cfg["schema"]["adjustment_types"]
        _title(ws, "Adjustments", " · ".join(f"{k} = {v['label']}" for k, v in types.items()) + ". Each Adj No must balance. Amounts in rupees.")
        _head(ws, 3, cols, [10, 8, 12, 16, 46, 16, 16, 40])
        rows = [] if blank else pack["Adjustments"].values.tolist()
        for i in range(max(len(rows) + 20, 40)):
            for j in range(len(cols)):
                c = ws.cell(4 + i, j + 1, rows[i][j] if i < len(rows) else None)
                c.fill = F_INPUT
        dv = DataValidation(type="list", formula1='"' + ",".join(types) + '"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add("B4:B500")
        if "tb" in sections:
            dv2 = DataValidation(type="list", formula1=f"=TB!$A${tb_ref['first']}:$A${tb_ref['end']}", allow_blank=True)
            ws.add_data_validation(dv2)
            dv2.add("D4:D500")
        sheets.append(("JEs", "Adjustments: " + ", ".join(types)))

    # ---------------- checklist & note forms
    if "notes" in sections:
        ws = wb.create_sheet("Checklist")
        _title(ws, "Disclosure checklist", "Answer Yes / No. Each Yes switches on the related note forms (sheets starting with F_ or LC_).")
        _head(ws, 3, ["ID", "Section", "Question", "Answer", "Reason (if No)"], [8, 18, 90, 12, 60])
        ans = answers(pack, cfg)
        qn = pack.get("Questionnaire")
        why = dict(zip(qn["ID"].astype(str), qn["Comment"].astype(str))) if qn is not None and "Comment" in qn.columns else {}
        dv = DataValidation(type="list", formula1='"Yes,No"', allow_blank=True)
        ws.add_data_validation(dv)
        for i, q in enumerate(cfg["forms"]["questions"], 4):
            ws.cell(i, 1, q["id"])
            ws.cell(i, 2, q["section"])
            ws.cell(i, 3, q["question"])
            c = ws.cell(i, 4, "" if blank else ans[q["id"]])
            c.fill = F_INPUT
            dv.add(c)
            w_ = clean_str(why.get(q["id"], ""))
            r_ = ws.cell(i, 5, "" if blank or w_ in ("nan", "None") else w_)
            r_.fill = F_INPUT
        sheets.append(("Checklist", "Disclosure checklist (Yes / No)"))
        act = active_forms(pack, cfg)
        disc = {r["Form ID"]: r for _, r in pack["Disclosures"].iterrows() if r["Form ID"]}
        for f in cfg["forms"]["forms"]:
            if not blank and f["id"] not in act:
                continue
            s = wb.create_sheet(f["id"][:31])
            r = disc.get(f["id"])
            text = f["text"] if (blank or r is None) else r["Text"]
            try:
                tbl = json.loads(r["Table"]) if (not blank and r is not None and str(r["Table"]).strip()) else None
            except ValueError:
                tbl = None
            if tbl is None and f["columns"]:
                tbl = {"columns": f["columns"], "rows": [[x[0]] + [""] * (len(f["columns"]) - 1) for x in f["rows"]]}
            s["A1"] = f["title"]
            s["A1"].font = Font(bold=True, size=12, color=TEAL)
            s["A2"] = "Text"
            s["A2"].font = B_HEAD
            s["A3"] = text
            s["A3"].alignment = Alignment(wrap_text=True, vertical="top")
            s["A3"].fill = F_INPUT
            s.merge_cells("A3:F3")
            s.row_dimensions[3].height = max(32, 15 * (1 + len(text) // 100))
            q = next((x for x in cfg["forms"]["questions"] if x["id"] == f.get("question")), None)
            s["A4"] = f"Switched on by: {q['question']}" if q else "Always included"
            s["A4"].font = Font(italic=True, size=9, color="64748B")
            if tbl:
                s["A5"] = "Table - fill the yellow cells; add rows below if needed"
                s["A5"].font = B_HEAD
                for j, h in enumerate(tbl["columns"], 1):
                    c = s.cell(6, j, h)
                    c.font, c.fill, c.border = B_HEAD, F_HEAD, THIN
                for i, row in enumerate(tbl["rows"], 7):
                    for j, v in enumerate(row, 1):
                        c = s.cell(i, j, v if v != "" else None)
                        if j > 1:
                            c.fill = F_INPUT
                for t in f.get("ties", []):
                    s.cell(5, len(tbl["columns"]) + 2, f"Ties to books: {t['row']} / {t['col']} = {t['label'].split('=')[-1].strip()}").font = Font(
                        italic=True, size=9, color="0F766E")
            s.column_dimensions["A"].width = 52
            for col in "BCDEFGH":
                s.column_dimensions[col].width = 18
        sheets.append(("F_* / LC_* sheets", "One sheet per note / disclosure form (LC_ = your own formats)"))

    # ---------------- schedules
    if "schedules" in sections:
        for sh in SCHEDULES:
            ws = wb.create_sheet(sh)
            df = pack[sh]
            cols = list(df.columns)
            _title(ws, sh.replace("_", " "), cfg["schema"]["sheets"][sh]["help"])
            _head(ws, 3, cols, [26] + [20] * (len(cols) - 1))
            if blank:
                if sh == "CF_Inputs":
                    df = df[~df["Code"].str.contains(":") & ~df["Particulars"].str.contains("previous year", case=False)].assign(CY=None, PY=None)
                elif sh in ("Ageing_Receivables", "Ageing_Payables"):
                    df = df.drop_duplicates("Category").assign(**{c: None for c in cols[2:]})
                    df = pd.concat([df.assign(Year="CY"), df.assign(Year="PY")])
                else:
                    df = df.iloc[0:0]
            for i, row in enumerate(df.itertuples(index=False), 4):
                for j, v in enumerate(row, 1):
                    c = ws.cell(i, j, None if (isinstance(v, float) and v == 0 and blank) else v)
                    if cols[j - 1] in cfg["schema"]["sheets"][sh].get("numeric", []) or cols[j - 1] in ("CY", "PY"):
                        c.fill, c.number_format = F_INPUT, "#,##0.00;(#,##0.00);-"
            for i in range(4 + len(df), 4 + len(df) + 15):
                for j in range(1, len(cols) + 1):
                    ws.cell(i, j).fill = F_INPUT
        sheets.append(("Schedules", "CF_Inputs, Equity_Movements, PPE_Movement, Ageing, Shareholding"))

    # ---------------- texts
    if "texts" in sections:
        for sh in TEXT_SHEETS:
            ws = wb.create_sheet(sh)
            df = pack[sh].iloc[0:0] if blank else pack[sh]
            cols = list(df.columns)
            _title(ws, sh.replace("_", " "), cfg["schema"]["sheets"][sh]["help"] + ". Hidden = Yes keeps a row without printing it.")
            _head(ws, 3, cols, [16 if c_ not in ("Text", "Content", "Explanation", "Comment") else 100 for c_ in cols])
            for i, row in enumerate(df.itertuples(index=False), 4):
                for j, v in enumerate(row, 1):
                    c_ = ws.cell(i, j, v)
                    c_.fill = F_INPUT
                    c_.alignment = Alignment(wrap_text=True, vertical="top")
            for i in range(4 + len(df), 4 + len(df) + 10):
                for j in range(1, len(cols) + 1):
                    ws.cell(i, j).fill = F_INPUT
        sheets.append(("Texts", "Policies & corporate info, Board's Report, MRS / DRS, ratio explanations"))

    # ---------------- last year's reported figures (when last year was prepared outside the app)
    if "pyrep" in sections:
        ws = wb.create_sheet("PY Reported")
        _title(ws, "Last year's reported figures (note rows, as printed)", "Only needed when last year's statements were NOT prepared in this app. "
               "Amounts in the reporting unit, as printed (positive for the row's normal balance). Used to cross-check the comparatives.")
        _head(ws, 3, ["Map to (select)", "Amount as printed"], [70, 20])
        cur = {} if blank else dict(zip(pack["PY_Reported"]["Map ID"], pack["PY_Reported"]["Amount"]))
        lab = {x["id"]: x["label"] for x in leaves}
        used = [] if blank else [m for m in dict.fromkeys(pack["Mapping"]["Map ID"]) if m]
        rows = [(lab[m], cur.get(m)) for m in used if m in lab]
        for i in range(max(len(rows) + 30, 80)):
            a_ = ws.cell(4 + i, 1, rows[i][0] if i < len(rows) else None)
            b_ = ws.cell(4 + i, 2, rows[i][1] if i < len(rows) else None)
            a_.fill = b_.fill = F_INPUT
            b_.number_format = "#,##0.00;(#,##0.00);-"
        dv = DataValidation(type="list", formula1=map_dv, allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"A4:A{4 + max(len(rows) + 30, 80)}")
        sheets.append(("PY Reported", "Last year's printed figures by note row (only if last year was prepared outside the app)"))

    # ---------------- validation (live formulas)
    v = wb.create_sheet("Validation", 1)
    _title(v, "Validation - fix every ✖ before importing", "These checks update as you type. ⚠ = review, does not block the import.")
    _head(v, 3, ["Check", "Value", "Status", "Go to"], [64, 18, 12, 16])
    checks = []
    if "tb" in sections:
        a, e, col_ = tb_ref["first"], tb_ref["end"], tb_ref["col"]

        def rng(k):
            return f"TB!${col_[k]}${a}:${col_[k]}${e}"
        A_ = f"TB!$A${a}:$A${e}"
        mrow = rng("Mapped row (calc)")
        checks += [("CY closing balances net to zero", f"=ROUND(SUM({rng('CY closing')}),2)", None, False),
                   ("CY opening balances net to zero", f"=ROUND(SUM({rng('CY opening')}),2)", None, False),
                   ("PY closing balances net to zero", f"=ROUND(SUM({rng('PY closing')}),2)", None, False),
                   ("PY opening balances net to zero", f"=ROUND(SUM({rng('PY opening')}),2)", None, False),
                   ("CY rows where opening + Dr - Cr <> closing", f"=COUNT({rng('CY check')})", f"ISNUMBER({rng('CY check')})", False),
                   ("PY rows where opening + Dr - Cr <> closing", f"=COUNT({rng('PY check')})", f"ISNUMBER({rng('PY check')})", False),
                   ("Duplicate GL codes", f'=SUMPRODUCT(({A_}<>"")*(COUNTIF({A_},{A_})>1))', f'({A_}<>"")*(COUNTIF({A_},{A_})>1)', False),
                   ("Text instead of numbers in amount columns", f"=SUMPRODUCT(--ISTEXT(TB!$D${a}:$K${e}))", None, False),
                   ("GLs without 'Map to'", f'=SUMPRODUCT(({A_}<>"")*({mrow}=""))', f'({A_}<>"")*({mrow}="")', False),
                   ("'Map to' not in the list", f'=COUNTIF({rng("Statement")},"? not in the list")', f'{rng("Statement")}="? not in the list"', False),
                   ("Balances on the unusual side (debtor in credit, bank overdraft...)", f'=COUNTIF({rng("Balance side")},"*check")',
                    f'{rng("Balance side")}<>""', True)]
    if "jes" in sections:
        checks.append(("Adjustments: total debit - total credit", "=ROUND(SUM(JEs!F4:F500)-SUM(JEs!G4:G500),2)", None, False))
    if "notes" in sections:
        checks.append(("Checklist questions not answered", f'=COUNTBLANK(Checklist!D4:D{3 + len(cfg["forms"]["questions"])})', None, False))
    for i, (lab_, f, cond, warn) in enumerate(checks, 4):
        v.cell(i, 1, lab_)
        v.cell(i, 2, f).number_format = "#,##0.00;(#,##0.00);-"
        v.cell(i, 3, f'=IF(ABS(B{i})<0.005,"✔ OK","{"⚠ Review" if warn else "✖ Fix"}")')
        if cond:
            v.cell(i, 4, f'=IF(ABS(B{i})<0.005,"",IFERROR(HYPERLINK("#TB!A"&(MATCH(TRUE,INDEX((--({cond}))>0,0),0)+{tb_ref["first"] - 1}),"→ first row"),""))')
    if checks:
        rg = f"C4:C{3 + len(checks)}"
        v.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"✔ OK"'], fill=PatternFill("solid", fgColor="DCFCE7")))
        v.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"✖ Fix"'], fill=PatternFill("solid", fgColor="FEE2E2")))
        v.conditional_formatting.add(rg, CellIsRule(operator="equal", formula=['"⚠ Review"'], fill=PatternFill("solid", fgColor="FEF3C7")))

    # ---------------- how to update: a box on every sheet, the steps on Start here, the Fields sheet
    th = _help()
    for ws_ in wb.worksheets:
        if ws_.title in ("Start here", "Lists", "Validation", "Mapping Guide"):
            continue
        spec = th["sheets"].get(ws_.title) or next((v for k, v in th["sheets"].items() if k.endswith("_") and ws_.title.startswith(k)), None)
        if spec:
            _help_box(ws_, spec)
    _fields_sheet(wb, pack, cfg)

    # ---------------- start here
    co = pack["Company"].set_index("Field")["Value"].to_dict()
    _title(start, f"IndAS FS Studio - import template ({'blank' if blank else 'pre-filled'})",
           f"{co.get('Company Name') or 'New company'} · generated {datetime.now():%d %b %Y %H:%M}")
    steps = ["1. Fill the yellow cells. Grey cells are formulas (locked). TB: row 4 says what each column is - paste any ERP layout and set row 4.",
             "2. Use the dropdowns (column identifier, Map to, Yes/No, adjustment type, roles).",
             "3. Check the Validation sheet - every line must show ✔ OK.", "4. In the app: Import data → Upload this workbook → review → accept sheets.",
             "You can upload only some sheets (e.g. just TB). Empty sheets are ignored, never wiped."]
    for i, s_ in enumerate(steps, 4):
        start.cell(i, 1, s_)
    start.cell(10, 1, "Sheets in this workbook").font = B_HEAD
    for i, (n_, d_) in enumerate(sheets + [("Validation", "Live checks")], 11):
        start.cell(i, 1, n_).font = Font(bold=True, color=TEAL)
        start.cell(i, 2, d_)
    start.cell(12 + len(sheets) + 1, 1, "Legend").font = B_HEAD
    start.cell(13 + len(sheets) + 1, 1, "Input cell").fill = F_INPUT
    start.cell(14 + len(sheets) + 1, 1, "Formula / check").fill = F_CALC
    r0 = 17 + len(sheets) + 1
    start.cell(r0, 1, "How to update your figures").font = Font(bold=True, size=12, color=TEAL)
    for i, s_ in enumerate(th["update_steps"], r0 + 1):
        start.cell(i, 1, s_).alignment = Alignment(wrap_text=True)
    for i, (n_, d_) in enumerate(sheets + [("Validation", "Live checks")], 11):
        if n_ in wb.sheetnames:
            start.cell(i, 1).hyperlink = f"#'{n_}'!A1"
    start.column_dimensions["A"].width = 95
    start.column_dimensions["B"].width = 80
    wb.move_sheet("Lists", offset=len(wb.sheetnames))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ======================================================================= import
HELP_MARK = "How to update this sheet"


def _data_cols(ws):
    """Last column of input data: the 'How to update' box (and anything right of it) is never read as data."""
    for c in ws[1]:
        if str(c.value or "").startswith(HELP_MARK):
            return max(c.column - 2, 1)
    return ws.max_column


def _rows(ws, header_row):
    vals = list(ws.iter_rows(min_row=header_row, max_col=_data_cols(ws), values_only=True))
    if not vals:
        return [], []
    head = [clean_str(h) for h in vals[0]]
    return head, [r for r in vals[1:] if any(x not in (None, "") for x in r)]


def read_template(data, pack, cfg):
    """Returns {section: {"data": ..., "errors": [...], "warnings": [...], "info": [...], "diff": str}} for sections present with input."""
    wb = load_workbook(io.BytesIO(data), data_only=True)
    out = {}
    names = wb.sheetnames
    leaves = {x["label"]: x["id"] for x in cfg["master"]["leaves"]}
    ids = {x["id"] for x in cfg["master"]["leaves"]}

    # company & people
    if "Company" in names:
        _, rows = _rows(wb["Company"], 3)
        fields = {clean_str(r[1]): r[2] for r in rows if len(r) > 2 and clean_str(r[1])}
        vals = {k: (v.date().isoformat() if isinstance(v, datetime) else clean_str(v)) for k, v in fields.items()}
        filled = {k: v for k, v in vals.items() if v}
        res = {"errors": [], "warnings": [], "info": []}
        if filled:
            for req in ("Company Name", "Financial Year End"):
                if not filled.get(req):
                    res["errors"].append(f"Company: '{req}' is empty")
            for k, opts in cfg["schema"]["company_options"].items():
                if filled.get(k) and filled[k] not in opts:
                    res["errors"].append(f"Company: '{k}' must be one of {', '.join(opts)}")
            cur = pack["Company"].set_index("Field")["Value"].to_dict()
            ch = sum(1 for k, v in filled.items() if clean_str(cur.get(k)) != v)
            people = None
            if "People" in names:
                head, prow = _rows(wb["People"], 3)
                if prow:
                    people = pd.DataFrame([list(r)[:len(head)] for r in prow], columns=head)
                    for i, r in people.iterrows():
                        if not clean_str(r.get("Name")):
                            res["errors"].append(f"People row {i + 4}: Name is empty")
            res.update(data=(filled, people), diff=f"{ch} field(s) change" + (f", {len(people)} people" if people is not None else ""))
            out["company"] = res

    # TB & mapping
    if "TB" in names:
        ws = wb["TB"]
        tbc = cfg["tb_columns"]
        known = set(all_tags(tbc))
        row4 = [clean_str(c.value) for c in ws[4]][:_data_cols(ws)]
        if sum(t in known for t in row4) >= 2:  # tagged layout: row 4 identifiers, row 5 headings, data from row 6
            hdr_row, ncol = 5, max(i for i, t in enumerate(row4, 1) if t in known)
            tags_by_pos = {i: row4[i - 1] for i in range(1, ncol + 1) if row4[i - 1] in known}
        else:  # older or plain layout: headings in row 3, identifiers detected
            hdr_row, ncol, tags_by_pos = 3, _data_cols(ws), None
        vals = list(ws.iter_rows(min_row=hdr_row, max_col=ncol, values_only=True))
        heads = [clean_str(h) or f"Column {i}" for i, h in enumerate(vals[0], 1)] if vals else []
        heads = [h if heads.index(h) == i else f"{h} ({i + 1})" for i, h in enumerate(heads)]
        body = [list(r) for r in vals[1:] if any(x not in (None, "") for x in r)]
        if body:
            res = {"errors": [], "warnings": [], "info": []}
            raw = pd.DataFrame([["" if x is None else x for x in r] for r in body], columns=heads)
            tags = {heads[i - 1]: t for i, t in tags_by_pos.items()} if tags_by_pos else detect(heads, tbc, raw)
            map_col = next((h for h, t in tags.items() if t == "Map to"), None)
            try:
                tb, info = build_tb(raw.astype(object).map(lambda x: x if isinstance(x, (int, float)) else clean_str(x)), tags, tbc)
            except ValueError as e:
                res["errors"].append(str(e))
                out["tb"] = dict(res, data=None, diff="cannot read")
                tb = None
            if tb is not None:
                res["errors"] += [m for lvl, m in info["issues"] if lvl == "Error"][:40]
                res["info"] += info["messages"]
                maps = []
                code_col = next((h for h, t in tags.items() if t == "GL Code"), None) or next((h for h, t in tags.items() if t == "GL Name"), None)
                if map_col and code_col:
                    codes = raw[code_col].map(normalise_code)
                    for i, m in enumerate(raw[map_col]):
                        m, code = clean_str(m), codes.iloc[i]
                        if not m or not code:
                            continue
                        mid = leaves.get(m) or (m.split(" · ")[0] if m.split(" · ")[0] in ids else "")
                        if mid:
                            maps.append({"GL Code": code, "Map ID": mid})
                        else:
                            res["warnings"].append(f"Row {i + hdr_row + 1} ({code}): 'Map to' not found in the master - left unmapped")
                dups = raw[[h for h, t in tags.items() if t == "GL Code"][0]].astype(str).str.strip() if "GL Code" in tags.values() else None
                if dups is not None and dups[dups != ""].duplicated().any():
                    res["warnings"].append(f"Duplicate GL codes were added together: {', '.join(dups[dups.duplicated()].unique()[:10])}")
                unm = len(tb) - len({m['GL Code'] for m in maps})
                if unm:
                    res["warnings"].append(f"{unm} GL(s) have no 'Map to' - map them in the app (auto-mapping will suggest)")
                sup = info["supplied"]
                res["info"].append("Supplied: " + "; ".join(f"{y} " + ", ".join(k for k, v_ in sup[y].items() if v_) for y in sup if any(sup[y].values())))
                cur = pack["TB"]
                new = set(tb["GL Code"]) - set(cur["GL Code"])
                gone = set(cur[cur.get("GL Type", pd.Series("ERP", index=cur.index)) != "Presentation"]["GL Code"]) - set(tb["GL Code"])
                both = tb.merge(cur[["GL Code", "CY Closing", "PY Closing"]], on="GL Code", suffixes=("", "_old"))
                ch = int(((both["CY Closing"] - both["CY Closing_old"]).abs().gt(0.5) | (both["PY Closing"] - both["PY Closing_old"]).abs().gt(0.5)).sum())
                res.update(data=(tb, pd.DataFrame(maps, columns=["GL Code", "Map ID"]).drop_duplicates("GL Code")),
                           diff=f"{len(tb)} GLs: {len(new)} new, {ch} changed, {len(gone)} not in file (will be removed); {len(maps)} mapped")
                out["tb"] = res

    # last year's reported figures
    if "PY Reported" in names:
        _, rows = _rows(wb["PY Reported"], 3)
        rep = []
        for r in rows:
            m = clean_str(r[0])
            mid = leaves.get(m) or (m.split(" · ")[0] if m.split(" · ")[0] in ids else "")
            if mid and len(r) > 1 and r[1] not in (None, ""):
                rep.append({"Map ID": mid, "Row": m, "Amount": num(r[1])})
        if rep:
            out["pyrep"] = {"errors": [], "warnings": [], "info": [], "data": pd.DataFrame(rep), "diff": f"{len(rep)} rows of last year's printed figures"}

    # JEs
    if "JEs" in names:
        head, rows = _rows(wb["JEs"], 3)
        rows = [r for r in rows if clean_str(r[0])]
        if rows:
            res = {"errors": [], "warnings": [], "info": []}
            df = pd.DataFrame([list(r)[:len(head)] for r in rows], columns=head)
            df["Debit"], df["Credit"] = df["Debit"].map(num), df["Credit"].map(num)
            for no, g in df.groupby("Adj No"):
                d = round(g["Debit"].sum() - g["Credit"].sum(), 2)
                if abs(d) > 0.005:
                    res["errors"].append(f"JE {no} does not balance (Dr - Cr = {d:,.2f})")
            res.update(data=df, diff=f"{df['Adj No'].nunique()} entries, {len(df)} lines (replaces current {pack['Adjustments']['Adj No'].nunique()} entries)")
            out["jes"] = res

    # checklist & forms
    q = None
    if "Checklist" in names:
        _, rows = _rows(wb["Checklist"], 3)
        ans = [(clean_str(r[0]), clean_str(r[3]), clean_str(r[4]) if len(r) > 4 else "") for r in rows
               if clean_str(r[0]) and len(r) > 3 and clean_str(r[3])]
        if ans:
            q = pd.DataFrame([{"ID": i, "Answer": "Yes" if a.lower().startswith("y") else "No", "Comment": w} for i, a, w in ans])
    forms = {f["id"][:31]: f for f in cfg["forms"]["forms"]}
    fdata = {}
    for name in names:
        if name not in forms:
            continue
        s = wb[name]
        text = clean_str(s["A3"].value)
        vals = list(s.iter_rows(min_row=6, max_col=_data_cols(s), values_only=True))
        tbl = None
        if vals and any(vals[0]):
            cols = [clean_str(c) for c in vals[0] if clean_str(c)]
            body = []
            for r in vals[1:]:
                cells = ["" if v is None else (f"{v:,.2f}" if isinstance(v, float) else clean_str(v)) for v in list(r)[:len(cols)]]
                if any(cells):
                    body.append(cells + [""] * (len(cols) - len(cells)))
            tbl = {"columns": cols, "rows": body}
        has_input = bool(tbl and any(any(c for c in r[1:]) for r in tbl["rows"])) or (text and text != forms[name]["text"])
        if has_input:
            fdata[forms[name]["id"]] = (text, tbl)
    if q is not None or fdata:
        out["notes"] = {"errors": [], "warnings": [], "info": [], "data": (q, fdata),
                        "diff": f"{len(q) if q is not None else 0} checklist answers, {len(fdata)} note forms with input"}

    # schedules
    sched = {}
    for sh in SCHEDULES:
        if sh in names:
            head, rows = _rows(wb[sh], 3)
            body = [list(r)[:len(head)] for r in rows]
            df = pd.DataFrame(body, columns=head) if body else None
            if df is not None:
                numeric = [c for c in cfg["schema"]["sheets"][sh].get("numeric", [])]
                if numeric and df[numeric].map(num).abs().sum().sum() > 0:
                    sched[sh] = df
                elif not numeric and len(df):
                    sched[sh] = df
    texts = {}
    for sh in TEXT_SHEETS:
        if sh in names:
            head, rows = _rows(wb[sh], 3)
            body = [list(r)[:len(head)] for r in rows]
            if body:
                texts[sh] = pd.DataFrame(body, columns=head)
    if texts:
        out["texts"] = {"errors": [], "warnings": [], "info": [], "data": texts,
                        "diff": ", ".join(f"{k}: {len(v)} rows (replaces current {len(pack[k])})" for k, v in texts.items())}
    if sched:
        out["schedules"] = {"errors": [], "warnings": [], "info": [], "data": sched, "diff": ", ".join(f"{k}: {len(v)} rows" for k, v in sched.items())}
    return out


def apply_section(pack, sec, data, cfg, mapper, caption_overrides=None):
    """Returns {sheet: new dataframe} for one accepted section of an uploaded template."""
    from .forms import form_row, sync_disclosures
    out = {}
    if sec == "company":
        filled, people = data
        cur = pack["Company"].set_index("Field")["Value"].to_dict()
        cur.update(filled)
        out["Company"] = pd.DataFrame({"Field": list(cur), "Value": list(cur.values())})
        if people is not None:
            out["People"] = people
    elif sec == "tb":
        tb, maps = data
        cur = pack["TB"]
        pres = cur[cur["GL Type"] == "Presentation"] if "GL Type" in cur.columns else cur.iloc[0:0]
        out["TB"] = pd.concat([tb, pres[~pres["GL Code"].isin(tb["GL Code"])]], ignore_index=True)  # presentation GLs live in the app
        tb = out["TB"]
        keep = pack["Mapping"][~pack["Mapping"]["GL Code"].isin(maps["GL Code"])][["GL Code", "Map ID"]]
        mp = mapper.to_mapping(pd.concat([keep, maps], ignore_index=True), caption_overrides or {})
        out["Mapping"] = mp[mp["GL Code"].isin(tb["GL Code"])].reset_index(drop=True)
    elif sec == "jes":
        out["Adjustments"] = data
    elif sec == "notes":
        q, fdata = data
        p2 = dict(pack)
        if q is not None:
            qn = pack["Questionnaire"]
            cur = dict(zip(qn["ID"], qn["Answer"]))
            why = dict(zip(qn["ID"], qn["Comment"])) if "Comment" in qn.columns else {}
            cur.update(dict(zip(q["ID"], q["Answer"])))
            if "Comment" in q.columns:  # a reason typed in the template replaces the one in the app; a blank keeps it
                why.update({i: w for i, w in zip(q["ID"], q["Comment"]) if clean_str(w)})
            out["Questionnaire"] = p2["Questionnaire"] = pd.DataFrame({"ID": list(cur), "Answer": list(cur.values()),
                                                                        "Comment": [why.get(i, "") for i in cur]})
        disc, _ = sync_disclosures(pack["Disclosures"], p2, cfg)
        disc = disc.copy()
        forms = {f["id"]: f for f in cfg["forms"]["forms"]}
        for fid, (text, tbl) in fdata.items():
            if not (disc["Form ID"] == fid).any():
                disc = pd.concat([disc, pd.DataFrame([form_row(forms[fid], (disc["Order"].max() if len(disc) else 0) + 1)])], ignore_index=True)
            m = disc["Form ID"] == fid
            disc.loc[m, "Text"] = text or forms[fid]["text"]
            if tbl:
                disc.loc[m, "Table"] = json.dumps(tbl)
        out["Disclosures"] = disc
    elif sec in ("schedules", "texts"):
        out.update(data)
    elif sec == "pyrep":
        out["PY_Reported"] = data
    return out
