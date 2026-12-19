"""TB import wizard logic: read any Excel/CSV export (SAP S/4HANA, Tally, others), apply a column profile, return a clean TB."""
import csv
import io
import re

import pandas as pd

from .utils import clean_str, num

HINTS = {
    "gl_col": ["g/l account", "gl account", "gl code", "account code", "account number", "gl no", "account", "ledger code", "gl"],
    "name_col": ["long text", "description", "gl name", "account name", "short text", "ledger name", "particulars", "name"],
    "bal_col": ["closing balance", "balance carryforward", "balance", "closing", "amount in local", "amount", "net"],
    "dr_col": ["debit", "dr"],
    "cr_col": ["credit", "cr"],
    "ind_col": ["d/c", "dr/cr", "debit/credit", "indicator", "shkzg"],
}


def file_kind(data, filename=""):
    """What the file really is, from its first bytes (not its name): 'xlsx', 'xls', 'csv' - or a plain-language ValueError."""
    if not data:
        raise ValueError("The file is empty.")
    head = bytes(data[:8])
    if head.startswith(b"PK"):
        if b"xl/" in bytes(data[:4000]) or b"[Content_Types].xml" in bytes(data[:4000]):
            return "xlsx"
        raise ValueError("This is a zip / Word file, not an Excel workbook.")
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        if b"E\x00n\x00c\x00r\x00y\x00p\x00t\x00e\x00d\x00P\x00a\x00c\x00k\x00a\x00g\x00e" in bytes(data):
            raise ValueError("The workbook is password-protected. Open it in Excel, remove the password (File → Info → Protect Workbook) and save a copy.")
        return "xls"
    if head.startswith(b"%PDF"):
        raise ValueError("This is a PDF. Export the trial balance from your ERP to Excel or CSV.")
    return "csv"


def _decode(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _sep(text):
    import csv
    sample = "\n".join(text.splitlines()[:40])
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        return max((",", ";", "\t", "|"), key=sample.count)


def sheet_names(data, filename):
    kind = file_kind(data, filename)
    if kind == "csv":
        return ["(csv)"]
    try:
        return pd.ExcelFile(io.BytesIO(data), engine="openpyxl" if kind == "xlsx" else "xlrd").sheet_names
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"The workbook could not be opened - it may be damaged ({type(e).__name__}). Open it in Excel and save a copy.") from e


def preview_rows(data, filename, sheet=None, n=30):
    """The first rows of the sheet exactly as they are (every column, no heading) - to find the heading row."""
    kind = file_kind(data, filename)
    if kind == "csv":
        text = _decode(bytes(data))
        lines = text.splitlines()[:n]
        rd = csv.reader(lines, delimiter=_sep(text))
        return [[c.strip() for c in row] for row in rd]
    df = pd.read_excel(io.BytesIO(data), sheet_name=sheet if sheet not in (None, "(csv)") else 0, dtype=str, header=None, nrows=n,
                       engine="openpyxl" if kind == "xlsx" else "xlrd", keep_default_na=False)
    return df.values.tolist()


def _sub_heading(row, words):
    """A second heading line under merged cells: mostly 'Debit' / 'Credit', no numbers."""
    cells = [str(x).strip().lower() for x in row if str(x).strip() and str(x).strip().lower() != "nan"]
    return len(cells) >= 2 and sum(c in words for c in cells) >= max(2, len(cells) - 1) and not any(any(ch.isdigit() for ch in c) for c in cells)


def _join_headings(df, words):
    """Opening Balance | (merged) / Debit | Credit  ->  'Opening Balance Debit', 'Opening Balance Credit'."""
    if not len(df) or not _sub_heading(df.iloc[0].tolist(), words):
        return df
    top, names = "", []
    for c, sub in zip(df.columns, df.iloc[0].tolist()):
        t = "" if str(c).startswith("Unnamed") else str(c).strip()
        top = t or top
        sub = str(sub).strip()
        names.append(f"{top} {sub}".strip() if sub and sub.lower() != "nan" else (t or str(c)))
    out = df.iloc[1:].copy()
    seen = {}
    for i, n in enumerate(names):  # keep names unique
        seen[n] = seen.get(n, 0) + 1
        names[i] = n if seen[n] == 1 else f"{n} ({seen[n]})"
    out.columns = names
    return out.reset_index(drop=True)


def read_raw(data, filename, sheet=None, header_row=1, sub_words=("debit", "credit", "dr", "cr", "dr.", "cr.")):
    """Read with all cells as text so GL codes keep leading zeros. Works on .xlsx / .xlsm (values only - macros never run),
    old .xls, and CSV / text exports in any common encoding and separator."""
    kind = file_kind(data, filename)
    try:
        if kind == "csv":
            text = _decode(bytes(data))
            df = pd.read_csv(io.StringIO(text), dtype=str, header=header_row - 1, keep_default_na=False, sep=_sep(text), engine="python",
                             on_bad_lines="skip")
        else:
            df = pd.read_excel(io.BytesIO(data), sheet_name=sheet if sheet not in (None, "(csv)") else 0, dtype=str, header=header_row - 1,
                               engine="openpyxl" if kind == "xlsx" else "xlrd", keep_default_na=False)
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"The file could not be read ({type(e).__name__}: {str(e)[:120]}).") from e
    df.columns = [str(c).strip() for c in df.columns]
    df = _join_headings(df, {w.lower() for w in sub_words})
    df = df.loc[:, [c for c in df.columns if c and not c.startswith("Unnamed")]]
    if not len(df.columns):
        raise ValueError("No columns found - check the sheet and the heading row.")
    return df


def guess(columns, key):
    low = {c: c.lower() for c in columns}
    for h in HINTS[key]:
        for c, lc in low.items():
            if lc == h:
                return c
    for h in HINTS[key]:
        for c, lc in low.items():
            if h in lc and not (key == "gl_col" and ("text" in lc or "name" in lc)):
                return c
    return None


def normalise_code(code, strip_zeros):
    c = clean_str(code).replace(" ", "")
    if re.fullmatch(r"\d+\.0", c):
        c = c[:-2]
    if strip_zeros and c.isdigit():
        c = c.lstrip("0") or "0"
    return c


def apply_profile(raw, p):
    """Returns (DataFrame[GL Code, GL Name, Amount], messages). Amount: debit +, credit -."""
    msgs = []
    df = raw.copy()
    if p.get("filter_col") and p.get("filter_value"):
        vals = [v.strip() for v in str(p["filter_value"]).split(",")]
        df = df[df[p["filter_col"]].astype(str).str.strip().isin(vals)]
        msgs.append(f"Filtered {p['filter_col']} in {vals}: {len(df)} rows")
    gl = df[p["gl_col"]].map(lambda x: normalise_code(x, p.get("strip_zeros")))
    name = df[p["name_col"]].map(clean_str) if p.get("name_col") in df.columns else gl
    mode = p.get("mode", "balance")
    if mode == "drcr":
        amt = df[p["dr_col"]].map(num) - df[p["cr_col"]].map(num).abs()
    elif mode == "indicator":
        credit = {v.strip().upper() for v in str(p.get("credit_values", "H,C,CR")).split(",")}
        ind = df[p["ind_col"]].astype(str).str.strip().str.upper()
        amt = df[p["bal_col"]].map(num).abs() * ind.map(lambda x: -1 if x in credit else 1)
    else:
        amt = df[p["bal_col"]].map(_signed_num)
        if not p.get("credit_negative", True):
            amt = -amt
    out = pd.DataFrame({"GL Code": gl.values, "GL Name": name.values, "Amount": amt.values})
    out = out[(out["GL Code"] != "") & (~out["GL Code"].str.lower().isin(["total", "grand total", "nan"]))]
    dup = out["GL Code"].duplicated().sum()
    if dup:
        msgs.append(f"{dup} duplicate GL rows summed")
    out = out.groupby("GL Code", as_index=False, sort=False).agg({"GL Name": "first", "Amount": "sum"})
    out["Amount"] = out["Amount"].round(2)
    msgs.append(f"{len(out)} GL accounts, net total {out['Amount'].sum():,.2f}")
    return out, msgs


def _signed_num(x):
    """Handles '1,234.00-', '(1,234)', '1234 Cr', '1234 Dr' styles common in SAP/Tally exports."""
    s = clean_str(x).replace(",", "")
    if not s:
        return 0.0
    neg = False
    if s.endswith("-"):
        neg, s = True, s[:-1]
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    m = re.match(r"^(-?[\d.]+)\s*(cr|dr)?$", s.lower())
    if not m:
        return num(s)
    v = float(m.group(1))
    if m.group(2) == "cr":
        neg = True
    return -abs(v) if neg else v


def merge_into_tb(tb, imp, period, replace=True):
    """period: 'CY' or 'PY'. Updates the TB sheet; new GLs are appended."""
    col = "CY Closing" if period == "CY" else "PY Closing"
    tb = tb.copy()
    if replace:
        tb[col] = 0.0
    idx = {g: i for i, g in enumerate(tb["GL Code"])}
    new_rows = []
    for _, r in imp.iterrows():
        if r["GL Code"] in idx:
            i = tb.index[idx[r["GL Code"]]]
            tb.at[i, col] = float(r["Amount"])
            if not str(tb.at[i, "GL Name"]).strip():
                tb.at[i, "GL Name"] = r["GL Name"]
        else:
            row = {"GL Code": r["GL Code"], "GL Name": r["GL Name"], "CY Closing": 0.0, "PY Closing": 0.0}
            row[col] = float(r["Amount"])
            new_rows.append(row)
    if new_rows:
        tb = pd.concat([tb, pd.DataFrame(new_rows)], ignore_index=True)
    return tb, len(new_rows)


def template_bytes():
    """Standard TB import template."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame({"GL Code": ["0011000100", "0031000000", "0040000100"], "GL Name": ["Freehold Land", "Equity Share Capital", "Sales - Domestic"],
                      "Debit": [12000000.0, 0, 0], "Credit": [0, 50000000.0, 850000000.0]}).to_excel(xw, sheet_name="TB_DrCr", index=False)
        pd.DataFrame({"GL Code": ["0011000100", "0031000000", "0040000100"], "GL Name": ["Freehold Land", "Equity Share Capital", "Sales - Domestic"],
                      "Closing Balance": [12000000.0, -50000000.0, -850000000.0]}).to_excel(xw, sheet_name="TB_Signed", index=False)
        pd.DataFrame({"Instructions": [
            "Use either sheet TB_DrCr (separate Debit / Credit columns) or TB_Signed (one balance column, credit = negative).",
            "Amounts in rupees. One row per GL. GL codes of any length are fine (4, 6, 8, 10 digits or alphanumeric).",
            "Keep GL Code as text in Excel if it has leading zeros.",
            "SAP S/4HANA: export FAGLB03 / S_ALR_87012277 / F.01 to Excel and use the import wizard - no reformatting needed.",
        ]}).to_excel(xw, sheet_name="Instructions", index=False)
    return buf.getvalue()
