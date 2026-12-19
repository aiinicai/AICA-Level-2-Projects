"""Reads / writes the Input Pack (one Excel workbook, one sheet per input)."""
import io

import pandas as pd

from .utils import clean_str, num

CODE_COLS = {"GL Code", "Line Code", "Code", "Adj No", "Year"}


def _normalise(df, spec):
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    for col in spec["columns"]:
        if col not in df.columns:
            df[col] = None
    df = df[spec["columns"]]
    df = df.dropna(how="all")
    for col in spec["columns"]:
        if col in spec.get("numeric", []):
            df[col] = df[col].map(num).astype(float)
        else:
            df[col] = df[col].map(clean_str).astype(object)
    return df.reset_index(drop=True)


def empty_pack(cfg, with_defaults=True):
    schema = cfg["schema"]
    pack = {name: pd.DataFrame(columns=spec["columns"]) for name, spec in schema["sheets"].items()}
    if with_defaults:
        pack["Company"] = pd.DataFrame({"Field": schema["company_fields"], "Value": [""] * len(schema["company_fields"])})
        for sheet in ("Narratives", "Board_Report"):
            if sheet in cfg["texts"]:
                pack[sheet] = pd.DataFrame(cfg["texts"][sheet])
        from .forms import default_answers, sync_disclosures
        pack["Questionnaire"] = default_answers(cfg)
        pack["Disclosures"] = _normalise(pack["Disclosures"], schema["sheets"]["Disclosures"])
        pack["Disclosures"], _ = sync_disclosures(pack["Disclosures"], pack, cfg)
        rows = []
        for sec in cfg["cashflow"]["sections"]:
            for r in sec["rows"]:
                if r.get("source") == "input":
                    rows.append({"Code": r["code"], "Particulars": r["label"], "CY": 0.0, "PY": 0.0})
        pack["CF_Inputs"] = pd.DataFrame(rows)
    return {k: _normalise(v, schema["sheets"][k]) for k, v in pack.items()}


def load_pack(source, cfg):
    """source: path or bytes/file-like of an .xlsx Input Pack."""
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    xl = pd.ExcelFile(source, engine="openpyxl")
    pack = empty_pack(cfg, with_defaults=False)
    found = []
    for name, spec in cfg["schema"]["sheets"].items():
        if name in xl.sheet_names:
            pack[name] = _normalise(xl.parse(name, dtype=object), spec)
            found.append(name)
    return pack, found


def load_single_sheet(source, filename, sheet, cfg):
    """Replace one sheet from an uploaded .xlsx/.csv (first sheet used)."""
    spec = cfg["schema"]["sheets"][sheet]
    if filename.lower().endswith(".csv"):
        df = pd.read_csv(io.BytesIO(source) if isinstance(source, bytes) else source, dtype=object)
    else:
        xl = pd.ExcelFile(io.BytesIO(source) if isinstance(source, bytes) else source, engine="openpyxl")
        df = xl.parse(sheet if sheet in xl.sheet_names else xl.sheet_names[0], dtype=object)
    return _normalise(df, spec)


def normalise_sheet(df, sheet, cfg):
    return _normalise(df, cfg["schema"]["sheets"][sheet])


def pack_to_bytes(pack, cfg):
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    buf = io.BytesIO()
    fill = PatternFill("solid", fgColor=cfg["settings"]["colors"]["header_fill"].lstrip("#"))
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name in cfg["schema"]["sheets"]:
            df = pack.get(name, pd.DataFrame(columns=cfg["schema"]["sheets"][name]["columns"]))
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            for i, col in enumerate(df.columns, 1):
                c = ws.cell(row=1, column=i)
                c.font, c.fill = Font(bold=True), fill
                width = max([len(str(col))] + [min(len(str(v)), 60) for v in df[col].head(200)]) + 2
                ws.column_dimensions[get_column_letter(i)].width = min(max(width, 10), 70)
                if col in cfg["schema"]["sheets"][name].get("numeric", []):
                    for r in range(2, len(df) + 2):
                        ws.cell(row=r, column=i).number_format = "#,##0.00;(#,##0.00);-"
            ws.freeze_panes = "A2"
    return buf.getvalue()
