"""Read, validate and normalise uploaded Trial Balance / Budget / Sub-ledger files."""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

ALIASES = {
    "period": ["period", "date", "month", "as of", "as at", "tb date", "period end", "posting period"],
    "code": ["account code", "code", "account no", "account number", "acct", "gl code", "gl account", "account id"],
    "name": ["account name", "account description", "description", "account", "name", "gl description"],
    "debit": ["debit", "dr", "debit amount", "debits"],
    "credit": ["credit", "cr", "credit amount", "credits"],
    "balance": ["balance", "net balance", "closing balance", "net", "amount"],
    "fs_line": ["fs line", "fs_line", "fs category", "category", "mapping", "statement line"],
    "budget": ["budget amount", "budget", "amount", "plan", "budget value"],
    "customer": ["customer", "customer name", "party", "debtor"],
    "vendor": ["vendor", "supplier", "vendor name", "party", "creditor"],
    "doc_no": ["invoice no", "bill no", "document no", "invoice number", "reference", "doc no"],
    "doc_date": ["invoice date", "bill date", "document date", "date"],
    "due_date": ["due date", "due"],
    "amount": ["amount", "outstanding", "balance", "outstanding amount", "open amount"],
    "item_code": ["item code", "sku", "item", "code", "material"],
    "category": ["category", "item category", "type", "group"],
    "qty": ["quantity", "qty", "units"],
    "value": ["value", "stock value", "amount", "inventory value", "cost"],
    "last_move": ["last movement date", "last movement", "last issue date", "last transaction date", "last activity"],
    "asof": ["as of", "as at", "asof", "report date"],
    "bu": ["business unit", "bu", "segment", "division", "cost centre", "cost center", "department"],
}


@dataclass
class LoadResult:
    data: pd.DataFrame | None = None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def read_any(file, sheet: str | None = None) -> dict[str, pd.DataFrame]:
    """Read a CSV / Excel upload (path, bytes or file-like) into {sheet_name: DataFrame}."""
    name = getattr(file, "name", str(file)).lower()
    if isinstance(file, (bytes, bytearray)):
        file = io.BytesIO(file)
    if name.endswith((".csv", ".txt")):
        return {"csv": pd.read_csv(file)}
    xl = pd.ExcelFile(file)
    names = [sheet] if sheet and sheet in xl.sheet_names else xl.sheet_names
    return {n: xl.parse(n) for n in names}


def _find(df: pd.DataFrame, key: str, required: bool = False):
    cols = {str(c).strip().lower(): c for c in df.columns}
    for a in ALIASES[key]:
        if a in cols:
            return cols[a]
    if required:
        raise KeyError(key)
    return None


def _pick_sheet(sheets: dict[str, pd.DataFrame], hints: list[str]) -> pd.DataFrame:
    for h in hints:
        for n, df in sheets.items():
            if h in n.lower().replace(" ", "").replace("_", ""):
                return df
    return next(iter(sheets.values()))


def _month_end(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, errors="coerce") + pd.offsets.MonthEnd(0)


def _num(s: pd.Series) -> pd.Series:
    if s.dtype == object:
        s = s.astype(str).str.replace(",", "", regex=False).str.replace(r"^\((.*)\)$", r"-\1", regex=True)
    return pd.to_numeric(s, errors="coerce").fillna(0.0)


# ----------------------------------------------------------------------- TB
def load_trial_balance(sheets: dict[str, pd.DataFrame]) -> LoadResult:
    res = LoadResult()
    df = _pick_sheet(sheets, ["trialbalance", "tb"])
    try:
        pc, cc = _find(df, "period", True), _find(df, "code", True)
    except KeyError as e:
        res.errors.append(f"Trial balance needs a '{e.args[0]}' column "
                          f"(accepted names: {', '.join(ALIASES[e.args[0]][:4])} ...).")
        return res
    nc, dc, cr, bc, fc = (_find(df, k) for k in ("name", "debit", "credit", "balance", "fs_line"))
    if dc is None and cr is None and bc is None:
        res.errors.append("Trial balance needs Debit and Credit columns (or a single Balance column).")
        return res
    out = pd.DataFrame({"Period": _month_end(df[pc]), "Code": df[cc].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)})
    out["Name"] = df[nc].astype(str).str.strip() if nc is not None else out["Code"]
    out["Balance"] = (_num(df[dc]) - _num(df[cr])) if (dc is not None and cr is not None) else (
        _num(df[dc]) if dc is not None else _num(df[bc]) if bc is not None else -_num(df[cr]))
    if fc is not None:
        out["FS Line"] = df[fc].astype(str).str.strip().replace({"nan": None, "": None})
    bad = out["Period"].isna().sum()
    if bad:
        res.warnings.append(f"{bad} row(s) with an unreadable Period were ignored.")
        out = out.dropna(subset=["Period"])
    out = out[out["Code"].ne("") & out["Code"].ne("nan")]
    keep = ["Period", "Code", "Name"] + (["FS Line"] if "FS Line" in out else [])
    agg = {"Balance": "sum"}
    if "FS Line" in out:
        agg["FS Line"] = "first"
    grouped = out.groupby(["Period", "Code"], as_index=False).agg({**agg, "Name": "first"})
    if len(grouped) < len(out) and _find(df, "bu") is None:
        res.warnings.append("Duplicate account rows within a period were combined.")
    diff = grouped.groupby("Period")["Balance"].sum()
    off = diff[diff.abs() > 0.5]
    for p, v in off.items():
        res.warnings.append(f"TB for {p:%b-%Y} does not balance (difference {v:,.3f}).")
    if grouped["Period"].nunique() < 2:
        res.warnings.append("Only one TB period found - cash flow, trends and monthly P&L need at least two consecutive periods.")
    gaps = pd.Series(sorted(grouped["Period"].unique()))
    if len(gaps) > 1:
        missing = (gaps.diff().dt.days.dropna() > 35).sum()
        if missing:
            res.warnings.append(f"{missing} gap(s) of more than one month between TB periods; movements over a gap are treated as one period.")
    res.data = grouped.sort_values(["Period", "Code"]).reset_index(drop=True)
    return res


# ------------------------------------------------------------------- Budget
def load_budget(sheets: dict[str, pd.DataFrame]) -> LoadResult:
    res = LoadResult()
    df = _pick_sheet(sheets, ["budget", "plan"])
    pc, cc = _find(df, "period"), _find(df, "code")
    bc = _find(df, "budget")
    if pc is None or cc is None or bc is None:
        res.errors.append("Budget needs Period, Account Code and Budget Amount columns.")
        return res
    out = pd.DataFrame({"Period": _month_end(df[pc]),
                        "Code": df[cc].astype(str).str.strip().str.replace(r"\.0$", "", regex=True),
                        "Amount": _num(df[bc])})
    out = out.dropna(subset=["Period"]).groupby(["Period", "Code"], as_index=False)["Amount"].sum()
    res.warnings.append("Budget amounts are read as natural positive values "
                        "(revenue positive, expenses positive).")
    res.data = out
    return res


# --------------------------------------------------------------- Sub-ledgers
def _asof(df: pd.DataFrame, default) -> pd.Timestamp:
    c = _find(df, "asof")
    if c is not None:
        v = pd.to_datetime(df[c], errors="coerce").dropna()
        if len(v):
            return v.max()
    return pd.Timestamp(default)


def load_ar_ap(sheets: dict[str, pd.DataFrame], kind: str, default_asof) -> LoadResult:
    res = LoadResult()
    hints = ["aropen", "ar", "receivable"] if kind == "AR" else ["apopen", "ap", "payable"]
    avail = {n: d for n, d in sheets.items() if any(h in n.lower().replace(" ", "").replace("_", "") for h in hints)}
    if not avail:
        return res
    df = next(iter(avail.values()))
    party = _find(df, "customer" if kind == "AR" else "vendor")
    dd, amt = _find(df, "due_date"), _find(df, "amount")
    if party is None or dd is None or amt is None:
        res.errors.append(f"{kind} open items need party, Due Date and Amount columns.")
        return res
    doc = _find(df, "doc_no")
    dt = _find(df, "doc_date")
    out = pd.DataFrame({"Party": df[party].astype(str), "Document No": df[doc].astype(str) if doc is not None else "",
                        "Document Date": pd.to_datetime(df[dt], errors="coerce") if dt is not None else pd.NaT,
                        "Due Date": pd.to_datetime(df[dd], errors="coerce"), "Amount": _num(df[amt])})
    out = out.dropna(subset=["Due Date"])
    out.attrs["asof"] = _asof(df, default_asof)
    res.data = out
    return res


def load_inventory(sheets: dict[str, pd.DataFrame], default_asof) -> LoadResult:
    res = LoadResult()
    avail = {n: d for n, d in sheets.items() if "inventory" in n.lower() or "stock" in n.lower()}
    if not avail:
        return res
    df = next(iter(avail.values()))
    ic, vc, lm = _find(df, "item_code"), _find(df, "value"), _find(df, "last_move")
    if vc is None or lm is None:
        res.errors.append("Inventory listing needs Value and Last Movement Date columns.")
        return res
    nm = next((c for c in df.columns if str(c).strip().lower() in ("description", "item description", "item name")), None)
    cat = _find(df, "category")
    qty = _find(df, "qty")
    out = pd.DataFrame({
        "Item Code": df[ic].astype(str) if ic is not None else np.arange(len(df)).astype(str),
        "Description": df[nm].astype(str) if nm is not None else "",
        "Category": df[cat].astype(str) if cat is not None else "All stock",
        "Quantity": _num(df[qty]) if qty is not None else np.nan,
        "Value": _num(df[vc]),
        "Last Movement": pd.to_datetime(df[lm], errors="coerce")})
    out = out.dropna(subset=["Last Movement"])
    out.attrs["asof"] = _asof(df, default_asof)
    res.data = out
    return res
