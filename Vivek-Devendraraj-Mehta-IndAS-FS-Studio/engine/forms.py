"""Questionnaire, disclosure note forms, tie-outs and Excel import/export utilities (mapping workbook, notes workbook,
company master, audit JEs). Everything is driven by config/fs_master.json and config/note_forms.json."""
import io
import json
import re

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .utils import clean_str, num

HEAD = PatternFill("solid", fgColor="E6F4F1")
BOLD = Font(bold=True, color="0B1F3A")


# ---------------------------------------------------------------- questionnaire & forms
def default_answers(cfg):
    return pd.DataFrame([{"ID": q["id"], "Answer": q["default"]} for q in cfg["forms"]["questions"]])


def answers(pack, cfg):
    a = {q["id"]: q["default"] for q in cfg["forms"]["questions"]}
    q = pack.get("Questionnaire")
    if q is not None:
        for _, r in q.iterrows():
            if str(r["ID"]).strip() and str(r["Answer"]).strip() not in ("", "nan"):
                a[str(r["ID"]).strip()] = "Yes" if str(r["Answer"]).strip().lower() in ("yes", "y", "true", "1") else "No"
    return a


def active_forms(pack, cfg):
    a = answers(pack, cfg)
    return {f["id"] for f in cfg["forms"]["forms"] if a.get(f["question"], "Yes") == "Yes"}


def form_row(form, order):
    tbl = {"columns": form["columns"], "rows": form["rows"]} if form["columns"] else None
    return {"Order": order, "Form ID": form["id"], "Note Key": form["attach_to"], "Title": form["title"], "Text": form["text"],
            "Table": json.dumps(tbl) if tbl else ""}


def sync_disclosures(disc, pack, cfg):
    """Adds a blank form for every newly active form; existing data is kept (inactive forms are simply not printed)."""
    act = active_forms(pack, cfg)
    have = set(disc["Form ID"]) if len(disc) else set()
    nxt = (disc["Order"].max() if len(disc) else 0) + 1
    add = []
    for f in cfg["forms"]["forms"]:
        if f["id"] in act and f["id"] not in have:
            add.append(form_row(f, nxt))
            nxt += 1
    return pd.concat([disc, pd.DataFrame(add)], ignore_index=True) if add else disc, len(add)


def parse_num(s):
    t = clean_str(s).replace(",", "").replace("₹", "").strip()
    if t in ("", "-", "--"):
        return 0.0 if t else None
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    try:
        v = float(t.rstrip("%"))
    except ValueError:
        return None
    return -v if neg else v


def table_cell(tbl, row, col):
    cols = tbl.get("columns", [])
    if col not in cols:
        return None
    j = cols.index(col)
    for r in tbl.get("rows", []):
        if r and clean_str(r[0]).lower() == row.lower() and j < len(r):
            return parse_num(r[j])
    return None


# ---------------------------------------------------------------- mapping workbook (Excel with dropdowns)
def master_df(cfg):
    m = pd.DataFrame(cfg["master"]["leaves"])
    return m[["id", "section", "note_id", "note", "row", "detail", "face_line", "line_code", "normal", "description", "examples", "keywords", "label"]]


def guide_bytes(cfg):
    """Mapping guide: every mappable row with description, typical GLs, normal balance."""
    m = master_df(cfg)
    out = m.rename(columns={"id": "Map ID", "section": "Section", "note_id": "Note", "note": "Note title", "row": "Row", "detail": "Detail",
                            "face_line": "Face line (Schedule III)", "normal": "Normal balance", "description": "What goes here",
                            "examples": "Typical GL names", "keywords": "Auto-map keywords"}).drop(columns=["line_code", "label"])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        out.to_excel(xw, sheet_name="Mapping Guide", index=False)
        ws = xw.sheets["Mapping Guide"]
        for i, w in enumerate([12, 22, 8, 34, 40, 18, 40, 10, 55, 34, 40], 1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = w
            ws.cell(1, i).font, ws.cell(1, i).fill = BOLD, HEAD
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
    return buf.getvalue()


def mapping_workbook(tb, mapping, cfg):
    """TB with a 'Map to' dropdown per GL (Excel data validation) + the guide, for offline mapping."""
    m = master_df(cfg)
    wb = Workbook()
    ws = wb.active
    ws.title = "Map TB"
    lab = dict(zip(m["id"], m["label"]))
    cur = dict(zip(mapping["GL Code"], mapping["Map ID"])) if len(mapping) else {}
    hdr = ["GL Code", "GL Name", "CY Closing", "PY Closing", "Map to (select)"]
    for j, h in enumerate(hdr, 1):
        c = ws.cell(1, j, h)
        c.font, c.fill = BOLD, HEAD
    for i, (_, r) in enumerate(tb.iterrows(), 2):
        ws.cell(i, 1, str(r["GL Code"]))
        ws.cell(i, 2, r["GL Name"])
        ws.cell(i, 3, float(r["CY Closing"])).number_format = "#,##0.00;(#,##0.00)"
        ws.cell(i, 4, float(r["PY Closing"])).number_format = "#,##0.00;(#,##0.00)"
        ws.cell(i, 5, lab.get(cur.get(str(r["GL Code"]), ""), ""))
    lst = wb.create_sheet("Lists")
    for i, v in enumerate(m["label"], 1):
        lst.cell(i, 1, v)
    lst.sheet_state = "hidden"
    dv = DataValidation(type="list", formula1=f"=Lists!$A$1:$A${len(m)}", allow_blank=True, showErrorMessage=True,
                        errorTitle="Select from list", error="Choose a mapping from the dropdown (see Mapping Guide sheet).")
    ws.add_data_validation(dv)
    dv.add(f"E2:E{len(tb) + 1}")
    for col, w in zip("ABCDE", (14, 40, 16, 16, 70)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    g = load_workbook(io.BytesIO(guide_bytes(cfg)))["Mapping Guide"]
    gs = wb.create_sheet("Mapping Guide")
    for row in g.iter_rows(values_only=True):
        gs.append(list(row))
    for c in gs[1]:
        c.font, c.fill = BOLD, HEAD
    for col, w in zip("ABCDEFGHIJK", (12, 22, 8, 34, 40, 18, 40, 10, 55, 34, 40)):
        gs.column_dimensions[col].width = w
    gs.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def read_mapping_workbook(data):
    df = pd.read_excel(io.BytesIO(data), sheet_name="Map TB", dtype=str).fillna("")
    col = next(c for c in df.columns if c.lower().startswith("map to"))
    out = pd.DataFrame({"GL Code": df["GL Code"].map(clean_str), "Map ID": df[col].map(lambda s: clean_str(s).split(" · ")[0])})
    return out[out["Map ID"] != ""]


def leaf_fields(cfg, mid):
    lf = next((x for x in cfg["master"]["leaves"] if x["id"] == mid), None)
    return (lf["line_code"], lf["row"], lf["detail"]) if lf else None


# ---------------------------------------------------------------- notes input workbook
SCHEDULES = ["CF_Inputs", "Equity_Movements", "PPE_Movement", "Ageing_Receivables", "Ageing_Payables", "Shareholding"]


def notes_workbook(pack, cfg, include_inactive=False):
    """One workbook: questionnaire + a sheet per active note form + schedule sheets. Fill offline, import back."""
    act = active_forms(pack, cfg)
    a = answers(pack, cfg)
    wb = Workbook()
    ws = wb.active
    ws.title = "Questionnaire"
    for j, h in enumerate(["ID", "Section", "Question", "Answer (Yes/No)"], 1):
        c = ws.cell(1, j, h)
        c.font, c.fill = BOLD, HEAD
    dv = DataValidation(type="list", formula1='"Yes,No"', allow_blank=False)
    ws.add_data_validation(dv)
    for i, q in enumerate(cfg["forms"]["questions"], 2):
        ws.cell(i, 1, q["id"])
        ws.cell(i, 2, q["section"])
        ws.cell(i, 3, q["question"])
        ws.cell(i, 4, a[q["id"]])
        dv.add(f"D{i}")
    for col, w in zip("ABCD", (8, 20, 90, 16)):
        ws.column_dimensions[col].width = w
    disc = pack["Disclosures"]
    by_id = {r["Form ID"]: r for _, r in disc.iterrows() if r["Form ID"]}
    for f in cfg["forms"]["forms"]:
        if f["id"] not in act and not include_inactive:
            continue
        r = by_id.get(f["id"])
        text = r["Text"] if r is not None else f["text"]
        try:
            tbl = json.loads(r["Table"]) if r is not None and str(r["Table"]).strip() else ({"columns": f["columns"], "rows": f["rows"]} if f["columns"] else None)
        except ValueError:
            tbl = None
        s = wb.create_sheet(f["id"][:31])
        s["A1"], s["A2"], s["A3"] = f["title"], "Text", text
        s["A1"].font = Font(bold=True, size=12, color="0F766E")
        s["A2"].font = BOLD
        s["A3"].alignment = Alignment(wrap_text=True, vertical="top")
        s.merge_cells("A3:F3")
        s.row_dimensions[3].height = max(30, 15 * (1 + len(text) // 100))
        s["A5"] = "Table (edit cells; add rows below if needed)"
        s["A5"].font = BOLD
        if tbl:
            for j, h in enumerate(tbl["columns"], 1):
                c = s.cell(6, j, h)
                c.font, c.fill = BOLD, HEAD
            for i, row in enumerate(tbl["rows"], 7):
                for j, v in enumerate(row, 1):
                    s.cell(i, j, v)
        s.column_dimensions["A"].width = 50
        for col in "BCDEF":
            s.column_dimensions[col].width = 18
    for sh in SCHEDULES:
        s = wb.create_sheet(sh)
        df = pack[sh]
        for j, h in enumerate(df.columns, 1):
            c = s.cell(1, j, h)
            c.font, c.fill = BOLD, HEAD
        for i, (_, row) in enumerate(df.iterrows(), 2):
            for j, v in enumerate(row, 1):
                s.cell(i, j, v if not isinstance(v, float) else float(v))
        for j in range(1, len(df.columns) + 1):
            s.column_dimensions[s.cell(1, j).column_letter].width = 22
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def read_notes_workbook(data, pack, cfg):
    """Returns updated (Questionnaire, Disclosures, schedules dict) and a list of messages."""
    wb = load_workbook(io.BytesIO(data), data_only=True)
    msgs = []
    q = pack["Questionnaire"]
    if "Questionnaire" in wb.sheetnames:
        rows = [(clean_str(r[0]), clean_str(r[3])) for r in wb["Questionnaire"].iter_rows(min_row=2, values_only=True) if r and r[0]]
        q = pd.DataFrame([{"ID": i, "Answer": "Yes" if a.lower().startswith("y") else "No"} for i, a in rows])
        msgs.append(f"Questionnaire: {len(q)} answers")
    disc = pack["Disclosures"].copy()
    forms = {f["id"][:31]: f for f in cfg["forms"]["forms"]}
    n = 0
    for name in wb.sheetnames:
        if name not in forms:
            continue
        f, s = forms[name], wb[name]
        text = clean_str(s["A3"].value)
        rows = list(s.iter_rows(min_row=6, values_only=True))
        tbl = None
        if rows and any(rows[0]):
            cols = [clean_str(c) for c in rows[0] if clean_str(c)]
            body = []
            for r in rows[1:]:
                vals = [_cell(v) for v in list(r)[:len(cols)]]
                if any(vals):
                    body.append(vals + [""] * (len(cols) - len(vals)))
            tbl = {"columns": cols, "rows": body}
        row = form_row(f, 0)
        row.update({"Text": text, "Table": json.dumps(tbl) if tbl else ""})
        if (disc["Form ID"] == f["id"]).any():
            i = disc.index[disc["Form ID"] == f["id"]][0]
            disc.loc[i, ["Text", "Table"]] = [row["Text"], row["Table"]]
        else:
            row["Order"] = (disc["Order"].max() if len(disc) else 0) + 1
            disc = pd.concat([disc, pd.DataFrame([row])], ignore_index=True)
        n += 1
    msgs.append(f"Note forms: {n} imported")
    sched = {}
    for sh in SCHEDULES:
        if sh in wb.sheetnames:
            vals = list(wb[sh].iter_rows(values_only=True))
            if vals:
                sched[sh] = pd.DataFrame([list(v) for v in vals[1:] if any(x is not None for x in v)], columns=[clean_str(c) for c in vals[0]])
                msgs.append(f"{sh}: {len(sched[sh])} rows")
    return q, disc, sched, msgs


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:,.2f}"
    return clean_str(v)


# ---------------------------------------------------------------- company master & JE import / templates
def company_workbook(pack, cfg):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pack["Company"].to_excel(xw, sheet_name="Company", index=False)
        pack["People"].to_excel(xw, sheet_name="People", index=False)
        for name in ("Company", "People"):
            ws = xw.sheets[name]
            for c in ws[1]:
                c.font, c.fill = BOLD, HEAD
            for col in "ABCDEFGH":
                ws.column_dimensions[col].width = 26
    return buf.getvalue()


def read_company_workbook(data):
    xl = pd.ExcelFile(io.BytesIO(data), engine="openpyxl")
    co = xl.parse("Company", dtype=str).fillna("") if "Company" in xl.sheet_names else None
    pe = xl.parse("People", dtype=object) if "People" in xl.sheet_names else None
    return co, pe


def je_template(pack):
    buf = io.BytesIO()
    df = pack["Adjustments"] if len(pack["Adjustments"]) else pd.DataFrame(
        [{"Adj No": "AJE-01", "Type": "AJE", "Date": "", "GL Code": "", "Description": "", "Debit": 0.0, "Credit": 0.0, "Reason": ""}])
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Adjustments", index=False)
        ws = xw.sheets["Adjustments"]
        for c in ws[1]:
            c.font, c.fill = BOLD, HEAD
        dv = DataValidation(type="list", formula1='"AJE,RJE"', allow_blank=False)
        ws.add_data_validation(dv)
        dv.add("B2:B500")
        for col, w in zip("ABCDEFGH", (10, 8, 12, 16, 46, 16, 16, 40)):
            ws.column_dimensions[col].width = w
    return buf.getvalue()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")


def tie_value(tbl, tie):
    return table_cell(tbl, tie["row"], tie["col"]) if tbl else None


def to_num(v):
    return num(v)
