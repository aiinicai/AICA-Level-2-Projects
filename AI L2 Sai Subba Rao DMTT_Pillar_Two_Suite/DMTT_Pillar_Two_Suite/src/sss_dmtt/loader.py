"""Read entity trial balance workbooks and the optional group profile workbook."""
from __future__ import annotations

import datetime as _dt
import os

import openpyxl

from . import rules as R
from .engine import Entity


def _s(v):
    if v is None:
        return ""
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.strftime("%Y-%m-%d")
    return str(v).strip()


def _rows(ws):
    return [r for r in ws.iter_rows(values_only=True) if any(c is not None and str(c).strip() != "" for c in r)]


def _kv(ws):
    out = {}
    for r in _rows(ws)[1:]:
        if r[0] is not None:
            v = r[1] if len(r) > 1 else None
            out[_s(r[0])] = v if isinstance(v, (int, float)) else _s(v)
    return out


def _fnum(v):
    try:
        return float(v) if v not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


def load_entity(path: str) -> Entity:
    wb = openpyxl.load_workbook(path, data_only=True)
    names = {n.lower(): n for n in wb.sheetnames}
    if "trial_balance" not in names:
        raise ValueError(f"{os.path.basename(path)}: sheet 'Trial_Balance' not found")
    e = Entity(source=path)
    if "entity_profile" in names:
        e.profile = _kv(wb[names["entity_profile"]])
    tb = _rows(wb[names["trial_balance"]])
    for r in tb[1:]:
        r = list(r) + [None] * (11 - len(r))
        code, name = r[0], r[1]
        if code is None or str(code).strip() == "" or str(name or "").strip().upper() == "TOTAL":
            continue
        pct = r[7]
        e.tb.append({"code": _s(code), "name": _s(name), "cat": _s(r[2]), "ifrs": _s(r[3]),
                     "debit": _fnum(r[4]), "credit": _fnum(r[5]),
                     "adj_code": _s(r[6]).upper(), "adj_pct": (None if pct in (None, "") else _fnum(pct)),
                     "covered_tax": _s(r[8]).upper(), "counterparty": _s(r[9]), "notes": _s(r[10])})
    if "substance" in names:
        kv = _kv(wb[names["substance"]])
        e.substance = {"payroll": _fnum(kv.get("Eligible Payroll Costs")),
                       "assets_open": _fnum(kv.get("Eligible Tangible Assets - Opening")),
                       "assets_close": _fnum(kv.get("Eligible Tangible Assets - Closing"))}
    if "intercompany" in names:
        for r in _rows(wb[names["intercompany"]])[1:]:
            r = list(r) + [None] * 5
            e.intercompany.append({"counterparty": _s(r[0]), "jurisdiction": _s(r[1]), "type": _s(r[2]),
                                   "amount": _fnum(r[3]), "method": _s(r[4])})
    if "prior_years" in names:
        for r in _rows(wb[names["prior_years"]])[1:]:
            r = list(r) + [None] * 3
            if r[0] is not None:
                e.prior_years.append({"year": int(_fnum(r[0])), "revenue": _fnum(r[1]), "globe_income": _fnum(r[2])})
    return e


def load_group_profile(path: str) -> dict:
    wb = openpyxl.load_workbook(path, data_only=True)
    names = {n.lower(): n for n in wb.sheetnames}
    g = {"path": path, "profile": {}, "jurisdictions": [], "org": [], "business": {}}
    if "group_profile" in names:
        g["profile"] = _kv(wb[names["group_profile"]])
    if "jurisdictions" in names:
        rows = _rows(wb[names["jurisdictions"]])
        hdr = [_s(h) for h in rows[0]]
        for r in rows[1:]:
            g["jurisdictions"].append({hdr[i]: r[i] for i in range(min(len(hdr), len(r)))})
    if "org_chart" in names:
        rows = _rows(wb[names["org_chart"]])
        hdr = [_s(h) for h in rows[0]]
        for r in rows[1:]:
            g["org"].append({hdr[i]: r[i] for i in range(min(len(hdr), len(r)))})
    if "business" in names:
        g["business"] = _kv(wb[names["business"]])
    return g


def is_group_profile(path: str) -> bool:
    try:
        wb = openpyxl.load_workbook(path, read_only=True)
        n = [x.lower() for x in wb.sheetnames]
        wb.close()
        return "group_profile" in n and "trial_balance" not in n
    except Exception:
        return False


def load_folder(folder: str):
    """Load every workbook in a folder: returns (entities, group_profile_or_None)."""
    ents, grp = [], None
    for f in sorted(os.listdir(folder)):
        if not f.lower().endswith((".xlsx", ".xlsm")) or f.startswith("~$"):
            continue
        p = os.path.join(folder, f)
        if is_group_profile(p):
            grp = load_group_profile(p)
        else:
            try:
                ents.append(load_entity(p))
            except ValueError:
                continue
    return ents, grp


def write_blank_template(path: str):
    """Blank entity trial balance template with all sheets, headers and the code list."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Entity_Profile"
    ws.append(["Field", "Value"])
    for f in R.PROFILE_FIELDS:
        ws.append([f, None])
    ws = wb.create_sheet("Trial_Balance")
    ws.append(R.TB_COLUMNS)
    ws.append(["4100", "Example revenue account", "Revenue", "IFRS 15", 0, 0, None, None, None, None, "Delete this example row"])
    ws = wb.create_sheet("Substance")
    ws.append(["Field", "Value"])
    for f in ("Eligible Payroll Costs", "Eligible Tangible Assets - Opening", "Eligible Tangible Assets - Closing"):
        ws.append([f, 0])
    ws = wb.create_sheet("Intercompany")
    ws.append(["Counterparty", "Counterparty Jurisdiction", "Transaction Type", "Amount (KWD)", "TP Method"])
    ws = wb.create_sheet("Prior_Years")
    ws.append(["Fiscal Year", "Revenue (KWD)", "GloBE Income (KWD)"])
    ws.append([2024, 0, 0])
    ws.append([2023, 0, 0])
    ws = wb.create_sheet("GloBE_Codes")
    ws.append(["Code", "Adjustment", "OECD Reference"])
    for k, (n, a) in R.ADJ_CODES.items():
        ws.append([k, n, a])
    ws.append([])
    ws.append(["Covered Tax", "Covered by default"])
    for k, v in R.COVERED_TAX_CODES.items():
        ws.append([k, "Yes" if v else "No"])
    wb.save(path)
