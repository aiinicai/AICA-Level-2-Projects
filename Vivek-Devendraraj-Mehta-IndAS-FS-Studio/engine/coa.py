"""Chart of accounts: one per company. GL master import (SAP account master / Tally list of ledgers / any Excel),
cash-flow and tax classification options, new-GL detection, export. All words and options come from config."""
import io
import re

import pandas as pd

from .importer import preview_rows, read_raw, sheet_names
from .tb_layout import detect, guess_header_row, normalise_code

COLS = ["GL Code", "GL Name", "ERP Group", "Map ID", "CF Class", "Tax Class", "Status", "Changed by", "Approved by", "Approved on"]


def cf_options(cfg):
    """{code: label}: blank = by statement line; then every cash flow input row (investing, financing, taxes paid...)."""
    cc = cfg["settings"].get("chart_of_accounts", {})
    out = {"": cc.get("cf_default_label", "By statement line")}
    for sec in cfg["cashflow"]["sections"]:
        for r in sec["rows"]:
            if r.get("source") == "input" and r.get("code"):
                out[r["code"]] = f"{sec['label'].split('.')[0].strip()} · {r['label']}"
    return out


def tax_options(cfg):
    return [""] + list(cfg["settings"].get("chart_of_accounts", {}).get("tax_classes", []))


def suggest_tax_class(cfg, name, line_code):
    cc = cfg["settings"].get("chart_of_accounts", {})
    low = str(name).lower()
    for cls, pat in cc.get("tax_class_keywords", {}).items():
        if re.search(pat, low):
            return cls
    for prefix, cls in cc.get("tax_class_defaults", {}).items():
        if str(line_code).startswith(prefix):
            return cls
    return ""


def read_gl_master(data, name, tbc, sheet=None):
    """Any account list -> DataFrame GL Code, GL Name, ERP Group. Uses the trial balance column words (no fixed layouts).
    A Tally list of ledgers has no code: the ledger name is the code (as in the Tally trial balance)."""
    sh = sheet or sheet_names(data, name)[0]
    rows = preview_rows(data, name, sh)
    raw = read_raw(data, name, sh, int(guess_header_row(rows, tbc) or 1))
    tags = detect(list(raw.columns), tbc, raw)
    pick = {t: next((c for c, x in tags.items() if x == t), None) for t in ("GL Code", "GL Name", "ERP Group")}
    if not pick["GL Code"] and not pick["GL Name"]:
        raise ValueError("No account code or account name column found - check the file is an account / ledger list")
    out = pd.DataFrame({
        "GL Code": raw[pick["GL Code"] or pick["GL Name"]].astype(str).str.strip(),
        "GL Name": raw[pick["GL Name"] or pick["GL Code"]].astype(str).str.strip(),
        "ERP Group": raw[pick["ERP Group"]].astype(str).str.strip() if pick["ERP Group"] else ""})
    at = tbc.get("account_type", {})
    tcol = next((c for c in raw.columns if str(c).strip().lower() in at.get("synonyms", [])), None)
    if tcol is not None:  # SAP: G/L account type -> the statement side travels with the group (mapping stays on the right statement)
        def side(v):
            v = str(v).strip().lower()
            return next((lab for pat, lab in at.get("patterns", []) if v and re.search(pat, v)), "")
        sd = raw[tcol].map(side)
        out["ERP Group"] = [f"{g} · {s}".strip(" ·") if s else g for g, s in zip(out["ERP Group"], sd)]
        pick["Side"] = tcol
    out = out[(out["GL Code"] != "") & (out["GL Code"].str.lower() != "nan")]
    out["GL Code"] = out["GL Code"].map(lambda x: normalise_code(x))
    return out.drop_duplicates("GL Code").reset_index(drop=True), pick


def new_gls(tb, chart):
    """GLs in the trial balance that the chart does not have yet."""
    have = set(chart["GL Code"].astype(str))
    t = tb[~tb["GL Code"].astype(str).isin(have)]
    return t[["GL Code", "GL Name"] + (["ERP Group"] if "ERP Group" in t.columns else [])].reset_index(drop=True)


def fill_groups(tb, chart):
    """Blank ERP groups in an imported trial balance are taken from the chart (e.g. a Tally ledger-wise TB without groups)."""
    if not len(chart) or "ERP Group" not in tb.columns:
        return tb, 0
    grp = {str(k): v for k, v in zip(chart["GL Code"], chart["ERP Group"]) if str(v).strip()}
    blank = tb["ERP Group"].astype(str).str.strip().isin(["", "nan"])
    fill = tb.loc[blank, "GL Code"].astype(str).map(grp)
    n = int(fill.notna().sum())
    tb = tb.copy()
    tb.loc[fill.dropna().index, "ERP Group"] = fill.dropna()
    return tb, n


def export_bytes(chart, cfg, company):
    lab = cf_options(cfg)
    leaves = {x["id"]: x["label"] for x in cfg["master"]["leaves"]}
    d = chart.reindex(columns=COLS).fillna("").copy()
    d.insert(4, "Map to", d["Map ID"].map(lambda m: leaves.get(m, "")))
    d["CF Class"] = d["CF Class"].map(lambda c: lab.get(c, c))
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        d.to_excel(xw, sheet_name="Chart of accounts", index=False, startrow=2)
        ws = xw.sheets["Chart of accounts"]
        ws["A1"] = f"Chart of accounts - {company}"
        for col, w in zip("ABCDEFGHIJK", (16, 40, 26, 12, 60, 34, 30, 10, 16, 16, 18)):
            ws.column_dimensions[col].width = w
    return buf.getvalue()


def import_chart_file(data, name, cfg):
    """A chart exported from this app (or another company's) -> rows to upsert. Map to / CF labels turn back into codes."""
    df = pd.read_excel(io.BytesIO(data), header=2, dtype=str).fillna("")
    if "GL Code" not in df.columns:
        raise ValueError("Not a chart of accounts exported from this app (no 'GL Code' column on row 3)")
    back = {v: k for k, v in cf_options(cfg).items()}
    if "CF Class" in df.columns:
        df["CF Class"] = df["CF Class"].map(lambda v: back.get(v, v))
    return df.reindex(columns=[c for c in COLS if c in df.columns])
