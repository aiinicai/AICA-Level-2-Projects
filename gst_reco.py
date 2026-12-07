# -*- coding: utf-8 -*-
"""
GST Reco  -  Yearly GST reconciliation for e-commerce sellers
==============================================================

HOW TO USE
----------
1. Open this file in Python IDLE and press F5 (or run:  python gst_reco.py).
   On the very first run the program installs PyQt5, pandas, openpyxl and xlrd
   (internet needed only this one time). Then the window opens.
2. Fill Client name, Financial year (e.g. 2025-26) and State (e.g. GJ).
   One run = one GSTIN / state. Run again for another state (e.g. MH).
3. Browse and select the files:
      GST Portal : GSTR-1 (yearly), GSTR-2A (yearly), GSTR-3B (yearly)
      Books      : Sale file, ITC workbook (sheets ITC and CN-ITC), Import journal (optional)
4. Click "Run Reconciliation", then "Save Excel".
   The output "Reco-<State> <Year>.xlsx" has all reco sheets, the Query sheet
   and the GSTR 3B summary. Yellow cells are for figures you type by hand.

All data stays on your computer. Nothing is sent anywhere.
"""

import sys
import os
import re
import json
import subprocess
import importlib.util
import traceback
import difflib
import bisect
import datetime as dt
import math

# ---------------------------------------------------------------------------
# 1. First-run auto install of required libraries
# ---------------------------------------------------------------------------
REQUIRED_PACKAGES = {          # import name : pip name
    "PyQt5": "PyQt5",
    "pandas": "pandas",
    "openpyxl": "openpyxl",
    "xlrd": "xlrd",
}


def _python_exe():
    """IDLE on Windows runs pythonw.exe; pip works better with python.exe."""
    exe = sys.executable or "python"
    if exe.lower().endswith("pythonw.exe"):
        cand = exe[:-len("pythonw.exe")] + "python.exe"
        if os.path.exists(cand):
            return cand
    return exe


def ensure_packages():
    if getattr(sys, "frozen", False):          # running as GST Reco.exe: libraries are packed inside
        return
    missing = [pip for mod, pip in REQUIRED_PACKAGES.items()
               if importlib.util.find_spec(mod) is None]
    if not missing:
        return
    print("GST Reco: installing required libraries (first run only):", ", ".join(missing))
    print("Please wait, this can take a few minutes...")
    try:
        subprocess.check_call([_python_exe(), "-m", "pip", "install", "--user"] + missing)
    except Exception:
        # some installs (e.g. virtual env) do not allow --user
        subprocess.check_call([_python_exe(), "-m", "pip", "install"] + missing)
    importlib.invalidate_caches()
    print("GST Reco: libraries installed.")


ensure_packages()

import warnings                                       # noqa: E402
warnings.filterwarnings("ignore")                     # hide library notices in IDLE
import pandas as pd                                   # noqa: E402
from openpyxl import Workbook                         # noqa: E402
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side  # noqa: E402
from openpyxl.utils import get_column_letter          # noqa: E402
from openpyxl.comments import Comment                 # noqa: E402

# ---------------------------------------------------------------------------
# 2. Settings you may change
# ---------------------------------------------------------------------------
# Books voucher types (compared in UPPER CASE, spaces trimmed)
# Books voucher types are sorted automatically by the words in them
# (any case / spacing / "Sale" or "Sales" / state suffix like GJ, MH):
#   "Credit Note", "CN", "Return"      -> credit note
#   "Sale" + "B2B"                     -> B2B sale      (Sales B2B, Sale B2B, Sales B2B MH)
#   "Sale" without "B2B"               -> B2CS sale     (Sales, Sale, Sales MH, SAle, Sales B2C)
#   anything else (Journal, Debit Note) -> not taken (listed in the log)
TOLERANCE = 1.0                        # rupees: "paise only" difference
NAME_MATCH = 0.85                      # party-name similarity for "different GSTIN"
MONTHS = ["APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER",
          "NOVEMBER", "DECEMBER", "JANUARY", "FEBRUARY", "MARCH"]

# Status texts
ST_OK = "Matched"
ST_AMT = "Transaction found in both, different amount"
ST_CLASS = "Transaction found in both, different tax class"
ST_GSTIN = "Transaction found in both, different GSTIN"
ST_INV = "Transaction found in both, only invoice value different"
ST_NOT_BOOKS = "Transaction not in books"
ST_NOT_PORTAL = "Transaction not in portal"

AMT = ["TAXABLE", "IGST", "CGST", "SGST"]
STD_COLS = ["GSTIN", "PARTY", "INV_NO", "DATE", "TAXABLE", "IGST", "CGST", "SGST",
            "INV_VALUE"]


# ---------------------------------------------------------------------------
# 3. Small helpers
# ---------------------------------------------------------------------------
def norm(text):
    """Normalise a header / name: upper case, single spaces, no space round '/'."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return ""
    s = str(text).upper().replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s*/\s*", "/", s)
    return s


def to_num(series):
    return pd.to_numeric(series, errors="coerce").fillna(0.0).round(2)


def to_date(series):
    if series is None:
        return pd.NaT
    s = pd.Series(series)
    out = pd.to_datetime(s, errors="coerce", dayfirst=True)
    return out


def clean_gstin(series):
    return series.fillna("").astype(str).str.upper().str.replace(r"\s+", "", regex=True)


def clean_text(series):
    return series.fillna("").astype(str).str.strip()


def name_key(name):
    s = norm(name)
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    stop = {"PVT", "PRIVATE", "LTD", "LIMITED", "M", "S", "MS", "THE", "AND", "CO",
            "COMPANY", "LLP", "INDIA", "ENTERPRISE", "ENTERPRISES"}
    words = [w for w in s.split() if w not in stop]
    return " ".join(words)


def pan_of(gstin):
    g = str(gstin or "")
    return g[2:12] if len(g) >= 12 else ""


def fy_dates(fy_text):
    """'2025-26' -> (2025-04-01, 2026-03-31)."""
    m = re.match(r"\s*(\d{4})", str(fy_text))
    start = int(m.group(1)) if m else dt.date.today().year
    return pd.Timestamp(start, 4, 1), pd.Timestamp(start + 1, 3, 31), start


def next_fy_label(fy_text):
    _, _, start = fy_dates(fy_text)
    return "%d-%02d" % (start + 1, (start + 2) % 100)


class InputError(Exception):
    pass


# ---------------------------------------------------------------------------
# 4. Excel reading
# ---------------------------------------------------------------------------
class ExcelSource:
    """Opens an .xlsx / .xls file once and gives raw sheets (no header)."""

    def __init__(self, path, label):
        self.path, self.label = path, label
        if not path or not os.path.exists(path):
            raise InputError("%s: file not found (%s)" % (label, path))
        self.book = None
        for engine in ("openpyxl", "xlrd", None):
            try:
                self.book = pd.ExcelFile(path, engine=engine) if engine else pd.ExcelFile(path)
                break
            except Exception:
                continue
        if self.book is None:
            raise InputError("%s: cannot open the file. Is it a valid Excel file?" % label)
        self.names = {re.sub(r"[^A-Z0-9]", "", s.upper()): s for s in self.book.sheet_names}

    def has(self, sheet):
        return re.sub(r"[^A-Z0-9]", "", sheet.upper()) in self.names

    def raw(self, sheet, required=True):
        key = re.sub(r"[^A-Z0-9]", "", sheet.upper())
        if key not in self.names:
            if required:
                raise InputError("%s: sheet '%s' not found. Sheets in file: %s"
                                 % (self.label, sheet, ", ".join(self.book.sheet_names)))
            return None
        return pd.read_excel(self.book, sheet_name=self.names[key], header=None, dtype=object)

    def first_sheet_raw(self):
        return pd.read_excel(self.book, sheet_name=self.book.sheet_names[0], header=None, dtype=object)


def table_from_raw(raw, header_words, label):
    """Find the header row (row with the most text cells containing a header word)
    and return a DataFrame with normalised column names."""
    if raw is None or raw.empty:
        return pd.DataFrame()
    best, best_score = None, 0
    for i in range(min(30, len(raw))):
        cells = [norm(v) for v in raw.iloc[i].tolist()]
        texts = [c for c in cells if c and re.search(r"[A-Z]", c) and not c.startswith("=")]
        if not any(any(w in c for w in header_words) for c in texts):
            continue
        if len(texts) > best_score:
            best, best_score = i, len(texts)
    if best is None:
        raise InputError("%s: header row not found (looked for %s)" % (label, header_words))
    headers, seen = [], {}
    for v in raw.iloc[best].tolist():
        h = norm(v) or "COL"
        seen[h] = seen.get(h, 0) + 1
        headers.append(h if seen[h] == 1 else "%s_%d" % (h, seen[h]))
    df = raw.iloc[best + 1:].copy()
    df.columns = headers
    df = df.dropna(how="all")
    if df.empty:
        return df.reset_index(drop=True)
    # drop total rows
    first_text = [next((norm(x) for x in r if norm(x)), "") for r in df.itertuples(index=False)]
    keep = [not t.startswith(("TOTAL", "GRAND TOTAL")) for t in first_text]
    df = df[keep]
    return df.reset_index(drop=True)


def find_col(df, aliases, exclude=()):
    cols = list(df.columns)
    al = [norm(a) for a in aliases]
    for a in al:                       # exact first
        if a in cols:
            return a
    for a in al:                       # then "contains"
        for c in cols:
            if a in c and not any(norm(x) in c for x in exclude):
                return c
    return None


def pick(df, mapping, label, required=()):
    """mapping: std_name -> list of aliases (or (aliases, exclude))."""
    out = pd.DataFrame(index=df.index)
    for std, al in mapping.items():
        exclude = ()
        if isinstance(al, tuple):
            al, exclude = al
        c = find_col(df, al, exclude)
        if c is None:
            if std in required:
                raise InputError("%s: column for %s not found (expected one of %s)"
                                 % (label, std, ", ".join(al)))
            out[std] = None
        else:
            out[std] = df[c]
    return out


def finish(df, keep_extra=()):
    """Standard typing for invoice tables."""
    for c in AMT + ["INV_VALUE"]:
        df[c] = to_num(df[c]) if c in df else 0.0
    for c in ("GSTIN",):
        df[c] = clean_gstin(df[c]) if c in df else ""
    for c in ("PARTY", "INV_NO"):
        df[c] = clean_text(df[c]) if c in df else ""
    df["DATE"] = to_date(df["DATE"]) if "DATE" in df else pd.NaT
    # drop empty rows
    has_amt = (df[AMT + ["INV_VALUE"]].abs().sum(axis=1) > 0)
    df = df[has_amt].copy()
    # invoice value fallback
    total = df[AMT].sum(axis=1).round(2)
    df.loc[df["INV_VALUE"] == 0, "INV_VALUE"] = total[df["INV_VALUE"] == 0]
    return df.reset_index(drop=True)


def aggregate_invoices(df, extra_first=()):
    """Portal files have one row per tax rate; make one row per invoice."""
    if df.empty:
        return df
    df = df.copy()
    df["_K"] = df["GSTIN"] + "|" + df["INV_NO"].str.upper() + "|" + df["PARTY"].astype(str).str.upper().str.strip()
    agg = {c: "sum" for c in AMT}
    agg.update({"GSTIN": "first", "PARTY": "first", "INV_NO": "first", "DATE": "first",
                "INV_VALUE": "max"})
    if "RATE" in df:
        df["RATE"] = df["RATE"].fillna("").astype(str)
        agg["RATE"] = lambda s: ",".join(sorted({x for x in s if x and x != "nan"}))
    for c in extra_first:
        if c in df:
            agg[c] = "first"
    out = df.groupby("_K", sort=False).agg(agg).reset_index(drop=True)
    for c in AMT:
        out[c] = out[c].round(2)
    return out


def _inv_key(gstin, no):
    return gstin.fillna("").astype(str) + "|" + no.fillna("").astype(str).str.strip().str.upper()


def _month_start(period):
    """'022026' (MMYYYY) -> Timestamp(2026-02-01); NaT when not readable."""
    t = str(period or "").strip().replace(".0", "").zfill(6)
    try:
        return pd.Timestamp(int(t[2:6]), int(t[0:2]), 1)
    except Exception:
        return pd.NaT


class _OrigFinder:
    """Finds the original main entry of an amended bill: GSTIN + invoice no first; else the invoice no alone
    (the GSTIN itself may be what was amended), narrowed by the original invoice date when several match."""

    def __init__(self, df):
        self.df = df
        self.key = {}
        for j, k in zip(df.index, _inv_key(df["GSTIN"], df["INV_NO"])):
            self.key.setdefault(k, []).append(j)
        self.no = {}
        for j, n in zip(df.index, df["INV_NO"].fillna("").astype(str).str.strip().str.upper()):
            if n:
                self.no.setdefault(n, []).append(j)

    def find(self, key, no, date):
        if key in self.key:
            return list(self.key[key])
        rows = list(self.no.get(str(no or "").strip().upper(), []))
        if len(rows) > 1 and pd.notna(date) and "DATE" in self.df:
            same = [j for j in rows if pd.notna(self.df.at[j, "DATE"]) and self.df.at[j, "DATE"].date() == date.date()]
            rows = same or rows
        return rows if len(rows) == 1 else []


def apply_amendments(base, amend, label, log, prev=None, fy_start=None):
    """Amendment of an invoice of THIS year (any month) replaces the original.
    Amendment of a PREVIOUS year invoice (original date before 1 April of this year): the portal counts only
    the change, so the amended value less the original value (from the previous year file) is taken.
    Without the previous year file the full amended value is kept and the log says so."""
    if amend is None or amend.empty:
        return base
    base = base.copy()
    amend = amend.copy()
    if "ORIG_NO" in amend and amend["ORIG_NO"].notna().any():
        orig_no = amend["ORIG_NO"].where(amend["ORIG_NO"].notna() & (amend["ORIG_NO"].astype(str).str.strip() != ""),
                                         amend["INV_NO"])
    else:
        orig_no = amend["INV_NO"]
    okey = _inv_key(amend["GSTIN"], orig_no)
    odate = to_date(amend["ORIG_DATE"]) if "ORIG_DATE" in amend else pd.Series(pd.NaT, index=amend.index)
    cols = AMT + ["INV_VALUE"]
    for c in cols:
        amend[c] = amend[c].astype(float)
        amend["CHG_" + c] = amend[c].astype(float)
    # original main entry in this year's B2B: same invoice no (GSTIN may be amended), then same date
    finder = _OrigFinder(base)
    hits = {i: finder.find(okey[i], orig_no[i], odate[i]) for i in amend.index}
    if fy_start is not None:
        prev_year = pd.Series([bool(pd.notna(odate[i]) and odate[i] < fy_start) or
                               (pd.isna(odate[i]) and not hits[i]) for i in amend.index], index=amend.index)
    else:
        prev_year = pd.Series([not hits[i] for i in amend.index], index=amend.index)
    same_year = ~prev_year
    # change made by the amendment (amended - original) -> "Amended On Portal" rows in GSTR 3B
    taken = set()
    for i in amend.index[same_year]:
        rows = [j for j in hits[i] if j not in taken]
        if not rows:
            continue
        taken.update(rows)
        for c in cols:
            amend.at[i, "CHG_" + c] = round(amend.at[i, c] - float(base.loc[rows, c].sum()), 2)
    base = base.drop(index=list(taken))
    amend["SOURCE"] = "Amendment"
    n_prev, n_found, missing = int(prev_year.sum()), 0, []
    if n_prev and prev is not None and not prev.empty:
        pfind = _OrigFinder(prev)
        for i in amend.index[prev_year]:
            n = str(orig_no[i] or "").strip().upper()
            rows = pfind.find(okey[i], orig_no[i], odate[i])
            orig = prev.loc[rows, cols].sum() if rows else None
            if orig is None:
                amend.at[i, "SOURCE"] = "Amendment (previous year, original not found)"
                missing.append(n)
                continue
            for c in cols:
                amend.at[i, c] = round(amend.at[i, c] - orig[c], 2)
                amend.at[i, "CHG_" + c] = amend.at[i, c]
            amend.at[i, "SOURCE"] = "Amendment (previous year)"
            n_found += 1
    elif n_prev:
        amend.loc[prev_year, "SOURCE"] = "Amendment (previous year, original not found)"
        log("%s: %d amendment(s) of previous year bills - previous year file not given, full amended value taken"
            % (label, n_prev))
    if missing:
        log("%s: original not found in previous year file for %d bill(s), full amended value taken: %s"
            % (label, len(missing), ", ".join(missing[:10]) + (" ..." if len(missing) > 10 else "")))
    keep = same_year | (amend[cols].abs().sum(axis=1) > 0)
    amend = amend[keep]
    log("%s: %d amended row(s): %d replace this year's invoice, %d previous-year (only the change taken for %d)"
        % (label, int(len(same_year)), int(same_year.sum()), n_prev, n_found))
    return pd.concat([base, amend], ignore_index=True)


def next_year_effects(current, amend):
    """Invoices of this year amended in NEXT year's return: list of (current index, amended row)."""
    if amend is None or amend.empty or current.empty:
        return []
    if "ORIG_NO" in amend and amend["ORIG_NO"].notna().any():
        orig_no = amend["ORIG_NO"].where(amend["ORIG_NO"].notna(), amend["INV_NO"])
    else:
        orig_no = amend["INV_NO"]
    okey = _inv_key(amend["GSTIN"], orig_no)
    odate = to_date(amend["ORIG_DATE"]) if "ORIG_DATE" in amend else pd.Series(pd.NaT, index=amend.index)
    finder = _OrigFinder(current)
    out = []
    for i in amend.index:
        rows = finder.find(okey[i], orig_no[i], odate[i])
        if rows:
            out.append((rows[0], amend.loc[i]))
    return out


# ---------------------------------------------------------------------------
# 5. Loaders for each input
# ---------------------------------------------------------------------------
INV_MAP_G1 = {
    "GSTIN": (["GSTIN/UIN OF RECEIPIENT", "GSTIN/UIN OF RECIPIENT", "GSTIN"], ["E-COMMERCE"]),
    "PARTY": ["RECEIVER NAME", "NAME"],
    "INV_NO": ["INVOICE NO", "INVOICE NUMBER"],
    "DATE": ["INVOICE DATE"],
    "PERIOD": ["FILLING PERIOD", "FILING PERIOD"],
    "INV_VALUE": ["INVOICE VALUE"],
    "POS": ["POS"],
    "RATE": ["RATE"],
    "TAXABLE": ["TAXABLE VALUE"],
    "IGST": ["IGST"], "CGST": ["CGST"], "SGST": ["SGST"],
}

MAP_2A = {
    "GSTIN": ["GSTIN"],
    "PARTY": ["NAME"],
    "INV_NO": ["INVOICE NO"],
    "DATE": ["INVOICE DT", "INVOICE DATE"],
    "PERIOD": ["GSTR 1 PERIOD"],
    "RCM": ["REV. CHRG"],
    "RATE": ["RATE"],
    "TAXABLE": ["TAX. VAL", "TAXABLE VALUE"],
    "IGST": ["IGST"], "CGST": ["CGST"], "SGST": ["SGST"],
    "INV_VALUE": ["VALUE"],
}


def note_sign(series):
    t = series.fillna("C").astype(str).str.upper().str.strip()
    return t.map(lambda x: -1.0 if x.startswith("D") else 1.0), t.map(lambda x: "D" if x.startswith("D") else "C")


def load_gstr1(path, log, prev=None, fy_start=None):
    """prev = load_gstr1() result of the previous year (optional)."""
    src = ExcelSource(path, "GSTR-1")
    hw = ["GSTIN", "TAXABLE", "POS", "PERIOD", "INVOICE"]
    data = {"b2ba": None, "cdnra": None}

    # --- B2B + B2BA
    b2b = pick(table_from_raw(src.raw("b2b"), hw, "GSTR-1 b2b"), INV_MAP_G1, "GSTR-1 b2b")
    b2b = aggregate_invoices(finish(b2b), ["PERIOD", "POS"])
    b2b["SOURCE"] = "B2B"
    if src.has("b2ba"):
        m = dict(INV_MAP_G1)
        m.update({"INV_NO": ["REVISED INVOICE NUMBER", "REVISED INVOICE NO"],
                  "DATE": ["REVISED INV DATE", "REVISED INVOICE DATE"],
                  "ORIG_NO": ["ORIGINAL INVOICE NUMBER", "ORIGINAL INVOICE NO"],
                  "ORIG_DATE": ["ORIGINAL INV DATE", "ORIGINAL INVOICE DATE", "ORIGINAL INV DT"]})
        b2ba = pick(table_from_raw(src.raw("b2ba"), hw, "GSTR-1 b2ba"), m, "GSTR-1 b2ba")
        b2ba = aggregate_invoices(finish(b2ba), ["PERIOD", "POS", "ORIG_NO", "ORIG_DATE"])
        data["b2ba"] = b2ba
        b2b = apply_amendments(b2b, b2ba, "GSTR-1 B2BA", log, prev["b2b"] if prev else None, fy_start)
    data["b2b"] = b2b

    # --- B2CS + B2CSA (replace same month + POS + rate)
    mcs = {"POS": ["POS"], "PERIOD": ["FILLING PERIOD", "FILING PERIOD"], "RATE": ["RATE"],
           "TAXABLE": ["TAXABLE VALUE"], "IGST": ["IGST"], "CGST": ["CGST"], "SGST": ["SGST"]}
    b2cs = pick(table_from_raw(src.raw("b2cs"), hw, "GSTR-1 b2cs"), mcs, "GSTR-1 b2cs")
    b2cs = finish(b2cs)
    b2cs["PERIOD"] = b2cs["PERIOD"].fillna("").astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(6)
    b2cs["SOURCE"] = "B2CS"
    if src.has("b2csa"):
        ma = dict(mcs)
        ma["ORIG_MONTH"] = ["ORIGINAL MONTH"]
        b2csa = finish(pick(table_from_raw(src.raw("b2csa"), hw, "GSTR-1 b2csa"), ma, "GSTR-1 b2csa"))
        if not b2csa.empty:
            b2csa["ORIG_MONTH"] = b2csa["ORIG_MONTH"].fillna("").astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(6)
            def rate_of(df):
                if "RATE" not in df:
                    return pd.Series("", index=df.index)
                r = pd.to_numeric(df["RATE"].astype(str).str.replace("%", "", regex=False), errors="coerce")
                return r.round(2).map(lambda x: "" if pd.isna(x) else "%g" % x)
            # amendments of a PREVIOUS year month: only the change counts this year
            pmask = b2csa["ORIG_MONTH"].map(_month_start) < fy_start if fy_start is not None \
                else pd.Series(False, index=b2csa.index)
            prev_rows = b2csa[pmask].copy()
            b2csa = b2csa[~pmask].copy()
            if not prev_rows.empty:
                prev_rows = _b2csa_previous_year(prev_rows, prev["b2cs"] if prev else None, rate_of, log)
            ra, rb = rate_of(b2csa), rate_of(b2cs)
            mp_a = b2csa["ORIG_MONTH"] + "|" + b2csa["POS"].astype(str)
            mp_b = b2cs["PERIOD"] + "|" + b2cs["POS"].astype(str)
            no_rate = ra.isin(["", "0"])
            # amendment with a rate replaces only that rate; without a rate (0/blank) it replaces month + POS
            keys_rate = set(mp_a[~no_rate] + "|" + ra[~no_rate])
            keys_any = set(mp_a[no_rate])
            hit = mp_b.isin(keys_any) | (mp_b + "|" + rb).isin(keys_rate)
            n_rep = int(hit.sum())
            b2cs = b2cs[~hit]
            b2csa["PERIOD"] = b2csa["ORIG_MONTH"]
            b2csa["SOURCE"] = "B2CSA"
            b2cs = pd.concat([b2cs, b2csa.drop(columns=["ORIG_MONTH"]), prev_rows], ignore_index=True)
            log("GSTR-1 B2CSA: %d amended row(s) replaced %d original B2CS row(s)" % (len(b2csa), n_rep))
    data["b2cs"] = b2cs.reset_index(drop=True)

    # --- CDNR + CDNRA (credit notes positive, debit notes negative)
    mcn = {
        "GSTIN": (["GSTIN/UIN OF RECIPIENT", "GSTIN/UIN OF RECEIPIENT", "GSTIN"], ["E-COMMERCE"]),
        "PARTY": ["RECEIVER NAME"],
        "REF_INV": ["INV/ADV RECEIPT NUMBER", "INV/ADV RECEIPT NO"],
        "INV_NO": ["NOTE/REFUND VOUCHER NO", "NOTE NO"],
        "DATE": ["NOTE/REF VOU DT", "NOTE DATE"],
        "NOTE_TYPE": ["DOCUMENT TYPE"],
        "INV_VALUE": ["NOTE/REFUND VOUCHER VALUE"],
        "RATE": ["RATE"],
        "TAXABLE": ["TAXABLE VALUE"], "IGST": ["IGST"], "CGST": ["CGST"], "SGST": ["SGST"],
    }
    cn = pick(table_from_raw(src.raw("cdnr"), hw, "GSTR-1 cdnr"), mcn, "GSTR-1 cdnr")
    cn = signed_notes(aggregate_invoices(finish(cn), ["NOTE_TYPE", "REF_INV"]))
    cn["SOURCE"] = "CDNR"
    if src.has("cdnra"):
        ma = dict(mcn)
        ma.update({"INV_NO": ["REVISED NOTE"], "DATE": ["REVISED NOTE/REF VOUCHER DT", "REVISED NOTE"],
                   "ORIG_NO": ["ORIGINAL NOTE"], "REF_INV": ["ORIGINAL INV/ADV REC NUMBER", "ORIGINAL INV"],
                   "ORIG_DATE": ["ORG/REF DT", "ORIGINAL NOTE DATE", "ORIGINAL NOTE/REF VOUCHER DT"]})
        ma["DATE"] = ["REVISED NOTE/REF VOUCHER DT"]
        cna = pick(table_from_raw(src.raw("cdnra"), hw, "GSTR-1 cdnra"), ma, "GSTR-1 cdnra")
        cna = signed_notes(aggregate_invoices(finish(cna), ["NOTE_TYPE", "REF_INV", "ORIG_NO", "ORIG_DATE"]))
        data["cdnra"] = cna
        cn = apply_amendments(cn, cna, "GSTR-1 CDNRA", log, prev["cdnr"] if prev else None, fy_start)
    data["cdnr"] = cn

    log("GSTR-1 read: B2B %d invoices, B2CS %d rows, CDNR %d notes"
        % (len(data["b2b"]), len(data["b2cs"]), len(data["cdnr"])))
    return data


def _b2csa_previous_year(rows, prev_b2cs, rate_of, log):
    """B2CSA rows of previous year months -> one row per month + POS (+ rate) holding amended less original."""
    rows = rows.copy()
    rows["PERIOD"] = rows["ORIG_MONTH"]
    rows = rows.drop(columns=["ORIG_MONTH"])
    if prev_b2cs is None or prev_b2cs.empty:
        rows["SOURCE"] = "B2CSA (previous year, original not found)"
        log("GSTR-1 B2CSA: %d amendment(s) of previous year months - previous year GSTR-1 not given, "
            "full amended value taken" % len(rows))
        return rows
    pv = prev_b2cs.copy()
    pv["PERIOD"] = pv["PERIOD"].fillna("").astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(6)
    ra, rp = rate_of(rows), rate_of(pv)
    no_rate = ra.isin(["", "0"])
    rows["_K"] = rows["PERIOD"] + "|" + rows["POS"].astype(str) + "|" + ra.where(~no_rate, "")
    pv_mp = pv["PERIOD"] + "|" + pv["POS"].astype(str)
    out, missing = [], 0
    for k, grp in rows.groupby("_K", sort=False):
        month_pos, rate = k.rsplit("|", 1)
        hit = (pv_mp == month_pos) & ((rp == rate) if rate else True)
        row = grp.iloc[0].copy()
        for c in AMT:
            row[c] = round(grp[c].sum() - (pv.loc[hit, c].sum() if hit.any() else 0), 2)
        if hit.any():
            row["SOURCE"] = "B2CSA (previous year)"
        else:
            row["SOURCE"] = "B2CSA (previous year, original not found)"
            missing += 1
        out.append(row)
    res = pd.DataFrame(out).drop(columns=["_K"])
    res = res[res[AMT].abs().sum(axis=1) > 0]
    log("GSTR-1 B2CSA: %d previous year month/POS amendment(s), only the change taken (%d without original)"
        % (len(out), missing))
    return res.reset_index(drop=True)


def signed_notes(df):
    """Credit note amounts positive, debit note amounts negative."""
    if df.empty:
        if "NOTE_TYPE" not in df:
            df["NOTE_TYPE"] = None
        return df
    sign, typ = note_sign(df["NOTE_TYPE"] if "NOTE_TYPE" in df else pd.Series("C", index=df.index))
    for c in AMT + ["INV_VALUE"]:
        df[c] = (df[c].abs() * sign).round(2)
    df["NOTE_TYPE"] = typ
    return df


def load_gstr2a(path, log, prev=None, fy_start=None):
    """prev = load_gstr2a() result of the previous year (optional)."""
    src = ExcelSource(path, "GSTR-2A")
    hw = ["GSTIN", "TAX. VAL", "INVOICE NO", "PERIOD"]
    data = {"b2ba": None, "cdnra": None}
    b2b = pick(table_from_raw(src.raw("b2b"), hw, "GSTR-2A b2b"), MAP_2A, "GSTR-2A b2b")
    b2b = aggregate_invoices(finish(b2b), ["PERIOD", "RCM"])
    b2b["SOURCE"] = "B2B"
    if src.has("b2ba"):
        m = dict(MAP_2A)
        m["ORIG_NO"] = ["ORIGINAL INVOICE NO"]
        m["ORIG_DATE"] = ["ORIGINAL INVOICE DT", "ORIGINAL INVOICE DATE"]
        b2ba = pick(table_from_raw(src.raw("b2ba"), hw, "GSTR-2A b2ba"), m, "GSTR-2A b2ba")
        b2ba = aggregate_invoices(finish(b2ba), ["PERIOD", "RCM", "ORIG_NO", "ORIG_DATE"])
        data["b2ba"] = b2ba
        b2b = apply_amendments(b2b, b2ba, "GSTR-2A B2BA", log, prev["b2b"] if prev else None, fy_start)
    data["b2b"] = b2b

    mcn = dict(MAP_2A)
    mcn.update({"REF_INV": ["INVOICE NO"], "INV_NO": ["CDNR NO"], "DATE": ["CDNR DATE", "CDNR DT"],
                "NOTE_TYPE": ["CDNR TYPE"]})
    cn = pick(table_from_raw(src.raw("cdnr"), hw, "GSTR-2A cdnr"), mcn, "GSTR-2A cdnr")
    cn = signed_notes(aggregate_invoices(finish(cn), ["NOTE_TYPE", "REF_INV", "PERIOD"]))
    cn["SOURCE"] = "CDNR"
    if src.has("cdnra"):
        cna = pick(table_from_raw(src.raw("cdnra"), hw, "GSTR-2A cdnra"), mcn, "GSTR-2A cdnra")
        cna = signed_notes(aggregate_invoices(finish(cna), ["NOTE_TYPE", "REF_INV", "PERIOD"]))
        data["cdnra"] = cna
        cn = apply_amendments(cn, cna, "GSTR-2A CDNRA", log, prev["cdnr"] if prev else None, fy_start)
    data["cdnr"] = cn

    # TCS
    mt = {"GSTIN": ["GSTIN"], "PARTY": ["NAME"], "PERIOD": ["GSTR 1 PERIOD"],
          "TAXABLE": ["TAX. VAL"], "IGST": ["IGST"], "CGST": ["CGST"], "SGST": ["SGST"],
          "INV_VALUE": ["VALUE"]}
    tcs = pick(table_from_raw(src.raw("tcs", required=False), hw, "GSTR-2A tcs"), mt, "GSTR-2A tcs") \
        if src.has("tcs") else pd.DataFrame(columns=list(mt))
    tcs = finish(tcs) if not tcs.empty else pd.DataFrame(columns=list(mt))
    data["tcs"] = tcs

    # IMPG
    mi = {"PERIOD": ["GSTR 1 PERIOD"], "TAXABLE": ["TAX. VAL"], "IGST": ["IGST"],
          "CGST": ["CGST"], "SGST": ["SGST"], "INV_VALUE": ["VALUE"], "PORT": ["PORT CODE"],
          "INV_NO": ["SHIPP BILL NUM", "SHIPP BILL NO", "BILL OF ENTRY"], "DATE": ["SB DATE"]}
    impg = pick(table_from_raw(src.raw("impg"), hw, "GSTR-2A impg"), mi, "GSTR-2A impg") \
        if src.has("impg") else pd.DataFrame(columns=list(mi))
    impg = finish(impg) if not impg.empty else pd.DataFrame(columns=list(mi) + ["GSTIN", "PARTY"])
    data["impg"] = impg
    log("GSTR-2A read: B2B %d invoices, CDNR %d notes, TCS %d rows, IMPG %d bills"
        % (len(b2b), len(cn), len(tcs), len(impg)))
    return data


def _month_block(raw, label, after_text=None):
    """Rows of a 3B monthly table: from 'PERIOD' header to 'TOTAL'.
    after_text: start looking only after the row whose column B contains this text."""
    col_b = raw.iloc[:, 1].map(norm) if raw.shape[1] > 1 else pd.Series(dtype=str)
    begin = 0
    if after_text:
        begin = next((i for i, v in col_b.items() if after_text in v), None)
        if begin is None:
            return None
    start = next((i for i, v in col_b.items() if v == "PERIOD" and i > begin), None)
    if start is None:
        raise InputError("%s: 'PERIOD' header not found" % label)
    rows = []
    for i in range(start + 1, len(raw)):
        v = col_b.iloc[i]
        if v.startswith("TOTAL") or v == "":
            if rows:
                break
            continue
        if any(v.startswith(m) for m in MONTHS):
            rows.append(i)
    block = raw.iloc[rows, :].copy()
    return block.apply(pd.to_numeric, errors="coerce").fillna(0.0)


def load_gstr3b(path, log):
    src = ExcelSource(path, "GSTR-3B")
    out = _month_block(src.raw("Outward"), "GSTR-3B Outward")
    raw_in = src.raw("Inward")
    inw = _month_block(raw_in, "GSTR-3B Inward")
    rev = _month_block(raw_in, "GSTR-3B Inward (ITC reversed)", after_text="ITC REVERSED")

    def col(block, idx):
        return round(float(block.iloc[:, idx].sum()), 2) if block.shape[1] > idx else 0.0
    # Outward: C=2 taxable, D IGST, E CGST, F SGST, G cess, H zero turnover, I zero IGST,
    # J zero cess, K nil, L RCM turnover, M RCM IGST, N RCM CGST, O RCM SGST, P RCM cess, Q non-GST
    r = {
        "out_taxable": col(out, 2), "out_igst": col(out, 3), "out_cgst": col(out, 4), "out_sgst": col(out, 5),
        "zero_taxable": col(out, 7), "zero_igst": col(out, 8), "nil": col(out, 10),
        "rcm_taxable": col(out, 11), "rcm_igst": col(out, 12), "rcm_cgst": col(out, 13), "rcm_sgst": col(out, 14),
        "nongst": col(out, 16),
        # Inward: C import IGST, D cess, E import services IGST, F cess, G RCM IGST, H CGST, I SGST, J cess,
        # K ISD IGST, L CGST, M SGST, N cess, O other IGST, P CGST, Q SGST, R cess
        "itc_imp_igst": col(inw, 2), "itc_imps_igst": col(inw, 4),
        "itc_rcm_igst": col(inw, 6), "itc_rcm_cgst": col(inw, 7), "itc_rcm_sgst": col(inw, 8),
        "itc_isd_igst": col(inw, 10), "itc_isd_cgst": col(inw, 11), "itc_isd_sgst": col(inw, 12),
        "itc_oth_igst": col(inw, 14), "itc_oth_cgst": col(inw, 15), "itc_oth_sgst": col(inw, 16),
        "months": len(out),
        # ITC reversed (rules 38/42/43 + 17(5)) and Others: C,D,E,F | G,H,I,J
        "rev_igst": (col(rev, 2) + col(rev, 6)) if rev is not None else 0.0,
        "rev_cgst": (col(rev, 3) + col(rev, 7)) if rev is not None else 0.0,
        "rev_sgst": (col(rev, 4) + col(rev, 8)) if rev is not None else 0.0,
    }
    r["int_adj"] = _payment_cross_use(src.raw("Payment", required=False))
    log("GSTR-3B read: %d months; outward taxable %.2f; RCM turnover %.2f; ITC reversed IGST %.2f"
        % (len(out), r["out_taxable"], r["rcm_taxable"], r["rev_igst"]))
    return r


def _payment_cross_use(raw):
    """GSTR-3B 'Payment' sheet, TOTAL row of PAYMENT OF TAX, 'PAID THRU ITC' columns ->
    Int. Adj. per head = other heads' credit used for this head's tax  less  this head's credit used for others."""
    if raw is None:
        return None
    H = ("IGST", "CGST", "SGST")
    cells = raw.fillna("").astype(str).map(norm) if hasattr(raw, "map") else raw.fillna("").astype(str).applymap(norm)
    hrow = next((i for i in range(len(cells)) if "PAID THRU ITC" in cells.iloc[i].tolist()), None)
    if hrow is None or hrow < 1:
        return None
    grp, sub, cols = cells.iloc[hrow - 1].tolist(), cells.iloc[hrow + 1].tolist(), cells.iloc[hrow].tolist()
    total = next((i for i in range(hrow + 2, len(cells)) if "TOTAL" in cells.iloc[i].tolist()), None)
    if total is None:
        return None
    # liability head of each column = last head named in the group row on or before it
    head_of, cur = {}, None
    for c, g in enumerate(grp):
        if g in H:
            cur = g
        head_of[c] = cur
    used = {(a, b): 0.0 for a in H for b in H}      # (liability head, credit head)
    for c, name in enumerate(cols):
        if name != "PAID THRU ITC":
            continue
        k = c
        while k < len(cols) and (k == c or cols[k] == ""):
            credit = sub[k].strip()
            liab = head_of.get(k)
            if liab in H and credit in H:
                v = pd.to_numeric(raw.iat[total, k], errors="coerce")
                used[(liab, credit)] += 0.0 if pd.isna(v) else float(v)
            k += 1
    adj = []
    for h in H:
        adj.append(round(sum(used[(h, x)] for x in H if x != h) - sum(used[(x, h)] for x in H if x != h), 2))
    return adj


BOOK_MAP = {
    "DATE": ["DATE"],
    "PARTY": ["PARTICULARS", "PARTY NAME"],
    "VTYPE": ["VOUCHER TYPE"],
    "INV_NO": ["VOUCHER NO.", "VOUCHER NO"],
    "GSTIN": ["GSTIN/UIN", "GSTIN"],
    "INV_VALUE": ["GROSS TOTAL", "INV. VALUE"],
    "IGST": ["IGST", "INTEGRATED TAX"],
    "CGST": ["CGST", "CENTRAL TAX"],
    "SGST": ["SGST", "STATE TAX", "SGST/UTGST"],
}


def _book_table(raw, label, taxable_aliases):
    df = table_from_raw(raw, ["VOUCHER", "PARTICULARS"], label)
    m = dict(BOOK_MAP)
    t = pick(df, m, label, required=("PARTY",))
    taxable = pd.Series(0.0, index=df.index)
    for a in taxable_aliases:                       # first non-zero alias wins per row
        c = find_col(df, [a]) if norm(a) in df.columns else None
        if c is not None:
            v = to_num(df[c])
            taxable = taxable.where(taxable != 0, v)
    t["TAXABLE"] = taxable
    t["VTYPE"] = t["VTYPE"].fillna("").astype(str).str.strip()
    t = finish(t)
    gap = t["TAXABLE"] == 0
    t.loc[gap, "TAXABLE"] = (t.loc[gap, "INV_VALUE"] - t.loc[gap, ["IGST", "CGST", "SGST"]].sum(axis=1)).round(2)
    return t


def classify_vtype(vtype):
    """Return CN / B2B / B2CS / OTHER for a books voucher type."""
    up = str(vtype or "").upper()
    words = re.sub(r"[^A-Z0-9]+", " ", up).split()
    compact = "".join(words)
    if not compact:
        return "OTHER"
    if "DEBITNOTE" in compact:
        return "OTHER"
    if "CREDITNOTE" in compact or "RETURN" in compact or "CN" in words or "CRN" in words:
        return "CN"
    if "SALE" in compact:
        return "B2B" if "B2B" in compact else "B2CS"
    return "OTHER"


# Online platforms (e-commerce operators) and the company names they use in books / GSTR-2A TCS
PLATFORMS = {
    "AMAZON": ["AMAZON"],
    "FLIPKART": ["FLIPKART", "SHOPSY"],
    "MEESHO": ["MEESHO", "FASHNEAR"],
    "MYNTRA": ["MYNTRA"],
    "AJIO / JIOMART": ["AJIO", "JIOMART", "RELIANCERETAIL"],
    "NYKAA": ["NYKAA", "FSNECOMMERCE"],
    "TATA CLIQ": ["TATACLIQ", "TATAUNISTORE"],
    "SNAPDEAL": ["SNAPDEAL", "JASPERINFOTECH", "ACEVECTOR"],
    "FIRSTCRY": ["FIRSTCRY", "BRAINBEES"],
    "SWIGGY": ["SWIGGY", "BUNDLTECHNOLOGIES"],
    "ZOMATO / BLINKIT": ["ZOMATO", "ETERNALLIMITED", "BLINKIT", "BLINKCOMMERCE", "GROFERS"],
    "ZEPTO": ["ZEPTO", "KIRANAKART"],
    "BIGBASKET": ["BIGBASKET", "INNOVATIVERETAILCONCEPTS", "SUPERMARKETGROCERY"],
    "PURPLLE": ["PURPLLE", "MANASHLIFESTYLE"],
    "PEPPERFRY": ["PEPPERFRY", "TRENDSUTRA"],
    "VAAREE": ["VAAREE"],
    "SHOPCLUES": ["SHOPCLUES", "CLUESNETWORK"],
    "PAYTM": ["PAYTMECOMMERCE", "PAYTMMALL"],
    "GLOWROAD": ["GLOWROAD"],
    "LIMEROAD": ["LIMEROAD"],
    "INDIAMART": ["INDIAMART"],
}


def platform_key(name):
    """Common key for a platform name, e.g. 'Fashnear Technologies' and 'MEESHO PRIVATE LIMITED' -> MEESHO.
    Unknown names: their first word."""
    compact = re.sub(r"[^A-Z0-9]", "", str(name or "").upper())
    for key, words in PLATFORMS.items():
        if any(w in compact for w in words):
            return key
    first = re.split(r"[^A-Za-z0-9]+", str(name or "").strip().upper())
    return first[0] if first and first[0] else ""


def is_platform_gstin(g, tcs_gstins):
    g = str(g or "").upper()
    return g in tcs_gstins or (len(g) == 15 and g[13] == "C")


def load_books_sale(path, tcs_gstins, log):
    src = ExcelSource(path, "Books Sale")
    t = _book_table(src.first_sheet_raw(), "Books Sale", ["SALES", "VALUE", "TAX. VALUE", "TAX.VALUE"])
    kind = t["VTYPE"].map(classify_vtype)
    is_cn, is_b2b, is_b2cs = kind == "CN", kind == "B2B", kind == "B2CS"
    plat = t["GSTIN"].map(lambda g: g == "" or is_platform_gstin(g, tcs_gstins))
    data = {
        "b2b": aggregate_invoices(t[is_b2b].reset_index(drop=True), ["VTYPE"]),
        "b2cs": t[is_b2cs].reset_index(drop=True),
        "cn_b2b": aggregate_invoices(t[is_cn & ~plat].reset_index(drop=True), ["VTYPE"]),
        "cn_b2cs": t[is_cn & plat].reset_index(drop=True),
    }
    # show how every voucher type was treated
    names = {"B2B": "B2B sale", "B2CS": "B2CS sale", "CN": "Credit note", "OTHER": "NOT TAKEN"}
    log("Books Sale voucher types:")
    summ = t.assign(KIND=kind).groupby(["VTYPE", "KIND"], dropna=False)["TAXABLE"].agg(["count", "sum"])
    for (vt, k), row in summ.iterrows():
        log("   %-25s -> %-11s : %5d rows : %15s" % (vt or "(blank)", names[k], row["count"], "{:,.2f}".format(row["sum"])))
    odd = t[is_b2cs & ~plat]
    if len(odd):
        log("CHECK: %d B2CS row(s) carry a customer GSTIN - voucher type may be wrong: %s"
            % (len(odd), ", ".join((odd["INV_NO"].astype(str) + " " + odd["GSTIN"]).head(10))))
    log("Books Sale read: B2B %d, B2CS %d, B2B CN %d, B2CS CN %d"
        % tuple(len(data[k]) for k in ("b2b", "b2cs", "cn_b2b", "cn_b2cs")))
    return data


def load_books_itc(path, log):
    src = ExcelSource(path, "Books ITC")
    itc = _book_table(src.raw("ITC"), "Books ITC sheet ITC", ["TAX.VALUE", "TAX. VALUE", "TAXABLE VALUE", "VALUE"])
    cn = _book_table(src.raw("CN-ITC"), "Books ITC sheet CN-ITC", ["TAX.VALUE", "TAX. VALUE", "TAXABLE VALUE", "VALUE"]) \
        if src.has("CN-ITC") else itc.iloc[0:0].copy()
    for c in AMT + ["INV_VALUE"]:            # debit notes kept positive (= CN ITC)
        cn[c] = cn[c].abs()
    itc = aggregate_invoices(itc, ["VTYPE"])
    cn = aggregate_invoices(cn, ["VTYPE"])
    log("Books ITC read: ITC %d rows, CN ITC %d rows" % (len(itc), len(cn)))
    return {"itc": itc, "cn_itc": cn}


def _period_month(x):
    """'042025' / 'Apr-25' / 'April 2025' / date -> Timestamp(first of month) or NaT."""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return pd.NaT
    if isinstance(x, (pd.Timestamp, dt.datetime, dt.date)):
        return pd.Timestamp(x.year, x.month, 1)
    t = str(x).strip()
    if re.fullmatch(r"\d{5,6}(\.0)?", t):
        return _month_start(t.replace(".0", "").zfill(6))
    for fmt in ("%b-%y", "%b-%Y", "%B-%y", "%B-%Y", "%b %Y", "%B %Y", "%m-%Y", "%m/%Y"):
        try:
            d = dt.datetime.strptime(t, fmt)
            return pd.Timestamp(d.year, d.month, 1)
        except ValueError:
            continue
    return pd.NaT


def _ledger_sheet(src, sheet, label):
    """Ledger sheet -> (DataFrame with DATE, REF, PERIOD, DESC, CRDR, <group>_<head> columns), groups)."""
    raw = src.raw(sheet, required=False)
    if raw is None:
        return None
    hdr = None
    for i in range(min(len(raw), 30)):
        cells = [norm(v) for v in raw.iloc[i].tolist()]
        if "PAY DATE" in cells and "CR/DR" in cells:
            hdr = i
            break
    if hdr is None:
        raise InputError("%s: sheet %s - header row with PAY DATE and CR/DR not found" % (label, sheet))
    heads = [norm(v) for v in raw.iloc[hdr].tolist()]
    groups_row = [norm(v) for v in raw.iloc[hdr - 1].tolist()] if hdr > 0 else [""] * len(heads)
    col = lambda name: heads.index(name) if name in heads else None
    df = pd.DataFrame({"DATE": to_date(raw.iloc[hdr + 1:, col("PAY DATE")]),
                       "REF": raw.iloc[hdr + 1:, col("REFERENCE NO")].fillna("").astype(str).str.strip(),
                       "PERIOD": raw.iloc[hdr + 1:, col("RETURN PERIOD")].map(_period_month),
                       "DESC": raw.iloc[hdr + 1:, col("DESC")].fillna("").astype(str).str.strip().str.upper(),
                       "CRDR": raw.iloc[hdr + 1:, col("CR/DR")].fillna("").astype(str).str.strip().str.upper()})
    groups = []
    for ci, g in enumerate(groups_row):
        if not g:
            continue
        key = re.sub(r"[^A-Z]", "_", g)
        groups.append(key)
        for k, h in enumerate(("IGST", "CGST", "SGST")):
            c = ci + k
            if c < len(heads) and heads[c] == h:
                df[key + "_" + h] = pd.to_numeric(raw.iloc[hdr + 1:, c], errors="coerce").fillna(0.0)
    df = df[df["DATE"].notna()].reset_index(drop=True)
    return df, groups


def load_ledger(path, log, fy0, fy_end, tcs_now=None, tcs_prev=None):
    """Electronic cash & credit ledger (sheets ITC and CASH) -> figures for the GSTR 3B ledger blocks."""
    if not path:
        return None
    src = ExcelSource(path, "Cash & Credit Ledger")
    H = ("IGST", "CGST", "SGST")
    vec = lambda df, grp: [round(float(df[grp + "_" + h].sum()), 2) + 0.0 if grp + "_" + h in df else 0.0 for h in H]
    out = {}
    # ---- credit ledger (sheet ITC)
    itc = _ledger_sheet(src, "ITC", "Credit ledger")
    if itc is not None:
        d, groups = itc
        bal = "BALANCE" if "BALANCE" in groups else [g for g in groups if "BALANCE" in g][0]
        first_now = d.index[d["PERIOD"] == fy0]
        before = d.loc[:first_now[0] - 1] if len(first_now) else d[d["DATE"] < fy0]
        out["itc_op"] = [round(float(before[bal + "_" + h].iloc[-1]), 2) if len(before) else 0.0 for h in H]
        inyear = d[(d["DATE"] >= fy0) & (d["DATE"] <= fy_end)]
        vol = inyear[inyear["DESC"].str.contains("VOLUNTARY") & (inyear["CRDR"] == "DR")]
        out["itc_vol"] = [0.0 - v for v in vec(vol, "TAX")]
    # ---- cash ledger (sheet CASH)
    cash = _ledger_sheet(src, "CASH", "Cash ledger")
    if cash is not None:
        d, groups = cash
        tb = "TAX_BALANCE"
        paid = d[d["DESC"].str.contains("REVERSE CHARGE") & (d["CRDR"] == "DR")]
        this_periods = paid[(paid["PERIOD"] >= fy0) & (paid["PERIOD"] <= fy_end)]
        out["paid_year"] = vec(this_periods[this_periods["DATE"] <= fy_end], "TAX")       # credit ledger block
        out["paid_next"] = vec(this_periods[this_periods["DATE"] > fy_end], "TAX")
        before = d[d["DATE"] < fy0]
        out["cash_op"] = [round(float(before[tb + "_" + h].iloc[-1]), 2) if len(before) else 0.0 for h in H]
        yr = d[(d["DATE"] >= fy0) & (d["DATE"] <= fy_end)]
        out["cash_paid"] = [0.0 - v for v in vec(yr[yr.index.isin(paid.index)], "TAX")]
        dep = yr[yr["DESC"].str.contains("DEPOSIT") & (yr["CRDR"] == "CR")]
        out["cash_dep"] = vec(dep, "TAX")
        vol = yr[yr["DESC"].str.contains("VOLUNTARY") & (yr["CRDR"] == "DR")]
        out["cash_vol"] = [0.0 - v for v in vec(vol, "TAX")]
        # internal transfers: blank description, Dr + Cr with the same reference
        tr = yr[yr["DESC"] == ""]
        fee, intr, inter = [0.0] * 3, [0.0] * 3, [0.0] * 3
        for ref_, grp in tr.groupby("REF"):
            dr, cr = grp[grp["CRDR"] == "DR"], grp[grp["CRDR"] == "CR"]
            dr_tax = vec(dr, "TAX")
            cr_tax = vec(cr, "TAX")
            to_fee = sum(vec(cr, "FEES"))
            to_int = sum(vec(cr, "INTEREST"))
            to_oth = sum(vec(cr, "PENALTY")) + sum(vec(cr, "OTHERS"))
            src_tot = sum(dr_tax) or 1.0
            for k in range(3):
                share = dr_tax[k] / src_tot
                fee[k] -= to_fee * share
                intr[k] -= to_int * share
                # everything else that left / reached the tax head is a transfer between heads
                inter[k] += cr_tax[k] - dr_tax[k] + (to_fee + to_int) * share
        out["cash_fee"] = [round(v, 2) for v in fee]
        out["cash_int"] = [round(v, 2) for v in intr]
        out["cash_inter"] = [round(v, 2) for v in inter]
        # TCS credits: identify the month by matching the amount with GSTR-2A TCS (this year, then previous year)
        tcs = yr[yr["DESC"].str.contains("TCS") & (yr["CRDR"] == "CR")]

        def months(t):
            if t is None or t.empty:
                return [], []
            t = t.copy()
            t["_M"] = t["PERIOD"].map(_period_month)
            m = t.groupby("_M")[list(H)].sum()
            om = t.groupby(["_M", "GSTIN"])[list(H)].sum()
            return [(k, list(v)) for k, v in m.iterrows()], [(k[0], list(v)) for k, v in om.iterrows()]
        now_m, now_om = months(tcs_now)
        prev_m, prev_om = months(tcs_prev)
        used = set()

        def find(amt, cands, tag):
            for n, (mth, v) in enumerate(cands):
                if (tag, n) in used:
                    continue
                if all(abs(a - b) <= 1.0 for a, b in zip(amt, v)):
                    used.add((tag, n))
                    return mth
            return None
        cur, prv, unknown = [0.0] * 3, [0.0] * 3, []
        for _, row in tcs.iterrows():
            amt = [float(row["TAX_" + h]) for h in H]
            mth = find(amt, now_m, "nm") or find(amt, now_om, "no")
            if mth is not None and fy0 <= mth <= fy_end:
                cur = [a + b for a, b in zip(cur, amt)]
                continue
            mth = find(amt, prev_m, "pm") or find(amt, prev_om, "po")
            prv = [a + b for a, b in zip(prv, amt)]
            if mth is None:
                unknown.append("%s %s (IGST %.2f)" % (row["DATE"].strftime("%d-%m-%Y"), row["REF"], amt[0]))
        # TCS of this year's months credited after 31 March (next year)
        nxt_tcs = d[(d["DATE"] > fy_end) & d["DESC"].str.contains("TCS") & (d["CRDR"] == "CR")]
        nxt = [0.0] * 3
        for _, row in nxt_tcs.iterrows():
            amt = [float(row["TAX_" + h]) for h in H]
            mth = find(amt, now_m, "nm") or find(amt, now_om, "no")
            if mth is not None and fy0 <= mth <= fy_end:
                nxt = [a + b for a, b in zip(nxt, amt)]
        out["tcs_next"] = [round(v, 2) + 0.0 for v in nxt]
        out["tcs_cur"] = [round(v, 2) for v in cur]
        out["tcs_prev"] = [round(v, 2) for v in prv]
        if unknown:
            log("Cash ledger: %d TCS credit(s) not found in GSTR-2A TCS (taken as previous year months): %s"
                % (len(unknown), "; ".join(unknown[:8]) + (" ..." if len(unknown) > 8 else "")))
        # late fee / interest heads, this year's return periods only. A credit into the head (internal transfer or
        # cash deposit) has no return period: it takes the period of the payment row it funds (same day, next).
        for grp_, key in (("FEES", "fee"), ("INTEREST", "int")):
            bal = grp_ + "_BALANCE"
            before = d[d["DATE"] < fy0]
            out[key + "_op"] = [round(float(before[bal + "_" + h].iloc[-1]), 2) + 0.0
                                if len(before) and bal + "_" + h in d else 0.0 for h in H]
            in_, paid_ = [0.0] * 3, [0.0] * 3
            for i, r in d.iterrows():
                amt = [float(r[grp_ + "_" + h]) if grp_ + "_" + h in d else 0.0 for h in H]
                if not any(amt):
                    continue
                if r["CRDR"] == "CR":
                    nxt = paid[(paid["DATE"] == r["DATE"]) & (paid.index > i)]
                    per = nxt["PERIOD"].iloc[0] if len(nxt) else _period_month(r["DATE"])
                    if pd.notna(per) and fy0 <= per <= fy_end:
                        in_ = [a + b for a, b in zip(in_, amt)]
                elif i in paid.index and pd.notna(r["PERIOD"]) and fy0 <= r["PERIOD"] <= fy_end:
                    paid_ = [a + b for a, b in zip(paid_, amt)]
            out[key + "_in"] = [round(v, 2) + 0.0 for v in in_]
            out[key + "_paid"] = [round(v, 2) + 0.0 for v in paid_]
        last = d[d["DATE"] <= fy_end]
        out["cash_cl"] = [round(float(last[tb + "_" + h].iloc[-1]), 2) if len(last) else 0.0 for h in H]
        calc = [out["cash_op"][k] + out["tcs_cur"][k] + out["tcs_prev"][k] + out["cash_paid"][k] + out["cash_dep"][k]
                + out["cash_fee"][k] + out["cash_int"][k] + out["cash_vol"][k] + out["cash_inter"][k] for k in range(3)]
        if any(abs(a - b) > 1 for a, b in zip(calc, out["cash_cl"])):
            log("Cash ledger: worked closing %s differs from the ledger balance on 31 March %s"
                % (["%.2f" % v for v in calc], ["%.2f" % v for v in out["cash_cl"]]))
    log("Cash & Credit Ledger read: credit ledger op. bal %s, cash ledger op. bal %s"
        % (out.get("itc_op"), out.get("cash_op")))
    return out


def load_itc_comparison(path, log):
    """Portal report 'Tax liability and ITC comparison': year totals of the sheet 'Tax liability'
    (GSTR-3B liability, GSTR-1 liability) for IGST / CGST / SGST."""
    if not path:
        return None
    src = ExcelSource(path, "ITC comparison")
    raw = src.raw("Tax liability")
    hr = None
    for i in range(min(30, len(raw))):
        if norm(raw.iat[i, 0]) == "TAX PERIOD":
            hr = i
            break
    if hr is None:
        raise InputError("ITC comparison: 'Tax Period' header not found in sheet 'Tax liability'")
    c3b = c1 = None
    for j, v in enumerate(raw.iloc[hr].tolist()):
        t = norm(v)
        if t.startswith("TAX LIABILITY DECLARED IN GSTR-3B") and c3b is None:
            c3b = j
        elif t.startswith("TAX LIABILITY DECLARED IN GSTR-1") and c1 is None:
            c1 = j
    if c3b is None or c1 is None:
        raise InputError("ITC comparison: GSTR-3B / GSTR-1 liability columns not found")
    tot = None
    for i in range(hr + 1, len(raw)):
        if norm(raw.iat[i, 0]) == "TOTAL":
            tot = i
            break
    if tot is None:
        raise InputError("ITC comparison: 'Total' row not found")
    num = lambda v: float(pd.to_numeric(pd.Series([v]), errors="coerce").fillna(0).iloc[0])
    out = {"g3b": [num(raw.iat[tot, c3b + k]) for k in range(3)],
           "g1": [num(raw.iat[tot, c1 + k]) for k in range(3)]}
    log("ITC comparison read: GSTR-3B liability %s, GSTR-1 liability %s"
        % (["{:,.2f}".format(x) for x in out["g3b"]], ["{:,.2f}".format(x) for x in out["g1"]]))
    return out


def empty_import():
    """Used when no import journal is given (import is optional)."""
    cols = ["GSTIN", "PARTY", "INV_NO", "DATE", "TAXABLE", "IGST", "CGST", "SGST", "INV_VALUE", "VTYPE", "DUTY"]
    t = pd.DataFrame({c: pd.Series(dtype="float64" if c in AMT + ["INV_VALUE", "DUTY"] else "object")
                      for c in cols})
    return t, pd.DataFrame(), []


def load_books_import(path, log):
    """Returns (bills with IGST, full journal table, original header texts)."""
    if not path:
        log("Import journal not given - import sheets left blank")
        return empty_import()
    src = ExcelSource(path, "Import journal")
    raw = src.first_sheet_raw()
    df = table_from_raw(raw, ["VOUCHER", "PARTICULARS"], "Import journal")
    if df.empty:
        log("Import journal is empty")
        return empty_import()
    full = df.loc[:, [c for c in df.columns if df[c].notna().any()]]
    heads = list(full.columns)
    for i in range(min(30, len(raw))):                      # original header text (not upper case)
        hs, seen = [], {}
        for v in raw.iloc[i].tolist():
            h = norm(v) or "COL"
            seen[h] = seen.get(h, 0) + 1
            hs.append(h if seen[h] == 1 else "%s_%d" % (h, seen[h]))
        if hs == list(df.columns):
            orig = dict(zip(hs, raw.iloc[i].tolist()))
            heads = [None if pd.isna(orig[c]) else str(orig[c]).strip() for c in full.columns]
            break
    t = pick(df, {"DATE": ["DATE"], "PARTY": ["PARTICULARS"], "VTYPE": ["VOUCHER TYPE"],
                  "INV_NO": ["VOUCHER NO.", "VOUCHER NO"], "GSTIN": ["GSTIN/UIN", "GSTIN"],
                  "INV_VALUE": ["GROSS TOTAL"], "DUTY": ["CUSTOM DUTY"],
                  "IGST": ["INTEGRATED TAX", "IGST"]}, "Import journal", required=("IGST",))
    t["DUTY"] = to_num(t["DUTY"])
    t["TAXABLE"] = 0.0
    t["CGST"] = 0.0
    t["SGST"] = 0.0
    t = finish(t)
    t = t[t["IGST"] != 0].reset_index(drop=True)
    log("Import journal read: %d bills, IGST %.2f" % (len(t), t["IGST"].sum()))
    return t, full.reset_index(drop=True), heads


# ---------------------------------------------------------------------------
# 6. Matching
# ---------------------------------------------------------------------------
def pair_sorted(a_idx, a_amt, b_idx, b_amt, tol=TOLERANCE):
    """Sort both lists A to Z and pair equal amounts (or paise-only difference)."""
    A = sorted(zip(a_amt, a_idx))
    B = sorted(zip(b_amt, b_idx))
    i = j = 0
    pairs = []
    while i < len(A) and j < len(B):
        d = A[i][0] - B[j][0]
        if abs(d) < tol:
            pairs.append((A[i][1], B[j][1]))
            i += 1
            j += 1
        elif d < 0:
            i += 1
        else:
            j += 1
    return pairs


def same_amounts(pr, br, tol=TOLERANCE):
    return all(abs(pr[c] - br[c]) < tol for c in AMT)      # invoice value not compared


def _same_day(a, b):
    return pd.notna(a) and pd.notna(b) and a == b


def pair_best(portal, pi, books, bi, field, check=None, tol=TOLERANCE):
    """Pair bills with the same amount in `field` (A to Z, invoice number not required).
    When several bills have the same amount, the closest one is chosen:
    same invoice no. first, then same date, then nearest date."""
    B = sorted((books.at[i, field], i) for i in bi)
    amts = [x[0] for x in B]
    cand = {}
    for a in pi:
        v = portal.at[a, field]
        lo, hi = bisect.bisect_left(amts, v - tol), bisect.bisect_right(amts, v + tol)
        cs = [b for _, b in B[lo:hi] if check is None or check(portal.loc[a], books.loc[b])]
        if cs:
            cand[a] = cs
    used, pairs = set(), []
    norm_no = lambda x: re.sub(r"[^A-Z0-9]", "", str(x).upper())
    for tier in (1, 2, 3):
        for a in sorted(cand, key=lambda i: portal.at[i, field]):
            if a in {x for x, _ in pairs}:
                continue
            pa_no, pa_d = norm_no(portal.at[a, "INV_NO"]), portal.at[a, "DATE"]
            best, best_gap = None, None
            for b in cand[a]:
                if b in used:
                    continue
                if tier == 1 and not (pa_no and norm_no(books.at[b, "INV_NO"]) == pa_no):
                    continue
                if tier == 2 and not _same_day(pa_d, books.at[b, "DATE"]):
                    continue
                bd = books.at[b, "DATE"]
                gap = abs((pa_d - bd).days) if pd.notna(pa_d) and pd.notna(bd) else 10 ** 6
                if best is None or gap < best_gap:
                    best, best_gap = b, gap
            if best is not None:
                used.add(best)
                pairs.append((a, best))
    return pairs


def pair_exact(portal, pi, books, bi, tol=TOLERANCE):
    """Bills whose taxable, IGST, CGST and SGST all agree (invoice value not used:
    books often add reimbursements / round off to it)."""
    return pair_best(portal, pi, books, bi, "TAXABLE", lambda p, b: same_amounts(p, b, tol), tol)


def tax_class(row):
    """I = IGST (inter-state), L = CGST+SGST (intra-state), M = both, N = no tax.
    A different rate shows up as a tax amount difference in the next check."""
    igst = abs(row["IGST"]) > 0
    local = abs(row["CGST"]) + abs(row["SGST"]) > 0
    return "I" if igst and not local else ("L" if local and not igst else ("M" if igst else "N"))


def match(portal, books):
    """Returns (portal_status, books_status, pairs) – pairs = list of (p_idx, b_idx, status)."""
    p_st = pd.Series(ST_NOT_BOOKS, index=portal.index, dtype=object)
    b_st = pd.Series(ST_NOT_PORTAL, index=books.index, dtype=object)
    pairs = []
    if portal.empty and books.empty:
        return p_st, b_st, pairs
    portal = portal.assign(_TOT=portal[AMT].sum(axis=1).round(2))    # taxable + GST
    books = books.assign(_TOT=books[AMT].sum(axis=1).round(2))

    # Step 1: GSTIN totals
    pt = portal.groupby("GSTIN")[AMT + ["INV_VALUE"]].sum()
    bt = books.groupby("GSTIN")[AMT + ["INV_VALUE"]].sum()
    both = pt.index.intersection(bt.index)
    ok = [g for g in both if g and (pt.loc[g] - bt.loc[g]).abs().max() < TOLERANCE]
    p_st[portal["GSTIN"].isin(ok)] = ST_OK
    b_st[books["GSTIN"].isin(ok)] = ST_OK

    p_free = set(portal.index[~portal["GSTIN"].isin(ok)])
    b_free = set(books.index[~books["GSTIN"].isin(ok)])

    # Step 2: inside each GSTIN (invoice number never checked)
    #   2a: same taxable, same GST and same invoice value -> Matched
    #   2b: rest paired by invoice value, then taxable, then taxable+GST; checked in step 5
    found = []
    for g in set(portal.loc[list(p_free), "GSTIN"]) & set(books.loc[list(b_free), "GSTIN"]):
        if not g:
            continue
        pi = [i for i in p_free if portal.at[i, "GSTIN"] == g]
        bi = [i for i in b_free if books.at[i, "GSTIN"] == g]
        for a, b in pair_exact(portal, pi, books, bi):
            found.append((a, b, None))
            p_free.discard(a)
            b_free.discard(b)
        pi = [i for i in pi if i in p_free]
        bi = [i for i in bi if i in b_free]
        for fld in ("INV_VALUE", "TAXABLE", "_TOT"):     # 2b: same invoice value / taxable / total
            pi = [i for i in pi if i in p_free]
            bi = [i for i in bi if i in b_free]
            for a, b in pair_best(portal, pi, books, bi, fld):
                found.append((a, b, None))
                p_free.discard(a)
                b_free.discard(b)

    # Step 3: party name / same PAN, other GSTIN
    if p_free and b_free:
        b_keys = {i: (name_key(books.at[i, "PARTY"]), pan_of(books.at[i, "GSTIN"])) for i in b_free}
        b_sorted = sorted((books.at[i, "TAXABLE"], i) for i in b_free)
        b_amts = [x[0] for x in b_sorted]
        for a in sorted(p_free, key=lambda i: portal.at[i, "TAXABLE"]):
            pk, ppan = name_key(portal.at[a, "PARTY"]), pan_of(portal.at[a, "GSTIN"])
            pv = portal.at[a, "TAXABLE"]
            best = None
            lo = bisect.bisect_left(b_amts, pv - TOLERANCE)
            hi = bisect.bisect_right(b_amts, pv + TOLERANCE)
            for _, b in b_sorted[lo:hi]:
                if b not in b_free or abs(books.at[b, "TAXABLE"] - pv) >= TOLERANCE:
                    continue
                if books.at[b, "GSTIN"] == portal.at[a, "GSTIN"]:
                    continue
                if not same_amounts(portal.loc[a], books.loc[b]):   # taxable + GST must be the same
                    continue
                bk, bpan = b_keys[b]
                same_pan = ppan and ppan == bpan
                sim = difflib.SequenceMatcher(None, pk, bk).ratio() if pk and bk else 0
                if same_pan or sim >= NAME_MATCH or (pk and bk and (pk in bk or bk in pk)):
                    best = b
                    break
            if best is not None:
                found.append((a, best, ST_GSTIN))
                p_free.discard(a)
                b_free.discard(best)

    # Step 5: final check on every pair
    for a, b, st in found:
        if st is None:
            pr, br = portal.loc[a], books.loc[b]
            if tax_class(pr) != tax_class(br):
                st = ST_CLASS
            elif max(abs(pr[c] - br[c]) for c in AMT) >= TOLERANCE:
                st = ST_AMT
            elif abs(pr["INV_VALUE"] - br["INV_VALUE"]) >= TOLERANCE:
                st = ST_INV
            else:
                st = ST_OK
        p_st[a] = st
        b_st[b] = st
        pairs.append((a, b, st))
    # Step 4: whatever is left keeps "not in books" / "not in portal"
    return p_st, b_st, pairs


# ---------------------------------------------------------------------------
# 7. Excel writer - same look as the Reco-GJ 2025-26 file
#    (Aptos Narrow 11, accounting number format, plain headers, Excel tables
#     with a total row, colour legend next to each matching table)
# ---------------------------------------------------------------------------
FN = "Aptos Narrow"
ACC = '_ * #,##0.00_ ;_ * \\-#,##0.00_ ;_ * "-"??_ ;_ @_ '
DATE_FMT = "mm-dd-yy"
RED_C = "FF0000"


def F(bold=False, color="000000", name=FN, size=11, italic=False):
    return Font(name=name, size=size, bold=bold, italic=italic, color=color)


def fill(rgb):
    return PatternFill("solid", fgColor=rgb)


PLAIN, BOLD, RED_F, RED_BOLD = F(), F(True), F(color=RED_C), F(True, RED_C)
F_YELLOW = fill("FFFF00")
C_NOT, C_PARTY, C_AMT, C_TAX = "D9F2D0", "CAEEFB", "FBE3D6", "F2CFEE"
STATUS_FILL = {ST_NOT_BOOKS: fill(C_NOT), ST_NOT_PORTAL: fill(C_NOT), ST_GSTIN: fill(C_PARTY),
               ST_AMT: fill(C_AMT), ST_CLASS: fill(C_TAX), ST_INV: fill(C_AMT)}
LEGEND = [(C_PARTY, "bill available in account as well as portal but party name & GSTIN is different"),
          (C_NOT, "bill not available"),
          (C_AMT, "bill available in account as well as portal but amount mismatch"),
          (C_TAX, "bill available in account as well as portal but only GST tax amount mismatch")]
CENTER = Alignment(horizontal="center")
AMT_FIELDS = ("TAXABLE", "IGST", "CGST", "SGST", "INV_VALUE")

# Column layouts (header text, field) exactly as in the Reco file
P_SALE = [("GSTIN", "GSTIN"), ("Party Name", "PARTY"), ("Invoice No", "INV_NO"), ("Invoice Date", "DATE"),
          ("Tax. Val", "TAXABLE"), ("IGST", "IGST"), ("CGST", "CGST"), ("SGST", "SGST"),
          ("Invoice Val", "INV_VALUE")]
P_CN = [("GSTIN", "GSTIN"), ("Party Name", "PARTY"), ("Invoice No", "REF_INV"), ("Note No", "INV_NO"),
        ("Tax. Val", "TAXABLE"), ("IGST", "IGST"), ("CGST", "CGST"), ("SGST", "SGST"),
        ("Invoice Value", "INV_VALUE"), ("Type of Note", "NOTE_TYPE")]
P_2A = [("GSTIN", "GSTIN"), ("Party Name", "PARTY"), ("Voucher No.", "INV_NO"), ("Invoice Date", "DATE"),
        ("Tax. Val", "TAXABLE"), ("IGST", "IGST"), ("CGST", "CGST"), ("SGST", "SGST"),
        ("Invoice Value", "INV_VALUE"), ("Return", "RETURN")]
P_CN2A = [("GSTIN", "GSTIN"), ("Party Name", "PARTY"), ("Invoice No", "INV_NO"), ("Invoice Date", "DATE"),
          ("Tax. Val", "TAXABLE"), ("IGST", "IGST"), ("CGST", "CGST"), ("SGST", "SGST"),
          ("Invoice Value", "INV_VALUE"), ("Return", "RETURN")]
B_B2B = [("GSTIN/UIN", "GSTIN"), ("Particulars", "PARTY"), ("Voucher No.", "INV_NO"), ("Date", "DATE"),
         ("Tax. Value", "TAXABLE"), ("IGST", "IGST"), ("CGST", "CGST"), ("SGST", "SGST"),
         ("Inv. Value", "INV_VALUE")]
B_CN = [("Date", "DATE"), ("Particulars", "PARTY"), ("Voucher No.", "INV_NO"), ("GSTIN/UIN", "GSTIN"),
        ("Tax. Value", "TAXABLE"), ("IGST", "IGST"), ("CGST", "CGST"), ("SGST", "SGST"),
        ("Inv. Value", "INV_VALUE")]
B_B2CS = [("Date", "DATE"), ("Particulars", "PARTY"), ("Voucher Type", "VTYPE"), ("Voucher No.", "INV_NO"),
          ("GSTIN/UIN", "GSTIN"), ("Tax. Value", "TAXABLE"), ("IGST", "IGST"), ("CGST", "CGST"),
          ("SGST", "SGST"), ("Inv. Value", "INV_VALUE")]
B_ITC = [("GSTIN/UIN", "GSTIN"), ("Party Name", "PARTY"), ("Voucher No.", "INV_NO"), ("Date", "DATE"),
         ("Tax.Value", "TAXABLE"), ("IGST", "IGST"), ("CGST", "CGST"), ("SGST", "SGST"),
         ("Inv. Value", "INV_VALUE")]
B_CNITC = [("GSTIN/UIN", "GSTIN"), ("Particulars", "PARTY"), ("Voucher No.", "INV_NO"), ("Date", "DATE"),
           ("Tax.Value", "TAXABLE"), ("IGST", "IGST"), ("CGST", "CGST"), ("SGST", "SGST"),
           ("Inv. Value", "INV_VALUE")]

WIDTHS = {
    "B2B_Sale_1": {"A": 18.9, "B": 61.1, "C": 12.4, "D": 11.4, "E": 15.4, "F": 11.4, "G": 14.4, "H": 14.4, "I": 16.9},
    "Reco_B2B_Sale": {"A": 18.9, "B": 15.4, "C": 11.9, "D": 14.4, "E": 14.4, "F": 9.1, "G": 18.9, "H": 17.1, "I": 12.1, "J": 14.4, "K": 14.4, "L": 9.1, "M": 15.0, "N": 9.4, "O": 13.4, "P": 13.4, "Q": 9.4, "R": 9.1, "S": 9.1, "T": 9.1, "U": 9.1},
    "Sale_B2B_Acc": {"A": 18.9, "B": 24.4, "C": 12.4, "D": 10.4, "E": 15.4, "F": 11.4, "G": 14.4, "H": 14.4, "I": 16.9, "J": 8.9, "K": 12.1, "L": 12.1, "M": 11.9},
    "CN_B2B_1": {"A": 18.4, "B": 51.1, "C": 14.9, "D": 10.4, "E": 14.4, "F": 10.0, "G": 12.4, "H": 12.4, "I": 15.4, "J": 12.4, "K": 14.1, "L": 13.1},
    "Reco_CN_B2B": {"A": 18.4, "B": 15.4, "C": 12.0, "D": 12.9, "E": 12.4, "F": 9.1, "G": 18.1, "H": 17.0, "I": 12.0, "J": 12.9, "K": 12.4, "L": 9.1, "M": 12.4, "N": 9.4, "O": 11.4, "P": 11.4, "Q": 9.4, "R": 9.1, "S": 9.1, "T": 9.1, "U": 9.1},
    "CN B2B_Sale_Acc": {"A": 10.4, "B": 24.4, "C": 14.9, "D": 18.4, "E": 14.4, "F": 10.0, "G": 12.4, "H": 12.4, "I": 14.4, "J": 12.1, "K": 12.1, "L": 12.1, "M": 11.9},
    "B2CS_GSTR 1": {"A": 30.1, "B": 24.4, "C": 15.0, "D": 14.4, "E": 12.4, "F": 11.4, "G": 11.4, "H": 9.1, "I": 9.1, "J": 9.1, "K": 9.1},
    "B2Cs_Sale_Acc": {"A": 10.4, "B": 29.1, "C": 12.4, "D": 18.1, "E": 17.4, "F": 14.4, "G": 14.4, "H": 11.4, "I": 11.4, "J": 14.4, "K": 14.4, "L": 11.9, "M": 12.1, "N": 12.1, "O": 12.1, "P": 11.9},
    "CN B2Cs_Sale_Acc": {"A": 10.4, "B": 13.0, "C": 15.0, "D": 14.1, "E": 12.4, "F": 14.4, "G": 12.4, "H": 10.0, "I": 10.0, "J": 14.4},
    "2A": {"A": 18.4, "B": 58.4, "C": 18.4, "D": 14.0, "E": 15.4, "F": 14.4, "G": 14.4, "H": 14.4, "I": 16.0, "J": 16.0, "K": 16.0, "L": 16.0, "M": 16.0},
    "Reco_ITC": {"A": 18.1, "B": 15.4, "C": 14.4, "D": 14.4, "E": 14.4, "F": 0.4, "G": 18.0, "H": 16.4, "I": 14.4, "J": 14.4, "K": 14.4, "L": 0.4, "M": 14.4, "N": 12.4, "O": 12.4, "P": 12.4, "Q": 9.4, "R": 9.1, "S": 9.1, "T": 9.1, "U": 9.1},
    "ITC": {"A": 18.0, "B": 37.4, "C": 11.9, "D": 10.4, "E": 15.4, "F": 14.4, "G": 14.4, "H": 14.4, "I": 15.4},
    "CN_2A": {"A": 17.9, "B": 31.9, "C": 18.1, "D": 14.0, "E": 13.4, "F": 12.4, "G": 10.4, "H": 10.4, "I": 16.0},
    "Reco_CN ITC": {"A": 17.9, "B": 14.4, "C": 11.9, "D": 12.4, "E": 12.4, "F": 0.4, "G": 17.9, "H": 16.4, "I": 11.9, "J": 12.4, "K": 12.4, "L": 0.4, "M": 10.4, "N": 9.1, "O": 9.4, "P": 9.4, "Q": 9.1, "R": 9.1, "S": 9.1, "T": 9.1},
    "CN ITC": {"A": 17.9, "B": 35.1, "C": 11.9, "D": 10.4, "E": 12.4, "F": 11.4, "G": 10.0, "H": 10.0, "I": 12.4, "J": 11.9},
    "GSTR 3B": {"A": 23.4, "B": 16.9, "C": 15.0, "D": 15.4, "E": 15.4, "F": 0.4, "G": 19.4, "H": 21.4, "I": 16.4, "J": 15.0, "K": 9.1, "L": 15.0, "M": 15.4, "N": 15.4, "O": 14.4, "P": 14.4, "Q": 9.1, "R": 9.1, "S": 9.1, "T": 9.1},
    "Query": {"A": 18.0, "B": 40.0, "C": 12.4, "D": 13.4, "E": 12.4, "F": 12.4, "G": 11.4, "H": 11.4, "I": 14.4, "J": 31.0},
    "TCS": {"A": 17.4, "B": 39.4, "C": 7.4, "D": 14.4, "E": 14.4, "F": 14.4, "G": 14.4, "I": 11.4, "K": 14.4, "L": 13.4, "M": 14.4, "N": 11.4},
    "Reco_TCS": {"A": 39.4, "B": 14.4, "C": 0.9, "D": 24.4, "E": 16.9, "F": 11.4, "G": 21.0, "H": 15.4, "I": 14.4, "J": 0.4, "K": 13.4, "L": 14.4, "M": 9.1, "N": 9.1, "O": 20.4, "P": 14.4, "Q": 9.1, "R": 9.1, "S": 9.1, "T": 9.1},
    "Import_Acc": {"A": 9.4, "B": 27.4, "C": 7.4, "D": 7.4, "E": 17.4, "F": 5.4, "G": 13.1, "H": 15.1, "I": 15.1, "J": 12.0, "K": 13.1, "L": 15.1, "M": 13.1, "N": 8.0, "O": 10.4},
    "Import_2A": {"A": 7.1, "B": 5.4, "C": 14.4, "D": 14.4, "E": 5.4, "F": 5.4, "I": 11.4, "J": 12.4},
}


def L(c):
    return get_column_letter(c)


def cv(v):
    """Excel-safe value: NaN/NaT -> empty, numpy -> python."""
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        try:
            return v.item()
        except Exception:
            return v
    return v


def ref(sheet, cell):
    return "'%s'!%s" % (sheet, cell)


class Writer:
    SHEETS = ["B2B_Sale_1", "Reco_B2B_Sale", "Sale_B2B_Acc", "CN_B2B_1", "Reco_CN_B2B",
              "CN B2B_Sale_Acc", "B2CS_GSTR 1", "B2Cs_Sale_Acc", "CN B2Cs_Sale_Acc", "2A",
              "Reco_ITC", "ITC", "CN_2A", "Reco_CN ITC", "CN ITC", "GSTR 3B", "Query",
              "TCS", "Reco_TCS", "Import_Acc", "Import_2A"]

    def __init__(self, ctx):
        self.c = ctx
        self.wb = Workbook()
        self._default_font()
        self.wb.remove(self.wb.active)
        self.sheets = list(self.SHEETS)
        self.ws = {n: self.wb.create_sheet(n) for n in self.sheets}
        self.refs = {}

    def _default_font(self):
        """Workbook base font = Aptos Narrow 11 (as in the Reco file)."""
        try:
            from openpyxl.utils.indexed_list import IndexedList
            base = Font(name=FN, sz=11, family=2, color="000000")
            self.wb._fonts = IndexedList([base])
            for st in self.wb._named_styles:
                if st.name == "Normal":
                    st.font = base
        except Exception:
            pass

    # ---- generic helpers
    def put(self, ws, r, c, v=None, fmt=None, font=None, fill_=None, align=None, border=None):
        cell = ws.cell(row=r, column=c, value=cv(v))
        cell.font = font or PLAIN
        if fmt:
            cell.number_format = fmt
        if fill_ is not None:
            cell.fill = fill_
        if align is not None:
            cell.alignment = align
        if border is not None:
            cell.border = border
        return cell

    def yellow(self, ws, cell, value=None):
        c = ws[cell]
        c.value = value
        c.fill = F_YELLOW
        c.font = PLAIN
        c.number_format = ACC

    def widths(self, ws):
        for col, w in WIDTHS.get(ws.title, {}).items():
            ws.column_dimensions[col].width = w

    def add_table(self, ws, tname, heads, last, sum_cols):
        from openpyxl.worksheet.table import Table, TableStyleInfo, TableColumn
        from openpyxl.worksheet.filters import AutoFilter
        end = L(len(heads))
        t = Table(displayName=tname, name=tname, ref="A1:%s%d" % (end, last + 1), totalsRowCount=1)
        t.tableStyleInfo = TableStyleInfo(showFirstColumn=False, showLastColumn=False,
                                          showRowStripes=True, showColumnStripes=False)
        t.autoFilter = AutoFilter(ref="A1:%s%d" % (end, last))
        t.tableColumns = [TableColumn(id=i + 1, name=h, totalsRowFunction="sum" if (i + 1) in sum_cols else None)
                          for i, h in enumerate(heads)]
        ws.add_table(t)

    def data_sheet(self, name, tname, df, status, layout, legend=True, key=None):
        """Excel table with a total row; rows coloured by matching result; legend at the side."""
        ws = self.ws[name]
        heads = [h for h, _ in layout]
        col = {f: L(i) for i, (_, f) in enumerate(layout, start=1)}
        for ci, h in enumerate(heads, start=1):
            self.put(ws, 1, ci, h)
        r = 2
        for idx, row in df.iterrows():
            st = status[idx] if status is not None and idx in status.index else None
            fl = STATUS_FILL.get(st)
            for ci, (_, f) in enumerate(layout, start=1):
                v = row.get(f)
                fmt = DATE_FMT if f == "DATE" else (ACC if f in AMT_FIELDS else None)
                self.put(ws, r, ci, v, fmt, fill_=fl)
            r += 1
        if r == 2:                       # a table needs one data row
            r = 3
        last, tot = r - 1, r
        sums = []
        for ci, (h, f) in enumerate(layout, start=1):
            if f in AMT_FIELDS:
                self.put(ws, tot, ci, "=SUBTOTAL(109,%s[%s])" % (tname, h), ACC, BOLD)
                sums.append(ci)
        self.add_table(ws, tname, heads, last, sums)
        if legend:
            lc = len(heads) + 2
            for i, (rgb, text) in enumerate(LEGEND, start=1):
                ws.cell(row=i, column=lc).fill = fill(rgb)
                self.put(ws, i, lc + 1, text)
        self.widths(ws)
        return {"first": 2, "last": last, "total": tot, "name": name, "table": tname, "col": col, "key": key,
                "head": dict((f, h) for h, f in layout)}

    def gj_blocks(self, info, platforms):
        """Below a books table: per platform <state> / Other than <state> / Total (IGST = 0 -> own state)."""
        ws = self.ws[info["name"]]
        st = self.c["state"]
        f, l, col = info["first"], info["last"], info["col"]
        rng = lambda c: "$%s$%d:$%s$%d" % (c, f, c, l)
        amt = [col[k] for k in ("TAXABLE", "IGST", "CGST", "SGST")]
        lab_c = get_column_letter(openpyxl_col(amt[0]) - 1)
        lab_i = openpyxl_col(lab_c)
        r = info["total"] + 3
        out = {}
        blocks = [(p, '"%s"' % str(p).replace('"', '""')) for p in platforms] or [("Total", None)]
        platforms = [p for p, _ in blocks if _ is not None]
        for pname, crit in blocks:
            self.put(ws, r, 2, pname)
            for k, lab, cond in ((0, st, '"=0"'), (1, "Other than " + st, '"<>0"')):
                self.put(ws, r + k, lab_i, lab)
                for ci, c in enumerate(amt):
                    if crit:
                        fml = "=SUMIFS(%s,%s,%s,%s,%s)" % (rng(c), rng(col["PARTY"]), crit, rng(col["IGST"]), cond)
                    else:
                        fml = "=SUMIFS(%s,%s,%s)" % (rng(c), rng(col["IGST"]), cond)
                    self.put(ws, r + k, lab_i + 1 + ci, fml, ACC)
            self.put(ws, r + 2, lab_i, "Total")
            for ci, c in enumerate(amt):
                self.put(ws, r + 2, lab_i + 1 + ci, "=SUM(%s%d:%s%d)" % (c, r, c, r + 1), ACC)
            out[pname] = {"gj": r, "other": r + 1, "total": r + 2}
            r += 4
        if platforms:
            self.put(ws, r + 1, 2, "Total")
            for k, lab in ((0, st), (1, "Other than " + st)):
                self.put(ws, r + k, lab_i, lab)
                for ci, c in enumerate(amt):
                    fml = "=" + "+".join("%s%d" % (c, out[p]["gj"] + k) for p, _ in blocks)
                    self.put(ws, r + k, lab_i + 1 + ci, fml, ACC)
            self.put(ws, r + 2, lab_i, "Total")
            for ci, c in enumerate(amt):
                self.put(ws, r + 2, lab_i + 1 + ci, "=SUM(%s%d:%s%d)" % (c, r, c, r + 1), ACC)
            out["Total"] = {"gj": r, "other": r + 1, "total": r + 2}
        out["_amt"] = amt
        return out

    def reco_sheet(self, name, titles, p_info, b_info, gstins):
        """Three blocks: As per Portal | As per Account | Difference."""
        ws = self.ws[name]
        for c, rng_, t in zip(("A1", "G1", "M1"), ("A1:E1", "G1:K1", "M1:Q1"), titles):
            ws[c] = t
            ws[c].font, ws[c].alignment, ws[c].number_format = BOLD, CENTER, ACC
            ws.merge_cells(rng_)              # heading centred over its block, as in the original Reco
        for i, h in enumerate(["GSTIN", "Tax. Val", "IGST", "CGST", "SGST"]):
            self.put(ws, 3, 1 + i, h, font=BOLD)
            self.put(ws, 3, 7 + i, h, font=BOLD)
        for i, h in enumerate(["Tax. Val.", "IGST", "CGST", "SGST", "GSTIN"]):
            self.put(ws, 3, 13 + i, h, font=F(True, name="Arial", size=10), align=CENTER)
        ps, bs = p_info["name"], b_info["name"]
        prng = lambda c: "'%s'!$%s$%d:$%s$%d" % (ps, c, p_info["first"], c, p_info["last"])
        brng = lambda c: "'%s'!$%s$%d:$%s$%d" % (bs, c, b_info["first"], c, b_info["last"])
        pc = [p_info["col"][k] for k in ("TAXABLE", "IGST", "CGST", "SGST")]
        bc = [b_info["col"][k] for k in ("TAXABLE", "IGST", "CGST", "SGST")]
        p_g, b_g = gstins
        n = max(len(p_g), len(b_g))
        end = max(4 + n - 1, 4)
        for i in range(n):
            r = 4 + i
            if i < len(p_g):
                self.put(ws, r, 1, p_g[i], ACC)
                for k, c in enumerate(pc):
                    self.put(ws, r, 2 + k, "=SUMIF(%s,$A%d,%s)" % (prng(p_info["col"]["GSTIN"]), r, prng(c)), ACC)
                for k in range(4):
                    self.put(ws, r, 13 + k, "=+%s%d-IFERROR(VLOOKUP($A%d,$G$3:$K$%d,%d,FALSE),0)"
                             % (L(2 + k), r, r, end, 2 + k), ACC)
            if i < len(b_g):
                self.put(ws, r, 7, b_g[i], ACC)
                for k, c in enumerate(bc):
                    self.put(ws, r, 8 + k, "=SUMIF(%s,$G%d,%s)" % (brng(b_info["col"]["GSTIN"]), r, brng(c)), ACC)
                self.put(ws, r, 17, '=IFERROR(VLOOKUP($G%d,$A$4:$E$%d,1,FALSE),"#N/A")' % (r, end), ACC)
        tr = end + 1
        self.put(ws, tr, 1, "Grand Total", ACC, BOLD)
        self.put(ws, tr, 7, "Grand Total", ACC, BOLD)
        for c in (2, 3, 4, 5, 8, 9, 10, 11, 13, 14, 15, 16):
            self.put(ws, tr, c, "=SUM(%s4:%s%d)" % (L(c), L(c), end), ACC, BOLD)
        self.widths(ws)
        return tr

    # ---- build everything
    def build(self):
        c = self.c
        # ---------------- sales B2B
        pb, bb, _ = c["m_b2b"]
        i_pb = self.data_sheet("B2B_Sale_1", "B2B_Sale_1", c["p_b2b"], pb, P_SALE, key="p_b2b")
        i_bb = self.data_sheet("Sale_B2B_Acc", "B2B_Sale_Acc_1", c["b_b2b"], bb, B_B2B, key="b_b2b")
        r_b2b = self.reco_sheet("Reco_B2B_Sale", ("As Per Portal : B2B Sale", "As Per Account : B2B Sales",
                                                  "Diff. : B2B Sale"), i_pb, i_bb, c["g_b2b"])
        gj_b2b = self.gj_blocks(i_bb, [])["Total"]

        pc, bc, _ = c["m_cn"]
        i_pc = self.data_sheet("CN_B2B_1", "CN_B2B_1", c["p_cn"], pc, P_CN, key="p_cn")
        i_bc = self.data_sheet("CN B2B_Sale_Acc", "CN_B2B_Sale_Acc", c["b_cn"], bc, B_CN, key="b_cn")
        r_cn = self.reco_sheet("Reco_CN_B2B", ("As Per Portal : CN B2B Sale", "As Per Account : CN B2B Sales",
                                               "Diff. : CN B2B Sale"), i_pc, i_bc, c["g_cn"])
        gj_cn = self.gj_blocks(i_bc, [])["Total"]

        # ---------------- B2CS books
        i_bcs = self.data_sheet("B2Cs_Sale_Acc", "B2Cs_Sale_Acc", c["b_b2cs"], None, B_B2CS, legend=False, key="b_b2cs")
        plats = sorted(c["b_b2cs"]["PARTY"].dropna().astype(str).unique().tolist())
        gj_bcs = self.gj_blocks(i_bcs, plats)
        i_bccs = self.data_sheet("CN B2Cs_Sale_Acc", "CN_B2Cs_Sale_Acc", c["b_cn_b2cs"], None, B_B2CS, legend=False, key="b_cn_b2cs")
        plats_cn = sorted(c["b_cn_b2cs"]["PARTY"].dropna().astype(str).unique().tolist())
        gj_bccs = self.gj_blocks(i_bccs, plats_cn)

        # ---------------- ITC
        pi, bi, _ = c["m_itc"]
        i_pi = self.data_sheet("2A", "_2A", c["p_itc"], pi, P_2A, key="p_itc")
        i_bi = self.data_sheet("ITC", "ITC_2", c["b_itc"], bi, B_ITC, key="b_itc")
        r_itc = self.reco_sheet("Reco_ITC", ("As Per Portal : ITC", "As Per Account : ITC", "Difference : ITC"),
                                i_pi, i_bi, c["g_itc"])
        pci, bci, _ = c["m_cnitc"]
        i_pci = self.data_sheet("CN_2A", "CN_2A", c["p_cnitc"], pci, P_CN2A, key="p_cnitc")
        i_bci = self.data_sheet("CN ITC", "CN_ITC", c["b_cnitc"], bci, B_CNITC, key="b_cnitc")
        r_cnitc = self.reco_sheet("Reco_CN ITC", ("As Per Portal : ITC CN", "As Per Account : ITC CN",
                                                  "Difference : ITC CN"), i_pci, i_bci, c["g_cnitc"])

        self.info = {"bb": i_bb, "bc": i_bc, "bcs": i_bcs, "bccs": i_bccs, "pi": i_pi, "pci": i_pci}
        tcs = c["tcs"]
        self.refs["tcs_keys"] = set(platform_key(n) for n in tcs["PARTY"].dropna().astype(str)) \
            if not tcs.empty else set()
        # ---------------- Query
        q = self.query_sheet()
        # ---------------- TCS / Reco_TCS
        tcs_tot = self.tcs_sheet((i_bb, gj_b2b), (i_bc, gj_cn), (i_bcs, gj_bcs["Total"]),
                                 (i_bccs, gj_bccs["Total"]))
        self.reco_tcs_sheet(i_bb, i_bc, i_bcs, i_bccs)
        # ---------------- Import
        imp_total = self.import_sheets()
        # ---------------- B2CS portal
        b2cs_refs = self.b2cs_sheet(i_bcs, i_bccs)
        # ---------------- summary
        self.summary(r_b2b, r_cn, r_itc, r_cnitc, q, b2cs_refs, imp_total, tcs_tot)
        self.query_extras(q)
        self.drop_empty()
        self.wb.active = self.wb.sheetnames.index("GSTR 3B")
        return self.wb

    def drop_empty(self):
        """Leave out every sheet that has no data; links to it become 0."""
        c = self.c
        e = lambda k: c[k] is None or len(c[k]) == 0
        imp_raw_empty = c.get("b_import_raw") is None or len(c["b_import_raw"]) == 0
        drop = set()
        for portal, books, ps, bs, rs in (("p_b2b", "b_b2b", "B2B_Sale_1", "Sale_B2B_Acc", "Reco_B2B_Sale"),
                                          ("p_cn", "b_cn", "CN_B2B_1", "CN B2B_Sale_Acc", "Reco_CN_B2B"),
                                          ("p_itc", "b_itc", "2A", "ITC", "Reco_ITC"),
                                          ("p_cnitc", "b_cnitc", "CN_2A", "CN ITC", "Reco_CN ITC")):
            if e(portal):
                drop.add(ps)
            if e(books):
                drop.add(bs)
            if e(portal) and e(books):
                drop.add(rs)
        if e("b_b2cs"):
            drop.add("B2Cs_Sale_Acc")
        if e("b_cn_b2cs"):
            drop.add("CN B2Cs_Sale_Acc")
        if e("p_b2cs") and e("b_b2cs") and e("b_cn_b2cs"):
            drop.add("B2CS_GSTR 1")
        if e("tcs"):
            drop |= {"TCS", "Reco_TCS"}
        if imp_raw_empty:
            drop.add("Import_Acc")
        if imp_raw_empty and e("p_impg"):
            drop.add("Import_2A")
        if not self.refs.get("query_has") and e("tcs"):
            drop.add("Query")
        if not drop:
            return
        pats = [re.compile(r"'%s'!" % re.escape(n)) for n in drop] + \
               [re.compile(r"(?<![\w'.])%s!" % re.escape(n)) for n in drop if " " not in n]
        for ws in self.wb.worksheets:
            if ws.title in drop:
                continue
            for row in ws.iter_rows():
                for cell in row:
                    v = cell.value
                    if isinstance(v, str) and v.startswith("=") and any(p.search(v) for p in pats):
                        cell.value = 0
        for n in drop:
            self.wb.remove(self.ws[n])

    # ---- Query sheet
    def query_sheet(self):
        ws = self.ws["Query"]
        c = self.c
        head = c["client"] if "(%s)" % c["state"] in c["client"].upper() else "%s (%s)" % (c["client"], c["state"])
        self.put(ws, 1, 1, head, ACC, BOLD)
        self.put(ws, 1, 5, "F.Y. " + c["fy"], ACC, BOLD)
        subs = [(ST_NOT_BOOKS, "bill available on portal but not available in account"),
                (ST_NOT_PORTAL, "bill available in account but not available on portal"),
                (ST_GSTIN, "bill available in account as well as portal but GSTIN is mismatch"),
                (ST_AMT, "bill available in account as well as portal but Amount is mismatch"),
                (ST_CLASS, "bill available in account as well as portal but GST tax amount is mismatch"),
                (ST_INV, "bill found in both with only mismatch in invoice value")]
        sections = [("sale", "Sales B2B", c["p_b2b"], c["b_b2b"], c["m_b2b"], P_SALE, B_B2B),
                    ("cn", "Sales CN B2B", c["p_cn"], c["b_cn"], c["m_cn"], P_CN, B_CN),
                    ("itc", "ITC", c["p_itc"], c["b_itc"], c["m_itc"], P_2A, B_ITC),
                    ("cnitc", "CN ITC", c["p_cnitc"], c["b_cnitc"], c["m_cnitc"], P_CN2A, B_CNITC)]
        nxt_text = "bill of this year amended in next year return (F.Y. %s)" % next_fy_label(c["fy"])
        r = 3
        out = {}
        self.refs["q_span"], self.refs["q_next"] = {}, {}
        ikey = lambda side, row: (side, str(row.get("GSTIN") or "").strip().upper() + "|"
                                  + str(row.get("INV_NO") or "").strip().upper())
        for key, label, P, B, (ps, bs, pairs), pl, bl in sections:
            if P.empty and B.empty:
                out[key] = None
                continue
            self.put(ws, r, 1, label, font=BOLD)
            sec_start = r
            r += 2
            blocks = []
            n = 0
            seen = set()          # each invoice shown once: the first heading wins

            def fresh(side, rows):
                keep = []
                for row in rows:
                    k = ikey(side, row)
                    if k not in seen:
                        seen.add(k)
                        keep.append(row)
                return keep

            def fresh_pairs(prs):
                keep = []
                for a, b in prs:
                    ka, kb = ikey("P", P.loc[a]), ikey("B", B.loc[b])
                    if ka in seen or kb in seen:
                        continue
                    seen.update((ka, kb))
                    keep.append((a, b))
                return keep
            nxt = c.get("next_" + key) or []
            for stx, text in subs + [("NEXT", nxt_text)]:
                prs = fresh_pairs([(a, b) for a, b, s in pairs if s == stx])
                if stx == "NEXT":
                    groups = [("As per this year return", "P", [P.loc[i] for i, _ in nxt]),
                              ("As per next year amendment", "P", [a for _, a in nxt])]
                elif stx == ST_NOT_BOOKS:
                    groups = [(None, "P", fresh("P", [P.loc[i] for i in ps.index if ps[i] == stx]))]
                elif stx == ST_NOT_PORTAL:
                    groups = [(None, "B", fresh("B", [B.loc[i] for i in bs.index if bs[i] == stx]))]
                elif stx == ST_GSTIN:      # one row: account entry + portal GSTIN beside it
                    groups = [(None, "G", [B.loc[b].copy().to_dict() | {"_PG": P.at[a, "GSTIN"]} for a, b in prs])]
                elif stx == ST_INV:        # one row: account entry + portal invoice value beside it
                    groups = [(None, "V", [B.loc[b].copy().to_dict() | {"_PV": P.at[a, "INV_VALUE"]} for a, b in prs])]
                else:
                    groups = [("As per Account", "B", [B.loc[b] for _, b in prs]),
                              ("As per Portal", "P", [P.loc[a] for a, _ in prs])]
                if not any(g[2] for g in groups):
                    continue
                n += 1
                self.put(ws, r, 1, "%d.%s" % (n, text), font=BOLD)
                r += 1
                for sub, src, rows in groups:
                    if sub:
                        self.put(ws, r, 1, sub, font=BOLD)
                        r += 1
                    lay = (pl if src == "P" else bl)[:9]
                    gcol = 1 if src in ("G", "V") else 0   # extra portal column
                    if src == "G":
                        lay = lay + [("GSTIN : Portal", "_PG")]
                    elif src == "V":
                        lay = lay + [("Invoice Value : Portal", "_PV")]
                    for ci, (h, _) in enumerate(lay, start=1):
                        self.put(ws, r, ci, h, ACC if 5 <= ci <= 9 else None)
                    r += 1
                    first = r
                    for row in rows:
                        for ci, (_, f) in enumerate(lay, start=1):
                            fmt = DATE_FMT if f == "DATE" else (ACC if f in AMT_FIELDS or f == "_PV" else None)
                            self.put(ws, r, ci, row.get(f), fmt)
                        self.put(ws, r, 10 + gcol, None)                 # remark (type here)
                        self.put(ws, r, 11 + gcol, None, font=RED_F)     # note
                        r += 1
                    last = r - 1
                    for ci in range(5, 10):
                        self.put(ws, r, ci, "=SUM(%s%d:%s%d)" % (L(ci), first, L(ci), last), ACC)
                    if stx == "NEXT":
                        self.refs["q_next"].setdefault(key, []).append(r)
                    r += 1
                    blocks.append((first, last, src))
                r += 1
            if n:
                self.refs["query_has"] = True
            if n == 0:
                self.put(ws, r, 1, "No difference found")
                r += 2
            self.refs["q_span"][key] = (sec_start, r)
            r += 1
        self.widths(ws)
        self.refs["query_end"] = r
        return out

    def query_extras(self, q):
        ws = self.ws["Query"]
        r = self.refs["query_end"]
        if self.c["tcs"].empty:
            return
        self.put(ws, r, 1, "TCS Difference compared to Account: ", font=BOLD)
        r += 2
        for name, row in self.refs.get("reco_tcs_rows", []):
            self.put(ws, r, 1, name)
            self.put(ws, r, 5, "=+" + ref("Reco_TCS", "K%d" % row), ACC)
            r += 1
        r += 1
        self.put(ws, r, 1, "Difference in the Intrastate and Interstate sale as compared to TCS Sale", font=BOLD)
        r += 2
        t = self.refs.get("tcs_diff_row")
        if t:
            self.put(ws, r, 1, "Diff in Portal & Account : ")
            self.put(ws, r, 3, "Interstate", font=BOLD)
            self.put(ws, r, 4, "Intrastate", font=BOLD)
            self.put(ws, r, 5, "Total", font=BOLD)
            r += 1
            self.put(ws, r, 3, "=+" + ref("TCS", "K%d" % t), ACC)
            self.put(ws, r, 4, "=+" + ref("TCS", "L%d" % t), ACC)
            self.put(ws, r, 5, "=SUM(C%d:D%d)" % (r, r), ACC)

    # ---- TCS
    def tcs_sheet(self, bb, bc, bcs, bccs):
        ws = self.ws["TCS"]
        df = self.c["tcs"]
        heads = ["GSTIN", "Party Name", "Month", "Tax. Val", "IGST", "CGST", "SGST", "Invoice Value", "Total Tax"]
        for ci, h in enumerate(heads, start=1):
            self.put(ws, 1, ci, h, font=BOLD if ci == 9 else PLAIN)
        for ci, h in zip(range(11, 15), ["Interstate ", "Intrastate", "Total", "Difference"]):
            self.put(ws, 1, ci, h, font=BOLD)
        r = 2
        for _, row in df.iterrows():
            vals = [row["GSTIN"], row["PARTY"], row.get("PERIOD"), row["TAXABLE"], row["IGST"],
                    row["CGST"], row["SGST"], row["INV_VALUE"]]
            for ci, v in enumerate(vals, start=1):
                self.put(ws, r, ci, v, ACC if ci >= 4 else None)
            self.put(ws, r, 9, "=+E%d+F%d+G%d" % (r, r, r), ACC)
            self.put(ws, r, 11, "=IFERROR(E%d*D%d/I%d,0)" % (r, r, r), ACC)
            self.put(ws, r, 12, "=IFERROR(F%d*2*D%d/I%d,0)" % (r, r, r), ACC)
            self.put(ws, r, 13, "=SUM(K%d:L%d)" % (r, r), ACC)
            self.put(ws, r, 14, "=+D%d-M%d" % (r, r), ACC)
            r += 1
        if r == 2:
            r = 3
        last, tot = r - 1, r
        for ci in range(4, 10):
            self.put(ws, tot, ci, "=SUBTOTAL(109,TCS[%s])" % heads[ci - 1], ACC, BOLD)
        self.add_table(ws, "TCS", heads, last, list(range(4, 10)))
        self.put(ws, tot, 11, "=SUM(K2:K%d)" % last, ACC)
        self.put(ws, tot, 12, "=SUM(L2:L%d)" % last, ACC)
        self.put(ws, tot, 13, "=SUM(K%d:L%d)" % (tot, tot), ACC)
        r = tot + 2
        self.put(ws, r, 9, "As per Acc")
        self.put(ws, r, 11, "Interstate")
        self.put(ws, r, 12, "Intrastate")
        self.put(ws, r, 13, "Total")
        rows = []
        for lab, (info, gj) in (("B2B Sale", bb), ("B2B CN Sale", bc), ("B2CS Sale", bcs), ("B2CS CN Sale", bccs)):
            r += 1
            self.put(ws, r, 9, lab)
            names = [n for lst in self.platform_names(info).values() for n in lst]
            if info and names:          # only sales through online platforms (offline sales left out)
                self.put(ws, r, 11, self.sum_names(info, names, igst_cond="<>0"), ACC)
                self.put(ws, r, 12, self.sum_names(info, names, igst_cond="=0"), ACC)
            else:
                self.put(ws, r, 11, 0, ACC)
                self.put(ws, r, 12, 0, ACC)
            self.put(ws, r, 13, "=SUM(K%d:L%d)" % (r, r), ACC)
            rows.append(r)
        r += 1
        self.put(ws, r, 9, "Total")
        for col in "KLM":
            a, b, cc, d = rows
            self.put(ws, r, " KLM".index(col) + 10, "=+%s%d-%s%d+%s%d-%s%d" % (col, a, col, b, col, cc, col, d), ACC)
        net = r
        r += 2
        self.put(ws, r, 9, "Difference")
        for col in "KLM":
            self.put(ws, r, " KLM".index(col) + 10, "=+%s%d-%s%d" % (col, net, col, tot), ACC)
        self.refs["tcs_diff_row"] = r
        self.widths(ws)
        return tot

    def platform_names(self, info):
        """Books party names (in this books sheet) that are online platforms seen in GSTR-2A TCS."""
        if info is None:
            return {}
        df = self.c[info["key"]]
        keys = self.refs.get("tcs_keys", set())
        out = {}
        for nm in df["PARTY"].dropna().astype(str).unique():
            k = platform_key(nm)
            if k in keys:
                out.setdefault(k, []).append(nm)
        return out

    def sum_names(self, info, names, field="TAXABLE", igst_cond=None):
        """=SUM(SUMIFS(field, party, {names} [, IGST, cond]))  or 0."""
        if info is None or not names:
            return 0
        c = info["col"]
        rng = lambda col: "'%s'!$%s$%d:$%s$%d" % (info["name"], col, info["first"], col, info["last"])
        arr = "{" + ",".join('"%s"' % n.replace('"', '""') for n in names) + "}"
        if igst_cond:
            return "=SUM(SUMIFS(%s,%s,%s,%s,\"%s\"))" % (rng(c[field]), rng(c["PARTY"]), arr, rng(c["IGST"]), igst_cond)
        return "=SUM(SUMIFS(%s,%s,%s))" % (rng(c[field]), rng(c["PARTY"]), arr)

    def reco_tcs_sheet(self, i_bb, i_bc, i_bcs, i_bccs):
        ws = self.ws["Reco_TCS"]
        self.put(ws, 1, 1, "As Per TCS Sale", ACC, BOLD, align=CENTER)
        self.put(ws, 1, 4, "As Per Account : TCS Sale", ACC, BOLD, align=CENTER)
        ws.merge_cells("A1:B1")
        ws.merge_cells("D1:H1")
        for ci, h in ((1, "Party Name"), (2, "Tax. Value")):
            self.put(ws, 3, ci, h, ACC, BOLD)
        for ci, h in zip(range(4, 10), ["Name", "B2B Sale", "B2B  CN", "B2CS Sale", "B2CS CN", "Net Sale"]):
            self.put(ws, 3, ci, h, ACC, BOLD, align=CENTER)
        self.put(ws, 3, 11, "Diff.", ACC, BOLD, align=CENTER)
        tcs = self.c["tcs"]
        n_tcs = max(len(tcs) + 1, 2)
        r = 4
        rows = []
        # one line per platform: names / PANs of the same platform are joined (e.g. MEESHO PRIVATE LIMITED and
        # MEESHO TECHNOLOGIES PRIVATE LIMITED have different PANs but are one platform)
        groups = {}
        for g, nm in zip(tcs["GSTIN"].astype(str), tcs["PARTY"].astype(str)):
            pan = g[2:12] if len(g) >= 12 else g
            grp = groups.setdefault(platform_key(nm), {"names": [], "pans": []})
            if nm not in grp["names"]:
                grp["names"].append(nm)
            if pan not in grp["pans"]:
                grp["pans"].append(pan)
        books = [(5, i_bb), (6, i_bc), (7, i_bcs), (8, i_bccs)]
        plat = {col: self.platform_names(info) for col, info in books}
        for pkey, grp in sorted(groups.items(), key=lambda x: x[1]["names"][0].upper()):
            nms = grp["names"]
            keys = {pkey}
            label = " / ".join(nms)
            self.put(ws, r, 1, label, ACC)
            self.put(ws, r, 2, "=" + "+".join('SUMIF(TCS!$A$2:$A$%d,"??%s*",TCS!$D$2:$D$%d)' % (n_tcs, pan, n_tcs)
                                              for pan in grp["pans"]), ACC)
            acc_names = []
            for col, info in books:
                names = [n for k in keys for n in plat[col].get(k, [])]
                acc_names += [n for n in names if n not in acc_names]
                self.put(ws, r, col, self.sum_names(info, names), ACC)
            self.put(ws, r, 4, ", ".join(acc_names) if acc_names else "(not found in books)")
            self.put(ws, r, 9, "=+E%d-F%d+G%d-H%d" % (r, r, r, r), ACC)
            self.put(ws, r, 11, "=+I%d-B%d" % (r, r), ACC)
            rows.append((label, r))
            r += 1
        self.put(ws, r, 1, "Grand Total", ACC, BOLD)
        end = max(r - 1, 4)
        self.put(ws, r, 2, "=SUM(B4:B%d)" % end, ACC, BOLD)
        for col in (5, 6, 7, 8, 9, 11):
            self.put(ws, r, col, "=SUM(%s4:%s%d)" % (L(col), L(col), end), ACC)
        self.refs["reco_tcs_rows"] = rows
        self.widths(ws)

    # ---- Import
    def import_sheets(self):
        acc, impg = self.c["b_import"], self.c["p_impg"]
        raw, heads = self.c.get("b_import_raw"), self.c.get("b_import_heads")
        ws = self.ws["Import_Acc"]
        thin = Side(style="thin", color="000000")
        A9, A9B = F(name="Arial", size=9), F(True, name="Arial", size=9)
        DR, CR = '""0.00" Dr"', '""0.00" Cr"'
        if raw is None or raw.empty:
            raw = pd.DataFrame(columns=["DATE", "PARTICULARS", "VOUCHER TYPE", "VOUCHER NO.", "GSTIN/UIN",
                                        "VALUE", "GROSS TOTAL", "CUSTOM DUTY", "INTEGRATED TAX"])
            heads = ["Date", "Particulars", "Voucher Type", "Voucher No.", "GSTIN/UIN", "Value", "Gross Total",
                     "Custom Duty", "Integrated Tax"]
        cols = list(raw.columns)
        text_cols = {"PARTICULARS", "VOUCHER TYPE", "VOUCHER NO.", "VOUCHER NO", "GSTIN/UIN", "GSTIN", "NARRATION"}
        for ci, h in enumerate(heads, start=1):
            self.put(ws, 1, ci, h, "@", F(name="Arial", size=9, italic=(cols[ci - 1] == "PARTICULARS")),
                     align=Alignment(horizontal="center", wrap_text=True),
                     border=Border(left=thin, top=thin, bottom=thin))
        ws.row_dimensions[1].height = 34.2
        r = 2
        for _, row in raw.iterrows():
            for ci, cname in enumerate(cols, start=1):
                v = row[cname]
                bd = Border(left=thin, top=thin) if r == 2 else Border(left=thin)
                if cname == "DATE":
                    d = pd.to_datetime(v, errors="coerce", dayfirst=True)
                    self.put(ws, r, ci, d if pd.notna(d) else v, "d-mmm-yy", A9,
                             align=Alignment(horizontal="right"), border=bd)
                elif cname in text_cols or ci <= 5:
                    self.put(ws, r, ci, None if cv(v) is None else str(v), "@",
                             A9B if cname == "PARTICULARS" else A9,
                             align=Alignment(horizontal="right") if cname.startswith("VOUCHER NO") else None,
                             border=bd)
                else:
                    n = pd.to_numeric(pd.Series([v]), errors="coerce").iloc[0]
                    self.put(ws, r, ci, None if pd.isna(n) else float(n), DR,
                             A9B if cname == "GROSS TOTAL" else A9, align=Alignment(horizontal="right"), border=bd)
            r += 1
        last = max(r - 1, 2)
        tot = max(r, 3)
        itax = None
        for ci, cname in enumerate(cols, start=1):
            if ci > 5 and cname not in text_cols and cname not in ("DATE",):
                self.put(ws, tot, ci, "=SUM(%s2:%s%d)" % (L(ci), L(ci), last), ACC, BOLD)
            if cname in ("INTEGRATED TAX", "IGST"):
                itax = "%s%d" % (L(ci), tot)
        self.widths(ws)
        acc_tot = ref("Import_Acc", itax) if itax else "0"

        # Import_2A : portal IMPG on the left, 2A IGST vs books IGST (paired A to Z) on the right
        ws = self.ws["Import_2A"]
        med = Side(style="medium", color="000000")
        hfill = fill("47D45A")
        hfont = F(True, color=None, name="Arial", size=9)
        hal = Alignment(horizontal="center", wrap_text=True)
        for ci, h in enumerate(["GSTR 1 PERIOD", "RATE", "TAX. VAL", "IGST", "CGST", "SGST"], start=1):
            self.put(ws, 1, ci, h, "#,##0.00" if ci > 1 else None, hfont, hfill, hal,
                     Border(left=med, right=med, top=med, bottom=med))
        for ci, h in ((9, "2A"), (10, "ITC")):
            self.put(ws, 1, ci, h, "#,##0.00", hfont, hfill, hal)
        ws.row_dimensions[1].height = 36.6
        A10 = F(color=None, name="Arial", size=10)
        RIGHT = Alignment(horizontal="right")
        r = 2
        for _, row in impg.iterrows():
            self.put(ws, r, 1, row.get("PERIOD"), "0.00", A10)
            self.put(ws, r, 2, row.get("RATE"), "0.00", A10)
            for ci, f in ((3, "TAXABLE"), (4, "IGST"), (5, "CGST"), (6, "SGST")):
                self.put(ws, r, ci, row.get(f), "#,##0.00", A10, align=RIGHT)
            r += 1
        last_left = r - 1
        pairs = pair_sorted(list(impg.index), impg["IGST"].tolist(), list(acc.index), acc["IGST"].tolist())
        used_p = {a for a, _ in pairs}
        used_b = {b for _, b in pairs}
        lines = sorted([(impg.at[a, "IGST"], acc.at[b, "IGST"], False) for a, b in pairs], key=lambda x: x[0])
        lines += [(impg.at[a, "IGST"], None, True) for a in impg.index if a not in used_p]
        lines += [(None, acc.at[b, "IGST"], True) for b in acc.index if b not in used_b]
        r = 2
        for p_amt, b_amt, odd in lines:
            fl = fill(C_NOT) if odd else None
            self.put(ws, r, 9, p_amt, "#,##0.00", A10, fl, RIGHT)
            self.put(ws, r, 10, b_amt, ACC, F(name="Arial", size=9), fl, RIGHT, Border(left=thin))
            self.put(ws, r, 11, "=+I%d-J%d" % (r, r), ACC, fill_=fl)
            r += 1
        end = max(last_left, r - 1, 2)
        tot = end + 1
        self.put(ws, tot, 3, "=SUM(C2:C%d)" % end, "#,##0.00")
        self.put(ws, tot, 4, "=SUM(D2:D%d)" % end, "#,##0.00")
        self.widths(ws)
        return acc_tot

    # ---- B2CS portal sheet
    def b2cs_sheet(self, i_bcs, i_bccs):
        ws = self.ws["B2CS_GSTR 1"]
        df = self.c["p_b2cs"]
        A9B = F(True, color=None, name="Arial", size=9)
        A10 = F(color=None, name="Arial", size=10)
        for ci, (h, al) in enumerate([("POS", "center"), ("FILLING PERIOD", "left"), ("TAXABLE VALUE", "center"),
                                       ("IGST", "right"), ("CGST", "right"), ("SGST", "center")], start=1):
            self.put(ws, 1, ci, h, "#,##0.00" if ci > 2 else None, A9B, align=Alignment(horizontal=al, wrap_text=True))
        r = 2
        for _, row in df.iterrows():
            self.put(ws, r, 1, row.get("POS"))
            self.put(ws, r, 2, row.get("PERIOD"))
            for ci, f in ((3, "TAXABLE"), (4, "IGST"), (5, "CGST"), (6, "SGST")):
                self.put(ws, r, ci, row.get(f), "#,##0.00", A10, align=Alignment(horizontal="right"))
            r += 1
        tot = r
        for col in "CDEF":
            self.put(ws, tot, " ABCDEF".index(col), "=SUM(%s2:%s%d)" % (col, col, max(tot - 1, 2)), ACC)
        src = lambda info, k: "%s%d" % (info["col"][("TAXABLE", "IGST", "CGST", "SGST")[k]], info["total"])
        r = tot + 3
        acc = r
        self.put(ws, r, 2, "B2CS as per Account", ACC)
        for k, col in enumerate("CDEF"):
            self.put(ws, r, 3 + k, "=+" + ref("B2Cs_Sale_Acc", src(i_bcs, k)), ACC)
        r += 1
        self.put(ws, r, 2, "B2CS CN as per Account", ACC)
        for k, col in enumerate("CDEF"):
            self.put(ws, r, 3 + k, "=-" + ref("CN B2Cs_Sale_Acc", src(i_bccs, k)), ACC)
        r += 1
        sub = r
        for k, col in enumerate("CDEF"):
            self.put(ws, r, 3 + k, "=SUM(%s%d:%s%d)" % (col, acc, col, acc + 1), ACC)
        r += 2
        tr = r
        self.put(ws, r, 2, "Transfer from B2B", ACC)          # values filled after summary exists
        r += 1
        net = r
        self.put(ws, r, 2, "Net B2Cs As per account", ACC, BOLD)
        for k, col in enumerate("CDEF"):
            self.put(ws, r, 3 + k, "=+%s%d+%s%d" % (col, sub, col, tr), ACC, BOLD)
        r += 2
        ly = r
        self.put(ws, r, 2, "Last Year Difference", ACC)
        for col in "CDEF":
            self.yellow(ws, "%s%d" % (col, r))
        r += 2
        diff = r
        self.put(ws, r, 2, "Difference", ACC, BOLD)
        for k, col in enumerate("CDEF"):
            self.put(ws, r, 3 + k, "=+%s%d+%s%d-%s%d" % (col, net, col, ly, col, tot), ACC, BOLD)
        self.widths(ws)
        return {"total": tot, "net": net, "sub": sub, "transfer": tr, "diff": diff}

    # ---- GSTR 3B summary
    def summary(self, r_b2b, r_cn, r_itc, r_cnitc, q, b2cs, imp_total, tcs_tot):
        ws = self.ws["GSTR 3B"]
        c, t = self.c, self.c["g3b"]
        nz = lambda *keys: any(abs(float(t.get(k, 0) or 0)) > 0.005 for k in keys)
        # rows that are shown only when the data has them
        rcm_sale = nz("rcm_taxable", "rcm_igst", "rcm_cgst", "rcm_sgst")
        rcm_itc = nz("itc_rcm_igst", "itc_rcm_cgst", "itc_rcm_sgst") or rcm_sale
        has_imp = (c.get("b_import") is not None and len(c["b_import"]) > 0) or \
                  (c.get("p_impg") is not None and len(c["p_impg"]) > 0) or nz("itc_imp_igst")
        self.put(ws, 1, 1, c["client"], ACC, BOLD)
        self.put(ws, 1, 5, "F.Y. " + c["fy"], ACC, BOLD)
        ws.row_dimensions[1].height = 16.2
        for i, h in enumerate(["Particular", "Tax. Val.", "IGST", "CGST", "SGST"]):
            self.put(ws, 3, 1 + i, h, ACC, BOLD, align=CENTER)
        for i, h in enumerate(["Particular", "IGST", "CGST", "SGST"]):
            self.put(ws, 3, 7 + i, h, ACC, BOLD, align=CENTER)
        rref = lambda sh, row, col: ref(sh, "%s%d" % (col, row)) if row else "0"

        def put(r, label, cells, bold=False, red=False, yellow=False, col0=1):
            font = BOLD if bold else (RED_F if red else PLAIN)
            self.put(ws, r, col0, label, ACC, BOLD if bold else PLAIN)
            for k, v in enumerate(cells):
                cell = ws.cell(row=r, column=col0 + 1 + k)
                if yellow:
                    self.yellow(ws, cell.coordinate, v)
                else:
                    self.put(ws, r, col0 + 1 + k, v, ACC, font)
            return r

        TV = "BCDE"
        # --- Sales (left)
        put(4, "B2B Sales", ["=" + rref("Reco_B2B_Sale", r_b2b, x) for x in "HIJK"])
        put(5, "Transfer to B2CS", [None] * 4, yellow=True)
        put(6, "Net B2B Sales", ["=SUM(%s4:%s5)" % (x, x) for x in TV], bold=True)
        put(8, "B2B Sales CN", ["=" + rref("Reco_CN_B2B", r_cn, x) for x in "HIJK"])
        put(9, "Transfer to B2CS", [None] * 4, yellow=True)
        put(10, "Net B2B Sales CN", ["=SUM(%s8:%s9)" % (x, x) for x in TV], bold=True)
        put(12, "Net B2B Sales", ["=%s6-%s10" % (x, x) for x in TV], bold=True)
        put(14, "B2CS Sales", ["=" + ref("B2CS_GSTR 1", "%s%d" % (x, b2cs["sub"])) for x in "CDEF"])
        put(15, "Transfer from B2B", ["=-%s5+%s9" % (x, x) for x in TV], red=True)
        put(16, "Net B2CS Sales", ["=SUM(%s14:%s15)" % (x, x) for x in TV], bold=True)
        r = 18
        rcm_r = None
        if rcm_sale:                      # RCM row only when GSTR-3B has RCM
            rcm_r = put(r, "RCM", [t["rcm_taxable"], t["rcm_igst"], t["rcm_cgst"], t["rcm_sgst"]])
            r += 2
        plus_rcm = (lambda x: "+%s%d" % (x, rcm_r)) if rcm_r else (lambda x: "")
        tot = put(r, "Total", ["=%s12+%s16%s" % (x, x, plus_rcm(x)) for x in TV], bold=True)
        g3 = put(tot + 2, "GSTR-3B", [round(t["out_taxable"] + t["zero_taxable"] + t["nil"] + t["rcm_taxable"] + t["nongst"], 2),
                                      round(t["out_igst"] + t["zero_igst"] + t["rcm_igst"], 2),
                                      round(t["out_cgst"] + t["rcm_cgst"], 2), round(t["out_sgst"] + t["rcm_sgst"], 2)])
        put(g3 + 1, "Last Year Difference", [None] * 4, yellow=True)
        net3 = put(g3 + 2, "Net GSTR-3B", ["=%s%d-%s%d" % (x, g3, x, g3 + 1) for x in TV], bold=True)
        d3 = put(net3 + 2, "Diff. in 3B", ["=%s%d-%s%d" % (x, tot, x, net3) for x in TV], bold=True)
        # rows explained by the remarks typed in Query (remark column J; K beside a "Portal" column)
        span = self.refs.get("q_span", {})

        def remark(sec, text, sign=1):
            sp = span.get(sec)
            if not sp:
                return None
            a, b = sp
            out = []
            for x in "EFGH":
                f = "SUMIF(Query!$J$%d:$J$%d,\"%s*\",Query!%s$%d:%s$%d)+SUMIF(Query!$K$%d:$K$%d,\"%s*\",Query!%s$%d:%s$%d)" \
                    % (a, b, text, x, a, x, b, a, b, text, x, a, x, b)
                out.append(f)
            return out, sign

        def remark_row(r, label, parts):
            parts = [p for p in parts if p and p[0]]
            if not parts:
                put(r, label, [0] * 4)
                return
            cells = []
            for k in range(4):
                expr = ""
                for p, sign in parts:
                    expr += ("+" if sign > 0 else "-") + p[k]
                cells.append("=" + expr.lstrip("+"))
            put(r, label, cells)
        e0 = d3 + 1
        remark_row(e0, "B2Cs Difference", [remark("sale", "B2CS Difference"), remark("cn", "B2CS Difference", -1)])
        remark_row(e0 + 1, "B2B added", [remark("sale", "B2B added")])
        remark_row(e0 + 2, "B2B deleted", [remark("sale", "B2B deleted", -1)])
        remark_row(e0 + 3, "CN added", [remark("cn", "CN added", -1)])
        remark_row(e0 + 4, "CN deleted", [remark("cn", "CN deleted")])
        remark_row(e0 + 5, "Diff in GSTR 1 & GSTR 3B", [remark("sale", "Diff in GSTR 1 & GSTR 3B"),
                                                         remark("cn", "Diff in GSTR 1 & GSTR 3B", -1)])
        # next year amendments of this year's bills: amended - original (credit notes the other way)
        eff_r = e0 + 6
        qn = self.refs.get("q_next", {})
        eff = []
        for sec, sign in (("sale", 1), ("cn", -1)):
            if len(qn.get(sec, [])) == 2:
                old_r, new_r = qn[sec]
                eff.append((sign, old_r, new_r))
        if eff:
            cells = []
            for x in "EFGH":
                cells.append("=" + "".join("%s(Query!%s%d-Query!%s%d)" % ("+" if sg > 0 else "-", x, nr, x, orow)
                                            for sg, orow, nr in eff).lstrip("+"))
            put(eff_r, "B2B Effect in F.Y " + next_fy_label(c["fy"]), cells)
        else:
            put(eff_r, "B2B Effect in F.Y " + next_fy_label(c["fy"]), [None] * 4, yellow=True)
        expl = put(eff_r + 1, "Explained difference", ["=SUM(%s%d:%s%d)" % (x, e0, x, eff_r) for x in TV], bold=True)
        put(expl + 1, "Last year's effect pending", ["=%s%d-%s%d" % (x, d3, x, expl) for x in TV], bold=True)
        # GSTR 1 summary, amendments shown separately
        amd = lambda df, src: df[df["SOURCE"].astype(str).str.startswith(src)] if "SOURCE" in df else df.iloc[0:0]
        sums = lambda df, p="": [round(float(df[p + k].sum()), 2) if p + k in df else 0.0
                                 for k in ("TAXABLE", "IGST", "CGST", "SGST")]
        # amended rows = only the change made by the amendment; B2B / CN rows = bills as first filed
        s_b2b, s_cn = sums(amd(c["p_b2b"], "Amendment"), "CHG_"), sums(amd(c["p_cn"], "Amendment"), "CHG_")
        s_cs = sums(amd(c["p_b2cs"], "B2CSA (previous year"))
        g1 = expl + 3
        self.put(ws, g1, 1, "GSTR 1", ACC, BOLD)
        r = g1 + 1
        put(r, "B2B", ["=" + rref("Reco_B2B_Sale", r_b2b, x) + "-%s%d" % (y, r + 1) for x, y in zip("BCDE", TV)])
        put(r + 1, "B2B Bill Amended On Portal", s_b2b)
        put(r + 2, "B2B CN", ["=-" + rref("Reco_CN_B2B", r_cn, x) + "-%s%d" % (y, r + 3) for x, y in zip("BCDE", TV)])
        put(r + 3, "B2B CN Amended On Portal", [-v for v in s_cn])
        if any(abs(v) > 0.005 for v in s_cs):       # previous year B2CS amended in this year's return
            put(r + 4, "B2Cs", ["=" + ref("B2CS_GSTR 1", "%s%d" % (x, b2cs["total"])) + "-%s%d" % (y, r + 5)
                                for x, y in zip("CDEF", TV)])
            put(r + 5, "B2Cs Amended On Portal", s_cs)
            last = r + 5
        else:
            put(r + 4, "B2Cs", ["=" + ref("B2CS_GSTR 1", "%s%d" % (x, b2cs["total"])) for x in "CDEF"])
            last = r + 4
        g1t = put(last + 1, "Total", ["=SUM(%s%d:%s%d)" % (x, r, x, last) for x in TV], bold=True)
        put(g1t + 2, "Diff.", ["=%s%d-%s%d" % (x, g3, x, g1t) for x in TV])
        d13 = put(g1t + 4, "Diff between 1 & 3B", ["=%s%d%s-%s%d" % (x, g1t, plus_rcm(x), x, g3) for x in TV], bold=True)
        to = d13 + 3
        self.put(ws, to, 1, "Turnover", ACC, BOLD)
        put(to + 1, c["state"], ["=B%d-B%d" % (tot, rcm_r) if rcm_r else "=B%d" % tot])
        put(to + 2, "Other state turnover", [None], yellow=True)
        put(to + 3, "Total", ["=SUM(B%d:B%d)" % (to + 1, to + 2)], bold=True)
        put(to + 4, "As per Account", [None], yellow=True)
        put(to + 5, "Difference", ["=B%d-B%d" % (to + 3, to + 4)], bold=True)
        # portal "Tax liability and ITC comparison" report (optional)
        cmp_ = c.get("itc_comp")
        if cmp_:
            k0 = to + 8
            self.put(ws, k0, 1, "Tax liability comparison (portal report)", ACC, BOLD)
            for i, h in enumerate(["IGST", "CGST", "SGST"]):
                self.put(ws, k0 + 1, 3 + i, h, ACC, BOLD, align=CENTER)
            put(k0 + 2, "GSTR-1 liability (report)", [None] + list(cmp_["g1"]))
            put(k0 + 3, "GSTR-3B liability (report)", [None] + list(cmp_["g3b"]))
            put(k0 + 4, "Shortfall / Excess (3B - GSTR 1)", [None] + ["=%s%d-%s%d" % (x, k0 + 3, x, k0 + 2) for x in "CDE"], bold=True)
            put(k0 + 5, "As per reco (Diff between 1 & 3B)", [None] + ["=-%s%d" % (x, d13) for x in "CDE"])
            put(k0 + 6, "Difference", [None] + ["=%s%d-%s%d" % (x, k0 + 4, x, k0 + 5) for x in "CDE"], bold=True)

        # transfer from B2B into B2CS sheet
        wb2 = self.ws["B2CS_GSTR 1"]
        for k, col in enumerate("CDEF"):
            self.put(wb2, b2cs["transfer"], 3 + k, "=+" + ref("GSTR 3B", "%s15" % TV[k]), ACC)

        # --- ITC (right)  columns G label, H I J values
        R = "HIJ"

        def rput(r, label, cells, **kw):
            return put(r, label, cells, col0=7, **kw)
        rput(4, "ITC", ["=" + ref("Reco_ITC", "%s%d" % (x, r_itc)) for x in "IJK"])
        itc_add = remark("itc", "Add in account")
        if itc_add:
            rput(5, "Add : ITC (add in account)", ["=" + f for f in itc_add[0][1:]])
        else:
            rput(5, "Add : ITC (add in account)", [0] * 3)
        rput(6, "Less : ITC (Deleted from account)", [None] * 3, yellow=True)
        rput(7, "Amt Corrected", [None] * 3, yellow=True)
        rput(8, "Total ITC", ["=SUM(%s4:%s7)" % (x, x) for x in R], bold=True)
        rput(10, "ITC CN", ["=" + ref("Reco_CN ITC", "%s%d" % (x, r_cnitc)) for x in "IJK"])
        rput(11, "Add : CN ITC (added in account)", [None] * 3, yellow=True)
        rput(12, "Total ITC CN", ["=SUM(%s10:%s11)" % (x, x) for x in R], bold=True)
        rput(14, "Net ITC", ["=%s8-%s12" % (x, x) for x in R], bold=True)
        # Other ITC = all other + ISD + import of services, less ITC reversed (table 4B)
        oth = [round(t["itc_oth_igst"] + t["itc_isd_igst"] + t["itc_imps_igst"] - t["rev_igst"], 2),
               round(t["itc_oth_cgst"] + t["itc_isd_cgst"] - t["rev_cgst"], 2),
               round(t["itc_oth_sgst"] + t["itc_isd_sgst"] - t["rev_sgst"], 2)]
        cus = [t["itc_imp_igst"], 0, 0]
        rcm3 = [t["itc_rcm_igst"], t["itc_rcm_cgst"], t["itc_rcm_sgst"]]
        r = 16
        imp_r = ircm_r = None
        if has_imp:
            imp_r = rput(r, "Import ITC", ["=" + imp_total if imp_total else 0, 0, 0])
            r += 2
        if rcm_itc:
            ircm_r = rput(r, "RCM", [t["rcm_igst"], t["rcm_cgst"], t["rcm_sgst"]])
            r += 2
        split = has_imp or rcm_itc       # GSTR-3B split needed only with customs or RCM
        if split:
            itot = rput(r, "Total ITC", ["=%s14%s" % (x, "".join("+%s%d" % (x, rr) for rr in (imp_r, ircm_r) if rr))
                                         for x in R], bold=True)
            r += 3
        else:
            itot = 14
            r = 17
        ig3 = r
        ily, inet = ig3 + 1, ig3 + 2
        rput(ily, "Last Year Difference", [None] * 3, yellow=True)
        rput(inet, "Net GSTR-3B", ["=%s%d-%s%d" % (x, ig3, x, ily) for x in R], bold=True)
        if split:
            r = inet + 2
            parts = [("NET ITC OTHER", oth, "oth")]
            if has_imp:
                parts.append(("NET ITC CUSTOM", cus, "cus"))
            if rcm_itc:
                parts.append(("NET ITC RCM", rcm3, "rcm"))
            prow = {}
            for lab, vals, key in parts:
                prow[key] = rput(r, lab, vals)
                r += 1
            first, lastp = prow["oth"], r - 1
            rput(ig3, "GSTR-3B", ["=" + "+".join("%s%d" % (x, pr) for pr in range(first, lastp + 1)) for x in R])
            rput(r, "Net GSTR-3B", ["=SUM(%s%d:%s%d)" % (x, first, x, lastp) for x in R], bold=True)
            r += 2
            if rcm_itc:
                rput(r, "Diff: RCM", ["=%s%d-%s%d" % (x, ircm_r, x, prow["rcm"]) for x in R])
                r += 1
            rput(r, "Diff: Other", ["=%s14-%s%d+%s%d" % (x, x, prow["oth"], x, ily) for x in R])
            r += 1
            if has_imp:
                rput(r, "Diff: Custom", ["=%s%d-%s%d" % (x, imp_r, x, prow["cus"]) for x in R])
                r += 1
        else:
            rput(ig3, "GSTR-3B", [round(a + b + d, 2) for a, b, d in zip(oth, cus, rcm3)])
            r = inet + 2
        idiff = rput(r, "Diff. in 3B", ["=%s%d-%s%d" % (x, itot, x, inet) for x in R], bold=True)
        last_r = idiff
        if c.get("next_2b"):          # bills of this year that appear in next year's GSTR-2B
            parts = []
            for info, sign in ((self.info.get("pi"), "+"), (self.info.get("pci"), "-")):
                if info is None or "RETURN" not in info["col"]:
                    continue
                rng = lambda col, info=info: "'%s'!$%s$%d:$%s$%d" % (info["name"], col, info["first"], col, info["last"])
                parts.append((sign, rng, info["col"]))
            cells = []
            for k in ("IGST", "CGST", "SGST"):
                f = "".join('%sSUMIF(%s,"Next year 2B",%s)' % (sg, rg(cl["RETURN"]), rg(cl[k])) for sg, rg, cl in parts)
                cells.append("=" + f.lstrip("+") if f else 0)
            nb = rput(idiff + 1, "ITC of this year in next year 2B", cells)
            last_r = rput(idiff + 2, "Difference after next year 2B", ["=%s%d-%s%d" % (x, idiff, x, nb) for x in R],
                          bold=True)

        # --- Electronic credit ledger
        lg = c.get("ledger") or {}
        ia = t.get("int_adj")

        def lput(r, label, vals, **kw):
            """filled from the uploaded files when known, otherwise a yellow manual cell"""
            if vals is None:
                return rput(r, label, [None] * 3, yellow=True)
            return rput(r, label, vals, **kw)
        e = last_r + 2
        self.put(ws, e, 7, "Electronic Credit Ledger", ACC, BOLD)
        for i, h in enumerate(["Particular", "IGST", "CGST", "SGST"]):
            self.put(ws, e + 1, 7 + i, h, ACC, BOLD, align=CENTER)
        lput(e + 2, "Op.Bal.", lg.get("itc_op"))
        # last year's difference reversed this year: ITC difference added, sale difference less
        rput(e + 3, "Reversed Reco", ["=%s%d-%s%d" % (x, ily, y, g3 + 1) for x, y in zip(R, "CDE")])
        rput(e + 4, "Credit (ITC)", ["=%s%d" % (x, itot) for x in R])
        rput(e + 5, "Debit (output tax)", ["=-%s%d" % (x, tot) for x in "CDE"])
        lput(e + 6, "Tax Paid", lg.get("paid_year"))
        lput(e + 7, "Tax Paid in April (next year)", lg.get("paid_next"))
        lput(e + 8, "Int. Adj.", ia)
        rput(e + 9, "Reco : Sale", ["=+%s%d" % (x, d3) for x in "CDE"], red=True)
        rput(e + 10, "DRC : 03 Payable", [None] * 3, yellow=True)
        rput(e + 11, "Reco : ITC", ["=-%s%d" % (x, idiff) for x in R], red=True)
        lput(e + 12, "Voluntary Payment", lg.get("itc_vol"))
        rput(e + 13, "Vatav Kasar", [None] * 3, yellow=True)
        rput(e + 14, "Cl. Bal.", ["=SUM(%s%d:%s%d)" % (x, e + 2, x, e + 13) for x in R], bold=True)
        rput(e + 16, "Cl. Bal. : Acc", [None] * 3, yellow=True)
        rput(e + 18, "Diff.", ["=%s%d-%s%d" % (x, e + 14, x, e + 16) for x in R], bold=True)
        # --- Cash ledger
        k = e + 21
        self.put(ws, k, 7, "Cash Credit Ledger", ACC, BOLD)
        for i, h in enumerate(["Particular", "IGST", "CGST", "SGST"]):
            self.put(ws, k + 1, 7 + i, h, ACC, BOLD, align=CENTER)
        lput(k + 2, "Op Bal. : Portal", lg.get("cash_op"))
        lput(k + 3, "TCS : previous year months", lg.get("tcs_prev"))
        rput(k + 4, "Op Bal. : Acc", ["=%s%d+%s%d" % (x, k + 2, x, k + 3) for x in R])
        if "tcs_cur" in lg:
            rput(k + 5, "TCS Accepted (current year)", lg["tcs_cur"])
        else:
            rput(k + 5, "TCS Accepted (GSTR-2A)", ["=" + ref("TCS", "%s%d" % (x, tcs_tot)) for x in "EFG"])
        for i, (lab, key) in enumerate([("Tax Paid", "cash_paid"), ("Amt Deposit", "cash_dep"),
                                        ("Transfer to Late fees", "cash_fee"), ("Transfer to interest", "cash_int"),
                                        ("Voluntary Payment", "cash_vol"), ("Inter Transfer", "cash_inter"),
                                        ("Vatav Kasar", None)]):
            lput(k + 6 + i, lab, lg.get(key) if key else None)
        rput(k + 13, "Cl. Bal. : Portal", ["=SUM(%s%d:%s%d)" % (x, k + 4, x, k + 12) for x in R], bold=True)
        lput(k + 14, "Add: TCS of current year accepted in next year", lg.get("tcs_next"))
        rput(k + 15, "Cl. Bal. : Acc", ["=%s%d+%s%d" % (x, k + 13, x, k + 14) for x in R], bold=True)
        rput(k + 16, "Cl. Bal. : as per Account", [None] * 3, yellow=True)
        rput(k + 17, "Diff.", ["=%s%d-%s%d" % (x, k + 15, x, k + 16) for x in R], bold=True)
        # --- Late fee / Interest (cash ledger, this year's return periods)
        for base, lab, key in ((k + 20, "Late Fees", "fee"), (k + 27, "Interest", "int")):
            self.put(ws, base, 7, lab, ACC, BOLD)
            lput(base + 1, "Op.Bal : Portal", lg.get(key + "_op"))
            lput(base + 2, lab, lg.get(key + "_in"))
            lput(base + 3, lab + " paid", lg.get(key + "_paid"))
            rput(base + 4, "Cl.Bal : Portal", ["=%s%d+%s%d-%s%d" % (x, base + 1, x, base + 2, x, base + 3) for x in R], bold=True)
        self.widths(ws)


def openpyxl_col(letter):
    from openpyxl.utils import column_index_from_string
    return column_index_from_string(letter)

# ---------------------------------------------------------------------------
# 8. The full process (no GUI) - can also be called from a script
# ---------------------------------------------------------------------------
def gstin_lists(p, b):
    pg = list(dict.fromkeys(p["GSTIN"].tolist())) if not p.empty else []
    bg = list(dict.fromkeys(b["GSTIN"].tolist())) if not b.empty else []
    return pg, bg


def run_reco(files, client, fy, state, log=print, progress=lambda p, m: None):
    opt = lambda k: files.get(k) or None
    progress(3, "Reading previous / next year returns")
    fy0 = fy_dates(fy)[0]
    fy_prev, fy_next = fy0 - pd.DateOffset(years=1), fy0 + pd.DateOffset(years=1)
    plog = lambda m: log("[previous year file] " + m)
    nlog = lambda m: log("[next year file] " + m)
    pg1 = load_gstr1(opt("prev_gstr1"), plog, None, fy_prev) if opt("prev_gstr1") else None      # optional
    pg2 = load_gstr2a(opt("prev_gstr2a"), plog, None, fy_prev) if opt("prev_gstr2a") else None   # optional
    ng1 = load_gstr1(opt("next_gstr1"), nlog, None, fy_next) if opt("next_gstr1") else None      # optional
    ng2 = load_gstr2a(opt("next_gstr2a"), nlog, None, fy_next) if opt("next_gstr2a") else None   # optional
    progress(5, "Reading GSTR-1")
    g1 = load_gstr1(files["gstr1"], log, pg1, fy0)
    progress(15, "Reading GSTR-2A")
    g2 = load_gstr2a(files["gstr2a"], log, pg2, fy0)
    progress(25, "Reading GSTR-3B")
    g3 = load_gstr3b(files["gstr3b"], log)
    if ng2 is not None:            # this year's bills that the supplier filed in next year's GSTR-2B
        fy_end = fy_dates(fy)[1]
        for part, label in (("b2b", "ITC"), ("cdnr", "CN ITC")):
            nx = ng2.get(part)
            if nx is None or nx.empty:
                continue
            cur = g2[part]
            d = to_date(nx["DATE"])
            late = nx[(d >= fy0) & (d <= fy_end)].copy()
            late = late[~_inv_key(late["GSTIN"], late["INV_NO"]).isin(set(_inv_key(cur["GSTIN"], cur["INV_NO"])))]
            if late.empty:
                continue
            late["SOURCE"] = "Next year 2B"
            late["RETURN"] = "Next year 2B"
            g2[part] = pd.concat([cur, late], ignore_index=True)
            log("%s: %d bill(s) of this year found in next year GSTR-2B, added to this year's 2A"
                % (label, len(late)))
    tcs_gstins = set(g2["tcs"]["GSTIN"]) if not g2["tcs"].empty else set()
    progress(35, "Reading books")
    sale = load_books_sale(files["sale"], tcs_gstins, log)
    itc = load_books_itc(files["itc"], log)
    imp, imp_raw, imp_heads = load_books_import(files.get("import"), log)     # optional

    ctx = {"client": client or "Client", "fy": fy, "state": (state or "GJ").upper(),
           "g3b": g3, "tcs": g2["tcs"], "p_impg": g2["impg"], "b_import": imp,
           "b_import_raw": imp_raw, "b_import_heads": imp_heads,
           "p_b2b": g1["b2b"], "b_b2b": sale["b2b"], "p_cn": g1["cdnr"], "b_cn": sale["cn_b2b"],
           "p_b2cs": g1["b2cs"], "b_b2cs": sale["b2cs"], "b_cn_b2cs": sale["cn_b2cs"],
           "p_itc": g2["b2b"], "b_itc": itc["itc"], "p_cnitc": g2["cdnr"], "b_cnitc": itc["cn_itc"],
           "itc_comp": load_itc_comparison(opt("itc_comp"), log),                    # optional
           "next_2b": ng2 is not None,
           "ledger": load_ledger(opt("ledger"), log, fy0, fy_dates(fy)[1], g2["tcs"],
                                 pg2["tcs"] if pg2 is not None else None)}            # optional
    for sec, key, nx, part in (("sale", "p_b2b", ng1, "b2ba"), ("cn", "p_cn", ng1, "cdnra"),
                               ("itc", "p_itc", ng2, "b2ba"), ("cnitc", "p_cnitc", ng2, "cdnra")):
        if nx is not None:
            ctx["next_" + sec] = next_year_effects(ctx[key], nx.get(part))
            if ctx["next_" + sec]:
                log("%s: %d bill(s) of this year amended in next year return" % (sec.upper(), len(ctx["next_" + sec])))
    summary = {}
    for i, (key, p, b, label) in enumerate([("b2b", "p_b2b", "b_b2b", "B2B Sale"),
                                            ("cn", "p_cn", "b_cn", "B2B Credit note"),
                                            ("itc", "p_itc", "b_itc", "ITC"),
                                            ("cnitc", "p_cnitc", "b_cnitc", "CN ITC")]):
        progress(45 + i * 8, "Matching " + label)
        ps, bs, pairs = match(ctx[p], ctx[b])
        ctx["m_" + key] = (ps, bs, pairs)
        ctx["g_" + key] = gstin_lists(ctx[p], ctx[b])
        counts = {}
        for s in list(ps) + list(bs):
            counts[s] = counts.get(s, 0) + 1
        for s in (ST_GSTIN, ST_AMT, ST_CLASS, ST_INV):       # pairs counted on both sides -> per pair
            if s in counts:
                counts[s] //= 2
        summary[label] = {"portal": round(ctx[p]["TAXABLE"].sum(), 2),
                          "books": round(ctx[b]["TAXABLE"].sum(), 2), "counts": counts}
        log("%s: %s" % (label, ", ".join("%s = %d" % kv for kv in counts.items())))
    progress(80, "Writing Excel")
    wb = Writer(ctx).build()
    g3_total = g3["out_taxable"] + g3["zero_taxable"] + g3["nil"] + g3["rcm_taxable"] + g3["nongst"]
    books_total = (sale["b2b"]["TAXABLE"].sum() - sale["cn_b2b"]["TAXABLE"].sum()
                   + sale["b2cs"]["TAXABLE"].sum() - sale["cn_b2cs"]["TAXABLE"].sum() + g3["rcm_taxable"])
    summary["_sales"] = {"books": round(books_total, 2), "g3b": round(g3_total, 2)}
    progress(100, "Done")
    return wb, summary


# ---------------------------------------------------------------------------
# 9. PyQt window
# ---------------------------------------------------------------------------
_APP_DIR = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(_APP_DIR, "gst_reco_settings.json")


def load_settings():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(d):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
    except Exception:
        pass


STYLE = """
QWidget { background: #FFFFFF; color: #1A1A1A; font-family: 'Segoe UI', Arial; font-size: 10pt; }
QLabel#Header { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #0B4F9C, stop:1 #1E6FD9);
                color: white; font-size: 20pt; font-weight: bold; padding: 14px; border-bottom: 4px solid #D62828; }
QLabel#Sub { color: #0B4F9C; font-size: 9pt; }
QGroupBox { border: 2px solid #1E6FD9; border-radius: 8px; margin-top: 14px; padding: 10px; font-weight: bold; color: #0B4F9C; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }
QLineEdit { border: 1px solid #9DB7E0; border-radius: 5px; padding: 5px; background: #F7FAFF; }
QPushButton { background: #1E6FD9; color: white; border: none; border-radius: 6px; padding: 7px 16px; font-weight: bold; }
QPushButton:hover { background: #0B4F9C; }
QPushButton:disabled { background: #A9C4EC; }
QPushButton#Red { background: white; color: #D62828; border: 2px solid #D62828; }
QPushButton#Red:hover { background: #D62828; color: white; }
QPushButton#Run { background: #D62828; font-size: 11pt; padding: 9px 22px; }
QPushButton#Run:hover { background: #A81E1E; }
QProgressBar { border: 1px solid #1E6FD9; border-radius: 6px; text-align: center; height: 18px; }
QProgressBar::chunk { background: #1E6FD9; border-radius: 6px; }
QTextEdit { border: 1px solid #9DB7E0; border-radius: 6px; background: #FBFCFF; font-family: Consolas, monospace; font-size: 9pt; }
QTableWidget { border: 1px solid #9DB7E0; gridline-color: #DCE6F5; }
QHeaderView::section { background: #1E6FD9; color: white; font-weight: bold; padding: 4px; border: none; }
"""


def start_gui():
    from PyQt5 import QtCore, QtGui, QtWidgets

    class Worker(QtCore.QThread):
        progress = QtCore.pyqtSignal(int, str)
        logged = QtCore.pyqtSignal(str)
        finished_ok = QtCore.pyqtSignal(object, object)
        failed = QtCore.pyqtSignal(str)

        def __init__(self, files, client, fy, state):
            super().__init__()
            self.args = (files, client, fy, state)

        def run(self):
            try:
                wb, summary = run_reco(*self.args, log=self.logged.emit,
                                       progress=lambda p, m: self.progress.emit(p, m))
                self.finished_ok.emit(wb, summary)
            except InputError as e:
                self.failed.emit(str(e))
            except Exception as e:  # unexpected – show details
                self.failed.emit("Unexpected error: %s\n\n%s" % (e, traceback.format_exc()))

    class Main(QtWidgets.QWidget):
        FILES = [("gstr1", "GSTR-1 (yearly)", "GST Portal"), ("gstr2a", "GSTR-2A (yearly)", "GST Portal"),
                 ("gstr3b", "GSTR-3B (yearly)", "GST Portal"), ("sale", "Sale file", "Books"),
                 ("itc", "ITC workbook (ITC + CN-ITC)", "Books"), ("import", "Import journal (optional)", "Books"),
                 ("prev_gstr1", "GSTR-1 previous year", "Other years"),
                 ("prev_gstr2a", "GSTR-2A previous year", "Other years"),
                 ("next_gstr1", "GSTR-1 next year", "Other years"),
                 ("next_gstr2a", "GSTR-2B next year", "Other years"),
                 ("itc_comp", "Tax liability and ITC comparison", "Other years"),
                 ("ledger", "Cash & Credit Ledger", "Other years")]
        OPTIONAL = ("import", "prev_gstr1", "prev_gstr2a", "next_gstr1", "next_gstr2a", "itc_comp", "ledger")

        def __init__(self):
            super().__init__()
            self.settings = load_settings()
            self.wb = None
            self.paths = {}
            self.setWindowTitle("GST Reco")
            self.resize(1200, 820)
            lay = QtWidgets.QVBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 10)
            head = QtWidgets.QLabel("  GST Reco")
            head.setObjectName("Header")
            lay.addWidget(head)
            body = QtWidgets.QVBoxLayout()
            body.setContentsMargins(16, 6, 16, 0)
            lay.addLayout(body)
            sub = QtWidgets.QLabel("Yearly GST reconciliation for e-commerce sellers  |  Portal (GSTR-1, 2A, 3B) vs Books")
            sub.setObjectName("Sub")
            body.addWidget(sub)

            # client details
            g = QtWidgets.QGroupBox("Client details")
            f = QtWidgets.QHBoxLayout(g)
            self.client = QtWidgets.QLineEdit(self.settings.get("client", ""))
            self.fy = QtWidgets.QLineEdit(self.settings.get("fy", "2025-26"))
            self.state = QtWidgets.QLineEdit(self.settings.get("state", "GJ"))
            self.state.setMaximumWidth(70)
            self.fy.setMaximumWidth(100)
            for lab, w in (("Client name", self.client), ("Financial year", self.fy), ("State (one per run)", self.state)):
                f.addWidget(QtWidgets.QLabel(lab))
                f.addWidget(w)
            body.addWidget(g)

            # uploads
            row = QtWidgets.QHBoxLayout()
            self.labels = {}
            for group in ("GST Portal", "Books", "Other years"):
                box = QtWidgets.QGroupBox("Other years and comparison (optional)" if group == "Other years"
                                          else "Upload : " + group + " data")
                compact = group == "Other years"
                grid = QtWidgets.QGridLayout(box)
                r = 0
                for key, lab, grp in self.FILES:
                    if grp != group:
                        continue
                    btn = QtWidgets.QPushButton("Browse")
                    btn.clicked.connect(lambda _, k=key, t=lab: self.browse(k, t))
                    name = QtWidgets.QLabel("No file selected")
                    name.setStyleSheet("color:#D62828;")
                    name.setWordWrap(True)
                    grid.addWidget(QtWidgets.QLabel("<b>%s</b>" % lab), r, 0)
                    grid.addWidget(btn, r, 1)
                    if compact:          # one line per file: label, button, file name
                        btn.setMaximumWidth(80)
                        grid.addWidget(name, r, 2)
                        r += 1
                    else:
                        grid.addWidget(name, r + 1, 0, 1, 2)
                        r += 2
                    self.labels[key] = name
                row.addWidget(box)
            body.addLayout(row)

            # buttons
            b = QtWidgets.QHBoxLayout()
            self.run_btn = QtWidgets.QPushButton("Run Reconciliation")
            self.run_btn.setObjectName("Run")
            self.save_btn = QtWidgets.QPushButton("Save Excel")
            self.save_btn.setEnabled(False)
            clear = QtWidgets.QPushButton("Clear")
            clear.setObjectName("Red")
            self.run_btn.clicked.connect(self.run)
            self.save_btn.clicked.connect(self.save)
            clear.clicked.connect(self.clear)
            b.addWidget(self.run_btn)
            b.addWidget(self.save_btn)
            b.addStretch()
            b.addWidget(clear)
            body.addLayout(b)
            self.bar = QtWidgets.QProgressBar()
            self.bar.setValue(0)
            body.addWidget(self.bar)

            # summary + log
            split = QtWidgets.QHBoxLayout()
            sbox = QtWidgets.QGroupBox("Summary")
            sl = QtWidgets.QVBoxLayout(sbox)
            self.table = QtWidgets.QTableWidget(0, 4)
            self.table.setHorizontalHeaderLabels(["Item", "Portal", "Books", "Difference"])
            hh = self.table.horizontalHeader()
            hh.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
            for col in (1, 2, 3):
                hh.setSectionResizeMode(col, QtWidgets.QHeaderView.ResizeToContents)
            self.table.verticalHeader().setVisible(False)
            sl.addWidget(self.table)
            split.addWidget(sbox, 5)
            lbox = QtWidgets.QGroupBox("Log")
            ll = QtWidgets.QVBoxLayout(lbox)
            self.log = QtWidgets.QTextEdit()
            self.log.setReadOnly(True)
            ll.addWidget(self.log)
            split.addWidget(lbox, 3)
            body.addLayout(split, 1)

            for key, _, _ in self.FILES:
                p = self.settings.get("file_" + key)
                if p and os.path.exists(p):
                    self.set_path(key, p)

        def set_path(self, key, p):
            self.paths[key] = p
            self.labels[key].setText(os.path.basename(p))
            self.labels[key].setStyleSheet("color:#0B4F9C;")

        def browse(self, key, title):
            start = self.settings.get("last_dir", os.path.expanduser("~"))
            p, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Select " + title, start, "Excel files (*.xlsx *.xls *.xlsm)")
            if p:
                self.set_path(key, p)
                self.settings["last_dir"] = os.path.dirname(p)
                self.settings["file_" + key] = p
                save_settings(self.settings)

        def clear(self):
            self.paths = {}
            for k, lab in self.labels.items():
                lab.setText("No file selected")
                lab.setStyleSheet("color:#D62828;")
                self.settings.pop("file_" + k, None)
            save_settings(self.settings)
            self.log.clear()
            self.table.setRowCount(0)
            self.bar.setValue(0)
            self.wb = None
            self.save_btn.setEnabled(False)

        def write_log(self, text):
            self.log.append(text)

        def run(self):
            missing = [lab for key, lab, _ in self.FILES if key not in self.paths and key not in self.OPTIONAL]
            if missing:
                QtWidgets.QMessageBox.warning(self, "GST Reco", "Please select:\n- " + "\n- ".join(missing))
                return
            if not re.match(r"^\d{4}-\d{2}$", self.fy.text().strip()):
                QtWidgets.QMessageBox.warning(self, "GST Reco", "Financial year should look like 2025-26")
                return
            self.settings.update({"client": self.client.text(), "fy": self.fy.text(), "state": self.state.text()})
            save_settings(self.settings)
            self.log.clear()
            self.table.setRowCount(0)
            self.run_btn.setEnabled(False)
            self.save_btn.setEnabled(False)
            self.worker = Worker(dict(self.paths), self.client.text().strip(), self.fy.text().strip(),
                                 self.state.text().strip())
            self.worker.progress.connect(lambda p, m: (self.bar.setValue(p), self.bar.setFormat("%s  %d%%" % (m, p))))
            self.worker.logged.connect(self.write_log)
            self.worker.finished_ok.connect(self.done)
            self.worker.failed.connect(self.failed)
            self.worker.start()

        def failed(self, msg):
            self.run_btn.setEnabled(True)
            self.write_log("ERROR: " + msg)
            QtWidgets.QMessageBox.critical(self, "GST Reco - error", msg[:1500])

        def add_row(self, item, portal, books, diff=None, is_count=False):
            r = self.table.rowCount()
            self.table.insertRow(r)
            fmt = (lambda v: "" if v is None else str(v)) if is_count else \
                  (lambda v: "" if v is None else "{:,.2f}".format(v))
            vals = [item, fmt(portal), fmt(books), fmt(diff)]
            for c, v in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(v)
                if c and not is_count and diff is not None and c == 3:
                    it.setForeground(QtGui.QColor("#D62828" if abs(diff) >= 1 else "#1B8A3A"))
                    it.setFont(QtGui.QFont("Segoe UI", 9, QtGui.QFont.Bold))
                if c:
                    it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                self.table.setItem(r, c, it)

        def done(self, wb, summary):
            self.wb = wb
            self.run_btn.setEnabled(True)
            self.save_btn.setEnabled(True)
            s = summary.pop("_sales")
            self.add_row("Total sales: GSTR-3B vs Books (taxable)", s["g3b"], s["books"], s["books"] - s["g3b"])
            for label, d in summary.items():
                self.add_row(label + " (taxable value)", d["portal"], d["books"], d["portal"] - d["books"])
                for k, v in d["counts"].items():
                    if k != ST_OK:
                        self.add_row("    " + k, v, "", None, is_count=True)
            self.write_log("Reconciliation finished. Click 'Save Excel'.")
            self.save()

        def save(self):
            if self.wb is None:
                return
            name = "Reco-%s %s.xlsx" % (self.state.text().strip().upper() or "GJ", self.fy.text().strip())
            start = os.path.join(self.settings.get("last_dir", os.path.expanduser("~")), name)
            p, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save reconciliation", start, "Excel files (*.xlsx)")
            if not p:
                return
            if not p.lower().endswith(".xlsx"):
                p += ".xlsx"
            try:
                self.wb.save(p)
                self.write_log("Saved: " + p)
                QtWidgets.QMessageBox.information(self, "GST Reco", "Saved:\n" + p)
            except PermissionError:
                QtWidgets.QMessageBox.critical(self, "GST Reco", "Cannot save. Is the file open in Excel? Close it and try again.")
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "GST Reco", "Cannot save: %s" % e)

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    win = Main()
    win.show()
    app.exec_()


if __name__ == "__main__":
    start_gui()
