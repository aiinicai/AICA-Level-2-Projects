"""Reads TB and GL files (CSV / TXT / XLSX / XLS), maps headers to the
standard format and cleans values. Every problem found is recorded as a
validation issue instead of silently dropped."""

import hashlib
import io
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .config import (ALIASES, GL_OPTIONAL, GL_REQUIRED, TB_COMBINED_REQUIRED,
                     TB_OPTIONAL, TB_REQUIRED)


class InputError(Exception):
    """Raised when a file cannot be used at all (e.g. a required column is missing)."""


def _norm(s):
    return re.sub(r"[\s_\.\-/()]+", "", str(s).strip().lower())


_ALIAS_LOOKUP = {}
for _std, _names in ALIASES.items():
    _ALIAS_LOOKUP[_norm(_std)] = _std
    for _n in _names:
        _ALIAS_LOOKUP.setdefault(_norm(_n), _std)


def map_columns(columns):
    """Return {original_header: standard_name} for recognised headers."""
    mapping, used = {}, set()
    for col in columns:
        std = _ALIAS_LOOKUP.get(_norm(col))
        if std and std not in used:
            mapping[col] = std
            used.add(std)
    return mapping


def read_table(content: bytes, file_name: str) -> pd.DataFrame:
    """Read raw bytes into a DataFrame of strings/objects."""
    ext = Path(file_name).suffix.lower()
    if ext in (".xlsx", ".xlsm", ".xls"):
        try:
            df = _read_excel_fast(content)
        except Exception as exc:  # noqa: BLE001
            raise InputError(f"{file_name}: cannot read Excel file ({exc}). "
                             "If it is password protected, save an unprotected copy.")
    else:
        text = None
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = content.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        first = text.splitlines()[0] if text else ""
        sep = max([",", "\t", "|", ";"], key=first.count)
        df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False)
    df = df.dropna(how="all")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _read_excel_fast(content: bytes) -> pd.DataFrame:
    """Read the first sheet. Uses the Rust 'calamine' reader when installed (about 6x faster on
    10 lakh rows); falls back to openpyxl (protected by defusedxml)."""
    try:
        import python_calamine  # noqa: F401
        return pd.read_excel(io.BytesIO(content), dtype=object, engine="calamine")
    except ImportError:
        return pd.read_excel(io.BytesIO(content), dtype=object, engine="openpyxl")


def to_amount(series: pd.Series) -> pd.Series:
    """Parse amounts: strips currency, commas; (123) and 123- and 123 Cr -> negative."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    s = series.astype(str).str.strip()
    neg = s.str.match(r"^\(.*\)$") | s.str.endswith("-") | s.str.lower().str.endswith("cr")
    s = s.str.replace(r"(?i)(₹|rs\.?|inr|\$|,|\s|\(|\)|dr$|cr$)", "", regex=True).str.rstrip("-")
    s = s.replace({"": "0", "nan": "0", "None": "0", "-": "0"})
    out = pd.to_numeric(s, errors="coerce")
    return out.where(~neg, -out)


def to_code(series: pd.Series) -> pd.Series:
    s = series.astype(str).str.strip()
    s = s.str.replace(r"\.0$", "", regex=True)
    return s.replace({"nan": "", "None": ""})


def to_date(series: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    s = series.astype(str).str.strip().replace({"": None, "nan": None, "NaT": None})
    iso = pd.to_datetime(s, errors="coerce", format="ISO8601")
    if iso.notna().sum() >= 0.9 * s.notna().sum():
        return iso
    dmy = pd.to_datetime(s, errors="coerce", dayfirst=True, format="mixed")
    return dmy if dmy.notna().sum() >= iso.notna().sum() else iso


def file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


# ---------------------------------------------------------------------------
# Trial balance
# ---------------------------------------------------------------------------
def load_tb(content: bytes, file_name: str, label: str):
    """Load a trial balance.

    Returns (df, info). df has Account_Code, Account_Name, Debit, Credit, and
    for a combined TB also Opening_*/Closing_* columns. info carries
    mapping, warnings and whether it is a combined TB."""
    raw = read_table(content, file_name)
    mapping = map_columns(raw.columns)
    df = raw.rename(columns=mapping)
    std = set(mapping.values())
    issues = []
    combined = set(TB_COMBINED_REQUIRED).issubset(std)

    if not combined:
        if "Debit" not in std and "Credit" not in std and "Amount" in std:
            amt = to_amount(df["Amount"])
            df["Debit"] = amt.clip(lower=0)
            df["Credit"] = (-amt).clip(lower=0)
            std |= {"Debit", "Credit"}
            issues.append("Signed 'Amount' column split into Debit (+) / Credit (-).")
        missing = [c for c in TB_REQUIRED if c not in std]
        if missing:
            raise InputError(
                f"{label} ({file_name}): missing required column(s) {missing}. "
                f"Expected {TB_REQUIRED + TB_OPTIONAL}; found {list(raw.columns)}.")

    df["Account_Code"] = to_code(df["Account_Code"])
    if "Account_Name" not in df:
        df["Account_Name"] = ""
    df["Account_Name"] = df["Account_Name"].fillna("").astype(str).str.strip()
    amt_cols = TB_COMBINED_REQUIRED[1:] if combined else ["Debit", "Credit"]
    for c in amt_cols:
        parsed = to_amount(df[c])
        bad = parsed.isna() & df[c].notna()
        if bad.any():
            issues.append(f"{int(bad.sum())} non-numeric value(s) in '{c}' treated as 0.")
        df[c] = parsed.fillna(0.0)

    # Drop total / blank rows
    blank = df["Account_Code"].eq("")
    total_row = df["Account_Code"].str.lower().str.contains("total") | \
        df["Account_Name"].str.lower().str.fullmatch(r"(grand )?total")
    if (blank | total_row).any():
        issues.append(f"{int((blank | total_row).sum())} blank/total row(s) ignored.")
    df = df[~(blank | total_row)]

    keep = ["Account_Code", "Account_Name"] + amt_cols
    df = df[keep]
    dups = df["Account_Code"].duplicated(keep=False)
    if dups.any():
        issues.append(f"{int(df.loc[dups, 'Account_Code'].nunique())} account code(s) "
                      "appear more than once; amounts were summed.")
        agg = {c: "sum" for c in amt_cols}
        agg["Account_Name"] = "first"
        df = df.groupby("Account_Code", as_index=False, sort=False).agg(agg)[keep]

    info = {"file": file_name, "label": label, "rows": int(len(df)),
            "combined": combined, "mapping": mapping, "warnings": issues,
            "sha256": file_hash(content)}
    return df.reset_index(drop=True), info


# ---------------------------------------------------------------------------
# GL dump
# ---------------------------------------------------------------------------
def load_gl(content: bytes, file_name: str):
    raw = read_table(content, file_name)
    mapping = map_columns(raw.columns)
    df = raw.rename(columns=mapping)
    std = set(mapping.values())
    warnings = []

    if "Debit" not in std and "Credit" not in std and "Amount" in std:
        amt = to_amount(df["Amount"])
        df["Debit"] = amt.clip(lower=0)
        df["Credit"] = (-amt).clip(lower=0)
        std |= {"Debit", "Credit"}
        warnings.append("Signed 'Amount' column split into Debit (+) / Credit (-).")
    missing = [c for c in GL_REQUIRED if c not in std]
    if missing:
        raise InputError(
            f"GL dump ({file_name}): missing required column(s) {missing}. "
            f"Expected {GL_REQUIRED} (+ optional {GL_OPTIONAL}); found {list(raw.columns)}.")

    out = pd.DataFrame(index=df.index)
    out["Row_No"] = np.arange(2, len(df) + 2)  # spreadsheet row number (header = 1)
    out["Journal_No"] = to_code(df["Journal_No"])
    dt = to_date(df["Posting_Date"])
    out["Posting_Date"] = dt.dt.normalize()

    # Time: explicit column wins, else time part of Posting_Date if present
    time_available = False
    out["Entry_Time"] = pd.NaT
    if "Entry_Time" in df:
        t_raw = df["Entry_Time"].astype(str).str.strip()
        t = pd.to_datetime(t_raw, errors="coerce", format="mixed")
        if t.notna().any():
            # keep only the time of day, attached to the posting date
            out["Entry_Time"] = out["Posting_Date"] + (t - t.dt.normalize())
            time_available = True
    if not time_available:
        has_time = dt.notna() & ((dt.dt.hour + dt.dt.minute + dt.dt.second) > 0)
        if has_time.mean() > 0.5:
            out["Entry_Time"] = dt
            time_available = True

    out["Account_Code"] = to_code(df["Account_Code"])
    out["Account_Name"] = df["Account_Name"].fillna("").astype(str).str.strip() \
        if "Account_Name" in df else ""
    for c in ("Debit", "Credit"):
        out[c] = to_amount(df[c]) if c in df else 0.0
    # Negative debits are credits and vice versa
    neg_dr = out["Debit"] < 0
    neg_cr = out["Credit"] < 0
    if neg_dr.any() or neg_cr.any():
        warnings.append(f"{int(neg_dr.sum() + neg_cr.sum())} negative Debit/Credit value(s) "
                        "moved to the opposite side.")
        dr, cr = out["Debit"].copy(), out["Credit"].copy()
        out["Debit"] = dr.clip(lower=0) + (-cr).clip(lower=0)
        out["Credit"] = cr.clip(lower=0) + (-dr).clip(lower=0)

    for c in ("Narration", "Source", "User", "Period"):
        out[c] = df[c].fillna("").astype(str).str.strip() if c in df else ""

    # ---- Row-level validation ------------------------------------------------
    issues = []

    def add_issue(mask, problem):
        for r in out.loc[mask, "Row_No"].head(5000):
            issues.append({"Row_No": int(r), "Problem": problem})
        return int(mask.sum())

    counts = {
        "blank_journal_no": add_issue(out["Journal_No"].eq(""), "Blank Journal_No"),
        "invalid_date": add_issue(out["Posting_Date"].isna(), "Posting_Date missing or not a date"),
        "blank_account": add_issue(out["Account_Code"].eq(""), "Blank Account_Code"),
        "invalid_amount": add_issue(out["Debit"].isna() | out["Credit"].isna(),
                                    "Debit/Credit not numeric (treated as 0)"),
        "both_sides": add_issue((out["Debit"].fillna(0) > 0) & (out["Credit"].fillna(0) > 0),
                                "Both Debit and Credit populated on one line"),
        "zero_line": add_issue((out["Debit"].fillna(0) == 0) & (out["Credit"].fillna(0) == 0),
                               "Zero-value line"),
    }
    out["Debit"] = out["Debit"].fillna(0.0).round(2)
    out["Credit"] = out["Credit"].fillna(0.0).round(2)
    out["Amount"] = (out["Debit"] - out["Credit"]).round(2)   # signed, Dr +
    out["Abs_Amount"] = out["Amount"].abs()

    # Period: given or derived as YYYY-MM
    derived = out["Posting_Date"].dt.strftime("%Y-%m").fillna("")
    out["Period"] = np.where(out["Period"].astype(str).str.len() > 0, out["Period"], derived)
    for c in ("Source", "User"):
        if c not in df:
            out[c] = "(not provided)"
        out.loc[out[c].eq(""), c] = "(blank)"

    info = {
        "file": file_name, "rows": int(len(out)), "mapping": mapping,
        "journals": int(out["Journal_No"].nunique()),
        "accounts": int(out["Account_Code"].nunique()),
        "date_min": None if out["Posting_Date"].isna().all() else str(out["Posting_Date"].min().date()),
        "date_max": None if out["Posting_Date"].isna().all() else str(out["Posting_Date"].max().date()),
        "time_available": time_available,
        "optional_present": [c for c in GL_OPTIONAL if c in std],
        "total_debit": float(out["Debit"].sum()), "total_credit": float(out["Credit"].sum()),
        "warnings": warnings, "issue_counts": counts, "sha256": file_hash(content),
    }
    return out.reset_index(drop=True), info, pd.DataFrame(issues, columns=["Row_No", "Problem"])


def combine_tb(tb_open, tb_close):
    """Build one TB frame with opening and closing columns.

    Either pass two separate TBs (open, close) or a single combined TB as
    tb_open with tb_close=None."""
    if tb_close is None:
        if "Opening_Debit" not in tb_open:
            raise InputError("Closing trial balance not provided (and the opening TB "
                             "does not carry Closing_Debit/Closing_Credit columns).")
        return tb_open.copy()
    o = tb_open.rename(columns={"Debit": "Opening_Debit", "Credit": "Opening_Credit",
                                "Account_Name": "Name_O"})
    c = tb_close.rename(columns={"Debit": "Closing_Debit", "Credit": "Closing_Credit",
                                 "Account_Name": "Name_C"})
    m = o.merge(c, on="Account_Code", how="outer")
    m["Account_Name"] = m["Name_C"].where(m["Name_C"].fillna("").ne(""), m["Name_O"]).fillna("")
    for col in TB_COMBINED_REQUIRED[1:]:
        m[col] = m[col].fillna(0.0)
    return m[["Account_Code", "Account_Name"] + TB_COMBINED_REQUIRED[1:]]
